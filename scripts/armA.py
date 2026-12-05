"""Arm A -- bitwise kernel & prefetch stack, controlled A/B on the patched q4_campaign build.

Every arm is env-gated (default OFF), so the *same binary* serves both sides of each A/B:
only the env differs. That removes build-to-build code-layout noise from the comparison.

Arms (each isolated, all on top of the base aed0711 behaviour):
  base      nothing set                       (reference)
  head      STRATA_HEAD_ROWS2=1               dense LM head, 2 rows/block
  hcfuse    STRATA_HC_FUSE_ADA=1              next-layer HC L2 prefetch
  r1        STRATA_L2_PF=1                    R1/BW-5 next-layer dense L2 prefetch @100% residency
  grwide    STRATA_GR_UP_WIDE=1 STRATA_QFUSE=0
  grv3      STRATA_GR_V3=1
  stack     every arm that won on its own

Metrics per row: ms/round, tpr, acceptance, tok/s, slots, VRAM free (MEASUREMENT-LAW).
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

BENCH = Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench"))
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(BENCH / "swarm"))
sys.path.insert(0, str(BENCH / "swarm" / "phase1"))

from gpulock import gpu, assert_exclusive        # noqa: E402

RAW = BENCH / "raw" / "phase2b"
RAW.mkdir(parents=True, exist_ok=True)
ENGINE = BENCH / "src" / "strata" / "engine" / "build" / "q4_campaign" / "strata.exe"
FOREIGN = ("strata.exe", "strata-inkling.exe", "ninfer-serve.exe", "ninfer.exe",
           "llama-cli.exe", "llama-server.exe", "llama-perplexity.exe", "llama-bench.exe")

VARIANTS = {
    "iq2s": {
        "pack": BENCH / "packs" / "pack-IQ2_S",
        "trunk": BENCH / "work" / "trunk40.gguf",
        "ple": BENCH / "models" / "Qwen4-35B-A3B-UD-IQ2_S-00002-of-00002.gguf",
    },
    "hybrid": {
        "pack": BENCH / "swarm" / "zeta" / "pack-hybrid",
        "trunk": BENCH / "swarm" / "zeta" / "pack-hybrid" / "trunk40.gguf",
        "ple": BENCH / "models" / "Qwen4-35B-A3B-UD-IQ2_S-00002-of-00002.gguf",
    },
}
PROFILE = BENCH / "work" / "expert-profile-40x256.bin"

ARMS = {
    "base":    {},
    "head":    {"STRATA_HEAD_ROWS2": "1"},
    "hcfuse":  {"STRATA_HC_FUSE_ADA": "1"},
    "r1":      {"STRATA_L2_PF": "1"},
    "grwide":  {"STRATA_GR_UP_WIDE": "1", "STRATA_QFUSE": "0"},
    "grv3":    {"STRATA_GR_V3": "1"},
    "xhead_hc": {"STRATA_HEAD_ROWS2": "1", "STRATA_HC_FUSE_ADA": "1"},
    # The prompt-lookup drafter must be turned off with --suffix-draft 0 (generate.cpp:5252,
    # 4297). STRATA_LOOKUP_MAX_T=0 does NOT do it -- measured tpr stayed 3.73 -- because that
    # variable only overrides the DEFAULT when --lookup-max-t was not given (generate.cpp:5260).
    # With the drafter off, ms/round stops tracking the drafter's hit rate and measures the kernel.
    "nolookup": {"STRATA_SUFFIX_OFF": "1"},
    "nolookup_head": {"STRATA_SUFFIX_OFF": "1", "STRATA_HEAD_ROWS2": "1"},
    "nolookup_hc": {"STRATA_SUFFIX_OFF": "1", "STRATA_HC_FUSE_ADA": "1"},
    "nolookup_r1": {"STRATA_SUFFIX_OFF": "1", "STRATA_L2_PF": "1"},
    "nolookup_grwide": {"STRATA_SUFFIX_OFF": "1", "STRATA_GR_UP_WIDE": "1", "STRATA_QFUSE": "0"},
    "nolookup_grv3": {"STRATA_SUFFIX_OFF": "1", "STRATA_GR_V3": "1"},
}
# STRATA_SUFFIX_OFF is our own bookkeeping marker; the harness translates it into argv,
# because --suffix-draft is a flag, not an env var (see run_once).
ARGV_BY_ARM = {"STRATA_SUFFIX_OFF": ["--suffix-draft", "0"]}


def free_ram_gib() -> float:
    class MS(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MS()
    m.dwLength = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / 2 ** 30


def foreign_pids() -> dict:
    out = {}
    for exe in FOREIGN:
        try:
            r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe}", "/NH"],
                               capture_output=True, text=True, timeout=20).stdout
        except Exception:
            continue
        pids = []
        for line in r.splitlines():
            p = line.split()
            if len(p) > 1 and p[0].lower() == exe.lower():
                try:
                    pids.append(int(p[1]))
                except ValueError:
                    pass
        if pids:
            out[exe] = pids
    return out


def gate(tag: str, need_ram: float = 6.0) -> dict:
    f = foreign_pids()
    if f:
        raise RuntimeError(f"[{tag}] refusing: foreign GPU process alive {f}")
    ram = free_ram_gib()
    if ram < need_ram:
        raise RuntimeError(f"[{tag}] refusing: free host RAM {ram:.2f} GiB < {need_ram}")
    assert_exclusive(tag)
    return {"ram_gib": round(ram, 2)}


def parse(out: str) -> dict:
    def g(pat, t=str):
        m = re.search(pat, out, re.M)
        return t(m.group(1)) if m else None

    frees = [int(x) for x in re.findall(r"\((\d+) MiB of VRAM free\)", out)]
    row = {
        "prefill_tokens": g(r"prefill\s+(\d+) tokens in", int),
        "prefill_ms": g(r"prefill\s+\d+ tokens in ([\d.]+) ms", float),
        "ttft_ms": g(r"time to first token ([\d.]+) ms", float),
        "decode_tps": g(r"decode\s+\d+ tokens in [\d.]+ ms\s*->\s*([\d.]+) tok/s", float),
        "decode_ms": g(r"decode\s+\d+ tokens in ([\d.]+) ms", float),
        "decode_n": g(r"decode\s+(\d+) tokens in", int),
        "rounds": g(r"speculation\s+(\d+) rounds", int),
        "tpr": g(r"([\d.]+) tokens per round", float),
        "slots": g(r"expert cache (\d+) slots", int),
        "cache_gib": g(r"expert cache \d+ slots, ([\d.]+) GiB", float),
        "vfree_min": min(frees) if frees else None,
        "resident": "100% VRAM resident" in out,
        "ran": "session is up" in out,
        "head_rows2": "STRATA_HEAD_ROWS2" in out,
        "hc_fuse": "STRATA_HC_FUSE_ADA=1" in out,
        "l2pf": "STRATA_L2_PF=1" in out,
    }
    m = re.search(r"drafts accepted (\d+) of (\d+)", out)
    row["acceptance"] = round(int(m.group(1)) / int(m.group(2)), 4) if m and int(m.group(2)) else None
    row["drafts_acc"] = int(m.group(1)) if m else None
    row["drafts_off"] = int(m.group(2)) if m else None
    row["ms_per_round"] = (round(row["decode_ms"] / row["rounds"], 4)
                           if row["decode_ms"] and row["rounds"] else None)
    # deterministic parity digest, if the engine printed one
    dm = re.search(r"deterministic\s+token\s+hash[:\s]+([0-9a-fA-F]+)", out)
    row["det_hash"] = dm.group(1).lower() if dm else None
    return row


def engine_args(variant: str, ctx: int, *, kv="fp16", spec="2", prefill="4096",
                reserve="768", batch=None, extra=None) -> list[str]:
    v = VARIANTS[variant]
    a = [
        "--pack", str(v["pack"]),
        "--native", str(v["trunk"]),
        "--native-dense-gguf", str(v["trunk"]),
        "--ple-gguf", str(v["ple"]),
        "--expert-profile", str(PROFILE),
        "--expert-cache", "auto",
        "--prefill", str(prefill),
        "--max-context", str(ctx),
        "--kv", kv,
        "--vram-reserve-mib", str(reserve),
        "--spec", str(spec),
    ]
    if batch and int(batch) > 1:
        a += ["--batch", str(batch)]
    if extra:
        a += list(extra)
    return a


def prompts() -> dict:
    sys.path.insert(0, str(BENCH / "swarm" / "phase1"))
    import novel
    prose = novel.novel(3072, 4242, "prose3072")
    code = ("[code] " + novel.novel(2600, 777, "code2600") +
            "\nWrite a Rust function that merges two sorted linked lists in place. "
            "Use Option<Box<Node>> and handle empty inputs.")
    agentic = ("[agentic] " + novel.novel(2400, 999, "agentic2400") +
               "\nNow list the exact shell commands you would run to build and test that "
               "function, one per line, then explain any failure mode you would expect.")
    return {"prose": prose, "code": code, "agentic": agentic}


def write_tokens(text: str, name: str) -> Path:
    sys.path.insert(0, str(BENCH))
    from encode_prompt import encode, load
    v, r = load()
    ids = encode(text, v, r)
    f = BENCH / "work" / f"p2b-{name}.txt"
    f.write_text(",".join(str(x) for x in ids), encoding="utf-8")
    return f


def run_once(variant, arm, tokfile, rep, ctx=8192, maxnew=96, extra=None,
             deterministic=False) -> dict:
    env = dict(os.environ)
    for k in list(env):
        if k.startswith("STRATA_"):
            env.pop(k)
    env.update(ARMS[arm])
    ex = list(extra or [])
    # translate the harness-only markers into real argv
    for marker, argv in ARGV_BY_ARM.items():
        if env.pop(marker, None) is not None:
            ex = ex + argv
    if deterministic:
        ex = ["--deterministic"] + ex
    args = engine_args(variant, ctx, extra=ex)
    cmd = [str(ENGINE)] + args + ["--stats", "--tokens-file", str(tokfile),
                                  "--max-new", str(maxnew)]
    g = gate(f"armA-{arm}")
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                       cwd=str(ENGINE.parent), env=env, timeout=2400)
    out = (p.stdout or "") + (p.stderr or "")
    (RAW / f"armA-{variant}-{arm}-{tokfile.stem}-r{rep}.txt").write_text(out, encoding="utf-8")
    row = parse(out)
    row.update({"variant": variant, "arm": arm, "prompt": tokfile.stem, "rep": rep,
                "rc": p.returncode, "wall_s": round(time.time() - t0, 1),
                "env": ARMS[arm], **g})
    return row


def summarise(rows: list) -> None:
    print(f"\n{'pack':7s} {'prompt':10s} {'arm':9s} {'ms/rnd':>8} {'worst':>8} {'tpr':>5} "
          f"{'acc':>6} {'tok/s':>7} {'slots':>6} {'vfree':>6} {'n':>2}")
    keys = sorted({(r["variant"], r["prompt"]) for r in rows if r.get("ms_per_round")})
    for variant, prompt in keys:
        arms = [a for a in ARMS if any(r["arm"] == a and r["variant"] == variant
                                       and r["prompt"] == prompt for r in rows)]
        for arm in arms:
            sel = [r for r in rows if r["variant"] == variant and r["prompt"] == prompt
                   and r["arm"] == arm and r.get("ms_per_round")]
            if not sel:
                continue
            ms = [r["ms_per_round"] for r in sel]
            tps = [r["decode_tps"] for r in sel if r["decode_tps"]]
            tpr = [r["tpr"] for r in sel if r["tpr"]]
            acc = [r["acceptance"] for r in sel if r["acceptance"] is not None]
            sl = [r["slots"] for r in sel if r["slots"]]
            vf = [r["vfree_min"] for r in sel if r["vfree_min"] is not None]
            print(f"{variant:7s} {prompt:10s} {arm:9s} {statistics.median(ms):>8.3f} "
                  f"{max(ms):>8.3f} {statistics.median(tpr) if tpr else 0:>5.2f} "
                  f"{statistics.median(acc) if acc else 0:>6.2f} "
                  f"{statistics.median(tps) if tps else 0:>7.1f} "
                  f"{int(statistics.median(sl)) if sl else 0:>6} "
                  f"{min(vf) if vf else 0:>6} {len(sel):>2}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--variants", default="hybrid,iq2s")
    ap.add_argument("--prompts", default="prose,code,agentic")
    ap.add_argument("--arms", default="base,head,hcfuse,r1,grwide,grv3")
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--gen", type=int, default=96)
    ap.add_argument("--tag", default="armA")
    args = ap.parse_args()

    variants = [v.strip() for v in args.variants.split(",") if v.strip()]
    want = [p.strip() for p in args.prompts.split(",") if p.strip()]
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    P = prompts()
    toks = {k: write_tokens(P[k], k) for k in want}

    rows: list = []
    out = RAW / f"{args.tag}-summary.json"
    t_all = time.time()

    with gpu(f"p2b-{args.tag}", timeout_s=14 * 3600):
        for rep in range(args.reps):
            seq = variants if rep % 2 == 0 else list(reversed(variants))
            for variant in seq:
                arm_seq = arms if rep % 2 == 0 else list(reversed(arms))
                for arm in arm_seq:
                    for p in want:
                        r = run_once(variant, arm, toks[p], rep, ctx=args.ctx, maxnew=args.gen)
                        rows.append(r)
                        print(f"  [{args.tag}] r{rep} {variant:7s} {arm:8s} {p:8s} "
                              f"rc={r['rc']} ms/rnd={r['ms_per_round']} tpr={r['tpr']} "
                              f"acc={r['acceptance']} tok/s={r['decode_tps']} "
                              f"slots={r['slots']} vfree={r['vfree_min']}",
                              flush=True)
                        out.write_text(json.dumps(rows, indent=1), encoding="utf-8")

    summarise(rows)
    print(f"\nsummary: {out}  ({time.time()-t_all:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

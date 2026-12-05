"""Arm B -- Hybrid at 100% expert residency WITH the patched MTP drafter, at true k=1 / k=2.

The Phase 1 spec sweep used a trailing `--spec 4` appended AFTER the profile's own `--spec`,
so the last one won and the "k" being measured was not the k being reported. This harness
builds the argument vector explicitly: exactly ONE `--spec` per run, and asserts that in the
recorded row so a duplicate can never pass unnoticed again.

Budget: Hybrid is 9.016 GiB; at --vram-reserve-mib 768 the engine reports 10,240/10,240
experts and ~2,070 MiB free. aed0711 cut the MTP drafter blob by 1,031 MiB, so the drafter now
needs ~902 MiB -- inside that window. The whole point of this arm is to test MTP WITHOUT
evicting a single expert (Phase 1 could only test it with eviction, which confounds the result).

Arms (these must match ARMS; each run carries exactly one --spec):
  base      --spec 2 --suffix-draft 0                        <- pure decode reference
  mtp_k2    --mtp DIR --spec 2 --spec-min-p 0.5 --suffix-draft 0
  mtp_k3    --mtp DIR --spec 3 --spec-min-p 0.5 --suffix-draft 0
  mtp_k4    --mtp DIR --spec 4 --spec-min-p 0.5 --suffix-draft 0
  mtp_k4_ch --mtp DIR --spec 4 --spec-min-p 0.5 --lookup-chain 2 --suffix-draft 0
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

BENCH = Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench"))
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(BENCH / "swarm"))
sys.path.insert(0, str(BENCH / "swarm" / "phase1"))
sys.path.insert(0, str(BENCH / "swarm" / "phase2b"))
# prefer the vendored helpers that ship beside this script
sys.path.insert(0, str(Path(__file__).resolve().parent))

from gpulock import gpu                                   # noqa: E402
from armA import (ENGINE, RAW, VARIANTS, PROFILE, gate, parse, prompts, write_tokens)  # noqa: E402

MTP_DIR = BENCH / "work" / "mtp-rt"
VARIANT = "hybrid"

# MEASURED CONSTRAINT (Phase 2B): the engine REJECTS --spec 1 on a native IQ pack --
# "is a native (IQ) pack: it needs --native SHARD1, --spec T (T >= 2)" (generate.cpp:6029).
# So a "true 1-draft-token" arm is not expressible on this build, and Arm B's k=1 row is
# recorded as NOT-RUN with that reason rather than silently mislabelled. The real k knobs are:
#   --mtp-max-t M   the MTP drafter's own window cap (0 = --spec)
#   --spec N        the widest verify window (floor 2)
# With --suffix-draft 0 the lookup drafter is out of the picture, so the MTP is the only drafter.
#
# name -> (spec, mtp, lookup_chain, mtp_max_t, suffix_off)
ARMS = {
    "base":      (2, False, None, 0, True),    # no drafter at all: the pure decode reference
    "mtp_k2":    (2, True, None, 0, True),     # MTP window = --spec = 2
    "mtp_k3":    (3, True, None, 0, True),     # MTP window 3
    "mtp_k4":    (4, True, None, 0, True),     # the Phase 1 window (with the trailing-arg bug fixed)
    "mtp_k4_ch": (4, True, 2, 0, True),        # MTP + lookup chain 2
}
NOT_RUN = {
    "mtp_k1": "--spec 1 is rejected on a native IQ pack (generate.cpp:6029): T >= 2 is a hard floor",
    "lookup_only": "lookup-only is the --suffix-draft>0 default, already the baseline in ESC-002",
}


def build_args(ctx: int, spec: int, mtp: bool, chain, mtp_max_t: int = 0, suffix_off: bool = False,
               kv="fp16", reserve="768", prefill="4096") -> list[str]:
    v = VARIANT and VARIANTS[VARIANT]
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
    if mtp:
        a += ["--mtp", str(MTP_DIR), "--spec-min-p", "0.5"]
    if mtp_max_t:
        a += ["--mtp-max-t", str(mtp_max_t)]
    if suffix_off:
        a += ["--suffix-draft", "0"]
    if chain is not None:
        a += ["--lookup-chain", str(chain)]
    assert a.count("--spec") == 1, f"exactly one --spec required, got {a.count('--spec')}"
    return a


def run_once(arm: str, tokfile: Path, rep: int, ctx: int, maxnew: int) -> dict:
    spec, mtp, chain, mtp_max_t, suffix_off = ARMS[arm]
    args = build_args(ctx, spec, mtp, chain, mtp_max_t, suffix_off)
    cmd = [str(ENGINE)] + args + ["--stats", "--tokens-file", str(tokfile),
                                  "--max-new", str(maxnew)]
    env = dict(os.environ)
    for k in list(env):
        if k.startswith("STRATA_"):
            env.pop(k)
    g = gate(f"armB-{arm}")
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                       cwd=str(ENGINE.parent), env=env, timeout=2400)
    out = (p.stdout or "") + (p.stderr or "")
    (RAW / f"armB-{arm}-{tokfile.stem}-r{rep}.txt").write_text(out, encoding="utf-8")
    row = parse(out)
    row.update({"arm": arm, "spec": spec, "mtp": mtp, "lookup_chain": chain,
                "mtp_max_t": mtp_max_t, "suffix_off": suffix_off,
                "prompt": tokfile.stem, "rep": rep, "rc": p.returncode,
                "wall_s": round(time.time() - t0, 1),
                "spec_count": args.count("--spec"),
                "procs_args": " ".join(args), **g})
    # the engine's own view of what it ran, so a silently-ignored --mtp cannot pass
    for line in out.splitlines():
        if "drafting" in line.lower() and "mtp" in line.lower():
            row.setdefault("engine_draft_lines", []).append(line.strip()[:160])
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--prompts", default="prose,code,agentic")
    ap.add_argument("--arms", default="base,mtp_k2,mtp_k3,mtp_k4,mtp_k4_ch")
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--gen", type=int, default=96)
    ap.add_argument("--tag", default="armB")
    args = ap.parse_args()

    want = [p.strip() for p in args.prompts.split(",") if p.strip()]
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    P = prompts()
    toks = {k: write_tokens(P[k], k) for k in want}

    rows: list = []
    out = RAW / f"{args.tag}-summary.json"
    with gpu(f"p2b-{args.tag}", timeout_s=10 * 3600):
        for rep in range(args.reps):
            arm_seq = arms if rep % 2 == 0 else list(reversed(arms))
            for arm in arm_seq:
                for p in want:
                    r = run_once(arm, toks[p], rep, args.ctx, args.gen)
                    rows.append(r)
                    print(f"  [{args.tag}] r{rep} {arm:8s} {p:8s} rc={r['rc']} "
                          f"ms/rnd={r['ms_per_round']} tpr={r['tpr']} acc={r['acceptance']} "
                          f"tok/s={r['decode_tps']} slots={r['slots']} vfree={r['vfree_min']}",
                          flush=True)
                    out.write_text(json.dumps(rows, indent=1), encoding="utf-8")

    import statistics
    print(f"\n{'prompt':10s} {'arm':9s} {'ms/rnd':>8} {'worst':>8} {'tpr':>5} {'acc':>6} "
          f"{'tok/s':>7} {'slots':>6} {'vfree':>6} {'n':>2}")
    for p in want:
        for arm in arms:
            sel = [r for r in rows if r["prompt"] == p and r["arm"] == arm and r["ms_per_round"]]
            if not sel:
                continue
            ms = [r["ms_per_round"] for r in sel]
            tps = [r["decode_tps"] for r in sel if r["decode_tps"]]
            tpr = [r["tpr"] for r in sel if r["tpr"]]
            acc = [r["acceptance"] for r in sel if r["acceptance"] is not None]
            sl = [r["slots"] for r in sel if r["slots"]]
            vf = [r["vfree_min"] for r in sel if r["vfree_min"] is not None]
            print(f"{p.replace('p2b-',''):10s} {arm:9s} {statistics.median(ms):>8.3f} "
                  f"{max(ms):>8.3f} {statistics.median(tpr) if tpr else 0:>5.2f} "
                  f"{statistics.median(acc) if acc else 0:>6.2f} "
                  f"{statistics.median(tps) if tps else 0:>7.1f} "
                  f"{int(statistics.median(sl)) if sl else 0:>6} "
                  f"{min(vf) if vf else 0:>6} {len(sel):>2}")
    print(f"\nsummary: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Shared plumbing for the delta numerical-parity / quality harnesses.

Everything that touches the GPU goes through this module so there is exactly one place that
knows how to (a) take and release the campaign GPU lock, (b) build a Strata launch, (c) run
the llama.cpp raw-logit dumper, and (d) tokenize/detokenize with the pack tokenizer.

Nothing here launches a request on its own at import time.

OWNERSHIP / SAFETY
  * GPU work must run inside `with gpu_lock():`. The lock is the campaign's file lock
    (`C:\\Strata-Qwen4-Bench\\runs\\GPU-LOCK`). It is created atomically and deleted only by
    the process that owns it.
  * The engine and its model files are read-only to us; we only write under
    `swarm/delta/`. This module never edits engine source or model artifacts.
"""
from __future__ import annotations

import contextlib
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench"))
DELTA = HERE / "swarm" / "delta"
RAW = DELTA / "raw"
WORK = DELTA / "work"
for d in (RAW, WORK):
    d.mkdir(parents=True, exist_ok=True)

AGENT = "delta"
GPU_LOCK = HERE / "runs" / "GPU-LOCK"

# campaign binaries
CAMPAIGN_ENGINE = HERE / "src" / "strata" / "engine" / "build" / "q4_campaign" / "strata.exe"
STOCK_ENGINE = HERE / "engine" / "strata.exe"
PACK = HERE / "packs" / "pack-IQ2_S"
TRUNK = HERE / "work" / "trunk40.gguf"
PROFILE = HERE / "work" / "expert-profile-40x256.bin"
PLE = HERE / "models" / "Qwen4-35B-A3B-UD-IQ2_S-00002-of-00002.gguf"
SHARD1 = HERE / "models" / "Qwen4-35B-A3B-UD-IQ2_S-00001-of-00002.gguf"
MTP_RT = HERE / "work" / "mtp-rt"
TOKENIZER = PACK / "tokenizer"

LLAMA_BIN = HERE / "src" / "llamacpp" / "build" / "bin"
PARITY_DUMP = DELTA / "bin" / "parity_dump.exe"

# ---------------------------------------------------------------------------------------
# tokenizer (the pack's byte-level BPE, same files the engine reads)
# ---------------------------------------------------------------------------------------
if str(HERE) not in sys.path:
    sys.path.append(str(HERE))   # append, not insert: keep this dir first so `parity` is ours
from encode_prompt import encode as _encode  # noqa: E402
from encode_prompt import load as _load_vocab  # noqa: E402

_VOCAB, _RANKS = _load_vocab()
SPECIALS = {
    "<|im_start|>": 248045,
    "<|im_end|>": 248046,
    "<|endoftext|>": 248044,
    "<|think|>": 248068,
    " thinking": 248068,
    "</think>": 248069,
}
REV_SPECIALS = {v: k for k, v in SPECIALS.items()}
_REV = {v: k for k, v in _VOCAB.items()}


def _bytes_to_unicode():
    bs = (list(range(ord("!"), ord("~") + 1)) + list(range(ord("\xa1"), ord("\xac") + 1)) +
          list(range(ord("\xae"), ord("\xff") + 1)))
    cs = bs[:]
    n = 0
    for b in range(2 ** 8):
        if b not in bs:
            bs.append(b)
            cs.append(2 ** 8 + n)
            n += 1
    return dict(zip(bs, (chr(c) for c in cs)))


_U2B = {c: b for b, c in _bytes_to_unicode().items()}


import fasttok as _fasttok  # noqa: E402


def encode_text(text: str) -> list[int]:
    # NOTE: `encode_prompt.encode` (the campaign helper) concatenates every non-special span
    # and runs one BPE over the whole buffer. That crosses the pre-tokenizer's fragment
    # boundaries and produces ids that differ from llama.cpp on whitespace-heavy text (caught
    # by the tokenizer oracle check). `fasttok` applies BPE per pre-token, matches llama.cpp
    # exactly on every corpus we tested, and is fast enough for a 64K-token haystack.
    return _fasttok.encode(text)


def encode_text_slow(text: str) -> list[int]:
    return _encode(text, _VOCAB, _RANKS)


def decode_ids(ids) -> str:
    return _fasttok.decode(ids)


def _decode_ids_legacy(ids) -> str:
    raw = bytearray()
    for i in ids:
        if i in REV_SPECIALS:
            raw.extend(REV_SPECIALS[i].encode("utf-8"))
            continue
        piece = _REV.get(int(i))
        if piece is None:
            continue
        for ch in piece:
            b = _U2B.get(ch)
            raw.extend(ch.encode("utf-8") if b is None else bytes([b]))
    return raw.decode("utf-8", "replace")


# ---------------------------------------------------------------------------------------
# GPU lock
# ---------------------------------------------------------------------------------------
class GpuLockTimeout(RuntimeError):
    pass


class GpuLockLost(RuntimeError):
    pass


_LOCK_OWNER_PID = None   # set only while this process holds the lock


def assert_lock_owner():
    """Refuse to launch a GPU workload if the lock no longer belongs to this process.

    The swarm's canonical tool checks-then-writes, so on a release/acquire boundary another
    agent can overwrite a lock this process just created. Launching anyway would put two
    workloads on the one GPU and contaminate both. `--no-lock` runs (children of run_all) skip
    this check; their parent verifies between stages.
    """
    expected = _LOCK_OWNER_PID
    if expected is None:
        # a child of run_all: the parent holds the lock and names its pid in the environment
        envp = os.environ.get("STRATA_DELTA_LOCK_PID")
        if not envp:
            return
        try:
            expected = int(envp)
        except ValueError:
            return
    try:
        cur = json.loads(GPU_LOCK.read_text(encoding="utf-8"))
    except Exception as e:
        raise GpuLockLost(f"GPU-LOCK unreadable: {e}")
    if cur.get("pid") != expected or cur.get("agent") != AGENT:
        raise GpuLockLost(
            f"GPU-LOCK now owned by {cur.get('agent')} (pid {cur.get('pid')}); "
            f"the run's lock holder is pid {expected}")


class _Tee:
    """Write to the real stream and to a file. Background shells here do not reliably capture
    child stdout, so every long-running harness mirrors its output to raw/<name>.log."""

    def __init__(self, stream, path: Path, header: bool = True):
        self.stream = stream
        self.f = open(path, "a", encoding="utf-8", errors="replace")
        if header:
            self.f.write(f"\n=== run {time.strftime('%Y-%m-%d %H:%M:%S')} "
                         f"pid {os.getpid()} ===\n")
            self.f.flush()

    def write(self, s):
        try:
            if self.stream is not None:
                self.stream.write(s)
        except Exception:
            pass
        self.f.write(s)
        self.f.flush()
        return len(s)

    def flush(self):
        try:
            if self.stream is not None:
                self.stream.flush()
        except Exception:
            pass
        self.f.flush()


def tee(name: str) -> Path:
    path = RAW / name
    sys.stdout = _Tee(sys.stdout, path)
    # same file handle would double every line; share the stdout tee for stderr
    sys.stderr = sys.stdout
    return path


STALE_S = 45 * 60   # the swarm's own stale policy (gpulock.py)


def _pid_alive(pid: int) -> bool:
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                             capture_output=True, text=True, timeout=10).stdout
        return str(pid) in out
    except Exception:
        return True


@contextlib.contextmanager
def gpu_lock(wait_s: float = 7200, poll_s: float = 2.0, verbose: bool = True):
    """Take the campaign GPU lock, wait if another agent holds it, always release.

    Acquisition is atomic (`O_CREAT|O_EXCL`), so two agents polling at the same instant cannot
    both win (the swarm's `gpulock.py` checks then writes, which has that race). A holder older
    than 45 minutes or whose pid is dead is broken with a printed warning, matching the SOP.
    """
    GPU_LOCK.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    announced = False
    while True:
        try:
            fd = os.open(str(GPU_LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                holder = json.loads(GPU_LOCK.read_text(encoding="utf-8"))
            except Exception:
                holder = {"raw": "unreadable"}
            age = time.time() - (holder.get("since") or 0)
            pid = holder.get("pid")
            if age > STALE_S or (pid and not _pid_alive(int(pid))):
                print(f"[lock] breaking stale lock from {holder.get('agent', '?')} "
                      f"(age {age/60:.1f} min, pid {pid})", flush=True)
                try:
                    os.remove(GPU_LOCK)
                except FileNotFoundError:
                    pass
                continue
            if not announced and verbose:
                print(f"[lock] held by {holder.get('agent', '?')} "
                      f"(pid {pid}, {age/60:.1f} min); waiting...", flush=True)
                announced = True
            if time.time() - t0 > wait_s:
                raise GpuLockTimeout(
                    f"GPU-LOCK still held after {wait_s:.0f}s by {holder}. "
                    f"Verify the holder is alive before removing {GPU_LOCK}.")
            time.sleep(poll_s)
            continue
        body = json.dumps({"agent": AGENT, "pid": os.getpid(), "since": time.time(),
                           "host": socket.gethostname()})
        os.write(fd, body.encode("utf-8"))
        os.close(fd)
        global _LOCK_OWNER_PID
        _LOCK_OWNER_PID = os.getpid()
        if verbose:
            print(f"[lock] acquired by {AGENT} pid {os.getpid()}", flush=True)
        # settle: another agent's check-then-write can overwrite a lock created in the same
        # instant. Verify after a short pause, before any GPU workload is launched.
        time.sleep(2.0)
        try:
            assert_lock_owner()
        except GpuLockLost as e:
            _LOCK_OWNER_PID = None
            print(f"[lock] lost immediately after acquiring: {e}", flush=True)
            raise
        try:
            yield
        finally:
            _LOCK_OWNER_PID = None
            try:
                cur = json.loads(GPU_LOCK.read_text(encoding="utf-8"))
                if cur.get("pid") == os.getpid() and cur.get("agent") == AGENT:
                    os.remove(GPU_LOCK)
                    if verbose:
                        print(f"[lock] released by {AGENT}", flush=True)
                elif verbose:
                    print(f"[lock] NOT released: file now owned by {cur}", flush=True)
            except FileNotFoundError:
                pass
        return   # the body finished; do not loop back and acquire again


# ---------------------------------------------------------------------------------------
# launch profiles
# ---------------------------------------------------------------------------------------
PROFILES: dict[str, dict] = {
    # name              kv      expert-cache   spec   extra
    "fp16_auto":       dict(kv="fp16", cache="auto", spec="2"),
    "int8_auto":       dict(kv="int8", cache="auto", spec="2"),
    "fp16_filled":     dict(kv="fp16", cache="9600", spec="2"),
    "int8_filled":     dict(kv="int8", cache="9600", spec="2"),
    "fp16_full":       dict(kv="fp16", cache="10240", spec="2"),
    "int8_full":       dict(kv="int8", cache="10240", spec="2"),
    "fp16_cpu":        dict(kv="fp16", cache="0", spec="2"),   # every expert via the CPU pool
    "int8_cpu":        dict(kv="int8", cache="0", spec="2"),
    "fp16_auto_mtp":   dict(kv="fp16", cache="auto", spec="2", mtp=True),
    "fp16_filled_mtp": dict(kv="fp16", cache="9600", spec="2", mtp=True),
    "fp16_filled_det": dict(kv="fp16", cache="9600", spec="2", extra=["--deterministic"]),
    "int8_filled_det": dict(kv="int8", cache="9600", spec="2", extra=["--deterministic"]),
    "spec0":           dict(kv="fp16", cache="auto", spec="2"),   # native IQ needs spec>=2
}


def engine_args(ctx: int = 2048, prof: dict | None = None, prefill: int = 4096,
                reserve: str | None = None, batch=None) -> list[str]:
    """Build a launch. `reserve=None` OMITS `--vram-reserve-mib`, which is what the corrected
    profile requires: an explicit value (including 0) counts as given and bypasses the engine's
    1280 MiB WDDM floor, leaving 0 MiB free and making the GPU page (see CORRECTION-WDDM.md).
    Pass an explicit string only for a deliberate control arm."""
    prof = dict(prof or PROFILES["fp16_auto"])
    a = [
        "--pack", str(PACK),
        "--native", str(TRUNK),
        "--native-dense-gguf", str(TRUNK),
        "--ple-gguf", str(PLE),
        "--expert-profile", str(PROFILE),
        "--expert-cache", str(prof.get("cache", "auto")),
        "--prefill", str(prefill),
        "--max-context", str(ctx),
        "--kv", prof.get("kv", "fp16"),
        "--spec", str(prof.get("spec", "2")),
    ]
    if reserve is not None:
        a += ["--vram-reserve-mib", str(reserve)]
    if prof.get("mtp"):
        a += ["--mtp", str(MTP_RT), "--spec", "4", "--spec-min-p", "0.5"]
    if batch and int(batch) > 1:
        a += ["--batch", str(batch)]
    extra = prof.get("extra") or []
    a += list(extra)
    return a


ENGINE_STATS = {
    "prompt_n": r"prefill\s+(\d+) tokens in",
    "prefill_ms": r"prefill\s+\d+ tokens in ([\d.]+) ms",
    "decode_ms": r"decode\s+\d+ tokens in ([\d.]+) ms",
    "decode_tok_s": r"decode\s+\d+ tokens in [\d.]+ ms\s*->\s*([\d.]+) tok/s",
    "prefill_tok_s": r"prefill\s+\d+ tokens in [\d.]+ ms\s*->\s*([\d.]+) tok/s",
    "expert_slots": r"expert cache (\d+) slots",
    "vram_free_mib": r"\((\d+) MiB of VRAM free\)",
    "acceptance": r"drafts accepted (\d+) of (\d+)",
    "tokens_per_round": r"([\d.]+) tokens per round",
    "session_up": r"session is up",
}


def parse_engine(out: str) -> dict:
    import re
    d = {}
    for key, pat in ENGINE_STATS.items():
        m = re.search(pat, out, re.M)
        if not m:
            continue
        if key == "acceptance":
            d["drafts_accepted"] = int(m.group(1))
            d["drafts_offered"] = int(m.group(2))
            d["acceptance"] = (int(m.group(1)) / int(m.group(2))) if int(m.group(2)) else 0.0
        elif key in ("prefill_ms", "decode_ms", "decode_tok_s", "prefill_tok_s", "tokens_per_round"):
            d[key] = float(m.group(1))
        elif key == "session_up":
            d["session_up"] = True
        else:
            d[key] = int(m.group(1))
    m = re.search(r"^output\s*:\s*(.*)$", out, re.M)
    d["output_ids"] = [int(x) for x in m.group(1).split()] if m and m.group(1).strip() else []
    m = re.search(r"^prompt\s*:\s*(.*)$", out, re.M)
    d["prompt_ids"] = [int(x) for x in m.group(1).split()] if m and m.group(1).strip() else []
    return d


# ---------------------------------------------------------------------------------------
# runners
# ---------------------------------------------------------------------------------------
def _ids_text(ids) -> str:
    return ",".join(str(int(x)) for x in ids)


def write_tokens(ids, name: str) -> Path:
    p = WORK / name
    p.write_text(_ids_text(ids), encoding="utf-8")
    return p


def run_strata(ids, n_new: int = 1, ctx: int = 2048, prof: dict | str = "fp16_auto",
               dump_logits: Path | None = None, stride: int = 1, timeout: float = 1800,
               env_extra: dict | None = None, tag: str = "run", batch=None):
    """One shot `strata.exe generate` on the given token ids.

    Returns a dict: rc, out (raw stdout+stderr), ids (generated ids), stats (parsed), logits path,
    wall_s. The token list is written to a file so 64K-token prompts do not hit the Windows
    command-line limit.
    """
    if isinstance(prof, str):
        prof = PROFILES[prof]
    assert_lock_owner()
    tokfile = write_tokens(ids, f"{tag}.tokens.txt")
    cmd = [str(CAMPAIGN_ENGINE)] + engine_args(ctx=ctx, prof=prof, batch=batch)
    cmd += ["--tokens-file", str(tokfile), "--max-new", str(n_new)]
    if dump_logits is not None:
        cmd += ["--dump-logits", str(dump_logits), "--logits-stride", str(stride)]
    env = os.environ.copy()
    # the prompt path's CPU share changes prompt logits slightly; parity runs turn it off so the
    # prompt pass is the same pure-GPU arithmetic llama.cpp runs.
    env.setdefault("STRATA_PREFILL_CPU_SHARE", "0")
    if env_extra:
        env.update({k: str(v) for k, v in env_extra.items()})
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                       cwd=str(CAMPAIGN_ENGINE.parent), timeout=timeout, env=env)
    wall = time.time() - t0
    out = (p.stdout or "") + (p.stderr or "")
    stats = parse_engine(out)
    log_path = RAW / f"{tag}.log"
    log_path.write_text(out, encoding="utf-8")
    return {"rc": p.returncode, "out": out, "ids": stats.get("output_ids", []),
            "stats": stats, "logits": str(dump_logits) if dump_logits else None,
            "wall_s": wall, "log": str(log_path), "cmd": cmd}


def llama_env() -> dict:
    env = os.environ.copy()
    env["PATH"] = str(LLAMA_BIN) + os.pathsep + env.get("PATH", "")
    return env


def run_llama(ids, out_path: Path, n_new: int = 1, stride: int = 1, ctx: int | None = None,
              ngl: int = 99, fa: str = "auto", ctk: str = "f16", ctv: str = "f16",
              cpu_moe: bool = False, ncmoe: int = 0, moe_cache_mib: int = 0,
              timeout: float = 1800, tag: str = "llama", ngl_fallbacks=(36, 24, 16)):
    """Raw float32 logits from llama.cpp on the same token ids (parity_dump.exe).

    25.5 GB of weights cannot all sit in 16 GiB, and unlike the CLI this tool has no `--fit`.
    If the first layer count fails to allocate, retry with a smaller one so a GPU run is not
    lost to an avoidable OOM. The log names every attempt.
    """
    assert_lock_owner()
    tokfile = write_tokens(ids, f"{tag}.llama.tokens.txt")
    attempts = [ngl] + [x for x in ngl_fallbacks if x < ngl]
    log_path = RAW / f"{tag}.log"
    logs = []
    last = None
    for attempt, ng in enumerate(attempts):
        cmd = [str(PARITY_DUMP), "-m", str(SHARD1), "--tokens-file", str(tokfile),
               "--out", str(out_path), "-n", str(n_new), "--stride", str(stride),
               "-ngl", str(ng), "--fa", fa, "-ctk", ctk, "-ctv", ctv]
        if ctx:
            cmd += ["-c", str(ctx)]
        if cpu_moe:
            cmd.append("--cpu-moe")
            if moe_cache_mib > 0:
                cmd += ["--moe-cache-mib", str(moe_cache_mib)]
        if ncmoe:
            cmd += ["-ncmoe", str(ncmoe)]
        t0 = time.time()
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                               timeout=timeout, env=llama_env(), cwd=str(PARITY_DUMP.parent))
            out = (p.stdout or "") + (p.stderr or "")
            rc = p.returncode
        except subprocess.TimeoutExpired:
            out, rc = f"timeout after {timeout}s", 124
        wall = time.time() - t0
        logs.append(f"\n----- attempt {attempt}: ngl={ng} rc={rc} wall={wall:.1f}s -----\n{out}")
        gen = []
        for line in (p.stdout or "").splitlines() if rc != 124 else []:
            if line.startswith("tokens "):
                gen = [int(x) for x in line.split(" ", 1)[1].split(",") if x]
        last = {"rc": rc, "out": out, "ids": gen, "wall_s": wall,
                "logits": str(out_path), "log": str(log_path), "cmd": cmd,
                "ngl_used": ng, "attempts": attempt + 1}
        if rc == 0:
            break
        if not any(k in out.lower() for k in ("out of memory", "failed to allocate",
                                              "alloc", "cudamalloc", "oom")):
            break   # not a memory failure: retrying a smaller ngl would not help
        try:
            Path(out_path).unlink(missing_ok=True)
        except Exception:
            pass
    log_path.write_text("".join(logs), encoding="utf-8")
    return last


# ---------------------------------------------------------------------------------------
# logits file I/O + comparison
# ---------------------------------------------------------------------------------------
def read_logits(path) -> "np.ndarray":
    import numpy as np
    with open(path, "rb") as f:
        hdr = np.fromfile(f, dtype=np.int32, count=2)
        if hdr.size != 2:
            raise ValueError(f"{path}: short header")
        n_vocab, n_rows = int(hdr[0]), int(hdr[1])
        body = np.fromfile(f, dtype=np.float32, count=n_vocab * n_rows)
    if body.size != n_vocab * n_rows:
        raise ValueError(f"{path}: expected {n_vocab*n_rows} floats, got {body.size}")
    return body.reshape(n_rows, n_vocab)


def logsumexp32(x):
    import numpy as np
    m = x.max(axis=1, keepdims=True)
    return (m + np.log(np.exp(x - m, dtype=np.float32).sum(axis=1, keepdims=True,
                                                          dtype=np.float32))).astype(np.float32)


def compare_logits(a, b, chunk: int = 16) -> dict:
    """Per-position comparison of two (rows, vocab) logit matrices.

    Returns aggregate top-1/top-5 agreement, KL(a||b) and KL(b||a), abs-diff statistics and
    per-row arrays. Chunked so a 500-position dump does not allocate gigabytes.
    """
    import numpy as np
    if a.shape != b.shape:
        raise ValueError(f"shape mismatch: {a.shape} vs {b.shape}")
    n_rows = a.shape[0]
    top1 = np.zeros(n_rows, dtype=np.int32)
    top1_agree = np.zeros(n_rows, dtype=bool)
    top5_agree = np.zeros(n_rows, dtype=bool)
    kl_ab = np.zeros(n_rows, dtype=np.float64)
    kl_ba = np.zeros(n_rows, dtype=np.float64)
    max_abs = np.zeros(n_rows, dtype=np.float32)
    mean_abs = np.zeros(n_rows, dtype=np.float32)
    top1_prob = np.zeros(n_rows, dtype=np.float32)

    for s in range(0, n_rows, chunk):
        e = min(n_rows, s + chunk)
        xa = a[s:e]
        xb = b[s:e]
        ia = xa.argmax(axis=1)
        ib = xb.argmax(axis=1)
        top1[s:e] = ia
        top1_agree[s:e] = ia == ib

        # top-5 sets overlap (the reference's 5 best tokens as a set)
        k = min(5, xa.shape[1])
        pa = np.argpartition(-xa, k - 1, axis=1)[:, :k]
        pb = np.argpartition(-xb, k - 1, axis=1)[:, :k]
        for r in range(e - s):
            top5_agree[s + r] = len(set(pa[r].tolist()) & set(pb[r].tolist())) / k

        la = (xa - logsumexp32(xa)).astype(np.float32)
        lb = (xb - logsumexp32(xb)).astype(np.float32)
        kl_ab[s:e] = (np.exp(la, dtype=np.float32) * (la - lb)).sum(axis=1, dtype=np.float64)
        kl_ba[s:e] = (np.exp(lb, dtype=np.float32) * (lb - la)).sum(axis=1, dtype=np.float64)
        d = np.abs(xa - xb)
        max_abs[s:e] = d.max(axis=1)
        mean_abs[s:e] = d.mean(axis=1)
        top1_prob[s:e] = np.exp(la[np.arange(e - s), ia], dtype=np.float32)

    first_div = int(np.argmax(~top1_agree)) if not top1_agree.all() else None
    return {
        "n_rows": int(n_rows),
        "n_vocab": int(a.shape[1]),
        "top1_agree": float(top1_agree.mean()),
        "top5_overlap_mean": float(top5_agree.mean()),
        "top1_disagreements": int((~top1_agree).sum()),
        "first_top1_divergence": first_div,
        "kl_ab_mean": float(kl_ab.mean()),
        "kl_ab_p95": float(np.percentile(kl_ab, 95)),
        "kl_ab_p99": float(np.percentile(kl_ab, 99)),
        "kl_ab_max": float(kl_ab.max()),
        "kl_ba_mean": float(kl_ba.mean()),
        "kl_sym_mean": float((kl_ab + kl_ba).mean() / 2),
        "max_abs_mean": float(max_abs.mean()),
        "max_abs_p95": float(np.percentile(max_abs, 95)),
        "max_abs_p99": float(np.percentile(max_abs, 99)),
        "max_abs_max": float(max_abs.max()),
        "mean_abs_mean": float(mean_abs.mean()),
        "top1_prob_mean": float(top1_prob.mean()),
        "per_row": {
            "top1_agree": top1_agree.tolist(),
            "kl_ab": [round(float(x), 6) for x in kl_ab],
            "max_abs": [round(float(x), 5) for x in max_abs],
        },
    }


def compare_tokens(a, b) -> dict:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return {"n_a": len(a), "n_b": len(b), "first_common": n,
            "identical_prefix": n == min(len(a), len(b)),
            "exact": a == b}


def save_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

"""Arm B parity: an MTP-drafted verify window must produce the SAME tokens as plain decode.

A speculative window is only sound if the accepted tokens are the ones greedy decode would have
emitted. The engine rejects a proposal the model would not have chosen, so with --deterministic
(greedy, every missed expert pinned to the GPU) the id sequence must be identical to the
no-drafter reference. Any divergence means the verifier accepted a token the argmax did not.

This is the Parity Law's bitwise branch for Arm B. It is a strong check: 64 tokens of novel prose
exercise ~40 landed drafts at tpr ~1.5, each one a chance to accept a wrong token.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

BENCH = Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench"))
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(BENCH / "swarm"))
sys.path.insert(0, str(BENCH / "swarm" / "phase2b"))
# prefer the vendored helpers that ship beside this script
sys.path.insert(0, str(Path(__file__).resolve().parent))

from gpulock import gpu                        # noqa: E402
from armA import ENGINE, RAW, gate             # noqa: E402
from armB import ARMS, build_args              # noqa: E402

IDS = BENCH / "work" / "p2b-parity-ids.txt"


def run(arm: str, ids: str, maxnew: int, ctx: int, rep: int) -> dict:
    spec, mtp, chain, mtp_max_t, suffix_off = ARMS[arm]
    args = build_args(ctx, spec, mtp, chain, mtp_max_t, suffix_off)
    args = ["--deterministic"] + args
    cmd = [str(ENGINE)] + args + ["--stats", "--tokens", ids, "--max-new", str(maxnew)]
    env = dict(os.environ)
    for k in list(env):
        if k.startswith("STRATA_"):
            env.pop(k)
    g = gate(f"bpar-{arm}")
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                       cwd=str(ENGINE.parent), env=env, timeout=2400)
    out = (p.stdout or "") + (p.stderr or "")
    (RAW / f"bpar-{arm}-r{rep}.txt").write_text(out, encoding="utf-8")
    m = re.search(r"^output\s*:\s*(.+)$", out, re.M)
    toks = [int(x) for x in m.group(1).split()] if m else []
    acc = re.search(r"drafts accepted (\d+) of (\d+)", out)
    return {"arm": arm, "rep": rep, "rc": p.returncode, "n": len(toks), "tokens": toks,
            "det": "deterministic mode ON" in out,
            "drafts": (int(acc.group(1)), int(acc.group(2))) if acc else None, **g}


def main() -> int:
    ids = IDS.read_text(encoding="utf-8").strip()
    arms = ["base", "mtp_k2", "mtp_k3", "mtp_k4", "mtp_k4_ch"]
    rows = []
    summary = {"rows": rows, "verdicts": {}}
    out = RAW / "armB-parity.json"
    with gpu("p2b-armB-parity", timeout_s=6 * 3600):
        for rep in range(3):
            for arm in arms:
                r = run(arm, ids, 64, 8192, rep)
                rows.append(r)
                print(f"  [bpar] r{rep} {arm:9s} rc={r['rc']} det={r['det']} n={r['n']} "
                      f"drafts={r['drafts']} head={r['tokens'][:6]}", flush=True)
                out.write_text(json.dumps(summary, indent=1), encoding="utf-8")

    ref = rows[0]["tokens"]
    print(f"\nbase: {len(ref)} tokens")
    for arm in arms:
        sel = [r for r in rows if r["arm"] == arm]
        match = sum(1 for r in sel if r["tokens"] == ref)
        div = None
        for r in sel:
            for i, (a, b) in enumerate(zip(r["tokens"], ref)):
                if a != b:
                    div = i if div is None else min(div, i)
                    break
        ok = match == len(sel)
        summary["verdicts"][arm] = {"identical": match, "reps": len(sel), "pass": ok,
                                    "first_divergence": div}
        print(f"  {arm:9s} {match}/{len(sel)} {'PASS' if ok else 'FAIL'} first_div={div}")
    out.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

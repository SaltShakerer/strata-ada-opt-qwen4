"""Paired task-level comparison of two delta/quality.py runs (same 24 tasks, same harness).

A raw pass count is not a quality verdict: the same engine scored 22/24 on one rep and
21/24 on the next in this very session. The comparison that means something is paired by
task across repeated reps, with an exact McNemar test on the discordant tasks and the tasks
both arms fail excluded from the informative set.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


def load(path: Path) -> dict[str, list[bool]]:
    d = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, list[bool]] = {}
    for r in d["results"]:
        out.setdefault(r["id"], []).append(bool(r["pass"]))
    return out


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n))


def main() -> int:
    a_path, b_path = Path(sys.argv[1]), Path(sys.argv[2])
    a, b = load(a_path), load(b_path)
    tasks = sorted(set(a) | set(b))

    print(f"A = {a_path.name}")
    print(f"B = {b_path.name}\n")
    print(f"{'task':28s} {'A':>7} {'B':>7}  {'delta':>7}")
    print("-" * 54)

    win_a = win_b = both = neither = 0
    for t in tasks:
        ra, rb = a.get(t, []), b.get(t, [])
        pa = sum(ra) / len(ra) if ra else 0.0
        pb = sum(rb) / len(rb) if rb else 0.0
        if pa > pb:
            win_a += 1
        elif pb > pa:
            win_b += 1
        elif pa == 1.0:
            both += 1
        else:
            neither += 1
        mark = "  A" if pa > pb else ("  B" if pb > pa else "")
        print(f"{t:28s} {pa:>7.2f} {pb:>7.2f}  {pa - pb:>+7.2f}{mark}")

    ta = sum(sum(v) for v in a.values())
    tb = sum(sum(v) for v in b.values())
    na = sum(len(v) for v in a.values())
    nb = sum(len(v) for v in b.values())
    print(f"\ntotals: A {ta}/{na} ({100*ta/na:.1f}%)  B {tb}/{nb} ({100*tb/nb:.1f}%)")
    print(f"per-task: A better {win_a}, B better {win_b}, "
          f"both solid {both}, both fail {neither}")
    p = mcnemar_exact(win_b, win_a)
    print(f"exact McNemar (b={win_b}, c={win_a}): p = {p:.4f}")
    informative = win_a + win_b
    print(f"informative tasks: {informative} of {len(tasks)} "
          f"({neither} fail on both, {both} pass on both)")
    verdict = ("no detectable difference" if p > 0.05 else
               ("A better" if win_a > win_b else "B better"))
    print(f"VERDICT: {verdict}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

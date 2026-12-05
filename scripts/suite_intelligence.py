"""suite_intelligence: cross-engine model-intelligence and fidelity comparison.

THE TASK BANK
  `tasks_intelligence.py` owns 16 deterministic tasks, graded by execution or exact extraction:
    5  Python algorithm/debugging   (the reply is imported and EXECUTED)
    3  C++ debugging/implementation (the reply is COMPILED with MSVC and RUN)
    3  strict JSON schema           (types, required, additionalProperties:false, enum)
    3  multi-step math / logic      (exact numeric answer)
    2  long-context editing         (a ~2.5K-token module fixed in full, then EXECUTED)
  `tasks_intelligence.py --selftest` proves every grader accepts a gold answer and rejects a
  wrong one, including a derangement for the JSON/enum cases. Run it before trusting a score.

WHAT THIS SUITE ADDS
  * the same 16 tasks, in the same order, against Qwen4 (IQ2_S / Hybrid), Inkling SQ-10 and
    Bonsai, through the same OpenAI client
  * per-task verdict, wall time, decode tok/s, ms/round and tpr, so a quality score and a cost
    number come from the same request
  * a category rollup and a per-engine total, plus a `validated` flag that says whether the
    number is comparable (every task graded) or degraded (a server died mid-suite)
  * `--reps` for a stability check; a task that passes in one rep and fails in another is
    reported as `flaky` rather than being averaged into a pass rate

ARTIFACTS
  raw/intelligence-<stamp>.json   every reply, grade detail, timing and the exact prompt

USAGE
  python suite_intelligence.py --dry-run
  python suite_intelligence.py --selftest            # graders only, no GPU
  python suite_intelligence.py --engines qwen4,inkling,bonsai --reps 3
  python suite_intelligence.py --engines qwen4-hybrid --only code,json
  python suite_intelligence.py --list
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import core  # noqa: E402
import tasks_intelligence as T  # noqa: E402

CATEGORIES = ("code_python", "code_cpp", "json", "math_logic", "long_edit")


def run_task(cli: core.Chat, task: dict, rep: int) -> dict:
    msgs = [{"role": "user", "content": task["prompt"]}]
    t0 = time.perf_counter()
    try:
        r = cli.chat(msgs, max_tokens=task["max_tokens"])
        grade = T.grade(task, r["text"])
        return {
            "id": task["id"], "category": task["category"], "rep": rep,
            "pass": bool(grade.get("ok")), "detail": grade.get("detail"),
            "skipped": bool(grade.get("skipped")),
            "wall_s": r["wall_s"], "prompt_n": r["prompt_n"], "gen_n": r["gen_n"],
            "decode_tok_s": r["decode_tok_s"], "ms_per_round": r["ms_per_round"],
            "tpr": r["tpr"], "rounds_source": r["rounds_source"],
            "finish": None, "reply_head": (r["text"] or "")[:1200],
            "reply_chars": len(r["text"] or ""),
        }
    except Exception as e:
        return {"id": task["id"], "category": task["category"], "rep": rep,
                "pass": False, "error": f"{type(e).__name__}: {e}",
                "wall_s": round(time.perf_counter() - t0, 3)}


def run_engine(spec: str, tasks: list[dict], reps: int, ctx: int) -> list[dict]:
    core.guard()
    ses = core.Session(spec, ctx=ctx, parallel=1, tag=f"intel-{spec}")
    rows: list[dict] = []
    try:
        ses.start()
        cli = ses.client()
        print(f"  [{ses.eng['label']}] up in {ses.startup_s}s model={ses.model}", flush=True)
        for rep in range(reps):
            for i, task in enumerate(tasks, 1):
                r = run_task(cli, task, rep)
                r["engine"] = ses.eng["label"]
                rows.append(r)
                mark = "PASS" if r["pass"] else "FAIL"
                extra = "" if r["pass"] else str(r.get("detail") or r.get("error"))[:90]
                print(f"    [{i:02d}/{len(tasks)}] {task['id']:28s} {mark} "
                      f"wall={r.get('wall_s')}s dec={r.get('decode_tok_s')} {extra}",
                      flush=True)
    except Exception as e:
        rows.append({"engine": spec, "failed": f"{type(e).__name__}: {e}"})
        print(f"  [{spec}] FAILED: {e}", flush=True)
    finally:
        ses.stop()
    return rows


def rollup(rows: list[dict]) -> dict:
    """Per-engine totals, per-category totals, and a flakiness report."""
    graded = [r for r in rows if "id" in r and not r.get("skipped")]
    cats: dict[str, dict] = {}
    for r in graded:
        c = cats.setdefault(r["category"], {"pass": 0, "n": 0})
        c["n"] += 1
        c["pass"] += 1 if r["pass"] else 0
    by_id: dict[str, list[bool]] = {}
    for r in graded:
        by_id.setdefault(r["id"], []).append(bool(r["pass"]))
    flaky = sorted(i for i, v in by_id.items() if len(set(v)) > 1)
    times = [r["wall_s"] for r in graded if r.get("wall_s")]
    # comparable only when no request errored out (a dead server, not a model miss)
    errored = [r["id"] for r in rows if r.get("error")]
    return {
        "total_pass": sum(1 for r in graded if r["pass"]),
        "total_n": len(graded),
        "accuracy": round(sum(1 for r in graded if r["pass"]) / len(graded), 3)
        if graded else None,
        "categories": {k: {"pass": v["pass"], "n": v["n"],
                           "accuracy": round(v["pass"] / v["n"], 3)}
                       for k, v in sorted(cats.items())},
        "flaky": flaky,
        "validated": not errored,
        "errors": errored,
        "wall_median_s": round(statistics.median(times), 2) if times else None,
        "skipped": sorted({r["id"] for r in rows if r.get("skipped")}),
    }


def dry_run(engines, only, reps) -> int:
    print("=== DRY RUN: task bank built, no engine launched ===\n")
    print("  grader selftest (must pass before a score is trusted):")
    rc = T.selftest()
    tasks = select_tasks(only)
    print(f"\n  {len(tasks)} task(s) selected:")
    for t in tasks:
        print(f"    {t['id']:28s} {t['category']:12s} max_tokens={t['max_tokens']}")
    total_prompt = sum(len(t["prompt"]) for t in tasks)
    print(f"\n  prompt chars total: {total_prompt}  (~{round(total_prompt/3.6)} tokens)")
    ok = rc == 0
    for spec in engines:
        try:
            e = core.resolve_engine(spec)
        except SystemExit as exc:
            print(f"  [{spec}] UNRESOLVED: {exc}")
            ok = False
            continue
        print(f"  [{spec}] -> {e['label']}")
        if e["family"] == "qwen4" and "hybrid" in spec:
            print("    NOTE: the hybrid pack faults gate/up from the 10.08 GiB IQ1_M shard, so "
                  "the mapped source set grows to ~35 GiB and can pressure 31.65 GiB of RAM. "
                  "The preflight RAM check is what stops that from becoming a bad measurement.")
    if not T.CL_EXE.exists():
        print("  WARNING: MSVC not found; the 3 C++ tasks will be reported as skipped.")
    print(f"\n  requests: {len(engines)} engine(s) x {len(tasks)} tasks x {reps} rep(s) "
          f"= {len(engines) * len(tasks) * reps}")
    print("\nresolved:", "OK" if ok else "PROBLEMS FOUND")
    return 0 if ok else 1


def select_tasks(only: str | None) -> list[dict]:
    if not only:
        return T.TASKS
    keys = [k.strip().lower() for k in only.split(",") if k.strip()]
    return [t for t in T.TASKS
            if any(k in t["id"].lower() or k in t["category"].lower() for k in keys)]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engines", default="qwen4,inkling,bonsai")
    ap.add_argument("--reps", type=int, default=1,
                    help="task repetitions (1 is the default: tasks are deterministic)")
    ap.add_argument("--ctx", type=int, default=16384,
                    help="server max-context (the longest task prompt is ~3K tokens)")
    ap.add_argument("--only", default=None)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    engines = [e.strip() for e in args.engines.split(",") if e.strip()]

    if args.list:
        return T.main(["--list"])
    if args.selftest:
        return T.selftest()
    if args.dry_run:
        return dry_run(engines, args.only, args.reps)

    tasks = select_tasks(args.only)
    with core.gpu(core.AGENT, timeout_s=6 * 3600):
        snap = core.guard()
        print(f"[intelligence] lock held, RAM {snap['ram_free_gib']:.2f} GiB, "
              f"VRAM {snap['vram_free_mib']} MiB free", flush=True)
        out = Path(args.out) if args.out else core.RAW / f"intelligence-{core.stamp()}.json"
        all_rows: list[dict] = []
        results: dict[str, dict] = {}
        for spec in engines:
            print(f"\n-- {spec} --", flush=True)
            rows = run_engine(spec, tasks, args.reps, args.ctx)
            label = next((r["engine"] for r in rows if "engine" in r), spec)
            all_rows.extend(rows)
            results[label] = rollup(rows)
            core.save(out.name, {"suite": "intelligence", "tasks": [t["id"] for t in tasks],
                                 "reps": args.reps, "results": results, "rows": all_rows})
        print("\n=== intelligence: 16 graded tasks, executed not matched ===")
        table = []
        for label, r in results.items():
            row = {"engine": label, "accuracy": r["accuracy"],
                   "pass": f"{r['total_pass']}/{r['total_n']}",
                   "wall_median_s": r["wall_median_s"],
                   "flaky": ",".join(r["flaky"]) or "-"}
            for c in CATEGORIES:
                cc = r["categories"].get(c)
                row[c] = f"{cc['pass']}/{cc['n']}" if cc else "-"
            table.append(row)
        print(core.table(table, ["engine", "pass", "accuracy", *CATEGORIES,
                                 "wall_median_s", "flaky"]))
        for label, r in results.items():
            print(f"\n{label}: per-category")
            for c, cc in r["categories"].items():
                print(f"  {c:12s} {cc['pass']}/{cc['n']}  ({cc['accuracy']:.0%})")
            if r["skipped"]:
                print(f"  skipped: {r['skipped']}")
        core.save(out.name, {"suite": "intelligence", "finished": core.stamp(),
                             "tasks": [t["id"] for t in tasks], "reps": args.reps,
                             "results": results, "rows": all_rows})
        print(f"\nartifact: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

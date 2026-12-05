"""suite_interactive: fair 3-way 6-turn agentic conversation, measured the same way everywhere.

THE QUESTION IT ANSWERS
  epsilon measured all three engines on COLD single prompts and concluded Qwen4 loses on
  aggregate throughput. What the user's agents actually do is hold a conversation: a stable
  prefix, one tool result appended per turn, and a cache that should be reused from turn 2 on.
  This suite runs the SAME six-turn transcript (conv.py) through Qwen4, Inkling SQ-10 and
  Bonsai on the SAME machine with the SAME HTTP client, and reports what a user feels:
  cold TTFT, warm TTFT, per-turn wall, decode tok/s, and how much prompt the server reused.

WHAT IS MEASURED (per turn, and aggregated per engine)
  prompt_n          occupied context the engine reports (never the target)
  cache_n           tokens the server did not re-prefill (prompt-cache reuse)
  ttft_ms           client-side first content token (SSE), so it is engine latency not wall
  wall_s            full request
  decode_tok_s      generated tokens / decode time
  ms_per_round      THE comparison number (prompt-invariant); tpr reported beside it
  vram_free_mib     recorded every turn, so a paging artifact is visible

DISCIPLINE
  * GPU lock held for the whole run; asserted before every engine launch.
  * free RAM >= 6 GiB checked before every run (core.preflight).
  * one engine resident at a time; each engine gets a fresh server and is force-stopped and
    verified dead before the next starts.
  * >= 3 reps by default, alternating engine order per rep so a thermal drift cannot favour
    whichever engine ran first. Median and worst case both reported.
  * a run with a dead engine, a 0 MiB VRAM reading, or a contaminated preflight is marked and
    excluded from the summary rather than averaged in.

USAGE
  python suite_interactive.py --dry-run                     # resolve + print commands, no GPU
  python suite_interactive.py --engines qwen4,inkling,bonsai
  python suite_interactive.py --engines qwen4 --reps 2 --max-tokens 192
  python suite_interactive.py --report raw/interactive-<stamp>.json   # summarise an artifact
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import conv  # noqa: E402
import core  # noqa: E402

TURNS = 6
GEN_TOKENS = 160


def run_engine_session(spec: str, ctx: int, gen: int, rep: int, tag: str) -> dict:
    """One full 6-turn conversation against one engine, one server lifetime."""
    core.guard()                               # lock + no foreign engine + RAM
    ses = core.Session(spec, ctx=ctx, parallel=1, tag=f"{tag}-r{rep}")
    rec = {"engine": spec, "label": ses.eng["label"], "family": ses.eng["family"],
           "rep": rep, "ctx": ctx, "gen_tokens": gen, "turns": [], "clean": False}
    try:
        t_start = time.time()
        ses.start()
        rec["startup_s"] = ses.startup_s
        rec["model_id"] = ses.model
        cli = ses.client()
        rec["vram_before"] = core.vram_free_mib()
        rec["metrics_before"] = core.metrics(ses.root)

        prompts = conv.turn_messages()
        prev_cache = 0
        for i, msgs in enumerate(prompts, 1):
            r = cli.chat(msgs, max_tokens=gen)
            row = {
                "turn": i, "label": conv.TURNS[i - 1]["label"],
                "prompt_n": r["prompt_n"], "gen_n": r["gen_n"],
                "cache_n": r["cache_n"],
                "cache_reused_pct": (round(100.0 * r["cache_n"] / r["prompt_n"], 1)
                                     if r["prompt_n"] else None),
                "cache_new": (r["cache_n"] - prev_cache) if r["cache_n"] else None,
                "ttft_ms": round(r["ttft_s"] * 1000) if r["ttft_s"] is not None else None,
                "wall_s": r["wall_s"], "prompt_ms": r["prompt_ms"],
                "decode_ms": r["decode_ms"], "decode_tok_s": r["decode_tok_s"],
                "prefill_tok_s": r["prefill_tok_s"],
                "ms_per_round": r["ms_per_round"], "tpr": r["tpr"],
                "rounds": r["rounds"], "rounds_source": r["rounds_source"],
                "vram_free_mib": core.vram_free_mib(),
                "text_head": (r["text"] or "")[:160].replace("\n", " "),
            }
            prev_cache = r["cache_n"]
            rec["turns"].append(row)
            print(f"  {rec['label']:16s} r{rep} t{i} prompt={row['prompt_n']:>6} "
                  f"cache={row['cache_n']:>6} ttft={row['ttft_ms']} "
                  f"dec={row['decode_tok_s']} ms/rnd={row['ms_per_round']} "
                  f"tpr={row['tpr']} vram={row['vram_free_mib']}", flush=True)

        rec["metrics_after"] = core.metrics(ses.root)
        rec["session_s"] = round(time.time() - t_start, 2)
        rec["clean"] = all(t["prompt_n"] > 0 for t in rec["turns"])
        if any(t["vram_free_mib"] == 0 for t in rec["turns"]):
            rec["clean"] = False
            rec["contaminated"] = "0 MiB VRAM free during the session (paging artifact)"
        rec["summary"] = summarise_session(rec["turns"])
    except Exception as e:
        rec["failed"] = f"{type(e).__name__}: {e}"
        print(f"  {spec} r{rep} FAILED: {rec['failed']}", flush=True)
    finally:
        ses.stop()
        time.sleep(1.0)
        alive = core.foreign_engine_pids()
        rec["engines_after_stop"] = alive
        if alive:
            rec["clean"] = False
            rec["contaminated"] = f"engine still alive after stop: {alive}"
    return rec


def summarise_session(turns: list[dict]) -> dict:
    if not turns:
        return {}
    cold = turns[0]
    warm = turns[1:]
    med = lambda k: (round(statistics.median([t[k] for t in warm if t[k] is not None]), 3)
                     if any(t[k] is not None for t in warm) else None)
    wc = lambda k: (min(t[k] for t in warm if t[k] is not None)
                    if any(t[k] is not None for t in warm) else None)
    return {
        "cold_ttft_ms": cold["ttft_ms"],
        "warm_ttft_median_ms": med("ttft_ms"),
        "warm_ttft_worst_ms": wc("ttft_ms"),
        "warm_wall_median_s": med("wall_s"),
        "decode_median": med("decode_tok_s"),
        "decode_worst": wc("decode_tok_s"),
        "ms_per_round_median": med("ms_per_round"),
        "ms_per_round_worst": (max(t["ms_per_round"] for t in warm
                                   if t["ms_per_round"] is not None)
                               if any(t["ms_per_round"] is not None for t in warm) else None),
        "tpr_median": med("tpr"),
        "final_prompt_n": turns[-1]["prompt_n"],
        "reuse_last_turn_pct": turns[-1]["cache_reused_pct"],
        "total_wall_s": round(sum(t["wall_s"] for t in turns), 2),
        "vram_free_min": min(t["vram_free_mib"] for t in turns
                             if t["vram_free_mib"] is not None) if any(
            t["vram_free_mib"] is not None for t in turns) else None,
    }


def summarise_engines(runs: list[dict]) -> list[dict]:
    by_label: dict[str, list[dict]] = {}
    for r in runs:
        by_label.setdefault(r["label"], []).append(r)
    out = []
    for label, rs in by_label.items():
        clean = [r for r in rs if r.get("clean") and "summary" in r]
        row = {"engine": label, "runs": len(rs), "clean_runs": len(clean)}
        if not clean:
            row["status"] = "no clean run"
            out.append(row)
            continue
        for k in ("cold_ttft_ms", "warm_ttft_median_ms", "warm_ttft_worst_ms",
                  "warm_wall_median_s", "decode_median", "decode_worst",
                  "ms_per_round_median", "ms_per_round_worst", "tpr_median",
                  "final_prompt_n", "reuse_last_turn_pct", "total_wall_s",
                  "vram_free_min"):
            vals = [r["summary"][k] for r in clean if r["summary"].get(k) is not None]
            row[k] = round(statistics.median(vals), 3) if vals else None
            row[k + "_worst"] = (min(vals) if k.startswith(("decode", "reuse"))
                                 else max(vals)) if vals else None
        row["status"] = "ok" if len(clean) >= core.MIN_REPS else f"only {len(clean)} clean reps"
        out.append(row)
    return out


def dry_run(engines: list[str], ctx: int, gen: int) -> int:
    print("=== DRY RUN: no engine launched, no GPU used ===\n")
    print(f"conversation: {len(conv.turn_messages())} turns, gen max_tokens={gen}")
    for r in conv.estimate():
        print(f"  turn {r['turn']}  {r['label']:34s} est prompt {r['est_tokens']:>6} tokens")
    print()
    snap = core.preflight(require_lock=False)
    print(f"preflight (informational, lock not required for dry run):")
    print(f"  free RAM   : {snap['ram_free_gib']:.2f} GiB  (min {core.MIN_FREE_RAM_GIB})")
    print(f"  free VRAM  : {snap['vram_free_mib']} MiB")
    print(f"  lock       : {core.LOCK}  -> {'free' if not snap['lock'] else snap['lock']}")
    print(f"  engines    : {snap['engines_alive'] or 'none alive'}")
    print(f"  blockers   : {snap['problems'] or 'none'}\n")

    ok = True
    for spec in engines:
        try:
            e = core.resolve_engine(spec)
        except SystemExit as exc:
            print(f"[{spec}] UNRESOLVED: {exc}")
            ok = False
            continue
        print(f"[{spec}] -> {e['label']}  ({e['family']}/{e['kind']})")
        required = []
        if e["family"] == "qwen4":
            required = [("pack", e["pack"]), ("trunk", e["trunk"]), ("ple-gguf", e["ple"]),
                        ("expert-profile", e["profile"]), ("tokenizer", e["tokenizer"]),
                        ("engine", e["exe"]), ("control server", core.CONTROL_SERVER)]
        elif e["family"] == "inkling":
            required = [("engine", e["exe"]), ("model", e["model"]),
                        ("tokenizer", e["tokenizer"]), ("control server", core.CONTROL_SERVER)]
        else:
            required = [("engine", e["exe"]), ("model", e["model"])]
        for name, path in required:
            exists = Path(path).exists()
            ok = ok and exists
            size = ""
            p = Path(path)
            if exists and p.is_file():
                size = f"  {p.stat().st_size / (1024 ** 3):.2f} GiB"
            print(f"    {'OK ' if exists else 'MISSING':8s} {name:16s} {p}{size}")
        cmd = preview_command(spec, ctx, gen)
        print(f"    launch: {cmd}\n")
    print("resolved:", "OK" if ok else "PROBLEMS FOUND")
    return 0 if ok else 1


def preview_command(spec: str, ctx: int, gen: int) -> str:
    """The exact command a real run would execute, without executing it."""
    ses = core.Session(spec, ctx=ctx, parallel=1, tag="dryrun")
    e = ses.eng
    if e["kind"] == "ninfer":
        lanes = 1
        return " ".join([str(e["exe"]), str(e["model"]), "--host 127.0.0.1",
                         f"--port {ses.port}", f"--model-id {core.NINFER_MODEL_ID}",
                         f"--max-context {ctx}", f"--kv-capacity {ctx * lanes}",
                         "--kv-dtype rk4v4-e8", f"--max-concurrency {lanes}",
                         "--prefill-chunk 3072", "--spec mtp --draft-tokens 3",
                         "--lm-head-draft", "--auto-system-cache-breakpoint",
                         "--host-kv-mib 4096"])
    cfg = ses._qwen4_cfg() if e["family"] == "qwen4" else ses._inkling_cfg()
    body = " ".join(cfg["args"])
    engine = f"{cfg['exe']} {body}"
    return (f"{core.PY} -m serve.server --engine strata --config <{ses.tag}.cfg.json> "
            f"--host 127.0.0.1 --port {ses.port} --no-api-key   "
            f"[engine: {engine}]")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engines", default="qwen4,inkling,bonsai")
    ap.add_argument("--ctx", type=int, default=32768,
                    help="server max-context (must cover the 8K transcript with room)")
    ap.add_argument("--reps", type=int, default=core.MIN_REPS)
    ap.add_argument("--max-tokens", type=int, default=GEN_TOKENS)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", default=None, help="summarise an existing artifact instead")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    engines = [e.strip() for e in args.engines.split(",") if e.strip()]

    if args.report:
        art = json.loads(Path(args.report).read_text(encoding="utf-8"))
        print_table(art["engines"])
        return 0
    if args.dry_run:
        return dry_run(engines, args.ctx, args.max_tokens)

    if args.reps < core.MIN_REPS:
        print(f"NOTE: --reps {args.reps} is below the campaign minimum of {core.MIN_REPS}; "
              f"rows will be marked 'insufficient reps'.", flush=True)

    with core.gpu(core.AGENT, timeout_s=6 * 3600):
        snap = core.guard()
        print(f"[interactive] lock held, RAM {snap['ram_free_gib']:.2f} GiB, "
              f"VRAM {snap['vram_free_mib']} MiB free", flush=True)
        runs: list[dict] = []
        out = Path(args.out) if args.out else core.RAW / f"interactive-{core.stamp()}.json"
        for rep in range(args.reps):
            order = engines if rep % 2 == 0 else list(reversed(engines))
            print(f"\n-- rep {rep} order: {order} --", flush=True)
            for spec in order:
                rec = run_engine_session(spec, args.ctx, args.max_tokens, rep, "inter")
                rec["preflight_after"] = core.preflight(require_lock=False)
                runs.append(rec)
                core.save(out.name, {"suite": "interactive", "started": core.stamp(),
                                     "conversation": "conv.py 6-turn agentic",
                                     "runs": runs,
                                     "engines": summarise_engines(runs)})
        table = summarise_engines(runs)
        art = {"suite": "interactive", "finished": core.stamp(),
               "ctx": args.ctx, "gen_tokens": args.max_tokens, "reps": args.reps,
               "engines": table, "runs": runs}
        core.save(out.name, art)
        print("\n=== interactive: 6-turn agentic, same transcript on every engine ===")
        print_table(table)
        print(f"\nartifact: {out}")
    return 0


def print_table(rows: list[dict]) -> None:
    cols = ["engine", "status", "cold_ttft_ms", "warm_ttft_median_ms", "decode_median",
            "ms_per_round_median", "tpr_median", "final_prompt_n", "reuse_last_turn_pct",
            "total_wall_s", "vram_free_min"]
    print(core.table(rows, cols))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

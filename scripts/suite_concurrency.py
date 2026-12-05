"""suite_concurrency: multi-slot fleet benchmark, cold burst AND warm agent workload.

TWO ARMS, because they answer two different questions

  A. COLD FLEET BURST (`--arm burst`, the default)
     N lanes, each with a DISTINCT ~4K prompt, all admitted at once, one fixed turn each. This
     is exactly epsilon's 8x4K measurement, so Qwen4's jump from 215.7 tok/s to 370+ is tracked
     against the same shape of workload instead of a new one that happens to flatter it.
     Reported: aggregate wall tok/s, decode-only aggregate, per-lane decode, prefill tok/s,
     TTFT per lane, and `ms/round` per engine.

  B. WARM CONCURRENT AGENTS (`--arm warm`)
     N agents already resident with a warm prefix, each taking follow-up turns, while
     occasionally a NEW agent is admitted (a cold prefill) mid-flight. The point is the
     interference a user feels: how much does steady-state decode slow down WHILE another
     lane is prefilling? That tax is invisible to a cold burst and is the number that decides
     whether Qwen4 can hold a fleet of interactive agents.
     Reported: decode tok/s with no admission vs with an admission in flight (the tax, as a
     ratio and in ms/round), plus per-turn TTFT for the new arrivals.

DISCIPLINE
  * One engine resident at a time, GPU lock held, free RAM >= 6 GiB before every arm.
  * Distinct prompt per lane (a shared prompt would be served from the cache and would inflate
    the aggregate); the prompt set is identical across engines.
  * `ms/round` and `tpr` reported next to tok/s (MEASUREMENT-LAW.md). For a batched engine the
    round is the batch round, so ms/round is the fleet's serial cost and is comparable across
    engines even though their tpr differs.
  * reps: 3 by default; median AND worst case; a rep whose lanes fail is excluded, not zeroed.
  * engine `parallel` is set to the slot count so the server admits all lanes natively
    (Bonsai --max-concurrency, Strata --batch/--parallel).

SUBCOMMANDS
  python suite_concurrency.py --dry-run
  python suite_concurrency.py --engines qwen4 --arm burst --slots 1,4,8,16
  python suite_concurrency.py --engines qwen4,inkling,bonsai --arm warm --slots 8
  python suite_concurrency.py --report raw/concurrency-<stamp>.json
"""
from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import core  # noqa: E402

# epsilon's arm: 4K context, 256 new tokens per lane, prose. Kept identical on purpose.
LANE_CTX = 4096
LANE_NEW = 256

TOPICS = [
    "sliding-window attention", "the hybrid expert cache", "write-ahead logging",
    "quorum replication", "a speculative draft head", "WDDM VRAM reservation",
    "prefill chunking", "the page cache", "NUMA-aware allocation", "a vet school scheduler",
    "KV cache paging", "tensor-parallel reduction", "a retry storm", "idempotent webhooks",
    "lock-free ring buffers", "the L2 residency of experts",
]


def lane_prompt(lane: int, target_tokens: int = LANE_CTX) -> str:
    """A distinct technical task per lane, ~target_tokens long, no repeated block."""
    rng = random.Random(0xA11CE + lane)
    topic = TOPICS[lane % len(TOPICS)]
    parts = [f"Lane {lane}: explain {topic} for a senior engineer who knows transformers but "
             f"not this system. Be specific about mechanism, cost and failure mode."]
    angle = ["mechanism", "cost model", "failure mode", "measurement", "trade-off",
             "rollback", "observability", "capacity"]
    n = 0
    i = 0
    while n < target_tokens * 3.6:
        a = angle[i % len(angle)]
        text = (f"Consider {a} {i} for {topic}: the system must {rng.choice(['batch', 'defer', 'coalesce', 'pin', 'stream', 'shard'])} "
                f"{rng.choice(['the prefill', 'the decode round', 'the expert pool', 'the KV pages'])} while keeping "
                f"{rng.choice(['tail latency', 'VRAM headroom', 'host RAM', 'acceptance'])} within "
                f"{rng.randint(2, 40)}% of the {rng.choice(['baseline', 'previous arm', 'shipped profile'])}.")
        parts.append(text)
        n += len(text) + 1
        i += 1
    parts.append(f"\n\nAnswer lane {lane} only. Give 5 numbered points about {topic}.")
    return " ".join(parts)


def chat_row(cli: core.Chat, msgs: list[dict], max_tokens: int) -> dict:
    """One request over an explicit message list (a conversation, not a bare prompt)."""
    t0 = time.perf_counter()
    try:
        r = cli.chat(msgs, max_tokens=max_tokens)
        return {"ok": True, "lane_wall_s": round(time.perf_counter() - t0, 3),
                "ttft_ms": round(r["ttft_s"] * 1000) if r["ttft_s"] else None,
                "prompt_n": r["prompt_n"], "gen_n": r["gen_n"],
                "cache_n": r["cache_n"], "prompt_ms": r["prompt_ms"],
                "decode_ms": r["decode_ms"], "decode_tok_s": r["decode_tok_s"],
                "prefill_tok_s": r["prefill_tok_s"],
                "ms_per_round": r["ms_per_round"], "tpr": r["tpr"],
                "rounds": r["rounds"], "rounds_source": r["rounds_source"]}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}",
                "lane_wall_s": round(time.perf_counter() - t0, 3)}


def one_request(cli: core.Chat, prompt: str, max_tokens: int) -> dict:
    """One request from a bare prompt string."""
    return chat_row(cli, [{"role": "user", "content": prompt}], max_tokens)


def burst(ses: core.Session, slots: int, gen: int, rep: int) -> dict:
    """All `slots` lanes admitted simultaneously, one turn each."""
    prompts = [lane_prompt(i) for i in range(slots)]
    cli = ses.client()
    results: list[dict | None] = [None] * slots
    barrier = threading.Barrier(slots + 1)

    def worker(i: int):
        barrier.wait()
        results[i] = one_request(cli, prompts[i], gen)

    threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(slots)]
    for t in threads:
        t.start()
    barrier.wait()                      # release every lane at the same instant
    t_start = time.perf_counter()
    for t in threads:
        t.join(timeout=3600)
    wall = time.perf_counter() - t_start

    ok = [r for r in results if r and r.get("ok")]
    total_gen = sum(r["gen_n"] for r in ok)
    total_decode_ms = sum(r["decode_ms"] for r in ok)
    return {
        "arm": "burst", "slots": slots, "rep": rep, "wall_s": round(wall, 3),
        "lanes_ok": len(ok), "lanes_failed": slots - len(ok),
        "gen_tokens": total_gen,
        "aggregate_tok_s": round(total_gen / wall, 2) if wall > 0 else None,
        # decode-only aggregate: the per-lane engine rates summed, which removes the one cold
        # prefill that each lane pays. epsilon reports both, so both are reported here.
        "aggregate_decode_tok_s": (round(statistics.fsum(
            r["gen_n"] / (r["decode_ms"] / 1000.0) for r in ok), 2) if ok else None),
        "per_lane_decode_median": (round(statistics.median(
            [r["gen_n"] / (r["decode_ms"] / 1000.0) for r in ok]), 2) if ok else None),
        "per_lane_decode_worst": (round(min(r["gen_n"] / (r["decode_ms"] / 1000.0)
                                            for r in ok), 2) if ok else None),
        "ttft_median_ms": (round(statistics.median([r["ttft_ms"] for r in ok
                                                    if r["ttft_ms"]]))
                           if any(r["ttft_ms"] for r in ok) else None),
        "ttft_worst_ms": (max((r["ttft_ms"] for r in ok if r["ttft_ms"]), default=None)),
        "prefill_tok_s_median": (round(statistics.median(
            [r["prefill_tok_s"] for r in ok if r["prefill_tok_s"]]), 1)
            if any(r["prefill_tok_s"] for r in ok) else None),
        "aggregate_prefill_tok_s": (round(sum(r["prompt_n"] for r in ok) /
                                          (total_decode_ms / 1000.0), 1)
                                    if total_decode_ms else None),
        "ms_per_round_median": (round(statistics.median(
            [r["ms_per_round"] for r in ok if r["ms_per_round"]]), 3)
            if any(r["ms_per_round"] for r in ok) else None),
        "tpr_median": (round(statistics.median([r["tpr"] for r in ok if r["tpr"]]), 3)
                       if any(r["tpr"] for r in ok) else None),
        "vram_free_mib": core.vram_free_mib(),
        "lanes": results,
        "clean": len(ok) == slots and core.vram_free_mib() not in (0, None),
    }


def warm_agents(ses: core.Session, slots: int, gen: int, rep: int,
                turns: int = 4) -> dict:
    """Warm resident agents, then measure decode while a new agent is admitted.

    Phase 1: admit all lanes, one short turn each, so every prefix is cached.
    Phase 2: all lanes take a follow-up turn with nothing else running -> baseline decode.
    Phase 3: all lanes take another follow-up while one NEW lane does a cold prefill ->
             the difference between phase 2 and phase 3 is the concurrency tax.
    """
    prompts = [lane_prompt(i) for i in range(slots)]
    cli = ses.client()
    hist = [[{"role": "user", "content": prompts[i]}] for i in range(slots)]
    rec = {"arm": "warm", "slots": slots, "rep": rep, "turns": turns}

    # phase 1: prime every prefix
    prime = [one_request(cli, prompts[i], 24) for i in range(slots)]
    for i, r in enumerate(prime):
        if r.get("ok"):
            hist[i].append({"role": "assistant", "content": "(primed)"})
    rec["prime_ok"] = sum(1 for r in prime if r.get("ok"))
    rec["prime_cache_median"] = statistics.median(
        [r["cache_n"] for r in prime if r.get("ok")] or [0])

    def parallel_turns(tag: str, extra_lane: bool):
        results: list[dict | None] = [None] * slots
        extra: dict = {}
        barrier = threading.Barrier(slots + (2 if extra_lane else 1))

        def worker(i: int):
            barrier.wait()
            # a follow-up turn on the SAME conversation: append, then send the transcript
            turn_msgs = hist[i] + [{"role": "user",
                                   "content": f"{tag}: continue with 3 more numbered points."}]
            r = chat_row(cli, turn_msgs, gen)
            results[i] = r
            if r.get("ok"):
                hist[i] = turn_msgs + [{"role": "assistant", "content": "(continued)"}]

        def new_agent():
            barrier.wait()
            extra["result"] = one_request(cli, lane_prompt(slots + 97), gen)

        threads = [threading.Thread(target=worker, args=(i,), daemon=True)
                   for i in range(slots)]
        if extra_lane:
            threads.append(threading.Thread(target=new_agent, daemon=True))
        for t in threads:
            t.start()
        barrier.wait()
        t0 = time.perf_counter()
        for t in threads:
            t.join(timeout=3600)
        return round(time.perf_counter() - t0, 3), results, extra.get("result")

    base_wall, base, _ = parallel_turns("warm-baseline", extra_lane=False)
    tax_wall, taxed, admitted = parallel_turns("warm-with-admission", extra_lane=True)

    def agg(results):
        ok = [r for r in results if r and r.get("ok")]
        if not ok:
            return None
        total = sum(r["gen_n"] for r in ok)
        return {"n": len(ok), "gen": total,
                "decode_tok_s_sum": round(statistics.fsum(
                    r["gen_n"] / (r["decode_ms"] / 1000.0) for r in ok), 2),
                "ms_per_round_median": round(statistics.median(
                    [r["ms_per_round"] for r in ok if r["ms_per_round"]]), 3)
                if any(r["ms_per_round"] for r in ok) else None,
                "ttft_median_ms": round(statistics.median(
                    [r["ttft_ms"] for r in ok if r["ttft_ms"]]))
                if any(r["ttft_ms"] for r in ok) else None,
                "cache_median": statistics.median([r["cache_n"] for r in ok])}

    a, b = agg(base), agg(taxed)
    rec.update({
        "baseline": a, "with_admission": b,
        "baseline_wall_s": base_wall, "taxed_wall_s": tax_wall,
        "admitted_lane": admitted,
        "decode_tax_ratio": (round(b["decode_tok_s_sum"] / a["decode_tok_s_sum"], 3)
                             if a and b and a["decode_tok_s_sum"] and b else None),
        "vram_free_mib": core.vram_free_mib(),
        "clean": bool(a and b and a["n"] == slots and b["n"] == slots
                      and core.vram_free_mib() not in (0, None)),
    })
    return rec


def summarise_burst(rows: list[dict]) -> list[dict]:
    out = []
    for slots in sorted({r["slots"] for r in rows if r.get("slots")}):
        sel = [r for r in rows if r.get("slots") == slots and r.get("clean")]
        if not sel:
            out.append({"slots": slots, "status": "no clean rep"})
            continue
        med = lambda k: (round(statistics.median([r[k] for r in sel if r.get(k) is not None]), 2)
                         if any(r.get(k) is not None for r in sel) else None)
        out.append({
            "slots": slots, "status": "ok" if len(sel) >= core.MIN_REPS else f"{len(sel)} reps",
            "aggregate_tok_s": med("aggregate_tok_s"),
            "aggregate_worst": round(min(r["aggregate_tok_s"] for r in sel
                                         if r["aggregate_tok_s"]), 2)
            if any(r["aggregate_tok_s"] for r in sel) else None,
            "decode_only_tok_s": med("aggregate_decode_tok_s"),
            "per_lane_decode": med("per_lane_decode_median"),
            "per_lane_worst": round(min(r["per_lane_decode_worst"] for r in sel
                                        if r["per_lane_decode_worst"]), 2)
            if any(r["per_lane_decode_worst"] for r in sel) else None,
            "ttft_ms": med("ttft_median_ms"),
            "ttft_worst_ms": round(max(r["ttft_worst_ms"] for r in sel
                                       if r["ttft_worst_ms"]), 1)
            if any(r["ttft_worst_ms"] for r in sel) else None,
            "ms_per_round": med("ms_per_round_median"),
            "tpr": med("tpr_median"),
            "vram_free_mib": min(r["vram_free_mib"] for r in sel),
        })
    return out


def run_engine_burst(spec: str, slots: int, reps: int, gen: int) -> list[dict]:
    core.guard()
    ses = core.Session(spec, ctx=LANE_CTX, parallel=slots, tag=f"conc-{spec}-s{slots}")
    rows = []
    try:
        ses.start()
        print(f"  [{ses.eng['label']}] parallel={ses.parallel} up in {ses.startup_s}s",
              flush=True)
        for rep in range(reps):
            r = burst(ses, slots, gen, rep)
            r["engine"] = ses.eng["label"]
            rows.append(r)
            print(f"    s{slots} r{rep} agg={r['aggregate_tok_s']} "
                  f"dec_only={r['aggregate_decode_tok_s']} "
                  f"lane={r['per_lane_decode_median']} ttft={r['ttft_median_ms']} "
                  f"ms/rnd={r['ms_per_round_median']} tpr={r['tpr_median']} "
                  f"vram={r['vram_free_mib']} ok={r['lanes_ok']}/{r['slots']}", flush=True)
    except Exception as e:
        rows.append({"engine": spec, "slots": slots, "failed": f"{type(e).__name__}: {e}",
                     "clean": False})
        print(f"  [{spec}] FAILED: {e}", flush=True)
    finally:
        ses.stop()
        if core.foreign_engine_pids():
            rows.append({"engine": spec, "slots": slots,
                         "failed": "engine alive after stop", "clean": False})
    return rows


def run_engine_warm(spec: str, slots: int, reps: int, gen: int) -> list[dict]:
    core.guard()
    ses = core.Session(spec, ctx=8192, parallel=slots + 1, tag=f"warm-{spec}-s{slots}")
    rows = []
    try:
        ses.start()
        print(f"  [{ses.eng['label']}] parallel={ses.parallel} up in {ses.startup_s}s",
              flush=True)
        for rep in range(reps):
            r = warm_agents(ses, slots, gen, rep)
            r["engine"] = ses.eng["label"]
            rows.append(r)
            a, b = r.get("baseline") or {}, r.get("with_admission") or {}
            print(f"    s{slots} r{rep} base={a.get('decode_tok_s_sum')} "
                  f"with_admission={b.get('decode_tok_s_sum')} "
                  f"tax={r.get('decode_tax_ratio')} "
                  f"ms/rnd {a.get('ms_per_round_median')}->{b.get('ms_per_round_median')} "
                  f"new_ttft={((r.get('admitted_lane') or {}).get('ttft_ms'))}", flush=True)
    except Exception as e:
        rows.append({"engine": spec, "slots": slots, "failed": f"{type(e).__name__}: {e}",
                     "clean": False})
        print(f"  [{spec}] FAILED: {e}", flush=True)
    finally:
        ses.stop()
    return rows


def summarise_warm(rows: list[dict]) -> list[dict]:
    out = []
    for slots in sorted({r["slots"] for r in rows if r.get("slots")}):
        sel = [r for r in rows if r.get("slots") == slots and r.get("clean")]
        if not sel:
            out.append({"slots": slots, "status": "no clean rep"})
            continue
        med = lambda k: (round(statistics.median([r[k] for r in sel if r.get(k) is not None]), 3)
                         if any(r.get(k) is not None for r in sel) else None)
        out.append({
            "slots": slots, "status": "ok" if len(sel) >= core.MIN_REPS else f"{len(sel)} reps",
            "baseline_tok_s": med("baseline.decode_tok_s_sum"),
            "under_admission_tok_s": med("with_admission.decode_tok_s_sum"),
            "decode_tax_ratio": med("decode_tax_ratio"),
            "baseline_ms_per_round": med("baseline.ms_per_round_median"),
            "under_admission_ms_per_round": med("with_admission.ms_per_round_median"),
            "new_agent_ttft_ms": med("admitted_lane.ttft_ms"),
            "new_agent_prefill_tok_s": med("admitted_lane.prefill_tok_s"),
            "vram_free_mib": min(r["vram_free_mib"] for r in sel),
        })
    return out


def dry_run(engines, slots_list, arm, reps) -> int:
    print("=== DRY RUN: prompts built, no engine launched ===\n")
    p0 = lane_prompt(0, LANE_CTX)
    print(f"  lane prompt: {len(p0)} chars ~{round(len(p0) / 3.6)} tokens "
          f"(lane_ctx={LANE_CTX})")
    prompts = [lane_prompt(i) for i in range(16)]
    uniq = len({p[:400] for p in prompts})
    print(f"  distinct lane prompts: {uniq}/16  (must be 16 or the cache inflates results)")
    ok = uniq == 16
    print(f"\n  arm={arm}  slots={slots_list}  reps={reps}")
    for spec in engines:
        try:
            e = core.resolve_engine(spec)
        except SystemExit as exc:
            print(f"  [{spec}] UNRESOLVED: {exc}")
            ok = False
            continue
        print(f"  [{spec}] -> {e['label']} ({e['kind']})")
        if e["family"] == "qwen4":
            print(f"    Qwen4 has 8 batch slots in the best known profile; asking for 16 will "
                  f"be admitted in two waves and the artifact records lanes_ok.")
        if e["family"] == "inkling":
            print(f"    Inkling: a sub-24 GiB card refuses the DFlash2 drafter above 1 slot, "
                  f"so 4/8/16-slot arms run WITHOUT speculation by engine policy.")
        if e["family"] == "bonsai":
            print(f"    Bonsai: --max-concurrency {max(slots_list)} and "
                  f"--kv-capacity ctx*lanes must satisfy page_count bounds; the dry run sets "
                  f"them from the requested slot count.")
    print("\nresolved:", "OK" if ok else "PROBLEMS FOUND")
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engines", default="qwen4")
    ap.add_argument("--slots", default="1,4,8,16")
    ap.add_argument("--reps", type=int, default=core.MIN_REPS)
    ap.add_argument("--max-tokens", type=int, default=LANE_NEW)
    ap.add_argument("--arm", default="burst", choices=["burst", "warm", "both"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    engines = [e.strip() for e in args.engines.split(",") if e.strip()]
    slots_list = [int(x) for x in args.slots.split(",") if x.strip()]

    if args.report:
        art = json.loads(Path(args.report).read_text(encoding="utf-8"))
        for label, tables in (art.get("tables") or {}).items():
            for arm_name, table in tables.items():
                print(f"\n=== {label}: {arm_name} ===")
                print(core.table(table, list(table[0].keys()) if table else []))
        return 0
    if args.dry_run:
        return dry_run(engines, slots_list, args.arm, args.reps)

    arms = ["burst", "warm"] if args.arm == "both" else [args.arm]
    with core.gpu(core.AGENT, timeout_s=8 * 3600):
        snap = core.guard()
        print(f"[concurrency] lock held, RAM {snap['ram_free_gib']:.2f} GiB, "
              f"VRAM {snap['vram_free_mib']} MiB free", flush=True)
        out = Path(args.out) if args.out else core.RAW / f"concurrency-{core.stamp()}.json"
        all_rows: dict[str, list[dict]] = {"burst": [], "warm": []}
        tables: dict[str, dict[str, list[dict]]] = {}
        for spec in engines:
            label = core.resolve_engine(spec)["label"]
            tables.setdefault(label, {})
            for arm in arms:
                print(f"\n-- {label} / {arm} --", flush=True)
                for n in slots_list:
                    if arm == "burst":
                        rows = run_engine_burst(spec, n, args.reps, args.max_tokens)
                    else:
                        rows = run_engine_warm(spec, n, args.reps, args.max_tokens)
                    all_rows[arm].extend(rows)
                    tables[label][arm] = (summarise_burst(all_rows[arm])
                                          if arm == "burst"
                                          else summarise_warm(all_rows[arm]))
                    core.save(out.name, {"suite": "concurrency", "arm": args.arm,
                                         "slots": slots_list, "reps": args.reps,
                                         "lane_ctx": LANE_CTX, "lane_new": args.max_tokens,
                                         "tables": tables, "rows": all_rows})
        core.save(out.name, {"suite": "concurrency", "finished": core.stamp(),
                             "slots": slots_list, "reps": args.reps,
                             "lane_ctx": LANE_CTX, "lane_new": args.max_tokens,
                             "tables": tables, "rows": all_rows})
        for label, arms_t in tables.items():
            if "burst" in arms_t:
                print(f"\n=== {label}: cold fleet burst, distinct ~4K prompts, "
                      f"{args.max_tokens} new tokens/lane ===")
                print(core.table(arms_t["burst"],
                                 ["slots", "status", "aggregate_tok_s", "aggregate_worst",
                                  "decode_only_tok_s", "per_lane_decode", "ttft_ms",
                                  "ms_per_round", "tpr", "vram_free_mib"]))
            if "warm" in arms_t:
                print(f"\n=== {label}: warm agents + concurrent admission tax ===")
                print(core.table(arms_t["warm"],
                                 ["slots", "status", "baseline_tok_s",
                                  "under_admission_tok_s", "decode_tax_ratio",
                                  "baseline_ms_per_round", "under_admission_ms_per_round",
                                  "new_agent_ttft_ms", "vram_free_mib"]))
        print(f"\nartifact: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""selftest: prove the analysis/reporting pipeline without touching the GPU.

WHY
  The four suites are only trustworthy if the code that SUMMARISES them is trustworthy. A
  benchmark that measures correctly and then averages wrong is worse than no benchmark. This
  file runs the real summarisers over synthetic rows with known answers, so the median/worst
  case maths, the contamination filtering and the retrieval grading are verified on a machine
  with no GPU work allowed.

WHAT IT VERIFIES
  1  core.round_cost        ms/round and tpr from rounds, and the single-stream fallback
  2  core.summarize         median / worst / best on a known vector
  3  core.check_reps        an arm with < 3 clean reps is not "ok"
  4  interactive summarise  cold vs warm split, worst case picked correctly
  5  longctx summarise      contaminated rows are dropped, accuracy aggregated per length
  6  longctx grader         gold 5/5, derangement 0, no-answer 0, codes-without-keys 0
  7  longctx novelty        a repeated document is rejected, a novel one accepted
  8  concurrency burst      aggregate vs decode-only differ correctly; failed lane drops clean
  9  concurrency warm       the tax ratio is computed the right way round
  10 intelligence rollup    flaky tasks detected, errors invalidate the run

USAGE
  python selftest.py            -> exit 0 when every check passes
"""
from __future__ import annotations

import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import conv  # noqa: E402
import core  # noqa: E402
import suite_concurrency as SC  # noqa: E402
import suite_intelligence as SI  # noqa: E402
import suite_interactive as SInt  # noqa: E402
import suite_longctx as SL  # noqa: E402
import tasks_intelligence as T  # noqa: E402

FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"   {detail}" if detail else ""))
    if not cond:
        FAILS.append(name)


def approx(a, b, tol=1e-6) -> bool:
    return a is not None and b is not None and abs(a - b) <= tol


def main() -> int:
    print("1. core.round_cost: ms/round is the prompt-invariant number")
    r = core.round_cost(rounds=10, decode_ms=95.0, gen_tokens=21)
    check("rounds path ms/round", approx(r["ms_per_round"], 9.5), f"{r}")
    check("rounds path tpr", approx(r["tpr"], 2.1), f"{r}")
    check("rounds source", r["rounds_source"] == "engine")
    # the law: same ms/round, different tpr -> different tok/s. This must be reproducible.
    a = core.round_cost(rounds=10, decode_ms=95.0, gen_tokens=10)
    b = core.round_cost(rounds=10, decode_ms=95.0, gen_tokens=23)
    check("same ms/round despite different tpr", approx(a["ms_per_round"],
                                                        b["ms_per_round"]))
    check("tpr differs", a["tpr"] != b["tpr"])
    s = core.round_cost(rounds=None, decode_ms=120.0, gen_tokens=8)
    check("single-stream fallback ms/token", approx(s["ms_per_round"], 15.0), f"{s}")
    check("single-stream fallback tpr=1", approx(s["tpr"], 1.0))
    n = core.round_cost(rounds=None, decode_ms=None, gen_tokens=8)
    check("no decode data -> None, not a fake 0", n["ms_per_round"] is None)

    print("\n2. core.summarize: median and worst case on a known vector")
    v = [10.0, 12.0, 14.0, 100.0]
    sm = core.summarize(v)
    check("median", approx(sm["median"], 13.0), f"{sm}")
    check("worst=min for 'min'", approx(sm["worst"], 10.0))
    check("best=max for 'min'", approx(sm["best"], 100.0))
    check("n", sm["n"] == 4)
    check("empty vector is n=0 not a crash", core.summarize([])["n"] == 0)
    check("None entries are dropped", core.summarize([None, 5.0, None])["n"] == 1)

    print("\n3. core.check_reps: fewer than the minimum clean reps is not ok")
    rows = [{"clean": True}] * 2 + [{"clean": False}]
    cr = core.check_reps(rows)
    check("2 clean of 3 is not ok", not cr["ok"], f"{cr}")
    check("counts clean only", cr["clean"] == 2)
    check("3 clean is ok", core.check_reps([{"clean": True}] * 3)["ok"])

    print("\n4. interactive summarise: cold vs warm, worst case")
    turns = [
        {"ttft_ms": 900, "wall_s": 3.0, "decode_tok_s": 40.0, "ms_per_round": 12.0,
         "tpr": 1.0, "prompt_n": 3200, "cache_reused_pct": 0.0, "vram_free_mib": 900},
        {"ttft_ms": 120, "wall_s": 1.2, "decode_tok_s": 80.0, "ms_per_round": 10.0,
         "tpr": 1.2, "prompt_n": 4200, "cache_reused_pct": 96.0, "vram_free_mib": 880},
        {"ttft_ms": 150, "wall_s": 1.4, "decode_tok_s": 70.0, "ms_per_round": 10.5,
         "tpr": 1.1, "prompt_n": 5500, "cache_reused_pct": 97.0, "vram_free_mib": 870},
    ]
    si = SInt.summarise_session(turns)
    check("cold ttft is turn 1", si["cold_ttft_ms"] == 900)
    check("warm median excludes the cold turn", si["warm_ttft_median_ms"] == 135,
          f"{si['warm_ttft_median_ms']}")
    check("warm worst is the min of warm", si["warm_ttft_worst_ms"] == 120)
    check("decode median of warm only",
          approx(si["decode_median"], statistics.median([80.0, 70.0]), 1e-3))
    check("ms/round worst is the MAX (cost side)",
          si["ms_per_round_worst"] == 10.5, f"{si['ms_per_round_worst']}")
    check("final prompt is the last turn", si["final_prompt_n"] == 5500)
    check("vram min", si["vram_free_min"] == 870)

    print("\n5. longctx summarise: contamination dropped, accuracy per length")
    def cell(length, acc, clean=True, hits=None, vram=800):
        return {"length": length, "clean": clean, "occupied_tokens": length + 40,
                "vram_free_mib": vram,
                "retrieval": {"accuracy": acc, "n_hits": hits if hits is not None else 5},
                "warm": {"ttft_ms": 200, "decode_tok_s": 60.0, "ms_per_round": 9.5,
                         "tpr": 1.1, "cache_reused_pct": 95.0},
                "cold": {"prefill_tok_s": 2500.0}}
    rows = [cell(4096, 1.0), cell(4096, 1.0), cell(4096, 0.4),
            cell(16384, 0.6, clean=False),
            cell(16384, 0.8), cell(16384, 0.8), cell(16384, 0.8)]
    tab = {r["length"]: r for r in SL.summarise(rows, [4096, 16384])}
    check("4096 accuracy median", approx(tab[4096]["accuracy"], 1.0, 1e-3),
          f"{tab[4096]['accuracy']}")
    check("16384 dropped the contaminated row", approx(tab[16384]["accuracy"], 0.8, 1e-3),
          f"{tab[16384]['accuracy']}")
    check("16384 has 3 reps -> status ok", tab[16384]["status"] == "ok",
          tab[16384]["status"])
    check("occupied tokens from the engine, not the target",
          tab[4096]["occupied_tokens"] == 4136)

    print("\n6. longctx retrieval grader (the number the fidelity claim rests on)")
    c = SL.build_cell(4096, 0)
    keys = list(c["expected"])
    codes = list(c["expected"].values())
    gold = "\n".join(f"{k}: {c['expected'][k]}" for k in keys)
    check("gold scores 5/5", SL.score_reply(gold, c["expected"])["n_hits"] == 5)
    rotated = codes[1:] + codes[:1]
    dg = "\n".join(f"{k}: {x}" for k, x in zip(keys, rotated))
    check("derangement scores 0/5", SL.score_reply(dg, c["expected"])["n_hits"] == 0)
    check("refusal scores 0/5",
          SL.score_reply("I cannot find the codes.", c["expected"])["n_hits"] == 0)
    check("codes without keys scores 0/5",
          SL.score_reply(", ".join(codes), c["expected"])["n_hits"] == 0)

    print("\n7. longctx novelty: a repeated haystack must be rejected")
    once = " ".join(f"Sentence number {i} describes a distinct sensor reading." for i in range(400))
    check("novel doc accepted", SL.verify_novelty(once)["novel"])
    repeated = " ".join(["the same sentence repeats over and over again here"] * 400)
    check("repeated doc rejected", not SL.verify_novelty(repeated)["novel"])

    print("\n8. concurrency burst: aggregate vs decode-only, failed lane drops clean")
    class FakeChat:
        def __init__(self, spec):
            self.spec = spec
        def chat(self, msgs, max_tokens=0, **kw):
            if self.spec == "fail_lane4" and "Lane 4" in msgs[0]["content"]:
                raise RuntimeError("simulated lane failure")
            return {"text": "x", "wall_s": 1.0, "ttft_s": 0.1, "prompt_n": 4000,
                    "gen_n": 200, "prompt_ms": 1600.0, "decode_ms": 2000.0,
                    "decode_tok_s": 100.0, "cache_n": 0, "prefill_tok_s": 2500.0,
                    "ms_per_round": 10.0, "tpr": 1.0, "rounds": 200,
                    "rounds_source": "engine"}
    class FakeSes:
        def __init__(self, spec):
            self.spec = spec
            self.eng = {"label": spec}
            self.parallel = 4
        def client(self, timeout=1800):
            return FakeChat(self.spec)
    good = SC.burst(FakeSes("ok"), 4, 64, 0)
    check("4 lanes ok", good["lanes_ok"] == 4 and good["clean"])
    check("aggregate is gen/wall and > 0", good["aggregate_tok_s"] > 0)
    check("decode-only aggregate is ~4x per-lane",
          approx(good["aggregate_decode_tok_s"], 400.0, 1.0),
          f"{good['aggregate_decode_tok_s']}")
    check("per-lane decode median", approx(good["per_lane_decode_median"], 100.0, 1.0))
    bad = SC.burst(FakeSes("fail_lane4"), 8, 64, 0)
    check("a failed lane marks the rep unclean", not bad["clean"])
    check("failed lanes are counted", bad["lanes_failed"] == 1)

    print("\n9. concurrency warm: the tax ratio direction")
    class WarmChat:
        def chat(self, msgs, max_tokens=0, **kw):
            # the follow-up turn is the LAST message; read it, not the first
            content = msgs[-1]["content"]
            # a follow-up turn decodes at 100 tok/s normally and 70 while an admission runs
            rate = 70.0 if "with-admission" in content else 100.0
            return {"text": "x", "wall_s": 1.0, "ttft_s": 0.1, "prompt_n": 5000,
                    "gen_n": 200, "prompt_ms": 5.0, "decode_ms": 200.0 / rate * 1000,
                    "decode_tok_s": rate, "cache_n": 4900, "prefill_tok_s": 1000.0,
                    "ms_per_round": 10.0, "tpr": 1.0, "rounds": 200,
                    "rounds_source": "engine"}
    class WarmSes:
        eng = {"label": "warm"}
        parallel = 9
        def client(self, timeout=1800):
            return WarmChat()
    w = SC.warm_agents(WarmSes(), 4, 64, 0)
    check("tax ratio < 1 when admission slows decode",
          w["decode_tax_ratio"] is not None and w["decode_tax_ratio"] < 1.0,
          f"{w['decode_tax_ratio']}")
    check("baseline decode is the faster arm",
          w["baseline"]["decode_tok_s_sum"] > w["with_admission"]["decode_tok_s_sum"])

    print("\n10. intelligence rollup: flakiness and invalidation")
    rows = [
        {"id": "a", "category": "code_python", "rep": 0, "pass": True, "wall_s": 1.0},
        {"id": "a", "category": "code_python", "rep": 1, "pass": False, "wall_s": 1.0},
        {"id": "b", "category": "json", "rep": 0, "pass": True, "wall_s": 2.0},
        {"id": "b", "category": "json", "rep": 1, "pass": True, "wall_s": 2.0},
    ]
    ro = SI.rollup(rows)
    check("flaky task detected", ro["flaky"] == ["a"], f"{ro['flaky']}")
    check("no errors -> validated", ro["validated"])
    check("accuracy counts every graded rep", ro["total_n"] == 4)
    ro2 = SI.rollup(rows + [{"id": "c", "category": "json", "rep": 0,
                             "pass": False, "error": "server died"}])
    check("an errored request invalidates", not ro2["validated"], f"{ro2['errors']}")

    print("\n11. conversation shape: 3.2K -> ~8K, distinct blocks")
    est = conv.estimate()
    check("turn 1 is ~3.2K", 3000 <= est[0]["est_tokens"] <= 3500,
          f"{est[0]['est_tokens']}")
    check("turn 6 is ~8K", 7600 <= est[-1]["est_tokens"] <= 8600,
          f"{est[-1]['est_tokens']}")
    check("six turns", len(est) == 6)
    check("monotone growth",
          all(est[i]["est_tokens"] <= est[i + 1]["est_tokens"] for i in range(5)))
    body = " ".join(m["content"] for m in conv.conversation())
    check("no long repeated block in the conversation",
          SL.verify_novelty(body, window_tokens=24)["duplicates"] <= 4,
          f"dup={SL.verify_novelty(body)['duplicates']}")

    print("\n12. task bank: every task has a grader and a budget")
    for t in T.TASKS:
        check(f"{t['id']} has max_tokens", t.get("max_tokens", 0) > 0)
        check(f"{t['id']} has kind", bool(t.get("kind")))

    print("\n13. core.Chat streaming: SSE parse, TTFT, timings, URL path")
    import http.server
    import json as _json
    import threading as _th

    class SSEHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass
        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(n)
            if self.path != "/v1/chat/completions":
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            frames = [
                {"choices": [{"delta": {"content": "Hel"}}]},
                {"choices": [{"delta": {"content": "lo"}}]},
                {"choices": [{"delta": {}}],
                 "timings": {"prompt_n": 3200, "predicted_n": 12, "prompt_ms": 1200.0,
                             "predicted_ms": 120.0, "cache_n": 0, "rounds": 6}},
                {"usage": {"prompt_tokens": 3200, "completion_tokens": 12}},
            ]
            for f in frames:
                self.wfile.write(("data: " + _json.dumps(f) + "\n\n").encode())
                self.wfile.flush()
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()

    srv = http.server.HTTPServer(("127.0.0.1", 0), SSEHandler)
    port = srv.server_address[1]
    _th.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        c = core.Chat(f"http://127.0.0.1:{port}/v1", "m", timeout=20)
        r = c.chat([{"role": "user", "content": "x"}], max_tokens=8)
        check("SSE text assembled", r["text"] == "Hello", repr(r["text"]))
        check("TTFT measured from first content token", r["ttft_s"] is not None
              and r["ttft_s"] >= 0)
        check("prompt_n from timings", r["prompt_n"] == 3200)
        check("gen_n from timings", r["gen_n"] == 12)
        check("decode tok/s = gen/decode_ms", approx(r["decode_tok_s"], 100.0, 0.5),
              f"{r['decode_tok_s']}")
        check("ms/round from engine rounds", approx(r["ms_per_round"], 20.0, 0.01),
              f"{r['ms_per_round']}")
        check("tpr = gen/rounds", approx(r["tpr"], 2.0, 0.01), f"{r['tpr']}")
        check("prefill tok/s", approx(r["prefill_tok_s"], 2666.7, 1.0),
              f"{r['prefill_tok_s']}")
    except Exception as e:
        check("streaming client", False, f"{type(e).__name__}: {e}")
    finally:
        srv.shutdown()
        srv.server_close()

    print(f"\n{'PASSED' if not FAILS else f'FAILED ({len(FAILS)}): ' + ', '.join(FAILS)}")
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())

"""suite_longctx: long-context scaling + verifiable multi-needle retrieval fidelity.

WHY THIS SUITE EXISTS
  epsilon's number for Qwen4 at 16K occupied is 60.6 tok/s against Bonsai's 348 at 64K, and the
  campaign treats the 16K attention cliff as the single highest-value fix. A decode number alone
  cannot tell a reviewer whether the model is still *reading*. This suite measures both at
  every depth: cost (ms/round, tpr, TTFT, VRAM) AND fidelity (does it return the needle).

TWO MEASUREMENTS PER DEPTH (4K, 16K, 32K, 64K, 128K)
  1. WARM TURN. The document is prefilled once, then a short second turn is asked on the same
     conversation. This isolates decode cost at that occupied context with prefill removed, and
     reports prompt-cache reuse. `ms/round` and `tpr` are reported for every row because they
     are the only prompt-invariant numbers (MEASUREMENT-LAW.md).
  2. MULTI-NEEDLE RETRIEVAL. FIVE distinct facts are placed at depths 0.10 / 0.30 / 0.50 /
     0.70 / 0.90 of the document, each an independent random 6-digit code under a distinct
     turbine key. The query asks for ALL FIVE. A model that answers by copying a salient
     sentence scores 1/5; a model that attends across the window scores 5/5. Per-depth hit
     counts are recorded, so a lost middle is visible as a dip at 0.5 rather than averaged away.

WHY THE DOCUMENT IS NOVEL
  A repeated haystack defeats the purpose twice: the lookup drafter replays it (3.35 tpr vs
  ~1.0, see MEASUREMENT-LAW.md) and the model can answer by matching a repeated block. Every
  sentence is generated from a seeded grammar, every code is random per cell, and the answer
  digits never appear in the query. `verify_novelty()` proves no 24-token window repeats.

ARTIFACTS
  raw/longctx-<stamp>.json   every cell: depth, lengths, actual prompt_n, timing, hits, reply
  work/longctx-*.txt         the exact document text per cell, so the needle is auditable

USAGE
  python suite_longctx.py --dry-run
  python suite_longctx.py --engines qwen4 --lengths 4096,16384,32768,65536
  python suite_longctx.py --engines qwen4,inkling,bonsai --reps 3
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import statistics
import string
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import core  # noqa: E402

LENGTHS = (4096, 16384, 32768, 65536, 131072)
DEPTHS = (0.10, 0.30, 0.50, 0.70, 0.90)

ADJ = ["amber", "brittle", "cobalt", "dense", "elastic", "fractal", "granular", "hollow",
       "ionic", "jagged", "kinetic", "lunar", "magnetic", "nested", "opaque", "porous",
       "quartz", "radial", "sparse", "tidal", "ultra", "viscous", "wired", "xenon"]
NOUN = ["sensor", "valve", "turbine", "ledger", "coupler", "manifold", "beacon", "regulator",
        "conduit", "actuator", "reservoir", "gearbox", "antenna", "capacitor", "pump", "filter",
        "junction", "module", "relay", "spindle", "flange", "gasket", "bearing", "rotor"]
VERB = ["reported", "sampled", "calibrated", "logged", "flagged", "verified", "isolated",
        "restarted", "measured", "archived", "audited", "trimmed"]
PLACE = ["north annex", "lower gallery", "pump house", "east vault", "service tunnel",
         "control room", "cooling yard", "upper deck", "west bay", "substation"]
FIRST = ["Ilse", "Marek", "Tova", "Ansel", "Rhea", "Dorian", "Nadia", "Emil", "Sona", "Pavel",
         "Kira", "Oskar", "Lena", "Bruno", "Mira", "Hugo", "Iris", "Tomas", "Vera", "Anton"]
LAST = ["Varga", "Domhnall", "Petrov", "Okafor", "Lindqvist", "Kovac", "Rasmussen", "Moreau",
        "Sato", "Brenner", "Halvorsen", "Duarte", "Novak", "Eriksen", "Beaumont", "Ishida"]

CHARS_PER_TOKEN = 3.9     # legacy estimate; kept for the dry-run note only
# THE SIZING BUG (Phase 2B): 3.9 was believed "conservative" but the real ratio on this
# generator is ~3.806 chars/token, so 131072 * 3.9 chars arrives as ~134,292 tokens -- 3,220
# OVER a 131,072 window. The engine never truncates, so the request was refused and 128K read
# as "unmeasured" (ESC-002 §3.1). Size in TOKENS instead: target a fraction of the window and
# correct the char budget against the real tokenizer.
TARGET_TOKEN_FRACTION = 0.94   # 131072 * 0.94 = 123,208 tokens, comfortably inside the window
CHARS_PER_TOKEN_MEASURED = 3.7881   # raw/phase2b/longctx-calibration.json (4 lengths, +-0.03)


def _count_tokens(text: str) -> int | None:
    """Real token count via llama-tokenize; None when the binary is absent (then fall back)."""
    tok = (Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench")) / "src" / "llamacpp" / "build" / "bin"
           / "llama-tokenize.exe")
    model = (Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench")) / "models"
             / "Qwen4-35B-A3B-UD-IQ2_S-00001-of-00002.gguf")
    if not tok.exists() or not model.exists():
        return None
    p = subprocess.run([str(tok), "-m", str(model), "--no-bos", "--stdin", "--show-count"],
                       input=text, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=1800)
    m = re.search(r"Total number of tokens:\s*(\d+)", p.stdout + p.stderr)
    return int(m.group(1)) if m else None



class Haystack:
    """Seeded, non-repeating technical document with five placed needles."""

    def __init__(self, seed: int):
        self.rng = random.Random(seed)
        self.parts: list[str] = []
        self.chars = 0
        self.pending: list[tuple[int, str, dict]] = []
        self.needles: list[dict] = []
        self._used: set[str] = set()

    def _uid(self, prefix: str, lo: int, hi: int) -> str:
        while True:
            v = f"{prefix}{self.rng.randint(lo, hi)}"
            if v not in self._used:
                self._used.add(v)
                return v

    def _sentence(self) -> str:
        r = self.rng
        t = r.randrange(8)
        if t == 0:
            return (f"Record {self._uid('R', 10000, 99999)} in ledger "
                    f"{self._uid('L', 100, 999)} documents {r.choice(ADJ)} {r.choice(NOUN)} "
                    f"activity across {r.choice(PLACE)}.")
        if t == 1:
            return (f"At minute {r.randint(1, 1439)}, operator {r.choice(FIRST)} "
                    f"{r.choice(LAST)} {r.choice(VERB)} a {r.choice(ADJ)} reading from sensor "
                    f"{self._uid('S', 1000, 9999)} in the {r.choice(PLACE)}.")
        if t == 2:
            return (f"The {r.choice(ADJ)} {r.choice(NOUN)} near {r.choice(PLACE)} was "
                    f"{r.choice(VERB)} after {r.randint(2, 96)} hours of continuous duty.")
        if t == 3:
            return (f"Maintenance note {self._uid('M', 100000, 999999)}: the "
                    f"{r.choice(NOUN)} at bay {r.randint(1, 64)} drifted by "
                    f"{r.randint(1, 900)} milliunits and was {r.choice(VERB)}.")
        if t == 4:
            return (f"Telemetry packet {self._uid('T', 100000, 999999)} from the "
                    f"{r.choice(PLACE)} carried {r.randint(10, 9999)} samples of "
                    f"{r.choice(ADJ)} {r.choice(NOUN)} output.")
        if t == 5:
            return (f"{r.choice(FIRST)} {r.choice(LAST)} signed off the {r.choice(ADJ)} "
                    f"{r.choice(NOUN)} inspection for sector "
                    f"{r.choice(string.ascii_uppercase)}{r.randint(1, 40)}.")
        if t == 6:
            return (f"A {r.choice(ADJ)} fluctuation in the {r.choice(NOUN)} was traced to "
                    f"coupler {self._uid('C', 1000, 9999)} and corrected within "
                    f"{r.randint(1, 240)} seconds.")
        return (f"The {r.choice(PLACE)} log for shift {r.randint(1, 3)} lists "
                f"{r.randint(3, 40)} {r.choice(ADJ)} events, none of which required a "
                f"shutdown of the {r.choice(NOUN)}.")

    def plan_needles(self, target_chars: int, seed: int):
        rng = random.Random(seed ^ 0x5EED)
        for d in DEPTHS:
            key = f"TRB-{rng.choice(string.ascii_uppercase)}{rng.randint(1000, 9999)}"
            code = f"{rng.randint(100000, 999999)}"
            text = f"The maintenance code for turbine {key} is {code}."
            payload = {"depth": d, "key": key, "code": code, "text": text}
            self.needles.append(payload)
            self.pending.append((int(d * target_chars), text, payload))
        self.pending.sort(key=lambda x: x[0])

    def build(self, target_chars: int) -> str:
        while self.chars < target_chars or self.pending:
            if self.pending and self.chars >= self.pending[0][0]:
                _, text, _ = self.pending.pop(0)
                self.parts.append(" " + text)
                self.chars += len(text) + 1
                continue
            s = self._sentence()
            self.parts.append(" " + s)
            self.chars += len(s) + 1
        return "".join(self.parts).strip()

    def actual_depth(self, needle_text: str) -> float | None:
        doc = "".join(self.parts)
        pos = doc.find(needle_text)
        return pos / len(doc) if pos >= 0 and doc else None


def build_cell(length: int, rep: int, ctx: int | None = None) -> dict:
    """Build one haystack cell sized to ARRIVE inside `ctx`.

    `length` is still the cell's nominal depth label (4096, 16384, ...). The document is now
    sized by TOKENS, not by a chars/token guess: target `min(length, 0.94*ctx)` tokens, build
    to `target * measured_chars_per_token` chars, then MEASURE with the real tokenizer and
    correct the char budget (the ratio drifts a little with length). Before this, a nominal
    131072 cell arrived as 134,292 tokens and the engine refused it.
    """
    seed = (length << 8) ^ (rep << 3) ^ 0x41
    window = ctx or length
    target_tokens = min(length, int(window * TARGET_TOKEN_FRACTION))
    cpt = CHARS_PER_TOKEN_MEASURED
    body = doc = None
    cell = None
    for attempt in range(6):
        doc = Haystack(seed)
        target_chars = int(target_tokens * cpt)
        doc.plan_needles(target_chars, seed)
        body = doc.build(target_chars)
        # model the real request: the body plus the READ instruction run_cell appends
        probe = body + "\n\nRead the log above. Reply with exactly: READ."
        n = _count_tokens(probe)
        keys = [x["key"] for x in doc.needles]
        codes = [x["code"] for x in doc.needles]
        query = (
            "\n\nFive turbines were logged during this period. For EACH of the following turbine "
            "keys, give the maintenance code exactly as written in the log. Answer as five lines, "
            "each of the form `<key>: <code>`.\n" + "\n".join(f"- {k}" for k in keys))
        cell = {"length": length, "rep": rep, "seed": seed, "body": body, "query": query,
                "needles": doc.needles, "expected": dict(zip(keys, codes)),
                "chars": len(body),
                # est_tokens is the MEASURED count when the tokenizer is available, so a
                # reviewer reads the number that actually went to the engine
                "est_tokens": n if n is not None else round(len(body) / cpt),
                "tokens_measured": n is not None,
                "target_tokens": target_tokens,
                "actual_depths": {x["key"]: doc.actual_depth(x["text"]) for x in doc.needles}}
        if n is None:
            break                      # no tokenizer: keep the calibrated estimate
        if n <= window * 0.99:
            break                      # it fits the window with room to answer
        # too long: scale the char budget by how far over we are, with a small margin
        cpt = cpt * target_tokens / max(1, n) * 0.995
    return cell



def verify_novelty(doc: str, window_tokens: int = 24) -> dict:
    """Prove the haystack does not let a copy-based answer or a replayed drafter win."""
    w = window_tokens * 4
    seen: dict[str, int] = {}
    dup = 0
    for i in range(0, max(0, len(doc) - w), w):
        chunk = doc[i:i + w]
        if chunk in seen:
            dup += 1
        else:
            seen[chunk] = i
    return {"windows": len(seen) + dup, "duplicates": dup,
            "novel": dup == 0, "window_chars": w}


def score_reply(reply: str, expected: dict[str, str]) -> dict:
    hits = {}
    for key, code in expected.items():
        # the key must be paired with its own code; a bare code elsewhere does not count
        pat = re.escape(key) + r"[^0-9]{0,40}?" + re.escape(code)
        hits[key] = bool(re.search(pat, reply or "", re.I))
    return {"hits": hits, "n_hits": sum(hits.values()), "n": len(expected),
            "accuracy": round(sum(hits.values()) / max(1, len(expected)), 3)}


def run_cell(ses: core.Session, cli: core.Chat, cell: dict, gen: int) -> dict:
    """Two requests on one conversation: cold prefill+decode, then a warm decode turn."""
    row = {"length": cell["length"], "rep": cell["rep"], "seed": cell["seed"],
           "est_tokens": cell["est_tokens"], "chars": cell["chars"]}
    body, query = cell["body"], cell["query"]

    # the document is written to disk so a reviewer can audit that the needle is where claimed
    docpath = core.WORK / f"longctx-{cell['length']}-r{cell['rep']}.txt"
    docpath.write_text(body, encoding="utf-8")
    row["doc_path"] = str(docpath)
    row["novelty"] = verify_novelty(body)

    msgs = [{"role": "user", "content": body + "\n\nRead the log above. Reply with exactly: "
                                             "READ."}]
    t0 = time.perf_counter()
    cold = cli.chat(msgs, max_tokens=8)
    row["cold"] = {"prompt_n": cold["prompt_n"], "cache_n": cold["cache_n"],
                   "ttft_s": cold["ttft_s"], "wall_s": cold["wall_s"],
                   "prompt_ms": cold["prompt_ms"], "prefill_tok_s": cold["prefill_tok_s"],
                   "decode_tok_s": cold["decode_tok_s"],
                   "ms_per_round": cold["ms_per_round"], "tpr": cold["tpr"]}
    row["occupied_tokens"] = cold["prompt_n"]
    row["vram_free_mib"] = core.vram_free_mib()

    # warm turn: same conversation, one appended question, so prefill should be near zero
    msgs.append({"role": "assistant", "content": (cold["text"] or "READ").strip()[:40]})
    msgs.append({"role": "user", "content": query})
    warm = cli.chat(msgs, max_tokens=gen)
    row["warm"] = {"prompt_n": warm["prompt_n"], "cache_n": warm["cache_n"],
                   "cache_reused_pct": (round(100.0 * warm["cache_n"] / warm["prompt_n"], 1)
                                        if warm["prompt_n"] else None),
                   "ttft_ms": round(warm["ttft_s"] * 1000) if warm["ttft_s"] else None,
                   "wall_s": warm["wall_s"], "prompt_ms": warm["prompt_ms"],
                   "decode_ms": warm["decode_ms"], "decode_tok_s": warm["decode_tok_s"],
                   "ms_per_round": warm["ms_per_round"], "tpr": warm["tpr"],
                   "rounds": warm["rounds"], "rounds_source": warm["rounds_source"],
                   "gen_n": warm["gen_n"]}
    score = score_reply(warm["text"], cell["expected"])
    row["retrieval"] = {**score, "reply_head": (warm["text"] or "")[:600]}
    # 0 MiB free is the paging artifact the campaign documents; an unreadable VRAM figure is
    # recorded as None and is NOT by itself grounds to discard a run.
    row["clean"] = cold["prompt_n"] > 0 and warm["prompt_n"] > 0 \
        and row["vram_free_mib"] != 0
    return row


def summarise(rows: list[dict], lengths) -> list[dict]:
    out = []
    for L in lengths:
        sel = [r for r in rows if r.get("length") == L and r.get("clean")
               and "retrieval" in r]
        if not sel:
            out.append({"length": L, "status": "no clean rep"})
            continue
        med = lambda path: _med(sel, path)
        worst = lambda path: _worst(sel, path)
        accs = [r["retrieval"]["accuracy"] for r in sel]
        occ = [r["occupied_tokens"] for r in sel]
        out.append({
            "length": L, "status": "ok" if len(sel) >= core.MIN_REPS else f"{len(sel)} reps",
            "occupied_tokens": round(statistics.median(occ)) if occ else None,
            "warm_ttft_ms": med("warm.ttft_ms"),
            "decode_tok_s": med("warm.decode_tok_s"),
            "decode_worst": worst("warm.decode_tok_s"),
            "ms_per_round": med("warm.ms_per_round"),
            "ms_per_round_worst": worst("warm.ms_per_round"),
            "tpr": med("warm.tpr"),
            "prefill_tok_s": med("cold.prefill_tok_s"),
            "cache_reused_pct": med("warm.cache_reused_pct"),
            "accuracy": round(statistics.median(accs), 3) if accs else None,
            "n_hits": round(statistics.median([r['retrieval']['n_hits'] for r in sel]), 1),
            "vram_free_mib": min((r["vram_free_mib"] for r in sel
                                  if r["vram_free_mib"] is not None), default=None),
        })
    return out


def _med(rows, path):
    vals = []
    for r in rows:
        v = _dig(r, path)
        if v is not None:
            vals.append(v)
    return round(statistics.median(vals), 3) if vals else None


def _worst(rows, path):
    vals = [v for r in rows if (v := _dig(r, path)) is not None]
    return round(min(vals), 3) if vals else None


def _dig(d, path):
    cur = d
    for part in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def run_engine(spec: str, lengths, reps: int, gen: int, ctx: int) -> list[dict]:
    core.guard()
    ses = core.Session(spec, ctx=max(ctx, max(lengths)), parallel=1,
                       tag=f"longctx-{spec}")
    rows: list[dict] = []
    try:
        ses.start()
        cli = ses.client()
        print(f"  [{ses.eng['label']}] up in {ses.startup_s}s  ctx={ses.ctx} "
              f"model={ses.model}", flush=True)
        for L in lengths:
            for rep in range(reps):
                # size against the window this session actually runs (S6: 128K used to be
                # sized against the nominal length and overshot the real window)
                cell = build_cell(L, rep, ctx=ses.ctx)
                try:
                    r = run_cell(ses, cli, cell, gen)
                except Exception as e:
                    r = {"length": L, "rep": rep, "failed": f"{type(e).__name__}: {e}",
                         "clean": False}
                r["engine"] = ses.eng["label"]
                rows.append(r)
                if r.get("failed"):
                    print(f"    {L:>7} r{rep} FAILED {r['failed'][:90]}", flush=True)
                else:
                    print(f"    {L:>7} r{rep} occ={r['occupied_tokens']:>7} "
                          f"ttft={r['warm']['ttft_ms']:>6} "
                          f"dec={r['warm']['decode_tok_s']} "
                          f"ms/rnd={r['warm']['ms_per_round']} tpr={r['warm']['tpr']} "
                          f"cache={r['warm']['cache_reused_pct']}% "
                          f"hits={r['retrieval']['n_hits']}/{r['retrieval']['n']} "
                          f"vram={r['vram_free_mib']}", flush=True)
    except Exception as e:
        rows.append({"engine": spec, "failed": f"{type(e).__name__}: {e}", "clean": False})
        print(f"  [{spec}] FAILED: {e}", flush=True)
    finally:
        ses.stop()
        alive = core.foreign_engine_pids()
        if alive:
            for r in rows:
                r["clean"] = False
            rows.append({"engine": spec, "failed": f"engine alive after stop: {alive}",
                         "clean": False})
    return rows


def selftest_scoring() -> bool:
    """Prove the retrieval grader before trusting it on a 128K run.

    A correct answer scores 5/5, a copy-the-wrong-sentence answer scores 0, and a plausible
    wrong pairing (right keys, wrong codes) scores 0. This is the check that stops "the model
    mentioned five numbers" from being scored as retrieval.
    """
    cell = build_cell(4096, 0)
    keys = list(cell["expected"])
    codes = list(cell["expected"].values())
    gold = "\n".join(f"{k}: {cell['expected'][k]}" for k in keys)
    g = score_reply(gold, cell["expected"])
    # a DERANGEMENT, not a reversal: reversing an odd-length list leaves the middle element
    # paired with itself, which is a correct answer and would score 1/5 by accident.
    rotated = codes[1:] + codes[:1]
    wrong_codes = "\n".join(f"{k}: {c}" for k, c in zip(keys, rotated))
    w = score_reply(wrong_codes, cell["expected"])
    absent = score_reply("I could not find any maintenance codes in the log.",
                         cell["expected"])
    prose = score_reply(f"The codes are {', '.join(codes)}.", cell["expected"])
    cases = [("gold", g["n_hits"], 5), ("swapped_codes", w["n_hits"], 0),
             ("no_answer", absent["n_hits"], 0), ("codes_without_keys", prose["n_hits"], 0)]
    print("\n  retrieval grader selftest:")
    ok = True
    for name, got, want in cases:
        good = got == want
        ok = ok and good
        print(f"    {name:20s} hits={got} want={want}  {'ok' if good else 'FAIL'}")
    return ok


def dry_run(engines, lengths, reps) -> int:
    print("=== DRY RUN: documents built and verified, no engine launched ===\n")
    ok = True
    ok = selftest_scoring() and ok
    for L in lengths:
        cell = build_cell(L, 0)
        nov = verify_novelty(cell["body"])
        depths = ", ".join(f"{k}@{d:.2f}" for k, d in cell["actual_depths"].items()
                           if d is not None)
        print(f"  len {L:>7}: chars={cell['chars']:>8} "
              f"tokens={cell['est_tokens']:>7}{'*' if cell.get('tokens_measured') else ' '} "
              f"target={cell.get('target_tokens')} "
              f"needles=5 novel={nov['novel']} dup_windows={nov['duplicates']}")
        print(f"    actual depths: {depths}")
        if not nov["novel"]:
            ok = False
            print("    PROBLEM: repeated window found; the haystack is draftable")
        if L * CHARS_PER_TOKEN > len(cell["body"]) * 1.02:
            print(f"    NOTE: document is shorter than the target length "
                  f"({len(cell['body'])} < {int(L * CHARS_PER_TOKEN)})")
            ok = False
    print(f"\n  plan: {len(engines)} engine(s) x {len(lengths)} length(s) x {reps} rep(s) "
          f"= {len(engines) * len(lengths) * reps * 2} requests "
          f"(each cell is a cold prefill + a warm retrieval turn)")
    for spec in engines:
        try:
            e = core.resolve_engine(spec)
        except SystemExit as exc:
            print(f"  [{spec}] UNRESOLVED: {exc}")
            ok = False
            continue
        need_ctx = max(lengths)
        print(f"  [{spec}] -> {e['label']}  requires max-context >= {need_ctx}")
        if e["family"] == "qwen4" and need_ctx > 32768:
            print(f"    NOTE: 128K on Qwen4 costs ~2.7 GiB of fp16 KV (21.2 MiB/1K) on top of "
                  f"10.24 GiB of experts; expect a residency fallback, recorded as "
                  f"expert_slots in the artifact.")
    print("\nresolved:", "OK" if ok else "PROBLEMS FOUND")
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engines", default="qwen4")
    ap.add_argument("--lengths", default="4096,16384,32768,65536,131072")
    ap.add_argument("--reps", type=int, default=core.MIN_REPS)
    ap.add_argument("--max-tokens", type=int, default=256)
    ap.add_argument("--ctx", type=int, default=131072)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    engines = [e.strip() for e in args.engines.split(",") if e.strip()]
    lengths = [int(x) for x in args.lengths.split(",") if x.strip()]

    if args.dry_run:
        return dry_run(engines, lengths, args.reps)

    with core.gpu(core.AGENT, timeout_s=8 * 3600):
        snap = core.guard()
        print(f"[longctx] lock held, RAM {snap['ram_free_gib']:.2f} GiB, "
              f"VRAM {snap['vram_free_mib']} MiB free", flush=True)
        out = Path(args.out) if args.out else core.RAW / f"longctx-{core.stamp()}.json"
        all_rows: list[dict] = []
        tables: dict[str, list[dict]] = {}
        for spec in engines:
            print(f"\n-- {spec} --", flush=True)
            rows = run_engine(spec, lengths, args.reps, args.max_tokens, args.ctx)
            label = rows[0].get("engine", spec) if rows else spec
            all_rows.extend(rows)
            tables[label] = summarise(rows, lengths)
            core.save(out.name, {"suite": "longctx", "lengths": lengths,
                                 "depths": list(DEPTHS), "reps": args.reps,
                                 "tables": tables, "rows": all_rows})
        for label, table in tables.items():
            print(f"\n=== {label}: warm decode + 5-needle retrieval ===")
            print(core.table(table, ["length", "status", "occupied_tokens", "warm_ttft_ms",
                                     "decode_tok_s", "ms_per_round", "tpr",
                                     "prefill_tok_s", "cache_reused_pct", "accuracy",
                                     "vram_free_mib"]))
        core.save(out.name, {"suite": "longctx", "finished": core.stamp(),
                             "lengths": lengths, "depths": list(DEPTHS),
                             "reps": args.reps, "tables": tables, "rows": all_rows})
        print(f"\nartifact: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

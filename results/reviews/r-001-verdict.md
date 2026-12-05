## r-001a — Full expert VRAM residency sets CPU expert pool work to exactly 0.000 ms/token and yields +28% single-stream decode (118.6 -> 152.0 tok/s).
VERDICT: HOLDS WITH CAVEATS

### Evidence check
- Opened: `C:\Strata-Qwen4-Bench\raw\exp-e12-stable.json`, `C:\Strata-Qwen4-Bench\raw\exp-e11-decode-truth.json`, `C:\Strata-Qwen4-Bench\raw\ctxsweep-repro152_ctx2048.txt`, `C:\Strata-Qwen4-Bench\raw\ctxsweep-repro327_ctx8192.txt` (also inspected `C:\Strata-Qwen4-Bench\raw\clean-full_0-0.txt`, `C:\Strata-Qwen4-Bench\raw\clean-ab.json`, `C:\Strata-Qwen4-Bench\runs\GPU-LOCK` for context).
- Recomputed (e12): auto mean 118.64 tok/s (min 114.04, max 124.66, pool 0.475 ms, 9280 slots, n=4). `9600_r0` mean 151.99 (min 146.74, max 157.29, pool 0.0, 10240 slots, n=4). Delta = (151.99-118.64)/118.64 = **+28.11%**. Matches the claim.
- `pool 0.000` means no CPU pool work, not no expert work. `ctxsweep-repro152_ctx2048.txt` shows: `CPU experts 0.00 distinct / 0.00 routed per layer`, `the CPU expert pool 0.000 ms/token over 40 layers (0 positions, 0 dispatches)`, `R4 hit path ON - resident experts are computed on the GPU`, `token graph hit path: 10240 resident experts, decided on the device`. Work moved to the GPU resident path; CPU pool is idle. The claim's wording ("CPU expert pool work ... 0.000 ms/token") is accurate.
- Same-prompt control: both ctxsweep logs share identical prompt tokens (17 tokens: `814 20139 1204 264 3165 ... 22157 13`) and identical generation shape (128 tokens, 126 rounds of 4, 2 drafts accepted of 2, 1.02 tokens/round, accepted-per-round `0:125 1:0 2:1 3:0`). No lookup-drafting inflation (tpr 1.02 in both).

### Confounders tested
- **GPU exclusivity:** Not provable from artifacts. `runs\GPU-LOCK` currently contains gamma (2026-12-04 19:53:49, after these runs) but no lock provenance is recorded in the e11/e12 artifacts; timestamps alone do not prove exclusive GPU use.
- **Prompt novelty/repetition:** Controlled in the ctxsweep pair (same novel 17-token prompt, tpr 1.02). e12 JSON does not record prompt tokens/rounds, but decode length is consistent across reps.
- **Occupied context vs allocated `--max-context`:** Not recorded in e12/e11 JSON. The 152 ctxsweep log shows a 17-token prompt + 128 generated tokens (small occupied context) with 10240 cache slots; not a long-context measurement.
- **n / variance:** e12 n=4 per arm (small but min/max reported). e11 n=5 exposes a material failure mode (below).
- **Arm differs in more than claimed variable:** Arms differ in resident slot count (9280 auto vs 10240 filled) and VRAM headroom (auto left ~463 MiB free in the 327-named ctxsweep log; full left 0 MiB and used "100% VRAM resident: zero-doorbell graph"). The 0-MiB state is a confounded side effect of full residency.
- **Mock vs real engine:** Logs show `strata generate: session is up (engine 0.1.74)` and real strata CLI flags; direct engine runs, not the HTTP mock.
- **VRAM baseline drift:** Not recorded.

### Strongest counter-case
`exp-e11-decode-truth.json` contradicts the stability implied by "+28%": full-residency reps are `[161.1, 149.03, 146.03, 48.51, 153.51]` tok/s (pool 0.000 on every rep, including the collapse) while auto reps are `[137.02, 92.16, 116.9, 132.07, 112.02]`. Mean delta is only +11.53% because full rep3 collapsed to 48.51 tok/s despite pool=0.0/10240 slots. The non-collapsed full mean is 152.42 (consistent with e12), but the claim omits that full residency at 0 MiB free can still collapse catastrophically. e11 auto also shows high variance (92.16–137.02). Artifact naming is also misleading: `ctxsweep-repro327_ctx8192.txt` contains 124.69 tok/s (9280 slots, 463 MiB free), not 327 tok/s; the actual 327 tok/s case is `clean-full_0-0.txt`.

### Required action
- Qualify the claim: "eliminates CPU pool work (0.0 ms, 0 dispatches) and yields ~152 tok/s median when stable (+28.1% vs 118.6 auto in e12, n=4), but full-residency/0-MiB runs can still collapse (e11 rep3 48.51 tok/s with pool=0.0) — the 0-MiB operating point is not proven stable."
- Do not cite `ctxsweep-repro327_ctx8192.txt` as a 327 tok/s artifact; it is a 124.69 tok/s auto/9280-slot run.
- Record GPU exclusivity/lock status in future run artifacts.

## r-001b — Filled residency combined with 8 slots causes WDDM sysmem fallback and throughput collapses to 22-48 tok/s.
VERDICT: DISPUTED

### Evidence check
- Opened: `C:\Strata-Qwen4-Bench\raw\exp-e13-multislot.json`, `C:\Strata-Qwen4-Bench\raw\exp-e8-safe.json`.
- e13 (8 slots, 4 reps/arm, all `ok=8`, all `quality=3/3`): `fill_fp16_r0..3` aggregate = [36.3, 39.7, 22.4, 27.1] tok/s (median 31.7, min 22.4, max 39.7), vram_free=0, 10240/10240 resident. `auto_fp16` = [150.2, 192.3, 208.4, 209.5] (median 200.4). `fill_int8` = [89.5, 48.0, 190.3, 36.3] (median 68.8, min 36.3, max 190.3) — **bimodal**, not a steady collapse. `auto_int8` = [219.6, 217.7, 211.8, 213.6] (median 215.6).
- e8 (8 slots, 5 reps/arm, all ok=8): `C_int8_9800` (100% resident, vfree=0) = [244.5, 224.9, 193.3, 48.0, 45.4] (median 193.3). `D_int8_10400` = [249.5, 246.3, 35.4, 47.9, 40.7] (median 47.9). `E_int8_10240_r320` = [249.0, 246.6, 34.4, 31.5, 31.9] (median 34.4). `A_stock` (auto fp16, ~293-372 MiB free, 80.9% resident) = [200.4, 218.9, 225.0, 208.1, 197.1] (median 208.1). `B_int8auto` (166-547 MiB free) = [224.1, 222.7, 185.1, 221.4, 213.5] (median 221.4).
- The "22-48 tok/s" range is real for collapsed reps, but it is not the whole distribution.

### Confounders tested
- **Is vram_free=0 the mechanism?** Correlated but not proven causal. e8 shows vfree=0 arms can run at 244-249 tok/s (C rep0/1, D rep0/1, E rep0/1) and then collapse on later reps (C rep3/4 at 48.0/45.4). Same config, same vfree=0, different outcome => 0 MiB free is a risk factor, not a sufficient deterministic mechanism. No WDDM/sysmem telemetry is present in either JSON.
- **Steady state vs pathological reps?** Pathological/intermittent. e8 C/D/E show a clean bimodal split (fast ~193-250 vs collapsed ~31-48). e13 fill_int8 includes a 190.3 tok/s rep (nominal) alongside 36-90 tok/s reps.
- **Expert thrash (misses -> CPU pool) vs WDDM?** Cannot distinguish from these artifacts. Neither e13 nor e8 records pool ms, miss rate, or CPU-pool dispatch counts for collapsed arms. The "pool thrash" alternative is untested.
- **Quality measured in the same collapsed run?** Yes by record structure: each row carries `ok`, `quality`, and `aggregate_tok_s` together (e.g. e13 fill_fp16_r2: ok=8, quality=3/3, aggregate 22.4). But "quality 3/3" is a very small check (3 items) and does not rule out degraded generation beyond those items.

### Strongest counter-case
The collapse is real and dangerous, but the mechanism is misdiagnosed/overstated. Evidence supports: "100%-resident + 8-slot configurations at ~0 MiB VRAM free are unstable and can collapse to 22-48 tok/s." It does NOT support "causes WDDM sysmem fallback" as a demonstrated mechanism (no sysmem/WDDM counter captured), nor "collapses to 22-48 tok/s" as a deterministic outcome (e8 shows 244-249 tok/s on the same 0-MiB 100%-resident arms; e13 fill_int8 shows 190.3 tok/s). A viable-but-fragile configuration may have been wrongly excluded if the rule is stated as absolute.

### Required action
- Restate as: "Filled residency + 8 slots at 0 MiB VRAM free is **unstable/bimodal** (observed 22-48 tok/s collapses, but also 190-249 tok/s runs under identical nominal settings). Mechanism unknown — WDDM sysmem fallback is a hypothesis, not measured."
- To confirm mechanism, rerun collapsed/nominal arms while capturing per-run pool-ms/miss counters and WDDM/VRAM residency telemetry (e.g. `nvidia-smi`/WDDM local/host memory counters during the run).
- Do not treat "vfree=0 => collapse" as deterministic; treat it as a reliability hazard.

## r-001c — The 152 vs 327 tok/s discrepancy is entirely explained by speculation acceptance (1.02 vs 3.35 tokens/round) caused by prompt-repetition lookup drafting, not by a real performance difference.
VERDICT: DISPUTED

### Evidence check
- Opened: `C:\Strata-Qwen4-Bench\raw\clean-full_0-0.txt`, `C:\Strata-Qwen4-Bench\raw\clean-ab.json` (also `C:\Strata-Qwen4-Bench\raw\clean-shipped_512-0.txt` and the two ctxsweep repro logs). `C:\Strata-Qwen4-Bench\research\runs\qwen4-ada-campaign\CONFIG-AUDIT.md` **does not exist** at the cited path (and no `*CONFIG*AUDIT*` file was found under `C:\Strata-Qwen4-Bench\research`).
- clean-full_0-0 ("327" case): 64 tokens / 195.5 ms = **327.37 tok/s**; 20 rounds of 4, drafts accepted 47/47 (1.000), **3.35 tokens/round**; accepted per round `0:4 1:0 2:1 3:15`; prompt is a 359-token repeated paragraph (`A long prompt ... 4098 ... 13514 ...` repeated 12x) plus a question; output is the same question text repeated (64 tokens = 5 repetitions of the 12-token question + leading newline). Lookup drafting is clearly replaying prompt content.
- ctxsweep-repro152 ("152" name, actual 145.75 tok/s): 128 tokens / 878.2 ms = **145.75 tok/s**; 126 rounds of 4, drafts accepted 2/2, **1.02 tokens/round**; novel 17-token prompt, novel answer. (The 327-named ctxsweep file is 124.69 tok/s, 1.02 tpr — also novel.)
- Arithmetic: 327/145.75 = 2.246x. tok/round ratio = 3.35/1.016 = 3.30x. round-cost ratio = 9.775ms/6.97ms = 1.40x (327 case has *higher* ms/round). So tok/s gain is explained by tokens/round (3.30x) offset by slower rounds (1.40x), net ~2.35x. The acceptance-rate explanation is directionally right.

### Confounders tested
- **Do runs differ only in prompt content/context capacity?** No. clean-full_0-0 differs from the 152 ctxsweep run in multiple material ways: prompt length (359 vs 17 tokens), prompt content (repeated vs novel), generated length (64 vs 128), decode rounds (20 vs 126), cache slots (10054 vs 10240), VRAM free (211 MiB vs 0 MiB), prefill path (431 ms / 832 tok/s vs 308 ms / 55 tok/s), and the 152 log used "100% VRAM resident: zero-doorbell graph" at 0 MiB free while the 327 log had 211-217 MiB free. clean-ab "full" arm also differs from "shipped" by reserve (0 vs 512 MiB) and slot count (10054-10081 vs 9575-9580).
- **327 prompt actually repeating / lookup drafting valid?** Yes. Output tokens repeat the question sequence (`198 623 799 11316 ... 30` repeated). Suffix drafts show 16 windows, 47/47 accepted — consistent with prompt replay.
- **Arithmetic consistency?** Yes. 20 rounds * 3.2 tok/round = 64 tokens; 195.5ms/64 = 3.055 ms/tok = 327.4 tok/s. Consistent.
- **Is 152 itself depressed?** Plausible. The 152 ctxsweep ran at 0 MiB VRAM free with the zero-doorbell graph; e11 shows 0-MiB full-residency runs can collapse (48.51 tok/s outlier) and are unstable. clean-ab shipped(512) averaged 289.5 tok/s on the *same repeated prompt* (same 3.35 tpr regime) with 9575-9580 slots/512 MiB reserve, while full(0) averaged 323.2 tok/s — an 11.6% delta within the same prompt regime, confounded by slot count/reserve.

### Strongest counter-case
The claim says "entirely explained by speculation acceptance..." but the compared artifacts are not a single-variable prompt-only A/B. The 152-vs-327 numbers come from runs that also differ in context occupancy, slot count, VRAM headroom, generated length, and engine path details. The acceptance-rate mechanism explains most of the 2.25x gap (and is arithmetically sound), but "entirely" is too strong: round cost also differs by 1.40x in the opposite direction, and the 0-MiB "152" setup is independently suspect. Also the cited `CONFIG-AUDIT.md` is missing, so the audit trail for "differ ONLY in..." is absent.

### Required action
- Reword to: "Largely explained by speculation acceptance (1.02 vs 3.35 tokens/round) due to prompt-repetition lookup drafting; round cost moved the opposite way (9.78 vs 6.97 ms/round). The compared runs also differed in slots/headroom/prompt length/generated length, so the gap is not a clean single-variable attribution."
- Restore or correct the `CONFIG-AUDIT.md` reference (missing at cited path).
- For a clean isolation, run novel-vs-repeated prompt on identical config/slots/reserve/ctx/gen length and report tpr, ms/round, and tok/s.

## r-001d — INT8 KV is quality-safe: 8/8 task accuracy vs fp16 8/8, mean divergence at 14.2 tokens (after the answer completes).
VERDICT: HOLDS WITH CAVEATS

### Evidence check
- Opened: `C:\Strata-Qwen4-Bench\raw\kv-quality.json`, `C:\Strata-Qwen4-Bench\kv_quality.py`.
- Recomputed from JSON (8 tasks): fp16 correct 8/8, int8 correct 8/8. Token-identical continuations 3/8 (`arith2`, `code`, `unit`). LCP per task: factual 11/16, arith 8/12, arith2 8/8, reason 7/8, json 22/24, code 40/40, list 6/16, unit 12/12. Mean LCP = 14.25 tokens (claim states 14.2; minor rounding difference). Median LCP = 9.5.
- "Divergence after the answer completes" holds for most but not perfectly cleanly: `factual` diverges at token 11 (after "Paris..." answer is present — borderline but answer-correct). `list` diverges at token 6 (after "red" appears in both, but formatting diverges very early: newline/bold). `json` diverges at token 22 (after the requested object is complete; next example diverges). `reason` diverges at token 7 ("valid deduct" vs "valid syl") after "animals.".

### Confounders tested
- **Task sensitivity:** Low. Suite is 8 short greedy tasks (factual recall, 2 arithmetic, syllogism, JSON copy, trivial code, list, unit conversion). It would miss: long-context reasoning degradation, multi-step chain-of-thought drift, coding correctness beyond a trivial function, instruction-following under long generations, larger arithmetic, and rare/logprob-level shifts. All prompts are short and answers complete within 8-40 tokens.
- **Statistical power:** n=8 tasks, 1 run each, no repeats. "8/8 vs 8/8" supports "no detected regression on this tiny suite," not "quality-safe" generally. A single failure would swing accuracy by 12.5 points; confidence interval is wide.
- **LCP dominated by long tasks?** Partly. `code` LCP 40 (identical, full length) and `json` LCP 22 inflate the mean. Median is 9.5; 4/8 tasks diverge within the first 11 tokens. Divergence is early in several tasks even when the checked answer token/string is present.
- **Repeat runs / sampling vs precision?** No. Each task run once per precision (`run()` called once for fp16, once for int8). Greedy decoding removes sampling randomness, which is appropriate, but there is no control for run-to-run engine nondeterminism.

### Strongest counter-case
The suite is too small and too easy to license "quality-safe" as a general claim. It shows INT8 KV did not break 8 short checked answers under greedy decode; it does not show parity on long generation, long context, or harder tasks. The "mean divergence at 14.2 tokens (after the answer completes)" is cosmetically true on average but masks early divergence (LCP 6-8 on 4 tasks) and is inflated by one fully-identical long sample (`code`, 40 tokens).

### Required action
- Reword to: "INT8 KV matched fp16 on 8/8 short greedy checkable tasks (n=8, 1 run each); token streams diverged in 5/8 cases (mean LCP 14.25, median 9.5), generally after the checked answer appeared. Evidence is insufficient to claim general quality safety."
- If INT8 KV is a recommended default, add a harder/longer suite (multi-step math, longer code, long-context QA, >=3 repeats, and at least one perplexity or logprob-drift measurement).

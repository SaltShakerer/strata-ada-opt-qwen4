# Negative Results — Qwen4-35B-A3B Ada Optimization Campaign

**Subject:** Every failed, falsified, or rejected hypothesis from the Qwen4 UD-IQ2_S / Qwen4-35B-A3B optimization campaign on an RTX 4090 Laptop (16 GiB VRAM, sm_89, 76 SMs, measured 460 GB/s sequential read; i9-13950HX; 31.65 GiB RAM; Windows 11 WDDM).

**Why this document exists.** The positive results ([CONTRIBUTIONS.md](./CONTRIBUTIONS.md)) are only trustworthy alongside the record of what did **not** work, why, and what each failure rules out architecturally. Several of these negatives are as load-bearing as the wins: two of them (N-01, N-04) overturned the campaign's own earlier conclusions, and one (N-12) is a catalogue of measurement defects that would otherwise have been published as findings.

**Campaign source tree:** `C:\Strata-Qwen4-Bench\src\strata` on `q4-ada-opt` at **`aed0711`** (base `119f81f`, Strata v0.2.26). No engine patch beyond `aed0711` was adopted; the negatives below are why.

---

## Verdict legend

| Verdict | Meaning |
|---|---|
| **FALSIFIED** | The hypothesis is false; a mechanism or measurement disproves it. |
| **REJECTED** | The change measures as harmful or fails an adoption gate, even if the mechanism is real. |
| **NEUTRAL (NULL)** | Measured within noise; no adoption value. |
| **NO-GO (EXTERNAL)** | Infeasible/undesirable for reasons outside the engine (dependency, workflow, platform). |
| **CORRECTED** | The claim was published and then found wrong; the correction is the result. |

Each entry gives: hypothesis → verdict → exact evidence → root-cause mechanism → architectural implication → primary artifacts → review status.

---

## N-01 — Stock `UD-IQ2_S` + Unpatched MTP Eviction Cliff (Phase 1 "MTP loses by ~2×")

**Verdict: FALSIFIED (as an MTP verdict) — it was an eviction artifact plus a flag confound.**

**Hypothesis.** "MTP does not beat lookup-only even after the 1 GiB leak is fixed; keep MTP off the shipping path."

**Evidence.** Phase 1 width sweep (`n=2` medians, ms/round, lower better):

| prompt | lookup spec2 | mtp k=1 | mtp k=2 | mtp k=3 |
|---|---|---|---|---|
| prose | **7.28** | 10.65 | 11.46 | 10.76 |
| code | **9.42** | 18.08 | 17.90 | 17.46 |
| copy | **9.92** | 17.08 | 18.60 | 17.32 |

MTP also cost ~1,800 slots (9,701 → 7,897). This produced the ESC-001 recommendation to keep MTP off the shipping path.

**Root-cause mechanism.** Two independent confounds:

1. **Eviction, not drafter cost.** At 1,933 MiB the stock drafter blob displaced ~1,800 experts into the CPU pool. The `ms/round` penalty was the CPU expert pool, not the speculative window. The 1,031 MiB sidecar cut (C-01) leaves a 902 MiB drafter that fits inside the 2,009 MiB free window, so the expert set stays **10,240/10,240 in every row**.
2. **Duplicate `--spec` flag.** The Phase 1 command appended `--spec 4 --spec-min-p 0.5` *after* the profile's `--spec {1,2,3}`; the parser takes the last one, so the "spec1/2/3" arms were not distinct width arms at all (caught in `r-003-phase1` C4; `generate.cpp:4210` last-wins). The harness now builds exactly one `--spec` and asserts `spec_count == 1`.

**Architectural implication.** MTP is not intrinsically a cost on this model — it is a *fit* problem. At full residency it is a **−18.7% / −32.5% / −19.0%** per-token win (ESC-003 Arm B). Any future MTP verdict must be taken with zero eviction and one `--spec`.

**Primary artifacts:** `ESC-001 §2` (`<BENCH_ROOT>/swarm/escalations/ESC-001-phase1.md`), `ESC-003 §1 / ARM-B-RESULT.md` (`<BENCH_ROOT>/swarm/phase2b/ARM-B-RESULT.md`), [r-003-phase1 C4](results/reviews/r-003-phase1-review.md) (label confound), [r-009 C1](results/reviews/r-009-phase2b-review.md) (corrected result **VERIFIED**).

---

## N-02 — Full `UD-IQ1_M` Expert Quantization (+4.00% PPL)

**Verdict: REJECTED (a measured price, gated against).**

**Hypothesis.** A −26.1% expert-byte reduction (10.672 → 7.891 GiB) is worth taking to buy residency/slots.

**Evidence.** 46,620-token corpus, **0 duplicate paragraphs, 0 duplicated 13-token windows**, 64 chunks × 512 ctx = 32,768 scored tokens, paired per chunk: IQ2_S **10.7061** vs IQ1_M **11.1342**; Δ **+0.039208 nats = +4.00% PPL**; se 0.006408; **z = +6.118** → decisive. Loss recovered exactly from the cumulative series (`loss_n = n·lnPPL_n − (n−1)·lnPPL_{n−1}`). This superseded the earlier 15,944-token result (+4.25%, z≈1.28) which had the right sign but no power (N-12 item 3).

**Root-cause mechanism.** Gate/up displacement of relRMS **0.42–0.56**, down displacement relRMS 0.309–0.355 (cos 0.938–0.954). The gate/up difference is the dominant term; it is a genuine quantization-cost trade, not a layout bug.

**Architectural implication.** The capacity axis is **not** free. The quality-neutral way to get most of the capacity gain is the **Hybrid pack** (9.016 GiB, −15.5%, p=1.0000 on task accuracy), not full IQ1_M. Any future "fewer expert bytes" proposal must clear the same 32K-token paired PPL gate.

**Primary artifacts:** `ESC-002 §1.2` (`<BENCH_ROOT>/swarm/escalations/ESC-002-phase2a.md`), `ppl-corpus-40k.json` (`<BENCH_ROOT>/swarm/phase2a/ppl-corpus-40k.json`), [r-005 P2](results/reviews/r-005-phase2a-review.md) (**VERIFIED**).

---

## N-03 — `STRATA_HC_Q4=1` (4-bit Hyper-Connection Weight Compression)

**Verdict: REJECTED — and the shipped kernel carried a correctness defect that had to be fixed before it could even be measured.**

**Hypothesis.** 4-bit `hc_*_down`/`hc_*_up` would free ~140–180 MiB per round (≈6.2% of a 6.6 ms round) for a tolerable quality cost.

**Evidence.**

1. **Defect (found before measuring).** `gr_quantize_q4_1_kernel` called `__shfl_xor_sync(0xffffffffu, q, 1)` **inside `if ((lane & 1) == 0)`** — the mask promises 32 lanes, only 16 execute it, undefined behaviour on Volta+. About half the packed nibbles were garbage. Measured consequence before the fix: `delta/quality.py` **0/72**, deterministic ids diverging at position 0 (`11344, 34830, …` vs `271, 760, …`). The blueprint's "checked bit for bit against the plain read" was not true of the shipped kernel. One-line fix hoisted the shuffle out of the branch.
2. **Post-fix, honest numbers.** +320 MiB VRAM freed (0.20 GiB Q4_1 released 0.33 GiB Q8_0), converting on the non-resident pack to **+300 expert slots (9,608 → 9,908)**. Speed on the fully resident Hybrid pack is within noise. Quality: **60/72 vs 63/72**; the pooled McNemar p=0.25, but **all three regressed trials are the same task — `agentic_stock_value`, 3/3 → 0/3**. A 100% failure of one task is a reproducible capability loss, not sampling noise.
3. **The measurement error that explained it.** Worker 9 reported per-32-block "kurtosis 9–177" and reasoned that a few outlier blocks dominate the scale. Worker 10 showed that is the **uncorrected fourth-moment sum `Σz⁴`** (a Gaussian gives 3·n = 96 at n=32); the **unbiased kurtosis is 3.69 (p50 3.20)** — essentially Gaussian. So the Q4_1 cliff is ordinary 17-level rounding spread evenly over every block, not concentrated outliers. Measured Q4_1 error is **21.5× Q8_0**, end-to-end `mixed` error 1.01e-1 vs 4.86e-3.

**Root-cause mechanism.** These matrices are Gaussian, so a 4-bit block scale is set by ordinary range, and every value loses ~2 effective bits. No structural fix recovers it: IQ4_NL (1.02e-1) and Q4_K (1.18e-1) are no better; an exact orthogonal FWHT-128 rotation improves Q4_1 by only **13%** (not 3–5×) because the outliers are not the problem; peeling the max per block gains 1.3–1.5× but is beaten by a plain wider code at fewer bytes.

**Architectural implication.** HC weight reduction is a smooth, log-linear byte/error curve with **no knee below ~6× Q8_0**. 4-bit HC is a cliff, and the switch stays off. The reusable part is the **+300-slot mechanism**; the precision-safe successor is Q6_0/Q7_0 (N-04).

**Primary artifacts:** `swarm/phase2b/ARM-C-RESULT.md`, `swarm/phase2/HC-Q4-BLUEPRINT.md`, `swarm/phase2/HC-PRECISION-BLUEPRINT.md` (§1–§2), [r-009 C4/C4b](results/reviews/r-009-phase2b-review.md) (defect + rejection **VERIFIED**; post-fix id dump not checked in), [r-008-hc-q4](results/reviews/r-008-hc-q4-review.md) (3,789 B read-only static audit — verified layout/indexing and flagged loader cleanup, while missing the divergent warp-shuffle UB that empirical runtime parity/quality gating caught).

---

## N-04 — `STRATA_HC_Q6=1` (6-bit Hyper-Connection Weight Compression)

**Verdict: REJECTED — two independent adoption-gate failures despite the best byte/error point on the curve.**

**Hypothesis.** Q6_0 (26 B/32, −23.5%, 80 MiB) is the Pareto knee: keep most of the byte win without the Q4_1 cliff.

**Evidence.**

1. **Defect (found, fixed, kept).** The 6-bit hunk replaced `gr_mid_q8_kernel`'s *header* with the new Q6 up-kernel's header, orphaning the old parameter list at `fused_gr.cu:3181` (`const float* __restrict__ ssg) {`) and deleting the kernel body's declaration while line 4311 still calls `gr_mid_q8_kernel<T>` — **build fails**. The hunk anchor was repaired and the patch regenerated (40,978 B, applies cleanly at `-p1`). The Q6 quantizer itself mirrors the Q8 reference correctly (full-mask shuffle, 26 B block = fp16 `d` + 24 B payload, 3-byte lanes).
2. **Speed/VRAM.** Neutral (±0.2% ms/round on Hybrid); **+288 MiB free VRAM**; on IQ2_S **+300 slots (9,608 → 9,908)**. With MTP k=2 it is **+1.0…+1.8% worse** and the drafter **degrades: acceptance 0.943 / 1.000 / 0.971 → 0.865 / 1.000 / 0.846**.
3. **Parity FAIL.** `--deterministic` token ids differ from Q8_0 — expected for a lossy requantization, but the Parity Law admits no exception.
4. **Replicated capability collapse.** `delta/quality.py` n=5 was actually *better* overall (**115/120 vs 105/120**), so the n=1 intelligence run was replicated before judging: `long_edit_debug 3/3 → 0/3`, `json_strict_build 3/3 → 0/3`, `long_edit` **3/6 → 0/6**. A 6/6 → 0/6 collapse on replicated runs is capability loss, not noise. Reverted cleanly; `q4-ada-opt` has no Q6 commit.

**Root-cause mechanism.** Q6_0 changes the *weights*, so it cannot preserve token parity; its measured error is **6.32× Q8_0** weight-level / ~4.0× end-to-end `mixed`. The aggregate accuracy gain hides a single-category collapse — the same failure mode as Q4_1, at smaller magnitude.

**Architectural implication.** Aggregate task scores cannot adjudicate a quantization change; a replicated per-task collapse vetoes it. On this curve the only setting inside ~3× Q8_0 is **Q7_0 × Q7_0** (−11.8%, 50 MiB, 2.85×) and it still fails bitwise parity. The dual target (≤3× error **and** ≥23% bytes) is **infeasible** on these Gaussian matrices.

**Primary artifacts:** `ESC-004 §3.3` (`<BENCH_ROOT>/swarm/escalations/ESC-004-phase3-final.md`), `HC-PRECISION-BLUEPRINT §3–§4, §7` (`<BENCH_ROOT>/swarm/phase2/HC-PRECISION-BLUEPRINT.md`), [profiles/README.md](profiles/README.md) (ship list excludes it).

---

## N-05 — "Arm A" Bitwise Micro-Kernel Stack

**Verdict: NEUTRAL (NULL), with `R1` a measured regression.**

**Hypothesis.** A stack of bitwise-safe kernel/prefetch changes (`sm89-dense-head` `STRATA_HEAD_ROWS2=1`, `sm89-down-512` `STRATA_DOWN_512=1`, `sm89-hc-fusion` `STRATA_HC_FUSE_ADA=1`, `verify-zero-sync` `STRATA_L2_PF=1`) would recover part of the 1.43× measured/floor gap.

**Evidence.** 2 packs × 6 arms × 3 prompts × 3 reps (108 rows), Hybrid canonical 100% resident:

| arm | prose | code | agentic | verdict |
|---|---|---|---|---|
| `R1` `STRATA_L2_PF=1` | **+2.0%** | **+4.6%** | **+1.0%** | **regression, non-overlapping** |
| `head` `STRATA_HEAD_ROWS2=1` | −0.5% | +0.7% | −0.6% | neutral |
| `hcfuse` `STRATA_HC_FUSE_ADA=1` | −0.1% | +1.5% | −0.2% | neutral |
| `grwide` / `grv3` | ±1.1% | ±0.3% | −1.0% / 0% | neutral |

All four pass `--deterministic` parity **3/3**. Re-measured IQ2_S with the drafter forced off (`--suffix-draft 0`, tpr exactly 1.00): every arm within **±2.5%**, all overlapping. `verify-zero-sync-or-graph.patch` was itself **corrupt** (hunk counts `-1769,9` / `-3294,6` for 6- and 8-line hunks) and fixed on disk. `sm89-dense-head` was additionally found to act only on `ncols == 1` (T=1 decode), not on multi-token verify batches.

**Root-cause mechanism.** Launch/occupancy is **not** the limiter at full residency. The round's dominant hyper-connection stream already runs at **94.6% of measured bandwidth** (C-04), so an L2 prefetch has nothing to hide behind; the LM head is ~22% of bytes and ~9.6% of round time; and the 40-layer graph is already captured, so there are no launch bubbles to remove. `R1` regresses because the prefetch competes with the next layer's expert blobs in a 48 MB L2.

**Architectural implication.** The residual 1.43× is per-GEMV achieved bandwidth (small, latency-bound reads landing at ~half of peak) plus a ~0.28 ms profiler-inflated HC stall (N-12 item 4), **not** launch overhead. Kernel micro-tuning at the launch boundary has no headroom; a real win needs fewer bytes or a new `record_window` topology (two-position pipelining), both outside this campaign's scope.

**Primary artifacts:** `ESC-003 §2` (`<BENCH_ROOT>/swarm/escalations/ESC-003-phase2b.md`), `SM89-KERNELS-BLUEPRINT.md` (`<BENCH_ROOT>/swarm/phase2/SM89-KERNELS-BLUEPRINT.md`), `HC-FUSION-BLUEPRINT.md §2–§6` (`<BENCH_ROOT>/swarm/phase2/HC-FUSION-BLUEPRINT.md`), [r-009 C3](results/reviews/r-009-phase2b-review.md) (**VERIFIED**), [r-006](results/reviews/r-006-sm89-kernels-review.md) and [r-007](results/reviews/r-007-hc-fusion-review.md) (patch caveats).

---

## N-06 — `--batch-mtp` on 4–12 Slot, 256-Token Bursts

**Verdict: REJECTED for bursts (armed and real, but counter-productive).**

**Hypothesis.** Per-slot MTP drafters would scale a concurrent fleet.

**Evidence.** Cold burst, Hybrid + INT8 KV, 12 distinct ~4K prompts, 256 new tokens/lane, `n=3` warm:

| arm | slots | aggregate tok/s | decode-only | ms/batch | experts |
|---|---|---|---|---|---|
| Hybrid, no batch-mtp | 4 / 8 / 12 | **284.9 / 312.8 / 187.1** | 337.5 / 379.4 / 447.5 | 11.93 / 21.31 / 36.60 | 10,240 all |
| Hybrid + `--batch-mtp` | 4 / 8 / 12 | 253.8 / 249.3 / 245.8 | 298.6 / 294.9 / 291.8 | 13.37 / 27.32 / 41.40 | 9,945 / 9,369 / **8,792** |

That is −10.9% / −20.3% / −31.8% at 4K, plus a cost of **299–1,448 expert slots**. The engine log shows why: **`drafts accepted 0 of 0`** on every lane, while the per-slot K/V state is still resident.

**Root-cause mechanism.** A 256-token burst completes inside a single verify window, so the slot drafters never get a round in which to land a draft. The speculative windows are paid for and never used.

**The one disagreeing cell is not a rescue.** At 16K/12 slots, base collapses to 84.3 tok/s (12 lanes' prefills do not fit) while batch-mtp holds 198.5 — but that only recovers a pathological configuration to roughly the 8-slot level (base 8 slots: 232.2), and base still wins at 4 and 8 slots (−11.3% / −14.0%). Honest reading: "batch-mtp does not beat base", not "batch-mtp rescues 12 slots".

**Architectural implication.** `--batch-mtp` needs a **multi-round-per-slot** workload (≥4 turns/lane) to be judged; a burst cannot test it. No launch profile carries it.

**Primary artifacts:** `ESC-004 §2` (`<BENCH_ROOT>/swarm/escalations/ESC-004-phase3-final.md`), [profiles/README.md](profiles/README.md) (caveat 3).

---

## N-07 — CICB Chunked Prefill Interleaving (the "decode tax")

**Verdict: FALSIFIED on the decode-tax claim (parity and a prefill win are real).**

**Hypothesis.** Interleaving decode windows between prefill chunks, with a bounded window count, would remove the ~38% decode tax the concurrent read imposes.

**Evidence.** Lane A decodes 96 tokens; lane B arrives 0.35 s in with an 8,246-token prompt (`n=3`):

| arm | solo tok/s | A under B | **ratio** | B prefill |
|---|---|---|---|---|
| base | 177.6 | 30.4 | **0.171** | 3,040 ms |
| `STRATA_CICB_WINDOWS=1` | 176.4 | 26.6 | 0.151 | **2,402 ms** |
| `STRATA_CICB_WINDOWS=2` | 177.6 | 24.0 | 0.135 | 2,430 ms |

GDN parity is **12/12 identical** (the resume proof in C-09 holds). But the decoder ratio **worsens** (0.171 → 0.151/0.135, non-overlapping), against the blueprint's optimistic 0.62 estimate. The bound-window patch does buy **B's prefill −21%**.

**Root-cause mechanism.** The tax is not the *duration* of the interleaved decode but the cache-borrow/scratch contention at the boundary: giving the read a fixed number of windows does not restore the decoder's share, and the ranges move the wrong way. `decode_share` is a duration, so a fixed window count changes the dimension but not the contention.

**Architectural implication.** The CICB *prefill* win is real and adoptable; the *decode-tax removal* is not. The engine patch stays inert-by-default (`STRATA_CICB_WINDOWS` unset) and the server patch stays off (`STRATA_CICB=0`), because the server's prize (prompt-to-prompt interleaving) measured no gain. A real fix needs the decode to keep the borrow, not a scheduling knob.

**Primary artifacts:** `ESC-003 §4` (`<BENCH_ROOT>/swarm/escalations/ESC-003-phase2b.md`), `CICB-BLUEPRINT.md §2` (`<BENCH_ROOT>/swarm/phase2/CICB-BLUEPRINT.md`), [r-009 C5](results/reviews/r-009-phase2b-review.md) (**VERIFIED**), [r-003-patches §4](results/reviews/r-003-patches-review.md) (BYIELD-declined leak risk).

---

## N-08 — 16-Slot Concurrency at 16K Context on `q4_wide16`

**Verdict: NEUTRAL/REGRESSION (pays at 4K only).**

**Hypothesis.** `-DSTRATA_WINDOW_MAX_T=16` would scale fleets beyond 12 slots.

**Evidence.** `n=3`, wide-16 build: 4K, 8/12/16 slots → **334.0 / 362.8 / 361.0** decode tok/s (+8.1% 8→16), 16/16 admitted. **16K: 276.0 / 292.9 / 264.6** — 16 slots **regress** (−4.1% vs 8). Re-run at `reps=4` to obey n≥3 warm: 16 slots/16K = **264.8 median, 260.2 worst**, **117 MiB free**. On the non-wide profile, 16K 12 slots collapses to **84.3** tok/s.

**Root-cause mechanism.** 12–16 lanes' prefills do not fit alongside the KV windows and the expert cache; the card falls off the memory cliff (117 MiB free at 16 slots/16K). Memory, not code — `kWindowMaxT` is already parameterized and no source change was needed.

**Architectural implication.** Wide windows are a **4K fleet lever only**; 8 slots is the default above 4K. The slot axis is exhausted as a source of several-fold gains on a 16 GiB card.

**Primary artifacts:** `ESC-003 §4` (`<BENCH_ROOT>/swarm/escalations/ESC-003-phase2b.md`), `ESC-004 §3.2` (`<BENCH_ROOT>/swarm/escalations/ESC-004-phase3-final.md`), [r-009 C6](results/reviews/r-009-phase2b-review.md) (**HOLDS WITH CAVEATS**: n=2 warm in that pass).

---

## N-09 — `tqLLM` FNT4 Quantization

**Verdict: NO-GO (EXTERNAL) — incompatible workflow, and no density win even if it ran.**

**Hypothesis.** tqLLM's FNT4 (2.0 bpw trellis) could be adopted, or ported, to reduce expert bytes.

**Evidence.**

1. **No native path.** tqLLM's Windows guide: the MoE engines ("Flash-Next, GLM-5.3-Flash, MiniMax") are "not ported yet; run them under WSL 2". Qwen4-35B-A3B rides the Flash-Next (`qwen4exp`) engine. WSL2 is not installed on this box and is a system-level change outside the project.
2. **Encoder requires BF16 safetensors.** `fnt_quant.py` has `--bf16` required (`:780`), loads `Safetensors(a.bf16)` (`:459-463`), reads the expert tensors from it, and the encoding **cascades** (down is encoded on the inputs of the already-quantized gate/up). You cannot re-encode from `UD-IQ2_S` or `UD-IQ1_M`. Qwen4 BF16 is ~70 GB plus a capture pass that itself needs a working `qwen4exp` engine (i.e. WSL2).
3. **No density win.** FNT4 (group-512) = 130 B / 512 weights = **2.03 bpw**. IQ1_M gate/up is **1.75 bpw** (56 B/256); IQ2_XXS/IQ2_S down are 2.06–2.56. FNT4 would *grow* L0-7 gate/up by 16% and buys ~0.17 GB of the 2.890 GiB down set. Throughput is not a reason either: their own 3090 numbers put FNT4 ≈ IQ2_XS speed.

**Root-cause mechanism.** FNT's value is density at 2.0–3.5 bpw, and the campaign's target already sits below 2.03 bpw on the tensor that matters. The format also mismatches ggml's `Fmt<T>::{qk,ipb}` block model (640-group is not a ggml block).

**Architectural implication.** tqLLM is a **donor**, not a foundation: the CPU expert-kernel and `--gdn-state f16` ideas remain worth evaluating, but FNT4 is closed. Its headline 526 tok/s "verbatim extraction" is a copy ceiling of exactly the kind that produced the campaign's own spurious 327 tok/s (N-13) and must never be compared to novel-generation rates.

**Primary artifacts:** `TQLLM-PRELIM.md` (`<BENCH_ROOT>/swarm/TQLLM-PRELIM.md`), `QUANT-AND-PLE.md §A.2–A.3` (`<BENCH_ROOT>/swarm/phase2/QUANT-AND-PLE.md`), [r-003-patches §2](results/reviews/r-003-patches-review.md) (**VERIFIED**).

---

## N-10 — `--spec 1` on Native IQ Packs

**Verdict: REJECTED (hard engine constraint).**

**Hypothesis.** A true k=1 speculative arm is obtainable to isolate the drafter's per-window cost.

**Evidence.** The engine hard-rejects it: `"is a native (IQ) pack: it needs --native SHARD1, --spec T (T >= 2)"` at **`generate.cpp:6029`** (verified in source). Arm B's requested "true k=1" row is recorded as **NOT RUN** in the harness, not silently relabelled.

**Root-cause mechanism.** The native-pack generate path requires `T >= 2` by contract; `T=1` must instead be measured via `--spec-oracle` + `STRATA_SPEC_T_CYCLE`.

**Architectural implication.** Any "k=1" claim on a native pack is impossible as specified; `--spec 2` is the floor and the measured optimum. A T=1 measurement needs the oracle path, which is instrumentation, not a shipping mode.

**Primary artifacts:** `ARM-B-RESULT.md §2` (`<BENCH_ROOT>/swarm/phase2b/ARM-B-RESULT.md`), `ESC-003 §0` (`<BENCH_ROOT>/swarm/escalations/ESC-003-phase2b.md`), [r-009 C2](results/reviews/r-009-phase2b-review.md) (**VERIFIED**).

---

## N-11 — Bonsai 2.5 Long-Context Scaling

**Verdict: FALSIFIED as a long-context engine — it has a hard ~4.4K prompt ceiling.**

**Hypothesis.** Bonsai 2.5 can serve multi-turn / long-context workloads and is a competitive baseline at 371 tok/s.

**Evidence.** The server serves **4,396 tokens** and crashes at **4,800** (`bonsai_limit.py`, the suite's own k=3 profile). The failure is `cudaErrorCooperativeLaunchTooLarge` raised at **`bf16_gdn_gating_proj_kernels.cu:325`** — "too many blocks in cooperative launch"; the client sees `ConnectionResetError` / `WinError 10054`. The server process is alive after the crash, so it recovers but cannot serve the request. Consequently Bonsai scored **0/3** clean interactive runs (cannot reach turn 3) and 3/16 on the intelligence suite — a score explicitly **not** a capability measurement.

**Root-cause mechanism.** A kernel launch that assumes the whole grid is co-resident (`cudaLaunchCooperativeKernel`) exceeds the device's cooperative-launch block limit once the GDN gating projection's grid grows with prompt length. This is an *engine* defect, not a model limit.

**Architectural implication.** Bonsai is excluded from the long-context and interactive ranking on an operational ceiling. Its recorded 371 tok/s is a cold-fleet number on short prompts and is not comparable to Qwen4's interactive figures. Any 3-way claim must state the 4.4K ceiling.

**Primary artifacts:** `ESC-002 §3.1` (`<BENCH_ROOT>/swarm/escalations/ESC-002-phase2a.md`), [r-005 P7](results/reviews/r-005-phase2a-review.md) (**VERIFIED**), `RESUME-SESSION.md` (campaign log: `RESUME-SESSION.md`).

---

## N-12 — Methodological Failures & Confounders Caught and Corrected

**Verdict: CORRECTED (six defects, each with the fix that replaced it).**

These are the campaign's own errors. They are recorded because each one produced a plausible-looking result that was wrong, and because the fixes are now standing rules.

**1. Seven-agent contention → a false "HTTP costs 4× on prefill" claim.** Six background experiments were queued against one GPU while seven agents ran; RAM fell to **0.7 GB**, a 2-client burst took **533 s**, and prefill read **36 tok/s**. That produced "658 tok/s prefill on the HTTP path" vs ~2,256–3,287 direct — which looked like a 3.4–4.9× serving penalty. A clean re-test on an idle machine, GPU lock held, showed **no penalty**: direct 2,030–2,326 vs HTTP 2,151–2,440 tok/s. *Fix:* one experiment at a time; retire agents before benchmarking; discard any run with <4 GB free RAM or a foreign `strata.exe`. Recorded in `CONTENTION-FAILURE.md` (`<BENCH_ROOT>/swarm/CONTENTION-FAILURE.md`).

**2. `prompt_n` vs `cache_n` misread.** Read as (total, reused) instead of **(fresh, reused)**, which yielded `reuse_pct` values above 100% (10,756%). The fields mean the fresh read and the reused prefix; an 8-turn, 3,374-token conversation resumes having read **21 tokens**. *Fix:* field meanings stated in `AGENTIC-CACHE.md` (`<BENCH_ROOT>/swarm/AGENTIC-CACHE.md`); `reuse_pct > 100` is now a red flag.

**3. 15K PPL corpus wraparound / under-powering.** The corpus is 15,944 tokens; `-c 512 --chunks 32` asks for 16,384 and **silently scores less**, and at `-c >= 1024` the window wraps and PPL degenerates to ~1.012. Every prior PPL number came from a window that could not support its claim; |z| < 1.3 everywhere. *Fix:* a 46,620-token, zero-duplicate 40K corpus scoring 32,768 tokens, giving the decisive **z = +6.118** (N-02).

**4. The `0.278 ms` `hc0 norm` profiler-stamp artifact.** The interval `gap(at(l,27), at(l,0))` contains **no kernel**; it is a layer-boundary gap. The profiler manufactures most of it: `prof_on_` fires **~26 stamp nodes per layer** (~1,000–1,560 one-thread `<<<1,1>>>` kernels per window) and disables `sh_fork`, the L2-prefetch forks, and the DF-branch mixer — so the profiled schedule is **strictly more serial** than production. Variance 0.176–0.309 ms across reps corroborates dispatch/drain, not bandwidth. *Fix:* proposed `STRATA_PROF_AS_PROD=1` to stamp while keeping the production schedule; **strike 0.278 ms from the ledger** or re-measure; the only real headroom there is the 1–3% prefetch patch.

**5. `suite_longctx` char/tok overshoot and min/max bug.** `CHARS_PER_TOKEN = 3.9` overestimates; the real ratio is **3.7881** (4 lengths measured), so 131,072 × 3.9 chars arrived as **~134,292 tokens** against a 131,072 window and were refused (the engine never truncates) — "128K is a suite bug, not a model limit". Separately, `summarise` labels its **minimum** `ms/round` as `ms_per_round_worst`. *Fix:* size in tokens, measure with `llama-tokenize`, correct the ratio; recompute true worst (128K **4.795**, 64K **4.871**). Recorded in `ESC-002 §3.1` (`<BENCH_ROOT>/swarm/escalations/ESC-002-phase2a.md`) and `ESC-004 §5` (`<BENCH_ROOT>/swarm/escalations/ESC-004-phase3-final.md`).

**6. Paired-discordance narrative mismatch (intelligence suite).** ESC-002 stated the 16-task intel comparison as "A 3, B 2, both fail 3 → p = 1.0000". Raw-row recompute gives **A (IQ2_S) better 3, Hybrid better 0, both fail 3 → exact McNemar p = 0.25**. The direction and non-significance are unchanged, but the discordant-cell narrative was wrong. *Fix:* recompute the 2×2 table from raw rows, not from the summary sentence.

**Primary artifacts:** `CONTENTION-FAILURE.md` (`<BENCH_ROOT>/swarm/CONTENTION-FAILURE.md`), `AGENTIC-CACHE.md` (`<BENCH_ROOT>/swarm/AGENTIC-CACHE.md`), `ESC-001 §0` (`<BENCH_ROOT>/swarm/escalations/ESC-001-phase1.md`), `HC-Q4-BLUEPRINT §3` (`<BENCH_ROOT>/swarm/phase2/HC-Q4-BLUEPRINT.md`), `ESC-004 §5` (`<BENCH_ROOT>/swarm/escalations/ESC-004-phase3-final.md`), [r-005 P1](results/reviews/r-005-phase2a-review.md).

---

## Additional falsified hypotheses (preserved for completeness)

### N-13 — "327 tok/s" single-stream figure was prompt self-replay

**Verdict: CORRECTED (self-replay artifact).** `raw/clean-full_0-0.txt`: 64 tokens / 195.5 ms = **327.37 tok/s**, **3.35 tokens/round**, 47/47 drafts accepted — but the prompt was a 12× repeated paragraph and the output repeated the prompt. Round cost was **9.775 ms** vs 6.97 ms for the novel-text case, so the apparent 2.25× is tpr 3.30× offset by 1.40× slower rounds. The earlier claim that the 152-vs-327 gap was "entirely explained by acceptance" was also overstated: the compared runs differed in slots, headroom, prompt length, and generated length (`r-001c` DISPUTED). *Implication:* a tok/s number that moves without `ms/round` moving is a prompt property (the Measurement Law, C-10).

**Artifacts:** [r-001c](results/reviews/r-001-verdict.md), [MEASUREMENT-LAW.md](scripts/MEASUREMENT-LAW.md).

### N-14 — Bonsai's 3/16 intelligence score was partly a harness artifact

**Verdict: CORRECTED (two causes, only one of them the model).** Bonsai scored 3/16, 0/8 code. Two diagnosed causes: (1) the engine crash (N-11) killed the server mid-run; (2) the harness's non-greedy `re.search(r"```python…")` matched a **quoted** fence in Bonsai's reasoning and returned `""` — proven by regrading `py_debug_offbyone`'s complete 427-char reply to **PASS 4/4**. Eight further replies were genuinely truncated by inline thinking and stay counted. *Implication:* the Bonsai number is not a capability measure and must be reported with both causes.

**Artifacts:** `ESC-002 §3.3` (`<BENCH_ROOT>/swarm/escalations/ESC-002-phase2a.md`), [r-005 P8](results/reviews/r-005-phase2a-review.md).

### N-15 — "GPU/CPU expert overlap never engages" (R4 = 0 of 0) is a dead counter

**Verdict: FALSIFIED (as a decode lever).** `--stats` reported `R4 overlap 0 of 0 layers`, read as "the intended overlap never engages". In fact the counter is dead on native packs (`session_loop` unused), and `verify.cpp` already overlaps ~84% of the CPU pool (`swarm/beta/REPORT.md`). More decisively, at 100% residency the CPU pool is **exactly 0.000 ms/token**, so there is nothing to overlap. *Implication:* the "largest genuine decode win, untouched" open item was based on a dead counter; at full residency the lever does not exist.

**Artifacts:** `NEON-LEAD-STATE §2` (campaign log: `NEON-LEAD-STATE.md`), `CAMPAIGN.md §4` (campaign log: `CAMPAIGN.md`), `DECODE-ANATOMY §0.1` (`<BENCH_ROOT>/swarm/phase2/DECODE-ANATOMY.md`).

### N-16 — "CUDA graph capture is disabled on native packs"

**Verdict: FALSIFIED (premise).** The window graph — the whole 40-layer chain — is captured **unconditionally** at `verify.cpp:3829` (`cudaStreamBeginCapture`), logged at `verify.cpp:3972` ("captured the N-token window … in X ms"). The `!native_pack` gate at `generate.cpp:11460` excludes only the second-level per-*token* graph. *Implication:* "enable CUDA graphs" is already banked; there are no launch bubbles to remove, so the 1.43× gap is arithmetic/bandwidth, not dispatch.

**Artifacts:** `DECODE-ANATOMY §0.3` (`<BENCH_ROOT>/swarm/phase2/DECODE-ANATOMY.md`), [r-004 §2](results/reviews/r-004-decode-review.md) (**VERIFIED**), [r-003-phase1 C1](results/reviews/r-003-phase1-review.md) (**VERIFIED**).

### N-17 — "PLE SSD I/O is a decode bottleneck"

**Verdict: FALSIFIED (PLE is fully overlapped).** `mmap` and `ram` modes remove **100%** of the reported 128.7 ms "blocked" time and change `ms/round` by **0.03 ms**. `DirectFile` already opens with `FILE_FLAG_NO_BUFFERING | FILE_FLAG_OVERLAPPED | FILE_FLAG_RANDOM_ACCESS` and the reader issues prefetch tickets a window ahead over IOCP; `gather_batch` satisfies requests from prefetch slots before falling back to a fresh ticket. *Implication:* PLE I/O is not a decode lever (the real PLE defects are B3/B4 in C-09, which affect residency and sector alignment, not decode speed).

**Artifacts:** `ESC-001 §1.3` (`<BENCH_ROOT>/swarm/escalations/ESC-001-phase1.md`), `QUANT-AND-PLE §B.1–B.2` (`<BENCH_ROOT>/swarm/phase2/QUANT-AND-PLE.md`), [r-003-phase1 C6](results/reviews/r-003-phase1-review.md).

### N-18 — The 11 Windows-gated CUDA switches are a free win

**Verdict: NEUTRAL (NULL) — env forwarding works; the switches do not move the needle.** Single-stream `n=3`: all arms within base's 1.047 spread (best `all_win` +1.6%, worst `gdn_conv2` −4.6%). 8-slot aggregate: 41.1 vs 42.4 tok/s (overlapping). The env path is genuinely armed (engine arming line **0** in base vs **4** in the parallel arm at `verify.cpp:5398`), so this is a real negative, not a harness failure. *Caveats:* the 8-slot aggregate regime (~41 tok/s over 8 lanes) was too degraded to extrapolate; no switch-state echo in the logs; and the review flagged that the GDN-defaults call site needs code-path confirmation (`r-003` C8), which the CICB blueprint reads as Linux-only-guarded at `generate.cpp:4613-4618`, so on Windows CUDA these remain opt-in and unmeasured at scale. *Implication:* the broad env stack is not a lever by itself; `STRATA_GDN_TC`/`GDN_CONVL2` remain an untested, ~+5%-prefill candidate **only** on the prefill axis.

**Artifacts:** `ESC-001 §1.3` (`<BENCH_ROOT>/swarm/escalations/ESC-001-phase1.md`), `ESC-002 §2.1` (`<BENCH_ROOT>/swarm/escalations/ESC-002-phase2a.md`), [r-003-phase1 C8](results/reviews/r-003-phase1-review.md) (**DISPUTED** on measurement validity), `CICB-BLUEPRINT §4.2` (`<BENCH_ROOT>/swarm/phase2/CICB-BLUEPRINT.md`).

### N-19 — `STRATA_SPEC_COST` adaptive width saves 0.3–0.5 ms

**Verdict: NEUTRAL (NULL) — structurally inert on the shipped path.** `n=4`, Hybrid, novel prompts: prose **−0.09%**, code **+0.59%**, overlapping. Source explains it: `cost_window_applies() = use_mtp && spec_cost && …` and `use_mtp = !o.mtp.empty()` (`generate.cpp:12705`), so with no `--mtp` the rule never fires and tpr is unchanged. With MTP it *does* fire and is harmful (prose +11.3%, acceptance 1.00→0.68; `n=2`, direction only, raw MTP-arm rows not independently artifact-verifiable). *Implication:* the adaptive-width premise is falsified for the lookup-only shipping path.

**Artifacts:** `ESC-002 §2.2` (`<BENCH_ROOT>/swarm/escalations/ESC-002-phase2a.md`), [r-005 P6](results/reviews/r-005-phase2a-review.md) (**HOLDS WITH CAVEATS**).

### N-20 — 4-bit expert re-encoding (`STRATA_EXPERT_NIBBLE`) buys capacity

**Verdict: FALSIFIED by arithmetic.** Generalised to 2048×512, the nibble layout needs `codes + sc + d` = **1,130,496 B/expert** against the IQ2_S GGUF blob's **1,073,152 B** — **1.47× larger** (4.31 vs 2.56 bits/weight). It fits **7,246** experts instead of 10,240. *Implication:* it is a GP100 *latency* trick that costs this card capacity; a capacity win needs **fewer** bits than IQ2_S (a 1.5–2-bit expert code with a per-item scale), which is new kernel work.

**Artifacts:** `CAMPAIGN.md §4` (campaign log: `CAMPAIGN.md`), `WINS.md §5` (`<BENCH_ROOT>/swarm/WINS.md`).

### N-21 — `--lookup-chain 2` is a general throughput win

**Verdict: CORRECTED (copy accelerator, not general throughput; n=1).** On one copy-heavy rename: lookup-only 264.23 tok/s (tpr 1.80, +58.3% vs no-lookup 166.95), while MTP+chain2 was **246.76** tok/s (higher tpr 3.46) at reduced residency (9,280 vs 10,240 slots). The headline "247 tok/s / +58%" conflated two arms; the +58% belongs to lookup-only vs no-lookup, and the 247 belongs to MTP+chain2 at lower residency. *Implication:* report it as a **copy/replay** accelerator for editing workloads, never as general decode, and require ≥3 reps before it is a headline.

**Artifacts:** [r-002d](results/reviews/r-002-verdict.md) (**DISPUTED**), `WINS.md §2` (`<BENCH_ROOT>/swarm/WINS.md`).

### N-22 — Forced 100% residency at 8 slots is a stable operating point

**Verdict: FALSIFIED (bimodal/unstable at 0 MiB free).** `exp-e13`/`exp-e8`, 8 slots: filled-residency arms at `vram_free = 0` produced **22–48 tok/s** collapses, but the *same nominal 0-MiB configuration* also produced **190–249 tok/s** runs (e8 `C`/`D`/`E` reps 0–1). So 0 MiB is a **risk factor, not a deterministic mechanism**; the WDDM-sysmem-fallback explanation is a hypothesis, not a measured causal chain (`r-001b` DISPUTED). *Implication:* never force full residency at multi-slot; the correct operating point is a **headroom floor** (768 MiB, C-05) with `--expert-cache auto`, and a "ceiling at exactly 0" is a measurement defect until proven otherwise.

**Artifacts:** [r-001b](results/reviews/r-001-verdict.md), `CAMPAIGN.md §4` (campaign log: `CAMPAIGN.md`), `CORRECTION-WDDM.md` (`<BENCH_ROOT>/swarm/CORRECTION-WDDM.md`).

---

## Negative-result summary

| ID | Hypothesis | Verdict | One-line mechanism |
|---|---|---|---|
| N-01 | Stock IQ2_S + unpatched MTP is a ~2× loss | FALSIFIED | ~1,800 evicted experts + duplicate `--spec`; full residency gives −18.7…−32.5% |
| N-02 | Full UD-IQ1_M is a free capacity win | REJECTED | +4.00% PPL, z=+6.118 for −26.1% bytes |
| N-03 | `STRATA_HC_Q4=1` is a 6% round win | REJECTED | UB shuffle pre-fix (0/72); post-fix `agentic_stock_value` 3/3→0/3; error 21.5× Q8_0 |
| N-04 | `STRATA_HC_Q6=1` is the Pareto knee | REJECTED | Parity FAIL + `long_edit` 3/6→0/6 and `json_strict_build` 3/3→0/3 |
| N-05 | Bitwise micro-kernel stack recovers the gap | NEUTRAL | launch/occupancy not the limiter; R1 regresses +1.0…+4.6% |
| N-06 | `--batch-mtp` scales fleets | REJECTED | `0 of 0` drafts on 256-tok bursts; −299…−1,448 slots |
| N-07 | CICB removes the decode tax | FALSIFIED | decoder ratio 0.171→0.151/0.135; prefill −21% is the only win |
| N-08 | 16-slot windows scale 16K fleets | REGRESSION | 16K 16-slot 264.6 tok/s (−4%) at 117 MiB free |
| N-09 | tqLLM FNT4 is adoptable | NO-GO | BF16 encoder; 2.03 bpw vs IQ1_M 1.75; no native Windows MoE path |
| N-10 | `--spec 1` is obtainable | REJECTED | hard `T >= 2` at `generate.cpp:6029` |
| N-11 | Bonsai serves long context | FALSIFIED | `cudaErrorCooperativeLaunchTooLarge` at 4.4K |
| N-12 | (six methodological claims) | CORRECTED | contention, `prompt_n`/`cache_n`, 15K PPL wrap, 0.278 ms stamp, suite sizing, discordance |
| N-13 | 327 tok/s is a general decode rate | CORRECTED | prompt self-replay at tpr 3.35 |
| N-14 | Bonsai 3/16 is a capability score | CORRECTED | engine crash + quoted-fence extraction bug |
| N-15 | GPU/CPU overlap never engages | FALSIFIED | dead R4 counter; pool 0.000 at full residency |
| N-16 | CUDA graph capture is disabled | FALSIFIED | window graph captured at `verify.cpp:3829` |
| N-17 | PLE SSD I/O is a decode bottleneck | FALSIFIED | 0.03 ms change; already overlapped |
| N-18 | Windows-gated switches are a free win | NEUTRAL | env armed; within noise |
| N-19 | `STRATA_SPEC_COST` saves 0.3–0.5 ms | NEUTRAL | inert without `--mtp`; harmful with it |
| N-20 | 4-bit expert re-encoding buys capacity | FALSIFIED | 1.47× larger per expert; fits 7,246 not 10,240 |
| N-21 | `--lookup-chain 2` is general throughput | CORRECTED | copy/replay accelerator; n=1; arm labels conflated |
| N-22 | Forced 100% residency at 8 slots is stable | FALSIFIED | bimodal 22–48 vs 190–249 tok/s at 0 MiB free |

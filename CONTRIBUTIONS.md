# Contributions — Qwen4-35B-A3B Ada Optimization Campaign

**Subject:** Technical contributions of the Qwen4 UD-IQ2_S / Qwen4-35B-A3B optimization campaign on an RTX 4090 Laptop (16 GiB VRAM, sm_89, 76 SMs, measured 460 GB/s sequential read; i9-13950HX; 31.65 GiB RAM; Windows 11 WDDM).

**Campaign source tree:** `C:\Strata-Qwen4-Bench\src\strata` on branch `q4-ada-opt` at commit **`aed0711`**, based on upstream `119f81f` (Strata **v0.2.26**, engine 0.1.74). Working tree clean at the end of the campaign; only one source commit was made (`aed0711`), and no other engine patch was adopted.

**Role of this document:** enumerate every independently meaningful technical contribution, and for each one separate (a) what the campaign itself discovered, patched, measured, or proved, from (b) what was already upstream, and from (c) external models, quantizations, and literature. This is the provenance ledger for the record; the falsified and rejected work is in [NEGATIVE_RESULTS.md](./NEGATIVE_RESULTS.md).

**Evidence base (all read directly for this record):**
- Campaign state: `NEON-LEAD-STATE.md` (campaign log: `NEON-LEAD-STATE.md`), `CAMPAIGN.md` (campaign log: `CAMPAIGN.md`), `RESUME-SESSION.md` (campaign log: `RESUME-SESSION.md`), `CONFIG-AUDIT.md` (campaign log: `CONFIG-AUDIT.md`)
- Escalations: `ESC-001` (`<BENCH_ROOT>/swarm/escalations/ESC-001-phase1.md`), `ESC-002` (`<BENCH_ROOT>/swarm/escalations/ESC-002-phase2a.md`), `ESC-003` (`<BENCH_ROOT>/swarm/escalations/ESC-003-phase2b.md`), `ESC-004` (`<BENCH_ROOT>/swarm/escalations/ESC-004-phase3-final.md`)
- Independent adversarial reviews: `r-001` … `r-009` under [swarm/reviews/done](results/reviews/)
- Blueprints: `DECODE-ANATOMY.md` (`<BENCH_ROOT>/swarm/phase2/DECODE-ANATOMY.md`), `CICB-BLUEPRINT.md` (`<BENCH_ROOT>/swarm/phase2/CICB-BLUEPRINT.md`), `QUANT-AND-PLE.md` (`<BENCH_ROOT>/swarm/phase2/QUANT-AND-PLE.md`), `SM89-KERNELS-BLUEPRINT.md` (`<BENCH_ROOT>/swarm/phase2/SM89-KERNELS-BLUEPRINT.md`), `HC-FUSION-BLUEPRINT.md` (`<BENCH_ROOT>/swarm/phase2/HC-FUSION-BLUEPRINT.md`), `HC-Q4-BLUEPRINT.md` (`<BENCH_ROOT>/swarm/phase2/HC-Q4-BLUEPRINT.md`), `HC-PRECISION-BLUEPRINT.md` (`<BENCH_ROOT>/swarm/phase2/HC-PRECISION-BLUEPRINT.md`)
- Standalone analyses: `CORRECTION-WDDM.md` (`<BENCH_ROOT>/swarm/CORRECTION-WDDM.md`), `AGENTIC-CACHE.md` (`<BENCH_ROOT>/swarm/AGENTIC-CACHE.md`), `CONTENTION-FAILURE.md` (`<BENCH_ROOT>/swarm/CONTENTION-FAILURE.md`), `TQLLM-PRELIM.md` (`<BENCH_ROOT>/swarm/TQLLM-PRELIM.md`), [MEASUREMENT-LAW.md](scripts/MEASUREMENT-LAW.md), `WINS.md` (`<BENCH_ROOT>/swarm/WINS.md`)
- Source commit: `git -C C:\Strata-Qwen4-Bench\src\strata show aed0711` (25 insertions, `engine/src/core/mtp.cpp` only)

---

## Epistemic status legend

| Status | Meaning |
|---|---|
| **VALIDATED** | Independently re-checked against the raw artifacts by an adversarial reviewer; numbers reproduce. |
| **VALIDATED WITH CAVEATS** | Core result reproduces, but scope/narrative/attribution needs the stated qualification. |
| **PRELIMINARY** | Measured once or under-powered; direction credible, not yet a durable claim. |
| **EXPLORATORY / UNADOPTED** | Analysis, proof, or patch produced but intentionally not shipped; no runtime adoption. |

## Provenance legend

Every contribution carries a three-row **Provenance Matrix**:

- **Original campaign work** — what this campaign discovered, wrote, patched, measured, or proved.
- **Upstream implementation** — pre-existing Strata v0.2.26 (`119f81f`, Niko1221 & contributors): the native Qwen4 CUDA 13 engine, `STRATA_HC_Q8=1`, `native_down_lds_kernel`, CUDA window graphs, prefix caching, INT8 KV, and the MTP architecture.
- **External models / quantizations / literature** — Qwen4-35B-A3B; Unsloth Dynamic 2.0 GGUF (`UD-IQ2_S`, `UD-IQ1_M`); llama.cpp quantization formats; NInfer Inkling SQ-10 and Bonsai 2.5; the tqLLM FNT4 paper.

---

## C-01 — MTP Drafter Sidecar Trunk-Copy Elimination

**Status: VALIDATED.** Commit `aed0711`, `engine/src/core/mtp.cpp`, +25 lines.

The MTP drafter's `dense.bin` sidecar carried full copies of `token_embd.weight` and `output.weight` (540,344,320 B each = 1,030.6 MiB) that the runtime never reads — the embedding comes from the main weight table / `native_embed()`, and the draft head rows come from the main native head. The patch drops those two tensors and resizes the blob to the last kept tensor (`dense_limit`), which is where the reclaim comes from. Measured: drafter load **1,933 → 902 MiB**, **1,031 MiB freed**, and at matched cache **+966 expert slots (7,897 → 8,863)**. Parity: patched vs unpatched token-identical **3/3** at both `cache=auto` and `cache=7000`; acceptance **0.8163** in both arms; `ms/round` unchanged (11.50 → 11.48).

**Provenance Matrix**

| Layer | Item |
|---|---|
| **Original campaign work** | The defect identification (the two tensors are dead in the drafter path), the loader patch (`is_dropped` / `dense_limit` / blob resize), the parity A/B, and the slot/VRAM reclaim measurement. Commit `aed0711`. |
| **Upstream implementation** | `MtpDrafter::load` and the MTP sidecar format (`engine/src/core/mtp.cpp`, lines ~395–421 after the patch); the native drafter load path and `bind`/`record_front` head/embedding sourcing. |
| **External** | Qwen4-35B-A3B MTP GGUF / the model's multi-token-prediction architecture. The same trunk-copy-deferral optimization is independently described in tqLLM's changelog (two implementations converging on the same fix). |

**Evidence / primary artifacts:** `ESC-001 §1.1` (`<BENCH_ROOT>/swarm/escalations/ESC-001-phase1.md`) (parity table), [r-003-phase1 C3](results/reviews/r-003-phase1-review.md) (**VERIFIED**), [r-002c](results/reviews/r-002-verdict.md) (reclaim proven; pre-ESC-001 "no acceptance loss" was under-evidenced, closed later by Arm B parity). Source commit: `git -C C:\Strata-Qwen4-Bench\src\strata show aed0711`.

---

## C-02 — Hybrid Expert-Pack + Patched-MTP Full-Residency Breakthrough

**Status: VALIDATED.** Configuration + the C-01 binary; zero further source change.

The architectural insight: stock `UD-IQ2_S` (10.672 GiB experts per the corrected byte audit) plus the stock MTP drafter (1,933 MiB) evicted ~1,800 expert slots into the CPU pool, which is why Phase 1 measured MTP as a ~2× loss. Combining the **quality-neutral Hybrid expert pack** (9.016 GiB; gate/up from `UD-IQ1_M`, down retained from IQ3_XXS/IQ3_S) with the **patched MTP drafter** (C-01, −1,031 MiB) fits **10,240/10,240 experts (100% VRAM residency, 0 evicted)** alongside MTP with >1,047 MiB headroom, and **5/5 arms 3/3 bit-identical `--deterministic` parity**.

Measured (`n=3`, non-overlapping ranges, `--vram-reserve-mib 768`, `--suffix-draft 0`): prose `5.710 → 4.640 ms/tok` (**216.1 tok/s**, accept 0.943, −18.7%); agentic `5.755 → 4.662` (**215.1 tok/s**, accept 0.971, −19.0%); code `5.676 → 3.829` (**261.0 tok/s**, accept 1.000, −32.5%; `mtp_k4_ch` −46.2%, tpr 3.46). Six-turn interactive conversation: **4.679 ms/round, 213.7 tok/s, accept 0.927, warm TTFT 971 ms**.

**Provenance Matrix**

| Layer | Item |
|---|---|
| **Original campaign work** | The residency-plus-drafter fit thesis; the Hybrid pack construction (9.016 GiB, −15.5% vs IQ2_S); the full measurement matrix, parity gates, and the discovery that Phase 1's MTP negative was an eviction artifact. |
| **Upstream implementation** | Native Qwen4 CUDA 13 engine with all-resident "zero-doorbell" graph path and device-side routing; MTP drafter architecture; expert-cache sizing (`--expert-cache auto` sizing to hardware). |
| **External** | Unsloth Dynamic 2.0 GGUF (`UD-IQ1_M` gate/up tensors; `UD-IQ2_S` base); llama.cpp IQ-format block types; Qwen4-35B-A3B MoE geometry (40 layers, 256 experts, top-8, `n_ff 512`). |

**Evidence / primary artifacts:** `ESC-003 §1 / ARM-B-RESULT.md` (`<BENCH_ROOT>/swarm/phase2b/ARM-B-RESULT.md`), `ESC-004 §3.1.1` (`<BENCH_ROOT>/swarm/escalations/ESC-004-phase3-final.md`), [r-009-phase2b C1](results/reviews/r-009-phase2b-review.md) (**VERIFIED**), [profiles/README.md](profiles/README.md).

---

## C-03 — Rigorous Quality & 40K Zero-Duplicate PPL Separation of UD-IQ2_S vs Hybrid vs UD-IQ1_M

**Status: VALIDATED WITH CAVEATS.** Measurement contribution; the caveat is that Hybrid's gate is task accuracy, not logit parity (no llama.cpp GGUF exists for the hybrid pack).

The campaign replaced a single scalar PPL with two independent quality instruments and used them to separate three packs:

1. **Hybrid is quality-neutral.** `delta/quality.py`, 24 executed tasks × n=5 (120 trials/pack): **105/120 vs 105/120**, paired McNemar **p = 1.0000**; only 2/24 tasks discriminate. `bench3way/suite_intelligence.py` 16 tasks × n=3 (48 trials/pack): **35/48 vs 30/48**. Recomputed exactly from the raw rows (`results/phase2a/intelligence-qwen4-iq2s-hybrid-n3.json`) on the primary `task × rep` unit (`n=48`): `A=8, B=3, both pass=27, both fail=10` → exact two-sided McNemar **`p = 0.2266`** (non-significant). Per-task sensitivity rules all agree: task-majority `A=3, B=1` (`p = 0.625`), task-any `A=3, B=0` (`p = 0.25`), task-all `A=2, B=2` (`p = 1.0000`). The earlier `ESC-002` “A 3 / B 2 → p = 1.0” was stated without a pairing rule and is not reproducible; every well-defined pairing confirms non-significance, and the 5-trial gap is task-sampling noise.
2. **Full `UD-IQ1_M` degrades PPL.** On a **46,620-token corpus with 0 duplicate paragraphs and 0 duplicated 13-token windows** (checked twice on llama.cpp ids; 13,852-token margin), 64 chunks × 512 ctx = **32,768 scored tokens**, paired per chunk: IQ2_S 10.7061 vs IQ1_M 11.1342 → **Δ +0.039208 nats = +4.00% PPL**, se 0.006408, **z = +6.118** → decisive. This settles the earlier under-powered 15,944-token result (+4.25%, z≈1.28) which had the right sign but no significance.

**Provenance Matrix**

| Layer | Item |
|---|---|
| **Original campaign work** | The zero-duplicate 40K corpus builder, the paired per-chunk loss recovery from the cumulative series (`loss_n = n·lnPPL_n − (n−1)·lnPPL_{n−1}`), the McNemar pairing, and the decisive IQ1_M pricing. |
| **Upstream implementation** | Engine-native PPL/perplexity path and the `--dump-logits` framework (logits dump is skipped for native-expert packs at `generate.cpp:24948`, which is why token-level parity used a separate llama.cpp dumper). |
| **External** | llama.cpp `llama-perplexity` tokenization/ids and GGUF block definitions; Unsloth `UD-IQ1_M` / `UD-IQ2_S`; Qwen4-35B-A3B. |

**Evidence / primary artifacts:** `ESC-002 §1.1a/§1.2` (`<BENCH_ROOT>/swarm/escalations/ESC-002-phase2a.md`), `delta/REPORT.md` (`<BENCH_ROOT>/swarm/delta/REPORT.md`), corpus `ppl-corpus-40k.json` (`<BENCH_ROOT>/swarm/phase2a/ppl-corpus-40k.json`), [r-005-phase2a P1/P2](results/reviews/r-005-phase2a-review.md) (P2 **VERIFIED**, P1 **HOLDS WITH CAVEATS**).

---

## C-04 — Complete 34-Stage T=1 Decode Bandwidth & Roofline Anatomy (Ada sm_89)

**Status: VALIDATED WITH CAVEATS.** The stage-time anatomy and byte arithmetic are verified; the "56% of peak" is a weight-traffic model, not total memory traffic (KV/state/scratch omitted).

The campaign built a full T=1 decode accounting from primary artifacts. **Per-token active weight traffic = 1,517,376,000 B = 1.517 GB** (decimal; 1.4132 GiB): dense trunk 809,652,736 B (772.1 MiB, of which 640 MiB is BF16/Q8_0 hyper-connection projections), LM head 349,634,560 B (333.4 MiB, Q5_K), active experts 358,088,704 B (341.5 MiB, 8/256 × 40). Measured **5.883 ms/round** at 100% residency (96 tokens / 564.8 ms, tpr 1.00) → **257.9 GB/s = 56.1% of the measured 460 GB/s**, floor **3.299 ms**. A **34-stage CUDA-event profile** (`STRATA_VERIFY_PROFILE`) splits the round: dense projections 25.8%, MoE+expert 27.2%, hyper-connection 19.7%, LM head 9.6%, QSA 7.3%, GDN 5.0%, other 5.4%.

Two premise verifications are part of this contribution: (a) the **CUDA window graph is already captured** — `verify.cpp:3829` `cudaStreamBeginCapture` around the whole 40-layer `record_window`, logged at `verify.cpp:3972`; the `!native_pack` gate at `generate.cpp:11460` applies only to the second-level per-token graph — so launch bubbles are not the gap; (b) **PLE is fully overlapped** — `mmap`/`ram` remove 100% of the reported 128.7 ms "blocked" time and change ms/round by 0.03 ms.

The **94.6%-of-peak** figure is specifically the live `STRATA_HC_Q8=1` hyper-connection stream: 356,515,840 B of Q8_0 `down`+`up` in 0.819 ms = **435.3 GB/s = 94.6% of the 460 GB/s measured read** — that stage is at the floor, which is why the headroom (2.6 ms) is in the *other* bytes (`r-007`).

**Provenance Matrix**

| Layer | Item |
|---|---|
| **Original campaign work** | The byte model and floor arithmetic; the per-stage recomputation and category medians; the 1.43× measured/floor result; the premise verifications (graph already captured, PLE already overlapped); the 435 GB/s HC finding. |
| **Upstream implementation** | `STRATA_VERIFY_PROFILE` stamping framework, `Verifier::capture` / `refresh_ar` window graphs (`verify.cpp:3797/3829`), `STRATA_HC_Q8` auto-default and `gr_down_q8_fast_kernel`/`gr_up_q8_fast_kernel`, PLE reader with `FILE_FLAG_NO_BUFFERING \| RANDOM_ACCESS` + IOCP, `native_down_lds_kernel`. |
| **External** | Qwen4-35B-A3B `q4_lite` geometry (n_embd 2048, 40 layers, hc 4, hc_lr 256, n_ff 512, 256 experts top-8); the pack's `index.txt`/`native_experts.txt`; 460 GB/s measured card bandwidth. |

**Evidence / primary artifacts:** `DECODE-ANATOMY.md` (`<BENCH_ROOT>/swarm/phase2/DECODE-ANATOMY.md`), `ESC-001 §4` (`<BENCH_ROOT>/swarm/escalations/ESC-001-phase1.md`), `HC-FUSION-BLUEPRINT §0.2` (`<BENCH_ROOT>/swarm/phase2/HC-FUSION-BLUEPRINT.md`), [r-004-decode](results/reviews/r-004-decode-review.md) (byte arithmetic **VERIFIED**, unit-label caveat), [r-003-phase1 C6](results/reviews/r-003-phase1-review.md) (stage anatomy **HOLDS WITH CAVEATS**).

---

## C-05 — Windows 11 WDDM VRAM Reserve Cliff & the Counter-Intuitive Prefill Residency Trade-off

**Status: VALIDATED WITH CAVEATS.** The code defect and the reserve-768 floor effect are verified; the *causal* "reserve 0 caused the 16K collapse" framing is **disputed** and was narrowed to a headroom-correlate claim.

Two coupled findings, both driven by Windows WDDM behaviour:

1. **The explicit-`0` defect.** `generate.cpp:4167` marks `--vram-reserve-mib` as *given* even for `0`; `low_vram_rules.hpp:71-80` then returns the given value instead of the 16 GiB WDDM floor `kWddmFloor16GPlusMib = 1280` (`low_vram_rules.hpp:41,61`). Loading with reserve 0 can reach **0 MiB free**, at which point the driver can page GPU memory to host over PCIe. Clean arms (≥100–270 MiB free) ran ~7 ms/round up to 15,570 occupied tokens, while 0-MiB arms included 15–66 ms/token collapses (S1 65.83 ms/token; S2 89.43 ms/round) — alongside 0-MiB runs that were fine, which is precisely why the causal claim was narrowed.
2. **The stable floor is 768, not 0 and not 1280.** A reserve sweep at 16K occupied context shows a **floor effect, not a slope**: 0 MiB → 400 MiB prevents catastrophe, 400 → 1,400 MiB buys nothing measurable, and 1280 costs ~1,500 slots for no gain. `--vram-reserve-mib 768` was adopted as the campaign reserve. This is the characterization that fixed every later measurement.
3. **Counter-intuitive prefill trade-off:** `fullcache` (10,240 slots) was **slower** than base (9,090) at 8K prefill — **2,517 vs 3,175 tok/s** — because with more headroom the prompt path borrows 1,591 slots and skips the CPU share base uses to good effect (`on_cpu 1,244` at base vs 0). More residency is not automatically better for prefill.

**Provenance Matrix**

| Layer | Item |
|---|---|
| **Original campaign work** | The defect trace through `generate.cpp:4167` → `low_vram_rules.hpp`; the reserve sweep and the 768 floor characterization; the prefill residency inversion; the adopted process rule ("a ceiling at exactly 0 is a measurement defect until proven otherwise"). |
| **Upstream implementation** | `wddm_effective_reserve_mib` and the WDDM floor constants (`low_vram_rules.hpp`); the engine's prefill CPU-share gate and slot-borrow behaviour; `STRATA_WDDM_VRAM_FLOOR` escape hatch. |
| **External** | Windows 11 WDDM driver behaviour on a 16 GiB discrete GPU; the RTX 4090 Laptop's memory manager. |

**Evidence / primary artifacts:** `CORRECTION-WDDM.md` (`<BENCH_ROOT>/swarm/CORRECTION-WDDM.md`), `RESERVE-SWEEP.md` (`<BENCH_ROOT>/swarm/RESERVE-SWEEP.md`), `RESUME-SESSION.md` (campaign log: `RESUME-SESSION.md`) (prefill arm), [r-001b](results/reviews/r-001-verdict.md) (bimodality **DISPUTED** as deterministic), [r-002a](results/reviews/r-002-verdict.md) (causality **DISPUTED**, code defect real).

---

## C-06 — Multi-Turn Prefix-Cache & 64K–128K INT8 KV + MTP Long-Context Characterization

**Status: VALIDATED.** 128K row verified by review; the residency cost is stated honestly (85.5%).

Two characterizations that change how the engine is described:

1. **The prefix cache is the agentic story.** An 8-turn conversation growing to ~3,374 tokens resumes having read **21 tokens**: `prompt_n` is the fresh read and `cache_n` the reused tokens. TTFT falls from 1,228 ms (cold) to **55–81 ms** and stays flat — a **15–23× reduction**. Reproduced independently (3,831 tokens, 88 fresh, 3,743 reused). This refutes both "prefill is 93% of wall time" (true only for a cold request) and the reading that `cache_n = 0` generalizes.
2. **128K works with INT8 KV + patched MTP.** 128K: **122,748 occupied tokens (93.6% of window), 4.667 ms/round (true worst 4.795), 214.3 tok/s, accept 1.000, warm TTFT 452 ms, 3,423 tok/s prefill, 5/5 needles, 8,755 slots, 1,733 MiB free**. 64K: 65,298 tokens, 4.647 ms/round, 215.2 tok/s, 5/5 needles, 8,755 slots. A measured **INT8-KV no-MTP control** (9,887 slots) ran 7.394 ms/round / 135.3 tok/s with 5/5 needles, so the drafter buys **−36.9%** at 128K *even while* residency drops 9,887 → 8,755. The honest statement: **8,755/10,240 = 85.5% residency**, not full residency.

**Provenance Matrix**

| Layer | Item |
|---|---|
| **Original campaign work** | The `prompt_n`/`cache_n` semantic correction and the 15–23× TTFT result; the 128K/64K INT8+MTP sweep with true-worst recomputation; the attribution control proving the drafter beats the evicted experts. |
| **Upstream implementation** | Prefix caching / conversation checkpoints; INT8 KV quantization; MTP architecture; long-context window handling (engine never truncates). |
| **External** | Qwen4-35B-A3B 131,072-token window; 3.7881 chars/token measured ratio used to size the haystack. |

**Evidence / primary artifacts:** `AGENTIC-CACHE.md` (`<BENCH_ROOT>/swarm/AGENTIC-CACHE.md`), `ESC-004 §3.1.2` (`<BENCH_ROOT>/swarm/escalations/ESC-004-phase3-final.md`), [profiles/README.md](profiles/README.md), [r-009-phase2b C7](results/reviews/r-009-phase2b-review.md) (**VERIFIED**).

---

## C-07 — Wide-Window 16-Slot Fleet Scaling & Workload-Separated Launch Profiles

**Status: VALIDATED WITH CAVEATS.** 12/16-slot 4K behavior verified; the fleet cells carry n=2 warm reps in one review pass (below the n=3 headline bar).

Two deliverables:

1. **The 16-row window build.** `-DSTRATA_WINDOW_MAX_T=16` ("verify / batch windows hold up to 16 rows") requires no source change — the ceiling is a compile-time constant (`window_limits.hpp`) and every engine/server array is already parameterized. Measured (`q4_wide16`, 4K, n=3): 8/12/16 slots → **334.0 / 362.8 / 361.0 decode tok/s** (+8.1% 8→16), 16/16 admitted; at **16K, 16 slots regress to 264.6** (and 12 slots at 16K collapse to 84.3 on the non-wide profile because 12 lanes' prefills no longer fit). Conclusion: **16-row windows pay at 4K only**.
2. **Workload-separated launch profiles** (`interactive`, `longctx128k`, `fleet12`), live-tested (server answers `/v1/models`, a real completion returns, engine and server swept on exit), each writing its own cfg with every flag appearing exactly once. Measurements: interactive 4.679 ms/round / 213.7 tok/s; longctx128k 4.667 / 214.3 at 122.7K; fleet 12-slot at 4K **447.5 decode-only tok/s** (187.1 aggregate; Phase 3 profile sweep) alongside the wide-16 build's 362.8 decode at 12 slots. 8 slots is the default above 4K.

**Provenance Matrix**

| Layer | Item |
|---|---|
| **Original campaign work** | The wide-window build and fleet sweep; the 4K-only verdict; the three profiles, cfg generation, live tests, caveats, and rollback. |
| **Upstream implementation** | `kWindowMaxT = STRATA_VERIFY_MAX_T ∈ {8,12,16}`; parameterized window arrays and server slot structures; `--batch` admission; `--batch-mtp` narrow-window constraint. |
| **External** | Qwen4-35B-A3B; Windows/WDDM VRAM budget; the pack's expert and KV footprints that make 16K/16-slot infeasible. |

**Evidence / primary artifacts:** `ESC-003 §4` (`<BENCH_ROOT>/swarm/escalations/ESC-003-phase2b.md`), `ESC-004 §3.2/§4` (`<BENCH_ROOT>/swarm/escalations/ESC-004-phase3-final.md`), [profiles/](profiles/), [r-009 C6](results/reviews/r-009-phase2b-review.md) (**HOLDS WITH CAVEATS**).

---

## C-08 — Cross-Engine 3-Way Evaluation Suite (`bench3way`)

**Status: VALIDATED WITH CAVEATS.** Speed and retrieval numbers verified; Bonsai's intelligence score is explicitly *not* a capability measurement.

The campaign built a model-agnostic harness (`bench3way`) with three suites — `suite_intelligence` (16 executed tasks), `suite_interactive` (6-turn conversation), `suite_longctx` — and ran Qwen4-35B-A3B, Inkling SQ-10, and Bonsai 2.5 through the same prompts and graders.

Key results: 6-turn interactive — Qwen4 IQ2_S 156.8 tok/s, Hybrid 192.1, **Inkling 60.5 tok/s with 0% prompt-cache reuse** (warm TTFT 2,549 ms > cold 1,236 ms — it re-prefills the whole transcript every turn), Bonsai **0/3** (crashes). Intelligence where the harness grades identically: IQ2_S 12/16, Inkling 11/16, Hybrid 10/16 (Hybrid vs IQ2_S inseparable, p=1.0000). Long-context: Qwen4 flat 4K→64K at 5/5 needles.

The **Bonsai 4.4K cooperative-launch failure** is a genuine discovery: `bf16_gdn_gating_proj_kernels.cu:325` raises `cudaErrorCooperativeLaunchTooLarge`; the server serves 4,396 tokens and crashes at 4,800. This is an *engine* ceiling, not a model limit, and it excludes Bonsai from the ranking.

**Provenance Matrix**

| Layer | Item |
|---|---|
| **Original campaign work** | The three suites, graders, paired statistics, and the fair-reading adjudication; the Bonsai crash diagnosis and ceiling bisection (`bonsai_limit.py`); the harness-extraction-bug proof (`py_debug_offbyone` regrades to PASS 4/4). |
| **Upstream implementation** | Not used for the rival engines; the Qwen4 side runs the campaign engine + control server. |
| **External** | NInfer Inkling SQ-10 and Bonsai 2.5 (separate engines/servers); Qwen4-35B-A3B. |

**Evidence / primary artifacts:** `ESC-002 §3` (`<BENCH_ROOT>/swarm/escalations/ESC-002-phase2a.md`), [bench3way/](scripts/), [r-005 P7/P8](results/reviews/r-005-phase2a-review.md) (P7 **VERIFIED**; P8 extraction bug demonstrated, not fully re-scored), `RESUME-SESSION.md` (campaign log: `RESUME-SESSION.md`) (Bonsai's 371 tok/s is a cold-fleet number, not comparable).

---

## C-09 — Exploratory Architectural Blueprints `[EXPLORATORY / NOT ADOPTED]`

**Status: EXPLORATORY / UNADOPTED.** Three analyses were produced and reviewed but deliberately not shipped; no runtime adoption, and the patches are inert by default.

1. **CICB piecewise GDN resume proof.** A source-level proof that for the plain path, `run(a0,q)` followed by `run(q,b0)` executes the same per-chunk kernels at the same absolute positions as one `run(a0,b0)` — because one row of `ss.gdn_state` is `[recurrence | conv history]`, the chunk grid is a pure function of `C`, and the PLE token window is threaded, not recomputed. It enumerates seven invariants (I1–I7) and names the two real parity breaks: **KVA declines continuation reads when `pos0 != 0`** (`kva.hpp:115-118`), and the CPU prefill share can flip between pieces. The `cicb-engine.patch` (`STRATA_CICB_WINDOWS`) and `cicb-server.patch` are additive and inert when unset.
2. **`iq2-down-proj` macro patch.** Adding down types 16/17/22 to `STRATA_D_FMTS` is three macro tokens because the down path is generically templated; this is the only blocker to running full `UD-IQ1_M` as-is (7.891 GiB, −26.1%), and the memory arithmetic reconciles to the pack header to 0 bytes.
3. **`ple-windows-io` analysis.** Two real defects: **B3** prices a 10.67 GiB expert arena the `--mmap-experts` run will never fill, which refuses PLE RAM residency on every campaign run (fix is 2 lines; the resident arm's own tree note measures 845 → 132 ms PLE block); **B4** direct PLE reads fail as "unaligned" on 8K/16K-sector volumes because `PleReader` hardcodes `PAGE = 4096` against `DirectFile`'s volume alignment — total PLE failure in the default `--ple-io direct` mode.

**Provenance Matrix**

| Layer | Item |
|---|---|
| **Original campaign work** | The CICB resume proof and invariant list; the interface/parity analysis; the `iq2-down-proj` and `ple-windows-io` patches and their arithmetic; the B3/B4 defect identification. |
| **Upstream implementation** | The pre-existing `read_part` chunk loop and `batch_step` boundary, `give_way`/BYIELD snapshot-resume, `SessionState` GDN/PLE/QSA layout, `STRATA_D_FMTS`/`Fmt<T>`/`Split<T>` templates, `DirectFile` sector contract, `ple_resident_admit`. |
| **External** | Unsloth `UD-IQ1_M` down-type layout (16/17/22); Windows direct-I/O sector-alignment semantics on Dev Drive/ReFS/RAID volumes. |

**Evidence / primary artifacts:** `CICB-BLUEPRINT.md` (`<BENCH_ROOT>/swarm/phase2/CICB-BLUEPRINT.md`), `QUANT-AND-PLE.md` (`<BENCH_ROOT>/swarm/phase2/QUANT-AND-PLE.md`), [r-003-patches](results/reviews/r-003-patches-review.md) (CICB **HOLDS WITH CAVEATS**; B4 **VERIFIED**; B3 **HOLDS WITH CAVEATS / DEFECT RISK**; FNT4 no-go **VERIFIED**).

---

## C-10 — Measurement Law & Two-Stage Cross-Family Adversarial Verification Protocol

**Status: VALIDATED (methodology adopted).** This is the durable, transferable contribution independent of the hardware.

**The Measurement Law.** Decode throughput is a composite:

```
decode_tok_s = tokens_per_round / (ms_per_round / 1000)
```

`ms_per_round` is what the engine controls; `tokens_per_round` is what the *prompt* controls. From three runs of one configuration, decode varied **2.2× (108 → 234 tok/s) while ms/round varied only 1.16× (8.2 → 9.5)**; the cleanest demonstration is a tpr-1.00 arm running 108 tok/s at the same 9.43 ms/round as its 214 tok/s sibling. Every quantitative dispute in the campaign (the "327 tok/s" replay, "152 vs 327", the "254 at 16K" correction, the reserve sweep) was the same error class. Consequence: every result table carries `ms/round` **and** `tpr`, comparisons are made on `ms/round`, and a tok/s figure that moves without `ms/round` moving is labelled a speculation result.

**The protocol.** Lead reasoning plans and decomposes; a DeepSeek worker fleet executes (GPU strictly serialized, source/kernel/patch/harness tracks parallel); and an **independent adversarial reviewer from a different model family** (Glyph Cluster / `CommandCodeGOAT`) verifies in two stages: (1) blueprint/plan review *before* GPU spend, and (2) escalation/artifact review *after* measurement. Reviews return per-claim verdicts (VERIFIED / HOLDS WITH CAVEATS / DISPUTED / FALSIFIED) with primary-artifact evidence, and the disagreements drive corrections. The protocol caught, among others, the `--spec` duplicate-flag confound, the "scheduling-only" mischaracterization of `--deterministic`, the R2 lane-utilization false lead, the missing intel raw rows, and the "entirely acceptance" overstatement. Its limitations are recorded openly too: static audit `r-008` (`results/reviews/r-008-hc-q4-review.md`, 3,789 B) verified Q4_1 indexing/layout statically while missing the divergent warp-shuffle UB that empirical `--deterministic` parity and `delta/quality.py` caught immediately at runtime, and `r-010` was superseded/cancelled once `STRATA_HC_Q6=1` failed parity and replicated intelligence gates on GPU.

**Provenance Matrix**

| Layer | Item |
|---|---|
| **Original campaign work** | The Measurement Law statement and its enforcement in the harness; the two-stage review protocol and its verdict vocabulary; the campaign's own error log (CONTENTION-FAILURE, CORRECTION-WDDM) and the discipline rules derived from it. |
| **Upstream implementation** | None — this is methodology, plus the engine's `--stats`/`tpr`/`STRATA_VERIFY_PROFILE` instrumentation that makes it measurable. |
| **External** | The prior Bonsai/NInfer campaign's "rate is not the objective; tokens per round and round cost are" discipline, which this campaign formalized; cross-family model-based review (Gemini lead, DeepSeek workers, GOAT reviewer). |

**Evidence / primary artifacts:** [MEASUREMENT-LAW.md](scripts/MEASUREMENT-LAW.md), `RESERVE-SWEEP.md` (`<BENCH_ROOT>/swarm/RESERVE-SWEEP.md`), `CONTENTION-FAILURE.md` (`<BENCH_ROOT>/swarm/CONTENTION-FAILURE.md`), `CORRECTION-WDDM.md` (`<BENCH_ROOT>/swarm/CORRECTION-WDDM.md`), the review chain [r-001](results/reviews/r-001-verdict.md) … [r-009](results/reviews/r-009-phase2b-review.md).

---

## Contribution summary

| ID | Contribution | Status |
|---|---|---|
| C-01 | MTP drafter trunk-copy elimination (`aed0711`, −1,031 MiB / +966 slots, 3/3 parity) | VALIDATED |
| C-02 | Hybrid pack + patched MTP full-residency breakthrough (214–261 tok/s) | VALIDATED |
| C-03 | Quality + 40K zero-dup PPL separation (Hybrid neutral: paired `p=0.2266`; IQ1_M +4.00%, z=+6.118) | VALIDATED WITH CAVEATS |
| C-04 | 34-stage T=1 decode bandwidth/roofline anatomy (1.517 GB/tok; HC **435.3 GB/s = 94.6% of 460 GB/s**) | VALIDATED WITH CAVEATS |
| C-05 | WDDM reserve cliff characterisation (768 MiB floor) + prefill residency trade-off | VALIDATED WITH CAVEATS |
| C-06 | Prefix-cache 15–23× TTFT; 64K–128K INT8 KV + MTP (5/5 needles, −36.9%) | VALIDATED |
| C-07 | Wide-window 16-slot fleet scaling + workload-separated launch profiles | VALIDATED WITH CAVEATS |
| C-08 | Cross-engine 3-way evaluation + Bonsai 4.4K cooperative-launch discovery | VALIDATED WITH CAVEATS |
| C-09 | Exploratory blueprints (CICB proof, `iq2-down-proj`, `ple-windows-io`) | EXPLORATORY / UNADOPTED |
| C-10 | Measurement Law + two-stage cross-family adversarial verification protocol | VALIDATED (methodology) |

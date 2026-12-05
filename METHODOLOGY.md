# Methodology — Qwen4-35B-A3B Ada Optimization Campaign

**Role of this document:** the reproducible protocol behind every number in this record. It specifies the machine, the software, the measurement law, the exclusivity controls, the parity/quality gates, the independent-review protocol, and — explicitly — the constraints, confounders, and unresolved questions that bound the conclusions. The chronology is [RESEARCH_LOG.md](./RESEARCH_LOG.md); the contribution ledger is [CONTRIBUTIONS.md](./CONTRIBUTIONS.md); the rejected catalogue is [NEGATIVE_RESULTS.md](./NEGATIVE_RESULTS.md).

---

## 1. Hardware and software environment

### 1.1 Compute

| item | value | Source of record |
|---|---|---|
| GPU | NVIDIA **RTX 4090 Laptop**, 16,376 MiB nominal VRAM (15.99 GiB usable) | campaign brief; `nvidia-smi` readings in artifacts |
| Architecture | **sm_89** (Ada), **76 SMs**, 256-bit memory interface | `nv_defaults.cpp` dispatch; epsilon report header |
| Peak / measured bandwidth | **576 GB/s theoretical / 460 GB/s measured sequential read** | `<BENCH_ROOT>/swarm/epsilon/REPORT.md`; used as the roofline denominator throughout |
| CPU | **Intel i9-13950HX**, 24C/32T; exposes AVX-512F + VBMI, **no AVX512BW**; engine reports `CPU expert kernels: AVX-2` | `CAMPAIGN.md` §1; `LOG.md` §5 |
| RAM | **31.65 GiB**; the pinned host expert arena needs **10.67 GiB free** | campaign brief; `LOG.md` |
| OS / graphics model | **Windows 11**, WDDM discrete-GPU memory manager | campaign brief; `CORRECTION-WDDM.md` |
| Desktop baseline VRAM | **661 MiB** with the compositor running | `CONFIG-AUDIT.md` §3 |
| Thermal state | Not systematically logged. One observation: **65 °C** during the contention episode | `CONTENTION-FAILURE.md` |

> **Laptop, not desktop.** The desktop RTX 4090 has 128 SMs and 24 GiB; this card has 76 SMs and 16 GiB, and it is behind a WDDM memory manager. Results do not transfer to a desktop 4090 or to a Linux CUDA box without re-measurement.

### 1.2 Toolchain and build

| item | value |
|---|---|
| CUDA | **13.4** |
| Compiler | VS 2022 MSVC **14.44** |
| Windows SDK | **10.0.26100** |
| Build product | `<BENCH_ROOT>/src/strata/engine/build/q4_campaign/strata.exe` (**62,262,784 B**), `q4_lite` geometry, sm_89, Release |
| Wide-window build | `build/q4_wide16/strata.exe` (**64,559,104 B**), `-DSTRATA_WINDOW_MAX_T=16` |
| Reproducer | `call <BENCH_ROOT>/build_q4.bat` (after `cmdenv.bat`) |
| Build blockers (documented) | (1) `rc.exe`/`mt.exe` exist only under `SDK/bin/10.0.26100.0/x64`; without them CMake's compiler check fails with "RC Pass 1 … no such file". (2) CUDA 13.4 CCCL rejects MSVC's traditional preprocessor (`C1189`); both `CMAKE_CXX_FLAGS` and `CMAKE_CUDA_FLAGS` need `/Zc:preprocessor`. |
| Rival engines | Inkling SQ-10/SQ-15 via the production Inkling engine (0.1.72 path); Bonsai 2.5 via NInfer (`ninfer-serve.exe`) — separate products, never rebuilt or modified |

### 1.3 Source lineage and production safety

| item | state |
|---|---|
| Campaign tree | `<BENCH_ROOT>/src/strata`, branch **`q4-ada-opt`** |
| Base commit | **`119f81f`** = `119f81f2eff98c9a4516fe563c90cb51ff9fd9f3` (upstream Strata v0.2.26 lineage; author date 2026-12-04 14:44:16 +0100) |
| Campaign commit | **`aed0711`** = `aed0711040fa733e717924708eb4f42d97329f9a` — "eta: drop unused token_embd/output copies from MTP drafter blob (−1031 MiB VRAM)", 2026-12-04 23:53:18 −0600, `engine/src/core/mtp.cpp` only, **+25 lines** |
| Final tree | Clean at `aed0711`; **no other engine patch was adopted** |
| Production app / engine | app **0.2.24** / engine **0.1.72**, untouched |
| Shipped reference engine | `<BENCH_ROOT>/engine/strata.exe`, **236,190,208 B**, SHA-256 `87f86389063049b389366ec0d80b038e5c95ce36265fac364828d2cde94eefe7`, never modified |
| Reference archive | `strata-q4-lite-0.1.74-windows-x86_64-cuda-cuda13.tar.gz` = `11ed1b77…c708dd`; `strata-control-0.1.74-windows-x86_64.zip` = `969e1813…bff76f9` |

**Version-string reconciliation (four numbers, not interchangeable):** upstream source tree **v0.2.26**; the machine's production install **app 0.2.24 / engine 0.1.72**; the shipped reference engine binary **0.1.74** (the SHA-256-verified artifact); and the campaign rebuild from `aed0711`, which reports **0.1.74**. A claim about "the engine" must say which of these it means. In this record, "campaign engine" means the `aed0711` rebuild; "shipped reference" means the 0.1.74 binary; "production" means the untouched 0.2.24 / 0.1.72 install.

### 1.4 Model and pack artifacts (exact byte sizes)

| artifact | bytes | Notes |
|---|---:|---|
| `Qwen4-35B-A3B-UD-IQ2_S-00001-of-00002.gguf` | **14,020,075,616** | stock shard 1, acquired 2026-12-04 13:15 |
| `Qwen4-35B-A3B-UD-IQ2_S-00002-of-00002.gguf` | **11,520,258,240** | stock shard 2, acquired 2026-12-04 13:17 |
| `mtp-Qwen4-35B-A3B-Q8_0.gguf` | **2,006,805,984** | MTP source, acquired later the same day |
| `work/trunk40.gguf` | **13,533,289,600** | trunk view built from the pack |
| `packs/pack-IQ2_S/dense.bin` | **809,652,736** | dense trunk (HC + projections + routers) |
| `packs/pack-IQ2_S/native_experts.txt` | 2,630 | 40 layer rows × 256 experts |
| Expert set (all layers) | **11,458,838,528** | **10.671875 GiB**, mean **1,119,027.2 B**/expert |
| LM head (Q5_K, 248,320 vocab) | **349,634,560** | 333.4 MiB |
| Active expert bytes / token | **358,088,704** | 8/256 × 40 layers, 341.5 MiB |
| Active weight traffic / T=1 token | **1,517,376,000** | 1.517 GB decimal / 1.4132 GiB |

**Geometry:** `n_embd 2048`, 40 layers, 256 experts/layer, top-8, `n_ff 512`, `q4_lite`; 10 of 40 layers are full-attention (QSA), 30 are GDN; 4 hyper-connection (HC) matrices per layer-half. Expert formats: L0–23 `gu 22 / d 18`, L24–31 `22 / 21`, L32–39 `18 / 21`.

**Byte-model caveat:** the 1.517 GB/token figure is the **weight-traffic** model. It omits KV/state reads and activation scratch. It is the right denominator for a bandwidth roofline; it is not total memory traffic.

**Two active-byte denominators exist in the source record, and they are not interchangeable.** ESC-001 §4 uses **1.99 GiB active** (1.33 dense + 0.33 head + 0.33 experts) → **4.65 ms** floor at 460 GB/s → **1.43×** measured/floor. The byte-exact weight model above uses **1.517 GB** → **3.299 ms** floor → **2.03×** measured/floor (measured 5.883 ms). Both are honest accounting choices with different inclusions (the 1.99 GiB model prices a different active-expert slice and is not purely weight traffic); neither changes the measured round. This record quotes **1.43×** as the campaign's ESC-001 roofline and flags the **2.03×** alternative wherever the 1.517 GB byte model is used. Resolving which denominator is "the" roofline is an open methodological question, not a measured disagreement.

---

## 2. The Measurement Law

### 2.1 Statement

```
decode_tok_s = tokens_per_round / (ms_per_round / 1000)
```

`ms_per_round` is what the engine controls. `tokens_per_round` (tpr) is what the **prompt** controls. Reporting the quotient without both numbers reports the prompt's draftability, not the engine's speed.

**The proof run** (`<BENCH_ROOT>/raw/h2-verify.json`):

| arm | rep | tpr | decode tok/s | **ms/round** | slots | VRAM free |
|---|---|---:|---:|---:|---:|---:|
| r768 | 0 | 2.04 | **214.4** | **9.528** | 9,602 | 949 |
| r768 | 1 | 1.00 | **108.3** | **9.434** | — | — |
| r1280 | 0 | 2.30 | **234.1** | **9.537** | 9,117 | 946 |
| r1280 | 1 | 1.07 | **129.8** | **8.216** | 8,552 | 1,407 |

tok/s varied **2.2×**; ms/round varied **1.16×**. The cleanest case is the r768 pair: **108 vs 214 tok/s at the same ~9.4 ms/round**, differing only in whether the lookup drafter caught the continuation.

### 2.2 Reporting rules (enforced in the harness)

1. **Every result table carries `ms/round` and `tpr`.** `harness2.py` refuses to emit a row without them.
2. **Comparisons are made on `ms/round`**, because it is invariant to prompt choice. tok/s is reported beside it, never alone.
3. **A tok/s figure that moves without `ms/round` moving is a speculation result**, not an engine result, and is labelled so.
4. **`ms/token = ms/round / tpr`** when a per-token cost is needed. A headline may quote either, but the pair must be recoverable.
5. **Never quote a contextless peak tok/s.** The context (occupied tokens), KV precision, residency, reserve, drafter and prompt class travel with the number.
6. **Novel prompts by default.** A repeated prompt makes the lookup drafter accept ~3.35 tokens/round; this produced the spurious **327 tok/s** figure. Where drafter isolation is required, `--suffix-draft 0` (and `--lookup-max-t 0`) is used, which can only lower tok/s and is applied to every arm.

### 2.3 Replication and statistics

| rule | value |
|---|---|
| Headline reps | **n ≥ 3 clean warm reps**, rep 0 discarded as a cold-cache warmup |
| Reporting | **median + true worst case + non-overlapping ranges**; no mean-only claims |
| Single-stream headline | ms/round median over clean reps; per-rep ranges listed |
| Fleet headline | aggregate decode and wall rates, with per-lane medians and worst case |
| n < 3 or n = 1 | Labelled `[PRELIMINARY]`; never a headline |
| Statistical tests | Paired exact McNemar for tasks; paired per-chunk z-test for PPL; non-overlap for latency |

---

## 3. GPU exclusivity and anti-contention controls

### 3.1 The lock

- **`gpulock.py`** (`<BENCH_ROOT>/swarm/gpulock.py`) grants a single-writer GPU lock by creating `<BENCH_ROOT>/runs/GPU-LOCK` with the agent id. It is taken and released in `try/finally`; a reviewer never takes it (read-only).
- **One GPU workload at a time.** Zero concurrent engines; zero concurrent Ninja/NVCC builds during a measurement. A build is run **before** benchmarking, never overlapped.
- **No foreign process.** Before each arm the harness checks for a live `strata.exe` / `ninfer*` / `llama-*`; `harness2.py` refuses to run beside another engine.
- **RAM guard.** **Free RAM ≥ 6 GiB** before launch (early swarm arms used 4 GiB; the stricter 6 GiB is the Phase 1+ rule). The pinned host expert arena needs 10.67 GiB; a cold load against ~1 GiB produced a 16.50 tok/s collapse with `VirtualAlloc error 1314` and 4 KB pages. Any run with `< 4 GB` free RAM or a foreign engine is **discarded**, not reported.
- **Fresh process per arm**, and the server's `/health` must report the expected `family` and be owned by the launched pid.

### 3.2 The contention failure that set these rules

On resume, four PI experiments were queued against one GPU while seven agents ran. The machine had **0.7 GB free RAM**, the GPU at 15.7 GiB / 44 %, 65 °C. A 2-client burst took **533 s**, prefill read **36 tok/s**, and the 1-client row showed **658 tok/s** — which looked like a 3.4–4.9× HTTP penalty. A clean re-test on an idle machine with the lock held gave direct 2,030/2,326 vs HTTP 2,440/2,151 tok/s (and 2,698 with `--prompt-cache 0`): **no penalty exists**.

The rules derived: one experiment at a time; retire background agents before benchmarking; check orphaned engines and free RAM, not just the lock; discard any contaminated run. Recorded in `CONTENTION-FAILURE.md` and, later, the orphaned Phase-2B fleet process (14.9 GiB resident) found at the start of Phase 3.

### 3.3 Integrity verification

- Every result records **VRAM free at verify-window capture**. **0 MiB is a red flag**, not a result; it is either a paging artifact or a collapse.
- The launch profile records the **full effective command line**, engine `--stats` block, occupied context (`prompt_n`, not `--max-context`), tpr and acceptance.
- At close-out, `SHA256SUMS.txt` (33 entries) was verified against disk; the shipped engine was byte-compared with the archive member; production trees (`Documents/Strata`, `C:\NInfer`) were audited for modifications (**0**); the one unverifiable entry (`install.ps1`, release asset not downloaded) was reported as *not verifiable offline*, not as corrupt.

---

## 4. Parity and quality gating protocol

Every candidate must clear the gate appropriate to its claim. A neutral or regressing change is **not committed**; the tree stays clean.

### 4.1 Build baseline

Campaign binary vs shipped 0.1.74: **identical greedy output**; decode **+4.1 %** (sm_89-only build vs the release's sm_86+sm_89). This is the first gate: a build that changes greedy output is disqualified before any speed work.

### 4.2 Bitwise parity (`--deterministic`)

- Plain greedy decode on this engine is **not** bit-stable run-to-run (first divergence at token 15 pinned / token 6 auto on the same binary and ids). Therefore "exact greedy token equality" is only a usable gate with **`--deterministic`**, which fixes scheduling/execution policy.
- Gate: patched vs unpatched (or arm vs reference) must produce **token-identical continuations across 3/3 reps** at 64 tokens, at both matched and default cache.
- Caveat: `--deterministic` is **not** "scheduling only" — it forces `STRATA_PREFILL_CPU_SHARE=0` (if unset), `STRATA_SPEC_FIXED=1`, and defaults `pcie_frac=1.0` (missed experts computed on GPU). It is an execution/arithmetic-path mode, so a parity pass is a strong but policy-specific statement.
- `aed0711` passed 3/3 at `cache=auto` and `cache=7000`; Arm B/C parity passed 5/5 arms × 3/3; HC-Q6 **failed** and was rejected.

### 4.3 Differential parity vs llama.cpp

- `parity_dump.cpp` links llama.cpp's own `libllama`, accepts **token ids directly** (no tokenizer, no chat template), and writes raw `float32` logits in the same format as `strata.exe --dump-logits`.
- 5 prompts × 5 profiles, **64 greedy tokens each = 1,600 positions**. Compare the common prefix and the **first divergence**; score Strata's token by its **rank** and **logit margin** in llama's distribution at that position only. After the first divergence the prefixes differ, so later positions are not comparable.
- Thresholds: first-divergence margin **≤ 2.0 logits (normal) / ≤ 0.5 (strict)**; rank **≤ 10**. Confident positions on this model have margins 15–27; flat positions 0.04–1.37.
- Result: **25/25 PASS**; every first divergence is rank 2–7 with margin 0.04–1.37. No divergence at a confident position.
- Known limitation: the Strata logits dump is skipped for native-expert packs (`generate.cpp:24948`), so **full-distribution KL is not available** on this pack; the dumper is built and unit-tested and would produce it on a canonical pack.

### 4.4 Task quality

- **`delta/quality.py`:** 24 executed tasks (Python/JS code execution, JSON, arithmetic, reasoning, agentic), **n = 5 = 120 trials per pack**, paired by task, **exact McNemar**. This is the gate that closed Hybrid (105/120 vs 105/120, p = 1.0000) and rejected HC_Q4 (60/72 vs 63/72; `agentic_stock_value` 3/3→0/3) and HC_Q6 (115/120 vs 105/120, but `long_edit` 3/6→0/6 and `json_strict_build` 3/3→0/3).
- **`bench3way/suite_intelligence.py`:** 16 executed tasks, **n = 3 = 48 trials**; used for cross-engine comparison where the harness grades identically. Caveat: aggregate task accuracy can hide a single-category collapse, which is why every quantization change is **also** checked per task at n ≥ 3.
- **Caveat for the Hybrid pack:** the gate is task accuracy, not logit parity, because no llama.cpp GGUF exists for the hybrid construction (gate/up from `UD-IQ1_M`, down retained from IQ3_XXS/IQ3_S). This is stated wherever Hybrid is called "quality-neutral".

### 4.5 Perplexity

- **Corpus:** `ppl-corpus-40k.txt`, **46,620 tokens**, 0 duplicate paragraphs, **0 duplicated 13-token windows and 0 at 64**, checked twice on llama.cpp ids; 13,852-token margin.
- **Run:** `llama-perplexity -c 512 --chunks 64` → **32,768 scored tokens**.
- **Test:** identical corpus and chunk boundaries → **paired per-chunk**; recover per-chunk loss from the cumulative series (`loss_n = n·lnPPL_n − (n−1)·lnPPL_{n−1}`), then a paired z-test.
- **Result:** UD-IQ2_S **10.7061 ± 0.22405** vs UD-IQ1_M **11.1342 ± 0.23203**; Δ **+0.039208 nats = +4.00 % PPL**, se 0.006408, **z = +6.118**.
- **Why the old gate failed:** the 15,944-token corpus could not resolve a 2 % delta; `--chunks 32` requested 16,384 and silently scored less; and at `-c ≥ 1024` the window wraps and PPL degenerates to ~1.012. The largest valid window was 15,944 tokens.

### 4.6 Long context

- **Novel haystack**, generated from seeded templates; every document is unique, with **0 repeated 64-token windows**, so the prefix cache cannot replay one.
- **Token-measured sizing:** target `min(length, 0.94 × ctx)`; build to `target × 3.7881` chars; **measure with `llama-tokenize`** and correct (≤ 6 passes) until the document fits `0.99 × ctx`. The old `3.9` chars/token guess overshot and caused the false "128K is a model limit" conclusion.
- **5-needle retrieval** at depths 0.10 / 0.30 / 0.50 / 0.70 / 0.90; report occupied tokens (not allocated), warm TTFT, prefill tok/s, `ms/round`, tpr and needles.
- **Worst-case recomputation:** `suite_longctx.summarise` labels its **minimum** `ms/round` as `ms_per_round_worst`; true worst is recomputed from the raw reps (128K **4.795**, 64K **4.871**).

### 4.7 Fleet and interactive

- **Fleet:** distinct prompts per lane, warm reps, aggregate decode and wall rates reported separately; prefill excluded from the decode aggregate. 16-slot cells are reported at 4K and 16K separately because the result inverts.
- **Interactive:** a fixed 6-turn transcript (3.2K → 8.1K tokens), same answer cap, same machine, one engine at a time; cold vs warm TTFT, `ms/round`, tpr, acceptance and cache reuse reported.
- **Cross-engine caveat:** Bonsai is a separate engine (`C:\NInfer`) with its own server and is not reachable through `serve/server.py`; its recorded 371 tok/s is a cold-fleet number and is not comparable to Qwen4's interactive figures. Inkling is measured through the same HTTP harness; its 0 % reuse is real (no cache-disabling flag is passed, and TTFT climbs monotonically with the transcript), but `cache_n` is NInfer's own field, so the behavioural evidence carries the conclusion.

---

## 5. Independent adversarial verification protocol

### 5.1 Structure

- **Lead reasoning** plans, decomposes, arbitrates the single GPU, integrates source and makes final decisions.
- **Implementation workers** execute in parallel on zero-GPU tracks (source audit, kernel design, patch, harness) and **strictly serially** on the GPU (one lock, one engine).
- **An independent adversarial reviewer from a different model family** sits *outside* the research tree: it never proposes work, only tests claims. It is read-only, needs no GPU, and therefore never contends with a measurement.
- Reviews are **dispatched asynchronously in batches**, never gating research.
- Every claim carries a **raw artifact path**; a claim without one is not reviewed.

### 5.2 Two stages

1. **Blueprint/plan review before GPU spend.** For example, the 16-slot window design, the CICB resume proof, the HC-Q4/Q6 proposals and the quant patches were reviewed statically before they could consume the card or the build tree. This caught the `cicb-engine.patch` `-p3` requirement, the `cicb-server.patch` BYIELD-declined leak risk, the `ple-windows-io` auto-RAM overcharge, and the Q6 patch's compile-blocking hunk anchor.
2. **Escalation/artifact review after measurement.** Per-claim verdicts — **VERIFIED / HOLDS WITH CAVEATS / DISPUTED / FALSIFIED** — with primary-artifact evidence and required actions. DISPUTED/FALSIFIED is escalated before the claim is cited downstream; the PI writes the disposition to `reviews/ADJUDICATION*.md` and corrects any report that relied on it.

### 5.3 What the reviewer actually caught

- The **duplicate `--spec`** flag confound (Phase 1's "width sweep" was not a sweep).
- The **"scheduling-only"** mischaracterization of `--deterministic`.
- The **R2 50 %-lane** claim being true only of the `native_down_multi_kernel` fallback, not the active sm_89 LDS path.
- The missing **intel raw rows** and the wrong 2×2 discordance narrative.
- The **"entirely acceptance"** overstatement in the 152-vs-327 attribution.
- The **WDDM causality** overstatement (defect real; causation unproven).
- The **HC-Q4 UB** defect (the static audit `r-008`, a complete 3,789-byte, 20-line (19 newlines) read-only review archived at `results/reviews/r-008-hc-q4-review.md`, verified Q4_1 layout/indexing and flagged a loader error-path cleanup defect but **missed the divergent warp-shuffle UB**; empirical `--deterministic` parity and `delta/quality.py` caught it at runtime first).

### 5.4 Failure modes of the protocol (recorded, not hidden)

- **One review artifact never landed** (`r-010` absent), so the Q6 patch was self-audited; that audit is labelled a self-audit, not independent verification. The `r-008` static audit did land in full (3,789 B, 20-line: 19 newlines) but was a *static* review only, so it could not have caught the runtime divergent-shuffle UB — a coverage gap in the review type, not a missing artifact. The `r-011-phase3` request exists in the queue (`<BENCH_ROOT>/swarm/reviews/queue/r-011-phase3.md`, 10,202 B) and the Phase 3 verdict was returned inline, so it is cited as a queue artifact rather than an archived `done/` verdict.
- **One reviewer false positive:** it reported `CONFIG-AUDIT.md` missing because the queue entry carried a mangled relative path; the file existed. Fixed by absolute paths in review queue entries.
- **Batch latency:** a review can arrive after the next phase has started; the affected claim is marked pending until adjudicated.
- **Stage 2C (publication record) closed, distinct from the in-campaign reviews.** The staged publication tree underwent a further, independent two-stage adversarial review (Flint 40B Stage 1, then Glyph Cluster Stage 2C across three axes: `glyph-r1-claims-evidence.md`, `glyph-r2-chronology-repro.md`, `glyph-r3-licensing-privacy-release.md`). All three Stage 2C reports returned **PASS WITH FIXES REQUIRED** with **0 blocking content/PII/hash defects**, and every actionable fix was applied. These are record-level reviews of the prose/artifacts, not new measurements; the campaign's technical verdicts are unchanged by them.

---

## 6. Hardware constraints, methodological limitations, confounders, and unresolved questions

### 6.1 Machine-level constraints

1. **The model does not fit the card by design.** Experts (10.672 GiB) + PLE (10.73 GiB, SSD-streamed) exceed 16 GiB VRAM, and 31.65 GiB RAM is tight enough that the pinned 10.67 GiB host arena only just fits. Every configuration is a three-way arbitration between expert residency, KV windows and the desktop. This is structural for this model on this card, not a tuning failure.
2. **Laptop bandwidth and thermals.** The roofline uses **460 GB/s measured**, not 576 GB/s peak. Thermal throttling was **not** logged per run; only one 65 °C observation exists. Clock and thermal variation are therefore an **unbounded confounder** on absolute tok/s and on any cross-session comparison; within-session paired arms are the defensible comparison.
3. **WDDM paging is a single-machine behaviour.** The explicit-`0` reserve defect bypasses a 1280 MiB floor; the resulting 0 MiB state correlates with catastrophic slowdown, but the causal chain is **not** isolated (no WDDM/sysmem counter was captured), and the same nominal 0-MiB state also produced 190–249 tok/s runs. 0 MiB is a **reliability hazard**, and "expert thrash vs driver paging" is unresolved.
4. **Host-RAM starvation is a separate failure mode.** The expert arena loading against ~1 GiB free RAM fell back to 4 KB pages (`VirtualAlloc error 1314`) and ran at 60.59 ms/token, with `pool 0.000`. It is environmental, not a residency property, and is guarded by the ≥ 6 GiB free-RAM rule.

### 6.2 Measurement-instrument limitations

5. **The HTTP path loses the round count.** In HTTP-driven JSONs the `rounds` field is `null` (e.g. `<BENCH_ROOT>/raw/phase3/longctx-hyb_mtp2_off-20261205-051511.json`). With no round count the reporting layer divides elapsed time by **tokens**, so **`ms/round` degenerates to `ms/token`** and `tokens/round` is effectively 1.0. Any HTTP-derived per-round cost or acceptance is therefore **not trustworthy**; the authoritative round/tpr/acceptance numbers come from the direct engine's `--stats`. This is a real artifact of `server.py`, not a model property, and it is why Phase 3 re-ran the key arms against the engine directly.
6. **The profiler changes the schedule.** `STRATA_VERIFY_PROFILE=1` adds ~26 one-thread `<<<1,1>>>` stamp kernels per layer (~1,000–1,560 per window) and disables the shared-expert fork, the L2-prefetch forks, and the DF-branch mixer. The profiled schedule is **strictly more serial** than production. In particular, the "0.278 ms `hc0 norm`" is a layer-boundary gap with no kernel in it, inflated by the profiler; it is not a production cost and was struck from the ledger. Stage *shares* are usable; absolute stage times carry this bias.
7. **Logits-based full-distribution parity is unavailable on the native pack.** `--dump-logits` is skipped for native-expert packs (`generate.cpp:24948`), so parity is token-level differential, not KL. A canonical pack would unlock the full test; that is a separate project.
8. **`ms/round` is not directly emitted by the engine on all paths.** At 100 % residency the all-resident path skips the per-layer doorbell loop, so `--stats` accounts for 0.010 ms of a 5.883 ms round. Round cost is reconstructed from `decode … in X ms` ÷ rounds (with rounds from the speculation line), and the `verify-stage-timer` patch (gated `STRATA_STAGE_PROFILE`) was built to report launch/graph/commit/host-pre directly.

### 6.3 Scope and statistical limitations

9. **Single model, single quant, single machine.** Qwen4-35B-A3B `UD-IQ2_S` on one RTX 4090 Laptop. The Hybrid pack and `UD-IQ1_M` are the only quant variants; no other model or GPU was tested. Conclusions about "the engine" are conclusions about this geometry.
10. **Small suites.** The 8-task INT8-KV gate (n=8, one run each) supports "no detected regression on this suite", **not** general quality safety; mean LCP 14.25 / median 9.5 hides early divergence in 4/8 tasks. The 24-task quality suite at n=5 is adequate for a large effect but under-powered for a 1-task difference; `agentic_stock_value` was caught because it collapsed 3/3→0/3, not because the pooled test was significant.
11. **PPL is corpus-specific.** 32,768 scored tokens resolves ~2 % at high confidence; it does not resolve smaller differences, and it is one corpus (prose). It is a gate, not a capability score.
12. **Cross-engine quality is missing.** The 3-way comparison is **speed and retrieval only**; no cross-engine quality head-to-head exists. Bonsai could not be run through the harness, and Inkling is a different runtime.
13. **Prompt sensitivity remains.** The Measurement Law controls for draftability, but prompt-class differences (prose/code/agentic/copy) still move acceptance; arms are paired on prompt class, and copy/replay workloads are labelled.

### 6.4 Open questions (stated as open, not settled)

| # | Question | Why it matters | What would settle it |
|---|---|---|---|
| Q1 | Does GPU/CPU expert **overlap** matter at a non-resident operating point? | `R4 overlap = 0 of 0` is a dead counter; ~84 % of the pool is already hidden, and it is 0.000 ms at full residency. tqLLM designs explicitly for this overlap. | A residency sweep with per-run pool-ms and dispatch counts, plus `nvidia-smi`/WDDM sampling; the campaign did not close it. |
| Q2 | Is the 0-MiB collapse driver paging or expert thrash? | Determines whether a headroom margin is sufficient or a code fix is needed. | Re-run collapsed/nominal arms with pool-ms, miss counters and WDDM local/host memory telemetry. |
| Q3 | Is prefill serialisation fixable without a rewrite? | It is the binding constraint on the aggregate number that matters; `server.py` holds an admission lock for the whole prompt read, and the engine's overlap is a time slice. | Staggered-arrival A/B with a batched-prefill prototype; the CICB prefill win (−21 % on the arriving request) is a partial result. |
| Q4 | Is 128K full residency reachable? | At 128K, INT8 KV alone costs 353 slots and MTP costs a further 1,132; the lever is the K/V, not the drafter. | KV-precision/size sweep at 128K with the expert cache held at 10,240. |
| Q5 | Does `--batch-mtp` pay on a multi-round-per-slot workload? | A 256-token burst cannot test it (`0 of 0` drafts); the mechanism is plausible for long agent turns. | ≥ 4 turns/lane at 4K and 16K, n ≥ 3. |
| Q6 | Does thermal/clock variation move the absolute tok/s? | No per-run telemetry; laptop. | Log GPU clock, temperature and power per rep; compare paired arms across sessions. |
| Q7 | Can the 1.43× measured/floor gap be closed? | The residual is per-GEMV achieved bandwidth (~50 % of peak) plus the HC epilogue; the campaign's estimated ceiling is ~1.8×, not several-fold. | A new `record_window` topology (two-position pipelining) or fewer bytes (sub-4-bit head/dense), both beyond this campaign's scope. |

---

## 7. Reproducing a headline

The minimal honest recipe for any single-stream claim in this record:

```
# 1. Take the GPU lock; confirm no foreign engine; free RAM >= 6 GiB.
python <BENCH_ROOT>/swarm/gpulock.py take <agent>
# 2. Build first, benchmark second (never overlap).
call <BENCH_ROOT>/build_q4.bat
# 3. Run the engine directly with --stats (HTTP drops the round count).
strata.exe --pack <pack> --native <trunk40.gguf> --native-dense-gguf <trunk40.gguf> \
  --ple-gguf <shard2> --expert-profile <profile.bin> \
  --expert-cache <auto|N> --prefill 4096 --max-context <N> --kv <fp16|int8> \
  --vram-reserve-mib 768 --spec 2 --suffix-draft 0 \
  --tokens-file <ids.txt> --max-new <n> --stats
# 4. Parse: ms/round, tpr, acceptance, slots, VRAM free, occupied context.
# 5. Repeat >= 3 clean warm reps; report median, true worst, and ranges.
# 6. Release the lock in finally.
```

Any figure that cannot be reproduced by this recipe is `[PRELIMINARY]` at best and must say so.

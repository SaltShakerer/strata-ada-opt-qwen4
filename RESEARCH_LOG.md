# Research Log — Qwen4-35B-A3B Ada Optimization Campaign

**Subject:** Qwen4-35B-A3B `UD-IQ2_S` inference optimization on an RTX 4090 Laptop (16 GiB VRAM, sm_89, 76 SMs; i9-13950HX; 31.65 GiB RAM; Windows 11 WDDM; CUDA 13.4).

**Campaign source tree:** `<BENCH_ROOT>/src/strata`, branch `q4-ada-opt`, at **`aed0711`** (base upstream `119f81f`), clean tree at the end. Exactly one source commit was made during the campaign (`aed0711`); no other engine patch was adopted.

**Role of this document:** the chronological record — what was attempted, in what order, what the evidence showed at the time, and every self-correction and methodological failure as it happened. The positive contribution ledger is [CONTRIBUTIONS.md](./CONTRIBUTIONS.md); the falsified/rejected catalogue is [NEGATIVE_RESULTS.md](./NEGATIVE_RESULTS.md); the protocol is [METHODOLOGY.md](./METHODOLOGY.md); the milestone ledger is [CHANGELOG.md](./CHANGELOG.md).

---

## How to read this log

### Epistemic status tags

| Tag | Meaning |
|---|---|
| `[VALIDATED]` | Reproduces from primary artifacts; independently re-checked by an adversarial reviewer where marked. |
| `[CORRECTED]` | The campaign published or acted on a claim and later found it wrong; the correction itself is the entry. |
| `[FALSIFIED/REJECTED]` | The hypothesis is false, or the change fails an adoption gate even though the mechanism may be real. |
| `[PRELIMINARY]` | Measured once / under-powered / n=1; direction credible, not yet a durable claim. |
| `[BLUEPRINT ONLY]` | Source audit, arithmetic, or design produced but never measured on the GPU; no runtime adoption. |

The publication's other two documents use a slightly different legend (`VALIDATED WITH CAVEATS`, `EXPLORATORY / UNADOPTED`); the mapping is: `[VALIDATED]` ↔ VALIDATED; `[PRELIMINARY]` ↔ PRELIMINARY; `[BLUEPRINT ONLY]` ↔ EXPLORATORY/UNADOPTED; `[FALSIFIED/REJECTED]` ↔ FALSIFIED/REJECTED; `[CORRECTED]` ↔ CORRECTED.

### Evidence conventions

- `<BENCH_ROOT>` = `C:/Strata-Qwen4-Bench`, the external campaign workspace (engine builds, packs, raw run artifacts, swarm notes).
- `<USER_HOME>` = the account home directory. All personal paths are sanitized; no usernames or e-mail addresses appear in this record.
- `<CAMPAIGN_NOTES_ROOT>` = the campaign's private working-notes root on the campaign machine (path intentionally not reproduced). Campaign notes live at `<CAMPAIGN_NOTES_ROOT>/qwen4-ada-campaign/`.
- Raw evidence is named by its live location, e.g. `<BENCH_ROOT>/raw/phase2b/armB-summary.json`. The publication's `results/` tree is the authoritative archive: stock evidence at `results/stock/`, phase evidence at `results/phase1|phase2a|phase2b|phase3/`, reviews at `results/reviews/`. Every `<BENCH_ROOT>/raw/<phase>/<name>` citation has a verbatim copy at `results/<phase>/<name>` (stock: `results/stock/<name>`); `results/INDEX.md` and `results/MANIFEST.json` are authoritative where names differ.
- Times are local machine time (CST, UTC−6, per the campaign's own final state note). Git commits carry their own author timezone and are quoted verbatim. File mtimes are used only where no in-artifact timestamp exists, and are labelled as such.
- Hardware is a **laptop** RTX 4090 (76 SMs, 16 GiB), **not** a desktop 4090 (128 SMs, 24 GiB). Every number in this record is conditioned on that.

### The one-line history

Stock baseline → full-residency +28 % decode → WDDM reserve defect and a phantom "16K collapse" → contention-produced false HTTP penalty → clean re-baseline and the Measurement Law → Phase 1 (`aed0711` MTP fix, Hybrid −21 % signal) → Phase 2A (quality gates closed, IQ1_M priced, 64K closed) → Phase 2B (Hybrid + MTP breakthrough, 128K closed, CICB falsified) → Phase 3 (interactive/128K + MTP, fleet, HC-Q6 rejected, packaging audited).

---

## E0 — 2026-12-04, 13:15–13:25 — Stock acquisition and metadata audit

**Primary evidence:** model and pack file mtimes at `<BENCH_ROOT>/models/` and `<BENCH_ROOT>/packs/pack-IQ2_S/`; `<BENCH_ROOT>/gguf_probe.py`, `probe_info.py`, `coverage_check.py`, `catalog_vs_engine.py`. No download manifest with a wall-clock timestamp survives; the acquisition window is reconstructed from file mtimes, which is why it is stated as a range.

- `[VALIDATED]` `UD-IQ2_S` shard 1 (`…-00001-of-00002.gguf`, **14,020,075,616 B**) is present at 13:15, shard 2 (**11,520,258,240 B**) at 13:17.
- `[VALIDATED]` The native pack was extracted at 13:24–13:25: `trunk40.gguf` **13,533,289,600 B**; `dense.bin` **809,652,736 B**; `native_experts.txt` 2,630 B (40 layer rows × 256 experts).
- `[VALIDATED]` Metadata audit established the geometry used by every later experiment: 40 layers, 256 experts/layer, top-8 routing, `n_ff 512`, `n_embd 2048`, `q4_lite`; expert blob sizes 1,073,152 B (L0–23), 1,122,304 B (L24–31), 1,253,376 B (L32–39); total expert set **11,458,838,528 B = 10.671875 GiB**, mean **1,119,027.2 B**.
- `[VALIDATED]` The pack is a **native (IQ) expert pack**, not a canonical GGUF. That fact gates later work: it is why `--dump-logits` is unavailable (full-distribution parity is impossible) and why native-pack execution rules apply (`--spec >= 2`, `--prefill`; established in E4).
- `[VALIDATED]` Build baseline against the shipped 0.1.74 reference binary: **identical greedy output**, decode **+4.1 %** (the campaign build targets sm_89 only; the release carries sm_86+sm_89).
- `[PRELIMINARY]` Two non-obvious build blockers were found and documented in `build_q4.bat`: `rc.exe`/`mt.exe` exist only under the Windows SDK `10.0.26100.0/x64`, and CUDA 13.4 CCCL rejects MSVC's traditional preprocessor (`C1189`), requiring `/Zc:preprocessor` on both `CMAKE_CXX_FLAGS` and `CMAKE_CUDA_FLAGS`.
- `[VALIDATED]` The stock reference engine (`<BENCH_ROOT>/engine/strata.exe`, **236,190,208 B**, SHA-256 `87f86389…eefe7`) was never modified; production installs (app 0.2.24 / engine 0.1.72) were read-only throughout.

**What this epoch fixed for the rest of the campaign:** the byte model. The later correction to "10.672 GiB / 1,119,027 B" (already the value here) is the number every memory budget must use; the campaign's early shorthand "10.23 GiB / 1,073,152 B" is only the L0–23 uniform blob and is retired.

---

## E1 — 2026-12-04, 16:41–18:38 — Stock baseline and the real bottleneck

**Primary evidence:** `<BENCH_ROOT>/raw/kv-quality.json` (16:41); `exp-e11-decode-truth.json` (18:28); `exp-e12-stable.json` (18:32); `exp-e13-multislot.json` (18:38); `<BENCH_ROOT>/CAMPAIGN.md` §3–§4.

- `[VALIDATED]` **INT8 KV gate (first pass):** fp16 8/8 vs int8 8/8 task accuracy; mean longest common prefix 14.25 tokens (median 9.5). Divergence generally starts after the checked answer has appeared. Read at the time as "safe for throughput work"; later reviewers correctly downgraded this to "no detected regression on an 8-task suite", not general quality safety.
- `[VALIDATED]` **The bottleneck is CPU-side.** A `--stats` profile at 1 slot, 8 K context, fp16 KV: **26.29 ms/token wall**, of which the **CPU expert pool is 11.34 ms/token over 40 layers (43 %)**, pool drain 10.08 ms/token, `pool multi` gate/up 10.02 ms/round at **1.2 GB/s**; expert-cache hits **30,230 / 31,187 = 0.9693**. Only ~3 % of lookups miss, but each miss is a 1.2 MB IQ2_S gate/up dot product on the CPU pool.
- `[VALIDATED]` **`R4 overlap = 0 of 0`** was read as "the designed GPU/CPU overlap never engages". This later became a correction (E3): the counter is dead on native packs.
- `[VALIDATED]` **Full residency eliminates the pool.** Forcing all 10,240 experts resident (`--expert-cache 9600`, which the sizer expands to 10,240) drove pool work to **exactly 0.000 ms/token** and lifted decode **118.6 → 152.0 tok/s (+28.1 %, n=4)**; min 146.7, max 157.3.
- `[VALIDATED]` **The two levers do not compose at 8 slots.** auto fp16 190.1 agg / 150.2 min; auto int8 **215.7 / 211.8 (+13.5 %)**; filled fp16 31.4 / 22.4; filled int8 91.0 / 36.3. Correct combination: **auto residency + INT8 KV**, 215.7 agg, 211.8 worst case, −7 % TTFT.
- `[FALSIFIED/REJECTED]` `STRATA_QFUSE=1` is neutral on Ada: `nv_defaults.cpp` pushes the q4_opt extras only in the sm_86 branch; 5 arms × 2 reps moved 118.2 → 118.8. The fork's +9.5 % was an sm_86 (RTX 3090) result.
- `[FALSIFIED/REJECTED]` Cross-request prefix sharing is already present: `cache_n` = 979–1,295 tokens/request; explicit `strata_prefix` pinning across 8 agents × 5 turns changed nothing.
- `[FALSIFIED/REJECTED]` 4-bit expert re-encoding (`STRATA_EXPERT_NIBBLE`) is a capacity **loss** by arithmetic: generalised to 2048×512 it needs 1,130,496 B/expert vs the 1,073,152 B IQ2_S blob (**1.47× larger**, 4.31 vs 2.56 b/w), fitting 7,246 experts instead of 10,240.
- `[CORRECTED]` (recorded later, E3) `--expert-cache 9900` and `10240` are the **same configuration**: the sizer budgets with the largest blob and spends it on the 10.7 %-smaller mean blob, so any N ≥ ~9,280 buys all 10,240 slots. The "9,900 → 151.0 vs 10,240 → 152.0" comparison was never a comparison.

**First methodological warning (not yet generalized):** the 152 figure was taken at **0 MiB free VRAM**, and `exp-e11` already contained a full-residency rep at **48.51 tok/s with pool 0.000**. The campaign noted the instability but did not yet know it was a headroom effect.

---

## E2 — 2026-12-04, 18:39–20:48 — WDDM reserve defect and the phantom "16K collapse"

**Primary evidence:** `<BENCH_ROOT>/swarm/alpha/raw/len-scaling.json` (20:17) and the `len-*.txt` arms; `CORRECTION-WDDM.md` (20:48); `reviews/done/r-001-verdict.md` (20:08); `reviews/ADJUDICATION.md` (20:09).

- `[VALIDATED]` **Code defect is real.** `generate.cpp:4167` marks an explicit `--vram-reserve-mib 0` as `vram_reserve_given = true`; `low_vram_rules.hpp:71-80` then returns the given 0 instead of the 16 GiB WDDM floor `kWddmFloor16GPlusMib = 1280`. A load can therefore end with **0 MiB free**, and the driver can page GPU memory to host over PCIe.
- `[VALIDATED]` **Measured symptom:** alpha's contaminated-low-headroom arms ran at **65.83 ms/token (S1, 977 ctx)** and **89.43 ms/round (S2, 3,953 ctx)**, both at 0 MiB free; the arms with 101–271 MiB free ran **6.54 ms/token (S3, 7,985 ctx)** and **4.35 ms/token (S4, 15,570 ctx)** — i.e. faster at *greater* context.
- `[CORRECTED]` **The causal claim was narrowed.** The reviewer (r-001b/r-002a) correctly refused "reserve 0 caused the collapse": *every* alpha arm passed reserve 0, including the fast ones; there was **no reserve≠0 A/B anywhere in the raw data**; S1/S2 are contaminated (logs show `expert arena needs 10.67 GiB … another engine still exiting?`); and 229.85 tok/s was n=1/64 tokens against a 60.57 n=1/128-token comparator. Published instead: *0 MiB post-load headroom correlates with catastrophic slowdown; with ~100–270 MiB free, decode is flat in occupied context.*
- `[CORRECTED]` **The "16K decode collapse" narrative was withdrawn.** `CONFIG-AUDIT.md` §5's 60.6 tok/s at 16 K was a 0-MiB artifact, not a model/kernel property. The PI's H-1 hypothesis (QSA KV read at ~11 % of bandwidth) was refuted *by its own premise failing*: there was no 9.65 ms/token of attention work to explain.
- `[CORRECTED]` **Bimodality, not determinism.** At identical nominal 100 %-resident, 8-slot, 0-MiB conditions, `exp-e8 C_int8_9800` produced `[244.5, 224.9, 193.3, 48.0, 45.4]`. "0 MiB free ⇒ collapse" was restated as a **reliability hazard**; expert-thrash is an untested competing mechanism.
- `[VALIDATED]` **The stable operating point is a headroom floor, not a slope.** `RESERVE-SWEEP.md` (21:48): reserve 0 → 10,240 slots, 66–282 MiB free, med 174.6 tok/s, tpr 1.13; reserve 768 → 9,356 slots, 734–1,124 MiB free, med **213.3**, tpr 2.02; reserve 1280 → 8,722 slots, 1,272–1,400 MiB free, med 141.5, tpr 1.15. 400 MiB ≈ 1,400 MiB; 1,280 costs ~1,500 slots for no gain.

**The correction that changed the campaign's method:** a "performance ceiling" that coincides with a resource at exactly 0 is a measurement defect until proven otherwise. From here on, every artifact had to record `VRAM free at verify`.

---

## E3 — 2026-12-04, 19:50–23:17 — Swarm wave, contention failure, clean re-baseline, cache discovery

**Primary evidence:** `swarm/epsilon/REPORT.md`; `swarm/beta/REPORT.md`; `swarm/delta/REPORT.md`; `AGENTIC-CACHE.md`; `CONTENTION-FAILURE.md` (23:17); `RESUME-SESSION.md`; `MEASUREMENT-LAW.md` (22:40); `STATUS.md` (21:25); `BRIEF.md` (20:49); `gpulock.py` (22:39); `raw/pi-*.json`.

- `[VALIDATED]` **Seven research agents + a PI + an independent reviewer** ran concurrently (alpha 16K, beta streaming/overlap, gamma prefill/slots, delta parity, epsilon baselines, zeta weights, eta speculation, iota tqLLM).
- `[VALIDATED]` **Cross-engine baseline:** Qwen4 146–152 single-stream vs Inkling SQ-10 116.6 (DFlash2) vs Bonsai 112; at 8 slots Qwen4 215.7 vs Inkling 299.8 vs Bonsai 371. Qwen4 led single-stream and trailed multi-slot.
- `[VALIDATED]` **Differential parity was built:** `parity_dump.cpp` against llama.cpp's own `libllama`, 5 prompts × 5 profiles × 64 greedy tokens, all 25 PASS; every first divergence is a rank 2–7 near-tie with margin 0.04–1.37 logits (confident positions have margins 15–27).
- `[VALIDATED]` **The tqLLM negative:** their CPU expert kernels are the same **1.2 GB/s** on our bytes (rel 1.4e-7 agreement); the portable idea is their GPU/CPU overlap design, not a kernel win. Their engine cannot run natively on Windows (MoE engines unported; WSL2 absent).
- `[CORRECTED]` **Contention produced a fake "HTTP costs 4× on prefill".** Six background experiments were queued against one GPU while seven agents ran. RAM fell to **0.7 GB**; a 2-client burst took **533 s**; prefill read **36 tok/s**; the 1-client row showed **658 tok/s**. A clean re-test on an idle machine with the lock held: direct 2,030/2,326 tok/s vs HTTP 2,440/2,151 (and 2,698 with `--prompt-cache 0`) — **no penalty**. Recorded as the PI's error, with the fixes: one experiment at a time; retire agents before benchmarking; discard any run with <4 GB free RAM or a foreign `strata.exe`.
- `[CORRECTED]` **`prompt_n` / `cache_n` were read backwards.** The fields mean (fresh read, reused prefix), not (total, reused). The misread produced `reuse_pct` of 10,756 %. Correct reading: an 8-turn, ~3,374-token conversation resumes having read **21 tokens**; TTFT falls from 1,228 ms to 55–81 ms (**15–23×**) and stays flat. Reproduced independently (3,831 tokens, 88 fresh, 3,743 reused).
- `[CORRECTED]` **The re-baseline was itself confounded.** With the floor active, `REBASELINE.md` measured 214–274 tok/s at 2K–32K and "decode is fastest at the longest context". `RESERVE-SWEEP.md` then showed the arm ordering tracked **tokens/round** (the reserve-768 arm's two reps were 135.0 and 291.6 on identical settings), not headroom. The 16 K 254.9 and 32 K 273.8 are real measurements but not comparable to each other or to the old 60.6. The old 60.6 at 0 MiB *was* a genuine collapse.
- `[VALIDATED]` **The Measurement Law was stated and adopted.** `decode_tok_s = tokens_per_round / (ms_per_round / 1000)`. From one configuration: r768 rep0 tpr 2.04 → 214.4 tok/s at 9.528 ms/round; r768 rep1 tpr 1.00 → **108.3 tok/s at 9.434 ms/round**. ms/round varied 1.16× while tok/s varied 2.2×. `harness2.py` now reports tpr, acceptance, ms/round, worst case and VRAM free in every row and refuses to run beside another engine.
- `[VALIDATED]` **Three-way interactive result:** same 6-turn transcript — Qwen4 133.7 tok/s / 0.63 s per turn vs Inkling 75.5 / 1.11 s; Bonsai was not runnable through the harness (separate engine, `C:\NInfer`). The earlier fleet-metric framing was a framing error, not a contradiction.
- `[VALIDATED]` **The harness wave began** (`harness2.py`, `gpulock.py`, the corrected launch profile) and the measurement discipline was made structural.

**This is the campaign's most important methodological epoch.** The same error class — attributing a mechanism to a correlation on n=1 with tokens/round uncontrolled — appeared three times (327 replay, 152-vs-327, re-baseline). The process fix was a harness that cannot report a number without tpr and ms/round, not an intention to be careful.

---

## E4 — 2026-12-04 23:53 → 2026-12-05 00:40 — Phase 1: the `aed0711` MTP fix, Hybrid signal, decode anatomy

**Primary evidence:** git `aed0711` (2026-12-04 23:53:18 −0600, `engine/src/core/mtp.cpp`, +25 lines); `<BENCH_ROOT>/raw/phase1/*` (first artifact 00:23); `swarm/phase1/NOTES-phase1.md`; `swarm/escalations/ESC-001-phase1.md` (00:40); `reviews/done/r-003-phase1-review.md`.

- `[VALIDATED]` **MTP drafter patch, `aed0711`.** The MTP sidecar carried full copies of `token_embd.weight` and `output.weight` (540,344,320 B each = 1,030.6 MiB) that the drafter never reads. Dropping them took the drafter **1,933 → 902 MiB**, freed **1,031 MiB**, and gave **+966 slots (7,897 → 8,863)** at matched cache. Parity: patched vs unpatched token-identical **3/3** at `cache=auto` and `cache=7000`; acceptance **0.8163** both arms; ms/round unchanged (11.50 → 11.48).
- `[VALIDATED]` **Premise corrections found in Phase 1:** CUDA window graphs are already captured (`verify.cpp:3813`, `refresh_ar`, logged "captured the N-token window … in 6.7–7.8 ms"); `--spec 0` is refused on native packs (`generate.cpp:6027`); plain greedy decode is not bit-stable run-to-run without `--deterministic` (first divergence at token 15 pinned, token 6 auto).
- `[CORRECTED]` **The PPL gate was under-powered and mis-sized.** The corpus is **15,944 tokens**; `-c 512 --chunks 32` requests 16,384 and silently scores less; at `-c ≥ 1024` the window wraps and PPL degenerates to ~1.012. Across 4,096 / 8,192 / 15,944 scored tokens the IQ1_M delta moved −1.77 % / +0.99 % / +4.25 % with |z| < 1.3. Every prior PPL number came from a window that could not support its claim.
- `[VALIDATED]` **Hybrid pack signal:** same prompt/flags/reserve, only the expert material varied. IQ2_S **7.25 ms/round, 140.1 tok/s, 9,695 slots, 10.10 GiB**; Hybrid **5.72 ms/round, 174.8 tok/s, 10,240 slots, 9.02 GiB** — **−21.1 %** ms/round on undraftable prose, because the smaller set reaches 100 % residency and unlocks the zero-doorbell graph. Quality gate **owed at this point**.
- `[VALIDATED]` **34-stage decode anatomy.** `STRATA_VERIFY_PROFILE` (34 CUDA-event stages/layer) at T=1, 100 % residency, n=2: **GPU stage total 6.635 ms/round**, against a 1.99 GiB / 460 GB/s floor of **4.65 ms** = **1.43×** (the byte-exact 1.517 GB weight model gives a 3.299 ms floor and **2.03×**; see METHODOLOGY §1.4 — the two denominators are different accounting choices, not two measurements). Category split: dense 25.8 %, MoE+expert 27.2 %, hyper-connection **19.7 % (1.307 ms)**, LM head 9.6 %, QSA 7.3 %, GDN 5.0 %, other 5.4 %. Largest singles: `GDN.qkv gemv` 0.843, `GDN.VRAM hits` 0.730, `GDN.head` 0.639.
- `[FALSIFIED/REJECTED]` 9 Windows-gated flags + `GDN_TC`/`GDN_CONVL2` + `ATTN_V3` + `DEVICE_HITS` + `SMALL_UNR` + `ASYNC_LAUNCH`: single-stream n=3 all within base's 1.047 spread; 8-slot 41.1 → 42.4 tok/s, overlapping.
- `[FALSIFIED/REJECTED]` PLE SSD I/O is not a decode lever: `mmap`/`ram` remove 100 % of the reported 128.7 ms "blocked" time and change ms/round by **0.03 ms**.
- `[PRELIMINARY]` Width sweep (n=2) said MTP loses to lookup-only on every prompt class (prose 7.28 vs 10.65–11.46; code 9.42 vs 17.46–18.08; copy 9.92 vs 17.06–18.60). **This conclusion was later falsified (E7).**
- `[CORRECTED]` **The Phase 1 `--spec` confound.** The commands appended `--spec 4 --spec-min-p 0.5` *after* the profile's `--spec {1,2,3}`; the parser takes the last one (`generate.cpp:4210`), so the "spec1/2/3" arms were not distinct width arms. The harness now asserts `spec_count == 1`.
- `[BLUEPRINT ONLY]` The Phase 2 architecture wave was dispatched (E5).

---

## E5 — 2026-12-05, 00:09–01:00 — Parallel architecture and harness wave (Workers 2–7, 9–10)

**Primary evidence:** `<BENCH_ROOT>/swarm/phase2/*.md`; `swarm/patches/*`; `reviews/done/r-003-patches-review.md`, `r-004-decode-review.md`, `r-006-sm89-kernels-review.md`, `r-007-hc-fusion-review.md`, `r-008-hc-q4-review.md` (3,789 B, 20-line: 19 newlines); `raw/phase1/ws2e-parity.json` (00:23).

> **Source gap:** no standalone **Worker 5** deliverable exists under `swarm/phase2/` — the directory holds Workers 2, 3, 4, 6, 7, 9 and 10. This record does not attribute a blueprint to Worker 5; the shared harness controls (`harness2.py`, `gpulock.py`) are recorded where they are evidenced, not assigned.

- `[BLUEPRINT ONLY]` **Worker 2 — decode anatomy.** Established that the round at 100 % residency is **5.883 ms** (96 tokens / 564.8 ms, tpr 1.00), not 7–9.6 ms; the window graph is already captured; the realistic ceiling is **1.8×** (3.3–4.1 ms), not "several-fold"; the residual is per-GEMV achieved bandwidth plus HC epilogue. Also catalogued what is *not* worth doing (PDL is sm_90+, the exact bit-plane head is Q8/Q6-only and T≥4, the GDN megakernel is refused by `SIDE_MIXER`/`self_commit`/Q8-only).
- `[BLUEPRINT ONLY]` **Worker 3 — CICB.** Piecewise GDN/QSA/PLE resume proof with seven invariants; the two real parity breaks are KVA declining continuation reads at `pos0 != 0` and the CPU prefill share flipping between pieces. Patches additive and inert when unset.
- `[BLUEPRINT ONLY]` **Worker 4 — quant + PLE.** `iq2-down-proj.patch` adds down types 16/17/22 to `STRATA_D_FMTS` (three macro tokens; the only blocker to full `UD-IQ1_M` at 7.891 GiB). FNT4 no-go: the encoder requires BF16 safetensors and cascades; FNT4 group-512 is 2.03 bpw vs IQ1_M's 1.75. Two PLE defects: B3 prices a 10.67 GiB arena the `--mmap-experts` run will never fill (refuses RAM residency; tree note 845 → 132 ms PLE block), and B4 hardcodes `PAGE = 4096` against 8K/16K sector volumes (total direct-read failure).
- `[BLUEPRINT ONLY]` **Worker 6 — sm_89 kernels.** Down-projection 16/17/22 hits the 50 %-lane fallback; the LDS sub-16 path is correct for 18/21; `sm89-dense-head` acts only at `ncols == 1`; `sm89-down-512` risks multi-entry regression.
- `[BLUEPRINT ONLY]` **Worker 7 — HC fusion.** The live HC path is Q8_0 (`STRATA_HC_Q8=1`, 0.34 GiB), not 640 MiB BF16; RMSNorm is already fused into `gr_down_q8_fast_kernel`; HC streams at **94.6 % of 460 GB/s** (356,515,840 B in 0.819 ms = 435 GB/s). The `sm89-hc-fusion.patch` is capture-safe but its own profiling gate (`!prof_on_`) makes the proposed A/B impossible.
- `[CORRECTED]` **Worker 9's Σz⁴ error.** The HC-Q4 blueprint reported "per-32-block kurtosis 9–177" and built three structural fixes on the assumption of heavy tails. Worker 10 showed that is the **uncorrected fourth-moment sum `Σz⁴`** (a Gaussian gives 3·n = 96 at n=32); the **unbiased kurtosis is 3.69 (p50 3.20)** — essentially Gaussian. The Q4_1 cliff is ordinary 17-level rounding spread evenly over every block; no outlier-peeling/row-gating/adaptive scheme recovers it. Q4_1 measures **21.5× Q8_0**.
- `[BLUEPRINT ONLY]` **Worker 10 — HC precision.** The Pareto knee is Q6_0 (26 B/32, −23.5 %, 80 MiB, 6.32× weight-level, ~4.0× end-to-end); the only point inside ~3× is Q7_0×Q7_0 (−11.8 %, 50 MiB, 2.85×). Two bugs were caught in the patch before any GPU run: a single `__ldg` over-reading an unaligned 26 B block, and a divergent `__shfl_sync` under a `lane < 8` predicate.
- `[CORRECTED]` **Review-artifact status (previously mis-stated as a stub).** `r-008-hc-q4-review.md` is a **complete 3,789-byte, 20-line (19 newlines) Glyph Cluster read-only static audit**. It verified the Q4_1 layout, nibble indexing and graph path, and flagged a loader error-path cleanup defect — but it **missed the divergent warp-shuffle UB**, which empirical `--deterministic` parity and `delta/quality.py` caught at runtime. The earlier `ESC-003` note that `r-008` "landed as a 44-byte stub" was itself stale; the on-disk file has always been the full audit archived at `results/reviews/r-008-hc-q4-review.md`. The genuine gap is `r-010-hc-q6-review.md`, which never landed, so the Q6 patch was self-audited by its author and that audit is marked as such. Neither point is a technical result.
- `[VALIDATED]` **Harness controls formalized:** `gpulock.py` (one GPU workload), `harness2.py` (tpr/acceptance/ms-round/worst-case/VRAM-free in every row; refuses a foreign engine), `RUN`/parity/quality scripts with `n ≥ 3`.

---

## E6 — 2026-12-05, 01:10 → 02:33 — Phase 2A: quality gates closed, IQ1_M priced, 64K closed

**Primary evidence:** `<BENCH_ROOT>/raw/phase2a/ppl40k-summary.json` (01:10), `quality-*-n5.json`, `h2h-summary.json`, `longctx-qwen4-4k-128k.json`, `bonsai-prompt-limit.json`; `ESC-002-phase2a.md` (02:33); `reviews/done/r-005-phase2a-review.md`.

- `[VALIDATED]` **Hybrid quality gate CLOSED.** `delta/quality.py`, 24 executed tasks × n=5 = 120 trials/pack: **105/120 vs 105/120**, paired McNemar **p = 1.0000** (A better 1, B better 1, both solid 20, both fail 2). `suite_intelligence`, 16 tasks × n=3 = 48: **35/48 vs 30/48**, paired **p = 1.0000** as published. The gate blocking Phase 1's −21 % win is closed for **task accuracy** — not logit parity (no llama.cpp GGUF exists for the hybrid pack).
- `[CORRECTED]` **The intelligence-suite discordance narrative was wrong.** ESC-002 stated the 16-task comparison as "A 3, B 2, both fail 3 → p = 1.0000". Raw-row recompute (r-005 P1) gives **A (IQ2_S) better 3, Hybrid better 0, both fail 3 → exact McNemar p = 0.25**. Direction and non-significance are unchanged; the discordant cells were misreported.
- `[VALIDATED]` **The −21 % reproduces and the mechanism is confirmed.** Only the expert material varied, novel prompts, n=3, non-overlapping ranges: prose **7.39 → 5.89 ms/round (−20.3 %)**, agentic **8.30 → 5.84 (−29.7 %)**, code **10.23 → 8.23 (−19.6 %)**; 10,240/10,240 slots every row. 8-slot burst: 4K **156.3 → 173.1 agg (+10.7 %)**, 16K **338.4 → 360.5 (+6.5 %)**.
- `[VALIDATED]` **Full IQ1_M is priced and gated against.** Zero-duplicate **46,620-token** corpus (0 duplicate paragraphs; 0 duplicated 13- and 64-token windows), `-c 512 --chunks 64` = **32,768 scored tokens**, paired per chunk: IQ2_S **10.7061 ± 0.22405** vs IQ1_M **11.1342 ± 0.23203**; Δ **+0.039208 nats = +4.00 % PPL**, se 0.006408, **z = +6.118** → decisive. The earlier +4.25 % at 15,944 tokens was the right sign, under-powered.
- `[VALIDATED]` **`ws1c` env forwarding verified** (base log 0 arming lines, parallel log 4); the 8-slot negative is real, not a harness failure.
- `[FALSIFIED/REJECTED]` **`STRATA_SPEC_COST` is structurally inert on the shipped path** (`cost_window_applies` requires `use_mtp`; no `--mtp` → no effect; prose −0.09 %, code +0.59 %, overlapping). With MTP it fires and is harmful (+11.3 % prose, acceptance 1.00 → 0.68; n=2 direction only).
- `[VALIDATED]` **6-turn interactive:** Qwen4 Hybrid **5.21 ms/round / 192.1 tok/s** vs IQ2_S 6.38 / 156.8 vs Inkling SQ-10 16.52 / 60.5 with **0 % cache reuse** (warm TTFT 2,549 ms > cold 1,236 ms). Bonsai **0/3** clean.
- `[VALIDATED]` **Bonsai operational ceiling:** serves **4,396 tokens**, crashes at **4,800** with `cudaErrorCooperativeLaunchTooLarge` at `bf16_gdn_gating_proj_kernels.cu:325` (client sees `WinError 10054`). Its 3/16 intelligence score is **not** a capability measurement (engine crash + quoted-fence extraction bug; `py_debug_offbyone` regrades to PASS 4/4).
- `[VALIDATED]` **Long context 4K→64K is flat:** IQ2_S 4.88/4.97/5.09/5.19 ms/round, Hybrid 4.72/4.56/4.83/4.90, 5/5 needles at every depth.
- `[VALIDATED]` **128K was a suite bug:** `CHARS_PER_TOKEN = 3.9` produced **134,292 tokens** against a 131,072 window and the engine refused (it never truncates). The real ratio is 3.7881.

---

## E7 — 2026-12-05, 02:33–04:57 — Phase 2B: Hybrid+MTP breakthrough, 128K closure, CICB falsified

**Primary evidence:** `<BENCH_ROOT>/raw/phase2b/armB-summary.json` (03:49), `armB-parity.json`, `armA-summary.json`, `armC-quality.json`, `armD-tax-summary.json`, `longctx-128k.json`, `longctx-calibration.json`; `ESC-003-phase2b.md` (04:57); `reviews/done/r-009-phase2b-review.md` (05:03).

- `[VALIDATED]` **Arm B — the breakthrough.** `aed0711` + baseline binary; scale/round cost per **token** (`ms_per_round / tpr`), n=3, non-overlapping, `slots = 10,240` every row, VRAM free 1,047–1,095: prose **5.710 → 4.640 ms/tok (−18.7 %)**, code **5.676 → 3.829 (−32.5 %)**, agentic **5.755 → 4.662 (−19.0 %)**; `mtp_k4_ch` is a code specialist (**−46.2 %**, tpr 3.46, accept 0.986). Parity `--deterministic`, 64 tokens, **5/5 arms 3/3 identical**, drafts genuinely landed (24/29 at k2, 28/39 at k4_ch). Why Phase 1 missed it: with 100 % residency and the −1,031 MiB drafter, MTP needs 902 MiB inside a 2,009 MiB window — **zero experts evicted**.
- `[CORRECTED]` **Phase 1's "MTP loses" verdict was falsified.** It was an eviction artifact plus the duplicate `--spec`. MTP is a 19–46 % per-token win at full residency.
- `[VALIDATED]` **Arm A — clean null.** 2 packs × 6 arms × 3 prompts × 3 reps = 108 rows. `R1 STRATA_L2_PF=1` **regresses** +2.04 / +4.61 / +0.95 % (non-overlapping); head/hcfuse/grwide/grv3 within ±1.5 % and overlapping. All four bitwise-parity 3/3. Re-measured with the drafter off (tpr 1.00): ±2.5 %, all overlapping. `verify-zero-sync-or-graph.patch` was itself corrupt (hunk counts) and fixed on disk.
- `[FALSIFIED/REJECTED]` **Arm C — HC_Q4 rejected, and the shipped kernel had a real defect.** `gr_quantize_q4_1_kernel` called `__shfl_xor_sync(0xffffffffu, q, 1)` inside `if ((lane & 1) == 0)` — 32-lane mask, 16 lanes execute → undefined behaviour; pre-fix `delta/quality.py` **0/72** and ids diverging at position 0. Post-fix: +320 MiB freed, +300 slots on IQ2_S (9,608 → 9,908), speed within noise, quality **60/72 vs 63/72**, with **all three regressions the same task `agentic_stock_value` 3/3 → 0/3**. Do not adopt; the +300-slot mechanism is the reusable part.
- `[FALSIFIED/REJECTED]` **Arm D — the CICB decode-tax claim is false.** Lane A decodes 96 tokens; lane B arrives 0.35 s in with an 8,246-token prompt. Decoder ratio: base **0.171**, `WINDOWS=1` 0.151, `WINDOWS=2` 0.135 — worse, non-overlapping. What CICB *does* buy is B's prefill **3,040 → 2,402 ms (−21 %)**. GDN parity **12/12 identical**. `cicb-engine.patch` needs `-p3`.
- `[VALIDATED]` **Arm D — 16-slot windows pay at 4K only.** 4K: 8/12/16 slots → **334.0 / 362.8 / 361.0 decode tok/s** (+8.1 % 8→16), 16/16 admitted. 16K: 276.0 / 292.9 / **264.6** (16 slots regress). Re-run at reps=4: 16 slots/16K = **264.8 median, 260.2 worst**, 117 MiB free.
- `[VALIDATED]` **Arm E — 128K closed.** With token-measured sizing (`build_cell` measures with `llama-tokenize`; 3.7881 chars/token): **122,563 occupied tokens (93.5 %)**, 5/5 needles at every depth, **181.1 tok/s**, **5.52 ms/round** (worst 5.54), warm TTFT 383 ms, 2,085 MiB free. It was a suite sizing bug, not a model limit.
- `[VALIDATED]` **Arm E — Inkling's 0 % reuse is real.** `core.py` passes no cache-disabling flag; `cache_n = 0` on all six turns with TTFT climbing 1,251 → 3,502 ms. A model re-prefilling the transcript every turn looks exactly like this.
- `[VALIDATED]` **No new commits adopted in Phase 2B.** Neutral/regressing/rejected patches are not committed; `q4-ada-opt` stayed at `aed0711` with a clean tree; only tooling, artifacts, and two patch-file repairs changed.

---

## E8 — 2026-12-05, 05:07–06:20 — Phase 3: interactive/128K + MTP, fleets, HC-Q6 rejection, packaging

**Primary evidence:** `<BENCH_ROOT>/raw/phase3/*` (05:07–06:15), `integrity-audit.json` (06:15), `parity-*.json`, `micro-*.txt`, `fleet-*.json`, `warm-*.json`; `ESC-004-phase3-final.md` (06:20); `NEON-LEAD-STATE.md` (06:22); `swarm/phase3/p3*.py`.

- `[CORRECTED]` **An orphaned Phase 2B fleet process was found holding the GPU at session start.** `armD_fleet.py --slots 16 --ctx 16384` (parent dead, **14.9 GiB resident**) was terminated before any Phase 3 measurement. This is a process-hygiene failure, recorded rather than silently absorbed.
- `[VALIDATED]` **6-turn interactive, Hybrid + patched MTP:** **4.679 ms/round (worst 4.856), 213.7 tok/s (worst 205.9), acceptance 0.927, warm TTFT 971 ms**, 9,731 slots, 1,757 MiB free — vs Phase 2A Hybrid-no-MTP 5.210 / 192.1 (**−10.2 % ms/round / +11.2 % tok/s**). `--suffix-draft 0` is the default: the lookup-on variant has the same median, a worse worst case (5.087 vs 4.856) and lower acceptance (0.837 vs 0.927). Parity: 5/5 arms 3/3 PASS, `first_divergence = null`.
- `[VALIDATED]` **128K with INT8 KV + MTP:** **122,748 occupied tokens (93.6 %)**, **4.667 ms/round (true worst 4.795), 214.3 tok/s, acceptance 1.000, warm TTFT 452 ms, 3,423 tok/s prefill, 5/5 needles, 8,755 slots, 1,733 MiB free**. 64K: 65,298 tokens, 4.647 / 215.2, 5/5. The measured INT8-no-MTP control (9,887 slots) ran **7.394 ms/round / 135.3 tok/s** — MTP buys **−36.9 %** at 128K *even while* residency drops 9,887 → 8,755. Honest statement: **85.5 % residency**, not full.
- `[CORRECTED]` **`suite_longctx.summarise` mislabels its minimum ms/round as `ms_per_round_worst`.** True worst was recomputed for every long-context row (128K **4.795**, 64K **4.871**); earlier "worst" figures from that function are best cases.
- `[FALSIFIED/REJECTED]` **`--batch-mtp` does not pay on bursts.** Armed cleanly (`"N slot drafters on CUDA0 (7 MiB of private K/V state each)"`), but at 4/8/12 slots on 4K the aggregate is 253.8 / 249.3 / 245.8 vs base 284.9 / 312.8 / 187.1 (**−10.9 / −20.3 / −31.8 %**) and costs 299–1,448 expert slots. Engine log: **`drafts accepted 0 of 0`** on every lane — a 256-token burst finishes inside one window. The single 16K/12-slot cell where it "holds" (198.5 vs base 84.3) only recovers a pathological configuration to roughly the 8-slot level (base 8 slots 232.2); batch-mtp is still worse than base at 4 and 8 slots.
- `[VALIDATED]` **Warm 8-agent × 4-turn fleet:** **173.2 aggregate tok/s (worst 167.7), 295.7 decode-only, 28.95 ms/batch**, 8/8 lanes every turn, 699 MiB free. Turn 2 is the expensive one (125.5 tok/s).
- `[FALSIFIED/REJECTED]` **`STRATA_HC_Q6=1` rejected on two independent counts.** +288 MiB / +300 slots, `delta/quality.py` n=5 **115/120 vs 105/120** — but `--deterministic` parity **FAIL**, MTP acceptance degrades (0.943→0.865; 0.971→0.846), and a replicated per-task collapse: `long_edit_debug 3/3 → 0/3`, `json_strict_build 3/3 → 0/3`, `long_edit 3/6 → 0/6`. The patch also had a compile-blocking hunk-anchor defect (orphaned `gr_mid_q8_kernel` header/parameters) that was repaired before measurement. Reverted cleanly; `q4-ada-opt` has no Q6 commit.
- `[VALIDATED]` **Packaging and integrity.** Both binaries rebuilt from clean `aed0711`: `q4_campaign/strata.exe` **62,262,784 B** (byte-size identical to the pre-patch build, so the revert is genuinely clean) and `q4_wide16/strata.exe` **64,559,104 B**, both `BUILD OK`. Three launch profiles live-tested (server answers `/v1/models`, a real completion returns, engine and server swept on exit; every flag appears exactly once). SHA-256 audit **PASS**: `SHA256SUMS.txt` (33 entries) matches every release artifact on disk; `engine/strata.exe` is byte-identical to the verified 0.1.74 archive binary (`87f86389…eefe7`, **236,190,208 B**); production `Documents/Strata` (33,088 files) and `C:\NInfer` (4,754 files) had **0 files modified**. `install.ps1` was the one entry not verifiable offline (the release asset was not downloaded) — reported as *not verifiable*, not corrupt.

---

## E9 — 2026-12-05, 06:22 onward — Final state, ship list, and the publication record

**Primary evidence:** `NEON-LEAD-STATE.md` (06:22); `ESC-004` (06:20); this publication tree (assembled 09:29+).

- `[CORRECTED]` **Review-artifact accounting, stated precisely.** The archived `results/reviews/` set is **10 files, `r-001`…`r-009`** (two `r-003` variants: patches and phase1). `r-008-hc-q4-review.md` is a complete **3,789-byte, 20-line (19 newlines)** static audit — not a stub; the earlier "44-byte stub" wording was a stale note, now corrected. `r-010-hc-q6-review.md` never landed, so the Q6 patch was self-audited. **`r-011-phase3`** exists as a **review request only**, in `<BENCH_ROOT>/swarm/reviews/queue/r-011-phase3.md` (10,202 B, written 06:20); Glyph Cluster delivered its read-only Phase 3 verdict **inline** and did not write to `swarm/reviews/done/`. This record cites only reviews that exist as artifacts; no claim depends on `r-010`, and the `r-011` request is cited as a queue artifact, not an archived verdict.
- `[VALIDATED]` **Final campaign state:** `q4-ada-opt` @ `aed0711` (base `119f81f`), clean tree; production installs untouched; GPU released; one experimental source commit preserved (`aed0711`).
- `[CORRECTED]` **Publication-record remediation, Stage 2C closed.** The independent Glyph Cluster Stage 2C verification of the staged record completed: `glyph-r1-claims-evidence.md`, `glyph-r2-chronology-repro.md` and `glyph-r3-licensing-privacy-release.md` each returned **PASS WITH FIXES REQUIRED**, with **0 blocking content/PII/hash defects**. All actionable fixes were applied in final remediation: the Phase 2A-vs-Phase 3 `n`/rep-0 convention is now stated explicitly; the intelligence-suite discordance is reported from the raw rows on four well-defined pairings (primary `task × rep` `n=48`: `A=8, B=3, both pass=27, both fail=10`, exact `p=0.2266`; per-task `p=0.625 / 0.25 / 1.0000`), superseding the pairing-unspecified `ESC-002` figure; the `suite_interactive` summary `*_worst` understatement is documented and all interactive worst-cases recomputed from turn rows; the `phase3/parity-*.json` HTTP snapshots are labelled as cross-config (not determinism) tests; `k4_ch` per-prompt acceptance is stated; `r-008` is restated as 20-line (19 newlines, 3,789-byte); the campaign-notes path is templated to `<CAMPAIGN_NOTES_ROOT>`; `CITATION.cff`/`.zenodo.json` express the dual licence within their respective schema constraints. The remaining open gates are maintainer/release-engineering only: **R-1** (identity/ORCID/repo URL), **R-4 S-1** (pushed-clone scan), **R-7** (explicit maintainer approval before external push or DOI mint).
- `[VALIDATED]` **Ship list:** Hybrid + patched MTP as the default interactive profile; Hybrid + MTP + INT8 KV for 128K (accepting 85.5 % residency for −36.9 % ms/round); 8 slots as the fleet default; `q4_wide16` at 4K.
- `[FALSIFIED/REJECTED]` **Do not ship:** `--batch-mtp` anywhere (measured regression + slot cost); `STRATA_HC_Q6` (parity fail + reproducible `long_edit` collapse); 12 slots above 4K (12-lane prefills do not fit).
- `[PRELIMINARY]` **Open questions carried forward:** `--batch-mtp` on a multi-round-per-slot workload (≥4 turns/lane) before calling it dead; 128K full residency via KV (not the drafter); GPU/CPU expert overlap on a non-resident operating point; headless 40K PPL on any further quant; thermal/clock telemetry.

---

## Cross-cutting correction register

Every self-correction and methodological failure, in the order the campaign hit it. This table is the index into the narrative above; the detailed entries are [NEGATIVE_RESULTS.md](./NEGATIVE_RESULTS.md) N-01…N-22.

| # | What was believed | What was true | Tag | Where recorded |
|---|---|---|---|---|
| 1 | "9,900 and 10,240 expert-cache requests are different configurations" | The sizer buys the whole 10,240 cache at any N ≥ ~9,280; the 0.7 % was noise | `[CORRECTED]` | `swarm/beta/REPORT.md` §5.3; E1 |
| 2 | "0 MiB free VRAM causes the 16K collapse" | 0 MiB correlates with collapse; the explicit-`0` reserve *permits* it by bypassing the 1280 MiB floor; causality unproven and bimodal | `[CORRECTED]` | `CORRECTION-WDDM.md`; `reviews/done/r-002-verdict.md`; E2 |
| 3 | "Decode collapses with context (60.6 tok/s at 16K)" | The 16K row was a 0-MiB paging artifact; with headroom, cost is flat 2K–32K | `[CORRECTED]` | `REBASELINE.md`; E2 |
| 4 | "1.2–1.5 GiB headroom gives 254 tok/s" | Headroom is a **floor** effect (400 ≈ 1,400 MiB); the 254 figure was draftability, not headroom | `[CORRECTED]` | `RESERVE-SWEEP.md`; E3 |
| 5 | "The HTTP serving path costs 4× on prefill" | Pure contention from seven agents + six queued experiments; clean re-test shows no penalty | `[CORRECTED]` | `CONTENTION-FAILURE.md`; E3 |
| 6 | "`prompt_n`/`cache_n` are total/reused" | They are **fresh/reused**; the misread produced `reuse_pct` > 10,000 % | `[CORRECTED]` | `AGENTIC-CACHE.md`; E3 |
| 7 | "152 vs 327 is entirely explained by acceptance" | Largely, not entirely: the runs also differed in slots, headroom, prompt and generated length; round cost moved the opposite way | `[CORRECTED]` | `reviews/done/r-001-verdict.md` r-001c; E3 |
| 8 | "MTP loses to lookup by ~2×; keep it off the shipping path" | Eviction artifact + duplicate `--spec`; at 100 % residency MTP is −18.7…−46.2 % per token | `[CORRECTED]` | `reviews/done/r-003-phase1-review.md` C4; `ARM-B-RESULT.md`; E7 |
| 9 | "The PPL gate is under-powered at 15,944 tokens" (and `-c ≥1024` is usable) | True that it is under-powered; the window also **wraps** at `-c ≥ 1024` (PPL ~1.012), and `--chunks 32` silently scores less than requested | `[CORRECTED]` | `ESC-001` §0.4; `reviews/done/r-003-phase1-review.md` C7; E4 |
| 10 | "HC matrices are heavy-tailed; kurtosis 9–177" | That is the uncorrected `Σz⁴`; unbiased kurtosis is **3.69**, i.e. Gaussian | `[CORRECTED]` | `HC-PRECISION-BLUEPRINT.md` §2; E5 |
| 11 | "`STRATA_HC_Q4=1` was checked bit-for-bit" | The shipped kernel had divergent-shuffle UB; pre-fix quality 0/72; post-fix `agentic_stock_value` 3/3→0/3 | `[CORRECTED]` | `ARM-C-RESULT.md`; `reviews/done/r-009-phase2b-review.md` C4; E7 |
| 12 | "Intelligence suite: A 3, B 2, both fail 3 → p=1.0" | Raw rows give A 3, B 0, both fail 3 → **p = 0.25** (still non-significant) | `[CORRECTED]` | `reviews/done/r-005-phase2a-review.md` P1; E6 |
| 13 | "`suite_longctx` 128K is unmeasured / a model limit" | A char/token guess overshot the window (134,292 > 131,072); with token-measured sizing, 128K is 5/5 needles | `[CORRECTED]` | `ESC-002` §3.1; `ARM-E-RESULT.md`; E6–E7 |
| 14 | "`summarise` reports worst-case ms/round" | It reports the **minimum** as `ms_per_round_worst`; true worst 4.795 (128K), 4.871 (64K) | `[CORRECTED]` | `ESC-004` §5.3; E8 |
| 15 | "CICB removes the decode tax (blueprint estimate 0.62)" | The measured ratio is 0.157–0.171 and gets *worse* with windows (0.151/0.135); only the prefill −21 % is real | `[CORRECTED]` | `ARM-D-TAX-RESULT.md`; `reviews/done/r-009` C5; E7 |
| 16 | "`R4 overlap = 0 of 0` means overlap never engages" | A dead counter on a path a native pack never takes; ~84 % of the pool is already hidden and it is 0.000 ms/token at full residency | `[CORRECTED]` | `swarm/beta/REPORT.md` §2; `DECODE-ANATOMY.md`; E1/E3 |
| 17 | "CUDA graph capture is disabled on native packs" | The 40-layer window graph is captured unconditionally; only the second-level token graph is gated | `[CORRECTED]` | `DECODE-ANATOMY.md` §0.3; E1/E5 |
| 18 | "`--lookup-chain 2` is +58 % general throughput" | +58 % is lookup-only vs no-lookup on a **copy-heavy** rename; MTP+chain2 is 6.6 % slower than lookup-only at lower residency | `[CORRECTED]` | `reviews/done/r-002-verdict.md` r-002d; E3 |
| 19 | "Review coverage is complete" / "`r-008` was a 44-byte stub" | `r-008` is a complete 3,789-byte static audit that missed the warp-shuffle UB; `r-010` never landed, so the Q6 patch was self-audited | `[CORRECTED]` | `results/reviews/r-008-hc-q4-review.md`; `ESC-004` §3; E5/E7 |
| 20 | "Phase 2B left no processes" | An orphaned `armD_fleet.py --slots 16 --ctx 16384` (14.9 GiB resident) held the GPU into Phase 3 | `[CORRECTED]` | `ESC-004` §5.5; E8 |

---

## Final epistemic summary

- **Durable, independently verified wins:** `aed0711` MTP sidecar cut; Hybrid + patched MTP at 100 % residency; 40K zero-duplicate PPL separation; 34-stage decode anatomy; the WDDM headroom-floor characterization; prefix-cache 15–23× TTFT; 64K/128K INT8+MTP with 5/5 needles; wide-window 4K fleet scaling; the Measurement Law and the two-stage review protocol.
- **Durable negatives:** full IQ1_M (+4.00 % PPL), HC_Q4 (UB + task collapse), HC_Q6 (parity + task collapse), `--batch-mtp` on bursts, CICB decode-tax, 16-slot at 16K, FNT4, `--spec 1`, Bonsai long context, 4-bit expert re-encoding, `STRATA_SPEC_COST`, the Windows-gated flag stack, the bitwise micro-kernel stack, and forced 100 % residency at 8 slots.
- **What this log is for:** the corrections, not the wins, are the transferable record. Every wrong turn here produced a plausible number; the method that caught them is in [METHODOLOGY.md](./METHODOLOGY.md).

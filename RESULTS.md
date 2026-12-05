# Validated Results — Qwen4-35B-A3B UD-IQ2_S on Ada

**Campaign:** Qwen4-35B-A3B Ada optimization (RTX 4090 Laptop, 16 GiB, sm_89)
**Baseline commit:** Strata `v0.2.26` @ `119f81f` · **Campaign build:** `q4-ada-opt` @ `aed0711` (`v0.2.26-1-gaed0711`, clean tree)
**Record status:** `v1.0.0` — Published research & engineering artifact ([`SaltShakerer/strata-ada-opt-qwen4`](https://github.com/SaltShakerer/strata-ada-opt-qwen4), companion to [`SaltShakerer/strata-ada-opt`](https://github.com/SaltShakerer/strata-ada-opt)); Zenodo archival / DOI registration deferred.
**Data rule:** every number below is taken from a stored primary artifact under `raw/`, or from a signed escalation/review that cites one. Where a number could not be traced, it is marked **unverified** rather than repeated.

> **Path convention.** `<BENCH_ROOT>` = the local benchmark work root on the campaign machine; `<USER_HOME>` = the campaign user profile. All personal and machine-specific paths are sanitized.
>
> **Measurement law (binding on every table).** `decode_tok_s = tokens_per_round / (ms_per_round / 1000)`. `ms/round` is the engine quantity; tokens/round (`tpr`) is a property of the prompt. Any tok/s figure is reported beside `ms/round` and `tpr`; otherwise it measures prompt draftability, not the engine. See `METHODOLOGY.md`.

---

## 1. Epistemic Status Legend & Master Summary Matrix

### 1.1 Legend

| Status | Meaning |
|---|---|
| **Validated** | Direct primary artifact; reproducible; required parity/quality gate passed at the stated `n`. Independently re-derived where a review exists. |
| **Validated with Caveats** | Measured and reproducible, but a stated confound, small `n`, non-equivalent workload, or reviewer caveat applies. The caveat travels with the number. |
| **Preliminary** | `n=1`, single session, or instrumentation-limited. Directional only; not a release claim. |
| **Rejected / Falsified** | Measured and did not hold, or disproof is arithmetic/source-level. Preserved in `NEGATIVE_RESULTS.md`. |
| **Unverified** | Repeated in working notes but not traceable to a primary artifact. Not used as a claim. |

### 1.2 Master Summary Matrix

| # | Claim | Status | n | Headline evidence |
|---|---|---|---|---|
| M1 | Hybrid expert pack is quality-neutral at task accuracy | **Validated with Caveats** | `n=5`, 120 trials/side | 105/120 vs 105/120; McNemar `p=1.0000`; task accuracy only, no logit parity |
| M2 | Hybrid pack reaches 100% residency and cuts single-stream `ms/round` | **Validated with Caveats** | `n=3` | `−20.3%` prose, `−29.7%` agentic, `−19.6%` code; no range overlap; agentic tpr confound |
| M3 | Hybrid + patched MTP at 100% residency is the real breakthrough | **Validated** | `n=3`, `tpr`-controlled | `−18.7/−32.5/−19.0%` ms/token; 10,240/10,240 slots; parity 5 arms × 3 reps |
| M4 | Six-turn interactive: 4.679 ms/round, 213.7 tok/s | **Validated with Caveats** | `n=3` warm, 18 turns | acceptance 0.927; 9,731 slots; HTTP `rounds=null` caveat applies |
| M5 | 128K INT8 KV + MTP: 4.667 ms/round, 5/5 needles | **Validated with Caveats** | `n=3` warm | true worst 4.795; 8,755 slots (85.5%), **not** 10,240; control `n=1` |
| M6 | 8-slot 4K fleet: 312.8 agg / 379.4 decode-only tok/s | **Validated** | `n=3` warm | 21.31 ms/batch; 10,240 slots; 1,215 MiB free |
| M7 | 12-slot 4K decode-only peaks at 447.5 tok/s (`q4_campaign`) / 362.8 (`q4_wide16`) | **Validated with Caveats** | `n=3` (Phase 3) / `n=2` warm (16-row build) | aggregate collapses to 187.1 on `q4_campaign`; prefill serialization; 12/12 admitted |
| M8 | `UD-IQ1_M` costs +4.00% PPL | **Validated** | 64 chunks, 32,768 scored tokens | `z=+6.118`; decisive; gated **against** |
| M9 | “Decode collapses at 16K” | **Rejected / Falsified** | multiple | WDDM paging artifact of `--vram-reserve-mib 0` |
| M10 | Full residency + 8 slots is a good operating point | **Rejected** | 4 arms | bimodal 22–190 tok/s at 0 MiB free |
| M11 | `STRATA_HC_Q4=1` frees VRAM and is shippable | **Rejected** | `n=3`/`n=5` | `agentic_stock_value` 3/3→0/3; UB defect in shipped kernel |
| M12 | `STRATA_HC_Q6=1` is shippable | **Rejected** | `n=5`, `n=3` | parity FAIL; `long_edit` 3/6→0/6; acceptance 0.943→0.865 |
| M13 | CICB removes the concurrent-decode tax | **Rejected / Falsified** | `n=3` | ratio 0.171→0.151/0.135 (worse); prefill `−21%` is real |
| M14 | `--batch-mtp` helps a 256-token burst fleet | **Rejected** | `n=3` | 0/0 drafts accepted; `−10.9/−20.3/−31.8%`; costs 299–1,448 slots |
| M15 | `R1`/`STRATA_L2_PF` prefetch helps | **Rejected** | `n=3` | `+2.0/+4.6/+1.0%` regression, non-overlapping |
| M16 | MTP always loses to lookup-only | **Superseded** | `n=2` then `n=3` | Phase 1 measured MTP only *with eviction*; patched MTP at 100% residency wins |
| M17 | `STRATA_HC_Q8=1` HC read achieves 435 GB/s | **Validated with Caveats (derived)** | `n=2` profile + byte audit | 356,515,840 B / 0.819 ms = **435.3 GB/s = 94.6% of 460** (`r-007`); bytes verified, timing reported |
| M18 | The profile is a “34-stage” breakdown | **Validated with Caveats (label)** | `n=2` T=1 | campaign label; stored artifact exposes 44 named counters; category totals recomputed from it |

---

## 2. Stock Baseline (`UD-IQ2_S`, Strata `v0.2.26` / `119f81f`)

### 2.1 Footprint (filesystem, read-only)

| Component | Bytes | Binary units |
|---|---:|---:|
| `UD-IQ2_S` GGUF shard 1 | 14,020,075,616 | 13.057 GiB |
| `UD-IQ2_S` GGUF shard 2 | 11,520,258,240 | 10.729 GiB |
| `UD-IQ2_S` GGUF total | 25,540,333,856 | **23.786 GiB** |
| Stock native pack `dense.bin` | 809,652,736 | 772.1 MiB |
| MTP drafter GGUF (`Q8_0`) | 2,006,805,984 | 1,913.8 MiB |
| MTP runtime `dense.bin` + `experts.bin` | 1,148,401,664 + 855,638,016 | 1,911.2 MiB total |
| **True expert set** (40×256, avg blob 1,119,027 B) | — | **10.672 GiB** |
| Hybrid expert set | — | **9.016 GiB** (`−15.5%`) |
| Full `UD-IQ1_M` (needs down types 16/17/22) | — | **7.891 GiB** (`−26.1%`) |

The engine's own “10.67 GiB” cache line is the **allocated** slot capacity; 10.23 GiB is `10,240 × 1,073,152 B` and is only the uniform L0–L23 blob. Every memory budget must use **10.672 GiB** (zeta, recomputed line-by-line and agreed by the independent reviewer).

Active weight traffic at T=1 is **1,517,376,000 B = 1.517 decimal GB/token**: dense 809,652,736 + head 349,634,560 + active experts 358,088,704 B (`r-004`, byte-exact recomputation). This excludes KV/state and activation scratch.

### 2.2 WDDM VRAM reserve sweep

16K occupied context, fp16 KV, `--spec 2`, 2 reps, novel prompt, `--expert-cache auto`. Values are medians of 2 reps; `tpr` is shown because it drives the tok/s column.

| Reserve (MiB) | Slots | Cache GiB | VRAM free (MiB) | ms/token | decode tok/s | tpr |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 10,240 | 10.67 | 66–282 | 5.728 | 174.6 | 1.13 |
| 128 | 10,240 | 10.67 | 0–261 | 6.920 | 148.6 | 1.13 |
| 256 | 9,892 | 10.31 | 474–721 | 6.803 | 147.0 | 1.18 |
| 384 | 9,882 | 10.30 | 389–691 | 6.681 | 149.7 | 1.24 |
| 512 | 9,546 | 9.95 | 680–765 | 7.212 | 138.7 | 1.16 |
| 768 | 9,356 | 9.75 | 734–1,124 | 5.419 | **213.3** | **2.02** |
| 1280 | 8,722 | 9.09 | 1,272–1,400 | 7.067 | 141.5 | 1.15 |

**What this actually says.** Decode tracks `tpr` almost entirely. The one fast arm (reserve 768) is the arm whose lookup drafter happened to catch the continuation (`tpr=2.02`); its two reps were **135.0** and **291.6 tok/s on identical settings**. Headroom is a **floor effect, not a slope**: 0 MiB permits catastrophe; 400→1,400 MiB buys nothing measurable. The safe operating point is `--vram-reserve-mib 768` (9,356 slots, ≥734 MiB free). Reserve 1280 costs ~1,500 slots for no gain.

**WDDM mechanism (confirmed).** `generate.cpp:4167` treats an explicit `0` as `reserve_given=true`; `low_vram_rules.hpp:71–80` then returns `0` instead of `kWddmFloor16GPlusMib=1280`. Load ends at 0 MiB free and the driver pages over PCIe. The alpha arms under this flag ran at **15.19** (`S1`, 977 occupied) and **20.45 tok/s** (`S2`, 3,953 occupied); the corrected floor arms run **214.2** (2K) to **273.8** (32K). The “16K decode collapse” was this artifact, not a context effect. **Never pass `--vram-reserve-mib 0` on Windows WDDM.**

**Full residency does not compose with 8 slots.** 8 slots, 4K, agentic, 3–4 reps:

| Arm | Median agg | Worst | Per-slot | TTFT | Quality |
|---|---:|---:|---:|---:|---:|
| auto fp16 | 192.3 | 150.2 | 36.0 | 841 ms | 3/3 |
| auto int8 | **215.7** | **211.8** | 37.4 | 851 ms | 3/3 |
| filled fp16 | 36.3 | 22.4 | 3.3–6.5 | 4,109 ms | 3/3 |
| filled int8 | 68.8 | 36.3 | 5.9–34.9 | 1,066–3,702 ms | 3/3 |

Filled int8 is **bimodal**, not uniformly slow: one `exp-e7` arm at 0 MiB free ran **252.7 tok/s**, while `exp-e13` reps gave 36.3–190.3. This is the 0-MiB cliff, so the filled arms are not a shippable operating point. The stable combination is **auto residency + INT8 KV**.

### 2.3 Prefix-cache reuse (`prompt_n` vs `cache_n`)

8-turn agent conversation, one run, idle machine (`raw/pi-cacheagent.json`):

| Turn | `prompt_n` (fresh) | `cache_n` (reused) | prompt ms | TTFT ms | decode tok/s |
|---:|---:|---:|---:|---:|---:|
| 1 (cold) | 2,603 | 0 | 1,208.2 | 1,228 | 127.5 |
| 2 | 25 | 2,689 | 60.1 | 65 | 123.3 |
| 3 | 20 | 2,804 | 49.5 | 54 | 133.0 |
| 4 | 18 | 2,907 | 52.3 | 59 | 153.9 |
| 5 | 21 | 3,006 | 48.6 | 78 | 149.3 |
| 6 | 19 | 3,120 | 48.9 | 55 | 141.7 |
| 7 | 24 | 3,234 | 60.4 | 81 | 136.0 |
| 8 | 21 | 3,353 | 62.0 | 66 | 140.9 |

**Read the fields correctly:** `prompt_n` is what was read *this turn*; `cache_n` is what was reused. A 3,374-token conversation at turn 8 read **21** tokens. Warm TTFT is **54–81 ms**, a 15–23× reduction. This is why “prefill is 93% of wall time” is true only for a *cold* request.

Corroboration in the dedicated 6-turn comparison (`raw/pi-cmp3.json`, one session per engine): Qwen4 turn 6 read `prompt_n=21` against `cache_n=3,743`, final conversation 3,831 tokens, warm TTFT **61 ms** (median), decode **133.7 tok/s**, session **5.62 s**. Inkling SQ-10: `n=1`, warm TTFT 76 ms, decode 75.5 tok/s, session 7.64 s. **Both cache; the difference is decode.** This is `n=1` per engine — preliminary.

### 2.4 Occupied-context scaling (4K–128K)

Same harness, novel haystack, 5 needles, `tpr=1.0` on every row. `ms/round` is the median; “true max” is recomputed from reps because the suite's `ms_per_round_worst` is the **minimum** (see §6.5).

**Rep-count convention (material).** This artifact (`results/phase2a/longctx-qwen4-4k-128k.json`) records **`n=3` reps total, including rep 0**. The medians and “true max” values below are computed over **all three reps**. Rep 0 is a cold-cache warmup; a warm-only view discards it, leaving `n=2`. Worked example, Hybrid 64K: rep0 `5.383`, rep1 `4.897`, rep2 `4.766` → **all-3-rep median `4.897` / max `5.383`**; **warm-only (`n=2`, reps 1–2) median `4.832` / max `4.897`**. This is explicitly **not** the Phase 3 convention: the Phase 3 interactive/long-context artifacts used **`--warmup 1`**, which discards rep 0 outright, so their `n=3` counts only the warm reps. Do not compare a Phase 2A all-reps `n=3` figure with a Phase 3 warm `n=3` figure as if the rep handling matched.

| Occupied | Pack | ms/round med | true max | tok/s med (worst) | Needles | VRAM free |
|---|---:|---:|---:|---:|---:|---:|
| 4,302 | IQ2_S | 4.875 | 5.141 | 205.1 (194.5) | 5/5 | 1,857 MiB |
| 16,864 | IQ2_S | 4.970 | 5.160 | 201.2 (193.8) | 5/5 | 1,857 MiB |
| 33,698 | IQ2_S | 5.086 | 5.137 | 196.6 (194.7) | 5/5 | 1,857 MiB |
| 67,045 | IQ2_S | 5.191 | 5.573 | 192.7 (179.4) | 5/5 | 1,857 MiB |
| 4,302 | Hybrid | **4.725** | 4.781 | 211.6 (209.1) | 5/5 | 1,861 MiB |
| 16,864 | Hybrid | **4.559** | 4.625 | 219.4 (216.2) | 5/5 | 1,861 MiB |
| 33,698 | Hybrid | **4.829** | 4.856 | 207.1 (205.9) | 5/5 | 1,861 MiB |
| 67,045 | Hybrid | **4.897** | **5.383** | 204.2 (185.8) | 5/5 | 1,861 MiB |
| 122,748 (93.6%) | Hybrid + INT8 KV + MTP | **4.667** | **4.795** | 214.3 (208.5) | 5/5 | 1,733 MiB |

The clean shape is **flat**: 4K→64K costs about **+3.5%** `ms/round` for 16× context, and 128K with INT8+MTP is no worse than 4K. The 1K point exists only under the withdrawn reserve-0 arm (15.19 tok/s at 65.83 ms/token) and is **not** a valid scaling point. The earlier “60.6 tok/s at 16K” figure was also reserve-0 paging; it is withdrawn.

### 2.5 Prefill residency trade-off

8K prompt, idle machine, 2 reps, 8 arms (`raw/pi-pflim.json`):

| Arm | Prefill tok/s (rep0 / rep1) | Median | Slots | `on_cpu` |
|---|---:|---:|---:|---:|
| base | 3,298.5 / 3,052.1 | **3,175.3** | 9,090 / 8,983 | 1,244 / 1,308 |
| `chunk8192` | 3,612.4 / 2,044.5 | 2,828.4 | 9,122 / 8,808 | 0 / 0 |
| `cpu_share` | 3,082.0 / 3,082.5 | 3,082.2 | 8,677 / 9,280 | 71 / 46 |
| `ple_ram` | 2,214.2 / 3,056.0 | 2,635.1 | 8,353 / 9,332 | 0 / 0 |
| `ple_mmap` | 2,568.5 / 2,224.2 | 2,396.4 | 8,781 / 8,897 | 1,430 / 79 |
| `ple_bigcache` | 2,422.0 / 2,372.7 | 2,397.3 | 8,629 / 9,113 | 72 / 52 |
| `chunk2048` | 2,632.0 / 1,942.0 | 2,287.0 | 8,878 / 8,548 | 1,902 / 1,704 |
| `fullcache` (10,240) | 2,576.4 / 2,456.9 | **2,516.7** | 10,240 / 10,240 | 0 / 0 |

**More residency is not better for prefill.** Full cache was **slower** than base (2,517 vs 3,175 tok/s): with more headroom the prompt path borrows 1,591 slots and never uses the CPU share that helps at base (`on_cpu 1,244` vs `0`). No knob separated from noise; every arm's per-rep spread is ≥1.4×. Prefill is **serialised at 2.9–3.3K tok/s, flat in slot count**; a decode window interleaved between prompt chunks remains the largest untouched win.

---

## 3. T=1 Decode Anatomy & Bandwidth Roofline

Source: `STRATA_VERIFY_PROFILE=1` + `STRATA_SPEC_T_CYCLE=1,2,3,4`, 100% residency, `n=2` (`raw/phase1/p1-profile.json`), independently recomputed in `r-003`.

### 3.1 Stage breakdown (T=1, medians)

The campaign's contribution record (`C-04`) labels this a **34-stage** per-layer profile. The stored T=1 artifact exposes **44 named CUDA-event counters per token** (21 GDN + 23 QSA). The category totals below are recomputed directly from the artifact; the “34-stage” name is retained as the campaign's label, not as an independently verified counter count. Total GPU stage time is **6.635 ms/round**.

| Phase | ms | % of round |
|---|---:|---:|
| Dense projections (`qkv gemv`, `out-proj`, `q8 gemv/kv-idx`) | 1.712 | 25.8% |
| MoE + expert traffic (`VRAM hits`, `shared+quant`, `router+plan`, `copy+combine`) | 1.804 | 27.2% |
| Hyper-connection (`hc0/hc1 norm/up/down`, `hc-read0`) | **1.307** | **19.7%** |
| LM head | 0.639 | 9.6% |
| QSA attention + indexer | 0.482 | 7.3% |
| GDN recurrence + conv | 0.335 | 5.0% |
| Other / unattributed | 0.357 | 5.4% |

Largest single stages: `GDN.qkv gemv` 0.846 · `GDN.VRAM hits` 0.730 · `GDN.head` 0.640 · `GDN.out-proj` 0.456 · `GDN.shared+quant` 0.361 ms.

**The 1.307 ms of HC traffic (19.7%) is not weight streaming** — it is norm/up/down epilogues on both halves of every layer. That is the largest non-bandwidth term and was the Phase-2 target.

### 3.2 Bytes and the roofline

Active weight bytes are **1.517 GB/token** (byte-exact: dense 809,652,736 + head 349,634,560 + active experts 358,088,704). At the card's **460 GB/s measured sequential read** the floor is **3.299 ms**.

Two measured round costs must not be conflated:

- beta's 10,240-slot run: 5.883 ms/round → **257.9 GB/s = 56.1% of measured read** (1.78× floor).
- the profiled T=1 GPU-stage total: 6.635 ms → 228.7 GB/s (2.01× the same floor).

The campaign's earlier “1.43×” used a **1.99 GiB active-set model** (1.33 dense + 0.33 head + 0.33 experts). `r-003` flagged that denominator as an unverified assumption; with the byte-exact 1.517 GB figure the ratio is **1.78–2.01×**, not 1.43×. The stage *times* are solid; the ratio depends on the byte model.

**What the gap is.** Not launch bubbles (graphs are captured) and not I/O (PLE is overlapped). It is (a) small, latency-bound per-GEMV reads landing at roughly half of peak and (b) 1.3 ms/round of HC epilogue traffic.

### 3.3 PLE I/O is fully hidden

`raw/phase1/ple.json`, `n=2`:

| Arm | ms/round (rep0 / rep1) | reported PLE blocked |
|---|---:|---:|
| direct | 5.764 / 5.859 | 122.5 / 135.0 ms |
| mmap | 5.864 / 5.822 | none |
| ram | 5.989 / 5.823 | none |
| rowcache off | 6.421 / 5.900 | 135.5 / 129.8 ms |

Removing **100%** of the reported “blocked” time changes `ms/round` by **≈0.03–0.04 ms**. PLE is fully hidden behind compute; it is not a decode lever.

### 3.4 CUDA window graphs are already active

`verify.cpp:3813` captures the whole 40-layer `record_window(T)` per verify width; boots log `captured the 1/2/3/4-token window in 6.7–7.8 ms` (one capture at 24.7 ms on a cold page). `refresh_ar()` toggles a **zero-doorbell graph** when all experts are resident and a doorbell graph otherwise. One launch + one sync per round. There is no uncaptured launch-bubble win left.

**`R4 overlap = 0 of 0` is a dead counter**, not a missing overlap: `session_loop` is unused on native packs, and `verify.cpp` already overlaps ~84% of the CPU pool. Treat “add GPU/CPU overlap” as a source-audit task, not a measured gap.

### 3.5 `STRATA_HC_Q8=1` and the 435 GB/s HC read

The live HC path streams **Q8_0 by default** on this pack: `apply_hc_q8_default` sets `STRATA_HC_Q8=1` when the pack carries Q8 HC tensors (`native_dense.cpp:681–700`), yielding **0.34 GiB / 160 matrices**. The fused down/up read moves **356,515,840 B (340.0 MiB)**; at the reported **0.819 ms** that is **435.3 GB/s = 94.6% of the 460 GB/s measured read** (`r-007`). The byte arithmetic is verified; the 0.819 ms timing is a reported measurement, not re-runnable in a read-only audit.

This is the one place the decode path is demonstrably at the card's streaming limit. The remaining 1.78–2.01× gap is **not** the HC weight read: it is dense/MoE small-GEMV latency plus the **1.3 ms/round of HC norm/up/down epilogue work** (§3.1). RMSNorm is already fused into `gr_down_q8_fast_kernel`; there is no separate norm kernel to remove.

### 3.6 Width scaling

Oracle-drafted so `tpr == T` by construction, `n=3`: T1 **6.05–6.33**, T2 **6.77–7.40**, T3 **7.58–8.37**, T4 **8.41–8.99 ms/round** → **≈0.75 ms per extra row**, T4 = **1.44× T1**. Drafted rows are not cheap; this is why MTP's ~2× round cost cannot be repaid unless residency is already 100%.

---

## 4. Quality & Perplexity Gates

### 4.1 `delta/quality.py` — Hybrid pack is task-accuracy neutral

24 executed tasks × 5 reps = **120 trials per pack** (`raw/phase2a/quality-{iq2s,hybrid}-n5.json`):

| Pack | Total | code_py | code_js | json | arith | reason | agentic |
|---|---:|---:|---:|---:|---:|---:|---:|
| UD-IQ2_S | 105/120 | 30/30 | 15/15 | 20/20 | 21/25 | 10/20 | 9/10 |
| Hybrid | **105/120** | 30/30 | 15/15 | 20/20 | 20/25 | 10/20 | 10/10 |

Paired by task: A better **1** (`arith_expr`), B better **1** (`agentic_stock_value`), both solid **20**, both fail **2** → **McNemar p = 1.0000**. Only 2/24 tasks discriminate.

**Limit:** this is task accuracy, not logit parity. The hybrid pack has no llama.cpp GGUF counterpart, so differential logit parity cannot be computed for it.

### 4.2 `suite_intelligence` — 35/48 vs 30/48, not significant

16 executed tasks × 3 reps = **48 trials per pack**:

| Pack | Total | code_py | code_cpp | json | math | long_edit | Flaky |
|---|---:|---:|---:|---:|---:|---:|---:|
| UD-IQ2_S | **35/48** | 13/15 | 7/9 | 9/9 | 6/9 | 0/6 | 3 tasks |
| Hybrid | **30/48** | 9/15 | 6/9 | 9/9 | 6/9 | 0/6 | none |

**Paired statistics, recomputed from the raw rows.** `results/phase2a/intelligence-qwen4-iq2s-hybrid-n3.json` is 16 tasks × 3 reps = **48 trials per pack**; UD-IQ2_S passes 35/48 and Hybrid 30/48. The primary paired unit is `task × rep` (`n=48`); the exact 2×2 table is:

| Cell | Count |
|---|---:|
| A (IQ2_S) pass, B (Hybrid) fail | **8** |
| B pass, A fail | **3** |
| both pass | **27** |
| both fail | **10** |
| *total* | *48* |

Exact two-sided McNemar/binomial on the 11 discordant pairs (`8` vs `3`) gives **`p = 0.2266`** — **non-significant**. Per-task sensitivity checks over the 16 tasks confirm the direction and the null:

| Per-task rule (`n=16` tasks) | A better | B better | exact `p` |
|---|---:|---:|---:|
| task majority (`≥2/3` reps pass) | 3 | 1 | `0.625` |
| task any-pass | 3 | 0 | `0.25` |
| task all-pass (`3/3`) | 2 | 2 | `1.0000` |

**Earlier `ESC-002` narrative, corrected transparently.** `ESC-002` cited “A 3 / B 2 / both fail 3 → `p=1.0000`” **without specifying the pairing rule**, so that count cannot be reproduced from the raw rows under any of the four well-defined pairings above. Under the primary `task × rep` unit the discordants are `A=8, B=3` (`p=0.2266`); under every per-task rule they are as tabulated (`p = 0.625 / 0.25 / 1.0000`). **All four well-defined pairings agree the difference is non-significant**, and the 5-trial (35 vs 30) gap is task-sampling noise. Do not quote `p=1.0000` as if it were the verified discordant count; cite the pairing rule alongside any `p`.

The 16-task, `n=1` cross-engine run (`raw/phase2a/intelligence-inkling-bonsai.json`) gave Qwen4 IQ2_S **12/16**, Inkling **11/16**, Hybrid **10/16**. Bonsai's **3/16** is **not a capability score**: 9 replies were truncated/too long to regrade, and the engine crashes on longer prompts (§8).

### 4.3 Large-corpus perplexity — `UD-IQ1_M` is worse

Corpus `ppl-corpus-40k.txt`: **46,620 tokens**, 0 duplicate paragraphs, **0 duplicated 13-token windows** (and 0 at 64), margin over scored tokens 13,852. Evaluation: 512 ctx, 64 chunks, **32,768 scored tokens**, 3 reps.

| Arm | PPL | tool stderr | scored tokens |
|---|---:|---:|---:|
| UD-IQ2_S | 10.7061 | 0.22405 | 32,768 |
| UD-IQ1_M | 11.1342 | 0.23203 | 32,768 |

Paired per chunk (loss recovered exactly from the cumulative series):

| Statistic | Value |
|---|---|
| mean loss IQ2_S / IQ1_M | 2.370814 / 2.410021 |
| Δ | **+0.039208 nats = +3.999% PPL** |
| sd / se | 0.051268 / 0.006408 |
| **z (64 chunks)** | **+6.118** → decisive |

`UD-IQ1_M` is a measured **~4% PPL cost for ~26% fewer expert bytes** — a trade, not a free win. The Phase 1 `+4.25%` at 15,944 tokens was the same effect, underpowered. The independent `r-005` recomputation matches to 4 dp.

### 4.4 `--deterministic` bitwise parity

| Gate | Result | Artifact |
|---|---|---|
| Phase 1, MTP arm, 96 tokens | **3/3 bit-identical** | `raw/phase1/ws2d-det.json`, `ws2e-parity.json` |
| Phase 1, lookup arms | **NOT stable** — pinned diverged at token 15; auto at 15 and 6 | `raw/phase1/ws2d-det.json` |
| Phase 2B Arm B, 5 arms × 3 reps | **15/15 identical** (`first_divergence=null`); drafts landed (k2 24/29; k4_ch 28/39) | `raw/phase2b/armB-parity.json` |
| Phase 3 rebuild, engine-level re-run | **5 arms × 3 reps PASS** | re-run of `armB_parity.py` per `ESC-004` |

**Two parity caveats that must travel with the claim:**
1. `--deterministic` is not “scheduling only”: it also forces `STRATA_PREFILL_CPU_SHARE=0` (if unset), `STRATA_SPEC_FIXED=1`, and `pcie_frac=1.0`. It changes the execution/arithmetic-path policy, so it is a strong gate, not a neutral one.
2. The Phase 3 HTTP-text snapshots (`raw/phase3/parity-*.json`) **did diverge**. They are **not** parity evidence: the control server does not expose `--deterministic`, so those runs are sampling/order-dependent. The authoritative gate is the engine-level one above. Concretely, the archived `results/phase3/parity-20261205-050705.json` and `...-050756.json` (`mtp_vs_base`, i.e. `hyb_lkoff` vs `hyb_mtp2_off`) and `...-054055.json` (`hyb_q6_0` vs `hyb_q6_1`) each compare **different configurations over HTTP without `--deterministic`** — so they are **not same-config determinism tests** and their divergence says nothing about determinism. Only the engine-level `--deterministic` 5 arms × 3 reps proof (`results/phase2b/armB-parity.json`) is a same-config determinism gate.

Differential parity against llama.cpp (`FINDINGS.md`, Delta): 5 prompts × 5 profiles, 64 tokens, ≥2.0-logit marginal threshold — all five profiles **PASS**, every divergence a near-tie at rank 2–3 with `≤1.4` logit margin. Independent PPL anchor: llama.cpp **4.4491 ± 0.342** on a fixed 10.5 KB prose corpus (not the 40K corpus).

---

## 5. Direct Single-Stream Breakthrough — Phase 2B Arm B

**Configuration:** Hybrid expert pack (`9.016 GiB`) + patched MTP drafter (`aed0711`, **1,933 → 902 MiB**, `−1,031 MiB`) + `--spec 2 --mtp work/mtp-rt --spec-min-p 0.5 --suffix-draft 0 --vram-reserve-mib 768`, baseline binary. `n=3`, novel prompts, `tpr`-controlled.

### 5.1 The capacity prerequisite

| Item | Stock | Patched / Hybrid | Effect |
|---|---:|---:|---|
| Expert set | 10.672 GiB | **9.016 GiB** | `−15.5%` |
| MTP runtime footprint | 1,933 MiB | **902 MiB** | `−1,031 MiB` |
| Expert slots at `auto` | 7,897 | **8,863** | `+966` |
| VRAM free at matched cache | 968 MiB | **1,998 MiB** | `+1,030 MiB` |
| Experts resident with MTP | evicts ~1,800 | **10,240/10,240** | zero eviction |

Phase 1 concluded “MTP loses to lookup” because it could only test MTP **with eviction**. At 100% residency that conclusion inverts.

### 5.2 Per-token results (ms/token = ms/round ÷ tpr)

| Prompt | Arm | tpr | ms/token median | min–max | Δ | tok/s median | acceptance | slots | VRAM free |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Prose | base | 1.00 | 5.710 | 5.694–5.802 | — | 175.6 | — | 10,240 | 2,006–2,009 |
| Prose | **mtp_k2** | 1.52 | **4.640** | 4.633–4.728 | **−18.7%** | **216.1** | 0.943 | 10,240 | 1,095 |
| Code | base | 1.00 | 5.676 | 5.610–5.745 | — | 176.2 | — | 10,240 | 2,006–2,009 |
| Code | **mtp_k2** | 1.92 | **3.829** | 3.807–3.831 | **−32.5%** | **261.0** | 1.000 | 10,240 | 1,095 |
| Agentic | base | 1.00 | 5.755 | 5.704–5.777 | — | 173.8 | — | 10,240 | 2,006–2,009 |
| Agentic | **mtp_k2** | 1.52 | **4.662** | 4.604–4.826 | **−19.0%** | **215.1** | 0.971 | 10,240 | 1,095 |

All three base and `mtp_k2` min/max ranges are **non-overlapping**. `--suffix-draft 0` is required for a stable measurement; the lookup drafter's `tpr` drifts 1.0↔3.73 on identical input.

### 5.3 k=2 vs k=4

| Prompt | `mtp_k2` ms/token | `mtp_k4` ms/token | `mtp_k4_ch` ms/token | Best |
|---|---:|---:|---:|---|
| Prose | **4.640** (tpr 1.52) | 5.124 (1.60) | 5.043 (1.60–1.64) | **k2** |
| Code | 3.829 (1.92) | 3.864 (2.45) | **3.055** (3.41–3.46, acc 0.972–0.986) | **k4_ch** |
| Agentic | **4.662** (1.52) | 4.825 (1.63) | 4.812 (1.63) | **k2** |

`mtp_k4_ch` is a **code specialist** (`−46.2%` on code vs base, `tpr=3.46`), not a general improvement. `k=2` is the general optimum. **`--spec 1` is unobtainable** on a native IQ pack (`generate.cpp:6029` requires `T ≥ 2`), so a true k=1 claim is impossible as specified.

**Per-prompt `mtp_k4_ch` acceptance** (median and range over `n=3` reps, from `results/phase2b/armB-summary.json`): **prose `0.644` (range `0.610–0.644`)**, **code `0.986` (range `0.972–0.986`)**, **agentic `0.861` (range `0.861–0.861`, flat)**. The code-specialist behaviour is acceptance-led on code and acceptance-poor on prose — which is exactly why it is scoped to code rather than adopted as a general widening.

### 5.4 `--suffix-draft 0` vs lookup

Phase 3 six-turn interactive, `n=3`:

| Arm | ms/round median (worst) | tok/s median (worst) | acceptance | VRAM free |
|---|---:|---:|---:|---:|
| Hybrid + MTP, **`--suffix-draft 0`** | **4.679 (4.856)** | 213.7 (205.9) | **0.927** | 1,757 |
| Hybrid + MTP, lookup on | 4.629 (5.087) | 216.0 (196.6) | 0.837 | 1,663 |

Same median, **worse tail and lower acceptance** with lookup. `--suffix-draft 0` is the correct default.

---

## 6. Interactive Multi-Turn & Long-Context Results

### 6.1 Six-turn interactive (3.2K → 8.1K novel transcript)

`n=3` warm (rep 0 discarded), 18 turns per arm, `suite_interactive`, 160 gen tokens/turn.

**The `suite_interactive` summary `*_worst` fields also understate the true turn-level worst case.** The summary is computed over per-rep aggregates, while the worst single *turn* can be more extreme. Two examples from the raw turn rows: `iq2s_lkoff` summary `7.074 ms/round / 141.4 tok/s` vs the true warm-turn max/min `7.278 ms/round / 137.4 tok/s`; `iq2s_mtp2_off` summary `4.991 / 200.4` vs true `5.036 / 198.6`. Every interactive worst-case reported in this document is therefore **recomputed from the turn rows**, not taken from the summary field. (The Hybrid+MTP and lookup arms happen to coincide here: `4.856 / 205.9` and `5.087 / 196.6`.)

| Arm | ms/round median (true worst) | tok/s median (worst) | tpr | acceptance | cold TTFT | warm TTFT | slots | VRAM free |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Hybrid + MTP, `--suffix-draft 0`** | **4.679 (4.856)** | **213.7 (205.9)** | 1.00 | **0.927** | 1,393 ms | 971 ms | 9,731 | 1,757 MiB |
| Hybrid + MTP, lookup on | 4.629 (5.087) | 216.0 (196.6) | 1.00 | 0.837 | 1,419 ms | 1,033 ms | 9,720 | 1,663 MiB |
| IQ2_S + MTP, `--suffix-draft 0` | 4.812 (5.036) | 207.8 (198.6) | 1.00 | 0.911 | 1,409 ms | 1,029 ms | 8,243 | 1,729 MiB |
| IQ2_S, no MTP | 6.960 (7.278) | 143.7 (137.4) | 1.00 | — | 1,368 ms | 1,045 ms | 9,149 | 1,729 MiB |
| *Phase 2A Hybrid, no MTP* | *5.205 (5.505)* | *192.1 (181.7)* | 1.00 | — | 1,423 ms | 1,075 ms | — | 1,879 MiB |
| *Phase 2A IQ2_S, no MTP* | *6.377 (6.687)* | *156.8 (149.5)* | 1.00 | — | 1,450 ms | 1,023 ms | — | 1,859 MiB |

Hybrid+MTP is **−10.2% ms/round / +11.2% tok/s** over Phase 2A's Hybrid on the same transcript. The optimized arm still runs at 9,731 of 10,240 experts (95.0%).

### 6.2 64K and 128K (Hybrid + INT8 KV + patched MTP)

`n=3` warm, novel haystack, 5 needles at depths 0.10/0.30/0.50/0.70/0.90.

| Depth | Occupied | ms/round med (true max) | tok/s med (worst) | tpr | acceptance | warm TTFT | prefill | Needles | Slots | VRAM free |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **128K** | 122,748 (93.6%) | **4.667 (4.795)** | **214.3 (208.5)** | 1.00 | **1.000** | 452 ms | 3,423 tok/s | **5/5** | 8,755 | 1,733 MiB |
| **64K** | 65,298 | **4.647 (4.871)** | **215.2 (205.3)** | 1.00 | 0.958 | 362 ms | 3,579 tok/s | **5/5** | 8,755 | 1,733 MiB |
| *128K control, INT8, no MTP* | 122,422 | *7.394 (7.394)* | *135.3* | 1.00 | — | 424 ms | 3,558 tok/s | *5/5* | *9,887* | *1,759 MiB* |
| *Phase 2B 128K, Hybrid fp16* | 122,563 (93.5%) | *5.523 (5.535)* | *181.1 (180.7)* | 1.00 | — | 383 ms | 2,928 tok/s | *5/5* | *10,240* | *2,085 MiB* |

**Residency answer: no.** At 64K/128K with INT8 KV, **10,240/10,240 does not hold**. INT8 K/V alone costs 353 slots (10,240 → 9,887); adding MTP costs a further 1,132 (→ 8,755). Attribution is measured, not inferred: both controls were run. MTP still wins decisively — **7.394 → 4.667 ms/round (−36.9%)** — so the drafter saves far more than the evicted experts cost. Do **not** describe this as full residency; it is **85.5%**.

**Control sample size:** the 128K INT8/no-MTP control is **one warm rep** (7.394 ms/round, 135.3 tok/s), not `n=3`. It is an attribution control, and the MTP effect is large enough to survive that, but the `n` must be stated.

### 6.3 Transparency footnote — HTTP `ms/round` equals `ms/token`

Every Phase 3 interactive and long-context row produced through the HTTP `server.py` harness has:

- `rounds = null`
- `rounds_source = "single-stream (1 token/round by construction)"`
- `tpr` printed as `1.0`
- harness `ms_per_round = decode_ms / gen_n`

Therefore **`ms/round` is exactly `ms/token`** on these rows. They are valid single-stream token costs, but they are **not** multi-token verify-round costs and must never be compared to a `tpr > 1` row (e.g. Arm B `mtp_k2` at `tpr=1.52`) as if the units matched. The Phase 2B Arm B rows, by contrast, carry a real `rounds` count and real `tpr`.

### 6.4 Needle retrieval

5/5 at every depth on every 64K/128K MTP row and every 4K–64K Phase 2A long-context row. This is synthetic single-needle retrieval, not a general long-context reasoning benchmark.

### 6.5 `suite_longctx.summarise` mislabels the minimum as “worst” — and the interactive summary understates turn-level tails

`ms_per_round_worst` in the suite output is the **minimum**, not the maximum. Examples: Phase 2A 64K Hybrid reports `4.766` while the true max is **5.383**; Phase 2B 128K reports `5.433` against a median of 5.523. Every “worst” in this document is **recomputed as the true maximum** across warm reps. Any earlier figure taken from that field is a best case. The long-context fix (token-measured sizing, `3.7881` chars/token) is reusable and should be upstreamed with this one-line correction.

**`suite_interactive` has a related but distinct defect:** its summary `*_worst` fields are computed over per-rep aggregates and therefore **also understate the true turn-level worst case**. From the raw turn rows: `iq2s_lkoff` summary `7.074 ms/round / 141.4 tok/s` vs true warm-turn max/min `7.278 / 137.4`; `iq2s_mtp2_off` summary `4.991 / 200.4` vs true `5.036 / 198.6`. All interactive worst-cases reported here (§5.4, §6.1, §8.1) are likewise **recomputed from turn rows**, never read from the summary field.

**Rep-count convention, restated here because “worst” depends on it.** Phase 2A 4K–64K long-context rows (§2.4, `results/phase2a/longctx-qwen4-4k-128k.json`) record **`n=3` reps including rep 0**, so their worst/max is over all three reps (Hybrid 64K: rep0 `5.383`, rep1 `4.897`, rep2 `4.766` → all-3 median `4.897` / max `5.383`; warm-only `n=2` median `4.832` / max `4.897`). Phase 3 interactive/long-context artifacts use **`--warmup 1`**, which **discards rep 0**, so their `n=3` is three warm reps and their worst-case is a warm-turn maximum. The two conventions are not interchangeable; a `worst` value is only meaningful with its rep handling stated.

---

## 7. Multi-Slot Concurrency & Fleet Scaling

### 7.1 `q4_campaign` — Phase 3, cold burst, 12 distinct ~4K prompts, 256 new tokens/lane

`n=3` warm. `aggregate` includes prefill; `decode-only` excludes it. `tpr=1.0` every row.

| Slots | Aggregate tok/s (worst) | Decode-only tok/s | ms/batch | TTFT | Experts | VRAM free |
|---:|---:|---:|---:|---:|---:|---:|
| 4 | 284.9 (282.7) | 337.5 | 11.93 | 428 ms | 10,240 | 2,261 MiB |
| 8 | **312.8 (312.4)** | 379.4 | 21.31 | 922 ms | 10,240 | 1,215 MiB |
| 12 | 187.1 (170.4) | **447.5** | 36.60 | 2,446 ms (worst 15,122) | 10,240 | 1,205 MiB |

The 12-slot row shows the **aggregate/decode-only divergence**: decode-only peaks at 447.5 tok/s, but end-to-end aggregate collapses because 12 lanes' prefills serialize (TTFT worst 15.1 s). Quoting only decode-only would hide the user-visible cost; quoting only aggregate would hide the decode win.

### 7.2 `q4_wide16` — 16-row verify windows, `4K` and `16K`

Phase 2B build `-DSTRATA_WINDOW_MAX_T=16`, `n=3` reps (`n=2` warm; `r-009` caveat C6).

| Lane ctx | Slots | Aggregate tok/s | Decode-only tok/s | TTFT | ms/batch | Admitted | VRAM free |
|---|---:|---:|---:|---:|---:|---:|---:|
| 4K | 8 | 271.6 | 334.0 | 1,141 ms | 24.26 | 8/8 | 1,211 MiB |
| 4K | 12 | 291.3 | **362.8** | 1,707 ms | 33.68 | 12/12 | 531 MiB |
| 4K | 16 | 282.5 | **361.0** | 2,416 ms | 45.36 | 16/16 | 141 MiB |
| 16K | 8 | 190.5 | 276.0 | 2,746 ms | 30.43 | 8/8 | 1,479 MiB |
| 16K | 12 | 197.3 | **292.9** | 3,944 ms | 43.74 | 12/12 | 745 MiB |
| 16K | 16 | 179.2 | **264.6** | 5,701 ms | 64.11 | 16/16 | 127 MiB |

**16-row windows pay at 4K only.** 16 slots at 16K regresses **−4.1%** vs 8 slots: 16 lanes' prefills no longer fit. The `16K/12-slot` cell is the pathological one; do not generalize from it.

### 7.3 Warm 8-agent × 4-turn fleet

Live prefix reuse, Hybrid + INT8 KV, 4K, `n=3` clean reps:

**173.18 aggregate tok/s** (worst 167.72), **295.665 decode-only**, **28.945 ms/batch**, TTFT 1,401 ms, **8/8 lanes every turn**, VRAM free **699 MiB**. Turn 2 is the expensive turn; turns 3–5 run 172–199 tok/s. This is the realistic agent-fleet number: it is lower than the cold burst because the cache is warm and the turns are short, not because of a regression.

### 7.4 `--batch-mtp` ablation — armed, correct, and counter-productive here

`--batch-mtp` exists and armed (`N slot drafters on CUDA0, 7 MiB private K/V state each`). Cold burst, Hybrid + INT8 KV, `n=3` warm:

| Slots | Base aggregate | `--batch-mtp` aggregate | Δ | Base experts | bMTP experts | bMTP VRAM |
|---:|---:|---:|---:|---:|---:|---:|
| 4 | 284.9 | 253.8 | **−10.9%** | 10,240 | 9,945 | 1,441 MiB |
| 8 | 312.8 | 249.3 | **−20.3%** | 10,240 | 9,369 | 687 MiB |
| 12 | 187.1 | 245.8 | +31.4%* | 10,240 | 8,792 | 439 MiB |

\*The 12-slot “gain” only recovers a pathological base whose prefills no longer fit. At 4 and 8 slots it is a straight loss, and it costs **299–1,448 expert slots**. Cause, from the engine log: the 256-token burst finishes inside one window, so **`drafts accepted 0 of 0`** on every lane while the per-slot K/V state stays resident. It needs a **multi-round-per-slot** workload to be judged. Not adopted; no profile carries it.

---

## 8. Three-Way Competitive Comparison

**Comparability is the whole point of this section.** The three engines were not run through one identical harness on one build. Each cell below is tagged with its provenance, and the workload scope is stated. A number that is not apples-to-apples is not presented as if it were.

### 8.1 Interactive 6-turn conversation (same harness/transcript, `n=3`)

Phase 2A `suite_interactive` (3.2K → 8.1K, 160 gen tokens/turn). Phase 3 optimized Qwen4 is a later build on the same transcript, **not re-run against Inkling in the same session**.

| Engine | ms/round median (worst) | tok/s median (worst) | tpr | warm TTFT | cache reuse | Clean runs |
|---|---:|---:|---:|---:|---:|---:|
| **Qwen4 Hybrid + MTP** (Phase 3) | **4.679 (4.856)** | **213.7 (205.9)** | 1.00 | 971 ms | 7,918%* | 3/3 |
| Qwen4 Hybrid (Phase 2A) | 5.205 (5.505) | 192.1 (181.7) | 1.00 | 1,075 ms | 7,918%* | 3/3 |
| Qwen4 IQ2_S (Phase 2A) | 6.377 (6.687) | 156.8 (149.5) | 1.00 | 1,023 ms | 7,918%* | 3/3 |
| Inkling-2-Mini SQ-10 | 16.516 (18.151) | 60.5 (55.1) | 1.00 | 2,549 ms | **0.0%** | 3/3 |
| Bonsai 2.5 27B | — | — | — | — | — | **0/3** |

\*The `7,918%` is the harness's `cache_reused_pct`, not a physical ratio; it reflects `cache_n` exceeding this turn's `prompt_n` (§2.3). Report the raw fields, not the percentage.

**Reading:** optimized Qwen4 is **3.53× faster in ms/round** than Inkling on this transcript (4.679 vs 16.516) and Inkling's warm TTFT is 2× its cold TTFT because it re-prefills the whole transcript every turn (`cache_n=0` all six turns). Bonsai cannot complete the transcript: the harness records `ConnectionResetError` and 0/3 clean runs.

### 8.2 Long context

| Engine | 64K | 128K | Provenance |
|---|---:|---:|---|
| Qwen4 Hybrid + INT8 KV + MTP | **4.647 ms/round (4.871), 215.2 tok/s, 5/5** | **4.667 (4.795), 214.3 tok/s, 5/5** | Measured here, `n=3` |
| Inkling SQ-10 | not measured in this harness | not measured | — |
| Bonsai 2.5 | quoted **348 tok/s @64K** | quoted **281 tok/s @128K** | NInfer's own journal, **not re-measured**; in this harness Bonsai crashes at a **4,800-token** prompt |

Bonsai's quoted long-context rates are not comparable: they come from a different engine, different workload, and its in-harness ceiling is **4,396 prompt tokens served, 4,800 crashes** (`cudaErrorCooperativeLaunchTooLarge` at `bf16_gdn_gating_proj_kernels.cu:325`). It cannot be a long-context peer on this harness at all.

### 8.3 4K cold-fleet concurrency

| Engine | 8-slot aggregate | Decode-only | Provenance / comparability |
|---|---:|---:|---|
| Qwen4 (stock auto+int8) | **215.7** (211.8–219.6) | — | `exp-e13`, `n=4`, same harness family |
| Qwen4 (optimized, Phase 3) | **312.8** (312.4) | **379.4** | `n=3`, Hybrid + INT8 KV, different build/server |
| Inkling SQ-10 | **299.8** (277.8–321.7) | 320 | epsilon, `n=2`, **no drafter at 8 slots** (card < 24 GB) |
| Bonsai 2.5 27B | **371.4** | 422.0 | quoted from NInfer journal, 16-lane table, **not re-measured** |

**Apples-to-apples is limited.** Qwen4's 312.8 is a Phase 3 build with a warm prefix-cached server; Inkling's 299.8 has no drafter; Bonsai's 371.4 is a quoted dense-ternary result on a different engine and workload. The defensible statement is:

> Qwen4 is the fastest interactive engine in this set and the slowest cold-fan-out engine on the stock build. The optimized build closes much of the 8-slot gap (312.8 vs 299.8 aggregate), but a same-session, same-harness three-way fleet measurement was **not** performed.

### 8.4 The workload split that reconciles the records

| Workload | Winner | Evidence |
|---|---|---|
| One conversation, many turns | **Qwen4** | 3.53× ms/round vs Inkling; 1.8× per-turn vs Inkling in the `n=1` `pi-cmp3` session |
| Cold single request | **Qwen4** | 146–152 vs 116.6 tok/s (stock, epsilon quoted) |
| N independent cold prompts at 8 slots | Inkling / Bonsai | Inkling 299.8, Bonsai 371.4 vs Qwen4 stock 215.7 |
| 128K in-harness | **Qwen4** | only engine that completes it here; 5/5 needles |

Both statements are true. The earlier “Qwen4 needs 2× aggregate to be relevant” applied a fleet metric to an interactive workload.

---

## 9. Summary Table of Rejected Optimizations

Full write-ups and per-arm artifacts are in `NEGATIVE_RESULTS.md`. Every row below is a measured or arithmetic rejection, not a preference.

| ID | Experiment | Verdict | Decisive evidence |
|---|---|---|---|
| [N-01](NEGATIVE_RESULTS.md) | Stock `UD-IQ2_S` + unpatched MTP eviction cliff | **Falsified** | ~1,800 evicted experts; the “MTP loses ~2×” was eviction, not the drafter |
| [N-02](NEGATIVE_RESULTS.md) | Full `UD-IQ1_M` | **Rejected** | `+3.999% PPL`, `z=+6.118` on 32,768 scored tokens, for `−26.1%` bytes |
| [N-03](NEGATIVE_RESULTS.md) | `STRATA_HC_Q4=1` | **Rejected** | `+320 MiB`, `+300 slots`, but `agentic_stock_value` 3/3→0/3 (`60/72` vs `63/72`); shipped kernel had divergent-shuffle UB (fixed) |
| [N-04](NEGATIVE_RESULTS.md) | `STRATA_HC_Q6=1` | **Rejected** | `+288 MiB`, `+300 slots`, 115/120 vs 105/120, but **parity FAIL**, `long_edit` 3/6→0/6, `json_strict_build` 3/3→0/3, acceptance 0.943→0.865 |
| [N-05](NEGATIVE_RESULTS.md) | “Arm A” bitwise stack (`head`/`hcfuse`/`grwide`/`grv3`/`R1`) | **Neutral; R1 regresses** | four arms within ±1.5%, parity 3/3; `R1` `+2.0/+4.6/+1.0%`, non-overlapping |
| [N-06](NEGATIVE_RESULTS.md) | `--batch-mtp` on 4–12 slot, 256-token bursts | **Rejected for bursts** | `0 of 0` drafts accepted; `−10.9/−20.3/−31.8%`; costs 299–1,448 slots |
| [N-07](NEGATIVE_RESULTS.md) | CICB chunked prefill (the “decode tax”) | **Falsified** | decoder ratio `0.171 → 0.151/0.135` (worse); GDN parity 12/12; prefill `−21%` is the only win |
| [N-08](NEGATIVE_RESULTS.md) | 16-slot concurrency at 16K (`q4_wide16`) | **Regression** | 264.6 tok/s (`−4%`) at 117 MiB free; 16 lanes' prefills do not fit |
| [N-09](NEGATIVE_RESULTS.md) | tqLLM FNT4 (2.0 bpw trellis) | **No-go here** | requires BF16 safetensors; IQ1_M gate/up is already smaller (1.75 vs 2.03 bpw) |
| [N-10](NEGATIVE_RESULTS.md) | `--spec 1` on a native IQ pack | **Rejected** | hard `T ≥ 2` at `generate.cpp:6029` |
| [N-11](NEGATIVE_RESULTS.md) | Bonsai 2.5 long context | **Falsified** | serves 4,396 prompt tokens, crashes at 4,800 (`cudaErrorCooperativeLaunchTooLarge`) |
| [N-18](NEGATIVE_RESULTS.md) | 11–16 Windows-gated CUDA switches (incl. GDN_TC/GDN_CONVL2) | **Neutral** | env armed; all within base's 1.047 spread; 8-slot ranges overlap |
| [N-19](NEGATIVE_RESULTS.md) | `STRATA_SPEC_COST=1` adaptive width | **Inert / harmful** | `−0.09%` prose, `+0.59%` code without MTP; with MTP `+11.3%` and acceptance 1.00→0.68 |
| [N-20](NEGATIVE_RESULTS.md) | `STRATA_EXPERT_NIBBLE` 4-bit re-encode | **Falsified by arithmetic** | 1.47× larger (4.31 vs 2.56 b/w); fits 7,246 experts vs 9,280 |
| [N-22](NEGATIVE_RESULTS.md) | Forced 100% residency at 8 slots | **Falsified** | bimodal 22–190 tok/s at 0 MiB free; one 252.7 outlier does not make it stable |

Also preserved in `NEGATIVE_RESULTS.md`: **N-12** methodological confounders (contention, `prompt_n`/`cache_n`, 15K PPL wrap, suite sizing); **N-13** “327 tok/s” was prompt self-replay at `tpr=3.35`; **N-14** Bonsai's 3/16 was crash + extraction, not capability; **N-15** `R4=0 of 0` is a dead counter; **N-16** CUDA graphs were already captured; **N-17** PLE I/O is already overlapped; **N-21** `--lookup-chain 2` is a copy/replay accelerator, not general throughput.

---

## Appendix A — Primary artifact index (spot-checked)

| Claim area | Primary files read |
|---|---|
| Footprint / commit | filesystem sizes under `packs/`, `models/`, `work/mtp-rt/`; `git describe` = `v0.2.26-1-gaed0711` |
| Reserve sweep / WDDM | `raw/pi-opt.json`, `raw/pi-rebaseline.json`, `raw/pi-wddm.json`, `swarm/RESERVE-SWEEP.md`, `swarm/CORRECTION-WDDM.md`, `swarm/REBASELINE.md` |
| Prefix cache | `raw/pi-cacheagent.json`, `raw/pi-cmp3.json`, `swarm/AGENTIC-CACHE.md`, `swarm/CMP3-RESULT.md` |
| Context scaling | `swarm/bench3way/raw/longctx-qwen4-4k-128k.json`, `raw/phase2b/longctx-128k.json`, `raw/phase3/longctx-hyb_mtp2_off-*.json`, `raw/phase3/longctx-ctl-nomtp-*.json` |
| Prefill trade-off | `raw/pi-pflim.json` |
| T=1 anatomy | `raw/phase1/p1-profile.json`, `raw/phase1/ple.json`, `raw/phase1/hyb.json` |
| Quality / PPL | `raw/phase2a/quality-{iq2s,hybrid}-n5.json`, `raw/phase2a/ppl40k-summary.json`, `raw/phase2a/bonsai-prompt-limit.json` |
| Parity | `raw/phase1/ws2d-det.json`, `raw/phase1/ws2e-parity.json`, `raw/phase2b/armB-parity.json`, `raw/phase3/parity-*.json`, `raw/phase3/integrity-audit.json` |
| Arm B | `raw/phase2b/armB-summary.json`, `raw/phase2b/armB-parity.json` |
| Interactive | `raw/phase3/interactive-*.json`, `swarm/bench3way/raw/interactive-4way.json` |
| Fleet | `raw/phase3/fleet-{base,bmtp}-{4k,16k}-*.json`, `raw/phase3/warm-warm8-*.json`, `raw/phase2b/fleet-4k.log`, `raw/phase2b/fleet-16k.log` |
| Rejections | `raw/phase2b/armA-summary.json`, `armC-quality.json`, `armD-tax-summary.json`, `raw/phase3/quality-hyb_q6_*.json`, `raw/phase3/q6-quality-summary-*.json` |
| Reviews | `r-003`, `r-004`, `r-005`, `r-009` under `swarm/reviews/done/` |

---

*All experiments were zero-GPU relative to production; no model weights, binaries, or proprietary corpora are distributed with this record. See `README.md`, `METHODOLOGY.md`, and `NEGATIVE_RESULTS.md`.*

> **Archived & Consolidated into AdaStack (`SaltShakerer/adabackend`)**
>
> This repository has been superseded by the canonical **AdaStack** repository:
> **[https://github.com/SaltShakerer/adabackend](https://github.com/SaltShakerer/adabackend)**
>
> All contents, SHA-256-verified results, patches, scripts, and documentation from this campaign are preserved under:
> [`research/campaigns/qwen4-ada-opt/`](https://github.com/SaltShakerer/adabackend/tree/master/research/campaigns/qwen4-ada-opt)
>
> This repository remains archived in read-only form to preserve its original commit history, tag `v1.0.0`, release, and citations.

---
# Qwen4-35B-A3B Ada (`sm_89`) Optimization Campaign (`strata-ada-opt-qwen4`)

> **Release Status:** **Archived Research & Engineering Artifact (`v1.0.0`)** — Published as-is for technical reference, reproducibility, and academic/portfolio citation. This is not an actively supported consumer product and carries no ongoing support or maintenance commitments. Zenodo archival and DOI registration are intentionally deferred.  
> **Research Program:** Companion repository to [`SaltShakerer/strata-ada-opt`](https://github.com/SaltShakerer/strata-ada-opt) (Inkling-2-Mini `sm_89` Looped-MoE optimization campaign) — part of the same broader Strata Ada (`sm_89`) inference optimization research program. Both repositories are standalone research artifacts with independent Git histories anchoring unified patches to distinct upstream `Niko1221/Strata` commits (`03bb4f4` for Inkling-2-Mini; `119f81f` / `v0.2.26` for Qwen4-35B-A3B).  
> **Classification:** Independent Empirical Optimization Record & Minimal Upstream Patch ([`Niko1221/Strata@119f81f`](https://github.com/Niko1221/Strata/commit/119f81f), `v0.2.26`, MIT) + Original Evaluation, Parity & Hybrid Quantization Suite  
> **Author:** Lorenzo Inocencio (`SaltShakerer`)  
> **Hardware Platform:** NVIDIA GeForce RTX 4090 Laptop GPU (`sm_89`, 76 SMs, 64 MiB L2, 16 GiB GDDR6 256-bit, 175 W TDP)

---

## Scope & Hardware Target

This record documents a controlled optimization campaign on **Qwen4-35B-A3B (UD-IQ2_S)** running on **Strata** (`v0.2.26`, baseline commit `119f81f`; campaign branch `q4-ada-opt` @ `aed0711`). It covers single-stream decode anatomy, quality/perplexity gates, a direct single-stream breakthrough, interactive and long-context behavior, fleet scaling, a three-way competitive comparison, and the rejected optimizations that were falsified along the way.

**Target machine (the only machine measured):**

| Component | Specification |
|---|---|
| GPU | NVIDIA RTX 4090 Laptop, 16 GiB VRAM, sm_89, 76 SMs |
| Memory bandwidth | 576 GB/s peak; **460 GB/s measured sequential read** |
| CPU | Intel Core i9-13950HX, 24C / 32T |
| System RAM | 31.65 GiB |
| OS / driver model | Windows 11, WDDM |
| Engine | Strata `q4_lite`, engine `0.1.74`; upstream source tree `v0.2.26` (`119f81f`); production install app `0.2.24` / engine `0.1.72` untouched |

**Scope limits.** This is not a general model benchmark. Every number is for this quant, this engine build, this card, and this Windows driver model. The campaign did **not** re-measure every comparison engine in one harness; §8 of `RESULTS.md` states provenance cell by cell.

---

## Executive Abstract

The campaign asked a narrow question: **can a 35B-total / 3B-active MoE be made meaningfully faster on a 16 GiB Ada laptop GPU without losing quality?** The answer is yes for the workloads the model will actually serve, and the mechanism is not a new kernel.

**The core result:** the stock workload was bottlenecked by expert eviction into the CPU pool, not by bandwidth or launch overhead. A **quality-neutral Hybrid expert pack** (9.016 GiB, −15.5%) combined with a **patched MTP drafter** (1,933 → 902 MiB, −1,031 MiB) fits **10,240/10,240 experts** alongside MTP. At 100% residency, per-token decode drops **18.7% (prose), 32.5% (code), 19.0% (agentic)** with no range overlap, and every arm is bit-identical under `--deterministic` parity. On a real six-turn conversation the optimized build runs **4.679 ms/round, 213.7 tok/s, acceptance 0.927**. At 128K it delivers **4.667 ms/round, 214.3 tok/s, 5/5 needles** — accepting 85.5% residency because INT8 KV plus MTP cannot coexist with all 10,240 experts at that depth.

**What did not work** is preserved with equal weight: full residency at 8 slots is bimodal and unshippable; `HC_Q4` and `HC_Q6` both lose a reproducible capability while freeing memory; CICB fixes prefill but not the decode tax; `--batch-mtp` accepts 0/0 drafts on bursts; and the “16K decode collapse” was a WDDM paging artifact, not a context effect. The campaign's most durable product may be its **measurement discipline**: every result carries `n`, median, true worst case, `tokens/round`, and VRAM free, because three separate disputes traced back to quoting tok/s without `tpr`.

### Key Contributions

- **C-01 · Patched MTP drafter.** Drops dead `token_embd`/`output` copies from the drafter blob: **1,933 → 902 MiB**, **+966 slots** at auto residency, no token change. → `patches/0001-eta-mtp-drop-trunk-copies.patch`
- **C-02 · The residency breakthrough.** 100% expert residency plus patched MTP gives the campaign's largest measured single-stream win, with **parity 5 arms × 3 reps**. → [RESULTS.md §5](RESULTS.md#5-direct-single-stream-breakthrough--phase-2b-arm-b)
- **C-03 · Quality & PPL gates.** Hybrid pack neutral at task accuracy (**105/120 = 105/120**, `p=1.0000`); `UD-IQ1_M` rejected at **+3.999% PPL**, `z=+6.118`. → [RESULTS.md §4](RESULTS.md#4-quality--perplexity-gates)
- **C-04 · Decode anatomy.** Byte-exact **1.517 GB/token**; **435.3 GB/s = 94.6% of 460** on the fused Q8 HC read; HC epilogues are 19.7% of the round. → [RESULTS.md §3](RESULTS.md#3-t1-decode-anatomy--bandwidth-roofline)
- **C-05 · WDDM reserve cliff & prefill trade-off.** `--vram-reserve-mib 0` permits a 4× paging collapse; full cache makes prefill *slower*, not faster. → [RESULTS.md §2](RESULTS.md#2-stock-baseline-ud-iq2_s-strata-v0226--119f81f)
- **C-06 · Long context.** 128K INT8 KV + MTP: 122,748 occupied tokens (93.6%), **5/5 needles**, 4.667 ms/round, with the 8,755-slot residency cost stated openly. → [RESULTS.md §6](RESULTS.md#6-interactive-multi-turn--long-context-results)
- **C-07 · Fleet scaling.** 12 slots at 4K reaches **447.5 decode-only tok/s**; 16 slots at 16K regresses. → [RESULTS.md §7](RESULTS.md#7-multi-slot-concurrency--fleet-scaling)
- **C-08 · Cross-engine comparison.** Interactive, long-context and cold-fleet scopes separated rather than averaged into one misleading number. → [RESULTS.md §8](RESULTS.md#8-three-way-competitive-comparison)
- **C-10 · Measurement Law.** Every result carries `n`, median, true worst case, `tokens/round`, and VRAM free. → [METHODOLOGY.md](METHODOLOGY.md)
- **A validated negative-results corpus.** `HC_Q4`, `HC_Q6`, `UD-IQ1_M`, CICB, `--batch-mtp`, R1 and the WDDM paging artifact, each with primary evidence. → [NEGATIVE_RESULTS.md](NEGATIVE_RESULTS.md)

---

## Headline Verified Results

All rows are from stored primary artifacts. “Worst” means the **true maximum** for latency and the **true minimum** for throughput, recomputed from reps where the suite mislabeled it. `n` is stated per row.

| Result | n | Median | Worst | Parity / gate | Caveat |
|---|---:|---:|---:|---|---|
| Hybrid pack quality (`delta/quality.py`) | 5 × 24 tasks | **105/120 = 105/120** | — | McNemar `p=1.0000` | Task accuracy only; no logit parity (no hybrid GGUF) |
| Hybrid pack intelligence (`suite_intelligence`) | 16 tasks × 3 reps = 48 trials/pack | **UD-IQ2_S 35/48 vs Hybrid 30/48** | — | Paired (`task × rep`, `n=48`): `p=0.2266` | Raw rows `A=8, B=3, both pass=27, both fail=10`; every well-defined per-task pairing also non-significant (see `RESULTS.md` §4.2) |
| `UD-IQ1_M` perplexity cost | 64 chunks / 32,768 tok | **+3.999% PPL** | — | `z = +6.118` | Decisive; gated **against** |
| Single-stream, Hybrid + MTP k2 (prose) | 3 | **4.640 ms/tok** (216.1 tok/s) | 4.728 ms/tok | `tpr=1.52`, acc 0.943 | 10,240/10,240 slots |
| Single-stream, Hybrid + MTP k2 (code) | 3 | **3.829 ms/tok** (261.0 tok/s) | 3.831 ms/tok | `tpr=1.92`, acc 1.000 | `–32.5%` vs base |
| Single-stream, Hybrid + MTP k2 (agentic) | 3 | **4.662 ms/tok** (215.1 tok/s) | 4.826 ms/tok | `tpr=1.52`, acc 0.971 | `–19.0%` vs base |
| Six-turn interactive (3.2K→8.1K) | 3 warm / 18 turns | **4.679 ms/round** (213.7 tok/s) | **4.856 ms/round** (205.9) | acc 0.927; 9,731 slots | HTTP `rounds=null`; `ms/round == ms/tok` |
| 128K INT8 KV + MTP | 3 warm | **4.667 ms/round** (214.3 tok/s) | **4.795 ms/round** (208.5) | **5/5 needles**, acc 1.000 | **8,755 slots (85.5%)**, not 10,240 |
| 64K INT8 KV + MTP | 3 warm | **4.647 ms/round** (215.2 tok/s) | **4.871 ms/round** (205.3) | **5/5 needles**, acc 0.958 | 8,755 slots |
| 8-slot 4K fleet (Hybrid + INT8) | 3 warm | **312.8 agg tok/s** (379.4 decode) | 312.4 agg | 10,240 slots, 1,215 MiB free | Aggregate includes serialized prefill |
| 12-slot 4K (`q4_campaign`) | 3 warm | **447.5 decode-only tok/s** | 170.4 agg (worst) | 12/12 admitted | Aggregate collapses to 187.1; prefill serialization |
| Warm 8-agent × 4-turn fleet | 3 clean reps | **173.18 agg tok/s** (295.7 decode) | 167.72 agg | 8/8 lanes every turn | 28.95 ms/batch; 699 MiB free |
| `--deterministic` parity, Arm B | 5 arms × 3 reps | **15/15 identical** | — | `first_divergence=null` | Engine-level; HTTP-text snapshots are not parity evidence |
| Bonsai 2.5 in-harness ceiling | 3 | 4,396 prompt tokens served | — | — | **Crashes at 4,800** (`cudaErrorCooperativeLaunchTooLarge`) |

**Do not quote a throughput number from this table without the matching `ms/round` and `tpr`.** The campaign established this as a hard rule after three independent disputes, all caused by quoting tok/s without tokens-per-round. See `METHODOLOGY.md`.

**`n` conventions differ by phase, and the difference is material.** The Phase 2A 4K–64K long-context rows (`results/phase2a/longctx-qwen4-4k-128k.json`) record `n=3` reps **including rep 0**; the medians/worst-cases in `RESULTS.md` §2.4 are computed over all three reps (e.g. Hybrid 64K: rep0 `5.383`, rep1 `4.897`, rep2 `4.766` → all-3-rep median `4.897` / max `5.383`; dropping the rep-0 warmup instead gives a warm-only `n=2` median `4.832` / max `4.897`). Phase 3 rows use `--warmup 1`, which discards rep 0, so their `n` counts only the warm reps. Rep 0 is a cold-cache warmup and must not be silently folded into a warm `n`.

---

## Repository Map

| Deliverable | What it contains |
|---|---|
| [README.md](README.md) | This landing page: scope, abstract, headline results, map, licensing, citation. |
| [RESEARCH_LOG.md](RESEARCH_LOG.md) | Chronological record of discoveries, self-corrections, and experiments. |
| [CONTRIBUTIONS.md](CONTRIBUTIONS.md) | Numbered technical contributions with provenance (original vs upstream vs external) and primary artifact links. |
| [RESULTS.md](RESULTS.md) | Validated baselines, ablations, quality/PPL gates, long-context and fleet scaling, competitive comparison — exact `n`, median, worst case, caveats. |
| [METHODOLOGY.md](METHODOLOGY.md) | Hardware, the Measurement Law, the Parity Law, GPU-exclusivity controls, statistical tests, limitations, confounders. |
| [REPRODUCE.md](REPRODUCE.md) | Deterministic reproduction from upstream Strata `v0.2.26` (`119f81f`) and upstream model files. |
| [NEGATIVE_RESULTS.md](NEGATIVE_RESULTS.md) | Failed/falsified experiments (`N-01`+) and their architectural implications. |
| [CITATION.cff](CITATION.cff) | Machine-readable citation metadata (source of truth for “How to Cite”). |
| [.zenodo.json](.zenodo.json) | Zenodo deposit metadata (provisional; DOI not yet minted). |
| [CHANGELOG.md](CHANGELOG.md) | Versioned semantic technical milestones. |
| [results/](results/) | Preserved machine-readable raw artifacts with `MANIFEST.json`, `SHA256SUMS.txt`, `INDEX.md`. |
| [results/stock/](results/stock/) | Stock-baseline, reserve-sweep, prefix-cache and context-scaling artifacts. |
| [results/phase1/](results/phase1/) | T=1 anatomy, PLE, MTP parity, Hybrid pack. |
| [results/phase2a/](results/phase2a/) | Quality, 40K PPL, 8-slot H2H, long-context, Bonsai ceiling. |
| [results/phase2b/](results/phase2b/) | Arm A (null), Arm B (breakthrough), Arm C (`HC_Q4`), Arm D (CICB), Arm E (128K). |
| [results/phase3/](results/phase3/) | Interactive, 64K/128K INT8+MTP, fleets, `--batch-mtp`, `HC_Q6`, parity, integrity audit. |
| [results/reviews/](results/reviews/) | Independent adversarial reviews — 10 files, `r-001`…`r-009` (both `r-003` variants included) archived on disk. The `r-011` Phase 3 review request lives in `<BENCH_ROOT>/swarm/reviews/queue/r-011-phase3.md` (10,202 B); Glyph Cluster delivered its read-only Phase 3 verdict inline without writing to `swarm/reviews/done/`. See `RESEARCH_LOG.md` E9. |
| [patches/](patches/) | Accepted clean patch (`0001-eta-mtp-drop-trunk-copies.patch`). |
| [patches/rejected/](patches/rejected/) | Quarantined negative-result and blueprint patches, with rejection reasons. |
| [profiles/](profiles/) | Sanitized, portable launch profiles (interactive, 128K, fleet-12). |
| [scripts/](scripts/) | Portable evaluation harnesses and analysis scripts. |
| [docs/](docs/) | [CONTINUOUS_DOCUMENTATION_SOP.md](docs/CONTINUOUS_DOCUMENTATION_SOP.md), [LICENSING_AND_REDISTRIBUTION_AUDIT.md](docs/LICENSING_AND_REDISTRIBUTION_AUDIT.md), [RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md). Root governance files: [LICENSE](LICENSE), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), [RELEASE_NOTES_v1.0.0.md](RELEASE_NOTES_v1.0.0.md). |

The read-only release gate validator is `python <BENCH_ROOT>/publication/audit_release.py`. It never invokes an engine, build, or benchmark.

---

## Quick-Start Reproduction & Rollback

The full sequence — toolchain, pack construction, quality/PPL gates, parity blocks, and every arm command — is in **[REPRODUCE.md](REPRODUCE.md)**. The minimum shape:

```powershell
# 1. Build the campaign binary from the clean tree
git -C <BENCH_ROOT>\src\strata checkout aed0711
call <BENCH_ROOT>\build_q4.bat        # -> engine\build\q4_campaign\strata.exe

# 2. Re-run the three gates, in this order (self-contained copies ship in scripts/)
python scripts\analyze_quality.py      # 105/120 vs 105/120, p=1.0000
python scripts\armB_parity.py          # 5 arms x 3 reps, bit-identical
# then inspect results/phase2a/ppl40k-summary.json       # +4.00% PPL, z=+6.12

# 3. Interactive profile (Hybrid + patched MTP, fp16, 32K, port 19500)
powershell -File <BENCH_ROOT>\profiles\launch-qwen4-interactive.ps1
```

**Operating rules that are not optional:**

- Never pass `--vram-reserve-mib 0` on Windows WDDM. Omit it (engine applies the 1280 MiB floor) or pass `768`.
- Always report `ms/round` and `tpr` beside tok/s.
- Hold the GPU exclusively; discard any run with <4 GiB free RAM or a second `strata.exe` alive.
- A 256-token burst cannot judge `--batch-mtp`; use ≥4 turns per lane.

**Rollback.** No production file was modified. To abandon the campaign build, delete `engine\build\q4_campaign\` and `engine\build\q4_wide16\`; the SHA256SUMS-verified production `engine\strata.exe` is byte-identical to the release archive (`87f8638…eefe7`) and was never touched. Launch profiles sweep their own engine on exit. Full rollback steps are in `REPRODUCE.md`.

---

## Licensing, Provenance & Non-Redistribution

**This repository distributes text, metadata, and scripts only. It does NOT distribute model weights, engine binaries, proprietary corpora, or third-party application installers.**

- **No model weights.** The Qwen4 GGUF shards and the MTP drafter GGUF are referenced by filename and size for reproducibility; they are not included and must be obtained from their upstream publisher under that publisher's terms.
- **No binaries.** `strata.exe`, `strata-control`, and the Inkling/Bonsai engines are not redistributed. Reproduction instructions build or use the user's own licensed copies.
- **No proprietary corpora.** The 40K PPL corpus and long-context haystacks were generated locally for this campaign; only generation scripts and manifests are included. Any upstream benchmark suite remains under its own license.
- **Upstream components** (Strata, llama.cpp-derived code, Qwen4 weights, Inkling, Bonsai/NInfer) remain under their respective licenses. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [docs/LICENSING_AND_REDISTRIBUTION_AUDIT.md](docs/LICENSING_AND_REDISTRIBUTION_AUDIT.md).
- **Provenance.** Every quantitative claim traces to a primary artifact under `results/`; `results/MANIFEST.json` and `results/SHA256SUMS.txt` bind the files. Where a number could not be traced, it is marked **unverified** and excluded from claims. Derived figures are labeled as such — e.g. the `435.3 GB/s` HC read is `356,515,840 B / 0.819 ms` (byte arithmetic over a reported timing, `r-007`), not a fresh benchmark.

If you believe any artifact here exceeds its upstream license, open an issue against this repository.

---

## Companion Repository & Research Program

This repository is part of a broader **Strata Ada (`sm_89`) optimization research program** on 16 GiB Ada Lovelace mobile GPUs:

- **[`SaltShakerer/strata-ada-opt`](https://github.com/SaltShakerer/strata-ada-opt)** — Inkling-2-Mini (26.4B Looped-MoE, `SQ-10.strata`) CUDA/C++ patches anchored to `Niko1221/Strata@03bb4f4` (`ada-opt` & `ada-opt-v2`), shared-prefix KV reuse, selective SWA sensitivity study, and ablations.
- **[`SaltShakerer/strata-ada-opt-qwen4`](https://github.com/SaltShakerer/strata-ada-opt-qwen4)** *(this repository)* — Qwen4-35B-A3B (`UD-IQ2_S` / Hybrid pack) optimization record anchored to `Niko1221/Strata@119f81f` (`v0.2.26`), MTP drafter patch (`0001-eta-mtp-drop-trunk-copies.patch`), quality/PPL gates, interactive/128K/fleet scaling, and negative-results catalogue.

Both repositories are published as standalone research artifacts without fabricated Git fork lineage; neither contains upstream Strata history or redistributed binaries/weights.

---

## How to Cite

The machine-readable record is **[CITATION.cff](CITATION.cff)**; this block mirrors it. Zenodo archival / DOI registration is deferred; cite the `v1.0.0` GitHub release directly.

```bibtex
@software{inocencio_strata_ada_opt_qwen4_2026,
  title        = {Qwen4-35B-A3B Ada (sm_89) Optimization Campaign Record (strata-ada-opt-qwen4)},
  author       = {Inocencio, Lorenzo},
  year         = {2026},
  version      = {1.0.0},
  url          = {https://github.com/SaltShakerer/strata-ada-opt-qwen4},
  note         = {Release v1.0.0; companion repository to SaltShakerer/strata-ada-opt.
                  Zenodo DOI registration deferred.}
}
```

For a specific result, cite the section and the primary artifact, e.g.:

> Lorenzo Inocencio (`SaltShakerer`). *Qwen4-35B-A3B Ada (`sm_89`) Optimization Campaign Record — Validated Results*, §5 “Direct Single-Stream Breakthrough”, v1.0.0, 2026. Artifact: `results/phase2b/armB-summary.json`.

---

*Release v1.0.0 · Published 2026-12-05 · Companion to [`SaltShakerer/strata-ada-opt`](https://github.com/SaltShakerer/strata-ada-opt) · Zenodo archival deferred.*

# Changelog

All notable technical and documentation milestones of the Qwen4-35B-A3B Ada optimization campaign.

**Format:** [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), with one campaign-specific extension: a **Rejected** section records candidates that were measured and deliberately not adopted. Standard sections used: `Added`, `Changed`, `Fixed`, `Rejected`, `Docs`, and `Verified` (a campaign-specific evidence section).

**Version semantics:** these versions version the **campaign record**, not an engine release. The engine lineage is fixed: upstream base **`119f81f`** (Strata v0.2.26 lineage) and campaign commit **`aed0711`**; no other source commit was adopted. Later milestones at the same commit change configuration, measurement, packaging, or documentation only. Where a milestone corresponds to a git state, it is stated explicitly.

**Dates:** local machine dates (CST, UTC−6). Exact commit timestamps are quoted from git. Milestones that happened within one day share that date; the chronology in [RESEARCH_LOG.md](./RESEARCH_LOG.md) carries the order and the artifact timestamps.

**Evidence conventions:** `<BENCH_ROOT>` = `C:/Strata-Qwen4-Bench`; `<USER_HOME>` = the sanitized account home. Raw artifacts are cited by their live paths; `results/stock/`, `results/phase1/`, `results/phase2a/`, `results/phase2b/`, `results/phase3/` and `results/reviews/` are the verbatim archive (`results/INDEX.md` is authoritative).

---

## [Unreleased]

### Added
- Open-question register (METHODOLOGY §6.4): GPU/CPU expert overlap at a non-resident point; 0-MiB collapse mechanism; prefill admission-lock redesign; 128K full residency via K/V; `--batch-mtp` on multi-round-per-slot workloads; thermal/clock telemetry; closing the 1.43× measured/floor gap.

---

## [v1.0.0] — 2026-12-05 — Publication record

**Git state:** campaign tree clean at `aed0711`; production installs untouched.

### Added
- `RESEARCH_LOG.md` — complete chronological log from stock acquisition through Phase 3, with every self-correction and methodological failure tagged and indexed.
- `METHODOLOGY.md` — hardware/software specification, Measurement Law, exclusivity controls, parity/quality gates, independent-review protocol, and the explicit limitations/confounders/open-questions section.
- `CHANGELOG.md` — this milestone ledger.
- Cross-reference to the already-published `CONTRIBUTIONS.md` and `NEGATIVE_RESULTS.md`; the four documents now form the record (positive ledger, negative catalogue, chronology, protocol).

### Docs
- Sanitization pass: personal paths reduced to `<USER_HOME>`; no usernames or e-mail addresses; relative/`<BENCH_ROOT>` evidence conventions stated once and used consistently.
- Epistemic-tag legend reconciled with the `CONTRIBUTIONS.md` status legend (VALIDATED / PRELIMINARY / BLUEPRINT ONLY / FALSIFIED-REJECTED / CORRECTED).

### Fixed
- **Cross-document consistency (post-Flint Stage 1).** Corrected the stale "`r-008` was a 44-byte stub" claim everywhere it appeared — `r-008` is a complete 3,789-byte, 20-line (19 newlines) static audit that missed the warp-shuffle UB; harmonized `r-011-phase3` accounting (request in `swarm/reviews/queue/`, 10,202 B; verdict inline; `results/reviews/` holds 10 files `r-001`…`r-009`).
- **Glyph Cluster Stage 2C remediation (final polish).** Closed the Stage 2C verification (three reports `PASS WITH FIXES REQUIRED`, 0 blocking content/PII/hash defects) and applied its actionable fixes: stated the `n`-rep convention explicitly (Phase 2A 4K–64K `n=3` includes rep 0 — e.g. Hybrid 64K all-3-rep median `4.897`/max `5.383`, warm-only `n=2` `4.832`/`4.897` — vs Phase 3 `--warmup 1`, which discards rep 0); replaced the ambiguous discordant-pair narrative with raw-row paired statistics (`n=48`: `A=8, B=3, both pass=27, both fail=10`, exact `p=0.2266`; per-task majority `3/1` `p=0.625`, any-pass `3/0` `p=0.25`, all-pass `2/2` `p=1.0000`) and recorded that `ESC-002`'s “A 3 / B 2 → p=1.0” omitted its pairing rule; documented that `suite_interactive` summary `*_worst` fields understate turn-level tails (`iq2s_lkoff` `7.074/141.4` vs true `7.278/137.4`; `iq2s_mtp2_off` `4.991/200.4` vs true `5.036/198.6`); clarified that the archived `phase3/parity-*.json` HTTP snapshots (`mtp_vs_base`, `hyb_q6_0` vs `hyb_q6_1`) compare different configs without `--deterministic` and are not determinism tests; templated the campaign-notes path to `<CAMPAIGN_NOTES_ROOT>`; normalized the HC bandwidth figure to `435.3 GB/s (94.6% of 460 GB/s)`.
- **Interactive residency figure.** `RELEASE_NOTES_v1.0.0.md` now reports `interactive` at **9,731/10,240 (95.0%)** — matching `RESULTS.md` §6.1 and `results/phase3/interactive-hyb_mtp2_off-20261205-051155.json` — and reserves `10,240/10,240` for direct Arm B single-stream and 4K fleets.
- **Numeric precision in `RELEASE_NOTES_v1.0.0.md`.** Phase 2A baselines aligned to the primary `results/phase2a/interactive-4way.json` (Hybrid no-MTP **5.205**, IQ2_S **6.377**, Inkling **16.516** ms/round); INT8-KV LCP restated as mean **14.25** / median **9.5**.
- **`README.md` precision.** `Engine` row disambiguates the four version numbers; the intelligence row reads `UD-IQ2_S 35/48 vs Hybrid 30/48`; Quick-Start points at the self-contained `scripts/analyze_quality.py` and `scripts/armB_parity.py`.
- **P-02 remediation recorded.** `docs/LICENSING_AND_REDISTRIBUTION_AUDIT.md` marks the four path leaks and the `scripts/__pycache__/*.pyc` artifacts as remediated, verified by the S-2 `audit_release.py` PASS (0 PII, 0 `.pyc`, 0 broken links). `docs/RELEASE_CHECKLIST.md` records Flint 40B Stage 1 complete, the Glyph Cluster Stage 2C gate ready, and the maintainer external-publish approval as an explicit gate.
- **Companion repository alignment & GitHub `v1.0.0` publication.** Aligned repository slug (`SaltShakerer/strata-ada-opt-qwen4`), README presentation header, author/copyright attribution (`Lorenzo Inocencio` / `SaltShakerer`), `CITATION.cff`, `.zenodo.json`, and `THIRD_PARTY_NOTICES.md` with companion repository [`SaltShakerer/strata-ada-opt`](https://github.com/SaltShakerer/strata-ada-opt); verified independent standalone Git ancestry (no fabricated fork lineage); cross-linked both repositories as part of the broader Strata Ada (`sm_89`) optimization research program; Zenodo archival and DOI registration intentionally deferred.

### Verified
- Final state: `q4-ada-opt` @ `aed0711` (base `119f81f`), clean tree; production app 0.2.24 / engine 0.1.72 and the shipped 0.1.74 reference binary unmodified; GPU released.

---

## [v0.9.0] — 2026-12-05 — Packaging, profiles, and SHA-256 integrity

**Git state:** `aed0711`, clean tree; binaries rebuilt from that tree.

### Added
- `q4_campaign/strata.exe` **62,262,784 B** and `q4_wide16/strata.exe` **64,559,104 B**, both `BUILD OK` from the clean `aed0711` tree. The campaign binary's byte size is identical to the pre-patch build, which is the evidence that the HC-Q6 revert is genuinely clean.
- Three live-tested launch profiles: `launch-qwen4-interactive.ps1` (Hybrid + patched MTP, fp16, 32K, `--suffix-draft 0`, `--vram-reserve-mib 768`), `launch-qwen4-longctx128k.ps1` (Hybrid + MTP + INT8 KV, 128K), `launch-qwen4-fleet12.ps1` (`q4_wide16`, Hybrid + INT8 KV, 8 or 12 slots). Each writes its own cfg, starts the control server, every flag appears exactly once, and the launcher sweeps its own engine on exit.
- `profiles/README.md` — flags, measured numbers, hardware, the three caveats, and rollback.

### Verified
- `SHA256SUMS.txt` (33 entries) matches every release artifact present on disk, including `strata-q4-lite-0.1.74-windows-x86_64-cuda-cuda13.tar.gz` = `11ed1b77…c708dd` and `strata-control-0.1.74-windows-x86_64.zip` = `969e1813…bff76f9`.
- `<BENCH_ROOT>/engine/strata.exe` is byte-identical to the archive member: **236,190,208 B**, SHA-256 `87f86389063049b389366ec0d80b038e5c95ce36265fac364828d2cde94eefe7`.
- `Documents/Strata` (33,088 files) and `C:\NInfer` (4,754 files): **0 files modified** after the session started; production `control/serve/server.py` never edited.
- `install.ps1` is the one entry **not verifiable offline** (the release asset was not downloaded; only the repo's own same-basename file exists) — reported as not verifiable, not corrupt.

### Rejected
- `--batch-mtp` in all launch profiles (measured burst regression + slot cost; see v0.8.0).
- `STRATA_HC_Q6` (parity fail + replicated task collapse; see below).
- 12 slots above 4K (12-lane prefills do not fit).

---

## [v0.8.0] — 2026-12-05 — Phase 3: interactive/128K + MTP, fleets, HC-Q6 rejection

**Git state:** `aed0711`, no source adoption in this phase.

### Added
- **6-turn interactive, Hybrid + patched MTP:** `4.679 ms/round` (worst 4.856), **213.7 tok/s** (worst 205.9), acceptance 0.927, warm TTFT 971 ms, 9,731 slots, 1,757 MiB free. That is −10.2 % ms/round / +11.2 % tok/s over Phase 2A's Hybrid-no-MTP (5.210 / 192.1) on the same transcript. `--suffix-draft 0` is the better default (same median, better worst case 4.856 vs 5.087, higher acceptance 0.927 vs 0.837).
- **64K and 128K with INT8 KV + patched MTP:** 128K = **122,748 occupied tokens (93.6 %)**, `4.667 ms/round` (true worst 4.795), **214.3 tok/s**, acceptance 1.000, warm TTFT 452 ms, 3,423 tok/s prefill, **5/5 needles**, 8,755 slots, 1,733 MiB free. 64K = 65,298 tokens, `4.647 / 215.2`, 5/5 needles, 8,755 slots.
- **Measured attribution control:** INT8 KV, no MTP, 128K = 9,887 slots, `7.394 ms/round`, 135.3 tok/s, 5/5 needles. The drafter buys **−36.9 %** at 128K even while residency drops 9,887 → 8,755.
- **Warm 8-agent × 4-turn fleet:** 173.2 aggregate tok/s (worst 167.7), 295.7 decode-only, 28.95 ms/batch, 8/8 lanes every turn, 699 MiB free.

### Changed
- Honest 128K residency statement adopted: **8,755 / 10,240 = 85.5 %**, not "full residency". The lever for full residency at 128K is the K/V, not the drafter (INT8 alone costs 353 slots there).

### Rejected
- **`STRATA_HC_Q6=1`** — two independent failures despite the best byte/error point: (1) `--deterministic` parity **FAIL** and MTP acceptance degrades (0.943→0.865; 0.971→0.846); (2) replicated per-task collapse — `long_edit_debug 3/3→0/3`, `json_strict_build 3/3→0/3`, `long_edit 3/6→0/6` — even though the pooled `delta/quality` score improved 105/120 → 115/120. The patch also shipped with a compile-blocking hunk-anchor defect (orphaned `gr_mid_q8_kernel` header/parameters), repaired before measurement. Reverted; no Q6 commit.
- **`--batch-mtp` on 4–12 slot, 256-token bursts** — armed cleanly, but `drafts accepted 0 of 0` on every lane; aggregate −10.9 / −20.3 / −31.8 % at 4K, and 299–1,448 expert slots consumed. The one 16K/12-slot cell where it "holds" only recovers a pathological base (84.3) to roughly the 8-slot level (232.2) and is still worse than base at 4/8 slots.

### Fixed
- `suite_longctx.summarise` reports its **minimum** `ms/round` as `ms_per_round_worst`; true worst recomputed for every long-context row (128K 4.795, 64K 4.871).
- An orphaned Phase 2B fleet process (`armD_fleet.py --slots 16 --ctx 16384`, parent dead, 14.9 GiB resident) was found holding the GPU at session start and terminated before any Phase 3 measurement.

### Docs
- `ESC-004-phase3-final.md` records the ship list, the carry-forward items, and the packaging audit.

---

## [v0.7.0] — 2026-12-05 — Phase 2B: Hybrid+MTP breakthrough, 128K closure, CICB falsified

**Git state:** `aed0711`; **no new source commit adopted** (neutral/regressing/rejected patches are not committed). Only tooling/artifacts and two patch-file repairs changed.

### Added
- **Arm B — the breakthrough:** Hybrid pack + patched MTP at **10,240/10,240 experts (0 evicted)**, VRAM free 1,047–1,095, per-token cost n=3 with non-overlapping ranges: prose **5.710 → 4.640 ms/tok (−18.7 %)**, code **5.676 → 3.829 (−32.5 %)**, agentic **5.755 → 4.662 (−19.0 %)**; `mtp_k4_ch` −46.2 % on code (tpr 3.46, accept 0.986). Parity: `--deterministic`, 64 tokens, **5/5 arms 3/3 identical**, `first_divergence = null`, drafts genuinely landed (24/29 at k2, 28/39 at k4_ch).
- **Arm E — 128K closed:** token-measured sizing (`llama-tokenize`; 3.7881 chars/token) yields **122,563 occupied tokens (93.5 %)**, 5/5 needles at every depth, 181.1 tok/s, `5.52 ms/round` (worst 5.54), warm TTFT 383 ms, 2,085 MiB free.
- **Arm D — 16-slot windows:** 4K 8/12/16 slots → 334.0 / 362.8 / 361.0 decode tok/s (+8.1 % 8→16), 16/16 admitted; 16K → 276.0 / 292.9 / 264.6, i.e. 16 slots regress. Re-run at reps=4: 264.8 median / 260.2 worst, 117 MiB free.
- Reproduce block for Arms A–E in `ESC-003-phase2b.md` §8.

### Changed
- **Phase 1's MTP verdict was reversed.** "MTP loses to lookup" was an eviction artifact plus the duplicate `--spec`; at full residency MTP is a 19–46 % per-token win.
- `--spec 1` recorded as **not run / impossible** on a native pack (`generate.cpp:6029` requires `T ≥ 2`), not silently relabelled.

### Rejected
- **Arm A — clean null:** `R1 STRATA_L2_PF=1` regresses +2.04 / +4.61 / +0.95 % (non-overlapping); head/hcfuse/grwide/grv3 within ±1.5 % and overlapping. All bitwise-parity 3/3. Re-measured with the drafter off (tpr 1.00): ±2.5 %, all overlapping.
- **Arm C — HC_Q4 rejected:** the shipped kernel had a divergent-warp-shuffle UB (`__shfl_xor_sync(0xffffffff, …)` inside `if ((lane & 1) == 0)`); pre-fix quality 0/72 and ids diverging at position 0. Post-fix +320 MiB / +300 slots, speed within noise, quality 60/72 vs 63/72 with `agentic_stock_value` 3/3→0/3. The +300-slot mechanism is reusable; the 4-bit weights are not.
- **Arm D — CICB decode-tax falsified:** decoder ratio base 0.171 → `WINDOWS=1` 0.151 → `WINDOWS=2` 0.135 (worse, non-overlapping). GDN parity 12/12; the real win is B's prefill 3,040 → 2,402 ms (−21 %).

### Fixed
- `verify-zero-sync-or-graph.patch` hunk counts were corrupt (`-1769,9` / `-3294,6` for 6- and 8-line hunks); repaired on disk.
- `sm89-hc-q4.patch` warp-shuffle UB repaired; `cicb-engine.patch` requires `-p3` (documented).
- `r-008-hc-q4-review.md` is a complete **3,789-byte, 20-line (19 newlines)** Glyph Cluster read-only static audit that verified Q4_1 layout/indexing and flagged loader error-path cleanup; it missed the divergent warp-shuffle UB, which empirical `--deterministic` parity and `delta/quality.py` caught at runtime. (The earlier "44-byte stub" note was stale.)

### Docs
- `ARM-B-RESULT.md`, `ARM-C-RESULT.md`, `ARM-D-TAX-RESULT.md`, `ARM-E-RESULT.md`; `r-009-phase2b-review.md` verifies C1–C3, C5, C7 and holds C4b/C6/C8 with caveats.

---

## [v0.6.0] — 2026-12-05 — Phase 2A: quality gates closed, IQ1_M priced, 64K closed

**Git state:** `aed0711`; no source change.

### Added
- **Hybrid quality gate CLOSED:** `delta/quality.py`, 24 tasks × n=5 = 120 trials/pack: **105/120 vs 105/120**, paired exact McNemar **p = 1.0000** (A better 1, B better 1, both solid 20, both fail 2). `suite_intelligence`, 16 tasks × n=3 = 48: **35/48 vs 30/48**, published p = 1.0000.
- **The −21 % signal reproduces with only the expert material varied:** prose `7.39 → 5.89 ms/round (−20.3 %)`, agentic `8.30 → 5.84 (−29.7 %)`, code `10.23 → 8.23 (−19.6 %)`, non-overlapping, 10,240 slots every row. 8-slot: 4K 156.3 → 173.1 agg (+10.7 %); 16K 338.4 → 360.5 (+6.5 %).
- **Full UD-IQ1_M priced:** 46,620-token zero-duplicate corpus, `-c 512 --chunks 64` = 32,768 scored tokens, paired per chunk — IQ2_S **10.7061** vs IQ1_M **11.1342**, Δ **+0.039208 nats = +4.00 % PPL**, se 0.006408, **z = +6.118**.
- **64K long-context closed:** IQ2_S 4.88/4.97/5.09/5.19 ms/round, Hybrid 4.72/4.56/4.83/4.90, 5/5 needles at every depth; 4K→64K is +3.6–6.5 % for 16× context.
- **6-turn interactive:** Hybrid 5.21 ms/round / 192.1 tok/s vs IQ2_S 6.38 / 156.8 vs Inkling SQ-10 16.52 / 60.5 (0 % cache reuse; warm TTFT 2,549 ms > cold 1,236 ms); Bonsai 0/3 clean.

### Changed
- The 128K failure is a **suite sizing bug**, not a model limit: `CHARS_PER_TOKEN = 3.9` overshot to ~134,292 tokens against a 131,072 window (the engine never truncates).

### Rejected
- `STRATA_SPEC_COST` — structurally inert without `--mtp` (prose −0.09 %, code +0.59 %, overlapping); harmful with MTP (prose +11.3 %, acceptance 1.00→0.68, n=2 direction only).
- Bonsai 2.5 for long context / interactive — hard **4,396-token** ceiling; crash at 4,800 with `cudaErrorCooperativeLaunchTooLarge` (`bf16_gdn_gating_proj_kernels.cu:325`). Its 3/16 intelligence score is **not** a capability measurement (engine crash + quoted-fence extraction bug; `py_debug_offbyone` regrades to PASS 4/4).

### Fixed
- `ws1c` env forwarding verified (0 arming lines base, 4 parallel); the 8-slot negative is real, not a harness failure.
- **Intel discordance narrative corrected:** raw rows give A (IQ2_S) better 3, Hybrid better 0, both fail 3 → **exact McNemar p = 0.25**, not the published "A 3, B 2 → p = 1.0". Direction and non-significance unchanged.

### Docs
- `ESC-002-phase2a.md`; `ppl-corpus-40k.json`; `r-005-phase2a-review.md` (P2/P4/P5/P7/P9/P10 verified; P1/P3/P6/P8 with caveats).

---

## [v0.5.0] — 2026-12-05 — Parallel architecture and harness wave (Workers 2–7, 9–10)

**Git state:** `aed0711`; **no runtime adoption** — all entries here are `[BLUEPRINT ONLY]` unless stated.

### Added
- **Worker 2 (decode anatomy):** the round at 100 % residency is **5.883 ms** (96 tokens / 564.8 ms, tpr 1.00), not 7–9.6 ms; the window graph is already captured (`verify.cpp:3829`); realistic ceiling **~1.8×** (3.3–4.1 ms); residual is per-GEMV achieved bandwidth plus HC epilogue.
- **Worker 3 (CICB):** piecewise GDN/QSA/PLE resume proof with seven invariants; the two real parity breaks are KVA declining continuation reads at `pos0 != 0` and the CPU prefill share flipping between pieces. Patches additive/inert when unset.
- **Worker 4 (quant + PLE):** `iq2-down-proj.patch` (down types 16/17/22 in `STRATA_D_FMTS`, three macro tokens; unlocks full UD-IQ1_M at 7.891 GiB); FNT4 no-go (BF16 encoder, cascading capture, 2.03 bpw vs IQ1_M 1.75); PLE **B3** (prices a 10.67 GiB arena the `--mmap-experts` run never fills; refuses RAM residency; tree note 845 → 132 ms) and **B4** (hardcoded `PAGE = 4096` fails on 8K/16K-sector volumes).
- **Worker 6 (sm_89 kernels):** down 16/17/22 hit the 50 %-lane fallback; LDS sub-16 correct for 18/21; `sm89-dense-head` acts only at `ncols == 1`; `sm89-down-512` carries multi-entry regression risk.
- **Worker 7 (HC fusion):** live HC path is Q8_0 (`STRATA_HC_Q8=1`, 0.34 GiB), not 640 MiB BF16; RMSNorm already fused into `gr_down_q8_fast_kernel`; HC streams at **94.6 % of 460 GB/s** (356,515,840 B in 0.819 ms = 435 GB/s). The fusion patch is capture-safe but its `!prof_on_` gate makes the proposed profiled A/B impossible.
- **Worker 10 (HC precision):** Pareto knee **Q6_0** (26 B/32, −23.5 %, 80 MiB, 6.32× weight-level / ~4.0× end-to-end); only point inside ~3× is **Q7_0×Q7_0** (−11.8 %, 50 MiB, 2.85×). Two patch bugs caught pre-GPU (unaligned 26 B over-read; divergent `__shfl_sync` under `lane < 8`).

### Changed
- **Worker 9's Σz⁴ error corrected:** the "per-32-block kurtosis 9–177" is the **uncorrected fourth-moment sum**; the unbiased kurtosis is **3.69 (p50 3.20)**, essentially Gaussian. The Q4_1 cliff is ordinary 17-level rounding spread evenly over every block; no outlier-peeling/row-gating/adaptive scheme recovers it. Q4_1 = **21.5× Q8_0**.
- Harness controls formalized: `gpulock.py` (one GPU workload), `harness2.py` (tpr/acceptance/ms-round/worst-case/VRAM-free; refuses a foreign engine), n ≥ 3 scripts.

### Fixed
- `r-008-hc-q4-review.md` is a complete 3,789-byte static audit (not the "44-byte stub" earlier notes claimed); `r-010-hc-q6-review.md` never landed, so the Q6 patch was self-audited and that audit is labelled as one. The `r-011-phase3` request lives in `swarm/reviews/queue/` (10,202 B); its verdict was delivered inline, not archived to `done/`.

### Docs
- `DECODE-ANATOMY.md`, `CICB-BLUEPRINT.md`, `QUANT-AND-PLE.md`, `SM89-KERNELS-BLUEPRINT.md`, `HC-FUSION-BLUEPRINT.md`, `HC-Q4-BLUEPRINT.md`, `HC-PRECISION-BLUEPRINT.md`; reviews `r-003-patches` … `r-008`.

---

## [v0.4.0] — 2026-12-04 — Phase 1: `aed0711` MTP fix, Hybrid signal, 34-stage decode anatomy

**Git state:** base `119f81f` → campaign commit **`aed0711`** (2026-12-04 23:53:18 −0600, `engine/src/core/mtp.cpp`, +25 lines). This is the only source commit of the campaign.

### Added
- **MTP drafter sidecar cut (`aed0711`):** drops dead `token_embd.weight` + `output.weight` copies (540,344,320 B each = 1,030.6 MiB); drafter **1,933 → 902 MiB**, **1,031 MiB freed**, **+966 slots (7,897 → 8,863)** at matched cache. Parity: patched vs unpatched token-identical **3/3** at `cache=auto` and `cache=7000`; acceptance 0.8163 both arms; ms/round 11.50 → 11.48.
- **Hybrid pack signal:** same prompt/flags, only expert material varied — IQ2_S 7.25 ms/round / 140.1 tok/s / 9,695 slots / 10.10 GiB vs Hybrid **5.72 / 174.8 / 10,240 / 9.02 GiB**, i.e. **−21.1 %** on undraftable prose. Quality gate owed at this point.
- **34-stage decode anatomy:** `STRATA_VERIFY_PROFILE` (34 CUDA-event stages/layer), T=1, 100 % residency, n=2 — GPU stage total **6.635 ms/round**, floor 4.65 ms at 1.99 GiB / 460 GB/s = **1.43×**. Dense 25.8 %, MoE+expert 27.2 %, HC **19.7 % (1.307 ms)**, head 9.6 %, QSA 7.3 %, GDN 5.0 %, other 5.4 %.
- Width sweep (n=2) and PLE-mode sweep; Windows-gated flag stack; `ws2e` parity.

### Changed
- **Premise corrections:** CUDA window graphs are already captured; `--spec 0` is refused on native packs; plain greedy decode is not bit-stable without `--deterministic`.
- **The PPL gate is under-powered:** corpus 15,944 tokens; `--chunks 32` requests 16,384 and silently scores less; `-c ≥ 1024` wraps and degenerates to ~1.012. IQ1_M sign is unstable (−1.77 / +0.99 / +4.25 %) with |z| < 1.3.

### Rejected
- 9 Windows-gated flags + `GDN_TC`/`GDN_CONVL2` + `ATTN_V3` + `DEVICE_HITS` + `SMALL_UNR` + `ASYNC_LAUNCH` — all within base's 1.047 spread single-stream; 8-slot 41.1 → 42.4, overlapping.
- PLE SSD I/O as a decode lever — `mmap`/`ram` remove 100 % of the reported 128.7 ms blocked time and change ms/round by **0.03 ms**.
- (Provisional) MTP vs lookup-only — **later falsified in v0.7.0** as an eviction + `--spec` artifact.

### Fixed
- **Duplicate `--spec` confound:** the commands appended `--spec 4` after the profile's `--spec {1,2,3}`; the parser takes the last one (`generate.cpp:4210`), so the "width sweep" was not a sweep. The harness now asserts `spec_count == 1`.

### Docs
- `swarm/phase1/NOTES-phase1.md`; `ESC-001-phase1.md`; `r-003-phase1-review.md` (C1/C3/C7 verified; C2/C4/C5/C6 caveated; C8 disputed on measurement validity).

---

## [v0.3.0] — 2026-12-04 — WDDM correction, reserve floor, and the Measurement Law

**Git state:** base `119f81f`; no campaign commit yet.

### Added
- **WDDM reserve defect traced:** `generate.cpp:4167` marks an explicit `--vram-reserve-mib 0` as `given`; `low_vram_rules.hpp:71-80` returns 0 instead of the 1280 MiB floor `kWddmFloor16GPlusMib`. Loads can end at 0 MiB free and the driver can page.
- **Reserve sweep:** 0 → 10,240 slots, 66–282 MiB free, med 174.6 tok/s (tpr 1.13); 768 → 9,356 slots, 734–1,124 MiB free, med **213.3** (tpr 2.02); 1280 → 8,722 slots, 1,272–1,400 MiB free, med 141.5 (tpr 1.15). Headroom is a **floor** effect (400 ≈ 1,400 MiB); 1,280 costs ~1,500 slots for no gain. Adopted reserve: **768**.
- **Measurement Law:** `decode_tok_s = tokens_per_round / (ms_per_round / 1000)`. Proof run: r768 rep0 tpr 2.04 → 214.4 tok/s at 9.528 ms/round; r768 rep1 tpr 1.00 → **108.3 tok/s at 9.434 ms/round** (2.2× vs 1.16×).
- **Clean re-baseline:** with the floor active, decode is flat across 2K–32K occupied context (3.65–4.67 ms/token, one 8K per-prompt outlier); the 16K 60.6 tok/s figure is withdrawn.
- **Prefix-cache correction:** `prompt_n` = fresh read, `cache_n` = reused prefix; an 8-turn ~3,374-token conversation resumes having read **21 tokens**, TTFT 1,228 → 55–81 ms (**15–23×**).

### Changed
- **Contention failure recorded:** six queued experiments + seven agents, 0.7 GB free RAM, a 533 s 2-client burst, 36 tok/s prefill, a fake "658 tok/s → HTTP costs 4×" claim. Clean re-test: direct 2,030/2,326 vs HTTP 2,440/2,151 (2,698 with `--prompt-cache 0`) — **no penalty**.
- **"0 MiB free causes the collapse" narrowed** to a correlation + a reliability hazard; bimodality documented (`C_int8_9800 = [244.5, 224.9, 193.3, 48.0, 45.4]`).
- **"152 vs 327 entirely acceptance" narrowed:** largely acceptance, but the runs also differed in slots, headroom, prompt and generated length, and round cost moved the opposite way.

### Fixed
- Artifact-naming defect: `ctxsweep-repro327_ctx8192.txt` is a **124.69 tok/s** run, not 327; the real 327 case is `clean-full_0-0.txt`.
- Reviewer false positive: `CONFIG-AUDIT.md` was reported missing because of a mangled queue path; the file exists. Review queue entries now use absolute paths.

### Docs
- `CORRECTION-WDDM.md`, `RESERVE-SWEEP.md`, `REBASELINE.md`, `MEASUREMENT-LAW.md`, `AGENTIC-CACHE.md`, `CONTENTION-FAILURE.md`, `CMP3-RESULT.md`; `ADJUDICATION.md`, `ADJUDICATION-r002.md`; `r-001`, `r-002`.

---

## [v0.2.0] — 2026-12-04 — Stock baseline, full residency, and the CPU-pool bottleneck

**Git state:** base `119f81f`; pre-swarm experiments.

### Added
- **Bottleneck identified:** `--stats` at 1 slot / 8K / fp16 — 26.29 ms/token wall, **CPU expert pool 11.34 ms/token over 40 layers (43 %)**, pool drain 10.08 ms/token, `pool multi` 10.02 ms/round at 1.2 GB/s, cache hits **30,230 / 31,187 = 0.9693**. Each ~3 % miss is a 1.2 MB IQ2_S dot product on the CPU.
- **Full residency removes it:** 10,240 experts resident → **pool 0.000 ms/token**, decode **118.6 → 152.0 tok/s (+28.1 %, n=4**, min 146.7, max 157.3).
- **Multi-slot matrix:** auto fp16 190.1 agg; auto int8 **215.7 / 211.8 (+13.5 %)**; filled fp16 31.4; filled int8 91.0. Conclusion: auto residency + INT8 KV, never filled residency + 8 slots.
- **INT8 KV first gate:** 8/8 vs fp16 8/8; mean LCP 14.25 (median 9.5); divergence generally after the checked answer. Later downgraded to "no detected regression on this suite".
- **Discarded with evidence:** `STRATA_QFUSE` neutral on sm_89; prefix sharing already present (`cache_n` 979–1,295); `STRATA_EXPERT_NIBBLE` is 1.47× larger than IQ2_S and fits 7,246 not 10,240 experts.

### Changed
- The campaign's headline moves from "152 tok/s" to "152 tok/s at full residency, with a 0-MiB caveat and a tail risk"; the safer variant `--expert-cache 9900 --vram-reserve-mib 384` measured 151.0 mean / 147.7 worst.
- Slot-sizing behavior documented: `--expert-cache 9900` and `10240` are the **same** configuration (the sizer budgets with the largest blob and spends it on the 10.7 %-smaller mean blob).

### Fixed
- Byte accounting: the true expert set is **10.671875 GiB / 1,119,027.2 B mean**, not 10.23 GiB / 1,073,152 B (the latter is only L0–23). Retired from every budget.

### Docs
- `CAMPAIGN.md` §1–§4; `CONFIG-AUDIT.md`; `LOG.md`.

---

## [v0.1.0] — 2026-12-04 — Stock acquisition and metadata audit

**Git state:** upstream base `119f81f`; no campaign commit.

### Added
- `Qwen4-35B-A3B-UD-IQ2_S` shards acquired (14,020,075,616 B + 11,520,258,240 B; file mtimes 13:15 / 13:17).
- Native pack extracted at 13:24–13:25: `trunk40.gguf` 13,533,289,600 B; `dense.bin` 809,652,736 B; `native_experts.txt` (40 layers × 256 experts).
- Metadata audit: `q4_lite` geometry (`n_embd 2048`, 40 layers, 256 experts, top-8, `n_ff 512`), expert blob sizes and formats, LM head 349,634,560 B (Q5_K), active weight traffic 1,517,376,000 B/token.
- Build baseline against shipped 0.1.74: **identical greedy output**, decode **+4.1 %**.
- Build reproducibility: `build_q4.bat` with the two documented blockers (SDK `rc.exe`/`mt.exe` path; `/Zc:preprocessor` on both CXX and CUDA flags).

### Verified
- Production installs untouched: app 0.2.24 / engine 0.1.72; shipped reference engine (`<BENCH_ROOT>/engine/strata.exe`, 236,190,208 B, SHA-256 `87f86389…eefe7`) never modified.

---

## Version-to-evidence map

| Version | Date | Git state | Primary milestones |
|---|---|---|---|
| v0.1.0 | 2026-12-04 | `119f81f` | stock acquisition, pack extraction, metadata audit, build baseline |
| v0.2.0 | 2026-12-04 | `119f81f` | CPU-pool bottleneck, full residency +28 %, multi-slot matrix, INT8 KV gate |
| v0.3.0 | 2026-12-04 | `119f81f` | WDDM defect, 768 MiB floor, Measurement Law, clean re-baseline, prefix-cache correction |
| v0.4.0 | 2026-12-04 | **`aed0711`** | MTP sidecar cut, Hybrid −21 % signal, 34-stage anatomy, Phase 1 negatives |
| v0.5.0 | 2026-12-05 | `aed0711` | Workers 2–7, 9–10 blueprints; Σz⁴ correction; harness controls |
| v0.6.0 | 2026-12-05 | `aed0711` | Phase 2A: quality gate closed, IQ1_M +4.00 % (z=6.12), 64K, 128K suite bug |
| v0.7.0 | 2026-12-05 | `aed0711` | Phase 2B: Hybrid+MTP breakthrough, 128K closed, Arm A/C/D rejections |
| v0.8.0 | 2026-12-05 | `aed0711` | Phase 3: interactive/128K + MTP, fleet, `--batch-mtp` and HC-Q6 rejected |
| v0.9.0 | 2026-12-05 | `aed0711` | packaging, profiles, SHA-256 integrity audit |
| v1.0.0 | 2026-12-05 | `aed0711` | publication record (this document set) |

# Qwen4-35B-A3B UD-IQ2_S Ada Optimization — Evidence Index

Machine-readable primary evidence for every headline claim and negative result in the
campaign record. All paths are relative to `results/`. Every file is a copy of a primary
artifact produced by the engine, harness, or reviewer; nothing here was re-typed.

**169 archived evidence files · 3.12 MiB · 168 verbatim · 1 sanitized · 139/139 JSON parse PASS** (plus this `INDEX.md`, `MANIFEST.json`, and `SHA256SUMS.txt`).

Target: `Qwen4-35B-A3B-UD-IQ2_S` on an RTX 4090 Laptop (16,376 MiB, sm_89, Windows 11, CUDA 13.4).
Engine: strata 0.1.74 campaign build `aed0711` / shipped reference 0.1.74.

---

## Stock baseline, WDDM, cache, contention, parity

The shipped 0.1.74 baseline and the corrections that reframed the campaign.

### Stock launch & capacity

- **Engine 0.1.74 build/config self-report; 16 sm_89 default speed switches; memory guard; slot sizing**
  - [`stock/engine-info.json`](stock/engine-info.json)
- **Probed engine defaults used as the stock launch baseline**
  - [`stock/defaults-probe.json`](stock/defaults-probe.json)
- **VRAM/capacity map: expert slots vs KV vs context on 16 GiB**
  - [`stock/capacity-map.json`](stock/capacity-map.json)
- **Physical slot probe: engine `batch_slots` (max 8) vs queued HTTP requests**
  - [`stock/slot-probe.json`](stock/slot-probe.json)
- **chars/token calibration (real ratio 3.7881) used for prompt sizing**
  - [`stock/chars-per-token.json`](stock/chars-per-token.json)
- **Metric definitions/schema (ms/round, tpr, acceptance, vfree) used campaign-wide**
  - [`stock/metrics-schema.json`](stock/metrics-schema.json)

### Stock decode / VRAM / RAM baselines

- **Stock main decode/slot sweep (single-stream and multi-slot baselines)**
  - [`stock/main-sweep.json`](stock/main-sweep.json)
- **VRAM accounting baselines (two runs) at stock launch**
  - [`stock/vram-baseline.json`](stock/vram-baseline.json) · [`stock/vram-baseline2.json`](stock/vram-baseline2.json)
- **Host RAM accounting for the pinned expert arena (10.67 GiB requirement)**
  - [`stock/ram-accounting.json`](stock/ram-accounting.json) · [`stock/acct-baseline.txt`](stock/acct-baseline.txt) · [`stock/acct-vram-elastic.txt`](stock/acct-vram-elastic.txt)
- **Expert placement RAM traces (mmap vs pinned arena)**
  - [`stock/ram-mmap.txt`](stock/ram-mmap.txt) · [`stock/ram-arena.txt`](stock/ram-arena.txt)
- **Full 10,240-slot residency verification (two independent runs)**
  - [`stock/final-residency.json`](stock/final-residency.json) · [`stock/verify-full-residency.json`](stock/verify-full-residency.json)
- **Residency sweep across slot counts, and long-context eviction behaviour**
  - [`stock/residency-sweep.json`](stock/residency-sweep.json) · [`stock/long-context-residency.json`](stock/long-context-residency.json)
- **INT8 vs fp16 KV quality probe (8/8 vs 8/8 task accuracy; divergence at 14.2 tokens)**
  - [`stock/kv-quality.json`](stock/kv-quality.json)
- **Sustained-run stability and HTTP queue plateau**
  - [`stock/sustained.json`](stock/sustained.json) · [`stock/queue-plateau.json`](stock/queue-plateau.json)
- **Drafter/state sharing and MTP-under-concurrency**
  - [`stock/sharing-experiment.json`](stock/sharing-experiment.json) · [`stock/mtp-concurrency.json`](stock/mtp-concurrency.json)
- **Stock quality probes (IQ2_S task-accuracy baseline)**
  - [`stock/quality-probes-iq2s.json`](stock/quality-probes-iq2s.json)
- **Clean A/B build + arena-vs-mmap + fused-IQ2_S comparisons**
  - [`stock/clean-ab.json`](stock/clean-ab.json) · [`stock/ab-build-baseline.json`](stock/ab-build-baseline.json) · [`stock/ab-arena-mmap.json`](stock/ab-arena-mmap.json) · [`stock/ab-fused-iq2s.json`](stock/ab-fused-iq2s.json)
- **Final consolidated stock run rows**
  - [`stock/final-runs.json`](stock/final-runs.json)

### WDDM reserve-0 mechanism (the corrected root cause)

- **`--vram-reserve-mib 0` bypasses the 1280 MiB WDDM floor; effect on VRAM-free and tok/s**
  - [`stock/pi-wddm.json`](stock/pi-wddm.json)
- **Re-baseline without `--vram-reserve-mib 0` (the correction)**
  - [`stock/pi-rebaseline.json`](stock/pi-rebaseline.json)
- **Mechanism test record for the CPU-pool decode bottleneck**
  - [`stock/mechanism.json`](stock/mechanism.json)
- **Optimisation-notebook / honest-baseline / preliminary 3-way stock runs**
  - [`stock/pi-opt.json`](stock/pi-opt.json) · [`stock/pi-honest.json`](stock/pi-honest.json) · [`stock/pi-cmp3.json`](stock/pi-cmp3.json)
- **PLE streaming experiment (direct/mmap/ram): PLE hidden behind compute**
  - [`stock/pi-ple-experiment.json`](stock/pi-ple-experiment.json) · [`stock/pi-pflim.json`](stock/pi-pflim.json) · [`stock/pi-pfpath.json`](stock/pi-pfpath.json)
- **Agentic drafting / aggregate / conversation-cache reuse runs**
  - [`stock/pi-agentic.json`](stock/pi-agentic.json) · [`stock/pi-aggregate.json`](stock/pi-aggregate.json) · [`stock/pi-cacheagent.json`](stock/pi-cacheagent.json)
- **Stock per-stage timeline profile (launch/sync accounting)**
  - [`stock/timeline-baseline.txt`](stock/timeline-baseline.txt)

### 16K decode collapse & contention artifact

- **16K occupied context decode collapse at 100% residency, pool 0.00 — attention/indexer cost, not eviction (alpha length scaling)**
  - [`stock/len-scaling.json`](stock/len-scaling.json)
- **Clean re-test disproving the 4x HTTP prefill penalty (658 tok/s was contention)**
  - [`stock/h2-verify.json`](stock/h2-verify.json)
- **Prefill path check (direct vs HTTP vs --prompt-cache 0): 8K prefill ~2.0-2.7K tok/s, TTFT ~3.0-3.9 s**
  - [`stock/h2-prefill-check.json`](stock/h2-prefill-check.json)

### Reference parity gate (llama.cpp) and differential parity

- **llama.cpp PPL 4.4491 on the fixed stock corpus (reference parity)**
  - [`stock/parity-summary.json`](stock/parity-summary.json) · [`stock/parity-llama.txt`](stock/parity-llama.txt) · [`stock/parity-strata.txt`](stock/parity-strata.txt)
- **Differential parity gate: 5 profiles x 5 prompts, 64 tokens, float32 logits vs libllama — all PASS**
  - [`stock/parity-run.json`](stock/parity-run.json)
- **Parity methodology pilot and tokenizer equivalence check**
  - [`stock/pilot-parity.json`](stock/pilot-parity.json) · [`stock/tokenizer-check.json`](stock/tokenizer-check.json)
- **Delta parity/quality human-readable summary**
  - [`stock/SUMMARY.md`](stock/SUMMARY.md)
- **Delta quality probes (fp16 filled / int8 auto) and long-context NIAH run**
  - [`stock/quality-qwen4-delta-fp16-filled-1796443844.json`](stock/quality-qwen4-delta-fp16-filled-1796443844.json) · [`stock/quality-qwen4-delta-int8-auto-1796444193.json`](stock/quality-qwen4-delta-int8-auto-1796444193.json) · [`stock/longctx-1796443353.json`](stock/longctx-1796443353.json)
- **Quality harness self-test (mock grader path)**
  - [`stock/mock-quality.json`](stock/mock-quality.json)

### Expert representation (zeta): capacity lever and its gate

- **True expert set 10.672 GiB, mean blob 1,119,027 B (accounting correction)**
  - [`stock/accounting.json`](stock/accounting.json)
- **Per-tensor RMS error of the hybrid pack displacement (42-56% gate/up vs IQ2_S)**
  - [`stock/tensor_rmse.json`](stock/tensor_rmse.json)
- **Hybrid pack manifests: BF16 compatibility + conversions**
  - [`stock/compat-bf16.json`](stock/compat-bf16.json) · [`stock/conversions.json`](stock/conversions.json)
- **Zeta PPL runs (hybrid density, IQ1_M, IQ2_S) and status**
  - [`stock/ppl-summary.json`](stock/ppl-summary.json) · [`stock/ppl-IQ1_M.txt`](stock/ppl-IQ1_M.txt) · [`stock/ppl-IQ2_S.txt`](stock/ppl-IQ2_S.txt) · [`stock/ppl-status.txt`](stock/ppl-status.txt)

---

## Phase 1 — MTP drafter, VRAM, decode anatomy

### Headline results

- **MTP drafter patch: parity closed, token-identical 3/3, +966 slots, 1,031 MiB freed**
  - [`phase1/ws2a-mtp.json`](phase1/ws2a-mtp.json) · [`phase1/ws2d-det.json`](phase1/ws2d-det.json) · [`phase1/ws2e-parity.json`](phase1/ws2e-parity.json)
- **Width audit: MTP loses to lookup on prose/code/copy (ms/round roughly doubles)**
  - [`phase1/ws2b-width.json`](phase1/ws2b-width.json) · [`phase1/ws2c-attr.json`](phase1/ws2c-attr.json)
- **Hybrid pack reaches full 10,240 residency; -21% ms/round on undraftable prose**
  - [`phase1/hyb.json`](phase1/hyb.json)
- **Verify width is the real cost lever: T1..T4 = 6.05-8.99 ms/round, ~0.75 ms/extra row**
  - [`phase1/ws1b-width.json`](phase1/ws1b-width.json)
- **Decode anatomy at T=1: per-phase ms (dense/MoE/HC/head/QSA/GDN); measured/floor 1.78–2.01× on byte-exact 1.517 GB/tok (earlier 1.99 GiB denominator gave 1.43×; see RESULTS.md §3.2)**
  - [`phase1/p1-profile.json`](phase1/p1-profile.json)

### Negative results (parity-clean, do not re-run)

- **9 Windows-gated CUDA switches + GDN_TC/CONVL2 + ATTN_V3 + SMALL_UNR + ASYNC_LAUNCH — clean null**
  - [`phase1/ws1-single.json`](phase1/ws1-single.json)
- **8-slot aggregate env-forwarding check — real negative (41.1 vs 42.4 tok/s)**
  - [`phase1/ws1c-agg.json`](phase1/ws1c-agg.json)
- **PLE I/O elimination changes ms/round by 0.03 ms — not a decode lever**
  - [`phase1/ple.json`](phase1/ple.json)
- **8K prefill: 3,355 tok/s; GDN_TC +2.1% inside noise**
  - [`phase1/prefill8k.json`](phase1/prefill8k.json)
- **PPL window sweep: delta sign flips, |z|<1.3 — corpus underpowered at 15,944 tokens**
  - [`phase1/ppl2-summary.json`](phase1/ppl2-summary.json) · [`phase1/ppl3-window.json`](phase1/ppl3-window.json)

### MTP drafter / lookup supporting evidence (eta)

- **Baseline spec sweep, drafter VRAM cost, acceptance surface**
  - [`phase1/baseline.json`](phase1/baseline.json) · [`phase1/vram.json`](phase1/vram.json) · [`phase1/surface.json`](phase1/surface.json)
- **Lookup-chain tuning (+58% copy accelerator; MTP+chain2 6.6% slower than lookup-only)**
  - [`phase1/lookup.json`](phase1/lookup.json) · [`phase1/workload.json`](phase1/workload.json)
- **Drafter sharing across slots; finalist sweep logs**
  - [`phase1/sharing.json`](phase1/sharing.json) · [`phase1/finalists.json`](phase1/finalists.json) · [`phase1/residency.out`](phase1/residency.out) · [`phase1/pipeline.out`](phase1/pipeline.out)

---

## Phase 2A — quality, 40K PPL, 3-way

### Headline results

- **Hybrid quality-neutral: 105/120 vs 105/120, paired McNemar p=1.0000**
  - [`phase2a/quality-iq2s-n5.json`](phase2a/quality-iq2s-n5.json) · [`phase2a/quality-hybrid-n5.json`](phase2a/quality-hybrid-n5.json) · [`phase2a/quality-iq2s-r0.json`](phase2a/quality-iq2s-r0.json) · [`phase2a/quality-hybrid-r0.json`](phase2a/quality-hybrid-r0.json)
- **40K PPL: IQ1_M +4.00% PPL, z=+6.12 over 32,768 scored tokens — decisive**
  - [`phase2a/ppl40k-summary.json`](phase2a/ppl40k-summary.json) · [`phase2a/ppl-corpus-40k.json`](phase2a/ppl-corpus-40k.json) · [`phase2a/ppl40k-IQ2_S-r0.txt`](phase2a/ppl40k-IQ2_S-r0.txt) · [`phase2a/ppl40k-IQ1_M-r0.txt`](phase2a/ppl40k-IQ1_M-r0.txt)
- **Speed: Hybrid -20.3/-29.7/-19.6% ms/round; 8-slot +10.7% @4K / +6.5% @16K**
  - [`phase2a/h2h-summary.json`](phase2a/h2h-summary.json) · [`phase2a/h2h-single.json`](phase2a/h2h-single.json)
- **3-way interactive: Qwen4 Hybrid 3.2x faster than Inkling in a real conversation; Bonsai 0/3**
  - [`phase2a/interactive-4way.json`](phase2a/interactive-4way.json)
- **3-way intelligence (fair re-grade): IQ2_S 12 / Hybrid 10 / Inkling 11 / Bonsai excluded**
  - [`phase2a/intelligence-qwen4-iq2s-hybrid-n3.json`](phase2a/intelligence-qwen4-iq2s-hybrid-n3.json) · [`phase2a/intelligence-inkling-bonsai.json`](phase2a/intelligence-inkling-bonsai.json) · [`phase2a/intelligence-qwen4-iq2s-hybrid.json`](phase2a/intelligence-qwen4-iq2s-hybrid.json) · [`phase2a/intelligence-fair-regrade.json`](phase2a/intelligence-fair-regrade.json)
- **Long context 4K..64K flat (+3.8% for 16x context), 5/5 needles; 128K is a suite sizing bug**
  - [`phase2a/longctx-qwen4-4k-128k.json`](phase2a/longctx-qwen4-4k-128k.json)

### Negative results

- **STRATA_SPEC_COST: -0.09%/+0.59%, structurally inert without --mtp — reject**
  - [`phase2a/spec-cost-summary.json`](phase2a/spec-cost-summary.json)
- **Bonsai operational disqualification: serves 4,396 tokens, crashes at 4,800 (hard ~4.7K ceiling)**
  - [`phase2a/bonsai-prompt-limit.json`](phase2a/bonsai-prompt-limit.json)

---

## Phase 2B — Arms A-E, 128K

### Headline results

- **Arm B (breakthrough): Hybrid+MTP mtp_k2 -18.7/-32.5/-19.0% per token, 0 experts evicted, parity 3/3**
  - [`phase2b/armB-summary.json`](phase2b/armB-summary.json) · [`phase2b/armB-summary.analysis.json`](phase2b/armB-summary.analysis.json) · [`phase2b/armB-parity.json`](phase2b/armB-parity.json) · [`phase2b/armB.log`](phase2b/armB.log) · [`phase2b/bpar-base-r0.txt`](phase2b/bpar-base-r0.txt) · [`phase2b/bpar-mtp_k2-r0.txt`](phase2b/bpar-mtp_k2-r0.txt) · [`phase2b/bpar-mtp_k4_ch-r0.txt`](phase2b/bpar-mtp_k4_ch-r0.txt)
- **Arm B probe runs and the --suffix-draft 0 stability probe**
  - [`phase2b/armB-probe-summary.json`](phase2b/armB-probe-summary.json) · [`phase2b/armB-probe2-summary.json`](phase2b/armB-probe2-summary.json) · [`phase2b/armA-suffix-off-probe-summary.json`](phase2b/armA-suffix-off-probe-summary.json)
- **Arm E: 128K reached — 122,563 tokens, 5/5 needles, 181.1 tok/s, 5.52 ms/round**
  - [`phase2b/longctx-128k.json`](phase2b/longctx-128k.json) · [`phase2b/longctx-calibration.json`](phase2b/longctx-calibration.json)

### Negative results

- **Arm A (bitwise kernel/prefetch stack): clean null, all arms parity 3/3; R1 regresses**
  - [`phase2b/armA-summary.json`](phase2b/armA-summary.json) · [`phase2b/armA-nolookup2-summary.json`](phase2b/armA-nolookup2-summary.json) · [`phase2b/armA-headconf-summary.json`](phase2b/armA-headconf-summary.json) · [`phase2b/armA-parity-hybrid.json`](phase2b/armA-parity-hybrid.json) · [`phase2b/armA-smoke-summary.json`](phase2b/armA-smoke-summary.json)
- **Arm C (HC_Q4): +300 slots but 60/72 vs 63/72; agentic_stock_value 3/3 -> 0/3 collapse — reject**
  - [`phase2b/armC-summary.json`](phase2b/armC-summary.json) · [`phase2b/armC-quality.json`](phase2b/armC-quality.json) · [`phase2b/armC-probe-summary.json`](phase2b/armC-probe-summary.json) · [`phase2b/hcq4-on-quality.json`](phase2b/hcq4-on-quality.json) · [`phase2b/hcq4-off-quality.json`](phase2b/hcq4-off-quality.json)
- **Arm D (CICB decode tax): 0.171 -> 0.151/0.135 — tax NOT removed; prefill -21%; parity 12/12**
  - [`phase2b/armD-tax-summary.json`](phase2b/armD-tax-summary.json) · [`phase2b/armD-tax-probe-summary.json`](phase2b/armD-tax-probe-summary.json) · [`phase2b/armD-tax-probe2-summary.json`](phase2b/armD-tax-probe2-summary.json) · [`phase2b/armD-tax-revalidate-summary.json`](phase2b/armD-tax-revalidate-summary.json) · [`phase2b/armD-tax-revalidate2-summary.json`](phase2b/armD-tax-revalidate2-summary.json) · [`phase2b/armD-tax-revalidate3-summary.json`](phase2b/armD-tax-revalidate3-summary.json)
- **16-slot fleet at 16K regresses (-4%); 16 slots pay at 4K only**
  - [`phase2b/fleet-16k-16conf.json`](phase2b/fleet-16k-16conf.json)

---

## Phase 3 — interactive, 64K/128K, fleet, HC-Q6, integrity

### Headline results

- **3.1.1 Hybrid + patched MTP on a 6-turn conversation: 4.679 ms/round, 213.7 tok/s, acc 0.927 (vs 5.210 / 192.1 no-MTP)**
  - [`phase3/interactive-hyb_mtp2_off-20261205-051155.json`](phase3/interactive-hyb_mtp2_off-20261205-051155.json)
- **3.1.1 controls: lookup-on (acc 0.837) and IQ2_S pack variant**
  - [`phase3/interactive-hyb_mtp2_lk-20261205-051155.json`](phase3/interactive-hyb_mtp2_lk-20261205-051155.json) · [`phase3/interactive-iq2s_mtp2_off-20261205-061017.json`](phase3/interactive-iq2s_mtp2_off-20261205-061017.json) · [`phase3/interactive-iq2s_lkoff-20261205-061017.json`](phase3/interactive-iq2s_lkoff-20261205-061017.json)
- **3.1.2 64K/128K with INT8 KV + MTP: 128K 5/5 needles, 4.667 ms/round, 214.3 tok/s, residency 8,755**
  - [`phase3/longctx-hyb_mtp2_off-20261205-051511.json`](phase3/longctx-hyb_mtp2_off-20261205-051511.json)
- **3.1.2 128K control (INT8, no MTP): 7.394 ms/round, 135.3 tok/s**
  - [`phase3/longctx-ctl-nomtp-20261205-051928.json`](phase3/longctx-ctl-nomtp-20261205-051928.json)
- **3.2 Fleet base 4K: 284.9/312.8/187.1 tok/s at 4/8/12 slots**
  - [`phase3/fleet-base-4k-20261205-052133.json`](phase3/fleet-base-4k-20261205-052133.json) · [`phase3/fleet-4k.json`](phase3/fleet-4k.json)
- **3.2 Fleet --batch-mtp at 4K: -10.9/-20.3/-31.8% vs base — not adopted**
  - [`phase3/fleet-bmtp-4k-20261205-052419.json`](phase3/fleet-bmtp-4k-20261205-052419.json)
- **3.2 Fleet base at 16K: 232.5/232.2/84.3 tok/s (12-slot prefill wall)**
  - [`phase3/fleet-base-16k-20261205-055847.json`](phase3/fleet-base-16k-20261205-055847.json) · [`phase3/fleet-16k.json`](phase3/fleet-16k.json)
- **3.2 Fleet --batch-mtp at 16K: only recovers a pathological 12-slot cell**
  - [`phase3/fleet-bmtp-16k-20261205-060405.json`](phase3/fleet-bmtp-16k-20261205-060405.json)
- **3.2 Warm 8-agent x 4-turn fleet: 173.2 aggregate tok/s, 295.7 decode-only**
  - [`phase3/warm-warm8-20261205-055612.json`](phase3/warm-warm8-20261205-055612.json)
- **3.2 Fleet IQ2_S 4K comparison lane**
  - [`phase3/fleet-iq2s-4k-20261205-060834.json`](phase3/fleet-iq2s-4k-20261205-060834.json)
- **3.3 HC_Q6 speed (neutral), +300 slots on IQ2_S, MTP acceptance degraded**
  - [`phase3/micro-q6-speed-20261205-053204.json`](phase3/micro-q6-speed-20261205-053204.json) · [`phase3/micro-q6-iq2s-20261205-053620.json`](phase3/micro-q6-iq2s-20261205-053620.json) · [`phase3/micro-q6-mtp-20261205-054049.json`](phase3/micro-q6-mtp-20261205-054049.json)
- **3.3 HC_Q6 quality n=5: 115/120 vs 105/120 overall, but long_edit 3/6 -> 0/6 collapse (replicated)**
  - [`phase3/q6-quality-summary-20261205-054152.json`](phase3/q6-quality-summary-20261205-054152.json) · [`phase3/quality-q6.log`](phase3/quality-q6.log) · [`phase3/intelligence-q6-20261205-054446.json`](phase3/intelligence-q6-20261205-054446.json) · [`phase3/intelligence-q6-20261205-054721.json`](phase3/intelligence-q6-20261205-054721.json)
- **3.4 Integrity audit PASS: 33 manifest entries, engine binary matches verified archive, 0 production files modified**
  - [`phase3/integrity-audit.json`](phase3/integrity-audit.json)

### Negative results (Phase 3)

- **HC_Q6 REJECTED on two counts: parity FAIL (lossy 6-bit) + reproducible single-task collapse**
  - [`phase3/parity-20261205-050705.json`](phase3/parity-20261205-050705.json) · [`phase3/parity-20261205-050756.json`](phase3/parity-20261205-050756.json)
- **Hybrid+MTP bitwise parity vs lookup-off reference: identical (final parity check)**
  - [`phase3/parity-20261205-054055.json`](phase3/parity-20261205-054055.json)
- **--batch-mtp does not pay on a burst at 4K (drafts accepted 0 of 0)**
  - [`phase3/fleet-bmtp-4k-20261205-052419.json`](phase3/fleet-bmtp-4k-20261205-052419.json) · [`phase3/fleet-bmtp-16k-20261205-060405.json`](phase3/fleet-bmtp-16k-20261205-060405.json)

---

## Adversarial reviews (r-001 .. r-009)

Independent adversarial verdicts from the swarm reviewer. Three claims were disputed and
one mechanism falsified; each dispute was justified on the raw data (see `FINDINGS.md`).

- **r-001 — foundational claims: WDDM mechanism, physics refutation of attention/indexer explanations**
  - [`reviews/r-001-verdict.md`](reviews/r-001-verdict.md)
- **r-002 — contested claims; adjudicated**
  - [`reviews/r-002-verdict.md`](reviews/r-002-verdict.md)
- **r-003 — patch review (sm89 kernels / prefetch)**
  - [`reviews/r-003-patches-review.md`](reviews/r-003-patches-review.md)
- **r-003 — Phase 1 review: MTP/drafter and PPL gate**
  - [`reviews/r-003-phase1-review.md`](reviews/r-003-phase1-review.md)
- **r-004 — decode anatomy / hyper-connection attribution**
  - [`reviews/r-004-decode-review.md`](reviews/r-004-decode-review.md)
- **r-005 — Phase 2A quality/PPL/3-way review**
  - [`reviews/r-005-phase2a-review.md`](reviews/r-005-phase2a-review.md)
- **r-006 — sm_89 kernel/prefetch stack (Arm A null)**
  - [`reviews/r-006-sm89-kernels-review.md`](reviews/r-006-sm89-kernels-review.md)
- **r-007 — HC fusion: round already at 94.6% of streaming bandwidth**
  - [`reviews/r-007-hc-fusion-review.md`](reviews/r-007-hc-fusion-review.md)
- **r-008 — HC_Q4 static review (Q4_1 layout/indexing/graph path; loader error-cleanup defect flagged)**
  - [`reviews/r-008-hc-q4-review.md`](reviews/r-008-hc-q4-review.md)
- **r-009 — Phase 2B arms A-E and 128K**
  - [`reviews/r-009-phase2b-review.md`](reviews/r-009-phase2b-review.md)

---

## Excluded artifacts

- **ppl-corpus-40k.txt (148,247 B) and ppl-corpus.txt (83,960 B)** — Raw book/web corpus text — copyrighted large text corpus. Only the small manifest/results JSONs are archived.
- **packs/**, *.gguf, dense.bin (8-13 GB each)** — Model weights / binaries — not copyright-safe or repo-friendly.
- **strata-*.exe (62-64 MB each) in swarm/phase2b and published zips** — Compiled binaries; identified in integrity-audit.json by SHA-256 instead.
- **Build logs (*.build.log, build-*.log) and per-run engine .log dumps >2 MiB / containing user paths** — Bulk duplicate spam and personal-path carriers (12 files matched C:\Users\*). Metrics they contain are preserved in the summary JSONs.
- **Per-run raw generation transcripts (arm*-p2b-*-rN.txt, ~20-25 KB x hundreds)** — Large volume of repetitive transcript dumps; the structured summary JSONs already carry every measured row. Selected representative quorum kept where they back a specific claim (bpar-*, ppl40k-*).
- **swarm/delta/raw/parity-*.log, work/*.bin, __pycache__** — Large duplicate raw dumps (>2 MiB each, 76-102 MB .bin), bytecode caches.

## Integrity

- `MANIFEST.json` — per-file phase, category, size, sanitized flag, original + archived SHA-256, description.
- `SHA256SUMS.txt` — `sha256  relative/path` for every file in this directory except itself.
- Verbatim files: `original_sha256 == archived_sha256` (byte-identical to source).
- Sanitized files: personal home/user paths replaced with `<USER_HOME>` / `<USER_NAME>`; JSON escaping preserved; re-validated with `json.loads`.

## r-002a — "16K decode collapse is `--vram-reserve-mib 0` bypassing WDDM 1280 MiB floor (not attention/KV/indexer/GDN/speculation); reserve>=1280 restores ~230 tok/s"
VERDICT: **DISPUTED** (mechanism plausible and partly supported; causal claim overstates what the evidence proves; key numbers are contaminated/non-comparable)

### Evidence check
- Opened: `C:\Strata-Qwen4-Bench\swarm\alpha\REPORT.md`, `C:\Strata-Qwen4-Bench\swarm\alpha\raw\len-scaling.json`, all six `swarm\alpha\raw\len-*.txt`, campaign `raw\ctxsweep-scale_16384.txt`, `raw\ctxsweep-scale_4096.txt`, `raw\ctxsweep-repro152_ctx2048.txt`, `src\strata\engine\include\strata\core\low_vram_rules.hpp`, and reserve plumbing in `src\strata\engine\src\program\generate.cpp`.
- Code trace confirms bypass. `generate.cpp:4167` sets `vram_reserve_mib` and `vram_reserve_given=true` on `--vram-reserve-mib`. `generate.cpp:9491-9500` passes `reserve_given` to `wddm_effective_reserve_mib(...)`. `low_vram_rules.hpp:71-80`: floor is 1280 MiB for >=15 GiB WDDM discrete (`kWddmFloor16GPlusMib=1280`); if `cur_reserve_mib >= floor` return it; if `!reserve_given || (vision && cur_reserve_mib == kDefaultReserveMib)` return floor; else **return `cur_reserve_mib`**. So explicit `--vram-reserve-mib 0` is "given" and kept at 0, bypassing the 1280 MiB floor. Source claim is correct.
- Arithmetic checks out. S4 64/278.4ms=229.89 tok/s, 39 rounds, 7.138 ms/round. S3 6.864. C1 7.464. C2 20.977. Campaign 16K 2113.1/128=16.509 ms/tok, 120 rounds => 17.609 ms/round, tpr 1.067. Campaign 4K 395.3/128=3.088 ms/tok, 48 rounds => 8.235 ms/round, tpr 2.667.
- "Free VRAM" values come from log lines (`capturing the N-token window (X MiB of VRAM free)`). S1/S2/C2: 0 MiB every window. S3: 101/264/118/121 MiB. S4: 271/207/197/243 MiB. C1: 553/545/449/529 MiB. Campaign 4K/16K/2048: 0 MiB.

### Confounders tested
- **Reserve actually passed?** Yes (`sweep_len.py` hardcodes `reserve="0"`, forces `--expert-cache 10240`). No reserve!=0 A/B in `raw/`; no `decide16k.json`.
- **Contamination (acknowledged):** S1/S2 logs show `expert arena needs 10.67 GiB ... waiting up to 20 s ... another engine still exiting?` (S2 also had only 3.33 GiB RAM available before wait). C2/S3/S4 show no wait marker. "S1/S2/C2 contaminated" is partly evidenced (S1/S2 yes; C2 ambiguous but 0-free/slow).
- **Clean arms only (S3/S4/C1):** S3 occ 7985 = 6.86 ms/round (101-264 MiB free); S4 occ 15570 = 7.14 ms/round (197-271 MiB free); C1 occ 3953 ctx 4K = 7.46 ms/round (449-553 MiB free), all pool 0.000. This supports "decode roughly flat in occupied context when headroom exists" and argues against attention/indexer-scan explanation. It does **not** prove WDDM paging/reserve bypass as cause, because no reserve-A/B was run and S3/S4 used reserve=0 yet still ended with headroom.
- **S3 vs S4 comparability:** same ctx/kv/spec/cache/pool/64 new tokens; differ in occupancy and tpr (1.05 vs 1.72). ms/round comparable; tok/s less so.
- **Reproducibility:** one run per arm, 64 decode tokens. No median/worst-of-N. 229.85 tok/s is single-run.
- **"229.85 @15,570 vs 60.57 @15,954":** not a clean causal pair (campaign 128 new/120 rounds/tpr 1.07 vs S4 64 new/39 rounds/tpr 1.72). Direction consistent with headroom helping; magnitude not clean.
- **17-token campaign case:** `ctxsweep-repro152_ctx2048.txt` shows 0 MiB free but 145.75 tok/s, 6.861 ms/token, 1.02 tpr, PLE I/O blocked 55.368 ms total (6296 SSD reads). Slow-ish but far from S1/S2 collapse (65.8/48.9 ms/tok). "0 free => paging" is consistent with 0-free but does not explain 17-token@0-free vs S1/S2@0-free gap; contamination/runtime-state is a plausible second factor.

### Strongest counter-case
Clean data proves only: when runs had >=100 MiB free VRAM, 16K-occupied decode was flat (~7 ms/round) and fast; when 0 MiB free, runs were slow. It does not isolate `--vram-reserve-mib 0` as sole cause (all alpha arms passed reserve=0; S3/S4 still had headroom). Slowdown may be WDDM paging triggered by 0-free conditions (which reserve=0 permits), but trigger is not demonstrated as reserve value alone; co-tenant/driver state and load order are implicated. 229.85 tok/s is single-run.

### Required action
- Do not publish "reserve 0 caused the 16K collapse / fixed by reserve>=1280" as confirmed root cause. Publish narrower evidenced claim: 0 MiB post-load headroom correlates with catastrophic slowdown; S3/S4 show flat ~7 ms/round at 8K-15.6K occupied context when ~100-270 MiB free.
- Run controlled A/B (same ctx/occ/prompt/cache/spec): `--vram-reserve-mib 0` vs `1280/1536`, >=3 reps, record free-VRAM/wall/round/tpr; include 17-token case.
- Treat S1/S2 (and maybe C2) as contaminated; exclude from causal claims.
- Keep code defect (explicit 0 bypasses WDDM floor) as real; separate "defect exists" from "defect alone caused measured collapse."

## r-002b — "True expert set is 10.672 GiB (avg blob 1,119,027 B), not 10.23 GiB / 1,073,152 B"
VERDICT: **HOLDS**

### Evidence check
- Opened: `C:\Strata-Qwen4-Bench\swarm\zeta\REPORT.md`, `C:\Strata-Qwen4-Bench\swarm\zeta\accounting.json`, `C:\Strata-Qwen4-Bench\packs\pack-IQ2_S\native_experts.txt`.
- Recomputed from `native_experts.txt` (40 data lines, `blob_bytes` field, 256 experts/layer): L0-23 blob 1,073,152 * 256 * 24 = 6,593,445,888 B; L24-31 blob 1,122,304 * 256 * 8 = 2,298,478,592 B; L32-39 blob 1,253,376 * 256 * 8 = 2,566,914,048 B. Total = 11,458,838,528 B = 10.671875 GiB. Avg = 11,458,838,528 / 10,240 = 1,119,027.2 B.
- Matches `accounting.json` exactly (`expert_total_bytes` 11458838528, `avg_blob_bytes` 1119027.2, group GiB 6.1406/2.1406/2.3906). Matches REPORT.
- 1,073,152 B is confirmed as L0-23 only (24 layers). Engine/campaign "10.67 GiB" / "10240 slots, 10.67 GiB" (seen in alpha logs) reconciles with 10.672 GiB.

### Confounders tested
- Layer count/coverage: 40 layers present (0-39), no missing/duplicate lines.
- Per-layer distribution matches zeta's table (gu/down types and blob sizes per band). No averaging artifact; the 0.44 GiB delta is entirely the 16 larger-blob layers.

### Strongest counter-case
None material. One could report "L0-23 are 1,073,152 B" as a partial truth, but that is not the full expert set.

### Required action
- None. Use 10.672 GiB / 1,119,027 B avg for memory budgets and "bytes per expert" targets; stop quoting 10.23 GiB / 1,073,152 B as the set average.

## r-002c — "MTP drafter dense.bin carries unused token_embd+output (1,030 MiB); dropping takes drafter 1,933 -> 902 MiB and frees +747 slots with no acceptance loss"
VERDICT: **HOLDS WITH CAVEATS**

### Evidence check
- Opened: `C:\Strata-Qwen4-Bench\swarm\eta\REPORT.md`, `C:\Strata-Qwen4-Bench\work\mtp-rt\dense.txt`, `C:\Strata-Qwen4-Bench\work\mtp-rt\` (sizes), `src\strata\engine\src\core\mtp.cpp` (load path), eta logs `swarm\eta\logs\baseline.json`, `vram.json`, `lookup#mtp4-chain2-r0.log`, `base-mtp-spec4.log`, `surface#mtp-spec4-r0.log`.
- `mtp-rt/dense.bin` is 1,148,401,664 B (1,095.2 MiB). `dense.txt` ends with `token_embd.weight q8_0 248320 2048 offset 67,713,024 bytes 540,344,320` and `output.weight q8_0 248320 2048 offset 608,057,344 bytes 540,344,320` (total 1,080,688,640 B = 1,030.6 MiB). Offsets/bytes match file end (608,057,344+540,344,320 = 1,148,401,664).
- `mtp.cpp` loader confirms drop: `is_dropped` returns true for `token_embd.weight`/`output.weight` (lines ~403-405), they are excluded from `kept`, `dense_limit` is max end of kept tensors, blob is resized to `dense_limit`, log prints "dropped the unused token_embd/output copy..." (398-421). Loader reads dense weights only via tensor index into `dense_`.
- "Runtime never reads them" is supported by code inspection: q8/f32/bf16/wq readers operate on loaded dense tensor refs; `record_front` uses main weight table / `native_embed()` (comment at 398-401, and `wt_->find("token_embd.weight")` appears at 1227/2396 for embedding paths, not for drafter dense blob reads); `bind` reads `output.weight` for `n_vocab` from main table (`wt.find("output.weight")` at 944). No reader indexes those two names from the sidecar dense blob after drop.
- Size math: 1,933 MiB reported old load minus 1,030 MiB = 903 MiB. Logs show old build `1933 MiB (experts 816, dense 580)` (`base-mtp-spec4.log`), fixed build `902/903 MiB (experts 816, dense 65)` with "dropped..." line (`vram#mtp-spec4`, `lookup#mtp4-chain2-r0.log`, `surface#mtp-spec4-r0.log`). Consistent.
- Slot recovery: `baseline.json` shows no-MTP 10,240 slots vs MTP old 8,533 (delta 1,707). Fixed `vram#mtp-spec4` shows 9,280 slots (+747 vs 8,533). Matches.

### Confounders tested
- **Was patched build actually used?** Yes for fixed-build measurements: vram/lookup/surface fixed logs contain the "dropped the unused token_embd/output copy: 1031 MiB less VRAM (dense blob 65 MiB)" line and 902/903 MiB load. The baseline old build lacks that line and shows 1933 MiB / dense 580.
- **Acceptance before/after on SAME prompts?** Not cleanly demonstrated. Baseline pair is not apples-to-apples (different decode lengths/settings): `base-nomtp-spec2` is not MTP; `base-mtp-spec4` (old build) shows acceptance 0.868, 1.84 tpr, 128 new, 147.23 tok/s. Fixed `vram#mtp-spec4` shows 0.862, 1.88 tpr, 160 new, 165.83 tok/s. Different max_new/counts and also different runtime conditions (GPU contention noted by eta). No same-prompt same-settings before/after acceptance diff is reported. The claim "no acceptance loss" is therefore **plausible but not proven by a controlled A/B in these artifacts**.
- **Output equivalence?** Not shown (no text/output hash comparison). Greedy decode should be identical if only dead weights were dropped, but not evidenced.

### Strongest counter-case
The memory/VVRAM reclaim is proven. The "no acceptance loss" subclaim is under-evidenced: no controlled same-prompt before/after on the same binary/settings, and compared runs differ in length. Also only code inspection (not a traced runtime proof) shows the tensors are never read.

### Required action
- Accept the VRAM/slot reclamation (1,933->902 MiB, +747 slots) as demonstrated.
- Do not claim "no acceptance loss proven" until a same-prompt, same-settings, same-context before/after (or patched-vs-unpatched) acceptance comparison is logged; ideally also verify identical greedy output.

## r-002d — "`--lookup-chain 2` lifts tokens/round to 3.46 and reaches 247 tok/s on a copy-heavy rename (vs 167 -> 264 tok/s baseline), i.e. +58% from plain lookup drafter at full residency"
VERDICT: **DISPUTED** (numbers exist but claim is internally inconsistent/misleading; workload is copy/replay; n=1)

### Evidence check
- Opened: `C:\Strata-Qwen4-Bench\swarm\eta\REPORT.md`, `C:\Strata-Qwen4-Bench\swarm\eta\logs\lookup.json`, `swarm\eta\logs\lookup#mtp4-chain2-r0.log`, `lookup#nomtp-default-r0.log`, `lookup#nomtp-nolookup-r0.log`.
- Recomputed from logs/json (all 1 rep): `nomtp-nolookup` decode 166.95 tok/s, tpr 1.00, acceptance 0.0, 256 rounds, 10240 slots. `nomtp-default` (lookup on) 264.23 tok/s, tpr 1.80, acceptance 0.821, 143 rounds, 10240 slots. `mtp4-chain2` 246.76 tok/s, tpr 3.46, acceptance 0.802, 74 rounds, 9280 slots. These match lookup.json and the cited log lines.
- The claim text is internally contradictory as written: it mixes "3.46 tpr and 247 tok/s" (the MTP+chain2 arm) with "167 -> 264 tok/s baseline" (the no-lookup -> lookup-only arm) and then states "+58% from the plain lookup drafter at full residency". The +58% is actually (264.23-166.95)/166.95 = +58.3% for **lookup-only vs no-lookup** (both full residency). MTP+chain2 is 246.76 tok/s, which is **below** lookup-only 264.23 (-6.6%) and only +47.8% vs no-lookup, despite higher tpr (3.46). The headline number 247 tok/s belongs to MTP+chain2; the +58% belongs to lookup-only.

### Confounders tested
- **Workload is copy-heavy/replay:** Yes, by construction and by evidence. REPORT states "copy-heavy rename" / "copies the file from context". `nomtp-nolookup` has 0 accepted drafts (tpr 1.00) while lookup-enabled arms jump to 0.82 acceptance / 1.8 tpr on same prompt class. This is lookup replay of prompt/context tokens, not general generation speed. eta REPORT does state this, but the queued claim's headline can easily be read as general throughput.
- **Reps:** 1 rep per arm (`reps:1`, single `r0` logs). No median/worst case. A +58% from one run is not robust.
- **Residency / confound:** The two compared "best" numbers come from different residency states: lookup-only 264 tok/s at 10,240 slots (full); MTP+chain2 247 tok/s at 9,280 slots (drafter loaded, -960 slots). So MTP+chain2's lower wall-clock despite higher tpr is plausibly explained by reduced expert residency / CPU-pool tax, as eta notes. Not a single-variable comparison.
- **Prompt novelty:** "Novel prompt" is stated by eta for workload class, but the task itself is explicitly copy-heavy; "novel" here does not mean "not replayable from context" (lookup is designed to replay context).

### Strongest counter-case
The raw measurements support a narrower true statement: on this one copy-heavy rename run, plain lookup gave +58% over no speculation (167->264 tok/s, full residency), and MTP+chain2 gave the highest tpr (3.46) but lower wall-clock than plain lookup (247 tok/s) at reduced residency. That is useful, but only for copy-heavy agentic edits.

### Required action
- Rewrite claim to separate arms: "lookup-only (full residency) 264 tok/s, tpr 1.80, +58% vs no-lookup 167 tok/s; MTP+chain2 (9280 slots) 247 tok/s, tpr 3.46 (highest tpr, lower wall-clock than lookup-only)." 
- Label explicitly as **copy-heavy replay** workload, not general throughput.
- Require >=3 reps and report median/worst before using as a headline win; also report residency/slot difference.

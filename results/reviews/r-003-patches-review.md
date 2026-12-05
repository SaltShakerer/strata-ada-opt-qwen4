# r-003-patches-review — Adversarial Review (Glyph Cluster)

Scope: read-only source audit against `C:\Strata-Qwen4-Bench\src\strata` @ `aed0711` (per blueprint) and `C:\Strata-Qwen4-Bench\control\serve\server.py`. No builds, no GPU runs, no source edits.

Reviewed:
- [C:\Strata-Qwen4-Bench\swarm\phase2\QUANT-AND-PLE.md](C:\Strata-Qwen4-Bench\swarm\phase2/QUANT-AND-PLE.md)
- [C:\Strata-Qwen4-Bench\swarm\patches\iq2-down-proj.patch](C:\Strata-Qwen4-Bench\swarm\patches/iq2-down-proj.patch)
- [C:\Strata-Qwen4-Bench\swarm\patches\ple-windows-io.patch](C:\Strata-Qwen4-Bench\swarm\patches/ple-windows-io.patch)
- [C:\Strata-Qwen4-Bench\swarm\phase2\CICB-BLUEPRINT.md](C:\Strata-Qwen4-Bench\swarm\phase2/CICB-BLUEPRINT.md)
- [C:\Strata-Qwen4-Bench\swarm\patches\cicb-engine.patch](C:\Strata-Qwen4-Bench\swarm\patches/cicb-engine.patch)
- [C:\Strata-Qwen4-Bench\swarm\patches\cicb-server.patch](C:\Strata-Qwen4-Bench\swarm\patches/cicb-server.patch)

## 1) IQ2 down-proj (`iq2-down-proj.patch`) — HOLDS WITH CAVEATS

**Claim A1 (3 macro tokens sufficient for UD-IQ1_M down 16/17/22 across decode/prefill/sizing/validation): HOLDS WITH CAVEATS.**

Evidence for:
- Patch only expands `STRATA_D_FMTS` (`src/kernels/cuda/iq_kernels.cu:934-938`); `STRATA_GU_FMTS` already includes 16/17/22 (`:928-931`), `STRATA_MMVQ_FMTS` already includes 16/17/22 (`:939`).
- Decode/dot/dequant primitives exist: `Fmt<16/17/22>` (`:872-885`), `kSplit/Split<16/17/22>` (`:1008-1110`), `dq_dispatch` cases 16/17/22 (`:3582-3587`), `is_iq()` includes 16/17/22 (`:3647-3654`), `iq_row_bytes()` includes 16/17/22 (`:5657-5662`), staged IQ grid supports 16/17/22 (`:1998-2020`, `IqGridWords` `:2058`).
- Sizing/validation is macro/generic: `gu_qk/d_qk/gu_calls/gu_split` derive from `STRATA_*_FMTS` (`:3656-3688`); `native_expert_supported()` checks `d_qk`, `iq_row_bytes`, `is_iq`, divisibility (`:5807-5812`); `native_expert_layout()` computes `d_row` via `iq_row_bytes()` (`:5814-5832`).
- Down launch is structurally safe for split IQ2 types: `launch_down()` routes split types to `native_down_multi_kernel<TD,...>` (`:4623-4638`). For 16/17/22 (not 20/40/42, not TQ staged special branch) it uses the generic full-warp loop (`:2584-2640`) with `row_dot_multi` (`:1686-1702`), not the 8/16-lane specializations.
- No unintended special-path takeover: `lds_down_ok` excludes 16/17/22 (`:7392-7399`), `expdec_down_ok` only 20/42 (`:4383-4386`), `down_ws_on` only 20/42 cc6.0 (`:4917-4930`), `sm86_down_ws_ok` only 20/42 (`:4507-4510`).
- Prefill FP16 dequant is generic (`iq_dequant_f16()` accepts `is_iq` + `dq_dispatch`, `:5709-5713`; used by prefill `src/prefill/prefill.cpp:7753`, `:9283`). CPU side is generic (`src/kernels/cpu/native_expert.cpp:363-413`, `:859-907`; IQ2 in supported lists `:280-286`).

Caveats/defects:
- **Caveat (coverage overstatement):** not “all prefill paths optimized”. Fused/native-IQ down coverage excludes 16/17/22 (`src/prefill/moe_fused_iq.cu:3115-3121`; `native_supported()` gates on `d_covered_on`, `:3449-3566`). Int8 grouped expert path excludes 16/17/22 (`src/kernels/cuda/i8_expert.cuh:61-66`; `native_expert_i8_supported()` requires `i8_d_type()`, `:6959-6968`). Functionally should fall back, but report should not claim fused/int8 coverage.
- **Caveat (runtime unproven):** no compile/runtime evidence here; generic `native_down_multi_kernel` instantiation for 16/17/22 is structurally plausible but untested. `iq_host.cpp` named in task does not exist under `src/strata/engine/src` (host checks found in `native_expert.cpp`/`iq_kernels.cu`).

Memory math check: matches report (IQ2_XXS 66B, IQ2_XS 74B, IQ2_S 82B; n_ff=512 => 132/148/164 B/row; down total 3,103,784,960 B = 2.890 GiB; overall 7.891 GiB).

## 2) FNT4 No-Go (`QUANT-AND-PLE.md`) — VERIFIED

**Claim A2 (FNT4 not viable for campaign; cannot re-encode from UD-IQ GGUF; BF16 required): VERIFIED.**

Evidence:
- Encoder requires BF16 safetensors and reads BF16 weights: CLI `--bf16` required (`swarm/iota/tqllm/tools/convert/qwen4exp/fnt_quant.py:779-785`), loads template then `st = Safetensors(a.bf16)` (`:459-463`), reads expert tensors (`:500`), loader enforces BF16 dtype (`:121-126`).
- Template GGUF is metadata/shape/rate source, not weight source (`:5-17`, `:187-195`, `:776-785`).
- Format constraints match report: GGUF type IDs 330-333 (k=4..7) and 334-337 (512-group) (`swarm/iota/tqllm/docs/reference/formats.md:130`, `:137`); 512-group needed because 2048-row gate/up is not a multiple of 640, 512 is.
- Density arithmetic is correct: 512-group FNT4 = 130 B / 512 weights = 2.03125 bpw; IQ1_M (`type 29`, 56 B / 256 values = 1.75 bpw) is denser than FNT4, so FNT4 would enlarge L0-7 gate/up.
- “Missed path”: no Strata FNT runtime/loader evidence found in engine source audit; even if added, campaign still blocked by BF16+capture/encoding cost and no density win for UD-IQ1_M.

Caveat: BF16 download/capture timing figures are not locally benchmarked, but do not affect the no-go conclusion.

## 3) PLE Windows I/O (`ple-windows-io.patch`) — B4 VERIFIED, B3 HOLDS WITH CAVEATS (DEFECT RISK)

**B4 (4 KiB vs volume sector alignment causes direct PLE read failure): VERIFIED.**
- Defect is real: `DirectFile::open()` captures volume alignment (`src/platform/direct_file.cpp:180-187`) and `submit()` rejects non-multiples of `sector_align` (`:218-223`). `PleReader` previously hardcoded `PAGE=4096` for bound/slab/slot stride/window offsets (`src/ngram/ple_reader.cpp:115,141,351,362,479-482,525-527`).
- Patch fixes root cause: stores `align = max(file.sector_alignment(), PAGE)` and uses it for bound, slab, slot stride, keepalive read, and page-window math (`src/ngram/ple_reader.cpp` patched hunks). `DirectFile::sector_alignment()` exists (`include/strata/platform/direct_file.hpp:24-32,45-47`; impl `src/platform/direct_file.cpp:214`).
- Alignment/overflow check: slab is `max_inflight * 2 * align` indexed by `2*align` (`:362,:141` patched); per-read lengths remain `align` or `2*align` (same row-span formula, align-based). `DirectFile` still enforces actual sector alignment on submit.

**B3 (auto-RAM residency overcharges expert arena under `--mmap-experts`): defect VERIFIED; patch HOLDS WITH CAVEATS.**
- Defect is real: pre-patch code sums full expert arena and unconditionally prices it via `ple_resident_admit(available, table, experts_ram, 8GiB)` (`src/program/generate.cpp:6589-6595`), while `ple_resident_admit()` rejects zero/unknown `experts_ram_bytes` and prices table+arena+headroom (`include/strata/core/ple_residency.hpp:25-30`). This blocks mmap-experts cases.
- Patch adds `ple_resident_admit_file_experts()` (does not reject `ram_copy_bytes==0`) and switches on `o.mmap_experts` (`ple_residency.hpp` + `generate.cpp` patch). 
- **Defect risk / overcommit hazard:** at admission time (`generate.cpp:6576-6620`) `o.resident_budget` may still be auto (`0`). Patch prices `0` when `experts_on_file` is true. Later code can auto-size resident budget (`:9298`, resident-mode logic around `:12458+`), so PLE can be admitted and resident CPU copy expanded later, creating memory pressure/OOM risk on 31.65 GiB when `--resident-cpu-experts` is enabled (resident modes set `mmap_experts`, `:4423-4455`). 
- Concrete fix: if `experts_on_file && resident_cpu_experts && o.resident_budget == 0`, price a conservative estimate (e.g. `min(experts_ram, fallback_budget(available, headroom_after_table))` or `fallback_budget(...)`) or defer auto-RAM PLE admission until resident budget is finalized; alternatively gate auto-RAM admission off for `--resident-cpu-experts` unless budget explicit.

## 4) CICB (`CICB-BLUEPRINT.md`, `cicb-engine.patch`, `cicb-server.patch`) — HOLDS WITH CAVEATS

**GDN/QSA/PLE piecewise-resume proof: HOLDS WITH CAVEATS.**
- Mechanism exists: `read_part()` reads prompt in chunks and runs decode between chunk boundaries (`src/program/generate.cpp:21415-21423,22075-22110`). Piece size is chunk-sized in normal case (`include/strata/program/batch_read.hpp:22-28`). Prefill is chunk-looped by `C` with session-state carryover (`src/prefill/prefill.cpp:4319,4349-4351,4364-4376,4469-4505`). `give_way()` snapshots GDN/PLE/QSA/KV/checkpoints for BYIELD resume (`src/program/generate.cpp:21672-21705`).
- **KVA `pos0 != 0` parity claim VERIFIED:** `include/strata/prefill/kva.hpp:115-118` declines continuation read when `pos0 != 0` (real I2 footgun).
- Caveats (real parity risks): `C` is recomputed per `run()` from `plan_chunk(n)` / forced-chunk state (`prefill.cpp:4364-4376`) while piecewise passes `n = r-q` (`generate.cpp:22047-22052`), so chunk-grid invariance (I1) is not fully proven for all planned/forced modes. `single_chunk` changes per piece (I4). CPU-share gate depends on active slots (`generate.cpp:21435-21446`, I3).

**`cicb-engine.patch`: VERIFIED (default-inert) / HOLDS WITH CAVEATS (runtime unproven).**
- Local, inert when `STRATA_CICB_WINDOWS` unset (`-1`): old `decode_share` block remains unchanged after new guarded branch. Inserted after pipelined-read early-continue (`:22075-22091`), before old share path (`:22092+`). No lock/slot state touched; failure path preserves `batch_fatal`/error semantics.
- Caveat: no compile/runtime validation in this audit; parity/perf acceptance needs P1-P4/C1-C6.

**`cicb-server.patch`: HOLDS WITH CAVEATS (operational defect risk).**
- Default-inert: `CICB=0` preserves legacy `_shorter_waiting()`/`YIELDS_MAX` behavior (`control/serve/server.py:2048,2283-2287`); patch adds `_yields_max()` and `cancel.is_set()` guards on both yield sites (`:2401-2410`, `:2548-2552`).
- **Defect risk (CICB + prompt-cache off):** engine rejects BYIELD when prompt-cache disabled (`generate.cpp:21674-21676`), but solo yield path reserves/marks a slot and sends BYIELD once (reserved becomes non-None) without explicit declined-reconciliation in this patch. This can create reserved-slot churn/leak edge cases; blueprint S2 requires no deadlock/leak but not proven by code.
- Concrete fix: only enable CICB yielding when prompt cache active, or handle BYIELD-not-taken by releasing reserved slot/clearing ask state.

**16-slot (`STRATA_WINDOW_MAX_T=16`) audit: VERIFIED with minor omissions.**
- `window_limits.hpp` defines narrow=8 and max=`STRATA_VERIFY_MAX_T` with allowed 8/12/16 (`include/strata/kernels/window_limits.hpp:14-26`).
- Engine window arrays/caps are parameterized by `kVerifyMaxT/kVerifyNarrowT` (`src/program/generate.cpp:17663-17676`, `:8285-8316`, `:8460-8474`, `:8489-8493`, `:8617-8621`).
- Server slot structures are batch-sized lists/ranges, no fixed 8-slot arrays found in reviewed paths (`control/serve/server.py:1108-1146`, `:2270-2287`).
- Minor omissions in blueprint text: hardcoded narrow-spec cap also at `generate.cpp:5315` (besides `:5255`); both are narrow-window/spec caps (intentional) and do not block 16-slot batch windows. Real constraints remain: batch-MTP narrow (`:8288`) and lookup window disabled under batch>1 (blueprint note).

## Summary Classification

- QUANT-AND-PLE A1: **HOLDS WITH CAVEATS**
- `iq2-down-proj.patch`: **HOLDS WITH CAVEATS**
- QUANT-AND-PLE A2 (FNT4 no-go): **VERIFIED**
- `ple-windows-io.patch` B4 alignment: **VERIFIED**
- `ple-windows-io.patch` B3 residency: **HOLDS WITH CAVEATS / DEFECT RISK**
- CICB-BLUEPRINT: **HOLDS WITH CAVEATS**
- `cicb-engine.patch`: **VERIFIED (default-inert) / HOLDS WITH CAVEATS**
- `cicb-server.patch`: **HOLDS WITH CAVEATS / DEFECT RISK**

## Minimal Fixes Before Trusting Claims
1. Enforce CICB/KVA guard (I2): block `STRATA_CICB_WINDOWS` when KVA active unless prompt is one chunk.
2. Gate CICB server yields on prompt-cache>0 or handle BYIELD-declined by releasing reserved slot/clearing yield state.
3. For B3, price auto resident-copy conservatively when `mmap_experts && resident_cpu_experts && resident_budget==0`, or defer PLE auto-admit until budget finalized.
4. Run compile + parity/perf gates (P1-P4, C1-C6, S2-S4) before claiming bit-exactness/speed wins.

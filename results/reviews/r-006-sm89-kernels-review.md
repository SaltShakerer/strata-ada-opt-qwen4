# r-006-sm89-kernels — Adversarial Review (Glyph Cluster)

Scope: read-only source audit of `SM89-KERNELS-BLUEPRINT.md`, `sm89-dense-head.patch`, `sm89-down-512.patch` (+ `iq2-down-proj.patch` context). No build/GPU run.

## 1) R2 correction (EXP_MODE=8, LDS down, `use_sub16`) — VERIFIED (with scope note)

- `nv_defaults.cpp:94-105,111` sets `STRATA_EXP_MODE=8` for sm_89 (Ada, `mj==8,mn==9`) by default.
- `iq_kernels.cu:6765-6805` (`exp_mode`) honors `STRATA_EXP_MODE` env first; no sm_89 CUDA special-case forces another mode.
- `verify.cpp:3296-3298` all-resident path calls `native_expert_grouped(..., gy=0, ...)` ("all-resident device plan").
- `iq_kernels.cu:7232-7235`: CUDA selects `em0 = (grid_groups > 0 && grid_groups < cap_groups) ? 0 : exp_mode();` so `gy==0` => `em0==exp_mode()` (8). `sm75_down_em` only rewrites em0==4 on Turing (`6811-6820`), so `em0d==8`.
- `lds_down_ok` (`7392-7399`) accepts d_types `8,12,13,(14),18,20,21,23,40,42` with `n_ff<=4096`; **16/17/22 absent**. em0d==8 takes `native_down_lds_kernel<TD>` (`7399-7418`).
- `native_down_lds_kernel` (`6358-6393,6483-6530`): `n_items = nb*ipb = (n_ff/256)*8`; for n_ff=512, IQ3_XXS/IQ3_S (`Fmt<18/21>` qk=256,ipb=8, `iq_kernels.cu:876,880`) => `n_items==16`. `use_sub16` is true (`kCanSub16` true for 18/21; excludes 40/42/20 only). Sub16 path: 16 lanes/row (`t16=tid&15`), 2 rows/warp (`sub_row=tid>>4`), 4 passes × 16 rows = 64 rows/block; xor-reduction 8/4/2/1 only (no 16-cross) => 100% lane utilization. Grid `gl((n_embd+64-1)/64, cap_groups)` (`7400`) => 32×G for n_embd=2048.
- Fallback for 16/17/22: not in `lds_down_ok` => `launch_down` (`4624-4638`). Not handled by sm86_down_ws/expdec_down/down_ws_on (20/42 only: `4507-4508,4383-4385,4917-4921`). `native_down_multi_kernel` generic path uses `row_dot_multi` (`1692-1702`) with `k = lane; k < n_items; k += 32` => only lanes 0-15 active for n_items==16, warp_sum over 32 => 50% lane utilization. Confirmed.
- Scope note: "only 16/17/22 hit 50%" is correct for the IQ2/IQ3 down family at issue; 18/21/23 (and 20/40/42 via their own LDS/sub8 paths) do not. Type 23 would also sub16 at n_ff=512 if LDS-selected.

## 2) BF16 `hc_*` / `gr_down` geometry & gating — VERIFIED (minor arithmetic nits)

- Geometry: `q4_lite.hpp:10-20` (n_embd=2048, n_layers=40, hc=4, hc_lr=256, n_ff=512). `fused_gr.cu:45-62` confirms `N=2048,HC=4,D=8192,LR=256, THREADS=256,WARPS=8,DOWN_BLOCKS=LR/WARPS=32, UP_COLS=32/UP_BLOCKS=64, UPM_COLS=16/UPM_BLOCKS=128, Q32_COLS=32/Q32_BLOCKS=64`.
- Launch: `gr_down_staged_kernel` / `gr_down_multi_kernel` / `gr_down_kernel` all launch with `DOWN_BLOCKS+1 == 33` blocks (`fused_gr.cu:4546,4549,1848-1867`). Grid is 1D (+ optional y for staged grouped-T case, not the default single-slice path). 33 blocks / 76 SMs => 43.4% wave coverage (1 partial wave). Correct.
- Call count: `verify.cpp:2060-2084` (`gr_read_group` half 0) and `2993` (half 1) => 2 launches/layer × 40 layers = 80/round. Confirmed.
- HC tensor sizes (pack index `packs/pack-IQ2_S/index.txt`): 160 `hc_{attn,ffn}_{down,up}.weight` tensors, each kind 4 (BF16), shape 8192×256, 4,194,304 B (4 MiB) each => 671,088,640 B (640 MiB / 671.1 MB) total; 80 down + 80 up = 335.5 MB + 335.5 MB. Matches source `D*LR*2B`.
- Nits: blueprint headline "640 MiB = 42% of active bytes" mixes MiB/MB against a 1,517 MB round (671/1518 ≈ 44.2%; 640/1517 = 42.2% mixed-unit). "772 MB dense trunk" / "51%" also slightly inconsistent with the table sum (HC 671 MB + router 40 + PLE 40 = 751 MB = 49.5%, not 51/772). Core byte/launch facts hold.
- Gating (source): `STRATA_GR_V3` env forces on/off else sm_120 default (`fused_gr.cu:4305-4312,4091-4115`); v3 is bf16-only (`s_down/s_up nullptr`) and another summation order (not bitwise). `STRATA_GR_UP_WIDE` env override else sm_120-only default (`487-514`), and only when `!q8w && m.a[0].q8_mixed == nullptr` (`1873`). `STRATA_QFUSE` is env-gated (`verify.cpp:331-336`), sm_89 defaults do not set QFUSE (`nv_defaults.cpp:94-115`); q4_lite adds QFUSE only under `q4_opt_enabled()` (`80-84`), not sm_89-specific. `STRATA_HC_Q8` path is data/pack-driven (`hc_q8 != nullptr`) and not an sm_89 default. The suggested test pair `GR_UP_WIDE=1` + `QFUSE=0` is consistent with the gate (`1873`).

## 3) `sm89-dense-head.patch` (Q5_K head, 2 rows/block) — HOLDS WITH CAVEATS

- Mechanism: adds `ROWS_OVERRIDE` (default 0) to `native_q5_k_mmvq_kernel` and computes `ROWS = SmallK ? WARPS : (ROWS_OVERRIDE>0 ? ROWS_OVERRIDE : 1)` (`native_mmvq.cu:264-303`). Existing `<true>`/`<false>` instantiations remain valid (default param). New launch only on ncols==1 large-K path when `STRATA_HEAD_ROWS2=1` (`3308-3349`).
- Bitwise-per-row: each row has independent `tmp[i]` accumulation over the same kbx/kqs order, independent shared `partial[warp-1][i][lane]`, same per-row `warp_sum`, and per-row write guarded by `threadIdx.x == i && row0+i < n_out`. Same structure already used by SmallK (`ROWS=WARPS`). No cross-row mixing. Reduction uses same xor 16/8/4/2/1 via `warp_sum`. **Bitwise identical for finite values.**
- Tail/OOB: `blocks=(n_out+1)/2` and `row0+i < n_out` guards on both load/accumulate and store handle odd `n_out` (last block computes i==0 only). No OOB read/write for valid `n_out>0` (caller validates). For ncols>1 path returns earlier (`3321-3325`) so patch is inactive for multi-token (T>1) verify batches.
- Graph/dispatch: static template launch, no dynamic shared mem, no host sync; block count deterministic from `n_out` — graph-capture safe in principle.
- Caveats: (a) "safe for T=1..16 verify windows" is true but the patch only activates on `ncols==1` (T=1 decode-style call), not ncols>1 verify batches. (b) I cannot prove "no register spill regression" without build/ptxas; change is small (`tmp[2]`, partial [3][2][32]=768B shared vs existing SmallK [3][4][32]=1536B) but unverified by build. (c) no sm_89-specific guard (env opt-in only) — acceptable as designed.

## 4) `sm89-down-512.patch` (IQ2 down-proj 16-lane) — HOLDS WITH CAVEATS

- Targeting/gating: `down_512_type()` allows only d_types 16/17/18/21/22 at n_ff==512 (`iq_kernels.cu` patch hunk). Routed only in kSplit `launch_down` branch, behind `STRATA_DOWN_512 && !g_no_sub16_gu && down_512_type(...) && L.n_embd%16==0` (`launch_down` patch). Does not affect non-split/old/split_off branches.
- Correctness: `row_dot_16_sub16` mirrors `row_dot_multi` for one k per lane (`k=t`, `n_items==16`) then 16-lane butterfly (xor 8,4,2,1; no 16-cross). Same addends/order as `row_dot_multi` after its implicit 16-lane fold (lanes 16-31 were zero). `native_down_512_kernel` maps 16 rows/block (2 rows/warp), one entry at a time, same group/entry loops and `sd` handling as `native_down_kernel`; writes only on `t==0`.
- Bounds: launcher requires `L.n_embd%16==0` (and kernel comment relies on it for full-warp convergence). Kernel has no explicit `r>=n_embd` guard — safe under the launcher invariant (q4_lite n_embd=2048 ok) but a latent footgun if reused elsewhere.
- Compatibility: touches different regions than `iq2-down-proj.patch` (which only extends `STRATA_D_FMTS` to include 16/17/22); no hunk overlap. down-512 already includes 16/17/22 in `down_512_type`, so with `iq2-down-proj.patch` it will catch them. Correct.
- Caveats/defects risk: (a) **No entry batching** (`GRP_NC`) unlike `native_down_multi_kernel`; for multi-entry groups it reloads weights per entry (same shape as old `native_down_kernel`, but it preempts multi_kernel when enabled). Potential regression for T>1 / multi-entry verify windows. (b) Takes priority over tq-stage/multi-kernel path whenever enabled (but excluded types mean no trellis conflict). (c) No explicit row bound check in kernel (relies on launcher). (d) Uses `=` not `+=` for single-term accumulation (theoretical -0.0f bit difference only; practically irrelevant). (e) Does not add 16/17/22 to `lds_down_ok`; it intercepts in `launch_down` instead — fine, but means mode-8 LDS-down is still not used for these types.

## Verdict

| Item | Status |
|---|---|
| R2 EXP_MODE=8 / LDS down sub16 (18/21) vs 16/17/22 50% lane path | **VERIFIED** |
| HC BF16 tensor size/count, 33-block down launch, 80 launches/round, gating claims | **VERIFIED** (minor arithmetic nits in blueprint text) |
| `sm89-dense-head.patch` | **HOLDS WITH CAVEATS** (ncols==1 only; no build-proven no-spill; -0.0f theoretical) |
| `sm89-down-512.patch` | **HOLDS WITH CAVEATS** (no entry batching / multi-entry regression risk; latent bound reliance; no lds_down_ok addition) |

Recommended landing: dense-head first (live pack-IQ2_S, ncols==1). Hold down-512 for UD-IQ1_M + `iq2-down-proj.patch` and measure multi-entry verify windows before defaulting on. Do not expect down-512 delta on pack-IQ2_S (types 18/21 already on LDS sub16).
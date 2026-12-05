# r-008-hc-q4 adversarial review (Glyph Cluster)

Scope read-only: reviewed HC-Q4-BLUEPRINT.md, sm89-hc-q4.patch, and source @ aed0711. No build/GPU run, no source edits.

## Verdicts
- Patch applicability/shape - VERIFIED (static): 6-file anchors match aed0711 (weights/fused_gr/native_dense/verify/prefill/fused_gr.cu). git apply --check not run (read-only).
- Q4_1 layout/nibble/indexing - VERIFIED: 20B block [fp16 d][fp16 m][16B low-nibble-first payload]. Quant packs lane 2k low + 2k+1 high into byte 4+k (one writer/byte). Dequant reads j/2 low/high by j&1. Down uses sub=lane&7, bl=lane>>3, payload 4+2*sub, x-index 32*(4*s+bl)+4*sub (covers 640-col chunk). Up uses v=4*lane+128*s, payload 4+((v&31)>>1), v<LR zero-fill (LR=320). Inject rows stay Q8/BF16 (blk_bytes inj?Q8B:Q4B), preserving STRATA_HC_Q8_INJECT semantics.
- Bounds/grid/T/shared mem - VERIFIED WITH CAVEATS: grids match Q8 fast path (down dim3(LR/(WARPS*4)+1,Q8_NKC), up UPM_BLOCKS, THREADS). launch_q4 handles T=1..8 (default 8) like launch_q8; >kFusedGrMaxT sliced by fused_gr_read_multi (covers kVerifyMaxT=16). Shared buffers unchanged. Caveat: latent default-to-8 on direct T>8 call (same as Q8).
- Graph capture/default-off/prefill/VRAM release - VERIFIED WITH CAVEATS: launch_q4 has no alloc/sync/event/query; 2 kernels on caller stream, same stamp ids (stamp_i0/+1) as Q8. STRATA_HC_Q4 default off; implies Q8 only when on. Verify dispatch prefers q4_down&&q4_up (verify.cpp:2071-2073). Prefill dequants when !data && (hc_q8||hc_q4) via hc_bf16_view (prefill.cpp:5302-5308,9684-9705); hc_bf16_view supports hc_q4 + scratch-event sync (native_dense.cpp:717-737). Loader quantizes down/up to Q4_1, frees Q8 copy (erase+cudaFree, adjusts allocated/hc_q8_bytes), sets hc_q4, nulls hc_q8. Caveats: GGUF-carried HC weight_bytes_for still reserves 34B/block under Q4-implied mode (over-reserve only; bf16-pack branch correct at 20B).
- Part B profiler artifact - VERIFIED (structural), magnitude HOLDS WITH CAVEATS: hc0 norm = gap(at(l,27), at(l,0)) (verify.cpp:4265); stamp 0 is first pre-layer gpu_stamp (verify.cpp:1927), stamps 27/28/30/31 from fused-read gpu_stamp (verify.cpp:2082, launch_q8_t/launch_q4_t). gpu_stamp is real <<<1,1>>> %globaltimer kernel (verify_kernels.cu:2450-2472). prof_on_ disables DF branch (1817), shared-expert fork (3004), L2 prefetch forks (3304/3371), and skips L2 prefetch-set build (1772) => profiled schedule more serialized + stamp-node overhead. "0.278 ms mostly artifact / 0.15-0.25 ms recoverable" is plausible but not runtime-proven here.
- Quality/RMSE/Q6_0 recommendation - HOLDS WITH CAVEATS (unreproduced): numerically material (Q4_1 affine vs Q8_0 int8 scale for down/up). Blueprint RMS/kurtosis/end-to-end numbers and Q6_0/Q5_1 table not reproducible in this audit (no probe scripts/dense.bin in workspace). Directionally cautious; Q6_0 or mixed precision is cleaner fallback if Q4_1 harms coherence.

## Defects / risks before build
1. No compile proof (blocking): not compiled under MSVC + CUDA 13.4 / C++20 / sm_89. Static symbol/qualifier scan found no obvious missing symbol/qualifier in patched paths.
2. DEFECT FOUND (non-steady-state): Q4 loader error-path cleanup. native_dense.cpp Q4 conversion returns on alloc/sync failure without freeing bf and/or newly allocated p; p may already be in weights_ while ref.hc_q4 unset and a prior Q8 copy may already be freed/replaced mid-loop.
3. Minor accounting inconsistency: GGUF HC weight_bytes_for branch still uses 34B/block when Q4 implied (over-reserve only).

## Bottom line
No steady-state memory-safety/capture-safety violation found in Q4 kernel indexing/layout or graph path. Keep STRATA_HC_Q4 default OFF; fix loader error cleanup and compile on target toolchain before any GPU test.

# Rejected and exploratory patches — negative-result and blueprint evidence

> ## ⚠ WARNING — NOT FOR RELEASE USE
> Every file in this directory failed an adoption gate: bitwise parity, deterministic quality,
> performance, build integrity, or plain applicability. Several are measured regressions. One
> (`sm89-hc-q4.patch`) produced garbage output before its UB defect was repaired, and
> `verify-stage-timer.patch` is structurally corrupt (`git apply` cannot consume it). They are
> preserved so the negative results can be re-derived and the kernel blueprints are not lost.
> **Do not apply them to a release tree, and do not cite them as improvements.**

All patches target **base `119f81f` (`v0.2.26`)**. The only file that differs between `119f81f`
and the campaign head `aed0711` is `engine/src/core/mtp.cpp`; none of these patches touch it, so
each applies identically at either commit (verified with `git apply --check` at `aed0711`).

| file | target | status | `git apply --check` @ `aed0711` | SHA-256 |
|---|---|---|---|---|
| `cicb-engine.patch` | `engine/src/program/generate.cpp` | **REJECTED** — decode tax unchanged | rc 0 with `-p3`; rc 1 with `-p1` (path prefix) | `ef5fbeb9ec69637dcc91d5c26c2ac1eecb8ca1caf2ad47b9d7bc581b2e35c2e9` |
| `cicb-server.patch` | `control/serve/server.py` | **REJECTED** — server copy, not adopted | rc 1 from repo (path outside); rc 0 `-p1` from bench root | `72d04c619a53675e666446d221f13bbd1f52d2f6954e5e270855b10bc7dd2555` |
| `iq2-down-proj.patch` | `engine/src/kernels/cuda/iq_kernels.cu` | **EXPLORATORY BLUEPRINT** — no adopted win | rc 0 | `fd37eecbef42950c4649cb29166bcb95fd622db328c4e864a979878a8368aec6` |
| `ple-windows-io.patch` | `ple_residency.hpp`, `ple_reader.cpp`, `generate.cpp` | **EXPLORATORY BLUEPRINT** — PLE cannot move the VRAM wall | rc 0 | `5878a6cdcad04965cf15f4076d1a502f9fba0ff3152d76feab0708e83db963a0` |
| `sm89-dense-head.patch` | `engine/src/kernels/cuda/native_mmvq.cu` | **EXPLORATORY** — head arm neutral | rc 0 | `319834ff0620b412a315a8d29776259f18dd8081a2f65ea5d004f8758f49d46e` |
| `sm89-down-512.patch` | `engine/src/kernels/cuda/iq_kernels.cu` | **EXPLORATORY** — 16-lane row dot, no adopted win | rc 0 | `900c9a70a3ee9cff19bfdd013b69854380206ac0ac8450062f1503239645b657` |
| `sm89-hc-fusion.patch` | `engine/src/core/verify.cpp` | **EXPLORATORY** — `hcfuse` neutral | rc 0 | `d9fe864824097f0455bb5253f35d650771c6a4f905ad33be7fae44a58eceb612` |
| `sm89-hc-q4.patch` | 6 files: `weights.hpp`, `fused_gr.hpp`, `native_dense.cpp`, `verify.cpp`, `fused_gr.cu`, `prefill.cpp` | **REJECTED** — +320 MiB, but quality regression | rc 0 | `a5db0b184a6ebaaf2f4e36ed15e4a55bf5cf9d81b20a7310d58961d9984db442` |
| `sm89-hc-q6-or-mixed.patch` | same 6-file set | **REJECTED** — parity FAIL + `long_edit` collapse | rc 0 | `a92780d34b236d787c306e1a0b60c9f54228061978dab2a6da22de6fd89de2f2` |
| `verify-stage-timer.patch` | `verify.hpp`, `verify.cpp`, `generate.cpp` | **REJECTED — CORRUPT** | **rc 128: corrupt patch at line 60** | `3f869fcdcf1438753231b1ef82ea8262c7ede146e2f8d680f695872b94500448` |
| `verify-zero-sync-or-graph.patch` | `engine/src/core/verify.cpp` | **REJECTED** — neutral/regressing prefetch arm | rc 0 | `6f7942c325d7ec7ca8ff786223f08cdd1c4c77578a08896a635dac6ef186ebcc` |

## Why each one is here

| file | evidence |
|---|---|
| `cicb-engine.patch` | ESC-003 §4: `q4_wide16` = `aed0711` + this patch + `-DSTRATA_WINDOW_MAX_T=16`. GDN parity **12/12 identical**, prefill −21 %, but the decode tax is **0.171 → 0.151/0.135** and `STRATA_CICB_WINDOWS` moves it the wrong way. 16 slots pay at 4K only. Not adopted. |
| `cicb-server.patch` | Server-side half of CICB (prompt-cache guard). The experiment ran a **copy** at `swarm/phase2b/server_cicb.py`; production `control/serve/server.py` was never edited. |
| `iq2-down-proj.patch` | Kernel blueprint for IQ2-family down projections. Kept as a blueprint; no measured adoption in this campaign. |
| `ple-windows-io.patch` | PLE residency / streaming I/O blueprint. Zeta measured the PLE table as SSD/RAM-streamed, not VRAM-resident, so precision there cannot move the VRAM wall. |
| `sm89-dense-head.patch` | Arm A `head` (`STRATA_HEAD_ROWS2=1`): −0.5 / +0.7 / −0.6 % on prose/code/agentic; all overlaps. Neutral, not adopted. |
| `sm89-down-512.patch` | Arm A `grv3`/16-lane sub-warp down dot. Within ±1.1 %, all overlapping. Neutral, not adopted. |
| `sm89-hc-fusion.patch` | Arm A `hcfuse` (`STRATA_HC_FUSE_ADA=1`): −0.1 / +1.5 / −0.2 %. Neutral, not adopted. |
| `sm89-hc-q4.patch` | **A real defect was found and repaired, then the patch was still rejected.** Pre-fix: `delta/quality.py` **0/72**, ids diverging at position 0. The bad `__shfl_xor_sync(0xffffffffu, …)` inside `if ((lane & 1) == 0)` was fixed; after the fix quality was **60/72 vs 63/72**, with `agentic_stock_value` **3/3 → 0/3** in every regressed trial. Pooled McNemar p = 0.25, but a 100 % single-task collapse is a capability loss, not noise. |
| `sm89-hc-q6-or-mixed.patch` | ESC-004 §3: **+300 slots / +288 MiB**, but `--deterministic` parity **FAIL**, and replicated `n=3` runs collapsed `long_edit_debug` 3/3 → **0/3**, `json_strict_build` 3/3 → **0/3**, `long_edit` 3/6 → **0/6**. The compile-blocking hunk-anchor defect was repaired before judging; the patch was then reverted cleanly. |
| `verify-stage-timer.patch` | Instrumentation (`STRATA_STAGE_PROFILE=1`). **Structurally corrupt**: the hunk beginning at line 60 has counts that do not match its body, so `git apply --check` exits 128. Preserved as-is; not repaired. |
| `verify-zero-sync-or-graph.patch` | L2 next-layer prefetch in the all-resident graph. The hunk counts (`-1769,9` / `-3294,6` for 6- and 8-line hunks) were repaired on disk in the source tree; the arm then passed bitwise parity 3/3 but was neutral, and the related `R1` arm regressed with non-overlapping ranges. |

## The parity law that produced these verdicts

A change is adoptable only if it passes **bitwise `--deterministic` parity** and does not regress
quality on replicated runs. Neutral patches are not committed ("Parity Law"); they are kept here
so the campaign does not re-test them. The accepted `aed0711` change passes because it removes a
copy the runtime never reads — it changes VRAM, not arithmetic.

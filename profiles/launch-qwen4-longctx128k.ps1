# launch-qwen4-longctx128k.ps1 -- the long-context champion, 128K window.
#
# MEASURED (Phase 3, raw/phase3/longctx-hyb_mtp2_off-*.json, n=3 clean + 1 discarded warmup,
# INT8 KV, Hybrid + Patched MTP, 122,748 occupied tokens = 93.6% of the window):
#   4.667 ms/round median (4.643 worst), 214.3 tok/s decode, acceptance 1.000,
#   warm TTFT 452 ms, prefill 3,423 tok/s, **5/5 needles at every depth (0.10..0.90)**.
#   At 64K: 4.647 ms/round, 215.2 tok/s, 5/5 needles, warm TTFT 362 ms.
#
# THE RESIDENCY TRADE, stated because it is the one honest caveat here:
#   fp16 KV at 128K is ~2.7 GiB of K/V. With INT8 KV the window fits but the expert cache
#   shrinks: 10,240 slots (fully resident) -> 9,887 without MTP -> 8,755 with it.
#   Control run (INT8, no MTP): 7.394 ms/round at 9,887 slots. So MTP costs 1,132 slots and
#   still wins 7.394 -> 4.667 ms/round (-36.9%) on this workload: the drafter saves far more
#   than the evicted experts cost. If you need full residency at 128K instead of speed, drop
#   --mtp (measured: 135.3 tok/s, still 5/5 needles).
#
# Requires: ~10 GiB VRAM, 128K INT8 KV, packs/pack-IQ2_S shard, work/mtp-rt.
# The engine refuses a prompt that does not fit rather than truncating, and it uses the real
# tokenizer, so size by tokens (suite_longctx sizes to 0.94 of the window; 3.9 chars/token was
# the bug that made 128K read as "unmeasured" in Phase 2A).
#
#   powershell -ExecutionPolicy Bypass -File <BENCH_ROOT>\profiles\launch-qwen4-longctx128k.ps1
param([switch]$RenderOnly)

. (Join-Path $PSScriptRoot '_common.ps1')

Start-Qwen4 -Name 'qwen4-longctx128k' -RenderOnly:$RenderOnly `
    -Exe $ExeCampaign -Pack $PackHybrid -Trunk $TrunkHybrid `
    -Tokenizer (Join-Path $PackHybrid 'tokenizer') `
    -ModelName 'qwen4-hybrid' -Parallel 1 -Port 19501 `
    -EngineArgs @(
        '--pack',                 $PackHybrid,
        '--native',               $TrunkHybrid,
        '--native-dense-gguf',    $TrunkHybrid,
        '--ple-gguf',             $Ple,
        '--expert-profile',       $Profile,
        '--expert-cache',         'auto',
        '--prefill',              '4096',
        '--max-context',          '131072',
        '--kv',                   'int8',
        '--spec',                 '2',
        '--mtp',                  $MtpRt,
        '--spec-min-p',           '0.5',
        '--suffix-draft',         '0',
        '--vram-reserve-mib',     '768',
        '--prompt-cache',         '4',
        '--conversation-cache-mib', '1024'
    )

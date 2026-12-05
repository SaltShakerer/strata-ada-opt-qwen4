# launch-qwen4-fleet12.ps1 -- the concurrent fleet champion (12 slots, 4K lane context).
#
# MEASURED (Phase 3, raw/phase3/fleet-base-4k-*.json, n=3 clean + 1 discarded warmup, Hybrid +
# INT8 KV, 12 distinct ~4K lane prompts, 256 new tokens each, all 12 lanes admitted 12/12):
#   s4   284.9 aggregate tok/s (worst 282.7)   337.5 decode-only   11.93 ms/batch round
#   s8   312.8 aggregate tok/s (worst 312.4)   379.4 decode-only   21.31 ms/batch round
#   s12  187.1 aggregate tok/s (worst 170.4)   447.5 decode-only   36.60 ms/batch round
#   Experts stay 10,240/10,240 resident in every row (INT8 KV), ~1,205 MiB VRAM free at 12.
#
# READ THIS BEFORE RUNNING 12 SLOTS AT 16K: at 16K lane context the same sweep measures 232.5 /
# 232.2 / **84.3** aggregate tok/s for 4 / 8 / 12 slots -- 12 slots regress badly because the
# 12 lanes' prefills no longer fit. Phase 2B saw the same wall. Use 8 slots above 4K.
#
# --batch-mtp IS DELIBERATELY OMITTED. It was measured (raw/phase3/fleet-bmtp-4k-*.json) and
# REGRESSES at every slot count: 253.8 / 249.3 / 245.8 aggregate tok/s vs 284.9 / 312.8 /
# 187.1, and 13.37 / 27.32 / 41.40 ms/batch round vs 11.93 / 21.31 / 36.60. The engine does
# arm the slot drafters ("--batch-mtp: 12 slot drafters on CUDA0"), but a burst that finishes
# its 256 tokens in one round never gives the drafter a round to land in ("drafts accepted
# 0 of 0"), while the per-slot drafter state still costs 299-1315 expert slots
# (8,792 vs 10,240 at 12). Add it only for multi-round per-slot workloads and re-measure.
#
# The q4_wide16 build is the 16-row window variant of the SAME source commit; at 12 slots it
# is what the numbers above come from, so it is the binary this profile launches.
#
#   powershell -ExecutionPolicy Bypass -File <BENCH_ROOT>\profiles\launch-qwen4-fleet12.ps1
#   powershell -ExecutionPolicy Bypass -File <BENCH_ROOT>\profiles\launch-qwen4-fleet12.ps1 -Slots 8
param([int]$Slots = 12, [switch]$RenderOnly)

. (Join-Path $PSScriptRoot '_common.ps1')

# Above 4K lane context the fleet must shrink: 12 lanes' prefills do not fit at 16K.
$LaneCtx = 4096
if ($Slots -gt 8) {
    Write-Host "NOTE: 12 slots is measured at 4K lane context only; above that it regresses." -ForegroundColor Yellow
}

Start-Qwen4 -Name "qwen4-fleet$Slots" -RenderOnly:$RenderOnly `
    -Exe $ExeWide16 -Pack $PackHybrid -Trunk $TrunkHybrid `
    -Tokenizer (Join-Path $PackHybrid 'tokenizer') `
    -ModelName 'qwen4-hybrid' -Parallel $Slots -Port 19502 `
    -EngineArgs @(
        '--pack',                 $PackHybrid,
        '--native',               $TrunkHybrid,
        '--native-dense-gguf',    $TrunkHybrid,
        '--ple-gguf',             $Ple,
        '--expert-profile',       $Profile,
        '--expert-cache',         'auto',
        '--prefill',              '4096',
        '--max-context',          "$LaneCtx",
        '--kv',                   'int8',
        '--spec',                 '2',
        '--suffix-draft',         '0',
        '--vram-reserve-mib',     '768',
        '--batch',                "$Slots",
        '--prompt-cache',         '4',
        '--conversation-cache-mib', '1024'
    )

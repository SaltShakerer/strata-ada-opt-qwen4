# launch-qwen4-interactive.ps1 -- the single-stream / interactive champion.
#
# MEASURED (Phase 3, raw/phase3/interactive-*.json, n=3 clean + 1 discarded warmup):
#   Hybrid + Patched MTP, 6-turn 3.2K->8.1K conversation:
#     4.679 ms/round median (4.856 worst), 213.7 tok/s decode, acceptance 0.927,
#     cold TTFT 1393 ms, warm TTFT 971 ms, 10,240 experts resident, ~1,757 MiB VRAM free.
#   Reference on the same transcript: Hybrid w/o MTP 5.210 ms/round / 192.1 tok/s (Phase 2A),
#   IQ2_S 6.380 / 156.8, Inkling SQ-10 16.520 / 60.5.
#
# WHY --suffix-draft 0: it removes the prompt-lookup drafter, leaving the MTP as the only
# drafter. Phase 2B measured the lookup window drifting tpr 1.0<->3.73 on identical input,
# which is what made Phase 1's spec numbers unstable. Parity: the accepted sequence is
# bit-identical to plain greedy decode (swarm/phase2b/armB_parity.py: mtp_k2 3/3 PASS on ids).
#
# Requires: packs/pack-IQ2_S shard, work/mtp-rt, ~10 GiB VRAM free. On a 16 GiB card the
# experts stay 100% resident only with --vram-reserve-mib 768 (do NOT lower it: below the
# engine's floor it pages and every number becomes a WDDM artifact, see CORRECTION-WDDM.md).
#
#   powershell -ExecutionPolicy Bypass -File <BENCH_ROOT>\profiles\launch-qwen4-interactive.ps1
#   ... -RenderOnly    # write the config and exit (no engine, useful for inspection/CI)
param([switch]$RenderOnly)

. (Join-Path $PSScriptRoot '_common.ps1')

Start-Qwen4 -Name 'qwen4-interactive' -RenderOnly:$RenderOnly `
    -Exe $ExeCampaign -Pack $PackHybrid -Trunk $TrunkHybrid `
    -Tokenizer (Join-Path $PackHybrid 'tokenizer') `
    -ModelName 'qwen4-hybrid' -Parallel 1 -Port 19500 `
    -EngineArgs @(
        '--pack',                 $PackHybrid,
        '--native',               $TrunkHybrid,
        '--native-dense-gguf',    $TrunkHybrid,
        '--ple-gguf',             $Ple,
        '--expert-profile',       $Profile,
        '--expert-cache',         'auto',
        '--prefill',              '4096',
        '--max-context',          '32768',
        '--kv',                   'fp16',
        '--spec',                 '2',
        '--mtp',                  $MtpRt,
        '--spec-min-p',           '0.5',
        '--suffix-draft',         '0',
        '--vram-reserve-mib',     '768',
        '--prompt-cache',         '4',
        '--conversation-cache-mib', '1024'
    )

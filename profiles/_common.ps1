# profiles/_common.ps1 -- shared launcher body for the Qwen4 Phase 3 profiles.
#
# RELEASE-REPO COPY (strata-ada-opt-qwen4/profiles).
# Differences from the campaign's original profiles/_common.ps1 are deliberate and documented
# in profiles/README.md:
#   1. The bench root is portable: $env:STRATA_BENCH_ROOT, else C:\Strata-Qwen4-Bench when it
#      exists, else the parent of this profiles\ directory. No personal path is hardcoded.
#   2. Stop logic is strengthened: graceful termination first, then a bounded force path, then
#      a verified child-process check that refuses to report success while a strata.exe that
#      belongs to this profile is still alive (r-011 C7: the engine was briefly resident after
#      the stop was announced).
#
# Dot-source this, then call `Start-Qwen4 -Name <tag> ... -EngineArgs @(...) -Parallel <n>`.
# It writes <name>.cfg.json beside itself and starts the campaign control server on that
# config, exactly the way every benchmark in this campaign ran the engine:
#     python -m serve.server --engine strata --config <cfg> --host 127.0.0.1 --port <p> --no-api-key
# The control server applies the pack's chat template and exposes /v1/chat/completions.

$ErrorActionPreference = 'Stop'

function Resolve-StrataBenchRoot {
    if ($env:STRATA_BENCH_ROOT -and (Test-Path -LiteralPath $env:STRATA_BENCH_ROOT)) {
        return (Resolve-Path -LiteralPath $env:STRATA_BENCH_ROOT).Path
    }
    $standard = 'C:\Strata-Qwen4-Bench'
    if (Test-Path -LiteralPath $standard) { return $standard }
    # release-repo layout: <BENCH_ROOT>\profiles\_common.ps1
    return (Split-Path -Parent $PSScriptRoot)
}

$Bench    = Resolve-StrataBenchRoot
$Control  = Join-Path $Bench 'control'
$Profiles = Split-Path -Parent $MyInvocation.MyCommand.Path

# verified binaries. q4_campaign: single-stream / long-context (measured in Phase 2B/2C).
# q4_wide16: the 16-row window build (same source, -DSTRATA_WINDOW_MAX_T=16) for fleets.
$ExeCampaign = Join-Path $Bench 'src\strata\engine\build\q4_campaign\strata.exe'
$ExeWide16   = Join-Path $Bench 'src\strata\engine\build\q4_wide16\strata.exe'

$PackIQ2S    = Join-Path $Bench 'packs\pack-IQ2_S'
$TrunkIQ2S   = Join-Path $Bench 'work\trunk40.gguf'
$PackHybrid  = Join-Path $Bench 'swarm\zeta\pack-hybrid'
$TrunkHybrid = Join-Path $Bench 'swarm\zeta\pack-hybrid\trunk40.gguf'
$Ple         = Join-Path $Bench 'models\Qwen4-35B-A3B-UD-IQ2_S-00002-of-00002.gguf'
$Profile     = Join-Path $Bench 'work\expert-profile-40x256.bin'
$MtpRt       = Join-Path $Bench 'work\mtp-rt'

function Assert-Paths([string[]]$Paths) {
    foreach ($p in $Paths) {
        if (-not (Test-Path -LiteralPath $p)) { throw "missing required path: $p" }
    }
}

function Get-Qwen4EngineProcesses {
    param([int]$Port, [int]$ServerPid)
    @(Get-CimInstance Win32_Process -Filter "Name='strata.exe'" -ErrorAction SilentlyContinue |
        Where-Object {
            ($ServerPid -gt 0 -and $_.ParentProcessId -eq $ServerPid) -or
            ($_.CommandLine -and $_.CommandLine.Contains([string]$Port))
        })
}

function Wait-Qwen4ProcessGone {
    param([scriptblock]$Probe, [int]$TimeoutMs)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    while ($sw.ElapsedMilliseconds -lt $TimeoutMs) {
        if (@(& $Probe).Count -eq 0) { return $true }
        Start-Sleep -Milliseconds 200
    }
    return (@(& $Probe).Count -eq 0)
}

function Stop-Qwen4Tree {
    # Graceful first (taskkill without /F), then force, then verify. Returns any survivors.
    param([int]$Port, [int]$ServerPid, [int]$GracefulMs = 3000, [int]$ForceWaitMs = 10000)
    $probe = { Get-Qwen4EngineProcesses -Port $Port -ServerPid $ServerPid }

    $started = @(& $probe)
    if ($ServerPid -gt 0) { taskkill /PID $ServerPid /T 2>&1 | Out-Null }
    foreach ($p in $started) { taskkill /PID $p.ProcessId 2>&1 | Out-Null }
    if (Wait-Qwen4ProcessGone -Probe $probe -TimeoutMs $GracefulMs) {
        Write-Host 'stop: graceful exit verified (engine and server gone)'
        return @()
    }

    if ($ServerPid -gt 0) { taskkill /F /PID $ServerPid /T 2>&1 | Out-Null }
    foreach ($p in @(& $probe)) { taskkill /F /PID $p.ProcessId /T 2>&1 | Out-Null }
    if (Wait-Qwen4ProcessGone -Probe $probe -TimeoutMs $ForceWaitMs) {
        Write-Host "stop: force exit verified after $GracefulMs ms grace"
        return @()
    }
    return @(& $probe)
}

function Start-Qwen4 {
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][string]$Exe,
        [Parameter(Mandatory)][string]$Pack,
        [Parameter(Mandatory)][string]$Trunk,
        [Parameter(Mandatory)][string]$Tokenizer,
        [Parameter(Mandatory)][string[]]$EngineArgs,
        [int]$Parallel = 1,
        [int]$Port = 19500,
        [string]$ModelName = 'qwen4',
        [switch]$RenderOnly
    )
    Assert-Paths @($Exe, $Pack, $Trunk, $Tokenizer, $Ple, $Profile)

    $exeDir = Split-Path -Parent $Exe
    $cfgPath = Join-Path $Profiles "$Name.cfg.json"
    $logDir  = Join-Path $Profiles 'logs'
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null

    # every engine flag appears exactly once: the engine honours the LAST occurrence, so a
    # duplicated flag is a silent way to measure something other than what the file says.
    $cfg = [ordered]@{
        exe        = $Exe
        args       = $EngineArgs
        cwd        = $exeDir
        tokenizer  = $Tokenizer
        model_name = $ModelName
        arch       = 'qwen4exp_q4_lite'
        log        = (Join-Path $logDir "$Name.engine.log")
        lib_dirs   = @($exeDir)
        port       = $Port
        parallel   = $Parallel
        gpu        = 0
        gpus_asked = $true
        drafting   = $(if ($EngineArgs -contains '--mtp') { 'mtp' } else { 'off' })
    }
    $cfg | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $cfgPath -Encoding UTF8
    Write-Host "config : $cfgPath"
    Write-Host "engine : $Exe"
    Write-Host "slots  : $Parallel    port: $Port"

    if ($RenderOnly) { return $cfgPath }

    # The control server spawns strata.exe as a child. Killing only the server (Ctrl+C, or the
    # launcher's window closing) can leave the engine resident, and a resident engine is
    # measured contention for every other run (CONTENTION-FAILURE.md). So the engine is bound
    # to this process tree: whatever ends the server also ends it -- and the stop is VERIFIED.
    Write-Host "serving: http://127.0.0.1:$Port/v1  (Ctrl+C to stop)"
    Push-Location $Control
    $py = $null
    $leftover = @()
    try {
        $py = Start-Process -FilePath 'python' -NoNewWindow -PassThru -ArgumentList @(
            '-m','serve.server','--engine','strata','--config',$cfgPath,
            '--host','127.0.0.1','--port',"$Port",'--no-api-key')
        $py.WaitForExit()
    }
    finally {
        $serverPid = $(if ($py) { $py.Id } else { 0 })
        $leftover = @(Stop-Qwen4Tree -Port $Port -ServerPid $serverPid)
        Pop-Location
        if ($leftover.Count -eq 0) {
            Write-Host 'stopped: profile engine and control server are down'
        }
    }
    # A surviving engine contaminates the next run, so this is a hard failure, not a warning.
    if ($leftover.Count -gt 0) {
        $pids = ($leftover | ForEach-Object { $_.ProcessId }) -join ','
        throw "stop verification FAILED: strata.exe still alive for port $Port (pids $pids)"
    }
}

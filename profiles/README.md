# Qwen4-35B-A3B launch profiles — release-repo copy

RTX 4090 Laptop, 16 GiB VRAM, sm_89, Windows 11 WDDM. These are the three configurations the
campaign measured to be worth shipping. They are copied from the campaign's `profiles/` and made
portable; the original tree at `C:\Strata-Qwen4-Bench\profiles\` was not modified.

Each launcher writes `<name>.cfg.json` beside itself and starts the campaign control server on it
(`python -m serve.server --engine strata --config <cfg> --host 127.0.0.1 --port <p> --no-api-key`),
so the pack's chat template is applied and `/v1/chat/completions` is exposed — the same path the
benchmarks and the agents use.

## 0. Portability and differences from the campaign copies

The release copies are **not byte-identical** to `C:\Strata-Qwen4-Bench\profiles\`; every change is
listed here.

1. **Bench root is resolved, never hardcoded.** `_common.ps1` resolves, in order:
   1. `$env:STRATA_BENCH_ROOT`, when set and existing;
   2. `C:\Strata-Qwen4-Bench`, when that directory exists;
   3. the parent of the `profiles\` directory (release-repo layout).
   Every engine, pack, model, profile and tokenizer path is derived from that root.
2. **No personal path.** The original README's rollback section named a personal install
   (a personal `Documents\Strata` install); here it is the placeholder `<STRATA_INSTALL_ROOT>`.
3. **`*.cfg.json` are templates.** They are valid JSON with the bench root written as the literal
   token `<BENCH_ROOT>` and a `_template` / `_note` pair explaining that. The launchers overwrite
   `<name>.cfg.json` with a fully materialised config on every run; to materialise one without
   starting the engine:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\launch-qwen4-interactive.ps1 -RenderOnly
   ```
4. **Stop logic strengthened** (see §4). This addresses review item `r-011` C7.

## 1. Quick start

```powershell
# single-stream / interactive (Hybrid + Patched MTP) -- the default choice
powershell -ExecutionPolicy Bypass -File .\launch-qwen4-interactive.ps1

# 128K long context (Hybrid + INT8 KV + Patched MTP)
powershell -ExecutionPolicy Bypass -File .\launch-qwen4-longctx128k.ps1

# concurrent fleet, 12 slots at 4K lane context (q4_wide16 build)
powershell -ExecutionPolicy Bypass -File .\launch-qwen4-fleet12.ps1
powershell -ExecutionPolicy Bypass -File .\launch-qwen4-fleet12.ps1 -Slots 8   # safer above 4K

# write the config only, start nothing
powershell -ExecutionPolicy Bypass -File .\launch-qwen4-interactive.ps1 -RenderOnly
```

## 2. Measured performance

n=3 clean reps, rep 0 discarded as a cold-cache warmup. `ms/round` is the prompt-invariant number;
`tok/s` follows from `tokens/round` and is reported beside it, never alone (`MEASUREMENT-LAW.md`).
`--vram-reserve-mib 768` on every profile.

| profile | workload | ms/round med (worst) [HTTP: ms/tok]* | decode tok/s | acceptance | VRAM free | experts |
|---|---|---|---|---|---|---|
| interactive | 6-turn 3.2K→8.1K conversation | **4.679** (4.856)* | **213.7** (205.9) | 0.927 | 1,757 MiB | 9,731/10,240 (95.0%) |
| longctx 128K | 122,748 occupied tok, 5/5 needles | **4.667** (4.795)* | **214.3** (208.5) | 1.000 | 1,733 MiB | 8,755/10,240 (85.5%) |
| longctx 64K | 65,298 occupied tok, 5/5 needles | **4.647** (4.871)* | **215.2** (205.3) | 0.958 | 1,733 MiB | 8,755/10,240 (85.5%) |
| fleet s4 @4K | 4 lanes, distinct prompts | 11.93 ms/batch (—) | 284.9 agg / 337.5 dec | — | 2,261 MiB | 10,240/10,240 |
| fleet s8 @4K | 8 lanes | 21.31 (—) | 312.8 agg / 379.4 dec | — | 1,215 MiB | 10,240/10,240 |
| fleet s12 @4K | 12 lanes, 12/12 admitted | 36.60 (—) | 187.1 agg / 447.5 dec | — | 1,205 MiB | 10,240/10,240 |

\*On HTTP `server.py` single-stream runs (`interactive`, `longctx`), `rounds` is `null` in the server payload so harness `ms/round` equals **`ms/token`** (`tpr=1.0` reported). Direct CLI Arm B runs (`RESULTS.md §5`) hold `10,240/10,240` experts with true multi-token verify rounds.

Reference points on the same transcripts: Hybrid without MTP 5.205 ms/round / 192.1 tok/s
(Phase 2A), IQ2_S 6.377 / 156.8, Inkling SQ-10 16.516 / 60.5. Warm 8-agent × 4-turn fleet:
173.2 aggregate tok/s, 295.7 decode-only, 28.95 ms/batch.

> **Label caveat (`suite_longctx.summarise`).** That function's `ms_per_round_worst` field is
> computed with `min()`, so it prints a *best* case, not a worst case. The "worst" column above is
> the true maximum recomputed from the rows. The copy in `../scripts/suite_longctx.py` is verbatim
> and retains the bug; see `../scripts/README.md`.

## 3. Flags that matter, and why each one is there

| flag | why |
|---|---|
| `--mtp work\mtp-rt --spec 2 --spec-min-p 0.5` | the patched drafter. With 100 % residency it is −18.7 % prose / −32.5 % code / −19.0 % agentic per token, and its accepted sequence is **bit-identical** to plain greedy decode (`--deterministic`, `mtp_k2` 3/3 PASS on token ids). |
| `--suffix-draft 0` | removes the prompt-lookup drafter so the MTP is the only drafter. The lookup window drifts tpr 1.0↔3.73 on identical input; without this the measurement is the prompt's draftability, not the engine. |
| `--vram-reserve-mib 768` | the campaign reserve. Do **not** lower it below the engine's floor: it pages and every number becomes a WDDM artifact (`CORRECTION-WDDM.md`). |
| `--kv int8` (long context, fleet) | fp16 K/V at 128K is ~2.7 GiB. INT8 makes the window fit; the trade is documented below. |
| `--batch 12` (fleet) | the control server only admits concurrent requests when `--batch` is set. |

## 4. Stop hygiene fix (review item `r-011` C7)

The campaign's original `finally` block killed the server with `taskkill /F /T` and then printed
"stopped" immediately. In `r-011` C7 an engine process was observed **briefly alive after the stop
was announced** — a race between `taskkill` and process teardown, and a correctness problem because
a resident engine contaminates the next measurement (`CONTENTION-FAILURE.md`).

The release copy changes the stop path in three ways, without touching the original tree:

1. **Graceful first.** `Stop-Qwen4Tree` sends `taskkill` **without** `/F` to the server tree and to
   every matching engine, waits up to 3 s, and only then forces.
2. **Bounded force.** The force path targets the server tree and every engine that either descends
   from the server PID or carries this profile's port on its command line.
3. **Verified exit.** `Wait-Qwen4ProcessGone` polls every 200 ms for up to 10 s after the force. If
   a `strata.exe` still matches, `Start-Qwen4` **throws** (`stop verification FAILED: … pids …`)
   instead of printing a false success. A surviving engine is a hard failure, not a warning.

The engine match is deliberately narrow (server-descendant **or** port-tagged command line), so a
different profile's engine on another port is never killed by this launcher.

## 5. Three honest caveats

1. **128K costs expert residency.** With INT8 KV the window fits but the cache shrinks:
   10,240 slots (fully resident) → **9,887** without MTP → **8,755** with it. MTP is still the
   right choice there — a control run at 9,887 slots measured 7.394 ms/round, so the drafter
   buys −36.9 % while costing 1,132 slots. If full residency matters more than speed at 128K,
   drop `--mtp` (135.3 tok/s, still 5/5 needles).
2. **12-slot fleets are 4K-only.** The same sweep at 16K lane context measures 232.5 / 232.2 /
   **84.3** aggregate tok/s for 4 / 8 / 12 slots. Above 4K, use 8.
3. **`--batch-mtp` is not in any profile: it was measured and it does not beat base.** 253.8 /
   249.3 / 245.8 aggregate tok/s vs 284.9 / 312.8 / 187.1, and 13.37 / 27.32 / 41.40 ms/batch
   round vs 11.93 / 21.31 / 36.60 at 4K (`raw/phase3/fleet-bmtp-4k-*.json`). The engine does arm
   the slot drafters, but a burst that finishes in one round never gives them a round to land in
   (`drafts accepted 0 of 0`) while the per-slot state still costs 299–1,448 expert slots.
   *It does win one cell:* 16K/12 slots, 198.5 vs base's collapsed 84.3 — but that only recovers a
   pathological configuration to about the 8-slot level, and base still wins at 4 and 8 slots.

## 6. Rollback

`q4-ada-opt` is at **`aed0711`** and carries **no engine patch from Phase 3** — the only source
change attempted (`STRATA_HC_Q6=1`) was rejected and reverted (§ESC-004). The shipped engine is the
stock release plus the accepted `aed0711` MTP drafter change (`../patches/0001-…patch`):

```powershell
# 1. the shipped production engine -- verified byte-identical to the SHA256SUMS-verified archive
#    engine\strata-q4-lite-0.1.74-windows-x86_64-cuda-cuda13.tar.gz
#    sha256 87f86389063049b389366ec0d80b038e5c95ce36265fac364828d2cde94eefe7
Get-FileHash $env:STRATA_BENCH_ROOT\engine\strata.exe -Algorithm SHA256

# 2. the source tree: nothing to revert, but this is the clean point
cd $env:STRATA_BENCH_ROOT\src\strata; git checkout 119f81f   # the pre-campaign base
#    or stay at the campaign head:
git checkout aed0711

# 3. rebuild either binary from that commit
$env:STRATA_BENCH_ROOT\build_q4.bat                       # q4_campaign (single-stream/128K)
$env:STRATA_BENCH_ROOT\swarm\phase2b\build_wide16.bat     # q4_wide16 (fleets)
```

`<STRATA_INSTALL_ROOT>`, `C:\NInfer` and `<BENCH_ROOT>\control\serve\server.py` were never
modified; `raw/phase3/integrity-audit.json` records that check.

## 7. Hardware

RTX 4090 Laptop, 16 GiB VRAM, 31.65 GiB RAM, CUDA 13.4, Windows 11 (WDDM). The Hybrid pack faults
gate/up from a 10.08 GiB IQ1_M shard, so the mapped source set is ~35 GiB against 31.65 GiB of RAM —
that is why the preflight insists on 6 GiB free RAM before every launch.

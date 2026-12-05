# Benchmark and evaluation harnesses — release-repo copies

Provenance: `C:\Strata-Qwen4-Bench\swarm\bench3way\`, `C:\Strata-Qwen4-Bench\swarm\gpulock.py`,
`C:\Strata-Qwen4-Bench\camp.py`, `C:\Strata-Qwen4-Bench\swarm\MEASUREMENT-LAW.md`,
`C:\Strata-Qwen4-Bench\swarm\zeta\`, `C:\Strata-Qwen4-Bench\swarm\phase2a\`,
`C:\Strata-Qwen4-Bench\swarm\phase2b\`, `C:\Strata-Qwen4-Bench\swarm\phase1\novel.py`,
`C:\Strata-Qwen4-Bench\swarm\delta\` and `C:\Strata-Qwen4-Bench\encode_prompt.py`.
Python 3.12 (CPython, Windows x64). The tokenizer helpers also need the `regex` package.

**Twenty-one Python files plus `MEASUREMENT-LAW.md`.** Seven Python files and the Markdown file are
byte-for-byte verbatim (eight files total); the other fourteen Python files were sanitized for the
personal/bench-root path, and a few carry small closure fixes so the shipped copies resolve their
helpers from `scripts\`. Every difference is recorded in §3.1. No other file was reformatted or
rewritten. Only non-source artifacts (`__pycache__/`, `logs/`, `raw/`, `work/`) and `.pyc` files were
excluded.

Every `.py` file here is validated with an in-memory `ast.parse(path.read_text(encoding="utf-8"))`
parse only — **never** `python -m py_compile`, and the repository carries **zero `.pyc` files**. The
harness copies are also safe to import with `PYTHONDONTWRITEBYTECODE=1` / `python -B`.

## 1. Why these files (dependency closure)

The four `suite_*` harnesses import `core.py`; `core.py` imports `camp.py` and `gpulock.py`; the
interactive and intelligence suites also import `conv.py` and `tasks_intelligence.py`. The
reproduction scripts (`armB.py`, `armB_parity.py`, `delta_quality.py`) and their helper modules are
now vendored here as well, so each script resolves its helpers **right beside itself in `scripts\`**:

```
suite_interactive.py ─┬─ core.py ─┬─ camp.py
suite_longctx.py      │           └─ gpulock.py
suite_concurrency.py  │
suite_intelligence.py ┴─ tasks_intelligence.py
suite_interactive.py ── conv.py
selftest.py ── every suite (offline proof, no GPU)

armB.py ─┬─ armA.py ── gpulock.py
         ├─ novel.py
         └─ encode_prompt.py
armB_parity.py ── armB.py, armA.py, gpulock.py
delta_quality.py ── common.py ─┬─ encode_prompt.py
                               └─ fasttok.py
serve.py ── common.py ── (external) <STRATA_BENCH_ROOT>\control\serve\server.py
```

The **Python import closure is self-contained**: the vendored sibling copies take precedence on
`sys.path`, so `armB.py`, `armB_parity.py` and `delta_quality.py` no longer need the source
`swarm/` tree merely to import their helpers. Execution is a separate matter — see §3. Running any
of these still needs the bench **data** (tokenizer vocab, packs, GGUF models, engine binaries) at
`STRATA_BENCH_ROOT`, and `delta_quality.py --auto-server` starts the **external** Strata control
server `<STRATA_BENCH_ROOT>\control\serve\server.py`, which is not part of this record package.

`analyze_quality.py` is fully standalone (stdlib only). `encode_prompt.py` and `fasttok.py` need the
`regex` package and the pack tokenizer files under `STRATA_BENCH_ROOT`.

## 2. Files, roles and CLI

| file | role | provenance |
|---|---|---|
| `core.py` | the measurement-law enforcement point: GPU lock, foreign-engine and free-RAM preflight, HTTP client, `ms/round` + `tpr`, `Session` lifecycle, artifacts. `python core.py status\|preflight`. | `swarm/bench3way/core.py`, **bench root sanitized (§3.1)** |
| `conv.py` | the fixed 6-turn agentic transcript (3.2K → 8.1K tokens, no filler). | `swarm/bench3way/conv.py` verbatim |
| `tasks_intelligence.py` | the 16-task bank, graders and `--selftest`. | `swarm/bench3way/tasks_intelligence.py`, **VS root + Windows SDK sanitized (§3.1)** |
| `suite_interactive.py` | fair 6-turn agentic comparison. `--engines qwen4,inkling,bonsai --reps 3 [--ctx N] [--max-tokens N] [--dry-run] [--report PATH]` | `swarm/bench3way/suite_interactive.py` verbatim |
| `suite_longctx.py` | 4K/16K/32K/64K/128K scaling + 5-needle retrieval. `--engines qwen4 --lengths 4096,16384,32768,65536,131072 --reps 3 [--ctx 131072] [--dry-run]` | `swarm/bench3way/suite_longctx.py`, **bench root sanitized + `import os` (§3.1)** |
| `suite_concurrency.py` | cold fleet burst and warm admission tax. `--engines qwen4 --arm burst\|warm\|both --slots 1,4,8,16 --reps 3 [--dry-run] [--report PATH]` | `swarm/bench3way/suite_concurrency.py` verbatim |
| `suite_intelligence.py` | 16 graded tasks, identical on every engine. `--engines … --reps 1 [--ctx N] [--only code,json] [--list] [--selftest] [--dry-run]` | `swarm/bench3way/suite_intelligence.py` verbatim |
| `selftest.py` | proves the analysis pipeline on synthetic rows; no GPU. | `swarm/bench3way/selftest.py` verbatim |
| `camp.py` | single source of truth for engine binaries, model artifacts and the canonical launch profile. | repo root `camp.py`, **bench root sanitized (§3.1)** |
| `gpulock.py` | atomic GPU file lock (`runs\GPU-LOCK`): one holder, stale-lock break, always released. | `swarm/gpulock.py`, **bench root sanitized (§3.1)** |
| `build_hybrid_pack.py` | builds the zero-copy hybrid expert pack (`swarm/zeta/pack-hybrid`) and writes `native_experts.txt` **v4** with a per-role shard column; hardlinks the two source GGUF shards and aborts if a GGUF hardlink fails (never silently copies source GGUFs); dense/index/tokenizer hardlink or copy. No CLI args (paths come from `STRATA_BENCH_ROOT`). | `swarm/zeta/build_hybrid_pack.py`, **bench root sanitized (§3.1)** |
| `armB.py` | Arm B (Hybrid 100 % residency + patched MTP), one asserted `--spec` per run. `--reps 3 --prompts prose,code,agentic --arms base,mtp_k2,mtp_k3,mtp_k4,mtp_k4_ch` | `swarm/phase2b/armB.py`, **bench root + `--arms` default + sibling `sys.path` (§3.1)** |
| `armB_parity.py` | bitwise parity gate: prepends `--deterministic`, feeds `work/p2b-parity-ids.txt`, requires the id sequence to equal the `base` arm. No CLI args. | `swarm/phase2b/armB_parity.py`, **bench root + sibling `sys.path` (§3.1)** |
| `armA.py` | Arm A kernel/prefetch A/B harness; exports the `ENGINE`, `RAW`, `VARIANTS`, `PROFILE`, `gate`, `parse`, `prompts`, `write_tokens` helpers that `armB.py` imports. | `swarm/phase2b/armA.py`, **bench root sanitized (§3.1)** |
| `novel.py` | seeded, non-repeating novel-text generator used for the Arm B prompts. | `swarm/phase1/novel.py`, **bench root sanitized + `import os` (§3.1)** |
| `encode_prompt.py` | the pack's byte-level BPE encoder (token ids). | repo root `encode_prompt.py`, **tokenizer path sanitized + `import os` (§3.1)** |
| `analyze_quality.py` | paired task-level comparison of two `delta/quality.py` runs; exact McNemar test on discordant tasks. `python analyze_quality.py <run-a.json> <run-b.json>` | `swarm/phase2a/analyze_quality.py` verbatim |
| `delta_quality.py` | the 24-task deterministic, programmatically graded quality suite (executed Python/JS, arithmetic, reasoning, JSON, agentic). `--base-url … \| --auto-server PROFILE [--only code] [--list] [--reps N]`. | `swarm/delta/quality.py`, **bench root + sibling `sys.path` + duplicate-assignment cleanup (§3.1)** |
| `common.py` | shared plumbing for the delta harnesses: atomic GPU lock, launch profiles, engine/logit I/O, tokenizer wrappers. Imported by `delta_quality.py` and `serve.py`. | `swarm/delta/common.py`, **bench root sanitized (§3.1)** |
| `fasttok.py` | fast per-pre-token byte-level BPE (matches llama.cpp; used for long haystacks). Imported by `common.py`. | `swarm/delta/fasttok.py`, **bench root sanitized + `import os` (§3.1)** |
| `serve.py` | starts the campaign Strata control server for a named profile (`--profile`, `--ctx`, `--batch`, `--port`). Imported by `delta_quality.py --auto-server`. | `swarm/delta/serve.py` verbatim (no absolute paths) |
| `MEASUREMENT-LAW.md` | why every row must carry `ms/round` and `tpr`; the 108 vs 234 tok/s example. | `swarm/MEASUREMENT-LAW.md` verbatim |

Every suite prints its own `--help`; `--dry-run` never launches an engine.

## 3. Machine-specific paths

The harnesses were written for one research box. Where a path is the bench root or a personal
toolchain location it is now environment-overridable; the defaults reproduce the campaign box.

| file | literal / override |
|---|---|
| `core.py`, `camp.py`, `gpulock.py`, `suite_longctx.py` | bench root: `STRATA_BENCH_ROOT` (default `C:\Strata-Qwen4-Bench`) |
| `build_hybrid_pack.py`, `armB.py`, `armB_parity.py`, `armA.py`, `delta_quality.py`, `common.py`, `fasttok.py`, `encode_prompt.py`, `novel.py` | bench root: `STRATA_BENCH_ROOT` (default `C:\Strata-Qwen4-Bench`) |
| `core.py` | the Inkling install root: `STRATA_INKLING_ROOT` (default `%USERPROFILE%\Documents\Strata`) |
| `core.py` | `C:\NInfer` (read-only Bonsai) and `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.4\bin` remain literal |
| `tasks_intelligence.py` | the VS2022 root: `STRATA_VS_DIR` (default `%USERPROFILE%\Documents\Codex\tools\VS2022`) |
| `tasks_intelligence.py` | Windows SDK root/version: `STRATA_WIN_SDK_ROOT` / `STRATA_WIN_SDK_VER` (defaults `C:\Program Files (x86)\Windows Kits\10` / `10.0.26100.0`) |

Consequence: to run these unchanged, place the bench at `C:\Strata-Qwen4-Bench` (as in
`../REPRODUCE.md`) or set the variables above. No credential, token or personal file is present.
`gpulock.py` and `core.py` also assume a Windows host (`tasklist`, `taskkill`, `nvidia-smi`).

The Python import closure resolves from `scripts\` itself. But execution still needs the bench
**data** under `STRATA_BENCH_ROOT` — the pack tokenizer (read at import by `encode_prompt.py` /
`fasttok.py`), the packs/GGUF models and the engine binaries. `delta_quality.py --auto-server`
additionally launches the external control server `<STRATA_BENCH_ROOT>\control\serve\server.py`
(via `serve.py`); that server is not shipped in this record package. `analyze_quality.py` needs
nothing but its two JSON arguments.

### 3.1 Sanitization and closure edits

All edits below are the **only** differences from the source files; each was validated with an
in-memory `ast.parse` (no `.pyc` written). The campaign machine's default for every override is the
same directory/path, so behavior is unchanged there.

**Bench-root parameterization** (`ROOT`/`HERE`/`BENCH`/`TOK`):

```diff
-ROOT = Path(r"C:\Strata-Qwen4-Bench")          # core.py, gpulock.py, novel.py, fasttok.py, common.py
+HERE = Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench"))
```

Applied in `core.py` (`ROOT`), `camp.py` (`HERE`), `gpulock.py` (`ROOT`), `common.py` (`HERE`),
`fasttok.py` (`HERE`), `novel.py` (`HERE`), `armA.py` (`BENCH`), and `encode_prompt.py`
(`TOK = Path(<bench root>) / "packs" / "pack-IQ2_S" / "tokenizer"`). `suite_longctx.py` had two
inline `Path(r"C:\Strata-Qwen4-Bench")` literals; both now use the same expression.

**Windows SDK parameterization** in `tasks_intelligence.py` (defaults preserved):

```diff
-SDKROOT = Path(r"C:\Program Files (x86)\Windows Kits\10")
-SDKVER = "10.0.26100.0"
+SDKROOT = Path(os.environ.get("STRATA_WIN_SDK_ROOT", r"C:\Program Files (x86)\Windows Kits\10"))
+SDKVER = os.environ.get("STRATA_WIN_SDK_VER", "10.0.26100.0")
```

**`import os` added** to `suite_longctx.py`, `fasttok.py`, `encode_prompt.py`, `novel.py` (they
previously did not import it and now need it for `os.environ`).

**Sibling helpers on `sys.path`** — `armB.py`, `armB_parity.py` insert their own directory last so
it takes precedence; `delta_quality.py`'s two inserts were reordered the same way:

```diff
+# prefer the vendored helpers that ship beside this script
+sys.path.insert(0, str(Path(__file__).resolve().parent))
```

**`armB.py` `--arms` default fixed** to match `ARMS` (the old default named arms that no longer
exist and crashed on default invocation):

```diff
-ap.add_argument("--arms", default="base,lookup1,mtp1,mtp2,mtp2ch")
+ap.add_argument("--arms", default="base,mtp_k2,mtp_k3,mtp_k4,mtp_k4_ch")
```

The module docstring's arm list was updated to the same five arms.

**`delta_quality.py` duplicate assignment removed.** `Client.__init__` assigned `self.model = model`
twice (lines 72 and 76 in the source); the redundant second assignment is gone. No behavior change:

```diff
         self.extra_body = extra_body or {}
-        self.model = model
```

`conv.py`, `suite_interactive.py`, `suite_concurrency.py`, `suite_intelligence.py`, `selftest.py`,
`analyze_quality.py`, `serve.py` and `MEASUREMENT-LAW.md` are byte-identical to the source copies.

## 4. Known defect: `suite_longctx.summarise` mislabels its minimum

`suite_longctx.py` lines 336–338:

```python
def _worst(rows, path):
    vals = [v for r in rows if (v := _dig(r, path)) is not None]
    return round(min(vals), 3) if vals else None
```

`summarise()` uses `_worst("warm.ms_per_round")` for `ms_per_round_worst`. `_worst` returns the
**minimum**, which is the opposite direction for a latency column, so the published
`ms_per_round_worst` is a *best* case. It is correct for `decode_worst` (a trough in tok/s is the
worst case), which is why one helper served both fields.

This is a reporting defect, not a measurement defect: every per-row value in the raw JSON is
correct. The campaign's published tables recomputed the true maximum from the rows (128K 4.795,
64K 4.871 ms/round). The copy here **still contains the bug** (only its bench-root paths and
`import os` were changed); the correct post-processing is `max()` over `warm.ms_per_round`, and any
figure taken from `ms_per_round_worst` should be recomputed. It is listed as a one-line fix in
`ESC-004` §5 carry-forward 3.

## 5. Running the quality suite

The quality harness is copied here as `delta_quality.py` (sanitized, §3.1). Its helper modules
(`common.py`, `fasttok.py`, `encode_prompt.py`, `serve.py`) are vendored in `scripts\`, so the
import resolves from the record package; execution still needs the bench data and, for
`--auto-server`, the external control server:

```bat
cd C:\Strata-Qwen4-Bench
python strata-ada-opt-qwen4\scripts\delta_quality.py --auto-server fp16_filled
python strata-ada-opt-qwen4\scripts\delta_quality.py --base-url http://127.0.0.1:9411/v1 --model qwen4-hybrid
:: paired comparison of two runs:
python strata-ada-opt-qwen4\scripts\analyze_quality.py run-a.json run-b.json
```

`--auto-server` calls `serve.start(...)`, which launches `<STRATA_BENCH_ROOT>\control\serve\server.py`
(the campaign's own control server, not shipped here). `delta_quality.py` executes model-generated
Python/JS locally in a scratch directory with a timeout and cleared `PYTHONPATH`/`NODE_PATH`; that is
adequate for a research box but is not a sandbox. Do not point it at untrusted models on a machine
you care about.

# Reproducing the Qwen4-35B-A3B Ada optimization campaign

This is the deterministic, end-to-end reproduction guide for the record published in this
directory. It covers the accepted source change, the model/pack assembly, both engine builds, and
every benchmark suite whose numbers appear in `RESULTS.md` / `CONTRIBUTIONS.md` /
`NEGATIVE_RESULTS.md`.

The document was assembled read-only from primary campaign files. It performs no GPU work and
builds nothing itself.

Canonical bench root: **`C:\Strata-Qwen4-Bench`** (the harnesses contain this absolute path; see
`scripts/README.md` §3). Commands below assume it.

Two kinds of script appear below. The four benchmark suites and their helpers live in `scripts\`
(the release-repo copies, documented in `scripts\README.md`). The five campaign reproduction scripts
— `build_hybrid_pack.py`, `armB.py`, `armB_parity.py`, `analyze_quality.py`, `delta_quality.py` — are
**also shipped as self-contained, path-sanitized copies in `scripts\`**. The helper modules
those scripts import (`common.py`, `fasttok.py`, `armA.py`, `encode_prompt.py`, `novel.py`,
`serve.py`) are vendored in `scripts\` too, so the Python import closure resolves right
beside each script (sibling copies take precedence on `sys.path`). Execution still needs the
bench *data* at `STRATA_BENCH_ROOT` (default `C:\Strata-Qwen4-Bench`) -- tokenizer, packs,
GGUF models and engine binaries; `delta_quality.py --auto-server` additionally launches the
external Strata control server `control\serve\server.py`. Set `STRATA_BENCH_ROOT` if your
bench lives elsewhere. The original
`swarm\…` source paths are shown alongside each `scripts\…` copy so you can cross-check.

---

## 0. What is being reproduced, and the primary evidence

| element | exact identity | primary source |
|---|---|---|
| upstream base | `119f81f2eff98c9a4516fe563c90cb51ff9fd9f3` (`v0.2.26`) | `git -C src\strata show -s 119f81f` |
| campaign head | `aed0711040fa733e717924708eb4f42d97329f9a` (`v0.2.26-1-gaed0711`) | `git -C src\strata show -s aed0711` |
| accepted change | `patches/0001-eta-mtp-drop-trunk-copies.patch`, 25 insertions in `engine/src/core/mtp.cpp` | `git diff 119f81f..aed0711` |
| base pack | `packs\pack-IQ2_S` | `native_experts.txt` v3, `index.txt` |
| hybrid pack | `swarm\zeta\pack-hybrid` | `scripts\build_hybrid_pack.py` (copy of `swarm\zeta\build_hybrid_pack.py`), `native_experts.txt` v4 |
| profiles | `profiles\` | `_common.ps1`, `launch-qwen4-*.ps1` |
| measurement law | `ms/round` + `tpr` beside every tok/s | `swarm\MEASUREMENT-LAW.md` |
| phase write-ups | Phase 1/2A/2B/3 | `swarm\escalations\ESC-001..004` |

`git diff --stat 119f81f..aed0711` is exactly:

```text
 engine/src/core/mtp.cpp | 25 +++++++++++++++++++++++++
 1 file changed, 25 insertions(+)
```

---

## 0.1 Prerequisite manifest and claim -> command -> artifact matrix

Everything below is deterministic and needs no network beyond the initial clone and the GGUF
downloads. These are the versions the campaign measured on; a different toolchain changes the
absolute binaries, not the accepted change.

**Prerequisite manifest**

| component | exact version / identity | needed for |
|---|---|---|
| Python | CPython 3.12 x64 | every harness |
| `numpy` | 1.26+ (GGUF / logit tools) | `build_hybrid_pack.py`, `common.read_logits` |
| `regex` | any recent release | `encode_prompt.py` / `fasttok.py` tokenizer |
| `pyyaml` | optional (only some control-server paths) | control-server config |
| MSVC | 14.44.35207 (VS 2022) | engine build, `tasks_intelligence.py` C++ tasks |
| Windows SDK | 10.0.26100.0 | `rc.exe`/`mt.exe`; `STRATA_WIN_SDK_VER` |
| CUDA | 13.4 | engine build |
| Strata source | `119f81f` = `v0.2.26`; campaign head `aed0711` | engine build and patch |

Upstream GGUF (Unsloth `Qwen4-35B-A3B-GGUF`; exact names and byte sizes):

| file | bytes |
|---|---:|
| `Qwen4-35B-A3B-UD-IQ2_S-00001-of-00002.gguf` | 14,020,075,616 |
| `Qwen4-35B-A3B-UD-IQ2_S-00002-of-00002.gguf` | 11,520,258,240 |
| `Qwen4-35B-A3B-UD-IQ1_M-00001-of-00002.gguf` | 10,825,818,208 |
| `Qwen4-35B-A3B-UD-IQ1_M-00002-of-00002.gguf` | 11,520,258,240 |
| `mtp-Qwen4-35B-A3B-Q8_0.gguf` | 2,006,805,984 |

**Headline claim -> command -> expected artifact**

| headline claim | command | expected artifact / check |
|---|---|---|
| accepted patch equals `git diff 119f81f..aed0711` | `git -c core.autocrlf=false apply --check` (sec. 5) | rc 0; 25 insertions in `mtp.cpp` |
| hybrid pack is 9.016 GiB (9,680,453,632 B) | `python scripts\build_hybrid_pack.py` (sec. 4.4) | `native_experts.txt` v4 total `9,680,453,632` |
| MTP parity: drafted decode equals greedy | `python scripts\armB_parity.py` (sec. 7.1) | `armB-parity.json`: 5/5 arms, 3/3 reps, `first_divergence=null` |
| Arm B MTP speedup at true k | `python scripts\armB.py --arms base,mtp_k2,mtp_k3,mtp_k4,mtp_k4_ch` (sec. 7.1) | `armB-summary.json` |
| interactive 4.679 ms/token, 213.7 tok/s | `python scripts\suite_interactive.py --engines qwen4-hybrid --reps 3` (sec. 7.2) | `raw/interactive-*.json` |
| 128K 4.667 ms/round, 5/5 needles | `python scripts\suite_longctx.py --engines qwen4-hybrid --lengths 65536,131072 --ctx 131072 --reps 3` (sec. 7.3) | `raw/longctx-*.json` |
| fleet 284.9 / 312.8 / 187.1 aggregate tok/s | `python scripts\suite_concurrency.py --engines qwen4-hybrid --arm burst --slots 1,4,8,16 --reps 3` (sec. 7.4) | `raw/fleet-*.json` |
| quality suite (24 graded tasks) | `python scripts\delta_quality.py --auto-server fp16_filled` (sec. 7.5) | `raw/quality-*.json` |
| IQ1_M +4.00% PPL, z = +6.12 | `python swarm\phase2a\ppl40k.py` (sec. 7.6) | `results/phase2a/ppl40k-summary.json` |

Each artifact is what the published tables were computed from; the named section gives the exact
invocation and its caveats.

## 1. Prerequisites

### 1.1 Hardware

The campaign was measured on exactly one machine. Reproducing the absolute numbers requires it;
reproducing the *shape* of the results needs a comparable card.

* **GPU:** NVIDIA RTX 4090 Laptop, **16 GiB VRAM**, `sm_89`, Windows WDDM driver.
* **RAM:** 31.65 GiB. The Hybrid pack faults gate/up from a 10.08 GiB IQ1_M shard, so the mapped
  source set is ~35 GiB; the preflight therefore requires **>= 6 GiB free RAM** before every run.
* **Disk:** ~50 GiB of model shards, ~13.5 GiB trunk view, ~0.8 GiB IQ2_S pack, plus the hybrid
  pack's hardlinks (same volume, no extra bytes) and two build trees.

### 1.2 Operating system and toolchain

| component | campaign version |
|---|---|
| OS | Windows 11 (WDDM) |
| compiler | Visual Studio 2022, MSVC **14.44.35207** |
| Windows SDK | **10.0.26100.0** (`rc.exe` / `mt.exe` in `bin\10.0.26100.0\x64`) |
| CMake + Ninja | the VS2022-bundled copies |
| CUDA | **13.4** (`C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.4`) |
| Python | CPython **3.12** x64 |
| git | any recent version with `git apply` |

Two non-obvious build requirements, both from `build_q4.bat`:

1. `rc.exe` / `mt.exe` **must be on `PATH`**, or CMake's compiler check fails with
   `RC Pass 1 ... no such file`.
2. CUDA 13.4's CCCL headers reject MSVC's traditional preprocessor, so both CXX and CUDA host
   compilation need **`/Zc:preprocessor`**, or the `hy4-flash` CUDA objects fail with `C1189`.

The campaign's `cmdenv.bat` hardcodes a personal VS2022 location. Use this portable equivalent
(the only edit is `<VS2022_ROOT>`):

```bat
@echo off
set "VS_DIR=<VS2022_ROOT>"
set "MSVC=%VS_DIR%\VC\Tools\MSVC\14.44.35207"
set "CMAKE=%VS_DIR%\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin"
set "NINJA=%VS_DIR%\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja"
set "SDKROOT=C:\Program Files (x86)\Windows Kits\10"
set "SDKVER=10.0.26100.0"
set "SDKBIN=%SDKROOT%\bin\%SDKVER%\x64"
set "CUDA=C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.4"
set "PATH=%MSVC%\bin\Hostx64\x64;%SDKBIN%;%CMAKE%;%NINJA%;%CUDA%\bin;%PATH%"
set "CUDA_PATH=%CUDA%"
set "CUDA_HOME=%CUDA%"
set "INCLUDE=%MSVC%\include;%SDKROOT%\Include\%SDKVER%\ucrt;%SDKROOT%\Include\%SDKVER%\shared;%SDKROOT%\Include\%SDKVER%\um;%SDKROOT%\Include\%SDKVER%\winrt"
set "LIB=%MSVC%\lib\x64;%SDKROOT%\Lib\%SDKVER%\ucrt\x64;%SDKROOT%\Lib\%SDKVER%\um\x64"
set "WindowsSdkDir=%SDKROOT%"
set "WindowsSDKVersion=%SDKVER%\"
```

### 1.3 Python packages

The harnesses use the standard library plus `numpy` (the GGUF tools) and the llama.cpp Python
bindings used by `terminal/tools/*`. The campaign ran CPython 3.12 from PATH.

---

## 2. Acquire the upstream source at `119f81f`

```bat
mkdir C:\Strata-Qwen4-Bench
cd C:\Strata-Qwen4-Bench
git clone <STRATA_REPOSITORY_URL> src\strata
cd src\strata
git checkout 119f81f2eff98c9a4516fe563c90cb51ff9fd9f3
```

Verify, and stop if any line differs:

```bat
git rev-parse HEAD
:: 119f81f2eff98c9a4516fe563c90cb51ff9fd9f3
git describe --tags --always
:: v0.2.26
git status --porcelain
:: (empty)
```

The campaign head is the direct child commit:

```bat
git show -s --format="%H %h %ci %s" aed0711
:: aed0711040fa733e717924708eb4f42d97329f9a aed0711 2026-12-04 23:53:18 -0600
:: eta: drop unused token_embd/output copies from MTP drafter blob (-1031 MiB VRAM)
```

`git tag --contains 119f81f` reports `v0.2.26`; `git describe --tags aed0711` reports
`v0.2.26-1-gaed0711`.

---

## 3. Acquire the model artifacts

From Unsloth's public GGUF repository **`unsloth/Qwen4-35B-A3B-GGUF`** (never re-hosted). The
campaign's installer pins a revision for the GGUF builds (`85a51187d937d87d799be9a10fa30732ee31432c`
in `control/strata_control/qwen4_family.py`); re-pin and record the revision you use if upstream
has moved.

Place these files in `models\`. The names and **byte sizes must match exactly**:

| local file | bytes | role | SHA-256 if pinned by the installer |
|---|---:|---|---|
| `Qwen4-35B-A3B-UD-IQ2_S-00001-of-00002.gguf` | **14,020,075,616** | IQ2_S shard 1: trunk weights, head, token embeddings | verify after download |
| `Qwen4-35B-A3B-UD-IQ2_S-00002-of-00002.gguf` | **11,520,258,240** | shard 2: the PLE / n-gram table (`per_layer_token_embd`, IQ4_NL), read with `--ple-gguf` | `419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4` |
| `Qwen4-35B-A3B-UD-IQ1_M-00001-of-00002.gguf` | **10,825,818,208** | IQ1_M shard 1: the hybrid's gate/up source (IQ1_M on L0–7, IQ2_XXS on L8–39) | verify after download |
| `Qwen4-35B-A3B-UD-IQ1_M-00002-of-00002.gguf` | **11,520,258,240** | shard 2: byte-identical PLE table to the IQ2_S shard 2 | same bytes as above |
| `mtp-Qwen4-35B-A3B-Q8_0.gguf` | **2,006,805,984** | Unsloth's MTP sidecar (41-block qwen4exp file; `blk.40.*`, `blk.40.nextn.*`) | `397b01d27efe1fc0f3f53bafb33f9d4f065cb1c22d7e4b5d042823e03b571f89` |

Notes:

* The two `-00002` files are the same PLE tensor; they carry different local names only because
  they were downloaded beside their quant's shard 1. The engine reads whichever one `--ple-gguf`
  names.
* `mmproj-BF16.gguf` (902,822,144 B) is only for picture input and is not used by any profile
  here.
* Do **not** copy model weights into this publication package.

---

## 4. Build the trunk view and the packs

### 4.1 Neutral expert profile (81,944 B)

```bat
cd C:\Strata-Qwen4-Bench
python make_profile.py
:: wrote C:\Strata-Qwen4-Bench\work\expert-profile-40x256.bin: 81,944 bytes
```

`make_profile.py` delegates to `control\strata_control\qwen4_family.write_uniform_profile`, so the
bytes are identical to what a stock Qwen4 GGUF install writes (40 layers × 256 experts).

### 4.2 Trunk view (`work\trunk40.gguf`, 13,533,289,600 B)

The published GGUF is llama.cpp's layout: `block_count` 41 (40 trunk + in-file MTP `blk.40`) and
merged tensors (`attn_qkv_gate`, `ssm_beta_alpha`, `hc_*_down_inject`). Strata's `qwen4exp` layout
wants the 40-block trunk with those tensors split:

```bat
python src\strata\terminal\tools\qwen4_split_gguf.py ^
    --gguf models\Qwen4-35B-A3B-UD-IQ2_S-00001-of-00002.gguf ^
    --out  work\trunk40.gguf
```

The tool cuts `block_count`, `nextn_predict_layers`, `compress_ratios` and `recurrent_layers` to
the trunk and splits the merged tensors along the output dimension in llama.cpp's order. A
quantized row is self-contained, so the parts are **byte-exact slices**, not re-quantizations.
`blk.40.*` (the drafter block) and `per_layer_token_embd.weight` are left out.

### 4.3 Base pack (`packs\pack-IQ2_S`)

```bat
python src\strata\terminal\tools\iq_pack.py ^
    --gguf work\trunk40.gguf ^
    --out  packs\pack-IQ2_S ^
    --compat-bf16
```

Expected pack metadata (from the shipped `native_experts.txt` / `index.txt`):

| field | value |
|---|---|
| format | `strata native experts v3` |
| layers × experts | 40 × 256 = **10,240** |
| expert bytes | **11,458,838,528 B = 10.672 GiB** |
| blob sizes | L0–23 `1,073,152`; L24–31 `1,122,304`; L32–39 `1,253,376` |
| dense pool | `dense.bin` **809,652,736 B**, align 64, 901 indexed tensors |
| gate/up types | IQ2_S (22) on L0–23, IQ3_XXS (18) on L32–39 |
| down types | IQ3_XXS (18) on L0–23, IQ3_S (21) on L24–39 |

The pack directory does **not** contain `trunk40.gguf`; the engine gets it separately as
`--native` / `--native-dense-gguf`. `native_experts.txt` stores offsets into that file.

### 4.4 Hybrid pack (`swarm\zeta\pack-hybrid`) — exact assembly

The hybrid pack is **zero-copy**: no expert byte is rewritten. Each expert role is read in place
from one of two shards:

```
gate / up  <- models\Qwen4-35B-A3B-UD-IQ1_M-00001-of-00002.gguf
down       <- work\trunk40.gguf                    (IQ3_XXS / IQ3_S, the supported high-quality down)
dense/     <- packs\pack-IQ2_S                     (index.txt, dense.bin, conversions.json,
tokenizer     compat-bf16.json, tokenizer\)         hardlinked on the same volume
```

```bat
cd C:\Strata-Qwen4-Bench
python strata-ada-opt-qwen4\scripts\build_hybrid_pack.py
```

The shipped copy at `scripts\build_hybrid_pack.py` is the sanitized equivalent of
`swarm\zeta\build_hybrid_pack.py`: the only change is the bench root, now read from
`STRATA_BENCH_ROOT` (default `C:\Strata-Qwen4-Bench`). What the script does, precisely:

1. Reads both GGUF headers (no tensor payload) and resolves `blk.N.ffn_gate_exps.weight`,
   `blk.N.ffn_up_exps.weight` from IQ1_M and `blk.N.ffn_down_exps.weight` from trunk40.
2. Hardlinks `index.txt`, `dense.bin`, `conversions.json`, `compat-bf16.json` and copies the
   `tokenizer\` directory from `pack-IQ2_S`.
3. Hardlinks the two source GGUF shards into the pack directory, so the engine can resolve the
named shard beside `--native`; it aborts if a GGUF hardlink fails (never silently copies
source GGUFs). The dense/index/tokenizer inputs (step 2) hardlink or copy: `index.txt`,
`dense.bin`, `conversions.json`, `compat-bf16.json` hardlink with a copy fallback, and
`tokenizer\` is copied.
4. Writes `native_experts.txt` **v4** with a per-role shard column:
   `IQ1M,IQ1M,` means gate and up come from the IQ1_M shard, down from the `--native` trunk.

Expected result:

| field | value |
|---|---|
| format | `strata native experts v4` |
| expert bytes | **9,680,453,632 B = 9.0156 GiB** (quoted as **9.016 GiB**) |
| average blob | **945,357 B** (vs IQ2_S 1,119,027 B) |
| gate/up types | IQ1_M (29) on L0–7, IQ2_XXS (16) on L8–39 |
| down types | IQ3_XXS (18) / IQ3_S (21) from the trunk |

The pack directory's total on-disk size looks larger (~25.2 GB) because it contains the hardlinked
IQ1_M shard (10.83 GB) and `trunk40.gguf` (13.53 GB); the *expert set* itself is 9.016 GiB.

Verify without a GPU:

```bat
findstr /C:"strata native experts v4" swarm\zeta\pack-hybrid\native_experts.txt
python -c "import re,pathlib; h=pathlib.Path(r'swarm\zeta\pack-hybrid\native_experts.txt').read_text(encoding='utf-8').splitlines()[0]; print(h)"
```

---

## 5. Apply the accepted patch

```bat
cd C:\Strata-Qwen4-Bench\src\strata
git -c core.autocrlf=false apply --check -p1 ..\..\strata-ada-opt-qwen4\patches\0001-eta-mtp-drop-trunk-copies.patch
git -c core.autocrlf=false apply        -p1 ..\..\strata-ada-opt-qwen4\patches\0001-eta-mtp-drop-trunk-copies.patch
git diff --stat
::  engine/src/core/mtp.cpp | 25 +++++++++++++++++++++++++
```

The patch is verified to apply cleanly at `119f81f` (`--check` rc 0) and to reverse cleanly at
`aed0711` (rc 0), i.e. it is exactly the committed delta. It is byte-identical to
`git diff 119f81f..aed0711` (2,141 bytes, **LF-only**, 36 LF line endings, zero CRLF).

**Line endings (git blob LF vs Windows CRLF).** The shipped `.patch` is stored byte-for-byte as the
git blob, i.e. **LF-only** (`\n`), with no CRLF anywhere. This is exactly what `git diff` emits,
which is always LF regardless of your working-tree `core.autocrlf` setting.

The check below applies the LF patch to the **committed tree** (`--cached`, starting from
`119f81f`) with `core.autocrlf=false`, so it proves the LF hunks match the stored targets without
any working-tree newline conversion in play:

```bat
git -C C:\Strata-Qwen4-Bench\src\strata -c core.autocrlf=false apply --cached --check -p1 ^
  C:\Strata-Qwen4-Bench\strata-ada-opt-qwen4\patches\0001-eta-mtp-drop-trunk-copies.patch
:: rc 0
```

If you apply to a **working tree** instead, apply against the same newline form the patch was cut
from. On a `core.autocrlf=true` checkout the checked-out `mtp.cpp` is CRLF; if `git apply` then
reports `patch does not apply` for this file, set `core.autocrlf=false` for the apply (or
`git -c core.autocrlf=input checkout -- engine/src/core/mtp.cpp` first) so the working file is LF
and matches the patch. Do not convert the patch to CRLF: `git apply` expects the LF form.

If you prefer to check out the commit rather than apply the patch:

```bat
git checkout aed0711
git rev-parse HEAD
:: aed0711040fa733e717924708eb4f42d97329f9a
```

**What it changes:** `MtpDrafter::load` drops the sidecar's `token_embd.weight` and
`output.weight` from the CUDA dense copy. The runtime reads the embedding from the main weight
table / `native_embed()` and the draft head rows from the main native head, so these two tensors
(~1 GiB of a ~1.1 GiB blob) are never used. Kept tensors' offsets are unchanged, so the copy is
truncated at the last kept end. Startup prints:

```text
strata mtp: dropped the unused token_embd/output copy: 1031 MiB less VRAM (dense blob ... MiB)
```

The on-disk `work\mtp-rt\dense.bin` stays 1,148,401,664 B; only the VRAM copy shrinks.

---

## 6. Build both engines

Run `build_q4.bat` for `q4_campaign` and `swarm\phase2b\build_wide16.bat` for `q4_wide16`. The
second is identical except `-DSTRATA_WINDOW_MAX_T=16` and its own build directory, so the
single-stream binary stays comparable and the experiment stays reversible.

### 6.1 `q4_campaign` (single-stream / long context)

```bat
call C:\Strata-Qwen4-Bench\cmdenv.bat
set "SRC=C:\Strata-Qwen4-Bench\src\strata\engine"
set "BUILD=%SRC%\build\q4_campaign"
cd /d "%SRC%"

cmake -S "%SRC%" -B "%BUILD%" -G Ninja ^
  -DCMAKE_BUILD_TYPE=Release ^
  -DSTRATA_ENABLE_CUDA=ON ^
  -DSTRATA_BUILD_TESTS=OFF ^
  -DSTRATA_NATIVE_EXPERTS=ON ^
  -DSTRATA_PORTABLE=ON ^
  -DSTRATA_Q6K_EXPERTS=ON ^
  -DSTRATA_BUILD_HY4_FLASH=ON ^
  -DSTRATA_EXPERIMENTAL_SM60=OFF ^
  -DSTRATA_GEOMETRY=q4_lite ^
  -DCMAKE_CUDA_ARCHITECTURES=89-real ^
  -DCMAKE_CXX_FLAGS=/Zc:preprocessor ^
  -DCMAKE_CUDA_FLAGS=-Xcompiler=/Zc:preprocessor

cmake --build "%BUILD%" --target strata -j 16
:: BUILD OK: ...\q4_campaign\strata.exe
```

### 6.2 `q4_wide16` (16-row verify/batch windows, fleets)

```bat
call C:\Strata-Qwen4-Bench\cmdenv.bat
set "SRC=C:\Strata-Qwen4-Bench\src\strata\engine"
set "BUILD=%SRC%\build\q4_wide16"
cd /d "%SRC%"

cmake -S "%SRC%" -B "%BUILD%" -G Ninja ^
  -DCMAKE_BUILD_TYPE=Release ^
  -DSTRATA_ENABLE_CUDA=ON ^
  -DSTRATA_BUILD_TESTS=OFF ^
  -DSTRATA_NATIVE_EXPERTS=ON ^
  -DSTRATA_PORTABLE=ON ^
  -DSTRATA_Q6K_EXPERTS=ON ^
  -DSTRATA_BUILD_HY4_FLASH=ON ^
  -DSTRATA_EXPERIMENTAL_SM60=OFF ^
  -DSTRATA_GEOMETRY=q4_lite ^
  -DCMAKE_CUDA_ARCHITECTURES=89-real ^
  -DCMAKE_CXX_FLAGS=/Zc:preprocessor ^
  -DCMAKE_CUDA_FLAGS=-Xcompiler=/Zc:preprocessor ^
  -DSTRATA_WINDOW_MAX_T=16

cmake --build "%BUILD%" --target strata -j 16
:: BUILD OK: ...\q4_wide16\strata.exe
```

`STRATA_WINDOW_MAX_T` accepts 8 / 12 / 16 (`include/strata/kernels/window_limits.hpp`). The
campaign's byte sizes were `q4_campaign\strata.exe` = 62,262,784 B and
`q4_wide16\strata.exe` = 64,559,104 B; treat those as a toolchain fingerprint, not a hard gate.

### 6.3 MTP runtime (`work\mtp-rt`)

```bat
python src\strata\terminal\tools\mtp_qwen4_rt.py ^
    --gguf models\mtp-Qwen4-35B-A3B-Q8_0.gguf ^
    --out  work\mtp-rt
```

Result: `dense.bin` 1,148,401,664 B, `experts.bin` 855,638,016 B, `dense.txt`, `experts.txt`.

### 6.4 llama.cpp tooling (PPL and tokenizer oracle)

The PPL lane needs `llama-perplexity.exe` and `llama-tokenize.exe`:

```bat
cmake --build C:\Strata-Qwen4-Bench\src\llamacpp\build --target llama-perplexity
cmake --build C:\Strata-Qwen4-Bench\src\llamacpp\build --target llama-tokenize
```

---

## 7. Reproduce the benchmark suites

Every GPU run obeys the campaign gates: hold `runs\GPU-LOCK`, confirm no foreign
`strata.exe` / `strata-inkling.exe` / `ninfer*` / `llama-*`, require **>= 6 GiB free RAM**, and
report `ms/round` + `tpr` beside every tok/s. The harnesses enforce these in code.

```bat
cd C:\Strata-Qwen4-Bench\swarm\bench3way
python core.py status
python core.py preflight
python selftest.py                     :: offline analysis proof, no GPU
python tasks_intelligence.py --selftest
```

### 7.1 Direct Arm B CLI and deterministic parity

Arm B is the breakthrough: the Hybrid pack at 100 % expert residency **with** the patched MTP
drafter. The harness builds one `--spec` per run and asserts it, because Phase 1 was fooled by a
duplicate trailing `--spec 4` (last one won).

```bat
cd C:\Strata-Qwen4-Bench
python strata-ada-opt-qwen4\scripts\armB.py --reps 3 --prompts prose,code,agentic ^
       --arms base,mtp_k2,mtp_k3,mtp_k4,mtp_k4_ch
python strata-ada-opt-qwen4\scripts\armB_parity.py
```

`scripts\armB.py` and `scripts\armB_parity.py` are the sanitized copies of `swarm\phase2b\armB.py`
and `swarm\phase2b\armB_parity.py` (bench root via `STRATA_BENCH_ROOT`). They import `armA`/`gpulock`/`encode_prompt`/`novel` from the copies vendored in `scripts\`
(sibling copies take precedence on `sys.path`), but execution still needs the engine
binaries, packs and GGUF models under `STRATA_BENCH_ROOT`.

Arm names: `base` (`--spec 2`, no drafter), `mtp_k2` / `mtp_k3` / `mtp_k4`, `mtp_k4_ch`
(MTP + lookup chain 2). `--spec 1` is **not runnable** on a native IQ pack: the engine enforces
`T >= 2` (`generate.cpp:6029`), and the harness records `mtp_k1` as NOT-RUN rather than
mislabelling it.

`armB_parity.py` is the bitwise gate: it prepends `--deterministic` to the engine argv, feeds
`work\p2b-parity-ids.txt`, generates 64 tokens, and requires the id sequence to be identical to
the `base` arm. Expected: **5/5 arms 3/3 PASS, `first_divergence=null`**, with drafts genuinely
landed (e.g. `mtp_k2` accepts 24 of 29).

Equivalent direct CLI (single reference run):

```bat
cd C:\Strata-Qwen4-Bench\src\strata\engine\build\q4_campaign
strata.exe --pack C:\Strata-Qwen4-Bench\swarm\zeta\pack-hybrid ^
  --native C:\Strata-Qwen4-Bench\swarm\zeta\pack-hybrid\trunk40.gguf ^
  --native-dense-gguf C:\Strata-Qwen4-Bench\swarm\zeta\pack-hybrid\trunk40.gguf ^
  --ple-gguf C:\Strata-Qwen4-Bench\models\Qwen4-35B-A3B-UD-IQ2_S-00002-of-00002.gguf ^
  --expert-profile C:\Strata-Qwen4-Bench\work\expert-profile-40x256.bin ^
  --expert-cache auto --prefill 4096 --max-context 8192 --kv fp16 ^
  --vram-reserve-mib 768 --spec 2 --mtp C:\Strata-Qwen4-Bench\work\mtp-rt ^
  --spec-min-p 0.5 --suffix-draft 0 ^
  --deterministic --stats ^
  --tokens C:\Strata-Qwen4-Bench\work\p2b-parity-ids.txt --max-new 64
```

### 7.2 Six-turn interactive conversation (3.2K → 8.1K)

```bat
cd C:\Strata-Qwen4-Bench\swarm\bench3way
python suite_interactive.py --dry-run
python suite_interactive.py --engines qwen4-hybrid --reps 3
```

The exact Phase 3 arm, including `--suffix-draft 0`, `--spec-min-p 0.5` and the 768 MiB reserve:

```bat
cd C:\Strata-Qwen4-Bench
python swarm\phase3\p3.py interactive --arms hyb_mtp2_off --reps 3 --warmup 1
```

Matched no-drafter reference: `--arms hyb_lkoff` (lookup off on both sides, so the only difference
is the MTP).

Expected (n=3, rep 0 discarded): **4.679 ms/token median (4.856 worst; harness labels HTTP
`ms/round` as `ms/token` when `rounds=null`), 213.7 tok/s, acceptance 0.927, 9,731/10,240
experts (95.0%), ~1,757 MiB free**. Reference: Hybrid no-MTP 5.205 / 192.1; IQ2_S 6.377 /
156.8; Inkling SQ-10 16.516 / 60.5.

### 7.3 Long context: 64K and 128K

```bat
cd C:\Strata-Qwen4-Bench
python swarm\phase3\p3.py longctx --arms hyb_mtp2_off --lengths 65536,131072 --kv int8 --reps 3 --warmup 1
```

Or the general suite:

```bat
cd C:\Strata-Qwen4-Bench\swarm\bench3way
python suite_longctx.py --engines qwen4-hybrid --lengths 4096,16384,32768,65536,131072 ^
       --ctx 131072 --reps 3
```

Note: `bench3way` has no `--kv` switch; its `core.Session` uses **fp16** K/V. The published INT8
64K/128K rows come from `swarm\phase3\p3.py longctx`, which passes `--kv int8`. Use `p3.py` to
reproduce those rows exactly; use `suite_longctx.py` for the general scaling shape.

Expected (INT8 KV + MTP): **128K** — 122,748 occupied tok (93.6 %), 5/5 needles, **4.667 ms/round**
(true worst 4.795), 214.3 tok/s, 8,755 experts, 1,733 MiB free. **64K** — 65,298 tok, 5/5 needles,
4.647 ms/round (true worst 4.871), 215.2 tok/s. Control at 128K without MTP: 7.394 ms/round at
9,887 experts.

Two traps this suite already encodes:

* Size by **tokens**, not `chars/3.9`. The measured ratio is **3.7881**; the old guess made a
  nominal 131,072 cell arrive as 134,292 tokens and be refused.
* `suite_longctx.summarise` labels its **minimum** `ms/round` as `ms_per_round_worst`. Recompute
  the true maximum from the rows (`scripts/README.md` §4).

### 7.4 Fleet: 4 / 8 / 12 slots at 4K

```bat
cd C:\Strata-Qwen4-Bench
python swarm\phase3\p3.py fleet --engine qwen4-hybrid --arms hyb_base --slots 4,8,12 ^
       --wide16 --lane-ctx 4096 --reps 3 --warmup 1
```

`--wide16` selects `q4_wide16\strata.exe`; the arm adds `--kv int8` and, for `equal slots`,
`--batch N` through `core.Session`. Expected at 4K: **284.9 / 312.8 / 187.1 aggregate tok/s**
(337.5 / 379.4 / 447.5 decode-only), 11.93 / 21.31 / 36.60 ms/batch, 10,240 experts in every row.

Do **not** add `--batch-mtp`: measured **worse** at 4 and 8 slots (253.8 / 249.3 aggregate,
13.37 / 27.32 ms/batch) because a one-round burst gives the slot drafters no round to land in,
while their state costs 299–1,448 expert slots. The suite equivalent:

```bat
python swarm\bench3way\suite_concurrency.py --engines qwen4-hybrid --arm burst --slots 1,4,8,16 --reps 3
```

### 7.5 Quality suite (`delta_quality.py`)

The harness is shipped as `scripts\delta_quality.py` (sanitized copy of `swarm\delta\quality.py`).
Its helper modules (`common.py`, `fasttok.py`, `encode_prompt.py`, `serve.py`) are now vendored
in `scripts\`, so `import common` resolves to the sibling copy (the
`STRATA_BENCH_ROOT\swarm\delta` path is still on `sys.path` as a fallback). Execution still
needs the tokenizer/packs/models at `STRATA_BENCH_ROOT`, and `--auto-server` launches the
external Strata control server `control\serve\server.py`:

```bat
cd C:\Strata-Qwen4-Bench
python strata-ada-opt-qwen4\scripts\delta_quality.py --auto-server fp16_filled
:: or against a running endpoint:
python strata-ada-opt-qwen4\scripts\delta_quality.py --base-url http://127.0.0.1:19500/v1 --model qwen4-hybrid
```

The paired comparison of two runs uses `scripts\analyze_quality.py` (verbatim copy of
`swarm\phase2a\analyze_quality.py`, stdlib only):

```bat
python strata-ada-opt-qwen4\scripts\analyze_quality.py ^
       results\phase2a\quality-iq2s-n5.json results\phase2a\quality-hybrid-n5.json
```

It runs 24 deterministic, programmatically graded tasks (executed Python/JS, arithmetic,
reasoning, JSON, 3-turn agentic). The Phase 3 Q6 gate used:

```bat
python swarm\phase3\p3_quality.py --arms hyb_q6_0,hyb_q6_1
```

Security note from the harness: it executes model-generated code locally in a scratch directory
with a timeout and cleared `PYTHONPATH`/`NODE_PATH`; that is adequate for a research box but is
**not** a sandbox.

### 7.6 40K PPL corpus and measurement

The Phase 1 corpus was only 15,944 tokens, so `-c 512 --chunks 32` asked for 16,384 and silently
scored less; the delta's z-score never exceeded 1.3. The 40K corpus fixes that and proves two
properties: no duplicated paragraph, and **no repeated token window** (measured on llama.cpp's
own ids, not characters).

Build the corpus:

```bat
cd C:\Strata-Qwen4-Bench
python swarm\phase2a\build_corpus.py
:: writes swarm\phase2a\ppl-corpus-40k.txt and ppl-corpus-40k.json
```

Sources: Python standard-library modules (real code + docstrings), the campaign's own reports,
llama.cpp and Strata documentation. Target **>= 44,000 tokens**, no duplicated paragraphs,
no repeated 13-token window. Result: **46,620 tokens, 0 duplicate paragraphs, 0 duplicated
13-token windows**.

Measure with the paired gate:

```bat
python swarm\phase2a\ppl40k.py
```

Fixed parameters inside the script: `-c 512 --chunks 64 -ngl 99`, scored **32,768 tokens** per
arm, both arms on the same chunks in the same order. It recovers per-chunk loss from the
cumulative PPL and reports a paired z-score:

```text
loss_n = n*ln(PPL_n) - (n-1)*ln(PPL_{n-1})
z      = mean(d) / (sd(d) / sqrt(n_chunks))
```

Published result: IQ2_S **10.7061 ± 0.22405**, IQ1_M **11.1342 ± ...**, **+4.00 % PPL, z = +6.12**
— the reason the pure IQ1_M pack was not adopted even though it is smaller.

---

## 8. Verification checklist

Run these before trusting any number:

1. **Source identity**
   ```bat
   git -C C:\Strata-Qwen4-Bench\src\strata rev-parse HEAD
   git -C C:\Strata-Qwen4-Bench\src\strata status --porcelain
   ```
   Expect `119f81f…` (+ patch applied, tree dirty) **or** `aed0711…` with a clean tree.
2. **Patch identity** — `git apply --check -p1 patches\0001-…patch` at `119f81f` returns 0.
3. **Pack totals** — `native_experts.txt` v3 total `11,458,838,528`; hybrid v4 total
   `9,680,453,632` (9.016 GiB).
4. **Profiles** — PowerShell parses every `.ps1` and JSON parses every `.cfg.json`:
   ```powershell
   Get-ChildItem .\profiles\*.ps1 | ForEach-Object {
       $t=$null;$e=$null
       [void][System.Management.Automation.Language.Parser]::ParseFile($_.FullName,[ref]$t,[ref]$e)
       if ($e.Count) { throw "$($_.Name): $($e[0].Message)" }
   }
   Get-ChildItem .\profiles\*.cfg.json | ForEach-Object { Get-Content $_ -Raw | ConvertFrom-Json | Out-Null }
   ```
5. **Parity** — `armB_parity.py` reports 5/5 arms, 3/3 reps, no divergence.
6. **No contention** — `core.py status` shows the lock held by your pid and zero foreign engines.
7. **Release binaries** — `Get-FileHash engine\strata.exe` equals
   `87f86389063049b389366ec0d80b038e5c95ce36265fac364828d2cde94eefe7` (stock shipped engine,
   byte-identical to the SHA256SUMS-verified archive).
8. **Shipped scripts parse, no bytecode** — every `.py` in `scripts\` parses in memory and the
   package carries no `.pyc`:
   ```bat
   python -B -c "import ast,pathlib,sys; d=pathlib.Path(r'strata-ada-opt-qwen4\scripts'); [ast.parse(f.read_text(encoding='utf-8')) for f in d.glob('*.py')]; print('ast OK')"
   where /r strata-ada-opt-qwen4 *.pyc
   ```
   Expect `ast OK` and no `.pyc` hits. Do **not** run `python -m py_compile` inside `scripts\` — it
   writes `__pycache__/*.pyc`, which the package must not carry.

---

## 9. Rollback

The shipped production engine is the stock release; the only source change is the accepted
`aed0711` MTP drafter patch. Rollback is therefore a checkout, not a revert operation:

```bat
cd C:\Strata-Qwen4-Bench\src\strata
git checkout 119f81f        :: pre-campaign base
:: or
git checkout aed0711        :: campaign head (accepted patch only)
git status --porcelain      :: empty

:: rebuild whichever binary you need
C:\Strata-Qwen4-Bench\build_q4.bat
C:\Strata-Qwen4-Bench\swarm\phase2b\build_wide16.bat
```

If you built from the patch instead of the commit:

```bat
git checkout -- engine/src/core/mtp.cpp
:: or
git apply --reverse -p1 ..\..\strata-ada-opt-qwen4\patches\0001-eta-mtp-drop-trunk-copies.patch
```

The rejected/exploratory patches in `patches\rejected\` are **never** part of rollback; see that
directory's warning banner.

---

## 10. Known limits and honest caveats

* **One machine, one card.** The absolute ms/round and tok/s values are properties of this RTX
  4090 Laptop + WDDM stack. The accepted change and the parity result are hardware-independent;
  the throughput is not.
* **128K costs residency.** INT8 KV shrinks the expert cache to 9,887 slots; MTP costs a further
  1,132 (8,755). MTP still wins 7.394 → 4.667 ms/round.
* **12-slot fleets are 4K-only.** At 16K the same sweep collapses to 84.3 aggregate tok/s.
* **`--spec 1` is unobtainable** on a native IQ pack (`generate.cpp:6029`); `--spec 2` is the
  floor and the measured optimum.
* **`suite_longctx` mislabels worst-case ms/round** (see §7.3 and `scripts/README.md` §4).
* **`--batch-mtp` is real and counter-productive** for one-round bursts; it needs a
  multi-round-per-slot workload before it can be judged.

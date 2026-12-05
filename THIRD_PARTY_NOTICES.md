# Third-Party Notices and Attribution

This repository is a **research record**: documentation, benchmark result artifacts, one source
patch, launch profiles and evaluation scripts. It **does not redistribute** model weights, engine
binaries, or third-party text corpora. This file records, for every upstream component this record
describes, patches or benchmarks, the exact licence terms that apply and the boundary of what is
included here.

All licence statements below were read directly from the upstream artifacts on the measurement
machine at record time. Nothing here is inferred from convention. Where an upstream file does not
state a term, that absence is recorded rather than filled in.

Record date: **2026-12-05**. Repository version: **1.0.0**.

---

## 1. Attribution and licence matrix

| # | Component | Role in this record | Licence | Verified from | Redistributed? |
|---|---|---|---|---|---|
| 1 | **Strata** v0.2.26 (`119f81f`), engine 0.1.74 | Upstream engine the campaign optimized and patched | **MIT** | `src/strata/LICENSE` | No binaries. Patch text only. |
| 2 | **Qwen4-35B-A3B** (Unsloth Dynamic 2.0 GGUF: `UD-IQ2_S`, `UD-IQ1_M`; `mtp-…-Q8_0`) | The model and quantizations benchmarked | **Apache-2.0** (declared in GGUF header) | GGUF KV metadata | **No** — no `*.gguf` |
| 3 | **llama.cpp** (`llama-cli`, `llama-perplexity`, `llama-tokenize`) | Independent differential PPL/parity reference and corpus tokenizer | **MIT** | `src/llamacpp/LICENSE` | No binaries |
| 4 | **NInfer** v2026.11.16 (Windows x64 prebuilt) | External baseline engine (read-only control) | **Apache-2.0** | `C:\NInfer\repo\LICENSE` | **No** — no binaries or weights |
| 5 | **Inkling-2-Mini SQ-10** (Thinking Machines) | External baseline model (production install, read-only) | **Not stated in any file shipped on this machine** | see §5 | **No** — no weights |
| 6 | **Ternary Bonsai 2.5 27B** (Prism ML) | External baseline model (read-only) | **Not stated in any file shipped on this machine** | see §5 | **No** — no weights |
| 7 | **tqLLM** documentation | Its prose was used as *PPL corpus material only* | **Apache-2.0** | `swarm/iota/tqllm/LICENSE` | **No** — corpus excluded (§6) |
| 8 | **Python standard library** | Its source and docstrings were used as *PPL corpus material only* | **PSF-2.0** | `Python LICENSE` | **No** — corpus excluded (§6) |

---

## 2. Strata (upstream engine) — MIT

- **Project:** Strata — https://github.com/Niko1221/Strata
- **Version described by this record:** `v0.2.26`, base commit `119f81f`, engine `0.1.74`
- **Licence:** MIT
- **Copyright line, verbatim from `src/strata/LICENSE`:**

  > Copyright (c) 2026 Niko1221 and the Strata contributors

The full MIT text appears in the upstream `LICENSE` file and is incorporated by reference. In
substance: permission is granted, free of charge, to use, copy, modify, merge, publish, distribute,
sublicense and/or sell copies of the software, subject only to retaining the copyright and
permission notices; the software is provided "as is", without warranty of any kind.

**What this record does with Strata:** it contains exactly **one** patch against Strata,
`patches/0001-eta-mtp-drop-trunk-copies.patch`, applied upstream at
`engine/src/core/mtp.cpp`. That patch is a modification of an MIT-licensed work. It is offered
under this repository's MIT licence, which is compatible with — and adds no restriction beyond —
upstream Strata's MIT terms. Any redistribution of the patch together with Strata source must
retain **both** the upstream Strata copyright notice above and this repository's notice.

This repository is **not affiliated with, endorsed by, or sponsored by** the Strata project. The
name "Strata" is used only to identify the upstream software this record measures, which is the
use MIT permits for describing origin.

---

## 3. Qwen4-35B-A3B and the Unsloth Dynamic 2.0 GGUF quantizations — Apache-2.0

The licence was read **directly from the GGUF header** of each file used, by parsing the GGUF
key/value block (version 3), not from a web page or a filename convention.

### 3.1 Exact keys read

| GGUF key | `…UD-IQ2_S-00001-of-00002.gguf` | `…UD-IQ1_M-00001-of-00002.gguf` | `mtp-Qwen4-35B-A3B-Q8_0.gguf` |
|---|---|---|---|
| `general.license` | `"apache-2.0"` | `"apache-2.0"` | `"apache-2.0"` |
| `general.name` | `"Qwen4-35B-A3B"` | `"Qwen4-35B-A3B"` | `"Qwen4-35B-A3B"` |
| `general.architecture` | `"qwen4exp"` | `"qwen4exp"` | `"qwen4exp"` |
| `general.quantized_by` | `"Unsloth"` | `"Unsloth"` | `"Unsloth"` |
| `general.repo_url` | `"https://huggingface.co/unsloth"` | `"https://huggingface.co/unsloth"` | `"https://huggingface.co/unsloth"` |
| `general.tags` | `["unsloth"]` | `["unsloth"]` | `["unsloth"]` |
| `general.size_label` | `"256x23B"` | `"256x23B"` | `"256x1.1B"` |
| `general.type` | `"model"` | `"model"` | `"model"` |
| `general.file_type` | `28` (integer) | `31` (integer) | `7` (integer) |
| `general.quantization_version` | `2` | `2` | `2` |

Calibration provenance is likewise declared in-header:

| GGUF key | Value |
|---|---|
| `quantize.imatrix.file` | `"Qwen4-35B-A3B-GGUF/imatrix_unsloth.gguf"` |
| `quantize.imatrix.dataset` | `"unsloth_calibration_Qwen4-35B-A3B.txt"` |
| `quantize.imatrix.entries_count` | `632` |
| `quantize.imatrix.chunks_count` | `93` |

### 3.2 Keys that are absent — recorded, not filled in

The following keys were explicitly tested for and **do not exist** in any of the three files:

`general.organization`, `general.author`, `general.license_link`, `general.base_model`,
`general.license.name`, `general.license.link`.

Consequently this record makes **no claim** about the upstream organisation or author beyond
`general.quantized_by = "Unsloth"` and `general.repo_url = "https://huggingface.co/unsloth"`,
both of which are quantization-provenance fields, not authorship of the base model. The base-model
author is not declared in these GGUF headers, so it is not asserted here.

### 3.3 What this means

`apache-2.0` is the licence **declared by the files themselves**. Apache-2.0 permits redistribution
subject to the licence terms (including NOTICE obligations and change-marking), which is why this
record *could* carry the weights — and deliberately does not. See §7.

Where this record quotes quality numbers for `UD-IQ2_S`, `UD-IQ1_M` and the campaign's own derived
"Hybrid" expert pack, those numbers are measurements of *these files*. The Hybrid pack is a
campaign-constructed re-mix of tensors from the `UD-IQ1_M` and IQ3_XXS/IQ3_S quantizations and is
**not** distributed here; it is described only.

---

## 4. llama.cpp — MIT

- **Project:** llama.cpp / ggml — https://github.com/ggml-org/llama.cpp
- **Licence:** MIT
- **Copyright line, verbatim from `src/llamacpp/LICENSE`:**

  > Copyright (c) 2023-2026 The ggml authors

Built from source on the measurement machine (CUDA 13.4, `sm_89`) and used as the **independent
differential reference**: `llama-perplexity` produced the PPL anchor, and `llama-tokenize`
produced the token ids used to prove the PPL corpus contains zero duplicated token windows.

This record contains **no llama.cpp source and no llama.cpp binaries**. It reports numbers produced
by those tools and describes how they were invoked.

---

## 5. NInfer, Inkling-2-Mini and Ternary Bonsai 2.5 — external baselines

These are **external systems this record compares against**, not dependencies. Nothing from them is
included in this repository: no engine source, no engine binary, no model file, no tokenizer, no
converted artifact.

### 5.1 NInfer

- **Engine licence:** **Apache-2.0** — read from `C:\NInfer\repo\LICENSE` (full Apache License 2.0
  text, no added terms).
- **Build used:** NInfer-4090 Windows x64 `v2026.11.16`, a prebuilt control binary used unmodified.
- **NInfer's own model cards** under `repo/model-cards/` (e.g. `Qwen3.8-27B-NInfer`) declare
  `license: apache-2.0` in their front matter. Those model cards are not redistributed here.

### 5.2 Inkling-2-Mini SQ-10 (Thinking Machines)

- **Model:** `Inkling-2-Mini`, served from a production install as `Inkling-2-Mini-SQ-10.strata`
  through `strata-inkling.exe` (engine `0.1.72`), read-only.
- **Licence:** **not stated in any licence or model-card file present on this machine.** No
  `LICENSE`, `COPYING`, `NOTICE` or model card carrying licence terms accompanied the installed
  artifact. This record therefore makes **no licence claim** for Inkling-2-Mini and treats it as
  fully reserved by its rights holder.
- **Consequence:** it is used only as a *benchmark subject*. It is never copied, converted,
  re-quantized for distribution, or bundled. See §7.

### 5.3 Ternary Bonsai 2.5 27B (Prism ML)

- **Model:** `bonsai25_27b_vl_mtp_q4q5.ninfer` (6.87 GB), served by NInfer, read-only and unchanged.
- **Licence:** **not stated in any licence or model-card file present on this machine**, for the
  same reason as §5.2. No licence claim is made; fully reserved by its rights holder.
- **Additional note recorded honestly:** the upstream NInfer `README.md` attributes the Bonsai 2.5
  agentic-coding gains to Prism and states they were not independently reproduced upstream. This
  campaign's Bonsai figures (and the Bonsai `0/3` crash result in the 3-way suite) are its own
  measurements of a binary it did not modify.
- **Consequence:** benchmark subject only. Never redistributed.

### 5.4 Required attribution wording

Any publication, slide or derivative work that quotes the comparative numbers in this record should
carry the following:

> Comparative baselines were measured against NInfer-4090 (Apache-2.0) with Inkling-2-Mini
> (Thinking Machines) and Ternary Bonsai 2.5 27B (Prism ML) served by that engine. Those models and
> that engine are the property of their respective rights holders and are not distributed with this
> record; only the measured numbers are reported here.

---

## 6. Corpora used for evaluation — excluded from redistribution

Three corpora matter. **None of the third-party text is redistributed** in this repository.

| Corpus | What it is | Contains third-party text? | In this repo? |
|---|---|---|---|
| `swarm/zeta/ppl-corpus.txt` (≈15,944 tokens) | Early fixed prose corpus for the PPL gate | Yes (campaign docs + documentation) | **No** |
| `swarm/phase2a/ppl-corpus-40k.txt` (46,620 tokens) | The decisive zero-duplicate 40K PPL corpus | **Yes** — see below | **No** |
| `raw/phase1/corpus-ids.txt` | Integer token ids for a prompt used in determinism checks | Derived from a prompt | **No** |

### 6.1 Provenance of `ppl-corpus-40k.txt` — verified from its builder and manifest

`swarm/phase2a/build_corpus.py` assembles the corpus from three source classes, and its manifest
`ppl-corpus-40k.json` lists 79 scanned files, 423 kept fragments, 235 paragraphs used:

1. **Campaign-authored Markdown** — `swarm/**/*.md` (reports, blueprints, reviews, escalations).
   Original campaign work.
2. **Python standard library sources and docstrings** — from `sys.base_prefix/Lib` (asyncio, email,
   http, json, logging, collections, typing, unittest, …). **Third-party (PSF-2.0) text.**
3. **Documentation Markdown** — `src/strata/docs/**/*.md` (**Strata, MIT**) and
   `src/llamacpp/**/*.md` (**llama.cpp, MIT**), plus `swarm/iota/tqllm/**/*.md`
   (**tqLLM, Apache-2.0**; e.g. `CHANGELOG.md` alone contributes 153 fragments).

Because classes 2 and 3 are third-party works, the assembled corpus is a **derivative compilation of
third-party text** and is **excluded from this repository entirely**. What is redistributed instead
is the *evidence about* the corpus — its token count, paragraph count, zero-duplicate proof and the
manifest of which files it drew from — which is what a reader needs to audit the PPL result without
receiving the source text.

The corpus's own integrity properties are recorded for audit (from `ppl-corpus-40k.json`):
46,620 tokens, 146,125 characters, 235 paragraphs used of 423 available, 50 paragraphs rejected for
overlap, **0 duplicated 13-token windows out of 46,608**, 32,768 tokens scored by `-c 512
--chunks 64`, 13,852-token margin against wraparound.

### 6.2 Test prompts and task suites

The intelligence and 3-way suites (`swarm/bench3way/tasks_intelligence.py`,
`swarm/delta/quality.py`) define their tasks **inline as hand-authored prompts** — arithmetic,
JSON-schema, Python/C++ code-fix, rename and copy tasks with programmatic checkers. Inspection
found **no third-party benchmark corpus** (no HumanEval, MBPP, GSM8K, MMLU or similar) imported or
vendored. The synthetic entities (e.g. `SKU ZX-14`, country code `QX`) are invented placeholders.
These prompt definitions are original campaign work and may be redistributed.

### 6.3 Reproduction without redistribution

Anyone re-running the PPL gate should rebuild the corpus from the stated sources locally using the
documented builder procedure, accepting the source licences themselves. This record supplies the
recipe and the acceptance criteria, not the text.

---

## 7. What is NOT redistributed, and why

This list is the operative boundary. If a file type appears here, it is not in this repository.

**Model weights and model artifacts**
- `*.gguf` — including `Qwen4-35B-A3B-UD-IQ2_S` (both shards), `UD-IQ1_M` (both shards), and
  `mtp-Qwen4-35B-A3B-Q8_0.gguf`. Even though Apache-2.0 would permit redistribution, the weights are
  large, versioned upstream, and better obtained from their publisher. Excluded deliberately.
- `*.safetensors`, `*.bin`, `*.pt`, `*.pth`, `*.onnx`.
- `*.ninfer` — the Bonsai 2.5 and Qwen3.8 artifacts used by the baseline engine.
- `*.strata` — the Inkling-2-Mini SQ-10 artifact.
- The campaign's derived **Hybrid expert pack** (tensor re-mix of IQ1_M and IQ3 quantization
  outputs). Described, never shipped.
- Tokenizers, imatrix files, `expert-profile-*.bin` and packs (`packs/pack-IQ2_S`).

**Engine and tool binaries**
- `*.exe`, `*.dll`, `*.pdb`, `*.lib`, `*.so`, `*.dylib` — including `strata.exe`, the
  `strata-q4-lite`/`strata-control` release archives, `strata-inkling.exe`, and the NInfer binary.
- `llama-cli`, `llama-perplexity`, `llama-tokenize` builds.
- Release installers: `Strata-0.2.26-*`, `strata-feed*.json`, `latest.json`, `install-manifest.txt`.
  The reference checksums for these upstream artifacts live upstream in `SHA256SUMS.txt`; this
  repository does not republish the binaries or their signing material.

**Third-party text**
- `ppl-corpus-40k.txt`, `ppl-corpus.txt`, `corpus-ids.txt` and any other assembled corpus.
- Any vendored copy of Python stdlib, llama.cpp, Strata or tqLLM documentation.

**Everything else that is not this record**
- The upstream Strata source tree, the llama.cpp source tree, and the full campaign working tree
  (`raw/`, `swarm/`, `work/`, `runs/`). Only curated result artifacts under `results/` and curated
  docs are published.
- Machine-specific runtime material: logs, DBG traces, PID files, GPU lock state, absolute local
  paths and user-home directories.

`.gitignore` enforces these exclusions mechanically so a stray `git add .` cannot publish weights or
binaries.

---

## 8. Integrity of the measured environment

The numbers in this record were produced against installations this campaign did **not** modify.
This is auditable, and the audit is preserved.

`raw/phase3/integrity-audit.json` records, for the measurement session starting at epoch
`1796467768.0`:

- **Protected roots:** the Strata production install (33,088 files) and the NInfer install
  (4,754 files) — **0 files touched after session start** in either root. Absolute install paths are
  templated out of this record deliberately; see the privacy section of
  `docs/LICENSING_AND_REDISTRIBUTION_AUDIT.md`.
- **Shipped engine:** `engine/strata.exe`, SHA-256
  `87f86389063049b389366ec0d80b038e5c95ce36265fac364828d2cde94eefe7`, 236,190,208 bytes,
  **byte-identical to its release archive member**
  (`strata-q4-lite-0.1.74-windows-x86_64-cuda-cuda13.tar.gz`, archive SHA-256
  `11ed1b77d2142d684bb708d76c8168f39290473fb99845c8091d799025c708dd`, which matches the published
  manifest), and its modification time predates the session start.
- **Reference archive checks:** 4 checked, 3 matched (`install.sh`, the `strata-control` zip and the
  `strata-q4-lite` tarball). One mismatch is disclosed rather than suppressed: `install.ps1` has
  manifest `231b63…` but an on-disk `dffb5a…`, and that release asset was **not downloaded** on this
  machine; the record also notes a same-named `install.sh` in a llama.cpp git-hooks directory that is
  a source-tree copy, not the release artifact.

The production app (0.2.24) and engine (0.1.72) referenced by the Inkling baseline were left running
and unmodified; where the campaign stopped a production server for measurement it restarted it in
its original configuration.

---

## 9. Authorship, Research Program Lineage, and AI-Assisted Engineering

Consistent with the attribution conventions of the companion repository [`SaltShakerer/strata-ada-opt`](https://github.com/SaltShakerer/strata-ada-opt):

- **Author / Lead Architect & Experimentalist:** **Lorenzo Inocencio (`SaltShakerer`)** — defined optimization objectives, hardware platform constraints, experimental controls (immutable reference binary, GPU exclusivity lock, `--deterministic` parity gates, zero-duplicate PPL gate, quality/intelligence gates), promotion/rejection criteria, and publication governance.
- **AI-Assisted Engineering & Independent Review:** Executed under T3 Code multi-agent orchestration (lead orchestrator, delegated CUDA/benchmarking/remediation workers, and independent adversarial verification passes across distinct model families). All quantitative claims are backed by primary machine-readable artifacts under `results/` rather than agent assertions.
- **Git Lineage:** `SaltShakerer/strata-ada-opt-qwen4` and `SaltShakerer/strata-ada-opt` are **standalone companion repositories** with independent Git histories. Neither repository is a Git fork of `Niko1221/Strata` or of each other; each anchors its own unified patch(es) to its specific upstream Strata commit (`03bb4f4` vs. `119f81f`).

---

## 10. Contact and corrections

Corrections to attribution in this file are welcome and should be raised as an issue against the
published repository. If you are a rights holder and believe a boundary in §7 has been crossed,
that is a defect in this record and will be fixed by removal, not argued.

---

*Licence texts quoted above are reproduced in the minimum necessary form for attribution. The
complete texts are available at their upstream sources: MIT —
https://opensource.org/license/mit ; Apache-2.0 — https://www.apache.org/licenses/LICENSE-2.0 ;
CC BY 4.0 — https://creativecommons.org/licenses/by/4.0/ ; Python-2.0 —
https://docs.python.org/3/license.html .*

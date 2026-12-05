# Licensing and Redistribution Audit

**Repository:** `SaltShakerer/strata-ada-opt-qwen4` — Qwen4-35B-A3B Ada (`sm_89`) Optimization Campaign Record (companion to `SaltShakerer/strata-ada-opt`)
**Version audited:** 1.0.0 (published on GitHub; Zenodo archival deferred)
**Audit date:** 2026-12-05
**Method:** every licence statement below was read directly from the upstream artifact on the
measurement machine. GGUF terms were read from the binary header's key/value block, not from a web
page, a filename, or a README claim. Where an upstream artifact states no licence, that absence is
recorded as a finding rather than resolved by assumption.

**Auditor role:** licensing, attribution, privacy/security and Zenodo-release readiness.
**Runtime cost:** zero GPU. No engine, build or benchmark was invoked for this audit. All source
directories were read-only; the only writes were the eight deliverables listed in §8.

**Revision (2026-12-05, post-Flint Stage 1):** findings P-02 (local-user-path leaks) and the `.pyc`
bytecode caches it referenced are **REMEDIATED** and verified by the S-2 scan in §7.4; §7.2–§7.4,
§9 and §10 were updated in place to reflect the closed state. The original audit's eight-file write
scope is unchanged; this revision records remediation performed by the owning workstreams and
verified here.

**Revision (2026-12-05, post-Glyph Cluster Stage 2C):** the independent Stage 2C verification is
**COMPLETE**. All three reports — `glyph-r1-claims-evidence.md`, `glyph-r2-chronology-repro.md`,
`glyph-r3-licensing-privacy-release.md` — returned **PASS WITH FIXES REQUIRED**, with **0 blocking
content/PII/hash defects**. Every actionable code/doc/metadata fix was applied in the final
remediation pass, including the metadata-schema items this audit owns: `CITATION.cff` now expresses
the dual licence as a CFF 1.2.0 multi-licence list (`MIT`, `CC-BY-4.0`) with an inline comment
describing the split, and `.zenodo.json` keeps a single `{"id": "MIT"}` object (the Zenodo
`.zenodo.json` schema takes one licence for `upload_type: "software"`) with an explicit `notes`
sentence recording that constraint and reiterating CC BY 4.0 for prose and `results/`. Both files
were validated (`yaml.safe_load` / `json.loads`). The remaining open gates are maintainer-and-release-
engineering only: R-1 (identity/ORCID/repo URL), R-4 S-1 (pushed-clone scan), R-7 (explicit
maintainer approval before external push or DOI mint).

---

## 1. Executive summary

| Question | Answer |
|---|---|
| Can this repository be published publicly? | **Yes**, as currently scoped: docs, result artifacts, one patch, profiles and scripts. |
| Does it redistribute model weights? | **No.** No `*.gguf`, `*.safetensors`, `*.bin`, `*.ninfer`, `*.strata`. |
| Does it redistribute engine binaries? | **No.** No `*.exe`/`*.dll`/archives; `.gitignore` blocks them mechanically. |
| Does it redistribute third-party text? | **No.** The assembled PPL corpora are excluded; only evidence *about* them is published. |
| Is the patch licence-compatible with upstream? | **Yes.** Strata is MIT; the patch is MIT; no added restriction. |
| Is every upstream licence verified rather than assumed? | **Yes** for Strata, Qwen4 GGUFs, llama.cpp, NInfer, tqLLM, Python. **No stated licence exists** for Inkling-2-Mini and Bonsai 2.5 — recorded as reserved, not redistributed. |
| Are there unresolved licence risks? | **Two attribution gaps** (§4.2, §4.3) that are neutralized by non-redistribution, plus **one model-author field absent from GGUF** (§3.2) that is recorded rather than guessed. |
| Is author metadata final? | **Yes** — confirmed as `Lorenzo Inocencio` (`SaltShakerer`), matching companion repo `SaltShakerer/strata-ada-opt`; official slug `SaltShakerer/strata-ada-opt-qwen4`; Zenodo DOI intentionally deferred. |
| Privacy/PII status at audit time | **Clean** — a full-tree `audit_release.py` run (S-2) returns PASS with 0 local-user-path hits, 0 secrets, and 0 `.pyc` artifacts (§7.4). The pre-push R-4 re-scan against the *pushed* tree remains required. |

**Bottom line:** nothing found in this audit blocks a local tag. Two things block an *external*
release: maintainer confirmation of author metadata, and the R-4 re-scan of the **pushed** tree in
§7.3 (the assembled local tree already passes as S-2). P-02, the only hard path-leak finding, is
closed. The Glyph Cluster Stage 2C independent verification is **complete** (§10) — all three
reports `PASS WITH FIXES REQUIRED` with 0 blocking content/PII/hash defects, and every actionable
fix applied.

---

## 2. Licence inventory and compatibility matrix

| Component | Version / identity | Licence (verified) | Source of truth | Compatible with MIT repo? | Included? |
|---|---|---|---|---|---|
| Strata (upstream engine) | `v0.2.26`, base `119f81f`, engine 0.1.74 | MIT | `src/strata/LICENSE` | Yes — same licence | Patch text only |
| Qwen4-35B-A3B `UD-IQ2_S` | Unsloth Dynamic 2.0, 2 shards | Apache-2.0 (declared) | GGUF KV header | Yes — permissive, NOTICE-aware | No weights |
| Qwen4-35B-A3B `UD-IQ1_M` | Unsloth Dynamic 2.0, 2 shards | Apache-2.0 (declared) | GGUF KV header | Yes | No weights |
| `mtp-Qwen4-35B-A3B-Q8_0` | MTP drafter head, 1.1B | Apache-2.0 (declared) | GGUF KV header | Yes | No weights |
| llama.cpp / ggml | built from source, CUDA 13.4, sm_89 | MIT | `src/llamacpp/LICENSE` | Yes | No source/binaries |
| NInfer | `2026.11.16` Windows x64 prebuilt | Apache-2.0 | `C:\NInfer\repo\LICENSE` | Yes (as described baseline) | No binaries |
| Inkling-2-Mini SQ-10 | Thinking Machines, `.strata` install | **None stated on machine** | see §4.2 | N/A — not redistributed | **No** |
| Ternary Bonsai 2.5 27B | Prism ML, `.ninfer` | **None stated on machine** | see §4.3 | N/A — not redistributed | **No** |
| tqLLM documentation | used as corpus material | Apache-2.0 | `swarm/iota/tqllm/LICENSE` | Yes, but corpus excluded | **No** |
| Python standard library | corpus material | PSF-2.0 | `Python LICENSE` | Yes, but corpus excluded | **No** |
| CC BY 4.0 (this repo's docs) | — | CC BY 4.0 | this repository | Applies to `*.md` + `results/` | Yes |

### 2.1 Compatibility reasoning

- **Patch over MIT (Strata).** The accepted patch modifies `engine/src/core/mtp.cpp`. MIT imposes
  only notice retention, so an MIT-licensed patch adds no restriction and is fully compatible. The
  combined distribution must retain *both* copyright notices; `THIRD_PARTY_NOTICES.md` §2 states
  this and this repository's `LICENSE` repeats it.
- **Apache-2.0 models.** Apache-2.0 is compatible with an MIT-licensed repository. It would require
  a NOTICE file and change-marking **if** weights were redistributed. They are not, so those
  obligations are not triggered here. Apache-2.0's patent grant is unaffected by this record.
- **Dual licensing inside this repo (MIT + CC BY 4.0).** MIT applies to code; CC BY 4.0 applies to
  prose and result artifacts. These are disjoint scopes, so there is no conflict. CC BY 4.0 is
  chosen for the research artifacts because attribution should travel with the numbers, and because
  it is standard for Zenodo research deposits. A reader reusing a `results/*.json` measurement gets
  clear attribution terms; a reader reusing `scripts/` gets a software licence.
  **The machine-readable metadata reflects this split:** `CITATION.cff` declares the dual licence as
  a CFF 1.2.0 multi-licence list (`license: [MIT, CC-BY-4.0]`, valid under the 1.2.0 schema) with an
  inline comment naming the scopes; `.zenodo.json` necessarily records only `{"id": "MIT"}` because
  the Zenodo `.zenodo.json` schema takes a **single** licence object for `upload_type: "software"`,
  and its `notes` sentence documents that constraint and reiterates CC BY 4.0 for prose and
  `results/`. Both files were validated (`yaml.safe_load` / `json.loads`).
- **No copyleft anywhere** in the chain, so no reciprocal-obligation trap for downstream users.

---

## 3. Upstream licence metadata — exactly as read

### 3.1 Strata

`src/strata/LICENSE`, first three lines verbatim:

```
MIT License

Copyright (c) 2026 Niko1221 and the Strata contributors
```

No modification, additional clause, or dual-licence statement follows. The `README.md` badges the
project as MIT and links releases under `github.com/Niko1221/Strata`. Recorded version:
`v0.2.26`; `git describe` on the campaign tree reports `v0.2.26-1-gaed0711`, confirming the patch
sits exactly one commit above the `v0.2.26` tag on base `119f81f`.

### 3.2 Qwen4 GGUF metadata (the decisive check)

Read by parsing each file's GGUF header (version 3) key/value block only — no weight data read.

| Key | `UD-IQ2_S` shard 1 | `UD-IQ1_M` shard 1 | `mtp-…-Q8_0` |
|---|---|---|---|
| `general.license` | `apache-2.0` | `apache-2.0` | `apache-2.0` |
| `general.name` | `Qwen4-35B-A3B` | `Qwen4-35B-A3B` | `Qwen4-35B-A3B` |
| `general.architecture` | `qwen4exp` | `qwen4exp` | `qwen4exp` |
| `general.quantized_by` | `Unsloth` | `Unsloth` | `Unsloth` |
| `general.repo_url` | `https://huggingface.co/unsloth` | same | same |
| `general.size_label` | `256x23B` | `256x23B` | `256x1.1B` |
| `general.file_type` | `28` | `31` | `7` |
| `general.quantization_version` | `2` | `2` | `2` |
| `general.tags` | `["unsloth"]` | `["unsloth"]` | `["unsloth"]` |
| `quantize.imatrix.dataset` | `unsloth_calibration_Qwen4-35B-A3B.txt` | same | — |

**Finding L-01 — model author/organisation is not declared.** Keys `general.organization`,
`general.author`, `general.license_link`, `general.base_model`, `general.license.name` and
`general.license.link` were each tested for and are **absent** from all three files. Therefore this
record asserts **no** author or organisation for the base model, and names only the quantizer
(`general.quantized_by = Unsloth`). This is a deliberate refusal to infer.
*Severity: informational.* Mitigation: none required while no weights are redistributed; if the
record is ever extended to include weights, the base-model card must be consulted directly.

### 3.3 llama.cpp

`src/llamacpp/LICENSE`, first three lines verbatim:

```
MIT License

Copyright (c) 2023-2026 The ggml authors
```

Built from source on the measurement machine. Used as the independent differential reference
(`llama-perplexity` for the PPL anchor, `llama-tokenize` for corpus token ids). Neither source nor
binaries are included here.

### 3.4 NInfer

`C:\NInfer\repo\LICENSE` is the full, unmodified Apache License 2.0 text with no appended terms.
NInfer's own model cards (`repo/model-cards/*/README.md`) declare `license: apache-2.0` in their
front matter. The engine's `README.md` additionally attributes Bonsai 2.5 agentic-coding gains to
Prism and states they were not independently reproduced — a claim this record does **not** adopt.

---

## 4. Attribution and provenance boundaries

### 4.1 What is original campaign work

The MTP drafter trunk-copy defect identification and loader patch (commit `aed0711`, +25 lines in
`engine/src/core/mtp.cpp`); the Hybrid expert-pack construction; the measurement harnesses and
launch profiles; the zero-duplicate corpus builder and paired per-chunk loss recovery; the
cross-engine 3-way suite; the Measurement Law; and the negative-result catalogue. These are covered
by this repository's MIT licence (code) and CC BY 4.0 (documentation).

### 4.2 Finding A-01 — Inkling-2-Mini has no licence file on this machine

No `LICENSE`, `COPYING`, `NOTICE`, or licence-bearing model card accompanies the installed
`Inkling-2-Mini-SQ-10.strata` artifact or its tokenizer pack. There is therefore **no verified
licence** to cite.

*Severity: medium if redistributed; none as scoped.*
*Decision:* treat Inkling-2-Mini as **fully reserved by its rights holder**. It is a benchmark
subject only — never copied, converted, re-quantized for distribution, or bundled. Reported are its
measured numbers (e.g. 60.5 tok/s, 0% prompt-cache reuse), which are facts about a measurement.
*Attribution wording* is supplied in `THIRD_PARTY_NOTICES.md` §5.4.
*Re-open condition:* if a licence is ever obtained, record it here and revisit.

### 4.3 Finding A-02 — Ternary Bonsai 2.5 has no licence file on this machine

Same situation for `bonsai25_27b_vl_mtp_q4q5.ninfer`. No licence artifact was found for the model
on this machine (the Apache-2.0 files found are NInfer's own engine and its Qwen model cards, which
are different works).

*Severity: medium if redistributed; none as scoped.*
*Decision:* benchmark subject only; fully reserved; never redistributed.
*Additional honesty note:* the Bonsai `0/3` crash result in the 3-way suite is this campaign's
measurement of a binary it did not modify, and the campaign's Bonsai tok/s figure was already
flagged as a non-comparable cold-fleet number.

### 4.4 Finding A-03 — tqLLM prose entered the PPL corpus

`build_corpus.py` scans `swarm/iota/tqllm/**/*.md`, and the corpus manifest shows tqLLM material
contributing heavily (`CHANGELOG.md` alone: 153 fragments). tqLLM is Apache-2.0. Reusing its prose
as perplexity input is compatible reuse, but it makes the assembled corpus a compilation of
third-party text.

*Severity: low.* *Decision:* the corpus is excluded from the repository (§5). The convergence
observation in `CONTRIBUTIONS.md` C-01 (tqLLM independently describing the same trunk-copy fix) is an
attributed observation, not copied code.

### 4.5 Finding A-04 — Python standard library text in the PPL corpus

`build_corpus.py` reads `sys.base_prefix/Lib` modules (asyncio, email, http, json, typing, unittest,
…). This is PSF-2.0 text. Same decision: corpus excluded; builder procedure documented so a reader
can rebuild it locally under the source terms.

---

## 5. Redistribution restrictions and rationale

### 5.1 Excluded, with the reason for each exclusion

| Excluded class | Concrete examples | Why excluded |
|---|---|---|
| Model weights | `*.gguf` (IQ2_S ×2 shards, IQ1_M ×2 shards, MTP Q8_0), `*.ninfer`, `*.strata` | Large, versioned upstream, best obtained from publisher; avoids triggering weight-redistribution obligations and repository bloat |
| Derived model packs | Hybrid expert pack, `packs/pack-IQ2_S`, `expert-profile-*.bin`, tokenizers, imatrix | Campaign-constructed or upstream artifacts; not needed to audit any published number |
| Engine binaries | `strata.exe`, `strata-inkling.exe`, `strata-q4-lite`/`strata-control` archives, NInfer binary, `llama-*` builds | Binary redistribution carries signing/AV/update obligations and offers no research value |
| Installers/feeds | `Strata-0.2.26-*`, `strata-feed*.json`, `latest.json`, `install-manifest.txt` | Release infrastructure, not research output; checksums are already published upstream |
| Third-party corpora | `ppl-corpus-40k.txt`, `ppl-corpus.txt`, `corpus-ids.txt` | §4.4, §4.5: compiled third-party text |
| Vendored upstream trees | `src/strata`, `src/llamacpp`, `swarm/iota/tqllm` | Obtain from upstream; avoids stale forked copies |
| Raw lab state | `raw/`, `work/`, `runs/`, `logs/`, `*.log`, `*.pid`, GPU-lock files | Contains absolute local paths, hostnames and machine state (see §7) |

### 5.2 Included, and why it is safe

Documentation (`*.md`), curated result artifacts under `results/` (JSON/CSV of measurements,
manifests, checksums), the single accepted patch, launch profiles, and evaluation scripts. Every one
of these is either original campaign work or a measurement of an upstream system. None embeds
upstream source, weights or third-party prose.

### 5.3 Mechanical enforcement

`.gitignore` blocks weights, binaries, archives, caches, logs, secrets, machine state and raw
directories, with one deliberate exception: **curated, sanitized evidence logs under `results/` are
explicitly un-ignored** (`!results/**/*.log`, `!results/**/*.out`) so the archived artifacts cited as
primary evidence ship with the record. Raw logs anywhere else remain blocked. The automated gate
`publication/audit_release.py` independently fails the build if a
forbidden extension (`*.exe`, `*.dll`, `*.gguf`, `*.safetensors`, `*.bin`, …) is present anywhere in
the tree, and verifies that `engine/strata.exe` still has its expected SHA-256.

---

## 6. Research-artifact licensing decision (CC BY 4.0)

Documentation and `results/` are licensed **CC BY 4.0**, not MIT. Rationale, stated explicitly
because it is a design decision rather than a legal necessity:

1. **Attribution should travel with the numbers.** A measurement that gets quoted in a paper or a
   vendor blog should carry its source. CC BY 4.0 requires that; MIT does not (MIT's notice
   obligation is weak in practice for data).
2. **MIT is a software instrument.** Applying it to prose and tabular results is legal but
   semantically awkward — it speaks of "the Software" and disclaims in software terms.
3. **Zenodo alignment.** Research deposits conventionally use CC BY 4.0 for artifacts, making the
   GitHub release and the archived DOI mutually consistent and easy for downstream tooling to read.
4. **No loss of reuse.** CC BY 4.0 permits commercial and non-commercial reuse, adaptation and
   redistribution; the only cost is credit, which is the point.
5. **No conflict with the code licence.** The scopes are disjoint; `LICENSE` states which applies
   where, and this document repeats it.

The accepted patch and all `scripts/` and `profiles/` content remain MIT, matching Strata.

---

## 7. Privacy, PII and credential audit

### 7.1 Criteria applied

| Class | What is searched for | Why it matters |
|---|---|---|
| Local user paths | `C:\Users\<name>`, `/home/<name>`, `\Users\<user>\` | Discloses the author's machine account name and directory layout |
| Personal email / identity | email addresses; personal-name strings | Directly identifying; also enables address harvesting |
| Machine identity | hostnames, drive serials, machine GUIDs, MAC addresses | Correlatable fingerprint of the author's hardware |
| Credentials | `sk-…`, `ghp_…`, `hf_…`, `AKIA…`, `Bearer …`, private-key blocks | Immediate compromise if published |
| Session identifiers | `.t3` / agent session IDs, conversation-spill paths, relay or proxy endpoints | Links the record to private working sessions |
| Private endpoints | non-loopback IPs, internal hostnames, auth-bearing URLs | Infrastructure disclosure |

### 7.2 Result at audit time

The first pass scanned the publication directory **as it then stood** (2 Markdown files, 70,549
bytes, before other workstreams landed their content) and found:

- Local user path (`C:\Users\...`): **0**
- Unix home path: **0**
- Email addresses: **0**
- GitHub / OpenAI / Hugging Face / AWS tokens: **0**
- Private-key blocks: **0**
- `Bearer` credentials: **0**
- `.t3` project paths: **0**
- Handle `SaltShakerer`: **0** — this is a *pseudonym*, intentionally public, and is not PII.
- Upstream attributions: **1** — `Niko1221` in `CONTRIBUTIONS.md` line 33. This is a **required**
  upstream attribution (MIT notice retention for Strata), not a leak. **Keep it.**

Because the tree grew during this audit, that first-pass result is a snapshot, not a certification.
Repeated gate runs against the assembled tree found leaks in files owned by other workstreams; those
were item **P-02** below and have since been **remediated**. The authoritative result is the **S-2**
run in §7.4 (PASS over the assembled tree), not this paragraph.

### 7.3 Full-repository scan — performed (S-2); R-4 re-scan of the push still required

The initial first-pass (§7.2) covered only the two files present at audit time. The repository's
substantive content (`results/`, `patches/`, `profiles/`, `scripts/`, the remaining root docs) has
since landed, and a **full-tree automated scan (S-2, §7.4) now returns PASS**: 0 local-user-path hits,
0 emails, 0 credentials, 0 `.pyc` artifacts, 0 broken relative links, 0 forbidden binaries. The
earlier `.pyc` caches and the four P-02 path leaks are gone. Therefore:

> **R-4 remains a release gate only in the sense that the release engineer must re-run the same
> scan against the *pushed* clone and append it to §7.4 as `S-1`.** The assembled local tree is
> already clean; there is no known outstanding leak.

The scan must cover the same criteria as §7.1, plus these known high-risk patterns specific to this
campaign's artifact types:

| Pattern | Where it is likely | Action |
|---|---|---|
| `C:\Users\<user>\` in result JSON / engine logs | `results/**/*.json`, captured stdout | Replace with `<USER_HOME>` or relative path |
| Absolute bench-root paths | launch profiles, harness scripts | Convert to repo-relative or `<BENCH_ROOT>` |
| Absolute NInfer / production-install paths | 3-way suite config, baseline scripts | Parameterize behind env vars |
| `.t3/projects/haven/...` evidence links | root docs, `CONTRIBUTIONS.md` | Already partially templated (`<USER_HOME>`); verify all |
| GPU/PCIe identifiers, driver versions | engine info JSON | Usually benign, but confirm no serial/MAC |
| Local ports / relay endpoints | harness scripts | Loopback only; confirm no auth-bearing URL |

### 7.4 Scan log (append runs here)

| Run | Date | Scope | Files | Outcome | By |
|---|---|---|---|---|---|
| S-0 | 2026-12-05 | publication dir as staged (docs only) | 2 | Clean — 0 PII, 0 secrets, 1 required upstream attribution | Doc Worker 6 |
| S-0b | 2026-12-05 | full tree as landed by parallel workstreams, via `audit_release.py` | 207 | **2 leaks found** — see P-02 below | Doc Worker 6 |
| S-1 | _pending_ | full repository post-Wave-1 | _tbd_ | **required before push** | _assignee_ |
| S-2 | 2026-12-05 | full tree after P-02 remediation, via `audit_release.py` | 223 | **PASS — 0 PII, 0 secrets, 0 `.pyc`, 0 broken links, 0 forbidden binaries** | Remediation Worker B |

**P-02 — concrete path leaks found in the tree — REMEDIATED.**
Repeated gate runs against the assembling tree had found hard-coded local user paths in four files.
All four have since been remediated by the owning workstreams:

| File | Line | Original content (username redacted here) | Status |
|---|---|---|---|
| `scripts/core.py` | 64 | `INKLING_ROOT = Path(r"C:\Users\<user>\Documents\Strata")` | **REMEDIATED** — now `Path(os.environ.get("STRATA_INKLING_ROOT", str(Path.home() / "Documents" / "Strata")))` |
| `scripts/tasks_intelligence.py` | 39 | `VS_DIR = Path(r"C:\Users\<user>\Documents\Codex\tools\VS2022")` | **REMEDIATED** — now `Path(os.environ.get("STRATA_VS_DIR", str(Path.home() / "Documents" / "Codex" / "tools" / "VS2022")))` |
| `scripts/README.md` | 59 | documentation example using an absolute user path | **REMEDIATED** — example now path-neutral |
| `profiles/README.md` | 23 | documentation example using an absolute user path | **REMEDIATED** — example now path-neutral |

**Verified remediation (run `S-2`, below):** `publication/audit_release.py` now returns
`"status": "PASS"` over the full tree — **0** `C:\Users\<name>` hits, **0** personal-email hits,
**0** credential hits, and **0** `.pyc`/`__pycache__` artifacts (the earlier bytecode caches Flint
flagged under `scripts/__pycache__/` were removed). P-02 is therefore **closed**; it no longer blocks
R-4. R-4 still requires the release engineer to re-run the scan against the pushed tree and log the
result, but the known leaks it previously blocked on are gone.

The same gate runs also reported 21 broken relative links in `README.md`, `CONTRIBUTIONS.md`,
`NEGATIVE_RESULTS.md` and `RESEARCH_LOG.md` — including `<USER_HOME>/.t3/...` evidence links that
should become plain citations rather than links, links to `docs/LICENSE` and `docs/THIRD_PARTY_NOTICES.md`
(these files sit at the repository root, not in `docs/`), and links to `METHODOLOGY.md` and
`CHANGELOG.md`, which had not landed at the time of this audit. Those are content-ownership issues,
tracked under R-5, not licensing defects.

### 7.5 Integrity of the measured environment (privacy-adjacent)

`raw/phase3/integrity-audit.json` is the evidence that the campaign did not modify production
installs, and it is preserved (curated) rather than paraphrased:

- Protected roots: the Strata production install (33,088 files) and the NInfer install (4,754 files)
  — **0 files touched after session start** (`1796467768.0`).
- Shipped engine `engine/strata.exe` SHA-256
  `87f86389063049b389366ec0d80b038e5c95ce36265fac364828d2cde94eefe7`, byte-identical to its release
  archive member; archive SHA-256 matches the published manifest.
- Archive checks: 4 checked / 3 matched. **`install.ps1` mismatch disclosed** (manifest
  `231b63…`, on-disk `dffb5a…`, asset not downloaded on this machine). A same-named `install.sh` in a
  llama.cpp git-hooks directory is a source-tree copy, not the release artifact — noted, not
  suppressed.

Note for publication: this file contains absolute local paths. **Publish the curated version with
paths templated**; do not ship the raw capture verbatim (see §7.3).

---

## 8. Files written by this audit

Exactly these eight, all inside
`C:\Strata-Qwen4-Bench\publication\qwen4-ada-optimization-record\` and nothing else:

1. `LICENSE`
2. `THIRD_PARTY_NOTICES.md`
3. `CITATION.cff`
4. `.zenodo.json`
5. `.gitignore`
6. `docs/LICENSING_AND_REDISTRIBUTION_AUDIT.md` (this file)
7. `docs/RELEASE_CHECKLIST.md`
8. `RELEASE_NOTES_v1.0.0.md`

No source directory was modified. No engine, build or benchmark was run. No external release, push
or Zenodo deposit was performed.

---

## 9. Findings register

| ID | Finding | Severity | Status | Owner |
|---|---|---|---|---|
| L-01 | GGUF declares `apache-2.0` but no author/organisation/license_link keys | Info | Recorded; no claim made | Doc Worker 6 |
| A-01 | Inkling-2-Mini has no licence file on this machine | Medium if redistributed | Neutralized by non-redistribution | Maintainer |
| A-02 | Ternary Bonsai 2.5 has no licence file on this machine | Medium if redistributed | Neutralized by non-redistribution | Maintainer |
| A-03 | tqLLM (Apache-2.0) prose inside assembled PPL corpus | Low | Corpus excluded | Doc Worker 6 |
| A-04 | Python stdlib (PSF-2.0) text inside assembled PPL corpus | Low | Corpus excluded | Doc Worker 6 |
| P-01 | R-4 full-repo PII/secret scan — local tree done (S-2 PASS); pushed-tree re-scan outstanding | **High (gate)** | **Partially closed — local PASS; push re-scan open** | _assignee_ |
| P-02 | Hard-coded local user paths in 4 files: `scripts/core.py:64`, `scripts/tasks_intelligence.py:39`, `scripts/README.md:59`, `profiles/README.md:23` | **High (gate)** | **CLOSED — remediated; S-2 PASS (0 PII, 0 `.pyc`)** | _scripts/profiles owners_ |
| M-01 | Author legal name / ORCID / repo URL / DOI are placeholders | **High (gate)** | **Open — blocks external push** | Maintainer |

---

## 10. Sign-off

| Gate | Name | Verdict | Date |
|---|---|---|---|
| Licensing & attribution audit complete | Doc Worker 6 | Pass with open items P-01, M-01 | 2026-12-05 |
| Flint 40B independent adversarial review (Stage 1) | Flint 40B (`opencode/flint-40b-free`) | **Complete** — 3 parallel axes; findings harvested and remediated (P-02 closed) | 2026-12-05 |
| Glyph Cluster independent adversarial review (Stage 2C) | Glyph Cluster | **Complete** — `glyph-r1-claims-evidence.md`, `glyph-r2-chronology-repro.md`, `glyph-r3-licensing-privacy-release.md`, all **PASS WITH FIXES REQUIRED**, 0 blocking content/PII/hash defects; all actionable fixes applied in final remediation | 2026-12-05 |
| Maintainer approval for external publication | _pending_ | — | — |

Stage 2C is closed. The remaining gates before external publication are maintainer/release-
engineering only: **R-1** (`M-01`: author identity, ORCID, repo URL), **R-4 S-1** (full scan of the
pushed clone; the local tree already passes as S-2), and **R-7** (explicit maintainer approval before
any GitHub push or Zenodo DOI mint). P-02 is closed as of S-2; no blocking content, PII, or hash
defects remain from Stage 2C.

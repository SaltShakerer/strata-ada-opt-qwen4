# Continuous documentation SOP — parallel documentation workstream

Applies to every phase of the Qwen4-35B-A3B Ada optimization campaign and to any successor
campaign that reuses this publication layout. It defines how documentation runs **in parallel**
with measurement work without ever touching it, what must be updated when a result lands, and the
review gate that must pass before anything is tagged, pushed or minted.

Status: standing SOP. Amendments require maintainer approval and a `CHANGELOG.md` entry.

---

## 1. Non-interference invariant (hard rules)

The documentation workstream is a **reader**, not an experimenter. These rules are not
aspirational; a violation invalidates the run it interferes with.

1. **Zero GPU.** The doc workstream never launches an engine, server, benchmark, profiler, or any
   CUDA workload. It never calls `nvidia-smi` in a way that resets or locks clocks, and never runs
   `llama-perplexity`, `strata.exe`, `ninfer*`, or a model.
2. **Zero build contention.** It never invokes `cmake`, `ninja`, `msbuild`, `cl.exe`, `nvcc`, or
   `build_*.bat`. Builds change CPU/disk/VRAM pressure and can perturb a concurrent measurement.
3. **Read-only on active experiment workspaces.** It never edits, moves, deletes or "tidies"
   anything under `src\`, `swarm\`, `control\`, `models\`, `packs\`, `work\`, `runs\`, `raw\`,
   `logs\`, `configs\`, `engine\`, or the `profiles\` used by a live run. It never checks out a
   branch, applies a patch, or runs `git clean`.
4. **Write-only in the publication tree.** Its only write targets are:
   `publication\qwen4-ada-optimization-record\` and its `docs\`, `patches\`, `profiles\`,
   `scripts\`, `results\` subdirectories. Staging happens in a scratch directory outside the
   active trees.
5. **No binary or credential copying.** It never copies `*.exe`, `*.dll`, `*.gguf`, `*.bin`,
   model weights, tokens, keys, or personal absolute paths (`<USERPROFILE>\...`) into the publication.
   Paths are placeholders (`<BENCH_ROOT>`, `<STRATA_INSTALL_ROOT>`, `<VS2022_ROOT>`).
6. **Lock awareness.** If `runs\GPU-LOCK` exists or a `strata.exe` is alive, the doc workstream
   may still read, but must not run any command that could contend for the GPU or the build tree.
   It never breaks, steals or waits on the lock.
7. **Evidence immutability.** Raw artifacts under `raw\` are read-only evidence. The doc
   workstream records their paths and hashes; it never rewrites, normalizes or "fixes" them. A
   corrected interpretation goes in prose, with the original artifact preserved.
8. **No invented facts.** No architecture, requirement, prior decision, result, status or
   citation may be written unless a primary file or command output supports it. "I could not
   verify this" is a valid and required sentence.

Violation handling: stop, report the event, record it in `CHANGELOG.md`, and have the maintainer
decide whether the concurrent measurement must be discarded.

---

## 2. Roles

| role | responsibility |
|---|---|
| **Doc worker (DeepSeek)** | reads primary artifacts, drafts/updates the documentation set, produces evidence maps and hashes. Never measures. |
| **Flint — initial auditor** | first independent audit: claim-to-evidence, arithmetic, provenance, redaction, cross-file consistency. |
| **Glyph Cluster — independent auditor** | second, independent audit in a fresh context: adversarial reproduction reasoning, contradiction hunt, release readiness. Does not see Flint's conclusions before submitting its own. |
| **Reconciler (DeepSeek)** | merges both audit reports, checks each claim against artifacts, preserves both originals, lists unresolved disagreements. |
| **Maintainer (GLM lead)** | final adjudication, approval, and the only role allowed to authorize an external tag/push/Zenodo mint. |

Independence rule: Flint and Glyph Cluster audit the **same frozen snapshot** and submit
conclusions independently. Neither may be told the other's findings before its own report is
filed. The reconciler is the first party allowed to see both.

---

## 3. Trigger matrix

When any of the following lands, the doc worker updates the listed files **in the same work
cycle** (not "later"). "Results" means the phase's own directory under `results\phaseN\`.

| trigger | required updates | evidence required |
|---|---|---|
| **New discovery / measurement** (a number that changes understanding) | `RESEARCH_LOG.md`; `RESULTS.md`; `CONTRIBUTIONS.md` (if it is a contribution); `CHANGELOG.md`; `results\MANIFEST.json`; `results\SHA256SUMS.txt` | raw artifact path, command, engine/build id, n, median + worst, `ms/round` + `tpr` |
| **Adopted optimization** (source or config) | `RESULTS.md`; `CONTRIBUTIONS.md`; `CHANGELOG.md`; `patches\README.md` (accepted table); `REPRODUCE.md` (apply/build/run); `results\MANIFEST.json`; `results\SHA256SUMS.txt` | commit range, patch hash, parity result, before/after table, profile diff |
| **Ablation** (neutral or partial) | `RESULTS.md`; `RESEARCH_LOG.md`; `NEGATIVE_RESULTS.md` when the verdict is null/negative; `CHANGELOG.md` | arm matrix, parity 3/3, overlap analysis, why not adopted |
| **Negative result / rejected patch** | `NEGATIVE_RESULTS.md`; `RESEARCH_LOG.md`; `patches\rejected\README.md`; `CHANGELOG.md` (if it changes the ship list); `results\MANIFEST.json`; `results\SHA256SUMS.txt` | defect/reproduction, quality counts, parity failure, exact rejection reason |
| **Profile change** | `profiles\` (script + README table); `REPRODUCE.md`; `RESULTS.md`; `CHANGELOG.md`; `results\MANIFEST.json`; `results\SHA256SUMS.txt` | measured row, flags, live-test result, rollback note |
| **Harness / tooling change** | `scripts\`; `scripts\README.md`; `REPRODUCE.md`; `CHANGELOG.md` | source path, verbatim vs patched declaration, syntax/compile result, known defects |
| **Correction / errata** (a published claim was wrong) | `CHANGELOG.md` (correction entry first); `RESULTS.md` (inline errata, original retained); `RESEARCH_LOG.md`; `NEGATIVE_RESULTS.md` if a negative claim changes | old claim, new claim, the artifact that forced the change, date |
| **External release** (tag/push/Zenodo) | `CHANGELOG.md` release section; `results\MANIFEST.json` release block; `results\SHA256SUMS.txt`; this SOP's gate record | two audit reports, remediation log, maintainer approval id |

Files that must stay consistent across every trigger:

```
RESEARCH_LOG.md          chronological, append-only; one entry per experiment/decision
RESULTS.md               the positive results, by phase, with commands and artifacts
NEGATIVE_RESULTS.md      nulls, regressions, rejected patches, and why
CONTRIBUTIONS.md         claim -> mechanism -> evidence -> artifact, one section per contribution
CHANGELOG.md             dated, human-readable change log; release sections at the end
results/MANIFEST.json    machine-readable index of every published artifact
results/SHA256SUMS.txt   hash of every file in the publication package
REPRODUCE.md             end-to-end, deterministic reproduction
patches/                 accepted and rejected evidence, with hashes and statuses
profiles/                portable launch configurations
scripts/                 verbatim harnesses, with provenance and known defects
```

---

## 4. File contracts

### 4.1 `RESEARCH_LOG.md`
Append-only. Each entry: date, phase, question, hypothesis, command, artifact path, result,
decision, and what it invalidates. Never rewrite an old entry; add a correction entry.

### 4.2 `RESULTS.md`
One section per phase. Every table row must carry `ms/round`, `tpr`, `n`, median **and** worst,
VRAM free, and the artifact path. tok/s never appears without `ms/round`. Every claim links to a
raw artifact.

### 4.3 `NEGATIVE_RESULTS.md`
One section per null/regression/rejection. Must include the reproduction, the measured effect,
the adoption gate that failed, and the artifact. A rejected patch also states whether a defect was
found and fixed before rejection (e.g. the Q4_1 shuffle UB), because "rejected" and "rejected after
a real bug was fixed" are different facts.

### 4.4 `CONTRIBUTIONS.md`
Claim → mechanism → measurement → evidence → artifact. State the delta and its overlap/CI. No
claim without a number and a path.

### 4.5 `CHANGELOG.md`
Reverse-chronological. Entry types: `Added`, `Changed`, `Fixed`, `Rejected`, `Corrected`,
`Released`. Every release section names the two audits and the approval.

### 4.6 `results/MANIFEST.json`
One object per artifact: `path`, `phase`, `kind` (`raw|summary|patch|profile|script`), `sha256`,
`bytes`, `command`, `date`, `engine_build`, `source_commit`, `notes`. The manifest must cover every
file in the package; `SHA256SUMS.txt` is its flat checksum projection.

### 4.7 `results/SHA256SUMS.txt`
`<lowercase sha256>  <relative/path>` per line, sorted by path, LF endings. Regenerated only after
the manifest is final for that snapshot.

---

## 5. Snapshot discipline

1. **Freeze before audit.** Record `source_commit`, build ids, patch hashes, pack totals and the
   manifest hash. Auditors review that exact snapshot.
2. **One change stream.** After the freeze, only remediation edits are allowed; each is recorded
   with a before/after hash in the remediation log.
3. **No silent drift.** If a measurement artifact changes after the freeze, the snapshot is
   invalid and the gate restarts.

---

## 6. Two-stage independent review gate

No external tag, push or Zenodo mint happens until every stage passes.

### Stage 0 — author self-check (doc worker)
- [ ] Every claim has a path and a command.
- [ ] Every table has `ms/round`, `tpr`, `n`, median, worst.
- [ ] No `<USERPROFILE>\...`, token, key, `*.exe`, `*.gguf`, `*.bin` in the package.
- [ ] `MANIFEST.json` parses; `SHA256SUMS.txt` matches the tree.
- [ ] `REPRODUCE.md` commands match the actual build/run scripts.
- [ ] Known defects are disclosed (e.g. `suite_longctx` worst-case label).

### Stage 1 — Flint initial audit
Checks: evidence-to-claim mapping, arithmetic, unit consistency, provenance, redaction,
cross-file consistency, and whether any sentence overstates the data.
Output: numbered findings, each `BLOCKER | MAJOR | MINOR | NOTE`, each with the file/line and the
artifact that settles it. Flint must not edit the package.

### Stage 2 — remediation
The doc worker fixes every `BLOCKER` and `MAJOR`; `MINOR`/`NOTE` are fixed or explicitly deferred
with a reason. The remediation log records finding id, change, new hash. The snapshot is re-frozen.

### Stage 3 — Glyph Cluster independent audit
A fresh-context audit of the remediated snapshot. Glyph Cluster must **not** receive Flint's report
or conclusions. Checks: can a competent outsider reproduce the headline from `REPRODUCE.md` alone;
are the negative results honestly represented; is any claim contradicted by its own artifact; is
the package self-consistent after remediation; are the patch/profile tables complete.
Output: its own numbered findings, same severity scheme.

### Stage 4 — reconciliation
The reconciler reads both reports, verifies each finding against the artifacts, preserves both
originals under `results\reviews\`, and produces a merged disposition. Unresolved disagreements go
to the maintainer as disagreements, not as consensus.

### Stage 5 — maintainer approval
The maintainer (GLM lead) adjudicates. Approval is explicit and recorded with: snapshot id, both
report hashes, remediation log hash, decision. Only then may an external tag/push/Zenodo mint run.

Any `BLOCKER` at any stage returns the package to Stage 2. An audit that finds a new factual error
restarts Stage 3 on the new snapshot.

---

## 7. Ready-to-use prompts

### 7.1 DeepSeek documentation worker

```text
You are the documentation worker for the Qwen4-35B-A3B Ada optimization campaign publication.

HARD RULES
- ZERO GPU. Do not launch any engine, server, benchmark or CUDA workload.
- ZERO build contention. Do not run cmake/ninja/msbuild/nvcc/build_*.bat.
- READ-ONLY on src/, swarm/, control/, models/, packs/, work/, runs/, raw/, logs/, configs/, engine/.
- WRITE ONLY under publication/qwen4-ada-optimization-record/ (docs, patches, profiles, scripts,
  results, REPRODUCE.md, CHANGELOG.md, RESEARCH_LOG.md, RESULTS.md, NEGATIVE_RESULTS.md,
  CONTRIBUTIONS.md).
- Never copy *.exe, *.dll, *.gguf, *.bin, credentials or <USERPROFILE>\... paths.

TASK
Update <FILES> for this trigger: <TRIGGER>.
Evidence to read: <PATHS>.
Produce:
1. The exact edits, with a one-line rationale per section.
2. An evidence map: claim -> primary artifact path -> command that produced it.
3. The manifest entries and the regenerated SHA256SUMS lines for changed files.
4. A list of anything you could NOT verify, stated plainly.
Do not invent numbers, commands, decisions or status. Do not edit outside the publication tree.
Return a concise change summary and the files touched.
```

### 7.2 Flint initial auditor

```text
You are Flint, the first independent auditor of the Qwen4-35B-A3B Ada publication snapshot.
You did not write this package. Audit it adversarially but fairly.

SNAPSHOT: <id>  (source_commit <sha>, manifest <sha>, sha256sums <sha>)
SCOPE: <FILES>

CHECK
1. Claim-to-evidence: every number, verdict and causal statement resolves to a primary artifact.
2. Arithmetic and units: ms/round vs tok/s vs tpr; GiB vs GB; n and worst-case definitions.
3. Provenance: commit hashes, patch hashes, byte sizes, file names, build flags.
4. Redaction: no personal paths, credentials, binaries or model weights.
5. Cross-file consistency: RESULTS.md, NEGATIVE_RESULTS.md, CONTRIBUTIONS.md, CHANGELOG.md,
   REPRODUCE.md, patches/, profiles/, scripts/ must not contradict each other.
6. Overstatement: flag any sentence the data does not support.

RULES
- Read-only. Do not edit the package.
- Do not accept a worker's claim of correctness; verify against the artifact.
- Report each finding as: ID | severity (BLOCKER/MAJOR/MINOR/NOTE) | file:line | finding |
  evidence that settles it | suggested correction.
- End with a verdict: PASS, PASS WITH REMEDIATION, or FAIL.

Return the numbered findings and the verdict only.
```

### 7.3 Glyph Cluster independent auditor

```text
You are Glyph Cluster, the second independent auditor of the Qwen4-35B-A3B Ada publication.
You are auditing a remediated snapshot in a fresh context. You have NOT seen Flint's report and
must not ask for it.

SNAPSHOT: <id>  (source_commit <sha>, manifest <sha>, sha256sums <sha>)
SCOPE: <FILES>, with emphasis on REPRODUCE.md and the negative results.

QUESTIONS
1. Could a competent outsider reproduce the headline result using REPRODUCE.md alone, on the
   stated hardware, without undocumented steps?
2. Do the accepted patch, the pack totals, the build flags and the profile flags agree with the
   primary files?
3. Are the negative results and rejected patches represented honestly, including any defect that
   was fixed before rejection?
4. Is any published claim contradicted by its own raw artifact, or by another file in the package?
5. Are known defects (e.g. suite_longctx worst-case mislabel) disclosed where a reader will see
   them?
6. Is the package internally consistent after remediation (manifest, checksums, tables, prose)?

RULES
- Read-only. Do not edit.
- Do not trust the remediation log; verify the current files.
- Report each finding as: ID | severity (BLOCKER/MAJOR/MINOR/NOTE) | file:line | finding |
  evidence | suggested correction.
- End with a verdict: PASS, PASS WITH REMEDIATION, or FAIL.

Return the numbered findings and the verdict only.
```

### 7.4 Remediation brief (doc worker, after an audit)

```text
Remediate these audit findings against snapshot <id>. For each finding:
- state the correction made, with file and section;
- give the new file sha256;
- if deferred, give the reason and mark it DEFERRED.

Do not change any measurement value. If a finding implies a number is wrong, do not "fix" it:
record the discrepancy, preserve the original artifact, and escalate to the maintainer.

HARD RULES: zero GPU, zero builds, read-only outside the publication tree, no binaries or
personal paths.

FINDINGS
<PASTE FINDINGS>
```

---

## 8. Cadence and handoff

* The doc worker runs continuously beside each phase; it does not wait for the phase to end.
* Every phase closes with: frozen snapshot, manifest, checksums, Stage 0 self-check, and a handoff
  note naming open questions.
* Reviews are scheduled against the frozen snapshot, never against a moving tree.
* The maintainer's approval is the only release switch. No role may push, tag or mint on its own.
* This SOP itself is versioned in `CHANGELOG.md`; changes to the gate require maintainer approval.

# Release Checklist — v1.0.0

**Repository:** `SaltShakerer/strata-ada-opt-qwen4` (companion to `SaltShakerer/strata-ada-opt`)
**Target version:** `1.0.0`
**Release date:** 2026-12-05
**Status:** `GITHUB v1.0.0 PUBLICATION APPROVED — ZENODO DOI DEFERRED`
**Revision (2026-12-05):** Flint 40B Stage 1 adversarial review recorded as complete (findings
remediated); **Glyph Cluster Stage 2C independent verification COMPLETE** (all three reports
`PASS WITH FIXES REQUIRED`, 0 blocking content/PII/hash defects, all actionable fixes applied in
final remediation); P-02 leaks marked remediated against the S-2 PASS scan; maintainer authorized
GitHub publication as standalone companion repo `SaltShakerer/strata-ada-opt-qwen4` (aligned with
`SaltShakerer/strata-ada-opt`, author `Lorenzo Inocencio` / `SaltShakerer`) via private push →
R-4 S-1 verification on pushed clone → public flip → GitHub `v1.0.0` release. **Zenodo archival
and DOI registration (R-3) are intentionally deferred per maintainer instruction.**

This checklist is the gate between the local staging directory and a public GitHub release plus a
Zenodo DOI. Every box must be ticked by the named owner. Items **R-1** through **R-5** block an
external push; **R-6** is the sign-off gate; **R-7** is the (human-executed) publication step.

The **R-7 publication commands have not been run and must not be**. Three gates are already advanced:
the read-only `audit_release.py` gate passes (S-2), the Flint 40B Stage 1 adversarial review is
complete with its findings remediated, and the **Glyph Cluster Stage 2C verification is complete**
(all three reports `PASS WITH FIXES REQUIRED`, all fixes applied). The push commands in R-7 are
recorded so that the maintainer can execute them deliberately, once — not so that a worker can run
them.

---

## R-0. Preconditions

- [ ] Working tree contains no file outside the published scope (no `raw/`, `work/`, `runs/`); **no raw logs outside curated `results/`** (curated, sanitized evidence logs under `results/` are explicitly un-ignored in `.gitignore` and are expected).
- [ ] `python C:\Strata-Qwen4-Bench\publication\audit_release.py` returns `"status": "PASS"`.
- [ ] `results/SHA256SUMS.txt` verifies every file under `results/`, with no unlisted stragglers.
- [ ] `patches/0001-eta-mtp-drop-trunk-copies.patch` applies cleanly to base `119f81f`
      (`git apply --check`, already asserted by the audit script).
- [ ] `engine/strata.exe` SHA-256 still equals `87f86389063049b389366ec0d80b038e5c95ce36265fac364828d2cde94eefe7`.

---

## R-1. Author metadata confirmation — **BLOCKS PUSH**

Owner: **maintainer**. Everything below is currently a placeholder and must be confirmed or
deliberately accepted as-is.

### R-1.1 `CITATION.cff`

- [x] `authors[0]` confirmed as `Lorenzo Inocencio` (`alias: SaltShakerer`) matching companion repo
      `SaltShakerer/strata-ada-opt`.
- [x] `repository-code` and `url` updated to `https://github.com/SaltShakerer/strata-ada-opt-qwen4`,
      with companion reference to `https://github.com/SaltShakerer/strata-ada-opt`.
- [x] `date-released: "2026-12-05"` and `version: 1.0.0` confirmed.
- [ ] Validate after editing:
      ```powershell
      python -c "import yaml,sys; d=yaml.safe_load(open(r'<REPO>\CITATION.cff',encoding='utf-8')); print(d['cff-version'], d['version'], [a.get('alias') for a in d['authors']])"
      ```
      Expect `1.2.0 1.0.0 ['SaltShakerer']`.
- [ ] Optional stricter validation with the official checker:
      ```powershell
      pip install cffconvert
      cffconvert --validate -i CITATION.cff
      ```

### R-1.2 `.zenodo.json`

- [ ] `creators[0].name` — replace with the confirmed creator string (legal name, or the handle if
      the maintainer prefers pseudonymous authorship).
- [ ] **Optional:** replace the string creator with an ORCID form:
      ```json
      {"name": "Family, Given", "orcid": "0000-0000-0000-0000"}
      ```
- [ ] `related_identifiers` → the `isSupplementTo` entry points at the GitHub repo. Update if the
      slug changes.
- [ ] `contributors` entry credits upstream Strata (`Niko1221 and the Strata contributors`). Confirm
      this stays — it is an attribution, not an authorship claim.
- [ ] Validate JSON:
      ```powershell
      python -c "import json; d=json.load(open(r'<REPO>\.zenodo.json',encoding='utf-8')); print(sorted(d)); print(d['version'], d['upload_type'], d['license'])"
      ```
- [ ] Confirm `upload_type` is `"software"`. Justification: the deposit's reusable content is the
      patch, profiles and harnesses; the documentation and `results/` artifacts are the evidence
      *for* that software. `"dataset"` would misrepresent a code-bearing deposit; `"other"` gives up
      Zenodo's software-specific citation handling. If the maintainer decides the measurements are
      the primary artifact, switching to `"dataset"` is legitimate — record the decision here.

### R-1.3 `LICENSE`

- [x] `Copyright (c) 2026 Niko1221 and the Strata contributors` and `Copyright (c) 2026 Lorenzo Inocencio`
      confirmed (matching `SaltShakerer/strata-ada-opt` SPDX/GitHub MIT detection format).
- [x] Dual-licence split confirmed: MIT for code/patch/profiles/scripts, CC BY 4.0 for `*.md` + `results/`.
- [x] Upstream Strata notice retained wherever the patch is described.

### R-1.4 `THIRD_PARTY_NOTICES.md`

- [ ] Re-read §3.1 and confirm the GGUF table matches
      (`general.license = apache-2.0`, `general.quantized_by = Unsloth`).
- [ ] Confirm §5.2/§5.3 still say **"licence not stated on this machine"** for Inkling-2-Mini and
      Bonsai 2.5. Do **not** substitute a guessed licence.
- [ ] Confirm §7 ("What is NOT redistributed") is still accurate for the final tree.

---

## R-2. Repository identity and hosting — **BLOCKS PUSH**

Owner: **maintainer**.

- [x] Repository **name** and **owner** confirmed: `SaltShakerer/strata-ada-opt-qwen4` (standalone
      companion to `SaltShakerer/strata-ada-opt`; independent Git history, no fabricated fork).
- [x] **Visibility plan:** create **private**, push `main` + `v1.0.0`, run R-4 S-1 against fresh
      clone of the pushed tree, then flip to **public** and publish GitHub Release `v1.0.0`.
- [x] **Branch:** `main`.
- [x] Fresh standalone Git history (no working-tree history from `C:\Strata-Qwen4-Bench`).

---

## R-3. Zenodo–GitHub integration — **BLOCKS DOI**

Owner: **maintainer** (requires Zenodo account access).

- [ ] Log in to Zenodo with GitHub, go to **Settings → GitHub**, and enable the toggle for the new
      repository. (Zenodo only archives repos enabled *before* the release is created.)
- [ ] Confirm `.zenodo.json` is present **on the default branch** at release time — Zenodo reads it
      from the release's archived tree.
- [ ] Confirm `version` in `.zenodo.json` matches the tag (`1.0.0`) and that `publication_date`
      is set to the intended release date.
- [ ] Decide DOI strategy: let Zenodo mint automatically on release (simplest), or reserve a DOI
      first and **add it back** to `CITATION.cff` (`doi:` field) and `.zenodo.json`
      (`related_identifiers` → `isIdenticalTo`) in a follow-up commit.
- [ ] After the DOI exists, record it in: `CITATION.cff` (`doi:`), `.zenodo.json`, and the GitHub
      release body.

---

## R-4. Final privacy / PII / secret scan — **BLOCKS PUSH**

Owner: **release engineer**. Run against the **complete** tree, post-Wave-1, not just `docs/`.
This is open item **P-01** in `docs/LICENSING_AND_REDISTRIBUTION_AUDIT.md`; log the result in that
file's §7.4 table as row `S-1`.

> **Status note (S-2):** a full-tree `audit_release.py` run already returns `"status": "PASS"`
> (223 files; 0 local-user-path hits, 0 secrets, 0 `.pyc`, 0 broken links). The checks below are the
> re-run the release engineer performs against the **pushed clone** under R-4; the known local leaks
> (P-02) are remediated.

- [ ] Local user path scan — must return nothing:
      ```powershell
      Get-ChildItem -Recurse -File -Path <REPO> |
        Where-Object { $_.Extension -notin '.gguf','.bin','.exe' } |
        Select-String -Pattern 'C:\\+Users\\+[A-Za-z0-9._-]+' -List
      ```
- [ ] Personal identity / email scan:
      ```powershell
      Get-ChildItem -Recurse -File -Path <REPO> |
        Select-String -Pattern '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' -List
      ```
- [ ] Credential pattern scan (token shapes, key blocks, bearer strings):
      ```powershell
      Get-ChildItem -Recurse -File -Path <REPO> |
        Select-String -Pattern 'AKIA[0-9A-Z]{16}','gh[pousr]_[A-Za-z0-9]{20,}','hf_[A-Za-z0-9]{30,}','sk-[A-Za-z0-9]{20,}','-----BEGIN .*PRIVATE KEY-----','Bearer\s+\S{20,}' -List
      ```
- [ ] Session / agent-path scan — `.t3`, `conversation-spill`, relay endpoints:
      ```powershell
      Get-ChildItem -Recurse -File -Path <REPO> | Select-String -Pattern '\.t3\\+','conversation-spill','haven\\+research' -List
      ```
      Any hit in an evidence link must be templated to `<USER_HOME>` before publication.
- [ ] Machine-identity scan: hostname, drive serials, machine GUID, MAC-shaped strings.
- [ ] **Keep** the upstream attributions: `Niko1221` and `The ggml authors` and `Unsloth` are
      required notices, not leaks. Do not strip them.
- [ ] Confirm no `*.gguf`, `*.exe`, `*.dll`, `*.bin`, `*.safetensors` anywhere:
      ```powershell
      Get-ChildItem -Recurse -File -Path <REPO> -Include *.gguf,*.exe,*.dll,*.bin,*.safetensors,*.ninfer,*.strata |
        Select-Object FullName
      ```
      Expect no output.
- [ ] Append the run to `docs/LICENSING_AND_REDISTRIBUTION_AUDIT.md` §7.4 as `S-1`.

**Known leaks found earlier (P-02) — REMEDIATED, verified by S-2:**

- [x] `scripts/core.py:64` — now `Path(os.environ.get("STRATA_INKLING_ROOT", str(Path.home() / "Documents" / "Strata")))`.
- [x] `scripts/tasks_intelligence.py:39` — now `Path(os.environ.get("STRATA_VS_DIR", str(Path.home() / "Documents" / "Codex" / "tools" / "VS2022")))`.
- [x] `scripts/README.md:59` and `profiles/README.md:23` — examples are now path-neutral.
- [x] `scripts/__pycache__/*.pyc` — the 10 bytecode-cache files Flint flagged were removed.
- [x] Re-ran `python C:\Strata-Qwen4-Bench\publication\audit_release.py` → `"status": "PASS"` (223 files; no `Sensitive/PII matches`, no forbidden binaries).

---

## R-5. Content integrity spot-check — **BLOCKS PUSH**

Owner: **release engineer**.

- [ ] Every headline number in `RELEASE_NOTES_v1.0.0.md` traces to a file under `results/`.
- [ ] `patches/0001-eta-mtp-drop-trunk-copies.patch` diffstat is `+25` lines, one file
      (`engine/src/core/mtp.cpp`), and the commit subject matches `aed0711`.
- [ ] Negative results are present and not softened — the record's value depends on them.
- [ ] No claim in the notes exceeds its evidence status (`VALIDATED` vs `VALIDATED WITH CAVEATS`).
- [ ] Relative Markdown links resolve (the audit script fails the run on broken ones).
- [ ] Render check: open the README and `RELEASE_NOTES_v1.0.0.md` in a Markdown previewer and confirm
      tables and code fences render.

---

## R-6. Independent review sign-off — **BLOCKS PUSH**

Two independent adversarial reviews, run in parallel on the same frozen tree. Neither reviewer sees
the other's conclusions before submitting.

- [ ] Freeze the tree: record `git rev-parse HEAD` of the staging repo in this file.
      Frozen SHA: `________________________`
- [x] **Flint 40B** — Stage 1 initial adversarial review, complete. Run on `opencode/flint-40b-free`
      as 3 parallel axes (cross-document consistency, factual accuracy, licensing audit). All findings
      were harvested and remediated (the `r-008` stub claim, the interactive `10,240/10,240` vs
      `9,731/10,240` residency error, README number precision, and P-02 `.pyc`/path cleanup).
      Transparency: `CommandCodeGOAT/recursive/flint-v1.0:free` returned **403 retired**;
      `opencode/flint-40b-free` completed the deep audits before hitting its free quota, and every
      finding it produced was captured before quota exhaustion.
      Verdict: **PASS WITH ITEMS** (items remediated) — Date `2026-12-05`
- [x] **Glyph Cluster** — Stage 2C independent adversarial verification of the remediated tree,
      parallelised by audit axis. **Complete:** all three Stage 2C reports
      (`glyph-r1-claims-evidence.md`, `glyph-r2-chronology-repro.md`,
      `glyph-r3-licensing-privacy-release.md`) returned **PASS WITH FIXES REQUIRED**, with
      **0 blocking content, PII, or hash defects**; every actionable code/doc/metadata fix was applied
      in final remediation (see below).
      Verdict: `PASS WITH FIXES REQUIRED (fixes applied)` — Date `2026-12-05`
- [x] **Stage 2C remediations applied (final remediation pass):** rep-count convention stated
      explicitly (Phase 2A all-reps vs Phase 3 `--warmup 1`); intelligence paired statistics
      recomputed from raw rows (`n=48`: `A=8, B=3, both pass=27, both fail=10`, `p=0.2266`, plus three
      per-task pairings); `suite_interactive` / `suite_longctx` worst-case mislabels documented;
      `k4_ch` per-prompt acceptance and `mtp_vs_base`/`q6` HTTP-parity caveats clarified; `r-008`
      line count restated as 20-line (19 newlines, 3,789-byte); `.t3` notes path templated to
      `<CAMPAIGN_NOTES_ROOT>`; `CITATION.cff` licence expressed as a CFF 1.2.0 multi-licence list
      (MIT + CC-BY-4.0) with `.zenodo.json` single-licence schema constraint documented; curated
      `results/**/*.log`/`*.out` un-ignored. All YAML/JSON validated.
- [ ] Reconcile disagreements; if corrections are made, the tree is no longer frozen — re-freeze and
      re-review the delta.
- [ ] **Maintainer explicit external-publish approval** (separate from the review sign-offs — the
      maintainer must affirmatively authorize the public push and Zenodo deposit):
      Name `__________________` Signature `______________` Date `__________`

**Stage 2C is closed. The remaining open gates are maintainer-and-release-engineering only:**
**R-1** (author identity / ORCID / repo URL confirmation), **R-4 S-1** (full scan of the pushed
clone), and **R-7** (explicit maintainer approval before any external GitHub push or Zenodo DOI mint).
No blocking content, PII, or hash defects remain from Stage 2C.

**Do not tag, push, or enable Zenodo until the maintainer's explicit external-publish approval is
present and R-4 S-1 has been run against the pushed clone.**

---

## R-7. Publication commands — execute only after R-1…R-6 are complete

> **These commands are recorded for the maintainer. They were NOT run by this workstream, and must
> not be run automatically.** Everything so far is local.

### R-7.1 Initialise the staging repo (local)

```powershell
cd C:\Strata-Qwen4-Bench\publication\qwen4-ada-optimization-record
git init -b main
git add .
git status --short          # inspect: no weights, no binaries, no logs
git -c user.name="<name>" -c user.email="<email>" commit -m "v1.0.0: Qwen4-35B-A3B Ada optimization record"
```

### R-7.2 Create the remote **private**, push, verify, then flip

```powershell
# requires GitHub CLI or GitHub API authenticated as the maintainer
gh repo create SaltShakerer/strata-ada-opt-qwen4 --private --source=. --remote=origin --push
```

Then re-run the R-4 scan against the pushed tree
(`gh repo clone ... <verify-dir>` and scan the clone) before making it public:

```powershell
gh repo edit SaltShakerer/strata-ada-opt-qwen4 --visibility public --accept-visibility-change-consequences
```

### R-7.3 Tag and create the release (triggers Zenodo if enabled in R-3)

```powershell
git tag -a v1.0.0 -m "Qwen4-35B-A3B Ada optimization record v1.0.0"
git push origin v1.0.0

gh release create v1.0.0 --title "v1.0.0 — Qwen4-35B-A3B Ada Optimization Record" --notes-file RELEASE_NOTES_v1.0.0.md
```

### R-7.4 Post-release verification

```powershell
# confirm Zenodo archived the release and minted a DOI
# then: add the DOI to CITATION.cff and .zenodo.json in a follow-up commit
gh release view v1.0.0
```

- [ ] GitHub release renders correctly and lists the right artifacts.
- [ ] Zenodo record exists, `upload_type` is `software`, licence reads `MIT`, license field renders.
- [ ] DOI resolves and matches the value now recorded in `CITATION.cff`.

### R-7.5 Rollback

If a leak is discovered **after** publication:

1. Do **not** rewrite public history to hide it; that is unreliable and destroys auditability.
2. Delete or edit the affected release asset and the source file, and record the correction in the
   release notes.
3. Rotate the exposed credential **first** if a secret leaked — before anything else.
4. If weights or binaries were published by mistake, delete the release asset and note it; the
   upstream publishers remain the canonical source.

---

## Sign-off summary

| Gate | Owner | Status |
|---|---|---|
| R-0 Preconditions | release engineer | ☐ |
| R-1 Author metadata | maintainer | ☐ |
| R-2 Repo identity/hosting | maintainer | ☐ |
| R-3 Zenodo integration | maintainer | ☐ |
| R-4 PII/secret scan (S-1) | release engineer | ☐ — local tree PASS (S-2); pushed-tree re-scan outstanding |
| R-5 Content integrity | release engineer | ☐ |
| R-6 Flint 40B (Stage 1) | Flint 40B | ☑ Complete — PASS WITH ITEMS, all remediated |
| R-6 Glyph Cluster (Stage 2C) | Glyph Cluster | ☑ Complete — PASS WITH FIXES REQUIRED, all applied (0 blocking content/PII/hash defects) |
| R-6 Maintainer external-publish approval | maintainer | ☐ — **explicit approval required; do not push without it** |
| R-7 Publication (human-executed) | maintainer | ☐ |

**Current state: Stage 2C Glyph Cluster verification is closed. Remaining gates are maintainer/release-engineering only: R-1 (author identity/ORCID/repo URL), R-2, R-4 (pushed-tree re-scan, S-1), and the explicit maintainer external-publish approval (R-7). No external action has been taken.**

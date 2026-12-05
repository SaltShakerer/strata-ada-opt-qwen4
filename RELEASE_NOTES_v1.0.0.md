# v1.0.0 — Qwen4-35B-A3B Ada (`sm_89`) Optimization Record (`strata-ada-opt-qwen4`)

**Release date:** 2026-12-05
**Author:** Lorenzo Inocencio (`SaltShakerer`)
**Companion repository:** [`SaltShakerer/strata-ada-opt`](https://github.com/SaltShakerer/strata-ada-opt) (Inkling-2-Mini `sm_89` Looped-MoE optimization campaign; same broader Strata Ada optimization research program, independent Git history)
**Upstream engine:** Strata `v0.2.26` (base `119f81f`, engine `0.1.74`)
**Accepted patch:** [`aed0711`](patches/0001-eta-mtp-drop-trunk-copies.patch) — *drop unused `token_embd`/`output` copies from the MTP drafter blob*
**Hardware:** NVIDIA GeForce RTX 4090 **Laptop** GPU — 16 GiB, `sm_89`, 76 SMs, 460 GB/s measured sequential read (576 GB/s theoretical); i9-13950HX; 31.65 GiB RAM; Windows 11 WDDM

This is an archived research and engineering record, not an actively supported consumer software release. It documents what changed, what it measured, and — with equal weight — what did not work. **No model weights and no engine binaries are redistributed.** Zenodo archival and DOI registration are intentionally deferred at `v1.0.0`. See `THIRD_PARTY_NOTICES.md`.

---

## Highlights

- **One-line engine patch, large residency win.** The MTP drafter sidecar carried two tensor copies
  the runtime never reads. Dropping them cuts drafter load from **1,933 MiB to 902 MiB** — **1,031 MiB
  freed** — and, at matched cache, buys **+966 expert slots (7,897 → 8,863)**. Parity is exact:
  token-identical **3/3** at both `cache=auto` and `cache=7000`, acceptance **0.8163** in both arms,
  `ms/round` **11.50 → 11.48**.
- **Full residency becomes achievable, and MTP stops looking like a loss.** With the patched drafter
  plus a quality-neutral Hybrid expert pack (9.016 GiB), all **10,240/10,240 experts stay in VRAM**
  with >1,047 MiB headroom, and 5/5 arms are 3/3 bit-identical under `--deterministic`.
- **Decode that holds up at context.** 213.7 tok/s interactive, 214.3 tok/s at 122.7K, 5/5 needle
  retrieval — at 4.6 ms/round, a number the prompt cannot inflate.
- **A perplexity gate that actually decides something.** On a 46,620-token corpus with zero duplicate
  paragraphs and zero duplicated 13-token windows, a full `UD-IQ1_M` swap is **+4.00% PPL,
  z = +6.118** — while the Hybrid pack is statistically indistinguishable from IQ2_S.
- **The negatives are load-bearing.** Two earlier campaign conclusions were overturned by the
  campaign's own evidence, and the catalogue of rejected experiments is published in full.

---

## Verified headline benchmarks

All decode figures are `n=3` clean repetitions (rep 0 discarded as cold-cache warmup), paired with
`ms/round`. `ms/round` is what the engine controls; `tokens/round` is what the prompt controls — a
tok/s number that moves without `ms/round` moving is labelled a speculation result, never a speedup.

### Interactive and long context (Hybrid pack + patched MTP, `--vram-reserve-mib 768`)

| Profile | Workload | ms/round median (worst) | Decode tok/s | Acceptance | Experts resident | VRAM free |
|---|---|---|---|---|---|---|
| `interactive` | 6-turn, 3.2K→8.1K conversation | **4.679** (4.856) | **213.7** (205.9) | 0.927 | 9,731/10,240 (95.0%) | 1,757 MiB |
| `longctx128k` | 122,748 occupied tokens, 5/5 needles | **4.667** (4.795) | **214.3** (208.5) | 1.000 | 8,755 | 1,733 MiB |
| `longctx64k` | 65,298 occupied tokens, 5/5 needles | **4.647** (4.871) | **215.2** (205.3) | 0.958 | 8,755 | 1,733 MiB |

### Workload separation (patched MTP, `n=3`, non-overlapping ranges)

| Workload | Before | After | Decode tok/s | Acceptance | Δ |
|---|---|---|---|---|---|
| Prose | 5.710 ms/tok | **4.640 ms/tok** | 216.1 | 0.943 | −18.7% |
| Agentic | 5.755 | **4.662** | 215.1 | 0.971 | −19.0% |
| Code | 5.676 | **3.829** | **261.0** | 1.000 | **−32.5%** |

The code row is the ceiling case: acceptance 1.000 and 3.46 tokens per round.

### Fleet and wide windows

| Configuration | Aggregate tok/s | Decode-only tok/s | Note |
|---|---|---|---|
| 4 slots @ 4K | 284.9 | 337.5 | 2,261 MiB free |
| 8 slots @ 4K | 312.8 | 379.4 | 1,215 MiB free |
| 12 slots @ 4K | 187.1 | **447.5** | 12/12 admitted; 36.60 ms/batch |
| 16-row window, 8/12/16 slots @ 4K | — | **334.0 / 362.8 / 361.0** | +8.1% from 8→16; **16 slots @16K regress to 264.6** |

### Quality gates

| Gate | Result |
|---|---|
| **PPL, IQ2_S vs full IQ1_M** (46,620-token zero-duplicate corpus, 32,768 scored tokens, paired per chunk) | IQ2_S **10.7061** vs IQ1_M **11.1342** → **+0.039208 nats = +4.00% PPL**, se 0.006408, **z = +6.118** (decisive) |
| Hybrid vs IQ2_S task accuracy | Inseparable, **p = 1.0000** — the pack is quality-neutral, not quality-free |
| INT8 KV vs fp16 | 8/8 vs 8/8 tasks; divergence begins after the answer completes (mean LCP 14.25, median 9.5) |
| llama.cpp differential anchor | PPL **4.4491 ± 0.342** on a fixed 10.5 KB prose corpus |
| Intelligence, identically graded | IQ2_S 12/16 · Inkling 11/16 · Hybrid 10/16 |
| Long context | Flat 4K→64K at 5/5 needles |

---

## Accepted patch

**`aed0711` — `engine/src/core/mtp.cpp`, +25 lines, one file.**

The MTP drafter's `dense.bin` sidecar held full copies of `token_embd.weight` and `output.weight`
(540,344,320 B each, 1,030.6 MiB combined) that the load path never reads: embeddings come from the
main weight table via `native_embed()`, and the draft head rows come from the main native head. The
patch marks those tensors dropped, resizes the blob to the last kept tensor (`dense_limit`), and the
reclaim follows from the blob size.

It is published as [`patches/0001-eta-mtp-drop-trunk-copies.patch`](patches/0001-eta-mtp-drop-trunk-copies.patch)
and applies cleanly to upstream `119f81f`. It is MIT, matching Strata's MIT licence. **No other
engine patch was adopted.**

---

## Key negative results

The full catalogue is in [`NEGATIVE_RESULTS.md`](NEGATIVE_RESULTS.md). The entries below changed the
record rather than merely being discarded:

- **N-01 — "MTP loses by ~2×" was an eviction artifact, not an MTP verdict.** The stock 1,933 MiB
  drafter displaced ~1,800 experts into the CPU pool, so the measured penalty was the pool, not the
  speculative window. A second confound: the Phase 1 command appended `--spec` twice and the parser
  takes the last one, so the "spec1/2/3" arms were not distinct width arms at all. Both corrected;
  the harness now builds exactly one `--spec` and asserts `spec_count == 1`.
- **`STRATA_QFUSE=1` is neutral on Ada.** The q4_opt extras are pushed only in the `sm_86` branch of
  `nv_defaults.cpp`; `sm_89` returns first. Five arms × 2 reps: 118.2 → 118.8 aggregated. The fork's
  +9.5% was an RTX 3090 (sm_86) result and does not transfer.
- **4-bit expert re-encoding (`STRATA_EXPERT_NIBBLE`) is falsified by arithmetic.**
  Codes+scales+deltas = 1,130,496 B/expert vs a 1,073,152 B IQ2_S blob — **1.47× larger** (4.31 vs
  2.56 bits/weight). It would fit 7,246 experts instead of 10,240. It is a GP100 *latency* trick that
  costs this card capacity.
- **Aggressive full residency at 8 slots was unstable.** 100% residency left 0 MiB free and arms
  collapsed to 22–48 tok/s through WDDM system-memory fallback. Residency must be bought with
  headroom, which is why the sweep converged on `--vram-reserve-mib 768`.
- **More residency is not automatically better for prefill.** `fullcache` (10,240 slots) was *slower*
  than base (9,090) at 8K prefill — **2,517 vs 3,175 tok/s** — because with more headroom the prompt
  path borrows 1,591 slots and skips the CPU share the base config uses to good effect.
- **Cross-request prefix sharing was never missing.** It is already present upstream: `cache_n` =
  979–1,295 tokens/request by default. Explicit pinning across 8 agents × 5 turns changed nothing.
- **16-row windows pay at 4K only.** 8→16 slots gains +8.1% at 4K and *regresses* at 16K (264.6 tok/s),
  because twelve lanes' prefills no longer fit.
- **The Ada patch set from the preceding campaign did not transfer.** Those patches are 100%
  `engine/src/inkling2/**`; Qwen4 builds a different engine (`strata-q4-lite`, `qwen4exp` geometry).
  Their headline technique, shared-prefix KV reuse, was already present here.

---

## Reference points from external baselines

Measured through the same harness, on the same transcripts, for calibration only — these systems are
not redistributed:

| System | Result |
|---|---|
| Hybrid without MTP | 5.205 ms/round / 192.1 tok/s |
| Stock IQ2_S | 6.377 ms/round / 156.8 tok/s |
| Inkling-2-Mini SQ-10 | 16.516 ms/round / 60.5 tok/s, **0% prompt-cache reuse** (warm TTFT 2,549 ms exceeded cold 1,236 ms — it re-prefills the entire transcript each turn) |
| Ternary Bonsai 2.5 27B | **0/3** — crashed in the 3-way suite |
| INT8-KV no-MTP control at 128K | 7.394 ms/round / 135.3 tok/s → the drafter buys **−36.9%** even though residency drops 9,887 → 8,755 |

---

## Archival bundle contents

The GitHub `v1.0.0` release carries the complete audited repository tree (Zenodo archival and DOI registration are deferred):

| Path | Contents |
|---|---|
| `README.md` | Scope, headline results, repository map |
| `CONTRIBUTIONS.md` | Numbered contributions `C-01`… with per-item provenance matrices |
| `NEGATIVE_RESULTS.md` | Every falsified, rejected and corrected hypothesis |
| `RESULTS.md`, `METHODOLOGY.md`, `REPRODUCE.md`, `RESEARCH_LOG.md`, `CHANGELOG.md` | Full measurement record and reproduction procedure |
| `patches/0001-eta-mtp-drop-trunk-copies.patch` | The single accepted patch |
| `patches/rejected/` | Clearly quarantined, non-adopted patches |
| `profiles/` | `interactive`, `longctx128k`, `fleet12` launch profiles and configs |
| `scripts/` | Evaluation harnesses |
| `results/` | Curated machine-readable artifacts, with `MANIFEST.json`, `INDEX.md`, `SHA256SUMS.txt` |
| `LICENSE`, `THIRD_PARTY_NOTICES.md`, `CITATION.cff`, `.zenodo.json` | Licensing and citation metadata |
| `docs/LICENSING_AND_REDISTRIBUTION_AUDIT.md`, `docs/RELEASE_CHECKLIST.md` | Compliance audit and release gate |

**Not in the bundle, deliberately:** model weights (`*.gguf`, `*.ninfer`, `*.strata`), engine and
tool binaries (`*.exe`, `*.dll`), installers and release feeds, the assembled PPL corpora (they
compile third-party text), the derived Hybrid expert pack, the upstream source trees, and raw lab
state (`raw/`, `work/`, `runs/`, logs).

---

## Checksums

Every file under `results/` is listed with its SHA-256 in
[`results/SHA256SUMS.txt`](results/SHA256SUMS.txt), and the gate script
(`publication/audit_release.py`) verifies each entry against the file on disk. Verify a download with:

```powershell
Get-FileHash -Algorithm SHA256 <file>
```

The upstream artifacts this record *describes* are not republished here; their reference checksums
remain those published by the Strata release (`SHA256SUMS.txt` upstream), and the audit recorded in
`results/phase3/integrity-audit.json` confirms the reference binary used was byte-identical to its
release archive member
(`87f86389063049b389366ec0d80b038e5c95ce36265fac364828d2cde94eefe7`).

---

## Upgrading and rolling back

This release ships **one** patch. Both directions are small.

**To adopt:**

```powershell
git -C <strata-src> checkout 119f81f          # v0.2.26
git -C <strata-src> apply <repo>/patches/0001-eta-mtp-drop-trunk-copies.patch
# rebuild the q4 engine (see REPRODUCE.md), then launch with profiles/interactive
```

Nothing else is required to get the residency win: the patch plus stock `UD-IQ2_S` already recovers
the slot loss. The Hybrid pack is a separate, optional quality-neutral configuration and is **not**
distributed here — construct it per `REPRODUCE.md` or stay on stock `UD-IQ2_S`.

**To roll back:**

```powershell
git -C <strata-src> apply -R <repo>/patches/0001-eta-mtp-drop-trunk-copies.patch
```

or simply rebuild from `119f81f`. Behaviour returns to upstream exactly — no config migration, no
state to clean, no schema change. The only cost of rolling back is the ~1,031 MiB of resident memory
and the ~966 expert slots, which reappear as evictions.

**If you use the Hybrid pack:** reverting the patch while keeping the pack negates most of the gain,
because the unpatched drafter's 1,933 MiB is what pushes experts out of VRAM. Revert both together.

---

## Known limitations

- **Single machine, single GPU.** Every number is from one RTX 4090 Laptop. The `sm_89`-specific
  findings (notably the neutral `STRATA_QFUSE`) do not transfer to `sm_86` or other architectures.
- **`n=3` headline bar.** Some fleet and wide-window cells carry `n=2` warm repetitions from one
  review pass; those are labelled as such in `RESULTS.md` and should not be treated as equal in
  strength to the `n=3` tables.
- **Hybrid quality evidence is task accuracy, not logit parity.** No llama.cpp GGUF exists for the
  Hybrid pack, so the `z = +6.118` PPL result applies to stock IQ2_S vs IQ1_M, and Hybrid is
  separated from IQ2_S by the McNemar task-accuracy gate (`p = 1.0000`) instead.
- **The "56% of peak" bandwidth figure is a weight-traffic model**, not total memory traffic;
  KV/state/scratch are omitted.
- **Residency at 128K is 8,755/10,240 = 85.5%**, not full residency. Stated plainly in the results.
- **One review artifact is missing, and one was static-only.** `r-010` never landed, so the Q6 patch
  was self-audited by its author under an explicit independence caveat. `r-008` did land in full as a
  **3,789-byte, 19-line** Glyph Cluster read-only static audit (`results/reviews/r-008-hc-q4-review.md`):
  it verified the Q4_1 layout/indexing and flagged a loader error-path cleanup defect, but because it
  was static it missed the divergent warp-shuffle UB that empirical `--deterministic` parity and
  `delta/quality.py` caught at runtime. (Earlier notes mis-described `r-008` as a 44-byte stub; that
  was stale. The `r-011-phase3` review request exists in `swarm/reviews/queue/` at 10,202 B and its
  verdict was returned inline, so it is cited as a queue artifact, not an archived `done/` review.)

---

## Licensing

Code, patches, profiles and scripts: **MIT**. Documentation and `results/` artifacts:
**CC BY 4.0**. Upstream components remain under their own terms — Strata MIT, evaluated Qwen4 GGUFs
Apache-2.0 (declared in GGUF metadata), llama.cpp MIT, NInfer Apache-2.0; Inkling-2-Mini and Bonsai
2.5 state no licence on the measurement machine and are therefore treated as fully reserved and are
not redistributed. Full detail: `THIRD_PARTY_NOTICES.md` and
`docs/LICENSING_AND_REDISTRIBUTION_AUDIT.md`.

## Citation

See [`CITATION.cff`](CITATION.cff). If you use the patch, please cite the record and attribute
upstream Strata (`Niko1221 and the Strata contributors`, MIT).

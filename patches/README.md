# Patches — accepted change and rejected/exploratory evidence

Repository: `C:\Strata-Qwen4-Bench\src\strata` (branch `q4-ada-opt`).
Base tag: **`v0.2.26` = `119f81f2eff98c9a4516fe563c90cb51ff9fd9f3`**.
Campaign head: **`aed0711040fa733e717924708eb4f42d97329f9a` = `v0.2.26-1-gaed0711`**.

## ACCEPTED

| file | base → head | status | SHA-256 |
|---|---|---|---|
| `0001-eta-mtp-drop-trunk-copies.patch` | `119f81f` → `aed0711` | **ACCEPTED** | `bd9ee84957eae7ea2e03117af899f501b9f244b267f0b52f487ea726fd00ec34` |

Generated directly from `git -C src\strata diff 119f81f..aed0711`. One file, 25 inserted lines,
no deletions:

```text
 engine/src/core/mtp.cpp | 25 +++++++++++++++++++++++++
 1 file changed, 25 insertions(+)
```

What it does: `MtpDrafter::load` no longer copies the sidecar's `token_embd.weight` and
`output.weight` into the CUDA dense blob. The runtime never reads them (the embedding comes from
the main weight table / `native_embed()`, the draft head rows from the main native head), and they
are ~1 GiB of a ~1.1 GiB blob. The kept tensors' offsets are unchanged because the dropped tensors
lie above them, so the blob is truncated at the last kept end. Measured effect: **−1,031 MiB VRAM**
in the drafter. This is the source change behind the Phase 2B/3 MTP breakthrough (100 % expert
residency while the drafter is loaded).

### Apply and verify

```bat
cd C:\Strata-Qwen4-Bench\src\strata
git checkout 119f81f
git apply --check -p1 <path-to-strata-ada-opt-qwen4>\patches\0001-eta-mtp-drop-trunk-copies.patch
git apply        -p1 <path-to-strata-ada-opt-qwen4>\patches\0001-eta-mtp-drop-trunk-copies.patch
```

Verified here, without mutating the source tree:

* `git apply --check -p1` against a scratch extraction of `119f81f:engine/src/core/mtp.cpp`
  → **rc 0**.
* `git apply --check --reverse -p1` against the `aed0711` worktree → **rc 0** (the patch is
  exactly the committed delta, nothing more).

## Path prefixes (important)

`src\strata` is the git repository, so engine paths are `engine/...`, not `src/strata/engine/...`.

| patch family | apply from | `-p` |
|---|---|---|
| `0001-*`, `sm89-*`, `iq2-*`, `ple-*`, `verify-*` | `src\strata` | `-p1` |
| `cicb-engine.patch` | `src\strata` | **`-p3`** (its header carries `a/src/strata/engine/...`) |
| `cicb-server.patch` | `C:\Strata-Qwen4-Bench` | `-p1` (targets `control/serve/server.py`, outside the repo) |

## Rejected and exploratory patches

`rejected/` holds every patch that was **not** adopted, strictly as negative-result and blueprint
evidence. See [`rejected/README.md`](rejected/README.md) for the full table. They are not part of
the shipped engine and must not be applied to a release build.

> ## ⚠ WARNING — REJECTED / EXPLORATORY PATCHES
> Files under `rejected/` failed an adoption gate (bitwise parity, quality, performance, or
> applicability). Several were measured regressions; one destroys model output and one is
> structurally corrupt. They are preserved so the negative results are reproducible and so the
> kernel blueprints are not lost. **Do not apply them to a release tree.** Read
> `rejected/README.md` and the matching `ESC-00*` section before touching any of them.

### Why `sm89-hc-q4.patch.pre-phase2b` is not copied

`swarm\patches\sm89-hc-q4.patch.pre-phase2b` is the superseded snapshot taken **before** the
Phase 2B audit. The shipped `sm89-hc-q4.patch` differs by 5 lines and contains the repair of a
real UB defect (`__shfl_xor_sync(0xffffffffu, …)` executed inside `if ((lane & 1) == 0)`; 16 of
32 lanes execute under a full mask, which corrupted half the nibbles). Keeping both would invite
someone to apply the **broken** one. The pre-fix copy remains in the source tree at
`swarm\patches\`; only the fixed-but-still-rejected patch is republished here. Even after the fix
the patch stays rejected: quality moved 63/72 → 60/72, with a reproducible 3/3 → 0/3 collapse on
`agentic_stock_value`.

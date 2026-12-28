# GitHub publication preparation

This is the local source-publication readiness record for Agent Ecosystem Core (AEC). It is not a release approval. Runtime data, Graphify storage, backups, and rendered review assets stay outside the Git source candidate.

## Current source state — 2026-12-28

- The GitHub repository `fipoo/agent-ecosystem-core` is public and uses `main` as its default branch. Local `main`, `origin/main`, and GitHub Actions run #11 refer to `707acdf26375a3b3394b6f2c2114ea40418cab61`.
- The local working tree contains the candidate fixes and prior AEC task work: **38 changed or new paths** (26 modified tracked files and 12 untracked files), zero deletions, and zero staged paths. Local `main` and `origin/main` still point to `707acdf26375a3b3394b6f2c2114ea40418cab61` at this pre-publication check.
- The manifest covers **38/38** changed or new candidate paths. The source inventory records scope but grants no license. `aec skill check` reports `HEALTHY`, no pending entries, and no AEC bundle distribution blockers. Local-only components remain outside AEC package/update payloads.
- The repository has no root `LICENSE`, per the user's no-license direction. A public repository without a license remains under applicable default copyright; it grants no broad AEC reuse permission and does not clear third-party rights. GitHub's public-repository terms permit viewing and forking through GitHub, which is separate from an AEC reuse license ([GitHub licensing guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)).
- AEC source-only publication is separate from release/update bundle clearance. No third-party skill payload may be added without its exact upstream provenance, license, copyright/NOTICE, and adaptations retained.
- A bounded scan of all 38 candidate files found one intentionally fake, token-shaped provider value in `tests/test_capability_adapters.py`; it is a detector test fixture, not a credential. No private host path or symlink was found. This does not establish authorship or rights clearance.

## Hosted CI evidence

Hosted CI run [#11](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51599390151) completed on the current pushed `main` commit. **Seven of nine jobs passed; both Windows jobs failed four tests each.** The failures were:

1. Two hook tests attempted to print Unicode route arrows through a legacy Windows console encoding.
2. Graphify storage fallback counted unstable directory `st_size` metadata when filesystem block counts were unavailable.
3. The fake Linux `/proc` test ran on Windows and used the Win32 process-check path instead of its mocked `/proc` tree.

The local candidate fixes these three causes. It also fixes a separate child-Graphify refresh bug: semantic merge subprocesses now import `graphify_registry` from the AEC installation's `scripts` directory, not from the selected child project. A real child refresh reproduced the old `ModuleNotFoundError`; after the fix, refresh merged current semantic cache entries and published successfully. Run #11 tested only the pushed commit, not this uncommitted candidate, so a new hosted result is still required before the CI publication gate passes. `.github/workflows/ci.yml` runs on pushes, pull requests, and manual dispatch; it grants `contents: read` and disables checkout credential persistence.

## Local candidate verification

- Hook regression suite: **56/56 passed** (AEC run `c9264f2060c74565b3d4a546ab2c10ef`). It includes a simulated `cp1252` stdout check and confirms JSON decoding retains the Unicode route text.
- Graphify registry suite: **95/95 passed** (AEC run `917c5d507e134310b7dd504af76ea9ee`, 6.014 seconds). It includes the child-root module lookup regression test, and the storage fallback test confirms directory metadata is ignored without block counts while logical regular-file size is measured.
- Test-runner lifecycle suite: **13/13 passed** (AEC run `af16760f5bb9470fb83280e388ce766c`).
- Full AEC suite, using the unit-test command from `.github/workflows/ci.yml`: **563/563 passed** in **210.867 seconds** on Linux / Python 3.14.4, exit 0. This is local evidence; it does not replace the missing hosted result for the candidate.
- AEC's selected Graphify shard is `READY/CURRENT`: **2,229 nodes / 5,428 edges**, 87 files / 171,019 words, SHA-256 `fd5d004b1576ede37321c1b48ea74b3f3b11dc4948ed8c94ae5e2c99a42e77a8`, observed `2026-12-28T10:15:01Z`. No indexed sources or semantic documents are pending. The focused query seeded at `readme_candidate_hosted_ci_pending` returned grounded `READY` at depth 1 / budget 10,000 without truncation. After an explicit registry sync, **all 4/4 registered roots are READY/CURRENT**, the parent index is `CURRENT` (graph SHA-256 `b7ca77f8219605a15d1f620700d7111750c7a5e2bf7469354dc5bcf6a1bf108a`; membership SHA-256 `3a3108c7b2210074e9c0dbe65ff00f73321c21f30c2404b95201014a3129ce92`), pending indexed and semantic sources are **0 / 0**, and aggregate Graphify allocation is **1,374,183,424 B / 8 GiB** (`OK`). The AEC shard stays independently below its 2 GiB limit.
- After refreshing the separately registered child shard, the live registry reports **4/4 roots READY/CURRENT**, zero pending indexed or semantic sources, and a `CURRENT` parent membership index (membership SHA-256 `1369944624048fe14a43870cc868ce93f294d0c4a629250254803841d6d854b4`). The child task/retest/persistence/diagram query returned grounded `READY` at depth 1 / budget 1,200 without truncation. No semantic cross-shard links were added. Project source files were not modified; semantic cache entries were generated locally from the two pending Markdown files without an external API.

## Publication gate and next action

**Status: PARTIAL — development-mode source candidate passes local Linux tests; Hosted CI has not run on this candidate.** Review the exact 38-path Git diff and require all matrix jobs to pass on the candidate ref before calling its Hosted CI gate green. Keep local renders, runtime data, backups, caches, and client skill copies out of staging. Do not claim stable cross-platform release readiness from Linux-only local tests, and do not describe the no-license source state as rights clearance. The README continues to mark AEC as a development preview.

This preparation does not stage, commit, push, or publish anything.

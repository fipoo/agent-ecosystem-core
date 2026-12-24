# GitHub publication preparation

This document is a local readiness record for the AEC source repository. It is
not a release approval. Runtime data belongs in the user's AEC state directory;
generated renders in `images-render/` are local review artifacts and must stay
out of commits.

## Current local snapshot — 2026-12-24

- The local branch is `main` at `3cb4ca9cc12ae08c9d798b70c0c5c3a60c811d86`,
  with remote `origin` configured and no upstream tracking branch. The last
  recorded GitHub check reported the repository as public.
- The worktree has **39 modified tracked files and 49 untracked files**. None
  are staged. Nothing has been committed or pushed during this preparation.
- A path-only census found **3,641 ignored paths**: 1,736 under `skills/`,
  1,067 under `backups/`, 558 under `runtime/`, 30 under `images-render/`, and
  250 across other ignored roots. Ignored contents have not been cleared for
  publication; do not force-add them. The current `HEAD` tree contains zero
  tracked `images-render/` paths.
- The manifest has 94 components and 201 unique file entries; every listed
  path exists. All 88 modified or new working-tree paths are covered by the
  component inventories. There are no missing `distribution_scope`,
  `rights_scope`, or `rights_review_status` fields. Status counts are 21
  `generated_output_no_license_grant`, 47 `source_attribution_not_asserted`, 19
  `upstream_license_retained`, and 7 `host_external_not_vendored`. The active
  skill check reports zero pending bundle entries and zero distribution
  blockers. The 47 source records do not claim an origin or license; under the
  user's no-license direction, this does not block source-only repository
  hosting, but it does not establish rights clearance or authorize third-party
  payloads.
- Four changed files are assistant-generated skills marked `aec_local_only` /
  `generated_output_no_license_grant`. They remain usable locally and stay out
  of AEC update payloads. No outbound license is granted for them.
- The root `LICENSE` is absent by the user's direction. Publishing without a
  `LICENSE` leaves the source under the applicable default copyright and
  grants no broad public reuse permission. This choice does not block making
  the source repository public and does not clear third-party material.
  GitHub's platform terms still permit users to view and fork a public
  repository through GitHub; that is distinct from an AEC reuse license ([GitHub
  licensing guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)).
- A fresh bounded scan of all 88 changed/new candidate files found no common
  private-key, GitHub-token, or AWS access-key markers, no literal private host
  paths, and no symlinks. This does not verify authorship, derivation, or rights.

## Verification evidence and limits

- The latest local Linux suite passed **436/436** in 156.762 seconds, exit 0,
  cleanup complete (AEC run `21101ff32f004107a24d72b308867a71`); the focused
  Graphify registry suite passed **86/86** (run
  `1d90dfd17d4640c0ae02f7777d16b778`). This is recorded in
  [the verification record](VERIFICATION_RECORD.md). The focused template
  suite passed **27/27** in 0.036 seconds (AEC run
  `276a5de25f644ef3afb56c7671bf7920`).
- Hosted Actions run `48957205448` is tied to base commit `3cb4ca9`; six of nine
  jobs passed and Arch, Debian 13, and Fedora failed the process-cleanup cases
  that the current source has since fixed. The exact current worktree has no
  hosted result because Actions needs a ref. The workflow runs on `push`,
  `pull_request`, and manual dispatch. Hosted CI is post-ref evidence, not a
  pre-ref publication gate. Current-tree native macOS and Windows checks have
  not run; keep platform claims limited to recorded results until the exact
  candidate's workflow completes.
- The AEC Graphify shard is `READY` and `CURRENT`: **1,843 nodes / 4,399 edges**,
  SHA-256 `32d049723baa51706c6f35edafe63615af182d2b2843032e75056d713fbb7f74`,
  **75 files / 142,150 words**, coverage observed at `2026-12-24T03:52:12Z`.
  A focused selected-root query seeded with
  `readme_linux_working_tree_validation`, `readme_post_ref_hosted_ci`, and
  `readme_no_aec_license_grant` returned
  `grounded_status=READY` at depth 1 / budget 900, with 6 nodes and 4 edges and no
  truncation or budget overflow. A broader query without a unique seed can
  still return `PARTIAL` when its result exceeds the query budget; that is a
  bounded-query limitation, not stale coverage. `README.md` and
  `core/ENGINEERING_RULES.md` were semantically refreshed in staged external
  Graphify. Complete source coverage was validated for both documents; no
  external semantic API was called. There are no pending semantic documents or
  a `needs_update` marker. Graphify freshness is not rights clearance.
- AEC Graphify allocation is **307,929,088 B / 2 GiB (`OK`)**; aggregate
  allocation is **885,858,304 B / 8 GiB (`OK`)**. The 10 GiB filesystem reserve
  remains intact. The latest full rollback pass verified **38/38** snapshots,
  linked one identical file, reclaimed **16,384 B**, and deleted no snapshot
  path or logical file. Public-source and license clearance remain separate
  from Graphify freshness.
- A targeted scan of the changed and new files found no common private-key,
  GitHub-token, or AWS access-key markers. Personal home paths and unrelated
  project identifiers found in historical records have been redacted. A local
  12-word overlap scan found no byte-identical files; overlap in two visual
  renderers was source-checked against SVG root and `viewBox` markup. These
  bounded scans do not establish authorship, derivation, or rights clearance.

## Publication preparation state

**Pre-ref source publication preparation: READY.** The current candidate is
locally tested and inventoried for source-only GitHub hosting under the user's
no-license direction. This is not AEC release/update clearance. The 47
`source_attribution_not_asserted` records do not block source-only hosting,
but they do not establish component rights; no broad reuse permission or
whole-repository rights clearance is claimed. Known third-party skill
payloads remain outside the source candidate. The exact hosted matrix will
run after GitHub receives a candidate ref.

The workflow is configured to start automatically on `push` or
`pull_request`; `workflow_dispatch` is also enabled. A hosted result cannot
exist for unref'd working-tree files. Report the resulting job outcomes
separately after a ref exists, and do not claim a hosted matrix pass before it.

## Before staging or publishing

1. Use the 88-path working-tree inventory as the review allowlist. Do not use
   `git add -A` or force-add ignored files; 3,632 ignored paths include local
   runtime data, backups, renders, and skill copies.
2. Preserve every upstream license and notice with any third-party component
   that is intentionally added. Current local-external skill payloads are not
   part of this candidate; `aec skill check` reports zero pending AEC bundle
   entries and zero distribution blockers.
3. Review the exact GitHub diff before staging. The bounded secret/path scan
   found no common credential markers, literal private host paths, or
   symlinks in the 88 changed/new paths; this is not a legal clearance.
4. Keep the default-copyright/no-license boundary clear in release text. Do
   not claim public-domain status, an AEC rights holder, or broad reuse rights.
5. After a candidate ref is created, inspect the hosted workflow results and
   update platform claims to match those exact results.

This preparation does not stage, commit, or push files.

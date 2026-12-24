# GitHub publication preparation

This document is a local readiness record for the AEC source repository. It is
not a release approval. Runtime data belongs in the user's AEC state directory;
generated renders in `images-render/` are local review artifacts and must stay
out of commits.

## Current local snapshot — 2026-12-24

- The user-pushed `main` commit is `df41aeaf41c8d8ed463cb4eaf93902fc204af3b1`.
  The local `main` still points to that commit; the worktree contains **16
  modified tracked files and 0 untracked files**. Nothing is staged. The local
  CI corrections and documentation updates below are uncommitted; no commit or
  push was made by the assistant.
- The Graphify data remains outside the source checkout. Ignored skill copies,
  runtime state, backups, and generated renders are not part of the current Git
  diff; do not force-add them.
- AEC's component scope and rights inventory were not changed in this review.
  No new dependency, third-party payload, or license file was added. The user's
  no-license direction remains in effect; this review does not grant broad reuse
  rights or clear third-party material.
- The root `LICENSE` is absent by the user's direction. Publishing without a
  `LICENSE` leaves the source under the applicable default copyright and
  grants no broad public reuse permission. This choice does not block making
  the source repository public and does not clear third-party material.
  GitHub's platform terms still permit users to view and fork a public
  repository through GitHub; that is distinct from an AEC reuse license ([GitHub
  licensing guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)).
- A prior bounded scan of the 88 changed/new candidate files found no common
  private-key, GitHub-token, or AWS access-key markers, no literal private host
  paths, and no symlinks. This does not verify authorship, derivation, or rights.

## Verification evidence and limits

- A clean Git-archive copy with the current local patch applied passed
  **438/438** tests in 88.883 seconds on Pop!_OS 26.04 / Python 3.14.4, exit 0,
  with cleanup complete (AEC run `535197eda6da4c8282e65997b82f2e8c`). Focused
  regression runs also passed; exact details are in the appended
  [verification record](VERIFICATION_RECORD.md).
- Hosted Actions run [#9](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51509566342)
  is tied to the pushed commit above. Eight matrix jobs failed and one macOS
  15 / Python 3.11 job was cancelled. The corrected local patch has no hosted
  result, and Linux is the only platform where the patch has been run.
- The external AEC Graphify shard is `READY` and `CURRENT`: **1,849 nodes / 4,472
  edges**, SHA-256
  `816b621ffce8d5c6262ee883e43c356ade3956c153582a6bdeb62f2dd259161c`, **75
  files / 142,433 words**, coverage checked on 2026-12-24. The
  selected AEC shard has no pending semantic documents. Graphify freshness is
  not rights clearance.
- AEC Graphify allocation is **330,420,224 B / 2 GiB (`OK`)**; aggregate
  allocation is **922,603,520 B / 8 GiB (`OK`)**. Its 10 GiB filesystem reserve
  remains intact. The semantic refresh used the host agent and local Graphify;
  no external semantic API was called.

## Publication preparation state

**Hosted CI release gate: NOT MET.** The pushed-main run is red. The local
corrections pass the Linux clean-source suite, but have not run on the hosted
matrix. The user explicitly requested a passing hosted CI result before the
AEC candidate is called ready. Source-only repository hosting, AEC release
rights, and broad reuse permission are separate decisions.

The workflow starts on `push` or `pull_request`; `workflow_dispatch` is also
enabled. A new ref is required to run the current local corrections through
Hosted CI. Report that run separately and do not claim a matrix pass until its
jobs finish successfully.

## Before staging or publishing

1. Review the exact 16 paths shown by `git diff --name-only`. Do not use
   `git add -A` or force-add ignored files; keep local runtime data, backups,
   renders, and skill copies outside the source candidate.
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

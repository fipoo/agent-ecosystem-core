# GitHub publication preparation

This is AEC's source-publication record, not a release approval. Keep Graphify storage, runtime state, backups, caches, client skill copies, and local rendered assets outside the Git candidate.

## Current source state — 2026-12-30

- PR #2 is merged into `main` as `995bc5388b9711d599bafbd569be9be32a9291d5`.
- The merged PR head was `testing-ai` at `0c99589e51843fb20a6579e460cb5d5345efbdf4`. Hosted push run [#19](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52666053104) and pull-request run [#20](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52666172541) each passed all **9/9 jobs** on that exact head.
- The current README, rules, architecture, and test updates are uncommitted on `testing-ai`. Focused template/documentation checks passed **34/34** and the full suite passed **573/573** locally; runs #19 and #20 do not cover these changes. Run Hosted CI on their exact PR head before calling this update ready for `main`.
- No root `LICENSE` is selected. Public source visibility does not grant broad AEC reuse rights or clear third-party rights.
- This update adds no dependency or third-party payload (`NO_NEW_COMPONENTS`).

## Pull request review

Before opening or updating an AEC pull request:

1. Inspect the complete diff against the target base and confirm the exact head and base refs.
2. Write a title that summarizes the entire change, not just its last commit or newest document.
3. Describe every included feature and fix in the body. Include relevant runtime, documentation, tests, workflow, safety, and rights changes, plus their observable behavior.
4. Record local test results, Graphify state and query, Hosted CI state, rights/provenance impact, and remaining blockers. Mark checks `NOT RUN` when they have not run.
5. Refresh the description after each push and remove stale or unverified claims. Do not describe a branch as documentation-only when its diff includes code or tests.

Complete PR metadata supports review; it is not authorization to merge, push, publish, or change branches. Each consequential Git action needs its own explicit user authorization.

## Hosted CI evidence

- Hosted run [#17](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52482768584) failed all nine jobs because `ARCHITECTURE.md` linked to a generated per-user report absent from clean Git checkouts. The fix points readers to `aec skill list` and locates the generated report under AEC's external state home.
- Hosted run [#18](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52484986656) passed **9/9 jobs** on source-fix commit `6ebe2d63800e6a97ad2a34f79c73fa1e4517af61`.
- Hosted runs #19 and #20 passed **9/9 jobs each** on the final PR #2 head `0c99589e51843fb20a6579e460cb5d5345efbdf4`.
- A pass on an earlier commit does not cover later changes. Publish readiness requires all required jobs to pass on the exact candidate ref, with retries, cancellations, and skipped jobs reported.

## Local evidence and boundaries

The PR #2 candidate passed the full local AEC suite **571/571** and the focused architecture-link regression **1/1**. This documentation update passed the template/documentation suite **34/34** and the full local AEC suite **573/573**. Hosted CI for the current uncommitted update is `NOT RUN`. See [VERIFICATION_RECORD.md](VERIFICATION_RECORD.md) for exact commands and evidence.

AEC remains a development preview. Stable cross-platform readiness, AEC reuse rights, and third-party rights clearance are separate review outcomes. Do not include ignored runtime files, Graphify stores, backups, caches, client skill copies, or local renders in a source PR.

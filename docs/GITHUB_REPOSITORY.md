# GitHub publication preparation

This is AEC's source-publication record, not a release approval. Keep Graphify storage, runtime state, backups, caches, client skill copies, and local rendered assets outside the Git candidate.

## Candidate preparation checkpoint — 2026-12-31

- PR #2 is merged into `main` as `995bc5388b9711d599bafbd569be9be32a9291d5`.
- The merged PR head was `testing-ai` at `0c99589e51843fb20a6579e460cb5d5345efbdf4`. Hosted push run [#19](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52666053104) and pull-request run [#20](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52666172541) each passed all **9/9 jobs** on that exact head.
- PR #3 is already open from `testing-ai` to `main`; its current remote head is `57fb1b21750db2641c2420936343f3514e9d4a1a`, with base `995bc5388b9711d599bafbd569be9be32a9291d5`. Update this PR in place with the full AEC candidate; do not create a duplicate or merge it.
- The candidate worktree extends that head with Graphify lifecycle, portability, skill-management, task-routing, QA, benchmark, and documentation updates. Its latest local full suite passed **678/678**; current AEC Graphify and parent are `READY/CURRENT`, and all four registered roots have zero pending sources. Exact hash and query are in the verification record.
- Hosted run [#23](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52685425417) tested the prior PR #3 head: **8 jobs passed and one macOS 15 job was cancelled**. It is not an all-pass result for this candidate. After the approved update is pushed, inspect both push and pull-request runs on the exact new head; all required matrix jobs must pass before any `main` readiness claim.
- No root `LICENSE` is selected. Public source visibility does not grant broad AEC reuse rights or clear third-party rights.
- This candidate adds no third-party skill body or dependency (`NO_NEW_COMPONENTS`). AEC's requested MIT OR Apache-2.0 target remains a separate, unfinished licensing task.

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
- Hosted run #23 on the previous PR #3 head completed with **8/9 success and one cancelled macOS 15 job**. A cancelled required job is not a pass.
- A pass on an earlier commit does not cover later changes. Publish readiness requires all required jobs to pass on the exact candidate ref, with retries, cancellations, and skipped jobs reported.

## Local evidence and boundaries

The current local candidate passed the AEC suite **678/678** in run `a925bb7d7b60467f81021c29d83af41e`, router/benchmark checks **89/89** in run `485d494c329b48c9902a78236a6cfc44`, and documentation/template checks **34/34** in run `ecb7a03d1ef44640aee797d878435c07`. AEC Graphify `0.9.126` is `READY/CURRENT` across all four roots and parent with zero pending sources; AEC SHA-256 is `aee37e62e6db6c976393d8661453e94aa50eb3b4bcb0febc1b926c5f88f9b473`. The final focused query is `READY/grounded READY`. This section records the pre-push checkpoint. PR #3 is the live source for the latest branch ref and Hosted CI status; its body must describe the final pushed head and every required job. See [VERIFICATION_RECORD.md](VERIFICATION_RECORD.md) for local commands and Graphify evidence.

AEC remains a development preview. Stable cross-platform readiness, AEC reuse rights, and third-party rights clearance are separate review outcomes. Do not include ignored runtime files, Graphify stores, backups, caches, client skill copies, or local renders in a source PR.

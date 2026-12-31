# GitHub publication preparation

This is AEC's source-publication record, not a release approval. Keep Graphify storage, runtime state, backups, caches, client skill copies, and local rendered assets outside the Git candidate.

## Candidate preparation checkpoint — 2026-12-31

- PR #2 is merged into `main` as `995bc5388b9711d599bafbd569be9be32a9291d5`.
- The merged PR head was `testing-ai` at `0c99589e51843fb20a6579e460cb5d5345efbdf4`. Hosted push run [#19](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52666053104) and pull-request run [#20](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52666172541) each passed all **9/9 jobs** on that exact head.
- PR #3 is already open from `testing-ai` to `main`. The remote head is `2fe66564ecf6db1bee24d1d2922f1e7f3311f218` and its base is `995bc5388b9711d599bafbd569be9be32a9291d5`. Keep this PR as the review target; update it in place and do not merge it.
- The follow-up worktree extends that candidate with a portable skill-catalog test invariant and a dated Mermaid record. The benchmark still measures each host's discovered catalog; its portable test requires all repository-shipped AEC skills without requiring client/external copies.
- Hosted push run [#24](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52927608680) and pull-request run [#25](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52927612792) tested the predecessor above and each ended with **9/9 failures** at the same assertion (`catalog_skill_count == 38`, while a clean source checkout exposed 16 bundled AEC skills). The corrected follow-up passed the focused benchmark suite **14/14** and local full suite **678/678**. Its exact-head Hosted CI state belongs to the live PR after it is pushed.
- Push run [#26](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52932190325) and PR run [#27](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52932197463) tested exact head `2fe66564ecf6db1bee24d1d2922f1e7f3311f218`. Each had **2/9 successful jobs** (both Ubuntu jobs). Debian, Fedora, and Arch lacked Git for the paired benchmark; macOS tests exposed `/var` versus `/private/var` and simulated Windows action-path assumptions; Windows tests exposed a POSIX-only `fchmod` call, systemd path escaping assumptions, and POSIX fake Graphify scripts. The current local follow-up installs Git in Linux containers, aligns expected paths with canonical runtime paths, keeps private POSIX temp-file permissions without `fchmod`, and uses `.cmd` launchers for Windows test fixtures. Focused QA is **19/19**, Graphify-registry rebuild regressions are **4/4**, and the full local suite is **680/680**. AEC Graphify is `READY/CURRENT` at `ffdfd3cf2da0b8d4bc32d37320a80dc48fff72bf87d5854328a00b1e666882e4`; all four registered roots and the parent membership index are current. Four task-focused queries are `READY` and grounded. AEC shard storage is above its warning threshold but below its 2 GiB cap; all 166 owner-marked rollback snapshots remain preserved. Exact-head Hosted CI reruns still require the follow-up commit and push.
- Hosted run [#23](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52685425417) tested the older PR #3 head: **8 jobs passed and one macOS 15 job was cancelled**. It is also not an all-pass result for the current candidate.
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
- Hosted runs #24 (push) and #25 (pull request) on `25ae887342b84ab854e5b2ca147d9c2d1f896ef2` each failed **9/9 jobs** because the clean-checkout skill count differed from the developer workspace's external catalog. The follow-up test now checks the repository-shipped AEC skill floor.
- A pass on an earlier commit does not cover later changes. Publish readiness requires all required jobs to pass on the exact candidate ref, with retries, cancellations, and skipped jobs reported.

## Local evidence and boundaries

The skill-inventory follow-up passed the AEC suite **678/678** in run `b089e13f8e914a2fa9ea9da928f4cd86`, the skill-routing benchmark tests **14/14** in run `c7aea946864f4dc88cd8edb2f44a9aae`, router/benchmark checks **89/89** in run `485d494c329b48c9902a78236a6cfc44`, and documentation/template checks **34/34** in run `3e64de66a06c4defad01471ab11612f8`. The current portability repair passed focused checks **19/19**, Graphify-registry regressions **4/4**, and the complete local suite **680/680**. Its final AEC Graphify refresh and four focused queries are `READY/CURRENT`; exact-head Hosted CI reruns await the approved commit and push. The live PR #3 remains the source for remote status after push. See [VERIFICATION_RECORD.md](VERIFICATION_RECORD.md) for evidence.

AEC remains a development preview. Stable cross-platform readiness, AEC reuse rights, and third-party rights clearance are separate review outcomes. Do not include ignored runtime files, Graphify stores, backups, caches, client skill copies, or local renders in a source PR.

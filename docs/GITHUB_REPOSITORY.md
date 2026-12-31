# GitHub publication preparation

This is AEC's source-publication record, not a release approval. Keep Graphify storage, runtime state, backups, caches, client skill copies, and local rendered assets outside the Git candidate.

## Candidate preparation checkpoint — 2026-12-31

- PR #2 is merged into `main` as `995bc5388b9711d599bafbd569be9be32a9291d5`.
- The merged PR head was `testing-ai` at `0c99589e51843fb20a6579e460cb5d5345efbdf4`. Hosted push run [#19](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52666053104) and pull-request run [#20](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52666172541) each passed all **9/9 jobs** on that exact head.
- PR #3 is already open from `testing-ai` to `main`. The remote head is `6906eaf9766711ca09874ea00c255f19549f626a` and its base is `995bc5388b9711d599bafbd569be9be32a9291d5`. The next safe-directory correction is local at this checkpoint. Keep PR #3 as the review target; update it in place after the exact-head push and PR runs pass, and do not merge it.
- The follow-up worktree extends that candidate with a portable skill-catalog test invariant and a dated Mermaid record. The benchmark still measures each host's discovered catalog; its portable test requires all repository-shipped AEC skills without requiring client/external copies.
- Hosted push run [#24](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52927608680) and pull-request run [#25](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52927612792) tested the predecessor above and each ended with **9/9 failures** at the same assertion (`catalog_skill_count == 38`, while a clean source checkout exposed 16 bundled AEC skills). The corrected follow-up passed the focused benchmark suite **14/14** and local full suite **678/678**. Its exact-head Hosted CI state belongs to the live PR after it is pushed.
- Push run [#26](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52932190325) and PR run [#27](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52932197463) tested exact head `2fe66564ecf6db1bee24d1d2922f1e7f3311f218`. Each had **2/9 successful jobs** (both Ubuntu jobs). The first repair corrected macOS canonical paths, Windows scheduler file permissions and fixture launchers, and added Git/Python to the three Linux images. Runs #28/#29 tested `7db1c1e` and completed **6/9 success** because Git was installed after checkout. Runs #30/#31 tested `6906eaf`; #30 completed with **5 success, 3 failure, 1 cancelled** and #31 with **6/9 success, 3/9 failure**. Their three Linux failures show checkout's `safe.directory` entry was written under its temporary `HOME`, not the later test step's `HOME`. The local follow-up trusts only `$GITHUB_WORKSPACE` after checkout and before tests. The complete suite passed **680/680** in **139.324 seconds** (AEC run `6ba18fdbe20e400da56b157358c00c32`); docs/templates passed **34/34** after the final documentation edits (AEC run `4d2c4006c1684bbaa45b60af360fdcab`). AEC Graphify is `READY/CURRENT`, SHA-256 `a5fcafbb504533580d4da6cd67b3e637fa2875362555f35e26a0d99cb294c0fc`, zero pending sources; all **4/4** registered roots are current. The parent SHA-256 is `235db9bd7fac22ff3e3a74eca506c1295426dc2be5881ec2789dc125b4ffb650`. Project storage is `WARNING` at 1,677,512,704 / 2,147,483,648 B; aggregate allocation and filesystem reserve are `OK`, with all 171 rollback snapshots preserved. Exact-head Hosted CI is `NOT RUN` for this local candidate. Push and PR runs must pass all nine required jobs on the same candidate SHA before updating PR #3.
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

The skill-inventory follow-up passed the AEC suite **678/678** in run `b089e13f8e914a2fa9ea9da928f4cd86`, the skill-routing benchmark tests **14/14** in run `c7aea946864f4dc88cd8edb2f44a9aae`, router/benchmark checks **89/89** in run `485d494c329b48c9902a78236a6cfc44`, and documentation/template checks **34/34** in run `3e64de66a06c4defad01471ab11612f8`. The first portability repair passed local suite **680/680** and docs/templates **34/34**. Its Hosted CI runs #28/#29 revealed Git must precede checkout; #30/#31 then revealed the container's test HOME must persist safe.directory trust for the exact workspace. The latest correction adds that scoped trust and a three-step order regression; the live PR #3 carries authoritative exact-head Hosted CI. See [VERIFICATION_RECORD.md](VERIFICATION_RECORD.md) for evidence.

AEC remains a development preview. Stable cross-platform readiness, AEC reuse rights, and third-party rights clearance are separate review outcomes. Do not include ignored runtime files, Graphify stores, backups, caches, client skill copies, or local renders in a source PR.

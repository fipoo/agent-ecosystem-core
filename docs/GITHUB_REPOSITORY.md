# GitHub publication preparation

This is the local source-publication readiness record for Agent Ecosystem Core (AEC). It is not a release approval. Runtime data, Graphify storage, backups, and rendered review assets stay outside the Git source candidate.

## Current source state — 2026-12-30

- The source-fix commit covered by Hosted CI #18 is `6ebe2d63800e6a97ad2a34f79c73fa1e4517af61` on `testing-ai`. `origin/main` is now `ec4842687f5fb01a9050ff1ec11612ec44f72ac5` after PR #1; local `main` remains at `b7eb27c6625e85efcbc026fd147cfd303f7f5125`. The current follow-up only updates publication and verification documentation.
- Hosted run [#17](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52482768584) failed all nine jobs because a relative link in `ARCHITECTURE.md` pointed to `reports/SKILLS_CATALOG.md`, a generated per-user report ignored from Git. The architecture now directs readers to `aec skill list` and describes the report under the configured AEC state home.
- Hosted run [#18](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52484986656) passed **9/9 jobs** on the exact source-fix commit. The macOS 15/Python 3.11 attempt was cancelled before execution, then its individual job rerun passed.
- Local verification includes the full **571/571** suite (AEC run `070dbecde0dd46a78d25ce14881e387a`) and the focused architecture-link regression, **1/1** after the fix. Exact Graphify status/hash/query are recorded in [VERIFICATION_RECORD.md](VERIFICATION_RECORD.md) after final refresh.
- The repository has no root `LICENSE`, per the user's no-license direction. This does not grant broad AEC reuse permission or clear third-party rights. AEC source-only publication remains separate from release/update bundle clearance.
- A bounded source review found no newly added third-party payload or dependency (`NO_NEW_COMPONENTS`). No AEC copyright ownership or license clearance is asserted.

## Hosted CI evidence

- Hosted run [#11](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51599390151) tested published `main` and passed seven of nine jobs; both Windows jobs failed four tests each. The local `testing-ai` follow-up addressed the Unicode console output, Graphify storage fallback, and fake Linux `/proc` checks.
- Hosted run [#14](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52280591583) completed **9/9 successful jobs** on the exact `testing-ai` commit `d35967c003874a3aeed48d814c13525624c71cdb`, attempt 2. The macOS Intel job was cancelled before a runner was assigned, then rerun and passed; Linux, both Windows jobs, macOS arm64, and the final macOS Intel attempt passed.
- Hosted run [#17](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52482768584) tested `8fddc88c6d6be55cf73a8026a01d152af62201ac` and failed all nine jobs at the same relative-link assertion. The CI checkout correctly lacked the generated report because `reports/` is ignored and the report lives under AEC state home.
- Hosted run [#18](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52484986656) tested `6ebe2d63800e6a97ad2a34f79c73fa1e4517af61` and completed **9/9 successful jobs**. Its only retry was macOS 15/Python 3.11, cancelled before runner start and then individually rerun to success.
- The workflow grants `contents: read` and disables checkout credential persistence. A previous child Graphify refresh bug was reproduced and fixed on the branch before run #14.

## Local candidate verification

- The complete local AEC suite passed **571/571** in **227.362 seconds** before the Hosted CI link correction (AEC run `070dbecde0dd46a78d25ce14881e387a`, exit 0, cleanup complete).
- The architecture-link regression passed **1/1** after the fix. Hosted run #18 supplies exact-candidate cross-platform evidence for Linux, macOS, and Windows; the latest Graphify refresh and source-checked query are recorded in [VERIFICATION_RECORD.md](VERIFICATION_RECORD.md).
- `aec skill check` is `HEALTHY`; live skill activation and worker model/effort remain unverified and are not claimed.
- No new component or dependency was added. No third-party payload, root license, or broad reuse grant is added.

## Publication gate and next action

**Merge gate:** Require passing Hosted CI on the exact pull-request head. Run #18 passed 9/9 jobs on source-fix commit `6ebe2d6`, and the generated-report link defect is corrected; the current follow-up contains documentation and verification updates. Opening a pull request does not merge or change `main`. Final AEC Graphify status/hash/query are in [VERIFICATION_RECORD.md](VERIFICATION_RECORD.md). Keep local renders, runtime data, backups, caches, and client skill copies out of staging. Do not describe the no-license source state as rights clearance; the README continues to mark AEC as a development preview.

This record does not merge into `main` or publish a release.

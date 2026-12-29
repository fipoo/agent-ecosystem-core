# GitHub publication preparation

This is the local source-publication readiness record for Agent Ecosystem Core (AEC). It is not a release approval. Runtime data, Graphify storage, backups, and rendered review assets stay outside the Git source candidate.

## Current source state — 2026-12-29

- The current checkout is branch `testing-ai` at `d35967c003874a3aeed48d814c13525624c71cdb`, matching `origin/testing-ai`. Local `main` and `origin/main` remain at `b7eb27c6625e85efcbc026fd147cfd303f7f5125`.
- The current worktree contains uncommitted AEC rule, skill, test, architecture, and publication-document updates. No paths are staged or deleted. No commit or push was made.
- The current worktree's full local AEC suite passed **571/571** in **227.362 seconds**, exit 0, cleanup complete (AEC run `070dbecde0dd46a78d25ce14881e387a`). The focused Task 05 suite passed **89/89** (AEC run `a8b860da65254c7e85f068c73560af24`). `git diff --check` passed.
- The current Graphify refresh and source-checked query are recorded in the latest AEC-RULES entry in [VERIFICATION_RECORD.md](VERIFICATION_RECORD.md). Hosted CI for the exact uncommitted worktree is `NOT RUN`.
- The repository has no root `LICENSE`, per the user's no-license direction. This does not grant broad AEC reuse permission or clear third-party rights. AEC source-only publication remains separate from release/update bundle clearance.
- A bounded source review found no newly added third-party payload or dependency (`NO_NEW_COMPONENTS`). No AEC copyright ownership or license clearance is asserted.

## Hosted CI evidence

- Hosted run [#11](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51599390151) tested published `main` and passed seven of nine jobs; both Windows jobs failed four tests each. The local `testing-ai` follow-up addressed the Unicode console output, Graphify storage fallback, and fake Linux `/proc` checks.
- Hosted run [#14](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52280591583) completed **9/9 successful jobs** on the exact `testing-ai` commit `d35967c003874a3aeed48d814c13525624c71cdb`, attempt 2. The macOS Intel job was cancelled before a runner was assigned, then rerun and passed; Linux, both Windows jobs, macOS arm64, and the final macOS Intel attempt passed.
- Run #14 covers only that committed ref. It does not include the current uncommitted worktree changes. Hosted CI for the exact current worktree is `NOT RUN`; no new candidate ref was published for this check.
- The workflow grants `contents: read` and disables checkout credential persistence. A previous child Graphify refresh bug was reproduced and fixed on the branch before run #14.

## Local candidate verification

- The complete local AEC suite passed **571/571** in **227.362 seconds** on the current worktree (AEC run `070dbecde0dd46a78d25ce14881e387a`, exit 0, cleanup complete).
- AEC-RULES-05 focused tests passed **89/89** (AEC run `a8b860da65254c7e85f068c73560af24`). The final source-checked Graphify state and query are recorded in [VERIFICATION_RECORD.md](VERIFICATION_RECORD.md).
- `aec skill check` is `HEALTHY`; live skill activation and worker model/effort remain unverified and are not claimed.
- No new component or dependency was added. No third-party payload, root license, or broad reuse grant is added.

## Publication gate and next action

**Status: PARTIAL — the current uncommitted `testing-ai` worktree passes the local Linux suite, while Hosted CI is `NOT RUN` for this exact worktree.** Hosted run #14 passed 9/9 jobs on the committed base ref `d35967c003874a3aeed48d814c13525624c71cdb`; it does not cover the uncommitted changes. A future Hosted CI result must test the exact candidate ref before its CI gate is called green. Keep local renders, runtime data, backups, caches, and client skill copies out of staging. Do not claim stable cross-platform release readiness from Linux-only tests or describe the no-license source state as rights clearance. The README continues to mark AEC as a development preview.

This preparation does not stage, commit, push, or publish anything.

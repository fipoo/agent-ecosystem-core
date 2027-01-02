# Hosted CI branch scope — 2027-01-02

- **Task:** `AEC-CI-01`, scope AEC Hosted CI to the publication branches.
- **Branch/ref:** `preview-ai`, based on `testing-ai` at `581fd62`; initial candidate commit `b925917` is pushed to `origin/preview-ai`.
- **Purpose:** Keep automatic CI active on `testing-ai` and `main`, while a push to `preview-ai` does not start Hosted CI.

## Before and after

- **Before:** `push` and `pull_request` had no branch filters, so pushing the preview branch could start the Hosted CI matrix.
- **After:** Push events are limited to `testing-ai` and `main`. Pull requests target `main`. The manual `workflow_dispatch` trigger remains available, but its CI jobs are gated to `testing-ai` and `main`. A push to `preview-ai` does not start Hosted CI; a pull request from it to `main` does run PR CI because the target is `main`.
- This policy applies only to AEC's `.github/workflows/ci.yml`.

```mermaid
flowchart LR
    BEFORE["Before: push on any branch"] --> PREVIEW_RUN["preview-ai could start Hosted CI"]
    AFTER["After: push testing-ai/main; PR target main"] --> CI["Run the portability matrix"]
    PREVIEW["Push preview-ai"] --> SKIP["No push workflow starts"]
    DISPATCH["Manual dispatch"] --> GATE["Jobs run only on testing-ai/main"]
```

## Verification

- Workflow, README, and Graphify fail-closed focused checks passed **38/38** (AEC run `912b56871eb140d5aaf722222ef00db6`). The full local suite passed **695/695** (AEC run `616e682aae574c8b8acdfc123e154457`, 173.107 seconds, exit 0, cleanup complete). PyYAML 6.0.3 parsed the workflow and confirmed the branch lists; `git diff --check` passed.
- Final Graphify hash/query and storage evidence will be recorded in local `STATUS.md` after the affected-source closeout.
- **Hosted CI:** `NOT RUN`. GitHub reports zero push workflow runs for commit `b925917`; no PR or manual CI dispatch was created.
- **Rights:** `NO_NEW_COMPONENTS`; no external skill payload or license material changed.
- **Follow-up:** AEC-DIAGRAM-02 addresses a reported Mermaid rich-display parser error. No PR or manual CI dispatch was created for this branch.

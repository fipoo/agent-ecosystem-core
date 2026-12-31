# AEC Graphify root and parent failure reporting

## Outcome

All-root `aec graph sync` now returns a bounded `BLOCKED` result instead of losing completed root results when registry loading/reloading, parent-index reconciliation, or cross-shard link validation fails. It keeps checking independent roots, preserves each root's result and exact reason, and cannot report aggregate `READY` while the parent or any declared link is unresolved. The existing `aec graph refresh ROOT` remains the one-root operation; this change adds no alias.

## Flow

```mermaid
flowchart TD
    A[Load authoritative registry] --> B{Registry valid?}
    B -->|no| X[Return bounded BLOCKED registry result]
    B -->|yes| C[Refresh registered roots sequentially]
    C --> D{This root failed?}
    D -->|yes| E[Keep root reason and continue]
    D -->|no| F[Keep root result and continue]
    E --> C
    F --> C
    C --> G[Reconcile parent membership]
    G -->|failure| H[Keep parent blocker and root results]
    G -->|current| I[Validate declared cross-shard links]
    I -->|failure| J[Keep link blocker and root results]
    I -->|current| K{All roots, parent, links current?}
    H --> L[Aggregate BLOCKED]
    J --> L
    K -->|yes| M[Aggregate CURRENT or UPDATED]
    K -->|no| L
```

## Root cause

`sync_registered_graphs()` already catches expected per-root refresh errors and continues the loop. It did not catch the same operational failures around parent reconciliation or link freshness checks, so a valid set of root outcomes could be replaced by an uncaught exception. Initial registry parse/read failure also had no machine-readable bounded sync result.

## Verification

The regression tests first reproduced uncaught parent and link errors. The fix then passed four focused cases: parent reconciliation failure preserves root status; link validation failure preserves root status; malformed registry returns a bounded blocker; and an independent second root still runs after the first root refresh fails. The complete Graphify registry suite passed **111/111**. `git diff --check` passed. Final AEC Graphify state/hash/query and all-root readiness evidence are recorded in [VERIFICATION_RECORD.md](../VERIFICATION_RECORD.md).

## Boundaries

The source roots remain read-only to this path; Graphify data stays in external user storage. No AI model/provider, third-party skill body, scheduler, project source write, commit, push, or merge was used. `NO_NEW_COMPONENTS`. Hosted CI is `NOT RUN` for this uncommitted worktree.

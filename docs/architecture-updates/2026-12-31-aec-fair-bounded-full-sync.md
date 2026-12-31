# Fair bounded full Graphify sync (GSFI-07)

- **Date:** 2026-12-31
- **Branch and starting ref:** `testing-ai`, `57fb1b21750db2641c2420936343f3514e9d4a1a`; changes are uncommitted.
- **Task:** `atm_5160d933b38a48df`, GSFI-07.
- **Component:** `scripts/graphify_registry.py` full-root sync, external progress state and sync lock; `tests/test_graphify_registry.py`.
- **Rights:** `NO_NEW_COMPONENTS`; no third-party skill, dependency, provider, or source component was added.
- **Hosted CI:** `NOT RUN`.

## Behavior

Full-root sync remains sequential and bounded. It holds one nonblocking lock for the sweep and retains the existing nonblocking lock per root. A competing full sweep returns `BLOCKED` for each registered root without starting refresh work. The sweep stores a small cursor at the external parent index, rotates the stable project-ID order, and persists the next root before each attempt. This gives later roots progress across separate bounded runs even if earlier roots repeatedly hit source races or consume the sweep budget. Every deferred root stays in the result as `BLOCKED`. Unknown, malformed, oversized, or symlinked cursor files are preserved and fail closed. The scheduled path still uses this same sync function and remains opt-in.

```mermaid
flowchart TD
    A[Manual sync or explicitly installed schedule] --> B[Acquire external sweep lock]
    B -- Busy --> C[Return BLOCKED per registered root]
    B -- Acquired --> D[Read registry and validate progress cursor]
    D --> E[Rotate queue from next root]
    E --> F{Budget remains?}
    F -- No --> G[Report all unattempted roots]
    F -- Yes --> H[Write next cursor atomically]
    H --> I[Try one root lock and refresh]
    I --> J[Record root outcome]
    J --> F
    G --> K[Reconcile parent membership]
```

## Verification

- **Red/green regression:** the initial repeated-budget test showed that consecutive sweeps attempted the same first root. The corrected test injects repeated source races and verifies that three bounded sweeps attempt three distinct roots in ring order.
- **Focused fault checks:** 8/8 passed in AEC runs `9f6198d956584e108032b5e40792f52c` and `bbb2d1d5b79b46f88bc8077d0c384e19`. Coverage includes rotating progress, a competing full-sync lock, preservation of unknown cursor data, deferred-root visibility, sequential registered-root processing, independent-root continuation after failure, empty-registry reconciliation, and synthetic 16/64-root progress under repeated source races.
- **Registry and scheduler regression suites:** 156/156 passed in AEC run `5f75abff7aae4556943b8e38d51e8a2f` (12.172 seconds, exit 0, cleanup complete).
- **Docs/templates:** 34/34 passed; the final run ID is in the linked GSFI-07 verification entry.
- **Diff check:** `git diff --check` passed.
- **Graphify:** the AEC refresh after the source and documentation changes returned `UPDATED`; AEC and all 4/4 registered roots plus the parent are `READY/CURRENT`, with zero pending sources. This record and its Mermaid flow were included. A focused query returned `READY` / grounded `READY`, depth 1, native budget, no truncation or budget overflow, after one distinct-seed retry. Query: `How does a bounded sync rotate the registered-root queue and keep unattempted roots visible after the sweep deadline?` Final AEC/parent hashes and post-record re-query evidence are recorded in the [GSFI-07 verification entry](../VERIFICATION_RECORD.md#gsfi-07-fair-bounded-full-sync-2026-12-31).
- **Closeout:** focused implementation and docs checks passed. The final post-record query and task-store acceptance are recorded in the linked verification entry.

No commit, push, merge, schedule installation, or Hosted CI run occurred.

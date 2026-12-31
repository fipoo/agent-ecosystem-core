# Selected-root Graphify repair and opt-in schedule

- **Task:** GFAR-03 (`atm_3ed542504f134537`), depends on verified GFAR-02.
- **Ref:** `testing-ai` at `57fb1b21750db2641c2420936343f3514e9d4a1a`, with uncommitted changes; no commit or push.
- **Status:** Implementation and focused tests are complete. Final Graphify state, hash, and query are in the linked verification record and `STATUS.md`.
- **Rights:** `NO_NEW_COMPONENTS`. No third-party skill, model, provider, dependency, or license material was added.
- **Hosted CI:** `NOT RUN` for this uncommitted candidate.

## Change

The prompt hook can now make one repair attempt for a registered selected root whose Graphify readiness is blocked by a missing or stale shard. It checks the root, refreshes only that shard when repairable, reconciles only the parent membership index when that index is stale, checks readiness again, and makes one fresh query. Missing/unmounted roots remain blocked. Truncated and over-budget query output does not trigger another refresh/query cycle. A normal prompt never starts an all-root sync.

`aec graph schedule status`, `install --interval-hours N`, and `remove` provide an opt-in user-level all-root schedule. It is disabled by default. The adapters write only AEC-marked systemd or launchd configuration under the user's home, or an exact AEC CLI action in Windows Task Scheduler. Ownership is checked before replacement or removal; unowned files/tasks are preserved. Scheduled runs invoke the existing sequential `aec graph sync` at a fixed external Graphify storage root with bytecode writes disabled. Installation is explicit; it is not run by this change.

## Flow

```mermaid
flowchart TD
    P[Prompt enters UserPromptSubmit hook] --> R[Resolve selected registered root]
    R --> Q[Check selected shard and parent; query selected shard]
    Q -->|grounded READY| S[Route with source-checked graph evidence]
    Q -->|repairable selected shard missing or stale| F[Refresh only selected shard once]
    Q -->|parent membership stale| M[Reconcile parent membership only]
    Q -->|truncated, over budget, unmounted, or unregistered| B[Keep visible bounded blocker]
    F --> C[Recheck readiness and query once]
    M --> C
    C -->|grounded READY| S
    C -->|not ready| B
    I[User explicitly installs schedule] --> T[Native user-level timer; disabled by default]
    T --> A[Sequential aec graph sync for registered roots]
    A --> E[Provider-free local refresh and per-root status]
```

The automatic per-prompt repair is scoped and bounded. Periodic breadth is an explicit user setting and stays within the existing registered-root sync contract.

## Verification

- Hook regressions cover one selected refresh plus one query, missing-shard rebuild, parent-membership reconciliation, refusal to refresh unregistered roots, refresh failure staying blocked, and no duplicate handling for truncated/over-budget query output; the hook suite passed 59/59.
- Scheduler tests use temporary user homes and mocked native command adapters. All 8 passed. They cover default-disabled status, Linux/macOS/Windows installation representation, ownership conflicts, verified removal, interval bounds, external storage pinning, and project-source non-mutation. Combined hook/scheduler suite passed 67/67. No live scheduler was installed; `aec graph schedule status` returned `NOT_INSTALLED` on this host.
- The final focused Graphify query asks: “How does the UserPromptSubmit hook repair only a blocked selected Graphify root, and how can a user schedule bounded all-root sync?” Exact source-backed result and Graphify state/hash are in [the verification record](../VERIFICATION_RECORD.md#gfar-03-graphify-automatic-triggers) and current [status entry](../../STATUS.md#graphify-and-storage).
- Next task: GFAR-04 worst-case and recovery fault-injection coverage, after GFAR-03 is accepted.

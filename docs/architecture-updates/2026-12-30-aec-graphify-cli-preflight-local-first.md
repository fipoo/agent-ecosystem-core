# AEC Graphify CLI preflight and local-first recovery

- **Date:** 2026-12-30
- **Branch:** `testing-ai`
- **Task:** GFAR-07
- **Scope:** AEC project-task gate, Graphify recovery order, and client guidance.
- **Rights:** `NO_NEW_COMPONENTS`. The external Graphify CLI and any client skill remain outside the AEC payload.
- **Hosted CI:** `NOT RUN` for this local worktree.

## Goal

Require the Graphify CLI before AEC proceeds with project-specific analysis. A client Graphify skill is optional. If the CLI is unavailable, AEC stops the project task with `BLOCKED` and does not install a CLI or skill automatically.

When Graphify reports missing, stale, incomplete, or conflicting state, AEC attempts the applicable bounded local recovery first. A same-root lock prevents a competing writer; the coordinator waits for the bounded owner to finish and rechecks. Only after safe local recovery remains blocked may the coordinator use the active session's AI capability to inspect a bounded diagnostic. This does not authorize a provider/model switch or external source transfer.

## Flow

```mermaid
flowchart TD
    U[Project task] --> ROOT[Resolve root from minimum control guidance]
    ROOT --> CLI{Graphify CLI available?}
    CLI -->|no| STOP[Stop project work; report BLOCKED; no auto-install]
    CLI -->|yes| QUERY[Query only the selected root's external graph]
    QUERY --> READY{Shard, parent, and query are ready?}
    READY -->|yes| VERIFY[Check graph findings against canonical sources]
    READY -->|missing or stale selected shard| REPAIR[Run bounded provider-free local repair]
    READY -->|parent membership stale| PARENT[Reconcile parent membership only]
    READY -->|output-limited query| NARROW[Use focused task seeds and bounded retries]
    REPAIR --> LOCK{Same-root writer already active?}
    LOCK -->|yes| WAIT[Do not start a competing writer; wait and recheck]
    LOCK -->|no| REQUERY[Recheck readiness and query once]
    WAIT --> REQUERY
    PARENT --> REQUERY
    NARROW --> REQUERY
    REQUERY -->|ready and grounded| VERIFY
    REQUERY -->|still blocked| LOCAL[Record local recovery evidence and cause]
    LOCAL --> AI{Active-session AI help is needed and available?}
    AI -->|yes| HELP[Use bounded diagnostic assistance; keep provider and source-transfer rules]
    AI -->|no| BLOCK[Keep task BLOCKED with exact next action]
    HELP --> AGAIN[Verify the proposed fix locally and requery Graphify]
    AGAIN --> VERIFY
    VERIFY --> WORK[Continue project work]
```

## Evidence

- The host Graphify CLI was available at `/home/iqbal/.local/bin/graphify`, version `0.9.126`.
- The AEC shard and parent were `READY/CURRENT` before this documentation update. A broad unseeded query exceeded its budget after the configured bounded retries; a focused query with the three relevant Graphify node IDs returned grounded `READY`. This confirmed the root cause was query scope, not stale graph coverage.
- AEC's existing refresh path uses a per-root nonblocking lock, provider-free local extraction/reconciliation, source-hash and coverage checks, and bounded deadlines. A same-root lock collision refuses to start a second writer.
- The scheduler remains disabled until explicit user installation. Project-task preflight does not install or enable the periodic scheduler.
- Focused/full test results and final Graphify hash/query are recorded in `docs/VERIFICATION_RECORD.md` after closeout.

## Files updated

- `core/ENGINEERING_RULES.md` — required CLI preflight, no auto-install, local-first recovery, and AI assistance only after local recovery.
- `skills/aec-project-discovery/SKILL.md` — matching project discovery procedure.
- `README.md` and `ARCHITECTURE.md` — ordered gate, limitations, and Mermaid flow.
- `tests/test_aec.py` — rule-contract regression.
- `STATUS.md`, the GFAR plan, verification record, and this index — closeout evidence.

No project source, third-party skill payload, provider, schedule, commit, push, or merge is included in this change.

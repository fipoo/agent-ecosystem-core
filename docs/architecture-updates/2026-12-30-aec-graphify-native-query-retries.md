# Graphify native defaults and evidence-led retries

- **Date:** 2026-12-30
- **Branch:** `testing-ai`
- **Task:** GSFI-00 (`atm_282821267cf84419`)
- **Component:** Graphify query API, CLI, prompt hook, task gate, and operating guidance.
- **Rights:** `NO_NEW_COMPONENTS`; no third-party skill or Graphify payload is copied into AEC.
- **Hosted CI:** `NOT RUN` for this local worktree.

## Outcome

AEC now omits `--budget` on normal queries so the installed Graphify CLI selects its native default. A caller can still supply an explicit budget; AEC passes it through unchanged. Incomplete output moves a broad traversal to depth 1. At depth 1, recovery skips file nodes and ranks unused symbols from the initial seed's source file by query-term overlap, then by their edge count in the existing query output. It tries relevant, narrower candidates first and qualifies each as `path::symbol`. This keeps retry scope local, lets Graphify disambiguate names, and avoids loading the large graph shard again. AEC stops early when no unused same-file symbol exists and returns a root-cause diagnostic. The limit is three retries after the initial query.

## Flow

```mermaid
flowchart TD
    START[Selected root is current and covered] --> QUERY[Query Graphify; omit budget unless caller supplied one]
    QUERY --> COMPLETE{Output complete and grounded?}
    COMPLETE -->|yes| VERIFY[Verify findings against canonical sources]
    COMPLETE -->|no| INSPECT[Inspect depth, returned edge counts, and unused symbols in the seed source]
    INSPECT --> RETRY{Can depth narrow or a lower-degree same-file symbol add evidence; retries under three?}
    RETRY -->|yes| NARROW[Retry at depth 1 or with ranked path-qualified symbol; preserve budget]
    NARROW --> QUERY
    RETRY -->|no| DIAG[Stop; report root-cause diagnostic and keep BLOCKED]
```

## Root cause observed

The real hook seed `recommend_skills()` returned 51 nodes and hit Graphify's native output limit. Recovery first selected the file node `skill_router.py`, then wandered to a `main()` label that Graphify rejected because it matched four files. A source-qualified `scripts/skill_router.py::route_task()` query returned 16 nodes without truncation. The retry parser now stays with the initial seed's source file, skips its file node, and qualifies each candidate as `path::symbol`.

**Follow-up root cause found during GSFI-03 acceptance:** an AEC query seeded at `register_root()` exhausted three retries because the first unused same-file candidates had observed graph degrees 64 (`GraphifyRegistryError`), 39 (`_refresh_registered_root_locked()`), and 28 (`resolve_registered_root()`). The smaller `_ensure_graph_root_external()` seed had degree 9 and returned a complete 10-node answer. AEC now ranks candidates by query-term overlap first, then by edge counts already returned by Graphify; it does not reread the shard. A red/green regression verifies that the external-boundary function wins over an unrelated timestamp helper, while a second test prefers the lower-degree function over high-degree candidates. The retry still uses Graphify's native budget and stops after three attempts.

The final acceptance query asks how AEC selects and routes skills for a user task, including its Graphify gate and QA, seeded at `scripts_skill_router_recommend_skills`. Its observed status, graph hash, coverage, and source pointers are in the [GSFI-00 verification entry](../VERIFICATION_RECORD.md).

## Verification

Focused retry, registry, task-gate, hook, and documentation test results, plus the final Graphify state/hash/query, are recorded in [the GSFI-00 verification entry](../VERIFICATION_RECORD.md). The source of truth for the graph hash is the verification record, not this indexed architecture page.

No commit, push, merge, provider switch, third-party skill copy, or external project write was performed.

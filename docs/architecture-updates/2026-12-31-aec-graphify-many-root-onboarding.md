# GSFI-04: Explicit bounded many-root onboarding

**State:** Verified local implementation on `testing-ai`; no commit or push.
**Component:** External Graphify registry and `aec graph` CLI.
**Rights:** `NO_NEW_COMPONENTS`.
**Hosted CI:** `NOT RUN`.

## Behavior

`aec graph register-many ROOT...` accepts only paths explicitly supplied by the user. Its `--dry-run` preview resolves canonical paths, deduplicates symlink or spelling aliases, and reports missing or invalid paths without creating Graphify state. A single request is limited to 64 entries, matching the largest synthetic scale fixture measured for this track; the limit applies to one batch, not to total registered roots.

Execution admits each eligible root independently through the existing single-root registration path. Missing, duplicate, or failed entries remain visible, and valid entries continue. Repeated registration is idempotent. The parent graph stores one `contains_shard` membership edge per registered root. Registration never crawls for projects, runs Graphify detection, builds a child shard, or writes into a source root.

## Mermaid delta

```mermaid
flowchart TD
    U[User supplies explicit root paths] --> P[Preview canonical paths and aliases]
    P --> D{Existing directory?}
    D -->|No| X[Show missing or invalid result]
    D -->|Yes| R[Register eligible root independently]
    R --> O[Return per-input outcome]
    R --> M[Update external registry]
    M --> G[Parent stores membership only]
    R -. no project scan or Graphify build .-> S[Source roots stay untouched]
```

## Evidence

The focused and full Graphify-registry test output, synthetic root counts, final AEC Graphify hash, and source-verified focused query are in the [GSFI-04 verification entry](../VERIFICATION_RECORD.md#gsfi-04-explicit-bounded-many-root-onboarding-2026-12-31). The parent-state summary is in [ARCHITECTURE.md](../../ARCHITECTURE.md), and this record is listed in the [architecture update index](INDEX.md).

**Next:** GSFI-05, after this task's task-store closeout.

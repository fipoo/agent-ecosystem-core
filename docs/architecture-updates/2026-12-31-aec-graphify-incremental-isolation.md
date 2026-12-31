# GSFI-05: Incremental shard refresh and root isolation

**State:** Verified local implementation on `testing-ai`; no commit or push.
**Component:** External Graphify registry and selected-root refresh.
**Rights:** `NO_NEW_COMPONENTS`.
**Hosted CI:** `NOT RUN`.

## Behavior

Refreshing a current root stages only its external shard and invokes Graphify's native incremental `update`. A live local Graphify fixture changed one of three indexed code files; Graphify reported `re-extracting 1 of 3 scanned files`, and AEC published a `READY/CURRENT` shard. A missing or unrecoverable stale shard uses the bounded local rebuild path. Its detected inputs are limited to 10,000 files, 256 MiB total indexed-source bytes, and 32 MiB per source. Hash, manifest coverage, semantic status, and quota checks gate publication. Failed, incomplete, or raced candidates leave the active shard unchanged, and a selected-root refresh does not refresh unrelated registered roots.

## Mermaid delta

```mermaid
flowchart TD
    U[Refresh one selected root] --> R{Explicitly registered?}
    R -->|No| STOP[Stop without discovery or registration]
    R -->|Yes| S[Stage only its external shard]
    S --> M{Current shard available?}
    M -->|Yes| INC[Run native incremental update]
    M -->|No| DET[Detect local rebuild inputs]
    DET --> LIM{Within file-count and byte limits?}
    LIM -->|No| FAIL[Stop before rebuild publication]
    LIM -->|Yes| BUILD[Build selected shard in external staging]
    INC --> C[Verify source hashes, coverage, semantics, and quota]
    BUILD --> C
    C -->|Incomplete, raced, or failed| KEEP[Discard owned stage; preserve active graph]
    C -->|Verified| PUB[Atomically publish selected shard]
    PUB --> READY[Selected shard is READY/CURRENT]
    PUB -. sibling isolation .-> ISO[Other registered shards stay untouched]
```

## Evidence

The final Graphify-registry suite passed **144/144** in AEC run `635b90e3a3fe4624a9a98aec00267e6f` (9.753 seconds, exit 0, cleanup complete). New tests exercise one-file native incremental re-extraction and successful publication, plus source-count and total-byte rejection before graph output is written. Existing regressions cover missing/stale recovery, corruption quarantine, unrelated-root isolation, source-hash races, timeout/failure preservation, and atomic publication. Architecture/template tests passed **34/34** in run `81a16cb18d2c41d0b5afd1fa5bccd8c7`; docs tests passed **5/5** in run `b35f6d8ca0534226826bbab588201d47`. `git diff --check` passed.

Detailed source pointers, final Graphify hashes, a focused source-checked query, and task-store state are in the [GSFI-05 verification entry](../VERIFICATION_RECORD.md#gsfi-05-incremental-shard-refresh-and-root-isolation). The system-level current flow is in [ARCHITECTURE.md](../../ARCHITECTURE.md); this record is listed in the [architecture update index](INDEX.md).

**Next:** GSFI-06, after this task's task-store closeout.

# AEC Graphify local rebuild recovery

- **Task:** GFAR-02 — Implement local no-provider recovery for registered roots.
- **Branch/ref:** `testing-ai`, working tree based on `57fb1b21750db2641c2420936343f3514e9d4a1a`.
- **Component:** external Graphify registry, per-root refresh, and sequential all-root sync.
- **Outcome:** `aec graph refresh ROOT` and `aec graph sync` now attempt a bounded local rebuild for an explicitly registered root with a missing shard. A stale shard without a checksum-verified rollback snapshot uses the same rebuild path. A stale or unrecognized old output is preserved in a non-restorable quarantine directory before publication.
- **Offline boundary:** rebuild uses Graphify's local detector and `extract --code-only --no-cluster`; provider credentials are stripped and `GRAPHIFY_BACKEND=none` is set. Supported UTF-8 Markdown, HTML, RST, and text sources use AEC's bounded deterministic title/heading extractor and Graphify's manifest/cache validation. Clustering uses `--no-label`. The source project is never used as the graph output directory.
- **Bounds and failure behavior:** 10,000 detected files, 256 MiB combined source size, 32 MiB per indexed source, 64 supported semantic documents, 4 MiB per semantic document, and 256 local nodes per document. Preflight runs before stage creation and again after measured inputs/candidate output. Unsupported formats, incomplete enumeration, hash drift, coverage failure, quota refusal, CLI errors, and unsafe paths leave the registered shard unpublished and return a bounded blocker. Cleanup removes only a marked AEC-owned staging directory.

```mermaid
flowchart TD
    A[Explicitly registered root] --> B{Root available and storage safe?}
    B -->|No| X[Return root blocker; preserve registry and graph data]
    B -->|Yes| C{Shard missing or stale without trusted snapshot?}
    C -->|No| I[Use native incremental refresh]
    C -->|Yes| D[Preflight quota and create owned external stage]
    D --> E[Graphify local detection with source bounds]
    E --> F{Inputs complete and supported?}
    F -->|No| R[Clean only owned stage; return blocker]
    F -->|Yes| G[Provider-free code-only Graphify extraction]
    G --> H[Add deterministic local document structure]
    H --> J[Validate exact hashes, manifest, coverage, and measured quota]
    J -->|Fail| R
    J -->|Pass| K{Old untrusted output exists?}
    K -->|Yes| L[Move old output to quarantine]
    K -->|No| M[Atomically install candidate]
    L --> M
    M --> N[Reconcile registry and parent membership]
    N --> O[Return READY only after current-state verification]
```

- **Focused regression tests:** `tests.test_graphify_registry` passed **116/116** locally. Coverage includes provider-key removal, explicit backend disablement, source-root non-mutation, missing-shard recovery, stale-shard quarantine, preservation of files beside a missing graph, quota refusal, failed extraction cleanup, and aggregate blocker behavior.
- **Native integration smoke:** Using the installed Graphify CLI on an isolated temporary project with Python plus two Markdown files, `aec graph sync` built and published a six-node external graph; resolution and freshness were `READY/CURRENT`, indexed and semantic pending lists were empty, and the project source directory had no `graphify-out`. The temporary test tree was removed after the run. No provider was selected.
- **Mermaid delta:** The recovery branch extends the existing request/check/refresh flow for missing or unverifiable shards; normal current-shard refresh and membership-only parent linkage are unchanged.
- **Rights/provenance:** `NO_NEW_COMPONENTS`. No third-party skill body, provider, model, dependency, or external project source was added or changed.
- **Hosted CI:** `NOT RUN` for this uncommitted working tree.
- **Next:** Refresh AEC Graphify, run a focused query, record its hash and all-root status, then verify GFAR-02 in the task store before preparing GFAR-03.

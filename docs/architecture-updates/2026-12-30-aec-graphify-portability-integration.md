# Portable Graphify lifecycle and exact release inventory

- **Task:** GFAR-05 (`atm_a07d8cc43168479f`), depends on verified GFAR-04.
- **Ref:** `testing-ai` at `57fb1b21750db2641c2420936343f3514e9d4a1a`, with uncommitted changes; no commit, push, or merge.
- **Scope:** Linux-hosted CLI and fixtures, mocked systemd/launchd/Task Scheduler adapters, all registered Graphify roots, and exact AEC release inventory.
- **Rights:** No third-party payload, dependency, or license grant was added. The manifest now records the already implemented AEC scheduler as assistant-generated output with no license grant.
- **Hosted CI:** `NOT RUN` for this uncommitted candidate. Native macOS and Windows execution was not available on this Linux host.

## Verified change

The portability suite exposed a release-path defect: `aec setup` copied the managed AEC tree into an isolated installation fixture and refused to proceed because `scripts/graph_schedule.py` was present but absent from the exact release inventory. The existing scheduler implementation and scheduler tests already passed; installation/update could not consume the runtime file. Added the existing scheduler module to `manifest.json` with its generated-output provenance. This did not add runtime behavior, a dependency, or third-party content. The release-readiness skill now requires exact inventory validation and a fresh setup/update fixture.

## Flow

```mermaid
flowchart TD
    S[Graphify CLI and scheduler source] --> M[Exact manifest inventory]
    M --> I{Every managed payload file registered?}
    I -->|no| F[Setup/update fails with the missing path]
    I -->|yes| P[Run Linux CLI and portable adapter tests]
    P --> A[Exercise systemd, launchd, and Task Scheduler contracts]
    P --> R[Exercise fresh/continuing, missing/unregistered, custom storage, and read-only fixtures]
    A --> G[Sync only explicitly registered Graphify roots]
    R --> G
    G --> Q[Verify each shard and parent membership]
    Q -->|all current and complete| READY[Record AEC acceptance]
    Q -->|any unavailable or incomplete| BLOCKED[Keep result blocked with root-specific reason]
```

## Verification

- Scheduler, Windows launcher, and path suites: **19/19 passed**, AEC run `014c0875857748f4a0bdac61cf73041e`.
- Graphify lifecycle suite: **124/124 passed**, AEC run `c38f85d61f68490b93440aa3a46caa29`.
- Fresh/continuing scan fixtures: **6/6 passed**, AEC run `e3416f8dd23647f3b699ef8cbf941c6a`.
- Read-only lifecycle fixtures: **4/4 passed**, AEC run `b680a2c9f1424759a0f74b45240d45c9`.
- The exact setup regression passed **1/1** after the manifest fix, run `347f020b83e34218b9e67156a25f8782`; it overlaps the read-only suite and is not added to the **153/153** aggregate above.
- `git diff --check` and Python compilation passed. Graphify lifecycle fixtures include mocked macOS and Windows data roots, missing roots, unregistered roots, custom external graph storage, and read-only source preservation.
- The CI workflow defines Ubuntu, macOS, and Windows jobs. Hosted CI for this uncommitted worktree and native macOS/Windows execution are not claimed. Exact final Graphify hash, focused query, all-root status, and task evidence are recorded in the GFAR-05 AEC task record.

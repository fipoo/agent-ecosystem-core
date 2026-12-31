# GSFI-09: Complete Graphify fault matrix and final acceptance

- **Date:** 2026-12-31
- **Branch and starting ref:** `testing-ai`, `57fb1b21750db2641c2420936343f3514e9d4a1a`; changes are uncommitted.
- **Task:** `atm_4d67909e962449a2`, GSFI-09.
- **Scope:** final test/scale matrix, current all-root Graphify state, AEC docs, and candidate status report.
- **Rights:** `NO_NEW_COMPONENTS`; third-party Graphify and skills remain external.
- **Hosted CI:** `NOT RUN` for this uncommitted candidate.

## Acceptance flow

```mermaid
flowchart TD
    A[GSFI-00 through GSFI-08 verified] --> B[Run current-tree AEC test suite]
    B --> C{All tests pass and cleanup completes?}
    C -- No --> D[Diagnose, fix, and rerun affected checks]
    D --> B
    C -- Yes --> E[Run isolated 64-root synthetic benchmark]
    E --> F{64 roots current, isolated, within measured limits?}
    F -- No --> D
    F -- Yes --> G[Refresh only AEC and inspect all-root status]
    G --> H[Run focused native-default Graphify query]
    H --> I{READY, current, zero pending, source-checked?}
    I -- No --> D
    I -- Yes --> J[Record tests, platform limits, rights, and CI state]
    J --> K[Report candidate readiness without changing Git refs]
```

## Observed local evidence

- The full suite matches the repository CI command and passed **652/652** in **133.856 seconds**, exit 0, cleanup complete (AEC run `67025e26962c46618b93160ac677f66a`). It ran from the repository root. An earlier attempt launched the same discovery command from `tests/`, causing 10 module import errors because `scripts` was no longer on the import path; rerunning the CI command from the root passed. This was a test-runner working-directory error, not a product failure.
- The isolated 64-root benchmark passed in AEC run `1dc78ce3a80c46d7b0c6ffa088e1be4e` (exit 0, cleanup complete). It used 64 synthetic roots, a 128-file large shard, 1,024 padding bytes per source, an external temporary Graphify store, and no unrelated roots. The selected-root query returned `READY` in **0.535 s**, with **0 retries**. The final one-file-change sync left **64/64 roots `CURRENT`** in **83.249 s**, with **68.5 MB** peak RSS. Its final aggregate storage was **9,564,160 B**, status `OK`, with the 1 GiB synthetic free-space reserve intact. The unchanged sync measured **100.500 s**. Because there was one sample per scenario, p50 and p95 were not calculated.
- The host evidence is Pop!_OS **26.04 LTS**, Linux x86_64, Python **3.14.4**, kernel **7.3.9-76070309-generic**. No native macOS or Windows runner is available in this session; those platforms remain `NOT RUN` for this worktree.
- Full final Graphify refresh/query hashes and 4/4 registered-root state are in the [GSFI-09 verification entry](../VERIFICATION_RECORD.md#gsfi-09-complete-graphify-fault-matrix-and-final-acceptance-2026-12-31).

## Candidate status and boundary

The local Linux acceptance and 64-root synthetic scale gate passed. This is a local candidate report, not a claim that an exact hosted workflow or native macOS/Windows matrix passed. Hosted CI remains `NOT RUN` because the candidate is uncommitted and no commit/push was requested. No commit, push, merge, or publication occurred. See [ARCHITECTURE.md](../../ARCHITECTURE.md) for the current-system flow and [the architecture index](INDEX.md) for this dated record.

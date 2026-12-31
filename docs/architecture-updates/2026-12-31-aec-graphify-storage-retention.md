# GSFI-08: Graphify storage breakdown and rollback retention

- **Date:** 2026-12-31
- **Branch and starting ref:** `testing-ai`, `57fb1b21750db2641c2420936343f3514e9d4a1a`; changes are uncommitted.
- **Task:** `atm_7fec3b91a38b44cb`, GSFI-08.
- **Component:** read-only Graphify allocation reporting in `scripts/graphify_registry.py` and `scripts/aec`; storage/quota tests in `tests/test_graphify_registry.py`.
- **Rights:** `NO_NEW_COMPONENTS`; Graphify and third-party skills remain external.
- **Hosted CI:** `NOT RUN`.

## Finding and behavior

The pre-refresh AEC shard used **1,433,444,352 / 2,147,483,648 B**. Its rollback store accounted for **1,255,784,448 B** across **149** timestamped snapshot directories; the active Graphify shard accounted for **177,631,232 B**. Another **24,576 B** was under an unrecognized staging path, which remained preserved. The aggregate store used **2,172,227,584 / 8,589,934,592 B** and the filesystem had **81,369,100,288 B** available against a **10,737,418,240 B** reserve. All 149 snapshot metadata files carried the expected AEC owner marker and project ID. This inventory did **not** checksum all snapshots.

The storage command now reports selected-root allocated bytes by active graph, rollback store, staging paths, quarantine, and other entries. It counts hardlinked files once across the whole project store so the category totals equal the project allocation. A rollback inventory reports directory count, owner-marked metadata count, unverified metadata count, and oldest/newest IDs; the inventory explicitly does not claim checksum verification. Routine refresh preflight keeps its existing fast path and does not perform this detailed scan.

Rollback retention is `PRESERVE_ALL_NO_AUTOPRUNE`. The current GSFI plan forbids snapshot deletion, so AEC will not prune historical snapshots automatically. Existing per-root, aggregate, and filesystem-reserve hard pauses remain the guard against unlimited allocation. If projected storage reaches a hard limit, refresh stops before staging and before invoking Graphify. Cleanup continues to require verified AEC ownership; unrecognized staging, quarantine contents, and other data remain untouched.

The post-change refresh created one new verified rollback snapshot. Its pre-dedup refresh accounting briefly reported **1,613,881,344 B**, just above the **1,610,612,736 B** warning threshold, while remaining below the 2 GiB hard limit. Snapshot deduplication linked **1,072** files and reclaimed **167,505,920 B**. The following read-only report measured **1,446,367,232 / 2,147,483,648 B**, with **150/150** owner-marked snapshot metadata records, aggregate **2,185,150,464 / 8,589,934,592 B**, and **81,357,922,304 B** filesystem space available. It returned `OK`; checksum verification remained `NOT_RUN`. Graphify's refresh result also reported the unrecognized `.aec-staging-test` as preserved, and a follow-up read found its `graphify-out` directory still present.

```mermaid
flowchart TD
    A[Read-only storage request for selected root] --> B[Measure project and aggregate allocated bytes]
    B --> C[Report root categories and rollback metadata markers]
    C --> D[Preserve every snapshot; do not auto-prune]
    E[Refresh request] --> F[Project stage, rollback, and publish allocation]
    F --> G{Root, aggregate, and disk reserve all fit?}
    G -- No --> H[Hard pause before staging and Graphify]
    G -- Yes --> I[Stage and verify candidate]
    I --> J[Create checksum-verifiable rollback and publish]
    J --> K[Clean only exact-owner stale staging]
    H --> L[Preserve active graph and unknown data]
```

## Verification

- **TDD:** the first focused run failed because `storage_usage()` had no detailed-report option. After implementation, the category/retention report and hot-path omission checks passed **2/2** in AEC run `ea94c67c29494864bd0fc9d1428f9378` (exit 0, cleanup complete).
- **Graphify registry:** `test_graphify_registry` passed **150/150** in AEC run `bed14a4ae12e4310a910d77c4c7c6074` (12.151 seconds, exit 0, cleanup complete). This includes the cross-category hardlink accounting regression, near-quota preflight hard pause before staging/Graphify, reserve refusal, verified rollback/restore, deduplication without snapshot removal, and preservation of unrecognized staging/quarantine data.
- **Live storage report:** `aec graph storage . --json` reproduced the pre-refresh allocation breakdown above, returned `OK`, and found **149/149** owner-marked snapshot metadata records and **0** unverified entries. `checksum_verification` is `NOT_RUN` by design. After the refresh, the same command reported the post-dedup totals above; the refresh explicitly preserved `.aec-staging-test` as unrecognized.
- **Diff check:** `git diff --check` passed.
- **Graphify closeout:** final AEC/parent hashes, all-root readiness, focused query and source checks are recorded in the [GSFI-08 verification entry](../VERIFICATION_RECORD.md#gsfi-08-graphify-storage-breakdown-and-rollback-retention-2026-12-31).

## Boundary

No snapshot, quarantine, staging, or user-owned data was deleted. No provider was called, no new component was introduced, and no commit, push, merge, schedule installation, or Hosted CI run occurred. This update is listed in the [architecture index](INDEX.md), with current-state rules in [ARCHITECTURE.md](../../ARCHITECTURE.md).

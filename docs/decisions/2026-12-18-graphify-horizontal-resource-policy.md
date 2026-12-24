# Graphify horizontal root and resource policy

**Status:** Accepted and implemented for Task 12.1–12.6 on the verified Linux host. Task 12.6 adds the writable portable parent Graphify index, AEC-only first-install bootstrap, and sequential synchronization of explicitly registered shards. Native macOS/Windows activation remains unverified. This decision does not authorize arbitrary project discovery.

## Intent checkpoint

- **Outcome:** connect explicitly selected project Graphify shards through a compact parent index while keeping reads bounded and storage predictable.
- **Scope:** define root identity and lifecycle, storage quotas, latency targets, and focused tests for Task 12.2–12.6. The initial baseline used the selected AEC graph and generated synthetic code; a later task registered a separate user-selected project shard.
- **Boundaries:** no arbitrary home/workspace crawl, no other real project roots, no paid API or remote extraction, no watcher, and no deletion of existing graph/cache snapshots.
- **Acceptance:** repeatable baseline commands, a root-state decision table, measured numeric targets, and a test matrix for the dependent implementation gates.

## Writable parent store and project membership (Task 12.6 requirement)

The external per-user Graphify store is AEC's writable data plane. Its writeability is independent from the selected AEC/project source tree: a source tree classified read-only must not be modified, but an authorized Graphify refresh may still stage, publish, and retain its graph under the external user-data root. Never fall back to a `graphify-out/` directory inside a read-only or otherwise selected project.

Use portable defaults (`XDG_DATA_HOME` on Linux when set, `%LOCALAPPDATA%` on Windows, and `~/Library/Application Support` on macOS), with the existing explicit environment override taking precedence. First `aec setup` must establish/verify writable parent storage and propagate this policy to installed client instructions. It may register the known AEC root, but must not scan or register arbitrary neighboring projects.

Every explicitly registered root must have a metadata membership edge to one compact parent Graphify index. This `contains_shard` relationship means only that the project is registered in the AEC ecosystem. It is not a code dependency or semantic relation. Source-level cross-shard links remain separate, are verified against both primary source files, carry freshness hashes, and retain their `EXTRACTED`, `INFERRED`, `AMBIGUOUS`, or `USER_VERIFIED` epistemic state. Parent membership and source-level connection must be reported separately.

`aec graph sync` will operate only on roots already in the parent registry, sequentially, and write all resulting graph state to external storage. It must report missing roots/shards, stale coverage, semantic documents pending, quota pauses, and unverified source-level links rather than hiding them or crawling for additional roots.

## Baseline and measurement method

Environment: Pop!_OS 26.04 LTS, Linux x86_64, Python 3.14.4, Graphify 0.9.126. The AEC graph at measurement time had 1,167 nodes and 2,845 edges.

Run each size command separately so GNU `du` does not suppress a parent directory when a nested directory is also an argument:

```bash
du -sB1 ${AEC_GRAPH_HOME}/6931ddd7c90872592882a1adec27a559f7505cfba7b5f96e6cf975e16da2553e
du -sB1 ${AEC_GRAPH_HOME}/6931ddd7c90872592882a1adec27a559f7505cfba7b5f96e6cf975e16da2553e/graphify-out
du -sB1 ${AEC_GRAPH_HOME}/6931ddd7c90872592882a1adec27a559f7505cfba7b5f96e6cf975e16da2553e/graphify-out/cache
df -B1 ${AEC_GRAPH_HOME}
```

Measured allocated bytes: the complete per-project Graphify workspace was **511,315,968 B**; live `graphify-out` was **63,844,352 B**; its cache was **30,240,768 B** and is already included in the live output; available filesystem space was **109,908,582,400 B**. The cache must not be added a second time. Ten retained sibling snapshot directories account for **447,471,616 B**; the live output contains the six-file `2026-12-18` rollback bundle. No snapshot was deleted.

The earlier **447,471,616 B** value was the parent portion without its nested `graphify-out`: the prior command supplied both parent and child paths to one `du` invocation, so GNU `du` suppressed the parent total. Adding the separately measured live output reproduces the full total exactly: 447,471,616 + 63,844,352 = 511,315,968 B. The discrepancy is therefore a measurement-method issue, not unexplained storage growth.

Five `graphify query` runs used the same command below against the existing 1,167-node graph. Each exited 0. Wall times were **1,118.2, 720.8, 697.6, 882.5, and 732.4 ms**; median **732.4 ms**, maximum **1,118.2 ms**. This five-sample baseline is not itself a statistically reliable p95.

```bash
graphify query "Task 12 parent resource limits and per-root active shard registration" \
  --graph ${AEC_GRAPH_HOME}/6931ddd7c90872592882a1adec27a559f7505cfba7b5f96e6cf975e16da2553e/graphify-out/graph.json \
  --budget 600 --depth 1
```

Graphify indexing was measured only on a task-owned synthetic code fixture: 24 Python modules, one class with ten methods and ten top-level functions per module, 528 nodes, and 792 edges. The corpus had no documents, so semantic extraction was skipped. `GEMINI_API_KEY` and `GOOGLE_API_KEY` were removed from the subprocess environment. The fixture and generated graph lived under a temporary directory and were removed at process exit.

Commands used on the fixture:

```bash
graphify extract "$SYNTHETIC_ROOT" --code-only --no-cluster
graphify update "$SYNTHETIC_ROOT" --no-cluster
```

Two initial extractions took **1,000.9 ms** and **1,080.6 ms**. Two unchanged updates took **696.1 ms** and **806.1 ms**. One update after changing one of the 24 source files took **1,079.2 ms**. These are small-fixture measurements, not claims about large real project corpora. No AEC update was run because its six already-pending code inputs must remain untouched.

## Root selection and lifecycle

AEC receives the current task root from the active CLI/IDE workspace or an explicit CLI path. That selected root may use its own Graphify shard for the current task; it does not become a persistent cross-project registration implicitly. Cross-project lateral routing and persistent indexing require an explicit registration of that exact root. AEC never discovers project roots by crawling a home directory, workspace parent, or recent-project list.

The canonical identity is SHA-256 of the strictly resolved, normalized root path, matching the current external Graphify project-key layout. Refreshes preserve the key. Moving a project changes the canonical path; migration/rebinding must be explicit and validated before the existing project ID is retained. An explicitly supplied root symlink resolves to its canonical target for identity. During indexing, a nested symlink that resolves outside the registered canonical root is excluded and reported; it is never followed into another root.

| Root state or request | Required behavior |
|---|---|
| Current task-selected, not registered | Query only its own selected graph if available. Do not add it to persistent lateral routing or index it without an explicit index/register action. |
| Explicitly registered and present | Resolve the canonical root and use its mapped shard. The parent may route to it only when relevant. |
| Unregistered neighboring root | Reject lateral routing and indexing. Do not search for it or silently register it. |
| Missing registered root or shard | Report `MISSING`/`STALE`, retain metadata, and do not substitute another graph. Repair/rebind requires an explicit action. |
| Explicit root symlink alias | Resolve to the same canonical ID after explicit registration; aliases cannot create duplicate shards. |
| Nested symlink escaping the canonical root | Exclude and report the path; do not read or index its target. |
| Sensitive file or path | Exclude using Graphify detection plus project exclusions; report only the safe path/count metadata required to explain the skip. Do not send its contents to any API. |
| Explicit unregister/remove | Stop refresh and lateral routing, retain a tombstone and all graph/cache/snapshot bytes. Purging is a separate action after regeneration is verified. |

Root registration records identity and requested active state; it does not itself crawl or index the root. A later explicit Graphify-native index/update operation is scoped to that registered root. Queries remain parent-first and only open the selected shard plus relevant registered siblings. Source files and tests remain authoritative over graph edges.

## Resource limits and retention

All Graphify-owned files count: parent registry/index, active graph, manifest, cache, rollback snapshots, and task-owned temporary views. For quota enforcement, use allocated filesystem bytes where the platform exposes them; otherwise count logical file bytes and report the accounting limitation. Temporary views are included before creation in the projected-write check.

- Per-root hard limit: **2 GiB**, or the full aggregate limit if the filesystem-derived aggregate is smaller.
- Aggregate hard limit: **min(8 GiB, 5% of filesystem capacity)**. It is **8 GiB** on the measured 226,695,278,592 B filesystem.
- Warning threshold: **75%** of either applicable limit, before beginning a write.
- Free-space reserve: preserve **min(10 GiB, max(1 GiB, 5% of filesystem capacity))** after a projected write. It is **10 GiB** on the measured filesystem.
- Hard pause: refuse before writing if projected usage exceeds a per-root/aggregate limit or would cross the free-space reserve. Publish replacement graphs atomically so a failed update leaves the current graph usable.
- Retention: keep the current graph and one checksum-verified rollback. Count and preserve legacy snapshots until each is individually verified as regenerable; never prune them automatically to make quota room. If legacy data blocks a write, report the measured overage and require a separately reviewed cleanup.

At the Task 12.4 baseline, the complete AEC workspace used about **487.6 MiB** of the then-selected 1 GiB per-root limit, below its **768 MiB** warning level. That is a historical measurement. The 8 GiB aggregate warning begins at **6 GiB**.

### Task 13.2 measured storage re-evaluation (2026-12-18)

- The AEC external store uses **1,035,456,512 B** allocated. `du -sB1` agrees exactly. The active Graphify output uses **77,103,104 B**. The six rollback snapshots use **434,520,064 B**, the quarantined externally changed output uses **76,361,728 B**, and nine task-candidate/recovery directories use **447,467,520 B**. These retained artifacts explain the current size; none was removed.
- All six rollback snapshots pass their recorded file checksums. The two snapshots with the same graph hash are not identical artifacts because their `manifest.json` files differ. Only the snapshot matching the last trusted registry hash is selected for recovery. The other verified historical snapshots remain because their exact graph state has not been proven regenerable. Eight task candidates contain graph outputs whose hashes are unique among the active graph and retained snapshots. One candidate and the separate recovered-in-repository archive have no `graph.json`. The quarantine is explicitly non-restorable. These items remain preserved pending stronger regeneration evidence.
- The measured pre-stage projection is **96,509,952 B**. Current use plus this projection is **1,131,966,464 B**, or **52.71%** of the revised per-root ceiling. The 2 GiB ceiling leaves about **968 MiB** after that projected write before the hard pause and places the 75% warning at **1.5 GiB**. The previous 1 GiB ceiling could not admit the same stage projection with the existing preserved artifacts.
- Aggregate use is **1,064,452,096 B** of **8 GiB**. Filesystem availability is about **105.0 GB**, above the **10 GiB** reserve. The aggregate cap and reserve remain unchanged.
- No graph source root was used as a storage fallback. Resolution remains `AEC_GRAPH_HOME`, then `XDG_DATA_HOME`, then the platform user-data directory. Path precedence and Linux/macOS/Windows defaults are covered by focused tests.

## Latency targets

These are acceptance targets for Task 12.5, not claims that the new horizontal implementation already meets them:

- Single selected-shard query: **p95 ≤ 1.5 s** for a focused depth-1, 600-token query on a graph up to the measured 1,167-node/2,845-edge baseline. The observed five-run maximum was 1.118 s.
- Parent plus up to three relevant sibling shards: **p95 ≤ 6.5 s** end to end for the same per-shard query budget. This provisional target is derived from four 1.5 s shard queries plus 0.5 s routing/verification overhead; Task 12.5 must measure and revise it if the evidence disagrees.
- Initial code-only index: **≤ 1.5 s** for the 24-file/528-node synthetic fixture; measured runs were 1.001–1.081 s.
- Unchanged incremental update: **≤ 1.25 s** on that fixture; measured runs were 0.696–0.806 s.
- One-source incremental update: **≤ 1.5 s** on that fixture; measured run was 1.079 s.

Task 12.5 will benchmark distributions across representative synthetic root counts and corpus sizes, record environment and corpus dimensions, and report p95 only with enough repeated samples. The five-query baseline alone does not establish p95.

## Required regression cases for the dependent gates

**12.2 — registry and stable shard identity:** explicit registration only; same canonical root through path aliases maps to one identity; unregistered and missing roots are rejected or represented unavailable; symlink escape is not opened; sensitive files are skipped; node references survive refresh; edge provenance schema validates; fixture reads remain confined to registered roots.

**12.3 — parent-first routing and incremental refresh:** an instrumented query proves the parent is opened first; only relevant siblings are read; depth/token budgets bound expansion; missing/stale/partial coverage is surfaced; bad candidate edges fail source verification; extracted/inferred/ambiguous labels and source locations remain intact; unchanged sources are not re-extracted; unrelated pending sources remain unstamped.

**12.4 — quotas, rollback, and temporary views:** warning at 75%; projected limit/reserve breach pauses before writes; injected failure preserves the current graph; rollback checksum is verified before restore; unverified legacy snapshots and unrelated roots remain untouched; temporary views are removed on success and failure; accounting reconciles to filesystem measurements within a documented platform tolerance.

## Task 12.4 verification

- **PASS:** storage usage counts allocated filesystem blocks on Linux (logical file bytes where allocated-block reporting is unavailable), includes active output, cache, snapshots, staging, parent metadata, and temporary views, and reports per-root/aggregate limits plus the free-space reserve. The warning threshold is 75%; per-root, aggregate, and filesystem-reserve refusals happen before creating staged or temporary output.
- **PASS:** native Graphify refresh runs in a task-owned staging directory with semantic API credentials removed. A failed update preserves the active graph; successful publication records a checksum-verified rollback. Restore verifies all file hashes before replacing the current graph. Explicitly selected pending sources are temporarily stamped only in the staged manifest so native detection skips them, then their original unstamped rows are restored before publication. Tests verify a pending source node survives with a blank AST stamp, along with legacy snapshot bytes and an unrelated registered shard.
- **PASS:** task-owned temporary views are quota-checked before creation, include Graphify source graph hashes and original node references, and are removed on successful use and injected merge failure. Native Graphify 0.9.126 `merge-graphs` on two temporary code-only shards preserved all four original node references; the temporary directory was removed after query.
- **Focused verification:** the AEC test runner passed 45 `tests.test_graphify_registry` tests (AEC run `a0663d205a9845c7ac1ac33da25e4e30`), with cleanup complete. Allocated-byte reconciliation against Linux `du` passed within 1 MiB. No non-AEC project root was indexed or modified in this task.
- **Graphify synchronization:** Native detection covered 70 files, with 17 changed inputs (11 code, 6 documents), 0 deletions, and ten out-of-root symlinks skipped without following targets. Native code refresh extracted two changed sources and reported no topology change. A staged local Markdown extraction updated the six changed indexed documents without a semantic/API call, preserving existing node IDs. Six semantic document stamps remain pending and Graphify's `needs_update` marker remains present. Eight unrelated/pending code inputs stayed preserved. At this task boundary the parent registry contained only AEC; an external project shard remained separate and unregistered, and its checkout was not scanned or modified.
- **Preservation:** no snapshot, cache, or unrelated root data was deleted. Full integrated acceptance and performance measurements remain for Task 12.5.

## Task 12.1 verification

- **PASS:** separate `du -sB1` and `df -B1` commands reproduce the reported workspace, output, cache, and free-space readings. The cache is explicitly treated as a subset of the output total.
- **PASS:** five focused current-graph queries and synthetic initial/no-op/single-source updates completed with exit 0. Synthetic artifacts were temporary and removed.
- **PASS:** the root-state table covers current, registered, unregistered, missing, removed, symlink, sensitive, and explicitly unregistered cases.
- **PASS:** each numeric threshold is tied to measured data or labeled as a provisional derived target for the 12.5 benchmark.
- **PASS:** a bounded worker reviewed the Graphify findings and proposed the downstream tests; the coordinator reconciled the review with the primary plan and this ADR. The worker's effective model/effort was not exposed.
- **Not applicable:** no production code changed in 12.1, so no product unit-test suite was run. Focused verification is baseline reproduction and the decision/test-matrix review above.

## Task 12.5 integrated acceptance and benchmarks

- **Focused tests — PASS:** `python3 scripts/aec test run --timeout 300 -- python3 -B -m unittest -v tests.test_graphify_registry` passed **46/46** tests, exit 0, cleanup complete; AEC run `0f54a529ddc24bf788721d1e1b1c6a32`. The new exact no-op regression performs two identical refreshes and verifies no rollback snapshot, unchanged active graph bytes, unchanged allocated storage, and staging cleanup.
- **Index timings:** Linux x86_64 / Pop!_OS 26.04 / Python 3.14.4 / Graphify 0.9.126. Five-run medians for the 24-file / 528-node / 504-edge fixture were **1,211.6 ms initial**, **921.7 ms unchanged**, and **1,446.5 ms one-file update**. For the 64-file / 1,408-node / 1,344-edge fixture, medians were **1,845.5 / 871.6 / 1,940.6 ms**. Separate Graphify-output storage measurements were **516,896 B** for each 24-file shard and **1,339,392 B** for a 64-file shard. An eight-shard 24-file registry occupied **4,177,008 B** allocated total.
- **Parent-first query timings:** synthetic roots each had 24 code files. Twenty-run nearest-rank p95 was **517.3 ms** for 1 root, **2,496.8 ms** for 4 roots (parent + 3 siblings), and **2,599.2 ms** for 8 registered roots. The 8-root case queried the parent plus the four-sibling fanout cap and correctly returned `PARTIAL` with three additional links skipped. The 2-root median was **989.3 ms** over 10 runs; no p95 is claimed. Ten temporary-view runs for 4 roots had a **1,819.5 ms** median (range 1,765.5–1,849.6 ms); zero views leaked. No semantic API was called.
- **Storage:** live external AEC project use is **732,344,320 B**; aggregate store use is **759,406,592 B**; available filesystem space is **105,495,158,784 B**. This remains below the 1 GiB per-root and 8 GiB aggregate limits. Existing snapshots and caches were preserved.
- **External shard registration:** A separately selected external project shard was registered by the user and refreshed without editing its source checkout. Its project identity, root path, graph size, and corpus metrics are omitted from this public note. The parent used membership-only edges with **0 source-level cross-shard links**; no semantic edge was invented. AEC remained `PARTIAL` at that point because six semantic document stamps were pending. No external semantic API was used.
- **Task 12.6 closeout:** The writable portable parent Graphify index, AEC-only setup bootstrap, and sequential sync over explicitly registered roots passed on Linux. The parent lists registered roots with membership-only edges. AEC has incremental code refresh but remained `PARTIAL` at that task boundary because six semantic document stamps were pending. No semantic API was used. The full AEC runner passed 343/343 tests (run `588ba00b43f946e594e21d7d6e09f54d`). Native macOS/Windows activation remains deferred.

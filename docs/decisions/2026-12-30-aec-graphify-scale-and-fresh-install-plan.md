# AEC Graphify scale and fresh-install plan

- **Status:** `LOCAL ACCEPTANCE COMPLETE`; GSFI-00 through GSFI-09 are `VERIFIED/PASS`. Native macOS/Windows and Hosted CI for this uncommitted candidate remain `NOT RUN` and are recorded as release-scope limits, not pending GSFI tasks.
- **Date:** 2026-12-30
- **Parent track:** GFAR-00 through GFAR-07, verified locally.
- **Owner:** AEC coordinator.
- **Rights:** `NO_NEW_COMPONENTS`. The Graphify CLI and third-party skills remain external to AEC.
- **Task state:** GSFI-00 (`atm_282821267cf84419`), GSFI-01 (`atm_dbb23bdcf3c2443e`), GSFI-02 (`atm_332c271adf9e43aa`), GSFI-03 (`atm_e5301db6d0ea4e80`), GSFI-04 (`atm_70a85a453be342d1`), GSFI-05 (`atm_cdd3b154fb194802`), GSFI-06 (`atm_6ffc1f36da424988`), GSFI-07 (`atm_5160d933b38a48df`), GSFI-08 (`atm_7fec3b91a38b44cb`), and GSFI-09 (`atm_4d67909e962449a2`, store revision 107) are `VERIFIED/PASS` in the task store. Final task-store revision and closeout evidence are recorded in the verification record. The previous fixed 5,000-token target is superseded by the user's latest clarification.

## Goal

Make fresh AEC installs, upgrades, individual project tasks, and explicit multi-root synchronization remain predictable when users have many large projects. Keep per-task graph work scoped to the selected project, keep each project shard independent, keep the parent graph compact, preserve existing data on failures, and make every limit visible. Project discovery stays explicit; AEC must not crawl a home or workspace tree to find roots.

## Baseline observed before GSFI-00

- Graphify CLI `0.9.126` is installed. AEC's current graph and all four registered roots are `READY/CURRENT`; parent is `CURRENT`. Current host allocation is **1,939,546,112 / 8,589,934,592 bytes**. AEC uses **1,200,762,880 / 2,147,483,648 bytes**. This is a four-root snapshot, not a scale guarantee.
- AEC first setup registers AEC only. Project roots are explicit registry entries; each has a separate external shard. Parent edges record membership only. All-root sync is sequential and scheduled sync is opt-in. Prompt-time repair is scoped to one selected root.
- Local rebuild already has bounds: 10,000 sources, 256 MiB aggregate source bytes, 32 MiB per source, 64 semantic documents, and 4 MiB per semantic document. Exceeding a bound must remain visible; it must never silently publish incomplete coverage.
- **Baseline retry inefficiency before GSFI-00:** `scripts/graphify_registry.py` had a 20,000 internal safety ceiling and three retries after the initial query. Recovery replayed the same question and seeds, lowered depth only when the original depth was above one, and then doubled the budget (or added 600). A recorded query grew from 1,600 to 3,200, 6,400, and 12,800 without changing the information sought.
- **Confirmed default override:** `query_parent_first()` currently defaults its `budget` parameter to 10,000, and `_query_shard()` always passes `--budget` to the native CLI. AEC therefore overrides Graphify's own default on its normal path. GSFI-00 must let the initial selected-root query use the Graphify default instead of making users or AEC set a routine output cap.
- **Confirmed native-default behavior:** Graphify CLI `0.9.126`, queried without a manually supplied `--budget`, used its default output budget of about 2,000 for a depth-1 `recommend_skills()` seed. That high-degree seed found 51 nodes and was truncated; Graphify suggested only a small increase to 2,012. This is evidence to improve seed choice and traversal shape first, not to impose a fixed 5,000 cap or reflexively double the budget.
- **User clarification:** the earlier fixed 5,000 hard cap is no longer a requirement. Do not make users set a maximum or add a bespoke 5,000-token cap to Graphify. Start with Graphify's native default, optimize query scope, and spend no more than three retries after the initial query. Keep AEC's existing internal safety ceiling as a guard unless measurements and tests justify changing it; it is not a target budget.
- **Confirmed Graphify output behavior:** prior measurements show a high-degree seed can return a large neighborhood and Graphify's requested budget is not a strict serialized-output ceiling. A narrower `_query_graphify_before_routing()` seed returned 12 nodes, and a specific routing-test seed returned 3 nodes. Seed degree and breadth matter; a single seed is not automatically safe.
- `sync_registered_graphs()` processes registered roots sequentially by project ID, with a 30-minute root limit and two-hour sweep limit. Fair progress under repeatedly slow/changed roots is not yet proven at scale.

### Ranked diagnosis hypotheses

1. **Confirmed:** retries repeat the same question and seed set while increasing budget, so they may pay for the same broad neighborhood repeatedly instead of extracting new evidence.
2. **Confirmed:** a central/high-degree seed such as `recommend_skills()` is expensive even at depth 1; the native default query was truncated at 51 nodes. Seed precision and degree are the first optimization levers.
3. **Confirmed:** Graphify's requested budget is not a strict serialized-output ceiling because connected edges can enlarge the answer. The acceptance path must inspect actual truncation/coverage and retain source verification.
4. **GSFI-00 decision:** retain Graphify's native default and do not grow a caller-supplied budget automatically. Move broad traversal to depth 1 on retry 1; later retries skip file nodes and select an unused symbol from the initial seed's source file, qualified as `path::symbol`. Stop early when no unused same-file symbol is visible. This avoids broad file-node hops and cross-file label ambiguity without rereading a large graph shard.
5. **To measure:** project count should mainly affect registry/sync work, while a prompt query should scale with the selected shard and task neighborhood. Synthetic many-root tests must prove that separation.

The debugging loop is based on the task-scoped Matt Pocock diagnosing-bugs skill: reproduce the exact symptom, minimize it, rank falsifiable hypotheses, measure before changing performance code, add a red regression at the real call seam, and rerun the original scenario after the fix. That third-party skill stays external and is not copied into AEC.

## Skill routing findings and GSFI-01 result

- **Matt Pocock leads root-cause work.** English and Indonesian prompts about repeated failures, Graphify retry failures, and unclear causes now route `mattpocock-diagnosing-bugs` first. The skill remains in the external third-party store and its MIT provenance is preserved.
- **Ponytail leads minimal code changes.** Minimal complete code fixes boost Ponytail only when implementation intent is present. The implementation skill follows it, then QA. Unrelated architecture/design prompts keep their architecture skill first. The aliases “Matt Pocock” and “Pony Tail” resolve as explicit names.
- **Skill-miss language is covered.** “Why did the skill never come out?” and “Kenapa skill itu tidak pernah muncul?” route `diagnosing-superpowers`. A Linux network diagnostic with “jangan ubah kode” routes Linux diagnostics without a false implementation recommendation.
- **The live catalog has complete explicit mapping.** The active catalog reports 38 available skills, 38 explicit trigger mappings, zero metadata-only fallbacks, and no available skill without a rule. `linkedin-profile-editor` now has a dedicated English/Indonesian rule. Its live rights state remains `not_reviewed_by_aec`, so this routing change did not open or copy its skill body. Two other rule targets—`reverse-engineer-anything` and `ui-ux-pro-max`—are not installed; AEC reports them as unavailable and does not install or substitute them.
- **QA is a required task-close gate.** A closeout prompt routes `aec-quality-assurance` without requiring the literal “QA” phrase. The task store independently rejects `VERIFIED` unless acceptance criteria, `test_result=PASS`, and an evidence reference are present. The coordinator must still run and validate the checks, refresh affected Graphify sources, and source-check the focused query; a recommendation or evidence string alone is not proof of a test run.
- **Routing is guidance, not client activation.** Route tests prove AEC's local recommendation behavior. They do not prove that a fresh CLI or IDE session loaded or activated the skill. Third-party skill bodies remain external and were not copied into AEC.
- **Coverage:** GSFI-01 tests every route-rule name with English positive and negative cases, Indonesian positive and negative cases, and an unrelated negative control. Additional phase tests cover root-cause lead, minimal-change lead, task-close QA, aliases, and negated code intent.

## Hard design constraints

1. **Use native defaults:** normal initial queries and retries omit `--budget` so Graphify chooses its own default. Do not ask the user to set a maximum or add a fixed 5,000-token cap. An explicit caller budget is passed through unchanged and never increased automatically.
2. **Optimize query shape first:** use one high-precision task seed when available and depth 1 for broad seeds. If output is incomplete, skip file nodes and select an unused symbol from the initial seed's source file. Pass it as `path::symbol` so Graphify can disambiguate it without loading the graph file.
3. **Make every retry earn its cost:** allow at most three retries after the initial call. Do not repeat an identical question/seed/depth/budget tuple. Retry 1 reduces a broad traversal to depth 1, or uses an unused same-file symbol when already at depth 1. Later retries take different same-file symbols from the latest incomplete output. Stop early when no unused relevant same-file symbol is available.
4. **Diagnose on exhaustion:** after retry 3 or an early no-new-seed stop, inspect the query, seed history, graph coverage, and last result. Record the observed failure class and mark the root cause unconfirmed until verified. Keep grounding `PARTIAL/BLOCKED` when coverage is incomplete.
5. **Per-task isolation:** a prompt checks the resolved selected root only. It must not run all-root sync or query every project. Graphify readiness is not inferred from a sibling.
6. **Explicit onboarding:** setup checks the installed Graphify CLI and writable external graph storage, registers AEC only, and never installs Graphify/skills or scans directories. A later batch-registration feature may accept a user-supplied list of explicit roots with preview, canonicalization, and per-root outcomes.
7. **Independent graph storage:** each root keeps a stable external shard. Parent graph contains membership only. Cross-shard semantic links require separately verified provenance and are excluded from scale optimizations unless explicitly requested.
8. **Bounded work and honest state:** keep the existing per-root and sweep deadlines, source/document limits, and external storage quotas until measurements justify a change. Do not mark a partial sweep or incomplete source set `READY`.
9. **Safe concurrency:** read-only queries may be benchmarked across distinct roots, but writers for the same root remain serialized. Refresh concurrency must be bounded by measured CPU, memory, disk, and aggregate quota. Scheduler remains disabled unless the user explicitly installs it.
10. **Rights and privacy:** no Graphify provider/API call by default; no third-party skill payload in AEC; route metadata is advice only and only relevant skill bodies are opened.

## Target flow

```mermaid
flowchart TD
    INSTALL[Fresh install or upgrade] --> CLI{Graphify CLI available and compatible?}
    CLI -->|no| STOP[Stop at BLOCKED; report install action; no auto-install]
    CLI -->|yes| STORE{External graph store writable and reserve safe?}
    STORE -->|no| SPACE[Report path, permission, or capacity cause; never write in source tree]
    STORE -->|yes| AEC[Initialize or validate AEC shard; register AEC only]
    AEC --> PARENT[Reconcile compact membership parent]
    PARENT --> ROOTS{User supplied explicit project roots?}
    ROOTS -->|no| WAIT[Do not crawl; keep AEC ready]
    ROOTS -->|yes| PREVIEW[Canonicalize, deduplicate, validate, and preview roots]
    PREVIEW --> REGISTER[Register valid roots with per-root outcomes]
    REGISTER --> QUEUE[Bounded per-root queue; independent external shards]
    QUEUE --> LOCK{Same-root writer active?}
    LOCK -->|yes| WAITLOCK[Wait or report BUSY; do not start a second writer]
    LOCK -->|no| DELTA[Detect current, changed, missing, and unsupported inputs]
    WAITLOCK --> DELTA
    DELTA -->|current| VERIFY[Verify coverage and freshness]
    DELTA -->|changed or missing| BUILD[Bounded provider-free incremental build or isolated rebuild]
    BUILD --> CHECK{Manifest, coverage, storage, and source hashes pass?}
    CHECK -->|no| KEEP[Preserve last known-good graph; record exact blocker]
    CHECK -->|yes| PUBLISH[Atomically publish shard]
    PUBLISH --> PARENT
    VERIFY --> PARENT
    KEEP --> PARENT

    TASK[User task] --> SELECT[Resolve exactly one registered project root]
    SELECT --> TASKREADY{Selected shard and parent current?}
    TASKREADY -->|repairable| REPAIR[One scoped local repair, then recheck]
    TASKREADY -->|not ready| BLOCK[Keep task blocked or partial with cause]
    TASKREADY -->|yes| QUERYPLAN[Choose one precise task seed; use Graphify default budget]
    REPAIR --> QUERYPLAN
    QUERYPLAN --> QUERY[Query selected root; depth 1 for broad/high-degree seeds]
    QUERY --> COMPLETE{Useful, complete, current, and grounded?}
    COMPLETE -->|no| RETRYPLAN[Skip file nodes; select unused symbols from the initial seed source]
    RETRYPLAN --> RETRY{Can depth narrow or a qualified same-file symbol add evidence; retries under three?}
    RETRY -->|yes| QUERYPLAN
    RETRY -->|no| DIAG[Stop retries; diagnose cause; keep PARTIAL/BLOCKED]
    COMPLETE -->|yes| SOURCE[Verify graph findings against canonical project sources]
    SOURCE --> ROUTE[Route only relevant skill metadata; re-route by work phase]
    ROUTE --> PHASE{Which work phase applies?}
    PHASE -->|difficult root cause| DIAGLEAD[Matt Pocock leads diagnosis]
    PHASE -->|minimal implementation/review| MINIMALLEAD[Ponytail leads smallest complete change]
    PHASE -->|other relevant phase| OTHER[Use only applicable routed guidance]
    DIAGLEAD --> WORK[Complete this task's work]
    MINIMALLEAD --> WORK
    OTHER --> WORK
    WORK --> QAROUTE[Mandatory aec-quality-assurance route at every task close]
    QAROUTE --> QATEST[Run focused acceptance checks; repair failures and repeat QA]
    QATEST -->|pass| REFRESH[Refresh affected Graphify sources and run a focused query]
    QATEST -->|fail| WORK
    REFRESH --> QACURRENT{Graph and evidence current?}
    QACURRENT -->|no| DIAG
    QACURRENT -->|yes| CLOSE[Update task status and evidence; only then prepare successor]

    SYNC[Explicit sync or installed schedule] --> FAIR[Fair, bounded root queue; sequential by default]
    FAIR --> QUEUE
```

## Conditions and worst-case acceptance matrix

| Condition | Required behavior | Acceptance evidence |
|---|---|---|
| Graphify CLI missing, incompatible, or client skill absent | CLI is the prerequisite; skill is optional. Stop when the CLI is unusable. Never auto-install either component. | Clean-install and missing-tool fixtures prove no install subprocess starts and no project work is called grounded. |
| Fresh AEC install with no graph state | Validate external storage, create/register only AEC, then reconcile parent membership. | Repeated setup is idempotent; no project scan; Graphify output never appears under the AEC source root. |
| Existing install, legacy state, or interrupted migration | Preserve registry, graphs, snapshots, and explicit roots; migrate only after path/hash validation; quarantine ambiguous outputs. | Upgrade/rollback fixtures preserve known-good hashes and unknown files. |
| Many roots supplied at once | Accept only a user-supplied list; preview canonical paths and duplicate aliases; return a result for every root. Do not crawl home/workspace. | Synthetic 1/4/16/64-root registration tests cover duplicates, symlink aliases, missing/unmounted roots, and partial acceptance. |
| Large project or corpus exceeds current source/document bounds | Stop before unbounded staging. Show exact source/count/byte limit and path. Never silently omit a file or publish incomplete coverage. | Boundary tests at limit and limit+1; old graph remains available; status remains visible. |
| Graphify output is truncated, broad, or high-degree | Use the native default first. Refine depth or choose unused symbols from the initial seed's source file; skip file nodes and qualify retries as `path::symbol`. Keep any explicit budget unchanged. Stop early when no same-file candidate remains. Never reread the graph for seed translation or repeat an identical expensive query. | Reproduce the default truncation, former same-seed budget growth, file-node over-expansion, and cross-file ambiguous labels. Tests cover native default use, retry 1/2/3 seed progression, retry-two success, retry-three stop, no-seed early stop, explicit-budget preservation, and diagnostics. GSFI-02 also measures seed degree against output size; observed degree is evidence for that host snapshot, not a hard-coded universal cutoff. |
| Several projects are active at once | Per-task query remains on one selected root. Read-only query concurrency is bounded by measured limits; writers on one root remain serialized. | Concurrent prompt/sync tests prove no sibling-shard reads in the normal path and no same-root publication race. |
| Many large roots need a full sync | Sequential/bounded queue by default, per-root results retained, unfinished roots visible, and repeated runs make fair forward progress. | 16/64-root stress tests with slow, changed, and failing roots prove no starvation and respect the two-hour sweep deadline. |
| Disk space, per-root quota, aggregate quota, or free reserve is exceeded | Refuse before staging. Keep last-known-good data and all unknown snapshots; report measured/allowed bytes. | Low-space and quota fault injection proves zero graph writes and no deletion of user/unknown files. |
| Source changes mid-index, process crash, lock collision, or timeout | Do not publish a candidate with changing/incomplete inputs. Recover only owned stages and recheck after a lock owner exits. | Deterministic source-race, kill/restart, timeout, and two-writer tests preserve the active graph and report exact cause. |
| Semantic API credentials exist or skill text requests external processing | Local recovery strips provider credentials. No provider or source transfer without explicit user authorization. Third-party skills remain external. | Sentinel-credential tests prove no child process receives provider variables; manifest audit finds no skill payload copied into AEC. |
| OS paths, storage defaults, or schedule adapters differ | Keep the same external-store contract on Linux/macOS/Windows; distinguish mocked support from native evidence. | Native platform jobs or explicit `NOT RUN`; fresh setup/update tests for each supported runner. |

## Task breakdown and gates

All tasks are owned by the coordinator and run serially. Each task records dependencies, output, focused test, evidence, rights impact, and Graphify closeout before its successor is prepared.

| Task | Depends on | Output | Focused acceptance |
|---|---|---|---|
| **GSFI-00 — Optimize native-default Graphify queries and retries** | GFAR-07 | Remove the routine AEC 10,000 override. Let Graphify choose the native default for initial, hook, task-gate, selected-root, and bounded sibling queries. Keep explicit caller budgets unchanged across retries. Use depth reduction or unused source-local symbols qualified as `path::symbol`; rank by query-term relevance and observed edge count; skip broad file nodes and do not reread a large shard. Update runtime, caller paths, operational rules, README, architecture, Mermaid, and test evidence together. | Regressions prove default calls omit `--budget`, explicit budgets stay unchanged, retries use changed retrieval evidence, qualified same-source symbols avoid ambiguous/cross-file retries, query relevance outranks an unrelated low-degree symbol, lower-degree candidates outrank broad ones, no identical costly call occurs, retry 2 can resolve, retry 3 stops with a diagnostic, no-new-seed stops early, and hook/task callers do not add an outer retry. Run mandatory task-close QA. |
| **GSFI-01 — Route all skills by phase and require QA at every task close** | GSFI-00 | Add bilingual trigger and negative coverage for every registered skill. Matt leads diagnosis; Ponytail leads minimal-change implementation/review; QA is routed and run before every task can be marked VERIFIED. Fix explicit skill aliases and explain why a skill did not surface. Keep all third-party bodies external. | Positive/negative matrix covers the full available catalog, rights metadata, explicit unavailable requests, bilingual names, adjacent prompts, and no false coactivation. Source and live CLI evidence show Matt leads unclear-root-cause retry diagnosis; Ponytail leads smallest-complete-change coding; QA leads task close without the user typing “QA”. The task store requires acceptance criteria, passing test evidence, and an evidence reference before VERIFIED. Recommendations do not claim client activation. |
| **GSFI-02 — Measure the scale envelope and lock the baseline** | GSFI-01 | Reproducible benchmarks for 1/4/16/64 roots, unchanged/changed/large shards, selected-root queries, full sync, peak RSS, wall time, and allocated bytes. Define supported scale and targets from measured host capacity; do not invent limits. | Baseline commands reproduce; registered-root status and storage measurements are recorded; p50/p95 where sample count supports it; test fixtures are synthetic and do not index unrelated real projects. |
| **GSFI-03 — Harden fresh install and existing-state migration** | GSFI-02 | Idempotent setup/upgrade for CLI preflight, external storage, AEC-only registration, existing registry/snapshot migration, and read-only source trees. | Clean install, repeat install, interrupted update, missing CLI, incompatible CLI, external store unavailable, and existing state fixtures preserve hashes and never fall back under source roots. |
| **GSFI-04 — Add explicit, bounded many-root onboarding** | GSFI-03 | Previewable bulk registration from a user-provided root list, canonical deduplication, per-root admission results, and one compact membership entry per shard. The 64-root bound is per invocation, derived from the largest measured synthetic scale fixture, and does not cap the registry total. | 1/4/16/64-root fixtures cover duplicate paths, symlinks, missing roots, partial admission, and re-run idempotence; no implicit scanning or bulk build is triggered. |
| **GSFI-05 — Prove large-shard incremental indexing and isolation** | GSFI-04 | Reuse current Graphify detection/cache and exact coverage gates so work is proportional to changed sources; keep one external shard per project and the parent membership-only. | Native Graphify proves one changed file is re-extracted out of three; synthetic source-count/byte limits reject oversized local rebuilds before output creation; missing, stale, corrupt, unrelated-root, publish-race, and failure fixtures prove isolation and last-known-good preservation. Evidence: Graphify-registry 144/144, templates 34/34, docs 5/5, and final Graphify READY/CURRENT. |
| **GSFI-06 — Optimize every prompt-time Graphify and skill call** | GSFI-05 | Select one root, build one compact intent packet, start at the native Graphify default with high-precision seeds, and route only relevant skills in phase order. Matt and Ponytail remain the track leads; QA closes each task. | 1/4/16/64-root prompt tests prove query work does not scale with unrelated roots; retries add distinct evidence; repeated prompt context stays bounded; ambiguity, no seed, incomplete results, unavailable skills, and rights conditions return honest states. |
| **GSFI-07 — Make full sync fair, bounded, and non-duplicating** | GSFI-06 | Per-root queue/progress that is fair across runs; preserve sequential default; coalesce or refuse same-root writers; keep schedules opt-in. | Slow-first-root, repeated source churn, concurrent manual/scheduled sync, lock contention, and partial sweep tests prove later roots progress and every unattempted root is visible. |
| **GSFI-08 — Calibrate storage, quota, and snapshot retention for many roots** | GSFI-07 | Measured per-root/aggregate quotas and a disk reserve policy that account for active graph, stage, and rollback snapshots; retain safe deduplication and owner-only cleanup. | Peak-space tests at near quota stop before staging; recovery never removes unknown/user data; snapshot/rollback hash checks remain intact. |
| **GSFI-09 — Run the complete fault matrix and final acceptance** | GSFI-08 | Linux plus available native macOS/Windows evidence, final docs/Mermaid, support limits, status, test record, and a release-ready candidate report. | Full suite passes; 64-root stress fixture stays inside declared resource limits; all registered roots and parent are current; default-first query and three-retry efficiency invariants hold across every path; focused graph query is complete and source-verified; every task has QA closeout evidence; no pending sources. Hosted CI is reported only for the exact authorized candidate. |

## Completion rules

- The first implementation task is GSFI-00. Do not introduce a fixed query cap or auto-grow a caller budget. Prove Graphify-native defaults and a maximum of three distinct evidence-driven retries after the initial query; retries stay in the original seed source and use `path::symbol`, and recovery stops early when no unused same-file symbol exists. GSFI-01 then verifies all skill routes and mandatory QA closeout; later tasks remain unprepared until predecessors pass.
- If a query remains incomplete after retry 3, preserve its changed seed/query sequence, depth, graph hash, node/edge count, truncation/overflow evidence, and source locations; then diagnose instead of repeating the same query.
- A root that fails does not erase another root's result, but overall readiness cannot be `READY` if any registered root is blocked, unfinished, stale, or incomplete.
- QA is required for every task, not only the final task in the track. Do not mark an item `VERIFIED` or prepare its successor until focused checks pass, affected Graphify sources are current, the focused query is source-checked, and status evidence is recorded.
- No task is complete from a route recommendation, a plan, or a worker proposal. The coordinator runs the actual focused test and records its observed output.
- No commit, push, merge, third-party skill copy, model/provider change, external source write, snapshot deletion, or schedule installation is part of this plan.

## Evidence and current limits

- At the start of GSFI-00, Graphify CLI `0.9.126` was installed, all four registered roots and the parent were `READY/CURRENT`, and AEC used 1,200,762,880 bytes of its 2,147,483,648-byte per-root quota. This is a starting snapshot, not the final post-change state.
- The real `recommend_skills()` query used Graphify's native default, found 51 nodes, and was truncated. Its first recovery chose the broad `skill_router.py` file node. A later retry selected unqualified `main()`; Graphify exited 3 and reported four cross-file matches. A direct `scripts/skill_router.py::route_task()` query returned 16 nodes without truncation, confirming that source-qualified symbol seeds narrow the same task neighborhood.
- Focused Graphify registry QA passed **129/129** (AEC run `18955f96fdbc4de7b61192723ac41b41`). The added regression first failed on the old broad/ambiguous retry, then passed when recovery selected the qualified same-file symbol. Full local AEC QA passed **616/616** in **94.597 seconds** (AEC run `5a959015937f4aab94b86a857066e37d`, exit 0, cleanup complete).
- The final post-documentation Graphify hash, all-root readiness, exact focused query, source checks, and quota evidence are recorded in the [GSFI-00 verification entry](../VERIFICATION_RECORD.md). Hosted CI is `NOT RUN` for this uncommitted worktree; no commit, push, or merge occurred.
- GSFI-01 route evidence covers local recommendation behavior only; it does not prove a fresh CLI or IDE session activated any skill. Exact route and rights metadata are recorded in the GSFI-01 verification entry.
- **GSFI-01 local QA:** skill-router matrix passed **62/62** (AEC run `dd6391c40f1544f7819ce9864d32b38a`); task lifecycle suite passed **56/56** (run `eb65f20c157b4e5bad1668e3be47d1c9`); the final full suite passed **621/621** in **97.348 seconds** (run `eaff2373e233431f920fac340bf49d79`, exit 0, cleanup complete). Live `aec skill route` confirmed 38/38 installed skills have explicit mappings, zero metadata-only fallbacks, and the phase leads; two uninstalled route targets remain visible. Final post-documentation Graphify hash/query and source checks are in the [GSFI-01 verification entry](../VERIFICATION_RECORD.md). Hosted CI is `NOT RUN`; no commit, push, or merge occurred.
- **GSFI-06 verified:** skill-router **65/65**, prompt-hook **61/61**, and docs/templates **34/34** passed. Tests prove one selected-root depth-1 query across synthetic 1/4/16/64-root registries; explicit Matt lead routing; conditional frontend policy suppression with actual UI routing preserved; QA visibility at the five-skill and hook-context caps; and bounded, non-echoing context. Final Graphify is `READY/CURRENT` across 4/4 roots and parent with zero pending sources. Hashes, queries, storage, route probes, and source pointers are in the [GSFI-06 verification entry](../VERIFICATION_RECORD.md#gsfi-06-prompt-time-graphify-and-skill-routing-2026-12-31). Rights are `NO_NEW_COMPONENTS`; Hosted CI is `NOT RUN`; no commit, push, or merge occurred.
- **GSFI-07 verified:** registry and scheduler passed **156/156**, synthetic 16/64-root fairness passed, and docs/templates passed **34/34**. Its focused query verified bounded round-robin sync; full evidence is in the [GSFI-07 verification entry](../VERIFICATION_RECORD.md#gsfi-07-fair-bounded-full-sync-2026-12-31).
- **GSFI-08 verified:** Graphify-registry passed **150/150** and templates **34/34**. The selected-root storage report partitions allocated bytes, lists rollback ownership markers without checksum claims, and confirms `PRESERVE_ALL_NO_AUTOPRUNE`; hard pauses remain before staging. The final storage breakdown, Graphify hashes/query, and all-root readiness are in the [GSFI-08 verification entry](../VERIFICATION_RECORD.md#gsfi-08-graphify-storage-breakdown-and-rollback-retention-2026-12-31).
- **GSFI-09 verified/pass:** local full suite passed **652/652**, compileall passed, final docs/templates passed **34/34**, and the isolated 64-root benchmark passed all-root freshness and storage checks. The final AEC Graphify shard, parent, and all 4/4 roots are `READY/CURRENT` with zero pending sources; final focused queries are source-checked. Native macOS/Windows and Hosted CI remain `NOT RUN` for this uncommitted candidate, as recorded in the [GSFI-09 verification entry](../VERIFICATION_RECORD.md#gsfi-09-complete-graphify-fault-matrix-and-final-acceptance-2026-12-31).
- `GLOSSARY.md` is absent. The task-scoped Matt Pocock diagnosing-bugs skill was used and remains third-party material outside AEC. Rights impact for GSFI-00 is `NO_NEW_COMPONENTS`.

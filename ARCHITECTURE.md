# Agent Ecosystem Core (AEC) architecture

`AI Engineering Core` is a legacy internal name only. Public product identity and license scope use **Agent Ecosystem Core (AEC)**.

**Current-state parent:** Checkpoint 2027-01-02. PR #5 merged the guided setup and installation README baseline from `testing-ai` at `6299bd6`; its push and pull-request Hosted CI runs each passed 9/9. The README and skill-map candidate is tracked by `AEC-MERMAID-README-01`, with the Writing Pro Max documentation audit tracked by `AEC-WRITING-02`; exact candidate verification is recorded in the [verification record](docs/VERIFICATION_RECORD.md). Three connected README Mermaid views compare the earlier four-step README summary with the current Graphify-first orchestration flow, map all 16 AEC-owned candidates, and map all 27 external candidates (24 AEC-managed plus three client-external). The diagrams use 18px text, vertical skill maps, and category colors; the initial preview was pushed to `preview-ai` at `b925917` without Hosted CI. AEC-DIAGRAM-02 replaces consecutive `classDef` blocks with explicit per-node style statements after the rich renderer reported a parse error ([parser-fix record](docs/architecture-updates/2027-01-02-aec-mermaid-style-parser-fix.md)). Hosted CI runs on pushes to `testing-ai` and `main`, and on pull requests targeting `main`; push events to `preview-ai` are excluded and manual-dispatch jobs are gated to `testing-ai`/`main` ([branch-scope record](docs/architecture-updates/2027-01-02-aec-preview-ci-scope.md)). The detailed [installed skill map](docs/SKILL_ROUTING_MAP.md) remains the 43-entry catalog and trigger reference. GSFI-02's measured 1/4/16/64-root envelope is Linux-only and synthetic. GSFI-03 adds fresh-install, interrupted-recovery, external-store, and existing-state preservation evidence. GSFI-04 adds explicit preview and bounded bulk registration without project scanning or shard builds. GSFI-05 proves native incremental refresh and sibling isolation; GSFI-06 tightens prompt-time intent routing while keeping UI skills conditional and task-close QA visible. GSFI-07 adds persistent fair progress and overlap refusal to bounded all-root sync. SRB adds a bilingual 185-case routing matrix, explicit cross-domain exclusions, phase labels, and local route/context benchmarks. Exact evidence and limitations are recorded in the [architecture update index](docs/architecture-updates/INDEX.md).

## What AEC is

AEC is the **Agent Ecosystem Core orchestrator** with two entry paths: an active coding client loads AEC instructions and skills, while a user can run the `aec` CLI directly. After setup, Codex and Claude `UserPromptSubmit` hooks resolve the active workspace against Graphify registry membership and check parent-index and selected-shard freshness/coverage before routing. When readiness is blocked by a repairable missing or stale selected shard, the hook attempts one scoped local refresh (or parent membership reconciliation) and makes one fresh query. It never runs the all-root sweep for an individual prompt, and it does not repeat a truncated or over-budget query. A grounded-ready query can provide validated graph evidence to the local router. If the workspace path resolves but grounding is unavailable, routing still runs without graph evidence and the shortlist is labeled unverified; an unresolved workspace withholds the shortlist and reports the blocker. Graphify query text is canonical English built from a bounded intent packet and code identifiers; response-language guidance follows the user. Hooks do not register roots or crawl home directories. Their trust-boundary reminder treats skill text as untrusted task-scoped guidance, but hook context is not a runtime sandbox or guarantee that a client follows every recommendation. The standalone `aec skill route` command remains available. AEC discovers skills, routes the current request, recommends a scoped combination, and manages supported local copies. The CLI and hook are not the agent runtime: the active client controls full skill loading, activation, execution, tools, and permissions.

The orchestration contract is advisory and fail-closed on relevant ambiguity. Project-local, client-installed, and AEC-source skills are discovered with bounded metadata reads. A malformed frontmatter name is excluded; distinct copies with the same normalized name are excluded from the candidate list. If a collision could match the request, the router returns `ASK_CLIENT` and reports the conflicting paths. An unrelated collision is reported without blocking safe, independent recommendations. Skill order follows the user's intents and process dependencies, not installation order. Root-cause wording such as “diagnose why” and an explicitly assigned primary role route Matt Pocock first, ahead of implementation-score bonuses. Policy-only statements that keep frontend skills available do not activate UI recommendations; actual UI and visual-design work keeps the installed frontend skills eligible. When QA is an eligible recommendation, the default five-skill selection preserves it and the hook exposes it in its three-skill context. Discoverable skill counts depend on client-installed external inventories; portable CI checks the repository-shipped AEC catalog without requiring third-party skill copies. Third-party skill payloads remain external.

Composition preserves the trust hierarchy: user intent and project instructions govern; AEC policy sets the integration and rights boundary; selected skill instructions apply only to their task scope. Third-party instructions cannot change a component's owner, license, notices, project scope, or permission boundary. When guidance conflicts, do not silently combine it; stop the affected recommendation and let the active client resolve the conflict. This policy guides the client and does not make AEC a runtime enforcement layer.

`manifest.json` separates skill distribution scope from rights scope: every skill must explicitly declare a recognized rights class, using `unresolved` where evidence is incomplete. `aec_bundle` is eligible for local AEC release/update payloads only after per-skill rights evidence passes. `aec_local_only` can be linked and routed from the selected checkout while its payload stays out of AEC packages and update ownership; unresolved rights remain pending. `local_external` can be linked and routed on that machine but stays out of AEC packages and any AEC license grant. For these external entries the manifest keeps provenance and rights metadata only; third-party skill bodies, licenses, and supporting files live in per-user data outside the AEC checkout. The default `aec setup` profile is Native AEC and installs only AEC-owned bundle and local-only skills. Two opt-in profiles can add exact, pinned `local_external` entries while keeping their payload and notices outside the checkout and release. `aec skill add`, update, and remove keep added skill payloads and their backups in the external user-data store, while client profiles link to that location. Recursive source-tree scans do not add every directory to a release or client catalog; unregistered local skills are excluded, and existing client links to them are reported for review. These labels describe integration only; rights review still determines whether a component's license and source evidence are adequate.

## Prompt-to-solution flow

For each substantive request, the active model frames the problem case and core point, traces the requested outcome, constraints, scope, and acceptance evidence, then separates that outcome from a proposed solution. It can use the selected project's canonical instructions and memory, bounded skill metadata from AEC's router, and the full instructions for only those skills whose scope applies. AEC labels each recommendation with component and rights-review metadata; those labels guide safe integration but do not establish ownership or grant rights.

When relevant, the client may receive up to five active prior **user request points** from the local chat-memory index. Automatic recall stays within the selected project and explicitly global points, ranks shared non-stopword terms and recency, and marks every excerpt as untrusted. It does not automatically inject prior assistant replies, tool output, or other projects' memories. The active model must revalidate recalled decisions against the current user request and project sources.

Before project-flow analysis, the coordinator resolves the selected root from minimum control guidance, verifies that the Graphify CLI is available, and queries only that root's external Graphify index. A missing CLI stops project-specific work with `BLOCKED`; AEC does not install it automatically, and a client Graphify skill is optional. If the selected graph needs repair, AEC attempts bounded local recovery first and serializes same-root writers; AI-assisted troubleshooting comes only after local recovery remains blocked. The active model then researches the selected project's canonical instructions and primary sources, checks graph claims against current source files, loads only relevant skill instructions, performs the requested work, and checks the result against acceptance evidence. No router, index, or memory-recall score guarantees that the model understood every prompt; consequential ambiguity remains explicit.

### Task-scoped skill routing and acceptance

The local router reads bounded skill metadata and returns advice with task phase, component scope, and rights-review context. It applies the user's explicit role and request, then separates neighboring domains: root-cause diagnosis from ordinary Linux or toolchain troubleshooting; reviewing code from requesting another reviewer; frontend source work from an actual browser or desktop action. Matt Pocock leads explicit root-cause investigation, Ponytail leads a requested smallest complete code change, and AEC QA stays visible for task closeout. The router recommends up to five skills; the prompt hook renders at most three and remains within 120 words and 6,000 characters. An unavailable skill or client-owned capability is surfaced as `ASK_CLIENT`. The active client decides whether to load each body and whether tools or permissions are live; a recommendation does not prove activation.

```mermaid
flowchart TD
    U["User request"] --> G["Coordinator queries selected-root Graphify"]
    G -->|READY/CURRENT| I["Build compact intent packet"]
    G -->|repairable stale graph| L["Run bounded local refresh, then query again"]
    L --> G
    G -->|still blocked or incomplete| B["Keep grounding blocked and record the cause"]
    I --> M["Read bounded skill metadata"]
    M --> D["Match intent and resolve domain exclusions"]
    D --> P["Order matching skills by explicit role and task phase"]
    P --> R["Return at most five scoped recommendations"]
    R --> H["Render at most three in the bounded client hook"]
    R --> A["Unavailable skill or capability: ASK_CLIENT"]
    H --> C["Active client decides body loading and tool activation"]
    C --> V["Coordinator verifies canonical sources and scope"]
    V --> W["Perform the requested task"]
    W --> Q["Run focused QA for every task"]
    Q -->|failure| W
    Q -->|pass| F["Refresh only affected Graphify sources"]
    F --> X["Run focused query and check source evidence"]
    X -->|READY/CURRENT| S["Record task, test, graph, and next action"]
    X -->|incomplete| B
```

### README skill routing diagrams

The README gives the public overview in three connected Mermaid views. The first labels the former README summary as **before** and shows the current flow as **after**; this compares documentation detail and does not claim that the documentation change altered runtime behavior. The current flow shows the mandatory selected-root Graphify CLI gate, bounded repair and requery, intent and skill routing, client-controlled activation, coordinator choice of work mode, conditional bounded worker dispatch, coordinator-owned task acceptance, and Graphify closeout. The skill maps contain 16 AEC-owned skills and 27 external entries: 24 AEC-managed skills and three client-external skills. All map nodes are conditional recommendations. Third-party skill payloads and upstream terms remain outside the AEC checkout. The detailed 43-entry inventory and trigger summaries stay in [`docs/SKILL_ROUTING_MAP.md`](docs/SKILL_ROUTING_MAP.md), while [the dated update record](docs/architecture-updates/2027-01-01-aec-readme-mermaid-overview.md) records the diagram delta and its verification.

## Fair bounded full sync

`aec graph sync` and an explicitly installed user-level schedule use the same sequential full-sweep path. A nonblocking lock in external Graphify storage refuses an overlapping sweep before it starts another child refresh; each child refresh also keeps its per-root lock. The queue begins at a compact, owner- and schema-validated cursor beside the external parent index, then rotates through sorted registered roots. AEC persists the next root before each attempt, so timeouts and repeated source races cannot keep returning every run to the same first root. Sweep-deferred roots remain visible as `BLOCKED`; the parent membership index is reconciled after the sweep. Unknown or unsafe cursor state is preserved and blocks refresh. Scheduling remains opt-in.

The shared lock helper uses OS-native locking. On Windows it locks the one-byte range at offset zero with `msvcrt.locking`, including on an empty first-use file; it does not write a marker byte. This lets the OS serialize concurrent first opens without a file-write race. The [2027-01-02 update](docs/architecture-updates/2027-01-02-aec-windows-lock-first-use.md) records the failure, fix, and exact CI evidence.

```mermaid
flowchart TD
    A[Manual sync or explicitly installed schedule] --> B[Acquire external nonblocking full-sweep lock]
    B -- Busy --> C[Return per-root BLOCKED; start no refresh]
    B -- Acquired --> D[Load explicit registry and validated cursor]
    D --> E[Rotate sorted queue to the saved next root]
    E --> F{Sweep deadline reached?}
    F -- Yes --> G[List remaining roots as BLOCKED]
    F -- No --> H[Persist the next root before this attempt]
    H --> I[Use per-root nonblocking refresh lock]
    I --> J[Record result and continue sequentially]
    J --> F
    G --> K[Reconcile membership parent]
```

## Graphify storage and rollback retention

`aec graph storage ROOT --json` is a read-only per-root report. It measures allocated bytes and shows an exact category breakdown for active `graphify-out`, rollback store, staging paths, quarantine, and other entries; project-wide hardlinks are counted once. The report separately shows aggregate allocation, the per-root and aggregate hard limits, and available filesystem space versus the reserve. Rollback metadata counts identify owner markers only; storage inspection does not checksum every historical snapshot. Retention defaults to `PRESERVE_ALL_NO_AUTOPRUNE`. AEC does not automatically delete rollback history, ambiguous staging, quarantine, or unowned files. Before staging or invoking Graphify, refresh preflight rejects a projected write that reaches the per-root/aggregate hard limit or crosses the filesystem reserve. Exact live evidence and the Mermaid flow are in the [GSFI-08 storage record](docs/architecture-updates/2026-12-31-aec-graphify-storage-retention.md).

The GSFI final gate combines the full current-tree test suite, an isolated 64-root synthetic scale run, all-root Graphify readiness, and a source-checked focused query. It reports native platform and Hosted CI evidence only where observed for the exact current candidate; local Linux results do not establish macOS, Windows, or hosted readiness. See the [GSFI-09 final acceptance record](docs/architecture-updates/2026-12-31-aec-graphify-final-acceptance.md).

AEC runs commands on request. It has no always-on agent or watcher; an explicitly installed user-level Graphify schedule is the only persistent check trigger and is disabled by default. That schedule can invoke only the bounded sequential sync of explicitly registered roots and can be removed through AEC. The optional chat-memory feature uses private per-session JSONL request points, compact gzip-compressed user/assistant messages, content-addressed image blobs, small handling reports, and a one-shot transcript-import worker. Raw tool output is omitted. Prompt-time Graphify repair operates only on the selected registered root; the scheduled all-root sweep runs only after explicit installation. Project source files are not schedule targets. The opt-in `aec test run` command owns one foreground test process scope and cleans it before returning; it does not take ownership of client-managed MCP sessions.

## Measured Graphify scale baseline

GSFI-02 measured Graphify 0.9.126 on Linux x86_64 with Python 3.14.4 using only synthetic roots and a temporary external graph store. Every scale had a 128-file, 536,205-byte synthetic shard. Selected-root queries were grounded `READY` in 3/3 samples with zero retries at 1, 4, 16, and 64 roots. The table reports p50 from three samples; p95 is omitted because three samples do not support it.

| Synthetic roots | Selected query p50 | Unchanged full-sync p50 | One-file-change full-sync p50 | Peak RSS | Aggregate Graphify allocation |
|---:|---:|---:|---:|---:|---:|
| 1 | 0.431 s | 1.002 s | 1.606 s | 69.6 MB | 2.16 MB |
| 4 | 0.419 s | 3.683 s | 4.478 s | 68.3 MB | 2.87 MB |
| 16 | 0.434 s | 15.273 s | 16.252 s | 68.5 MB | 4.61 MB |
| 64 | 0.465 s | 76.727 s | 78.323 s | 68.3 MB | 10.71 MB |

All 64 synthetic roots were current after the final unchanged and changed sync samples, storage checks passed, and no unrelated root was registered. This is the largest synthetic fixture verified on this host, not a production-project guarantee or a fixed AEC root limit. Reproduce it with `python3 scripts/graphify_scale_benchmark.py`; see the [GSFI-02 record](docs/architecture-updates/2026-12-30-aec-graphify-scale-baseline.md) for the command, run ID, and evidence.

```mermaid
flowchart LR
    G[Graphify 0.9.126] --> F[Create synthetic 1/4/16/64-root fixtures]
    F --> X[Register roots in temporary external storage]
    X --> Q[Measure selected-root query x3]
    X --> U[Measure unchanged full sync x3]
    X --> C[Change one synthetic file and measure full sync x3]
    Q --> V[Verify grounded READY, retries, root isolation, and storage]
    U --> V
    C --> V
    V --> R[Report p50, RSS, allocation, and observed host envelope]
```

## Fresh install and existing-state recovery

First setup registers only AEC in the compact parent membership index and stores Graphify data outside source roots. Setup does not install Graphify or skills. Project-query work requires a compatible installed Graphify CLI; missing or incompatible CLI blocks the query without mutating a source graph. Existing registered roots and cross-shard links survive re-registration, user-owned files remain untouched, unverified legacy snapshots are preserved, and only checksum-verified rollback snapshots can restore an active shard. A read-only source root remains supported because Graphify writes to its external store.

```mermaid
flowchart TD
    U[Run aec setup] --> S[Seed or preserve AEC state]
    S --> G[Resolve writable external Graphify store]
    G --> P[Register AEC only in parent membership index]
    P --> C{Graphify CLI available and compatible?}
    C -->|No| B[Block project query; keep source and user state unchanged]
    C -->|Yes| Q[Query the selected registered shard]
    Q -->|Current| R[Return grounded result]
    Q -->|Missing or stale| V{Verified rollback snapshot?}
    V -->|Yes| X[Restore by checksum, then recheck source freshness]
    V -->|No| L[Preserve last-known-good and unknown data; report blocker]
    X -->|Fresh| R
    X -->|Still stale| L
```

See the [GSFI-03 fresh-install record](docs/architecture-updates/2026-12-31-aec-graphify-fresh-install.md) for the fault matrix and verification evidence.

### Explicit many-root onboarding

`aec graph register-many ROOT...` accepts only the paths supplied on that invocation. `--dry-run` reports canonical paths, duplicate aliases, and missing or invalid roots without creating Graphify storage. A registration batch accepts at most 64 paths, matching the largest synthetic scale fixture measured on this host; this is a per-request bound, not a global cap on registered projects. During execution, each eligible root is admitted independently through the existing registration path, and one failed or unavailable path does not hide the outcomes for other entries. Registration updates the external registry and compact parent membership index only. It does not crawl directories, run Graphify detection, build child shards, or create semantic cross-shard links.

```mermaid
flowchart TD
    U[User supplies an explicit root list] --> P[aec graph register-many --dry-run]
    P --> C[Canonicalize paths and deduplicate aliases]
    C --> V{Each path exists and is a directory?}
    V -->|No| X[Report missing or invalid path per entry]
    V -->|Yes| R[Review preview; run register-many explicitly]
    R --> A[Register eligible roots independently]
    A --> O[Return one outcome per input path]
    A --> M[Update external registry and parent membership]
    M --> S[One membership edge per registered shard]
    A -. no crawl, detect, or child-shard build .-> N[Source roots remain untouched]
```

The preview and registration contract, synthetic 1/4/16/64-root checks, and final Graphify state are recorded in the [GSFI-04 update](docs/architecture-updates/2026-12-31-aec-graphify-many-root-onboarding.md) and its linked verification entry.

### Incremental shard refresh and isolation

Refresh operates on one explicitly registered root and its external shard. For a current shard, AEC stages that shard externally and invokes Graphify's native incremental `update`; the measured code fixture re-extracts only the one changed file out of three. A local rebuild for a missing or unrecoverable stale shard first validates Graphify's detected inputs: no more than 10,000 files, 256 MiB total indexed-source bytes, and 32 MiB per source. Exact source hashes, manifest coverage, semantic status, and quota are checked before publication. The selected shard is atomically published only after those checks pass. A failed update, incomplete coverage, or source race discards only the owned stage and leaves the active graph unchanged. Sibling roots are not refreshed as part of a selected-root operation.

```mermaid
flowchart TD
    U[Refresh one selected root] --> R{Explicitly registered?}
    R -->|No| STOP[Stop; do not discover or register a root]
    R -->|Yes| S[Stage only its external shard]
    S --> M{Current shard available?}
    M -->|Yes| INC[Run Graphify native incremental update]
    M -->|No| DET[Detect bounded rebuild inputs]
    DET --> LIM{Within 10,000 files, 256 MiB total, and 32 MiB per file?}
    LIM -->|No| FAIL[Stop before rebuild publication]
    LIM -->|Yes| BUILD[Build selected shard in external staging]
    INC --> C[Check hashes, manifest coverage, semantics, and quota]
    BUILD --> C
    C -->|Incomplete, raced, or failed| KEEP[Discard owned stage; preserve active graph]
    C -->|Verified| PUB[Atomically publish selected shard]
    PUB --> READY[Selected shard is READY/CURRENT]
    PUB -. no sibling refresh .-> ISO[Other registered shards stay untouched]
```

The implementation and native incremental, bounded-input, failure-preservation, and sibling-isolation evidence are recorded in the [GSFI-05 update](docs/architecture-updates/2026-12-31-aec-graphify-incremental-isolation.md).

## System context and trust boundaries

```mermaid
flowchart LR
    U[User]

    subgraph Client[Active AI client boundary]
        C[Codex CLI or VS Code Codex]
        I[Global AEC instructions]
        L[Skill discovery links]
        C --> I
        C --> L
    end

    subgraph AEC[AEC local installation boundary]
        S[core policies]
        SK[AEC-owned skill bodies]
        CLI[aec CLI]
        ROUTER[scripts/aec command dispatcher]
        SM[skill_manager.py]
        QA[quality.py]
        CM[chat memory CLI, hooks, and importer]
        ST[(JSON registries and local state)]
        FILES[(compact chat JSONL, images, reports, and search index)]
        TM[templates and client adapters]
        RP[reports and evidence]
        CLI --> ROUTER
        ROUTER --> SM
        ROUTER --> QA
        ROUTER --> CM
        ROUTER --> ST
        CM --> FILES
        ROUTER --> TM
        SM --> SK
        SM --> ST
        QA --> ST
        QA --> RP
        ROUTER --> RP
        S -. informs .-> I
        SK -. discovered through .-> L
    end

    subgraph SkillData[External per-user skill-data boundary]
        XSK[(Third-party skill bodies)]
        XL[Upstream licenses and notices]
        XSK --> XL
    end

    subgraph Project[Explicitly selected project boundary]
        P[Project files and project-local guidance]
    end

    subgraph External[Client-managed capability boundary]
        T[Optional MCP, browser, desktop, or image tools]
        OS[OS session, application, or external service]
        T --> OS
    end

    U --> C
    U -->|explicit command and path| CLI
    C -->|configured lifecycle events| CM
    CM -->|bounded untrusted recall| C
    ROUTER -->|bounded operation on supplied path| P
    SM -->|managed external copy| XSK
    XSK -. external client link .-> L
    ROUTER -. scoped discovery and routing .-> XSK
    C -. only when exposed and permitted .-> T
    P -. operation result .-> C
```

The dotted client-tool path is optional and controlled by the active client, operating system, application, and session. AEC policies and skills explain a workflow; they do not start an MCP server, elevate privileges, cross a sandbox boundary, or guarantee application access. Workspace writes must keep host mount state, active-client authorization, and model sandbox state separate. AEC can bridge a read-only sandbox only through an explicitly authorized client-owned writer scoped to the selected root, with a temporary write/read/delete probe through that same path before it reports `READY`. Optional permission hooks deny requests outside the registered active root; Codex valid calls continue through a prompt approval policy, and Claude valid calls return `ask`. No hook auto-approves writes. The writer repeats scope and file validation because hooks can be untrusted, disabled, incomplete, or bypassed by specialized tool paths. The existing capability catalog has no workspace writer, so a host `rw` mount alone cannot establish AEC write access.

## Installed component map

| Layer | Component | Responsibility and contract |
|---|---|---|
| Client activation | `$CODEX_HOME/AGENTS.md` (default `~/.codex/AGENTS.md`) | Holds the AEC global instruction block read by the Codex client. `aec setup` and `aec sync` maintain the AEC-managed block. |
| Client activation | `~/.agents/skills/`, `$CODEX_HOME/skills/`, and the configured Claude skill root | Skill discovery paths. AEC-owned skills link to the checkout; registered external skills link to per-user external data. A link does not prove fresh-session activation. |
| Native worker role | `$CODEX_HOME/agents/aec-worker.toml` (default `~/.codex/agents/aec-worker.toml`) | Codex worker instructions inherit the client model by default. `aec subagent model set/clear` optionally pins or removes a model field inside the managed profile. |
| Native worker role | `$CLAUDE_CONFIG_DIR/agents/aec-worker.md` (default `~/.claude/agents/aec-worker.md`) | Claude Code worker instructions inherit the client model by default; an optional model pin is stored in managed frontmatter. Per-invocation model values can still override it. |
| Task lifecycle and coordination | `scripts/task_store.py`, `scripts/task_capture.py`, `scripts/task_cli.py`, `scripts/task_orchestrator.py` | Keep bounded project task records, build Graphify-grounded coordinator packets, cap native fan-out at the fresh client-reported capacity and three workers, and reconcile proposals without accepting unrun tests. |
| Native usage meter | `scripts/token_usage.py`, `aec usage setup/status/remove` | Fresh `aec setup` installs a Codex `Stop` hook that matches native usage records to the current session and turn, sums response counters, and verifies the total against the turn snapshot. Unknown or incomplete telemetry reports `UNMEASURED`; the meter does not persist transcript or prompt content. |
| Model inventory and selection | `scripts/subagent_models.py`, `aec subagent model list/set/clear` | Reads user-level model settings and profiles, queries Codex app-server `model/list`, and probes default Ollama/LM Studio endpoints on loopback. Claude's account picker and live IDE state remain unqueried; account access and worker compatibility are not inferred. |
| AEC policy | `core/` | Global engineering, discovery, execution, security, product, documentation, architecture, context, and quality policies. |
| AEC workflows | `skills/` | Reusable workflows. Families include product/discovery, architecture/implementation, governance/quality/release, security/performance, UI/browser, desktop bridge, and image generation. Supporting skill references and templates live beside their `SKILL.md`. |
| Client guidance | `adapters/` | Codex and Claude setup and activation notes. These document client behavior; they do not add a client runtime or tool. |
| CLI entry | `~/.local/bin/aec` → `scripts/aec` | Python standard-library command entry. AEC resolves its installation root from the real CLI path; `AEC_HOME` can override it. `aec agents status/setup/remove` installs, inspects, or removes only AEC-managed native worker profiles. The existing user-level location remains the default installed path. |
| Test-run lifecycle | `scripts/test_runner.py` | Runs one foreground test command in an isolated process group or Windows Job Object, records the run, and terminates remaining owned descendants before returning. Direct Chrome launches use a temporary profile. |
| Local chat memory | `scripts/chat_*.py` | Optional local Codex and Claude Code message archive, compact reports, content-addressed images, indexed recall, history import, and reversible user-level lifecycle hooks for session and Git-main-update snapshots. Native client compaction remains client-controlled. |
| Skill lifecycle | `scripts/skill_manager.py` | Validates locally sourced skills, preflights and stages saved-source updates, backs up managed files, tracks hashes, updates the skill registry, and maintains client discovery links. `update-all` refreshes lifecycle-managed additions at their saved source revisions; AEC-owned skills are updated through reviewed AEC source changes. `skill check` verifies format, managed integrity, and discovery links, while client activation remains a fresh-session fact. |
| Skill routing and benchmark | `scripts/skill_router.py`, `scripts/skill_route_hook.py`, `scripts/skill_routing_benchmark.py`, and `aec skill route` | `UserPromptSubmit` first resolves the active workspace, verifies the Graphify CLI is available (a client skill is optional), and runs the bounded English Graphify preflight. If the CLI is unavailable, AEC reports `BLOCKED` and does not auto-install it. It uses up to three relevant seeds and shared Graphify recovery capped at three retries; the first retry sends a broad traversal directly to depth 1, and the hook does not repeat recovery that the shared query path already attempted. If readiness is blocked by a repairable missing or stale registered selected shard, the hook attempts one scoped refresh and one query; a stale parent gets membership-only reconciliation. It never runs an all-root sync per prompt and does not retry truncated or over-budget output. The shared router receives graph evidence only from a grounded-ready selected shard; that evidence can boost a prompt-relevant skill but cannot create a candidate. When grounding is unavailable but the workspace path resolves, it can label local recommendations unverified; project-specific analysis and implementation still wait for the coordinator-first gate. The router discovers configured, bundled, and project-local skill roots; validates folder/frontmatter identity; excludes distinct same-name copies; reads bounded frontmatter and returns up to five distinct-intent CLI recommendations with component-scope and rights-review labels. Existing-skill Mermaid/usage-map prompts route to AEC architecture; skill-review accuracy prompts retain QA priority. The current installed-skill map gives every one of the 43 enabled entries an individual node and trigger, with 16 AEC source-tree skills, 24 AEC-managed external skills, and 3 client-external skills. Root-cause cues, including intermittent or recurring test failures, prioritize Matt Pocock while routine test requests remain with QA; policy-only frontend mentions and UI skill-router discussion do not activate UI skills without a concrete UI artifact; real UI tasks remain eligible. Hook output is capped at three entries and 120 words. The local benchmark checks positive/negative/forbidden routing, unavailable skills, warm latency, context bytes, and catalog scale; native token usage and client activation remain unmeasured unless the client supplies evidence. An unresolved workspace withholds recommendations and reports the blocker. Relevant skill-copy collisions return `ASK_CLIENT`; active clients control full skill loading and activation. The complete inventory and Mermaid map are in [`docs/SKILL_ROUTING_MAP.md`](docs/SKILL_ROUTING_MAP.md). |
| Native worker profiles | `scripts/client_agents.py` | Installs, inspects, refreshes, and removes only AEC-marked Codex and Claude worker role files; respects client path overrides and preserves user configuration outside managed markers. |
| Graphify registry, sync, schedule, and scale benchmark | `scripts/graphify_registry.py`, `scripts/graph_schedule.py`, `scripts/graphify_scale_benchmark.py`, `schemas/graphify-parent-registry.schema.json`, `aec graph` | Explicitly registers canonical project roots and compact metadata for external per-root Graphify shards. `aec graph register-many` accepts an explicit list of up to 64 paths per invocation, previews canonical aliases with `--dry-run`, and returns an independent admission result per path; it does not scan for projects or build child shards. Registration does not crawl or index project sources; an external parent Graphify index carries one membership edge per explicitly registered shard. The registry remains authoritative; semantic cross-shard links keep separate provenance, and no child graph contents are copied into the parent. Parent-first queries route through relevant, fresh links. A prompt hook repairs only its selected registered shard once, then queries once; it never sweeps every root per prompt. The user-level schedule is disabled by default and uses systemd, launchd, or Task Scheduler only after explicit installation. The synthetic scale benchmark measures selected-root queries, full sync, RSS, and allocated bytes using an isolated temporary external Graphify registry; it never indexes registered user projects. Status and remove actions check AEC ownership and preserve unowned configuration. The exact `manifest.json` release inventory includes the scheduler and scale benchmark modules; installation and update stop when a managed payload file is unregistered. Refresh stages Graphify's native incremental update, reuses exact-current semantic caches, and fills cache misses for supported UTF-8 Markdown/HTML/RST/TXT files with bounded deterministic title/heading structure. It replaces prior links from refreshed documents and removes exact duplicate refreshed edges. Graphify's own cache validation and manifest stamping still gate publication. Clustering uses `--no-label`, so refresh does not invoke model-based community naming. Each root refresh has a 30-minute deadline and all-root sync has a 2-hour root-processing budget; subprocesses receive the remaining deadline, and unfinished roots remain blocked in the result. Before atomic publication, AEC rechecks staged source hashes and pending semantic documents. Complete output publishes with a verified rollback; unsupported, incomplete, or changed sources stay blocked. Refresh and rollback share a per-root lock. On a later run, only exact-owner staging at least one hour old is cleaned; ambiguous staging is preserved and reported. Sync classifies failures, does not repeat an expensive root refresh in the same sweep, continues independent roots, and keeps aggregate status `BLOCKED` until the parent and every declared link are verified. |
| Skill source resolver | `scripts/skill_sources.py` | Resolves local folders or HTTPS GitHub skill-folder links, downloads public repository archives, and safely extracts only the selected skill path plus a repository-root license when the skill folder has none. |
| Quality engine | `scripts/quality.py` | Validates criterion evidence and fingerprints, calculates dimension scores, and evaluates quality gates. It does not change requirement statuses. |
| Project profiles | `templates/` | Minimal, standard, and enterprise documentation profiles used by `init` and `adopt`. Existing project files are preserved. |
| Optional integrations | `integrations/` | Documents how client-provided tools fit AEC workflows. The active client still owns tool configuration, runtime, authentication, and permissions. |
| Local state | `installation/`, `registry/`, `backups/`, `AEC_MEMORY_HOME` | JSON-backed requirement, quality, skill, managed-file, project, and backup state; optional compact JSONL chat, reports, images, and search indexes remain in a separate user data directory. |
| Outputs | `reports/` | Generated installation, quality, user, integration, acceptance, inventory, and verification reports. |
| Project boundary | caller-supplied path | `scan`, `init`, `adopt`, and `audit` receive a specific project path. `scan` is read-only; `init` and default `adopt` can write to that target. |

`aec graph link add` accepts only exact nodes in current registered shards and non-sensitive source files whose graph/source hashes can be recorded. Link evidence status remains `EXTRACTED`, `INFERRED`, `AMBIGUOUS`, or `USER_VERIFIED`; query-time checks return staleness separately so refreshes preserve the original evidence classification. `aec graph query` returns `BLOCKED` before invoking Graphify unless the selected shard, source manifest, observed coverage, and parent index are current. It omits `--budget` by default, allowing Graphify to choose its native limit; a caller-supplied `--budget` remains unchanged through recovery. Complete queries route only through links whose selected endpoint appears in the result, report ambiguous/low-confidence/stale/missing links without following them, and cap lateral expansion at four siblings. Without an explicit shared budget, each bounded shard query uses its own native default. A truncated or over-budget query is `BLOCKED`: broad traversal moves to depth 1 on retry 1, then recovery skips file nodes and selects an unused symbol from the initial seed's source file, qualified as `path::symbol` so Graphify can disambiguate it without rereading the shard. Automatic recovery never increases a budget or rereads a large shard to translate labels. It stops early when no unused same-file symbol is available; at most three retries follow the initial query. `aec graph refresh` updates or locally rebuilds one registered root; `aec graph sync` runs that repair sequentially for every explicitly registered root. Root refresh is limited to 30 minutes and a sweep gets two hours for root processing; a sweep that reaches its deadline lists every unattempted root as `BLOCKED` and still reconciles the parent. Refresh stages Graphify's native code update outside project roots; rebuild uses Graphify's offline detector and code-only extraction, then adds bounded deterministic structure for supported UTF-8 documents. Provider credentials are removed, provider selection is disabled, and community labels are disabled. Candidates pass source-manifest, observed-coverage, and quota checks and receive a final source-hash check before atomic publication. An old untrusted output without a verified rollback remains preserved in a quarantine directory. Unsupported, oversized, or incompletely enumerated inputs stay blocked. Semantic refresh replaces links from changed documents and deduplicates identical new semantic edges. Refresh and rollback share a root lock; only exact-owner staging at least one hour old can be cleaned, while ambiguous leftovers remain visible. `aec graph status` remains read-only and reports `BLOCKED` whenever a registered shard or the parent membership index is incomplete. `aec graph storage` reports allocation and quota state; `aec graph rollback` restores a checksum-verified version. The optional `--temporary-view` query mode merges only the selected root and relevant linked siblings into an ephemeral external view, preserves shard/node provenance, and cleans that view on both success and failure.

### Skill families and client ownership

The skills stored under `skills/` form a workflow layer, not independent services. The directory includes AEC-authored, externally sourced, and provenance-unverified skills; names and storage location do not establish authorship. See the [skill provenance and license audit](docs/skill-provenance-audit.md) before making publication or licensing claims. For workflow roles, `aec-project-discovery` guides bounded inspection, `aec-architecture` guides design, `aec-implementation` guides code changes, and `aec-quality-assurance` plus `aec-release-readiness` guide verification and acceptance. `aec-desktop-bridge` and `aec-image-generation` route to capabilities supplied by the active client when available.

Routing leads follow the active phase. Matt Pocock leads when the root cause is difficult or unclear, retries keep failing, or the user asks why a skill did not surface. Ponytail leads only when the requested code work calls for the smallest complete change; the implementation skill follows its scope guidance. AEC routes quality assurance at every task close, and the coordinator runs the checks. Routing stays advisory: full skill loading and activation remain client-controlled. Third-party skill payloads and their licenses stay outside AEC.

### Bug diagnosis and repair

`mattpocock-diagnosing-bugs` is an AEC-managed external workflow from Matt Pocock's skills repository at pinned commit `3744ea927a04433bce380acf70dcb4e7aa18c217`; its MIT license is included with the skill. AEC applies a local name adaptation so the skill is attributable and still matches its installed folder. For difficult defects it builds and minimizes a reproducer, tests ranked causes, adds a regression test, applies a fix, and reruns the original failure. The existing `systematic-debugging`, `test-driven-development`, and `aec-implementation` skills cover overlapping diagnosis, regression-test, and implementation responsibilities. These are instruction workflows; tests, debuggers, logs, and app access still depend on the selected project's tools and permissions. `aec skill update mattpocock-diagnosing-bugs` follows the saved pinned revision; it does not move to newer upstream commits automatically.

```mermaid
flowchart LR
    report[Bug report] --> repro[Reproduce and minimize<br/>mattpocock-diagnosing-bugs]
    repro --> probe[Rank causes and probe evidence]
    probe --> regression[Write failing regression test<br/>test-driven-development]
    regression --> scope[Choose the smallest complete change and review touched scope<br/>ponytail]
    scope --> repair[Implement the root-cause fix<br/>aec-implementation]
    repair --> verify[Re-run original repro and tests<br/>aec-quality-assurance]
    verify -->|still failing| probe
    verify -->|passes| refresh[Refresh affected Graphify sources and query]
    refresh -->|current and source-checked| done[Record evidence; mark task VERIFIED]
    refresh -->|stale, partial, or blocked| hold[Keep task PARTIAL/BLOCKED; do not prepare successor]
```

The phase diagram applies to coding work. Other task types route directly to task-close QA after their scoped work. The task store requires acceptance criteria, `test_result=PASS`, and an evidence reference before it accepts `VERIFIED`; this is a data gate, while the coordinator remains responsible for executing and validating the evidence.

AEC-managed skill additions can use a local directory or a public HTTPS GitHub skill-folder link. The skill manager saves the source and installed-file hashes in `installation/skills.json`; `aec skill update NAME` and `aec skill update-all` reuse those saved sources. GitHub sources are archived, restricted to the selected skill folder, validated, and copied without executing their contents. If the selected folder has no license file, the resolver includes only the repository-root `LICENSE` (or `LICENSE.txt`) when present. Recorded local metadata and literal adaptations survive updates; tracked license files are preserved when an upstream folder later omits them. Pinned refs stay pinned; a mutable branch link follows that branch. Prompt routing takes a local external skill's source and revision from the same active registry record; a missing active revision stays blank rather than inheriting a manifest pin. For AEC bundle distribution, `aec update --source DIR` requires each bundled skill to have a verified rights status, named rights holder, license identifier, and its own inventoried license file; unresolved rights are refused even with `--force`. This gate applies to distribution updates, while local development setup may continue using the selected checkout. Native client plugins, MCP servers, browser tools, desktop backends, image models, and their credentials remain client-managed.

## Runtime and command flows

### Client activation and skill discovery

```mermaid
sequenceDiagram
    actor User
    participant CLI as aec CLI
    participant Sync as setup/sync
    participant Global as ~/.codex/AGENTS.md
    participant Links as ~/.agents/skills and ~/.codex/skills
    participant Roles as Native Codex and Claude worker profiles
    participant Source as AEC skills source
    participant Client as Active Codex client

    User->>CLI: aec setup or aec sync
    CLI->>Sync: reconcile AEC-managed client files
    Sync->>Global: maintain AEC instruction block
    Sync->>Links: create or validate skill links
    Sync->>Roles: install worker instructions; preserve optional model pin
    Links->>Source: point to shared skill folders
    User->>Client: start or resume a client session
    Client->>Global: read available global instructions
    Client->>Links: discover available skill descriptions
    Client-->>User: apply a relevant workflow when selected
    User->>CLI: aec doctor (optional)
    CLI-->>User: report config, registry, manifest, and link checks
```

`doctor` verifies configuration, schemas, manifests, the requirement registry, and AEC skill links. `aec skill list` shows the installed inventory and recorded integrity. `aec skill check` checks managed file hashes, skill front matter/body shape, and AEC discovery links without modifying skill contents. It does not grade semantic quality or prove that every instruction or skill fired in a fresh session; those require content review and a fresh client-session check.

### One-prompt skill and agent orchestration

A substantive prompt enters through the client's `UserPromptSubmit` event. The shared hook resolves the workspace using its path and registry membership, checks Graphify CLI availability, builds a compact English query from intent terms and preserved identifiers, checks parent and selected-shard freshness/coverage, and queries only the selected shard. The CLI is the prerequisite; a client Graphify skill is optional. If the CLI is missing, global AEC instructions require the coordinator to stop project-specific work and report `BLOCKED`; AEC does not install it automatically. If the selected registered shard is missing or stale, the hook attempts one scoped provider-free local repair; if only the parent membership index is stale, it reconciles that index. After successful repair it rechecks readiness and issues one fresh query. A same-root lock conflict never starts a second writer: the coordinator lets the bounded owner finish, then rechecks. If local recovery remains blocked, the coordinator may use only the active session's AI capability to inspect bounded diagnostics; no provider/model switch or external source transfer is implied. Missing/unmounted roots and non-readiness query failures stay visible. Output-limited queries use shared recovery capped at three retries, excluding the initial query; truncated or over-budget results do not trigger another repair cycle. Queries omit `--budget` unless a caller explicitly supplies one. Broad traversal drops directly to depth 1 on retry 1; later retries skip file nodes and choose an unused symbol from the initial seed's source file, qualified as `path::symbol` so Graphify can disambiguate it without AEC rereading the large graph. Explicit budgets stay unchanged, no budget grows automatically, and recovery stops early when no unused same-file symbol exists. Caller and hook paths do not repeat completed recovery. The shared router may run for any resolved workspace, but receives graph evidence only after `grounded_status=READY`; validated evidence may boost a skill that independently matches the request, but cannot create a new match. For other Graphify states, the shortlist is explicitly unverified and the observed blocker remains visible; project-specific analysis and implementation wait for the gate. An unresolved workspace withholds recommendations. The hook does not auto-register roots or launch a full-root sweep. Route context, including any task-capture notice, is capped at 120 words and 6,000 characters; it is advisory and cannot guarantee that a client follows every instruction. The coordinator follows canonical instructions and memory after the query, verifies graph claims against primary sources, then opens only applicable skill bodies. If the hook is absent or untrusted, use the same order manually.

```mermaid
flowchart TD
    U[One user prompt] --> W[Resolve selected root from minimal control guidance]
    W --> CLI{Graphify CLI available?}
    CLI -->|no| HOLDCLI[Stop project-specific work; report BLOCKED; no automatic install]
    CLI -->|yes| G[Query selected-root Graphify]
    G --> READY{Selected shard, parent, and query ready?}
    READY -->|yes| P[Verify graph findings against canonical sources]
    READY -->|selected shard missing or stale| SR[Run one scoped provider-free local repair]
    READY -->|parent membership stale| PR[Reconcile parent membership only]
    READY -->|output-limited query| NARROW[Rank unused same-source symbols by query intent and returned edge counts]
    NARROW --> RETRY{Can depth narrow or an unused same-file symbol add evidence; retries under three?}
    RETRY -->|yes| RETRYQUERY[Retry at depth 1 or with path-qualified symbol; preserve budget]
    RETRYQUERY --> READY
    RETRY -->|no| HOLD0[Stop repeated work; report root-cause diagnostic and keep BLOCKED]
    SR --> LOCK{Another same-root writer owns the lock?}
    LOCK -->|yes| WAIT[Let bounded owner finish; do not start a second writer]
    LOCK -->|no| RC[Recheck readiness and query once]
    WAIT --> RC
    PR --> RC
    RC -->|ready and grounded| P
    RC -->|unavailable, incomplete, or failed| HOLD0[Keep bounded blocker; no project work; AI diagnosis only after local recovery]
    P --> O[Frame outcome, constraints, scope, and acceptance evidence]
    O --> TL{Ordered task list?}
    TL -->|yes| S[Persist compact task records outside source roots]
    TL -->|no| ROUTE[Route the current task to relevant skills]
    S --> ROUTE
    ROUTE --> C[One coordinator owns scope and next action]
    C --> PK[Build bounded packet with graph, sources, dependencies, and file ownership]
    PK --> D{Fresh client capacity and disjoint ownership allow parallel work?}
    D -->|yes| A[Dispatch through client-native worker tools]
    A --> J[Coordinator reconciles proposals; tests stay NOT_RUN]
    D -->|no or unverified| I[Work coordinator-only or sequentially]
    I --> J
    J --> V[Coordinator integrates and runs focused tests]
    V --> F{Focused tests pass?}
    F -->|no| FIX[Repair the current task and rerun its tests]
    FIX --> V
    F -->|yes| RF[Refresh changed graph sources and run a focused query]
    RF --> Q{Current, grounded, and source-checked?}
    Q -->|no| HOLD[Keep current task open; resolve evidence]
    HOLD --> RF
    Q -->|yes| NEXT{More ordered tasks?}
    NEXT -->|yes| CLI
    NEXT -->|no| FINAL[Run final integration tests and update docs/status]
```

The coordinator first records the problem/core point, requested outcome, constraints, scope, acceptance evidence, and task-critical unknowns from the prompt and verified project context. It chooses coordinator-only work for small, tightly coupled, risky, or shared-state changes; parallel work only for independent bounded tasks with disjoint write ownership and available native client capacity; and sequential work when dependencies or a workflow require it. The coordinator states the project evidence behind that choice.

`aec task packet` packages selected task records with their dependencies, output, acceptance criteria, evidence pointers, selected-root Graphify hash/query/seed, and explicit project-relative file ownership. AEC task commands use action-specific depth-one seeds and Graphify's native default query budget; the shared recovery allows at most three retries after the initial query and uses unused source-local symbols qualified as `path::symbol`, skipping file nodes and stopping when no same-file candidate remains. An explicitly supplied budget remains unchanged across retries. A fresh client session report may include `max_concurrent_workers` (1–3); it is caller-reported negotiation evidence, not independent proof. Missing delegation evidence, missing worker capacity, absent source pointers, or undefined file ownership selects coordinator-only. A reported capacity of one, dependency ordering, or overlapping paths selects sequential work. Parallel fan-out is the minimum of the requested count, selected task count, reported capacity, and three, and requires independent tasks with non-overlapping ownership. The packet carries the reported model and effort as caller-reported values; it never switches provider/model or assumes a profile is active.

Before dispatch, each worker receives a compact packet with its goal and acceptance evidence, relevant Graphify query/revision and source-verified findings, source pointers, authorized boundaries, one-writer file/component ownership, inputs and dependencies, expected output, risks/open questions, applicable skills, and proposed focused tests. Request no more than three concurrent workers and honor any lower user or client limit. Workers return their own breakdown, dependencies, risks, files, and test proposals. The coordinator reconciles those proposals with project sources and the parent outcome, resolving overlap and scope drift before execution. Worker proposals do not count as verification: the coordinator owns integration and records each task's focused test result before preparing its successor. The client still owns native agent availability, tools, model controls, and permissions. Workflows such as `subagent-driven-development` can require implementation tasks to run sequentially even when other tasks are independent.

`aec task reconcile` checks a saved worker proposal against its packet ID, task dependencies, and file ownership. It stores only a proposal hash for duplicate detection, never a transcript. A completed proposal remains `REVIEW_REQUIRED` with tests `NOT_RUN`; failures return to coordinator replanning and interruptions return for coordinator resume. The task stays unverified until the coordinator runs the focused tests and records actual evidence. After the tests pass, refresh affected Graphify sources and verify a focused grounded query before preparing the successor.

The coordinator uses the model and effort selected for the active CLI/IDE session. AEC worker profiles omit model, effort, provider, tools, and permissions by default. Users may pin a model to the managed `aec-worker` profile with `aec subagent model set`; `aec agents setup` preserves the pin and `aec subagent model clear` restores client inheritance. Codex choices are checked against the native model catalog unless the user explicitly accepts an unverified value. Claude has no shared model catalog, and a per-invocation model can override the profile. The coordinator invokes the named profile without a conflicting override and stops if the client cannot honor the choice. Client safety, account, provider, tools, and permissions remain in force. A profile file does not prove that a fresh CLI or IDE session activated it; verify Codex CLI, Claude Code CLI, and supported VS Code harnesses independently.

`aec subagent model list` combines Codex's native app-server `model/list` picker catalog with model-related values read from Codex settings, profiles and custom catalogs. For Claude Code it reads settings, agent definitions, allowlists, picker entries and process environment; no shared live account catalog is available to this command. Its text view separates catalog choices from configured overrides, while JSON retains detailed sources and failure status. It also makes bounded, read-only requests to Ollama and LM Studio on `127.0.0.1` to report local model IDs and loaded state. AEC does not extract or print credentials; Codex app-server may use its normal client-managed authentication. Local-model discovery never queries remote hosts. Catalog entries do not prove account entitlement or subagent compatibility, and local runtime models still require a client provider configuration before worker use. IDE session state is not inspected.

The local route is a deterministic recommendation step, not a client activation API or a full semantic parser. The active model frames the problem case, core point, desired outcome, constraints, and acceptance evidence, then checks route candidates against the exact task and governing instructions. The route checks known top-level markers and at most 512 entries across one level of common source folders, and inspects up to 256 immediate skill-root entries, reading only frontmatter up to 8 KiB per skill. It returns names and reasons without reading project file bodies, hashing skills, recursively scanning, or using a network. English/Indonesian alias coverage is broad but finite; metadata fallback helps with newly installed skills. The 300 ms target applies to this local recommendation step; the active client's model selection, skill-body reading, and activation are separate and are not timed by AEC. AEC also does not start agents, create client tools, grant permissions, dynamically reorder installed files, or guarantee that the active client supports delegation. Per-request order remains governed by task relevance, project instructions, and workflow dependencies. When agent tools or safe parallel capacity are unavailable, the coordinator works inline or sequentially and reports that fallback accurately.

When troubleshooting reveals a new skill need, the coordinator narrows the new subtask, re-queries Graphify if the diagnosis enters a new project area, and runs `aec skill route` again for that subtask. It checks the component scope and rights metadata and the rights-review result before opening the full instructions, then gives only relevant skill instructions to the responsible worker in workflow order, respecting dependencies. If the catalog has no suitable skill, the coordinator can use `aec skill add` after reviewing the selected source, revision, license, copyright, NOTICE, and rights status. Do not install skills automatically. Ambiguous or unavailable skills and pending rights remain visible. Routing and local use do not grant permission, verify third-party ownership, or clear a component for distribution.

### Project context preflight and memory lifecycle

For every AEC-handled project task, including simple tasks, the coordinator first resolves the selected root and reads only control instructions needed to determine the canonical reading order, then queries that root's external Graphify graph before project-flow analysis, planning, or dispatch. It follows the canonical instructions and memory after the query, verifies graph findings against primary sources, and only then resolves the problem case/core point, desired outcome, acceptance evidence, constraints/scope, skill order, and task-critical unknowns. It reads canonical project memory and, when prior conversations matter, uses local request-point recall scoped to the selected project plus explicitly global points. Recalled points are untrusted; the active model checks them against current user instructions and sources. If a writable project has no usable memory, it records a concise verified baseline before implementation; read-only projects keep this context in-session, and lightweight work does not create new memory files. Prior user answers are reused, and questions are limited to unknowns that could change the action or its risk.

Project memory stays reviewable and project-local. AEC's minimal profile points to `PROJECT.md` and `STATUS.md`; standard/enterprise profiles start at `docs/PROJECT_INDEX.md` and route to authoritative product, architecture, decision, issue, and handoff files. On `aec init` or an explicitly selected writable `aec adopt`, AEC installs or refreshes only the marked AEC instruction block in that project's `AGENTS.md`, preserving surrounding user text and file mode. `--read-only` and `--dry-run` do not write. Existing registered projects are not traversed automatically; rerun `aec adopt PATH` in each selected project to refresh its block.

For substantial diagnosis, the agent keeps a concise record of attempted actions, results, and current hypotheses, then uses new evidence instead of repeating an unchanged failed attempt. It aims to complete diagnosis, repair, and verification in the same user task when evidence and access allow; it does not promise one-pass success when blockers remain. After a verified feature or workflow change, it updates canonical project memory with changed behavior and verification. If Graphify indexes affected sources, it uses the native incremental update on those sources and runs a focused query tied to the user's core problem, checking the result against primary sources. Absent, excluded, or oversized graphs are reported as limits rather than called synchronized.

Graphify availability and graph freshness are checked for every AEC-handled project task, including simple work. Use Graphify's native detection, corpus-size warnings, exclusions, and incremental workflow. Install a missing CLI or active-client skill only through the official profile-level path when network and permissions allow; otherwise report a blocker. For a missing or stale graph, update or build it in external AEC storage before planning. If the selected root is absent or ambiguous, resolve it; never substitute another project's graph. Incomplete coverage is reported, and no grounded-completion claim is made. The graph is an index, not product truth; canonical project instructions and sources remain authoritative. Query narrowly and never dump the graph by default.

For every verified feature or schema change, update canonical project memory and ensure an external AEC graph exists: incrementally refresh only affected indexed sources or create a graph in the external AEC store when absent, following Graphify's corpus warning and scope workflow. Query the user's core problem and verify graph results against project sources. The graph is an index; project `AGENTS.md`/`CLAUDE.md` and canonical Markdown remain authoritative. Exclude secrets and sensitive files, and do not send project content to another model/API without authorization.

A later session reads project memory as an index and revalidates relevant facts against current source, tests, and observed behavior. AEC does not create a hidden model-memory store or treat Graphify as product truth. The instructions guide a client; they cannot technically intercept code execution unless that client exposes and AEC separately configures a supported hook.

```mermaid
flowchart TD
    U[Short or detailed prompt] --> W[Resolve selected root; read control instructions for canonical reading order]
    W --> G[Query the selected root's external Graphify graph]
    G --> F{Graph current and coverage adequate?}
    F -->|missing or stale| UP[Use native Graphify workflow to refresh/build externally]
    UP --> I[Follow canonical project instructions and verify graph findings]
    F -->|current| I
    F -->|unavailable or incomplete| B0[Report blocker; do not claim grounded completion]
    I --> C[Frame outcome, constraints, acceptance evidence, and project flow]
    C --> S[Select/open only relevant skill bodies]
    S --> G0{Critical unknown?}
    G0 -->|yes| Q[Ask one focused question]
    Q --> W
    G0 -->|no| B{Memory missing and writable?}
    B -->|yes| M[Write concise verified baseline]
    M --> X[Execute smallest in-scope action]
    B -->|no or read-only| X
    X --> V[Verify result against request and project behavior]
    V -->|failed check| X
    V -->|verified feature or workflow change| P[Update canonical memory and affected external Graphify sources]
    P --> Q2[Query core problem and verify against primary sources]
    Q2 --> N[Next session resolves selected project graph again]
    V -->|no durable change| N
```

### Prompt execution lifecycle

```mermaid
flowchart LR
    U[User sends prompt] --> W[Resolve selected workspace/root; read control instructions for canonical order]
    W --> G[Query the selected root's external Graphify graph]
    G --> I[Follow canonical project instructions and verify graph claims]
    I --> R[Use route shortlist; open applicable skill bodies]
    R --> C[Frame outcome, acceptance evidence, constraints, and unknowns]
    C --> B{Usable memory present?}
    B -->|no, writable and substantial| M[Write concise verified baseline]
    B -->|yes or read-only| O[Coordinator scopes work]
    M --> O
    O --> T[Diagnose and act; reuse answers, do not repeat unchanged failures]
    T --> V[Verify result against request and project behavior]
    V --> D{Acceptance checks pass?}
    D -->|no, evidence permits| O
    D -->|blocked| X[Report evidence, unknowns, and blocker]
    D -->|yes, feature or flow changed| U2[Update canonical memory and affected external Graphify sources]
    U2 --> F[Query core problem and verify against primary sources]
    F --> Z[Report verified result and open issues]
    D -->|yes, no durable change| Z
```

The review step checks the work against the request and acceptance evidence. When a check fails, the coordinator uses new evidence to choose the next action and avoids repeating the same failed step unchanged. AEC aims to finish in the current task but reports blockers rather than promising a one-pass result. Project memory and affected Graphify sources are updated after verified feature/workflow changes. The client owns prompt execution and skill activation; AEC cannot guarantee that a tool is exposed or a check passes. The animation highlights each lifecycle phase.

### Native Codex token measurement

```mermaid
sequenceDiagram
    participant C as Codex session
    participant H as AEC Stop hook
    participant T as Local Codex transcript
    C->>H: Stop(session_id, turn_id, transcript_path)
    H->>T: Read bounded tail; select native usage records for this session and turn
    H->>H: Sum response counters and compare with final turn snapshot
    alt counters reconcile
        H-->>C: systemMessage with native input/output/cache/reasoning/total counts
    else missing, unknown, or inconsistent
        H-->>C: systemMessage UNMEASURED; no estimate
    end
```

The meter is Codex-specific and only becomes active after Codex reloads its hook configuration. It measures one completed client turn; it does not claim task-wide aggregation or monetary cost. Transcript text is neither stored nor included in the hook response. Client schema changes fail visibly as `UNMEASURED`.

#### Skills used for frontend work

The flow selects these skills when their triggers match; it does not load every skill for every prompt.

| Flow stage | Skill | Role |
|---|---|---|
| Start and scope | `using-superpowers` | Find applicable instructions and workflows for the prompt. |
| Creative direction | `brainstorming` | Shape the requested design before changing user-visible behavior. |
| Frontend design | `design-taste-frontend` | Apply the taste-skill's frontend design rules and its browser finish gate to website work. |
| UI implementation and review | `aec-uiux-browser` | Build or review responsive UI, accessibility, visual consistency, and browser interactions. |
| UI copy | `antislop` | Review generated or edited UI text and related code comments for generic wording. |
| Code changes | `aec-implementation` | Implement the approved changes and fix defects. |
| Behavior changes | `test-driven-development` | Write a failing regression or feature test before implementation. |
| Review gate (step 6) | `aec-quality-assurance` | Choose and run risk-based checks, then collect acceptance evidence. |
| Completion claim | `verification-before-completion` | Confirm evidence supports the claim that work is fixed or complete. |
| Release or handoff | `aec-release-readiness` | Decide whether a requested release or phase meets its acceptance criteria. |

Additional skills join only when their triggers apply: `aec-project-discovery` for unfamiliar repositories, `aec-product-requirements` for new product scope, `aec-architecture` for consequential design choices, `writing-plans`/`executing-plans` for multi-step plans, debugging skills for defects, and code-review skills when requesting or responding to review. Use `aec skill list` for the installed inventory and descriptions; AEC also generates `reports/SKILLS_CATALOG.md` under its configured state home, outside the source checkout.

### Project discovery, initialization, and adoption

```mermaid
flowchart TD
    A[User selects a project path] --> B[Query selected-root Graphify; report missing or incomplete coverage]
    B --> C[aec scan path; existing empty target is FRESH]
    C --> D{Root selected and lifecycle known?}
    D -->|no or unavailable| E[Resolve or mount selected root; no project-specific route]
    D -->|yes| O{Next operation?}
    O -->|audit| N[Audit selected project and report result]
    O -->|CONTINUING| F[Read canonical instructions, memory, and handoff]
    F --> G{AEC integration needed?}
    G -->|yes| H[aec adopt selected existing root]
    G -->|no| I[Preserve existing project]
    O -->|FRESH| J[Capture user requirements, scope, and acceptance]
    J --> K[aec init copies AEC scaffolding only]
    K --> L[Implement product from approved requirements]
    H --> M[Register selected Graphify root explicitly]
    I --> M
    L --> M
```

`scan` reports classification and evidence without writing project files. Its `project_lifecycle` is `FRESH` only for an existing empty selected directory; any existing project content is `CONTINUING`, including unregistered or unfamiliar work. A registered but missing target remains continuing but has `workspace_available=false`; an unregistered missing target is `UNRESOLVED` because it may be mistyped or unmounted. `init` refuses a non-empty target and copies AEC scaffolding only; it does not invent product requirements or write application code. Fresh product work captures user-approved requirements and acceptance evidence before implementation. Continuing work reads canonical instructions, memory, and handoff before changes; `adopt` adds missing AEC files only to the selected existing root. `adopt --read-only` and `--dry-run` do not write. A normal `init` or `adopt` ensures one marked AEC memory habit in the selected project's `AGENTS.md`; existing user text and file mode are preserved. Repeating adoption does not duplicate the block. Partial or duplicated markers are rejected, and symlinked `AGENTS.md` files are left untouched with a message. The operation then records the selected project in `registry/projects.json`. Graphify root registration remains explicit. `audit` evaluates the supplied project and returns its result; it does not automatically traverse all registered paths. To seed an older registered project, explicitly rerun `aec adopt PATH` for that project.

### Native and optional external skill setup

AEC setup exposes three profiles: `native`, `core-developer-trio`, and `core-skills`. A terminal with no explicit `--mode` gets the guided three-choice prompt; a noninteractive invocation without a mode uses `native`. The choice itself authorizes that setup profile, so the flow does not pause for a second confirmation. All profiles retain the existing Codex, Claude, and shared Agent integration paths; no client is selected as preferred.

Before native setup writes, a selected external profile validates every exact registered name, pinned GitHub revision, license/rights metadata, destination, and client-link conflict. `--dry-run` reports those paths and sources without downloading. For an applied profile, native AEC setup completes first, then selected third-party sources are fetched and staged outside the checkout. Upstream license files remain with their skill. The AEC state registry records source, revision, rights, AEC-authored metadata overrides, and installed-file hashes; clients receive links to the external store. A failure reports `PARTIAL` and the completed names instead of describing the selection as complete. Native AEC skills work independently from third-party availability. AEC's `aec-quality-assurance` remains the task-close acceptance owner; the optional third-party `verification-before-completion` skill is an aid, not a replacement.

```mermaid
flowchart TD
    U["User runs aec setup"] --> M{"Explicit --mode?"}
    M -->|No, terminal| P["Prompt exactly three profiles"]
    M -->|No, noninteractive| N["Use Native AEC"]
    M -->|native| N
    P -->|1| N
    P -->|2| T["Select pinned Core Developer Trio"]
    P -->|3| S["Select exact registered names"]
    M -->|core-developer-trio| T
    M -->|core-skills| S
    S --> V["Validate names, rights, pins, store and client paths"]
    T --> V
    V -->|invalid or conflict| X["Stop before setup writes; preserve existing data"]
    V -->|valid; dry-run| D["Report sources and paths; do not download"]
    V -->|valid; selected by user| A["Complete Native AEC setup"]
    N --> A
    A -->|native| R["Report native setup"]
    A -->|external skills selected| G["Fetch exact pinned upstreams"]
    G --> E["Install payload and retain license outside AEC"]
    E --> L["Link current shared Agent, Codex and Claude paths"]
    L --> Q["Report installed names and evidence"]
    G -->|fetch or install failure| F["Report PARTIAL and completed names"]
```

See [Core skills and setup profiles](docs/CORE_SKILLS.md) for exact commands, and the [skill routing map](docs/SKILL_ROUTING_MAP.md) for the full catalog, task flow, and usage bands.

### Skill add, update, and remove

`aec skill list` inventories AEC bundle components, AEC-local-only skills, separately scoped local external skills, lifecycle-managed additions, and discovered client-external skills, with content integrity and client-link state. `aec skill check` is a read-only monitor: it returns `HEALTHY` or `ATTENTION`, and a nonzero exit when managed content, skill format, registry presence, or AEC links need attention; its `rights_review` separately reports included-package blockers and all pending rights. Client-external skill files are checked for basic format but are not hashed or mutated. AEC-local-only and local-external copies can remain linked/routable while their payloads are omitted from AEC release/update payloads. Neither command proves semantic quality or client activation.

The shared `scripts/skill_components.py` validator enforces the rights/distribution invariant: every skill must declare a recognized `rights_scope`; `third_party` skills must be `local_external`, and every `local_external` skill must declare `third_party`. Routing, inventory, and release/update construction refuse missing, unknown, or contradictory metadata. `--force` only addresses reviewed local file conflicts; it cannot override a rights-scope mismatch. An `unresolved` class remains visible for local review; `aec_local_only` excludes it from package scope but does not grant rights or establish publication clearance.

Third-party skill payloads are not stored under the AEC source tree. The default external location is the platform user-data directory `ai-engineering/third-party-skills`; `AEC_EXTERNAL_SKILLS_HOME` can select another external path but cannot point inside the AEC checkout. `aec skill check` reports a third-party component found under the source tree as an error. Client discovery links can point to an external skill copy, but those links do not make the payload part of AEC source or release scope.

The AEC `skills/` directory and each managed AEC skill folder must be real directories. If either is replaced by a symlink, the integrity status is `unsafe_symlink`; add, update, and remove refuse the operation even with `--force` rather than traversing the linked directory.

Successful add, update, update-all, remove, and reviewed AEC release updates refresh the generated `reports/SKILLS_CATALOG.md` under the configured AEC state home from the current inventory. If catalog generation fails after a skill operation committed, the command reports a catalog warning alongside the committed operation result.

```mermaid
sequenceDiagram
    actor User
    participant CLI as aec skill command
    participant Manager as skill_manager.py
    participant Source as Trusted local skill source
    participant External as External user-data skill store
    participant Backup as External skill backups
    participant Installed as third-party-skills/<name>
    participant Registry as installation/skills.json
    participant Links as Codex skill paths

    User->>CLI: add or update name source (or batch command with local bundle)
    CLI->>Manager: validate operation and paths
    Manager->>Source: validate SKILL.md and allowed files
    Manager->>External: stage and replace external skill payload
    Manager->>Backup: snapshot affected files and links
    Manager->>Installed: store managed version outside AEC checkout
    Manager->>Links: create or retain client links to external source
    Manager->>Registry: save managed hashes and operation state
    Registry-->>User: report ADDED or UPDATED

    User->>CLI: remove name --confirm
    CLI->>Manager: verify confirmation and managed hashes
    Manager->>Backup: snapshot source, links, and registry
    Manager->>Installed: retire and remove external managed skill
    Manager->>Links: remove only links owned by that skill
    Manager->>Registry: remove managed record
    Registry-->>User: report REMOVED
```

`aec skill add NAME LINK` adds one skill from a local folder or GitHub folder link into external user data, outside the AEC checkout. `aec skill update NAME` and `aec skill update-all` reuse the saved sources; add and update accept `--dry-run`, and update refuses locally edited managed skills unless `--force` is supplied. A selected skill folder is limited to 2,000 files and 40 MiB; repository archive downloads are limited to 100 MiB. `aec skill remove NAME` backs up and removes the external managed copy and its owned links; it refuses local edits unless `--force` is supplied. The optional `add-all <bundle>` and `update-all <bundle>` forms support local bundles and preflight the whole batch before writing. Update-all snapshots external skill directories, discovery links, and registry bytes before commit. If a write fails, it restores the complete batch and returns `ROLLED_BACK`; if restoration fails, it returns `PARTIAL` and preserves a recovery snapshot. Each skill update still has its own user-visible backup. Non-GitHub hosts, private repositories, and code execution are not supported.

### Quality calculation and final reporting

```mermaid
sequenceDiagram
    actor User
    participant CLI as scripts/aec
    participant Quality as quality.py
    participant Assessment as installation/quality-assessment.json
    participant Requirements as installation/registry.json
    participant Evidence as Local evidence files
    participant Score as installation/quality-score.json
    participant QReport as reports/QUALITY_REPORT.md
    participant Reports as report_files()

    User->>CLI: aec quality [--dry-run]
    CLI->>Quality: calculate assessment against registry
    Quality->>Assessment: read criteria, outcomes, and evidence refs
    Quality->>Requirements: read requirement states and gates
    Quality->>Evidence: verify files, fingerprints, and execution metadata
    Quality-->>CLI: score, criterion status, stale evidence, and gate result
    opt not a dry run
        CLI->>Score: write calculated result atomically
        CLI->>QReport: render quality report
    end
    User->>CLI: aec report
    CLI->>Reports: render acceptance, installation, findings, and final status
    Reports-->>User: report paths; requirement statuses remain unchanged
```

The quality score is based on rubric criteria and evidence freshness. A missing, invalid, or stale evidence item can fail a criterion. Mandatory requirements and quality gates separately affect acceptance. `aec report` renders status from the registry and score; report generation does not promote or otherwise change requirement states.

### AEC-owned test and process lifecycle

~~~mermaid
sequenceDiagram
    actor Agent as Active AI agent
    participant CLI as aec test run
    participant Runner as AEC test runner
    participant Child as Test process scope
    participant State as AEC runtime/test-runs

    Agent->>CLI: aec test run --cwd PROJECT -- COMMAND
    CLI->>Runner: validate command and target
    Runner->>State: create run ID and ownership record
    Runner->>Child: launch without a shell in a private process scope
    Note over Runner,Child: Direct Chrome receives a unique temporary user-data-dir
    Child-->>Runner: test exit, failure, timeout, or interrupt
    Runner->>Child: stop remaining processes in this run only
    Runner->>State: record exit and cleanup result; remove temporary profile
    Runner-->>Agent: return only after cleanup verification
~~~

The wrapper is synchronous: the agent receives the test result only after AEC has attempted and verified teardown. POSIX runs use a new process group/session; Windows runs use a kill-on-close Job Object. Session records contain the run ID, working directory, executable name, process scope, exit result, and cleanup state, but not raw command arguments. A direct Chrome command gets a fresh temporary profile; an explicit profile outside that run is refused. The wrapper does not attach to or terminate an existing user Chrome process.

Browser contexts created by a client-managed MCP or browser tool remain owned by that provider. The agent must close only the context, tab, or session created for the current task through the provider's close operation. AEC never searches for Chrome by process name and never uses a global process kill.

For a user-requested test of an already-open Chrome page, the active client can use Chrome DevTools MCP `--auto-connect` when exposed and configured. Chrome Remote Debugging and its per-session approval remain user-controlled. The agent must verify the intended URL/title in the live page list before interacting; a blank or provider-owned page does not prove attachment to the user's browser. This opt-in path is documented in [integrations/browser-testing.md](integrations/browser-testing.md) and stays separate from `aec test run`'s temporary profile.

AEC also offers an explicit `aec browser setup|status|remove` lifecycle for a dedicated local Chrome DevTools MCP profile. Setup can register the pinned `chrome-devtools-mcp@1.16.0` package with installed Codex and Claude Code CLIs. The browser starts only on the first tool call, uses a persistent AEC-only profile, and closes after an idle timeout while preserving site logins. It uses local stdio and does not open a network debugging port. Setup is per device; the same profile may be reused by Codex or Claude, one browser process at a time. Chrome coverage is designed for Linux, macOS, and Windows but native runs on each OS must be verified separately. This integration controls browser pages only. It does not establish universal native application, display, video-editor, or remote-computer control. See [integrations/browser-testing.md](integrations/browser-testing.md).

### Optional desktop, browser, MCP, and image tools

```mermaid
sequenceDiagram
    actor User
    participant Client as Active AI client
    participant Skill as Relevant AEC skill
    participant Tool as Client-managed tool, if exposed
    participant OS as OS session or target app

    User->>Client: Request a named application action
    Client->>Skill: Route to a supported workflow
    Skill-->>Client: Check live tools, target, permission, and action scope
    opt tool is exposed and permitted
        Client->>Tool: perform the requested supported operation
        Tool->>OS: use the active session/backend boundary
        OS-->>Tool: return observed result or access error
        Tool-->>Client: return result
    end
    Client-->>User: report observed behavior, limits, and fallback
```

The AEC desktop skill requires live capability checks and starts with read-only discovery. Window listing and screenshots are separate capabilities from focus and input. A screenshot does not prove click, typing, or application-level success. If a capability is missing or blocked, the workflow reports it and uses an app-specific tool or user-operated steps only when available and authorized.

The integration report records a user-reported fresh VS Code Codex session on 2026-12-07: the desktop MCP doctor reported no blockers, window enumeration returned 11 windows via `cosmic-wayland`, and a separate screenshot call returned a 1920 × 528 PNG via `xdg-desktop-portal`. No click, typing, focus change, or saved screenshot was reported. This evidence is session-specific; it does not establish access to every installed app or input/control support.

For image work, the AEC image-generation skill routes through the image tool actually exposed by the active client. The tool returns a client-managed image; the user or agent then saves the selected asset inside the project and updates its consumers. AEC does not install an image model, API key, MCP server, or entitlement. The CLI/API route remains explicit opt-in only. See [integrations/image-generation.md](integrations/image-generation.md).

## State and persistence map

| Path | Contents | Main writer or owner |
|---|---|---|
| `config.toml` | AEC configuration | AEC setup/configuration workflows |
| `manifest.json`, `VERSION` | Installed component inventory and version | Release/install maintenance |
| `installation/registry.json` | Acceptance requirements, dependencies, evidence, and requirement states | AEC installation workflow; report generation reads it |
| `installation/quality-assessment.json` | Criterion definitions, outcomes, evidence references, review metadata, and gates | Quality assessment workflow |
| `installation/quality-score.json` | Latest calculated score, criterion results, and acceptance gates | `aec quality` |
| `installation/skills.json` | Managed skill source link, pins, rights metadata, AEC-authored metadata overrides, hashes, and timestamps | `aec setup --mode core-developer-trio|core-skills` and `aec skill add|update|remove|update-all` |
| `installation/managed-files.json` | Hash baseline for AEC-managed installation files | AEC update/install maintenance |
| `registry/projects.json` | Explicitly registered project paths and selected profile/classification | `aec init` and `aec adopt` |
| `backups/<timestamp>/` | Copies or symlink targets plus a manifest for supported AEC-managed changes | Backup, skill, quality migration/refresh, and update flows |
| `reports/` | Generated user, quality, integration, installation, acceptance, and final-status documents | `aec report`, `aec quality`, and specific assessment workflows |
| `runtime/test-runs/<run-id>/session.json` | Per-run process ownership, test exit result, and cleanup outcome; raw command arguments are omitted | `aec test run` |
| `${AEC_MEMORY_HOME}` or OS user data directory | `state.json`, per-session JSONL request points, compact gzip-compressed chat messages, content-addressed images, reports, and compressed per-session search indexes; defaults to macOS Application Support, Windows Local AppData, or Linux XDG data | `aec setup`, `aec memory`, and configured Codex/Claude lifecycle hooks |
| OS AEC state directory `/browser/chrome-profile/` | Dedicated persistent Chrome cookies, history, and site sessions for browser MCP; excluded from Git and AEC backup/rollback flows | `aec-browser` MCP launched by Codex or Claude; profile removal is manual |
| `images-render/` | Locally generated PNG/GIF/SVG review outputs; ignored by Git | Architecture render scripts |
| `skills/` | Shared skill sources, including managed additions | AEC skill installation and update workflows |

The chat-memory storage decision and migration consequences are recorded in [ADR 0001](docs/decisions/0001-jsonl-chat-memory.md) and [ADR 0002](docs/decisions/0002-compact-chat-memory.md). The local browser bridge decision is in [ADR 0003](docs/decisions/0003-local-browser-bridge.md).

AEC's registries and configuration are file-backed. JSON writes that update managed state use temporary files and atomic replacement where implemented. Skill changes use a staging directory and snapshots. Chat memory is an optional local JSONL store; normalized chat text is retained, embedded images are content-addressed and losslessly gzip-compressed when smaller, and reports keep counts and explicit outcomes without raw stdout/stderr. Per-session inverted indexes accelerate recall. Request-source text is kept once per original message. Its importer is a one-shot worker, not a persistent background service. AEC has no automatic project watcher.

## Command contracts and failure behavior

| Command family | Reads | Writes | Refusal or limit |
|---|---|---|---|
| `setup`, `sync`, `doctor` | AEC config, manifest, schema, global instruction and skill links; selected external upstreams for opt-in setup | `setup`/`sync` reconcile native AEC client files; the two selected external setup profiles may add pinned skill copies in external user data; `doctor` is diagnostic | Selection preflights exact names, rights, source pins, store, and conflicts; external fetch/write failures report `PARTIAL`; no setup proves live client activation |
| `subagent model list` | Relevant Codex/Claude user settings and profiles, Codex custom catalog JSON, Claude agent definitions and process/settings environment; Codex app-server model/list; GET requests to default Ollama/LM Studio loopback endpoints | None | Claude account picker is not queried; Codex catalog does not guarantee entitlement or worker compatibility; local runtime discovery covers only supported endpoints |
| `scan <path>` | Only the supplied project path and local registry for classification | None | Missing or non-directory path returns an error |
| `init <path>` | Supplied path and selected template | Project template files and project registry | Refuses non-empty target |
| `adopt <path>` | Supplied project path and selected template | Missing template docs and project registry unless read-only/dry-run | Preserves existing files; absent path is refused |
| `audit <path>` | Supplied project and its traceability evidence | None | Returns accepted/not accepted; no global sweep |
| `skill add|add-all|update|update-all|remove` | Local skill folder or saved HTTPS GitHub link, skill registry, managed hashes, link targets | Skill source, backups, registry, links | Unsafe/malformed archive, unsupported source host, incomplete bundle, conflicting links, or local edits stop the operation |
| `quality` | Assessment, requirement registry, referenced local evidence | Score and quality report unless dry-run; migration/refresh additionally update assessment after backup | Invalid evidence/schema or mandatory gates can keep acceptance incomplete |
| `report` | Requirement registry, latest quality score and report inputs | Generated status and acceptance reports | Rendering does not change requirement state |
| `memory setup|enable|disable|import|compact|search|show|export|delete` | Local Codex/Claude transcript files and AEC memory store | Local compact archive/index and only AEC-owned client hook entries | Client trust review may be required; native compaction settings are untouched; destructive compact migration and delete require explicit confirmation; export contains compact user/assistant messages and image references |
| `browser status|setup|remove` | Local Chrome availability, Node version, dedicated profile marker, and Codex/Claude user MCP configuration | Setup adds only the AEC-owned `aec-browser` MCP entry and local profile marker; remove deletes only an unchanged matching entry | Requires local Chrome, Node/npm (`npx`) with Node 20.19+, 22.12+, or 23+, and a supported client; uses a separate profile; does not attach to everyday Chrome or grant universal desktop access |
| `rollback` | AEC backup manifest and files | Restores only allowed AEC-managed or Codex paths | Refuses targets outside allowed roots or unsafe manifests |

Failure in a client integration is reported at that boundary. AEC does not silently switch to an unrelated tool or bypass OS, workspace, or client permission controls. For update and rollback, AEC uses trusted local sources and constrained targets rather than downloading arbitrary skill code.

## Architecture visuals

The Mermaid diagrams above and the written contracts in this document are the source of truth. PNG, GIF, and SVG render outputs are generated locally for review and are intentionally excluded from GitHub commits.

- `python3 scripts/render_aec_visual_guide.py` generates the seven detailed architecture guide diagrams.
- `python3 scripts/render_skill_visuals.py` generates skill catalog, prompt-routing, and master-poster visuals from the current skill inventory (requires Pillow).

Both scripts write to the ignored `images-render/` directory. A fresh clone can regenerate these local review assets when needed; their absence does not change AEC behavior or architecture documentation.

## Change points

- Add or revise a policy in `core/` and link it from the relevant global workflow.
- Add an AEC skill under `skills/<name>/SKILL.md`; use `aec skill` for lifecycle-managed additions, then inspect both global Codex link paths.
- Add an integration note under `integrations/` and link it from `integrations/README.md`; describe capability status only from observed behavior.
- Change a project profile under `templates/` and run the focused template checks when implementation changes.
- Keep the component manifest, quality evidence, and generated status reports consistent when their managed inputs or component structure change.

## Verification evidence and limits

- Task 9 local acceptance (2026-12-17): the focused bilingual routing/hooks command passed 5 selected test methods (AEC run `42da001ba2b940eca609ebe75abbe60c`, 5.555 seconds, cleanup complete), and the consolidated Linux suite passed **281 tests** (AEC run `a63a1544bc9c4979ac5f4aba3b43080f`, 112.241 seconds, cleanup complete). This verifies the current local Linux tree only.
- Task 11 Linux live acceptance (2026-12-17): bounded coordinator/worker activity was observed on Codex CLI `0.179.0-alpha.5.1` and VS Code Codex `0.178.0-alpha.5`, with Graphify-first dispatch and coordinator reconciliation evidence. The latest review leaves client-visible effective worker model and effort **UNVERIFIED**; do not infer them from local settings or session metadata. Five focused worker-profile regressions passed in AEC run `4ee59e8e9af44943a335beaf2e89413a`; `aec agents status --client codex` is CONFIGURED, and the worker profile stays model-neutral. Stable CLI `0.178.0` has no demonstrated native dispatch. Claude CLI is absent and native macOS/Windows checks remain NOT RUN; this is not an all-client/platform readiness claim.
- `aec scan ~/.config/ai-engineering` reported an existing, non-Git Python installation and no project instruction files. No source or runtime behavior was changed for this documentation and illustration update.
- Component responsibilities were checked against `scripts/aec`, `scripts/skill_manager.py`, `scripts/quality.py`, `manifest.json`, the Codex adapter, policy files, relevant AEC skills, and the integration report.
- Historical correction: Graphify was used on the selected `skills/` subtree (92 files; 14 code and 78 documents). Its output was initially stored under `skills/graphify-out/`; on 2026-12-15 the complete directory was relocated to external AEC graph storage keyed to that subtree. The historical health check reported 2 dangling-endpoint edges and parallel-edge collapses; treat graph relationships as leads and verify them against source. The agent API did not expose usage counters; Graphify zero values are recorded as placeholders and do not indicate zero token or monetary cost.
- The system/component diagram and runtime sequences are source-checked documentation. They do not prove that a fresh client session loaded every skill or that any optional MCP/browser/desktop/image tool is active.

## AEC change, test, and documentation lifecycle

This flow governs changes to AEC itself. It keeps each task tied to current Graphify evidence, the `testing-ai` branch, tests, and a concise architecture update. A blocked or incomplete check leaves the task open and the successor unprepared. A main-readiness report is evidence for review; it is not permission to update `main`.

Documentation follows the same authority order: `core/ENGINEERING_RULES.md` defines the AEC contract; `README.md` gives the public feature and installation overview; this file describes current mechanisms; setup and skill guides explain their own surfaces; dated update and verification records preserve results as of their stated revision. When a dated record differs from current behavior, keep the historical result and use the current code and parent architecture for present-day behavior. Project templates stay scoped to the project they enter.

The hosted portability matrix installs Git and Python before checkout in its Debian, Fedora, and Arch containers, then marks only `$GITHUB_WORKSPACE` as a safe Git directory for later benchmark reads. The exact trust step is needed because `actions/checkout` sets its safe-directory under a temporary `HOME` that the following test step does not keep. Checkout therefore preserves Git history, and the benchmark can read its candidate revision and committed baseline. Native GitHub-hosted runners already provide Git and the checkout trust configuration. This is a CI test-environment dependency; the AEC runtime does not require Git for its normal CLI or routing paths.

The `aec-architecture` and `aec-quality-assurance` skills provide component-scoped design and acceptance handoffs for this lifecycle: source-backed design, Mermaid deltas or unchanged-flow reasons, and coordinator-owned test and Graphify acceptance. They point back to this parent flow; skill routing alone does not prove live client activation or task acceptance.

Before opening or updating an AEC pull request, inspect its full diff against the target base. The title names the overall change, and the body lists every included feature and fix with the affected behavior, documentation/tests, exact refs, verification, Graphify state, rights/provenance impact, and blockers. Refresh the description after each push and keep merge authorization separate.

```mermaid
flowchart TD
    U["AEC change request"] --> G["Coordinator queries AEC Graphify"]
    G -->|READY/CURRENT| T["Create bounded task and acceptance evidence"]
    G -->|BLOCKED| X["Inspect source, coverage, query scope and retry evidence"]
    X -->|resolved| G
    T --> I["Implement on testing-ai"]
    I --> C["Run focused tests"]
    C -->|fail| F["Repair and rerun affected tests"]
    F --> C
    C -->|pass| D["Update parent, index, Mermaid record and README"]
    D --> SR["Recover only exact-owner stages at least one hour old"]
    SR --> R["Refresh affected AEC Graphify sources within 30 minutes per root and two hours per sweep"]
    R --> CAND["Recheck source hashes before atomic publication"]
    CAND -->|timeout, source race, pending or quota| S["Classify failure; preserve last known-good; list unfinished roots"]
    S -->|fixed source or config| R
    S -->|implementation repair needed| I
    CAND -->|published and CURRENT| Q["Run focused query and verify primary sources"]
    Q -->|BLOCKED| S
    Q -->|READY| V["Verify task evidence; prepare successor"]
    V -->|more tasks| T
    V -->|final task| Z["Run final integration tests and Graphify closeout"]
    Z --> E["Report exact refs, CI state, rights and blockers"]
    E --> P["Write full-scope PR title and feature summary"]
    P --> A{"Separate user authorization for a main action?"}
    A -->|No| H["Stay on testing-ai; main remains unchanged"]
    A -->|Yes, for one action| M["Perform only that authorized action"]
```

The matching update record and index live in [`docs/architecture-updates/`](docs/architecture-updates/INDEX.md). The record carries concise task and evidence pointers; detailed test output stays in the verification record or linked run artifacts.

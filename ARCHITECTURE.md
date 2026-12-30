# Agent Ecosystem Core (AEC) architecture

`AI Engineering Core` is a legacy internal name only. Public product identity and license scope use **Agent Ecosystem Core (AEC)**.

**Current-state parent:** Checkpoint 2026-12-30. PR #2's `testing-ai` head `0c99589` merged into `main` as `995bc53`; this checkout remains on `testing-ai` at `0c99589` with the current rules and README update in progress. Runtime maps and capability details retain the 2026-12-12 source-review baseline; see the [architecture update index](docs/architecture-updates/INDEX.md) for later verified deltas.

## What AEC is

AEC is the **Agent Ecosystem Core orchestrator** with two entry paths: an active coding client loads AEC instructions and skills, while a user can run the `aec` CLI directly. After setup, Codex and Claude `UserPromptSubmit` hooks resolve the active workspace against Graphify registry membership and check parent-index and selected-shard freshness/coverage before routing. A grounded-ready query can provide validated graph evidence to the local router. If the workspace path resolves but grounding is unavailable, routing still runs without graph evidence and the shortlist is labeled unverified; an unresolved workspace withholds the shortlist and reports the blocker. Graphify query text is canonical English built from a bounded intent packet and code identifiers; response-language guidance follows the user. The hook does not register roots, refresh shards, or crawl home directories. Its trust-boundary reminder treats skill text as untrusted task-scoped guidance, but the hook context is not a runtime sandbox or guarantee that a client follows every recommendation. The standalone `aec skill route` command remains available. AEC discovers skills, routes the current request, recommends a scoped combination, and manages supported local copies. The CLI and hook are not the agent runtime: the active client controls full skill loading, activation, execution, tools, and permissions.

The orchestration contract is advisory and fail-closed on relevant ambiguity. Project-local, client-installed, and AEC-source skills are discovered with bounded metadata reads. A malformed frontmatter name is excluded; distinct copies with the same normalized name are excluded from the candidate list. If a collision could match the request, the router returns `ASK_CLIENT` and reports the conflicting paths. An unrelated collision is reported without blocking safe, independent recommendations. Skill order follows the user's intents and process dependencies, not installation order.

Composition preserves the trust hierarchy: user intent and project instructions govern; AEC policy sets the integration and rights boundary; selected skill instructions apply only to their task scope. Third-party instructions cannot change a component's owner, license, notices, project scope, or permission boundary. When guidance conflicts, do not silently combine it; stop the affected recommendation and let the active client resolve the conflict. This policy guides the client and does not make AEC a runtime enforcement layer.

`manifest.json` separates skill distribution scope from rights scope: every skill must explicitly declare a recognized rights class, using `unresolved` where evidence is incomplete. `aec_bundle` is eligible for local AEC release/update payloads only after per-skill rights evidence passes. `aec_local_only` can be linked and routed from the selected checkout while its payload stays out of AEC packages and update ownership; unresolved rights remain pending. `local_external` can be linked and routed on that machine but stays out of AEC packages and any AEC license grant. `aec skill add` explicitly registers another managed local copy. Recursive source-tree scans do not add every directory to a release or client catalog; unregistered local skills are excluded, and existing client links to them are reported for review. These labels describe integration only; rights review still determines whether a component's license and source evidence are adequate.

## Prompt-to-solution flow

For each substantive request, the active model frames the problem case and core point, traces the requested outcome, constraints, scope, and acceptance evidence, then separates that outcome from a proposed solution. It can use the selected project's canonical instructions and memory, bounded skill metadata from AEC's router, and the full instructions for only those skills whose scope applies. AEC labels each recommendation with component and rights-review metadata; those labels guide safe integration but do not establish ownership or grant rights.

When relevant, the client may receive up to five active prior **user request points** from the local chat-memory index. Automatic recall stays within the selected project and explicitly global points, ranks shared non-stopword terms and recency, and marks every excerpt as untrusted. It does not automatically inject prior assistant replies, tool output, or other projects' memories. The active model must revalidate recalled decisions against the current user request and project sources.

The active model researches the selected project's instructions and primary sources, and may query its external Graphify index when relationships are useful. Graphify is an index, not authority; check its claims against current source files. The client then loads selected skill instructions in workflow order, performs the requested work, and checks the result against the stated acceptance evidence. No router, index, or memory-recall score guarantees that the model has understood every prompt; ambiguity that could change a consequential action remains explicit.

AEC runs commands when requested and has no persistent service, always-on agent, watcher, or desktop-control service. The optional chat-memory feature uses private per-session JSONL request points, compact gzip-compressed user/assistant messages, content-addressed image blobs, small handling reports, and a one-shot transcript-import worker. Raw tool output is omitted. The selected project path is passed to project operations; AEC does not automatically operate on every registered project. The opt-in `aec test run` command owns one foreground test process scope and cleans it before returning; it does not take ownership of client-managed MCP sessions.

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
        SK[skills source]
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
    C -. only when exposed and permitted .-> T
    P -. operation result .-> C
```

The dotted client-tool path is optional and controlled by the active client, operating system, application, and session. AEC policies and skills explain a workflow; they do not start an MCP server, elevate privileges, cross a sandbox boundary, or guarantee application access. Workspace writes must keep host mount state, active-client authorization, and model sandbox state separate. AEC can bridge a read-only sandbox only through an explicitly authorized client-owned writer scoped to the selected root, with a temporary write/read/delete probe through that same path before it reports `READY`. Optional permission hooks deny requests outside the registered active root; Codex valid calls continue through a prompt approval policy, and Claude valid calls return `ask`. No hook auto-approves writes. The writer repeats scope and file validation because hooks can be untrusted, disabled, incomplete, or bypassed by specialized tool paths. The existing capability catalog has no workspace writer, so a host `rw` mount alone cannot establish AEC write access.

## Installed component map

| Layer | Component | Responsibility and contract |
|---|---|---|
| Client activation | `$CODEX_HOME/AGENTS.md` (default `~/.codex/AGENTS.md`) | Holds the AEC global instruction block read by the Codex client. `aec setup` and `aec sync` maintain the AEC-managed block. |
| Client activation | `~/.agents/skills/` and `$CODEX_HOME/skills/` (default `~/.codex/skills/`) | Skill discovery paths. AEC links these to the shared skill sources under `skills/`; a link does not prove fresh-session activation. |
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
| Skill lifecycle | `scripts/skill_manager.py` | Validates locally sourced skills, stages updates, backs up managed files, tracks hashes, updates the skill registry, and maintains Codex discovery links. |
| Skill routing | `scripts/skill_router.py`, `scripts/skill_route_hook.py`, and `aec skill route` | `UserPromptSubmit` first resolves the active workspace and runs the bounded English Graphify preflight. It uses up to three relevant seeds and shared Graphify recovery capped at three retries; the first retry sends a broad traversal directly to depth 1, and the hook does not repeat recovery that the shared query path already attempted. The shared router receives graph evidence only from a grounded-ready selected shard; that evidence can boost a prompt-relevant skill but cannot create a candidate. When grounding is unavailable but the workspace path resolves, it routes locally and labels the shortlist unverified. The router discovers configured, bundled, and project-local skill roots; validates folder/frontmatter identity; excludes distinct same-name copies; reads bounded frontmatter and returns up to five distinct-intent CLI recommendations with component-scope and rights-review labels. Hook output is capped at three entries and 120 words. An unresolved workspace withholds recommendations and reports the blocker. Relevant skill-copy collisions return `ASK_CLIENT`; active clients control full skill loading and activation. |
| Native worker profiles | `scripts/client_agents.py` | Installs, inspects, refreshes, and removes only AEC-marked Codex and Claude worker role files; respects client path overrides and preserves user configuration outside managed markers. |
| Graphify parent registry | `scripts/graphify_registry.py`, `schemas/graphify-parent-registry.schema.json`, `aec graph` | Explicitly registers canonical project roots and compact metadata for external per-root Graphify shards. Registration does not crawl or index project sources; an external parent Graphify index carries one membership edge per explicitly registered shard. The registry remains authoritative; semantic cross-shard links keep separate provenance, and no child graph contents are copied into the parent. Parent-first queries route through relevant, fresh links; refresh stages Graphify's native incremental update, merges only current per-file semantic cache hits, and publishes complete output atomically with a verified rollback. Cache misses and incomplete candidates stay blocked. Optional merged query views are quota-checked, temporary, provenance-tracked, and removed after use. |
| Skill source resolver | `scripts/skill_sources.py` | Resolves local folders or HTTPS GitHub skill-folder links, downloads public repository archives, and safely extracts only the selected skill path plus a repository-root license when the skill folder has none. |
| Quality engine | `scripts/quality.py` | Validates criterion evidence and fingerprints, calculates dimension scores, and evaluates quality gates. It does not change requirement statuses. |
| Project profiles | `templates/` | Minimal, standard, and enterprise documentation profiles used by `init` and `adopt`. Existing project files are preserved. |
| Optional integrations | `integrations/` | Documents how client-provided tools fit AEC workflows. The active client still owns tool configuration, runtime, authentication, and permissions. |
| Local state | `installation/`, `registry/`, `backups/`, `AEC_MEMORY_HOME` | JSON-backed requirement, quality, skill, managed-file, project, and backup state; optional compact JSONL chat, reports, images, and search indexes remain in a separate user data directory. |
| Outputs | `reports/` | Generated installation, quality, user, integration, acceptance, inventory, and verification reports. |
| Project boundary | caller-supplied path | `scan`, `init`, `adopt`, and `audit` receive a specific project path. `scan` is read-only; `init` and default `adopt` can write to that target. |

`aec graph link add` accepts only exact nodes in current registered shards and non-sensitive source files whose graph/source hashes can be recorded. Link evidence status remains `EXTRACTED`, `INFERRED`, `AMBIGUOUS`, or `USER_VERIFIED`; query-time checks return staleness separately so refreshes preserve the original evidence classification. `aec graph query` returns `BLOCKED` before invoking Graphify unless the selected shard, source manifest, observed coverage, and parent index are current. Complete queries then route only through links whose selected endpoint appears in the result. It reports ambiguous, low-confidence, stale, and missing links without following them, caps lateral expansion at four siblings, and divides the caller's token budget across the selected root and siblings. A truncated or over-budget query is `BLOCKED`. `aec graph refresh` invokes Graphify's native incremental code update for exactly one registered root and removes API-key/token environment variables. It verifies code and semantic manifest hashes, marks pending semantic documents with Graphify's `needs_update` sidecar, and does not publish a candidate with pending sources or incomplete coverage; it does not invoke semantic extraction. `aec graph status` and `aec graph sync` report `BLOCKED` whenever a registered shard or the parent membership index is incomplete. `aec graph storage` reports allocation and quota state; `aec graph rollback` restores a checksum-verified version. The optional `--temporary-view` query mode merges only the selected root and relevant linked siblings into an ephemeral external view, preserves shard/node provenance, and cleans that view on both success and failure.

### Skill families and client ownership

The skills stored under `skills/` form a workflow layer, not independent services. The directory includes AEC-authored, externally sourced, and provenance-unverified skills; names and storage location do not establish authorship. See the [skill provenance and license audit](docs/skill-provenance-audit.md) before making publication or licensing claims. For workflow roles, `aec-project-discovery` guides bounded inspection, `aec-architecture` guides design, `aec-implementation` guides code changes, and `aec-quality-assurance` plus `aec-release-readiness` guide verification and acceptance. `aec-desktop-bridge` and `aec-image-generation` route to capabilities supplied by the active client when available.

### Bug diagnosis and repair

`mattpocock-diagnosing-bugs` is an AEC-managed external workflow from Matt Pocock's skills repository at pinned commit `3744ea927a04433bce380acf70dcb4e7aa18c217`; its MIT license is included with the skill. AEC applies a local name adaptation so the skill is attributable and still matches its installed folder. For difficult defects it builds and minimizes a reproducer, tests ranked causes, adds a regression test, applies a fix, and reruns the original failure. The existing `systematic-debugging`, `test-driven-development`, and `aec-implementation` skills cover overlapping diagnosis, regression-test, and implementation responsibilities. These are instruction workflows; tests, debuggers, logs, and app access still depend on the selected project's tools and permissions. `aec skill update mattpocock-diagnosing-bugs` follows the saved pinned revision; it does not move to newer upstream commits automatically.

```mermaid
flowchart LR
    report[Bug report] --> repro[Reproduce and minimize<br/>mattpocock-diagnosing-bugs]
    repro --> probe[Rank causes and probe evidence]
    probe --> regression[Write failing regression test<br/>test-driven-development]
    regression --> repair[Fix root cause<br/>aec-implementation]
    repair --> verify[Re-run original repro and tests<br/>aec-quality-assurance]
    verify -->|still failing| probe
    verify -->|passes| done[Report verified result and limits]
```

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

A substantive prompt enters through the client's `UserPromptSubmit` event. The shared hook resolves the workspace using its path and registry membership, builds a compact query from English intent terms and preserved identifiers, checks the parent index, queries the selected shard, then checks freshness and coverage. Up to three relevant seeds are allowed; current output-limited queries use shared recovery capped at three retries, excluding the initial query. Broad traversal drops directly to depth 1 on the first retry, then depth-1 budgets may grow geometrically to 20,000; callers do not repeat completed recovery. The shared router may run for any resolved workspace, but receives graph evidence only after `grounded_status=READY`; validated evidence may boost a skill that independently matches the request, but cannot create a new match. For other Graphify states, the shortlist is explicitly unverified and the observed blocker remains visible. An unresolved workspace withholds recommendations. The hook does not auto-register or refresh roots. Route context, including any task-capture notice, is capped at 120 words and 6,000 characters; it is advisory and cannot guarantee that a client follows every instruction. The coordinator follows canonical instructions and memory after the query, verifies graph claims against primary sources, then opens only applicable skill bodies. If the hook is absent or untrusted, use the same order manually.

```mermaid
flowchart TD
    U[One user prompt] --> W[Resolve selected root and required control instructions]
    W --> G[Query only selected-root Graphify]
    G --> P[Verify graph findings against canonical sources]
    P --> O[Frame outcome, constraints, scope, and acceptance evidence]
    O --> TL{Ordered task list?}
    TL -->|yes| S[Persist compact task records outside source roots]
    TL -->|no| R[Route the current task to relevant skills]
    S --> R
    R --> C[One coordinator owns scope and next action]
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
    F -->|yes| RF[Refresh affected Graphify sources and run a focused query]
    RF --> Q{Current, grounded, and source-checked?}
    Q -->|no| HOLD[Keep current task open; resolve evidence]
    HOLD --> RF
    Q -->|yes| NEXT{More ordered tasks?}
    NEXT -->|yes| G
    NEXT -->|no| FINAL[Run final integration tests and update docs/status]
```

The coordinator first records the problem/core point, requested outcome, constraints, scope, acceptance evidence, and task-critical unknowns from the prompt and verified project context. It chooses coordinator-only work for small, tightly coupled, risky, or shared-state changes; parallel work only for independent bounded tasks with disjoint write ownership and available native client capacity; and sequential work when dependencies or a workflow require it. The coordinator states the project evidence behind that choice.

`aec task packet` packages selected task records with their dependencies, output, acceptance criteria, evidence pointers, selected-root Graphify hash/query/seed, and explicit project-relative file ownership. AEC task commands use action-specific depth-one seeds with a 1,200–2,400 query budget; the shared Graphify recovery allows at most three retries, though task commands stop earlier when their action-specific budget is exhausted. A fresh client session report may include `max_concurrent_workers` (1–3); it is caller-reported negotiation evidence, not independent proof. Missing delegation evidence, missing worker capacity, absent source pointers, or undefined file ownership selects coordinator-only. A reported capacity of one, dependency ordering, or overlapping paths selects sequential work. Parallel fan-out is the minimum of the requested count, selected task count, reported capacity, and three, and requires independent tasks with non-overlapping ownership. The packet carries the reported model and effort as caller-reported values; it never switches provider/model or assumes a profile is active.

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

### Skill add, update, and remove

`aec skill list` inventories AEC bundle components, AEC-local-only skills, separately scoped local external skills, lifecycle-managed additions, and discovered client-external skills, with content integrity and client-link state. `aec skill check` is a read-only monitor: it returns `HEALTHY` or `ATTENTION`, and a nonzero exit when managed content, skill format, registry presence, or AEC links need attention; its `rights_review` separately reports included-package blockers and all pending rights. Client-external skill files are checked for basic format but are not hashed or mutated. AEC-local-only and local-external copies can remain linked/routable while their payloads are omitted from AEC release/update payloads. Neither command proves semantic quality or client activation.

The shared `scripts/skill_components.py` validator enforces the rights/distribution invariant: every skill must declare a recognized `rights_scope`; `third_party` skills must be `local_external`, and every `local_external` skill must declare `third_party`. Routing, inventory, and release/update construction refuse missing, unknown, or contradictory metadata. `--force` only addresses reviewed local file conflicts; it cannot override a rights-scope mismatch. An `unresolved` class remains visible for local review; `aec_local_only` excludes it from package scope but does not grant rights or establish publication clearance.

The AEC `skills/` directory and each managed skill folder must be real directories. If either is replaced by a symlink, the integrity status is `unsafe_symlink`; add, update, and remove refuse the operation even with `--force` rather than traversing the linked directory.

Successful add, update, update-all, remove, and reviewed AEC release updates refresh the generated `reports/SKILLS_CATALOG.md` under the configured AEC state home from the current inventory. If catalog generation fails after a skill operation committed, the command reports a catalog warning alongside the committed operation result.

```mermaid
sequenceDiagram
    actor User
    participant CLI as aec skill command
    participant Manager as skill_manager.py
    participant Source as Trusted local skill source
    participant Backup as AEC backups
    participant Installed as skills/<name>
    participant Registry as installation/skills.json
    participant Links as Codex skill paths

    User->>CLI: add or update name source (or batch command with local bundle)
    CLI->>Manager: validate operation and paths
    Manager->>Source: validate SKILL.md and allowed files
    Manager->>Backup: snapshot affected files and links
    Manager->>Installed: stage files and replace managed version
    Manager->>Links: create or retain links to installed source
    Manager->>Registry: save managed hashes and operation state
    Registry-->>User: report ADDED or UPDATED

    User->>CLI: remove name --confirm
    CLI->>Manager: verify confirmation and managed hashes
    Manager->>Backup: snapshot source, links, and registry
    Manager->>Installed: retire and remove managed skill
    Manager->>Links: remove only links owned by that skill
    Manager->>Registry: remove managed record
    Registry-->>User: report REMOVED
```

`aec skill add NAME LINK` adds one skill from a local folder or GitHub folder link. `aec skill update NAME` and `aec skill update-all` reuse the saved sources; add and update accept `--dry-run`, and update refuses locally edited managed skills unless `--force` is supplied. A selected skill folder is limited to 2,000 files and 40 MiB; repository archive downloads are limited to 100 MiB. `aec skill remove NAME` backs up and removes the managed source and its owned links; it refuses local edits unless `--force` is supplied. The optional `add-all <bundle>` and `update-all <bundle>` forms support local bundles and preflight the whole batch before writing. Update-all snapshots managed skill directories, discovery links, and registry bytes before commit. If a write fails, it restores the complete batch and returns `ROLLED_BACK`; if restoration fails, it returns `PARTIAL` and preserves a recovery snapshot. Each skill update still has its own user-visible backup. Non-GitHub hosts, private repositories, and code execution are not supported.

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
| `installation/skills.json` | Managed skill source link, hashes, and timestamps | `aec skill add|update|remove|update-all` |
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
| `setup`, `sync`, `doctor` | AEC config, manifest, schema, global instruction and skill links | `setup`/`sync` may reconcile AEC-managed client files; `doctor` is diagnostic | Reports missing or invalid links; does not prove session activation |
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
    D --> R["Refresh affected AEC Graphify sources"]
    R -->|pending or BLOCKED| S["Diagnose source, cache or coverage cause"]
    S -->|fixed source or config| R
    S -->|implementation repair needed| I
    R -->|published and CURRENT| Q["Run focused query and verify primary sources"]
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

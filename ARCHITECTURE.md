# AI Engineering Core architecture

**Status:** Reverse-engineered from the installed AEC 1.0.0 source and state observed on 2026-12-10. This describes the current implementation. Client integration examples do not guarantee that every client exposes every capability.

## What AEC is

AEC is a user-level engineering framework with two entry paths: an active coding client loads AEC instructions and skills, while a user can run the `aec` CLI directly. These paths share local AEC files, but the CLI is not the agent runtime and does not add permissions to the client.

AEC runs commands when requested. It has no database, always-on agent, watcher, or desktop-control service. The selected project path is passed to project operations; AEC does not automatically operate on every registered project.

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
        ST[(JSON registries and local state)]
        TM[templates and client adapters]
        RP[reports and evidence]
        CLI --> ROUTER
        ROUTER --> SM
        ROUTER --> QA
        ROUTER --> ST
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
    ROUTER -->|bounded operation on supplied path| P
    C -. only when exposed and permitted .-> T
    P -. operation result .-> C
```

The dotted client-tool path is optional and controlled by the active client, operating system, application, and session. AEC policies and skills explain a workflow; they do not start an MCP server, elevate privileges, cross a sandbox boundary, or guarantee application access.

## Installed component map

| Layer | Component | Responsibility and contract |
|---|---|---|
| Client activation | `$CODEX_HOME/AGENTS.md` (default `~/.codex/AGENTS.md`) | Holds the AEC global instruction block read by the Codex client. `aec setup` and `aec sync` maintain the AEC-managed block. |
| Client activation | `~/.agents/skills/` and `$CODEX_HOME/skills/` (default `~/.codex/skills/`) | Skill discovery paths. AEC links these to the shared skill sources under `skills/`; a link does not prove fresh-session activation. |
| AEC policy | `core/` | Global engineering, discovery, execution, security, product, documentation, architecture, context, and quality policies. |
| AEC workflows | `skills/` | Reusable workflows. Families include product/discovery, architecture/implementation, governance/quality/release, security/performance, UI/browser, desktop bridge, and image generation. Supporting skill references and templates live beside their `SKILL.md`. |
| Client guidance | `adapters/` | Codex and Claude setup and activation notes. These document client behavior; they do not add a client runtime or tool. |
| CLI entry | `~/.local/bin/aec` → `scripts/aec` | Python standard-library command entry. AEC resolves its installation root from the real CLI path; `AEC_HOME` can override it. The existing user-level location remains the default installed path. |
| Skill lifecycle | `scripts/skill_manager.py` | Validates locally sourced skills, stages updates, backs up managed files, tracks hashes, updates the skill registry, and maintains Codex discovery links. |
| Skill source resolver | `scripts/skill_sources.py` | Resolves local folders or HTTPS GitHub skill-folder links, downloads public repository archives, and safely extracts only the selected skill path plus a repository-root license when the skill folder has none. |
| Quality engine | `scripts/quality.py` | Validates criterion evidence and fingerprints, calculates dimension scores, and evaluates quality gates. It does not change requirement statuses. |
| Project profiles | `templates/` | Minimal, standard, and enterprise documentation profiles used by `init` and `adopt`. Existing project files are preserved. |
| Optional integrations | `integrations/` | Documents how client-provided tools fit AEC workflows. The active client still owns tool configuration, runtime, authentication, and permissions. |
| Local state | `installation/`, `registry/`, `backups/` | File-backed requirement, quality, skill, managed-file, project, and backup state. No database is used. |
| Outputs | `reports/` | Generated installation, quality, user, integration, acceptance, inventory, and verification reports. |
| Project boundary | caller-supplied path | `scan`, `init`, `adopt`, and `audit` receive a specific project path. `scan` is read-only; `init` and default `adopt` can write to that target. |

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

AEC-managed skill additions can use a local directory or a public HTTPS GitHub skill-folder link. The skill manager saves the source and installed-file hashes in `installation/skills.json`; `aec skill update NAME` and `aec skill update-all` reuse those saved sources. GitHub sources are archived, restricted to the selected skill folder, validated, and copied without executing their contents. If the selected folder has no license file, the resolver includes only the repository-root `LICENSE` (or `LICENSE.txt`) when present. Recorded local metadata and literal adaptations survive updates; tracked license files are preserved when an upstream folder later omits them. Pinned refs stay pinned; a mutable branch link follows that branch. Native client plugins, MCP servers, browser tools, desktop backends, image models, and their credentials remain client-managed.

## Runtime and command flows

### Client activation and skill discovery

```mermaid
sequenceDiagram
    actor User
    participant CLI as aec CLI
    participant Sync as setup/sync
    participant Global as ~/.codex/AGENTS.md
    participant Links as ~/.agents/skills and ~/.codex/skills
    participant Source as AEC skills source
    participant Client as Active Codex client

    User->>CLI: aec setup or aec sync
    CLI->>Sync: reconcile AEC-managed client files
    Sync->>Global: maintain AEC instruction block
    Sync->>Links: create or validate skill links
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

A normal engineering prompt starts the workflow in the active client. The client reads applicable project instructions, selects the primary workflow and other materially relevant skills, and keeps one coordinator responsible for scope, approvals, integration, and final verification. Skill selection and order are re-evaluated for each request using task relevance, governing instructions, and process dependencies. Process skills run in their required order before domain implementation skills, followed by relevant QA and release review. Installation order is not a priority ranking. Each task follows stricter sequencing required by its selected skills.

```mermaid
flowchart TD
    U[One normal user prompt] --> P[Read selected project instructions]
    P --> S[Select and load relevant workflow and domain skills]
    S --> C[One coordinating agent owns scope, approvals, integration, and verification]
    C --> D{Independent bounded tasks and safe parallel capacity?}
    D -->|yes, and active client exposes agent tools| A[Dispatch bounded child tasks through active client tools]
    A --> R[Review child results and resolve conflicts]
    D -->|no, unavailable, or unsafe| I[Continue inline or sequentially]
    I --> R
    R --> V[Integrate and verify the complete outcome]
```

The coordinator checks dependencies, overlapping files, shared services or accounts, and other mutable state before dispatch. Parallel children must have independent bounded scopes; they do not share mutable state. Each child receives the applicable project instructions, relevant skill references, authorized scope, dependencies, and a concrete output and evidence contract. The coordinator reviews every result and performs final verification. Workflows such as `subagent-driven-development` can require implementation tasks to run sequentially even when other tasks are independent.

This describes an instruction workflow, not an AEC runtime capability. AEC does not start agents, create client tools, grant permissions, dynamically reorder installed files, or guarantee that the active client supports delegation. Per-request order is a workflow decision made by the active agent from task relevance and dependencies. When agent tools or safe parallel capacity are unavailable, the coordinator works inline or sequentially and reports that fallback accurately. Project instructions, user authorization, client permissions, and sandbox boundaries continue to govern parent and child work.

### Project context preflight and memory lifecycle

Before substantial implementation, the active agent resolves the problem the user is solving, desired outcome, acceptance evidence, constraints/scope, relevant skill order, and task-critical unknowns. It reads canonical project memory and revalidates relevant claims against current sources. If a writable project has no usable memory, it records a concise verified baseline before implementation; read-only projects keep this context in-session, and lightweight work does not create new memory files. Prior user answers are reused, and questions are limited to unknowns that could change the action or its risk.

Project memory stays reviewable and project-local. AEC's minimal profile points to `PROJECT.md` and `STATUS.md`; standard/enterprise profiles start at `docs/PROJECT_INDEX.md` and route to authoritative product, architecture, decision, issue, and handoff files. On `aec init` or an explicitly selected writable `aec adopt`, AEC installs or refreshes only the marked AEC instruction block in that project's `AGENTS.md`, preserving surrounding user text and file mode. `--read-only` and `--dry-run` do not write. Existing registered projects are not traversed automatically; rerun `aec adopt PATH` in each selected project to refresh its block.

For substantial diagnosis, the agent keeps a concise record of attempted actions, results, and current hypotheses, then uses new evidence instead of repeating an unchanged failed attempt. It aims to complete diagnosis, repair, and verification in the same user task when evidence and access allow; it does not promise one-pass success when blockers remain. After a verified feature or workflow change, it updates canonical project memory with changed behavior and verification. If Graphify indexes affected sources, it uses the native incremental update on those sources and runs a focused query tied to the user's core problem, checking the result against primary sources. Absent, excluded, or oversized graphs are reported as limits rather than called synchronized.

Graphify availability and a project's graph are separate checks. When a graph materially helps substantial work, the agent checks the CLI and active-client skill. Install Graphify in the user profile from the official source when network and permissions allow; Codex uses `graphify install --platform codex`, never `--project`. Store each graph outside the product at `${XDG_DATA_HOME:-~/.local/share}/ai-engineering/graphs/<project-key>/graphify-out`, where the key is SHA-256 of the canonical project root. Run native Graphify on the selected product root with `--out <external graph workspace>`; it reads product sources and writes `graphify-out/` externally. Query/update the same external graph explicitly. No Graphify output, skill registration, or runtime dependency belongs in the product repository by default. Product `AGENTS.md`/`CLAUDE.md` and its own canonical Markdown flow remain authoritative. If external AEC storage is unavailable, report the blocker without falling back to product-local output. Lightweight work does not trigger installation or graph builds. If installation is blocked, continue with bounded direct discovery and report that limit.

For every verified feature or schema change, update canonical project memory and ensure an external AEC graph exists: incrementally refresh only affected indexed sources or create a graph in the external AEC store when absent, following Graphify's corpus warning and scope workflow. Query the user's core problem and verify graph results against project sources. The graph is an index; project `AGENTS.md`/`CLAUDE.md` and canonical Markdown remain authoritative. Exclude secrets and sensitive files, and do not send project content to another model/API without authorization.

A later session reads project memory as an index and revalidates relevant facts against current source, tests, and observed behavior. AEC does not create a hidden model-memory store or treat Graphify as product truth. The instructions guide a client; they cannot technically intercept code execution unless that client exposes and AEC separately configures a supported hook.

```mermaid
flowchart TD
    U[Short or detailed prompt] --> W[Resolve selected workspace, product, and domain]
    W --> M[Read project instructions and canonical memory]
    M --> C[Read relevant product sources and select skills]
    C --> GF{Would Graphify materially help?}
    GF -->|yes| GA{CLI and active-client skill available?}
    GA -->|no| GI[Install from official source if allowed; verify]
    GA -->|yes| GP[Use external AEC graph or native corpus and scope workflow]
    GI --> GP
    GP --> G
    GF -->|no| G[Check problem, desired outcome, acceptance evidence, scope, and unknowns]
    G -->|Critical unknown| Q[Ask one focused question]
    Q --> W
    G -->|Memory missing and writable| B[Write concise verified baseline]
    B --> X
    G -->|Context sufficient| X[Execute smallest in-scope action]
    X --> V[Verify result against request and project behavior]
    V -->|Failed check| X
    V -->|Verified feature or workflow change| P[Update canonical memory]
    P --> Q[Incrementally update external AEC graph sources and query core problem]
    Q --> N[Next session reads project memory and rediscovers external graph]
    V -->|No durable change| N
```

### Prompt execution lifecycle

```mermaid
flowchart LR
    U[User sends prompt] --> W[Resolve selected workspace and user's problem]
    W --> C[Read instructions, project memory, and relevant sources]
    C --> B{Usable memory present?}
    B -->|No, writable and substantial| I[Write concise verified baseline]
    B -->|Yes or read-only| S[Client selects task-relevant skills]
    I --> S
    S --> G[Preflight desired outcome, acceptance evidence, constraints, and unknowns]
    G -->|Critical unknown| Q[Ask one focused question]
    Q --> W
    G -->|Context sufficient| O[One coordinator scopes and organizes work]
    O --> T[Diagnose and act; reuse answers, do not repeat unchanged failures]
    T --> V[Verify result against request and project behavior]
    V --> D{Acceptance checks pass?}
    D -->|no, evidence permits| O
    D -->|blocked| R[Report evidence, unknowns, and blocker]
    D -->|yes, feature or flow changed| M[Update canonical memory]
    M --> F[Incrementally refresh affected Graphify sources; query core problem]
    F --> R
    D -->|yes, no durable change| R
```

The review step checks the work against the request and acceptance evidence. When a check fails, the coordinator uses new evidence to choose the next action and avoids repeating the same failed step unchanged. AEC aims to finish in the current task but reports blockers rather than promising a one-pass result. Project memory and affected Graphify sources are updated after verified feature/workflow changes. The client owns prompt execution and skill activation; AEC cannot guarantee that a tool is exposed or a check passes. The animation highlights each lifecycle phase.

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

Additional skills join only when their triggers apply: `aec-project-discovery` for unfamiliar repositories, `aec-product-requirements` for new product scope, `aec-architecture` for consequential design choices, `writing-plans`/`executing-plans` for multi-step plans, debugging skills for defects, and code-review skills when requesting or responding to review. The complete installed inventory and descriptions are in [`reports/SKILLS_CATALOG.md`](reports/SKILLS_CATALOG.md).

### Project discovery, initialization, and adoption

```mermaid
flowchart TD
    A[User chooses a project path] --> B[aec scan path]
    B --> C[Classify and inspect selected path]
    C --> D{Next operation?}
    D -->|inspect only| E[Return scan result; no project write]
    D -->|new project| F{Target empty?}
    F -->|yes| G[Copy selected profile]
    F -->|no| H[Refuse init; use adopt]
    D -->|existing project| I{Read-only or dry run?}
    I -->|yes| J[Inspect only; report no writes]
    I -->|no| K[Copy missing profile files; preserve existing files]
    G --> N[Install marked project memory habit]
    K --> N
    N --> L[Register explicit project path]
    D -->|audit| M[Audit selected project and report result]
```

`scan` reports classification and evidence without writing project files. `init` refuses a non-empty target. `adopt --read-only` and `--dry-run` do not write. A normal `init` or `adopt` copies missing profile files and ensures one marked AEC memory habit in the selected project's `AGENTS.md`; existing user text and file mode are preserved. Repeating adoption does not duplicate the block. Partial or duplicated markers are rejected, and symlinked `AGENTS.md` files are left untouched with a message. The operation then records the selected project in `registry/projects.json`. `audit` evaluates the supplied project and returns its result; it does not automatically traverse all registered paths. To seed an older registered project, explicitly rerun `aec adopt PATH` for that project.

### Skill add, update, and remove

`aec skill list` inventories AEC built-ins, lifecycle-managed additions, and discovered external skills, with content integrity and client-link state. `aec skill check` is a read-only monitor: it returns `HEALTHY` or `ATTENTION`, and a nonzero exit when managed content, skill format, registry presence, or AEC links need attention. External skill files are checked for basic format but are not hashed or mutated. Neither command proves semantic quality or client activation.

The AEC `skills/` directory and each managed skill folder must be real directories. If either is replaced by a symlink, the integrity status is `unsafe_symlink`; add, update, and remove refuse the operation even with `--force` rather than traversing the linked directory.

Successful add, update, update-all, remove, and reviewed AEC release updates refresh `reports/SKILLS_CATALOG.md` from the current inventory. If catalog generation fails after a skill operation committed, the command reports a catalog warning alongside the committed operation result.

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
| `images-render/` | Supporting PNG/GIF and SVG architecture visuals; regenerated from scripts and described here | Architecture documentation workflow |
| `skills/` | Shared skill sources, including managed additions | AEC skill installation and update workflows |

AEC state is file-backed. JSON writes that update managed state use temporary files and atomic replacement where implemented. Skill changes use a staging directory and snapshots. There is no database, background service, or automatic project watcher.

## Command contracts and failure behavior

| Command family | Reads | Writes | Refusal or limit |
|---|---|---|---|
| `setup`, `sync`, `doctor` | AEC config, manifest, schema, global instruction and skill links | `setup`/`sync` may reconcile AEC-managed client files; `doctor` is diagnostic | Reports missing or invalid links; does not prove session activation |
| `scan <path>` | Only the supplied project path and local registry for classification | None | Missing or non-directory path returns an error |
| `init <path>` | Supplied path and selected template | Project template files and project registry | Refuses non-empty target |
| `adopt <path>` | Supplied project path and selected template | Missing template docs and project registry unless read-only/dry-run | Preserves existing files; absent path is refused |
| `audit <path>` | Supplied project and its traceability evidence | None | Returns accepted/not accepted; no global sweep |
| `skill add|add-all|update|update-all|remove` | Local skill folder or saved HTTPS GitHub link, skill registry, managed hashes, link targets | Skill source, backups, registry, links | Unsafe/malformed archive, unsupported source host, incomplete bundle, conflicting links, or local edits stop the operation |
| `quality` | Assessment, requirement registry, referenced local evidence | Score and quality report unless dry-run; migration/refresh additionally update assessment after backup | Invalid evidence/schema or mandatory gates can keep acceptance incomplete |
| `report` | Requirement registry, latest quality score and report inputs | Generated status and acceptance reports | Rendering does not change requirement state |
| `rollback` | AEC backup manifest and files | Restores only allowed AEC-managed or Codex paths | Refuses targets outside allowed roots or unsafe manifests |

Failure in a client integration is reported at that boundary. AEC does not silently switch to an unrelated tool or bypass OS, workspace, or client permission controls. For update and rollback, AEC uses trusted local sources and constrained targets rather than downloading arbitrary skill code.

## Architecture visuals

The Mermaid diagrams above are the editable source of truth. The existing and detailed raster visuals are supporting views; labels or visual emphasis in an image do not replace source-level contracts.

### Detailed visual guide (Bahasa Indonesia)

These seven diagrams explain the documented AEC structure from the user's prompt to project work, memory, verification, and client boundaries. PNGs are easy to view; matching SVG files are editable vectors. Regenerate the set with `python3 scripts/render_aec_visual_guide.py`. The written contracts in this document remain authoritative if a visual is simplified.

#### 1. Peta struktur AEC

Shows how the user, active client, AEC policies and workflows, selected project, optional client tools, local AEC state, and external Graphify storage relate.

![Peta struktur AEC](images-render/aec-guide-01-system-map.png) [SVG yang bisa diedit](images-render/aec-guide-01-system-map.svg)

#### 2. Satu prompt sampai selesai

Follows a request from intent and project context through skill selection, action, verification, memory update, and reporting. It includes the repair loop when evidence shows the result is not ready.

![Siklus satu prompt](images-render/aec-guide-02-prompt-lifecycle.png) [SVG yang bisa diedit](images-render/aec-guide-02-prompt-lifecycle.svg)

#### 3. Bagaimana skill dipilih

Explains dynamic skill matching, process and domain workflows, coordination, and final QA without treating installation order as a priority ranking.

![Routing skill AEC](images-render/aec-guide-03-skill-routing.png) [SVG yang bisa diedit](images-render/aec-guide-03-skill-routing.svg)

#### 4. Memori proyek dan lokasi graph

Separates project-owned canonical memory, global AEC policy/state, and each project's external Graphify graph.

![Memori dan penyimpanan graph](images-render/aec-guide-04-memory-and-graph-storage.png) [SVG yang bisa diedit](images-render/aec-guide-04-memory-and-graph-storage.svg)

#### 5. Saat fitur atau skema berubah

Shows the verified-change loop: update canonical memory, create an external graph if absent, refresh affected sources, query the original issue, and check results against project sources.

![Sinkronisasi fitur dan skema](images-render/aec-guide-05-feature-schema-sync.png) [SVG yang bisa diedit](images-render/aec-guide-05-feature-schema-sync.svg)

#### 6. Batas keamanan dan kemampuan

Clarifies which rules AEC provides, what project instructions govern, and what permissions and tools remain controlled by the active client and operating system.

![Batas keamanan AEC](images-render/aec-guide-06-security-boundaries.png) [SVG yang bisa diedit](images-render/aec-guide-06-security-boundaries.svg)

#### 7. Peta perintah AEC

Summarizes the CLI command families and their read/write boundaries, including project discovery, adoption, skill management, quality reporting, and rollback.

![Peta perintah AEC](images-render/aec-guide-07-cli-state-map.png) [SVG yang bisa diedit](images-render/aec-guide-07-cli-state-map.svg)

### Consolidated architecture poster

This single poster combines the system boundaries, component map, project-local canonical memory, external AEC Graphify storage, client and skill lifecycle, selected-project commands, per-prompt flow, verified feature/schema memory-and-graph refresh, quality/reporting path, and installed skill groups. The client still owns skill activation, permissions, and optional tools; the poster describes documented AEC guidance rather than claiming live capability.

![AEC master architecture poster](images-render/aec-master-architecture.png)

Editable vector source: [`aec-master-architecture.svg`](images-render/aec-master-architecture.svg). Regenerate the poster and skill visuals from the current skill inventory with `python3 scripts/render_skill_visuals.py` (requires Pillow).

### Existing overview

![AEC system structure overview](images-render/aec-system-overview.png)

![AEC runtime flow and permission boundaries](images-render/aec-runtime-flow.png)

![Animated AEC runtime flow](images-render/aec-runtime-flow.gif)

### Detailed architecture and flow

![Detailed AEC architecture](images-render/aec-detailed-architecture.png)

![Detailed AEC runtime flow](images-render/aec-detailed-runtime-flow.png)

![Animated detailed AEC runtime flow](images-render/aec-detailed-runtime-flow.gif)

### Prompt execution while a request runs

The editable diagram below is the source for the prompt lifecycle illustration and animation.

![Prompt execution lifecycle source diagram](images-render/prompt-execution-flow.svg)

![Prompt execution lifecycle](images-render/prompt-execution-flow.png)

![Animated prompt execution lifecycle](images-render/prompt-execution-flow.gif)

### Skill catalog and routing

These skill visuals and the master poster are generated from the current `aec skill list` inventory. The catalog groups every installed skill by purpose; the routing view shows how the active client selects relevant skills for each request. They document workflow guidance and do not imply that AEC controls client activation or tool access. Regenerate the editable SVG, PNG, and routing GIF files after skill inventory changes with `python3 scripts/render_skill_visuals.py` (requires Pillow).

![All installed AEC skill workflows grouped by purpose](images-render/skills-architecture.png)

![Per-request skill routing and client capability boundary](images-render/skill-request-flow.png)

![Animated per-request skill routing](images-render/skill-request-flow.gif)

## Change points

- Add or revise a policy in `core/` and link it from the relevant global workflow.
- Add an AEC skill under `skills/<name>/SKILL.md`; use `aec skill` for lifecycle-managed additions, then inspect both global Codex link paths.
- Add an integration note under `integrations/` and link it from `integrations/README.md`; describe capability status only from observed behavior.
- Change a project profile under `templates/` and run the focused template checks when implementation changes.
- Keep the component manifest, quality evidence, and generated status reports consistent when their managed inputs or component structure change.

## Verification evidence and limits

- `aec scan ~/.config/ai-engineering` reported an existing, non-Git Python installation and no project instruction files. No source or runtime behavior was changed for this documentation and illustration update.
- Component responsibilities were checked against `scripts/aec`, `scripts/skill_manager.py`, `scripts/quality.py`, `manifest.json`, the Codex adapter, policy files, relevant AEC skills, and the integration report.
- Graphify was used on the selected `skills/` subtree (92 files; 14 code and 78 documents). It produced a skills graph and report under `skills/graphify-out/`. The health check reported 2 dangling-endpoint edges and parallel-edge collapses; treat graph relationships as leads and verify them against source. The agent API did not expose usage counters; Graphify zero values are recorded as placeholders and do not indicate zero token or monetary cost.
- The system/component diagram and runtime sequences are source-checked documentation. They do not prove that a fresh client session loaded every skill or that any optional MCP/browser/desktop/image tool is active.

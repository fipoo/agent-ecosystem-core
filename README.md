# Agent Ecosystem Core (AEC)

Local-first orchestration for coding agents.

[Development Preview] [Python 3.11+] [CI]

## Core Features

- **Graphify-first context:** query the selected project's external graph before planning. Parent membership and verified semantic links stay distinct.
- **Intent-routed skills:** recommend task-matching AEC and registered external skills; the client owns activation and permissions.
- **Three setup profiles:** Native AEC, Core Developer Trio, or exact-name Core Skills.
- **Coordinated QA:** assign scope and owners, verify each task, then refresh affected Graphify sources.
- **Portable tools:** project discovery, native worker profiles, context support, usage measurement, cross-platform Graphify locks, and optional browser integrations.

Third-party skill payloads and licenses stay in the external per-user store, outside AEC's source and release payload.

## How It Works

1. Resolve the project and query its registered Graphify shard before project analysis. First setup registers only AEC; other roots need explicit registration.
2. Read canonical instructions, build a compact intent packet, and route up to five matching skill recommendations. The client controls activation.
3. The coordinator picks coordinator-only, sequential, or parallel work. Parallel work requires independent tasks and fresh client capacity, capped at three workers.
4. Reconcile worker results, run required checks, fix failures, and accept each task before preparing the next.
5. Refresh affected Graphify sources, run a focused query, update the project record, and report the result or blocker.

The Graphify CLI and current selected-root graph are mandatory; the client Graphify skill is optional. If the CLI is missing, do not install Graphify or skills automatically; report the blocker. Unregistered roots and incomplete refreshes also stay visible. AEC does not scan for projects.

The client chooses the model and controls skill loading, tools, permissions, and worker capacity. Setup files alone do not prove activation.

Add another project with `python3 scripts/aec graph register /path/to/project`; `python3 scripts/aec graph sync` processes registered roots only. See [installation](docs/INSTALLATION.md) and [Graphify discovery](core/PROJECT_DISCOVERY.md).

## Before and after & skill maps

Diagram 1 compares the earlier four-step README with today's documented flow; it does not claim a runtime change. Diagrams 2–3 map 16 AEC skills and 27 external entries (24 AEC-managed, 3 client-external). Shared phase anchors and `SHARED_SHORTLIST` connect the maps. Nodes are conditional candidates, not automatic runs.

### 1. Before and after AEC request flow

```mermaid
flowchart TD
    subgraph BEFORE["BEFORE — earlier README's four-step summary"]
        B1["Resolve project and query Graphify"] --> B2["Read instructions; build intent; route skill names"]
        B2 --> B3["Plan bounded work; verify acceptance; update project record"]
        B3 --> B4["Refresh affected graph sources and report"]
    end

    subgraph AFTER["AFTER — current AEC orchestration flow"]
        USER["User request"] --> ROOT["Resolve selected project root"]
        ROOT --> GRAPH["Query selected-root external Graphify CLI graph"]
        GRAPH --> REGISTRY{"Graphify CLI available and root registered?"}
        REGISTRY -->|no| BLOCK["Report blocker; do not install or scan for projects"]
        REGISTRY -->|yes| READY{"Selected graph and parent READY/CURRENT?"}
        READY -->|yes| RULES["Read canonical project instructions"]
        READY -->|no| REPAIR["Run bounded native refresh for the registered root"]
        REPAIR --> REQUERY["Run focused Graphify query"]
        REQUERY -->|ready| RULES
        REQUERY -->|still incomplete| GRAPH_BLOCK["Report blocker; no grounded-completion claim"]
        RULES --> INTENT["Build compact intent packet"]
        INTENT --> ROUTER["AEC intent and task-phase router"]
        ROUTER -->|matching phase| PH_DISC["PH_DISC — Discover"]
        ROUTER -->|matching phase| PH_DESIGN["PH_DESIGN — Requirements and design"]
        ROUTER -->|matching phase| PH_PLAN["PH_PLAN — Plan and coordinate"]
        ROUTER -->|matching phase| PH_BUILD["PH_BUILD — Implement and diagnose"]
        ROUTER -->|matching phase| PH_VERIFY["PH_VERIFY — Review and accept"]
        ROUTER -->|matching phase| PH_UI["PH_UI — Interface and media"]
        ROUTER -->|matching phase| PH_PLATFORM["PH_PLATFORM — Platform and tools"]
        ROUTER -->|matching phase| PH_GRAPH["PH_GRAPH — Graph knowledge request"]
        ROUTER -->|matching phase| PH_CAREER["PH_CAREER — Career profile"]
        ROUTER -->|matching phase| PH_SKILL["PH_SKILL — Skill and session health"]
        ROUTER -->|matching phase| PH_DOCS["PH_DOCS — Technical documentation"]
        PH_DISC & PH_DESIGN & PH_PLAN & PH_BUILD & PH_VERIFY & PH_UI & PH_PLATFORM & PH_GRAPH & PH_CAREER & PH_SKILL & PH_DOCS --> CANDIDATES["Eligible skill candidates; see maps 2 and 3"]
        CANDIDATES --> SHARED_SHORTLIST["Rank and deduplicate; maximum five recommendations"]
        SHARED_SHORTLIST --> CLIENT{"Client loads and activates a recommendation?"}
        CLIENT -->|yes| GUIDANCE["Apply task-scoped skill guidance within AEC and project rules"]
        CLIENT -->|no or unknown| BASE["Continue under user, project, and AEC rules; activation unverified"]
        GUIDANCE --> PLAN["Coordinator defines task owners, dependencies, and acceptance evidence"]
        BASE --> PLAN
        PLAN --> MODE{"Choose work mode from task coupling and live client capacity"}
        MODE -->|small or coupled| COORD["Coordinator-only work"]
        MODE -->|dependent items| SEQ["Sequential work; accept each item before the next"]
        MODE -->|independent and client capacity available| PACKET["Bounded worker packets: graph/source evidence, scope, owner, dependencies, output, risks, proposed tests"]
        PACKET --> DISPATCH["Dispatch at most three native workers"]
        DISPATCH --> PROPOSAL["Workers return bounded results and test proposals"]
        PROPOSAL --> RECONCILE["Coordinator reconciles proposals; proposed tests are not test results"]
        COORD & SEQ & RECONCILE --> WORK["Perform authorized work"]
        WORK --> QA["Coordinator verifies acceptance and runs required tests"]
        QA -->|fail| FIX["Repair and rerun affected checks"]
        FIX --> QA
        QA -->|pass| RECORD["Record this accepted task"]
        RECORD --> MORE{"More task-list items?"}
        MORE -->|yes| PLAN
        MORE -->|no| REFRESH["Refresh only affected Graphify sources"]
        REFRESH --> QUERY["Run focused query and verify against primary sources"]
        QUERY --> FINAL{"Graph current, grounded, and acceptance evidence complete?"}
        FINAL -->|yes| RESULT["Report verified result and next action"]
        FINAL -->|no| PARTIAL["Keep PARTIAL/BLOCKED; record reason; do not prepare successor"]
    end
```

### 2. AEC-owned skills

Edges show conditional recommendations. The coordinator owns task acceptance.

```mermaid
flowchart LR
    subgraph AEC_PHASES["Shared task-phase anchors"]
        PH_DISC["DISC<br/>Discover and frame"]
        PH_DESIGN["DESIGN<br/>Requirements and design"]
        PH_PLAN["PLAN<br/>Plan and coordinate"]
        PH_BUILD["BUILD<br/>Implement and diagnose"]
        PH_VERIFY["VERIFY<br/>Review and accept"]
        PH_UI["UI<br/>Interface and media"]
        PH_PLATFORM["PLATFORM<br/>Platform and tools"]
        PH_GRAPH["GRAPH<br/>Graph knowledge request"]
        PH_CAREER["CAREER<br/>Career profile"]
        PH_SKILL["SKILL<br/>Skill and session health"]
        PH_DOCS["DOCS<br/>Technical documentation"]
    end
    subgraph AEC_SKILLS["AEC source-tree skills — 16"]
        A_DISCOVERY["aec-project-discovery"]
        A_CONTEXT["aec-context-efficiency"]
        A_PRODUCT["aec-product-requirements"]
        A_ARCH["aec-architecture"]
        A_GOV["aec-engineering-governance"]
        A_SECURITY["aec-security-performance"]
        A_IMPL["aec-implementation"]
        A_QA["aec-quality-assurance"]
        A_RELEASE["aec-release-readiness"]
        A_UIUX["aec-uiux-browser"]
        A_IMAGE["aec-image-generation"]
        A_ENV["aec-dev-environment"]
        A_LINUX["aec-linux-diagnostics"]
        A_DESKTOP["aec-desktop-bridge"]
        A_CAREER["aec-career-profile"]
        A_GAP["aec-skill-gap"]
    end
    PH_DISC --> A_DISCOVERY & A_CONTEXT
    PH_DESIGN --> A_PRODUCT & A_ARCH & A_GOV & A_SECURITY
    PH_BUILD --> A_IMPL
    PH_VERIFY --> A_QA & A_RELEASE
    PH_UI --> A_UIUX & A_IMAGE
    PH_PLATFORM --> A_ENV & A_LINUX & A_DESKTOP
    PH_CAREER --> A_CAREER
    PH_SKILL --> A_GAP
    PH_DOCS -. writing and review candidates are in the external map .-> SHARED_SHORTLIST
    PH_PLAN -. no AEC-owned planning skill; see external map .-> SHARED_SHORTLIST
    PH_GRAPH -. CLI gate is process-level; optional skill is in external map .-> SHARED_SHORTLIST
    A_DISCOVERY & A_CONTEXT & A_PRODUCT & A_ARCH & A_GOV & A_SECURITY & A_IMPL & A_QA & A_RELEASE & A_UIUX & A_IMAGE & A_ENV & A_LINUX & A_DESKTOP & A_CAREER & A_GAP --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>ranked, maximum five"]
    SHARED_SHORTLIST --> CLIENT["Active client controls skill loading and activation"]
    CLIENT --> QA["Coordinator-owned task acceptance"]
```

### 3. External skills

Managed third-party payloads and terms stay in the external user store. Three client-external entries come from client discovery. The optional `graphify` skill never replaces diagram 1's CLI gate.

```mermaid
flowchart LR
    subgraph EXT_PHASES["Shared task-phase anchors"]
        PH_DISC["DISC<br/>Discover and frame"]
        PH_DESIGN["DESIGN<br/>Requirements and design"]
        PH_PLAN["PLAN<br/>Plan and coordinate"]
        PH_BUILD["BUILD<br/>Implement and diagnose"]
        PH_VERIFY["VERIFY<br/>Review and accept"]
        PH_UI["UI<br/>Interface and media"]
        PH_PLATFORM["PLATFORM<br/>Platform and tools"]
        PH_GRAPH["GRAPH<br/>Graph knowledge request"]
        PH_CAREER["CAREER<br/>Career profile"]
        PH_SKILL["SKILL<br/>Skill and session health"]
        PH_DOCS["DOCS<br/>Technical documentation"]
    end
    subgraph MANAGED["AEC-managed external skills — 24"]
        E_ANTISLOP["antislop"]
        E_BRAINSTORM["brainstorming"]
        E_DESIGN["design-taste-frontend"]
        E_DIAGNOSE["diagnosing-superpowers"]
        E_DISPATCH["dispatching-parallel-agents"]
        E_EXECUTE["executing-plans"]
        E_FINISH["finishing-a-development-branch"]
        E_MATT["mattpocock-diagnosing-bugs"]
        E_PONYTAIL["ponytail"]
        E_RECEIVE["receiving-code-review"]
        E_REQUEST["requesting-code-review"]
        E_SUBAGENT["subagent-driven-development"]
        E_DEBUG["systematic-debugging"]
        E_TDD["test-driven-development"]
        E_WORKTREE["using-git-worktrees"]
        E_SUPER["using-superpowers"]
        E_VERIFY["verification-before-completion"]
        E_PLAN["writing-plans"]
        E_SKILLS["writing-skills"]
        E_TWPM["technical-writing-pro-max"]
        E_README["readme-and-release-writer"]
        E_PROSE["prose-editor"]
        E_HUMANIZER["docs-humanizer"]
        E_ACCURACY["accuracy-verifier"]
    end
    subgraph CLIENT_EXTERNAL["Client-external skills — 3"]
        X_CLI["cli-hub-meta-skill"]
        X_GRAPHIFY["graphify"]
        X_LINKEDIN["linkedin-profile-editor"]
    end
    PH_PLAN --> E_BRAINSTORM & E_PLAN & E_EXECUTE & E_DISPATCH & E_SUBAGENT & E_WORKTREE & E_SUPER
    PH_BUILD --> E_TDD & E_DEBUG & E_MATT & E_PONYTAIL
    PH_VERIFY --> E_VERIFY & E_REQUEST & E_RECEIVE & E_FINISH
    PH_UI --> E_DESIGN & E_ANTISLOP
    PH_PLATFORM --> X_CLI
    PH_GRAPH --> X_GRAPHIFY
    PH_CAREER --> X_LINKEDIN
    PH_SKILL --> E_SKILLS & E_DIAGNOSE & E_SUPER
    PH_DOCS --> E_TWPM & E_README & E_PROSE & E_HUMANIZER & E_ACCURACY
    PH_DISC -. no external skill is mapped to this phase .-> SHARED_SHORTLIST
    PH_DESIGN -. no external skill is mapped to this phase .-> SHARED_SHORTLIST
    E_ANTISLOP & E_BRAINSTORM & E_DESIGN & E_DIAGNOSE & E_DISPATCH & E_EXECUTE & E_FINISH & E_MATT & E_PONYTAIL & E_RECEIVE & E_REQUEST & E_SUBAGENT & E_DEBUG & E_TDD & E_WORKTREE & E_SUPER & E_VERIFY & E_PLAN & E_SKILLS & E_TWPM & E_README & E_PROSE & E_HUMANIZER & E_ACCURACY & X_CLI & X_GRAPHIFY & X_LINKEDIN --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>ranked, maximum five"]
    SHARED_SHORTLIST --> CLIENT["Active client"]
    PICK["User selects an optional setup profile"] --> INSTALL["AEC setup lifecycle"]
    INSTALL --> STORE["Separate per-user external skill store<br/>payloads and upstream terms"]
    STORE --> DISCOVERY["Client discovers installed skill links"]
    DISCOVERY --> CLIENT
    CLIENT -->|loaded and activated| ADVICE["Matching skill advice is available"]
    CLIENT -->|not loaded or unknown| BASE["Continue under user, project, and AEC rules"]
    ADVICE --> QA["Coordinator owns task acceptance"]
    BASE --> QA
```

## Quick Start

From the AEC source folder:

```sh
python3 scripts/aec doctor
python3 scripts/aec setup --dry-run
python3 scripts/aec setup
python3 scripts/aec skill check
```

In a terminal, `aec setup` prompts for a profile. Noninteractive setup defaults to Native AEC.

## Installation Guide

| Choice | Command | Installs |
|---|---|---|
| 1. Native AEC | `python3 scripts/aec setup --mode native` | AEC-owned skills and current client integrations; no external skill download. |
| 2. Core Developer Trio | `python3 scripts/aec setup --mode core-developer-trio` | Native AEC plus Matt Pocock, Ponytail, and Verification Before Completion from pinned sources. |
| 3. Set Core Skills | `python3 scripts/aec setup --mode core-skills --skill ponytail --skill verification-before-completion` | Native AEC plus only the exact registered external names supplied. |

Use `--dry-run` to preview. External profiles need access to pinned sources; payloads and retained licenses stay outside the checkout. Codex, Claude, and shared Agent integrations do not require a preferred client.

Read the [full installation guide](docs/INSTALLATION.md) and [core skill profiles](docs/CORE_SKILLS.md) for setup requirements, rights boundaries, and troubleshooting.

## Benchmarks & Verification

The 185-case synthetic routing benchmark measures accuracy, false activations, context bytes, and local runtime. See the [verification record](docs/VERIFICATION_RECORD.md) for limits and revision-specific CI evidence. It does not measure billed tokens or live activation.

## Supported Platforms

AEC requires Python 3.11 or newer. Platform and client evidence is revision-specific; see the [support matrix](docs/portability/SUPPORT_MATRIX.md) for Linux, macOS, Windows, and Hosted CI results.

## Documentation

- [Documentation index](docs/README.md)
- [Installation guide](docs/INSTALLATION.md)
- [Core skills and setup profiles](docs/CORE_SKILLS.md)
- [Installed skill map](docs/SKILL_ROUTING_MAP.md) — one Mermaid node and trigger summary for each enabled skill.
- [System architecture and Mermaid flows](ARCHITECTURE.md)
- [Architecture update index](docs/architecture-updates/INDEX.md)
- [Licensing boundary](docs/LICENSING.md)
- [Third-party skill provenance audit](docs/skill-provenance-audit.md)
- [Verification record](docs/VERIFICATION_RECORD.md)

## License & Development Status

AEC is in development preview. [Licensing](docs/LICENSING.md) records AEC rights review; external skills retain upstream terms outside the AEC payload. Setup does not grant rights or establish publication readiness.

**Latest update — 2027-01-02:** AEC's current Markdown now follows the same Graphify-first coordinator flow. The [before/after audit](docs/architecture-updates/2027-01-02-aec-markdown-operating-model.md) also records the Windows lock fix and exact Hosted CI result. The [skill map](docs/SKILL_ROUTING_MAP.md) lists 43 conditional candidates.

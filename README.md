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

The Graphify CLI and selected-root graph are mandatory; the client Graphify skill is optional. If the CLI is missing, do not install Graphify or skills automatically; report the blocker. Unregistered roots and incomplete refreshes stay visible. AEC does not scan for projects.

The client chooses the model and controls skill loading, tools, permissions, and worker capacity. Setup files alone do not prove activation.

Register another root with `python3 scripts/aec graph register /path/to/project`; `python3 scripts/aec graph sync` processes registered roots only. See [installation](docs/INSTALLATION.md) and [Graphify discovery](core/PROJECT_DISCOVERY.md).

## Before and after & skill maps

Diagram 1 compares README flows; diagrams 2–3 map 16 AEC and 27 external skill entries (24 managed, 3 client-external). Shared phase IDs connect through `SHARED_SHORTLIST`.

**Colors:** blue=phase, teal=Graphify, purple=AEC, pink=managed, orange=client, amber=decisions, green=QA, red=blocked, gray=before. 18px text; vertical skill maps.

### 1. Before and after AEC request flow

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TD
subgraph BEFORE["BEFORE — earlier README: four steps"]
 B1["Resolve root; query Graphify"] --> B2["Read instructions; intent; skill names"] --> B3["Plan; verify; record"] --> B4["Refresh; report"]
end
subgraph AFTER["AFTER — current AEC orchestration flow"]
 U["User request"] --> R["Resolve project root"] --> G["Query selected-root Graphify CLI graph"] --> REG{"Graphify CLI available and root registered?"}
 REG -->|no| BLOCK["Report blocker; stop"]
 REG -->|yes| CUR{"Graph and parent READY/CURRENT?"}
 CUR -->|no| REFRESH["bounded native refresh"] --> Q["Focused Graphify query"]
 Q -->|incomplete| GBLOCK["Report blocker; no grounded claim"]
 Q -->|current| RULES
 CUR -->|current| RULES["Read canonical project instructions"] --> INTENT["Build compact intent packet"] --> ROUTER["Route task phase"]
 ROUTER --> PH_DISC["Discover"] & PH_DESIGN["Design"] & PH_PLAN["Plan"] & PH_BUILD["Build"] & PH_VERIFY["Verify"] & PH_UI["UI"] & PH_PLATFORM["Platform"] & PH_GRAPH["Graphify"] & PH_CAREER["Career"] & PH_SKILL["Skill"] & PH_DOCS["Docs"]
 PH_DISC & PH_DESIGN & PH_PLAN & PH_BUILD & PH_VERIFY & PH_UI & PH_PLATFORM & PH_GRAPH & PH_CAREER & PH_SKILL & PH_DOCS --> CANDIDATES["Eligible skill candidates"] --> SHARED_SHORTLIST["Rank and deduplicate; maximum five recommendations"] --> CLIENT{"Client loads and activates skill?"}
 CLIENT -->|yes| GUIDANCE["Apply scoped skill guidance"] --> PLAN["Coordinator sets owners, dependencies, acceptance"]
 CLIENT -->|no or unknown| BASE["Continue under user, project, and AEC rules"] --> PLAN
 PLAN --> MODE{"Coupling and live capacity?"}
 MODE -->|small or coupled| COORD["Coordinator-only"]
 MODE -->|dependent items| SEQ["Sequential; accept each before next"]
 MODE -->|independent and available| PACKET["Worker packet: graph/source, scope, owner,<br/>dependencies, output, risks, proposed tests"] --> DISPATCH["Dispatch at most three native workers"] --> PROPOSAL["Workers return bounded results and test proposals"] --> RECONCILE["Coordinator reconciles; proposals are not test results"]
 COORD & SEQ & RECONCILE --> WORK["Perform authorized work"] --> QA["Coordinator verifies acceptance; runs required tests"]
 QA -->|fail| FIX["Repair; rerun affected checks"] --> QA
 QA -->|pass| RECORD["Record accepted task"] --> MORE{"More task-list items?"}
 MORE -->|yes| PLAN
 MORE -->|no| REFRESH2["Refresh affected Graphify sources"] --> QUERY["Focused query; verify primary sources"] --> FINAL{"Graph current and acceptance complete?"}
 FINAL -->|yes| RESULT["Report verified result and next action"]
 FINAL -->|no| PARTIAL["Keep PARTIAL/BLOCKED; record reason; no successor"]
end
classDef old fill:#F1F5F9,stroke:#64748B,color:#0F172A
classDef graph fill:#CCFBF1,stroke:#0F766E,color:#134E4A
classDef route fill:#EDE9FE,stroke:#6D28D9,color:#2E1065
classDef decide fill:#FEF3C7,stroke:#A16207,color:#451A03
classDef phase fill:#DBEAFE,stroke:#1D4ED8,color:#172554
classDef qa fill:#DCFCE7,stroke:#15803D,color:#052E16
classDef blocked fill:#FFE4E6,stroke:#BE123C,color:#4C0519
class B1,B2,B3,B4 old
class G,REFRESH,Q,REFRESH2,QUERY graph
class ROUTER,CANDIDATES,SHARED_SHORTLIST,GUIDANCE,BASE route
class REG,CUR,CLIENT,MODE,MORE,FINAL decide
class PH_DISC,PH_DESIGN,PH_PLAN,PH_BUILD,PH_VERIFY,PH_UI,PH_PLATFORM,PH_GRAPH,PH_CAREER,PH_SKILL,PH_DOCS phase
class PLAN,SEQ,COORD,PACKET,DISPATCH,PROPOSAL,RECONCILE,WORK route
class QA,FIX,RECORD,RESULT qa
class BLOCK,GBLOCK,PARTIAL blocked
```

### 2. AEC-owned skills

Conditional routes; coordinator owns task acceptance.

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TB
subgraph AEC_PHASES["Shared task-phase anchors"]
 PH_DISC["Discover"]; PH_DESIGN["Design"]; PH_PLAN["Plan"]; PH_BUILD["Build"]; PH_VERIFY["Verify"]; PH_UI["UI"]; PH_PLATFORM["Platform"]; PH_GRAPH["Graphify"]; PH_CAREER["Career"]; PH_SKILL["Skill"]; PH_DOCS["Docs"]
end
subgraph AEC_SKILLS["AEC source-tree skills — 16"]
 A1["aec-project-discovery"]; A2["aec-context-efficiency"]; A3["aec-product-requirements"]; A4["aec-architecture"]
 A5["aec-engineering-governance"]; A6["aec-security-performance"]; A7["aec-implementation"]; A8["aec-quality-assurance"]
 A9["aec-release-readiness"]; A10["aec-uiux-browser"]; A11["aec-image-generation"]; A12["aec-dev-environment"]
 A13["aec-linux-diagnostics"]; A14["aec-desktop-bridge"]; A15["aec-career-profile"]; A16["aec-skill-gap"]
end
PH_DISC --> A1 & A2
PH_DESIGN --> A3 & A4 & A5 & A6
PH_BUILD --> A7
PH_VERIFY --> A8 & A9
PH_UI --> A10 & A11
PH_PLATFORM --> A12 & A13 & A14
PH_CAREER --> A15
PH_SKILL --> A16
PH_DOCS -. external map .-> SHARED_SHORTLIST
PH_PLAN -. no AEC-owned skill .-> SHARED_SHORTLIST
PH_GRAPH -. CLI gate; optional skill external .-> SHARED_SHORTLIST
A1 & A2 & A3 & A4 & A5 & A6 & A7 & A8 & A9 & A10 & A11 & A12 & A13 & A14 & A15 & A16 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>maximum five"] --> CLIENT["Client controls loading and activation"] --> QA["Coordinator-owned task acceptance"]
classDef phase fill:#DBEAFE,stroke:#1D4ED8,color:#172554
classDef native fill:#EDE9FE,stroke:#6D28D9,color:#2E1065
classDef shortlist fill:#FEF3C7,stroke:#A16207,color:#451A03
classDef client fill:#CCFBF1,stroke:#0F766E,color:#134E4A
classDef accepted fill:#DCFCE7,stroke:#15803D,color:#052E16
class PH_DISC,PH_DESIGN,PH_PLAN,PH_BUILD,PH_VERIFY,PH_UI,PH_PLATFORM,PH_GRAPH,PH_CAREER,PH_SKILL,PH_DOCS phase
class A1,A2,A3,A4,A5,A6,A7,A8,A9,A10,A11,A12,A13,A14,A15,A16 native
class SHARED_SHORTLIST shortlist
class CLIENT client
class QA accepted
```

### 3. External skills

External skill terms stay in the user store. Client-external skills are client-discovered. The optional `graphify` skill never replaces diagram 1's CLI gate.

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TB
subgraph EXT_PHASES["Shared task-phase anchors"]
 PH_DISC["Discover"]; PH_DESIGN["Design"]; PH_PLAN["Plan"]; PH_BUILD["Build"]; PH_VERIFY["Verify"]; PH_UI["UI"]; PH_PLATFORM["Platform"]; PH_GRAPH["Graphify"]; PH_CAREER["Career"]; PH_SKILL["Skill"]; PH_DOCS["Docs"]
end
subgraph MANAGED["AEC-managed external skills — 24"]
 E1["antislop"]; E2["brainstorming"]; E3["design-taste-frontend"]; E4["diagnosing-superpowers"]; E5["dispatching-parallel-agents"]; E6["executing-plans"]
 E7["finishing-a-development-branch"]; E8["mattpocock-diagnosing-bugs"]; E9["ponytail"]; E10["receiving-code-review"]; E11["requesting-code-review"]; E12["subagent-driven-development"]
 E13["systematic-debugging"]; E14["test-driven-development"]; E15["using-git-worktrees"]; E16["using-superpowers"]; E17["verification-before-completion"]; E18["writing-plans"]
 E19["writing-skills"]; E20["technical-writing-pro-max"]; E21["readme-and-release-writer"]; E22["prose-editor"]; E23["docs-humanizer"]; E24["accuracy-verifier"]
end
subgraph CLIENT_EXTERNAL["Client-external skills — 3"]
 X1["cli-hub-meta-skill"]; X2["graphify"]; X3["linkedin-profile-editor"]
end
PH_PLAN --> E2 & E18 & E6 & E5 & E12 & E15 & E16
PH_BUILD --> E14 & E13 & E8 & E9
PH_VERIFY --> E17 & E11 & E10 & E7
PH_UI --> E3 & E1
PH_PLATFORM --> X1
PH_GRAPH --> X2
PH_CAREER --> X3
PH_SKILL --> E19 & E4 & E16
PH_DOCS --> E20 & E21 & E22 & E23 & E24
PH_DISC -. no external skill mapped .-> SHARED_SHORTLIST
PH_DESIGN -. no external skill mapped .-> SHARED_SHORTLIST
E1 & E2 & E3 & E4 & E5 & E6 & E7 & E8 & E9 & E10 & E11 & E12 & E13 & E14 & E15 & E16 & E17 & E18 & E19 & E20 & E21 & E22 & E23 & E24 & X1 & X2 & X3 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>maximum five"] --> CLIENT["Active client"]
PICK["User selects setup profile"] --> INSTALL["AEC setup"] --> STORE["Separate per-user store<br/>external payloads and upstream terms"] --> DISCOVERY["Client discovers installed links"] --> CLIENT
CLIENT -->|loaded and activated| ADVICE["Matching skill advice"] --> QA["Coordinator owns task acceptance"]
CLIENT -->|not loaded or unknown| BASE["Continue under user, project, and AEC rules"] --> QA
classDef phase fill:#DBEAFE,stroke:#1D4ED8,color:#172554
classDef managed fill:#FCE7F3,stroke:#BE185D,color:#500724
classDef outside fill:#FFEDD5,stroke:#C2410C,color:#431407
classDef shortlist fill:#FEF3C7,stroke:#A16207,color:#451A03
classDef setup fill:#CCFBF1,stroke:#0F766E,color:#134E4A
classDef client fill:#E0E7FF,stroke:#4338CA,color:#1E1B4B
classDef accepted fill:#DCFCE7,stroke:#15803D,color:#052E16
classDef base fill:#F1F5F9,stroke:#475569,color:#0F172A
class PH_DISC,PH_DESIGN,PH_PLAN,PH_BUILD,PH_VERIFY,PH_UI,PH_PLATFORM,PH_GRAPH,PH_CAREER,PH_SKILL,PH_DOCS phase
class E1,E2,E3,E4,E5,E6,E7,E8,E9,E10,E11,E12,E13,E14,E15,E16,E17,E18,E19,E20,E21,E22,E23,E24 managed
class X1,X2,X3 outside
class SHARED_SHORTLIST shortlist
class PICK,INSTALL,STORE,DISCOVERY setup
class CLIENT client
class ADVICE,QA accepted
class BASE base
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

**Latest update — 2027-01-02:** [Color-coded 18px Mermaid maps](docs/architecture-updates/2027-01-02-aec-mermaid-readability.md) and [Hosted CI branch scope](docs/architecture-updates/2027-01-02-aec-preview-ci-scope.md) are local on `preview-ai`. Push CI runs only on `testing-ai`/`main`; PR CI targets `main`; preview pushes skip it. The [skill map](docs/SKILL_ROUTING_MAP.md) lists 43 candidates.

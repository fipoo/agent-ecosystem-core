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

1. Resolve the project and query its registered Graphify shard first. Setup registers only AEC; register other roots explicitly.
2. Read project instructions, build a compact intent packet, and route up to five skill recommendations. Client activation is optional.
3. Choose solo, sequential, or parallel work. Parallel tasks must be independent and fit live client capacity, up to three workers.
4. Verify and accept each task before preparing the next.
5. Refresh affected Graphify sources, query again, update the record, and report evidence or blockers.

Graphify CLI and selected-root graph are required; the client Graphify skill is optional. Incomplete state stays visible; do not install Graphify or skills automatically. AEC does not scan projects. Clients control model, skills, tools, permissions, and capacity; setup does not prove activation.

Register another root with `python3 scripts/aec graph register /path/to/project`; `python3 scripts/aec graph sync` processes registered roots only. See [installation](docs/INSTALLATION.md) and [Graphify discovery](core/PROJECT_DISCOVERY.md).

## Before and after, execution flow, and skill maps

Panels 1–5 show the flow. Panels 6–12 map 16 AEC, 24 managed, and 3 client skills to panel 3's shortlist; clients control activation.

**Colors:** blue=phase, teal=Graphify, purple=work, pink=managed, orange=client, amber=decision, green=QA, red=blocked, gray=before.

### 1. Before and after

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart LR
subgraph BEFORE["BEFORE — broad summary"]
 B1["Read request"] --> B2["Plan and work"] --> B3["Test and report"]
end
subgraph AFTER["AFTER — explicit AEC gates"]
 A1["Graphify first"] --> A2["Route intent and skills"] --> A3["Choose work mode"] --> A4["Verify each task"] --> A5["Refresh graph and report"]
end
AFTER --> NEXT["See panels 2–5 for the current flow"]
style B1,B2,B3 fill:#F1F5F9,stroke:#64748B,color:#0F172A;
style A1,A2,A3,A4,A5,NEXT fill:#EDE9FE,stroke:#6D28D9,color:#2E1065;
```

### 2. Graphify gate

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TB
U["User request"] --> ROOT["Resolve selected project root"] --> CLI{"Graphify CLI and root registration available?"}
CLI -->|no| BLOCK["Report blocker"]
CLI -->|yes| QUERY["Query selected-root graph"] --> READY{"Graph and parent READY/CURRENT?"}
READY -->|yes| RULES["Read canonical instructions"] --> NEXT["Continue to panel 3"]
READY -->|no| REFRESH["Bounded native refresh and requery"] --> RECHECK{"Now complete and current?"}
RECHECK -->|yes| RULES
RECHECK -->|no| PARTIAL["Keep PARTIAL/BLOCKED; no grounded claim"]
style ROOT,QUERY,REFRESH fill:#CCFBF1,stroke:#0F766E,color:#134E4A;
style CLI,READY,RECHECK fill:#FEF3C7,stroke:#A16207,color:#451A03;
style RULES,NEXT fill:#EDE9FE,stroke:#6D28D9,color:#2E1065;
style BLOCK,PARTIAL fill:#FFE4E6,stroke:#BE123C,color:#4C0519;
```

### 3. Intent and skill route

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TB
RULES["Canonical project instructions"] --> INTENT["Compact intent packet"] --> PHASE["Match task phase and scope"] --> CANDIDATES["Eligible AEC and external skills"]
CANDIDATES --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>ranked, deduplicated, max 5"] --> CLIENT{"Client activates a recommendation?"}
CLIENT -->|yes| GUIDANCE["Apply scoped guidance"] --> WORK["Continue to panel 4"]
CLIENT -->|no or unknown| BASE["Use user, project, and AEC rules"] --> WORK
style RULES,INTENT,PHASE,CANDIDATES,WORK fill:#EDE9FE,stroke:#6D28D9,color:#2E1065;
style SHARED_SHORTLIST,CLIENT fill:#FEF3C7,stroke:#A16207,color:#451A03;
style GUIDANCE fill:#DCFCE7,stroke:#15803D,color:#052E16;
style BASE fill:#F1F5F9,stroke:#475569,color:#0F172A;
```

### 4. Work mode and worker handoff

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TB
PLAN["Coordinator sets owners, dependencies, and acceptance"] --> MODE{"Task shape and live capacity?"}
MODE -->|small or coupled| SOLO["Coordinator-only"] --> WORK["Authorized work"]
MODE -->|dependent| SEQ["Sequential; accept each before next"] --> WORK
MODE -->|independent and available| PACKET["Bounded packet: graph, sources, scope, owner, tests"] --> DISPATCH["Native dispatch; max 3 workers"] --> PROPOSAL["Worker returns findings and test proposal"] --> RECONCILE["Coordinator reconciles; proposal is not a test result"] --> WORK
WORK --> NEXT["Verify in panel 5"]
style PLAN,SOLO,SEQ,PACKET,DISPATCH,PROPOSAL,RECONCILE,WORK,NEXT fill:#EDE9FE,stroke:#6D28D9,color:#2E1065;
style MODE fill:#FEF3C7,stroke:#A16207,color:#451A03;
```

### 5. QA and Graphify closeout

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TB
WORK["Authorized work"] --> QA["Coordinator runs required checks and verifies acceptance"] --> PASS{"Task passes?"}
PASS -->|no| FIX["Repair and rerun affected checks"] --> QA
PASS -->|yes| RECORD["Record accepted task"] --> MORE{"More task-list items?"}
MORE -->|yes| PLAN["Prepare the next item under panel 4"] --> WORK
MORE -->|no| REFRESH["Refresh affected Graphify sources"] --> QUERY["Focused query; check primary sources"] --> READY{"Evidence complete and graph current?"}
READY -->|yes| RESULT["Report verified result and next action"]
READY -->|no| PARTIAL["PARTIAL/BLOCKED: record reason; no successor"]
style WORK,PLAN,RECORD,RESULT fill:#EDE9FE,stroke:#6D28D9,color:#2E1065;
style QA,FIX,REFRESH,QUERY fill:#DCFCE7,stroke:#15803D,color:#052E16;
style PASS,MORE,READY fill:#FEF3C7,stroke:#A16207,color:#451A03;
style PARTIAL fill:#FFE4E6,stroke:#BE123C,color:#4C0519;
```

### 6. AEC skills: discovery and design

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TB
DISC["Discover"] --> A1["aec-project-discovery"] & A2["aec-context-efficiency"]
DESIGN["Design"] --> A3["aec-product-requirements"] & A4["aec-architecture"] & A5["aec-engineering-governance"] & A6["aec-security-performance"]
A1 & A2 & A3 & A4 & A5 & A6 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 3"]
style DISC,DESIGN fill:#DBEAFE,stroke:#1D4ED8,color:#172554;
style A1,A2,A3,A4,A5,A6 fill:#EDE9FE,stroke:#6D28D9,color:#2E1065;
style SHARED_SHORTLIST fill:#FEF3C7,stroke:#A16207,color:#451A03;
```

### 7. AEC skills: build, verify, and UI

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TB
BUILD["Build"] --> A7["aec-implementation"]
VERIFY["Verify"] --> A8["aec-quality-assurance"] & A9["aec-release-readiness"]
UI["UI and media"] --> A10["aec-uiux-browser"] & A11["aec-image-generation"]
A7 & A8 & A9 & A10 & A11 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 3"]
style BUILD,VERIFY,UI fill:#DBEAFE,stroke:#1D4ED8,color:#172554;
style A7,A8,A9,A10,A11 fill:#EDE9FE,stroke:#6D28D9,color:#2E1065;
style SHARED_SHORTLIST fill:#FEF3C7,stroke:#A16207,color:#451A03;
```

### 8. AEC skills: platform and specialist work

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TB
PLATFORM["Platform"] --> A12["aec-dev-environment"] & A13["aec-linux-diagnostics"] & A14["aec-desktop-bridge"]
SPECIAL["Specialist"] --> A15["aec-career-profile"] & A16["aec-skill-gap"]
A12 & A13 & A14 & A15 & A16 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 3"]
style PLATFORM,SPECIAL fill:#DBEAFE,stroke:#1D4ED8,color:#172554;
style A12,A13,A14,A15,A16 fill:#EDE9FE,stroke:#6D28D9,color:#2E1065;
style SHARED_SHORTLIST fill:#FEF3C7,stroke:#A16207,color:#451A03;
```

### 9. Managed skills: planning and coordination

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TB
PLAN["Plan"] --> E1["brainstorming"] & E2["writing-plans"] & E3["executing-plans"] & E4["dispatching-parallel-agents"] & E5["subagent-driven-development"] & E6["using-git-worktrees"] & E7["using-superpowers"]
VERIFY["Finish"] --> E8["finishing-a-development-branch"]
E1 & E2 & E3 & E4 & E5 & E6 & E7 & E8 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 3"]
style PLAN,VERIFY fill:#DBEAFE,stroke:#1D4ED8,color:#172554;
style E1,E2,E3,E4,E5,E6,E7,E8 fill:#FCE7F3,stroke:#BE185D,color:#500724;
style SHARED_SHORTLIST fill:#FEF3C7,stroke:#A16207,color:#451A03;
```

### 10. Managed skills: debugging and QA

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TB
DEBUG["Debug and build"] --> E9["diagnosing-superpowers"] & E10["mattpocock-diagnosing-bugs"] & E11["ponytail"] & E12["systematic-debugging"] & E13["test-driven-development"]
REVIEW["Review and verify"] --> E14["receiving-code-review"] & E15["requesting-code-review"] & E16["verification-before-completion"]
E9 & E10 & E11 & E12 & E13 & E14 & E15 & E16 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 3"]
style DEBUG,REVIEW fill:#DBEAFE,stroke:#1D4ED8,color:#172554;
style E9,E10,E11,E12,E13,E14,E15,E16 fill:#FCE7F3,stroke:#BE185D,color:#500724;
style SHARED_SHORTLIST fill:#FEF3C7,stroke:#A16207,color:#451A03;
```

### 11. Managed skills: UI, skills, and documentation

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TB
UI["UI"] --> E17["antislop"] & E18["design-taste-frontend"]
SKILL["Skill work"] --> E19["writing-skills"]
DOCS["Documentation"] --> E20["technical-writing-pro-max"] & E21["readme-and-release-writer"] & E22["prose-editor"] & E23["docs-humanizer"] & E24["accuracy-verifier"]
E17 & E18 & E19 & E20 & E21 & E22 & E23 & E24 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 3"]
style UI,SKILL,DOCS fill:#DBEAFE,stroke:#1D4ED8,color:#172554;
style E17,E18,E19,E20,E21,E22,E23,E24 fill:#FCE7F3,stroke:#BE185D,color:#500724;
style SHARED_SHORTLIST fill:#FEF3C7,stroke:#A16207,color:#451A03;
```

### 12. Client-external skills

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px'}}
---
flowchart TB
PLATFORM["Platform"] --> X1["cli-hub-meta-skill"]
GRAPH["Graph knowledge"] --> X2["graphify"]
CAREER["Career"] --> X3["linkedin-profile-editor"]
X1 & X2 & X3 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 3"]
style PLATFORM,GRAPH,CAREER fill:#DBEAFE,stroke:#1D4ED8,color:#172554;
style X1,X2,X3 fill:#FFEDD5,stroke:#C2410C,color:#431407;
style SHARED_SHORTLIST fill:#FEF3C7,stroke:#A16207,color:#451A03;
```

The `graphify` skill in panel 12 is optional. It never replaces the required CLI gate in panel 2. Third-party skill payloads and upstream terms stay in the separate user store.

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

**Latest update — 2027-01-02:** [12 compact, connected Mermaid panels](docs/architecture-updates/2027-01-02-aec-mermaid-map-splitting.md), [parser fix](docs/architecture-updates/2027-01-02-aec-mermaid-style-parser-fix.md), and [Hosted CI scope](docs/architecture-updates/2027-01-02-aec-preview-ci-scope.md). Push CI: `testing-ai`/`main`; PR CI: `main`. [Skill map: 43 entries](docs/SKILL_ROUTING_MAP.md).

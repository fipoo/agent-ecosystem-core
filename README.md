# Agent Ecosystem Core (AEC)

Local-first orchestration for coding agents.

[Development Preview] [Python 3.11+] [CI]

## Core Features

- **Graphify-first context:** query the selected project's external graph before planning. Parent membership and verified semantic links stay distinct.
- **Intent-routed skills:** recommend task-matching AEC and registered external skills; the client owns activation and permissions.
- **Three setup profiles:** Native AEC, Core Developer Trio, or exact-name Core Skills.
- **Coordinated QA:** assign scope and owners, verify each task, then refresh affected Graphify sources.
- **Portable tools:** project discovery, worker profiles, usage reports, Graphify locks, and optional browser integrations.

Third-party skill payloads and licenses stay in the external per-user store, outside AEC's source and release payload.

## How It Works

1. Resolve the project and query its registered Graphify shard first. Setup registers only AEC.
2. Read project instructions, build a compact intent packet, and route up to five skill recommendations. Client activation is optional.
3. Choose solo, sequential, or parallel work. Parallel tasks must be independent and fit live client capacity, up to three workers.
4. Verify and accept each task before preparing the next.
5. Refresh affected Graphify sources, query again, update the record, and report evidence or blockers.

Graphify CLI and the selected graph are required; the client Graphify skill is optional. Missing state stays visible; do not install Graphify or skills automatically. Clients control models, tools, permissions, capacity, and activation.

Register a root with `python3 scripts/aec graph register /path/to/project`; `python3 scripts/aec graph sync` refreshes registered roots. See [installation](docs/INSTALLATION.md) and [Graphify discovery](core/PROJECT_DISCOVERY.md).

## Before and after, flow connections, and skill maps

Panel 1 compares the old summary with AEC's gates. Panel 2 connects panels 3–6 and routes panels 7–13 to the shared shortlist in panel 4. The client controls activation.

**Canvas/arrows:** white `#FFFFFF`; blue `#2563EB` links, 2.5px in all panels. **Node fills:** phases `#DBEAFE`; Graphify `#CCFBF1`; AEC/work `#EDE9FE`; managed `#FCE7F3`; client `#FFEDD5`; decisions `#FEF3C7`; QA `#DCFCE7`; blockers `#FFE4E6`; before `#F1F5F9`.

### 1. Before and after

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px', background: '#FFFFFF', lineColor: '#2563EB'}}
---
flowchart LR
subgraph BEFORE["BEFORE — broad summary"]
 B1["Read request"] --> B2["Plan and work"] --> B3["Test and report"]
end
subgraph AFTER["AFTER — explicit AEC gates"]
 A1["Graphify first"] --> A2["Route intent and skills"] --> A3["Choose work mode"] --> A4["Verify each task"] --> A5["Refresh graph and report"]
end
AFTER --> NEXT["Follow the connection map in panel 2"]
linkStyle default stroke:#2563EB,stroke-width:2.5px;
classDef cBefore fill:#F1F5F9,stroke:#64748B;
classDef cGraph fill:#CCFBF1,stroke:#0F766E;
classDef cWork fill:#EDE9FE,stroke:#6D28D9;
class B1,B2,B3 cBefore;
class A1,A5 cGraph;
class A2,A3,A4,NEXT cWork;
```

### 2. How the panels connect

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px', background: '#FFFFFF', lineColor: '#2563EB'}}
---
flowchart TB
P1["1 Before/after context"] -.-> P3["3 Graphify gate"]
P3 --> P4["4 Intent and SHARED_SHORTLIST"] --> P5["5 Work mode"] --> P6["6 QA and Graphify closeout"]
P7["7 AEC discovery/design"] --> P4
P8["8 AEC build/verify/UI"] --> P4
P9["9 AEC platform/specialist"] --> P4
P10["10 Managed planning"] --> P4
P11["11 Managed debugging/QA"] --> P4
P12["12 Managed UI/docs"] --> P4
P13["13 Client-external skills"] --> P4
classDef cBefore fill:#F1F5F9,stroke:#64748B;
classDef cGraph fill:#CCFBF1,stroke:#0F766E;
classDef cDecision fill:#FEF3C7,stroke:#A16207;
classDef cWork fill:#EDE9FE,stroke:#6D28D9;
classDef cQA fill:#DCFCE7,stroke:#15803D;
classDef cAEC fill:#EDE9FE,stroke:#6D28D9;
classDef cManaged fill:#FCE7F3,stroke:#BE185D;
classDef cClient fill:#FFEDD5,stroke:#C2410C;
class P1 cBefore;
class P3 cGraph;
class P4 cDecision;
class P5 cWork;
class P6 cQA;
class P7,P8,P9 cAEC;
class P10,P11,P12 cManaged;
class P13 cClient;
linkStyle default stroke:#2563EB,stroke-width:2.5px;
```

### 3. Graphify gate

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px', background: '#FFFFFF', lineColor: '#2563EB'}}
---
flowchart TB
U["User request"] --> ROOT["Resolve selected project root"] --> CLI{"Graphify CLI and root registration available?"}
CLI -->|no| BLOCK["Report blocker"]
CLI -->|yes| QUERY["Query selected-root graph"] --> READY{"Graph and parent READY/CURRENT?"}
READY -->|yes| RULES["Read canonical instructions"] --> NEXT["Continue to panel 4"]
READY -->|no| REFRESH["Bounded native refresh and requery"] --> RECHECK{"Now complete and current?"}
RECHECK -->|yes| RULES
RECHECK -->|no| PARTIAL["Keep PARTIAL/BLOCKED; no grounded claim"]
linkStyle default stroke:#2563EB,stroke-width:2.5px;
classDef cGraph fill:#CCFBF1,stroke:#0F766E;
classDef cDecision fill:#FEF3C7,stroke:#A16207;
classDef cWork fill:#EDE9FE,stroke:#6D28D9;
classDef cBlocked fill:#FFE4E6,stroke:#BE123C;
class ROOT,QUERY,REFRESH cGraph;
class CLI,READY,RECHECK cDecision;
class RULES,NEXT cWork;
class BLOCK,PARTIAL cBlocked;
```

### 4. Intent and skill route

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px', background: '#FFFFFF', lineColor: '#2563EB'}}
---
flowchart TB
RULES["Canonical project instructions"] --> INTENT["Compact intent packet"] --> PHASE["Match task phase and scope"] --> CANDIDATES["Eligible AEC and external skills"]
CANDIDATES --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>ranked, deduplicated, max 5"] --> CLIENT{"Client activates a recommendation?"}
CLIENT -->|yes| GUIDANCE["Apply scoped guidance"] --> WORK["Continue to panel 5"]
CLIENT -->|no or unknown| BASE["Use user, project, and AEC rules"] --> WORK
linkStyle default stroke:#2563EB,stroke-width:2.5px;
classDef cWork fill:#EDE9FE,stroke:#6D28D9;
classDef cDecision fill:#FEF3C7,stroke:#A16207;
classDef cQA fill:#DCFCE7,stroke:#15803D;
classDef cNeutral fill:#F1F5F9,stroke:#475569;
class RULES,INTENT,PHASE,CANDIDATES,WORK cWork;
class SHARED_SHORTLIST,CLIENT cDecision;
class GUIDANCE cQA;
class BASE cNeutral;
```

### 5. Work mode and worker handoff

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px', background: '#FFFFFF', lineColor: '#2563EB'}}
---
flowchart TB
PLAN["Coordinator sets owners, dependencies, and acceptance"] --> MODE{"Task shape and live capacity?"}
MODE -->|small or coupled| SOLO["Coordinator-only"] --> WORK["Authorized work"]
MODE -->|dependent| SEQ["Sequential; accept each before next"] --> WORK
MODE -->|independent and available| PACKET["Bounded packet: graph, sources, scope, owner, tests"] --> DISPATCH["Native dispatch; max 3 workers"] --> PROPOSAL["Worker returns findings and test proposal"] --> RECONCILE["Coordinator reconciles; proposal is not a test result"] --> WORK
WORK --> NEXT["Verify in panel 6"]
linkStyle default stroke:#2563EB,stroke-width:2.5px;
classDef cWork fill:#EDE9FE,stroke:#6D28D9;
classDef cDecision fill:#FEF3C7,stroke:#A16207;
class PLAN,SOLO,SEQ,PACKET,DISPATCH,PROPOSAL,RECONCILE,WORK,NEXT cWork;
class MODE cDecision;
```

### 6. QA and Graphify closeout

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px', background: '#FFFFFF', lineColor: '#2563EB'}}
---
flowchart TB
WORK["Authorized work"] --> QA["Coordinator runs required checks and verifies acceptance"] --> PASS{"Task passes?"}
PASS -->|no| FIX["Repair and rerun affected checks"] --> QA
PASS -->|yes| RECORD["Record accepted task"] --> MORE{"More task-list items?"}
MORE -->|yes| PLAN["Prepare the next item under panel 5"] --> WORK
MORE -->|no| REFRESH["Refresh affected Graphify sources"] --> QUERY["Focused query; check primary sources"] --> READY{"Evidence complete and graph current?"}
READY -->|yes| RESULT["Report verified result and next action"]
READY -->|no| PARTIAL["PARTIAL/BLOCKED: record reason; no successor"]
linkStyle default stroke:#2563EB,stroke-width:2.5px;
classDef cWork fill:#EDE9FE,stroke:#6D28D9;
classDef cQA fill:#DCFCE7,stroke:#15803D;
classDef cDecision fill:#FEF3C7,stroke:#A16207;
classDef cBlocked fill:#FFE4E6,stroke:#BE123C;
class WORK,PLAN,RECORD cWork;
class RESULT cQA;
class QA,FIX,REFRESH,QUERY cQA;
class PASS,MORE,READY cDecision;
class PARTIAL cBlocked;
```

### 7. AEC skills: discovery and design

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px', background: '#FFFFFF', lineColor: '#2563EB'}}
---
flowchart TB
DISC["Discover"] --> A1["aec-project-discovery"] & A2["aec-context-efficiency"]
DESIGN["Design"] --> A3["aec-product-requirements"] & A4["aec-architecture"] & A5["aec-engineering-governance"] & A6["aec-security-performance"]
A1 & A2 & A3 & A4 & A5 & A6 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 4"]
linkStyle default stroke:#2563EB,stroke-width:2.5px;
classDef cPhase fill:#DBEAFE,stroke:#1D4ED8;
classDef cAEC fill:#EDE9FE,stroke:#6D28D9;
classDef cDecision fill:#FEF3C7,stroke:#A16207;
class DISC,DESIGN cPhase;
class A1,A2,A3,A4,A5,A6 cAEC;
class SHARED_SHORTLIST cDecision;
```

### 8. AEC skills: build, verify, and UI

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px', background: '#FFFFFF', lineColor: '#2563EB'}}
---
flowchart TB
BUILD["Build"] --> A7["aec-implementation"]
VERIFY["Verify"] --> A8["aec-quality-assurance"] & A9["aec-release-readiness"]
UI["UI and media"] --> A10["aec-uiux-browser"] & A11["aec-image-generation"]
A7 & A8 & A9 & A10 & A11 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 4"]
linkStyle default stroke:#2563EB,stroke-width:2.5px;
classDef cPhase fill:#DBEAFE,stroke:#1D4ED8;
classDef cAEC fill:#EDE9FE,stroke:#6D28D9;
classDef cDecision fill:#FEF3C7,stroke:#A16207;
class BUILD,VERIFY,UI cPhase;
class A7,A8,A9,A10,A11 cAEC;
class SHARED_SHORTLIST cDecision;
```

### 9. AEC skills: platform and specialist work

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px', background: '#FFFFFF', lineColor: '#2563EB'}}
---
flowchart TB
PLATFORM["Platform"] --> A12["aec-dev-environment"] & A13["aec-linux-diagnostics"] & A14["aec-desktop-bridge"]
SPECIAL["Specialist"] --> A15["aec-career-profile"] & A16["aec-skill-gap"]
A12 & A13 & A14 & A15 & A16 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 4"]
linkStyle default stroke:#2563EB,stroke-width:2.5px;
classDef cPhase fill:#DBEAFE,stroke:#1D4ED8;
classDef cAEC fill:#EDE9FE,stroke:#6D28D9;
classDef cDecision fill:#FEF3C7,stroke:#A16207;
class PLATFORM,SPECIAL cPhase;
class A12,A13,A14,A15,A16 cAEC;
class SHARED_SHORTLIST cDecision;
```

### 10. Managed skills: planning and coordination

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px', background: '#FFFFFF', lineColor: '#2563EB'}}
---
flowchart TB
PLAN["Plan"] --> E1["brainstorming"] & E2["writing-plans"] & E3["executing-plans"] & E4["dispatching-parallel-agents"] & E5["subagent-driven-development"] & E6["using-git-worktrees"] & E7["using-superpowers"]
VERIFY["Finish"] --> E8["finishing-a-development-branch"]
E1 & E2 & E3 & E4 & E5 & E6 & E7 & E8 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 4"]
linkStyle default stroke:#2563EB,stroke-width:2.5px;
classDef cPhase fill:#DBEAFE,stroke:#1D4ED8;
classDef cManaged fill:#FCE7F3,stroke:#BE185D;
classDef cDecision fill:#FEF3C7,stroke:#A16207;
class PLAN,VERIFY cPhase;
class E1,E2,E3,E4,E5,E6,E7,E8 cManaged;
class SHARED_SHORTLIST cDecision;
```

### 11. Managed skills: debugging and QA

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px', background: '#FFFFFF', lineColor: '#2563EB'}}
---
flowchart TB
DEBUG["Debug and build"] --> E9["diagnosing-superpowers"] & E10["mattpocock-diagnosing-bugs"] & E11["ponytail"] & E12["systematic-debugging"] & E13["test-driven-development"]
REVIEW["Review and verify"] --> E14["receiving-code-review"] & E15["requesting-code-review"] & E16["verification-before-completion"]
E9 & E10 & E11 & E12 & E13 & E14 & E15 & E16 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 4"]
linkStyle default stroke:#2563EB,stroke-width:2.5px;
classDef cPhase fill:#DBEAFE,stroke:#1D4ED8;
classDef cManaged fill:#FCE7F3,stroke:#BE185D;
classDef cDecision fill:#FEF3C7,stroke:#A16207;
class DEBUG,REVIEW cPhase;
class E9,E10,E11,E12,E13,E14,E15,E16 cManaged;
class SHARED_SHORTLIST cDecision;
```

### 12. Managed skills: UI, skills, and documentation

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px', background: '#FFFFFF', lineColor: '#2563EB'}}
---
flowchart TB
UI["UI"] --> E17["antislop"] & E18["design-taste-frontend"]
SKILL["Skill work"] --> E19["writing-skills"]
DOCS["Documentation"] --> E20["technical-writing-pro-max"] & E21["readme-and-release-writer"] & E22["prose-editor"] & E23["docs-humanizer"] & E24["accuracy-verifier"]
E17 & E18 & E19 & E20 & E21 & E22 & E23 & E24 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 4"]
linkStyle default stroke:#2563EB,stroke-width:2.5px;
classDef cPhase fill:#DBEAFE,stroke:#1D4ED8;
classDef cManaged fill:#FCE7F3,stroke:#BE185D;
classDef cDecision fill:#FEF3C7,stroke:#A16207;
class UI,SKILL,DOCS cPhase;
class E17,E18,E19,E20,E21,E22,E23,E24 cManaged;
class SHARED_SHORTLIST cDecision;
```

### 13. Client-external skills

```mermaid
---
config: {theme: base, themeVariables: {fontSize: '18px', background: '#FFFFFF', lineColor: '#2563EB'}}
---
flowchart TB
PLATFORM["Platform"] --> X1["cli-hub-meta-skill"]
GRAPH["Graph knowledge"] --> X2["graphify"]
CAREER["Career"] --> X3["linkedin-profile-editor"]
X1 & X2 & X3 --> SHARED_SHORTLIST["SHARED_SHORTLIST<br/>panel 4"]
linkStyle default stroke:#2563EB,stroke-width:2.5px;
classDef cPhase fill:#DBEAFE,stroke:#1D4ED8;
classDef cClient fill:#FFEDD5,stroke:#C2410C;
classDef cDecision fill:#FEF3C7,stroke:#A16207;
class PLATFORM,GRAPH,CAREER cPhase;
class X1,X2,X3 cClient;
class SHARED_SHORTLIST cDecision;
```

Panel 13's `graphify` skill is optional; it does not replace panel 3's CLI gate. Third-party payloads and terms stay in the user store.

## Quick Start

From the AEC source folder:

```sh
python3 scripts/aec doctor
python3 scripts/aec setup --dry-run
python3 scripts/aec setup
python3 scripts/aec skill check
```

`aec setup` prompts for a profile; noninteractive setup defaults to Native AEC.

## Installation Guide

| Choice | Command | Installs |
|---|---|---|
| 1. Native AEC | `python3 scripts/aec setup --mode native` | AEC-owned skills and current client integrations; no external skill download. |
| 2. Core Developer Trio | `python3 scripts/aec setup --mode core-developer-trio` | Native AEC plus Matt Pocock, Ponytail, and Verification Before Completion from pinned sources. |
| 3. Set Core Skills | `python3 scripts/aec setup --mode core-skills --skill ponytail --skill verification-before-completion` | Native AEC plus only the exact registered external names supplied. |

Use `--dry-run` to preview. External profiles need pinned-source access; payloads and licenses stay outside the checkout. No preferred client is required.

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

**Latest update — 2027-01-02:** [White backgrounds and blue arrows across every Mermaid panel](docs/architecture-updates/2027-01-02-aec-mermaid-arrow-contrast.md). Earlier [panel connection map](docs/architecture-updates/2027-01-02-aec-mermaid-panel-connections.md), [panel split](docs/architecture-updates/2027-01-02-aec-mermaid-map-splitting.md), and [CI scope](docs/architecture-updates/2027-01-02-aec-preview-ci-scope.md). [43-skill map](docs/SKILL_ROUTING_MAP.md).

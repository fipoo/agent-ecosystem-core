# Installed AEC Skill Map

**Inventory snapshot:** 2027-01-01, from `aec skill list`: **43 enabled entries** — 16 AEC source-tree skills, 24 AEC-managed external skills, and 3 client-external skills. “Enabled” means available to AEC routing. It does not prove that a client loaded or activated the full skill body; the catalog currently reports activation as `not_checked` for all entries.

## AEC routing flow

```mermaid
flowchart TD
    U["User request"] --> G["Coordinator queries the selected project's Graphify CLI graph"]
    G -->|READY and grounded| I["Build a compact intent packet from the request and verified project context"]
    G -->|repairable stale or missing graph| F["Run bounded native Graphify refresh, then query again"]
    F --> G
    G -->|still incomplete or blocked| B["Keep the graph limitation visible; do not claim grounded completion"]
    I --> R["AEC router matches intent, project scope, and task phase"]
    R --> M["Evaluate only matching skill candidates from the map below"]
    M --> S["Rank and deduplicate; return at most five recommendations"]
    S --> C{"Does the active client load and activate the recommendation?"}
    C -->|yes| A["Applicable skill guidance is available in this session"]
    C -->|no or unknown| N["Continue under user, project, and AEC rules; activation is unverified"]
    A --> W["Coordinator completes the authorized task"]
    N --> W
    W --> Q["Coordinator verifies acceptance and required tests"]
    Q --> X["Refresh affected Graphify sources and record evidence"]
```

The Graphify **CLI gate** is an AEC process requirement before project-flow analysis. The external `graphify` **skill** is a separate, optional candidate for a user request about Graphify or codebase knowledge. The diagram's skill edges are conditional routing candidates; they do not mean every listed skill runs for every task. The active client owns full-body loading, activation, tools, and permissions.

## One node for every enabled skill

The diagram maps each of the 43 catalog names to its current AEC task phase. A node means “eligible when this phase and trigger match,” not “always selected.” AEC and external skills are styled separately.

```mermaid
flowchart LR
    R["AEC intent router"]

    subgraph PHASES["Task phases"]
        direction TB
        DISC["Discover and frame"]
        DESIGN["Requirements and design"]
        PLAN["Plan and coordinate"]
        BUILD["Implement and diagnose"]
        VERIFY["Review and accept"]
        UI["Interface and media"]
        PLATFORM["Platform and tools"]
        GRAPH["Graph knowledge request"]
        CAREER["Career profile"]
        SKILL["Skill and session health"]
        DOCS["Technical documentation"]
    end

    subgraph AEC["AEC source-tree skills — 16"]
        A_ARCH["aec-architecture<br/>system design"]
        A_CAREER["aec-career-profile<br/>CV and portfolio"]
        A_CONTEXT["aec-context-efficiency<br/>context and token use"]
        A_DESKTOP["aec-desktop-bridge<br/>desktop capability"]
        A_ENV["aec-dev-environment<br/>toolchain and builds"]
        A_GOV["aec-engineering-governance<br/>phases and traceability"]
        A_IMAGE["aec-image-generation<br/>raster asset work"]
        A_IMPL["aec-implementation<br/>software changes"]
        A_LINUX["aec-linux-diagnostics<br/>Linux host issues"]
        A_PRODUCT["aec-product-requirements<br/>scope and success measures"]
        A_DISCOVERY["aec-project-discovery<br/>repository orientation"]
        A_QA["aec-quality-assurance<br/>tests and acceptance evidence"]
        A_RELEASE["aec-release-readiness<br/>release and handoff"]
        A_SECURITY["aec-security-performance<br/>risk and performance"]
        A_GAP["aec-skill-gap<br/>missing capability"]
        A_UIUX["aec-uiux-browser<br/>interface and browser QA"]
    end

    subgraph EXT["AEC-managed external skills — 24; payload and upstream terms stay external"]
        E_ANTISLOP["antislop<br/>user-facing copy and UI review"]
        E_BRAINSTORM["brainstorming<br/>new ideas and behavior"]
        E_DESIGN["design-taste-frontend<br/>web visual design"]
        E_DIAGNOSE["diagnosing-superpowers<br/>skill or session failure"]
        E_DISPATCH["dispatching-parallel-agents<br/>independent work"]
        E_EXECUTE["executing-plans<br/>inline plan execution"]
        E_FINISH["finishing-a-development-branch<br/>integration decision"]
        E_MATT["mattpocock-diagnosing-bugs<br/>unclear root cause"]
        E_PONYTAIL["ponytail<br/>smallest complete code change"]
        E_RECEIVE["receiving-code-review<br/>evaluate received feedback"]
        E_REQUEST["requesting-code-review<br/>request a review"]
        E_SUBAGENT["subagent-driven-development<br/>client-native plan execution"]
        E_DEBUG["systematic-debugging<br/>unexpected behavior"]
        E_TDD["test-driven-development<br/>test before implementation"]
        E_WORKTREE["using-git-worktrees<br/>isolated workspace"]
        E_SUPER["using-superpowers<br/>find applicable skill workflow"]
        E_VERIFY["verification-before-completion<br/>evidence before claims"]
        E_PLAN["writing-plans<br/>multi-step plan"]
        E_SKILLS["writing-skills<br/>create or verify skill"]
        E_TWPM["technical-writing-pro-max<br/>route technical writing work"]
        E_README["readme-and-release-writer<br/>evidence-based README or release notes"]
        E_PROSE["prose-editor<br/>edit existing documentation"]
        E_HUMANIZER["docs-humanizer<br/>remove writing tells, preserve facts"]
        E_ACCURACY["accuracy-verifier<br/>verify claims against sources"]
    end

    subgraph CLIENT["Client-external skills — 3"]
        X_CLI["cli-hub-meta-skill<br/>discover agent-native CLIs"]
        X_GRAPHIFY["graphify<br/>Graphify and codebase questions"]
        X_LINKEDIN["linkedin-profile-editor<br/>LinkedIn content"]
    end

    R --> DISC & DESIGN & PLAN & BUILD & VERIFY & UI & PLATFORM & GRAPH & CAREER & SKILL & DOCS

    DISC --> A_DISCOVERY & A_CONTEXT
    DESIGN --> A_PRODUCT & A_ARCH & A_GOV & A_SECURITY
    PLAN --> E_BRAINSTORM & E_PLAN & E_EXECUTE & E_DISPATCH & E_SUBAGENT & E_WORKTREE & E_SUPER
    BUILD --> A_IMPL & E_TDD & E_DEBUG & E_MATT & E_PONYTAIL
    VERIFY --> A_QA & A_RELEASE & E_VERIFY & E_REQUEST & E_RECEIVE & E_FINISH
    UI --> A_UIUX & A_IMAGE & E_DESIGN & E_ANTISLOP
    PLATFORM --> A_ENV & A_LINUX & A_DESKTOP & X_CLI
    GRAPH --> X_GRAPHIFY
    CAREER --> A_CAREER & X_LINKEDIN
    SKILL --> A_GAP & E_SKILLS & E_DIAGNOSE & E_SUPER
    DOCS --> E_TWPM & E_README & E_PROSE & E_HUMANIZER & E_ACCURACY

    classDef aec fill:#e8f1ff,stroke:#3667a6,color:#14253d
    classDef external fill:#fff1dc,stroke:#b87322,color:#39230a
    classDef client fill:#f0e8ff,stroke:#7651a6,color:#27163c
    classDef phase fill:#e7f4ea,stroke:#43824f,color:#18351e
    class A_ARCH,A_CAREER,A_CONTEXT,A_DESKTOP,A_ENV,A_GOV,A_IMAGE,A_IMPL,A_LINUX,A_PRODUCT,A_DISCOVERY,A_QA,A_RELEASE,A_SECURITY,A_GAP,A_UIUX aec
    class E_ANTISLOP,E_BRAINSTORM,E_DESIGN,E_DIAGNOSE,E_DISPATCH,E_EXECUTE,E_FINISH,E_MATT,E_PONYTAIL,E_RECEIVE,E_REQUEST,E_SUBAGENT,E_DEBUG,E_TDD,E_WORKTREE,E_SUPER,E_VERIFY,E_PLAN,E_SKILLS,E_TWPM,E_README,E_PROSE,E_HUMANIZER,E_ACCURACY external
    class X_CLI,X_GRAPHIFY,X_LINKEDIN client
    class DISC,DESIGN,PLAN,BUILD,VERIFY,UI,PLATFORM,GRAPH,CAREER,SKILL,DOCS phase
```

`aec-quality-assurance` is the AEC skill for testing and acceptance evidence; the coordinator still owns task acceptance. `finishing-a-development-branch` can advise on integration after implementation and tests. It does not authorize a commit, push, merge, or publication. Native subagent skills apply only when the active client exposes the needed capability and capacity. AEC permissions and user/project rules remain in force for every candidate.

## Skill catalog and triggers

### AEC source-tree skills

| Skill | Current role and matching trigger |
|---|---|
| `aec-architecture` | Design or review components, APIs, data, integrations, deployment boundaries, reliability, or consequential technical choices. |
| `aec-career-profile` | Review, score, rewrite, or tailor a CV, career profile, or technical portfolio. |
| `aec-context-efficiency` | Reduce repeated discovery or context/token use in a long or repetitive task. |
| `aec-desktop-bridge` | Check or operate a desktop app through a currently available MCP/accessibility backend; resolve capability and permission state first. |
| `aec-dev-environment` | Compare toolchains, dependencies, builds, interpreters, IDEs, shells, or CI behavior. |
| `aec-engineering-governance` | Coordinate substantial phased work, approvals, requirements traceability, docs, or session handoff. |
| `aec-image-generation` | Create or edit a raster image that must be saved and integrated into project files; use the active image capability. |
| `aec-implementation` | Implement or change software, fix bugs, refactor, migrate dependencies/data, or debug a production issue. |
| `aec-linux-diagnostics` | Diagnose Linux services, boot, desktop, storage, or resource pressure on a specific host. |
| `aec-product-requirements` | Clarify product/user needs, define scope and success measures, or create PRD/SRS and traceability. |
| `aec-project-discovery` | Orient to an unfamiliar repository, legacy system, project conventions, or AEC adoption. |
| `aec-quality-assurance` | Plan/run risk-based tests, review code or AEC skills, investigate regressions, or collect acceptance evidence. |
| `aec-release-readiness` | Decide whether a release, installation, phase, or handoff meets its acceptance criteria. |
| `aec-security-performance` | Assess security/privacy, dependencies, configuration, reliability, or measured performance. |
| `aec-skill-gap` | Identify an uncovered capability, missing skill, or workflow extension decision. |
| `aec-uiux-browser` | Build/review a user-facing interface, responsiveness, accessibility, consistency, or browser-tested interactions. |

### AEC-managed external skills

These are individually installed and routed from the external per-user skill store. AEC keeps routing metadata and provenance; their bodies and upstream terms remain external to the AEC source/release payload.

| Skill | Current role and matching trigger |
|---|---|
| `antislop` | Generate, edit, or review UI, web pages, user-facing copy, or code comments; not backend, infrastructure, data, or test-only work. |
| `brainstorming` | Explore a creative task, new feature, component, functionality, behavior, or plan before implementation. |
| `design-taste-frontend` | Build, redesign, restyle, polish, or review a real web or frontend product interface. |
| `diagnosing-superpowers` | Investigate why a Superpowers skill/session misfired, repeated work, took too long, or used too much context. |
| `dispatching-parallel-agents` | Split at least two independent tasks with no shared state or sequential dependency, subject to native client capacity. |
| `executing-plans` | Execute an existing implementation plan inline when the user chose inline work or no subagent tool is available. |
| `finishing-a-development-branch` | Choose an integration disposition after implementation and tests pass; any consequential Git action still needs the user's instruction. |
| `mattpocock-diagnosing-bugs` | Diagnose a difficult/unclear bug, failure, exception, unexpected behavior, or performance regression, especially after prior fixes failed. |
| `ponytail` | Make the smallest complete code change once the issue and authorized scope are understood. |
| `receiving-code-review` | Assess review feedback before changing code, particularly when it is unclear or questionable. |
| `requesting-code-review` | Seek review after substantial implementation or before an explicitly requested merge decision. |
| `subagent-driven-development` | Execute a plan through independent client-native subagents when the active client provides them. |
| `systematic-debugging` | Investigate any bug, test failure, or unexpected behavior before proposing a fix. |
| `test-driven-development` | Establish a failing behavior test before implementing a feature or fix, then verify the change. |
| `using-git-worktrees` | Isolate feature work when the current workspace should not be used for the implementation. |
| `using-superpowers` | Discover and apply an applicable external skill workflow within AEC, user, project, rights, and permission rules. |
| `verification-before-completion` | Run and inspect evidence before claiming a task is complete, fixed, or passing. |
| `writing-plans` | Turn multi-step requirements into an executable plan before implementation. |
| `writing-skills` | Create, edit, or verify skill files before deployment. |
| `technical-writing-pro-max` | Route documentation work to a light writer/edit/review path; use its wider pipeline for PRDs, new surfaces, corpus work, or unclear page types. |
| `readme-and-release-writer` | Draft evidence-based README content, changelog entries, or release highlights tied to real changes. |
| `prose-editor` | Tighten existing documentation structure and wording without changing facts. |
| `docs-humanizer` | Remove AI writing tells from documentation while preserving facts and code; used after a draft. |
| `accuracy-verifier` | Verify Markdown/MDX or DITA claims against a fact ledger, OpenAPI, code, UI, or named sources. |

### Client-external skills

| Skill | Current role and matching trigger |
|---|---|
| `cli-hub-meta-skill` | Discover agent-native command-line tools for a requested professional workflow. |
| `graphify` | Answer a direct Graphify/codebase-knowledge question or provide graph-oriented exploration advice. It is **not** the mandatory Graphify CLI gate. |
| `linkedin-profile-editor` | Review or draft LinkedIn headline, About, experience, skills, Featured section, or content plan; pair with `aec-career-profile` when claim evidence or role fit needs work. |

## Relative chance of being recommended

AEC has no live prompt-to-skill activation telemetry. Router scores are ranking points, not probabilities, and the 185-case routing corpus is a constructed correctness test rather than a sample of daily user requests. These labels describe a recommendation's chance **when its matching task phase is present**:

| Band | Current interpretation |
|---|---|
| **Always-run process** | The Graphify CLI gate precedes every AEC project task; coordinator-owned acceptance follows the task. These are process steps, not proof that a skill body activated. |
| **High within matching work** | `aec-implementation`, `aec-quality-assurance`, `test-driven-development`, `systematic-debugging`, `mattpocock-diagnosing-bugs`, and `verification-before-completion` match frequent software changes, failures, and closeout checks. The trigger narrows each to its role. |
| **Phase-conditional** | Architecture, discovery, requirements, context, governance, planning, code review, release, security, and skill-maintenance entries appear when a task reaches those phases. They are not expected on every prompt. |
| **Specialized** | UI/media, Linux, desktop, CLI discovery, Graphify questions, and career entries appear only for their explicit domain. Frontend skills stay available when a project needs actual frontend work. |

Do not convert these bands into usage percentages. Live client activation, provider/model use, and actual invocation frequency stay `UNVERIFIED` until the active client provides evidence.

## Routing evidence and limits

- The current installed catalog is 43/43 enabled entries: 16 AEC source-tree, 24 AEC-managed external, and 3 client-external. All 43 have an individual node and an individual catalog row in this map.
- The Graphify CLI gate and the `graphify` skill are distinct. AEC requires the CLI query; it does not require activating the optional skill.
- Router recommendations are advisory and capped at five. The prompt hook uses its smaller client context cap. Project rules, AEC policy, user authorization, rights, and active-client permissions take precedence over skill advice.
- External skill descriptions in this document are concise AEC-authored routing summaries. Third-party skill bodies and payloads are not copied into this document or AEC's source tree.

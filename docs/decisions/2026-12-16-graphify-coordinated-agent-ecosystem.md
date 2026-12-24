# AEC Graphify-First Coordinator and Multi-Agent Workflow

**Status:** Approved target architecture; Task 12 is in progress. Tasks 0–11 are complete for the recorded scope. The Task 12.1 baseline and root/resource policy are recorded in the [resource ADR](2026-12-18-graphify-horizontal-resource-policy.md); the execution plan and STATUS carry the current gate state and sequence. Task 11 acceptance is verified on Linux Codex CLI `0.179.0-alpha.5.1` and VS Code Codex `0.178.0-alpha.5`, including linked parent/worker records with effective `gpt-6-luna` / `xhigh`. Stable Codex CLI `0.178.0` still has no demonstrated native dispatch; Claude CLI is absent; native macOS/Windows remain NOT RUN. This is not an all-client/platform or release-readiness claim. See [STATUS](../../STATUS.md), [the execution plan](../superpowers/plans/2026-12-16-aec-graphify-coordinated-multi-agent-orchestration.md), and [the verification record](../VERIFICATION_RECORD.md).

## Goal

Keep every AEC-handled project task anchored to the selected project's Graphify context. A central coordinator reads Graphify first, understands the user's outcome and project flow, then decides whether to work alone or assign scoped workstreams. Each worker returns its task breakdown, dependencies, risks, files, and proposed test cases to the coordinator. The coordinator reconciles the plan, directs troubleshooting, and owns final acceptance.

## AEC baseline at target analysis (2026-12-16)

- Codex and Claude prompt hooks run skill routing, but it is advisory: bounded recommendations carry component/rights metadata; the hook does not create tasks, spawn agents, or load full skill bodies. See [ARCHITECTURE.md](../../ARCHITECTURE.md), [scripts/skill_router.py](../../scripts/skill_router.py), and [scripts/skill_route_hook.py](../../scripts/skill_route_hook.py).
- Current architecture gives intent analysis, skill activation, execution, tools, and permissions to the active client. Graphify may be queried when relevant; there is no mandatory coordinator-first gate. See [core/ENGINEERING_RULES.md](../../core/ENGINEERING_RULES.md) and [core/EXECUTION_POLICY.md](../../core/EXECUTION_POLICY.md).
- Local chat memory and the foreground test runner exist, but neither provides task-level agent orchestration. See [scripts/chat_memory.py](../../scripts/chat_memory.py) and [scripts/test_runner.py](../../scripts/test_runner.py).
- The external AEC Graphify graph was queried for this analysis. STATUS records 979 nodes / 2,629 edges and describes its corpus as code-only. AEC goals and policy documents are therefore not yet connected to code in the graph.
- At target analysis, AEC policy used a fixed Luna/Sol model map. The user's updated target supersedes that mapping: the coordinator follows the model/effort selected for the active client invocation/session, and the user chooses each worker's model from what that client exposes. AEC must not impose a fixed model map. The hook supports Codex and Claude Code routing, but native delegation/model selection must be verified separately for each client and surface.
- The working tree already has unrelated modified and untracked files. Preserve them. This planning request does not authorize feature implementation, tests, staging, commits, or pushes.

## Target invariants

1. **Graphify first for every AEC-handled project task.** The coordinator queries the selected project's external graph before task interpretation, project-flow assumptions, or dispatch. Queries stay focused. Query a current graph; do not rebuild it on every prompt.
2. **Missing or stale graph has an explicit path.** Update or create the external graph before claiming Graphify-grounded work. If Graphify cannot run, report the blocker and do not claim complete graph coverage.
3. **Graphify is context, project sources are authority.** Verify graph findings against current canonical instructions and source files. Inferred edges are not facts until source-confirmed.
4. **Coordinator owns decomposition.** Identify outcome, constraints, scope, and acceptance evidence; map project flow; then choose coordinator-only, independent parallel, or sequential dependent work. Before substantial project work, read canonical project memory; if it is missing, create a source-backed baseline when writable or retain it in-session for read-only projects.
5. **Workers receive bounded assignments.** Include relevant graph findings/source pointers, goal, boundaries, dependencies, expected output, risks, and a request for the worker's breakdown and proposed test cases. Workers ask the coordinator for added context instead of broadening scope.
6. **Coordinator reconciles before execution.** Check overlap, dependencies, consistency with project intent, and proposed test coverage; then direct execution and troubleshooting.
7. **Skills are selected as needs emerge.** Use AEC's registered catalog at task start and again for a bounded subtask when troubleshooting finds a new skill need. Re-query Graphify when the relevant project area changes, check component scope and rights metadata, and give only the applicable full instructions to the responsible coordinator or worker in workflow order. If no suitable skill is installed, inspect source, revision, license, copyright, NOTICE, and rights before using the approved import path; do not install automatically or imply license clearance.
8. **Parallelism is conditional.** Simple tasks stay with the coordinator. Independent workstreams may run in parallel; dependent work runs sequentially. Bound concurrency and cost.
9. **Coordinator follows the active client session; users control worker models.** Each supported CLI/IDE adapter passes through the model and effort selected for its active session; AEC does not impose or override a coordinator model. The user may choose a different worker model using that client's native subagent configuration or invocation controls. If no override exists, the worker inherits the parent model according to that client. Use only models available to the active account/provider; do not assume cross-provider delegation. Follow client-specific precedence, surface the effective model, and never hide a client fallback. Subagents inherit the host session's permission boundary. Never select, invoke, or recommend Astra. Do not add paid APIs or a custom remote model router.
10. **Progress is a compact durable report.** Update the plan and STATUS at phase handoffs, decision changes, and blockers. Record outcome, decisions, task state, relevant files, skill/model choices, graph revision/query, verification, and open issues—not raw tool logs.
11. **Every changed phase synchronizes context.** Update affected authoritative docs/memory, incrementally refresh changed indexed Graphify sources, then query and validate against primary files before marking the phase complete. If no indexed source changed, query the current graph without an unnecessary rebuild.
12. **Test every task before its handoff.** Define acceptance cases during planning, finish the current numbered task, run and record its focused tests, and only then prepare the next task. Task 9 remains the final integrated Linux acceptance/regression matrix. If a test fails, repair the owning task, synchronize docs/Graphify, rerun the affected cases, and continue only after the task gate is green. Skip native macOS and Windows tests for this iteration.
13. **Project-root selection is explicit.** For an AEC-global task, use the AEC graph; for project work, use only the selected project's graph. If the root is missing or ambiguous, resolve it or report the blocker—never substitute another project graph.
14. **Keep original, assistant-generated, and third-party rights separate.** Write new AEC bridge code originally and record provenance. Assistant-generated files use the generated_output rights class; that label does not establish ownership, and pending rights block distribution. Keep third-party tools/skills isolated with their own source, revision, license, copyright, and notices; never copy or relicense their content as AEC. Unresolved rights block bundling or release. Install Graphify in the client profile, never as an AEC product dependency.
15. **Bound context and cost.** Reuse a current graph, query narrowly, and pass only relevant graph facts/source pointers to workers. Measure coordinator overhead and context size before setting budgets; do not send full graphs or transcripts by default.
16. **Prove client activation, not just file presence.** Verify fresh supported CLI and VS Code sessions actually enter the coordinator and can delegate. Report unavailable live surfaces as BLOCKED, not passed.
17. **Reuse evidence and do not loop blindly.** Preserve accepted decisions, avoid repeating an unchanged failed step, and continue diagnosis/fix in the same task when authorized. Never promise one-pass success.

## End-to-end flow

```mermaid
flowchart TD
  U[Prompt and selected project] --> C[Coordinator reads Graphify first]
  C --> P[Confirm outcome and project flow from primary sources]
  P --> D{Task shape and dependencies}
  D -->|Simple| S[Coordinator keeps task single-agent]
  D -->|Independent| A[Assign scoped workers]
  D -->|Dependent| Q[Sequence workstreams]
  A --> R[Workers return breakdown, risks, files, proposed tests]
  Q --> R
  R --> M[Coordinator reconciles scope and acceptance]
  S --> E[Execute]
  M --> E
  E --> N{New issue, skill, or project area?}
  N -->|Yes| C
  N -->|No| G[Update authoritative docs and affected Graphify sources]
  G --> V{All implementation complete?}
  V -->|No| C
  V -->|Yes| T[Run final test matrix]
  T --> F{Pass?}
  F -->|No| X[Fix, sync Graphify, rerun affected tests]
  X --> T
  F -->|Yes| Z[Final source and graph audit]
```

## Scenario coverage

| Situation | Coordinator/AEC behavior | Gate |
| --- | --- | --- |
| New project or missing graph | Resolve selected root, build external graph using Graphify's corpus/size workflow, query, then plan. | If blocked, report it; don't claim graph-grounded completion. |
| Current graph | Query relevant concepts/relationships before decomposition. | Verify findings against primary sources. |
| Stale graph or changed source | Refresh affected indexed inputs and query again before dispatch. | No assignments based on stale edges. |
| Simple task | Coordinator queries Graphify and works alone. | Avoid unnecessary workers. |
| Independent tasks | Assign separate workstreams; workers return breakdown and test proposals. | Coordinator checks overlap and reconciles. |
| Dependent tasks | Sequence assignments and pass accepted predecessor outputs forward. | No early start for dependent work. |
| Troubleshooting reveals a new cause/area | Worker reports evidence; coordinator re-queries, revises the plan, and redirects. | Preserve the original outcome and scope; do not repeat an unchanged failed step. |
| New skill needed | Re-run bounded catalog routing, review scope/rights, provide only to the relevant worker. | No silent install or implied license. |
| Missing/unclear skill rights | Use approved fallback or ask when authorization changes the action. | No unreviewed import. |
| Conflicting worker findings | Compare against source and Graphify, then request targeted follow-up. | Evidence over majority vote. |
| Agent/model unavailable | Report the model/client limitation; let the user choose a supported model or explicitly choose coordinator-model inheritance. | Never silently substitute a model or claim unexecuted work. |
| User selects different worker model | Apply the explicit per-agent setting when the active Codex surface supports it. | Verify the effective model; child keeps parent provider and permissions. |
| Project memory missing or read-only | Build a verified baseline when writable; otherwise keep it in-session, then re-query Graphify. | No invented project facts or writes to read-only projects. |
| Resume after compaction | Reload compact task state, re-query Graphify, validate changed source pointers. | Don't replay raw logs or trust stale state. |
| Final test failure | Direct repair, sync changed docs/Graphify, rerun affected cases and final suite. | Acceptance waits for evidence. |
| No or ambiguous project root | Resolve the project or AEC-global scope before querying. | Never reuse a different project's graph. |
| Graphify CLI/skill missing | Install Graphify only through its official profile-level path when permitted; otherwise report the blocker. | Never add Graphify as an AEC runtime dependency. |
| Rights or provenance unclear | Keep the component isolated and mark it pending; exclude it from distribution until resolved. | Preserve owner license and notices; no implied AEC ownership. |
| English/Indonesian prompts | Run equivalent routing cases through the same coordinator/skill matrix. | Check correct labels, order, false activations, and misses in both languages. |
| Repeated or large-context task | Reuse current graph and bounded memory; give workers only relevant source pointers. | Measure overhead and context size against Task 1 budgets. |
| Fresh client fails to activate | Record actual session evidence separately for CLI and VS Code. | Mark unsupported/unavailable paths BLOCKED; no static-only activation claim. |
| Cross-platform install question | State the currently evidenced support and skipped OS checks. | Do not claim universal installation/readiness without native evidence. |

## Client-neutral and portable target

AEC v1 requires every CLI that AEC explicitly declares supported: **Codex CLI and Claude Code CLI**. “All CLI” means this explicit supported-client set, not every third-party terminal agent. A new CLI needs a native adapter, documented capability evidence, and its own acceptance checks before AEC advertises it. VS Code entry points are listed and verified per extension; CLI parity is never assumed.

| Surface | Coordinator model | Native worker-model controls | Evidence and support boundary |
| --- | --- | --- | --- |
| Codex CLI | The model and effort selected for the active CLI session | Native subagents; explicit spawn values, `[agents]` defaults, and custom-agent model/effort fields. Custom-agent fields can take precedence when set. | Required v1 client; AEC worker profile is CONFIGURED and model-neutral. CLI `0.179.0-alpha.5.1` completed a bounded Graphify-first dispatch and coordinator reconciliation; linked parent/worker records show effective `gpt-6-luna` / `xhigh`. Stable CLI `0.178.0` still has no demonstrated native dispatch. Evidence applies only to the tested Linux pre-release build. |
| Codex in VS Code | The model and effort selected for that IDE session | Use the IDE's native subagent settings and inspect the effective model in that surface. | Required VS Code entry point. `openai.chatgpt` 26.1212.42035 is installed and workspace trust is confirmed. The linked `0.178.0-alpha.5` parent/worker records show the Graphify query before native spawn, bounded worker findings, coordinator reconciliation, and effective `gpt-6-luna` / `xhigh`. Evidence is scoped to this Linux session/version and does not imply every VS Code surface is verified. |
| Claude Code CLI | The model and effort selected for the active CLI session | Native subagents. Model precedence: per-invocation choice, subagent definition, `CLAUDE_CODE_SUBAGENT_MODEL`, then parent model. Installed mods and model allowlists can override or substitute; report the effective model and any fallback. | Required v1 client. No local `claude` executable is installed and the AEC worker profile is NOT_CONFIGURED; runtime verification is BLOCKED. |
| Claude Code in VS Code | The model and effort selected in that extension session | Use Claude Code's native controls only after the extension-specific subagent and effective-model behavior is verified. | Capability-gated surface. No Claude extension was found in the local or remote VS Code extension directories; runtime/delegation parity is BLOCKED. |
| Any other CLI or IDE | The active session selection exposed by that client | The client's own delegation and model settings; coordinator-only/sequential fallback if the capability is missing. | Not supported until an adapter and acceptance evidence are added. |

**Local evidence snapshot (2026-12-17, final Task 11 closeout):** Pop!_OS 26.04 LTS, Linux x86_64, Python 3.14.4; Codex CLI `0.179.0-alpha.5.1`; Claude Code CLI absent; `openai.chatgpt` 26.1212.42035. The Linux integrated suite passed 281 tests (AEC run `a63a1544bc9c4979ac5f4aba3b43080f`), and five focused profile tests passed in AEC run `4ee59e8e9af44943a335beaf2e89413a`. The AEC route hook and model-neutral worker profile report CONFIGURED. Linked Codex CLI and VS Code parent/worker records confirm Graphify-first dispatch, coordinator reconciliation, and effective `gpt-6-luna` / `xhigh` for both roles. Stable Codex CLI `0.178.0` still has no demonstrated native dispatch. Claude profile/runtime remains NOT_CONFIGURED/BLOCKED. Native macOS/Windows checks remain NOT RUN. The recorded hosted matrix at base commit `3cb4ca9` passed six of nine jobs, with Arch Linux, Debian 13, and Fedora 45 failing; this uncommitted tree has not been run through that hosted matrix.

Portability uses the existing path/config abstractions in `scripts/paths.py`: `AEC_HOME`, `AEC_STATE_HOME`, `CODEX_HOME`, `CLAUDE_CONFIG_DIR`, `AGENTS_SKILLS_HOME`, Linux `XDG_STATE_HOME`, macOS Application Support, and Windows `LOCALAPPDATA`. Use the existing host-native launchers, path joins, and client config locations; do not hard-code a host home or shell. Require each client to be installed and authenticated on the host. Portability is a target requirement, not an all-platform readiness claim.

Graphify is selected by canonical project root. AEC maintenance tasks use the AEC root's external graph; a task on another repository uses only that selected repository's graph. Resolve a missing/ambiguous root before planning, and never fall back to another project's graph. Keep each graph outside the product at the stable project-key path under `${XDG_DATA_HOME:-~/.local/share}/ai-engineering/graphs/<sha256-root>/graphify-out`.

For AEC task preflight, use a focused first Graphify query capped at 900 output tokens. If it is truncated or too broad, narrow the query before dispatch instead of dumping more of the graph. A second query is allowed when a concrete gap remains; later queries require a changed hypothesis or phase and must be recorded. This caps Graphify output, not total model tokens or API cost. Workers receive only the relevant graph summary and source pointers, not the full graph or transcript. Do not claim token savings when client counters are unavailable.

## Locked Task 1 decisions

- **Model choice:** the coordinator follows the active CLI/IDE session model and effort. AEC does not select a coordinator model or assign fixed worker models. The user selects each worker model/effort from options exposed by the active client/profile; no explicit override means native parent inheritance. Preserve the existing no-Astra rule and do not add a paid API or custom model router. Task 5 updates the governing policy to this accepted model-neutral contract.
- **Native precedence:** Codex resolves worker model/effort from explicit spawn values, `[agents]` defaults, then the parent, while a custom agent's own `model`/effort value can take precedence when present. Claude Code uses per-invocation model, subagent definition, `CLAUDE_CODE_SUBAGENT_MODEL`, then parent; installed spawn hooks and `availableModels` restrictions may change the effective result. These are separate client contracts. The coordinator reports the model actually shown by the client and never disguises a substitution. A child does not gain permissions, credentials, or another provider merely because its model changes; verify those inheritance rules per client.
- **Fan-out and cost:** one coordinator may request at most **three concurrent workers**; the effective ceiling is the lowest of three, the user's chosen limit, and the active client's native limit. Use workers only for independent, bounded tasks; keep dependent or small work sequential. Do not mutate user-level client settings to enforce a cap. If the client cannot expose or honor a limit, use coordinator-only/sequential work and report the limitation. There is no portable per-worker token meter, so bound context with focused Graphify queries, source pointers, compact task packets/results, and client-native usage reporting where available.
- **Graph/memory scope:** selected project root is explicit or resolved from the active workspace. For AEC's own maintenance, use the AEC project root. Read the selected project's canonical instructions/memory after Graphify; create a concise source-backed baseline only when substantial work requires it and the selected project is writable. For no or ambiguous root, resolve or ask before graph selection; never use a different project's graph as a substitute.
- **Task 2 corpus:** include `AGENTS.md`, `PROJECT.md`, `README.md`, `ARCHITECTURE.md`; all nine AEC `core/*.md` policies; Codex and Claude adapter READMEs; the accepted AEC target decision and plan; `docs/CHAT_MEMORY.md`; and the relevant coordinator/path/router sources and tests (`scripts/aec`, `scripts/paths.py`, `scripts/skill_router.py`, `scripts/skill_route_hook.py`, `scripts/chat_integrations.py`, `scripts/chat_memory.py`, `scripts/test_runner.py`, plus `tests/test_paths.py`, `tests/test_skill_router.py`, `tests/test_skill_route_hook.py`, `tests/test_templates.py`, and `tests/test_aec.py`). Add no unrelated projects.
- **Task 2 exclusions:** keep secrets, credentials, raw chat archives/transcripts, ignored client configs and state, `STATUS.md` historical machine-specific entries, runtime logs, backups, reports, caches, generated `images-render/`, and all graph output out of the corpus. `STATUS.md` remains directly readable canonical progress state; it is excluded from Graphify to avoid stale local history dominating intent.
- **Rights:** keep user-authored work, assistant-generated output, AEC bridge code, and each third-party skill/license/NOTICE separate. AEC's bridge license cannot absorb skill rights. Pending rights block distribution. No third-party payload or license is changed by Task 1.
- **Implementation boundaries:** later work updates AEC rules/templates and thin client adapters while the active CLI/IDE owns native execution, model resolution, tools, provider, authentication, and permissions. Candidate review points are `core/ENGINEERING_RULES.md`, `core/EXECUTION_POLICY.md`, `core/CONTEXT_POLICY.md`, `core/ARCHITECTURE_POLICY.md`, `core/DOCUMENTATION_POLICY.md`, `ARCHITECTURE.md`, `README.md`, the Codex/Claude adapter READMEs, supported project templates, `scripts/aec`, `scripts/paths.py`, existing route hooks, and their focused tests. Task 1 does not edit client configuration or implement runtime delegation.
- **Test phases:** Task 1's documentation/path preflight is complete. Run each numbered task's focused tests after implementation and before preparing its successor. Task 9 is the final integrated Linux regression matrix; native macOS/Windows checks remain deferred as explicitly requested.

## Client model-selection contract

The coordinator model always follows the active CLI/IDE session. Worker choices belong to the user and to that client: explicit per-invocation values, agent definitions, and defaults are honored using the client's documented precedence. When there is no worker override, use the client's native inheritance. Report the effective worker model, effort, and any fallback when the client exposes them; if it does not, mark the capability unverified rather than claiming a match. User model choices stay within the active account/provider capabilities. AEC must not silently substitute, cross providers by assumption, or change permission boundaries.

### User-selected AEC worker model pin (2026-12-18)

The default remains model-neutral. On explicit user command, `aec subagent model set --client <client> --model <id>` stores the choice inside the marked native `aec-worker` profile; `aec agents setup` preserves it, and `aec subagent model clear --client <client>` removes the profile's model override after backing up the file. Codex accepts a model present in the active native catalog, with `--allow-unverified` as an explicit opt-in when that check is unavailable or does not list the value. Claude model IDs/aliases are accepted as user input because Claude Code exposes no shared account catalog; account entitlement remains unverified. The coordinator must select the named profile and omit a conflicting per-invocation model. If the client cannot honor the selected model, the assignment stops without silent fallback. This is an AEC dispatch/profile contract, not a way to override client safety, managed policies, account access, provider boundaries, permissions, or runtime precedence; Claude Code's explicit per-invocation value can still override its profile. Local LLM detection is informational: it does not switch the client's provider or prove that the active client supports that local model. Fresh-session activation and effective model remain NOT VERIFIED until client runtime evidence is collected.

Official references reviewed for this scope: [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents), [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference), [Claude Code subagents](https://code.claude.com/docs/en/sub-agents), and [Claude Code in VS Code](https://code.claude.com/docs/en/vs-code).

## Completion evidence

Complete only when source-backed evidence shows every declared supported CLI/client uses the coordinator-first Graphify gate; the coordinator reads or establishes canonical memory, plans before dispatch, and receives scoped worker findings/test proposals; changed phases synchronize docs and Graphify; user-selected model behavior is verified per client without hidden fallback; the portable core uses platform abstractions; original, assistant-generated, and third-party rights remain separate; live client activation is evidenced; and the final Linux matrix passes. Report macOS/Windows as NOT RUN and never claim all-platform verification.

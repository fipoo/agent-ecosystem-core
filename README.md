# Agent Ecosystem Core (AEC)

> **Development preview.** AEC is under active development and is not a stable cross-platform release. Hosted CI run [#14](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52280591583) passed 9/9 jobs on `testing-ai` commit `d35967c003874a3aeed48d814c13525624c71cdb`. The current uncommitted worktree on that branch passes **571/571** local tests in 227.362 seconds; Hosted CI has not run on this exact worktree. Earlier run [#11](https://github.com/fipoo/agent-ecosystem-core/actions/runs/51599390151) on `main` passed seven of nine jobs and exposed Windows test failures. This source state carries no AEC reuse license; see the [licensing boundaries](docs/LICENSING.md) and [portability support matrix](docs/portability/SUPPORT_MATRIX.md) for exact scope and remaining evidence.

**AEC always means Agent Ecosystem Core** in public product material. `AI Engineering Core` is a legacy internal name retained only where compatibility, existing paths, or history require it; it does not define AEC's product identity or licensing scope.

AEC is a portable, local framework that connects coding-agent clients to reusable skills, project instructions, project memory habits, and verification workflows. Its goal is to help an agent understand the selected project and the user's intended outcome before it acts, then keep the work aligned with project rules and current evidence.

AEC is the **Agent Ecosystem Core orchestrator**: it discovers available skills, recommends a task-scoped combination, and manages supported local skill copies while keeping each component's source and rights separate. After setup, the Codex/Claude `UserPromptSubmit` hook resolves the session workspace against explicitly registered Graphify roots and runs a bounded parent-index and selected-shard preflight, with at most two fresh provenance-linked siblings, before local skill ranking. A grounded-ready query may provide validated source evidence to the router. If a workspace path resolves but its graph is missing, stale, unregistered, or incomplete, the hook still returns a local, unverified skill shortlist with no graph evidence and reports the blocker. An unresolved workspace withholds recommendations and reports the blocker rather than guessing a project. It never calls a shortlist graph-grounded or loads skill bodies. The hook does not register roots, refresh shards, or crawl home directories. The active client still controls skill activation, permissions, tools, and authentication. Its context is workflow guidance, not a runtime sandbox or guarantee that the client follows every recommendation. AEC does not add a persistent service or watcher. Its optional chat-memory feature stores request points as local JSONL and keeps normalized user and assistant messages in compressed JSONL, with content-addressed images and per-session handling reports. Raw tool logs are omitted. It can start a one-shot history-import worker.

## What AEC helps with

- **Project discovery:** inspect a selected project within a bounded scope and read its instructions before making changes.
- **Relevant skill routing:** use the skills that fit the current request and their required order, instead of loading every workflow for every prompt.
- **Native worker roles:** install Codex and Claude worker profiles that inherit the client model by default, with an opt-in AEC model pin for `aec-worker`.
- **Safe skill composition:** keep user and project rules above skill guidance, treat third-party instructions as untrusted task-scoped input, preserve upstream rights/notices, honor an explicitly requested available skill by name, ignore negated skill names, and return `ASK_CLIENT` when a relevant skill identity collision makes selection ambiguous.
- **Project memory:** keep durable project facts, decisions, constraints, and next steps in the project's canonical Markdown files, following that project's own rules.
- **Local chat memory:** optionally archive and search Codex and Claude Code histories locally, saving at session start/end, compaction, and successful Git main updates made through the client. Recall stays bounded and untrusted; AEC leaves native compaction settings unchanged. See the [local chat-memory guide](docs/CHAT_MEMORY.md).
- **Skill management:** add, update, check, and link explicitly registered skills in supported client discovery paths while keeping AEC release files separate from local third-party copies.
- **Verification and handoff:** connect a request to observable checks, document actual results, and carry forward unresolved blockers. AEC architecture and QA skills hand off source-backed design, Mermaid deltas or unchanged-flow reasons, and coordinator-verified test and Graphify evidence.
- **Workspace write guard:** optional client hooks check that future AEC writer calls stay within the registered active project and preserve native approval. The hooks do not create a writer or change sandbox or mount permissions.
- **Portability:** use paths relative to the AEC installation where possible, and let the user choose separate AEC, state, and client-profile locations.

## Recent portability updates

- Graphify storage now resolves independently from the source checkout: an absolute `AEC_GRAPH_HOME`, then `XDG_DATA_HOME`, then the platform user data directory. First setup registers AEC only; `aec graph sync` refreshes only explicitly registered roots in sequence, while the parent index records membership without copying shard contents.
- The Windows CMD launcher now preserves command exit codes. Its source-contract test passed in the latest Linux suite, and CI definitions cover successful and failing commands through both CMD and PowerShell launchers; these new checks have not run on a native Windows host.
- `aec graph storage` reports the current allocated bytes and headroom; the support matrix records the live figures captured for this review and the full portability evidence.

## How a request flows

1. The active client reads AEC's global guidance and only the selected project's control instructions needed to resolve its root and canonical reading order.
2. Before interpreting project flow, planning, or dispatch, the coordinator queries the selected root's external Graphify graph. AEC-global maintenance uses the AEC graph; a project task uses only its selected project's graph. A missing or stale graph is updated through Graphify's native external workflow. Missing CLI/skill, unavailable coverage, or ambiguous roots are reported as blockers rather than silently redirected.
3. After the graph query, the coordinator runs `aec scan <selected-root>`. An empty selected directory is `FRESH`; existing content or registration is `CONTINUING`. A missing unregistered path is `UNRESOLVED` because it may be an unmounted or mistyped project. The scan's `flow_gate` names the next required step and blocks unresolved or unavailable roots. Continuing work revalidates canonical instructions, memory, and any handoff; substantial work without memory first creates a concise verified baseline. Fresh work captures user-approved requirements and acceptance evidence before product implementation; `aec init` installs AEC scaffolding only, while `aec adopt` adds AEC integration to an existing project.
4. The `UserPromptSubmit` hook resolves the active workspace, checks the parent index and selected shard, then checks freshness and coverage before running the skill router. Its Graphify question is generated in English from bounded intent terms and preserved code identifiers; response-language guidance follows the user's message. The hook uses up to three task-relevant Graphify seeds. For a current, covered query that is truncated or over budget, shared recovery allows at most three retries (not counting the initial query). The first retry of a broad traversal goes directly to depth 1; later retries raise the depth-1 budget geometrically up to the 20,000-token AEC query limit. If output remains incomplete at the retry or budget limit, recovery stops with a bounded root-cause review diagnostic; the cause stays unconfirmed until checked against source and graph evidence. Validated source pointers can support an already relevant skill candidate, but cannot create a route on their own. With grounded-ready coverage, the hook can pass validated Graphify evidence to the router. If Graphify is missing, stale, unregistered, or incomplete but the workspace path is resolved, it runs local routing without graph evidence and labels the shortlist unverified. If the workspace itself is unresolved, it returns the observed blocker without a shortlist. Neither path registers a root or refreshes a shard implicitly. Routing remains advisory, and skill bodies stay unopened until canonical project context is established. It honors an explicitly requested available skill name before broad semantic matches, ignores clearly negated skill names, and the CLI can recommend up to five skills for distinct intents. It reports shortlist/catalog limits and component-scope and rights-review metadata; these labels are evidence, not ownership or permission claims. Ambiguous relevant copies return `ASK_CLIENT`. If the hook is absent or untrusted, follow the same gate manually and run `aec skill route` before opening skill bodies. If troubleshooting reveals a new skill need, re-query Graphify when the project area changes, route that scoped subtask again, check scope/rights, and give only the applicable full instructions to its responsible worker in workflow order. Missing skills use the reviewed `aec skill add` path; do not install automatically or imply license clearance.

Set `AEC_ROUTE_METRICS=1` when launching the hook to write prompt/context word and byte counts, Graphify output bytes/status, and local routing latency to stderr. Native input/output/cache token counts stay `UNMEASURED` unless the client supplies observed counters; AEC does not estimate or invent token usage.
5. The coordinator frames the task from verified project evidence, then chooses coordinator-only work for small or coupled changes, parallel work only for independent bounded assignments with disjoint ownership and fresh client-reported capacity, or sequential work for dependencies. It requests at most three concurrent workers and honors any lower user/client limit. `aec task packet` includes acceptance criteria, Graphify hash/query/seed, source pointers, boundaries, owned files, dependencies, output, and risks. Missing worker capacity, source pointers, or file ownership keeps work coordinator-only; overlap or dependencies serialize it. The coordinator reconciles proposals before execution; proposals never count as test results. The coordinator follows the active CLI/IDE session's selected model and effort. AEC workers inherit the client model unless the user pins a model to `aec-worker`; a pinned profile is invoked without a conflicting per-spawn model. The client still owns activation, safety, account access, provider, tools, and permissions. If delegation is unavailable, the coordinator works alone or sequentially; it does not simulate agents.
6. The agent verifies the result, updates canonical project memory and affected Graphify sources when appropriate, then reports what passed and what remains open.

Codex uses progressive disclosure for skills: it starts with each skill's name, description, and path, then reads the full `SKILL.md` only after selection. Supporting references and assets are opened when the selected workflow needs them. Keep AEC first-party descriptions concise and task-specific; AEC does not preload every skill body or control the client's context budget. See the [official Codex skills guide](https://developers.openai.com/codex/skills).

AEC orchestrates discovery, recommendation, safe composition guidance, and supported local lifecycle operations. It does not activate a skill by itself, guarantee that every client follows the recommendation, expose a tool, or allow a write. `aec doctor` and `aec skill check` report local configuration and integrity; they do not prove fresh-session activation or semantic skill quality. Skill inventory reports AEC's management scope separately from each component's rights evidence.

Automatic routing is configured with `aec setup`. To manage it separately or check its state:

```sh
python3 scripts/aec skill routing status
python3 scripts/aec skill routing setup
python3 scripts/aec skill routing remove
```

Manage the workspace-write scope guards separately:

```sh
python3 scripts/aec workspace write permissions status
python3 scripts/aec workspace write permissions setup
python3 scripts/aec workspace write permissions remove
```

These hooks match only the future `aec_workspace` MCP tools `write_probe` and `write_file`. Codex scope checks deny invalid calls and leave valid calls to the server's native prompt policy; Claude Code asks for confirmation on valid calls. No hook auto-approves a write. The writer adapter is not implemented yet, so configuring the guards does not make the workspace writable and the bridge remains `NOT_VERIFIED`. Review/trust the changed hooks in each client before relying on them.

The first use of a changed hook may require trust review in the active Codex or Claude client. To ask the local router for a bounded shortlist manually:

```sh
python3 scripts/aec skill route --project . --task "Fix the browser navigation bug and verify keyboard accessibility"
```

The command checks known project-root markers plus at most 512 entries across one level of common source folders. For the skill catalog, it checks configured client roots, AEC's manifest-filtered skill source, and immediate project roots (`.agents/skills`, `.codex/skills`, `.claude/skills`, and `skills`), bounded to 256 entries and 8 KiB of frontmatter per skill. AEC source copies are eligible only when explicitly registered as `aec_bundle`, `aec_local_only`, `local_external`, or an `aec skill add` entry. Unregistered AEC-local folders are excluded from routing and linking. It returns a primary recommendation and up to four distinct-intent supports, a catalog summary, heuristic match band, and routing time. If more distinct eligible matches remain, the result reports the count and up to five additional skill paths with rights metadata so the active agent can inspect them without silently treating the capped shortlist as complete. The hook also flags when discovery reaches the 256-entry catalog bound. Pass `--catalog` to include discovered names and descriptions; `--max-skills 1..5` sets the total shortlist cap. New skills without explicit aliases can match through their name/description metadata, but users may still need to name a domain or skill directly when wording is ambiguous. Scores are ranking hints, not calibrated confidence; 100% accuracy for arbitrary prompts is not guaranteed. The router does not load full skill procedures, walk roots recursively, or use a network. It only advises: Codex/Claude decides whether the selected full skill instructions are actually loaded. The `300 ms` target covers this local recommendation step only; model choice, skill-body loading, and client activation are excluded.

### Native worker profiles and model choice

`aec setup` and `aec sync` install worker roles for Codex and Claude. They inherit each client's model by default. Inspect model choices, pin a choice for the AEC worker, or clear the pin with:

```sh
python3 scripts/aec subagent model list --client codex
python3 scripts/aec subagent model set --client codex --model <model-id>
python3 scripts/aec subagent model set --client claude --model <model-id-or-alias>
python3 scripts/aec subagent model clear --client codex
python3 scripts/aec agents status --client all
python3 scripts/aec agents setup --client codex
python3 scripts/aec agents remove --client claude
```

The default files are `$CODEX_HOME/agents/aec-worker.toml` (normally `~/.codex/agents/aec-worker.toml`) and `$CLAUDE_CONFIG_DIR/agents/aec-worker.md` (normally `~/.claude/agents/aec-worker.md`). AEC respects client path overrides. `model set` writes the selected model inside the AEC-managed profile block, backs up the profile, and subsequent `agents setup` preserves that selection. `model clear` removes the model field from the AEC worker profile after backing it up. AEC does not edit client `config.toml` or `settings.json`; other content outside managed markers remains user-owned. Removal preflights profiles and preserves other user edits.

The role profiles ask workers to follow a bounded coordinator packet, stay within the assigned project and writable files, report breakdown/dependencies/risks/files/proposed tests/evidence/blockers, and request missing context from the coordinator. The selected model applies when the native client loads and spawns `aec-worker`; start or reload a client session after changing the profile. AEC's profile setting is not proof of live activation. Codex CLI, Claude Code CLI, and each VS Code harness must be checked separately before claiming runtime support.

The coordinator keeps the model and effort selected for its active client session. Worker model pins apply only to the named `aec-worker` profile; they do not switch providers, change reasoning effort, or expand session permissions. Codex choices are checked against its native model catalog; `--allow-unverified` is required when that catalog is unavailable or does not list the requested value. Claude Code has no shared account catalog, so its manually supplied model value and entitlement remain unverified. Local Ollama/LM Studio detection in `model list` does not establish that the active client can use those models; select one only when the client itself exposes it through its configured provider. Codex profile models take precedence under native custom-agent rules. Claude Code's per-invocation model parameter can override the profile; AEC asks the coordinator not to send a conflicting parameter, but cannot override Claude's runtime policy, allowlists, or direct caller settings. If the client cannot honor the pin, stop the AEC assignment instead of silently substituting. See the [Codex subagent guide](https://developers.openai.com/codex/multi-agent), [Codex configuration reference](https://developers.openai.com/codex/config-reference/), and [Claude Code subagent guide](https://code.claude.com/docs/en/sub-agents).

Inspect the model values visible in user-level client settings with:

```sh
python3 scripts/aec subagent model list
python3 scripts/aec subagent model list --client codex --json
```

The human-readable output separates model choices reported by the installed Codex client's native `model/list` catalog from locally configured worker overrides; `--json` includes detailed source paths and catalog status. For Claude Code, it lists settings, allowlists, picker entries, agent definitions, and environment overrides because Claude Code has no shared account-catalog API for AEC to query. It also makes bounded, read-only requests to the default localhost Ollama and LM Studio endpoints to detect servers and list their model IDs. AEC does not extract or print credentials; Codex app-server may use its normal client-managed authentication. Local-model discovery does not contact remote hosts. A listed model does not prove account entitlement or subagent compatibility, and local runtime models still need a supported client configuration before workers can use them. VS Code's live session state is not inspected.

There is no shared model-list API across Codex and Claude Code. AEC asks the installed Codex app-server for its native `model/list` catalog; the active Codex client may use its normal local profile and authentication to provide it. Anthropic separately exposes `GET /v1/models` for API credentials, but that is not Claude Code's account/subagent picker and AEC does not call it. Neither catalog reports a universal subagent-compatibility guarantee. See the [Codex app-server model list](https://learn.chatgpt.com/docs/app-server), [OpenAI account model catalog](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference), and [Anthropic List Models API](https://platform.claude.com/docs/en/api/models/list). Local model discovery uses Ollama's [`/api/tags`](https://github.com/ollama/ollama/blob/main/docs/openapi.yaml) and LM Studio's [`/api/v1/models`](https://lmstudio.ai/docs/developer/rest/list) on localhost only.

## Main components

| Component | Role |
|---|---|
| `core/` | Global policies for engineering, discovery, security, architecture, context, documentation, and quality. |
| `skills/` | Workflows that the active client can discover and apply when relevant. Each skill keeps its own license and attribution; folder names and installation origin do not prove authorship. |
| `scripts/aec` and `scripts/` | Portable CLI entry points and Python standard-library implementation for discovery, setup, native worker profiles, skill lifecycle, local chat memory, quality, reports, backup, and rollback. |
| `templates/` | Minimal, standard, and enterprise project-documentation profiles for explicit `aec init` or `aec adopt` operations. |
| `adapters/` and `integrations/` | Guidance for supported clients and optional client-provided tools. AEC does not install or grant access to those tools. |
| AEC state directory | User-level registries, skill-source metadata, backups, generated reports, and (when enabled) compact local chat JSONL, content-addressed images, reports, and search indexes. State paths can be selected separately from the source folder. |
| Selected project | Project-owned canonical instructions and memory. AEC operates on a project only when the user selects or supplies its path. |

For a detailed system map and permission boundaries, see [ARCHITECTURE.md](ARCHITECTURE.md).

## Skills and per-skill licensing

Inventory counts are dated, machine-specific evidence, not the default bundle or a promise about every active profile. The 2026-12-23 AEC candidate manifest has 94 component records and 201 unique existing file entries. All 88 modified or new working-tree paths are represented in those inventories. Rights-review counts are 21 `generated_output_no_license_grant`, 47 `source_attribution_not_asserted`, 19 `upstream_license_retained`, and 7 `host_external_not_vendored`; the active skill check reports zero pending bundle entries. The 47 AEC source entries make no per-component origin, ownership, or license assertion and are not a source-publication gate. The 13 assistant-generated AEC skills remain `aec_local_only` with no outbound license grant. This records scope and current evidence; it does not clear the repository for broad reuse. Agent Ecosystem Core is the integration bridge: every skill keeps its actual rights holder, license, and notices; an AEC bridge license cannot absorb, replace, or sublicense skill content. Third-party payloads stay outside AEC release/update payloads, and their local copies retain their own terms. `aec update` refuses to distribute any `aec_bundle` skill without a verified rights status and its own inventoried license file, even with `--force`; `aec_local_only` payloads are excluded. See [AEC licensing boundaries](docs/LICENSING.md), [the dated provenance audit](docs/skill-provenance-audit.md), and use `aec skill list` to inspect a specific machine's active profile. `aec skill check` reports operational health separately from the per-skill `rights_review`; a healthy local profile does not mean the skills or repository are cleared for redistribution.

### Recommended profile for a fresh installation

Choose the groups that fit the user's work; AEC does not automatically fetch optional third-party skills. Use `aec skill add` for an individual skill or a reviewed local bundle with `aec skill add-all`. The [installation guide](docs/INSTALLATION.md) documents both workflows.

| Use | Recommended skills | Source / handling |
|---|---|---|
| General AEC context | `aec-context-efficiency` | AEC-local-only; no outbound license is granted. |
| Resume, CV, and career profile work | `aec-career-profile` | AEC-local-only; no outbound license is granted. Add when this workflow is useful. |
| Software development workflow | `brainstorming`, `diagnosing-superpowers`, `dispatching-parallel-agents`, `executing-plans`, `finishing-a-development-branch`, `receiving-code-review`, `requesting-code-review`, `subagent-driven-development`, `systematic-debugging`, `test-driven-development`, `using-git-worktrees`, `using-superpowers`, `verification-before-completion`, `writing-plans`, `writing-skills` | Third-party `obra/superpowers`, pinned in the local profile; preserve its upstream license and notices. |
| Debugging and code quality | `mattpocock-diagnosing-bugs`, `antislop`, `ponytail` | Third-party sources are traceable; the batch builder pins upstream revisions and records resolved commits. |
| Frontend/UI work | `design-taste-frontend` | Optional third-party source pinned by the batch builder; resolved commit is recorded. |
| UI/UX design intelligence | `ui-ux-pro-max` | Pinned in the recommended bundle with its design database and upstream MIT license; upstream font/icon provenance records are retained. |
| Reverse engineering shipped applications and web behavior | `reverse-engineer-anything` | Pinned in the recommended bundle with upstream MIT license. The REA MCP server and analysis engines require separate setup. |
| CLI-driven office tools | `cli-hub-meta-skill` | Optional CLI-Anything skill, pinned in this Linux client profile to `34f519533bc175d2fe287ab8316b0dd99bb9cc43`; its exact skill copy and Apache-2.0 LICENSE are retained/verified locally. It stays outside AEC distribution. |
| Knowledge graphs | `graphify` | Optional client-external skill. The active Linux 0.9.126 copy has profile-specific Apache-2.0 source and notice evidence; check other profiles independently. |

**Distribution status:** the user confirms all 14 listed skill outputs were generated by the assistant without third-party material. Thirteen are AEC-local-only (`aec-architecture`, `aec-career-profile`, `aec-context-efficiency`, `aec-desktop-bridge`, `aec-engineering-governance`, `aec-image-generation`, `aec-implementation`, `aec-product-requirements`, `aec-project-discovery`, `aec-quality-assurance`, `aec-release-readiness`, `aec-security-performance`, and `aec-uiux-browser`); LinkedIn remains client-managed outside the AEC manifest. The 13 manifest entries record `assistant_generated` / `generated_output` / `generated_output_no_license_grant`; no outbound license is granted. A targeted comparison found no exact file matches or 12-word phrase matches between the 17 output files (15 AEC files and 2 LinkedIn files) and the known local/client external corpus (1,747 files; 1,577 readable non-license text files). This is not a universal similarity search or a license grant.

For per-skill ownership evidence, license files, source pins, and unresolved items, see the [skill provenance and license audit](docs/skill-provenance-audit.md) and [AEC licensing boundaries](docs/LICENSING.md). A clean local integrity hash does not prove authorship, upstream equivalence, or redistribution rights. Keep verification evidence separate for AEC and third-party components in the [verification record](docs/VERIFICATION_RECORD.md).

### Add the recommended third-party skills in one batch on macOS

From the AEC checkout on your Mac, run the following. It builds a persistent 21-skill source bundle under macOS Application Support, shows an install preview, then installs the batch after you review it:

```sh
BUNDLE="$HOME/Library/Application Support/AI Engineering/skill-sources/recommended-profile"
python3 scripts/build_recommended_skill_bundle.py --output "$BUNDLE"
python3 scripts/aec skill add-all "$BUNDLE" --dry-run
# If the preview lists the expected 21 skills and no conflicts:
python3 scripts/aec skill add-all "$BUNDLE"
python3 scripts/aec skill check
```

The builder fetches upstream skills at the audited refs, records each resolved commit, any frontmatter-name or H1 adaptation, and notice handling in `$BUNDLE/SOURCES.md`, and preserves the previous generated bundle when refreshed. Keep this directory in place: AEC uses its skill folders as the saved sources for later updates. The batch excludes the external CLI-Anything and Graphify skills, plus 13 AEC-local-only skills with no outbound license grant. The [installation guide](docs/INSTALLATION.md) covers updates, conflicts, and failures.

## Project memory and Graphify

Project memory belongs in the selected project's own canonical files, such as `AGENTS.md`, `CLAUDE.md`, `PROJECT.md`, `STATUS.md`, or `docs/PROJECT_INDEX.md`, according to that project's rules. AEC should update the existing source of truth rather than create duplicate memory files.

For every AEC-handled project task, including simple tasks, the coordinator queries the selected project's external Graphify graph before project-flow analysis, planning, or dispatch. AEC-global maintenance uses the AEC graph; project work uses only that project's graph. Missing or stale graphs follow Graphify's native external update workflow; unavailable or incomplete coverage is a visible blocker, not a grounded completion claim. Project sources and instructions remain authoritative. Graphify is installed in the user/client profile and is not an AEC application dependency.

AEC keeps an external parent registry plus a compact Graphify parent membership index. First `aec setup` registers only AEC; add another selected project explicitly with `python3 scripts/aec graph register /path/to/project`. `python3 scripts/aec graph status` returns `READY` only when every registered shard has current graph and source hashes, complete observed coverage, no pending semantic documents, and a current parent index. Otherwise it returns `BLOCKED` with per-root evidence. `python3 scripts/aec graph sync` refreshes only registered roots sequentially before reconciling parent membership and reports `CURRENT`, `UPDATED`, or `BLOCKED`. No command discovers roots. Registration does not scan or index source files: it records canonical identity, external shard path, graph hash/revision, coverage and quota metadata, and compact node references. Each shard stays separate; the parent adds one membership edge per registered shard without copying child contents or inventing semantic dependencies. The 16 MiB registry is authoritative. Missing shards, stale hashes, pending semantic documents, and quota pauses remain visible for review.

Use `python3 scripts/aec graph link add ...` to record a cross-shard link only when both roots and shard nodes are registered/current and both non-sensitive source files can be verified. Each link keeps its evidence status (`EXTRACTED`, `INFERRED`, `AMBIGUOUS`, or `USER_VERIFIED`), relation, confidence, source location, graph hashes, and source-content hashes. Refreshing a graph does not overwrite the evidence status; query-time hash checks surface stale links separately. `python3 scripts/aec graph query <selected-root> "<task question>"` defaults to depth 1 and a 10,000-token Graphify budget, selects one unambiguous task-matching node seed when available, and prints a bounded source-pointer summary with freshness, coverage, and truncation state. A truncated or over-budget selected-shard result gets at most three automatic retries (excluding the initial query); a broad traversal goes directly to depth 1 on its first retry, then depth-1 retries increase the budget geometrically up to the 20,000-token AEC query limit. Sibling queries stay within their shared allocation. If retry or budget limits are reached, recovery stops and returns a bounded root-cause review diagnostic with the cause marked unconfirmed until source and graph evidence are checked. It returns `BLOCKED` before querying when root registration, parent index, source hashes, freshness, or coverage is incomplete; unresolved truncation or budget overflow remains `BLOCKED`. Set `--seed <node-id>` to focus the query explicitly; use `--depth 2` through `--depth 6` only when broader traversal is needed. `--json` returns the complete machine-readable result. Broader traversals may route to at most four fresh linked siblings whose linked endpoint appears in the parent result. Ambiguous and inferred links below 0.75 confidence are reported but not followed. `python3 scripts/aec graph refresh <registered-root>` runs Graphify's local incremental code update and merges semantic results only from current per-file Graphify cache entries. A cache miss, incomplete extraction, stale source hash, or incomplete coverage keeps the active shard unchanged and returns `BLOCKED`; complete candidates publish atomically. These commands do not crawl for roots, copy shard contents into the persistent parent, or send content to a semantic API.

`python3 scripts/aec graph storage [root]` reports allocated Graphify bytes, per-root and aggregate limits, warning state, and the filesystem reserve. Writes pause before crossing a 75% warning threshold's hard limit or the free-space reserve. Refresh stages the native Graphify update, validates it, then publishes it atomically while retaining one checksum-verified rollback; legacy snapshots and unrelated data are preserved. Pass `--preserve-source <relative-path>` once per source that must remain unchanged in this refresh; AEC restores its original manifest row after native detection and extraction. Use `python3 scripts/aec graph rollback <root> [--snapshot <id>]` to restore a verified snapshot. For a query that needs multiple linked shards together, add `--temporary-view`: Graphify merges only the selected shard and relevant linked siblings into a quota-checked, provenance-tracked view, then AEC removes that task-owned view on success or failure. The persistent parent Graphify graph stores shard membership only; source-level cross-shard links remain separate and require verified provenance.

## Requirements

- Python 3.11 or newer.
- Linux, macOS, or Windows for the intended portable workflow; native coverage is still in progress.
- Directory-symlink support for client skill links. On Windows, setup checks this capability before writing.

AEC uses Python's standard library for its CLI. Optional client integrations still depend on the active client's installation, authentication, and permissions.

### Task-based browser control

AEC can connect Codex and Claude Code to a dedicated local Chrome profile through Chrome DevTools MCP. Setup is per device; the user signs in to websites such as Telegram Web once in that AEC profile, and those logins persist locally while the browser closes after 10 minutes idle. The browser opens only when the AI client calls its browser tools.

```sh
python3 scripts/aec browser status
python3 scripts/aec browser setup --client all --dry-run
python3 scripts/aec browser setup --client all
```

This supports Linux, macOS, and Windows when Python 3.11+, Google Chrome, a supported AI client, and Node/npm (`npx`) with Node 20.19+, 22.12+, or 23+ are present. It controls Chrome pages, not every native application or another computer. See [browser bridge setup and limits](integrations/browser-testing.md) for sign-in, session lifecycle, cleanup, and removal details.

## Install and set up

AEC is a source-based Python CLI; it does not currently ship as a `.dmg`, `.msi`, or Linux package. `setup` configures AEC's global Codex instructions and skill links for the current user. It does not install the AI client or grant it permissions. Follow the [installation and troubleshooting guide](docs/INSTALLATION.md) for per-platform commands, verification, and failure recovery.

## Run the CLI

From the AEC source folder:

```sh
# Linux and macOS
python3 scripts/aec help
python3 scripts/aec doctor

# Read-only discovery of a selected project
python3 scripts/aec scan /path/to/project
```

Run a project test under AEC's process cleanup:

~~~sh
python3 scripts/aec test run --cwd /path/to/project -- npm run test:e2e
python3 scripts/aec test run --cwd /path/to/project --timeout 120 -- python3 -m unittest discover -s tests -p 'test_*.py' -q
~~~

The command runs in the foreground and returns only after its AEC-owned process group (POSIX) or Windows Job Object is cleaned up. AEC stores a per-run resource record under its active state root (AEC_STATE_HOME when configured), in `runtime/test-runs/`; command arguments are not stored. Child stdout/stderr are saved as private `stdout.log` and `stderr.log` files, up to 8 MiB per stream; excess output is drained but not retained. The CLI returns the exact paths, stored/total byte counts, and truncation status. Direct Chrome launches receive a temporary per-run profile, and AEC refuses a direct launch that points at a user profile. This wrapper does not control browser sessions owned by MCP or another client; close those through the provider's session API.

To test a page already open in the user's Chrome, use the client-managed Chrome DevTools MCP auto-connect flow and verify the intended page before interacting. See [integrations/browser-testing.md](integrations/browser-testing.md) for its consent, accuracy, and isolation requirements.


Windows launchers are also provided:

```powershell
# Command Prompt
scripts\aec.cmd doctor

# PowerShell
./scripts/aec.ps1 doctor
```

Use `aec init` for a fresh project target or `aec adopt` to add missing AEC project guidance to an existing selected project. Review the command help and project instructions before choosing a write operation. `aec scan` is read-only and reports `project_lifecycle` plus the next `flow_gate`; `READY_FOR_NEXT_GATE` does not mean product work is approved or ready to implement.

### Automatic task workflow

Task records are stored under AEC's external user-state directory, keyed by the explicitly registered project root. They contain structured task fields and evidence references, not raw prompts or transcripts. Graphify must be current before task operations. Each action uses a narrow action-specific depth-one seed and a bounded first-pass budget; shared recovery allows at most three retries (excluding the initial query) and stops earlier when that action's budget cap is reached. Sibling queries stay within their allocation. Sibling queries stay within their allocation. Import a bounded list, inspect it, and build a task packet with explicit source and file ownership:

```sh
python3 scripts/aec task --project /path/to/project import --input tasks.md
python3 scripts/aec task --project /path/to/project list
python3 scripts/aec task --project /path/to/project --json packet \
  --task atm_0123456789abcdef --source src/module.py:42 \
  --owned-file atm_0123456789abcdef=src/module.py --workers 2 \
  --session-report /path/to/current-session-report.json
```

The packet uses a fresh `ai.delegate` capability report and its optional `max_concurrent_workers` value; without reported capacity the execution plan is coordinator-only. Parallel plans require independent tasks and disjoint file ownership and never exceed three workers. The active client still owns dispatch and model selection. Save a proposal as JSON and reconcile it with the packet using `aec task --project /path/to/project reconcile --packet-json packet.json --proposal-json proposal.json`. Reconciliation checks the stable packet ID, dependency and file scope, records only a proposal fingerprint for deduplication, and leaves test status `NOT_RUN`; the coordinator must run tests and record their real evidence before marking a task verified. After focused tests pass, refresh affected Graphify sources and run a focused grounded query before preparing the next task.

### Native Codex token measurement

Fresh `aec setup` installs the reversible per-turn meter; run `python3 scripts/aec usage setup` to restore it, inspect it with `python3 scripts/aec usage status`, or remove it with `python3 scripts/aec usage remove`. After Codex reloads its hooks, AEC's `Stop` hook reads only Codex-native `token_usage_record` counters for the completed session and turn, sums response records, and cross-checks them against the turn snapshot. A successful result reports input, output, cached input, reasoning output, and total token counts in a short Codex `systemMessage`. It never stores or prints transcript text. Missing, unknown, oversized, or inconsistent counters are reported as `UNMEASURED`; AEC does not substitute word/byte estimates. These are native token counts, not monetary cost or measured savings. Claude telemetry is not included because its native counters have not been verified.

## Paths and local state

- `AEC_HOME` selects an AEC source installation.
- `AEC_STATE_HOME` selects the mutable AEC state location.
- `AEC_GRAPH_HOME` selects an absolute, independently writable Graphify storage root.
- `CODEX_HOME` selects the Codex configuration root.
- `AGENTS_SKILLS_HOME` selects the shared Agent skills discovery folder.

Without overrides, AEC resolves its source from the CLI location and uses the operating system's normal user-state location, while preserving supported legacy state. Graphify storage resolves from `AEC_GRAPH_HOME`, then `XDG_DATA_HOME`, then the platform's user data directory. The source checkout may be read-only during normal work while state and graph storage remain separately writable. AEC does not automatically migrate skill registries or project paths between state roots. See [ARCHITECTURE.md](ARCHITECTURE.md) and the [macOS portability smoke-test guide](docs/portability/MACOS_SMOKE_TEST.md) before relocating an existing installation.

## Development status and tests

AEC is still under development and is not presented as a stable cross-platform release.

| Area | Current evidence | Status |
|---|---|---|
| Linux | The current uncommitted worktree passed **571/571** tests in 227.362 seconds. Hosted CI has not run on this exact worktree. | Local PASS; hosted current worktree NOT RUN |
| macOS | Hosted run [#14](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52280591583) passed the macOS jobs on base commit `d35967c`; those jobs do not cover the current uncommitted worktree. | Current worktree NOT VERIFIED |
| Windows | Hosted run [#14](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52280591583) passed both Windows jobs on base commit `d35967c`; those jobs do not cover the current uncommitted worktree. | Current worktree NOT VERIFIED |
| Hosted CI | Run #14 passed 9/9 jobs on `testing-ai` commit `d35967c003874a3aeed48d814c13525624c71cdb`. Hosted CI has not run on the current uncommitted changes. | Current worktree NOT RUN |
| Skill provenance and licensing | The manifest records 13 assistant-generated skills as `aec_local_only` with `generated_output_no_license_grant`; 47 AEC source entries use `source_attribution_not_asserted`. The root AEC license remains intentionally unselected. | Source-only publication carries no AEC reuse license; rights clearance is not claimed |

The automated test suite can be run from the repository root:

```sh
python3 -m unittest discover -s tests -p 'test_*.py' -q
```

For the MacBook check, use the isolated variables and commands in [MACOS_SMOKE_TEST.md](docs/portability/MACOS_SMOKE_TEST.md). That guide keeps test state and client links separate from your normal AEC installation. After running it, record the macOS version, Mac model/chip, Python version, each command and exit code, and the relevant output. Include failures and warnings as-is; redact usernames, private paths, and secrets before posting results publicly. The [verification record](docs/VERIFICATION_RECORD.md) keeps AEC-development checks separate from third-party checks.

## Development notes

- **Current stage:** development preview; expect changes to documentation, skill workflows, and portability behavior as test results come in.
- **Open work:** record smoke-test results from users' own client profiles and systems (including the target Pop!_OS/COSMIC and MacBook setups), verify external component provenance and license notices, sanitize private host details, and complete the evidence-backed release review. AEC ownership and root-license decisions remain deferred; do not infer a rights holder or describe the repository as license-cleared.
- **License:** no AEC bridge license is selected. Current preparation audits third-party licenses and preserves their scope and notices; it does not assign AEC copyright or grant reuse rights to AEC or generated material. The absence of an AEC license does not make AEC code public-domain or rights-free; no broad reuse permission is stated. AEC's future license, if selected, must not replace a skill owner's license. See [AEC licensing boundaries](docs/LICENSING.md) and [GitHub repository preparation](docs/GITHUB_REPOSITORY.md).
- **Recovery:** keep test state isolated and preserve existing user state. For portability testing, use a copy of AEC and the documented disposable paths.

## Project notes

- [System architecture parent](ARCHITECTURE.md)
- [Architecture update index](docs/architecture-updates/INDEX.md)
- [Latest AEC rules, skill evidence, and lifecycle update](docs/architecture-updates/2026-12-29-aec-rules-lifecycle.md)
- [Installation and troubleshooting guide](docs/INSTALLATION.md)
- [GitHub repository preparation](docs/GITHUB_REPOSITORY.md)
- [macOS portability smoke test](docs/portability/MACOS_SMOKE_TEST.md)
- [AEC licensing boundaries](docs/LICENSING.md)
- [Skill provenance and license audit](docs/skill-provenance-audit.md)
- [AEC and third-party verification record](docs/VERIFICATION_RECORD.md)

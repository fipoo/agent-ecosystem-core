# Agent Ecosystem Core (AEC)

> **Development preview** · Python 3.11+ · local-first project workflows

AEC means **Agent Ecosystem Core**. It helps coding-agent clients understand a selected project, find the right skills, coordinate bounded work, and verify results against project rules and current evidence.

## What AEC does

AEC keeps project work focused by connecting a small set of workflows:

| Need | How AEC helps |
|---|---|
| Understand a project | Reads its selected instructions and memory, then checks its external Graphify graph before planning. |
| Find relevant guidance | Routes task-scoped skills and keeps their advice under user and project rules. |
| Coordinate larger work | Builds bounded task packets with owners, dependencies, file scope, and acceptance evidence. |
| Verify a change | Helps the coordinator run focused checks, refresh affected Graphify sources, and record what passed or remains open. |
| Manage skills | Lists, adds, updates, checks, and removes registered skill copies without silently installing new ones. |
| Keep useful context | Supports project-owned memory and optional local chat memory. |
| Measure token usage | Reports Codex-native counters when the client provides them; it does not estimate savings or billing cost. |
| Use browser workflows | Provides an optional bridge to a dedicated local Chrome profile through supported client tools. |

AEC is a workflow layer. The active AI client controls its model, provider, skill activation, tools, account access, and permissions. AEC does not grant those capabilities or bypass client approval.

## Quick start

From the AEC source folder, check the installation and inspect a project:

```sh
python3 scripts/aec doctor
python3 scripts/aec scan /path/to/project
python3 scripts/aec skill list
```

`scan` is read-only. Use `aec init` for a fresh project and `aec adopt` to add AEC guidance to an existing project. Read the [installation guide](docs/INSTALLATION.md) before setup or project writes.

## How a request flows

1. Resolve the selected root with only the control instructions needed to identify it.
2. Verify that the Graphify CLI is installed and record its version, then query only that root's external graph. AEC maintenance queries the AEC graph; a client Graphify skill is optional.
3. If Graphify needs repair, run AEC's bounded local recovery before project-flow analysis or AI troubleshooting.
4. After the graph is current, read the project's canonical instructions and memory, then route relevant skills and frame the user's outcome, constraints, and acceptance evidence.
5. The coordinator chooses serial or independent bounded work, then verifies each task before advancing.
6. Update the project record, refresh affected Graphify sources, run a focused query, and report evidence and open items.

Skill routing follows the task phase: Matt Pocock leads root-cause diagnosis, including “find the root cause”; Ponytail leads a requested smallest complete code change; and AEC quality assurance leads every task close. Policy-only frontend mentions and discussion of UI skill routing do not activate frontend guidance; actual interface work such as layout, accessibility, or visual-system changes still routes the available frontend skills. The coordinator must run the checks and record evidence; a route recommendation does not prove that the client loaded a skill. A task cannot become `VERIFIED` without acceptance criteria, a passing test result, and an evidence reference. AEC routes external skills by name and rights metadata while keeping their upstream files and licenses outside the AEC payload.

The local skill-routing benchmark covers 185 synthetic prompts. Its recorded 38-skill catalog is a developer-workspace snapshot; a clean checkout has the AEC skills stored in this repository, while client and third-party skill availability varies by host and stays outside the AEC payload. The matrix covers 96 positive routes, 82 negative cases, six unavailable-skill requests, and one no-route case. The recorded snapshot has zero positive misses and zero false activations in its negative and forbidden-skill checks. CI checks that every skill shipped under `skills/` is present instead of assuming a fixed count for external catalogs. The benchmark also measures cold CLI, hook, root isolation, and synthetic AEC sector workloads. Context bytes describe rendered text size; native billed tokens and live skill activation remain client-owned and unmeasured. See the [SRB benchmark record](docs/architecture-updates/2026-12-31-aec-skill-routing-benchmark.md) and the [portable inventory follow-up](docs/architecture-updates/2026-12-31-aec-portable-skill-inventory-test.md) for scope and limits.

The Graphify CLI is required for this project-task gate. If it is unavailable, stop project-specific work, report `BLOCKED`, and do not install Graphify or skills automatically. If a graph is missing, stale, incomplete, or blocked, AEC first attempts the safe registered-root recovery available to the CLI. When another same-root Graphify writer holds the lock, do not start a competing repair; let that bounded operation finish and recheck. If local recovery still fails, the coordinator may use the active session's AI capability to inspect a bounded diagnostic, without changing providers or sending source to an external API without user authorization. If the source root, supported coverage, or quota still blocks repair, report that state and do not call the result graph-grounded. When troubleshooting reveals a new skill need, the coordinator checks rights metadata and routes that narrow subtask in workflow order. See the [System architecture parent](ARCHITECTURE.md) and [Architecture update index](docs/architecture-updates/INDEX.md) for the Mermaid flow and dated changes.

Graphify checks and repair are separate: `aec graph status` reports state without changing shards, `aec graph refresh ROOT` refreshes one registered root, and `aec graph sync` checks every registered root sequentially in external Graphify storage. Sync retains per-root results when a sibling refresh, parent reconciliation, registry reload, or link check fails; it continues independent roots and returns aggregate `BLOCKED` until all required state is current. Refresh uses Graphify's native local code update and current semantic caches. A registered root with a missing shard, or a stale shard without a verified rollback snapshot, can be rebuilt with provider-free code extraction and deterministic, source-located structure for supported UTF-8 Markdown and HTML documents. The candidate is checked against source hashes, coverage, and quota before publish; untrusted old output is preserved in quarantine. Graphify clustering runs with AI labels disabled. Unsupported, unreadable, oversized, or incomplete inputs stay visibly blocked instead of being marked current.

Refresh work has a **30-minute per-root deadline** and all-root sync has a **2-hour root-processing budget**. Graphify child processes receive the smaller remaining deadline. If time runs out, unattempted roots remain listed as `BLOCKED`; parent reconciliation still runs, and the sync cannot report `READY`. A failed root is classified and gets a next action; sync does not repeat an expensive refresh automatically. Query recovery remains separately capped at three retries after the initial attempt. Immediately before publication AEC checks the candidate's source hashes again. On a later refresh or rollback, staging is removed only when its marker proves exact AEC ownership and it is at least one hour old; recent, malformed, symlinked, or mismatched staging is preserved and reported.

Graphify queries omit `--budget` by default so the installed Graphify CLI chooses its native limit. Retry 1 reduces a broad traversal to depth 1; at depth 1, recovery skips file nodes and ranks unused symbols from the initial seed's source file by query-term relevance, then by edge count already present in the query output. It prefers a relevant, narrower candidate and qualifies it as `path::symbol`, without rereading the graph shard. AEC preserves any explicit budget, never increases it, and stops early when no unused same-file symbol exists. Recovery runs no more than three retries after the first query, then reports a root-cause diagnostic. See the [GSFI-00 query and retry update](docs/architecture-updates/2026-12-30-aec-graphify-native-query-retries.md) for the Mermaid flow and test evidence.

At prompt time, the hook may repair only the selected registered root once when Graphify reports a missing or stale shard, then run one fresh query. It never launches a full-root sweep per prompt; truncated or over-budget query output is not retried by this hook. For periodic all-root checks, the user can explicitly install a native user-level schedule with `aec graph schedule install --interval-hours 6`; scheduling is disabled until installed and can be inspected or removed with `aec graph schedule status` and `aec graph schedule remove`. The schedule calls the same provider-free `aec graph sync` workflow and never writes project files.

AEC installation and update validate an exact `manifest.json` release inventory. Every runtime file must be registered there; an unlisted file makes setup or update stop with a specific inventory error. The portable scheduler is included in this inventory and remains disabled until explicit installation. Mocked adapter tests do not prove native behavior on another operating system; check the [support matrix](docs/portability/SUPPORT_MATRIX.md) for platform evidence.

Full-root sync keeps a small progress cursor in external Graphify storage and refuses overlapping sweeps. If the time budget ends, it reports every root still waiting; the next run starts with the next registered root. Per-root refresh locks remain active, and scheduled sync stays disabled until explicitly installed. See the [GSFI-07 full-sync record](docs/architecture-updates/2026-12-31-aec-fair-bounded-full-sync.md).

`aec graph storage ROOT --json` shows selected-root allocation by active graph, rollback store, staging, quarantine, and other paths, plus aggregate quota and filesystem reserve. It reports rollback metadata ownership without running checksum verification. Snapshots are preserved and never auto-pruned; refresh stops before staging if projected allocation would cross a hard limit. See the [GSFI-08 storage and retention record](docs/architecture-updates/2026-12-31-aec-graphify-storage-retention.md).

GSFI-09 runs the final local fault matrix and 64-root synthetic scale check, then refreshes and queries the AEC graph. Its candidate report separates Linux-local evidence from native macOS/Windows and Hosted CI states. See the [GSFI-09 final acceptance record](docs/architecture-updates/2026-12-31-aec-graphify-final-acceptance.md).

## Third-party skills stay separate

Third-party skill bodies are stored in per-user application data outside the AEC checkout and AEC release payload. AEC keeps only the provenance and rights metadata needed to identify a registered external skill. `aec setup` integrates AEC-owned skills; external skill links point from client profiles to their separately stored copies. Each upstream skill keeps its own license and notices, outside the AEC license scope. See the [licensing boundary](docs/LICENSING.md) and [skill provenance audit](docs/skill-provenance-audit.md).

## Useful commands

| Command | Purpose |
|---|---|
| `python3 scripts/aec help` | Show command help. |
| `python3 scripts/aec doctor` | Check the local AEC environment. |
| `python3 scripts/aec scan /path/to/project` | Read project lifecycle and the next setup gate. |
| `python3 scripts/aec skill list` | List skills visible to AEC. |
| `python3 scripts/aec skill check` | Check skill inventory and managed links. |
| `python3 scripts/aec graph status` | Check configured Graphify shards and parent membership. |
| `python3 scripts/aec graph sync` | Refresh explicitly registered Graphify shards sequentially with a two-hour root-processing budget, attempt bounded local rebuilds, and reconcile supported local document structure. |
| `python3 scripts/graphify_scale_benchmark.py` | Measure selected-root queries, full sync, RSS, and allocation using synthetic roots and temporary external Graphify storage only. |
| `python3 scripts/skill_routing_benchmark.py --samples 100 --warmups 5 --matrix tests/fixtures/skill_routing/cases.json --output /path/outside/aec-srb.json` | Measure routing quality, warm and cold latency, hook context, isolated roots, and synthetic AEC sectors; keep the report outside the checkout. |
| `python3 scripts/skill_routing_benchmark.py --paired --samples 30 --warmups 5 --bootstrap-iterations 2000 --output /path/outside/aec-srb-paired.json` | Compare interleaved warm route/render samples against committed HEAD. Repeat three times from the same candidate fingerprint. |
| `python3 scripts/aec graph schedule status` | Check whether an optional user-level schedule is installed. |
| `python3 scripts/aec graph schedule install --interval-hours 6` | Explicitly enable periodic registered-root sync (1–23 hour interval). |
| `python3 scripts/aec graph schedule remove` | Remove only the AEC-owned user-level schedule. |
| `python3 scripts/aec graph storage /path/to/project --json` | Read selected-root allocation, rollback retention metadata, aggregate quota, and filesystem reserve. |

`aec test run` saves private `stdout.log` and `stderr.log` files, capped at 8 MiB per stream; excess output is drained but not retained.

The CLI is source-based; AEC does not currently ship as a `.dmg`, `.msi`, or Linux package. Windows CMD and PowerShell launchers are also available. Platform setup and recovery steps are in the [installation guide](docs/INSTALLATION.md).

## Where to go next

| If you want to… | Read… |
|---|---|
| See components, boundaries, and request flow | [System architecture](ARCHITECTURE.md) |
| Install or repair AEC | [Installation and troubleshooting](docs/INSTALLATION.md) |
| Understand Graphify storage and project links | [Engineering rules](core/ENGINEERING_RULES.md) |
| See native-default Graphify query and retry behavior | [GSFI-00 update and Mermaid](docs/architecture-updates/2026-12-30-aec-graphify-native-query-retries.md) |
| See skill phase routing, bilingual coverage, and mandatory QA closeout | [GSFI-01 update and Mermaid](docs/architecture-updates/2026-12-30-aec-skill-routing-and-qa-closeout.md) |
| See current skill-routing accuracy, false-route guards, and context benchmarks | [SRB update and Mermaid](docs/architecture-updates/2026-12-31-aec-skill-routing-benchmark.md) |
| See measured Graphify scale and synthetic 1/4/16/64-root baseline | [GSFI-02 update and Mermaid](docs/architecture-updates/2026-12-30-aec-graphify-scale-baseline.md) |
| See fresh setup, external storage, and state-recovery behavior | [GSFI-03 update and Mermaid](docs/architecture-updates/2026-12-31-aec-graphify-fresh-install.md) |
| Preview and register an explicit set of project roots | [GSFI-04 many-root onboarding and Mermaid](docs/architecture-updates/2026-12-31-aec-graphify-many-root-onboarding.md) |
| Refresh one large shard incrementally and preserve sibling isolation | [GSFI-05 update and Mermaid](docs/architecture-updates/2026-12-31-aec-graphify-incremental-isolation.md) |
| Keep prompt-time Graphify selected-root-only and route Matt, conditional frontend, and QA efficiently | [GSFI-06 prompt-time routing and Mermaid](docs/architecture-updates/2026-12-31-aec-prompt-time-routing.md) |
| Enable optional chat memory | [Local chat memory](docs/CHAT_MEMORY.md) |
| Configure browser testing | [Browser bridge setup and limits](integrations/browser-testing.md) |
| Review portability evidence | [Portability support matrix](docs/portability/SUPPORT_MATRIX.md) |
| Review GitHub publication evidence | [GitHub repository preparation](docs/GITHUB_REPOSITORY.md) |
| Understand component rights and license limits | [AEC licensing boundaries](docs/LICENSING.md) and [skill provenance audit](docs/skill-provenance-audit.md) |
| Read task-level test and Graphify evidence | [Verification record](docs/VERIFICATION_RECORD.md) |

To preview an explicit batch of project roots before adding it to the parent Graphify membership index:

```sh
aec graph register-many "/path/to/project one" "/path/to/project two" --dry-run
aec graph register-many "/path/to/project one" "/path/to/project two"
```

Each request accepts up to 64 paths. The preview reports canonical aliases and missing paths; registration returns one outcome per input and does not scan or build project shards.

## Development status

AEC remains a development preview. Local Linux checks do not establish cross-platform release readiness or broad reuse rights.

- The core candidate was merged through [PR #3](https://github.com/fipoo/agent-ecosystem-core/pull/3) as merge commit `b36b4d2`. The documentation follow-up on `testing-ai` is a separate review candidate; this work does not merge or update `main`.
- The SRB development-workspace snapshot covers 185 prompts and 38 locally discoverable skills: 96/96 positive routes, 0/82 negative false activations, 0/16 forbidden-route activations, 6/6 unavailable requests, and 1/1 no-route requests. The count can differ in a clean checkout because client/external skill copies are not part of AEC.
- SRB-00 through SRB-05 are recorded in the task store and verification record. The final entry links the AEC Graphify hash, focused query, test run, and benchmark artifacts.
- Historical runs [#19](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52666053104) and [#20](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52666172541) passed on the earlier PR #2 head; they do not verify PR #3.
- Earlier PR #3 run [#23](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52685425417) completed with eight successful jobs and one cancelled macOS job; it was not an all-pass result. The later exact-head runs are listed below. Native macOS/Windows checks have not been run locally. The optional periodic Graphify schedule remains disabled.
- Push/PR runs [#24](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52927608680) and [#25](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52927612792) on predecessor `25ae887` failed all nine jobs because a benchmark test assumed 38 skills were always installed. The corrected test checks the repository-shipped AEC catalog and allows external client inventories to vary.
- Push/PR runs [#26](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52932190325) and [#27](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52932197463) on `2fe6656` each passed the two Ubuntu jobs and failed the other seven. Root causes and the local workflow/test corrections are in the [Hosted CI portability update](docs/architecture-updates/2026-12-31-aec-hosted-ci-portability.md); the final exact-head result is recorded below.
- Follow-up push/PR runs [#28](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52938245410) and [#29](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52938251691) on `7db1c1e` found that Linux Git was installed after checkout: `actions/checkout` had already fallen back to an archive without `.git`, so three benchmark cases could not resolve the candidate revision. The latest fix moves Git and Python installation before checkout and tests that order; the update record has the full evidence. Its final exact-head result is recorded below.
- Runs [#30](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52940939843) and [#31](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52940946616) on `6906eaf` confirmed checkout now uses Git and creates `.git`, but the Linux benchmark still rejects the mounted workspace because checkout's `safe.directory` setting is scoped to its temporary `HOME`. The final correction adds exact `$GITHUB_WORKSPACE` trust before the test suite and locks all three workflow steps in the regression test.
- Push run [#32](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52946761989) and PR run [#33](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52946766976) each passed **9/9 jobs** on the exact correction commit `a6edcfe2edca5501bdd429a1358414227c8c5762`.

Older Graphify and skill-routing milestones remain in the dated [architecture update index](docs/architecture-updates/INDEX.md); their historical test counts are not current-candidate results.

The requested AEC root-license target is dual licensing under MIT or Apache-2.0. That license has not been applied yet; public source visibility is not a license grant or a rights-clearance result. Third-party skill payloads stay outside AEC and retain their own terms. See the [licensing boundaries](docs/LICENSING.md) for the current scope and remaining review.

To run the local suite from the repository root:

```sh
python3 -m unittest discover -s tests -p 'test_*.py' -q
```

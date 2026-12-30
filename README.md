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

1. Resolve the selected project and read its canonical instructions and memory.
2. Query that project's Graphify graph. AEC maintenance queries the AEC graph.
3. Route only relevant skills and frame the user's outcome, constraints, and acceptance evidence.
4. The coordinator chooses serial or independent bounded work, then verifies each task before advancing.
5. Update the project record, refresh affected Graphify sources, run a focused query, and report evidence and open items.

If the selected graph is missing, stale, incomplete, or blocked, AEC keeps that state visible and does not call the result graph-grounded. When troubleshooting reveals a new skill need, the coordinator checks rights metadata and routes that narrow subtask in workflow order. AEC rules say: do not install skills automatically. See the [System architecture parent](ARCHITECTURE.md) and [Architecture update index](docs/architecture-updates/INDEX.md) for the Mermaid flow and dated changes.

## Useful commands

| Command | Purpose |
|---|---|
| `python3 scripts/aec help` | Show command help. |
| `python3 scripts/aec doctor` | Check the local AEC environment. |
| `python3 scripts/aec scan /path/to/project` | Read project lifecycle and the next setup gate. |
| `python3 scripts/aec skill list` | List skills visible to AEC. |
| `python3 scripts/aec skill check` | Check skill inventory and managed links. |
| `python3 scripts/aec graph status` | Check configured Graphify shards and parent membership. |

`aec test run` saves private `stdout.log` and `stderr.log` files, capped at 8 MiB per stream; excess output is drained but not retained.

The CLI is source-based; AEC does not currently ship as a `.dmg`, `.msi`, or Linux package. Windows CMD and PowerShell launchers are also available. Platform setup and recovery steps are in the [installation guide](docs/INSTALLATION.md).

## Where to go next

| If you want to… | Read… |
|---|---|
| See components, boundaries, and request flow | [System architecture](ARCHITECTURE.md) |
| Install or repair AEC | [Installation and troubleshooting](docs/INSTALLATION.md) |
| Understand Graphify storage and project links | [Engineering rules](core/ENGINEERING_RULES.md) |
| Enable optional chat memory | [Local chat memory](docs/CHAT_MEMORY.md) |
| Configure browser testing | [Browser bridge setup and limits](integrations/browser-testing.md) |
| Review portability evidence | [Portability support matrix](docs/portability/SUPPORT_MATRIX.md) |
| Review GitHub publication evidence | [GitHub repository preparation](docs/GITHUB_REPOSITORY.md) |
| Understand component rights and license limits | [AEC licensing boundaries](docs/LICENSING.md) and [skill provenance audit](docs/skill-provenance-audit.md) |
| Read task-level test and Graphify evidence | [Verification record](docs/VERIFICATION_RECORD.md) |

## Development status

AEC remains a development preview; the recorded checks do not establish stable cross-platform release readiness or broad reuse rights. PR #2 is merged as `995bc5388b9711d599bafbd569be9be32a9291d5`. Hosted CI runs [#19](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52666053104) and [#20](https://github.com/fipoo/agent-ecosystem-core/actions/runs/52666172541) each passed 9/9 jobs on `testing-ai` commit `0c99589e51843fb20a6579e460cb5d5345efbdf4`. This README and rules update passed its focused and full local AEC suites; Hosted CI has not run for this update. See the [dated update record](docs/architecture-updates/2026-12-30-aec-readme-and-pr-summary.md) for exact evidence.

AEC has no selected root reuse license. Public source visibility is not a license grant or a rights-clearance result. See the [licensing boundaries](docs/LICENSING.md) for the current scope.

To run the local suite from the repository root:

```sh
python3 -m unittest discover -s tests -p 'test_*.py' -q
```

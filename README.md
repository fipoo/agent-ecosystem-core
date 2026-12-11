# Agent Ecosystem Core (AEC)

> **Development preview.** AEC is being prepared for public testing. Linux has local test evidence; native macOS and Windows results are still pending.

**AEC means Agent Ecosystem Core** in this README. The existing source directory and several internal documents still use the earlier name, AI Engineering Core; code paths and CLI identifiers have not been renamed as part of this working public-facing name.

AEC is a portable, local framework that connects coding-agent clients to reusable skills, project instructions, project memory habits, and verification workflows. Its goal is to help an agent understand the selected project and the user's intended outcome before it acts, then keep the work aligned with project rules and current evidence.

AEC is a **bridge and workflow manager**, not an AI model or autonomous agent. It runs when invoked and adds no background service, watcher, or database. The active client still performs the reasoning and code changes and controls permissions, tools, authentication, and skill activation.

## What AEC helps with

- **Project discovery:** inspect a selected project within a bounded scope and read its instructions before making changes.
- **Relevant skill routing:** use the skills that fit the current request and their required order, instead of loading every workflow for every prompt.
- **Project memory:** keep durable project facts, decisions, constraints, and next steps in the project's canonical Markdown files, following that project's own rules.
- **Skill management:** add, update, check, and link skills in supported client discovery paths while tracking local source and integrity information.
- **Verification and handoff:** connect a request to observable checks, document actual results, and carry forward unresolved blockers.
- **Portability:** use paths relative to the AEC installation where possible, and let the user choose separate AEC, state, and client-profile locations.

## How a request flows

1. The active coding client reads the AEC global guidance and the selected project's `AGENTS.md`, `CLAUDE.md`, or other canonical instructions.
2. The agent identifies the user's goal, constraints, and evidence for completion, then performs bounded project discovery.
3. The agent selects the relevant AEC and installed third-party skills for that request.
4. The active client carries out the work within its own tools and permission boundaries.
5. The agent verifies the result, updates the project's canonical memory when appropriate, and reports what passed and what remains open.

AEC provides guidance and management commands. Instructions alone do not guarantee that a client loaded a skill, expose a tool, or allow a write. `aec doctor` and `aec skill check` report local configuration and integrity; they do not prove fresh-session activation or semantic skill quality.

## Main components

| Component | Role |
|---|---|
| `core/` | Global policies for engineering, discovery, security, architecture, context, documentation, and quality. |
| `skills/` | Workflows that the active client can discover and apply when relevant. The folder contains AEC first-party focus skills and third-party skills. |
| `scripts/aec` and `scripts/` | Portable CLI entry points and Python standard-library implementation for discovery, setup, skill lifecycle, quality, reports, backup, and rollback. |
| `templates/` | Minimal, standard, and enterprise project-documentation profiles for explicit `aec init` or `aec adopt` operations. |
| `adapters/` and `integrations/` | Guidance for supported clients and optional client-provided tools. AEC does not install or grant access to those tools. |
| AEC state directory | User-level registries, skill-source metadata, backups, and generated reports. State paths can be selected separately from the source folder. |
| Selected project | Project-owned canonical instructions and memory. AEC operates on a project only when the user selects or supplies its path. |

For a detailed system map and permission boundaries, see [ARCHITECTURE.md](ARCHITECTURE.md).

## Skills and third-party handling

The current inventory has **34 discovered skills**. The AEC first-party focus set is `aec-career-profile` and `aec-context-efficiency`. The other **32 skills are classified for third-party handling**: 21 have traceable upstream sources and 11 have unresolved provenance. Two third-party skills are discovered outside AEC's managed skill directory.

AEC keeps source and revision information for managed skills and checks their local copies. A clean local hash does not prove that a file matches upstream or that the full repository is cleared for redistribution. Preserve upstream license and attribution notices; do not bundle components whose source or license is unresolved. See the [skill provenance and license audit](docs/skill-provenance-audit.md) and the [separate verification record](docs/VERIFICATION_RECORD.md).

## Project memory and Graphify

Project memory belongs in the selected project's own canonical files, such as `AGENTS.md`, `CLAUDE.md`, `PROJECT.md`, `STATUS.md`, or `docs/PROJECT_INDEX.md`, according to that project's rules. AEC should update the existing source of truth rather than create duplicate memory files.

For projects where a knowledge graph helps with impact or relationship questions, AEC's guidance stores Graphify output in a separate AEC state location, outside the product repository. The graph is an index; project source and instructions remain authoritative. Graphify is optional and is not an AEC application dependency.

## Requirements

- Python 3.11 or newer.
- Linux, macOS, or Windows for the intended portable workflow; native coverage is still in progress.
- Directory-symlink support for client skill links. On Windows, setup checks this capability before writing.

AEC uses Python's standard library for its CLI. Optional client integrations still depend on the active client's installation, authentication, and permissions.

## Run the CLI

From the AEC source folder:

```sh
# Linux and macOS
python3 scripts/aec help
python3 scripts/aec doctor

# Read-only discovery of a selected project
python3 scripts/aec scan /path/to/project
```

Windows launchers are also provided:

```powershell
# Command Prompt
scripts\aec.cmd doctor

# PowerShell
./scripts/aec.ps1 doctor
```

Use `aec init` for a new project or `aec adopt` to add missing AEC project guidance to an existing selected project. Review the command help and project instructions before choosing a write operation. `aec scan` is read-only.

## Paths and local state

- `AEC_HOME` selects an AEC source installation.
- `AEC_STATE_HOME` selects the mutable AEC state location.
- `CODEX_HOME` selects the Codex configuration root.
- `AGENTS_SKILLS_HOME` selects the shared Agent skills discovery folder.

Without overrides, AEC resolves its source from the CLI location and uses the operating system's normal user-state location, while preserving supported legacy state. AEC does not automatically migrate skill registries or project paths between state roots. See [ARCHITECTURE.md](ARCHITECTURE.md) and the [macOS portability smoke-test guide](docs/portability/MACOS_SMOKE_TEST.md) before relocating an existing installation.

## Development status and tests

AEC is still under development and is not presented as a stable cross-platform release.

| Area | Current evidence | Status |
|---|---|---|
| Linux | Full local suite: 95 tests passed on Linux with Python 3.14.4. `aec doctor` reported no problems; skill format and managed-integrity checks passed. | Verified locally |
| macOS | An isolated smoke-test guide is ready. Native MacBook results have not yet been recorded. | Awaiting test |
| Windows | Launcher and CI coverage are prepared; native setup, symlink, and state behavior have not yet been exercised here. | Awaiting test |
| Hosted CI | Run `48731720040` passed all 5 Linux jobs; 2 macOS and 2 Windows jobs exposed path-normalization and Windows manifest/archive issues. A local correction is prepared; those hosted jobs have not rerun yet. | Cross-platform fixes pending rerun |
| Skill provenance and licensing | 21 third-party skill sources are traceable; 11 remain unresolved. No repository license has been selected. | Release review open |

The automated test suite can be run from the repository root:

```sh
python3 -m unittest discover -s tests -p 'test_*.py' -q
```

For the MacBook check, use the isolated variables and commands in [MACOS_SMOKE_TEST.md](docs/portability/MACOS_SMOKE_TEST.md). That guide keeps test state and client links separate from your normal AEC installation. After running it, record the macOS version, Mac model/chip, Python version, each command and exit code, and the relevant output. Include failures and warnings as-is; redact usernames, private paths, and secrets before posting results publicly. The [verification record](docs/VERIFICATION_RECORD.md) keeps AEC-development checks separate from third-party checks.

## Development notes

- **Current stage:** development preview; expect changes to documentation, skill workflows, and portability behavior as test results come in.
- **Open work:** record native macOS and Windows results, review hosted CI, resolve third-party provenance and licenses, and finish a release review before calling AEC portable or ready for release.
- **License:** no repository license is selected yet. Do not assume that AEC or its third-party contents are MIT-cleared. Public visibility alone does not grant reuse rights; see [GitHub repository preparation](docs/GITHUB_REPOSITORY.md).
- **Recovery:** keep test state isolated and preserve existing user state. For portability testing, use a copy of AEC and the documented disposable paths.

## Project notes

- [System architecture](ARCHITECTURE.md)
- [GitHub repository preparation](docs/GITHUB_REPOSITORY.md)
- [macOS portability smoke test](docs/portability/MACOS_SMOKE_TEST.md)
- [Skill provenance and license audit](docs/skill-provenance-audit.md)
- [AEC and third-party verification record](docs/VERIFICATION_RECORD.md)

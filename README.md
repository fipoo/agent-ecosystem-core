# Agent Ecosystem Core (AEC)

> **Development preview.** The hosted portability matrix passed on the listed Ubuntu, macOS, Windows, Debian, Fedora, and Arch runners at commit `a368116`. A native run on your own machine and release review are still separate checks.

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

The **34-entry inventory is the scope of the provenance audit**, not the default bundle or a promise about every active machine profile. It classifies two confirmed AEC first-party focus skills (`aec-context-efficiency` and `aec-career-profile`) and 32 skills handled as third-party (21 with traceable upstream sources and 11 with unresolved provenance). The optional recommended bundle now contains 21 traceable third-party skills; its two added sources are recommendations and are not counted as installed in that inventory snapshot. `cli-hub-meta-skill` and `graphify` remain optional/external and outside that bundle; the applicable license for the installed Graphify skill copy is unresolved. Use `aec skill list` to check a specific machine's active profile.

### Recommended profile for a fresh installation

Choose the groups that fit the user's work; AEC does not automatically fetch optional third-party skills. Use `aec skill add` for an individual skill or a reviewed local bundle with `aec skill add-all`. The [installation guide](docs/INSTALLATION.md) documents both workflows.

| Use | Recommended skills | Source / handling |
|---|---|---|
| General AEC context | `aec-context-efficiency` | Confirmed AEC first-party focus skill. |
| Resume, CV, and career profile work | `aec-career-profile` | Confirmed AEC first-party focus skill; add when this workflow is useful. |
| Software development workflow | `brainstorming`, `diagnosing-superpowers`, `dispatching-parallel-agents`, `executing-plans`, `finishing-a-development-branch`, `receiving-code-review`, `requesting-code-review`, `subagent-driven-development`, `systematic-debugging`, `test-driven-development`, `using-git-worktrees`, `using-superpowers`, `verification-before-completion`, `writing-plans`, `writing-skills` | Third-party `obra/superpowers`, pinned in the local profile; preserve its upstream license and notices. |
| Debugging and code quality | `mattpocock-diagnosing-bugs`, `antislop`, `ponytail` | Third-party sources are traceable; the batch builder pins upstream revisions and records resolved commits. |
| Frontend/UI work | `design-taste-frontend` | Optional third-party source pinned by the batch builder; resolved commit is recorded. |
| UI/UX design intelligence | `ui-ux-pro-max` | Pinned in the recommended bundle with its design database and upstream MIT license; upstream font/icon provenance records are retained. |
| Reverse engineering shipped applications and web behavior | `reverse-engineer-anything` | Pinned in the recommended bundle with upstream MIT license. The REA MCP server and analysis engines require separate setup. |
| CLI-driven office tools | `cli-hub-meta-skill` | Optional third-party CLI-Anything skill; follow its upstream install and Apache-2.0 notice. It is outside AEC's managed directory. |
| Knowledge graphs | `graphify` | Optional external skill. The applicable license for the installed skill copy remains unresolved; do not include it in a redistributed bundle until resolved. |

**Publication hold:** the current Git tree also contains 11 AEC-named skills with unresolved source/provenance (`aec-architecture`, `aec-desktop-bridge`, `aec-engineering-governance`, `aec-image-generation`, `aec-implementation`, `aec-product-requirements`, `aec-project-discovery`, `aec-quality-assurance`, `aec-release-readiness`, `aec-security-performance`, and `aec-uiux-browser`). They are not in the recommended profile until their provenance and licenses are resolved. The current `aec setup` links every bundled folder with a `SKILL.md`, so this development tree still exposes them on setup; do not treat that as publication clearance.

For all 34 entries in the audited installed/discovered inventory, source references, revision notes, and unresolved items, see the [skill provenance and license audit](docs/skill-provenance-audit.md). The audit also lists the two new bundle recommendations separately. A clean local integrity hash does not prove authorship, upstream equivalence, or redistribution rights. Keep verification evidence separate for AEC and third-party components in the [verification record](docs/VERIFICATION_RECORD.md).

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

The builder fetches upstream skills at the audited refs, records each resolved commit, any frontmatter-name or H1 adaptation, and notice handling in `$BUNDLE/SOURCES.md`, and preserves the previous generated bundle when refreshed. Keep this directory in place: AEC uses its skill folders as the saved sources for later updates. The batch excludes the external CLI-Anything and Graphify skills, plus 11 bundled AEC-named skills whose provenance remains unresolved. The [installation guide](docs/INSTALLATION.md) covers updates, conflicts, and failures.

## Project memory and Graphify

Project memory belongs in the selected project's own canonical files, such as `AGENTS.md`, `CLAUDE.md`, `PROJECT.md`, `STATUS.md`, or `docs/PROJECT_INDEX.md`, according to that project's rules. AEC should update the existing source of truth rather than create duplicate memory files.

For projects where a knowledge graph helps with impact or relationship questions, AEC's guidance stores Graphify output in a separate AEC state location, outside the product repository. The graph is an index; project source and instructions remain authoritative. Graphify is optional and is not an AEC application dependency.

## Requirements

- Python 3.11 or newer.
- Linux, macOS, or Windows for the intended portable workflow; native coverage is still in progress.
- Directory-symlink support for client skill links. On Windows, setup checks this capability before writing.

AEC uses Python's standard library for its CLI. Optional client integrations still depend on the active client's installation, authentication, and permissions.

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

The command runs in the foreground and returns only after its AEC-owned process group (POSIX) or Windows Job Object is cleaned up. AEC stores a per-run resource record under its active state root (AEC_STATE_HOME when configured), in runtime/test-runs/; command arguments are not stored. Direct Chrome launches receive a temporary per-run profile, and AEC refuses a direct launch that points at a user profile. This wrapper does not control browser sessions owned by MCP or another client; close those through the provider's session API.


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
| Linux | Full local suite: 96 tests passed on Linux with Python 3.14.4. | Verified locally |
| macOS | macOS 15/Python 3.11 and macOS 15 Intel/Python 3.14 CI jobs passed. A run on your own Mac is still a separate machine/profile check. | Verified in CI; local smoke test available |
| Windows | Windows 2022/Python 3.11 and Windows 2025/Python 3.14 CI jobs passed, including PowerShell launcher checks. Your own profile and symlink permissions remain environment-specific. | Verified in CI; local smoke test available |
| Hosted CI | Run `48734804532` at `a368116` passed all 9 jobs: Ubuntu 22.04/24.04, macOS 15, macOS 15 Intel, Windows 2022/2025, Debian 13, Fedora 45, and Arch Linux. | Verified in CI matrix |
| Skill provenance and licensing | 21 third-party skill sources are traceable; 11 remain unresolved. No repository license has been selected. | Release review open |

The automated test suite can be run from the repository root:

```sh
python3 -m unittest discover -s tests -p 'test_*.py' -q
```

For the MacBook check, use the isolated variables and commands in [MACOS_SMOKE_TEST.md](docs/portability/MACOS_SMOKE_TEST.md). That guide keeps test state and client links separate from your normal AEC installation. After running it, record the macOS version, Mac model/chip, Python version, each command and exit code, and the relevant output. Include failures and warnings as-is; redact usernames, private paths, and secrets before posting results publicly. The [verification record](docs/VERIFICATION_RECORD.md) keeps AEC-development checks separate from third-party checks.

## Development notes

- **Current stage:** development preview; expect changes to documentation, skill workflows, and portability behavior as test results come in.
- **Open work:** record smoke-test results from users' own client profiles and systems (including the target Pop!_OS/COSMIC and MacBook setups), resolve third-party provenance and licenses, and finish a release review before calling AEC generally release-ready.
- **License:** no repository license is selected yet. Do not assume that AEC or its third-party contents are MIT-cleared. Public visibility alone does not grant reuse rights; see [GitHub repository preparation](docs/GITHUB_REPOSITORY.md).
- **Recovery:** keep test state isolated and preserve existing user state. For portability testing, use a copy of AEC and the documented disposable paths.

## Project notes

- [System architecture](ARCHITECTURE.md)
- [Installation and troubleshooting guide](docs/INSTALLATION.md)
- [GitHub repository preparation](docs/GITHUB_REPOSITORY.md)
- [macOS portability smoke test](docs/portability/MACOS_SMOKE_TEST.md)
- [Skill provenance and license audit](docs/skill-provenance-audit.md)
- [AEC and third-party verification record](docs/VERIFICATION_RECORD.md)

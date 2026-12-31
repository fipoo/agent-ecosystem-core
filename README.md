# Agent Ecosystem Core (AEC)

Local-first orchestration for coding agents.

[Development Preview] [Python 3.11+] [CI]

## Core Features

- **Graph first project context:** query the selected project's external Graphify graph before planning; keep shards and parent membership connected in external user data.
- **Task scoped skills:** route applicable AEC and registered external skills while keeping client activation and permissions client controlled.
- **Three setup profiles:** Native AEC, Core Developer Trio, or exact-name Core Skills selection.
- **Bounded coordination and QA:** define owners, dependencies, scope, and acceptance evidence; verify each task and refresh affected Graphify sources.
- **Portable local workflows:** discovery, native worker profiles, context support, usage measurement, and optional browser tools across supported clients.

Third-party skill bodies and their licenses stay in the separate per-user skill store. They are not copied into the AEC source or release payload.

## How It Works

1. The coordinator resolves the selected project and queries its external Graphify shard.
2. It reads project instructions, builds a compact intent packet, and routes relevant skill names.
3. The coordinator plans bounded work, verifies the result against acceptance evidence, and updates the project record.
4. AEC refreshes affected graph sources and reports verified outcomes or a concrete blocker.

The Graphify CLI and selected project's external graph are the project-task gate; a client Graphify skill is optional.
If Graphify is missing, stop project-specific work: do not install Graphify or skills automatically. The setup profiles install third-party skills only after a user selects one.

The active coding client chooses the model, loads skills, and controls its tools and permissions. AEC does not claim live activation from setup files alone.

## Quick Start

From the AEC source folder:

```sh
python3 scripts/aec doctor
python3 scripts/aec setup --dry-run
python3 scripts/aec setup
python3 scripts/aec skill check
```

In a terminal, `aec setup` presents the three profile choices. Noninteractive setup defaults to Native AEC; scripts can select a profile explicitly below.

## Installation Guide

| Choice | Command | Installs |
|---|---|---|
| 1. Native AEC | `python3 scripts/aec setup --mode native` | AEC-owned skills and current client integrations; no external skill download. |
| 2. Core Developer Trio | `python3 scripts/aec setup --mode core-developer-trio` | Native AEC plus Matt Pocock, Ponytail, and Verification Before Completion from pinned sources. |
| 3. Set Core Skills | `python3 scripts/aec setup --mode core-skills --skill ponytail --skill verification-before-completion` | Native AEC plus only the exact registered external names supplied. |

Preview a selection with `--dry-run`. Third-party choices require access to their pinned upstream sources; selected payloads and retained upstream licenses are installed outside the AEC checkout. Existing Codex, Claude, and shared Agent integrations remain available without a preferred client.

Read the [full installation guide](docs/INSTALLATION.md) and [core skill profiles](docs/CORE_SKILLS.md) for setup requirements, rights boundaries, and troubleshooting.

## Benchmarks & Verification

The routing benchmark covers 185 synthetic prompts and measures route accuracy, false activations, context bytes, and local runtime. Benchmark limits, test commands, and revision-specific Hosted CI evidence are linked from the [verification record](docs/VERIFICATION_RECORD.md) and [architecture update index](docs/architecture-updates/INDEX.md). Synthetic prompt performance does not measure billed tokens or prove live skill activation.

## Supported Platforms

AEC requires Python 3.11 or newer. Platform and client evidence is revision-specific; see the [support matrix](docs/portability/SUPPORT_MATRIX.md) for Linux, macOS, Windows, and Hosted CI results.

## Documentation

- [Documentation index](docs/README.md)
- [Installation guide](docs/INSTALLATION.md)
- [Core skills and setup profiles](docs/CORE_SKILLS.md)
- [System architecture and Mermaid flows](ARCHITECTURE.md)
- [Architecture update index](docs/architecture-updates/INDEX.md)
- [Licensing boundary](docs/LICENSING.md)
- [Third-party skill provenance audit](docs/skill-provenance-audit.md)
- [Verification record](docs/VERIFICATION_RECORD.md)

## License & Development Status

AEC is in development preview. Check [licensing](docs/LICENSING.md) for current AEC rights-review status; third-party skills retain their own upstream terms and are outside the AEC payload. No license grant or publication readiness is inferred from local setup.

**Latest update — 2027-01-01:** setup now offers three guided profiles, installs selected external skills from pinned sources outside AEC, and keeps the native AEC profile independent of third-party skill availability.

# AEC setup profiles and core skills

AEC exposes three setup profiles. The choice controls which external skill payloads are installed; every profile runs the same native AEC setup for its existing Codex, Claude, and shared Agent integrations.

| Profile | Selects | Behavior |
|---|---|---|
| `native` | AEC-owned skills | Installs and links the native AEC skill set. It works without any third-party skill payload. |
| `core-developer-trio` | `mattpocock-diagnosing-bugs`, `ponytail`, `verification-before-completion` | Adds the pinned third-party developer trio to the external per-user skill store and links it to the existing client skill paths. |
| `core-skills` | One or more exact registered external skill names | Installs only the names supplied with repeated `--skill NAME` options. |

## Choose a profile

Run `aec setup` in a terminal to get the three-option prompt. Choosing a profile starts that setup directly; there is no second confirmation prompt. For scripts and noninteractive environments, select a profile explicitly:

```sh
python3 scripts/aec setup --mode native
python3 scripts/aec setup --mode core-developer-trio
python3 scripts/aec setup --mode core-skills --skill ponytail --skill verification-before-completion
```

`aec setup` with no `--mode` uses the interactive prompt when standard input is a terminal. With noninteractive standard input it keeps the backward-compatible `native` default. `--skill` is valid only with `--mode core-skills`; names must exactly match the registered manifest name. Invalid, duplicate, unregistered, AEC-owned, or unpinned names are rejected before setup writes.

Preview any selection before applying it:

```sh
python3 scripts/aec setup --dry-run --mode core-developer-trio
python3 scripts/aec setup --dry-run --mode core-skills --skill ponytail
```

The preview lists the exact upstream source, pinned revision, license, rights holder, target store, and client targets. It does not download skill payloads. Applying a third-party profile requires access to the pinned public GitHub sources. A download, license, path conflict, or integrity failure is reported as `PARTIAL` with the AEC native setup state and completed skill names.

## Skill responsibilities

- **AEC native skills** provide project discovery, Graphify workflow, implementation, security, context efficiency, and task acceptance. `aec-quality-assurance` remains the AEC-owned task-close acceptance skill in every profile.
- **Matt Pocock** (`mattpocock-diagnosing-bugs`) supports root-cause diagnosis and evidence-led debugging.
- **Ponytail** (`ponytail`) supports the smallest complete code change after the problem and scope are understood.
- **Verification Before Completion** (`verification-before-completion`) is a third-party verification aid. It complements AEC QA; it does not replace the AEC acceptance gate.
- **Frontend skills** stay available as conditional skills for real interface work. They are not disabled or removed by these setup profiles.

The router's recommendation is advisory. A client must load and activate a skill before the skill body can guide that session. AEC does not claim that setup proves live client activation.

## Storage and rights boundary

AEC first-party skill files remain in the AEC source. Selected third-party skill files, their upstream license/notice files, pinned source references, and per-file hashes live in the user-data skill store outside the AEC checkout and AEC release payload. Client paths are links to that external copy. The `manifest.json` entry holds source, rights, license, revision, and minimal AEC-authored metadata overrides for the exact registered name and client display. It contains no third-party skill body or source-text excerpt.

The setup flow reuses registered upstream license evidence and keeps each license with its selected skill. This is provenance and license-retention evidence, not a legal clearance or a grant of rights. Review [AEC licensing](LICENSING.md) and the [skill provenance audit](skill-provenance-audit.md) for release scope and current status.

See the [installation guide](INSTALLATION.md) for platform-specific commands and troubleshooting, and [ARCHITECTURE.md](../ARCHITECTURE.md) for the current setup sequence.

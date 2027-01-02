# AEC installation and troubleshooting guide

This guide covers a normal user-level setup from a source checkout, how to verify it, and what to do when a command is blocked or reports a problem.

## What “install” means for AEC

AEC is currently a portable Python source tree, not a native `.dmg`, `.msi`, `.deb`, or `.rpm` installer. It requires Python 3.11 or newer and uses the Python standard library; there is no `pip install` step. Keep the source folder in a stable location and run its CLI through Python or the included launcher.

`aec setup` prepares the current user's AEC state, Graphify parent index, and current client discovery paths. It writes graph data to the external user data root even when the selected AEC source checkout is read-only, and registers only AEC on first setup; it does not discover or register other projects. `AEC_GRAPH_HOME` can select an absolute portable storage location; otherwise AEC honors `XDG_DATA_HOME` and then uses the platform user data directory. It can seed missing configuration and registry files, append AEC's marked instruction block to `CODEX_HOME/AGENTS.md`, create directory symlinks for AEC skills in `CODEX_HOME/skills`, `AGENTS_SKILLS_HOME`, and `CLAUDE_CONFIG_DIR/skills`, configure independent `UserPromptSubmit` hooks in Codex and Claude settings, and install model-neutral-by-default native worker profiles for Codex and Claude. It makes backups before changing client settings, instruction files, worker profiles, or skill links. On each prompt, the hook resolves the active workspace against explicit Graphify registry membership and runs a bounded parent-index/selected-shard preflight before skill ranking. If a repairable registered parent or selected shard is missing or stale, it can perform one scoped local repair and one fresh query; it never registers roots, scans for projects, or runs an all-root sync from a prompt. An unresolved root withholds the shortlist. For a resolved root, incomplete grounding is labeled `NOT_READY`; any route remains advisory and does not support a Graphify-grounded claim. The task gate still requires the coordinator to report an unresolved Graphify blocker and verify findings against canonical sources before claiming grounded completion. The active client controls loading and activation of full skill instructions. A worker profile gives role guidance; the active client controls whether it loads the profile, how models resolve, and what tools and permissions are available. Setup does not install Codex or Claude, grant client permissions, or edit a project. New hooks may require review/trust in the client before they run.

## Choose a setup profile

An interactive `aec setup` presents exactly three choices. Selection itself starts setup; AEC does not add another confirmation step. In a noninteractive shell, an omitted mode keeps the backward-compatible `native` default.

| Choice | Command | External skills installed |
|---|---|---|
| 1. Native AEC | `python3 scripts/aec setup --mode native` | None. Native AEC-owned skills and current client integrations are configured. |
| 2. Core Developer Trio | `python3 scripts/aec setup --mode core-developer-trio` | `mattpocock-diagnosing-bugs`, `ponytail`, and `verification-before-completion`. |
| 3. Set Core Skills | `python3 scripts/aec setup --mode core-skills --skill NAME [--skill NAME ...]` | Only the exact registered names selected. |

Preview before applying a profile:

```sh
python3 scripts/aec setup --dry-run --mode native
python3 scripts/aec setup --dry-run --mode core-developer-trio
python3 scripts/aec setup --dry-run --mode core-skills --skill ponytail
```

`core-skills` accepts only exact names in `manifest.json`. AEC checks the pinned source, upstream license metadata, external store location, and client-path conflicts before native setup writes. A selected external skill is fetched only after the user selected that profile. Download failures or a later filesystem failure are reported as `PARTIAL`; the result lists installed skills and the failure. Third-party payloads and retained license files stay under the per-user external skill store, outside the AEC checkout and release. No client is preferred: the profile continues to use the current Codex, Claude, and shared Agent integration paths. See [Core skills and setup profiles](CORE_SKILLS.md) for responsibilities and rights boundaries.

The storage and registration boundaries are:

```mermaid
flowchart LR
    SRC["AEC source checkout<br/>readable; may be read-only"] --> SETUP["aec setup"]
    SETUP --> STATE["AEC state<br/>AEC_STATE_HOME or platform state path"]
    SETUP --> PROFILE["Client profiles<br/>Codex / Claude selected roots"]
    SETUP --> REG["Authoritative registry<br/>register AEC only on first setup"]
    REG --> PARENT["Compact parent index<br/>membership only"]
    REG -->|records external shard path| AECGRAPH["AEC Graphify shard"]
    EXTRA["Another project"] -->|explicit graph register| REG
    SYNC["aec graph sync"] -->|sequential refresh| AECGRAPH
    SYNC -->|sequential refresh| OTHER["Other registered shards"]
    PARENT -. "membership edge only" .-> AECGRAPH
    PARENT -. "membership edge only" .-> OTHER
    STORE["Independent writable Graphify storage"] --> PARENT
    STORE --> REG
    STORE --> AECGRAPH
    STORE --> OTHER
    STORE -. "AEC_GRAPH_HOME, then XDG_DATA_HOME, then platform user data" .-> PARENT
```

The source checkout, client profiles, mutable state, and Graphify storage have separate path controls. A read-only source checkout therefore does not make the Graphify store read-only; the selected storage path must itself be writable.

`aec skill disable NAME` excludes that skill from AEC's prompt recommendations. It preserves the skill files and does not switch off discovery or activation inside Codex or Claude. Use the client's own skill controls to change native activation. `aec skill list` and `aec skill check` show AEC routing state separately from client activation, which remains unverified until a supported live client session confirms it.

## Requirements

- Python 3.11 or newer.
- A readable AEC source folder. The checkout may be read-only during normal work; updates to the source itself require a writable checkout or a selected writable `AEC_HOME`. Graphify storage remains a separate writable per-user data root.
- Writable Codex, Claude, and shared Agent skill discovery folders for setup.
- Writable `CODEX_HOME/agents` and `CLAUDE_CONFIG_DIR/agents` locations if native worker profiles are part of setup.
- A filesystem and account that can create directory symlinks. Windows may require Developer Mode or the symlink privilege.
- Codex or another compatible client already installed if you want to use the configured instructions and skill links.

## Verification and test output

Run project checks through AEC when working on AEC itself:

```sh
python3 scripts/aec doctor
python3 scripts/aec skill check
python3 scripts/aec test run --cwd . -- python3 -m unittest discover -s tests -p 'test_*.py' -q
```

`aec test run` records each run under the AEC runtime state directory and reports the exact `stdout.log` and `stderr.log` paths. Each stream is retained up to 8 MiB; excess output is drained but not retained. The run record includes stored/total byte counts, exit code, timeout state, and cleanup result. Logs can contain paths or test data; review and redact them before sharing.

Portability evidence is revision-specific. See the [AEC support matrix](portability/SUPPORT_MATRIX.md) for each operating-system/Python pair, client status, and the exact hosted run. A successful job on an earlier commit does not verify the current working tree or a user's local filesystem and client configuration.

## Get the source

Clone the public repository, or use an existing source checkout:

```sh
git clone https://github.com/fipoo/agent-ecosystem-core.git
cd agent-ecosystem-core
```

Keep the checkout at a stable path. AEC resolves its default root from the CLI script location. If you relocate the source, run the CLI from the new path; `AEC_HOME` can select a specific AEC root when needed. The selected root must contain `scripts/aec` and `manifest.json`.

## First setup on Linux and macOS

From the repository root, check the interpreter and preview the target paths first:

```sh
python3 --version
python3 scripts/aec version
python3 scripts/aec setup --dry-run
```

Confirm the printed Codex and Agent skills paths point to the profile you intend to configure. The dry run reports path conflicts and write-access issues; it does not test whether the filesystem can create symlinks.

If the preview is correct, run setup and verify the result:

```sh
python3 scripts/aec setup
python3 scripts/aec doctor
python3 scripts/aec graph status
python3 scripts/aec skill routing status
python3 scripts/aec skill check
```

Expected results:

- `version` prints the AEC version.
- `setup` prints JSON with the configured paths, skill-link counts, routing-hook results, and worker-profile statuses. A successful result has no `status: BLOCKED`, `skill_routing.status: PARTIAL`, or `agent_profiles.status` of `PARTIAL`/`BLOCKED`.
- `graph status` reports the external parent index and explicitly registered roots. `graph sync` incrementally refreshes registered roots in sequence and reports stale/missing shards or pending semantic documents; it never searches for projects.
- `agents status --client all` inspects the native Codex and Claude role files without writing. The `agents setup` and `agents remove` commands accept `--client codex`, `--client claude`, or `--client all` and manage only AEC-marked profiles; edited files are preserved. `setup` and `sync` install both profiles by default.
- Worker profiles inherit the client model by default. To pin a model to the AEC worker, run `aec subagent model set --client codex --model <model-id>` or `aec subagent model set --client claude --model <model-id-or-alias>`; clear it with `aec subagent model clear --client <client>`. Codex checks the requested value against its native catalog unless `--allow-unverified` is supplied. Claude's account availability remains unverified. The model applies when a new client session loads and spawns the named `aec-worker` profile. AEC does not override runtime safety, account, provider, or permission controls, and effective model/activation must be checked per client surface.
- `doctor` exits with code `0` and reports an empty `problems` list.
- `skill routing status` reports configured Codex/Claude hooks. This checks configuration only; complete each client's hook trust review and verify a fresh session before relying on automatic routing.
- `workspace write permissions status` reports the optional root-scope guard hooks. This checks configuration only; it neither installs a writer nor grants file access.
- `skill check` reports `HEALTHY` and exits with code `0`.

Manage automatic routing without changing chat-memory hooks:

```sh
python3 scripts/aec skill routing setup
python3 scripts/aec skill routing status
python3 scripts/aec skill routing remove
```

Manage future AEC workspace-writer permission guards independently:

```sh
python3 scripts/aec workspace write permissions status
python3 scripts/aec workspace write permissions setup
python3 scripts/aec workspace write permissions remove
```

The hooks match only `mcp__aec_workspace__write_probe` and `mcp__aec_workspace__write_file`. Codex `PreToolUse` and `PermissionRequest` hooks deny a root/path mismatch and abstain for valid calls so the native MCP approval prompt can run; the eventual server must set `default_tools_approval_mode = "prompt"`. Claude Code's `PreToolUse` hook denies a root/path mismatch and returns `ask` for valid calls. Neither client hook auto-approves a write. These are guardrails, not the filesystem authorization boundary: the writer must repeat all scope and file checks, and a trusted fresh client session is still required. The writer adapter is currently not implemented, so the permission hooks alone do not make a read-only sandbox writable.

Manage native worker roles separately:

```sh
python3 scripts/aec agents status --client all
python3 scripts/aec agents setup --client codex
python3 scripts/aec agents remove --client claude
```

AEC writes the role files to `$CODEX_HOME/agents/aec-worker.toml` and `$CLAUDE_CONFIG_DIR/agents/aec-worker.md` (defaults: `~/.codex/agents` and `~/.claude/agents`). Worker-profile management does not edit the user's Codex `config.toml` or Claude `settings.json`; the separate `skill routing` and `workspace write permissions` commands manage only their AEC-owned hook entries in the client hook files and preserve surrounding settings. Model precedence, inheritance, fallback, and live activation are client-owned; verify a new session after changing client configuration. See the [Codex adapter](../adapters/codex/README.md) and [Claude adapter](../adapters/claude/README.md).

`aec memory disable` removes only AEC memory hooks. The separate routing hook remains configured until `aec skill routing remove` is run.

## First setup on Windows

Open PowerShell in the repository root. Use the Python launcher and check that it selects Python 3.11 or newer:

```powershell
py -3 --version
py -3 scripts/aec version
py -3 scripts/aec setup --dry-run
```

Review the output paths, then set up and verify:

```powershell
py -3 scripts/aec setup
py -3 scripts/aec doctor
py -3 scripts/aec skill routing status
py -3 scripts/aec skill check
```

The included launchers are also available:

```powershell
./scripts/aec.ps1 doctor
```

From Command Prompt:

```bat
scripts\aec.cmd doctor
```

If PowerShell's execution policy blocks the `.ps1` launcher, use `py -3 scripts/aec ...` instead; the policy does not need to be weakened to run AEC. If `py` is unavailable, use `python` in the same commands and check `python --version` first.

If setup reports that directory symlink creation is unavailable, enable Windows Developer Mode or grant the account symlink privilege, then rerun setup. Use a local writable filesystem. Do not run the whole client as Administrator merely to bypass a conflicting skill path.

## Install, update, and remove skills

The examples below use `python3` on Linux/macOS and `py -3` on Windows PowerShell. They operate on the AEC source root selected by the CLI script and integrate managed skills into the configured Codex and shared Agent skill paths.

### Add one skill

The source must be a local folder containing `SKILL.md`, or an HTTPS GitHub URL to one exact skill folder. The frontmatter `name` in `SKILL.md` must match the requested name. Names use lowercase letters, digits, and single hyphens.

```sh
python3 scripts/aec skill add example-skill /path/to/example-skill --dry-run
python3 scripts/aec skill add example-skill /path/to/example-skill
```

To use a public GitHub skill folder instead:

```sh
python3 scripts/aec skill add example-skill \
  https://github.com/OWNER/REPOSITORY/tree/REF/path/to/example-skill --dry-run
python3 scripts/aec skill add example-skill \
  https://github.com/OWNER/REPOSITORY/tree/REF/path/to/example-skill
```

Replace the placeholders with the repository owner, repository, branch or commit ref, and path to the folder that directly contains `SKILL.md`. A GitHub URL must use HTTPS and the `/owner/repository/tree/ref/path/to/skill` form. Remote add needs network access; even `--dry-run` downloads and validates the selected source in temporary storage, but it does not install it.

For remote sources, AEC accepts GitHub repository archives up to 100 MiB and extracts only the requested skill folder, limited to 2,000 files and 40 MiB expanded. Unsafe paths and symlinks in the downloaded skill archive are rejected.

AEC validates the skill name, manifest, files, and discovery-path conflicts before writing. It backs up managed files and links, copies the skill into the local AEC `skills/` area, records its source and integrity baseline, and creates links in the configured client paths. This local copy is not part of AEC release/update payloads unless a separate reviewed bundle entry explicitly places it there. Keep the applicable upstream license, copyright, NOTICE, and revision with the skill; AEC does not replace or sublicense them. Keep a local source folder at a stable path if you want future updates to reuse it. For repeatable third-party updates, prefer a GitHub URL pinned to a commit ref instead of a moving branch. Skill installation does not establish authorship, safety, or license permission; review and record those separately using the [provenance audit](skill-provenance-audit.md).

For a bundle with one immediate subfolder per skill, each containing `SKILL.md`, add all valid folders with:

```sh
python3 scripts/aec skill add-all /path/to/skill-bundle --dry-run
python3 scripts/aec skill add-all /path/to/skill-bundle
```

The batch preflights all selected skills before the first install. Read the preview, count, and any ignored folders before running without `--dry-run`. A filesystem error during the writes can still produce `PARTIAL`; inspect the completed and remaining skill lists before retrying.

### Recommended third-party batch for macOS

From the AEC repository root on macOS, build the optional recommended bundle and inspect the complete preview before applying it:

```sh
BUNDLE="$HOME/Library/Application Support/AI Engineering/skill-sources/recommended-profile"
python3 scripts/build_recommended_skill_bundle.py --output "$BUNDLE"
python3 scripts/aec skill add-all "$BUNDLE" --dry-run
```

The builder requires Python 3.11+ and Git/network access. It fetches 21 skills from seven audited upstream repositories: 15 Superpowers skills, `mattpocock-diagnosing-bugs`, `antislop`, `design-taste-frontend`, `ponytail`, `reverse-engineer-anything`, and `ui-ux-pro-max`. It pins the audited Superpowers and Matt Pocock commits, Ponytail tag `v5.3.3`, anti-slop commit `aff9f88931fd0b168d4d350e6a94c17cd9682c7e`, taste-skill commit `952435f63acece7d2fcb4b4d3c1786c1c43603e0`, REA commit `a0c65f23dec85c1091c374f54ffb051d892b02a2`, and UI/UX Pro Max commit `a3cceff753ff78e86908584bf1c36e4fbfb4365b`. The UI/UX skill retains its searchable data and provenance/license metadata. The REA skill provides instructions only; its MCP server and analysis engines require separate setup. For `mattpocock-diagnosing-bugs`, it explicitly accepts upstream frontmatter `name: diagnosing-bugs` and rewrites only that value to match the AEC bundle folder name. The builder also adds a generated H1 after valid frontmatter only when no H1 exists, preserving the remaining workflow text. It records upstream/resolved names and H1 additions, refs, commits, and notice handling in `$BUNDLE/SOURCES.md` and the JSON manifest. It keeps upstream skill notices and copies the repository-root license notice into a skill folder when that folder has no license file. Review the full `$BUNDLE/SOURCES.md` and upstream notices before installing. These records are provenance evidence, not legal clearance.

If the preview says `DRY_RUN`, lists `count: 21`, and shows the intended paths without a preflight error, apply it and verify:

```sh
python3 scripts/aec skill add-all "$BUNDLE"
python3 scripts/aec skill list
python3 scripts/aec skill check
```

Keep `$BUNDLE` at the same path for later updates. To refresh its upstream snapshots, rerun the builder; it preserves the previous generated bundle in a neighboring `.previous-*` folder. Review the new `$BUNDLE/SOURCES.md` against the saved previous copy, then run `python3 scripts/aec skill update-all --dry-run` and, if the preview is correct, `python3 scripts/aec skill update-all`. The saved local source paths point into the stable bundle directory. `update-all` covers every AEC-managed added skill, so separately added skills must also have valid saved sources. The builder does not include the external CLI-Anything or Graphify skills, nor the 13 AEC-local-only skills whose rights review remains pending.

If a skill name conflicts with an existing user or managed skill, the batch preflight stops without changing files. Inspect `skill list` and the exact path in the error; preserve user-owned skill folders and decide separately whether to keep or remove a conflict. Do not force installation to bypass the preflight.

If the recommended skill names are already AEC-managed, `skill add-all` will refuse them as existing skills. Do not remove and re-add them just to change their source. Preview and update only the intended entries with `python3 scripts/aec skill update NAME "$BUNDLE/NAME" --dry-run`, then apply that same per-skill command without `--dry-run` after inspecting its target paths. `skill update-all` from a bundle requires a source folder for every AEC-managed addition, including additions outside this 21-skill profile.

### Update a managed skill

`skill update` applies to a skill previously added with `skill add`. With no source argument, it uses the saved local folder or GitHub URL:

```sh
python3 scripts/aec skill update example-skill --dry-run
python3 scripts/aec skill update example-skill
```

The operation checks for local edits. If the installed copy differs from its saved integrity baseline, AEC refuses the update. Inspect the diff and preserve any user changes first. `--force` replaces those local edits after review; AEC makes a backup, but force is an overwrite and should not be used just to clear an unexplained error.

To update every AEC-managed added skill from its saved source, preflight and apply the batch:

```sh
python3 scripts/aec skill update-all --dry-run
python3 scripts/aec skill update-all
```

GitHub-sourced skills require network access. Locally sourced skills require their saved folders to still exist. AEC validates the batch first and creates a transaction snapshot. A successful batch reports `UPDATED_ALL`; a fully restored failure reports `ROLLED_BACK`; an incomplete recovery reports `PARTIAL` and a recovery snapshot path. For `PARTIAL` or `ROLLED_BACK`, stop and inspect the output, backup, and `python3 scripts/aec skill check` before retrying. `--force` is available for reviewed local edits, but it does not make an untrusted source safe.

When saved sources are GitHub links, `update-all --dry-run` still needs network access to fetch and validate those sources in temporary storage; it does not apply them to the installed skill directories.

AEC's bundled built-in skills are not managed by `skill update`; update them through a reviewed AEC release using `aec update --source /path/to/aec-release`.

The release source's `manifest.json` lists the exact project-relative files in every directory-valued component and AEC-bundled skill, and every skill declares an explicit `rights_scope`. `aec update` refuses a source with missing, unknown, or contradictory rights metadata, or missing, duplicate, unsafe, symlinked, or unregistered files in a managed release root, including files newly added inside a listed component directory. It also refuses any bundled skill whose rights are unresolved or whose scope-specific review status, rights holder, license identifier, or per-skill license file is missing; `--force` does not bypass these checks. `aec_local_only`, `local_external`, and unregistered skill files remain outside the AEC payload. A bundle-to-local-only transition retains the existing local skill files while dropping them from the managed-file baseline. The file inventory is a packaging control, not proof of ownership or permission. Review `aec skill check`, per-component provenance, and the complete working tree separately before publication.

### Remove a managed skill

Only an AEC-managed skill previously added through `skill add` can be removed this way. Built-in AEC skills and externally discovered skills are not removed by this command. Preview exactly which files and links will be affected, then run the removal:

```sh
python3 scripts/aec skill remove example-skill --dry-run
python3 scripts/aec skill remove example-skill
```

The second command removes immediately; it does not display an interactive confirmation prompt. Review the dry-run output first. AEC backs up the managed skill, links, and registry before removal, and preserves conflicting links owned by another skill. If local edits are detected, removal is refused. Inspect and save those edits before deciding whether `--force` is appropriate:

```sh
python3 scripts/aec skill remove example-skill --force
```

Do not use `--force` without reviewing the affected files and confirming the backup exists.

### Inspect results and recover from skill errors

These commands are read-only:

```sh
python3 scripts/aec skill list
python3 scripts/aec skill check
```

`skill list` reports managed and discovered skills, source, rights evidence, and link state. `skill check` verifies format, integrity, and AEC links; `HEALTHY` with exit code `0` means those local operational checks passed. Its separate `rights_review` field reports package blockers and all pending per-skill rights. `rights_review.status=BLOCKED` means at least one `aec_bundle` entry is not cleared for redistribution. `pending_count` also includes unresolved rights for excluded local-only and client-external skills; those rights remain unresolved without entering AEC package inventory. Even an empty blocker list does not establish whole-repository legal clearance. The command does not test whether a fresh client session activates a skill.

- Exit code `0`: requested operation completed or operational checks are healthy. Review `rights_review` separately before packaging or publishing.
- Exit code `1`: `skill check` found `ATTENTION` issues.
- Exit code `2`: operation was refused or its source failed validation; read stderr for the reason. Common causes are name/frontmatter mismatch, an unsupported URL, an existing unmanaged skill at the same path, local edits, or missing saved source.
- Exit code `3`: batch operation is `PARTIAL` or `ROLLED_BACK`. Follow its `completed`, `remaining_skills`, `rolled_back`, `rollback_errors`, and `recovery_snapshot` fields. Do not blindly rerun a partial operation.

Skill-operation backups live under the active AEC state `backups/` directory. Preserve them until the result is verified. After a successful change, run `skill check`, then start a fresh client session and confirm the expected skill is discoverable. If it is not, compare the paths in `skill list` and `doctor` with the client profile actually in use.

## Paths and isolated testing

Normal defaults are:

| Setting | Default |
|---|---|
| AEC source | The real path containing `scripts/aec` |
| Codex profile | `~/.codex` (or the Windows user profile's `.codex`) |
| Claude config | `~/.claude` (or the path selected with `CLAUDE_CONFIG_DIR`) |
| Shared Agent skills | `~/.agents/skills` |
| Mutable state on Linux | Existing legacy state, then `$XDG_STATE_HOME/ai-engineering`, otherwise `~/.local/state/ai-engineering` |
| Mutable state on macOS | Existing legacy state, then `~/Library/Application Support/AI Engineering` |
| Mutable state on Windows | Existing legacy state, then `%LOCALAPPDATA%\AI Engineering` |

Overrides are `AEC_HOME`, `AEC_STATE_HOME`, `CODEX_HOME`, `CLAUDE_CONFIG_DIR`, and `AGENTS_SKILLS_HOME`. AEC preserves supported legacy state beside an older installation. Changing `AEC_STATE_HOME` does not migrate the old registry or skill-source metadata; do not point an existing installation at a new state folder unless you intend to use a separate state profile and have reviewed the old data.

For a safe trial, use a copy of the source and new disposable paths for state and client profiles. The [macOS smoke-test guide](portability/MACOS_SMOKE_TEST.md) contains an isolated example. Do not point a trial at your normal `CODEX_HOME`, `AGENTS_SKILLS_HOME`, or state folder.

## Failure handling

Stop at the first failure and use the message and paths printed by AEC. Do not delete an existing client skill directory to clear a conflict; inspect and preserve user-owned skills first.

| Symptom | Meaning and next step |
|---|---|
| `python3` or `py` is not found, or reports a version below 3.11 | Install/select Python 3.11 or newer, reopen the terminal, and repeat the version check. No Python packages are required by AEC itself. |
| `setup --dry-run` prints `status: BLOCKED` and `conflicting existing skill paths` | A destination already exists and is not the AEC link, or points somewhere else. Inspect the exact path and preserve its contents. For a trial, set `CODEX_HOME` and `AGENTS_SKILLS_HOME` to separate empty test folders. |
| `setup` reports `directory symlink creation is unavailable` | The target filesystem/account cannot create directory symlinks. On Windows, enable Developer Mode or grant symlink privilege; on any platform, use a writable local filesystem. Rerun `setup` after correcting the capability. |
| `setup` reports `skill discovery directory is not writable` | Check the printed directory and the `CODEX_HOME` / `AGENTS_SKILLS_HOME` values. Choose a user-writable profile or correct its ownership/permissions. |
| `setup` reports an `incomplete AEC marker pair` | `AGENTS.md` contains only one AEC marker. Back up the file, repair the `<!-- AEC BEGIN -->` / `<!-- AEC END -->` pair without replacing surrounding user text, then retry. |
| `doctor` exits `1` or has entries in `problems` | Resolve each listed config, registry, instruction-file, or link problem, then rerun `doctor`. A zero exit and `problems: []` are the success criteria. |
| `skill check` reports `ATTENTION` or exits nonzero | Read `issues` and the affected skill rows for format, integrity, or link problems. Do not use force-update/remove options until you have reviewed local edits and saved data. |
| `doctor` passes but the client does not show a skill | Confirm the reported profile paths match the client actually in use, then start a fresh client session. AEC cannot force a client to load skills or grant it tools. |
| Setup stops after creating some local state or links | Preserve the printed output and the AEC state `backups/` folder. `setup` may create the state directory and seed missing config/registry files before checking client symlink capability; those seeds are local AEC state. Do not remove them blindly. Check `doctor` and inspect the backup before retrying or restoring. |

### Exit codes used by the setup checks

- `setup`: `0` means the sync completed; `3` means it returned `BLOCKED`. Inspect the JSON `reason` and printed paths.
- `doctor`: `0` means no problems were found; `1` means one or more problems were reported.
- `skill check`: `0` means `HEALTHY`; `1` means `ATTENTION` with issues to inspect.

If a failure remains, capture the exact command, exit code, complete stdout/stderr, OS/version, Python version, and AEC commit (`git rev-parse --short HEAD`). Redact usernames, private paths, and secrets before sharing logs. Keep backups and test state until the failure is understood.

## Development verification

To run the repository test suite before contributing a change:

```sh
python3 -m unittest discover -s tests -p 'test_*.py' -q
python3 -m compileall -q scripts tests
python3 scripts/aec version
```

On Windows, replace `python3` with `py -3` or `python`. For the current platform matrix and limits, see the [verification record](VERIFICATION_RECORD.md).

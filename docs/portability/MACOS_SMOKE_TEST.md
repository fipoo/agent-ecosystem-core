# macOS portability smoke test

This is a local smoke test for a copied AEC folder. It keeps Codex and Claude configuration, skill links, AEC state, and chat memory in separate test locations. It does not touch an existing project, client profile, or chat archive.

## Requirements

- macOS with Python 3.11 or newer (`python3 --version`).
- A copy of the AEC folder on the Mac. A path containing spaces is useful for checking quoting.
- A local writable filesystem that supports directory symlinks for the skill integration check.

## Configure an isolated run

In Terminal, point `AEC_HOME` to the copied folder and set temporary state/client locations:

```sh
export AEC_HOME="$HOME/Developer/AEC Portable Test"
export AEC_STATE_HOME="$HOME/Library/Application Support/AEC Portability Test"
export AEC_MEMORY_HOME="$HOME/Library/Application Support/AEC Memory Portability Test"
export CODEX_HOME="$HOME/.aec-portability-test/codex"
export CLAUDE_CONFIG_DIR="$HOME/.aec-portability-test/claude"
export AGENTS_SKILLS_HOME="$HOME/.aec-portability-test/agents/skills"
```

`AEC_HOME` must contain `scripts/aec` and `manifest.json`. The five override paths are disposable test locations. Keep `CLAUDE_CONFIG_DIR` and `AEC_MEMORY_HOME` set for every command below: without them, setup or status can use the real Claude configuration or chat archive. Do not point `AEC_STATE_HOME` at an existing AEC state directory for this smoke test: the current code does not migrate existing skill registries between state roots.

## Run checks

```sh
python3 "$AEC_HOME/scripts/aec" version
python3 "$AEC_HOME/scripts/aec" setup --dry-run
python3 "$AEC_HOME/scripts/aec" setup
python3 "$AEC_HOME/scripts/aec" doctor
python3 "$AEC_HOME/scripts/aec" skill check
python3 "$AEC_HOME/scripts/aec" skill route --project "$AEC_HOME" --task "Check skill routing and local chat memory on macOS"
python3 "$AEC_HOME/scripts/aec" memory status --json
```

Expected results:

- `version` prints the AEC version.
- `setup --dry-run` reports the selected AEC, state, Codex and Agent skills paths without creating the global instruction block or skill links.
- `setup` completes, or safely reports `BLOCKED` before writing if the filesystem or macOS account cannot create directory symlinks.
- `doctor` exits 0 and reports `problems: []`.
- `skill check` reports `HEALTHY`.
- `skill route` reports `ROUTED`, recognizes the AEC/Python project, and prints only the selected candidates.
- `memory status --json` reports the test memory root under the configured `AEC_MEMORY_HOME`; configured Codex and Claude hook paths stay under the two temporary client directories.

## Check the macOS default state location

The normal macOS state path is `~/Library/Application Support/AI Engineering`. A copied installation that already contains `installation/registry.json` intentionally keeps using legacy state next to the AEC folder. To inspect the macOS default resolver directly on the Mac:

```sh
PYTHONPATH="$AEC_HOME/scripts" python3 -c 'from paths import resolve_default_state_home; print(resolve_default_state_home())'
PYTHONPATH="$AEC_HOME/scripts" python3 -c 'from pathlib import Path; from chat_memory import memory_root; print(memory_root({}, Path.home(), "Darwin"))'
```

The first output ends in `Library/Application Support/AI Engineering`; the second ends in `Library/Application Support/AEC/chat-memory`. The end-to-end smoke still uses the isolated `AEC_MEMORY_HOME` path above.

## Return results

If any check fails, send the full command, exit code, and relevant output. Do not remove the test directories until the result is reviewed; they contain the setup backup and any test state needed to recover or inspect the run.

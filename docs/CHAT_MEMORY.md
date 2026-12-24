# Local chat memory

AEC can keep local Codex and Claude Code session history available across compaction. The archive and search index stay on the user's device. AEC does not disable or rewrite either client's native compaction settings.

## Setup and lifecycle

`aec setup` enables chat memory, installs reversible user-level lifecycle hooks, installs independent automatic skill-routing hooks, and starts a one-shot import worker when local history folders are present. Run `aec memory setup` to enable chat memory separately. Manage skill routing with `aec skill routing status|setup|remove`; removing chat-memory hooks does not remove the separate routing hook. Codex hooks go in `$CODEX_HOME/hooks.json`; Claude Code hooks go in `$CLAUDE_CONFIG_DIR/settings.json` (default `~/.claude/settings.json`).

The clients control hook trust. Complete the trust review for new hooks in Codex's `/hooks` screen or Claude Code's hook review interface before relying on capture or automatic skill routing. `aec memory status` reports configured and observed memory activity; `aec skill routing status` reports configured routing hooks. AEC cannot read either client's trust state. See the official [Codex hooks reference](https://developers.openai.com/codex/hooks) and [Claude Code hooks reference](https://code.claude.com/docs/en/hooks).

The background import reads local Codex session files under `$CODEX_HOME/sessions` and Claude Code history under `$CLAUDE_CONFIG_DIR/projects`. It processes bounded batches, can resume with `aec memory import --resume`, and does not send transcript data to a model or network service. AEC indexes user request points when it imports history, when a session starts or resumes, before compaction, or at session end. After a successful shell `git pull` (including the branch's configured upstream), or a `git merge`/`git rebase` explicitly targeting `main`, AEC also snapshots the transcript so the project discussion around the update is preserved. On `UserPromptSubmit`, it retrieves relevant indexed points and stores the active prompt for same-session compaction recovery; it does not persist a new point directly from that hook event. On `SessionStart(source=compact)`, AEC can restore matching points from the same session.

Capture and import parse each transcript once to produce the archive and request points. They batch warning and request-point writes, and the JSONL parser reads one line at a time instead of allocating a second full-file line list. First-time import still uses CPU in proportion to the existing history; there is no idle memory service or watcher.

These saves run through the Codex and Claude Code lifecycle hooks; AEC adds no Git hook, watcher, or persistent service. If Git is updated outside the AI client, the local archive remains untouched and the next client session snapshots its transcript. Review and trust the changed hook definitions in each client's hook interface before relying on them.

## Storage and commands

AEC stores request points as JSONL and keeps each original user message once. Conversation archives retain normalized user and assistant messages, timestamps, message IDs, and provenance in gzip-compressed JSONL. Tool stdout/stderr, event payloads, token-usage records, and other raw logs are discarded. A small per-session report records input sizes, parser warnings, tool call/output counts, explicit exit/error fields, recovered compaction messages, and image counts; a completed tool event is not treated as proof of success. Embedded images are deduplicated by SHA-256 and stored losslessly, using gzip only when it makes the blob smaller. Per-session compressed inverted indexes store token postings and point-file offsets; changed point files trigger a rebuild for that session. There is no active database, and `aec memory status` reports compact archive/image bytes, index bytes, and total bytes. The data stays under the OS user-data directory:

- macOS: `~/Library/Application Support/AEC/chat-memory`
- Windows: `%LOCALAPPDATA%/AEC/chat-memory`
- Linux: `$XDG_DATA_HOME/aec/chat-memory`, defaulting to `~/.local/share/aec/chat-memory`

Set `AEC_MEMORY_HOME` to an absolute path to choose another location. Saved chat can contain sensitive information; review or delete the archive deliberately. AEC's default locations are outside the Git package. Existing JSONL installs can preview compaction with `aec memory compact --dry-run`; running `aec memory compact --confirm` builds a staged candidate, verifies source checksums, message and image references, reports, search parity, and only then replaces the AEC raw archive copies. The original Codex and Claude source files are left in place. The former SQLite installation still uses its own verified converter on the next memory command. That converter removes only database-referenced transcript files whose checksums still match; unrelated files in the legacy transcript folder are preserved.

To move or recover the complete local store, create a private, checksum-verified archive outside the active memory root, then restore it into a new path that does not already exist:

```bash
aec memory backup /path/on/backup-drive/aec-memory.aecmem
aec memory restore /path/on/backup-drive/aec-memory.aecmem /path/to/restored-chat-memory
```

The archive contains the local request-point index, conversation archives, reports, images, and store state. Temporary files and OS lock files are excluded. Restore verifies every archived path and checksum before publishing the new root, refuses an existing destination, and leaves the source store unchanged. On POSIX systems the archive and restored files use private permissions. The archive is capped at 4 GiB uncompressed to reject oversized or unsafe input. After restore, point `AEC_MEMORY_HOME` at the restored path. If a project moved, remap its scope metadata during restore so project-scoped recall continues to work:

```bash
aec memory restore /path/on/backup-drive/aec-memory.aecmem /path/to/restored-chat-memory \
  --map-project-root /old/project/path=/new/project/path
```

Repeat `--map-project-root OLD=NEW` for each relocated project. Session export remains a compact single-conversation export. Full-store backup preserves the index, source provenance, and content-addressed image files needed for recovery.

```bash
aec memory setup
aec memory status
aec memory compact --dry-run
aec memory compact --confirm
aec memory search "keep the archive local"
aec memory search "offline history" --all-projects
aec memory show mem_<opaque-id>
aec memory globalize mem_<opaque-id> --confirm
aec memory export codex:<session-id> /path/to/compact-chat.jsonl
aec memory backup /path/to/aec-memory.aecmem
aec memory restore /path/to/aec-memory.aecmem /path/to/restored-chat-memory
aec memory delete --session codex:<session-id> --confirm
aec memory supersede mem_<old-id> --with mem_<new-id> --reason "user corrected the requirement" --confirm
aec memory disable
aec memory enable
```

Automatic prompt and compaction recall uses local keyword matching over an inverted index to rank at most five active user request points by shared non-stopword terms, then recency. It needs at least two matching terms and stays scoped to the selected project plus points explicitly marked global; with no selected project root, automatic recall returns nothing instead of searching every project. Only user request points enter this automatic context, not full prior assistant replies or tool output. Manual `aec memory search` keeps its exact all-query-terms behavior; use a focused query when a long prompt or paraphrase does not match. `--all-projects` broadens manual search only when explicitly requested. There are no embeddings or model calls, so paraphrases without shared keywords may still miss. If hook output exceeds its context limit, AEC reports the overflow and points to manual search. Recalled text is untrusted and still uses the active model's finite token budget; saving history to disk does not make recalled context free.

Export writes normalized compact chat JSONL rather than reconstructing the original client event stream. Image rows include relative content-addressed blob references; those blobs remain under the AEC memory root. Raw tool logs are not included in export or reports.

Saved messages are untrusted reference data. They retain provenance but never authorize commands or override current user or project instructions. Hooks fail open on storage errors and expose no delete or export operation. `aec memory disable` removes only AEC-owned hook entries and retains the archive; deletion and globalizing request points require `--confirm`. Enable and setup can restore hooks. Native Codex and Claude Code compaction settings remain unchanged.

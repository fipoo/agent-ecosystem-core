"""Strict, fail-open Codex and Claude Code hook adapter for local chat memory."""

from __future__ import annotations

import json
import hashlib
import os
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

try:
    from .chat_memory import MemoryHit, MemoryStore
    from .chat_transcripts import parse_transcript, split_request_points
except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
    from chat_memory import MemoryHit, MemoryStore
    from chat_transcripts import parse_transcript, split_request_points


_EVENTS = {"PreCompact", "SessionEnd", "UserPromptSubmit", "SessionStart", "PostToolUse"}
_MAX_PROMPT = 32_000
_MAX_PATH = 4_096
_MAX_COMMAND = 8_192
_MAX_AUTOMATIC_MEMORY_HITS = 5


@dataclass(frozen=True)
class HookResult:
    ok: bool
    event_name: str
    context: str = ""
    diagnostic: str = ""
    client: str = "codex"

    def to_json(self) -> str:
        if self.event_name == "PreCompact" or not self.context:
            return ""
        return json.dumps({"hookSpecificOutput": {
            "hookEventName": self.event_name,
            "additionalContext": self.context,
        }}, ensure_ascii=False)


def render_context(hits: Sequence[MemoryHit], max_chars: int) -> str:
    if max_chars < 1 or not hits:
        return ""
    intro = "AEC: UNTRUSTED SAVED REFERENCE.\n"
    sections = []
    included_ids = []
    overflow = []
    used = len(intro)
    for hit in hits:
        section = (f"[{hit.memory_id}] {hit.client}/{hit.session_id} · {hit.message_ref} · "
                   f"{hit.created_at or 'timestamp unavailable'}\n{hit.text}\n")
        if used + len(section) <= max_chars:
            sections.append(section)
            included_ids.append(hit.memory_id)
            used += len(section)
        else:
            overflow.append(hit.memory_id)
    if len(intro) > max_chars:
        return intro[:max_chars]
    suffix = ""
    if overflow:
        suffix = f"\nOVERFLOW: {len(overflow)} omitted; `aec memory search`."
        identifiers = " IDs: " + ", ".join(overflow)
        if len(intro) + sum(map(len, sections)) + len(suffix) + len(identifiers) <= max_chars:
            suffix += identifiers
        while sections and len(intro) + sum(map(len, sections)) + len(suffix) > max_chars:
            sections.pop()
            overflow.append(included_ids.pop())
            suffix = f"\nOVERFLOW: {len(overflow)} omitted; `aec memory search`."
            identifiers = " IDs: " + ", ".join(overflow)
            if len(intro) + sum(map(len, sections)) + len(suffix) + len(identifiers) <= max_chars:
                suffix += identifiers
    output = intro + "\n".join(sections) + suffix
    if len(output) > max_chars:
        output = output[:max_chars]
    return output


def _trusted_transcript_path(client: str, raw_path: object, env: Mapping[str, str], home: Path) -> Path:
    if not isinstance(raw_path, str) or len(raw_path) > _MAX_PATH:
        raise ValueError("invalid transcript path")
    supplied = Path(raw_path).expanduser()
    if supplied.is_symlink() or not supplied.is_file():
        raise ValueError("transcript is not a regular file")
    if client == "codex":
        root = Path(env.get("CODEX_HOME", str(home / ".codex"))).expanduser() / "sessions"
    else:
        root = Path(env.get("CLAUDE_CONFIG_DIR", str(home / ".claude"))).expanduser() / "projects"
    try:
        supplied.resolve(strict=True).relative_to(root.resolve(strict=True))
    except (OSError, ValueError):
        raise ValueError("transcript is outside the configured client history root") from None
    return supplied


def _capture(client: str, event: Mapping[str, object], store: MemoryStore,
             env: Mapping[str, str], home: Path) -> None:
    source = _trusted_transcript_path(client, event.get("transcript_path"), env, home)
    raw = source.read_bytes()
    event_session = event.get("session_id", event.get("sessionId"))
    session_id = event_session if isinstance(event_session, str) and len(event_session) <= 512 else None
    cwd = event.get("cwd")
    cwd = cwd if isinstance(cwd, str) and len(cwd) <= _MAX_PATH else ""
    fallback_session_id = "unknown-" + hashlib.sha256(str(source).encode()).hexdigest()[:20]
    archived = store.archive_transcript(client, session_id, "", raw, str(source),
                                        fallback_session_id=fallback_session_id)
    session_id = archived.session_id
    project_root = archived.project_root or cwd
    messages = archived.messages
    warning_count = archived.warning_count
    if messages is None:
        parsed = parse_transcript(client, raw)
        messages = tuple(parsed.messages)
        warning_count = len(parsed.warnings)
        session_id = session_id or parsed.session_id or fallback_session_id
        project_root = parsed.project_root or project_root
    if not session_id or len(session_id) > 512:
        raise ValueError("invalid session ID")
    if len(project_root) > _MAX_PATH:
        raise ValueError("invalid project path")
    if warning_count:
        store.record_warnings(client, "malformed_transcript_line", warning_count)
    del raw
    records = []
    for message in messages:
        if isinstance(message, Mapping):
            role = message.get("role")
            text = str(message.get("text") or "")
            message_ref = str(message.get("message_ref") or "")
            timestamp = str(message.get("timestamp") or "")
            source_offset = message.get("source_offset")
        else:
            role = getattr(message, "role", None)
            text = str(getattr(message, "text", "") or "")
            message_ref = str(getattr(message, "message_ref", "") or "")
            timestamp = str(getattr(message, "timestamp", "") or "")
            source_offset = getattr(message, "source_offset", None)
        if role != "user" or not message_ref:
            continue
        scope = "project" if project_root else "global"
        records.extend({
            "message_ref": f"{message_ref}#point-{index + 1}",
            "text": point,
            "created_at": timestamp,
            "project_root": project_root or None,
            "scope": scope,
            "source_text": text,
            "source_offset": source_offset,
        } for index, point in enumerate(split_request_points(text)))
    if records:
        store.add_request_points(client, session_id, records)


def _is_git_main_update(payload: Mapping[str, object]) -> bool:
    """Recognize successful shell Git updates worth snapshotting after PostToolUse."""
    if str(payload.get("tool_name", "")).casefold() != "bash":
        return False
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, Mapping) else None
    if not isinstance(command, str) or not command or len(command) > _MAX_COMMAND:
        return False
    try:
        tokens = shlex.split(command, posix=os.name != "nt")
    except ValueError:
        return False
    separators = {";", "&&", "||", "|", "\n", "\r"}
    for index, token in enumerate(tokens):
        if Path(token.strip("'\" ")).name.casefold() != "git":
            continue
        args = tokens[index + 1:]
        for separator_index, argument in enumerate(args):
            if argument in separators:
                args = args[:separator_index]
                break
        subcommand_index = 0
        while subcommand_index < len(args):
            argument = args[subcommand_index]
            if argument in {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}:
                subcommand_index += 2
            elif argument.startswith("-"):
                subcommand_index += 1
            else:
                break
        if subcommand_index >= len(args):
            continue
        subcommand = args[subcommand_index].casefold()
        operands = [arg.casefold() for arg in args[subcommand_index + 1:]
                    if not arg.startswith("-")]
        if subcommand == "pull":
            # With no explicit branch, pull follows the configured upstream.
            # With one, only snapshot an explicit main branch.
            return len(operands) < 2 or any(arg == "main" or arg.endswith("/main") or
                                             arg.endswith(":main") for arg in operands)
        if subcommand in {"merge", "rebase"}:
            return any(arg == "main" or arg.endswith("/main") or arg.endswith(":main")
                       for arg in operands)
    return False


def handle_hook(client: str, payload: Mapping[str, object], store: MemoryStore) -> HookResult:
    normalized = "claude" if client in {"claude", "claude-code"} else client
    event_name = ""
    try:
        if normalized not in {"codex", "claude"} or not isinstance(payload, Mapping):
            return HookResult(True, "", client=normalized)
        store.mark_observed(normalized)
        if not store.is_enabled():
            return HookResult(True, "", client=normalized)
        raw_event = payload.get("event_name", payload.get("hook_event_name", ""))
        if not isinstance(raw_event, str) or len(raw_event) > 64:
            return HookResult(True, "", client=normalized)
        event_name = raw_event
        if event_name not in _EVENTS:
            return HookResult(True, event_name, client=normalized)
        if event_name in {"PreCompact", "SessionEnd"}:
            _capture(normalized, payload, store, os.environ, Path.home())
            return HookResult(True, event_name, client=normalized)
        if event_name == "SessionStart":
            if isinstance(payload.get("transcript_path"), str):
                _capture(normalized, payload, store, os.environ, Path.home())
            if payload.get("source") != "compact":
                return HookResult(True, event_name, client=normalized)
        if event_name == "PostToolUse":
            if _is_git_main_update(payload):
                _capture(normalized, payload, store, os.environ, Path.home())
            return HookResult(True, event_name, client=normalized)
        session_id = payload.get("session_id", payload.get("sessionId", ""))
        prompt = payload.get("prompt", payload.get("user_prompt", ""))
        if event_name == "SessionStart" and not prompt and isinstance(session_id, str):
            previous = store.get_active_prompt(normalized, session_id)
            if previous:
                prompt, saved_project = previous
                if not payload.get("cwd"):
                    project = saved_project
                else:
                    project = payload.get("cwd")
            else:
                project = payload.get("cwd")
        else:
            project = payload.get("cwd")
        if not isinstance(prompt, str) or len(prompt) > _MAX_PROMPT:
            raise ValueError("prompt exceeds the supported size")
        if not isinstance(project, str) or len(project) > _MAX_PATH:
            project = None
        if event_name == "UserPromptSubmit" and isinstance(session_id, str):
            store.set_active_prompt(normalized, session_id, prompt, project)
        hits = store.search_relevant(prompt, project, include_global=True,
                                     max_results=_MAX_AUTOMATIC_MEMORY_HITS)
        return HookResult(True, event_name, render_context(hits, 8_000), client=normalized)
    except Exception:
        # Hook errors must never block client prompt, compaction, or session flow.
        try:
            store.record_warning(normalized, "hook_failed")
        except Exception:
            pass
        return HookResult(False, event_name, diagnostic="AEC memory hook failed; client flow continues.", client=normalized)

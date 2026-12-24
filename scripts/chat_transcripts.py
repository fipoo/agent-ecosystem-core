"""Tolerant local transcript discovery and parsing for Codex and Claude Code."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Mapping


_CODEX_NON_MESSAGE_TYPES = frozenset({
    "turn_context", "event_msg", "compaction", "custom_tool_call", "token_count",
    "reasoning_item", "ghost_snapshot", "token_usage_record", "world_state",
    "inter_agent_communication_metadata", "realtime_item", "compacted",
})
_CODEX_RESPONSE_ITEM_TYPES = frozenset({
    "message", "response_item", "function_call", "function_output", "reasoning",
    "web_search_call", "computer_call", "custom_tool_call", "function_call_output",
    "custom_tool_call_output",
})


@dataclass(frozen=True)
class TranscriptFile:
    client: str
    path: Path
    source_ref: str


@dataclass(frozen=True)
class TranscriptMessage:
    role: str
    text: str
    message_ref: str
    timestamp: str
    source_offset: int


@dataclass(frozen=True)
class ParsedTranscript:
    session_id: str
    project_root: str | None
    messages: list[TranscriptMessage]
    warnings: list[str] = field(default_factory=list)


def iter_jsonl_lines(raw: bytes) -> Iterator[bytes]:
    """Yield one JSONL line at a time without building a second full-file list."""
    offset = 0
    size = len(raw)
    while offset < size:
        newline = raw.find(b"\n", offset)
        end = size if newline < 0 else newline + 1
        yield raw[offset:end]
        offset = end


def _within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (OSError, ValueError):
        return False


def discover_transcripts(client: str, env: Mapping[str, str], home: Path) -> Iterator[TranscriptFile]:
    if client == "codex":
        base = Path(env.get("CODEX_HOME", str(home / ".codex"))).expanduser() / "sessions"
    elif client in {"claude", "claude-code"}:
        base = Path(env.get("CLAUDE_CONFIG_DIR", str(home / ".claude"))).expanduser() / "projects"
        client = "claude"
    else:
        raise ValueError("client must be codex or claude")
    if not base.is_dir():
        return
    root = base.resolve()
    for candidate in sorted(base.rglob("*.jsonl")):
        try:
            if candidate.is_symlink() or not _within(candidate, root) or not candidate.is_file():
                continue
        except OSError:
            continue
        yield TranscriptFile(client, candidate, str(candidate))


def _collect_text(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(part for item in value if (part := _collect_text(item)))
    if isinstance(value, dict):
        if value.get("type") in {"tool_use", "tool_result", "function_call", "function_output"}:
            return ""
        if isinstance(value.get("text"), str):
            return value["text"]
        if "content" in value:
            return _collect_text(value["content"])
    return ""


def parse_transcript(client: str, raw: bytes) -> ParsedTranscript:
    if client not in {"codex", "claude", "claude-code"}:
        raise ValueError("client must be codex or claude")
    normalized = "claude" if client == "claude-code" else client
    session_id = ""
    project_root = None
    messages: list[TranscriptMessage] = []
    warnings: list[str] = []
    offset = 0
    for line_number, line in enumerate(iter_jsonl_lines(raw), 1):
        body = line.rstrip(b"\r\n")
        if not body.strip():
            offset += len(line)
            continue
        try:
            event = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            warnings.append(f"malformed JSONL record at line {line_number}")
            offset += len(line)
            continue
        if not isinstance(event, dict):
            warnings.append(f"unsupported record at line {line_number}")
            offset += len(line)
            continue
        payload = event.get("payload") if isinstance(event.get("payload"), dict) else event
        if normalized == "codex":
            if event.get("type") == "session_meta" or payload.get("type") == "session_meta":
                session_id = str(payload.get("id") or payload.get("session_id") or session_id)
                project_root = payload.get("cwd") or payload.get("project_root") or project_root
                offset += len(line)
                continue
            record_type = event.get("type") or payload.get("type")
            if record_type not in _CODEX_NON_MESSAGE_TYPES | {"response_item", "message"}:
                warnings.append(f"unrecognized Codex record type at line {line_number}")
                offset += len(line)
                continue
            if event.get("type") != "response_item" and payload.get("type") not in {"message", "response_item"}:
                if event.get("type") == "response_item" and payload.get("type") not in _CODEX_RESPONSE_ITEM_TYPES:
                    warnings.append(f"unrecognized Codex response item at line {line_number}")
                offset += len(line)
                continue
            message = payload
            role = message.get("role")
            text = _collect_text(message.get("content", []))
            ref = str(message.get("id") or event.get("id") or f"line:{line_number}")
            timestamp = str(event.get("timestamp") or payload.get("timestamp") or "")
        else:
            session_id = str(event.get("sessionId") or event.get("session_id") or session_id)
            project_root = event.get("cwd") or event.get("project_root") or project_root
            role = event.get("type")
            if role not in {"user", "assistant"}:
                offset += len(line)
                continue
            message = event.get("message") if isinstance(event.get("message"), dict) else event
            text = _collect_text(message.get("content", ""))
            ref = str(event.get("uuid") or event.get("id") or f"line:{line_number}")
            timestamp = str(event.get("timestamp") or "")
        if role in {"user", "assistant"} and (text or role == "assistant"):
            messages.append(TranscriptMessage(str(role), text, ref, timestamp, offset))
        offset += len(line)
    if not session_id:
        warnings.append("session ID missing from transcript")
    return ParsedTranscript(session_id, str(project_root) if project_root else None, messages, warnings)


def split_request_points(message_text: str) -> list[str]:
    """Split user text at list and sentence boundaries without rewriting content."""
    points: list[str] = []
    for line in message_text.splitlines() or [message_text]:
        cleaned = re.sub(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)", "", line).strip()
        if not cleaned:
            continue
        pieces = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'`(])", cleaned)
        points.extend(piece.strip() for piece in pieces if piece.strip())
    return points

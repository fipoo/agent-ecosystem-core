"""Read Codex-native per-turn token counters from its local session transcript.

Transcript records are an unstable client interface. This reader accepts only
the observed token_usage_record shape, cross-checks response totals against the
turn snapshot, and reports UNMEASURED when it cannot prove a complete match.
It never stores or emits transcript content.
"""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path
from typing import Any, Mapping


MAX_HOOK_INPUT_BYTES = 64 * 1024
MAX_TRANSCRIPT_TAIL_BYTES = 16 * 1024 * 1024
MAX_TOKEN_RECORD_LINE_BYTES = 1024 * 1024
REQUIRED_COUNTERS = ("input_tokens", "output_tokens", "total_tokens")
OPTIONAL_COUNTERS = (
    "cached_input_tokens",
    "cache_write_input_tokens",
    "reasoning_output_tokens",
)


def _unmeasured(reason: str) -> dict[str, Any]:
    return {"status": "UNMEASURED", "reason": reason}


def _counter(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _read_counters(value: object) -> dict[str, int | None] | None:
    if not isinstance(value, Mapping):
        return None
    counters: dict[str, int | None] = {}
    for name in REQUIRED_COUNTERS:
        parsed = _counter(value.get(name))
        if parsed is None:
            return None
        counters[name] = parsed
    if counters["total_tokens"] != counters["input_tokens"] + counters["output_tokens"]:
        return None
    for name in OPTIONAL_COUNTERS:
        if name not in value:
            counters[name] = None
            continue
        parsed = _counter(value.get(name))
        if parsed is None:
            return None
        counters[name] = parsed
    return counters


def _within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _transcript_tail(path: object, codex_home: str | Path | None) -> tuple[bytes | None, str | None]:
    if not isinstance(path, str) or not path or "\x00" in path:
        return None, "TRANSCRIPT_PATH_MISSING"
    transcript = Path(path).expanduser()
    if not transcript.is_absolute():
        return None, "TRANSCRIPT_PATH_NOT_ABSOLUTE"
    home = Path(codex_home or os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    try:
        root = home.resolve(strict=True)
        sessions_root = (root / "sessions").resolve(strict=True)
        resolved = transcript.resolve(strict=True)
        info = transcript.lstat()
    except (OSError, RuntimeError, ValueError):
        return None, "TRANSCRIPT_UNAVAILABLE"
    if not sessions_root.is_dir() or not _within(sessions_root, root):
        return None, "TRANSCRIPT_UNAVAILABLE"
    if stat.S_ISLNK(info.st_mode):
        return None, "TRANSCRIPT_SYMLINK_REFUSED"
    if not stat.S_ISREG(info.st_mode) or not _within(resolved, sessions_root):
        return None, "TRANSCRIPT_OUTSIDE_CODEX_HOME"
    if info.st_size <= 0:
        return None, "TRANSCRIPT_EMPTY"
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(transcript, flags)
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
            os.close(descriptor)
            return None, "TRANSCRIPT_CHANGED_DURING_OPEN"
        with os.fdopen(descriptor, "rb") as stream:
            offset = max(0, info.st_size - MAX_TRANSCRIPT_TAIL_BYTES)
            stream.seek(offset)
            data = stream.read(MAX_TRANSCRIPT_TAIL_BYTES)
            after = os.fstat(stream.fileno())
            if after.st_size != info.st_size or after.st_mtime_ns != info.st_mtime_ns:
                return None, "TRANSCRIPT_CHANGED_DURING_READ"
    except OSError:
        return None, "TRANSCRIPT_READ_FAILED"
    if offset:
        newline = data.find(b"\n")
        if newline < 0:
            return None, "TRANSCRIPT_TAIL_HAS_NO_COMPLETE_RECORD"
        data = data[newline + 1:]
    return data, None


def measure_codex_turn(
    payload: Mapping[str, object], *, codex_home: str | Path | None = None,
) -> dict[str, Any]:
    """Return verified native counters for one Codex Stop event, or UNMEASURED."""
    if not isinstance(payload, Mapping) or payload.get("hook_event_name") != "Stop":
        return _unmeasured("NOT_A_CODEX_STOP_EVENT")
    session_id = payload.get("session_id")
    turn_id = payload.get("turn_id")
    if not isinstance(session_id, str) or not session_id or not isinstance(turn_id, str) or not turn_id:
        return _unmeasured("SESSION_OR_TURN_ID_MISSING")
    transcript, error = _transcript_tail(payload.get("transcript_path"), codex_home)
    if transcript is None:
        return _unmeasured(error or "TRANSCRIPT_UNAVAILABLE")

    response_totals: list[dict[str, int | None]] = []
    response_ids: dict[str, tuple[dict[str, int | None], dict[str, int | None]]] = {}
    final_snapshot: dict[str, int | None] | None = None
    for line in transcript.splitlines():
        if b"token_usage_record" not in line:
            continue
        if len(line) > MAX_TOKEN_RECORD_LINE_BYTES:
            return _unmeasured("TOKEN_RECORD_TOO_LARGE")
        try:
            record = json.loads(line)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return _unmeasured("TOKEN_RECORD_MALFORMED")
        if not isinstance(record, Mapping) or record.get("type") != "token_usage_record":
            continue
        event = record.get("payload")
        if not isinstance(event, Mapping):
            continue
        if event.get("session_id") != session_id or event.get("turn_id") != turn_id:
            continue
        response_id = event.get("response_id")
        counters = _read_counters(event.get("usage"))
        snapshot = _read_counters(event.get("turn_token_usage"))
        if not isinstance(response_id, str) or not response_id or counters is None or snapshot is None:
            return _unmeasured("TOKEN_RECORD_SCHEMA_UNSUPPORTED")
        if response_id in response_ids:
            if response_ids[response_id] != (counters, snapshot):
                return _unmeasured("DUPLICATE_RESPONSE_COUNTER_MISMATCH")
            continue
        response_ids[response_id] = (counters, snapshot)
        response_totals.append(counters)
        final_snapshot = snapshot

    if not response_totals or final_snapshot is None:
        return _unmeasured("NO_MATCHING_NATIVE_TURN_COUNTERS")
    aggregate: dict[str, int | None] = {}
    for name in REQUIRED_COUNTERS:
        aggregate[name] = sum(int(item[name]) for item in response_totals)
        if aggregate[name] != final_snapshot[name]:
            return _unmeasured("RESPONSE_TOTALS_DO_NOT_MATCH_TURN_SNAPSHOT")
    for name in OPTIONAL_COUNTERS:
        values = [item[name] for item in response_totals]
        if any(value is None for value in values) or final_snapshot[name] is None:
            aggregate[name] = None
        else:
            aggregate[name] = sum(int(value) for value in values if value is not None)
            if aggregate[name] != final_snapshot[name]:
                aggregate[name] = None
    return {"status": "MEASURED", "source": "CODEX_NATIVE_TURN_COUNTERS", **aggregate}


def render_usage(result: Mapping[str, object]) -> str:
    if result.get("status") != "MEASURED":
        reason = result.get("reason")
        safe_reason = reason if isinstance(reason, str) else "UNKNOWN_COUNTER_STATE"
        return f"AEC token usage: UNMEASURED ({safe_reason}); no token estimate was substituted."

    def display(name: str) -> str:
        value = result.get(name)
        return f"{value:,}".replace(",", ".") if isinstance(value, int) and not isinstance(value, bool) else "not exposed"

    return (
        "AEC token usage — "
        f"input {display('input_tokens')}; output {display('output_tokens')}; "
        f"cached input {display('cached_input_tokens')}; "
        f"cache-write input {display('cache_write_input_tokens')}; "
        f"reasoning output {display('reasoning_output_tokens')}; "
        f"total {display('total_tokens')} token."
    )


def stop_hook_result(payload: Mapping[str, object], *, codex_home: str | Path | None = None) -> dict[str, str] | None:
    if not isinstance(payload, Mapping) or payload.get("hook_event_name") != "Stop":
        return None
    # Keep this display-only: no additionalContext or continuation decision.
    return {"systemMessage": render_usage(measure_codex_turn(payload, codex_home=codex_home))}


def cli_main(client: str) -> int:
    """Codex command-hook entry point. Always fail open for the completed turn."""
    if client != "codex":
        return 0
    try:
        raw = sys.stdin.buffer.read(MAX_HOOK_INPUT_BYTES + 1)
        if len(raw) > MAX_HOOK_INPUT_BYTES:
            return 0
        payload = json.loads(raw)
        result = stop_hook_result(payload)
    except Exception:
        return 0
    if result:
        print(json.dumps(result, ensure_ascii=False))
    return 0

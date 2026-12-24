"""Bounded, restartable local transcript backfill worker."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

try:
    from .chat_memory import MemoryStore
    from .chat_transcripts import discover_transcripts, parse_transcript, split_request_points
except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
    from chat_memory import MemoryStore
    from chat_transcripts import discover_transcripts, parse_transcript, split_request_points


@dataclass(frozen=True)
class ImportCursor:
    last_path: str | None = None
    scanned: int = 0
    imported: int = 0
    warnings: int = 0

    def encode(self) -> str:
        return json.dumps({"last_path": self.last_path, "scanned": self.scanned,
                           "imported": self.imported, "warnings": self.warnings}, sort_keys=True)

    @classmethod
    def decode(cls, value: str | None) -> "ImportCursor | None":
        if not value:
            return None
        try:
            data = json.loads(value)
            return cls(data.get("last_path"), int(data.get("scanned", 0)),
                       int(data.get("imported", 0)), int(data.get("warnings", 0)))
        except (ValueError, TypeError, json.JSONDecodeError):
            return None


@dataclass(frozen=True)
class ImportProgress:
    cursor: ImportCursor | None
    files_processed: int
    imported_transcripts: int
    imported_points: int
    warnings: int
    complete: bool


def _files(client: str, root: Path):
    if client == "codex":
        return list(discover_transcripts(client, {"CODEX_HOME": str(root)}, root.parent))
    return list(discover_transcripts(client, {"CLAUDE_CONFIG_DIR": str(root)}, root.parent))


def import_batch(store: MemoryStore, client: str, roots: Mapping[str, Path],
                 cursor: ImportCursor | None, batch_size: int) -> ImportProgress:
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    root = roots.get(client)
    if root is None:
        raise ValueError(f"missing transcript root for {client}")
    root = Path(root).expanduser()
    transcript_root = root / ("sessions" if client == "codex" else "projects")
    if not transcript_root.is_dir():
        raise FileNotFoundError(f"{client} transcript root is unavailable")
    all_files = _files(client, root)
    start = 0
    if cursor and cursor.last_path:
        start = next((i + 1 for i, item in enumerate(all_files) if item.path == Path(cursor.last_path)),
                     next((i for i, item in enumerate(all_files) if str(item.path) > cursor.last_path), len(all_files)))
    batch = all_files[start:start + batch_size]
    initial_scanned = cursor.scanned if cursor else 0
    scanned = initial_scanned
    imported = cursor.imported if cursor else 0
    warnings_total = cursor.warnings if cursor else 0
    new_transcripts = new_points = warned = 0
    last_path = cursor.last_path if cursor else None
    failed_read = False
    for item in batch:
        try:
            raw = item.path.read_bytes()
        except OSError:
            warnings_total += 1
            warned += 1
            failed_read = True
            break
        last_path = str(item.path)
        scanned += 1
        try:
            fallback_session_id = "unknown-" + hashlib.sha256(str(item.path).encode()).hexdigest()[:20]
            result = store.archive_transcript(client, None, "", raw, item.source_ref,
                                              fallback_session_id=fallback_session_id)
            session_id = result.session_id or fallback_session_id
            project_root = result.project_root or ""
            messages = result.messages
            warning_count = result.warning_count
            if messages is None:
                parsed = parse_transcript(client, raw)
                messages = tuple(parsed.messages)
                warning_count = len(parsed.warnings)
                session_id = session_id or parsed.session_id or fallback_session_id
                project_root = parsed.project_root or project_root
            if session_id == fallback_session_id:
                warning_count += 1
            warnings_total += warning_count
            warned += warning_count
            if not result.duplicate:
                new_transcripts += 1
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
                    "scope": scope if scope == "project" else "global",
                    "source_text": text,
                    "source_offset": source_offset,
                } for index, point in enumerate(split_request_points(text)))
            if records:
                new_points += store.add_request_points_count(client, session_id, records)
        except (UnicodeError, ValueError):
            warnings_total += 1
            warned += 1
    next_cursor = ImportCursor(last_path, scanned, imported + new_transcripts, warnings_total)
    done = not failed_read and start + len(batch) >= len(all_files)
    store.set_import_state(client, None if done else next_cursor.encode(), scanned,
                           next_cursor.imported, warnings_total, complete=done)
    return ImportProgress(None if done else next_cursor, scanned - initial_scanned, new_transcripts,
                          new_points, warned, done)


def run_import_worker(store: MemoryStore, client: str, roots: Mapping[str, Path], batch_size: int = 25) -> int:
    if not store.is_enabled():
        return 0
    state = store.import_state(client)
    if state and state["complete"]:
        return 0
    cursor = ImportCursor.decode(state["cursor"] if state else None)
    total = 0
    while True:
        if not store.is_enabled():
            break
        progress = import_batch(store, client, roots, cursor, batch_size)
        total += progress.files_processed
        if progress.complete or progress.files_processed == 0:
            break
        cursor = progress.cursor
    return total

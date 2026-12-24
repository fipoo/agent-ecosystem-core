"""One-time, verified conversion from AEC's former SQLite memory store."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import sqlite3
import tempfile
from collections import defaultdict
from pathlib import Path

try:
    from .chat_memory import MemoryStore, _POINT_SUFFIX
except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
    from chat_memory import MemoryStore, _POINT_SUFFIX


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temp_name = tempfile.mkstemp(prefix=".migration-", dir=path.parent)
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def _legacy_tables(connection: sqlite3.Connection) -> set[str]:
    return {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def migrate_legacy_store(root: Path) -> dict[str, int] | None:
    """Convert old records, verify them, then remove the superseded database and raw copies."""
    root = Path(root).expanduser()
    database = root / "memory.sqlite3"
    if not database.exists():
        return None
    if database.is_symlink():
        raise ValueError("legacy chat-memory database is a symlink; original archive was kept")
    legacy_root = root / "transcripts"
    if legacy_root.is_symlink() or (legacy_root.exists() and not legacy_root.is_dir()):
        raise ValueError("legacy transcript path is not a regular directory; original archive was kept")
    connection = None
    store = None
    try:
        connection = sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        tables = _legacy_tables(connection)
        if "transcripts" not in tables or "request_points" not in tables:
            raise ValueError("legacy AEC chat-memory database has an unsupported schema")
        store = MemoryStore(root)
        expected_transcripts = int(connection.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0])
        expected_sessions = int(connection.execute(
            "SELECT COUNT(*) FROM (SELECT DISTINCT client,session_id FROM transcripts)").fetchone()[0])
        expected_points = int(connection.execute("SELECT COUNT(*) FROM request_points").fetchone()[0])
        legacy_sources: dict[Path, str] = {}

        transcript_rows = connection.execute(
            "SELECT client,session_id,project_root,sha256,path,source_ref FROM transcripts ORDER BY client,session_id,created_at"
        )
        for row in transcript_rows:
            source = Path(row["path"])
            try:
                source_path = source.resolve(strict=True)
                source_path.relative_to(legacy_root.resolve(strict=True))
            except (OSError, ValueError):
                raise ValueError("legacy transcript path is outside its archive; original archive was kept") from None
            if source.is_symlink() or not source.is_file():
                raise ValueError("legacy transcript is missing; original archive was kept")
            raw = source.read_bytes()
            if hashlib.sha256(raw).hexdigest() != row["sha256"]:
                raise ValueError("legacy transcript checksum failed; original archive was kept")
            result = store.archive_transcript(row["client"], row["session_id"], row["project_root"], raw,
                                              row["source_ref"])
            if result.sha256 != row["sha256"]:
                raise ValueError("compressed transcript verification failed; original archive was kept")
            legacy_sources[source_path] = row["sha256"]

        sessions = connection.execute(
            "SELECT DISTINCT client,session_id FROM request_points ORDER BY client,session_id"
        ).fetchall()
        has_source_text = "source_text" in {row[1] for row in connection.execute("PRAGMA table_info(request_points)")}
        has_source_offset = "source_offset" in {row[1] for row in connection.execute("PRAGMA table_info(request_points)")}
        for session in sessions:
            client, session_id = session["client"], session["session_id"]
            source_map = {}
            if has_source_text:
                suffix = "#point-"
                ref_expr = f"CASE WHEN instr(message_ref,'{suffix}')>0 THEN substr(message_ref,1,instr(message_ref,'{suffix}')-1) ELSE message_ref END"
                offset_expr = "p.source_offset" if has_source_offset else "NULL"
                sources = connection.execute(
                    f"SELECT p.message_ref,p.source_text,{offset_expr} AS source_offset "
                    f"FROM request_points p WHERE p.client=? AND p.session_id=? AND p.source_text!='' "
                    f"AND p.rowid IN (SELECT MIN(rowid) FROM request_points "
                    f"WHERE client=? AND session_id=? AND source_text!='' GROUP BY {ref_expr}) ORDER BY p.rowid",
                    (client, session_id, client, session_id))
                source_map = {_POINT_SUFFIX.sub("", row["message_ref"]): {"source_text": row["source_text"],
                                                   "source_offset": row["source_offset"]} for row in sources}
            offset_expr = "source_offset" if has_source_offset else "NULL"
            point_rows = connection.execute(
                f"SELECT memory_id,client,session_id,message_ref,text,created_at,project_root,scope,status,"
                f"replacement_id,supersession_reason,{offset_expr} AS source_offset "
                "FROM request_points WHERE client=? AND session_id=? ORDER BY rowid", (client, session_id))
            records = []
            for row in point_rows:
                source_ref = _POINT_SUFFIX.sub("", row["message_ref"])
                source = source_map.get(source_ref, {})
                records.append({
                    "memory_id": row["memory_id"], "message_ref": row["message_ref"], "text": row["text"],
                    "created_at": row["created_at"], "project_root": row["project_root"],
                    "scope": row["scope"], "status": row["status"],
                    "replacement_id": row["replacement_id"], "supersession_reason": row["supersession_reason"],
                    "source_text": source.get("source_text", row["text"]),
                    "source_offset": source.get("source_offset", row["source_offset"]),
                })
            store.add_request_points(client, session_id, records)

        state = store._read_state()
        if "memory_settings" in tables:
            enabled = connection.execute("SELECT value FROM memory_settings WHERE name='enabled'").fetchone()
            if enabled:
                state["enabled"] = enabled[0] == "true"
        if "import_state" in tables:
            for row in connection.execute("SELECT * FROM import_state"):
                state["import_state"][row["client"]] = {
                    "cursor": row["cursor"], "scanned": row["scanned"], "imported": row["imported"],
                    "warnings": row["warnings"], "complete": bool(row["complete"]),
                    "updated_at": row["updated_at"],
                }
        if "client_observations" in tables:
            state["client_observations"] = {row["client"]: row["last_seen"]
                                             for row in connection.execute("SELECT client,last_seen FROM client_observations")}
        if "active_prompts" in tables:
            state["active_prompts"] = {
                f"{row['client']}:{row['session_id']}": {"prompt": row["prompt"],
                    "project_root": row["project_root"], "updated_at": row["updated_at"]}
                for row in connection.execute("SELECT * FROM active_prompts")
            }
        if "memory_warnings" in tables:
            state["warning_counts"] = {row["client"]: row["count"] for row in connection.execute(
                "SELECT client,COUNT(*) AS count FROM memory_warnings GROUP BY client")}
        store._mutate_state(lambda current: current.update(state))

        actual_transcripts = store.transcript_count()
        actual_points = store.point_count()
        expected_session_count = expected_sessions if store.format_version == 2 else expected_transcripts
        if actual_transcripts != expected_session_count or actual_points != expected_points:
            raise ValueError("converted chat-memory session or point counts differ; original archive was kept")
        if store.format_version == 2:
            try:
                from .chat_archive import compact_transcript
            except ImportError:
                from chat_archive import compact_transcript
            for row in connection.execute(
                    "SELECT client,session_id,sha256,path,source_ref FROM transcripts ORDER BY client,session_id,created_at"):
                source = Path(row["path"])
                raw = source.read_bytes()
                if hashlib.sha256(raw).hexdigest() != row["sha256"]:
                    raise ValueError("legacy transcript changed before verification; original archive was kept")
                extracted = compact_transcript(row["client"], raw, row["source_ref"], root / "images")
                directory = store._session_dir(row["client"], row["session_id"])
                manifest = store._read_manifest(directory)
                chat_path = directory / "chat.jsonl.gz"
                report_path = directory / "report.json.gz"
                if (not chat_path.is_file() or hashlib.sha256(chat_path.read_bytes()).hexdigest() !=
                        (manifest.get("chat_archive") or {}).get("sha256")):
                    raise ValueError("converted compact chat checksum failed; original archive was kept")
                if (not report_path.is_file() or hashlib.sha256(report_path.read_bytes()).hexdigest() !=
                        (manifest.get("report_archive") or {}).get("sha256")):
                    raise ValueError("converted handling report checksum failed; original archive was kept")
                stored_keys = {store._compact_message_key(message) for message in store._read_compact_messages(directory)}
                if any(store._compact_message_key(message) not in stored_keys for message in extracted["messages"]):
                    raise ValueError("converted chat messages differ; original archive was kept")
        else:
            for directory in store._session_directories():
                manifest = store._read_manifest(directory)
                for transcript in manifest.get("transcripts", []):
                    compressed = root / transcript["path"]
                    digest = hashlib.sha256()
                    with gzip.open(compressed, "rb") as stream:
                        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                            digest.update(chunk)
                    if digest.hexdigest() != transcript["sha256"]:
                        raise ValueError("converted transcript checksum differs; original archive was kept")

        store.close()
        store = None
        connection.close()
        connection = None
        legacy_bytes_removed = 0
        for suffix in ("", "-wal", "-shm"):
            legacy_file = Path(f"{database}{suffix}")
            try:
                size = legacy_file.stat().st_size
                legacy_file.unlink()
                legacy_bytes_removed += size
            except FileNotFoundError:
                pass
        for source, expected_digest in legacy_sources.items():
            try:
                if source.is_symlink() or not source.is_file():
                    continue
                digest = hashlib.sha256()
                size = 0
                with source.open("rb") as stream:
                    while chunk := stream.read(1024 * 1024):
                        size += len(chunk)
                        digest.update(chunk)
                if digest.hexdigest() != expected_digest:
                    continue
                source.unlink()
                legacy_bytes_removed += size
            except FileNotFoundError:
                pass
        if legacy_root.is_dir() and not legacy_root.is_symlink():
            directories = sorted((path for path in legacy_root.rglob("*")
                                  if path.is_dir() and not path.is_symlink()),
                                 key=lambda path: len(path.parts), reverse=True)
            for directory in directories + [legacy_root]:
                try:
                    directory.rmdir()
                except OSError:
                    pass
        legacy_files_remaining = (sum(1 for path in legacy_root.rglob("*") if path.is_file())
                                  if legacy_root.is_dir() and not legacy_root.is_symlink() else 0)
        usage_store = MemoryStore(root)
        usage = usage_store.storage_usage()
        _write_json(root / "migration.json", {
            "schema_version": 1, "from": "sqlite+raw-transcript", "to": "jsonl+compact-gzip",
            "transcripts": expected_transcripts, "sessions": actual_transcripts, "request_points": actual_points,
            "legacy_bytes_removed": legacy_bytes_removed, "legacy_files_remaining": legacy_files_remaining, **usage,
        })
        usage_store.close()
        usage = MemoryStore(root).storage_usage()
        return {"transcripts": expected_transcripts, "sessions": actual_transcripts, "request_points": actual_points,
                **usage, "legacy_bytes_removed": legacy_bytes_removed,
                "legacy_files_remaining": legacy_files_remaining}
    except sqlite3.Error as exc:
        raise ValueError(f"legacy chat-memory conversion failed safely: {exc}") from None
    finally:
        if store is not None:
            store.close()
        if connection is not None:
            connection.close()

"""Verified, transactional migration from raw gzip logs to compact chat archives."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

try:
    from .chat_memory import MemoryStore, _atomic_write, _private_dir, _verified_gzip_digest, _write_json
    from .file_locks import file_lock
except ImportError:
    from chat_memory import MemoryStore, _atomic_write, _private_dir, _verified_gzip_digest, _write_json
    from file_locks import file_lock


def _legacy_sources(store: MemoryStore) -> list[dict]:
    rows = []
    root = store.root.resolve()
    for directory in store._session_directories():
        manifest = store._read_manifest(directory)
        if manifest.get("schema_version") != 1:
            continue
        client, session_id = manifest.get("client"), manifest.get("session_id")
        for item in manifest.get("transcripts", []):
            rel = item.get("path")
            digest = item.get("sha256")
            if not isinstance(rel, str) or not isinstance(digest, str) or len(digest) != 64:
                raise ValueError("legacy transcript manifest contains an invalid path or digest")
            path = store.root / rel
            if path.is_symlink() or not path.is_file():
                raise ValueError("legacy transcript archive is missing or unsafe")
            try:
                path.resolve().relative_to(root)
            except ValueError as exc:
                raise ValueError("legacy transcript archive escapes the memory directory") from exc
            if not _verified_gzip_digest(path, digest):
                raise ValueError("legacy transcript archive checksum verification failed")
            rows.append({"directory": directory, "client": client, "session_id": session_id,
                         "project_root": manifest.get("project_root") or "", "source_ref": item.get("source_ref"),
                         "digest": digest, "path": path, "raw_bytes": path.stat().st_size})
    return rows


def _brute_search(store: MemoryStore, query: str, project_root: str | None) -> list[str]:
    try:
        from .chat_memory import _query_terms, _WORD
    except ImportError:
        from chat_memory import _query_terms, _WORD
    terms = _query_terms(query)
    if not terms:
        return []
    found = []
    for directory in store._session_directories():
        manifest = store._read_manifest(directory)
        if project_root is not None and manifest.get("project_root") != project_root and not manifest.get("has_global"):
            continue
        for row in store._read_session_points(directory).values():
            if row.get("status") != "active":
                continue
            if project_root is not None:
                if row.get("scope") == "global":
                    pass
                elif row.get("project_root") != project_root:
                    continue
            words = {term.casefold() for term in _WORD.findall(row.get("text", ""))}
            if terms <= words:
                found.append(row.get("memory_id"))
    return sorted(found)


def _stage_size(root: Path) -> int:
    total = 0
    for path in root.rglob("*"):
        if path.is_file() and not path.is_symlink():
            total += path.stat().st_size
    return total


def _candidate_payload_bytes(stage: MemoryStore) -> tuple[int, int]:
    archive_bytes = index_bytes = 0
    for directory in stage._session_directories():
        for name in ("chat.jsonl.gz", "report.json.gz"):
            path = directory / name
            if path.is_file() and not path.is_symlink():
                archive_bytes += path.stat().st_size
        index_path = directory / "search.json.gz"
        if index_path.is_file() and not index_path.is_symlink():
            index_bytes += index_path.stat().st_size
    image_root = stage.root / "images"
    if image_root.is_dir():
        archive_bytes += sum(path.stat().st_size for path in image_root.iterdir()
                             if path.is_file() and not path.is_symlink())
    return archive_bytes, index_bytes


def _verify_stage(stage: MemoryStore, source_rows: list[dict]) -> dict:
    expected_by_session: dict[tuple[str, str], int] = {}
    for row in source_rows:
        key = (str(row["client"]), str(row["session_id"]))
        expected_by_session[key] = expected_by_session.get(key, 0) + 1
    seen_sources = 0
    messages = users = assistants = image_refs = unique_images = recovered = 0
    image_digests = set()
    for directory in stage._session_directories():
        manifest = stage._read_manifest(directory)
        if manifest.get("schema_version") != 2:
            raise ValueError("staged session did not use compact schema version 2")
        archive_path = directory / "chat.jsonl.gz"
        report_path = directory / "report.json.gz"
        archive_record = manifest.get("chat_archive") or {}
        report_record = manifest.get("report_archive") or {}
        archive_bytes = archive_path.read_bytes()
        report_bytes = report_path.read_bytes()
        if hashlib.sha256(archive_bytes).hexdigest() != archive_record.get("sha256"):
            raise ValueError("staged chat archive checksum verification failed")
        if hashlib.sha256(report_bytes).hexdigest() != report_record.get("sha256"):
            raise ValueError("staged session report checksum verification failed")
        with gzip.open(report_path, "rb") as stream:
            report = json.loads(stream.read())
        rows = stage._read_compact_messages(directory)
        if len(rows) != archive_record.get("message_count") or len(rows) != report.get("message_count"):
            raise ValueError("staged chat message count does not match its manifest and report")
        if len(report.get("sources", [])) != len(manifest.get("sources", [])):
            raise ValueError("staged source report count does not match the source manifest")
        seen_sources += len(manifest.get("sources", []))
        recovered += int(report.get("recovered_compaction_user_messages", 0))
        source_refs_by_message: dict[str, set[str]] = {}
        for row in rows:
            source_refs_by_message.setdefault(stage._compact_message_key(row), set()).update(row.get("source_refs", []))
        messages += len(rows)
        users += sum(row.get("role") == "user" for row in rows)
        assistants += sum(row.get("role") == "assistant" for row in rows)
        for source in manifest.get("sources", []):
            for message_key in source.get("message_keys", []):
                if source.get("source_key") not in source_refs_by_message.get(message_key, set()):
                    raise ValueError("a source message is missing from the staged session archive")
        for row in rows:
            for attachment in row.get("attachments", []):
                rel = attachment.get("path")
                image_path = stage.root / str(rel)
                if image_path.is_symlink() or not image_path.is_file():
                    raise ValueError("staged chat archive refers to a missing image")
                data = gzip.decompress(image_path.read_bytes()) if image_path.suffix == ".gz" else image_path.read_bytes()
                if hashlib.sha256(data).hexdigest() != attachment.get("sha256") or len(data) != attachment.get("size"):
                    raise ValueError("staged image failed its content hash or size check")
                image_refs += 1
                image_digests.add(attachment["sha256"])
    unique_images = len(image_digests)
    if seen_sources > len(source_rows):
        raise ValueError("staged archive source count exceeds the verified source list")
    for key, count in expected_by_session.items():
        directory = stage._session_dir(*key)
        manifest = stage._read_manifest(directory)
        if len(manifest.get("sources", [])) < 1 or count < 1:
            raise ValueError("staged session source mapping is incomplete")
    return {"sessions": sum(1 for _ in stage._session_directories()), "sources": seen_sources,
            "messages": messages, "user_messages": users, "assistant_messages": assistants,
            "image_references": image_refs, "unique_images": unique_images,
            "recovered_compaction_user_messages": recovered}


def compact_memory_store(store: MemoryStore, *, dry_run: bool = False) -> dict:
    """Convert verified raw transcript copies and points to compact format.

    The caller must hold the import-worker lock. The format lock serializes
    transcript capture while the candidate is prepared and committed.
    """
    store.root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with file_lock(store.locks_root / "format.lock"):
        sources = _legacy_sources(store)
        old_format = store.format_path.read_bytes() if store.format_path.exists() else b""
        old_format_value = json.loads(old_format) if old_format else {"schema_version": 1}
        raw_bytes = sum(row["raw_bytes"] for row in sources)
        baseline_usage = store.storage_usage()
        if int(old_format_value.get("schema_version", 1)) == 2 and not sources:
            return {"status": "ALREADY_COMPACTED", "sessions": store.transcript_count(),
                    "legacy_archives": 0, "compressed_raw_bytes": 0,
                    "archive_bytes": baseline_usage["transcript_bytes"],
                    "index_bytes": baseline_usage["index_bytes"],
                    "total_bytes": baseline_usage["total_bytes"]}
        stage_root = Path(tempfile.mkdtemp(prefix=".aec-chat-compact-", dir=store.root))
        if os.name == "posix":
            stage_root.chmod(0o700)
        stage = None
        backups: dict[Path, bytes] = {}
        copied_files: list[Path] = []
        old_image_files: set[Path] = set()
        committed_manifests: list[Path] = []
        committed = False
        try:
            stage = MemoryStore(stage_root / "store")
            for row in sources:
                with gzip.open(row["path"], "rb") as stream:
                    raw = stream.read()
                if hashlib.sha256(raw).hexdigest() != row["digest"]:
                    raise ValueError("source transcript changed while compaction was being prepared")
                stage.archive_transcript(str(row["client"]), str(row["session_id"]),
                                         str(row["project_root"]), raw, row.get("source_ref"))
            verification = _verify_stage(stage, sources)
            # Build isolated per-session index candidates using live point rows.
            # Sparse placeholder files carry the exact indexed file size without
            # copying any existing point data into the staging area.
            for live_dir in list(store._session_directories()):
                live_manifest = store._read_manifest(live_dir)
                client, session_id = str(live_manifest["client"]), str(live_manifest["session_id"])
                candidate_dir = stage._session_dir(client, session_id)
                _private_dir(candidate_dir)
                if not stage._manifest_path(candidate_dir).exists():
                    _write_json(stage._manifest_path(candidate_dir), {
                        "schema_version": 2, "client": client, "session_id": session_id,
                        "project_root": live_manifest.get("project_root"),
                        "has_global": live_manifest.get("has_global", False),
                        "sources": [], "transcripts": [], "created_at": live_manifest.get("created_at")})
                live_points = live_dir / "points.jsonl"
                staged_points = candidate_dir / "points.jsonl"
                if live_points.is_file():
                    os.link(live_points, staged_points)
                stage._write_search_index(candidate_dir, store._read_session_points(live_dir))
            candidate_archive_bytes, candidate_index_bytes = _candidate_payload_bytes(stage)
            stage_bytes = candidate_archive_bytes + candidate_index_bytes
            if dry_run:
                expected_total = max(0, baseline_usage["total_bytes"] - raw_bytes +
                                     candidate_archive_bytes + candidate_index_bytes)
                reduction = ((baseline_usage["total_bytes"] - expected_total) / baseline_usage["total_bytes"] * 100
                             if baseline_usage["total_bytes"] else 0.0)
                return {"status": "DRY_RUN", **verification,
                        "legacy_archives": len(sources), "compressed_raw_bytes": raw_bytes,
                        "candidate_archive_bytes": candidate_archive_bytes,
                        "candidate_search_index_bytes": candidate_index_bytes,
                        "candidate_total_bytes": expected_total,
                        "estimated_reduction_percent": round(reduction, 1),
                        "storage_format": old_format_value.get("schema_version")}

            # Snapshot query results before changing the manifests.
            queries = ("AEC chat memory", "local project", "user history", "Codex session")
            before = {query: _brute_search(store, query, None) for query in queries}
            stage_session_dirs = list(stage._session_directories())
            staged_sessions = set()
            for staged_dir in stage_session_dirs:
                candidate = stage._read_manifest(staged_dir)
                if not candidate.get("chat_archive"):
                    continue
                client, session_id = str(candidate["client"]), str(candidate["session_id"])
                staged_sessions.add((client, session_id))
                live_dir = store._session_dir(client, session_id)
                _private_dir(live_dir)
                manifest_path = store._manifest_path(live_dir)
                with file_lock(store._session_lock(client, session_id)):
                    current = store._read_manifest(live_dir, client, session_id)
                    backups[manifest_path] = manifest_path.read_bytes() if manifest_path.exists() else b""
                    candidate["project_root"] = current.get("project_root") or candidate.get("project_root")
                    candidate["has_global"] = bool(current.get("has_global"))
                    candidate["created_at"] = current.get("created_at") or candidate.get("created_at")
                    for filename in ("chat.jsonl.gz", "report.json.gz"):
                        src = staged_dir / filename
                        dst = live_dir / filename
                        old_image_files.add(dst)
                        _atomic_write(dst, src.read_bytes())
                        copied_files.append(dst)
                    _write_json(manifest_path, candidate)
                    committed_manifests.append(manifest_path)

            # Point-only v1 sessions also move to the new manifest schema.
            for live_dir in list(store._session_directories()):
                current = store._read_manifest(live_dir)
                if current.get("schema_version") != 1:
                    continue
                key = (str(current.get("client") or ""), str(current.get("session_id") or ""))
                if key in staged_sessions:
                    continue
                path = store._manifest_path(live_dir)
                with file_lock(store._session_lock(*key)):
                    backups[path] = path.read_bytes()
                    current.update({"schema_version": 2, "sources": [], "chat_archive": None,
                                    "report_archive": None, "transcripts": []})
                    _write_json(path, current)
                    committed_manifests.append(path)

            image_root = stage.root / "images"
            live_image_root = store.root / "images"
            if image_root.is_dir():
                for src in image_root.iterdir():
                    if src.is_symlink() or not src.is_file():
                        raise ValueError("staged image directory contains an unsafe entry")
                    dst = live_image_root / src.name
                    if dst.exists():
                        data = gzip.decompress(dst.read_bytes()) if dst.suffix == ".gz" else dst.read_bytes()
                        digest = hashlib.sha256(data).hexdigest()
                        if digest != src.name.split(".", 1)[0]:
                            raise ValueError("existing AEC image blob conflicts with the staged image")
                    else:
                        _atomic_write(dst, src.read_bytes())
                        copied_files.append(dst)

            # Commit the format marker only after every candidate manifest and
            # image has been installed and verified.
            format_value = {"schema_version": 2, "storage": "jsonl+compact-gzip"}
            _write_json(store.format_path, format_value)
            store.format_version = 2
            for directory in store._session_directories():
                manifest = store._read_manifest(directory)
                if manifest.get("schema_version") == 2:
                    with file_lock(store._session_lock(
                            str(manifest["client"]), str(manifest["session_id"]))):
                        store._write_search_index(directory)
            after = {query: sorted(hit.memory_id for hit in store.search_all(query)) for query in queries}
            if before != after:
                raise ValueError("search result parity check failed during compact archive migration")
            committed = True

            deleted_raw = 0
            remaining_raw = 0
            for row in sources:
                try:
                    row["path"].unlink()
                    deleted_raw += 1
                except FileNotFoundError:
                    pass
                except OSError:
                    remaining_raw += 1
            # Remove empty legacy session folders only when they contain no live points or compact files.
            for directory in {row["directory"] for row in sources}:
                for path in directory.glob("*.transcript.gz"):
                    if path.exists():
                        try:
                            path.unlink()
                            deleted_raw += 1
                        except OSError:
                            remaining_raw += 1
            try:
                orphan_images_removed = store.prune_unreferenced_images()
            except OSError:
                orphan_images_removed = None
            return {"status": "COMPACTED", **verification,
                    "compressed_raw_bytes_removed": raw_bytes, "raw_archives_removed": deleted_raw,
                    "raw_archives_remaining": remaining_raw, "orphan_images_removed": orphan_images_removed,
                    "compact_candidate_bytes": stage_bytes,
                    "archive_bytes": store.storage_usage()["transcript_bytes"],
                    "index_bytes": store.storage_usage()["index_bytes"],
                    "total_bytes": store.storage_usage()["total_bytes"]}
        except BaseException:
            if committed:
                raise
            # Restore the original format and all session manifests. New candidate
            # blobs are removed only after references are rolled back.
            for path in reversed(committed_manifests):
                previous = backups.get(path, b"")
                if previous:
                    _atomic_write(path, previous)
                else:
                    path.unlink(missing_ok=True)
            if old_format:
                _atomic_write(store.format_path, old_format)
                store.format_version = int(old_format_value.get("schema_version", 1))
            for path in copied_files:
                path.unlink(missing_ok=True)
            raise
        finally:
            if stage is not None:
                stage.close()
            shutil.rmtree(stage_root, ignore_errors=True)

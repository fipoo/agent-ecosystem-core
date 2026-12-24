"""Local JSONL chat memory with compact, compressed conversation archives."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import secrets
import shutil
import tempfile
import time
import zlib
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Iterable, Mapping

try:
    from .file_locks import file_lock
except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
    from file_locks import file_lock


_MEMORY_ID = re.compile(r"^mem_[a-f0-9]{32}$")
_POINT_SUFFIX = re.compile(r"#point-\d+$")
_WORD = re.compile(r"[\w'-]+", re.UNICODE)
_QUERY_STOPWORDS = {"a", "an", "and", "are", "as", "at", "be", "can", "do", "for", "from", "in",
                    "is", "it", "me", "my", "of", "on", "or", "please", "should", "the", "this",
                    "to", "we", "with", "you"}
_RELEVANCE_STOPWORDS = _QUERY_STOPWORDS | {
    "because", "but", "did", "does", "have", "how", "if", "then", "when", "where", "which", "who",
    "why", "will", "would", "your",
    "ada", "agar", "akan", "aku", "anda", "apa", "atau", "bagaimana", "bisa", "buat", "dan",
    "dari", "dengan", "di", "ini", "itu", "jadi", "juga", "ke", "karena", "kamu", "kok",
    "mau", "mengapa", "oleh", "pada", "saat", "saya", "sebagai", "serta", "supaya", "tidak",
    "untuk", "yang", "ya", "gua", "gue", "lu", "tolong", "project", "projects", "user", "users",
    "task", "tasks", "problem", "problems", "result", "results", "goal", "goals", "work",
    "proyek", "masalah", "tujuan", "hasil", "pengguna",
}


def _query_terms(query: str, stopwords: set[str] = _QUERY_STOPWORDS) -> set[str]:
    return {term.casefold() for term in _WORD.findall(query)
            if len(term) > 1 and term.casefold() not in stopwords}


def memory_root(env: Mapping[str, str], home: Path, platform_name: str) -> Path:
    override = env.get("AEC_MEMORY_HOME")
    if override:
        configured = Path(override).expanduser()
        system = platform_name.lower()
        is_absolute = configured.is_absolute() or (system.startswith("win") and PureWindowsPath(override).is_absolute())
        if not is_absolute:
            raise ValueError("AEC_MEMORY_HOME must be an absolute path")
        return configured
    system = platform_name.lower()
    if system.startswith("win"):
        base = env.get("LOCALAPPDATA")
        return Path(base) / "AEC" / "chat-memory" if base else home / "AppData" / "Local" / "AEC" / "chat-memory"
    if system in {"darwin", "mac", "macos"}:
        return home / "Library" / "Application Support" / "AEC" / "chat-memory"
    base = env.get("XDG_DATA_HOME")
    return Path(base) / "aec" / "chat-memory" if base else home / ".local" / "share" / "aec" / "chat-memory"


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "posix":
        path.chmod(0o700)


def _atomic_write(path: Path, data: bytes) -> None:
    _private_dir(path.parent)
    fd, temp_name = tempfile.mkstemp(prefix=".aec-write-", dir=path.parent)
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def _write_json(path: Path, value: object) -> None:
    _atomic_write(path, (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"))


def _encode_row(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _complete_rows(path: Path, offset: int = 0) -> tuple[list[dict], int]:
    if not path.exists():
        return [], 0
    size = path.stat().st_size
    if size < offset:
        offset = 0
    with path.open("rb") as stream:
        stream.seek(offset)
        raw = stream.read()
    end = raw.rfind(b"\n") + 1
    if not end:
        return [], offset
    rows = []
    for line in raw[:end].splitlines():
        if line:
            value = json.loads(line)
            if isinstance(value, dict):
                rows.append(value)
    return rows, offset + end


def _append_rows(path: Path, rows: Iterable[dict]) -> int:
    encoded = b"".join(_encode_row(row) for row in rows)
    if not encoded:
        return path.stat().st_size if path.exists() else 0
    _private_dir(path.parent)
    if path.is_symlink():
        raise OSError("chat-memory record file cannot be a symlink")
    if path.exists() and path.stat().st_size:
        with path.open("r+b") as stream:
            stream.seek(-1, os.SEEK_END)
            if stream.read(1) != b"\n":
                stream.seek(0, os.SEEK_END)
                size = stream.tell()
                block = 8192
                last_newline = -1
                while size and last_newline < 0:
                    start = max(0, size - block)
                    stream.seek(start)
                    chunk = stream.read(size - start)
                    found = chunk.rfind(b"\n")
                    if found >= 0:
                        last_newline = start + found + 1
                    else:
                        size = start
                stream.truncate(max(last_newline, 0))
    flags = os.O_CREAT | os.O_APPEND | os.O_WRONLY | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(descriptor, 0o600)
        stream = os.fdopen(descriptor, "ab")
    except BaseException:
        os.close(descriptor)
        raise
    with stream:
        stream.write(encoded)
        stream.flush()
        os.fsync(stream.fileno())
    return path.stat().st_size


def _verified_gzip_digest(path: Path, expected_digest: str, expected_size: int | None = None) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    digest = hashlib.sha256()
    size = 0
    try:
        with gzip.open(path, "rb") as stream:
            while chunk := stream.read(1024 * 1024):
                size += len(chunk)
                digest.update(chunk)
    except (OSError, EOFError, zlib.error):
        return False
    return digest.hexdigest() == expected_digest and (expected_size is None or size == expected_size)


def _verified_strict_prefix(path: Path, expected_digest: str, newer_raw: bytes) -> bool:
    """Return true only when a valid gzip archive is a strict byte-prefix of newer_raw."""
    if path.is_symlink() or not path.is_file() or not newer_raw:
        return False
    digest = hashlib.sha256()
    offset = 0
    try:
        with gzip.open(path, "rb") as stream:
            while chunk := stream.read(64 * 1024):
                end = offset + len(chunk)
                if end >= len(newer_raw) or chunk != newer_raw[offset:end]:
                    return False
                digest.update(chunk)
                offset = end
    except (OSError, EOFError, zlib.error):
        return False
    return offset < len(newer_raw) and digest.hexdigest() == expected_digest


def _source_ref(message_ref: str) -> str:
    return _POINT_SUFFIX.sub("", message_ref)


@dataclass(frozen=True)
class ArchiveResult:
    path: Path
    sha256: str
    duplicate: bool
    messages: tuple[dict, ...] | None = None
    warning_count: int = 0
    session_id: str | None = None
    project_root: str | None = None


@dataclass(frozen=True)
class MemoryHit:
    memory_id: str
    client: str
    session_id: str
    message_ref: str
    text: str
    created_at: str
    project_root: str | None
    scope: str
    status: str


@dataclass(frozen=True)
class MemorySource:
    memory_id: str
    client: str
    session_id: str
    message_ref: str
    text: str
    created_at: str
    project_root: str | None
    scope: str
    status: str
    source_text: str
    source_offset: int | None


@dataclass(frozen=True)
class Transcript:
    client: str
    session_id: str
    project_root: str
    path: Path
    sha256: str
    source_ref: str | None


class MemoryStore:
    """Private JSONL session records and gzip-compressed original transcripts."""

    def __init__(self, root: Path):
        self.root = Path(root).expanduser()
        _private_dir(self.root)
        self.sessions_root = self.root / "sessions"
        self.locks_root = self.root / ".locks"
        _private_dir(self.sessions_root)
        _private_dir(self.locks_root)
        self.state_path = self.root / "state.json"
        self.format_path = self.root / "format.json"
        self._session_cache: dict[Path, dict] = {}
        with file_lock(self.locks_root / "state.lock"):
            if not self.state_path.exists():
                _write_json(self.state_path, self._empty_state())
            if not self.format_path.exists():
                _write_json(self.format_path, {"schema_version": 2, "storage": "jsonl+compact-gzip"})
            format_value = json.loads(self.format_path.read_text(encoding="utf-8"))
            if not isinstance(format_value, dict) or format_value.get("schema_version") not in {1, 2}:
                raise ValueError("unsupported AEC chat-memory storage format")
            self.format_version = int(format_value["schema_version"])

    @staticmethod
    def _empty_state() -> dict:
        return {"schema_version": 1, "enabled": True, "import_state": {}, "client_observations": {},
                "active_prompts": {}, "warning_counts": {}}

    def _session_key(self, client: str, session_id: str) -> str:
        raw = f"{client}\0{session_id}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def _session_dir(self, client: str, session_id: str) -> Path:
        key = self._session_key(client, session_id)
        return self.sessions_root / key[:2] / key[2:]

    def _session_lock(self, client: str, session_id: str) -> Path:
        return self.locks_root / f"session-{self._session_key(client, session_id)}.lock"

    def _manifest_path(self, directory: Path) -> Path:
        return directory / "session.json"

    def _read_manifest(self, directory: Path, client: str | None = None, session_id: str | None = None) -> dict:
        path = self._manifest_path(directory)
        if path.exists():
            value = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(value, dict) or value.get("schema_version") not in {1, 2}:
                raise ValueError("unsupported AEC chat-memory session manifest")
            return value
        return {"schema_version": self.format_version, "client": client, "session_id": session_id,
                "project_root": None, "has_global": False, "transcripts": [], "sources": [],
                "created_at": _now()}

    def _read_state(self) -> dict:
        if not self.state_path.exists():
            return self._empty_state()
        value = json.loads(self.state_path.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or value.get("schema_version") != 1:
            raise ValueError("unsupported AEC chat-memory state file")
        state = self._empty_state()
        state.update(value)
        return state

    def _mutate_state(self, callback):
        with file_lock(self.locks_root / "state.lock"):
            state = self._read_state()
            result = callback(state)
            _write_json(self.state_path, state)
            return result

    @staticmethod
    def _apply_point_row(cache: dict, row: dict) -> None:
        if row.get("record_type") == "update":
            point = cache["points"].get(row.get("memory_id"))
            if point:
                point.update(row.get("changes", {}))
            return
        if row.get("record_type") != "point":
            return
        point = row.get("point")
        if not isinstance(point, dict) or not isinstance(point.get("memory_id"), str):
            return
        cache["points"][point["memory_id"]] = point
        cache["identities"][(point.get("client"), point.get("session_id"), point.get("message_ref"), point.get("text"))] = point["memory_id"]

    def _load_session_cache(self, directory: Path) -> dict:
        cache = self._session_cache.get(directory)
        if cache is None:
            cache = {"points": {}, "identities": {}, "sources": {}, "points_offset": 0, "sources_offset": 0}
            self._session_cache[directory] = cache
        points_path = directory / "points.jsonl"
        sources_path = directory / "sources.jsonl"
        point_rows, cache["points_offset"] = _complete_rows(points_path, cache["points_offset"])
        source_rows, cache["sources_offset"] = _complete_rows(sources_path, cache["sources_offset"])
        for row in point_rows:
            self._apply_point_row(cache, row)
        for row in source_rows:
            if isinstance(row.get("message_ref"), str) and isinstance(row.get("source_text"), str):
                cache["sources"].setdefault(row["message_ref"], {
                    "source_text": row["source_text"], "source_offset": row.get("source_offset")})
        return cache

    def _read_session_points(self, directory: Path) -> dict[str, dict]:
        cache = {"points": {}, "identities": {}, "sources": {}, "points_offset": 0, "sources_offset": 0}
        rows, _ = _complete_rows(directory / "points.jsonl")
        for row in rows:
            self._apply_point_row(cache, row)
        return cache["points"]

    def _write_search_index(self, directory: Path, points: Mapping[str, dict] | None = None) -> None:
        points_path = directory / "points.jsonl"
        size = points_path.stat().st_size if points_path.exists() else 0
        current = dict(points) if points is not None else self._read_session_points(directory)
        base_points: dict[str, dict] = {}
        locations: dict[str, list[int]] = {}
        if points_path.is_file():
            offset = 0
            with points_path.open("rb") as stream:
                while line := stream.readline():
                    end = offset + len(line)
                    if line.endswith(b"\n"):
                        try:
                            record = json.loads(line)
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            record = None
                        if isinstance(record, dict) and record.get("record_type") == "point":
                            base = record.get("point")
                            if isinstance(base, dict) and isinstance(base.get("memory_id"), str):
                                memory_id = base["memory_id"]
                                base_points[memory_id] = base
                                locations[memory_id] = [offset, len(line)]
                    offset = end
        tail_hash = hashlib.sha256()
        if points_path.is_file():
            with points_path.open("rb") as stream:
                if size > 4096:
                    stream.seek(-4096, os.SEEK_END)
                tail_hash.update(stream.read())
        ordered_ids = [memory_id for memory_id in sorted(current) if memory_id in locations]
        document_numbers = {memory_id: index for index, memory_id in enumerate(ordered_ids)}
        indexed_locations = [locations[memory_id] for memory_id in ordered_ids]
        postings: dict[str, list[int]] = {}
        overrides = {}
        for memory_id in ordered_ids:
            row = current[memory_id]
            document_number = document_numbers[memory_id]
            for term in {word.casefold() for word in _WORD.findall(str(row.get("text", "")))}:
                postings.setdefault(term, []).append(document_number)
            base = base_points.get(memory_id, {})
            changes = {}
            for key in ("status", "scope", "project_root", "replacement_id", "supersession_reason"):
                if row.get(key) != base.get(key):
                    changes[key] = row.get(key)
            if changes:
                overrides[str(document_number)] = changes
        value = {"schema_version": 3, "points_size": size, "points_tail_sha256": tail_hash.hexdigest(),
                 "locations": indexed_locations, "overrides": overrides,
                 "postings": {term: sorted(ids) for term, ids in sorted(postings.items())}}
        _atomic_write(directory / "search.json.gz", gzip.compress(_encode_row(value), compresslevel=6, mtime=0))

    def _read_search_index(self, directory: Path) -> dict:
        points_path = directory / "points.jsonl"
        points_size = points_path.stat().st_size if points_path.exists() else 0
        tail_hash = hashlib.sha256()
        if points_path.is_file():
            with points_path.open("rb") as stream:
                if points_size > 4096:
                    stream.seek(-4096, os.SEEK_END)
                tail_hash.update(stream.read())
        path = directory / "search.json.gz"

        def read_valid():
            if path.is_symlink() or not path.is_file():
                return None
            try:
                with gzip.open(path, "rb") as stream:
                    value = json.loads(stream.read())
                if (isinstance(value, dict) and value.get("schema_version") == 3 and
                        value.get("points_size") == points_size and
                        value.get("points_tail_sha256") == tail_hash.hexdigest() and
                        isinstance(value.get("locations"), list) and isinstance(value.get("postings"), dict)):
                    return value
            except (OSError, EOFError, zlib.error, UnicodeDecodeError, json.JSONDecodeError):
                return None
            return None

        value = read_valid()
        if value is not None:
            return value
        manifest = self._read_manifest(directory)
        client, session_id = manifest.get("client"), manifest.get("session_id")
        if client and session_id:
            with file_lock(self._session_lock(str(client), str(session_id))):
                value = read_valid()
                if value is not None:
                    return value
                self._write_search_index(directory)
                value = read_valid()
                if value is not None:
                    return value
        raise ValueError("could not build a valid AEC chat-memory search index")

    @staticmethod
    def _indexed_points(directory: Path, index: dict, document_numbers: Iterable[int]) -> list[dict]:
        locations = index.get("locations")
        if not isinstance(locations, list):
            return []
        selected = []
        for document_number in document_numbers:
            if not isinstance(document_number, int) or not 0 <= document_number < len(locations):
                continue
            location = locations[document_number]
            if (isinstance(location, list) and len(location) == 2 and
                    all(isinstance(value, int) and value >= 0 for value in location)):
                selected.append((location[0], location[1], document_number))
        points_path = directory / "points.jsonl"
        result = []
        try:
            with points_path.open("rb") as stream:
                for offset, length, document_number in sorted(selected):
                    stream.seek(offset)
                    try:
                        record = json.loads(stream.read(length))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        continue
                    row = record.get("point") if isinstance(record, dict) and record.get("record_type") == "point" else None
                    if not isinstance(row, dict):
                        continue
                    row = dict(row)
                    row.update(index.get("overrides", {}).get(str(document_number), {}))
                    row["_document_number"] = document_number
                    result.append(row)
        except OSError:
            return []
        return result

    def _read_sources(self, directory: Path) -> dict[str, dict]:
        rows, _ = _complete_rows(directory / "sources.jsonl")
        result = {}
        for row in rows:
            ref = row.get("message_ref")
            if isinstance(ref, str) and ref not in result and isinstance(row.get("source_text"), str):
                result[ref] = {"source_text": row["source_text"], "source_offset": row.get("source_offset")}
        return result

    def _session_directories(self):
        if not self.sessions_root.exists():
            return
        for path in self.sessions_root.glob("*/*/session.json"):
            if path.is_file():
                yield path.parent

    def _archive_legacy_transcript(self, client: str, session_id: str, project_root: str, raw: bytes,
                                   source_ref: str | None) -> ArchiveResult:
        if not client or not session_id or not isinstance(raw, bytes):
            raise ValueError("client, session_id, and raw bytes are required")
        digest = hashlib.sha256(raw).hexdigest()
        directory = self._session_dir(client, session_id)
        _private_dir(directory)
        compressed_path = directory / f"{digest}.transcript.gz"
        relative_path = compressed_path.relative_to(self.root).as_posix()
        with file_lock(self._session_lock(client, session_id)):
            manifest = self._read_manifest(directory, client, session_id)
            existing = next((item for item in manifest["transcripts"] if item.get("sha256") == digest), None)
            archive_valid = _verified_gzip_digest(compressed_path, digest, len(raw))
            duplicate = bool(existing and archive_valid)
            if not archive_valid:
                _atomic_write(compressed_path, gzip.compress(raw, compresslevel=6, mtime=0))
            current_entry = {
                "sha256": digest,
                "path": relative_path,
                "source_ref": source_ref or (existing or {}).get("source_ref"),
                "created_at": (existing or {}).get("created_at") or _now(),
            }
            transcripts = [item for item in manifest["transcripts"] if item.get("sha256") != digest]
            transcripts.append(current_entry)

            # A later snapshot of the same source file can safely replace an older one
            # only when the archived bytes prove that the old file is its strict prefix.
            # Keep changed-in-the-middle snapshots and snapshots from other sources.
            pruned_paths = []
            if source_ref:
                retained = []
                for item in transcripts:
                    old_digest = item.get("sha256")
                    if (item is current_entry or item.get("source_ref") != source_ref or
                            not isinstance(old_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", old_digest)):
                        retained.append(item)
                        continue
                    old_path = directory / f"{old_digest}.transcript.gz"
                    expected_old_path = old_path.relative_to(self.root).as_posix()
                    if (item.get("path") == expected_old_path and
                            _verified_strict_prefix(old_path, old_digest, raw)):
                        pruned_paths.append(old_path)
                    else:
                        retained.append(item)
                transcripts = retained
            manifest["transcripts"] = transcripts
            if project_root:
                manifest["project_root"] = project_root
            _write_json(self._manifest_path(directory), manifest)
            for old_path in pruned_paths:
                try:
                    old_path.unlink()
                except FileNotFoundError:
                    pass
        return ArchiveResult(compressed_path, digest, duplicate, session_id=session_id,
                             project_root=project_root)

    @staticmethod
    def _compact_message_key(row: dict) -> str:
        value = {"role": row.get("role"), "message_ref": row.get("message_ref"),
                 "text": row.get("text", ""),
                 "attachments": [{"sha256": item.get("sha256"), "mime_type": item.get("mime_type"),
                                  "size": item.get("size")} for item in row.get("attachments", [])]}
        encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def _read_compact_messages(self, directory: Path) -> list[dict]:
        path = directory / "chat.jsonl.gz"
        if path.is_symlink() or not path.is_file():
            return []
        rows = []
        with gzip.open(path, "rb") as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                if isinstance(row, dict) and row.get("role") in {"user", "assistant"}:
                    rows.append(row)
        return rows

    def _archive_compact_transcript(self, client: str, session_id: str | None, project_root: str, raw: bytes,
                                    source_ref: str | None, fallback_session_id: str | None = None) -> ArchiveResult:
        try:
            from .chat_archive import compact_transcript
        except ImportError:
            from chat_archive import compact_transcript
        extracted = compact_transcript(client, raw, source_ref, self.root / "images")
        extracted_session = extracted.get("session_id")
        session_id = session_id or extracted_session or fallback_session_id
        if not session_id:
            raise ValueError("transcript session ID is missing")
        if extracted_session and extracted_session != session_id:
            raise ValueError("transcript session ID does not match archive destination")
        project_root = project_root or extracted.get("project_root") or ""
        digest = extracted.get("source_sha256") or hashlib.sha256(raw).hexdigest()
        warning_count = sum(value for value in extracted.get("report", {}).get("parser_warning_counts", {}).values()
                            if isinstance(value, int) and not isinstance(value, bool) and value > 0)
        directory = self._session_dir(client, session_id)
        _private_dir(directory)
        source_key = extracted["source_key"]
        archive_path = directory / "chat.jsonl.gz"
        report_path = directory / "report.json.gz"
        with file_lock(self.locks_root / "format.lock"):
            with file_lock(self._session_lock(client, session_id)):
                manifest = self._read_manifest(directory, client, session_id)
                if manifest.get("schema_version") == 1:
                    raise RuntimeError("run `aec memory compact --confirm` before writing compact archives")
                sources_before = list(manifest.get("sources", []))
                new_message_keys = {self._compact_message_key(row) for row in extracted["messages"]}
                matching_sources = [row for row in sources_before if row.get("source_ref") == source_ref]
                old_source = next((row for row in matching_sources if row.get("sha256") == digest), None)
                archive_valid = (archive_path.is_file() and not archive_path.is_symlink() and
                                 manifest.get("chat_archive", {}).get("sha256") ==
                                 hashlib.sha256(archive_path.read_bytes()).hexdigest())
                duplicate = bool(any(row.get("sha256") == digest for row in sources_before) and archive_valid)
                if old_source and archive_valid:
                    return ArchiveResult(archive_path, digest, True, tuple(extracted["messages"]),
                                         warning_count, session_id, project_root)

                # Replace older append-only versions when all their messages are
                # present in this snapshot. Keep divergent snapshots as separate
                # source variants so no conversation history disappears.
                replaced_source_keys = {row["source_key"] for row in matching_sources
                                        if set(row.get("message_keys", [])) <= new_message_keys}
                if source_ref is None:
                    replaced_source_keys.add(source_key)
                if source_key in {row.get("source_key") for row in sources_before} and source_key not in replaced_source_keys:
                    source_key = hashlib.sha256(f"{source_key}\0{digest}".encode()).hexdigest()

                merged: dict[str, dict] = {}
                for row in self._read_compact_messages(directory):
                    refs = [ref for ref in row.get("source_refs", []) if ref not in replaced_source_keys]
                    if refs:
                        row["source_refs"] = sorted(set(refs))
                        row["direct_source_refs"] = sorted(set(ref for ref in row.get("direct_source_refs", [])
                                                                  if ref not in replaced_source_keys))
                        row["compaction_source_refs"] = sorted(set(ref for ref in row.get("compaction_source_refs", [])
                                                                      if ref not in replaced_source_keys))
                        row["recovered_from_compaction"] = bool(row["compaction_source_refs"] and
                                                                 not row["direct_source_refs"])
                        merged[self._compact_message_key(row)] = row
                source_messages = []
                for row in extracted["messages"]:
                    row = dict(row)
                    row["source_refs"] = [source_key]
                    row["direct_source_refs"] = [source_key] if not row.get("recovered_from_compaction") else []
                    row["compaction_source_refs"] = [source_key] if row.get("recovered_from_compaction") else []
                    key = self._compact_message_key(row)
                    current = merged.get(key)
                    if current:
                        current["source_refs"] = sorted(set(current.get("source_refs", []) + [source_key]))
                        current["direct_source_refs"] = sorted(set(
                            current.get("direct_source_refs", []) + row["direct_source_refs"]))
                        current["compaction_source_refs"] = sorted(set(
                            current.get("compaction_source_refs", []) + row["compaction_source_refs"]))
                        current["recovered_from_compaction"] = bool(current["compaction_source_refs"] and
                                                                     not current["direct_source_refs"])
                    else:
                        merged[key] = row
                    source_messages.append(key)

                messages = sorted(merged.values(), key=lambda row: (
                    row.get("timestamp", ""), row.get("source_offset", 0), row.get("message_ref", ""),
                    row.get("role", ""), self._compact_message_key(row)))
                payload = b"".join(_encode_row(row) for row in messages)
                compressed = gzip.compress(payload, compresslevel=6, mtime=0)
                _atomic_write(archive_path, compressed)
                source_record = {"source_key": source_key, "sha256": digest,
                                 "source_ref": source_ref, "message_keys": sorted(set(source_messages)),
                                 "report": extracted["report"], "updated_at": _now()}
                sources = [row for row in sources_before if row.get("source_key") not in replaced_source_keys]
                sources = [row for row in sources if row.get("source_key") != source_key]
                sources.append(source_record)
                report_value = {"schema_version": 1, "client": client, "session_id": session_id,
                                "generated_at": _now(), "message_count": len(messages),
                                "recovered_compaction_user_messages": sum(
                                    row.get("role") == "user" and row.get("recovered_from_compaction", False)
                                    for row in messages),
                                "sources": [row["report"] for row in sorted(sources, key=lambda item: item["source_key"])]}
                report_bytes = _encode_row(report_value)
                _atomic_write(report_path, gzip.compress(report_bytes, compresslevel=6, mtime=0))
                manifest.update({"schema_version": 2, "client": client, "session_id": session_id,
                                 "project_root": project_root or extracted["project_root"] or manifest.get("project_root"),
                                 "chat_archive": {"path": archive_path.relative_to(self.root).as_posix(),
                                                  "sha256": hashlib.sha256(compressed).hexdigest(),
                                                  "message_count": len(messages)},
                                 "report_archive": {"path": report_path.relative_to(self.root).as_posix(),
                                                    "sha256": hashlib.sha256(gzip.compress(report_bytes, compresslevel=6, mtime=0)).hexdigest()},
                                 "sources": sorted(sources, key=lambda item: item["source_key"]),
                                 "transcripts": []})
                if any(row.get("scope") == "global" for row in self._read_session_points(directory).values()):
                    manifest["has_global"] = True
                _write_json(self._manifest_path(directory), manifest)
        return ArchiveResult(archive_path, digest, duplicate, tuple(extracted["messages"]),
                             warning_count, session_id, project_root)

    def archive_transcript(self, client: str, session_id: str | None, project_root: str, raw: bytes,
                           source_ref: str | None, *, fallback_session_id: str | None = None) -> ArchiveResult:
        with file_lock(self.locks_root / "format.lock"):
            format_value = json.loads(self.format_path.read_text(encoding="utf-8"))
            self.format_version = int(format_value.get("schema_version", 1))
            if self.format_version == 1:
                try:
                    from .chat_transcripts import parse_transcript
                except ImportError:
                    from chat_transcripts import parse_transcript
                parsed = parse_transcript(client, raw)
                legacy_session_id = session_id or parsed.session_id or fallback_session_id
                if not legacy_session_id:
                    raise ValueError("transcript session ID is missing")
                project_root = project_root or parsed.project_root or ""
                archived = self._archive_legacy_transcript(client, legacy_session_id, project_root, raw, source_ref)
                return ArchiveResult(archived.path, archived.sha256, archived.duplicate,
                                     tuple(parsed.messages), len(parsed.warnings), legacy_session_id, project_root)
        return self._archive_compact_transcript(client, session_id, project_root, raw, source_ref,
                                                fallback_session_id)

    def add_request_point(self, client: str, session_id: str, message_ref: str, text: str,
                          created_at: str, project_root: str | None, scope: str,
                          source_text: str | None = None, source_offset: int | None = None) -> str:
        records = self.add_request_points(client, session_id, [{
            "message_ref": message_ref, "text": text, "created_at": created_at, "project_root": project_root,
            "scope": scope, "source_text": source_text, "source_offset": source_offset,
        }])
        return records[0]

    def add_request_points(self, client: str, session_id: str, records: Iterable[Mapping[str, object]]) -> list[str]:
        return self._add_request_points(client, session_id, records)[0]

    def add_request_points_count(self, client: str, session_id: str,
                                 records: Iterable[Mapping[str, object]]) -> int:
        return self._add_request_points(client, session_id, records)[1]

    def _add_request_points(self, client: str, session_id: str,
                            records: Iterable[Mapping[str, object]]) -> tuple[list[str], int]:
        items = list(records)
        if not items:
            return [], 0
        for item in items:
            message_ref, text, scope = item.get("message_ref"), item.get("text"), item.get("scope")
            project_root = item.get("project_root")
            if not all((client, session_id, message_ref, text)):
                raise ValueError("request point provenance and text are required")
            if scope not in {"global", "project"}:
                raise ValueError("scope must be global or project")
            if scope == "project" and not project_root:
                raise ValueError("project scope requires project_root")
        directory = self._session_dir(client, session_id)
        _private_dir(directory)
        point_rows = []
        source_rows = []
        identifiers = []
        added = 0
        with file_lock(self._session_lock(client, session_id)):
            manifest = self._read_manifest(directory, client, session_id)
            cache = self._load_session_cache(directory)
            for item in items:
                message_ref = str(item["message_ref"])
                text = str(item["text"])
                identity = (client, session_id, message_ref, text)
                existing_id = cache["identities"].get(identity)
                if existing_id:
                    identifiers.append(existing_id)
                    continue
                memory_id = str(item.get("memory_id") or "mem_" + secrets.token_hex(16))
                if not _MEMORY_ID.fullmatch(memory_id):
                    raise ValueError("invalid memory ID")
                source_ref = _source_ref(message_ref)
                source_text = item.get("source_text")
                if source_text is None:
                    source_text = text
                if source_ref not in cache["sources"]:
                    source_row = {"message_ref": source_ref, "source_text": str(source_text),
                                  "source_offset": item.get("source_offset")}
                    source_rows.append(source_row)
                    cache["sources"][source_ref] = {"source_text": str(source_text),
                                                     "source_offset": item.get("source_offset")}
                point = {
                    "memory_id": memory_id, "client": client, "session_id": session_id,
                    "message_ref": message_ref, "text": text,
                    "created_at": str(item.get("created_at") or ""),
                    "project_root": item.get("project_root"), "scope": str(item["scope"]),
                    "status": str(item.get("status") or "active"),
                    "replacement_id": item.get("replacement_id"),
                    "supersession_reason": item.get("supersession_reason"),
                    "source_offset": item.get("source_offset"),
                }
                point_rows.append({"record_type": "point", "point": point})
                self._apply_point_row(cache, point_rows[-1])
                identifiers.append(memory_id)
                added += 1
                if item.get("project_root") and not manifest.get("project_root"):
                    manifest["project_root"] = item.get("project_root")
                if item.get("scope") == "global":
                    manifest["has_global"] = True
            try:
                if source_rows:
                    cache["sources_offset"] = _append_rows(directory / "sources.jsonl", source_rows)
                if point_rows:
                    cache["points_offset"] = _append_rows(directory / "points.jsonl", point_rows)
                if point_rows or source_rows or not self._manifest_path(directory).exists():
                    _write_json(self._manifest_path(directory), manifest)
                if point_rows:
                    self._write_search_index(directory, cache["points"])
            except BaseException:
                self._session_cache.pop(directory, None)
                raise
        return identifiers, added

    def _search_indexed(self, query: str, project_root: str | None, include_global: bool,
                        *, relevance_ranked: bool = False, max_results: int | None = None) -> list[MemoryHit]:
        terms = _query_terms(query, _RELEVANCE_STOPWORDS if relevance_ranked else _QUERY_STOPWORDS)
        if not terms or (relevance_ranked and len(terms) < 2):
            return []
        hits = []
        ranked_hits = []
        for directory in self._session_directories():
            manifest = self._read_manifest(directory)
            if project_root is not None and manifest.get("project_root") != project_root and not (include_global and manifest.get("has_global")):
                continue
            client, session_id = manifest.get("client"), manifest.get("session_id")
            if not client or not session_id:
                continue
            index = self._read_search_index(directory)
            postings = index["postings"]
            if relevance_ranked:
                term_counts = {}
                for term in terms:
                    documents = set(postings.get(term, []))
                    if not documents:
                        continue
                    for document in documents:
                        term_counts[document] = term_counts.get(document, 0) + 1
                candidates = {document for document, count in term_counts.items() if count >= 2}
            else:
                candidate_lists = [set(postings.get(term, [])) for term in terms]
                if not candidate_lists or any(not values for values in candidate_lists):
                    continue
                candidates = set.intersection(*candidate_lists)
            for row in self._indexed_points(directory, index, candidates):
                if not isinstance(row, dict) or row.get("status") != "active":
                    continue
                if project_root is not None:
                    if row.get("scope") == "global":
                        if not include_global:
                            continue
                    elif row.get("project_root") != project_root:
                        continue
                hit = MemoryHit(**{key: row.get(key) for key in (
                    "memory_id", "client", "session_id", "message_ref", "text", "created_at",
                    "project_root", "scope", "status")})
                if relevance_ranked:
                    document = row.get("_document_number")
                    count = term_counts.get(document, 0) if document is not None else 0
                    ranked_hits.append((count, hit.created_at or "", hit.memory_id, hit))
                else:
                    hits.append(hit)
        if relevance_ranked:
            ranked_hits.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
            return [item[3] for item in ranked_hits[:max_results]]
        return sorted(hits, key=lambda hit: (hit.created_at, hit.memory_id))

    def search(self, query: str, project_root: str | None, include_global: bool = True) -> list[MemoryHit]:
        return self._search_indexed(query, project_root, include_global)

    def search_all(self, query: str) -> list[MemoryHit]:
        return self._search_indexed(query, None, True)

    def search_relevant(self, query: str, project_root: str | None, include_global: bool = True,
                        max_results: int = 5) -> list[MemoryHit]:
        """Return recent, project-scoped request points with multi-term overlap."""
        if (not isinstance(max_results, int) or isinstance(max_results, bool)
                or not 1 <= max_results <= 20):
            raise ValueError("max_results must be between 1 and 20")
        if not isinstance(project_root, str) or not project_root.strip():
            return []
        return self._search_indexed(query, project_root, include_global,
                                    relevance_ranked=True, max_results=max_results)

    def get_source(self, memory_id: str) -> MemorySource | None:
        if not isinstance(memory_id, str) or not _MEMORY_ID.fullmatch(memory_id):
            return None
        for directory in self._session_directories():
            points = self._read_session_points(directory)
            row = points.get(memory_id)
            if not row:
                continue
            source = self._read_sources(directory).get(_source_ref(row["message_ref"]), {})
            return MemorySource(**{key: row.get(key) for key in (
                "memory_id", "client", "session_id", "message_ref", "text", "created_at",
                "project_root", "scope", "status")},
                source_text=source.get("source_text", row.get("text", "")),
                source_offset=source.get("source_offset", row.get("source_offset")))
        return None

    def mark_superseded(self, memory_id: str, replacement_id: str, reason: str) -> None:
        if not reason.strip():
            raise ValueError("a supersession reason is required")
        if not self._valid_id(memory_id) or not self._valid_id(replacement_id):
            raise ValueError("invalid memory ID")
        location = self._find_point(memory_id)
        replacement = self._find_point(replacement_id)
        if not location or not replacement or memory_id == replacement_id:
            raise ValueError("both distinct memory points must exist")
        directory, point = location
        self._append_point_update(directory, point, {"status": "superseded", "replacement_id": replacement_id,
                                                     "supersession_reason": reason.strip()})

    def mark_global(self, memory_id: str) -> None:
        if not self._valid_id(memory_id):
            raise ValueError("invalid memory ID")
        location = self._find_point(memory_id)
        if not location:
            raise ValueError("memory ID not found")
        directory, point = location
        with file_lock(self._session_lock(str(point["client"]), str(point["session_id"]))):
            cache = self._load_session_cache(directory)
            if memory_id not in cache["points"]:
                raise ValueError("memory ID not found")
            try:
                _append_rows(directory / "points.jsonl", [{"record_type": "update", "memory_id": memory_id,
                                                            "changes": {"scope": "global", "project_root": None}}])
                manifest = self._read_manifest(directory)
                manifest["has_global"] = True
                _write_json(self._manifest_path(directory), manifest)
                self._write_search_index(directory)
            finally:
                self._session_cache.pop(directory, None)

    @staticmethod
    def _valid_id(memory_id: str) -> bool:
        return isinstance(memory_id, str) and bool(_MEMORY_ID.fullmatch(memory_id))

    def _find_point(self, memory_id: str) -> tuple[Path, dict] | None:
        for directory in self._session_directories():
            point = self._read_session_points(directory).get(memory_id)
            if point:
                return directory, point
        return None

    def _append_point_update(self, directory: Path, point: dict, changes: dict) -> None:
        client, session_id = str(point["client"]), str(point["session_id"])
        with file_lock(self._session_lock(client, session_id)):
            cache = self._load_session_cache(directory)
            if point["memory_id"] not in cache["points"]:
                raise ValueError("memory ID not found")
            try:
                _append_rows(directory / "points.jsonl", [{"record_type": "update", "memory_id": point["memory_id"],
                                                            "changes": changes}])
                self._write_search_index(directory)
            finally:
                self._session_cache.pop(directory, None)

    def get_transcript(self, client: str, session_id: str) -> Transcript | None:
        directory = self._session_dir(client, session_id)
        if not directory.exists():
            return None
        manifest = self._read_manifest(directory, client, session_id)
        if manifest.get("schema_version") == 2:
            archive = directory / "chat.jsonl.gz"
            record = manifest.get("chat_archive") or {}
            if not archive.is_file() or archive.is_symlink() or not record:
                return None
            sources = manifest.get("sources", [])
            latest = max(sources, key=lambda row: str(row.get("updated_at", ""))) if sources else {}
            return Transcript(client, session_id, str(manifest.get("project_root") or ""), archive,
                              str(latest.get("sha256") or record.get("sha256") or ""), latest.get("source_ref"))
        records = manifest.get("transcripts", [])
        if not records:
            return None
        row = max(records, key=lambda item: str(item.get("created_at", "")))
        return Transcript(client, session_id, str(manifest.get("project_root") or ""),
                          self.root / row["path"], str(row["sha256"]), row.get("source_ref"))

    def delete_session(self, client: str, session_id: str) -> int:
        directory = self._session_dir(client, session_id)
        if not directory.exists():
            return 0
        with file_lock(self._session_lock(client, session_id)):
            manifest = self._read_manifest(directory, client, session_id)
            count = len(manifest.get("sources", [])) if manifest.get("schema_version") == 2 else len(manifest.get("transcripts", []))
            shutil.rmtree(directory, ignore_errors=False)
        self._session_cache.pop(directory, None)
        self.prune_unreferenced_images()
        return count

    def prune_unreferenced_images(self) -> int:
        image_root = self.root / "images"
        if image_root.is_symlink() or not image_root.is_dir():
            return 0
        referenced = set()
        for directory in self._session_directories():
            manifest = self._read_manifest(directory)
            if manifest.get("schema_version") != 2:
                continue
            for row in self._read_compact_messages(directory):
                for attachment in row.get("attachments", []):
                    digest = attachment.get("sha256")
                    path = attachment.get("path")
                    if isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest) and path in {
                            f"images/{digest}.gz", f"images/{digest}.bin"}:
                        referenced.add(digest)
        removed = 0
        for path in image_root.iterdir():
            if path.is_symlink() or not path.is_file():
                continue
            if path.suffix not in {".gz", ".bin"}:
                continue
            digest = path.name[: -len(path.suffix)]
            if re.fullmatch(r"[a-f0-9]{64}", digest) and digest not in referenced:
                path.unlink()
                removed += 1
        return removed

    def export_transcript(self, client: str, session_id: str, destination: Path) -> Path:
        transcript = self.get_transcript(client, session_id)
        if not transcript:
            raise FileNotFoundError("transcript not found")
        destination = Path(destination).expanduser()
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix=".aec-export-", dir=destination.parent)
        try:
            with os.fdopen(fd, "wb") as stream, gzip.open(transcript.path, "rb") as source:
                shutil.copyfileobj(source, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, destination)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
        return destination

    def import_state(self, client: str) -> dict | None:
        return self._read_state().get("import_state", {}).get(client)

    def set_import_state(self, client: str, cursor: str | None, scanned: int, imported: int,
                         warnings: int, complete: bool = False) -> None:
        value = {"cursor": cursor, "scanned": int(scanned), "imported": int(imported),
                 "warnings": int(warnings), "complete": bool(complete), "updated_at": _now()}
        self._mutate_state(lambda state: state["import_state"].__setitem__(client, value))

    def set_enabled(self, enabled: bool) -> None:
        self._mutate_state(lambda state: state.__setitem__("enabled", bool(enabled)))

    def is_enabled(self) -> bool:
        return bool(self._read_state().get("enabled", True))

    def mark_observed(self, client: str) -> None:
        self._mutate_state(lambda state: state["client_observations"].__setitem__(client, _now()))

    def last_observed(self, client: str) -> str | None:
        return self._read_state().get("client_observations", {}).get(client)

    def set_active_prompt(self, client: str, session_id: str, prompt: str, project_root: str | None) -> None:
        if not session_id:
            return
        record = {"prompt": prompt, "project_root": project_root, "updated_at": _now()}
        self._mutate_state(lambda state: state["active_prompts"].__setitem__(f"{client}:{session_id}", record))

    def get_active_prompt(self, client: str, session_id: str) -> tuple[str, str | None] | None:
        if not session_id:
            return None
        row = self._read_state().get("active_prompts", {}).get(f"{client}:{session_id}")
        return (row["prompt"], row.get("project_root")) if row else None

    def record_warnings(self, client: str, code: str, count: int) -> None:
        if code not in {"hook_failed", "malformed_transcript_line", "import_failed"}:
            code = "hook_failed"
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError("warning count must be a non-negative integer")
        if count == 0:
            return
        self._mutate_state(lambda state: state["warning_counts"].__setitem__(
            client, int(state["warning_counts"].get(client, 0)) + count))

    def record_warning(self, client: str, code: str) -> None:
        self.record_warnings(client, code, 1)

    def warning_count(self, client: str | None = None) -> int:
        counts = self._read_state().get("warning_counts", {})
        return int(counts.get(client, 0)) if client else sum(int(value) for value in counts.values())

    def point_count(self) -> int:
        return sum(len(self._read_session_points(directory)) for directory in self._session_directories())

    def transcript_count(self) -> int:
        total = 0
        for directory in self._session_directories():
            manifest = self._read_manifest(directory)
            if manifest.get("schema_version") == 2:
                total += bool(manifest.get("chat_archive"))
            else:
                total += len(manifest.get("transcripts", []))
        return total

    def storage_usage(self) -> dict[str, int]:
        transcript_bytes = index_bytes = total_bytes = 0
        for path in self.root.rglob("*"):
            if path.is_symlink() or not path.is_file() or path.name.endswith(".lock") or path.name.startswith(".aec-write-"):
                continue
            relative = path.relative_to(self.root)
            if relative.parts and relative.parts[0].startswith(".aec-chat-compact-"):
                continue
            if path.name.startswith("memory.sqlite3") or (relative.parts and relative.parts[0] == "transcripts"):
                continue
            size = path.stat().st_size
            total_bytes += size
            if path.name.endswith((".transcript.gz", "chat.jsonl.gz", "report.json.gz")) or (relative.parts and relative.parts[0] == "images"):
                transcript_bytes += size
            else:
                index_bytes += size
        return {"transcript_bytes": transcript_bytes, "index_bytes": index_bytes, "total_bytes": total_bytes}

    def close(self) -> None:
        return None

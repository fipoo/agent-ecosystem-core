"""Portable, integrity-checked backups for the local AEC chat-memory store."""

from __future__ import annotations

from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import stat
import tarfile
import tempfile
from typing import Any

try:
    from .chat_memory import MemoryStore
    from .file_locks import file_lock
except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
    from chat_memory import MemoryStore
    from file_locks import file_lock


_MANIFEST_NAME = ".aec-memory-backup.json"
_MAX_ARCHIVE_FILES = 100_000
_MAX_ARCHIVE_BYTES = 4 * 1024 * 1024 * 1024
_MAX_MANIFEST_BYTES = 64 * 1024 * 1024


class MemoryBackupError(ValueError):
    """A backup is malformed, unsafe, or cannot be restored without data loss."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _regular_file_inventory(root: Path) -> list[dict[str, Any]]:
    if root.is_symlink() or not root.is_dir():
        raise MemoryBackupError("AEC memory root must be a regular directory")
    rows = []
    for current, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        base = Path(current)
        for name in list(dirnames):
            candidate = base / name
            if candidate.is_symlink():
                raise MemoryBackupError("AEC memory store contains a symlinked directory")
            if candidate == root / ".locks" or name.startswith(".aec-chat-compact-"):
                dirnames.remove(name)
        for name in filenames:
            candidate = base / name
            relative = candidate.relative_to(root).as_posix()
            if relative.startswith(".locks/") or name.startswith(".aec-write-") or name == "import-worker.pid":
                continue
            details = candidate.lstat()
            if not stat.S_ISREG(details.st_mode):
                raise MemoryBackupError("AEC memory store contains a symlink or non-file entry")
            digest = _sha256_file(candidate)
            after = candidate.lstat()
            if (details.st_size, details.st_mtime_ns, details.st_ino) != (
                    after.st_size, after.st_mtime_ns, after.st_ino):
                raise MemoryBackupError("AEC memory changed while its backup was being read")
            rows.append({
                "path": relative,
                "bytes": details.st_size,
                "sha256": digest,
                "mode": stat.S_IMODE(details.st_mode),
            })
    rows.sort(key=lambda row: row["path"])
    if len(rows) > _MAX_ARCHIVE_FILES:
        raise MemoryBackupError("AEC memory backup exceeds the file-count safety limit")
    if sum(row["bytes"] for row in rows) > _MAX_ARCHIVE_BYTES:
        raise MemoryBackupError("AEC memory backup exceeds the 4 GiB uncompressed safety limit")
    return rows


def _safe_member_name(name: str) -> bool:
    if not isinstance(name, str) or not name or "\\" in name or ":" in name.split("/", 1)[0]:
        return False
    path = PurePosixPath(name)
    windows_path = PureWindowsPath(name)
    return (not path.is_absolute() and not windows_path.is_absolute() and not windows_path.drive
            and path.as_posix() == name and all(part not in {"", ".", ".."} for part in path.parts))


def _read_backup_manifest(archive_path: Path) -> tuple[tarfile.TarFile, dict[str, Any], dict[str, tarfile.TarInfo]]:
    archive = None
    try:
        if archive_path.is_symlink() or not archive_path.is_file():
            raise MemoryBackupError("backup archive must be a regular file")
        if archive_path.stat().st_size > _MAX_ARCHIVE_BYTES:
            raise MemoryBackupError("compressed AEC memory backup exceeds the 4 GiB safety limit")
        archive = tarfile.open(archive_path, mode="r:gz")
        members = archive.getmembers()
        if len(members) > _MAX_ARCHIVE_FILES + 1:
            raise MemoryBackupError("AEC memory backup exceeds the file-count safety limit")
        by_name: dict[str, tarfile.TarInfo] = {}
        unpacked_bytes = 0
        for member in members:
            if not _safe_member_name(member.name) or member.name in by_name:
                raise MemoryBackupError("invalid or corrupted AEC memory backup: unsafe or duplicate path")
            if not member.isfile():
                raise MemoryBackupError("invalid or corrupted AEC memory backup: non-file archive entry")
            unpacked_bytes += member.size
            if member.size < 0 or unpacked_bytes > _MAX_ARCHIVE_BYTES:
                raise MemoryBackupError("invalid or corrupted AEC memory backup: expanded size exceeds limit")
            by_name[member.name] = member
        manifest_member = by_name.get(_MANIFEST_NAME)
        if manifest_member is None or manifest_member.size > _MAX_MANIFEST_BYTES:
            raise MemoryBackupError("invalid or corrupted AEC memory backup: manifest missing or oversized")
        stream = archive.extractfile(manifest_member)
        if stream is None:
            raise MemoryBackupError("invalid or corrupted AEC memory backup: manifest unreadable")
        manifest = json.loads(stream.read(_MAX_MANIFEST_BYTES + 1).decode("utf-8"))
        if not isinstance(manifest, dict) or manifest.get("schema_version") != 1:
            raise MemoryBackupError("invalid or corrupted AEC memory backup: unsupported manifest")
        rows = manifest.get("files")
        if not isinstance(rows, list) or len(rows) > _MAX_ARCHIVE_FILES:
            raise MemoryBackupError("invalid or corrupted AEC memory backup: invalid file inventory")
        expected: dict[str, dict[str, Any]] = {}
        for row in rows:
            if not isinstance(row, dict):
                raise MemoryBackupError("invalid or corrupted AEC memory backup: invalid file metadata")
            name, size, digest, mode = row.get("path"), row.get("bytes"), row.get("sha256"), row.get("mode")
            if (not _safe_member_name(name) or name == _MANIFEST_NAME or name in expected
                    or isinstance(size, bool) or not isinstance(size, int) or size < 0
                    or not isinstance(digest, str) or len(digest) != 64
                    or any(char not in "0123456789abcdef" for char in digest)
                    or isinstance(mode, bool) or not isinstance(mode, int) or not 0 <= mode <= 0o777):
                raise MemoryBackupError("invalid or corrupted AEC memory backup: invalid file metadata")
            expected[name] = row
        if set(by_name) != set(expected) | {_MANIFEST_NAME}:
            raise MemoryBackupError("invalid or corrupted AEC memory backup: file inventory mismatch")
        if "state.json" not in expected or "format.json" not in expected:
            raise MemoryBackupError("invalid or corrupted AEC memory backup: required state files missing")
        for name, row in expected.items():
            member = by_name[name]
            if member.size != row["bytes"] or (member.mode & 0o777) != row["mode"]:
                raise MemoryBackupError("invalid or corrupted AEC memory backup: file metadata mismatch")
            source = archive.extractfile(member)
            if source is None:
                raise MemoryBackupError("invalid or corrupted AEC memory backup: file data missing")
            digest = hashlib.sha256()
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
            if digest.hexdigest() != row["sha256"]:
                raise MemoryBackupError("invalid or corrupted AEC memory backup: checksum mismatch")
        return archive, manifest, by_name
    except MemoryBackupError:
        if archive is not None:
            archive.close()
        raise
    except (OSError, tarfile.TarError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        if archive is not None:
            archive.close()
        raise MemoryBackupError(f"invalid or corrupted AEC memory backup: {exc}") from exc


def _backup_locks(store: MemoryStore) -> ExitStack:
    stack = ExitStack()
    try:
        stack.enter_context(file_lock(store.locks_root / "format.lock"))
        stack.enter_context(file_lock(store.locks_root / "state.lock"))
        sessions = []
        for directory in store._session_directories() or ():
            manifest = store._read_manifest(directory)
            client, session_id = manifest.get("client"), manifest.get("session_id")
            if not isinstance(client, str) or not client or not isinstance(session_id, str) or not session_id:
                raise MemoryBackupError("AEC memory contains a session without portable lock identity")
            sessions.append(store._session_lock(client, session_id))
        for lock_path in sorted(set(sessions), key=str):
            stack.enter_context(file_lock(lock_path))
        return stack
    except BaseException:
        stack.close()
        raise


def _add_bytes(archive: tarfile.TarFile, name: str, data: bytes, mode: int = 0o600) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = mode
    info.mtime = int(datetime.now(timezone.utc).timestamp())
    import io
    archive.addfile(info, io.BytesIO(data))


def parse_project_root_mappings(values: list[str] | None) -> dict[str, str]:
    mappings: dict[str, str] = {}
    for value in values or []:
        old, separator, new = value.partition("=")
        if not separator or not old or not new:
            raise MemoryBackupError("project-root mapping must use OLD_ABSOLUTE_PATH=NEW_ABSOLUTE_PATH")
        old_path = Path(old).expanduser()
        old_absolute = old_path.is_absolute() or PureWindowsPath(old).is_absolute()
        new_path = Path(new).expanduser()
        if not old_absolute or not new_path.is_absolute():
            raise MemoryBackupError("project-root mappings must use absolute paths")
        old_key = str(old_path.resolve(strict=False)) if old_path.is_absolute() else old
        new_value = str(new_path.resolve(strict=False))
        if old_key in mappings:
            raise MemoryBackupError("duplicate old project root in project-root mappings")
        mappings[old_key] = new_value
    return mappings


def _map_project_root_fields(value: Any, mappings: dict[str, str]) -> tuple[Any, int]:
    changed = 0
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if key == "project_root" and isinstance(item, str) and item in mappings:
                result[key] = mappings[item]
                changed += 1
            else:
                result[key], nested = _map_project_root_fields(item, mappings)
                changed += nested
        return result, changed
    if isinstance(value, list):
        result = []
        for item in value:
            mapped, nested = _map_project_root_fields(item, mappings)
            result.append(mapped)
            changed += nested
        return result, changed
    return value, 0


def _apply_project_root_mappings(root: Path, store: MemoryStore, mappings: dict[str, str]) -> int:
    if not mappings:
        return 0
    candidates = [root / "state.json"]
    session_dirs = list(store._session_directories() or ())
    for directory in session_dirs:
        candidates.extend((directory / "session.json", directory / "points.jsonl"))
    changed = 0
    for path in candidates:
        if not path.is_file() or path.is_symlink():
            continue
        if path.suffix == ".jsonl":
            descriptor, temp_name = tempfile.mkstemp(prefix=".aec-rebase-", dir=path.parent)
            count = 0
            try:
                with os.fdopen(descriptor, "wb") as output, path.open("rb") as source:
                    for line in source:
                        try:
                            row = json.loads(line)
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            output.write(line)
                            continue
                        mapped, row_count = _map_project_root_fields(row, mappings)
                        count += row_count
                        output.write((json.dumps(mapped, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8") if row_count else line)
                    output.flush()
                    os.fsync(output.fileno())
                if count:
                    os.replace(temp_name, path)
                    changed += count
                else:
                    os.unlink(temp_name)
            finally:
                if os.path.exists(temp_name):
                    os.unlink(temp_name)
            continue
        try:
            raw = path.read_text(encoding="utf-8")
            value = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MemoryBackupError(f"cannot rebase project-root metadata in {path.name}: {exc}") from exc
        mapped, count = _map_project_root_fields(value, mappings)
        if count:
            temp_fd, temp_name = tempfile.mkstemp(prefix=".aec-rebase-", dir=path.parent)
            try:
                with os.fdopen(temp_fd, "w", encoding="utf-8") as output:
                    json.dump(mapped, output, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                    output.write("\n")
                    output.flush()
                    os.fsync(output.fileno())
                os.chmod(temp_name, 0o600)
                os.replace(temp_name, path)
            finally:
                if os.path.exists(temp_name):
                    os.unlink(temp_name)
            changed += count
    for directory in session_dirs:
        store._write_search_index(directory)
    return changed


def create_memory_backup(store: MemoryStore, destination: str | Path) -> dict[str, Any]:
    root = store.root.resolve()
    raw_target = Path(destination).expanduser()
    if raw_target.exists() or raw_target.is_symlink():
        raise FileExistsError("backup destination already exists")
    target = raw_target.resolve(strict=False)
    try:
        target.relative_to(root)
    except ValueError:
        pass
    else:
        raise MemoryBackupError("backup destination must be outside the active AEC memory root")
    if target.exists() or target.is_symlink():
        raise FileExistsError("backup destination already exists")
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=".aec-memory-backup-", dir=target.parent)
    temporary = Path(temporary_name)
    os.fchmod(descriptor, 0o600) if hasattr(os, "fchmod") else None
    try:
        with os.fdopen(descriptor, "wb") as output, _backup_locks(store):
            before = _regular_file_inventory(root)
            manifest = {
                "schema_version": 1,
                "created_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "storage_format_version": store.format_version,
                "file_count": len(before),
                "uncompressed_bytes": sum(row["bytes"] for row in before),
                "files": before,
            }
            with tarfile.open(fileobj=output, mode="w:gz", compresslevel=6, format=tarfile.PAX_FORMAT) as archive:
                for row in before:
                    name = row["path"]
                    path = root / Path(*PurePosixPath(name).parts)
                    if not _safe_member_name(name):
                        raise MemoryBackupError("AEC memory store contains an unsafe relative path")
                    details = path.lstat()
                    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
                    file_descriptor = os.open(path, flags)
                    with os.fdopen(file_descriptor, "rb") as source:
                        opened = os.fstat(source.fileno())
                        if not stat.S_ISREG(opened.st_mode) or opened.st_size != row["bytes"]:
                            raise MemoryBackupError("AEC memory changed while its backup was being written")
                        info = tarfile.TarInfo(name)
                        info.size = row["bytes"]
                        info.mode = row["mode"]
                        info.mtime = int(details.st_mtime)
                        archive.addfile(info, source)
                _add_bytes(archive, _MANIFEST_NAME,
                           (json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"))
            output.flush()
            os.fsync(output.fileno())
            after = _regular_file_inventory(root)
            if before != after:
                raise MemoryBackupError("AEC memory changed during backup; no backup was published")
            output.flush()
        checked_archive, checked_manifest, _ = _read_backup_manifest(temporary)
        checked_archive.close()
        if checked_manifest != manifest:
            raise MemoryBackupError("backup verification failed: manifest changed")
        # O_EXCL claims the name so an existing backup can never be replaced.
        placeholder = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(placeholder)
        try:
            os.replace(temporary, target)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return {
            "status": "BACKED_UP",
            "archive_path": str(target),
            "archive_sha256": _sha256_file(target),
            "archive_bytes": target.stat().st_size,
            "file_count": len(before),
            "uncompressed_bytes": manifest["uncompressed_bytes"],
        }
    finally:
        temporary.unlink(missing_ok=True)


def restore_memory_backup(archive_path: str | Path, destination: str | Path,
                          project_root_mappings: dict[str, str] | None = None) -> dict[str, Any]:
    archive_path = Path(archive_path).expanduser()
    if archive_path.is_symlink():
        raise MemoryBackupError("invalid or corrupted AEC memory backup: archive path is a symlink")
    archive_path = archive_path.resolve(strict=False)
    raw_target = Path(destination).expanduser()
    if raw_target.exists() or raw_target.is_symlink():
        raise FileExistsError("restore destination already exists and was left unchanged")
    target = raw_target.resolve(strict=False)
    if target.exists() or target.is_symlink():
        raise FileExistsError("restore destination already exists and was left unchanged")
    archive, manifest, members = _read_backup_manifest(archive_path)
    stage = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix=".aec-memory-restore-", dir=target.parent))
        expected = {row["path"]: row for row in manifest["files"]}
        for name, row in expected.items():
            output = stage / Path(*PurePosixPath(name).parts)
            output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            member_stream = archive.extractfile(members[name])
            if member_stream is None:
                raise MemoryBackupError("invalid or corrupted AEC memory backup: file stream missing")
            flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
            descriptor = os.open(output, flags, 0o600)
            with os.fdopen(descriptor, "wb") as destination_stream:
                shutil.copyfileobj(member_stream, destination_stream, length=1024 * 1024)
                destination_stream.flush()
                os.fsync(destination_stream.fileno())
        actual = _regular_file_inventory(stage)
        actual_by_path = {row["path"]: (row["bytes"], row["sha256"]) for row in actual}
        expected_by_path = {row["path"]: (row["bytes"], row["sha256"]) for row in manifest["files"]}
        if actual_by_path != expected_by_path:
            raise MemoryBackupError("invalid or corrupted AEC memory backup: restored inventory mismatch")
        store = MemoryStore(stage)
        try:
            store._read_state()
            mapped_project_roots = _apply_project_root_mappings(stage, store, project_root_mappings or {})
            sessions = store.transcript_count()
            points = store.point_count()
            usage = store.storage_usage()
        finally:
            store.close()
        os.chmod(stage, 0o700) if os.name == "posix" else None
        # Claim the target atomically before publishing the verified tree.
        target.mkdir(mode=0o700)
        target.rmdir()
        try:
            os.replace(stage, target)
            stage = None
        except BaseException:
            target.rmdir()
            raise
        return {
            "status": "RESTORED",
            "memory_root": str(target),
            "sessions": sessions,
            "request_points": points,
            "total_bytes": usage["total_bytes"],
            "archive_sha256": _sha256_file(archive_path),
            "project_root_fields_remapped": mapped_project_roots,
        }
    except (tarfile.TarError, OSError, ValueError, json.JSONDecodeError) as exc:
        if isinstance(exc, MemoryBackupError):
            raise
        if isinstance(exc, (tarfile.TarError, json.JSONDecodeError)):
            raise MemoryBackupError(f"invalid or corrupted AEC memory backup: {exc}") from exc
        raise MemoryBackupError(f"AEC memory restore failed safely: {exc}") from exc
    finally:
        archive.close()
        if stage is not None and stage.exists():
            shutil.rmtree(stage, ignore_errors=True)

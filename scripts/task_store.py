"""Portable, bounded per-project task state for AEC coordinators.

Task state is stored outside registered source roots. Records contain only
structured task fields and evidence references, never conversation transcripts.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    from .file_locks import file_lock
    from .graphify_registry import project_id_for_root
    from .paths import resolve_default_state_home, resolve_state_home
except ImportError:  # scripts/aec adds scripts/ to sys.path.
    from file_locks import file_lock
    from graphify_registry import project_id_for_root
    from paths import resolve_default_state_home, resolve_state_home


SCHEMA_VERSION = 1
MAX_STORE_BYTES = 2 * 1024 * 1024
MAX_TASKS = 1000
MAX_TITLE_CHARS = 500
MAX_FIELD_CHARS = 2000
MAX_EVIDENCE_ITEMS = 12
MAX_EVIDENCE_CHARS = 512
MAX_IMPORTED_TASKS = 25
STATUSES = {"PENDING", "IN_PROGRESS", "BLOCKED", "VERIFIED", "SKIPPED", "ARCHIVED", "SUPERSEDED"}
PRIORITIES = {"LOW", "NORMAL", "HIGH", "URGENT"}
TEST_RESULTS = {"NOT_RUN", "PASS", "FAIL", "NOT_APPLICABLE"}
TASK_ID = re.compile(r"^atm_[a-f0-9]{16}$")
SHA256 = re.compile(r"^[a-f0-9]{64}$")
PROPOSAL_HASH_REFERENCE = re.compile(r"^worker-proposal-sha256:[a-f0-9]{64}$")


class TaskStoreError(ValueError):
    """Invalid, unsafe, or unreadable task state."""


class RevisionConflict(TaskStoreError):
    """The caller attempted to write a stale task-store revision."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _canonical_directory(path: str | Path, *, strict: bool) -> Path:
    try:
        result = Path(path).expanduser().resolve(strict=strict)
    except (OSError, RuntimeError, ValueError) as exc:
        raise TaskStoreError(f"cannot resolve task or state root: {exc}") from exc
    return result


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def resolve_task_store_home(
    project_root: str | Path,
    *,
    aec_home: str | Path,
    state_home: str | Path | None = None,
    registered_roots: Sequence[str | Path] = (),
    home: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> Path:
    """Return the task directory under AEC state, rejecting every source root."""
    project = _canonical_directory(project_root, strict=True)
    if not project.is_dir():
        raise TaskStoreError("selected project root must be a directory")
    roots = [project, _canonical_directory(aec_home, strict=False)]
    for root in registered_roots:
        roots.append(_canonical_directory(root, strict=False))
    unique_roots = sorted(set(roots), key=str)
    env = os.environ if environ is None else environ
    if state_home is not None:
        state = _canonical_directory(state_home, strict=False)
    else:
        state = _canonical_directory(resolve_state_home(aec_home, home=home, environ=env), strict=False)
        # Existing AEC installations may still keep general state beside source
        # for backwards compatibility. Task records have a stricter boundary:
        # use the platform user-state location when that implicit legacy choice
        # would put task data inside any registered source root. An explicit
        # AEC_STATE_HOME is honored and rejected below if unsafe.
        if not env.get("AEC_STATE_HOME") and any(
            _is_within(state / "tasks", source_root) for source_root in unique_roots
        ):
            state = _canonical_directory(
                resolve_default_state_home(home=home, environ=env), strict=False,
            )
    task_home = state / "tasks"
    for source_root in unique_roots:
        if _is_within(task_home, source_root):
            raise TaskStoreError(
                f"task storage must remain outside registered source roots; refused {task_home} inside {source_root}"
            )
    return task_home


def _bounded_text(value: Any, field: str, *, maximum: int, required: bool = False) -> str:
    if not isinstance(value, str):
        raise TaskStoreError(f"{field} must be text")
    text = " ".join(value.split())
    if required and not text:
        raise TaskStoreError(f"{field} cannot be empty")
    if len(text) > maximum:
        raise TaskStoreError(f"{field} exceeds the {maximum}-character limit")
    if "\x00" in text:
        raise TaskStoreError(f"{field} contains a NUL character")
    return text


def _evidence_list(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)) or len(value) > MAX_EVIDENCE_ITEMS:
        raise TaskStoreError(f"evidence must contain at most {MAX_EVIDENCE_ITEMS} references")
    result = []
    for item in value:
        text = _bounded_text(item, "evidence reference", maximum=MAX_EVIDENCE_CHARS, required=True)
        if "\n" in text or "\r" in text:
            raise TaskStoreError("evidence references must be single-line")
        result.append(text)
    return list(dict.fromkeys(result))


def _deps(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)) or len(value) > MAX_TASKS:
        raise TaskStoreError("dependencies must be a bounded array of task IDs")
    result = []
    for item in value:
        if not isinstance(item, str) or not TASK_ID.fullmatch(item):
            raise TaskStoreError("dependency references must use a valid task ID")
        if item in result:
            raise TaskStoreError("duplicate task dependency")
        result.append(item)
    return result


def _empty_data(project_id: str) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "project_id": project_id,
            "revision": 0, "updated_at": None, "tasks": []}


class TaskStore:
    """Atomic, revision-checked task state for one canonical project root."""

    def __init__(
        self,
        project_root: str | Path,
        *,
        aec_home: str | Path,
        registered_roots: Sequence[str | Path],
        state_home: str | Path | None = None,
        max_bytes: int = MAX_STORE_BYTES,
    ) -> None:
        self.project_root = _canonical_directory(project_root, strict=True)
        if not self.project_root.is_dir():
            raise TaskStoreError("selected project root must be a directory")
        registered = {_canonical_directory(root, strict=False) for root in registered_roots}
        if self.project_root not in registered:
            raise TaskStoreError("selected project must be an explicitly registered root")
        if not isinstance(max_bytes, int) or isinstance(max_bytes, bool) or not 512 <= max_bytes <= MAX_STORE_BYTES:
            raise TaskStoreError(f"task store byte limit must be between 512 and {MAX_STORE_BYTES}")
        self.project_id = project_id_for_root(self.project_root)
        self.home = resolve_task_store_home(
            self.project_root, aec_home=aec_home, state_home=state_home,
            registered_roots=registered_roots,
        )
        self.path = self.home / f"{self.project_id}.json"
        self.lock_path = self.home / ".locks" / f"{self.project_id}.lock"
        self.max_bytes = max_bytes

    def _prepare_home(self) -> None:
        if self.home.is_symlink():
            raise TaskStoreError("task storage directory cannot be a symlink")
        self.home.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.home.is_symlink() or not self.home.is_dir():
            raise TaskStoreError("task storage path is not a regular directory")
        try:
            os.chmod(self.home, 0o700)
        except OSError as exc:
            raise TaskStoreError(f"cannot secure task storage permissions: {exc}") from exc
        lock_dir = self.lock_path.parent
        if lock_dir.is_symlink():
            raise TaskStoreError("task lock directory cannot be a symlink")
        lock_dir.mkdir(mode=0o700, exist_ok=True)
        if lock_dir.is_symlink() or not lock_dir.is_dir():
            raise TaskStoreError("task lock path is not a regular directory")
        os.chmod(lock_dir, 0o700)

    def _read_unlocked(self) -> dict[str, Any]:
        if self.path.is_symlink():
            raise TaskStoreError("task data file must not be a symlink")
        if not self.path.exists():
            return _empty_data(self.project_id)
        if not self.path.is_file():
            raise TaskStoreError("task data file must be a regular non-symlink file")
        descriptor = None
        try:
            flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
            descriptor = os.open(self.path, flags)
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_size > self.max_bytes:
                raise TaskStoreError("task data exceeds the configured per-project size limit")
            chunks = []
            remaining = self.max_bytes + 1
            while remaining > 0:
                chunk = os.read(descriptor, min(64 * 1024, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            raw = b"".join(chunks)
            if len(raw) > self.max_bytes:
                raise TaskStoreError("task data exceeds the configured per-project size limit")
            data = json.loads(raw.decode("utf-8"))
        except FileNotFoundError:
            return _empty_data(self.project_id)
        except TaskStoreError:
            raise
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise TaskStoreError("task data is unreadable or invalid; refusing to replace it") from exc
        finally:
            if descriptor is not None:
                os.close(descriptor)
        self._validate_data(data)
        return data

    def _validate_data(self, data: Any) -> None:
        if not isinstance(data, dict):
            raise TaskStoreError("task data root must be an object")
        if set(data) != {"schema_version", "project_id", "revision", "updated_at", "tasks"}:
            raise TaskStoreError("task data fields do not match the current schema")
        if data.get("schema_version") != SCHEMA_VERSION:
            raise TaskStoreError(f"unsupported task data schema version: {data.get('schema_version')!r}")
        if data.get("project_id") != self.project_id:
            raise TaskStoreError("task data belongs to a different project root")
        revision = data.get("revision")
        tasks = data.get("tasks")
        if not isinstance(revision, int) or isinstance(revision, bool) or revision < 0:
            raise TaskStoreError("task store revision must be a non-negative integer")
        if data.get("updated_at") is not None and not isinstance(data.get("updated_at"), str):
            raise TaskStoreError("task store timestamp must be text or null")
        if not isinstance(tasks, list) or len(tasks) > MAX_TASKS:
            raise TaskStoreError(f"task list exceeds the {MAX_TASKS}-record limit")
        ids = set()
        for task in tasks:
            if not isinstance(task, dict) or not isinstance(task.get("id"), str) or not TASK_ID.fullmatch(task["id"]):
                raise TaskStoreError("task record has an invalid ID")
            if task["id"] in ids:
                raise TaskStoreError("task data contains duplicate IDs")
            ids.add(task["id"])
            required = {"title", "priority", "dependencies", "owner", "output", "acceptance",
                        "test_result", "evidence", "status", "blocker", "skip_reason",
                        "source_key_hash", "capture_group_hash", "supersedes", "superseded_by", "revision",
                        "created_at", "updated_at"}
            required.add("id")
            if set(task) != required:
                raise TaskStoreError("task record fields do not match the current schema")
            if not isinstance(task.get("status"), str) or task["status"] not in STATUSES:
                raise TaskStoreError("task record has an invalid status")
            _bounded_text(task["title"], "task title", maximum=MAX_TITLE_CHARS, required=True)
            _bounded_text(task["owner"], "task owner", maximum=120, required=True)
            for field in ("output", "acceptance", "blocker", "skip_reason"):
                _bounded_text(task[field], field, maximum=MAX_FIELD_CHARS,
                              required=(field == "blocker" and task["status"] == "BLOCKED")
                              or (field == "skip_reason" and task["status"] == "SKIPPED"))
            if not isinstance(task.get("priority"), str) or task["priority"] not in PRIORITIES:
                raise TaskStoreError("task record has an invalid priority")
            if not isinstance(task.get("test_result"), str) or task["test_result"] not in TEST_RESULTS:
                raise TaskStoreError("task record has an invalid test result")
            if not isinstance(task.get("dependencies"), list) or not isinstance(task.get("evidence"), list):
                raise TaskStoreError("task record dependencies and evidence must be arrays")
            _deps(task["dependencies"])
            supersedes = _deps(task.get("supersedes"))
            if task["id"] in task["dependencies"] or task["id"] in supersedes:
                raise TaskStoreError("task cannot depend on or supersede itself")
            _evidence_list(task["evidence"])
            if task.get("status") == "VERIFIED" and (
                not task.get("acceptance") or task.get("test_result") != "PASS"
                or not any(not PROPOSAL_HASH_REFERENCE.fullmatch(item) for item in task.get("evidence", []))
            ):
                raise TaskStoreError("verified task record lacks acceptance or passing test evidence")
            if task.get("status") == "BLOCKED" and not task.get("blocker"):
                raise TaskStoreError("blocked task record lacks a blocker")
            if task.get("status") == "SKIPPED" and not task.get("skip_reason"):
                raise TaskStoreError("skipped task record lacks a reason")
            if task.get("status") == "SUPERSEDED" and not task.get("superseded_by"):
                raise TaskStoreError("superseded task record lacks its replacement ID")
            if task.get("superseded_by") is not None and (
                not isinstance(task.get("superseded_by"), str) or not TASK_ID.fullmatch(task["superseded_by"])
            ):
                raise TaskStoreError("task record has an invalid replacement ID")
            if not isinstance(task.get("revision"), int) or isinstance(task.get("revision"), bool) or task["revision"] < 1:
                raise TaskStoreError("task record revision must be a positive integer")
            if not isinstance(task.get("created_at"), str) or not isinstance(task.get("updated_at"), str):
                raise TaskStoreError("task record timestamps must be text")
            if task.get("source_key_hash") is not None and not (
                isinstance(task.get("source_key_hash"), str) and SHA256.fullmatch(task["source_key_hash"])
            ):
                raise TaskStoreError("task record has an invalid idempotency key")
            if task.get("capture_group_hash") is not None and not (
                isinstance(task.get("capture_group_hash"), str) and SHA256.fullmatch(task["capture_group_hash"])
            ):
                raise TaskStoreError("task record has an invalid capture group key")
        for task in tasks:
            if any(dep not in ids for dep in task["dependencies"]):
                raise TaskStoreError("task data contains a missing dependency")
            if any(dep not in ids for dep in task["supersedes"]):
                raise TaskStoreError("task data contains a missing supersession reference")
            if task.get("superseded_by") is not None and task["superseded_by"] not in ids:
                raise TaskStoreError("task data contains a missing replacement task")
        self._validate_acyclic(tasks)

    @staticmethod
    def _validate_acyclic(tasks: Sequence[Mapping[str, Any]]) -> None:
        indegree = {task["id"]: len(task.get("dependencies", [])) for task in tasks}
        dependants = {task_id: [] for task_id in indegree}
        for task in tasks:
            for dependency in task.get("dependencies", []):
                dependants[dependency].append(task["id"])
        ready = [task_id for task_id, count in indegree.items() if count == 0]
        visited = 0
        cursor = 0
        while cursor < len(ready):
            task_id = ready[cursor]
            cursor += 1
            visited += 1
            for dependant in dependants[task_id]:
                indegree[dependant] -= 1
                if indegree[dependant] == 0:
                    ready.append(dependant)
        if visited != len(indegree):
            raise TaskStoreError("task dependencies contain a cycle")

    def _write_unlocked(self, data: dict[str, Any]) -> None:
        self._validate_data(data)
        payload = (json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        if len(payload) > self.max_bytes:
            raise TaskStoreError("task update would exceed the configured per-project size limit")
        if self.path.is_symlink():
            raise TaskStoreError("task data file cannot be a symlink")
        descriptor, temporary = tempfile.mkstemp(prefix=".aec-task-", dir=self.home)
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(descriptor, 0o600)
            else:
                os.chmod(temporary, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            try:
                directory = os.open(self.home, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            except OSError:
                pass
        except OSError as exc:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise TaskStoreError(f"atomic task update failed: {exc}") from exc

    def _locked(self):
        self._prepare_home()
        return file_lock(self.lock_path)

    def snapshot(self) -> dict[str, Any]:
        """Return a validated copy without creating a missing store file."""
        if self.home.is_symlink():
            raise TaskStoreError("task storage directory cannot be a symlink")
        if not self.home.exists():
            return _empty_data(self.project_id)
        if not self.home.is_dir():
            raise TaskStoreError("task storage path is not a directory")
        with self._locked():
            return json.loads(json.dumps(self._read_unlocked(), ensure_ascii=False))

    def list_tasks(self, *, include_archived: bool = False) -> dict[str, Any]:
        data = self.snapshot()
        if include_archived:
            return data
        data["tasks"] = [task for task in data["tasks"] if task["status"] != "ARCHIVED"]
        return data

    def create_task(
        self,
        title: str,
        *,
        priority: str = "NORMAL",
        dependencies: Sequence[str] = (),
        owner: str = "coordinator",
        output: str = "",
        acceptance: str = "",
        source_key: str | None = None,
        capture_group_key: str | None = None,
        supersedes: Sequence[str] = (),
        expected_revision: int | None = None,
    ) -> tuple[dict[str, Any], int, bool]:
        title = _bounded_text(title, "task title", maximum=MAX_TITLE_CHARS, required=True)
        owner = _bounded_text(owner, "task owner", maximum=120, required=True)
        output = _bounded_text(output, "expected output", maximum=MAX_FIELD_CHARS)
        acceptance = _bounded_text(acceptance, "acceptance criteria", maximum=MAX_FIELD_CHARS)
        if not isinstance(priority, str) or priority not in PRIORITIES:
            raise TaskStoreError("priority must be LOW, NORMAL, HIGH, or URGENT")
        dependency_ids = _deps(dependencies)
        supersedes_ids = _deps(supersedes)
        if source_key is not None and (not isinstance(source_key, str) or not source_key or len(source_key) > 512):
            raise TaskStoreError("idempotency key must be non-empty text of at most 512 characters")
        if capture_group_key is not None and (
            not isinstance(capture_group_key, str) or not capture_group_key or len(capture_group_key) > 512
        ):
            raise TaskStoreError("capture group key must be non-empty text of at most 512 characters")
        if expected_revision is not None and (
            not isinstance(expected_revision, int) or isinstance(expected_revision, bool) or expected_revision < 0
        ):
            raise TaskStoreError("expected revision must be a non-negative integer")
        source_hash = hashlib.sha256(source_key.encode("utf-8")).hexdigest() if source_key else None
        group_hash = hashlib.sha256(capture_group_key.encode("utf-8")).hexdigest() if capture_group_key else None
        with self._locked():
            data = self._read_unlocked()
            if expected_revision is not None and expected_revision != data["revision"]:
                raise RevisionConflict(f"expected revision {expected_revision}; current revision is {data['revision']}")
            if source_hash:
                existing = next((task for task in data["tasks"]
                                 if task.get("source_key_hash") == source_hash
                                 and task["status"] not in {"ARCHIVED", "SUPERSEDED"}), None)
                if existing:
                    return json.loads(json.dumps(existing, ensure_ascii=False)), data["revision"], False
            if len(data["tasks"]) >= MAX_TASKS:
                raise TaskStoreError(f"task store already contains the {MAX_TASKS}-record limit")
            task_ids = {task["id"] for task in data["tasks"]}
            if any(dep not in task_ids for dep in dependency_ids):
                raise TaskStoreError("every dependency must refer to an existing task in this project")
            if any(item not in task_ids or item == "" for item in supersedes_ids):
                raise TaskStoreError("every superseded task must refer to an existing task in this project")
            if any(item in {"VERIFIED", "ARCHIVED", "SUPERSEDED"} for item in
                   (next(task["status"] for task in data["tasks"] if task["id"] == old_id)
                    for old_id in supersedes_ids)):
                raise TaskStoreError("completed, archived, or already superseded tasks cannot be replaced")
            now = _utc_now()
            task_id = "atm_" + uuid.uuid4().hex[:16]
            if task_id in task_ids:
                raise TaskStoreError("task ID collision; retry the creation")
            task = {
                "id": task_id, "title": title, "priority": priority,
                "dependencies": dependency_ids, "owner": owner, "output": output,
                "acceptance": acceptance, "test_result": "NOT_RUN", "evidence": [],
                "status": "PENDING", "blocker": "", "skip_reason": "",
                "source_key_hash": source_hash, "capture_group_hash": group_hash,
                "supersedes": supersedes_ids,
                "superseded_by": None, "revision": 1, "created_at": now, "updated_at": now,
            }
            if any(dep == task_id for dep in dependency_ids):
                raise TaskStoreError("a task cannot depend on itself")
            if supersedes_ids:
                for prior in data["tasks"]:
                    if prior["id"] in supersedes_ids:
                        prior.update(status="SUPERSEDED", superseded_by=task_id,
                                     updated_at=now, revision=prior["revision"] + 1)
                    elif prior["status"] in {"PENDING", "IN_PROGRESS"} and any(
                        dep in supersedes_ids for dep in prior["dependencies"]
                    ):
                        prior.update(status="BLOCKED", blocker=f"dependency superseded by {task_id}",
                                     updated_at=now, revision=prior["revision"] + 1)
            data["tasks"].append(task)
            data["revision"] += 1
            data["updated_at"] = now
            self._write_unlocked(data)
            return json.loads(json.dumps(task, ensure_ascii=False)), data["revision"], True

    def import_tasks(
        self,
        titles: Sequence[str],
        *,
        source_key: str,
        capture_group_key: str | None = None,
        supersede_previous: bool = False,
        priority: str = "NORMAL",
        owner: str = "coordinator",
        output: str = "",
        acceptance: str = "",
        expected_revision: int | None = None,
    ) -> tuple[list[dict[str, Any]], int, int, int]:
        """Import an ordered list atomically; hash replay keys and retain superseded items."""
        if not isinstance(titles, (list, tuple)) or not 1 <= len(titles) <= MAX_IMPORTED_TASKS:
            raise TaskStoreError(f"task import must contain 1 to {MAX_IMPORTED_TASKS} task titles")
        clean_titles = [_bounded_text(title, "task title", maximum=MAX_TITLE_CHARS, required=True)
                        for title in titles]
        if len({title.casefold() for title in clean_titles}) != len(clean_titles):
            raise TaskStoreError("task import contains duplicate titles")
        source_key = _bounded_text(source_key, "idempotency key", maximum=512, required=True)
        owner = _bounded_text(owner, "task owner", maximum=120, required=True)
        output = _bounded_text(output, "expected output", maximum=MAX_FIELD_CHARS)
        acceptance = _bounded_text(acceptance, "acceptance criteria", maximum=MAX_FIELD_CHARS)
        if not isinstance(priority, str) or priority not in PRIORITIES:
            raise TaskStoreError("priority must be LOW, NORMAL, HIGH, or URGENT")
        if capture_group_key is not None:
            capture_group_key = _bounded_text(capture_group_key, "capture group key", maximum=512, required=True)
        if supersede_previous and capture_group_key is None:
            raise TaskStoreError("superseding a prior task list requires a capture group")
        if expected_revision is not None and (
            not isinstance(expected_revision, int) or isinstance(expected_revision, bool) or expected_revision < 0
        ):
            raise TaskStoreError("expected revision must be a non-negative integer")
        group_hash = hashlib.sha256(capture_group_key.encode("utf-8")).hexdigest() if capture_group_key else None
        identity_scope = capture_group_key or source_key
        source_hashes = [hashlib.sha256(
            f"{identity_scope}\0{index}\0{title.casefold()}".encode("utf-8")
        ).hexdigest() for index, title in enumerate(clean_titles)]
        with self._locked():
            data = self._read_unlocked()
            if expected_revision is not None and expected_revision != data["revision"]:
                raise RevisionConflict(f"expected revision {expected_revision}; current revision is {data['revision']}")
            existing_by_hash = {task["source_key_hash"]: task for task in data["tasks"]
                                if task.get("source_key_hash") and task["status"] not in {"ARCHIVED", "SUPERSEDED"}}
            imported = [existing_by_hash.get(source_hash) for source_hash in source_hashes]
            new_count = sum(task is None for task in imported)
            if len(data["tasks"]) + new_count > MAX_TASKS:
                raise TaskStoreError(f"task store would exceed the {MAX_TASKS}-record limit")
            now = _utc_now()
            new_tasks = []
            for title, source_hash, prior in zip(clean_titles, source_hashes, imported):
                if prior is not None:
                    continue
                new_tasks.append({
                    "id": "atm_" + uuid.uuid4().hex[:16], "title": title, "priority": priority,
                    "dependencies": [], "owner": owner, "output": output, "acceptance": acceptance,
                    "test_result": "NOT_RUN", "evidence": [], "status": "PENDING",
                    "blocker": "", "skip_reason": "", "source_key_hash": source_hash,
                    "capture_group_hash": group_hash, "supersedes": [], "superseded_by": None,
                    "revision": 1, "created_at": now, "updated_at": now,
                })
            target_tasks = [task for task in imported if task is not None] + new_tasks
            target_ids = {task["id"] for task in target_tasks}
            superseded = 0
            if supersede_previous:
                old_ids = {task["id"] for task in data["tasks"]
                           if task.get("capture_group_hash") == group_hash
                           and task["status"] in {"PENDING", "IN_PROGRESS", "BLOCKED"}
                           and task["id"] not in target_ids}
                replacement_id = (new_tasks[0]["id"] if new_tasks else target_tasks[0]["id"])
                if new_tasks and old_ids:
                    new_tasks[0]["supersedes"] = sorted(old_ids)
                for prior in data["tasks"]:
                    if prior["id"] in old_ids:
                        prior.update(status="SUPERSEDED", superseded_by=replacement_id,
                                     blocker="", updated_at=now, revision=prior["revision"] + 1)
                        superseded += 1
                    elif prior["status"] in {"PENDING", "IN_PROGRESS"} and any(
                        dep in old_ids for dep in prior["dependencies"]
                    ):
                        prior.update(status="BLOCKED", blocker=f"dependency superseded by {replacement_id}",
                                     updated_at=now, revision=prior["revision"] + 1)
            if new_tasks or superseded:
                data["tasks"].extend(new_tasks)
                data["revision"] += 1
                data["updated_at"] = now
                self._write_unlocked(data)
            imported_by_hash = {task["source_key_hash"]: task for task in data["tasks"]
                                if task.get("source_key_hash")}
            result = [json.loads(json.dumps(imported_by_hash[source_hash], ensure_ascii=False))
                      for source_hash in source_hashes]
            return result, data["revision"], new_count, superseded

    def update_task(
        self,
        task_id: str,
        *,
        expected_revision: int,
        **updates: Any,
    ) -> tuple[dict[str, Any], int]:
        if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id):
            raise TaskStoreError("task ID is invalid")
        if not isinstance(expected_revision, int) or isinstance(expected_revision, bool) or expected_revision < 0:
            raise TaskStoreError("an expected store revision is required")
        allowed = {"title", "priority", "dependencies", "owner", "output", "acceptance",
                   "test_result", "evidence", "status", "blocker", "skip_reason"}
        unknown = sorted(set(updates) - allowed)
        if unknown:
            raise TaskStoreError("unsupported task fields: " + ", ".join(unknown))
        if not updates:
            raise TaskStoreError("task update has no fields")
        with self._locked():
            data = self._read_unlocked()
            if expected_revision != data["revision"]:
                raise RevisionConflict(f"expected revision {expected_revision}; current revision is {data['revision']}")
            task = next((item for item in data["tasks"] if item["id"] == task_id), None)
            if task is None:
                raise TaskStoreError("task ID does not exist in this project")
            if task["status"] in {"ARCHIVED", "SUPERSEDED"}:
                raise TaskStoreError("archived or superseded tasks are immutable")
            normalized = dict(updates)
            if "title" in normalized:
                normalized["title"] = _bounded_text(normalized["title"], "task title", maximum=MAX_TITLE_CHARS, required=True)
            if "owner" in normalized:
                normalized["owner"] = _bounded_text(normalized["owner"], "task owner", maximum=120, required=True)
            for field in ("output", "acceptance", "blocker", "skip_reason"):
                if field in normalized:
                    normalized[field] = _bounded_text(normalized[field], field, maximum=MAX_FIELD_CHARS,
                                                      required=field in {"blocker", "skip_reason"})
            if "priority" in normalized and (
                not isinstance(normalized["priority"], str) or normalized["priority"] not in PRIORITIES
            ):
                raise TaskStoreError("priority must be LOW, NORMAL, HIGH, or URGENT")
            if "dependencies" in normalized:
                normalized["dependencies"] = _deps(normalized["dependencies"])
                if any(dep not in {item["id"] for item in data["tasks"]} for dep in normalized["dependencies"]):
                    raise TaskStoreError("every dependency must refer to an existing task in this project")
            if "test_result" in normalized and (
                not isinstance(normalized["test_result"], str) or normalized["test_result"] not in TEST_RESULTS
            ):
                raise TaskStoreError("test_result must be NOT_RUN, PASS, FAIL, or NOT_APPLICABLE")
            if "evidence" in normalized:
                normalized["evidence"] = _evidence_list(normalized["evidence"])
            content_changed = any(key in normalized and normalized[key] != task[key]
                                  for key in ("title", "dependencies", "acceptance"))
            was_verified = task["status"] == "VERIFIED"
            new_status = normalized.get("status", task["status"])
            if not isinstance(new_status, str) or new_status not in STATUSES or new_status == "SUPERSEDED":
                raise TaskStoreError("task status is invalid or reserved for supersession")
            if was_verified and content_changed and "status" in normalized and new_status != "PENDING":
                raise TaskStoreError("changing a verified task requires reopening it as PENDING for fresh verification")
            if new_status in {"IN_PROGRESS", "VERIFIED"}:
                current_dependencies = normalized.get("dependencies", task["dependencies"])
                states = {item["id"]: item["status"] for item in data["tasks"]}
                if any(states.get(dep) != "VERIFIED" for dep in current_dependencies):
                    raise TaskStoreError("task dependencies must be VERIFIED before this task can advance")
            if new_status == "BLOCKED" and not normalized.get("blocker", task.get("blocker", "")):
                raise TaskStoreError("BLOCKED tasks require a concise blocker")
            if new_status == "SKIPPED" and not normalized.get("skip_reason", task.get("skip_reason", "")):
                raise TaskStoreError("SKIPPED tasks require an explicit reason")
            if new_status == "VERIFIED":
                evidence = normalized.get("evidence", task["evidence"])
                test_result = normalized.get("test_result", task["test_result"])
                acceptance = normalized.get("acceptance", task["acceptance"])
                if not acceptance or test_result != "PASS" or not any(
                    not PROPOSAL_HASH_REFERENCE.fullmatch(item) for item in evidence
                ):
                    raise TaskStoreError("VERIFIED tasks require acceptance criteria, passing test evidence, and an evidence reference")
            task.update(normalized)
            if was_verified and content_changed:
                task.update(status="PENDING", test_result="NOT_RUN", evidence=[], blocker="", skip_reason="")
            elif "status" in normalized and new_status != "BLOCKED":
                task["blocker"] = ""
            if "status" in normalized and new_status != "SKIPPED":
                task["skip_reason"] = ""
            now = _utc_now()
            task["revision"] += 1
            task["updated_at"] = now
            data["revision"] += 1
            data["updated_at"] = now
            self._validate_data(data)
            self._write_unlocked(data)
            return json.loads(json.dumps(task, ensure_ascii=False)), data["revision"]

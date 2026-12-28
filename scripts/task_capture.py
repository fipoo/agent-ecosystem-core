"""Bounded, session-scoped task-list capture for AEC prompt hooks.

Only task titles and opaque hashes are persisted. Prompt text and session IDs
never enter the task store.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

try:
    from .graphify_registry import load_registry
    from .task_store import MAX_IMPORTED_TASKS, MAX_TITLE_CHARS, TaskStore, TaskStoreError
except ImportError:  # scripts/aec adds scripts/ to sys.path.
    from graphify_registry import load_registry
    from task_store import MAX_IMPORTED_TASKS, MAX_TITLE_CHARS, TaskStore, TaskStoreError


_LIST_ITEM = re.compile(r"^\s*(?:\d{1,2}[.)]|[-*•])\s+(.+?)\s*$")
_NEGATIVE_CAPTURE = re.compile(
    r"(?:\b(?:do not|don't|dont|never)\s+(?:create|save|store|capture|import)\s+(?:any\s+)?(?:tasks?|task list)\b|"
    r"\b(?:jangan|tidak usah|enggak usah|gak usah)\s+(?:buat|bikin|simpan|catat|capture|import)\s+(?:daftar\s+)?(?:tasks?|task list|tugas)\b)",
    re.IGNORECASE,
)
_EXPLICIT_TASK_LIST = re.compile(
    r"\b(?:tasks?|task list|task daftar|daftar task|daftar tugas|work items?)\b",
    re.IGNORECASE,
)
_ACTION = re.compile(
    r"\b(?:add|analy[sz]e|archive|audit|build|capture|check|complete|create|debug|document|"
    r"enhance|execute|fix|implement|improve|index|install|integrate|investigate|make|map|"
    r"measure|optimi[sz]e|prepare|publish|read|remove|repair|review|run|set|sync|test|"
    r"update|verify|write|buat|bikin|cek|cari|catat|jalankan|kerjakan|lengkapi|lakukan|"
    r"pasang|pastikan|perbaiki|perbarui|petakan|siapkan|sinkronkan|tambah|uji|ubah|"
    r"validasi|verifikasi|selesaikan|hapus|analisis|optimalkan)\b",
    re.IGNORECASE,
)
_NEGATIVE_ITEM = re.compile(r"^(?:jangan\b|tidak\b|do not\b|don't\b|dont\b|no\b)", re.IGNORECASE)
_CORRECTION = re.compile(
    r"\b(?:actually|instead|correction|revise|replace|amend|change the previous|"
    r"revisi|ubah|ganti|koreksi|sebelumnya\s+(?:ganti|ubah)|yang benar)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ParsedTaskList:
    titles: tuple[str, ...]
    correction_requested: bool
    prompt_sha256: str


def parse_task_list(prompt: str) -> ParsedTaskList | None:
    """Parse one bounded ordered or bullet task list without retaining its prompt."""
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 32_000:
        return None
    if _NEGATIVE_CAPTURE.search(prompt):
        return None

    titles: list[str] = []
    started = False
    for line in prompt.splitlines():
        match = _LIST_ITEM.match(line)
        if match:
            started = True
            title = " ".join(match.group(1).split()).strip(" \t`*_~")
            if not title or len(title) > MAX_TITLE_CHARS or _NEGATIVE_ITEM.match(title):
                return None
            titles.append(title)
            if len(titles) > MAX_IMPORTED_TASKS:
                return None
            continue
        if started and line.strip():
            break

    if not titles:
        return None
    explicit = bool(_EXPLICIT_TASK_LIST.search(prompt))
    if len(titles) == 1 and not explicit:
        return None
    if not explicit and not all(_ACTION.search(title) for title in titles):
        return None

    normalized_prompt = "\n".join(" ".join(line.split()) for line in prompt.splitlines()).strip()
    return ParsedTaskList(
        tuple(titles), bool(_CORRECTION.search(prompt)),
        hashlib.sha256(normalized_prompt.encode("utf-8")).hexdigest(),
    )


def _registered_roots(registry: Mapping[str, object]) -> list[Path]:
    rows = registry.get("roots", [])
    if not isinstance(rows, list):
        raise TaskStoreError("Graphify registry roots are invalid")
    roots = []
    for row in rows:
        raw = row.get("root_path") if isinstance(row, Mapping) else None
        if isinstance(raw, str) and raw:
            roots.append(Path(raw).expanduser().resolve(strict=False))
    return roots


def capture_prompt_tasks(
    client: str,
    payload: Mapping[str, object],
    graphify_preflight: Mapping[str, object],
    *,
    aec_home: str | Path,
    registered_roots: Sequence[str | Path] | None = None,
    state_home: str | Path | None = None,
) -> dict[str, object] | None:
    """Capture a current prompt list only after a fresh selected-root Graphify gate."""
    prompt = payload.get("prompt", payload.get("user_prompt", ""))
    parsed = parse_task_list(prompt) if isinstance(prompt, str) else None
    if parsed is None:
        return None
    if client not in {"codex", "claude"}:
        return {"status": "BLOCKED", "reason": "unsupported client identity"}

    raw_root = graphify_preflight.get("root")
    try:
        root = Path(raw_root).expanduser().resolve(strict=True) if isinstance(raw_root, str) else None
    except (OSError, RuntimeError, ValueError):
        root = None
    if root is None or graphify_preflight.get("status") != "READY":
        return {"status": "BLOCKED", "reason": "selected-root Graphify is not READY"}
    if graphify_preflight.get("freshness") != "CURRENT":
        return {"status": "BLOCKED", "reason": "selected-root Graphify is not CURRENT"}
    parent = graphify_preflight.get("parent_index")
    if not isinstance(parent, Mapping) or parent.get("status") != "CURRENT":
        return {"status": "BLOCKED", "reason": "Graphify parent index is not CURRENT"}
    for field in ("pending_indexed_sources", "pending_semantic_documents"):
        pending = graphify_preflight.get(field)
        if not isinstance(pending, list) or pending:
            return {"status": "BLOCKED", "reason": "Graphify coverage has pending sources"}

    session_id = payload.get("session_id", payload.get("sessionId"))
    if not isinstance(session_id, str) or not session_id.strip() or len(session_id) > 512:
        return {"status": "SESSION_UNAVAILABLE", "reason": "client event has no stable session ID"}
    session_id = " ".join(session_id.split())

    try:
        roots = list(registered_roots) if registered_roots is not None else _registered_roots(load_registry())
        canonical_roots = [Path(item).expanduser().resolve(strict=False) for item in roots]
        if root not in canonical_roots:
            return {"status": "BLOCKED", "reason": "selected project is not explicitly registered"}
        store = TaskStore(root, aec_home=aec_home, state_home=state_home,
                          registered_roots=canonical_roots)
        session_hash = hashlib.sha256(f"{client}\0{session_id}".encode("utf-8")).hexdigest()
        source_key = f"{client}:{session_hash}:{parsed.prompt_sha256}"
        tasks, revision, created, superseded = store.import_tasks(
            parsed.titles, source_key=source_key,
            capture_group_key=f"{client}:{session_hash}",
            supersede_previous=parsed.correction_requested,
        )
    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        return {"status": "BLOCKED", "reason": str(exc)[:180]}

    return {
        "status": "CAPTURED", "task_count": len(tasks), "created_count": created,
        "superseded_count": superseded, "store_revision": revision,
        "task_ids": [task["id"] for task in tasks],
        "grounding_status": graphify_preflight.get("grounded_status", "UNKNOWN"),
    }


def render_capture_note(result: Mapping[str, object]) -> str:
    status = result.get("status")
    if status == "CAPTURED":
        created = result.get("created_count", 0)
        superseded = result.get("superseded_count", 0)
        return f"AEC task list stored: {result.get('task_count', 0)} items; {created} new, {superseded} superseded."
    if status == "SESSION_UNAVAILABLE":
        return "AEC task list detected but not saved; this client event has no stable session ID. Use `aec task import --project ROOT --input -`."
    reason = str(result.get("reason", "task list capture was refused"))[:180]
    return "AEC task list detected but not saved: " + reason + "."

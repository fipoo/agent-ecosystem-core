"""Build bounded, client-owned task packets and validate worker proposals.

This module never dispatches workers or marks tasks complete. Dispatch belongs
to the active client; the coordinator owns proposal review and verification.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import PurePosixPath
from typing import Any, Mapping, Sequence


MAX_PACKET_TASKS = 8
MAX_PACKET_BYTES = 12 * 1024
MAX_WORKERS = 3
MAX_POINTERS = 12
MAX_FILES_PER_TASK = 32
_TASK_ID = re.compile(r"^atm_[a-f0-9]{16}$")


class TaskCoordinationError(ValueError):
    """A coordination packet or worker proposal violates its bounded contract."""


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _text(value: Any, name: str, maximum: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise TaskCoordinationError(f"{name} must be text")
    result = " ".join(value.split())
    if required and not result:
        raise TaskCoordinationError(f"{name} cannot be empty")
    if len(result) > maximum or "\x00" in result:
        raise TaskCoordinationError(f"{name} exceeds its bounded text contract")
    return result


def _safe_relative_file(value: Any) -> str:
    raw = _text(value, "owned file", 512, required=True).replace("\\", "/")
    path = PurePosixPath(raw)
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in raw.split("/")):
        raise TaskCoordinationError("owned files must be normalized project-relative paths")
    if re.match(r"^[A-Za-z]:", raw):
        raise TaskCoordinationError("owned files cannot be drive-qualified paths")
    return str(path)


def _file_list(value: Any, name: str) -> list[str]:
    if not isinstance(value, (list, tuple)) or len(value) > MAX_FILES_PER_TASK:
        raise TaskCoordinationError(f"{name} must contain at most {MAX_FILES_PER_TASK} paths")
    files = [_safe_relative_file(item) for item in value]
    if len(files) != len(set(files)):
        raise TaskCoordinationError(f"{name} contains duplicate paths")
    return files


def _paths_overlap(left: str, right: str) -> bool:
    return left == right or left.startswith(right.rstrip("/") + "/") or right.startswith(left.rstrip("/") + "/")


def _worker_capability(resolution: Mapping[str, Any]) -> tuple[bool, int | None, Mapping[str, Any] | None]:
    rows = resolution.get("results", [])
    if not isinstance(rows, list):
        return False, None, None
    delegate = next((row for row in rows if isinstance(row, Mapping) and row.get("id") == "ai.delegate"), None)
    session = resolution.get("session")
    capacity = session.get("max_concurrent_workers") if isinstance(session, Mapping) else None
    if not isinstance(capacity, int) or isinstance(capacity, bool) or not 1 <= capacity <= MAX_WORKERS:
        capacity = None
    return bool(delegate and delegate.get("status") == "READY"), capacity, session if isinstance(session, Mapping) else None


def build_task_packet(
    snapshot: Mapping[str, Any],
    task_ids: Sequence[str],
    *,
    graph: Mapping[str, Any],
    capability: Mapping[str, Any],
    requested_workers: int = 1,
    owned_files: Mapping[str, Sequence[str]] | None = None,
    source_pointers: Sequence[str] = (),
) -> dict[str, Any]:
    """Create a compact packet with a fail-closed worker plan and stable ID."""
    if isinstance(requested_workers, bool) or not isinstance(requested_workers, int) or not 1 <= requested_workers <= MAX_WORKERS:
        raise TaskCoordinationError(f"requested_workers must be between 1 and {MAX_WORKERS}")
    if isinstance(task_ids, (str, bytes)) or not isinstance(task_ids, Sequence) or not 1 <= len(task_ids) <= MAX_PACKET_TASKS:
        raise TaskCoordinationError(f"select 1 to {MAX_PACKET_TASKS} task IDs")
    if len(set(task_ids)) != len(task_ids) or any(not isinstance(task_id, str) or not _TASK_ID.fullmatch(task_id) for task_id in task_ids):
        raise TaskCoordinationError("task IDs must be unique valid AEC task IDs")
    rows = snapshot.get("tasks")
    if not isinstance(rows, list):
        raise TaskCoordinationError("task snapshot has no task list")
    task_map = {task.get("id"): task for task in rows if isinstance(task, Mapping)}
    selected = [task_map.get(task_id) for task_id in task_ids]
    if any(not isinstance(task, Mapping) for task in selected):
        raise TaskCoordinationError("every selected task must exist in the current project store")
    selected_map = {task["id"]: task for task in selected}
    selected_set = set(selected_map)
    remaining = list(task_ids)
    ordered_ids: list[str] = []
    while remaining:
        ready_id = next((task_id for task_id in remaining
                         if all(dep not in selected_set or dep in ordered_ids
                                for dep in selected_map[task_id].get("dependencies", []))), None)
        if ready_id is None:
            raise TaskCoordinationError("selected task dependencies cannot be ordered")
        ordered_ids.append(ready_id)
        remaining.remove(ready_id)
    task_ids = ordered_ids
    selected = [selected_map[task_id] for task_id in task_ids]
    if any(task.get("status") not in {"PENDING", "IN_PROGRESS"} for task in selected):
        raise TaskCoordinationError("only pending or in-progress tasks can receive a coordination packet")

    if owned_files is None:
        owned_files = {}
    if not isinstance(owned_files, Mapping) or any(task_id not in selected_set for task_id in owned_files):
        raise TaskCoordinationError("owned file paths must name only tasks selected for this packet")
    normalized_files = {task_id: _file_list(owned_files.get(task_id, []), "owned files") for task_id in task_ids}
    normalized_sources = []
    if isinstance(source_pointers, (str, bytes)) or not isinstance(source_pointers, Sequence) or len(source_pointers) > MAX_POINTERS:
        raise TaskCoordinationError(f"source pointers must contain at most {MAX_POINTERS} references")
    for pointer in source_pointers:
        normalized = _text(pointer, "source pointer", 512, required=True)
        if "\n" in normalized or "\r" in normalized:
            raise TaskCoordinationError("source pointers must be single-line")
        if normalized not in normalized_sources:
            normalized_sources.append(normalized)

    task_rows: list[dict[str, Any]] = []
    unresolved_dependencies: list[dict[str, str]] = []
    internal_dependency = False
    for task in selected:
        dependencies = task.get("dependencies", [])
        if not isinstance(dependencies, list):
            raise TaskCoordinationError("task dependencies must be a list")
        for dependency_id in dependencies:
            dependency = task_map.get(dependency_id)
            if not isinstance(dependency, Mapping):
                raise TaskCoordinationError("task dependency is missing from the project store")
            if dependency_id in selected_set:
                internal_dependency = True
            elif dependency.get("status") != "VERIFIED":
                unresolved_dependencies.append({"task_id": task["id"], "dependency_id": dependency_id,
                                                "status": str(dependency.get("status", "UNKNOWN"))})
        evidence = task.get("evidence", [])
        if not isinstance(evidence, list):
            raise TaskCoordinationError("task evidence pointers must be a list")
        pointers = []
        for pointer in evidence[:MAX_POINTERS]:
            value = _text(pointer, "task evidence pointer", 512, required=True)
            if value not in pointers:
                pointers.append(value)
        for pointer in normalized_sources:
            if pointer not in pointers:
                pointers.append(pointer)
        task_rows.append({
            "id": task["id"],
            "revision": task.get("revision"),
            "title": _text(task.get("title"), "task title", 500, required=True),
            "status": task["status"],
            "priority": task.get("priority", "NORMAL"),
            "owner": _text(task.get("owner", "coordinator"), "task owner", 120, required=True),
            "dependencies": list(dependencies),
            "expected_output": _text(task.get("output", ""), "expected output", 2000),
            "acceptance": _text(task.get("acceptance", ""), "acceptance", 2000),
            "evidence_refs": pointers[:MAX_POINTERS],
            "owned_files": normalized_files[task["id"]],
        })

    graph_ready = (
        graph.get("status") == "READY" and graph.get("freshness") == "CURRENT"
        and graph.get("grounding_status") == "READY"
        and not graph.get("pending_indexed_sources") and not graph.get("pending_semantic_documents")
        and isinstance(graph.get("graph_sha256"), str)
    )
    delegate_ready, capacity, session = _worker_capability(capability)
    have_source_pointers = bool(normalized_sources)
    have_file_ownership = all(normalized_files[task_id] for task_id in task_ids)
    path_conflict = any(
        _paths_overlap(left_path, right_path)
        for index, left_id in enumerate(task_ids)
        for right_id in task_ids[index + 1:]
        for left_path in normalized_files[left_id]
        for right_path in normalized_files[right_id]
    )

    blockers: list[str] = []
    if unresolved_dependencies:
        blockers.append("one or more dependencies are not VERIFIED")
    if not graph_ready:
        blockers.append("selected-root Graphify grounding is not READY/CURRENT")
    if not delegate_ready:
        blockers.append("fresh active-client ai.delegate evidence is unavailable")
    if capacity is None:
        blockers.append("active client did not report a worker capacity")
    if not have_source_pointers:
        blockers.append("no task-relevant verified source pointer is recorded")
    if not have_file_ownership:
        blockers.append("one or more tasks lack explicit file ownership")

    mode = "COORDINATOR_ONLY"
    worker_limit = 0
    if not unresolved_dependencies and graph_ready and delegate_ready and capacity is not None and have_source_pointers and have_file_ownership:
        worker_limit = min(requested_workers, capacity, len(task_ids), MAX_WORKERS)
        if worker_limit >= 2 and len(task_ids) >= 2 and not internal_dependency and not path_conflict:
            mode = "BOUNDED_NATIVE_PARALLEL"
        else:
            mode = "NATIVE_SEQUENTIAL"
            worker_limit = 1
            if path_conflict:
                blockers.append("overlapping file ownership requires sequential coordinator integration")
            if internal_dependency:
                blockers.append("selected task dependencies require sequential execution")
    elif unresolved_dependencies:
        mode = "BLOCKED_DEPENDENCIES"

    model = session.get("model") if isinstance(session, Mapping) else None
    effort = session.get("effort") if isinstance(session, Mapping) else None
    client = session.get("client") if isinstance(session, Mapping) else None
    packet: dict[str, Any] = {
        "schema_version": 1,
        "status": "BLOCKED" if unresolved_dependencies else "READY",
        "project_id": snapshot.get("project_id"),
        "store_revision": snapshot.get("revision"),
        "execution_mode": mode,
        "worker_limit": worker_limit,
        "requested_workers": requested_workers,
        "capability_evidence": "CALLER_REPORTED_NOT_INDEPENDENTLY_VERIFIED" if delegate_ready else "NOT_VERIFIED",
        "client_session": {
            "client": client,
            "surface": session.get("surface") if isinstance(session, Mapping) else None,
            "model": model,
            "model_evidence": "CALLER_REPORTED" if model else "UNVERIFIED",
            "effort": effort,
            "effort_evidence": "CALLER_REPORTED" if effort else "UNVERIFIED",
        },
        "graphify": {
            "status": graph.get("status"),
            "grounding_status": graph.get("grounding_status"),
            "freshness": graph.get("freshness"),
            "graph_sha256": graph.get("graph_sha256"),
            "parent_graph_sha256": graph.get("parent_graph_sha256"),
            "query": _text(graph.get("query", ""), "Graphify query", 512),
            "query_seed": graph.get("query_seed"),
        },
        "tasks": task_rows,
        "source_pointers": normalized_sources,
        "unresolved_dependencies": unresolved_dependencies,
        "blockers": blockers,
        "constraints": [
            "client owns dispatch, model, effort, provider, tools, and permissions",
            "use the native aec-worker role without a conflicting model override",
            "worker output is a proposal; coordinator runs tests and records actual evidence",
            "no worker may write outside its listed files; do not persist raw prompts or transcripts",
        ],
    }
    serialized = _json_bytes(packet)
    if len(serialized) > MAX_PACKET_BYTES:
        raise TaskCoordinationError(f"coordination packet exceeds the {MAX_PACKET_BYTES}-byte limit; select fewer tasks or shorter evidence")
    packet["packet_id"] = hashlib.sha256(serialized).hexdigest()
    return packet


def reconcile_worker_proposal(
    packet: Mapping[str, Any],
    proposal: Mapping[str, Any],
    *,
    seen_proposal_hashes: Sequence[str] = (),
) -> dict[str, Any]:
    """Check a worker proposal against packet scope without accepting its tests."""
    if not isinstance(packet, Mapping) or not isinstance(proposal, Mapping):
        raise TaskCoordinationError("packet and proposal must be JSON objects")
    packet_id = packet.get("packet_id")
    if not isinstance(packet_id, str) or not re.fullmatch(r"[a-f0-9]{64}", packet_id):
        raise TaskCoordinationError("packet has no stable packet ID")
    packet_body = {key: value for key, value in packet.items() if key != "packet_id"}
    if hashlib.sha256(_json_bytes(packet_body)).hexdigest() != packet_id:
        raise TaskCoordinationError("packet content does not match its stable packet ID")
    if set(proposal) != {"packet_id", "state", "items", "blocker"}:
        raise TaskCoordinationError("proposal fields do not match the bounded worker contract")
    if proposal.get("packet_id") != packet_id:
        return {"status": "REJECTED", "reason": "proposal packet ID does not match the current task packet"}
    if packet.get("execution_mode") not in {"NATIVE_SEQUENTIAL", "BOUNDED_NATIVE_PARALLEL"}:
        return {"status": "REJECTED", "reason": "packet does not authorize native worker proposals"}
    state = proposal.get("state")
    if state not in {"COMPLETED", "FAILED", "INTERRUPTED"}:
        raise TaskCoordinationError("proposal state must be COMPLETED, FAILED, or INTERRUPTED")
    items = proposal.get("items")
    if not isinstance(items, list) or len(items) > MAX_PACKET_TASKS:
        raise TaskCoordinationError("proposal items must be a bounded task array")
    packet_tasks = {task["id"]: task for task in packet.get("tasks", []) if isinstance(task, Mapping) and isinstance(task.get("id"), str)}
    if not packet_tasks:
        raise TaskCoordinationError("packet has no selected tasks")
    normalized_items = []
    seen_ids = set()
    for item in items:
        if not isinstance(item, Mapping) or set(item) != {"task_id", "summary", "dependencies", "owned_files", "test_proposals", "risks", "blocker"}:
            raise TaskCoordinationError("proposal item fields do not match the bounded worker contract")
        task_id = item.get("task_id")
        if task_id not in packet_tasks or task_id in seen_ids:
            return {"status": "REJECTED", "reason": "proposal contains an unassigned or duplicate task ID"}
        seen_ids.add(task_id)
        planned = packet_tasks[task_id]
        dependencies = item.get("dependencies")
        if not isinstance(dependencies, list) or dependencies != planned.get("dependencies"):
            return {"status": "REJECTED", "reason": f"proposal changed dependencies for {task_id}"}
        files = _file_list(item.get("owned_files"), "proposal owned files")
        allowed = set(planned.get("owned_files", []))
        if not files or not set(files).issubset(allowed):
            return {"status": "REJECTED", "reason": f"proposal exceeds file ownership for {task_id}"}
        tests = item.get("test_proposals")
        if not isinstance(tests, list) or len(tests) > 5 or (state == "COMPLETED" and not tests):
            return {"status": "REJECTED", "reason": f"completed proposal requires bounded test proposals for {task_id}"}
        clean_tests = [_text(test, "test proposal", 300, required=True) for test in tests]
        risks = item.get("risks")
        if not isinstance(risks, list) or len(risks) > 5:
            raise TaskCoordinationError("proposal risks must contain at most five entries")
        blocker = _text(item.get("blocker"), "proposal blocker", 500)
        normalized_items.append({
            "task_id": task_id,
            "summary": _text(item.get("summary"), "proposal summary", 1000, required=True),
            "dependencies": list(dependencies),
            "owned_files": files,
            "test_proposals": clean_tests,
            "risks": [_text(risk, "proposal risk", 300, required=True) for risk in risks],
            "blocker": blocker,
        })
    if state == "COMPLETED" and seen_ids != set(packet_tasks):
        return {"status": "REJECTED", "reason": "completed proposal must account for every assigned task"}
    top_blocker = _text(proposal.get("blocker"), "proposal blocker", 500)
    if state in {"FAILED", "INTERRUPTED"} and not top_blocker and not any(row["blocker"] for row in normalized_items):
        raise TaskCoordinationError("failed or interrupted proposal must record a blocker")
    normalized = {"packet_id": packet_id, "state": state, "items": normalized_items, "blocker": top_blocker}
    fingerprint = hashlib.sha256(_json_bytes(normalized)).hexdigest()
    if fingerprint in set(seen_proposal_hashes):
        return {"status": "DUPLICATE", "packet_id": packet_id, "proposal_sha256": fingerprint,
                "task_completion": "NOT_AUTOMATIC"}
    outcome = {"COMPLETED": "REVIEW_REQUIRED", "FAILED": "COORDINATOR_REPLAN", "INTERRUPTED": "COORDINATOR_RESUME"}[state]
    return {
        "status": outcome,
        "packet_id": packet_id,
        "proposal_sha256": fingerprint,
        "items": normalized_items,
        "blocker": top_blocker,
        "test_status": "NOT_RUN",
        "task_completion": "NOT_AUTOMATIC",
    }

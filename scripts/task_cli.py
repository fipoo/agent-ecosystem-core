"""User-facing CLI for the bounded AEC per-project task store."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any, Mapping

try:
    from .capability_adapters import CapabilityAdapterError, read_session_report, resolve_capabilities
    from .graphify_registry import load_registry, parent_graph_status, project_id_for_root, query_parent_first, resolve_registered_root
    from .task_capture import parse_task_list
    from .task_orchestrator import TaskCoordinationError, build_task_packet, reconcile_worker_proposal
    from .task_store import PRIORITIES, STATUSES, TEST_RESULTS, TaskStore, TaskStoreError
except ImportError:  # scripts/aec adds scripts/ to sys.path.
    from capability_adapters import CapabilityAdapterError, read_session_report, resolve_capabilities
    from graphify_registry import load_registry, parent_graph_status, project_id_for_root, query_parent_first, resolve_registered_root
    from task_capture import parse_task_list
    from task_orchestrator import TaskCoordinationError, build_task_packet, reconcile_worker_proposal
    from task_store import PRIORITIES, STATUSES, TEST_RESULTS, TaskStore, TaskStoreError


MAX_IMPORT_BYTES = 32_000
_PUBLIC_STATUSES = sorted(STATUSES - {"SUPERSEDED"})
_AEC_TASK_GRAPH_SEEDS = {
    "create": "scripts_task_store_taskstore_create_task",
    "import": "scripts_task_store_taskstore_import_tasks",
    "list": "scripts_task_store_taskstore_list_tasks",
    "show": "scripts_task_store_taskstore_snapshot",
    "update": "scripts_task_store_taskstore_update_task",
    "resume": "scripts_task_store_taskstore_snapshot",
    "archive": "scripts_task_store_taskstore_update_task",
    "packet": "scripts_task_orchestrator_build_task_packet",
    "reconcile": "scripts_task_orchestrator_reconcile_worker_proposal",
}
_AEC_TASK_GRAPH_BUDGETS = {
    "create": 1200,
    "import": 2400,
    "list": 1200,
    "show": 1200,
    "update": 2400,
    "resume": 1200,
    "archive": 2400,
    "packet": 2400,
    "reconcile": 2400,
}


def add_task_parser(subparsers: Any) -> argparse.ArgumentParser:
    parser = subparsers.add_parser("task", help="manage bounded per-project task state")
    parser.add_argument("--project", required=True, help="explicitly registered project root")
    parser.add_argument("--json", action="store_true", help="emit compact machine-readable output")
    actions = parser.add_subparsers(dest="task_action", required=True)

    create = actions.add_parser("create", help="create one task")
    create.add_argument("title")
    create.add_argument("--priority", choices=sorted(PRIORITIES), default="NORMAL")
    create.add_argument("--owner", default="coordinator")
    create.add_argument("--output", default="")
    create.add_argument("--acceptance", default="")
    create.add_argument("--dependency", action="append", help="existing task ID dependency; may be repeated")
    create.add_argument("--idempotency-key")

    import_parser = actions.add_parser("import", help="import a numbered or bulleted task list")
    import_parser.add_argument("--input", default="-", help="UTF-8 file path or - for bounded stdin")
    import_parser.add_argument("--source-key", help="opaque replay identity; defaults to normalized input hash")
    import_parser.add_argument("--capture-group", help="opaque grouping key for explicit list corrections")
    import_parser.add_argument("--supersede-previous", action="store_true",
                               help="supersede active tasks in the supplied capture group")
    import_parser.add_argument("--priority", choices=sorted(PRIORITIES), default="NORMAL")
    import_parser.add_argument("--owner", default="coordinator")
    import_parser.add_argument("--output", default="")
    import_parser.add_argument("--acceptance", default="")

    list_parser = actions.add_parser("list", help="list current project tasks")
    list_parser.add_argument("--all", action="store_true", help="include archived tasks")
    list_parser.add_argument("--limit", type=int, default=50, help="maximum task records to return (1–1000)")

    show = actions.add_parser("show", help="show one task record")
    show.add_argument("task_id")

    update = actions.add_parser("update", help="revise one task using the current store revision")
    update.add_argument("task_id")
    update.add_argument("--if-revision", type=int, required=True)
    update.add_argument("--title")
    update.add_argument("--priority", choices=sorted(PRIORITIES))
    update.add_argument("--owner")
    update.add_argument("--output")
    update.add_argument("--acceptance")
    update.add_argument("--status", choices=_PUBLIC_STATUSES)
    update.add_argument("--test-result", choices=sorted(TEST_RESULTS))
    update.add_argument("--evidence", action="append")
    update.add_argument("--dependency", action="append")
    update.add_argument("--clear-dependencies", action="store_true")
    update.add_argument("--blocker")
    update.add_argument("--skip-reason")

    resume = actions.add_parser("resume", help="resume an eligible task after its dependencies pass")
    resume.add_argument("task_id")
    resume.add_argument("--if-revision", type=int, required=True)

    archive = actions.add_parser("archive", help="archive a task without deleting its record")
    archive.add_argument("task_id")
    archive.add_argument("--if-revision", type=int, required=True)

    packet = actions.add_parser("packet", help="build a bounded coordinator or native-worker packet")
    packet.add_argument("--task", action="append", required=True, help="task ID; repeat for a bounded batch")
    packet.add_argument("--workers", type=int, default=1, help="requested native worker fan-out, capped at 3")
    packet.add_argument("--owned-file", action="append", default=[], metavar="TASK_ID=PATH",
                        help="one project-relative owned file; repeat for each task/file")
    packet.add_argument("--source", action="append", default=[], help="verified project source pointer, optionally FILE:LINE")
    packet.add_argument("--session-report", help="fresh active-client capability report JSON")

    reconcile = actions.add_parser("reconcile", help="validate a worker proposal against a saved task packet")
    reconcile.add_argument("--packet-json", required=True, help="bounded packet JSON file")
    reconcile.add_argument("--proposal-json", required=True, help="bounded worker proposal JSON file")
    return parser


def _registered_roots(registry: Mapping[str, object]) -> list[Path]:
    rows = registry.get("roots", [])
    if not isinstance(rows, list):
        raise TaskStoreError("Graphify registry roots are invalid")
    result = []
    for row in rows:
        raw = row.get("root_path") if isinstance(row, Mapping) else None
        if isinstance(raw, str) and raw:
            result.append(Path(raw).expanduser().resolve(strict=False))
    return result


def _same_filesystem_path(left: Path, right: Path) -> bool:
    """Compare existing roots by filesystem identity, including platform aliases."""
    try:
        return os.path.samefile(left, right)
    except (OSError, RuntimeError, ValueError):
        return False


def _graph_gate(project: Path, question: str, aec_home: str | Path, *, action: str = "") -> dict[str, object]:
    registry = load_registry()
    roots = _registered_roots(registry)
    try:
        selected_root = Path(project).expanduser().resolve(strict=True)
    except (OSError, RuntimeError, ValueError) as exc:
        raise TaskStoreError(f"selected project root cannot be resolved: {exc}") from exc
    registered_root = next((root for root in roots if _same_filesystem_path(selected_root, root)), None)
    if registered_root is None:
        raise TaskStoreError("selected project is not an explicitly registered Graphify root")

    current = resolve_registered_root(registered_root)
    parent = parent_graph_status()
    if current.get("resolution_status") != "READY" or current.get("freshness") != "CURRENT":
        raise TaskStoreError("selected project Graphify root is missing or stale; refresh it before task operations")
    if parent.get("status") != "CURRENT":
        raise TaskStoreError("Graphify parent index is not CURRENT; refresh the registered Graphify roots")

    from skill_route_hook import _select_graphify_query_seeds, _select_project_orientation_seed
    aec_root = Path(aec_home).expanduser().resolve(strict=True)
    aec_internal = _same_filesystem_path(registered_root, aec_root)
    seeds = ((_AEC_TASK_GRAPH_SEEDS.get(action, "scripts_task_cli_run_task_command"),) if aec_internal
             else _select_graphify_query_seeds(registered_root, question))
    orientation_only = not seeds
    if orientation_only:
        orientation_seed = _select_project_orientation_seed(registered_root)
        seeds = (orientation_seed,) if orientation_seed else ()
    initial_budget = (_AEC_TASK_GRAPH_BUDGETS.get(action, 1200) if aec_internal
                      else 1200 if not orientation_only else 400)
    query = query_parent_first(
        registered_root, question if not orientation_only else "Identify the selected project's purpose and engineering workflow.",
        depth=1, budget=initial_budget,
        seeds=seeds, max_shards=1,
    )
    query = dict(query)
    pending_indexed = query.get("pending_indexed_sources", [])
    pending_semantic = query.get("pending_semantic_documents", [])
    if query.get("freshness") != "CURRENT" or pending_indexed or pending_semantic:
        raise TaskStoreError("selected project Graphify query reports stale or incomplete coverage")
    query_parent = query.get("parent_index")
    if not isinstance(query_parent, Mapping) or query_parent.get("status") != "CURRENT":
        raise TaskStoreError("selected project Graphify query did not verify a CURRENT parent index")

    source_pointers = []
    parent_result = query.get("parent")
    stdout = parent_result.get("stdout", "") if isinstance(parent_result, Mapping) else ""
    if isinstance(stdout, str):
        for line in stdout.splitlines():
            match = re.search(r"\[src=(.+?) loc=L([0-9]+)(?:\s|\])", line)
            if not match:
                continue
            try:
                pointer = _validate_source_pointer(registered_root, f"{match.group(1)}:{match.group(2)}")
            except TaskStoreError:
                continue
            if pointer not in source_pointers:
                source_pointers.append(pointer)
            if len(source_pointers) >= 12:
                break

    return {
        "status": query.get("status", "BLOCKED"),
        "grounding_status": "BLOCKED" if orientation_only else query.get("grounded_status", "BLOCKED"),
        "freshness": query.get("freshness", "UNKNOWN"),
        "graph_sha256": current.get("graph_sha256"),
        "parent_graph_sha256": query_parent.get("graph_sha256"),
        "query": query.get("query", question),
        "query_seed": seeds[0] if seeds else None,
        "source_pointers": source_pointers,
    }


def _read_import_text(source: str) -> str:
    if source == "-":
        raw = sys.stdin.buffer.read(MAX_IMPORT_BYTES + 1)
    else:
        path = Path(source).expanduser()
        if path.is_symlink() or not path.is_file():
            raise TaskStoreError("task import input must be a regular non-symlink file")
        with path.open("rb") as stream:
            raw = stream.read(MAX_IMPORT_BYTES + 1)
    if len(raw) > MAX_IMPORT_BYTES:
        raise TaskStoreError(f"task import input exceeds the {MAX_IMPORT_BYTES}-byte limit")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise TaskStoreError("task import input must be valid UTF-8") from exc


def _read_json_file(source: str, *, maximum: int, description: str) -> Mapping[str, Any]:
    path = Path(source).expanduser()
    if path.is_symlink() or not path.is_file():
        raise TaskStoreError(f"{description} must be an existing regular non-symlink file")
    try:
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags)
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode):
                raise TaskStoreError(f"{description} must be a regular file")
            chunks = []
            remaining = maximum + 1
            while remaining > 0:
                chunk = os.read(descriptor, min(64 * 1024, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            raw = b"".join(chunks)
            if len(raw) > maximum:
                raise TaskStoreError(f"{description} exceeds the {maximum}-byte limit")
        finally:
            os.close(descriptor)
        value = json.loads(raw.decode("utf-8"))
    except TaskStoreError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise TaskStoreError(f"{description} is not valid UTF-8 JSON") from exc
    if not isinstance(value, Mapping):
        raise TaskStoreError(f"{description} must contain a JSON object")
    return value


def _parse_owned_files(values: list[str], task_ids: list[str]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {task_id: [] for task_id in task_ids}
    for value in values:
        task_id, separator, path = value.partition("=")
        if not separator or task_id not in result or not path:
            raise TaskStoreError("owned files must use TASK_ID=project-relative-path for a selected task")
        result[task_id].append(path)
    return result


def _validate_owned_file(project: Path, value: str) -> str:
    normalized = value.replace("\\", "/")
    relative = Path(normalized)
    if relative.is_absolute() or ".." in relative.parts:
        raise TaskStoreError("owned file path must stay inside the selected project")
    try:
        resolved = (project / relative).resolve(strict=False)
        resolved.relative_to(project)
    except (OSError, RuntimeError, ValueError) as exc:
        raise TaskStoreError("owned file path resolves outside the selected project") from exc
    return relative.as_posix()


def _validate_source_pointer(project: Path, pointer: str) -> str:
    if not isinstance(pointer, str) or not pointer.strip() or "\n" in pointer or "\r" in pointer:
        raise TaskStoreError("source pointers must be non-empty single-line references")
    raw = pointer.strip()
    file_part, separator, suffix = raw.rpartition(":")
    if separator and suffix.isdecimal():
        relative_text, line = file_part, suffix
    else:
        relative_text, line = raw, None
    relative = Path(relative_text)
    if relative.is_absolute() or ".." in relative.parts:
        raise TaskStoreError("source pointers must stay inside the selected project")
    try:
        source = (project / relative).resolve(strict=True)
        source.relative_to(project)
    except (OSError, RuntimeError, ValueError) as exc:
        raise TaskStoreError("source pointer must resolve to a file inside the selected project") from exc
    if not source.is_file():
        raise TaskStoreError("source pointer must resolve to a regular project file")
    canonical = relative.as_posix()
    return f"{canonical}:{line}" if line else canonical


def execute_task_command(
    args: argparse.Namespace,
    aec_home: str | Path,
    *,
    state_home: str | Path | None = None,
) -> dict[str, object]:
    project = Path(args.project).expanduser().resolve(strict=True)
    if not project.is_dir():
        raise TaskStoreError("selected project root must be a directory")
    action = args.task_action
    question = {
        "create": "How does this project define task dependencies and verification evidence?",
        "import": "How does this project define ordered tasks, dependencies, and verification evidence?",
        "list": "What are the selected project's task records and verification workflow?",
        "show": "What does this project's task workflow require for verification?",
        "update": "How are task state changes and verification evidence managed in this project?",
        "resume": "What conditions allow a project task to resume safely?",
        "archive": "How does this project preserve completed task records?",
        "packet": "How does this project build bounded coordinator task packets with graph evidence and client-owned worker capability?",
        "reconcile": "How does this project reconcile worker proposals against task scope, ownership, dependencies, and verification evidence?",
    }.get(action, "How does this project manage and verify its task workflow?")
    graph = _graph_gate(project, question, aec_home, action=action)
    registry = load_registry()
    roots = _registered_roots(registry)
    store = TaskStore(project, aec_home=aec_home, registered_roots=roots, state_home=state_home)

    if action == "create":
        task, revision, created = store.create_task(
            args.title, priority=args.priority, owner=args.owner, output=args.output,
            acceptance=args.acceptance, source_key=args.idempotency_key,
            dependencies=args.dependency or (),
        )
        result: dict[str, object] = {"status": "CREATED" if created else "REPLAYED",
                                     "task": task, "store_revision": revision}
    elif action == "import":
        text = _read_import_text(args.input)
        parsed = parse_task_list(text)
        if parsed is None:
            raise TaskStoreError("input has no bounded numbered or bulleted task list")
        source_key = args.source_key or hashlib.sha256(
            "\n".join(" ".join(line.split()) for line in text.splitlines()).strip().encode("utf-8")
        ).hexdigest()
        tasks, revision, created, superseded = store.import_tasks(
            parsed.titles, source_key=source_key, capture_group_key=args.capture_group,
            supersede_previous=args.supersede_previous, priority=args.priority,
            owner=args.owner, output=args.output, acceptance=args.acceptance,
        )
        result = {"status": "IMPORTED", "tasks": tasks, "store_revision": revision,
                  "created_count": created, "superseded_count": superseded}
    elif action == "list":
        if args.limit < 1 or args.limit > 1000:
            raise TaskStoreError("task list limit must be between 1 and 1000")
        snapshot = store.list_tasks(include_archived=args.all)
        tasks = snapshot["tasks"]
        result = {"status": "OK", "store_revision": snapshot["revision"],
                  "total_count": len(tasks), "tasks": tasks[:args.limit],
                  "omitted_count": max(0, len(tasks) - args.limit)}
    elif action == "show":
        snapshot = store.snapshot()
        task = next((item for item in snapshot["tasks"] if item["id"] == args.task_id), None)
        if task is None:
            raise TaskStoreError("task ID does not exist in this project")
        result = {"status": "OK", "store_revision": snapshot["revision"], "task": task}
    elif action == "update":
        updates = {}
        for field in ("title", "priority", "owner", "output", "acceptance", "status",
                      "blocker", "skip_reason"):
            value = getattr(args, field, None)
            if value is not None:
                updates[field] = value
        if args.test_result is not None:
            updates["test_result"] = args.test_result
        if args.evidence is not None:
            updates["evidence"] = args.evidence
        if args.clear_dependencies:
            updates["dependencies"] = []
        elif args.dependency is not None:
            updates["dependencies"] = args.dependency
        task, revision = store.update_task(args.task_id, expected_revision=args.if_revision, **updates)
        result = {"status": "UPDATED", "task": task, "store_revision": revision}
    elif action == "resume":
        task, revision = store.update_task(args.task_id, expected_revision=args.if_revision,
                                           status="IN_PROGRESS")
        result = {"status": "RESUMED", "task": task, "store_revision": revision}
    elif action == "archive":
        task, revision = store.update_task(args.task_id, expected_revision=args.if_revision,
                                           status="ARCHIVED")
        result = {"status": "ARCHIVED", "task": task, "store_revision": revision}
    elif action == "packet":
        if args.workers < 1 or args.workers > 3:
            raise TaskStoreError("worker fan-out must be between 1 and 3")
        snapshot = store.snapshot()
        owned_files = _parse_owned_files(args.owned_file, args.task)
        owned_files = {task_id: [_validate_owned_file(project, path) for path in paths]
                       for task_id, paths in owned_files.items()}
        source_pointers = list(graph.get("source_pointers", []))
        for pointer in (_validate_source_pointer(project, value) for value in args.source):
            if pointer not in source_pointers:
                source_pointers.append(pointer)
        report = read_session_report(args.session_report)
        capability = resolve_capabilities(["ai.delegate"], report)
        packet = build_task_packet(
            snapshot, args.task, graph=graph, capability=capability,
            requested_workers=args.workers, owned_files=owned_files,
            source_pointers=source_pointers,
        )
        result = {"status": packet["status"], "packet": packet, "store_revision": snapshot["revision"]}
    elif action == "reconcile":
        packet = _read_json_file(args.packet_json, maximum=16 * 1024, description="task packet")
        proposal = _read_json_file(args.proposal_json, maximum=32 * 1024, description="worker proposal")
        snapshot = store.snapshot()
        if packet.get("project_id") != project_id_for_root(project):
            raise TaskStoreError("task packet belongs to a different selected project")
        packet_tasks = packet.get("tasks")
        if not isinstance(packet_tasks, list):
            raise TaskStoreError("task packet has no selected tasks")
        current_by_id = {task["id"]: task for task in snapshot["tasks"]}
        selected_ids = [item.get("id") for item in packet_tasks if isinstance(item, Mapping)]
        if not selected_ids or any(task_id not in current_by_id for task_id in selected_ids):
            raise TaskStoreError("task packet references missing project records")
        seen_hashes = []
        for task_id in selected_ids:
            for evidence in current_by_id[task_id].get("evidence", []):
                if isinstance(evidence, str) and evidence.startswith("worker-proposal-sha256:"):
                    digest = evidence.removeprefix("worker-proposal-sha256:")
                    if len(digest) == 64 and all(char in "0123456789abcdef" for char in digest):
                        seen_hashes.append(digest)
        reconciled = reconcile_worker_proposal(packet, proposal, seen_proposal_hashes=seen_hashes)
        packet_graph = packet.get("graphify")
        if reconciled.get("status") != "DUPLICATE" and (
            packet.get("store_revision") != snapshot.get("revision")
            or not isinstance(packet_graph, Mapping)
            or packet_graph.get("graph_sha256") != graph.get("graph_sha256")
        ):
            reconciled = {"status": "STALE_PACKET", "packet_id": packet.get("packet_id"),
                          "reason": "task-store revision or selected Graphify hash changed after packet creation"}
        if reconciled.get("status") in {"REVIEW_REQUIRED", "COORDINATOR_REPLAN", "COORDINATOR_RESUME"}:
            first_id = selected_ids[0]
            task = current_by_id[first_id]
            digest = reconciled["proposal_sha256"]
            marker = "worker-proposal-sha256:" + digest
            evidence = list(task.get("evidence", []))
            if len(evidence) >= 12 and marker not in evidence:
                reconciled = {"status": "LEDGER_FULL", "packet_id": packet.get("packet_id"),
                              "proposal_sha256": digest,
                              "reason": "first task evidence list has no room for a duplicate-prevention marker"}
            elif marker not in evidence:
                _, revision = store.update_task(first_id, expected_revision=snapshot["revision"],
                                                evidence=evidence + [marker])
                reconciled["store_revision"] = revision
        result = {"status": reconciled["status"], "reconciliation": reconciled,
                  "store_revision": reconciled.get("store_revision", snapshot["revision"])}
    else:
        raise TaskStoreError("unknown task command")
    result["graphify"] = graph
    return result


def _render(result: Mapping[str, object], action: str) -> str:
    if action == "packet" and isinstance(result.get("packet"), Mapping):
        packet = result["packet"]
        return (f"{packet.get('execution_mode')}: {len(packet.get('tasks', []))} task(s); "
                f"worker limit {packet.get('worker_limit')}; packet {packet.get('packet_id')}")
    if action == "reconcile" and isinstance(result.get("reconciliation"), Mapping):
        return f"{result['reconciliation'].get('status')}: worker proposal recorded for coordinator review"
    if action in {"list", "import"} and isinstance(result.get("tasks"), list):
        lines = [f"{result.get('status')}: {len(result['tasks'])} task(s); store revision {result.get('store_revision')}"]
        for task in result["tasks"]:
            lines.append(f"{task['id']} [{task['status']}] {task['title']}")
        if result.get("omitted_count"):
            lines.append(f"… {result['omitted_count']} more; increase --limit to show them")
        if result.get("created_count") is not None:
            lines.append(f"New: {result['created_count']}; superseded: {result.get('superseded_count', 0)}")
        return "\n".join(lines)
    task = result.get("task")
    if isinstance(task, Mapping):
        return f"{result.get('status')}: {task.get('id')} [{task.get('status')}] {task.get('title')} (store revision {result.get('store_revision')})"
    return f"{result.get('status')}: {result.get('total_count', 0)} task(s); store revision {result.get('store_revision')}"


def run_task_command(
    args: argparse.Namespace,
    aec_home: str | Path,
    *,
    state_home: str | Path | None = None,
) -> int:
    try:
        result = execute_task_command(args, aec_home, state_home=state_home)
    except (OSError, UnicodeError, RuntimeError, ValueError, TypeError) as exc:
        print("AEC task command refused: " + str(exc), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    else:
        print(_render(result, args.task_action))
        graph = result.get("graphify", {})
        if isinstance(graph, Mapping) and graph.get("grounding_status") != "READY":
            print("Graphify task grounding: BLOCKED; task state was handled without a grounded project claim.")
    return 0

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import task_capture
import task_store
import skill_route_hook
import task_orchestrator


def _ready_graph(root):
    return {
        "root": str(root), "status": "READY", "grounded_status": "READY",
        "freshness": "CURRENT", "pending_indexed_sources": [],
        "pending_semantic_documents": [], "parent_index": {"status": "CURRENT"},
    }


class TaskCaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="aec-task-capture-")
        self.base = Path(self.temp.name)
        self.project = self.base / "project"
        self.project.mkdir()
        self.aec_home = self.base / "aec"
        self.aec_home.mkdir()
        self.state_home = self.base / "state"
        self.roots = [self.project]

    def tearDown(self):
        self.temp.cleanup()

    def test_parser_keeps_only_bounded_list_items_and_recognizes_revision(self):
        parsed = task_capture.parse_task_list(
            "Please revise the task list:\n1. Fix task capture\n2) Verify the replay path\n\nDo not retain this paragraph."
        )

        self.assertEqual(parsed.titles, ("Fix task capture", "Verify the replay path"))
        self.assertTrue(parsed.correction_requested)
        self.assertEqual(len(parsed.prompt_sha256), 64)

    def test_parser_accepts_indonesian_task_lists_without_copying_surrounding_text(self):
        parsed = task_capture.parse_task_list(
            "Daftar task untuk AEC:\n1. Perbaiki capture task\n2. Pastikan uji ulang lulus\nSimpan judul saja."
        )
        self.assertEqual(parsed.titles, ("Perbaiki capture task", "Pastikan uji ulang lulus"))
        self.assertFalse(parsed.correction_requested)

    def test_parser_rejects_negated_ambiguous_and_unbounded_lists(self):
        self.assertIsNone(task_capture.parse_task_list("Jangan bikin task list:\n1. Fix the issue\n2. Verify it"))
        self.assertIsNone(task_capture.parse_task_list("Choose one:\n1. yes\n2. no"))
        self.assertIsNone(task_capture.parse_task_list("1. Fix the issue"))
        many = "Task list:\n" + "\n".join(f"{index}. Fix item {index}" for index in range(1, 27))
        self.assertIsNone(task_capture.parse_task_list(many))

    def test_prompt_capture_is_idempotent_and_stores_no_prompt_or_session(self):
        payload = {
            "prompt": "Task list:\n1. Add a compact task CLI\n2. Test import replay",
            "session_id": "private-session-id", "cwd": str(self.project),
        }
        first = task_capture.capture_prompt_tasks(
            "codex", payload, _ready_graph(self.project), aec_home=self.aec_home,
            registered_roots=self.roots, state_home=self.state_home,
        )
        replay = task_capture.capture_prompt_tasks(
            "codex", payload, _ready_graph(self.project), aec_home=self.aec_home,
            registered_roots=self.roots, state_home=self.state_home,
        )
        store = task_store.TaskStore(
            self.project, aec_home=self.aec_home, state_home=self.state_home,
            registered_roots=self.roots,
        )

        self.assertEqual(first["status"], "CAPTURED")
        self.assertEqual((first["created_count"], first["task_count"]), (2, 2))
        self.assertEqual((replay["created_count"], replay["store_revision"]), (0, 1))
        self.assertEqual(len(store.list_tasks()["tasks"]), 2)
        saved = store.path.read_text(encoding="utf-8")
        self.assertNotIn("private-session-id", saved)
        self.assertNotIn("Task list", saved)

    def test_capture_requires_session_id_current_graph_and_registered_root(self):
        prompt = "Task list:\n1. Fix task CLI\n2. Verify task CLI"
        missing_session = task_capture.capture_prompt_tasks(
            "codex", {"prompt": prompt}, _ready_graph(self.project), aec_home=self.aec_home,
            registered_roots=self.roots, state_home=self.state_home,
        )
        stale = task_capture.capture_prompt_tasks(
            "codex", {"prompt": prompt, "session_id": "session-a"},
            {**_ready_graph(self.project), "freshness": "STALE"}, aec_home=self.aec_home,
            registered_roots=self.roots, state_home=self.state_home,
        )
        wrong_parent = task_capture.capture_prompt_tasks(
            "codex", {"prompt": prompt, "session_id": "session-b"},
            {**_ready_graph(self.project), "parent_index": {"status": "STALE"}},
            aec_home=self.aec_home, registered_roots=self.roots, state_home=self.state_home,
        )
        unregistered = task_capture.capture_prompt_tasks(
            "codex", {"prompt": prompt, "session_id": "session-c"}, _ready_graph(self.project),
            aec_home=self.aec_home, registered_roots=[], state_home=self.state_home,
        )

        self.assertEqual(missing_session["status"], "SESSION_UNAVAILABLE")
        self.assertEqual(stale["status"], "BLOCKED")
        self.assertEqual(wrong_parent["status"], "BLOCKED")
        self.assertEqual(unregistered["status"], "BLOCKED")
        self.assertFalse((self.state_home / "tasks").exists())

    def test_capture_fails_closed_when_graphify_coverage_is_missing_or_pending(self):
        prompt = "Task list:\n1. Fix the task CLI\n2. Verify task capture"
        no_coverage = _ready_graph(self.project)
        del no_coverage["pending_semantic_documents"]
        pending = {**_ready_graph(self.project), "pending_indexed_sources": ["scripts/task_cli.py"]}
        missing = task_capture.capture_prompt_tasks(
            "codex", {"prompt": prompt, "session_id": "session-e"}, no_coverage,
            aec_home=self.aec_home, registered_roots=self.roots, state_home=self.state_home,
        )
        incomplete = task_capture.capture_prompt_tasks(
            "codex", {"prompt": prompt, "session_id": "session-f"}, pending,
            aec_home=self.aec_home, registered_roots=self.roots, state_home=self.state_home,
        )

        self.assertEqual(missing["status"], "BLOCKED")
        self.assertEqual(incomplete["status"], "BLOCKED")
        self.assertFalse((self.state_home / "tasks").exists())

    def test_explicit_revision_supersedes_old_group_and_keeps_new_task_order(self):
        first_prompt = "Task list:\n1. Build first task\n2. Verify first task"
        first = task_capture.capture_prompt_tasks(
            "claude", {"prompt": first_prompt, "session_id": "session-d"},
            _ready_graph(self.project), aec_home=self.aec_home, registered_roots=self.roots,
            state_home=self.state_home,
        )
        revised_prompt = "Correction: instead use this task list:\n1. Repair first task\n2. Verify first task"
        revised = task_capture.capture_prompt_tasks(
            "claude", {"prompt": revised_prompt, "session_id": "session-d"},
            _ready_graph(self.project), aec_home=self.aec_home, registered_roots=self.roots,
            state_home=self.state_home,
        )

        store = task_store.TaskStore(
            self.project, aec_home=self.aec_home, state_home=self.state_home,
            registered_roots=self.roots,
        )
        rows = {task["id"]: task for task in store.snapshot()["tasks"]}
        self.assertEqual(first["created_count"], 2)
        self.assertEqual(revised["created_count"], 1)
        self.assertEqual(revised["superseded_count"], 1)
        self.assertEqual(rows[first["task_ids"][0]]["status"], "SUPERSEDED")
        self.assertEqual([rows[item]["title"] for item in revised["task_ids"]],
                         ["Repair first task", "Verify first task"])

    def test_hook_capture_packet_resume_and_verified_successor_flow(self):
        prompt = "Task list:\n1. Implement the task flow\n2. Verify the task flow"
        graph = {
            **_ready_graph(self.project),
            "graph_sha256": "a" * 64,
            "parent_index": {"status": "CURRENT", "graph_sha256": "b" * 64},
            "query": "How does the project task workflow run?",
            "query_seed": "task_workflow",
            "graph_evidence": [{"node_id": "task_workflow", "source_file": "src/task.py",
                                "source_location": "L1"}],
        }
        route_result = {
            "recommendations": [{
                "name": "aec-implementation", "role": "primary",
                "path": str(self.aec_home / "skills" / "aec-implementation" / "SKILL.md"),
                "component_scope": "aec_local_only",
                "rights_review_status": "generated_output_no_license_grant",
            }],
        }
        payload = {
            "event_name": "UserPromptSubmit", "prompt": prompt,
            "session_id": "session-task-e2e", "cwd": str(self.project),
            "aec_project_root": str(self.project),
        }

        def capture(client, event, preflight, **_kwargs):
            return task_capture.capture_prompt_tasks(
                client, event, preflight, aec_home=self.aec_home,
                registered_roots=self.roots, state_home=self.state_home,
            )

        with patch.object(skill_route_hook, "_query_graphify_before_routing", return_value=graph), \
                patch.object(skill_route_hook, "capture_prompt_tasks", side_effect=capture), \
                patch.object(skill_route_hook, "route_task", return_value=route_result) as routed:
            first_context = skill_route_hook.handle_route_hook("codex", payload)
            repeated_context = skill_route_hook.handle_route_hook("codex", payload)

        self.assertIn("aec-implementation", first_context)
        self.assertIn("2 items; 2 new, 0 superseded", first_context)
        self.assertIn("2 items; 0 new, 0 superseded", repeated_context)
        self.assertEqual(routed.call_args.kwargs["graph_evidence"], graph["graph_evidence"])

        store = task_store.TaskStore(
            self.project, aec_home=self.aec_home, state_home=self.state_home,
            registered_roots=self.roots,
        )
        self.assertNotIn("Task list:", store.path.read_text(encoding="utf-8"))
        snapshot = store.snapshot()
        self.assertEqual(len(snapshot["tasks"]), 2)
        first_id, second_id = [task["id"] for task in snapshot["tasks"]]
        _, revision = store.update_task(
            first_id, expected_revision=snapshot["revision"],
            acceptance="Focused task tests pass",
        )
        _, revision = store.update_task(
            second_id, expected_revision=revision, dependencies=[first_id],
            acceptance="Focused successor tests pass",
        )

        packet_graph = {
            "status": "READY", "grounding_status": "READY", "freshness": "CURRENT",
            "graph_sha256": graph["graph_sha256"],
            "parent_graph_sha256": graph["parent_index"]["graph_sha256"],
            "query": graph["query"], "query_seed": graph["query_seed"],
            "pending_indexed_sources": [], "pending_semantic_documents": [],
        }
        no_worker = {
            "status": "NOT_VERIFIED",
            "results": [{"id": "ai.delegate", "status": "NOT_VERIFIED"}],
            "session": None,
        }
        first_packet = task_orchestrator.build_task_packet(
            store.snapshot(), [first_id, second_id], graph=packet_graph,
            capability=no_worker, requested_workers=2,
            owned_files={first_id: ["src/task.py"], second_id: ["tests/test_task_capture.py"]},
            source_pointers=["src/task.py:1"],
        )
        self.assertEqual(first_packet["status"], "READY")
        self.assertEqual(first_packet["execution_mode"], "COORDINATOR_ONLY")
        self.assertEqual([task["id"] for task in first_packet["tasks"]], [first_id, second_id])

        _, revision = store.update_task(
            first_id, expected_revision=revision, status="IN_PROGRESS",
        )
        reopened = task_store.TaskStore(
            self.project, aec_home=self.aec_home, state_home=self.state_home,
            registered_roots=self.roots,
        )
        resumed_snapshot = reopened.snapshot()
        self.assertEqual(next(task for task in resumed_snapshot["tasks"] if task["id"] == first_id)["status"],
                         "IN_PROGRESS")
        resumed_packet = task_orchestrator.build_task_packet(
            resumed_snapshot, [first_id], graph=packet_graph, capability=no_worker,
            owned_files={first_id: ["src/task.py"]}, source_pointers=["src/task.py:1"],
        )
        self.assertEqual(resumed_packet["execution_mode"], "COORDINATOR_ONLY")

        _, revision = reopened.update_task(
            first_id, expected_revision=resumed_snapshot["revision"], status="VERIFIED",
            test_result="PASS", evidence=["tests/test_task_capture.py:131"],
        )
        successor_packet = task_orchestrator.build_task_packet(
            reopened.snapshot(), [second_id], graph=packet_graph, capability=no_worker,
            owned_files={second_id: ["tests/test_task_capture.py"]},
            source_pointers=["tests/test_task_capture.py:131"],
        )
        self.assertEqual(successor_packet["status"], "READY")
        self.assertEqual(successor_packet["execution_mode"], "COORDINATOR_ONLY")
        self.assertEqual(successor_packet["tasks"][0]["dependencies"], [first_id])


if __name__ == "__main__":
    unittest.main()

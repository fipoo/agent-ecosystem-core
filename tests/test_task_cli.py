import argparse
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import task_cli


class TaskCLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="aec-task-cli-")
        self.base = Path(self.temp.name)
        self.aec_home = self.base / "aec"
        self.aec_home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()
        self.state_home = self.base / "state"
        self.parser = argparse.ArgumentParser()
        subparsers = self.parser.add_subparsers(dest="cmd", required=True)
        task_cli.add_task_parser(subparsers)
        self.mocks = (
            patch.object(task_cli, "load_registry", return_value={
                "roots": [{"root_path": str(self.project)}],
            }),
            patch.object(task_cli, "resolve_registered_root", return_value={
                "resolution_status": "READY", "freshness": "CURRENT", "graph_sha256": "a" * 64,
            }),
            patch.object(task_cli, "parent_graph_status", return_value={
                "status": "CURRENT", "graph_sha256": "b" * 64,
            }),
            patch.object(task_cli, "query_parent_first", side_effect=self._query),
        )
        for item in self.mocks:
            item.start()
        self.addCleanup(self._stop_mocks)

    def _stop_mocks(self):
        for item in reversed(self.mocks):
            item.stop()

    def _query(self, root, question, **kwargs):
        self.assertTrue(Path(root).samefile(self.project))
        self.assertTrue(question.isascii())
        self.assertLessEqual(kwargs.get("budget", 0), 2400)
        self.assertEqual(kwargs.get("max_shards"), 1)
        return {
            "status": "READY", "grounded_status": "READY", "freshness": "CURRENT",
            "pending_indexed_sources": [], "pending_semantic_documents": [],
            "parent_index": {"status": "CURRENT", "graph_sha256": "b" * 64},
            "query": question, "seeds": ["task-workflow"],
            "parent": {"stdout": "NODE module.py [src=module.py loc=L1 community=main]"},
        }

    def _args(self, *values):
        return self.parser.parse_args(["task", "--project", str(self.project), *values])

    def _execute(self, *values):
        args = self._args(*values)
        return task_cli.execute_task_command(args, self.aec_home, state_home=self.state_home)

    def tearDown(self):
        self.temp.cleanup()

    def test_cli_parser_exposes_all_task_lifecycle_commands(self):
        help_result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "aec"), "task", "--help"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        for command in ("create", "import", "list", "show", "update", "resume", "archive", "packet", "reconcile"):
            self.assertIn(command, help_result.stdout)

    def test_create_update_show_resume_archive_and_bounded_list(self):
        created = self._execute("create", "Implement task CLI", "--acceptance", "Focused tests pass")
        task_id = created["task"]["id"]
        self.assertEqual(created["status"], "CREATED")

        listed = self._execute("list", "--limit", "1")
        self.assertEqual((listed["total_count"], listed["omitted_count"]), (1, 0))
        shown = self._execute("show", task_id)
        self.assertEqual(shown["task"]["id"], task_id)

        updated = self._execute(
            "update", task_id, "--if-revision", "1", "--status", "IN_PROGRESS",
        )
        self.assertEqual(updated["task"]["status"], "IN_PROGRESS")
        resumed = self._execute("resume", task_id, "--if-revision", "2")
        self.assertEqual(resumed["task"]["status"], "IN_PROGRESS")
        archived = self._execute("archive", task_id, "--if-revision", "3")
        self.assertEqual(archived["task"]["status"], "ARCHIVED")
        self.assertEqual(self._execute("list")["total_count"], 0)
        self.assertEqual(self._execute("list", "--all")["total_count"], 1)

    def test_create_validates_existing_dependency_ids(self):
        first = self._execute("create", "Complete storage", "--acceptance", "Store tests pass")
        second = self._execute(
            "create", "Add task CLI", "--dependency", first["task"]["id"],
        )
        self.assertEqual(second["task"]["dependencies"], [first["task"]["id"]])
        with self.assertRaisesRegex(task_cli.TaskStoreError, "existing task"):
            self._execute("create", "Reject missing dependency", "--dependency", "atm_0000000000000000")

    def test_import_replay_is_idempotent_and_json_output_is_machine_readable(self):
        source = self.base / "tasks.md"
        source.write_text("Task list:\n1. Build task import\n2. Test task replay\n", encoding="utf-8")
        args = ["import", "--input", str(source)]
        first = self._execute(*args)
        replay = self._execute(*args)
        self.assertEqual(first["created_count"], 2)
        self.assertEqual(replay["created_count"], 0)
        self.assertEqual([item["id"] for item in first["tasks"]], [item["id"] for item in replay["tasks"]])

        json_args = self._args("list")
        json_args.json = True
        with patch("builtins.print") as printer:
            self.assertEqual(task_cli.run_task_command(
                json_args, self.aec_home, state_home=self.state_home,
            ), 0)
        encoded = printer.call_args.args[0]
        self.assertEqual(json.loads(encoded)["total_count"], 2)

    def test_stale_graph_blocks_operation_and_grounding_block_does_not_overclaim(self):
        with patch.object(task_cli, "query_parent_first", return_value={
            "status": "BLOCKED", "grounded_status": "BLOCKED", "freshness": "STALE",
            "pending_indexed_sources": [], "pending_semantic_documents": [],
            "parent_index": {"status": "CURRENT"},
        }):
            with self.assertRaisesRegex(task_cli.TaskStoreError, "stale or incomplete"):
                self._execute("create", "Must not be saved")
        self.assertFalse((self.state_home / "tasks").exists())

        with patch.object(task_cli, "query_parent_first", return_value={
            "status": "BLOCKED", "grounded_status": "BLOCKED", "freshness": "CURRENT",
            "pending_indexed_sources": [], "pending_semantic_documents": [],
            "parent_index": {"status": "CURRENT", "graph_sha256": "b" * 64},
            "query": "bounded query", "seeds": [],
        }):
            saved = self._execute("create", "Explicit user task")
        self.assertEqual(saved["status"], "CREATED")
        self.assertEqual(saved["graphify"]["grounding_status"], "BLOCKED")

    def test_aec_task_actions_use_narrow_graph_seeds_and_bounded_budgets(self):
        (self.aec_home / "README.md").write_text("AEC task workflow\n", encoding="utf-8")
        expected = {
            "create": ("scripts_task_store_taskstore_create_task", 1200),
            "import": ("scripts_task_store_taskstore_import_tasks", 2400),
            "list": ("scripts_task_store_taskstore_list_tasks", 1200),
            "show": ("scripts_task_store_taskstore_snapshot", 1200),
            "update": ("scripts_task_store_taskstore_update_task", 2400),
            "resume": ("scripts_task_store_taskstore_snapshot", 1200),
            "archive": ("scripts_task_store_taskstore_update_task", 2400),
            "packet": ("scripts_task_orchestrator_build_task_packet", 2400),
            "reconcile": ("scripts_task_orchestrator_reconcile_worker_proposal", 2400),
        }
        ready = {
            "status": "READY", "grounded_status": "READY", "freshness": "CURRENT",
            "pending_indexed_sources": [], "pending_semantic_documents": [],
            "parent_index": {"status": "CURRENT", "graph_sha256": "b" * 64},
            "parent": {"stdout": "NODE README [src=README.md loc=L1 community=main]"},
        }
        with patch.object(task_cli, "load_registry", return_value={
            "roots": [{"root_path": str(self.aec_home)}],
        }):
            for action, (seed, budget) in expected.items():
                with self.subTest(action=action), patch.object(
                    task_cli, "query_parent_first", return_value=ready,
                ) as query:
                    result = task_cli._graph_gate(
                        self.aec_home, "How does AEC verify task workflow evidence?",
                        self.aec_home, action=action,
                    )
                    self.assertEqual(result["grounding_status"], "READY")
                    self.assertEqual(query.call_args.kwargs["seeds"], (seed,))
                    self.assertEqual(query.call_args.kwargs["budget"], budget)

    def test_external_task_graph_gate_does_not_repeat_central_recovery(self):
        blocked = {
            "status": "BLOCKED", "grounded_status": "BLOCKED", "freshness": "CURRENT",
            "membership": "REGISTERED", "truncated": False, "budget_exceeded": True,
            "coverage": {"observed_at": "2026-12-27T00:00:00Z", "file_count": 2, "word_count": 20},
            "pending_indexed_sources": [], "parent_documents_pending": [],
            "parent_index": {"status": "CURRENT", "graph_sha256": "b" * 64},
            "grounded_reasons": ["Graphify query answer exceeded the requested output budget"],
            "parent": {"returncode": 0, "stdout": ""},
        }
        ready = {
            "status": "READY", "grounded_status": "READY", "freshness": "CURRENT",
            "pending_indexed_sources": [], "pending_semantic_documents": [],
            "parent_index": {"status": "CURRENT", "graph_sha256": "b" * 64},
            "parent": {"stdout": ""},
        }
        with patch("skill_route_hook._select_graphify_query_seeds", return_value=("task-workflow",)), \
             patch.object(task_cli, "query_parent_first", return_value=blocked) as query:
            result = task_cli._graph_gate(
                self.project, "How does the selected project verify task workflow evidence?",
                self.aec_home, action="list",
            )

        self.assertEqual(result["grounding_status"], "BLOCKED")
        query.assert_called_once()
        self.assertEqual(query.call_args.kwargs["budget"], 1200)
        self.assertEqual(query.call_args.kwargs["seeds"], ("task-workflow",))

    def test_graph_gate_accepts_alias_for_registered_project_root(self):
        alias = self.base / "project-alias"
        try:
            alias.symlink_to(self.project, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"directory symlinks are unavailable: {exc}")

        ready = {
            "status": "READY", "grounded_status": "READY", "freshness": "CURRENT",
            "pending_indexed_sources": [], "pending_semantic_documents": [],
            "parent_index": {"status": "CURRENT", "graph_sha256": "b" * 64},
            "parent": {"stdout": "NODE module [src=module.py loc=L1 community=main]"},
        }
        with patch("skill_route_hook._select_graphify_query_seeds", return_value=("task-workflow",)), \
             patch.object(task_cli, "query_parent_first", return_value=ready) as query:
            result = task_cli._graph_gate(alias, "How is task evidence verified?", self.aec_home, action="list")

        self.assertEqual(result["grounding_status"], "READY")
        query.assert_called_once()
        self.assertTrue(Path(query.call_args.args[0]).samefile(self.project))

    def test_packet_falls_back_to_coordinator_without_fresh_worker_evidence(self):
        created = self._execute("create", "Build compact packet", "--acceptance", "Packet tests pass")
        source = self.project / "module.py"
        source.write_text("value = 1\n", encoding="utf-8")
        result = self._execute(
            "packet", "--task", created["task"]["id"], "--owned-file",
            f"{created['task']['id']}=module.py",
        )
        packet = result["packet"]
        self.assertEqual(packet["execution_mode"], "COORDINATOR_ONLY")
        self.assertEqual(packet["worker_limit"], 0)
        self.assertTrue(packet["packet_id"])
        self.assertIn("module.py:1", packet["source_pointers"])

    def test_packet_rejects_owned_paths_that_escape_through_symlinks(self):
        created = self._execute("create", "Build compact packet")
        outside = self.base / "private.py"
        outside.write_text("secret = True\n", encoding="utf-8")
        link = self.project / "escape.py"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are unavailable on this host")
        with self.assertRaisesRegex(task_cli.TaskStoreError, "outside the selected project"):
            self._execute("packet", "--task", created["task"]["id"], "--owned-file",
                          f"{created['task']['id']}=escape.py")

    def test_packet_and_reconcile_store_only_a_proposal_hash_and_deduplicate(self):
        created = self._execute("create", "Build compact packet", "--acceptance", "Packet tests pass")
        task_id = created["task"]["id"]
        source = self.project / "module.py"
        source.write_text("value = 1\n", encoding="utf-8")
        report = {"session": {"client": "codex", "surface": "cli", "model": "session-model",
                              "effort": "high", "max_concurrent_workers": 1}}
        capability = {"status": "READY", "results": [{"id": "ai.delegate", "status": "READY"}],
                      "session": report["session"]}
        with patch.object(task_cli, "read_session_report", return_value=report), \
             patch.object(task_cli, "resolve_capabilities", return_value=capability), \
             patch("skill_route_hook._select_graphify_query_seeds", return_value=("task-workflow",)):
            built = self._execute("packet", "--task", task_id, "--owned-file", f"{task_id}=module.py",
                                  "--source", "module.py:1", "--session-report", "fresh.json")
        packet = built["packet"]
        self.assertEqual(packet["execution_mode"], "NATIVE_SEQUENTIAL")
        packet_path = self.base / "packet.json"
        packet_path.write_text(json.dumps(packet), encoding="utf-8")
        proposal_path = self.base / "proposal.json"
        proposal_path.write_text(json.dumps({
            "packet_id": packet["packet_id"], "state": "COMPLETED", "blocker": "",
            "items": [{"task_id": task_id, "summary": "Prepared implementation",
                       "dependencies": [], "owned_files": ["module.py"],
                       "test_proposals": ["Run focused tests"], "risks": [], "blocker": ""}],
        }), encoding="utf-8")

        first = self._execute("reconcile", "--packet-json", str(packet_path), "--proposal-json", str(proposal_path))
        self.assertEqual(first["status"], "REVIEW_REQUIRED")
        stored = self._execute("show", task_id)["task"]
        self.assertEqual(stored["status"], "PENDING")
        marker = "worker-proposal-sha256:" + first["reconciliation"]["proposal_sha256"]
        self.assertIn(marker, stored["evidence"])

        duplicate = self._execute("reconcile", "--packet-json", str(packet_path), "--proposal-json", str(proposal_path))
        self.assertEqual(duplicate["status"], "DUPLICATE")
        self.assertEqual(self._execute("show", task_id)["task"]["status"], "PENDING")


if __name__ == "__main__":
    unittest.main()

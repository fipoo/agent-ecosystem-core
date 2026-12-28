import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import task_orchestrator as orchestrator


def task(task_id, title, *, dependencies=(), status="PENDING", files=()):
    return {
        "id": task_id, "revision": 1, "title": title, "status": status, "priority": "NORMAL",
        "owner": "coordinator", "dependencies": list(dependencies), "output": "implemented behavior",
        "acceptance": "focused tests pass", "evidence": ["tests/test_task_orchestrator.py:1"],
    }


class TaskOrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.first = "atm_1111111111111111"
        self.second = "atm_2222222222222222"
        self.graph = {
            "status": "READY", "grounding_status": "READY", "freshness": "CURRENT",
            "graph_sha256": "a" * 64, "parent_graph_sha256": "b" * 64,
            "query": "How does the selected project define this workflow?", "query_seed": "task_workflow",
            "pending_indexed_sources": [], "pending_semantic_documents": [],
        }
        self.no_worker = {"status": "NOT_VERIFIED", "results": [{"id": "ai.delegate", "status": "NOT_VERIFIED"}],
                          "session": None}
        self.one_worker = {
            "status": "READY", "results": [{"id": "ai.delegate", "status": "READY"}],
            "session": {"client": "codex", "surface": "cli", "model": "client-model",
                        "effort": "high", "max_concurrent_workers": 1},
        }
        self.two_workers = {
            "status": "READY", "results": [{"id": "ai.delegate", "status": "READY"}],
            "session": {"client": "codex", "surface": "vscode", "model": "client-model",
                        "effort": "high", "max_concurrent_workers": 2},
        }
        self.snapshot = {"revision": 4, "tasks": [task(self.first, "Implement task packet"),
                                                     task(self.second, "Add packet tests")]}

    def build(self, *, snapshot=None, capability=None, graph=None, task_ids=None, files=None,
              workers=1, sources=()):
        return orchestrator.build_task_packet(
            snapshot or self.snapshot, task_ids or [self.first], graph=graph or self.graph,
            capability=capability or self.no_worker, requested_workers=workers,
            owned_files=files, source_pointers=sources,
        )

    def test_missing_live_capacity_uses_coordinator_only_and_keeps_unverified_model(self):
        packet = self.build(capability=self.no_worker, files={self.first: ["scripts/task_cli.py"]},
                            sources=["scripts/task_cli.py:161"])
        self.assertEqual(packet["execution_mode"], "COORDINATOR_ONLY")
        self.assertEqual(packet["worker_limit"], 0)
        self.assertIn("fresh active-client ai.delegate evidence is unavailable", packet["blockers"])
        self.assertEqual(packet["client_session"]["model_evidence"], "UNVERIFIED")

    def test_fresh_report_preserves_model_and_selects_bounded_parallel_for_disjoint_work(self):
        packet = self.build(
            capability=self.two_workers, task_ids=[self.first, self.second], workers=3,
            files={self.first: ["scripts/task_cli.py"], self.second: ["tests/test_task_cli.py"]},
            sources=["scripts/task_cli.py:161"],
        )
        self.assertEqual(packet["execution_mode"], "BOUNDED_NATIVE_PARALLEL")
        self.assertEqual(packet["worker_limit"], 2)
        self.assertEqual(packet["client_session"]["model"], "client-model")
        self.assertEqual(packet["client_session"]["effort"], "high")
        self.assertEqual(packet["client_session"]["model_evidence"], "CALLER_REPORTED")
        self.assertIn("client owns dispatch, model, effort, provider, tools, and permissions", packet["constraints"])

    def test_lower_client_capacity_caps_parallelism_and_single_worker_is_sequential(self):
        packet = self.build(
            capability=self.one_worker, task_ids=[self.first, self.second], workers=3,
            files={self.first: ["scripts/task_cli.py"], self.second: ["tests/test_task_cli.py"]},
            sources=["scripts/task_cli.py:161"],
        )
        self.assertEqual(packet["execution_mode"], "NATIVE_SEQUENTIAL")
        self.assertEqual(packet["worker_limit"], 1)

    def test_missing_file_ownership_or_sources_keeps_native_dispatch_closed(self):
        snapshot = {"revision": 4, "tasks": [task(self.first, "Implement task packet")]}
        snapshot["tasks"][0]["evidence"] = []
        packet = self.build(snapshot=snapshot, capability=self.two_workers)
        self.assertEqual(packet["execution_mode"], "COORDINATOR_ONLY")
        self.assertIn("no task-relevant verified source pointer is recorded", packet["blockers"])
        self.assertIn("one or more tasks lack explicit file ownership", packet["blockers"])

    def test_prior_evidence_reference_alone_is_not_a_current_source_pointer(self):
        packet = self.build(capability=self.two_workers,
                            files={self.first: ["scripts/task_cli.py"]})
        self.assertEqual(packet["execution_mode"], "COORDINATOR_ONLY")
        self.assertEqual(packet["source_pointers"], [])
        self.assertTrue(packet["tasks"][0]["evidence_refs"])

    def test_overlapping_ownership_or_internal_dependencies_serializes_work(self):
        overlap = self.build(
            capability=self.two_workers, task_ids=[self.first, self.second], workers=2,
            files={self.first: ["src"], self.second: ["src/worker.py"]}, sources=["src/worker.py:9"],
        )
        self.assertEqual(overlap["execution_mode"], "NATIVE_SEQUENTIAL")
        self.assertIn("overlapping file ownership requires sequential coordinator integration", overlap["blockers"])

        snapshot = {"revision": 5, "tasks": [task(self.first, "First"),
                                                task(self.second, "Second", dependencies=[self.first])]}
        dependent = self.build(snapshot=snapshot, capability=self.two_workers,
                               task_ids=[self.second, self.first], workers=2,
                               files={self.first: ["src/first.py"], self.second: ["src/second.py"]},
                               sources=["src/first.py:1"])
        self.assertEqual([row["id"] for row in dependent["tasks"]], [self.first, self.second])
        self.assertEqual(dependent["execution_mode"], "NATIVE_SEQUENTIAL")

    def test_unverified_dependency_and_graph_state_prevent_worker_plan(self):
        blocker_id = "atm_3333333333333333"
        snapshot = {"revision": 6, "tasks": [task(blocker_id, "Prerequisite"),
                                                task(self.first, "Follow-up", dependencies=[blocker_id])]}
        packet = self.build(snapshot=snapshot, capability=self.two_workers, task_ids=[self.first], workers=2,
                            files={self.first: ["src/followup.py"]}, sources=["src/followup.py:2"])
        self.assertEqual(packet["status"], "BLOCKED")
        self.assertEqual(packet["execution_mode"], "BLOCKED_DEPENDENCIES")
        self.assertEqual(packet["unresolved_dependencies"][0]["status"], "PENDING")

        stale_graph = dict(self.graph, grounding_status="BLOCKED")
        graph_blocked = self.build(capability=self.two_workers, graph=stale_graph,
                                   files={self.first: ["src/task.py"]}, sources=["src/task.py:4"])
        self.assertEqual(graph_blocked["execution_mode"], "COORDINATOR_ONLY")

    def test_packet_identity_is_stable_and_changes_with_revision_or_graph(self):
        first = self.build(files={self.first: ["scripts/task_cli.py"]}, sources=["scripts/task_cli.py:1"])
        same = self.build(files={self.first: ["scripts/task_cli.py"]}, sources=["scripts/task_cli.py:1"])
        changed = self.build(snapshot={"revision": 5, "tasks": self.snapshot["tasks"]},
                             files={self.first: ["scripts/task_cli.py"]}, sources=["scripts/task_cli.py:1"])
        self.assertEqual(first["packet_id"], same["packet_id"])
        self.assertNotEqual(first["packet_id"], changed["packet_id"])

    def test_worker_proposal_requires_packet_scope_and_never_marks_task_verified(self):
        packet = self.build(capability=self.one_worker, files={self.first: ["scripts/task_cli.py"]},
                            sources=["scripts/task_cli.py:161"])
        proposal = {
            "packet_id": packet["packet_id"], "state": "COMPLETED", "blocker": "",
            "items": [{"task_id": self.first, "summary": "Implemented bounded packet flow",
                       "dependencies": [], "owned_files": ["scripts/task_cli.py"],
                       "test_proposals": ["Run focused orchestration tests"], "risks": [], "blocker": ""}],
        }
        result = orchestrator.reconcile_worker_proposal(packet, proposal)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertEqual(result["test_status"], "NOT_RUN")
        self.assertEqual(result["task_completion"], "NOT_AUTOMATIC")
        duplicate = orchestrator.reconcile_worker_proposal(packet, proposal,
                                                            seen_proposal_hashes=[result["proposal_sha256"]])
        self.assertEqual(duplicate["status"], "DUPLICATE")

    def test_worker_scope_drift_dependency_edits_and_mismatched_packet_are_rejected(self):
        packet = self.build(capability=self.one_worker, files={self.first: ["scripts/task_cli.py"]},
                            sources=["scripts/task_cli.py:161"])
        proposal = {
            "packet_id": packet["packet_id"], "state": "COMPLETED", "blocker": "",
            "items": [{"task_id": self.first, "summary": "Changed adjacent file",
                       "dependencies": [], "owned_files": ["scripts/aec"],
                       "test_proposals": ["Run tests"], "risks": [], "blocker": ""}],
        }
        self.assertEqual(orchestrator.reconcile_worker_proposal(packet, proposal)["status"], "REJECTED")
        proposal["items"][0]["owned_files"] = ["scripts/task_cli.py"]
        proposal["items"][0]["dependencies"] = [self.second]
        self.assertEqual(orchestrator.reconcile_worker_proposal(packet, proposal)["status"], "REJECTED")
        proposal["items"][0]["dependencies"] = []
        proposal["packet_id"] = "0" * 64
        self.assertEqual(orchestrator.reconcile_worker_proposal(packet, proposal)["status"], "REJECTED")

    def test_failure_and_interruption_route_back_to_coordinator(self):
        packet = self.build(capability=self.one_worker, files={self.first: ["scripts/task_cli.py"]},
                            sources=["scripts/task_cli.py:161"])
        for state, expected in (("FAILED", "COORDINATOR_REPLAN"), ("INTERRUPTED", "COORDINATOR_RESUME")):
            proposal = {"packet_id": packet["packet_id"], "state": state,
                        "items": [{"task_id": self.first, "summary": "Stopped before completion",
                                   "dependencies": [], "owned_files": ["scripts/task_cli.py"],
                                   "test_proposals": [], "risks": [], "blocker": "worker stopped"}],
                        "blocker": "worker stopped"}
            result = orchestrator.reconcile_worker_proposal(packet, proposal)
            self.assertEqual(result["status"], expected)
            self.assertEqual(result["task_completion"], "NOT_AUTOMATIC")

    def test_packet_rejects_unsafe_paths_and_fanout_over_three(self):
        with self.assertRaisesRegex(orchestrator.TaskCoordinationError, "between 1 and 3"):
            self.build(workers=4)
        with self.assertRaisesRegex(orchestrator.TaskCoordinationError, "project-relative"):
            self.build(capability=self.two_workers, files={self.first: ["../private.txt"]},
                       sources=["src/task.py:4"])


if __name__ == "__main__":
    unittest.main()

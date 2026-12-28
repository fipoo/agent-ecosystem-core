import json
import multiprocessing
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import task_store


def _concurrent_update_worker(project, aec_home, state_home, task_id, revision, title, barrier, results):
    store = task_store.TaskStore(project, aec_home=aec_home, state_home=state_home,
                                 registered_roots=[project])
    barrier.wait(timeout=10)
    try:
        store.update_task(task_id, expected_revision=revision, title=title)
        results.put("updated")
    except task_store.RevisionConflict:
        results.put("conflict")


class TaskStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="aec-task-store-")
        self.base = Path(self.temp.name)
        self.aec_home = self.base / "aec"
        self.aec_home.mkdir()
        self.project = self.base / "project alpha"
        self.project.mkdir()
        self.state = self.base / "user state"
        self.store = task_store.TaskStore(
            self.project, aec_home=self.aec_home, state_home=self.state,
            registered_roots=[self.project],
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_task_data_is_hashed_scoped_and_outside_read_only_project(self):
        task, revision, created = self.store.create_task(
            "Add storage tests", acceptance="Focused tests pass", source_key="session:opaque:1",
        )

        self.assertTrue(created)
        self.assertEqual(revision, 1)
        self.assertTrue(self.store.path.is_file())
        self.assertNotIn(str(self.project), str(self.store.path))
        self.assertEqual(list(self.project.iterdir()), [])
        self.assertNotIn("session:opaque:1", self.store.path.read_text(encoding="utf-8"))
        self.assertEqual(task["status"], "PENDING")
        if os.name == "posix":
            self.assertEqual(self.store.path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.store.home.stat().st_mode & 0o777, 0o700)

    def test_same_source_key_is_idempotent_without_revision_growth(self):
        first, revision, created = self.store.create_task("Add storage tests", source_key="opaque-key")
        second, repeated_revision, repeated_created = self.store.create_task(
            "Changed wording must not silently amend", source_key="opaque-key",
        )

        self.assertTrue(created)
        self.assertFalse(repeated_created)
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(second["title"], "Add storage tests")
        self.assertEqual(revision, repeated_revision)

    def test_rejects_task_state_inside_selected_or_registered_source_root(self):
        with self.assertRaisesRegex(task_store.TaskStoreError, "outside registered source roots"):
            task_store.TaskStore(
                self.project, aec_home=self.aec_home, state_home=self.project / ".aec-state",
                registered_roots=[self.project],
            )

    def test_rejects_project_not_present_in_explicit_registration_list(self):
        other = self.base / "unregistered project"
        other.mkdir()
        with self.assertRaisesRegex(task_store.TaskStoreError, "explicitly registered root"):
            task_store.TaskStore(self.project, aec_home=self.aec_home, state_home=self.state,
                                 registered_roots=[other])

    def test_implicit_legacy_aec_state_falls_back_to_external_user_state_for_tasks(self):
        legacy = self.aec_home / "installation" / "registry.json"
        legacy.parent.mkdir(parents=True)
        legacy.write_text("{}", encoding="utf-8")
        user_home = self.base / "user home"

        path = task_store.resolve_task_store_home(
            self.project, aec_home=self.aec_home, registered_roots=[self.project],
            home=user_home, environ={},
        )
        expected_state = task_store.resolve_default_state_home(home=user_home, environ={})

        self.assertEqual(path, (expected_state / "tasks").resolve(strict=False))
        self.assertFalse(path.is_relative_to(self.project))
        self.assertFalse(path.is_relative_to(self.aec_home))

    def test_explicit_state_environment_inside_source_root_is_not_redirected(self):
        with self.assertRaisesRegex(task_store.TaskStoreError, "outside registered source roots"):
            task_store.resolve_task_store_home(
                self.project, aec_home=self.aec_home, registered_roots=[self.project],
                home=self.base / "home", environ={"AEC_STATE_HOME": str(self.project / ".state")},
            )

    def test_rejects_state_symlink_that_resolves_into_source_root(self):
        link = self.base / "state-link"
        try:
            link.symlink_to(self.project, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"host cannot create directory symlinks: {exc}")
        with self.assertRaisesRegex(task_store.TaskStoreError, "outside registered source roots"):
            task_store.TaskStore(self.project, aec_home=self.aec_home, state_home=link,
                                 registered_roots=[self.project])

    def test_projects_do_not_share_task_records(self):
        other_project = self.base / "project beta"
        other_project.mkdir()
        other = task_store.TaskStore(other_project, aec_home=self.aec_home,
                                     state_home=self.state,
                                     registered_roots=[self.project, other_project])
        task, _, _ = self.store.create_task("Only in alpha")

        self.assertEqual([row["id"] for row in self.store.list_tasks()["tasks"]], [task["id"]])
        self.assertEqual(other.list_tasks()["tasks"], [])
        self.assertNotEqual(self.store.path, other.path)

    def test_rejects_stale_revision_and_preserves_current_data(self):
        task, revision, _ = self.store.create_task("Capture task", acceptance="Task is recorded")
        original = self.store.path.read_bytes()

        with self.assertRaises(task_store.RevisionConflict):
            self.store.update_task(task["id"], expected_revision=revision - 1, status="IN_PROGRESS")

        self.assertEqual(self.store.path.read_bytes(), original)
        updated, next_revision = self.store.update_task(
            task["id"], expected_revision=revision, status="IN_PROGRESS",
        )
        self.assertEqual(updated["status"], "IN_PROGRESS")
        self.assertEqual(next_revision, revision + 1)

    def test_concurrent_updates_serialize_and_reject_the_losing_revision(self):
        task, revision, _ = self.store.create_task("Concurrent update")
        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(2)
        results = context.Queue()
        processes = [context.Process(
            target=_concurrent_update_worker,
            args=(str(self.project), str(self.aec_home), str(self.state), task["id"], revision,
                  title, barrier, results),
        ) for title in ("first writer", "second writer")]
        for process in processes:
            process.start()
        for process in processes:
            process.join(15)
            if process.is_alive():
                process.terminate()
                process.join()
                self.fail("concurrent task writer did not finish")
            self.assertEqual(process.exitcode, 0)
        outcomes = [results.get(timeout=2), results.get(timeout=2)]
        results.close()
        results.join_thread()

        self.assertCountEqual(outcomes, ["updated", "conflict"])
        snapshot = self.store.snapshot()
        self.assertEqual(snapshot["revision"], revision + 1)
        self.assertIn(snapshot["tasks"][0]["title"], {"first writer", "second writer"})

    def test_dependencies_must_pass_before_task_advances(self):
        first, revision, _ = self.store.create_task("Implement store", acceptance="Store works")
        second, revision, _ = self.store.create_task(
            "Test store", dependencies=[first["id"]], acceptance="Focused tests pass",
        )
        with self.assertRaisesRegex(task_store.TaskStoreError, "dependencies must be VERIFIED"):
            self.store.update_task(second["id"], expected_revision=revision, status="IN_PROGRESS")

        self.store.update_task(first["id"], expected_revision=revision, status="IN_PROGRESS")
        revision += 1
        with self.assertRaisesRegex(task_store.TaskStoreError, "VERIFIED tasks require"):
            self.store.update_task(first["id"], expected_revision=revision, status="VERIFIED")
        self.store.update_task(first["id"], expected_revision=revision, status="VERIFIED",
                               test_result="PASS", evidence=["tests/test_task_store.py"])
        next_task, _ = self.store.update_task(second["id"], expected_revision=revision + 1,
                                              status="IN_PROGRESS")
        self.assertEqual(next_task["status"], "IN_PROGRESS")

    def test_dependency_cycle_is_rejected_without_persisting_mutation(self):
        first, revision, _ = self.store.create_task("First")
        second, revision, _ = self.store.create_task("Second", dependencies=[first["id"]])
        before = self.store.path.read_bytes()

        with self.assertRaisesRegex(task_store.TaskStoreError, "cycle"):
            self.store.update_task(first["id"], expected_revision=revision,
                                   dependencies=[second["id"]])

        self.assertEqual(self.store.path.read_bytes(), before)

    def test_verified_and_skipped_are_distinct_and_require_evidence_or_reason(self):
        verified, revision, _ = self.store.create_task("Run focused test", acceptance="Pass")
        skipped, revision, _ = self.store.create_task("Optional platform check")
        with self.assertRaisesRegex(task_store.TaskStoreError, "SKIPPED tasks require"):
            self.store.update_task(skipped["id"], expected_revision=revision, status="SKIPPED")
        skipped, revision = self.store.update_task(
            skipped["id"], expected_revision=revision, status="SKIPPED", skip_reason="User deferred native OS run",
        )
        self.assertEqual(skipped["status"], "SKIPPED")
        with self.assertRaisesRegex(task_store.TaskStoreError, "VERIFIED tasks require"):
            self.store.update_task(verified["id"], expected_revision=revision, status="VERIFIED")

    def test_worker_proposal_fingerprint_cannot_verify_a_task(self):
        item, revision, _ = self.store.create_task("Review worker proposal", acceptance="Coordinator tests pass")
        marker = "worker-proposal-sha256:" + "a" * 64
        with self.assertRaisesRegex(task_store.TaskStoreError, "passing test evidence"):
            self.store.update_task(item["id"], expected_revision=revision, status="VERIFIED",
                                   test_result="PASS", evidence=[marker])
        snapshot = self.store.snapshot()
        self.assertEqual(snapshot["revision"], revision)
        self.assertEqual(snapshot["tasks"][0]["status"], "PENDING")

    def test_verified_task_amendment_reopens_and_discards_stale_evidence(self):
        task, revision, _ = self.store.create_task("Original task", acceptance="Original behavior passes")
        self.store.update_task(task["id"], expected_revision=revision, status="IN_PROGRESS")
        revision += 1
        self.store.update_task(task["id"], expected_revision=revision, status="VERIFIED",
                               test_result="PASS", evidence=["tests/test_task_store.py"])
        revision += 1
        before = self.store.path.read_bytes()
        with self.assertRaisesRegex(task_store.TaskStoreError, "reopening it as PENDING"):
            self.store.update_task(task["id"], expected_revision=revision,
                                   title="Corrected task", status="VERIFIED",
                                   test_result="PASS", evidence=["old evidence"])
        self.assertEqual(self.store.path.read_bytes(), before)

        amended, revision = self.store.update_task(task["id"], expected_revision=revision,
                                                   title="Corrected task")
        self.assertEqual(revision, 4)
        self.assertEqual(amended["status"], "PENDING")
        self.assertEqual(amended["test_result"], "NOT_RUN")
        self.assertEqual(amended["evidence"], [])

    def test_supersession_is_preserved_and_dependants_are_blocked(self):
        old, revision, _ = self.store.create_task("Old goal")
        dependant, revision, _ = self.store.create_task("Dependent task", dependencies=[old["id"]])
        replacement, revision, created = self.store.create_task(
            "Corrected goal", supersedes=[old["id"]], expected_revision=revision,
        )

        self.assertTrue(created)
        rows = {row["id"]: row for row in self.store.list_tasks()["tasks"]}
        self.assertEqual(rows[old["id"]]["status"], "SUPERSEDED")
        self.assertEqual(rows[old["id"]]["superseded_by"], replacement["id"])
        self.assertEqual(rows[replacement["id"]]["supersedes"], [old["id"]])
        self.assertEqual(rows[dependant["id"]]["status"], "BLOCKED")

    def test_corrupt_or_unknown_schema_data_is_never_overwritten(self):
        self.store.home.mkdir(parents=True, exist_ok=True)
        self.store.path.write_text("{corrupt", encoding="utf-8")
        with self.assertRaisesRegex(task_store.TaskStoreError, "invalid"):
            self.store.create_task("Must preserve corrupt input")
        self.assertEqual(self.store.path.read_text(encoding="utf-8"), "{corrupt")

        payload = {"schema_version": 99, "project_id": self.store.project_id,
                   "revision": 0, "updated_at": None, "tasks": []}
        self.store.path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaisesRegex(task_store.TaskStoreError, "unsupported task data schema"):
            self.store.snapshot()

    def test_task_data_symlink_is_refused(self):
        other_project = self.base / "symlink target project"
        other_project.mkdir()
        other = task_store.TaskStore(other_project, aec_home=self.aec_home,
                                     state_home=self.state, registered_roots=[self.project, other_project])
        other.create_task("Do not leak across roots")
        self.store.home.mkdir(parents=True, exist_ok=True)
        self.store.path.symlink_to(other.path)

        with self.assertRaisesRegex(task_store.TaskStoreError, "must not be a symlink"):
            self.store.snapshot()

    def test_dangling_task_home_symlink_is_refused_without_creating_target(self):
        target = self.base / "missing task target"
        self.state.mkdir(parents=True, exist_ok=True)
        self.store.home.symlink_to(target, target_is_directory=True)

        with self.assertRaisesRegex(task_store.TaskStoreError, "cannot be a symlink"):
            self.store.snapshot()
        self.assertFalse(target.exists())

    def test_failed_atomic_replace_keeps_previous_revision(self):
        task, revision, _ = self.store.create_task("Stable before failure")
        previous = self.store.path.read_bytes()
        with patch.object(task_store.os, "replace", side_effect=OSError("simulated replace failure")):
            with self.assertRaisesRegex(task_store.TaskStoreError, "atomic task update failed"):
                self.store.update_task(task["id"], expected_revision=revision,
                                       title="Must not partially land")
        self.assertEqual(self.store.path.read_bytes(), previous)

    def test_size_quota_rejects_update_without_partial_file(self):
        limited = task_store.TaskStore(self.project, aec_home=self.aec_home,
                                       state_home=self.state, registered_roots=[self.project],
                                       max_bytes=512)
        with self.assertRaisesRegex(task_store.TaskStoreError, "size limit"):
            limited.create_task("x" * 500, acceptance="y" * 500)
        self.assertFalse(limited.path.exists())

    def test_import_is_atomic_ordered_and_idempotent(self):
        titles = ["Add task import", "Test replay handling"]
        first, revision, created, superseded = self.store.import_tasks(
            titles, source_key="prompt-event-a", capture_group_key="codex-session-a",
            acceptance="Focused import tests pass",
        )
        replay, replay_revision, replay_created, replay_superseded = self.store.import_tasks(
            titles, source_key="prompt-event-a", capture_group_key="codex-session-a",
            acceptance="Changed replay metadata must not amend existing tasks",
        )

        self.assertEqual([task["title"] for task in first], titles)
        self.assertEqual([task["id"] for task in first], [task["id"] for task in replay])
        self.assertEqual((revision, created, superseded), (1, 2, 0))
        self.assertEqual((replay_revision, replay_created, replay_superseded), (1, 0, 0))
        self.assertTrue(all(task["capture_group_hash"] for task in first))
        self.assertNotIn("codex-session-a", self.store.path.read_text(encoding="utf-8"))

    def test_import_correction_supersedes_prior_group_and_blocks_dependants(self):
        old, revision, _, _ = self.store.import_tasks(
            ["Build task CLI", "Verify task CLI"], source_key="prompt-event-old",
            capture_group_key="codex-session-b",
        )
        dependant, revision, _ = self.store.create_task(
            "Publish only after task CLI", dependencies=[old[0]["id"]], expected_revision=revision,
        )
        replacement, revision, created, superseded = self.store.import_tasks(
            ["Repair task CLI", "Verify task CLI"], source_key="prompt-event-new",
            capture_group_key="codex-session-b", supersede_previous=True,
            expected_revision=revision,
        )

        self.assertEqual([task["title"] for task in replacement], ["Repair task CLI", "Verify task CLI"])
        self.assertEqual((created, superseded), (1, 1))
        rows = {task["id"]: task for task in self.store.snapshot()["tasks"]}
        self.assertEqual(rows[old[0]["id"]]["status"], "SUPERSEDED")
        self.assertEqual(rows[old[0]["id"]]["superseded_by"], replacement[0]["id"])
        self.assertEqual(rows[dependant["id"]]["status"], "BLOCKED")
        self.assertEqual(rows[replacement[1]["id"]]["id"], old[1]["id"])

    def test_import_refuses_invalid_lists_without_changing_store(self):
        original = self.store.path.read_bytes() if self.store.path.exists() else None
        with self.assertRaisesRegex(task_store.TaskStoreError, "duplicate titles"):
            self.store.import_tasks(["Same title", "same title"], source_key="duplicate")
        with self.assertRaisesRegex(task_store.TaskStoreError, "1 to 25"):
            self.store.import_tasks([], source_key="empty")
        self.assertEqual(self.store.path.read_bytes() if self.store.path.exists() else None, original)

    def test_failed_atomic_import_leaves_no_partial_task_records(self):
        with patch.object(task_store.os, "replace", side_effect=OSError("simulated import replace failure")):
            with self.assertRaisesRegex(task_store.TaskStoreError, "atomic task update failed"):
                self.store.import_tasks(["Add task import", "Verify task import"], source_key="atomic-import")
        self.assertFalse(self.store.path.exists())


if __name__ == "__main__":
    unittest.main()

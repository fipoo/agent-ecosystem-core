"""Regression coverage for AEC's external Graphify parent registry."""

import hashlib
import importlib
import json
import os
import platform
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


AEC = Path(__file__).resolve().parents[1] / "scripts" / "aec"


def _xdg_graph_store(data_home):
    product = "AI Engineering" if platform.system() in {"Windows", "Darwin"} else "ai-engineering"
    return (Path(data_home) / product / "graphs").resolve()


class GraphifyRootPathTests(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(AEC.parent))
        self.registry = importlib.import_module("graphify_registry")

    def test_resolves_linux_xdg_and_default_data_roots(self):
        with tempfile.TemporaryDirectory(prefix="aec-graph-root-linux-") as temp:
            home = Path(temp).resolve() / "home"
            xdg = Path(temp).resolve() / "xdg data"
            self.assertEqual(
                self.registry.resolve_graph_root({"XDG_DATA_HOME": str(xdg)}, home, "Linux"),
                (xdg / "ai-engineering" / "graphs").resolve(),
            )
            self.assertEqual(
                self.registry.resolve_graph_root({}, home, "Linux"),
                (home / ".local" / "share" / "ai-engineering" / "graphs").resolve(),
            )

    def test_resolves_macos_and_windows_user_data_roots(self):
        with tempfile.TemporaryDirectory(prefix="aec-graph-root-portable-") as temp:
            home = Path(temp).resolve() / "home"
            mac = self.registry.resolve_graph_root({}, home, "Darwin")
            self.assertEqual(mac, (home / "Library" / "Application Support" / "AI Engineering" / "graphs").resolve())

            local = Path(temp).resolve() / "Local AppData"
            windows = self.registry.resolve_graph_root({"LOCALAPPDATA": str(local)}, home, "Windows")
            self.assertEqual(windows, (local / "AI Engineering" / "graphs").resolve())
            fallback = self.registry.resolve_graph_root({}, home, "Windows")
            self.assertEqual(fallback, (home / "AppData" / "Local" / "AI Engineering" / "graphs").resolve())

    def test_explicit_graph_home_must_be_absolute_and_overrides_platform_default(self):
        with tempfile.TemporaryDirectory(prefix="aec-graph-root-override-") as temp:
            custom = Path(temp).resolve() / "external graph store"
            self.assertEqual(
                self.registry.resolve_graph_root({
                    "AEC_GRAPH_HOME": str(custom),
                    "XDG_DATA_HOME": str(Path(temp).resolve() / "lower-priority-xdg"),
                }, Path(temp).resolve(), "Windows"),
                custom.resolve(),
            )
        with self.assertRaisesRegex(self.registry.GraphifyRegistryError, "AEC_GRAPH_HOME must be an absolute path"):
            self.registry.resolve_graph_root({"AEC_GRAPH_HOME": "relative/graphs"}, Path.cwd(), "Linux")

    def test_rejects_relative_platform_data_roots(self):
        with self.assertRaisesRegex(self.registry.GraphifyRegistryError, "XDG_DATA_HOME must be an absolute path"):
            self.registry.resolve_graph_root({"XDG_DATA_HOME": "relative/data"}, Path.cwd(), "Linux")
        with self.assertRaisesRegex(self.registry.GraphifyRegistryError, "LOCALAPPDATA must be an absolute path"):
            self.registry.resolve_graph_root({"LOCALAPPDATA": "relative/appdata"}, Path.cwd(), "Windows")


class GraphifyRegistryCliTests(unittest.TestCase):
    def test_register_command_persists_one_explicit_canonical_root(self):
        with tempfile.TemporaryDirectory(prefix="aec-graph-registry-") as temp:
            workspace = Path(temp).resolve()
            data_home = workspace / "user data"
            selected_root = workspace / "selected project"
            selected_root.mkdir()
            env = os.environ.copy()
            env.pop("AEC_GRAPH_HOME", None)
            env.update({
                "HOME": str(workspace / "home"),
                "USERPROFILE": str(workspace / "home"),
                "XDG_DATA_HOME": str(data_home),
                "AEC_HOME": str(AEC.parents[1]),
                "AEC_STATE_HOME": str(workspace / "aec state"),
            })
            result = subprocess.run(
                [sys.executable, str(AEC), "graph", "register", str(selected_root), "--json"],
                cwd=workspace,
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            response = json.loads(result.stdout)
            expected_root = str(selected_root.resolve())
            sys.path.insert(0, str(AEC.parent))
            expected_key = importlib.import_module("graphify_registry").project_id_for_root(selected_root)
            self.assertEqual(response["root"]["project_id"], expected_key)
            self.assertEqual(response["root"]["root_path"], expected_root)
            self.assertEqual(response["root"]["status"], "MISSING_SHARD")
            registry_path = _xdg_graph_store(data_home) / "parent" / "registry.json"
            registry = json.loads(registry_path.read_text(encoding="utf-8"))
            self.assertEqual([row["project_id"] for row in registry["roots"]], [expected_key])

    def test_register_many_preview_is_explicit_and_does_not_write_graph_state(self):
        with tempfile.TemporaryDirectory(prefix="aec-graph-register-many-preview-") as temp:
            workspace = Path(temp).resolve()
            data_home = workspace / "user data"
            first = workspace / "project one"
            missing = workspace / "not mounted"
            first.mkdir()
            env = os.environ.copy()
            env.pop("AEC_GRAPH_HOME", None)
            env.update({
                "HOME": str(workspace / "home"),
                "USERPROFILE": str(workspace / "home"),
                "XDG_DATA_HOME": str(data_home),
                "AEC_HOME": str(AEC.parents[1]),
                "AEC_STATE_HOME": str(workspace / "aec state"),
            })

            result = subprocess.run(
                [sys.executable, str(AEC), "graph", "register-many", str(first), str(missing), "--dry-run", "--json"],
                cwd=workspace,
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            response = json.loads(result.stdout)
            self.assertEqual(response["status"], "PREVIEW")
            self.assertEqual(response["max_roots_per_batch"], 64)
            self.assertEqual([row["status"] for row in response["roots"]], ["ELIGIBLE", "MISSING"])
            self.assertFalse(_xdg_graph_store(data_home).exists())

    def test_register_many_cli_persists_each_explicit_root_without_building_shards(self):
        with tempfile.TemporaryDirectory(prefix="aec-graph-register-many-cli-") as temp:
            workspace = Path(temp).resolve()
            data_home = workspace / "user data"
            roots = [workspace / f"project {index}" for index in range(4)]
            for root in roots:
                root.mkdir()
            env = os.environ.copy()
            env.pop("AEC_GRAPH_HOME", None)
            env.update({
                "HOME": str(workspace / "home"),
                "USERPROFILE": str(workspace / "home"),
                "XDG_DATA_HOME": str(data_home),
                "AEC_HOME": str(AEC.parents[1]),
                "AEC_STATE_HOME": str(workspace / "aec state"),
            })

            result = subprocess.run(
                [sys.executable, str(AEC), "graph", "register-many", *map(str, roots), "--json"],
                cwd=workspace,
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            response = json.loads(result.stdout)
            self.assertEqual(response["status"], "REGISTERED")
            self.assertEqual([row["status"] for row in response["roots"]], ["REGISTERED"] * 4)
            registry_path = _xdg_graph_store(data_home) / "parent" / "registry.json"
            registry = json.loads(registry_path.read_text(encoding="utf-8"))
            self.assertEqual(len(registry["roots"]), 4)
            self.assertTrue(all(not (root / "graphify-out").exists() for root in roots))

    def test_status_reports_live_project_quota_after_storage_changes(self):
        with tempfile.TemporaryDirectory(prefix="aec-graph-status-quota-") as temp:
            workspace = Path(temp).resolve()
            data_home = workspace / "user data"
            selected_root = workspace / "selected project"
            selected_root.mkdir()
            env = os.environ.copy()
            env.pop("AEC_GRAPH_HOME", None)
            env.update({
                "HOME": str(workspace / "home"),
                "USERPROFILE": str(workspace / "home"),
                "XDG_DATA_HOME": str(data_home),
                "AEC_HOME": str(AEC.parents[1]),
                "AEC_STATE_HOME": str(workspace / "aec state"),
            })
            register = subprocess.run(
                [sys.executable, str(AEC), "graph", "register", str(selected_root), "--json"],
                cwd=workspace, env=env, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(register.returncode, 0, register.stderr)
            project_id = json.loads(register.stdout)["root"]["project_id"]
            project_store = _xdg_graph_store(data_home) / project_id
            project_store.mkdir(parents=True, exist_ok=True)
            (project_store / "later-allocation.bin").write_bytes(b"graph storage changed after registration" * 2048)

            status = subprocess.run(
                [sys.executable, str(AEC), "graph", "status", "--json"],
                cwd=workspace, env=env, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(status.returncode, 2, status.stderr)
            root_status = json.loads(status.stdout)["roots"][0]
            sys.path.insert(0, str(AEC.parent))
            registry_api = importlib.import_module("graphify_registry")
            self.assertEqual(root_status["quota"]["allocated_bytes"], registry_api._allocated_bytes(project_store))
            self.assertGreater(root_status["quota"]["allocated_bytes"], 0)


class GraphifyParentIndexTests(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(AEC.parent))
        self.registry_module = importlib.import_module("graphify_registry")

    def test_registration_builds_one_membership_edge_per_explicit_root(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-graph-") as temp:
            workspace = Path(temp).resolve()
            graph_root = workspace / "external graph store"
            first = workspace / "first project"
            second = workspace / "second project"
            first.mkdir(); second.mkdir()

            first_record = self.registry_module.register_root(first, graph_root=graph_root)
            status = self.registry_module.parent_graph_status(graph_root=graph_root)
            graph_path = graph_root / "parent" / "graphify-out" / "graph.json"
            graph = json.loads(graph_path.read_text(encoding="utf-8"))
            self.assertEqual(status["status"], "CURRENT")
            self.assertEqual(first_record["status"], "MISSING_SHARD")
            self.assertEqual(len(graph["nodes"]), 2)
            self.assertEqual(len(graph["links"]), 1)
            self.assertEqual(graph["links"][0]["relation"], "contains_shard")
            self.assertEqual(graph["links"][0]["target"], f"project_shard_{first_record['project_id']}")
            self.assertEqual(graph.get("hyperedges"), [])
            self.assertNotIn("depends_on", {link["relation"] for link in graph["links"]})

            self.registry_module.register_root(first, label="first project", graph_root=graph_root)
            second_record = self.registry_module.register_root(second, graph_root=graph_root)
            graph = json.loads(graph_path.read_text(encoding="utf-8"))
            self.assertEqual(len(graph["nodes"]), 3)
            self.assertEqual(len(graph["links"]), 2)
            self.assertEqual(
                {link["target"] for link in graph["links"]},
                {f"project_shard_{first_record['project_id']}", f"project_shard_{second_record['project_id']}"},
            )
            self.assertEqual(self.registry_module.parent_graph_status(graph_root=graph_root)["status"], "CURRENT")

    def test_parent_graph_status_surfaces_registry_membership_drift(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-stale-") as temp:
            workspace = Path(temp).resolve(); graph_root = workspace / "external"; project = workspace / "project"
            project.mkdir()
            self.registry_module.register_root(project, graph_root=graph_root)
            graph_path = graph_root / "parent" / "graphify-out" / "graph.json"
            graph = json.loads(graph_path.read_text(encoding="utf-8"))
            graph["links"] = []
            graph_path.write_text(json.dumps(graph), encoding="utf-8")
            status = self.registry_module.parent_graph_status(graph_root=graph_root)
            self.assertEqual(status["status"], "STALE")

            repaired = self.registry_module.sync_parent_graph(graph_root=graph_root)
            self.assertEqual(repaired["status"], "CURRENT")
            self.assertEqual(self.registry_module.parent_graph_status(graph_root=graph_root)["status"], "CURRENT")

    @unittest.skipIf(os.name == "nt", "POSIX directory mode bits are required for this read-only fixture")
    def test_parent_only_sync_updates_external_index_without_mutating_project_roots(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-isolation-") as temp:
            workspace = Path(temp).resolve()
            graph_root = workspace / "external graph store"
            projects = [workspace / "first project", workspace / "second project"]
            for index, project in enumerate(projects):
                source = project / "src" / "app.py"
                source.parent.mkdir(parents=True)
                source.write_text(f"def app_{index}(): return {index}\n", encoding="utf-8")
                self.graphify_shard(project, graph_root)
                self.registry_module.register_root(project, graph_root=graph_root)

            def snapshot(root):
                paths = [root, *root.rglob("*")]
                return {
                    path.relative_to(root.parent).as_posix(): (
                        "directory" if path.is_dir() else "file",
                        stat.S_IMODE(path.stat().st_mode),
                        None if path.is_dir() else self.registry_module._sha256_file(path),
                    )
                    for path in paths
                }

            modes = {
                path: stat.S_IMODE(path.stat().st_mode)
                for project in projects for path in [project, *project.rglob("*")]
            }
            parent_path = graph_root / "parent" / "graphify-out" / "graph.json"
            parent_payload = json.loads(parent_path.read_text(encoding="utf-8"))
            parent_payload["links"] = []
            parent_path.write_text(json.dumps(parent_payload), encoding="utf-8")
            self.assertEqual(self.registry_module.parent_graph_status(graph_root=graph_root)["status"], "STALE")

            try:
                for path in modes:
                    path.chmod(0o500 if path.is_dir() else 0o400)
                before = {project: snapshot(project) for project in projects}
                parent = self.registry_module.sync_parent_graph(graph_root=graph_root)
                self.assertEqual(parent["status"], "CURRENT")
                self.assertEqual(self.registry_module.parent_graph_status(graph_root=graph_root)["status"], "CURRENT")
                self.assertTrue(Path(parent["graph_path"]).is_relative_to(graph_root.resolve()))
                self.assertEqual({project: snapshot(project) for project in projects}, before)
                self.assertTrue(all(
                    self.registry_module.resolve_registered_root(project, graph_root=graph_root)["resolution_status"] == "READY"
                    for project in projects
                ))
            finally:
                for path, mode in modes.items():
                    path.chmod(mode)

    def test_setup_bootstrap_is_dry_run_safe_and_registers_only_selected_root(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-bootstrap-") as temp:
            workspace = Path(temp).resolve()
            graph_root = workspace / "external graphs"
            project = workspace / "aec source"
            arbitrary = workspace / "unselected project"
            project.mkdir(); arbitrary.mkdir()
            preview = self.registry_module.bootstrap_parent_graph(project, graph_root=graph_root, dry_run=True)
            self.assertEqual(preview["status"], "DRY_RUN")
            self.assertTrue(preview["would_register"])
            self.assertFalse(graph_root.exists())

            result = self.registry_module.bootstrap_parent_graph(
                project, label="Agent Ecosystem Core", graph_root=graph_root,
            )
            self.assertEqual(result["status"], "READY")
            registry = self.registry_module.load_registry(graph_root=graph_root)
            self.assertEqual([row["root_path"] for row in registry["roots"]], [str(project.resolve())])
            self.assertEqual(result["parent_index"]["root_count"], 1)
            self.assertEqual(self.registry_module.parent_graph_status(graph_root=graph_root)["status"], "CURRENT")
            self.assertFalse((arbitrary / "graphify-out").exists())

    def test_sync_registered_graphs_refreshes_only_registry_members_sequentially(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-sync-roots-") as temp:
            workspace = Path(temp).resolve()
            graph_root = workspace / "external graphs"
            roots = [workspace / name for name in ("one", "two", "unregistered")]
            for root in roots:
                root.mkdir()
            for root in roots[:2]:
                self.graphify_shard(root, graph_root)
                self.registry_module.register_root(root, graph_root=graph_root)
            calls = []
            events = []

            def refresh(root, **kwargs):
                calls.append(Path(root))
                events.append(("child", Path(root)))
                return {"status": "CURRENT", "code_refresh": "INCREMENTAL", "semantic_documents_pending": False}

            sync_parent = self.registry_module.sync_parent_graph

            def reconcile_parent(**kwargs):
                events.append(("parent", None))
                return sync_parent(**kwargs)

            with patch.object(self.registry_module, "refresh_registered_root", side_effect=refresh), \
                 patch.object(self.registry_module, "sync_parent_graph", side_effect=reconcile_parent):
                result = self.registry_module.sync_registered_graphs(graph_root=graph_root)
            self.assertEqual(result["status"], "CURRENT")
            self.assertEqual(set(calls), set(roots[:2]))
            self.assertEqual(calls, sorted(roots[:2], key=self.registry_module.project_id_for_root))
            self.assertEqual(events, [("child", root) for root in calls] + [("parent", None)])
            self.assertEqual(result["processed_roots"], 2)
            self.assertEqual(result["parent_index"]["status"], "CURRENT")
            self.assertFalse((roots[2] / "graphify-out").exists())

    def test_sync_budget_marks_unattempted_roots_blocked_and_still_reconciles_parent(self):
        api = self.registry_module
        with tempfile.TemporaryDirectory(prefix="aec-parent-sync-budget-") as temp:
            workspace = Path(temp).resolve()
            graph_root = workspace / "external"
            roots = [workspace / "first", workspace / "second"]
            for root in roots:
                root.mkdir()
                self.graphify_shard(root, graph_root)
                api.register_root(root, graph_root=graph_root)

            clock = [0.0]

            def advance_clock(root, **kwargs):
                clock[0] += 2.0
                return {"status": "CURRENT", "code_refresh": "INCREMENTAL"}

            with patch.object(api.time, "monotonic", side_effect=lambda: clock[0]), \
                 patch.object(api, "refresh_registered_root", side_effect=advance_clock) as refresh:
                result = api.sync_registered_graphs(
                    graph_root=graph_root, total_budget_seconds=1.0,
                )

        refresh.assert_called_once()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["processed_roots"], 1)
        self.assertEqual(result["remaining_roots"], 1)
        self.assertEqual(
            [row.get("failure_class") for row in result["roots"]],
            [None, "SWEEP_BUDGET_EXHAUSTED"],
        )
        self.assertEqual(result["roots"][1]["automatic_retries"], 0)
        self.assertEqual(result["parent_index"]["status"], "CURRENT")

    def test_sync_budgeted_runs_rotate_start_root_fairly_across_sweeps(self):
        api = self.registry_module
        with tempfile.TemporaryDirectory(prefix="aec-parent-sync-fairness-") as temp:
            workspace = Path(temp).resolve()
            graph_root = workspace / "external"
            roots = [workspace / f"project-{index}" for index in range(3)]
            for root in roots:
                root.mkdir()
                self.graphify_shard(root, graph_root)
                api.register_root(root, graph_root=graph_root)
            ordered = sorted(roots, key=api.project_id_for_root)
            clock = [0.0]
            calls = []

            def slow_refresh(root, **kwargs):
                calls.append(Path(root))
                clock[0] += 2.0
                raise api.GraphifyRegistryError("source changed during refresh")

            with patch.object(api.time, "monotonic", side_effect=lambda: clock[0]), \
                 patch.object(api, "refresh_registered_root", side_effect=slow_refresh):
                first = api.sync_registered_graphs(graph_root=graph_root, total_budget_seconds=1.0)
                second = api.sync_registered_graphs(graph_root=graph_root, total_budget_seconds=1.0)
                third = api.sync_registered_graphs(graph_root=graph_root, total_budget_seconds=1.0)

        self.assertEqual(calls, ordered)
        self.assertEqual(first["roots"][0]["failure_class"], "SOURCE_RACE")
        self.assertEqual(first["roots"][1]["failure_class"], "SWEEP_BUDGET_EXHAUSTED")
        self.assertEqual(second["roots"][0]["root"], str(ordered[1]))
        self.assertEqual(second["roots"][1]["failure_class"], "SWEEP_BUDGET_EXHAUSTED")
        self.assertEqual(third["roots"][0]["root"], str(ordered[2]))
        self.assertEqual(third["roots"][1]["failure_class"], "SWEEP_BUDGET_EXHAUSTED")

    def test_sync_cursor_stress_makes_progress_for_synthetic_16_and_64_root_sets(self):
        api = self.registry_module
        for root_count in (16, 64):
            with self.subTest(root_count=root_count), tempfile.TemporaryDirectory(
                prefix=f"aec-parent-sync-stress-{root_count}-",
            ) as temp:
                workspace = Path(temp).resolve()
                graph_root = workspace / "external"
                roots = [workspace / f"project-{index:03d}" for index in range(root_count)]
                for root in roots:
                    root.mkdir()
                    api.register_root(root, graph_root=graph_root)
                ordered = sorted(roots, key=api.project_id_for_root)
                clock = [0.0]
                calls = []

                def slow_changed_root(root, **kwargs):
                    calls.append(Path(root))
                    clock[0] += 2.0
                    raise api.GraphifyRegistryError("source changed during refresh")

                with patch.object(api.time, "monotonic", side_effect=lambda: clock[0]), \
                     patch.object(api, "refresh_registered_root", side_effect=slow_changed_root):
                    for _ in range(root_count):
                        result = api.sync_registered_graphs(
                            graph_root=graph_root, total_budget_seconds=1.0,
                        )
                        self.assertEqual(result["processed_roots"], 1)
                        self.assertEqual(len(result["roots"]), root_count)

                self.assertEqual(calls, ordered)

    def test_sync_refuses_a_concurrent_full_sweep_without_starting_duplicate_refreshes(self):
        api = self.registry_module
        with tempfile.TemporaryDirectory(prefix="aec-parent-sync-lock-") as temp:
            workspace = Path(temp).resolve()
            graph_root = workspace / "external"
            roots = [workspace / f"project-{index}" for index in range(2)]
            for root in roots:
                root.mkdir()
                self.graphify_shard(root, graph_root)
                api.register_root(root, graph_root=graph_root)
            refresh = Mock(return_value={"status": "CURRENT"})

            class BusyLock:
                def __enter__(self):
                    return False

                def __exit__(self, exc_type, exc_value, traceback):
                    return False

            with patch.object(api, "file_lock", return_value=BusyLock()), patch.object(
                api, "refresh_registered_root", refresh,
            ):
                result = api.sync_registered_graphs(graph_root=graph_root)

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["processed_roots"], 0)
        self.assertEqual({row["root"] for row in result["roots"]}, {str(root) for root in roots})
        self.assertTrue(all(row["failure_class"] == "SYNC_LOCK_CONTENTION" for row in result["roots"]))
        refresh.assert_not_called()

    def test_sync_preserves_unknown_progress_state_and_refuses_to_refresh(self):
        api = self.registry_module
        with tempfile.TemporaryDirectory(prefix="aec-parent-sync-progress-owner-") as temp:
            workspace = Path(temp).resolve()
            graph_root = workspace / "external"
            root = workspace / "project"
            root.mkdir()
            self.graphify_shard(root, graph_root)
            api.register_root(root, graph_root=graph_root)
            progress = graph_root / "parent" / "sync-progress.json"
            unknown_state = '{"owner":"user-owned","next_project_id":"keep"}\n'
            progress.write_text(unknown_state, encoding="utf-8")
            refresh = Mock(return_value={"status": "CURRENT"})

            with patch.object(api, "refresh_registered_root", refresh):
                with self.assertRaisesRegex(api.GraphifyRegistryError, "unknown owner or schema"):
                    api.sync_registered_graphs(graph_root=graph_root)
            self.assertEqual(progress.read_text(encoding="utf-8"), unknown_state)
            refresh.assert_not_called()

    def test_sync_rejects_invalid_total_budget(self):
        with self.assertRaisesRegex(self.registry_module.GraphifyRegistryError, "budget"):
            self.registry_module.sync_registered_graphs(graph_root=Path("/tmp/graphs"), total_budget_seconds=0)

    def test_sync_attempts_missing_and_unrecoverable_stale_shard_recovery(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-sync-stale-") as temp:
            workspace = Path(temp).resolve(); graph_root = workspace / "external"; missing = workspace / "missing shard"; stale = workspace / "stale shard"
            missing.mkdir(); stale.mkdir()
            self.registry_module.register_root(missing, graph_root=graph_root)
            shard = self.graphify_shard(stale, graph_root)
            record = self.registry_module.register_root(stale, graph_root=graph_root)
            shard.write_text(shard.read_text(encoding="utf-8").replace('"label": "A"', '"label": "changed"'), encoding="utf-8")
            calls = []

            def recover(root, **kwargs):
                calls.append(Path(root))
                if Path(root) == missing:
                    return {"status": "UPDATED", "code_refresh": "FULL_LOCAL"}
                raise self.registry_module.GraphifyRegistryError("fixture rebuild failed safely")

            with patch.object(self.registry_module, "refresh_registered_root", side_effect=recover):
                result = self.registry_module.sync_registered_graphs(graph_root=graph_root)
            self.assertEqual(result["status"], "BLOCKED")
            statuses = {Path(row["root"]).name: row["status"] for row in result["roots"]}
            self.assertEqual(statuses, {"missing shard": "UPDATED", "stale shard": "BLOCKED"})
            self.assertEqual(calls, sorted([missing, stale], key=self.registry_module.project_id_for_root))
            registry = self.registry_module.load_registry(graph_root=graph_root)
            stale_record = next(row for row in registry["roots"] if row["project_id"] == record["project_id"])
            self.assertNotEqual(stale_record["graph_sha256"], self.registry_module._sha256_file(shard))

    def test_sync_routes_registered_stale_shard_to_safe_refresh(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-sync-stale-recovery-") as temp:
            workspace = Path(temp).resolve()
            graph_root = workspace / "external"
            project = workspace / "registered project"
            project.mkdir()
            shard = self.graphify_shard(project, graph_root)
            self.registry_module.register_root(project, graph_root=graph_root)
            shard.write_text(shard.read_text(encoding="utf-8").replace('"label": "A"', '"label": "changed"'), encoding="utf-8")

            def refresh(root, **kwargs):
                self.assertEqual(Path(root), project)
                self.assertEqual(kwargs["graph_root"], graph_root)
                return {"status": "CURRENT", "code_refresh": "INCREMENTAL", "semantic_documents_pending": False}

            with patch.object(self.registry_module, "refresh_registered_root", side_effect=refresh) as refresh_call:
                result = self.registry_module.sync_registered_graphs(graph_root=graph_root)

            refresh_call.assert_called_once()
            self.assertEqual(result["status"], "CURRENT")
            self.assertEqual(result["roots"][0]["status"], "CURRENT")

    def test_sync_surfaces_cross_shard_links_without_source_freshness_evidence(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-sync-unverified-link-") as temp:
            workspace=Path(temp).resolve(); graph_root=workspace / "external"; first=workspace / "first"; second=workspace / "second"
            for root in (first, second):
                root.mkdir()
                (root / "src").mkdir()
                (root / "src/a.py").write_text("def shared(): return 1\n", encoding="utf-8")
                self.graphify_shard(root, graph_root)
                self.registry_module.register_root(root, graph_root=graph_root)
            self.registry_module.add_cross_shard_link(
                first, "node-a", "src/a.py", second, "node-a", "src/a.py",
                "calls", 1.0, "USER_VERIFIED", "L1", graph_root=graph_root,
            )
            registry = self.registry_module.load_registry(graph_root=graph_root)
            registry["cross_shard_links"][0]["freshness"].pop("source_sha256")
            registry["cross_shard_links"][0]["freshness"].pop("target_sha256")
            self.registry_module.save_registry(registry, graph_root=graph_root)
            with patch.object(self.registry_module, "refresh_registered_root", return_value={
                "status": "CURRENT", "code_refresh": "INCREMENTAL", "semantic_documents_pending": False,
            }):
                result = self.registry_module.sync_registered_graphs(graph_root=graph_root)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(len(result["cross_shard_links"]), 1)
        self.assertEqual(result["cross_shard_links"][0]["freshness_status"], "UNVERIFIED_SOURCE")

    def test_sync_preserves_root_results_when_parent_reconciliation_fails(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-sync-parent-failure-") as temp:
            workspace = Path(temp).resolve()
            graph_root = workspace / "external"
            project = workspace / "registered project"
            project.mkdir()
            self.graphify_shard(project, graph_root)
            self.registry_module.register_root(project, graph_root=graph_root)
            refresh_result = {
                "status": "CURRENT", "code_refresh": "INCREMENTAL",
                "semantic_documents_pending": False,
            }

            with patch.object(self.registry_module, "refresh_registered_root", return_value=refresh_result), \
                 patch.object(
                     self.registry_module,
                     "sync_parent_graph",
                     side_effect=self.registry_module.GraphifyRegistryError("parent write denied"),
                 ):
                result = self.registry_module.sync_registered_graphs(graph_root=graph_root)

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["processed_roots"], 1)
        self.assertEqual(result["roots"][0]["status"], "CURRENT")
        self.assertEqual(result["parent_index"]["status"], "BLOCKED")
        self.assertIn("parent write denied", result["parent_index"]["reason"])

    def test_sync_preserves_root_results_when_link_validation_raises(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-sync-link-failure-") as temp:
            workspace = Path(temp).resolve()
            graph_root = workspace / "external"
            first = workspace / "first"
            second = workspace / "second"
            for root in (first, second):
                root.mkdir()
                (root / "src").mkdir()
                (root / "src/a.py").write_text("def shared(): return 1\n", encoding="utf-8")
                self.graphify_shard(root, graph_root)
                self.registry_module.register_root(root, graph_root=graph_root)
            self.registry_module.add_cross_shard_link(
                first, "node-a", "src/a.py", second, "node-a", "src/a.py",
                "calls", 1.0, "USER_VERIFIED", "L1", graph_root=graph_root,
            )
            with patch.object(self.registry_module, "refresh_registered_root", return_value={
                "status": "CURRENT", "code_refresh": "INCREMENTAL", "semantic_documents_pending": False,
            }), patch.object(
                self.registry_module,
                "_link_current_status",
                side_effect=self.registry_module.GraphifyRegistryError("link source became unreadable"),
            ):
                result = self.registry_module.sync_registered_graphs(graph_root=graph_root)

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual([row["status"] for row in result["roots"]], ["CURRENT", "CURRENT"])
        self.assertEqual(len(result["cross_shard_links"]), 1)
        self.assertEqual(result["cross_shard_links"][0]["freshness_status"], "BLOCKED")
        self.assertIn("link source became unreadable", result["cross_shard_links"][0]["reason"])

    def test_sync_returns_bounded_blocker_for_unreadable_registry(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-sync-registry-failure-") as temp:
            graph_root = Path(temp).resolve() / "external"
            registry_path = graph_root / "parent" / "registry.json"
            registry_path.parent.mkdir(parents=True)
            registry_path.write_text("{invalid json", encoding="utf-8")

            result = self.registry_module.sync_registered_graphs(graph_root=graph_root)

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["processed_roots"], 0)
        self.assertEqual(result["roots"], [])
        self.assertEqual(result["parent_index"]["status"], "BLOCKED")
        self.assertIn("registry", result["registry_error"])

    def test_sync_continues_independent_roots_after_one_refresh_fails(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-sync-root-failure-") as temp:
            workspace = Path(temp).resolve()
            graph_root = workspace / "external"
            roots = [workspace / "first", workspace / "second"]
            for root in roots:
                root.mkdir()
                self.graphify_shard(root, graph_root)
                self.registry_module.register_root(root, graph_root=graph_root)

            def refresh(root, **kwargs):
                if Path(root).name == "first":
                    raise self.registry_module.GraphifyRegistryError("first root refresh failed")
                return {"status": "CURRENT", "code_refresh": "INCREMENTAL", "semantic_documents_pending": False}

            with patch.object(self.registry_module, "refresh_registered_root", side_effect=refresh):
                result = self.registry_module.sync_registered_graphs(graph_root=graph_root)

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["processed_roots"], 2)
        statuses = {Path(row["root"]).name: row["status"] for row in result["roots"]}
        self.assertEqual(statuses, {"first": "BLOCKED", "second": "CURRENT"})
        self.assertEqual(result["parent_index"]["status"], "CURRENT")

    def test_graph_sync_cli_reconciles_empty_parent_without_discovering_roots(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-sync-cli-") as temp:
            workspace = Path(temp).resolve()
            graph_root = workspace / "external graph store"
            env = os.environ.copy()
            env.pop("AEC_GRAPH_HOME", None)
            env.update({"HOME": str(workspace / "home"), "AEC_GRAPH_HOME": str(graph_root), "AEC_HOME": str(AEC.parents[1])})
            result = subprocess.run(
                [sys.executable, str(AEC), "graph", "sync", "--json"], cwd=workspace,
                env=env, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["status"], "CURRENT")
            self.assertEqual(payload["processed_roots"], 0)
            graph = json.loads((graph_root / "parent" / "graphify-out" / "graph.json").read_text(encoding="utf-8"))
            self.assertEqual(len(graph["nodes"]), 1)
            self.assertEqual(graph["links"], [])

    def graphify_shard(self, root, graph_root):
        project_id = self.registry_module.project_id_for_root(root)
        path = graph_root / project_id / "graphify-out" / "graph.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "graph": {"graphify_version": "fixture"},
            "nodes": [{"id": "node-a", "label": "A", "source_file": "src/a.py"}],
            "links": [], "hyperedges": [],
        }), encoding="utf-8")
        return path

    def test_registration_rejects_graph_store_inside_project_source(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-boundary-") as temp:
            project = Path(temp).resolve() / "project"
            project.mkdir()
            with self.assertRaisesRegex(self.registry_module.GraphifyRegistryError, "outside every registered project source root"):
                self.registry_module.register_root(project, graph_root=project / "graph data")
            self.assertEqual(list(project.iterdir()), [])

    @unittest.skipIf(os.name == "nt", "directory symlink behavior differs on Windows")
    def test_parent_index_status_rejects_symlinked_external_output_directory(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-index-symlink-") as temp:
            workspace=Path(temp).resolve(); graph_root=workspace / "graphs"; outside=workspace / "outside"
            outside.mkdir()
            (graph_root / "parent").mkdir(parents=True)
            (graph_root / "parent" / "graphify-out").symlink_to(outside, target_is_directory=True)
            with self.assertRaisesRegex(self.registry_module.GraphifyRegistryError, "cannot be a symlink"):
                self.registry_module.parent_graph_status(graph_root=graph_root)

    @unittest.skipIf(os.name == "nt", "POSIX directory mode bits are required for this read-only fixture")
    def test_registration_writes_external_parent_for_read_only_source(self):
        with tempfile.TemporaryDirectory(prefix="aec-parent-read-only-") as temp:
            workspace = Path(temp).resolve(); project = workspace / "read only project"; graph_root = workspace / "external data"
            project.mkdir()
            original_mode = stat.S_IMODE(project.stat().st_mode)
            try:
                project.chmod(0o500)
                before_entries = sorted(item.name for item in project.iterdir())
                record = self.registry_module.register_root(project, graph_root=graph_root)
                after_entries = sorted(item.name for item in project.iterdir())
                self.assertEqual(record["status"], "MISSING_SHARD")
                self.assertEqual(before_entries, after_entries)
                self.assertFalse((project / "graphify-out").exists())
                self.assertTrue((graph_root / "parent" / "graphify-out" / "graph.json").is_file())
            finally:
                project.chmod(original_mode)

    def test_status_command_surfaces_stale_shards_and_missing_roots(self):
        with tempfile.TemporaryDirectory(prefix="aec-graph-status-") as temp:
            workspace = Path(temp).resolve()
            data_home = workspace / "user data"
            selected_root = workspace / "selected project"
            selected_root.mkdir()
            expected_root = str(selected_root.resolve())
            sys.path.insert(0, str(AEC.parent))
            expected_key = importlib.import_module("graphify_registry").project_id_for_root(selected_root)
            shard = _xdg_graph_store(data_home) / expected_key / "graphify-out" / "graph.json"
            shard.parent.mkdir(parents=True)
            shard.write_text(json.dumps({"nodes": [{"id": "n1"}], "links": [], "graph": {}}), encoding="utf-8")
            env = os.environ.copy()
            env.pop("AEC_GRAPH_HOME", None)
            env.update({
                "HOME": str(workspace / "home"),
                "USERPROFILE": str(workspace / "home"),
                "XDG_DATA_HOME": str(data_home),
                "AEC_HOME": str(AEC.parents[1]),
                "AEC_STATE_HOME": str(workspace / "aec state"),
            })
            register = subprocess.run(
                [sys.executable, str(AEC), "graph", "register", str(selected_root), "--json"],
                cwd=workspace,
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(register.returncode, 0, register.stderr)

            shard.write_text(json.dumps({"nodes": [{"id": "n2"}], "links": [], "graph": {}}), encoding="utf-8")
            stale = subprocess.run(
                [sys.executable, str(AEC), "graph", "status", "--json"],
                cwd=workspace,
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(stale.returncode, 2, stale.stderr)
            stale_payload = json.loads(stale.stdout)
            self.assertIsNotNone(stale_payload.get("roots"), stale_payload)
            self.assertEqual(stale_payload["roots"][0]["resolution_status"], "STALE")

            moved = workspace / "moved project"
            selected_root.rename(moved)
            missing = subprocess.run(
                [sys.executable, str(AEC), "graph", "status", "--json"],
                cwd=workspace,
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(missing.returncode, 2, missing.stderr)
            missing_payload = json.loads(missing.stdout)
            self.assertIsNotNone(missing_payload.get("roots"), missing_payload)
            self.assertEqual(missing_payload["roots"][0]["resolution_status"], "MISSING_ROOT")

    def test_storage_command_reports_project_and_filesystem_quotas(self):
        with tempfile.TemporaryDirectory(prefix="aec-graph-storage-cli-") as temp:
            workspace = Path(temp).resolve()
            root = workspace / "selected project"
            root.mkdir()
            env = os.environ.copy()
            env.pop("AEC_GRAPH_HOME", None)
            env.update({
                "HOME": str(workspace / "home"),
                "USERPROFILE": str(workspace / "home"),
                "XDG_DATA_HOME": str(workspace / "user data"),
                "AEC_HOME": str(AEC.parents[1]),
                "AEC_STATE_HOME": str(workspace / "aec state"),
            })
            result = subprocess.run(
                [sys.executable, str(AEC), "graph", "storage", str(root), "--json"],
                cwd=workspace, env=env, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["status"], "OK")
            self.assertIsNotNone(payload["storage"]["project"])
            self.assertGreater(payload["storage"]["aggregate"]["limit_bytes"], 0)

    def test_query_command_uses_parent_shard_and_returns_machine_readable_status(self):
        with tempfile.TemporaryDirectory(prefix="aec-graph-query-cli-") as temp:
            workspace = Path(temp).resolve()
            data_home = workspace / "user data"
            graph_store = _xdg_graph_store(data_home)
            selected_root = workspace / "selected project"
            (selected_root / "src").mkdir(parents=True)
            (selected_root / "src" / "entry.py").write_text("def entry(): return 1\n", encoding="utf-8")
            sys.path.insert(0, str(AEC.parent))
            api = importlib.import_module("graphify_registry")
            project_id = api.project_id_for_root(selected_root)
            graph = graph_store / project_id / "graphify-out" / "graph.json"
            graph.parent.mkdir(parents=True)
            graph.write_text(json.dumps({
                "graph": {"graphify_version": "0.9.126"},
                "nodes": [{"id": "entry-node", "label": "entry module", "source_file": "src/entry.py"}],
                "links": [],
            }), encoding="utf-8")
            source = selected_root / "src" / "entry.py"
            digest = hashlib.md5(source.read_bytes(), usedforsecurity=False).hexdigest()
            (graph.parent / "manifest.json").write_text(json.dumps({
                "src/entry.py": {"ast_hash": digest, "semantic_hash": ""},
            }), encoding="utf-8")
            (graph.parent / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 1, "total_words": 5}), encoding="utf-8",
            )
            api.register_root(selected_root, graph_root=graph_store, source_observed_at=api._timestamp())

            fake_bin = workspace / "bin"
            fake_bin.mkdir()
            fake_graphify = fake_bin / ("graphify.py" if os.name == "nt" else "graphify")
            fake_graphify.write_text(
                f"#!{sys.executable}\n"
                "import sys\n"
                "import os\n"
                "from pathlib import Path\n"
                "Path(os.environ['QUERY_ARGS_FILE']).write_text('\\n'.join(sys.argv[1:]), encoding='utf-8')\n"
                "print('NODE entry [src=src/entry.py loc=L1 community=Fixture]')\n",
                encoding="utf-8",
            )
            fake_graphify.chmod(0o700)
            if os.name == "nt":
                fake_graphify.with_suffix(".cmd").write_text(
                    '@echo off\n"' + sys.executable + '" "%~dp0graphify.py" %*\n', encoding="utf-8"
                )
            env = os.environ.copy()
            env.pop("AEC_GRAPH_HOME", None)
            env.update({
                "HOME": str(workspace / "home"),
                "USERPROFILE": str(workspace / "home"),
                "XDG_DATA_HOME": str(data_home),
                "AEC_HOME": str(AEC.parents[1]),
                "AEC_STATE_HOME": str(workspace / "aec state"),
                "QUERY_ARGS_FILE": str(workspace / "query-args.txt"),
                "PATH": str(fake_bin) + os.pathsep + env.get("PATH", ""),
            })
            status = subprocess.run(
                [sys.executable, str(AEC), "graph", "status", "--json"],
                cwd=workspace, env=env, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(status.returncode, 0, status.stderr)
            status_payload = json.loads(status.stdout)
            self.assertEqual(status_payload["status"], "READY")
            self.assertEqual(status_payload["roots"][0]["readiness"], "READY")
            self.assertEqual(status_payload["roots"][0]["status"], "READY")
            self.assertEqual(status_payload["roots"][0]["resolution_status"], "READY")
            result = subprocess.run(
                [sys.executable, str(AEC), "graph", "query", str(selected_root), "entry", "--depth", "2", "--budget", "1000", "--seed", "entry-node", "--json"],
                cwd=workspace,
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            response = json.loads(result.stdout)
            self.assertEqual(response["status"], "READY")
            self.assertEqual(response["project_id"], project_id)
            self.assertEqual(response["parent"]["returncode"], 0)
            self.assertEqual(response["siblings"], [])
            self.assertEqual(response["freshness"], "CURRENT")
            self.assertEqual(response["grounded_status"], "READY")
            forwarded_args = (workspace / "query-args.txt").read_text(encoding="utf-8").splitlines()
            self.assertIn("--seed", forwarded_args)
            self.assertEqual(forwarded_args[forwarded_args.index("--seed") + 1], "entry-node")

            summary = subprocess.run(
                [sys.executable, str(AEC), "graph", "query", str(selected_root), "entry", "--seed", "entry-node"],
                cwd=workspace, env=env, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(summary.returncode, 0, summary.stderr)
            self.assertIn("Graphify query: status=READY; grounded_status=READY; depth=1; budget=native", summary.stdout)
            self.assertIn("NODE entry [src=src/entry.py", summary.stdout)
            self.assertNotIn('"parent"', summary.stdout)
            forwarded_args = (workspace / "query-args.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual(forwarded_args[forwarded_args.index("--depth") + 1], "1")
            self.assertNotIn("--budget", forwarded_args)

            seeded = subprocess.run(
                [sys.executable, str(AEC), "graph", "query", str(selected_root), "entry module"],
                cwd=workspace, env=env, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(seeded.returncode, 0, seeded.stderr)
            self.assertIn("Task seeds: entry-node.", seeded.stdout)
            forwarded_args = (workspace / "query-args.txt").read_text(encoding="utf-8").splitlines()
            self.assertIn("--seed", forwarded_args)
            self.assertEqual(forwarded_args[forwarded_args.index("--seed") + 1], "entry-node")


class GraphifyRegistryApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="aec-graph-registry-api-")
        self.base = Path(self.temp.name).resolve()
        self.graph_store = self.base / "external graphs"
        self.registry_path = self.graph_store / "parent" / "registry.json"
        self.project = self.base / "project one"
        self.project.mkdir()
        self.other_project = self.base / "project two"
        self.other_project.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def api(self):
        sys.path.insert(0, str(AEC.parent))
        try:
            return importlib.import_module("graphify_registry")
        except ImportError as exc:
            self.fail(f"external Graphify registry API is unavailable: {exc}")

    def test_storage_fallback_ignores_directory_metadata_without_block_counts(self):
        api = self.api()
        directory_stat = type("Stat", (), {
            "st_blocks": 0, "st_mode": stat.S_IFDIR | 0o755, "st_size": 4096,
        })()
        file_stat = type("Stat", (), {
            "st_blocks": 0, "st_mode": stat.S_IFREG | 0o600, "st_size": 37,
        })()

        self.assertEqual(api._allocated_stat_bytes(directory_stat), 0)
        self.assertEqual(api._allocated_stat_bytes(file_stat), 37)

    def graph_file(self, project, *, label="A", source_file="src/a.py", node_id="node-a"):
        api = self.api()
        source = project / source_file
        if not source.is_file():
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text("# Graphify fixture source\n", encoding="utf-8")
        project_id = api.project_id_for_root(project)
        graph_dir = self.graph_store / project_id / "graphify-out"
        graph_dir.mkdir(parents=True, exist_ok=True)
        path = graph_dir / "graph.json"
        path.write_text(json.dumps({
            "directed": False,
            "multigraph": False,
            "graph": {"schema_version": 1, "graphify_version": "0.9.126"},
            "nodes": [{"id": node_id, "label": label, "source_file": source_file, "source_location": "L1"}],
            "links": [],
            "hyperedges": [],
        }), encoding="utf-8")
        digest = hashlib.md5(source.read_bytes(), usedforsecurity=False).hexdigest()
        semantic = source.suffix.lower() in api._SEMANTIC_SUFFIXES
        (graph_dir / "manifest.json").write_text(json.dumps({
            source_file: {
                "mtime": int(source.stat().st_mtime),
                "ast_hash": "" if semantic else digest,
                "semantic_hash": digest if semantic else "",
            },
        }), encoding="utf-8")
        (graph_dir / ".graphify_detect.json").write_text(
            json.dumps({"total_files": 1, "total_words": len(source.read_text(encoding="utf-8").split())}),
            encoding="utf-8",
        )
        return path

    def test_query_shard_omits_budget_for_native_graphify_default(self):
        api = self.api()
        with patch.object(api.subprocess, "run", return_value=subprocess.CompletedProcess(
            ["graphify"], 0, "NODE entry [src=src/a.py loc=L1]\n", "",
        )) as run:
            result = api._query_shard(
                "graphify", self.project, self.base / "graph.json", "entry", 1, None,
                seeds=("entry-node",),
            )

        command = run.call_args.args[0]
        self.assertNotIn("--budget", command)
        self.assertIn("--seed", command)
        self.assertEqual(result["returncode"], 0)

    def test_query_missing_graphify_cli_blocks_without_running_or_changing_graphs(self):
        api, record, _, _ = self.registered_link()
        graph_path = self.graph_store / record["project_id"] / "graphify-out" / "graph.json"
        before = api._sha256_file(graph_path)

        with patch.object(api.shutil, "which", return_value=None), patch.object(api, "_query_shard") as query:
            result = api.query_parent_first(
                self.project, "How does this project work?",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertEqual(result["reason"], "Graphify CLI is unavailable")
        query.assert_not_called()
        self.assertEqual(api._sha256_file(graph_path), before)
        self.assertFalse((self.project / "graphify-out").exists())

    def test_incompatible_graphify_cli_blocks_without_retry_or_source_write(self):
        api, record, _, _ = self.registered_link()
        graph_path = self.graph_store / record["project_id"] / "graphify-out" / "graph.json"
        before = api._sha256_file(graph_path)
        incompatible_script = self.base / "incompatible-graphify.py" if os.name == "nt" else self.base / "incompatible-graphify"
        incompatible_script.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "print('unknown Graphify command: query', file=sys.stderr)\n"
            "raise SystemExit(2)\n",
            encoding="utf-8",
        )
        if os.name == "nt":
            incompatible = self.base / "incompatible-graphify.cmd"
            incompatible.write_text(
                '@echo off\n"' + sys.executable + '" "%~dp0incompatible-graphify.py" %*\n',
                encoding="utf-8",
            )
        else:
            incompatible_script.chmod(0o755)
            incompatible = incompatible_script

        result = api.query_parent_first(
            self.project, "How does this project work?",
            graphify_executable=str(incompatible),
            registry_path=self.registry_path, graph_root=self.graph_store,
        )

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertEqual(result["parent"]["returncode"], 2)
        self.assertIn("unknown Graphify command: query", result["parent"]["stderr"])
        self.assertFalse(result["parent"].get("recovery", {}).get("attempted", False))
        self.assertEqual(api._sha256_file(graph_path), before)
        self.assertFalse((self.project / "graphify-out").exists())

    def test_unavailable_external_graph_storage_never_falls_back_into_project(self):
        api = self.api()
        source = self.base / "read only candidate"
        source.mkdir()
        (source / "user-data.txt").write_text("keep this user file", encoding="utf-8")
        unavailable_store = self.base / "graph-store-is-a-file"
        unavailable_store.write_text("preserve external data", encoding="utf-8")
        before_source = sorted(path.name for path in source.iterdir())
        before_store = unavailable_store.read_bytes()

        with self.assertRaises(OSError):
            api.register_root(source, graph_root=unavailable_store)

        self.assertEqual(sorted(path.name for path in source.iterdir()), before_source)
        self.assertEqual((source / "user-data.txt").read_text(encoding="utf-8"), "keep this user file")
        self.assertEqual(unavailable_store.read_bytes(), before_store)
        self.assertFalse((source / "graphify-out").exists())

    def test_retry_seed_selection_stays_in_initial_source_without_graph_reload(self):
        api = self.api()
        output = (
            "NODE current [src=src/a.py loc=L1]\n"
            "NODE shared_label [src=src/b.py loc=L2]\n"
            "NODE shared_label [src=src/c.py loc=L3]\n"
            "NODE next_candidate [src=src/a.py loc=L4]\n"
        )
        with patch.object(api, "_read_graph_data", side_effect=AssertionError("large graph was reloaded")) as read_graph:
            labels = api._query_output_seed_labels(
                output, ("node-id-that-started-query",), skip_leading=1,
            )

        read_graph.assert_not_called()
        self.assertEqual(labels, ["src/a.py::next_candidate"])

    def test_retry_seed_selection_prefers_low_degree_source_local_symbol(self):
        api = self.api()
        output_lines = [
            "NODE register_root() [src=scripts/graphify_registry.py loc=L2149]\n",
            "NODE GraphifyRegistryError [src=scripts/graphify_registry.py loc=L81]\n",
            "NODE _refresh_registered_root_locked() [src=scripts/graphify_registry.py loc=L4975]\n",
            "NODE _ensure_graph_root_external() [src=scripts/graphify_registry.py loc=L288]\n",
        ]
        output_lines.extend(
            f"EDGE GraphifyRegistryError --references--> Dependency{i} at=scripts/graphify_registry.py:L81\n"
            for i in range(8)
        )
        output_lines.extend(
            f"EDGE _refresh_registered_root_locked() --calls--> Helper{i} at=scripts/graphify_registry.py:L4975\n"
            for i in range(5)
        )
        output_lines.extend([
            "EDGE register_root() --calls--> GraphifyRegistryError at=scripts/graphify_registry.py:L2161\n",
            "EDGE register_root() --calls--> _refresh_registered_root_locked() at=scripts/graphify_registry.py:L2163\n",
            "EDGE _ensure_graph_root_external() --calls--> GraphifyRegistryError at=scripts/graphify_registry.py:L295\n",
        ])

        labels = api._query_output_seed_labels(
            "".join(output_lines),
            ("scripts_graphify_registry_register_root",),
            skip_leading=1,
        )

        self.assertEqual(
            labels[0],
            "scripts/graphify_registry.py::_ensure_graph_root_external()",
        )

    def test_retry_seed_selection_prefers_query_relevant_symbol_before_degree(self):
        api = self.api()
        output = (
            "NODE register_root() [src=scripts/graphify_registry.py loc=L2149]\n"
            "NODE _valid_timestamp() [src=scripts/graphify_registry.py loc=L141]\n"
            "NODE _ensure_graph_root_external() [src=scripts/graphify_registry.py loc=L288]\n"
            "EDGE register_root() --calls--> _valid_timestamp() at=scripts/graphify_registry.py:L2160\n"
            "EDGE register_root() --calls--> _ensure_graph_root_external() at=scripts/graphify_registry.py:L2163\n"
            "EDGE _ensure_graph_root_external() --calls--> GraphifyRegistryError at=scripts/graphify_registry.py:L295\n"
        )

        try:
            labels = api._query_output_seed_labels(
                output,
                ("scripts_graphify_registry_register_root",),
                skip_leading=1,
                question="How does register_root enforce the external graph-store boundary?",
            )
        except TypeError as exc:
            self.fail(f"retry selection must include query intent when ranking candidates: {exc}")

        self.assertEqual(
            labels[0],
            "scripts/graphify_registry.py::_ensure_graph_root_external()",
        )

    def test_depth_one_retry_uses_source_qualified_same_file_symbol(self):
        api = self.api()
        graph_data = {
            "nodes": [
                {
                    "id": "scripts_skill_router_recommend_skills",
                    "label": "recommend_skills()",
                    "source_file": "scripts/skill_router.py",
                    "source_location": "L783",
                },
                {
                    "id": "scripts_skill_router_route_task",
                    "label": "route_task()",
                    "source_file": "scripts/skill_router.py",
                    "source_location": "L1083",
                },
            ],
        }
        output = (
            "[i] Complete answer over budget: 2200 tokens > 2000-token budget.\n"
            "NODE recommend_skills() [src=scripts/skill_router.py loc=L783]\n"
            "NODE skill_router.py [src=scripts/skill_router.py loc=L1]\n"
            "NODE route_task() [src=scripts/skill_router.py loc=L1083]\n"
            "NODE main() [src=scripts/aec loc=L810]\n"
        )
        calls = []

        def query(executable, root, graph_path, question, depth, budget, **kwargs):
            seeds = tuple(kwargs.get("seeds") or ())
            calls.append((depth, budget, seeds))
            if seeds == ("scripts_skill_router_route_task",):
                return {"returncode": 0, "stdout": "NODE route_task() [src=scripts/skill_router.py loc=L1083]\n", "stderr": ""}
            if seeds in ((), ("scripts_skill_router_recommend_skills",)):
                return {"returncode": 0, "stdout": output, "stderr": ""}
            return {
                "returncode": 3,
                "stdout": "Ambiguous: 'main()' matches 4 nodes in different files.\n",
                "stderr": "",
            }

        with patch.object(api, "_query_shard", side_effect=query), patch.object(
            api, "_read_graph_data", return_value=graph_data,
        ):
            result = api._query_shard_with_recovery(
                "fake-graphify", self.project, self.base / "graph.json", "route skills",
                1, None, seeds=("scripts_skill_router_recommend_skills",),
            )

        self.assertEqual(result["returncode"], 0)
        self.assertTrue(result["recovery"]["resolved"])
        self.assertEqual(calls, [
            (1, None, ("scripts_skill_router_recommend_skills",)),
            (1, None, ("scripts_skill_router_route_task",)),
        ])

    def test_retry_seed_uses_exact_graph_node_id_when_labels_are_ambiguous(self):
        api = self.api()
        graph_path = self.base / "graph.json"
        graph_data = {
            "nodes": [
                {
                    "id": "scripts_skill_router_recommend_skills",
                    "label": "recommend_skills()",
                    "source_file": "scripts/skill_router.py",
                    "source_location": "L932",
                },
                {
                    "id": "scripts_skill_router_discover_skill_catalog_81d54e",
                    "label": "_discover_skill_catalog()",
                    "source_file": "scripts/skill_router.py",
                    "source_location": "L566",
                },
                {
                    "id": "scripts_skill_router_discover_skill_catalog",
                    "label": "discover_skill_catalog()",
                    "source_file": "scripts/skill_router.py",
                    "source_location": "L624",
                },
            ],
        }
        output = (
            "[i] Complete answer over budget: 2100 tokens > 1500-token budget.\n"
            "NODE recommend_skills() [src=scripts/skill_router.py loc=L932]\n"
            "NODE _discover_skill_catalog() [src=scripts/skill_router.py loc=L566]\n"
        )
        calls = []

        def query(executable, root, graph_file, question, depth, budget, **kwargs):
            seeds = tuple(kwargs.get("seeds") or ())
            calls.append(seeds)
            if seeds == ("scripts_skill_router_recommend_skills",):
                return {"returncode": 0, "stdout": output, "stderr": ""}
            if seeds == ("scripts_skill_router_discover_skill_catalog_81d54e",):
                return {
                    "returncode": 0,
                    "stdout": "NODE _discover_skill_catalog() [src=scripts/skill_router.py loc=L566]\n",
                    "stderr": "",
                }
            return {
                "returncode": 3,
                "stdout": "Ambiguous: matching skill catalog helper nodes.\n",
                "stderr": "",
            }

        with patch.object(api, "_query_shard", side_effect=query), patch.object(
            api, "_read_graph_data", return_value=graph_data,
        ) as read_graph:
            result = api._query_shard_with_recovery(
                "fake-graphify", self.project, graph_path,
                "Trace skill catalog routing", 1, 1500,
                seeds=("scripts_skill_router_recommend_skills",),
            )

        self.assertTrue(result["recovery"]["resolved"])
        self.assertEqual(calls, [
            ("scripts_skill_router_recommend_skills",),
            ("scripts_skill_router_discover_skill_catalog_81d54e",),
        ])
        read_graph.assert_called_once_with(graph_path)

    def source_file(self, project, relative, content):
        path = project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def write_fixture_manifest(self, project, graph_out):
        api = self.api()
        graph_data = json.loads((graph_out / "graph.json").read_text(encoding="utf-8"))
        manifest = {}
        for node in graph_data.get("nodes", []):
            relative = node.get("source_file") if isinstance(node, dict) else None
            if not isinstance(relative, str) or not relative:
                continue
            source = project / relative
            digest = hashlib.md5(source.read_bytes(), usedforsecurity=False).hexdigest()
            semantic = source.suffix.lower() in api._SEMANTIC_SUFFIXES
            manifest[relative] = {
                "mtime": int(source.stat().st_mtime),
                "ast_hash": "" if semantic else digest,
                "semantic_hash": digest if semantic else "",
            }
        (graph_out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return manifest

    def write_fake_graphify_extractor(self):
        script = self.base / ("fake graphify.py" if os.name == "nt" else "fake graphify")
        env_record = self.base / "extract environment.json"
        script.write_text(
            "#!" + sys.executable + "\n" + r'''import hashlib, json, os, sys
from pathlib import Path

args = sys.argv[1:]
Path(os.environ["AEC_TEST_ENV_RECORD"]).write_text(json.dumps({
    "backend": os.environ.get("GRAPHIFY_BACKEND"),
    "api_keys": sorted(key for key in os.environ if key.upper().endswith(("_API_KEY", "_API_TOKEN"))),
}), encoding="utf-8")
if not args or args[0] != "extract":
    raise SystemExit(2)
root = Path(args[1]).resolve(strict=True)
output = Path(args[args.index("--out") + 1]).resolve(strict=False) / "graphify-out"
output.mkdir(parents=True, exist_ok=True)
source = root / "src" / "app.py"
digest = hashlib.md5(source.read_bytes(), usedforsecurity=False).hexdigest()
(output / "graph.json").write_text(json.dumps({
    "graph": {"graphify_version": "fixture"},
    "nodes": [{"id": "app-main", "label": "app", "source_file": "src/app.py"}],
    "links": [], "hyperedges": [],
}), encoding="utf-8")
(output / "manifest.json").write_text(json.dumps({"src/app.py": {
    "mtime": int(source.stat().st_mtime), "ast_hash": digest, "semantic_hash": "",
}}), encoding="utf-8")
''',
            encoding="utf-8",
        )
        if os.name == "nt":
            executable = self.base / "fake graphify.cmd"
            executable.write_text(
                '@echo off\n"' + sys.executable + '" "%~dp0fake graphify.py" %*\n',
                encoding="utf-8",
            )
        else:
            script.chmod(0o700)
            executable = script
        return executable, env_record

    def test_sync_rebuilds_registered_missing_shard_offline_in_external_storage(self):
        api = self.api()
        source = self.source_file(self.project, "src/app.py", "def main(): return 1\n")
        record = api.register_root(self.project, graph_root=self.graph_store)
        self.assertEqual(record["status"], "MISSING_SHARD")
        executable, env_record = self.write_fake_graphify_extractor()
        env = dict(os.environ)
        env.update({
            "AEC_TEST_ENV_RECORD": str(env_record),
            "OPENAI_API_KEY": "must-not-reach-graphify",
            "GRAPHIFY_BACKEND": "provider-selected-by-parent",
        })

        def detect(root, staged_output, graphify_executable, child_env, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 1, "total_words": 5}), encoding="utf-8",
            )
            return None

        with patch.object(api, "_detect_graphify_rebuild_sources", return_value={
            "code_files": 1, "source_bytes": source.stat().st_size,
            "semantic_sources": [], "unsupported_sources": [],
        }), patch.object(api, "_run_graphify_detect", side_effect=detect):
            result = api.sync_registered_graphs(
                graphify_executable=str(executable), graph_root=self.graph_store, environ=env,
            )

        self.assertEqual(result["status"], "UPDATED", result)
        self.assertEqual(result["roots"][0]["status"], "UPDATED")
        self.assertTrue((self.graph_store / record["project_id"] / "graphify-out" / "graph.json").is_file())
        self.assertFalse((self.project / "graphify-out").exists())
        self.assertEqual(sorted(path.name for path in self.project.iterdir()), ["src"])
        self.assertEqual(json.loads(env_record.read_text(encoding="utf-8")), {
            "backend": "none", "api_keys": [],
        })
        resolved = api.resolve_registered_root(
            self.project, graph_root=self.graph_store,
        )
        self.assertEqual(resolved["resolution_status"], "READY")
        self.assertEqual(resolved["freshness"], "CURRENT")

    def test_failed_missing_shard_rebuild_keeps_shard_missing_and_cleans_owned_stage(self):
        api = self.api()
        self.source_file(self.project, "src/app.py", "def main(): return 1\n")
        record = api.register_root(self.project, graph_root=self.graph_store)
        executable, env_record = self.write_fake_graphify_extractor()
        env = dict(os.environ)
        env["AEC_TEST_ENV_RECORD"] = str(env_record)
        with patch.object(api, "_detect_graphify_rebuild_sources", return_value={
            "code_files": 1, "source_bytes": 20,
            "semantic_sources": [], "unsupported_sources": [],
        }), patch.object(api.subprocess, "run", side_effect=subprocess.CalledProcessError(1, [str(executable)])):
            result = api.sync_registered_graphs(
                graphify_executable=str(executable), graph_root=self.graph_store, environ=env,
            )

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["roots"][0]["status"], "BLOCKED")
        self.assertEqual(api.resolve_registered_root(self.project, graph_root=self.graph_store)["resolution_status"], "MISSING_SHARD")
        self.assertFalse((self.graph_store / record["project_id"] / "graphify-out").exists())
        self.assertEqual(list((self.graph_store / record["project_id"]).glob(".aec-staging-*")), [])

    def test_missing_shard_rebuild_stops_before_extraction_when_projected_quota_fails(self):
        api = self.api()
        self.source_file(self.project, "src/app.py", "def main(): return 1\n")
        record = api.register_root(self.project, graph_root=self.graph_store)
        executable, env_record = self.write_fake_graphify_extractor()
        env = dict(os.environ)
        env["AEC_TEST_ENV_RECORD"] = str(env_record)
        with patch.object(api, "_detect_graphify_rebuild_sources", return_value={
            "code_files": 1, "source_bytes": 20,
            "semantic_sources": [], "unsupported_sources": [],
        }), patch.object(api, "preflight_storage", side_effect=api.GraphifyRegistryError("quota hard pause")), \
             patch.object(api.subprocess, "run") as run:
            result = api.sync_registered_graphs(
                graphify_executable=str(executable), graph_root=self.graph_store, environ=env,
            )

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["roots"][0]["status"], "BLOCKED")
        run.assert_not_called()
        self.assertEqual(api.resolve_registered_root(self.project, graph_root=self.graph_store)["resolution_status"], "MISSING_SHARD")
        self.assertFalse((self.graph_store / record["project_id"] / "graphify-out").exists())

    def test_unverifiable_stale_shard_is_quarantined_after_verified_local_rebuild(self):
        api = self.api()
        source = self.source_file(self.project, "src/app.py", "def main(): return 1\n")
        old_graph_path = self.graph_file(self.project, source_file="src/app.py")
        record = self.register()
        original_hash = api._sha256_file(old_graph_path)
        old_graph_path.write_text(
            old_graph_path.read_text(encoding="utf-8").replace('"label": "A"', '"label": "untrusted"'),
            encoding="utf-8",
        )
        self.assertEqual(
            api.resolve_registered_root(self.project, graph_root=self.graph_store)["resolution_status"],
            "STALE",
        )
        executable, env_record = self.write_fake_graphify_extractor()
        env = dict(os.environ)
        env["AEC_TEST_ENV_RECORD"] = str(env_record)

        def detect(root, staged_output, graphify_executable, child_env, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 1, "total_words": 5}), encoding="utf-8",
            )
            return None

        with patch.object(api, "_detect_graphify_rebuild_sources", return_value={
            "code_files": 1, "source_bytes": source.stat().st_size,
            "semantic_sources": [], "unsupported_sources": [],
        }), patch.object(api, "_run_graphify_detect", side_effect=detect):
            result = api.sync_registered_graphs(
                graphify_executable=str(executable), graph_root=self.graph_store, environ=env,
            )

        self.assertEqual(result["status"], "UPDATED", result)
        self.assertEqual(result["roots"][0]["code_refresh"], "FULL_LOCAL")
        self.assertEqual(api.resolve_registered_root(self.project, graph_root=self.graph_store)["resolution_status"], "READY")
        quarantine = self.graph_store / record["project_id"] / ".aec-graphify-quarantine"
        quarantined_graphs = list(quarantine.glob("*/graphify-out/graph.json"))
        self.assertEqual(len(quarantined_graphs), 1)
        self.assertNotEqual(api._sha256_file(quarantined_graphs[0]), original_hash)
        metadata = json.loads((quarantined_graphs[0].parents[1] / "quarantine.json").read_text(encoding="utf-8"))
        self.assertEqual(metadata["observed_graph_sha256"], api._sha256_file(quarantined_graphs[0]))
        self.assertTrue((self.graph_store / record["project_id"] / "graphify-out" / "graph.json").is_file())

    def test_missing_graph_inside_existing_output_quarantines_unrecognized_files(self):
        api = self.api()
        source = self.source_file(self.project, "src/app.py", "def main(): return 1\n")
        record = api.register_root(self.project, graph_root=self.graph_store)
        active_output = self.graph_store / record["project_id"] / "graphify-out"
        active_output.mkdir(parents=True)
        (active_output / "user-marker.txt").write_text("preserve this file", encoding="utf-8")
        executable, env_record = self.write_fake_graphify_extractor()
        env = dict(os.environ)
        env["AEC_TEST_ENV_RECORD"] = str(env_record)

        def detect(root, staged_output, graphify_executable, child_env, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 1, "total_words": 5}), encoding="utf-8",
            )
            return None

        with patch.object(api, "_detect_graphify_rebuild_sources", return_value={
            "code_files": 1, "source_bytes": source.stat().st_size,
            "semantic_sources": [], "unsupported_sources": [],
        }), patch.object(api, "_run_graphify_detect", side_effect=detect):
            result = api.sync_registered_graphs(
                graphify_executable=str(executable), graph_root=self.graph_store, environ=env,
            )

        self.assertEqual(result["status"], "UPDATED", result)
        quarantined_markers = list(
            (self.graph_store / record["project_id"] / ".aec-graphify-quarantine").glob(
                "*/graphify-out/user-marker.txt"
            )
        )
        self.assertEqual(len(quarantined_markers), 1)
        self.assertEqual(quarantined_markers[0].read_text(encoding="utf-8"), "preserve this file")
        self.assertTrue((active_output / "graph.json").is_file())

    def register(self, project=None, *, source_current=False):
        api = self.api()
        return api.register_root(
            project or self.project,
            source_observed_at=api._timestamp() if source_current else None,
            registry_path=self.registry_path,
            graph_root=self.graph_store,
        )

    def snapshot_current_graph(self, project=None):
        api = self.api()
        selected = project or self.project
        record = api.resolve_registered_root(
            selected, registry_path=self.registry_path, graph_root=self.graph_store,
        )
        project_store = self.graph_store / record["project_id"]
        active_output = project_store / "graphify-out"
        snapshot_id = "20261218T120000Z-aaaaaaaa"
        snapshot_dir = project_store / ".aec-graphify-rollback" / snapshot_id
        snapshot_dir.mkdir(parents=True)
        shutil.copytree(active_output, snapshot_dir / "graphify-out")
        payload = api._snapshot_payload(snapshot_dir / "graphify-out", record["project_id"])
        api._write_json_atomic(snapshot_dir / "snapshot.json", payload)
        api._write_latest_snapshot(self.graph_store, record["project_id"], snapshot_id)
        return record, snapshot_id, snapshot_dir

    def test_path_aliases_resolve_to_one_stable_project_id(self):
        api = self.api()
        alias = self.base / "project alias"
        try:
            alias.symlink_to(self.project, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"directory symlinks unavailable: {exc}")

        expected = hashlib.sha256(os.path.normcase(str(self.project.resolve())).replace("\\", "/").encode("utf-8")).hexdigest()
        self.assertEqual(api.project_id_for_root(self.project), expected)
        self.assertEqual(api.project_id_for_root(alias), expected)
        api.register_root(self.project, registry_path=self.registry_path, graph_root=self.graph_store)
        api.register_root(alias, registry_path=self.registry_path, graph_root=self.graph_store)
        registry = api.load_registry(self.registry_path, graph_root=self.graph_store)
        self.assertEqual(len(registry["roots"]), 1)
        self.assertEqual(registry["roots"][0]["project_id"], expected)

    def test_bulk_preview_canonicalizes_aliases_and_reports_missing_roots_without_writes(self):
        api = self.api()
        alias = self.base / "project one alias"
        try:
            alias.symlink_to(self.project, target_is_directory=True)
        except OSError:
            alias = self.project
        missing = self.base / "missing mounted root"

        preview = api.preview_root_registration([self.project, alias, missing])

        self.assertEqual(preview["status"], "PREVIEW")
        self.assertEqual([row["status"] for row in preview["roots"]], ["ELIGIBLE", "DUPLICATE", "MISSING"])
        self.assertEqual(preview["roots"][1]["duplicate_of"], 1)
        self.assertEqual(preview["roots"][0]["root_path"], str(self.project.resolve()))
        self.assertFalse(self.graph_store.exists())

    def test_bulk_registration_supports_measured_1_4_16_64_root_sizes_without_shard_builds(self):
        api = self.api()
        for count in (1, 4, 16, 64):
            with self.subTest(root_count=count):
                roots = [self.base / f"scale-{count}" / f"project-{index}" for index in range(count)]
                for root in roots:
                    root.mkdir(parents=True)
                graph_store = self.base / f"external-scale-{count}"

                result = api.register_roots(roots, graph_root=graph_store)

                self.assertEqual(result["status"], "REGISTERED", result)
                self.assertEqual(result["max_roots_per_batch"], 64)
                self.assertEqual(len(result["roots"]), count)
                self.assertEqual([row["status"] for row in result["roots"]], ["REGISTERED"] * count)
                registry = api.load_registry(graph_root=graph_store)
                self.assertEqual(len(registry["roots"]), count)
                parent = json.loads((graph_store / "parent" / "graphify-out" / "graph.json").read_text(encoding="utf-8"))
                self.assertEqual(len(parent["nodes"]), count + 1)
                self.assertEqual(len(parent["links"]), count)
                self.assertEqual({link["relation"] for link in parent["links"]}, {"contains_shard"})
                self.assertTrue(all(not (root / "graphify-out").exists() for root in roots))

    def test_bulk_registration_is_partial_per_root_and_reruns_idempotently(self):
        api = self.api()
        alias = self.base / "project one alias"
        try:
            alias.symlink_to(self.project, target_is_directory=True)
        except OSError:
            alias = self.project
        missing = self.base / "missing mounted root"

        first = api.register_roots([self.project, missing, alias, self.other_project], graph_root=self.graph_store)

        self.assertEqual(first["status"], "PARTIAL")
        self.assertEqual([row["status"] for row in first["roots"]], ["REGISTERED", "MISSING", "DUPLICATE", "REGISTERED"])
        self.assertEqual(len(api.load_registry(graph_root=self.graph_store)["roots"]), 2)

        second = api.register_roots([self.project, self.other_project], graph_root=self.graph_store)

        self.assertEqual(second["status"], "REGISTERED")
        self.assertEqual([row["status"] for row in second["roots"]], ["ALREADY_REGISTERED", "ALREADY_REGISTERED"])
        self.assertEqual(len(api.load_registry(graph_root=self.graph_store)["roots"]), 2)

    def test_bulk_registration_refuses_more_than_64_roots_before_state_write(self):
        api = self.api()

        with self.assertRaisesRegex(api.GraphifyRegistryError, "at most 64"):
            api.preview_root_registration([self.project] * 65)

        self.assertFalse(self.graph_store.exists())

    def test_unregistered_root_and_nested_symlink_escape_are_rejected(self):
        api = self.api()
        self.register()
        with self.assertRaises(api.GraphifyRegistryError):
            api.resolve_registered_root(
                self.other_project,
                registry_path=self.registry_path,
                graph_root=self.graph_store,
            )

        outside = self.base / "outside secret.txt"
        outside.write_text("private fixture marker", encoding="utf-8")
        escape = self.project / "escape.txt"
        try:
            escape.symlink_to(outside)
        except OSError as exc:
            self.skipTest(f"file symlinks unavailable: {exc}")
        with self.assertRaises(api.GraphifyRegistryError):
            api.validate_contained_path(self.project, escape, allow_missing=False)
        with self.assertRaises(api.GraphifyRegistryError):
            api.validate_contained_path(self.project, "../outside secret.txt", allow_missing=False)

    def test_missing_and_changed_shards_are_reported_without_source_fallback(self):
        api = self.api()
        missing = self.register()
        self.assertEqual(missing["status"], "MISSING_SHARD")
        missing_query = api.query_parent_first(
            self.project, "entry", registry_path=self.registry_path,
            graph_root=self.graph_store,
        )
        self.assertEqual(missing_query["status"], "BLOCKED")
        self.assertEqual(missing_query["grounded_status"], "BLOCKED")
        graph_path = self.graph_file(self.project)
        first = api.register_root(self.project, registry_path=self.registry_path, graph_root=self.graph_store)
        self.assertEqual(first["graph_sha256"], hashlib.sha256(graph_path.read_bytes()).hexdigest())
        resolved = api.resolve_registered_root(
            self.project,
            registry_path=self.registry_path,
            graph_root=self.graph_store,
        )
        self.assertEqual(resolved["resolution_status"], "READY")

        graph_path.write_text(graph_path.read_text(encoding="utf-8").replace('"label": "A"', '"label": "changed"'), encoding="utf-8")
        stale = api.resolve_registered_root(
            self.project,
            registry_path=self.registry_path,
            graph_root=self.graph_store,
        )
        self.assertEqual(stale["resolution_status"], "STALE")
        stale_query = api.query_parent_first(
            self.project, "entry", registry_path=self.registry_path,
            graph_root=self.graph_store,
        )
        self.assertEqual(stale_query["status"], "BLOCKED")
        self.assertEqual(stale_query["grounded_status"], "BLOCKED")

    def test_existing_shard_metadata_and_quota_are_recorded_without_copying_graph_nodes(self):
        api = self.api()
        graph_path = self.graph_file(self.project)
        (graph_path.parent / ".graphify_detect.json").write_text(
            json.dumps({"total_files": 1, "total_words": 42}), encoding="utf-8"
        )
        record = api.register_root(self.project, registry_path=self.registry_path, graph_root=self.graph_store)
        self.assertEqual(record["status"], "READY")
        self.assertEqual(record["graph_sha256"], hashlib.sha256(graph_path.read_bytes()).hexdigest())
        self.assertEqual(record["graph_revision"], "0.9.126")
        self.assertEqual(record["node_count"], 1)
        self.assertEqual(record["edge_count"], 0)
        self.assertEqual(record["coverage"]["file_count"], 1)
        self.assertEqual(record["coverage"]["word_count"], 42)
        usage = api.storage_usage(self.graph_store, project_root=self.project)
        self.assertEqual(record["quota"]["limit_bytes"], usage["project"]["limit_bytes"])
        self.assertGreaterEqual(record["quota"]["allocated_bytes"], graph_path.stat().st_size)
        registry_bytes = self.registry_path.read_text(encoding="utf-8")
        self.assertNotIn('"label": "A"', registry_bytes)
        self.assertEqual(record["node_refs"], [])

    def test_noop_refresh_reconciles_stale_quota_metadata_with_current_policy(self):
        api = self.api()
        graph_path = self.graph_file(self.project)
        graph_out = graph_path.parent
        self.write_fixture_manifest(self.project, graph_out)
        (graph_out / ".graphify_detect.json").write_text(
            json.dumps({"total_files": 1, "total_words": 42}), encoding="utf-8",
        )
        record = self.register()
        registry = api.load_registry(self.registry_path, graph_root=self.graph_store)
        stored = next(row for row in registry["roots"] if row["project_id"] == record["project_id"])
        stored["quota"] = {
            "allocated_bytes": record["quota"]["allocated_bytes"],
            "limit_bytes": 1024**3,
            "status": "WARNING",
        }
        api.save_registry(registry, self.registry_path, graph_root=self.graph_store)

        completed = subprocess.CompletedProcess(["/fake/graphify"], 0, "unchanged", "")
        def detect(root, staged_output, graphify_executable, environ, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 1, "total_words": 42}), encoding="utf-8",
            )
            return None

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", return_value=completed), \
             patch.object(api, "_run_graphify_detect", side_effect=detect):
            result = api.refresh_registered_root(
                self.project, registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "CURRENT")
        self.assertIsNone(result["rollback_snapshot"])
        resolved = api.resolve_registered_root(
            self.project, registry_path=self.registry_path, graph_root=self.graph_store,
        )
        current_usage = api.storage_usage(self.graph_store, project_id=record["project_id"])
        self.assertEqual(
            resolved["quota"]["allocated_bytes"],
            current_usage["project"]["allocated_bytes"],
        )
        self.assertEqual(resolved["quota"]["limit_bytes"], current_usage["project"]["limit_bytes"])
        self.assertEqual(resolved["quota"]["status"], "OK")

    def test_parent_registry_rejects_a_symlinked_shard_that_escapes_graph_store(self):
        api = self.api()
        project_id = api.project_id_for_root(self.project)
        self.graph_store.mkdir(parents=True, exist_ok=True)
        external = self.base / "outside shard"
        external.mkdir()
        (self.graph_store / project_id).symlink_to(external, target_is_directory=True)
        with self.assertRaises(api.GraphifyRegistryError):
            api.register_root(self.project, registry_path=self.registry_path, graph_root=self.graph_store)

    def test_registered_root_missing_later_keeps_its_tombstone_record(self):
        api = self.api()
        record = self.register()
        original_id = record["project_id"]
        moved = self.base / "project moved"
        self.project.rename(moved)

        resolved = api.resolve_registered_root(
            record["root_path"],
            registry_path=self.registry_path,
            graph_root=self.graph_store,
        )
        self.assertEqual(resolved["resolution_status"], "MISSING_ROOT")
        registry = api.load_registry(self.registry_path, graph_root=self.graph_store)
        self.assertEqual(registry["roots"][0]["project_id"], original_id)
        self.assertEqual(len(registry["roots"]), 1)

    def test_node_references_survive_graph_metadata_refresh(self):
        api = self.api()
        graph_path = self.graph_file(self.project)
        record = api.register_root(self.project, registry_path=self.registry_path, graph_root=self.graph_store)
        reference = {"project_id": record["project_id"], "node_id": "node-a", "source_file": "src/a.py"}
        self.assertEqual(api.validate_node_ref(reference, registered_project_ids={record["project_id"]}), reference)
        registry = api.load_registry(self.registry_path, graph_root=self.graph_store)
        registry["roots"][0]["node_refs"] = [reference]
        api.save_registry(registry, self.registry_path, graph_root=self.graph_store)
        graph_path.write_text(graph_path.read_text(encoding="utf-8").replace('"label": "A"', '"label": "B"'), encoding="utf-8")

        refreshed = api.register_root(self.project, registry_path=self.registry_path, graph_root=self.graph_store)
        self.assertNotEqual(refreshed["graph_sha256"], record["graph_sha256"])
        self.assertEqual(refreshed["node_refs"], [reference])

    def test_reregister_existing_root_preserves_registry_links_and_user_data(self):
        api, source, target, link = self.registered_link()
        source_store = self.graph_store / source["project_id"]
        user_file = source_store / "user-note.txt"
        user_file.write_text("keep external user data", encoding="utf-8")
        graph_path = source_store / "graphify-out" / "graph.json"
        before_graph = api._sha256_file(graph_path)

        refreshed = api.register_root(
            self.project,
            registry_path=self.registry_path,
            graph_root=self.graph_store,
        )
        registry = api.load_registry(self.registry_path, graph_root=self.graph_store)

        self.assertEqual(refreshed["project_id"], source["project_id"])
        self.assertEqual(refreshed["graph_sha256"], before_graph)
        self.assertEqual(
            {row["project_id"] for row in registry["roots"]},
            {source["project_id"], target["project_id"]},
        )
        self.assertEqual(registry["cross_shard_links"], [link])
        self.assertEqual(user_file.read_text(encoding="utf-8"), "keep external user data")
        self.assertFalse((self.project / "graphify-out").exists())

    def test_cross_shard_link_requires_registered_endpoints_and_complete_provenance(self):
        api = self.api()
        source = api.register_root(self.project, registry_path=self.registry_path, graph_root=self.graph_store)
        target = api.register_root(self.other_project, registry_path=self.registry_path, graph_root=self.graph_store)
        sha = "a" * 64
        link = {
            "source": {"project_id": source["project_id"], "node_id": "node-a", "source_file": "src/a.py"},
            "target": {"project_id": target["project_id"], "node_id": "node-b", "source_file": "lib/b.py"},
            "relation": "depends_on",
            "confidence": 0.92,
            "status": "INFERRED",
            "source_file": "src/a.py",
            "source_location": "L12",
            "freshness": {
                "source_graph_sha256": sha,
                "target_graph_sha256": sha,
                "checked_at": "2026-12-18T00:00:00Z",
            },
        }
        normalized = api.validate_cross_shard_link(
            link,
            registered_project_ids={source["project_id"], target["project_id"]},
        )
        self.assertEqual(normalized["relation"], "depends_on")
        self.assertEqual(normalized["status"], "INFERRED")
        self.assertEqual(normalized["source_file"], "src/a.py")
        invalid = dict(link, status="GUESSED")
        with self.assertRaises(api.GraphifyRegistryError):
            api.validate_cross_shard_link(
                invalid,
                registered_project_ids={source["project_id"], target["project_id"]},
            )
        invalid = dict(link, status="STALE")
        with self.assertRaises(api.GraphifyRegistryError):
            api.validate_cross_shard_link(
                invalid,
                registered_project_ids={source["project_id"], target["project_id"]},
            )
        invalid_ref = dict(link["source"], source_file="../../outside.py")
        with self.assertRaises(api.GraphifyRegistryError):
            api.validate_node_ref(invalid_ref, registered_project_ids={source["project_id"]})

    def test_registry_validation_rejects_unknown_schema_version_and_hash_shape(self):
        api = self.api()
        with self.assertRaises(api.GraphifyRegistryError):
            api.validate_registry({"schema_version": 2, "roots": [], "cross_shard_links": []})
        record = self.register()
        registry = api.load_registry(self.registry_path, graph_root=self.graph_store)
        registry["roots"][0]["project_id"] = "not-a-sha256-id"
        with self.assertRaises(api.GraphifyRegistryError):
            api.validate_registry(registry)

    def test_registry_validation_rejects_fields_outside_the_published_schema(self):
        api = self.api()
        self.register()
        registry = api.load_registry(self.registry_path, graph_root=self.graph_store)
        registry["unreviewed_metadata"] = {"copied_graph": "not allowed"}
        with self.assertRaisesRegex(api.GraphifyRegistryError, "unsupported fields"):
            api.validate_registry(registry)

        registry = api.load_registry(self.registry_path, graph_root=self.graph_store)
        registry["roots"][0]["unreviewed_metadata"] = "not allowed"
        with self.assertRaisesRegex(api.GraphifyRegistryError, "incomplete"):
            api.validate_registry(registry)

    def test_parent_registry_timestamps_require_a_timezone(self):
        api = self.api()
        registry = api.load_registry(self.registry_path, graph_root=self.graph_store)
        registry["updated_at"] = "2026-12-18T12:00:00"
        with self.assertRaisesRegex(api.GraphifyRegistryError, "ISO timestamp"):
            api.validate_registry(registry)

    def registered_link(self, *, status="USER_VERIFIED", confidence=1.0, extra_parent_nodes=()):
        api = self.api()
        self.source_file(self.project, "src/a.py", "def public_entry():\n    return helper()\n")
        self.source_file(self.other_project, "lib/b.py", "def helper():\n    return 1\n")
        self.graph_file(self.project, label="public_entry", source_file="src/a.py", node_id="node-a")
        self.graph_file(self.other_project, label="helper", source_file="lib/b.py", node_id="node-b")
        if extra_parent_nodes:
            graph_path = self.graph_store / api.project_id_for_root(self.project) / "graphify-out" / "graph.json"
            graph = json.loads(graph_path.read_text(encoding="utf-8"))
            graph["nodes"].extend(extra_parent_nodes)
            graph_path.write_text(json.dumps(graph), encoding="utf-8")
        source = self.register(self.project, source_current=True)
        target = self.register(self.other_project, source_current=True)
        link = api.add_cross_shard_link(
            self.project, "node-a", "src/a.py", self.other_project, "node-b", "lib/b.py",
            "calls", confidence, status, "L2",
            registry_path=self.registry_path, graph_root=self.graph_store,
        )
        return api, source, target, link

    def test_link_add_verifies_graph_nodes_source_files_and_content_hashes(self):
        api, source, target, link = self.registered_link()
        self.assertEqual(link["source"]["project_id"], source["project_id"])
        self.assertEqual(link["target"]["project_id"], target["project_id"])
        self.assertRegex(link["freshness"]["source_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(link["freshness"]["target_sha256"], r"^[0-9a-f]{64}$")
        registry = api.load_registry(self.registry_path, graph_root=self.graph_store)
        self.assertEqual(len(registry["cross_shard_links"]), 1)

    def test_link_add_rejects_missing_nodes_and_sensitive_source_files(self):
        api, _, _, _ = self.registered_link()
        with self.assertRaisesRegex(api.GraphifyRegistryError, "does not match a node"):
            api.add_cross_shard_link(
                self.project, "missing-node", "src/a.py", self.other_project, "node-b", "lib/b.py",
                "calls", 1.0, "USER_VERIFIED", "L2",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )
        secret = self.source_file(self.project, "secrets/token.txt", "not-for-indexing\n")
        graph_data = json.loads((self.graph_store / api.project_id_for_root(self.project) / "graphify-out" / "graph.json").read_text(encoding="utf-8"))
        graph_data["nodes"].append({"id": "secret-node", "label": "token", "source_file": "secrets/token.txt"})
        (self.graph_store / api.project_id_for_root(self.project) / "graphify-out" / "graph.json").write_text(json.dumps(graph_data), encoding="utf-8")
        self.register(self.project)
        with self.assertRaisesRegex(api.GraphifyRegistryError, "sensitive files"):
            api.add_cross_shard_link(
                self.project, "secret-node", "secrets/token.txt", self.other_project, "node-b", "lib/b.py",
                "reads", 1.0, "USER_VERIFIED", "L1",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )
        self.assertTrue(secret.exists())

    def test_parent_query_runs_first_and_only_queries_relevant_fresh_sibling(self):
        api, source, target, link = self.registered_link()
        calls = []
        query_seeds = []

        def query(executable, root, graph_path, question, depth, budget, **kwargs):
            calls.append((Path(root), Path(graph_path), depth, budget))
            query_seeds.append(kwargs.get("seeds"))
            if Path(root) == self.project:
                return {"returncode": 0, "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n", "stderr": ""}
            return {"returncode": 0, "stdout": "NODE helper [src=lib/b.py loc=L1 community=B]\n", "stderr": ""}

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000, graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "READY")
        self.assertEqual([call[0] for call in calls], [self.project, self.other_project])
        self.assertEqual(calls[0][2:], (2, 500))
        self.assertEqual(calls[1][2:], (1, 500))
        self.assertEqual(query_seeds, [None, ["node-b"]])
        self.assertEqual(result["siblings"][0]["seeds"], ["node-b"])
        self.assertEqual(result["budget_assigned"], 1000)
        self.assertEqual(result["siblings"][0]["links"][0]["link_status"], "USER_VERIFIED")
        self.assertEqual(result["siblings"][0]["links"][0]["source_location"], link["source_location"])
        self.assertEqual(result["siblings"][0]["project_id"], target["project_id"])
        self.assertIs(result.get("truncated"), False)
        self.assertIs(result["parent"].get("truncated"), False)
        self.assertIs(result["siblings"][0]["query"].get("truncated"), False)

    def test_parent_query_uses_verified_neighbor_seed_to_keep_sibling_output_bounded(self):
        api, _, _, _ = self.registered_link()
        calls = []

        def query(executable, root, graph_path, question, depth, budget, **kwargs):
            seeds = kwargs.get("seeds")
            calls.append((Path(root), seeds, budget))
            if Path(root) == self.project:
                return {"returncode": 0, "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n", "stderr": ""}
            if seeds == ["node-b"]:
                return {"returncode": 0, "stdout": "NODE helper [src=lib/b.py loc=L1 community=B]\n", "stderr": ""}
            return {
                "returncode": 0,
                "stdout": "[i] Complete answer over budget: 700 tokens > 500-token budget.\n",
                "stderr": "",
            }

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(calls, [(self.project, None, 500), (self.other_project, ["node-b"], 500)])
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["grounded_status"], "READY")
        self.assertEqual(result["siblings"][0]["seeds"], ["node-b"])

    def test_native_default_is_used_for_selected_and_verified_sibling_shards(self):
        api, _, _, _ = self.registered_link()
        calls = []

        def query(executable, root, graph_path, question, depth, budget, **kwargs):
            calls.append((Path(root), depth, budget, kwargs.get("seeds")))
            if Path(root) == self.project:
                return {"returncode": 0, "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n", "stderr": ""}
            return {"returncode": 0, "stdout": "NODE helper [src=lib/b.py loc=L1 community=B]\n", "stderr": ""}

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(calls, [
            (self.project, 2, None, None),
            (self.other_project, 1, None, ["node-b"]),
        ])
        self.assertEqual(result["status"], "READY")
        self.assertIsNone(result["budget"])
        self.assertIsNone(result["budget_assigned"])
        self.assertIsNone(result["siblings"][0]["budget"])

    def test_query_defaults_to_native_budget_and_summary_surfaces_blocked(self):
        api, _, _, _ = self.registered_link(extra_parent_nodes=[
            {
                "id": f"node-{index}", "label": f"node-{index}",
                "source_file": "src/a.py", "source_location": f"L{index}",
            }
            for index in range(30)
        ])
        calls = []

        def query(executable, root, graph_path, question, depth, budget, **kwargs):
            calls.append((depth, budget, tuple(kwargs.get("seeds", ()))))
            output = "".join(
                f"NODE node-{index} [src=src/a.py loc=L{index} community=A]\n"
                for index in range(30)
            )
            output += "[!] TRUNCATED: showing 30 of 300 nodes\n"
            return {"returncode": 0, "stdout": output, "stderr": ""}

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "focused task", graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(calls, [
            (1, None, ()), (1, None, ("node-1",)),
            (1, None, ("node-2",)), (1, None, ("node-3",)),
        ])
        summary = api.render_query_summary(result)
        self.assertIn("status=BLOCKED", summary)
        self.assertIn("grounded_status=BLOCKED", summary)
        self.assertIn("truncated=true", summary)
        self.assertIn("Automatic query recovery: attempted=true; retries=3; resolved=false", summary)
        self.assertIn("budget=native", summary)
        self.assertIn("stop_reason=retry_attempt_limit_reached", summary)
        self.assertIn("root-cause review required", summary)
        self.assertIn("src=src/a.py", summary)
        self.assertEqual(summary.count("- NODE "), 8)
        self.assertLessEqual(len(summary), 2800)

    def test_query_blocks_when_an_indexed_source_changed_since_refresh(self):
        api, _, _, _ = self.registered_link()
        source = self.project / "src" / "a.py"
        graph_out = self.graph_store / api.project_id_for_root(self.project) / "graphify-out"
        digest = hashlib.md5(source.read_bytes(), usedforsecurity=False).hexdigest()
        (graph_out / "manifest.json").write_text(json.dumps({
            "src/a.py": {"ast_hash": digest, "semantic_hash": ""},
        }), encoding="utf-8")
        source.write_text("def public_entry(): return changed()\n", encoding="utf-8")

        with patch.object(api, "_query_shard") as query:
            result = api.query_parent_first(
                self.project, "public_entry", depth=1, budget=500,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        query.assert_not_called()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["pending_indexed_sources"], ["src/a.py"])
        self.assertEqual(result["grounded_status"], "BLOCKED")

    def test_query_uses_user_seed_for_parent_and_verified_endpoint_seed_for_sibling(self):
        api, _, _, _ = self.registered_link()
        calls = []

        def query(executable, root, graph_path, question, depth, budget, **kwargs):
            calls.append((Path(root), kwargs.get("seeds")))
            if Path(root) == self.project:
                return {"returncode": 0, "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n", "stderr": ""}
            return {"returncode": 0, "stdout": "NODE helper [src=lib/b.py loc=L1 community=B]\n", "stderr": ""}

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000, seeds=("parent-node", "parent-node"),
                graphify_executable="fake-graphify", registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "READY")
        self.assertEqual(calls, [(self.project, ["parent-node"]), (self.other_project, ["node-b"])])

    def test_query_rejects_empty_and_excessive_seed_lists(self):
        api, _, _, _ = self.registered_link()
        with self.assertRaisesRegex(api.GraphifyRegistryError, "seed"):
            api.query_parent_first(self.project, "query", seeds=(" ",))
        with self.assertRaisesRegex(api.GraphifyRegistryError, "20 node IDs"):
            api.query_parent_first(self.project, "query", seeds=tuple(f"node-{i}" for i in range(21)))

    def test_parent_query_blocks_truncated_parent_output(self):
        api, _, _, _ = self.registered_link()
        with patch.object(api, "_query_shard", return_value={
            "returncode": 0,
            "stdout": "[!] TRUNCATED: showing 20 of 348 nodes\nNODE public_entry [src=src/a.py loc=L1 community=A]\n",
            "stderr": "",
        }):
            result = api.query_parent_first(
                self.project, "public_entry", depth=1, budget=300,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "BLOCKED")
        self.assertIs(result.get("truncated"), True)
        self.assertIs(result["parent"].get("truncated"), True)
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertTrue(any("truncated" in reason.lower() for reason in result["grounded_reasons"]))

    def test_parent_query_stops_broad_recovery_when_depth_one_has_no_new_seed(self):
        api, _, _, _ = self.registered_link()
        output = (
            "[i] Complete answer over budget: 900 tokens > 500-token budget. Showing all 40 nodes.\n"
            "NODE public_entry [src=src/a.py loc=L1 community=A]\n"
        )
        with patch.object(api, "_query_shard", return_value={
            "returncode": 0, "stdout": output, "stderr": "",
        }) as query:
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual([call.args[4:6] for call in query.call_args_list], [
            (2, 500), (1, 500),
        ])
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIs(result.get("truncated"), False)
        self.assertIs(result.get("budget_exceeded"), True)
        self.assertEqual(result["budget_limit"], 1000)
        self.assertEqual(result["budget_assigned"], 500)
        self.assertEqual(result["siblings"], [])
        self.assertIs(result["parent"].get("budget_exceeded"), True)
        self.assertTrue(result["recovery"]["attempted"])
        self.assertFalse(result["recovery"]["resolved"])
        recovery_attempt = result["recovery"]["attempts"][0]
        self.assertEqual(len(recovery_attempt["attempts"]), 1)
        self.assertEqual(recovery_attempt["attempts"][0]["strategy"], "reduce_depth")
        self.assertEqual(recovery_attempt["reason"], "no_new_relevant_seed")
        self.assertTrue(recovery_attempt["diagnostic_required"])
        self.assertEqual(recovery_attempt["diagnostic"]["retry_count"], 1)
        self.assertEqual(recovery_attempt["diagnostic"]["failure_class"], "budget_exceeded")
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertTrue(any("budget" in reason.lower() for reason in result["grounded_reasons"]))

    def test_parent_query_recovers_from_over_budget_by_reducing_depth(self):
        api, _, _, _ = self.registered_link()
        calls = []

        def query(executable, root, graph_path, question, depth, budget, **kwargs):
            calls.append((Path(root), depth, budget))
            if Path(root) == self.project and depth == 2:
                return {
                    "returncode": 0,
                    "stdout": "[i] Complete answer over budget: 900 tokens > 500-token budget.\n",
                    "stderr": "",
                }
            if Path(root) == self.project:
                return {
                    "returncode": 0,
                    "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n",
                    "stderr": "",
                }
            return {
                "returncode": 0,
                "stdout": "NODE helper [src=lib/b.py loc=L1 community=B]\n",
                "stderr": "",
            }

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(calls, [(self.project, 2, 500), (self.project, 1, 500), (self.other_project, 1, 500)])
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["grounded_status"], "READY")
        self.assertTrue(result["recovery"]["resolved"])
        self.assertEqual(result["recovery"]["attempts"][0]["strategy"], "reduce_depth")

    def test_parent_query_recovers_from_depth_one_over_budget_with_bounded_budget(self):
        api, _, _, _ = self.registered_link()
        output = "[i] Complete answer over budget: 900 tokens > 500-token budget.\n"
        with patch.object(api, "_query_shard", side_effect=[
            {"returncode": 0, "stdout": output, "stderr": ""},
            {"returncode": 0, "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n", "stderr": ""},
        ]) as query:
            result = api.query_parent_first(
                self.project, "public_entry", depth=1, budget=500,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(query.call_count, 1)
        self.assertEqual(query.call_args_list[0].args[4:6], (1, 500))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertEqual(result["recovery"]["attempts"][0]["reason"], "no_new_relevant_seed")

    def test_parent_query_recovers_when_second_retry_succeeds(self):
        api, _, _, _ = self.registered_link(extra_parent_nodes=[
            {"id": "node-b", "label": "helper", "source_file": "src/a.py", "source_location": "L2"},
            {"id": "node-c", "label": "helper_detail", "source_file": "src/a.py", "source_location": "L3"},
        ])
        output = (
            "[!] TRUNCATED: answer incomplete.\n"
            "NODE public_entry [src=src/a.py loc=L1]\n"
            "NODE helper [src=src/a.py loc=L2]\n"
            "NODE helper_detail [src=src/a.py loc=L3]\n"
        )
        calls = []

        def query(executable, root, graph_path, question, depth, budget, **kwargs):
            calls.append((depth, budget, tuple(kwargs.get("seeds", ()))))
            if len(calls) < 3:
                return {"returncode": 0, "stdout": output, "stderr": ""}
            return {
                "returncode": 0,
                "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n",
                "stderr": "",
            }

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "public_entry", depth=1,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(calls, [
            (1, None, ()),
            (1, None, ("node-b",)),
            (1, None, ("node-c",)),
        ])
        self.assertEqual(result["status"], "READY")
        self.assertTrue(result["recovery"]["resolved"])
        recovery = result["recovery"]["attempts"][0]
        self.assertEqual(len(recovery["attempts"]), 2)
        self.assertFalse(recovery.get("diagnostic_required", False))

    def test_recovery_stops_after_three_retries_and_requests_root_cause_review(self):
        api, _, _, _ = self.registered_link(extra_parent_nodes=[
            {"id": "node-b", "label": "helper", "source_file": "src/a.py", "source_location": "L2"},
            {"id": "node-c", "label": "helper_detail", "source_file": "src/a.py", "source_location": "L3"},
            {"id": "node-d", "label": "helper_leaf", "source_file": "src/a.py", "source_location": "L4"},
        ])
        calls = []
        output = (
            "[!] TRUNCATED: answer incomplete.\n"
            "NODE public_entry [src=src/a.py loc=L1]\n"
            "NODE helper [src=src/a.py loc=L2]\n"
            "NODE helper_detail [src=src/a.py loc=L3]\n"
            "NODE helper_leaf [src=src/a.py loc=L4]\n"
        )

        def query(executable, root, graph_path, question, depth, budget, **kwargs):
            calls.append((depth, budget, tuple(kwargs.get("seeds", ()))))
            seeds = tuple(kwargs.get("seeds", ()))
            if seeds == ("node-b",):
                output_for_seed = (
                    "[!] TRUNCATED: answer incomplete.\n"
                    "NODE helper [src=src/a.py loc=L2]\n"
                    "NODE helper_detail [src=src/a.py loc=L3]\n"
                    "NODE helper_leaf [src=src/a.py loc=L4]\n"
                )
            elif seeds == ("node-c",):
                output_for_seed = (
                    "[!] TRUNCATED: answer incomplete.\n"
                    "NODE helper_detail [src=src/a.py loc=L3]\n"
                    "NODE helper_leaf [src=src/a.py loc=L4]\n"
                )
            else:
                output_for_seed = output
            return {
                "returncode": 0,
                "stdout": output_for_seed,
                "stderr": "",
            }

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "public_entry", depth=6,
                seeds=("node-a",),
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(calls, [
            (6, None, ("node-a",)), (1, None, ("node-a",)),
            (1, None, ("node-b",)), (1, None, ("node-c",)),
        ])
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIsNone(result["budget_limit"])
        recovery = result["recovery"]["attempts"][0]
        self.assertEqual(len(recovery["attempts"]), 3)
        self.assertEqual(recovery["reason"], "retry_attempt_limit_reached")
        self.assertTrue(recovery["diagnostic_required"])
        self.assertEqual(recovery["diagnostic"]["status"], "ROOT_CAUSE_REVIEW_REQUIRED")
        self.assertEqual(recovery["diagnostic"]["retry_count"], 3)
        self.assertEqual(recovery["diagnostic"]["retry_limit"], 3)
        self.assertEqual(recovery["diagnostic"]["failure_class"], "output_truncated")
        self.assertEqual(recovery["diagnostic"]["last_depth"], 1)
        self.assertIsNone(recovery["diagnostic"]["last_budget"])
        self.assertIn("Inspect", recovery["diagnostic"]["next_action"])

    def test_query_retry_stops_when_partial_output_has_no_new_seed(self):
        api, _, _, _ = self.registered_link()
        with patch.object(api, "_query_shard", return_value={
            "returncode": 0,
            "stdout": "[!] TRUNCATED: answer incomplete.\nNODE public_entry [src=src/a.py loc=L1]\n",
            "stderr": "",
        }) as query:
            result = api.query_parent_first(
                self.project, "public_entry", seeds=("node-a",),
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        query.assert_called_once()
        self.assertEqual(result["status"], "BLOCKED")
        recovery = result["recovery"]["attempts"][0]
        self.assertEqual(recovery["reason"], "no_new_relevant_seed")
        self.assertEqual(recovery["diagnostic"]["retry_count"], 0)

    def test_explicit_query_budget_is_preserved_without_retry_growth(self):
        api, _, _, _ = self.registered_link()
        with patch.object(api, "_query_shard", return_value={
            "returncode": 0,
            "stdout": "[!] TRUNCATED: answer incomplete.\nNODE public_entry [src=src/a.py loc=L1]\n",
            "stderr": "",
        }) as query:
            result = api.query_parent_first(
                self.project, "public_entry", depth=1, budget=700, seeds=("node-a",),
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(query.call_count, 1)
        self.assertEqual(query.call_args.args[4:6], (1, 700))
        self.assertEqual(query.call_args.kwargs["seeds"], ["node-a"])
        self.assertEqual(result["budget"], 700)
        self.assertEqual(result["budget_assigned"], 700)

    def test_parent_query_does_not_raise_budget_or_query_sibling_after_incomplete_output(self):
        api, _, _, _ = self.registered_link()
        calls = []
        output = "[i] Complete answer over budget: 900 tokens > 500-token budget.\n"

        def query(executable, root, graph_path, question, depth, budget, **kwargs):
            calls.append((Path(root), depth, budget))
            if Path(root) == self.project:
                if budget < 1100:
                    return {"returncode": 0, "stdout": output, "stderr": ""}
                return {
                    "returncode": 0,
                    "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n",
                    "stderr": "",
                }
            return {
                "returncode": 0,
                "stdout": "NODE helper [src=lib/b.py loc=L1 community=B]\n",
                "stderr": "",
            }

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(calls, [
            (self.project, 2, 500),
            (self.project, 1, 500),
        ])
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["budget"], 1000)
        self.assertEqual(result["budget_limit"], 1000)
        self.assertEqual(result["budget_assigned"], 500)
        self.assertEqual(result["siblings"], [])
        self.assertEqual(result["recovery"]["attempts"][0]["reason"], "no_new_relevant_seed")

    def test_parent_query_propagates_over_budget_sibling_output(self):
        api, _, _, _ = self.registered_link()

        def query(executable, root, graph_path, question, depth, budget, **kwargs):
            if Path(root) == self.project:
                return {"returncode": 0, "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n", "stderr": ""}
            return {
                "returncode": 0,
                "stdout": "[i] Complete answer over budget: 700 tokens > 500-token budget.\nNODE helper [src=lib/b.py loc=L1 community=B]\n",
                "stderr": "",
            }

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "BLOCKED")
        self.assertIs(result.get("budget_exceeded"), True)
        self.assertIs(result["siblings"][0]["query"].get("budget_exceeded"), True)
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertTrue(any("budget" in reason.lower() for reason in result["grounded_reasons"]))

    def test_parent_query_propagates_over_budget_temporary_view_output(self):
        api, _, _, _ = self.registered_link()
        query_paths = []

        def query(executable, root, graph_path, question, depth, budget):
            query_paths.append(Path(graph_path))
            if len(query_paths) == 1:
                return {"returncode": 0, "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n", "stderr": ""}
            return {
                "returncode": 0,
                "stdout": "[i] Complete answer over budget: 800 tokens > 500-token budget.\n",
                "stderr": "",
            }

        def merge(command, **kwargs):
            output = Path(command[command.index("--out") + 1])
            nodes = []
            for graph_path in command[2:command.index("--out")]:
                data = json.loads(Path(graph_path).read_text(encoding="utf-8"))
                repo = Path(graph_path).parent.parent.name
                nodes.extend({**node, "id": f"{repo}::{node['id']}", "repo": repo, "local_id": node["id"]} for node in data["nodes"])
            output.write_text(json.dumps({"nodes": nodes, "links": [], "graph": {}}), encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, "merged", "")

        with patch.object(api, "_query_shard", side_effect=query), \
             patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", side_effect=merge):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000, temporary_view=True,
                graphify_executable="/fake/graphify", registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "BLOCKED")
        self.assertIs(result.get("budget_exceeded"), True)
        self.assertIs(result["temporary_view"]["query"].get("budget_exceeded"), True)
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertTrue(any("budget" in reason.lower() for reason in result["grounded_reasons"]))

    def test_parent_query_blocks_truncated_sibling_output(self):
        api, _, _, _ = self.registered_link()

        def query(executable, root, graph_path, question, depth, budget, **kwargs):
            if Path(root) == self.project:
                return {"returncode": 0, "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n", "stderr": ""}
            return {
                "returncode": 0,
                "stdout": "[!] TRUNCATED: showing 20 of 100 nodes\nNODE helper [src=lib/b.py loc=L1 community=B]\n",
                "stderr": "",
            }

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "BLOCKED")
        self.assertIs(result.get("truncated"), True)
        self.assertIs(result["siblings"][0]["query"].get("truncated"), True)
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertTrue(any("truncated" in reason.lower() for reason in result["grounded_reasons"]))

    def test_parent_query_blocks_truncated_temporary_view_output(self):
        api, _, _, _ = self.registered_link()
        query_paths = []

        def query(executable, root, graph_path, question, depth, budget):
            query_paths.append(Path(graph_path))
            if len(query_paths) == 1:
                return {"returncode": 0, "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n", "stderr": ""}
            return {"returncode": 0, "stdout": "[!] TRUNCATED: showing 20 of 100 nodes\n", "stderr": ""}

        def merge(command, **kwargs):
            output = Path(command[command.index("--out") + 1])
            nodes = []
            for graph_path in command[2:command.index("--out")]:
                data = json.loads(Path(graph_path).read_text(encoding="utf-8"))
                repo = Path(graph_path).parent.parent.name
                nodes.extend({**node, "id": f"{repo}::{node['id']}", "repo": repo, "local_id": node["id"]} for node in data["nodes"])
            output.write_text(json.dumps({"nodes": nodes, "links": [], "graph": {}}), encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, "merged", "")

        with patch.object(api, "_query_shard", side_effect=query), \
             patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", side_effect=merge):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000, temporary_view=True,
                graphify_executable="/fake/graphify", registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "BLOCKED")
        self.assertIs(result.get("truncated"), True)
        self.assertIs(result["temporary_view"]["query"].get("truncated"), True)
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertTrue(any("truncated" in reason.lower() for reason in result["grounded_reasons"]))

    def test_parent_query_exposes_unknown_source_freshness_and_blocks_grounded_status(self):
        api, source_record, _, _ = self.registered_link()
        registry = api.load_registry(self.registry_path, graph_root=self.graph_store)
        row = next(item for item in registry["roots"] if item["project_id"] == source_record["project_id"])
        row["freshness"] = "UNKNOWN"
        row["coverage"]["observed_at"] = None
        api.save_registry(registry, self.registry_path, graph_root=self.graph_store)
        with patch.object(api, "_query_shard", return_value={
            "returncode": 0,
            "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\\n",
            "stderr": "",
        }) as query:
            result = api.query_parent_first(
                self.project, "public_entry", depth=1, budget=300,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        query.assert_not_called()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["freshness"], "UNKNOWN")
        self.assertEqual(result["coverage"]["observed_at"], None)
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertIn("source freshness is UNKNOWN", result["grounded_reasons"])

    def test_unregistered_selected_root_is_not_added_or_expanded_to_siblings(self):
        api = self.api()
        self.source_file(self.project, "src/a.py", "def entry(): return 1\\n")
        self.graph_file(self.project, label="entry", source_file="src/a.py")
        api.sync_parent_graph(registry_path=self.registry_path, graph_root=self.graph_store)
        with patch.object(api, "_query_shard", return_value={
            "returncode": 0,
            "stdout": "NODE entry [src=src/a.py loc=L1 community=A]\\n",
            "stderr": "",
        }) as query:
            result = api.query_parent_first(
                self.project, "entry", depth=2, budget=300,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )

        query.assert_not_called()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["membership"], "UNREGISTERED")
        self.assertEqual(result["siblings"], [])
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertEqual(api.load_registry(self.registry_path, graph_root=self.graph_store)["roots"], [])

    def test_successful_native_refresh_records_a_current_source_observation(self):
        api, record, _, _ = self.registered_link()
        graph_out = self.graph_store / record["project_id"] / "graphify-out"
        self.write_fixture_manifest(self.project, graph_out)
        (graph_out / ".graphify_detect.json").write_text(
            json.dumps({"total_files": 2, "total_words": 35}), encoding="utf-8",
        )
        completed = subprocess.CompletedProcess(["/fake/graphify"], 0, "No relevant changes", "")

        def detect(root, staged_output, graphify_executable, environ, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 2, "total_words": 35}), encoding="utf-8",
            )
            return None

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", return_value=completed), \
             patch.object(api, "_run_graphify_detect", side_effect=detect):
            result = api.refresh_registered_root(
                self.project, registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "CURRENT")
        self.assertEqual(result["root"]["freshness"], "CURRENT")
        self.assertEqual(result["root"]["coverage"]["file_count"], 2)
        self.assertEqual(result["root"]["coverage"]["word_count"], 35)
        self.assertTrue(api._valid_timestamp(result["root"]["coverage"]["observed_at"]))
        with patch.object(api, "_query_shard", return_value={
            "returncode": 0,
            "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\\n",
            "stderr": "",
        }):
            query_result = api.query_parent_first(
                self.project, "public_entry", depth=1, budget=300,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )
        self.assertEqual(query_result["status"], "READY")
        self.assertEqual(query_result["grounded_status"], "READY")

    def test_refresh_populates_missing_coverage_metadata_in_external_storage(self):
        api, record, _, _ = self.registered_link()
        graph_out = self.graph_store / record["project_id"] / "graphify-out"
        self.write_fixture_manifest(self.project, graph_out)
        detect_path = graph_out / ".graphify_detect.json"
        detect_path.unlink(missing_ok=True)
        completed = subprocess.CompletedProcess(["/fake/graphify"], 0, "No relevant changes", "")
        detector_calls = []

        def run(command, **kwargs):
            if len(command) > 2 and command[1] == "-c" and "AEC_GRAPHIFY_DETECT" in command[2]:
                detector_calls.append(command)
                staged_output = Path(kwargs["env"]["GRAPHIFY_OUT"])
                self.assertTrue(staged_output.resolve().is_relative_to(self.graph_store.resolve()))
                (staged_output / ".graphify_detect.json").write_text(
                    json.dumps({"total_files": 2, "total_words": 35}), encoding="utf-8",
                )
                return subprocess.CompletedProcess(command, 0, '{"total_files":2,"total_words":35}', "")
            return completed

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api, "_graphify_python_candidates", return_value=[sys.executable]), \
             patch.object(api.subprocess, "run", side_effect=run):
            result = api.refresh_registered_root(
                self.project, registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(len(detector_calls), 1)
        self.assertEqual(result["root"]["coverage"]["file_count"], 2)
        self.assertEqual(result["root"]["coverage"]["word_count"], 35)
        self.assertTrue(api._valid_timestamp(result["root"]["coverage"]["observed_at"]))
        self.assertIsNone(result["rollback_snapshot"])
        self.assertTrue(detect_path.is_file())
        self.assertFalse((self.project / "graphify-out" / ".graphify_detect.json").exists())
        with patch.object(api, "_query_shard", return_value={
            "returncode": 0,
            "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n",
            "stderr": "",
        }):
            query_result = api.query_parent_first(
                self.project, "public_entry", depth=1, budget=300,
                graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )
        self.assertEqual(query_result["grounded_status"], "READY")

    def test_refresh_keeps_unknown_coverage_blocked_when_detector_fails(self):
        api, record, _, _ = self.registered_link()
        graph_out = self.graph_store / record["project_id"] / "graphify-out"
        self.write_fixture_manifest(self.project, graph_out)
        detect_path = graph_out / ".graphify_detect.json"
        detect_path.unlink(missing_ok=True)
        completed = subprocess.CompletedProcess(["/fake/graphify"], 0, "No relevant changes", "")

        def run(command, **kwargs):
            if len(command) > 2 and command[1] == "-c" and "AEC_GRAPHIFY_DETECT" in command[2]:
                return subprocess.CompletedProcess(command, 1, "", "Graphify detector unavailable")
            return completed

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api, "_graphify_python_candidates", return_value=[sys.executable]), \
             patch.object(api.subprocess, "run", side_effect=run):
            result = api.refresh_registered_root(
                self.project, registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["coverage_refresh"], "BLOCKED")
        self.assertTrue(result["coverage_blocker"])
        self.assertIsNone(result["root"]["coverage"]["file_count"])
        self.assertIsNone(result["root"]["coverage"]["word_count"])
        self.assertFalse(detect_path.exists())

    def test_parent_query_can_use_quota_checked_temporary_merged_view(self):
        api, source, target, _ = self.registered_link()
        query_paths = []
        view_outputs = []

        def query(executable, root, graph_path, question, depth, budget):
            query_paths.append(Path(graph_path))
            return {"returncode": 0, "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n", "stderr": ""}

        def merge(command, **kwargs):
            output = Path(command[command.index("--out") + 1])
            view_outputs.append(output)
            nodes = []
            for graph_path in command[2:command.index("--out")]:
                data = json.loads(Path(graph_path).read_text(encoding="utf-8"))
                repo = Path(graph_path).parent.parent.name
                for node in data["nodes"]:
                    nodes.append({**node, "id": f"{repo}::{node['id']}", "repo": repo, "local_id": node["id"]})
            output.write_text(json.dumps({"nodes": nodes, "links": [], "graph": {}}), encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, "merged", "")

        with patch.object(api, "_query_shard", side_effect=query), patch.object(api.shutil, "which", return_value="/fake/graphify"), patch.object(api.subprocess, "run", side_effect=merge):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000, temporary_view=True,
                graphify_executable="/fake/graphify", registry_path=self.registry_path, graph_root=self.graph_store,
            )
        self.assertEqual(result["status"], "READY")
        self.assertEqual(len(query_paths), 2)
        self.assertIn("aec-view-", str(query_paths[1]))
        self.assertEqual(result["temporary_view"]["sources"][0]["project_id"], source["project_id"])
        self.assertEqual(result["temporary_view"]["sources"][1]["project_id"], target["project_id"])
        self.assertFalse(view_outputs[0].exists())
        self.assertEqual(result["siblings"][0]["status"], "INCLUDED_IN_TEMPORARY_VIEW")

    def test_parent_query_cleans_temporary_view_when_merged_query_fails(self):
        api, _, target, _ = self.registered_link()
        query_paths = []
        view_outputs = []

        def query(executable, root, graph_path, question, depth, budget):
            query_paths.append(Path(graph_path))
            if len(query_paths) == 1:
                return {"returncode": 0, "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n", "stderr": ""}
            return {"returncode": 1, "stdout": "", "stderr": "injected query failure"}

        def merge(command, **kwargs):
            output = Path(command[command.index("--out") + 1])
            view_outputs.append(output)
            nodes = []
            for graph_path in command[2:command.index("--out")]:
                data = json.loads(Path(graph_path).read_text(encoding="utf-8"))
                repo = Path(graph_path).parent.parent.name
                for node in data["nodes"]:
                    nodes.append({**node, "id": f"{repo}::{node['id']}", "repo": repo, "local_id": node["id"]})
            output.write_text(json.dumps({"nodes": nodes, "links": [], "graph": {}}), encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, "merged", "")

        with patch.object(api, "_query_shard", side_effect=query), patch.object(api.shutil, "which", return_value="/fake/graphify"), patch.object(api.subprocess, "run", side_effect=merge):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000, temporary_view=True,
                graphify_executable="/fake/graphify", registry_path=self.registry_path, graph_root=self.graph_store,
            )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["temporary_view"]["query"]["returncode"], 1)
        self.assertEqual(result["siblings"][0]["project_id"], target["project_id"])
        self.assertFalse(view_outputs[0].exists())

    def test_unrelated_sibling_is_not_queried_when_parent_result_has_no_linked_endpoint(self):
        api, _, _, _ = self.registered_link()
        calls = []

        def query(executable, root, graph_path, question, depth, budget):
            calls.append(Path(root))
            return {"returncode": 0, "stdout": "NODE other_area [src=docs/unrelated.md loc=L1 community=X]\n", "stderr": ""}

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "unrelated docs", depth=2, budget=800, graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )
        self.assertEqual(calls, [self.project])
        self.assertEqual(result["siblings"], [])
        self.assertEqual(result["budget_assigned"], 400)

    def test_parent_depth_one_stops_lateral_expansion(self):
        api, _, _, _ = self.registered_link()
        calls = []
        with patch.object(api, "_query_shard", side_effect=lambda *args: (calls.append(Path(args[1])) or {"returncode": 0, "stdout": "", "stderr": ""})):
            result = api.query_parent_first(
                self.project, "public_entry", depth=1, budget=300, graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )
        self.assertEqual(calls, [self.project])
        self.assertEqual(result["budget_assigned"], 300)
        self.assertEqual(result["siblings"], [])

    def test_changed_evidence_source_marks_link_stale_without_querying_sibling(self):
        api, _, _, _ = self.registered_link()
        (self.project / "src/a.py").write_text("def public_entry(): return changed()\n", encoding="utf-8")
        calls = []

        def query(executable, root, graph_path, question, depth, budget):
            calls.append(Path(root))
            return {"returncode": 0, "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n", "stderr": ""}

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000, graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )
        self.assertEqual(calls, [])
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["pending_indexed_sources"], ["src/a.py"])

    def test_changed_parent_source_blocks_even_an_unrelated_query(self):
        api, _, _, _ = self.registered_link()
        (self.project / "src/a.py").write_text("def public_entry(): return changed()\n", encoding="utf-8")
        with patch.object(api, "_query_shard", return_value={
            "returncode": 0,
            "stdout": "NODE unrelated_doc [src=docs/other.md loc=L1 community=X]\n",
            "stderr": "",
        }) as query:
            result = api.query_parent_first(
                self.project, "unrelated", depth=2, budget=1000, graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )
        query.assert_not_called()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["pending_indexed_sources"], ["src/a.py"])
        self.assertEqual(result["siblings"], [])

    def test_refresh_preserves_link_evidence_status_and_reports_stale_hash(self):
        api, source, _, link = self.registered_link(status="INFERRED", confidence=0.9)
        graph_path = self.graph_store / source["project_id"] / "graphify-out" / "graph.json"
        graph_data = json.loads(graph_path.read_text(encoding="utf-8"))
        graph_data["metadata_note"] = "source graph changed"
        graph_path.write_text(json.dumps(graph_data), encoding="utf-8")
        api.register_root(
            self.project, source_observed_at=api._timestamp(),
            registry_path=self.registry_path, graph_root=self.graph_store,
        )
        registry = api.load_registry(self.registry_path, graph_root=self.graph_store)
        self.assertEqual(registry["cross_shard_links"][0]["status"], "INFERRED")

        calls = []
        with patch.object(api, "_query_shard", side_effect=lambda executable, root, *args: (
            calls.append(Path(root)) or {
                "returncode": 0,
                "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n",
                "stderr": "",
            }
        )):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000, graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )
        self.assertEqual(calls, [self.project])
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["skipped_links"][0]["status"], "STALE")
        self.assertEqual(link["status"], "INFERRED")

    def test_inferred_low_confidence_link_is_retained_but_not_traversed(self):
        api, _, _, _ = self.registered_link(status="INFERRED", confidence=0.5)
        with patch.object(api, "_query_shard", return_value={
            "returncode": 0,
            "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n",
            "stderr": "",
        }) as query:
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000, graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )
        query.assert_called_once()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["skipped_links"][0]["status"], "LOW_CONFIDENCE")
        self.assertEqual(result["siblings"], [])

    def test_ambiguous_link_is_reported_but_not_traversed(self):
        api, _, _, _ = self.registered_link(status="AMBIGUOUS", confidence=0.9)
        with patch.object(api, "_query_shard", return_value={
            "returncode": 0,
            "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n",
            "stderr": "",
        }) as query:
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000, graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )
        query.assert_called_once()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["skipped_links"][0]["status"], "AMBIGUOUS")
        self.assertEqual(result["siblings"], [])

    def test_missing_linked_shard_is_reported_without_fallback(self):
        api, _, target, _ = self.registered_link()
        target_graph = self.graph_store / target["project_id"] / "graphify-out" / "graph.json"
        target_graph.unlink()
        calls = []

        def query(executable, root, graph_path, question, depth, budget):
            calls.append(Path(root))
            return {"returncode": 0, "stdout": "NODE public_entry [src=src/a.py loc=L1 community=A]\n", "stderr": ""}

        with patch.object(api, "_query_shard", side_effect=query):
            result = api.query_parent_first(
                self.project, "public_entry", depth=2, budget=1000, graphify_executable="fake-graphify",
                registry_path=self.registry_path, graph_root=self.graph_store,
            )
        self.assertEqual(calls, [self.project])
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["grounded_status"], "BLOCKED")
        self.assertEqual(result["skipped_links"][0]["status"], "MISSING_SHARD")

    def test_refresh_uses_native_incremental_cli_and_strips_semantic_api_keys(self):
        api, record, _, _ = self.registered_link()
        completed = subprocess.CompletedProcess(["graphify"], 0, "No relevant changes", "")
        def detect(root, staged_output, graphify_executable, environ, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 1, "total_words": 4}), encoding="utf-8",
            )
            return None
        with patch.object(api, "_AEC_SOURCE_ROOT", self.project, create=True), \
             patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", return_value=completed) as run:
            with patch.dict(os.environ, {
                "GEMINI_API_KEY": "must-not-propagate",
                "GOOGLE_API_KEY": "must-not-propagate",
                "OPENAI_API_KEY": "must-not-propagate",
                "ANTHROPIC_API_KEY": "must-not-propagate",
                "CUSTOM_PROVIDER_API_TOKEN": "must-not-propagate",
            }):
                with patch.object(api, "_run_graphify_detect", side_effect=detect):
                    result = api.refresh_registered_root(
                        self.project, registry_path=self.registry_path, graph_root=self.graph_store,
                    )
        self.assertEqual(result["status"], "CURRENT", result)
        self.assertEqual(result["code_refresh"], "INCREMENTAL")
        self.assertFalse(result["semantic_documents_pending"])
        self.assertEqual(result["pending_semantic_documents"], [])
        update_call = next(call for call in run.call_args_list if call.args[0][1:2] == ["update"])
        args, kwargs = update_call
        self.assertEqual(args[0], ["/fake/graphify", "update", str(self.project.resolve())])
        staged_output = Path(kwargs["env"]["GRAPHIFY_OUT"])
        self.assertEqual(staged_output.name, "graphify-out")
        self.assertTrue(staged_output.parent.name.startswith(".aec-staging-"))
        published_output = self.graph_store / record["project_id"] / "graphify-out"
        self.assertTrue((published_output / "graph.json").is_file())
        config = json.loads((published_output / ".graphify_build.json").read_text(encoding="utf-8"))
        self.assertIn("!docs/architecture-updates/", config["excludes"])
        self.assertIn("!docs/architecture-updates/*.md", config["excludes"])
        other_id = api.project_id_for_root(self.other_project)
        other_output = self.graph_store / other_id / "graphify-out"
        self.assertFalse((other_output / ".graphify_build.json").exists())
        self.assertNotIn("GEMINI_API_KEY", kwargs["env"])
        self.assertNotIn("GOOGLE_API_KEY", kwargs["env"])
        self.assertNotIn("OPENAI_API_KEY", kwargs["env"])
        self.assertNotIn("ANTHROPIC_API_KEY", kwargs["env"])
        self.assertNotIn("CUSTOM_PROVIDER_API_TOKEN", kwargs["env"])

    def test_aec_architecture_graphify_allowlist_is_idempotent_and_root_scoped(self):
        api = self.api()
        aec_stage = self.base / "aec-stage"
        aec_stage.mkdir()
        config_path = aec_stage / ".graphify_build.json"
        config_path.write_text(json.dumps({"excludes": ["*.md", "!README.md"], "gitignore": True}), encoding="utf-8")

        with patch.object(api, "_AEC_SOURCE_ROOT", self.project):
            self.assertTrue(api._ensure_aec_architecture_doc_includes(self.project, aec_stage))
            first_write = config_path.read_bytes()
            self.assertFalse(api._ensure_aec_architecture_doc_includes(self.project, aec_stage))
            self.assertEqual(config_path.read_bytes(), first_write)

            other_stage = self.base / "other-stage"
            other_stage.mkdir()
            self.assertFalse(api._ensure_aec_architecture_doc_includes(self.other_project, other_stage))
            self.assertFalse((other_stage / ".graphify_build.json").exists())

            unsafe_stage = self.base / "unsafe-stage"
            unsafe_stage.mkdir()
            target = unsafe_stage / "external.json"
            target.write_text("{}", encoding="utf-8")
            (unsafe_stage / ".graphify_build.json").symlink_to(target)
            with self.assertRaisesRegex(api.GraphifyRegistryError, "not a regular file"):
                api._ensure_aec_architecture_doc_includes(self.project, unsafe_stage)

    def test_refresh_recovers_stale_shard_from_verified_snapshot_and_quarantines_changed_output(self):
        api, record, _, _ = self.registered_link()
        project_id = record["project_id"]
        project_store = self.graph_store / project_id
        active_output = project_store / "graphify-out"
        (active_output / ".graphify_detect.json").write_text(
            json.dumps({"total_files": 2, "total_words": 35}), encoding="utf-8",
        )
        self.write_fixture_manifest(self.project, active_output)
        trusted, snapshot_id, snapshot_dir = self.snapshot_current_graph(self.project)
        self.assertEqual(trusted["graph_sha256"], record["graph_sha256"])
        active_graph = active_output / "graph.json"
        stale_data = json.loads(active_graph.read_text(encoding="utf-8"))
        stale_data["nodes"].append({"id": "unregistered-change", "label": "unregistered change", "source_file": "src/other.py"})
        active_graph.write_text(json.dumps(stale_data), encoding="utf-8")
        stale_sha = api._sha256_file(active_graph)
        self.assertEqual(
            api.resolve_registered_root(self.project, registry_path=self.registry_path, graph_root=self.graph_store)["resolution_status"],
            "STALE",
        )

        completed = subprocess.CompletedProcess(["graphify"], 0, "No relevant changes", "")
        def detect(root, staged_output, graphify_executable, environ, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 2, "total_words": 35}), encoding="utf-8",
            )
            return None

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", return_value=completed) as run, \
             patch.object(api, "_run_graphify_detect", side_effect=detect):
            result = api.refresh_registered_root(
                self.project, registry_path=self.registry_path, graph_root=self.graph_store,
            )

        active_graph = active_output / "graph.json"
        self.assertEqual(result["status"], "CURRENT")
        self.assertTrue(result["stale_recovered"])
        self.assertEqual(result["recovery_snapshot"]["snapshot_id"], snapshot_id)
        self.assertEqual(api._sha256_file(active_graph), trusted["graph_sha256"])
        self.assertEqual(
            api.resolve_registered_root(self.project, registry_path=self.registry_path, graph_root=self.graph_store)["resolution_status"],
            "READY",
        )
        latest = json.loads((project_store / ".aec-graphify-rollback" / "latest.json").read_text(encoding="utf-8"))
        self.assertEqual(latest["snapshot_id"], snapshot_id)
        quarantined = Path(result["quarantined_output"]["path"])
        quarantine_metadata = json.loads((quarantined.parent / "quarantine.json").read_text(encoding="utf-8"))
        self.assertEqual(quarantine_metadata["observed_graph_sha256"], stale_sha)
        self.assertFalse(quarantine_metadata["restorable"])
        self.assertEqual(api._sha256_file(quarantined / "graph.json"), stale_sha)
        api._verify_rollback_snapshot(snapshot_dir, project_id)
        staged_output = Path(run.call_args.kwargs["env"]["GRAPHIFY_OUT"])
        self.assertTrue(staged_output.resolve().is_relative_to(self.graph_store.resolve()))
        self.assertEqual(staged_output.name, "graphify-out")

    def test_refresh_reports_missing_graphify_cli_for_stale_shard_without_snapshot(self):
        api, record, _, _ = self.registered_link()
        active_graph = self.graph_store / record["project_id"] / "graphify-out" / "graph.json"
        active_graph.write_text(active_graph.read_text(encoding="utf-8").replace('"label": "public_entry"', '"label": "changed"'), encoding="utf-8")
        stale_sha = api._sha256_file(active_graph)
        with patch.object(api.subprocess, "run") as run, patch.object(api.shutil, "which", return_value=None):
            with self.assertRaisesRegex(api.GraphifyRegistryError, "Graphify CLI is unavailable"):
                api.refresh_registered_root(
                    self.project, registry_path=self.registry_path, graph_root=self.graph_store,
                )
        run.assert_not_called()
        self.assertEqual(api._sha256_file(active_graph), stale_sha)
        self.assertEqual(
            api.resolve_registered_root(self.project, registry_path=self.registry_path, graph_root=self.graph_store)["resolution_status"],
            "STALE",
        )

    def test_failed_stale_publish_recovery_preserves_concurrent_root_registration(self):
        api, record, _, _ = self.registered_link()
        project_id = record["project_id"]
        active_graph = self.graph_store / project_id / "graphify-out" / "graph.json"
        trusted, _, _ = self.snapshot_current_graph(self.project)
        stale_data = json.loads(active_graph.read_text(encoding="utf-8"))
        stale_data["nodes"].append({
            "id": "unregistered-change", "label": "unregistered change", "source_file": "src/other.py",
        })
        active_graph.write_text(json.dumps(stale_data), encoding="utf-8")

        concurrent_root = self.base / "concurrent registration"
        concurrent_root.mkdir()
        self.graph_file(concurrent_root, label="concurrent")
        real_register_root = api.register_root
        concurrent_registration = {"added": False}

        def register_with_interleaving(root, **kwargs):
            updated = real_register_root(root, **kwargs)
            if not concurrent_registration["added"]:
                real_register_root(concurrent_root, **kwargs)
                concurrent_registration["added"] = True
            return updated

        completed = subprocess.CompletedProcess(["graphify"], 0, "No relevant changes", "")
        def detect(root, staged_output, graphify_executable, environ, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 2, "total_words": 35}), encoding="utf-8",
            )
            return None
        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", return_value=completed), \
             patch.object(api, "_run_graphify_detect", side_effect=detect), \
             patch.object(api, "register_root", side_effect=register_with_interleaving), \
             patch.object(api, "_write_latest_snapshot", side_effect=OSError("injected pointer failure")):
            with self.assertRaisesRegex(OSError, "injected pointer failure"):
                api.refresh_registered_root(
                    self.project, registry_path=self.registry_path, graph_root=self.graph_store,
                )

        restored = api.resolve_registered_root(
            self.project, registry_path=self.registry_path, graph_root=self.graph_store,
        )
        concurrent = api.resolve_registered_root(
            concurrent_root, registry_path=self.registry_path, graph_root=self.graph_store,
        )
        self.assertEqual(restored["resolution_status"], "STALE")
        self.assertEqual(restored["graph_sha256"], trusted["graph_sha256"])
        self.assertEqual(concurrent["resolution_status"], "READY")
        self.assertTrue(concurrent_registration["added"])
        self.assertEqual(
            api.parent_graph_status(self.registry_path, graph_root=self.graph_store)["status"],
            "CURRENT",
        )

    def test_failed_current_publish_removes_incomplete_rollback_and_restores_graph(self):
        api, record, _, _ = self.registered_link()
        project_store = self.graph_store / record["project_id"]
        active_graph = project_store / "graphify-out" / "graph.json"
        original = active_graph.read_bytes()

        def update_staged_graph(command, **kwargs):
            staged = Path(kwargs["env"]["GRAPHIFY_OUT"]) / "graph.json"
            data = json.loads(staged.read_text(encoding="utf-8"))
            data["nodes"][0]["label"] = "changed"
            staged.write_text(json.dumps(data), encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, "updated", "")

        def detect(root, staged_output, graphify_executable, environ, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 1, "total_words": 4}), encoding="utf-8",
            )
            return None

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", side_effect=update_staged_graph), \
             patch.object(api, "_run_graphify_detect", side_effect=detect), \
             patch.object(api, "_write_latest_snapshot", side_effect=OSError("injected pointer failure")):
            with self.assertRaisesRegex(OSError, "injected pointer failure"):
                api.refresh_registered_root(
                    self.project, registry_path=self.registry_path, graph_root=self.graph_store,
                )

        self.assertEqual(active_graph.read_bytes(), original)
        self.assertEqual(
            api.resolve_registered_root(
                self.project, registry_path=self.registry_path, graph_root=self.graph_store,
            )["resolution_status"],
            "READY",
        )
        rollback_root = project_store / ".aec-graphify-rollback"
        self.assertTrue(rollback_root.is_dir())
        self.assertEqual(list(rollback_root.iterdir()), [])

    def test_refresh_refuses_a_concurrent_writer_before_graphify_runs(self):
        api, _, _, _ = self.registered_link()

        class BusyLock:
            def __enter__(self):
                return False

            def __exit__(self, exc_type, exc_value, traceback):
                return False

        with patch.object(api, "file_lock", return_value=BusyLock()), patch.object(api.subprocess, "run") as run:
            with self.assertRaisesRegex(api.GraphifyRegistryError, "another Graphify refresh is already running"):
                api.refresh_registered_root(
                    self.project, registry_path=self.registry_path, graph_root=self.graph_store,
                )
        run.assert_not_called()

    @unittest.skipIf(os.name == "nt", "POSIX directory mode bits are required for this read-only fixture")
    def test_refresh_writes_external_storage_without_changing_read_only_source(self):
        api, _, _, _ = self.registered_link()
        original_modes = {}
        for path in [self.project, *self.project.rglob("*")]:
            original_modes[path] = stat.S_IMODE(path.stat().st_mode)
        before = {
            path.relative_to(self.project).as_posix(): api._sha256_file(path)
            for path in self.project.rglob("*") if path.is_file()
        }
        try:
            for path in original_modes:
                path.chmod(0o500 if path.is_dir() else 0o400)
            completed = subprocess.CompletedProcess(["graphify"], 0, "No relevant changes", "")
            with patch.object(api.shutil, "which", return_value="/fake/graphify"), patch.object(api.subprocess, "run", return_value=completed) as run:
                result = api.refresh_registered_root(
                    self.project, registry_path=self.registry_path, graph_root=self.graph_store,
                )
            self.assertIn(result["status"], {"CURRENT", "BLOCKED"})
            staged_output = Path(run.call_args.kwargs["env"]["GRAPHIFY_OUT"])
            self.assertTrue(staged_output.is_relative_to(self.graph_store.resolve()))
            after = {
                path.relative_to(self.project).as_posix(): api._sha256_file(path)
                for path in self.project.rglob("*") if path.is_file()
            }
            self.assertEqual(after, before)
            self.assertEqual(api.parent_graph_status(graph_root=self.graph_store)["status"], "CURRENT")
        finally:
            for path, mode in original_modes.items():
                path.chmod(mode)

    def test_refresh_marks_unstamped_semantic_documents_pending(self):
        api, record, _, _ = self.registered_link()
        (self.project / "README.md").write_text("# Current docs\n", encoding="utf-8")
        graph_out = self.graph_store / record["project_id"] / "graphify-out"
        graph_before = (graph_out / "graph.json").read_bytes()
        (graph_out / "manifest.json").write_text(
            json.dumps({"README.md": {"mtime": 1, "ast_hash": "", "semantic_hash": ""}}),
            encoding="utf-8",
        )
        completed = subprocess.CompletedProcess(["graphify"], 0, "Code graph updated", "")
        with patch.object(api.shutil, "which", return_value="/fake/graphify"), patch.object(api.subprocess, "run", return_value=completed):
            result = api.refresh_registered_root(
                self.project, registry_path=self.registry_path, graph_root=self.graph_store,
            )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["published"])
        self.assertEqual(result["pending_semantic_documents"], ["README.md"])
        self.assertEqual((graph_out / "graph.json").read_bytes(), graph_before)
        self.assertTrue((graph_out / "needs_update").is_file())
        self.assertFalse(list((self.graph_store / record["project_id"]).glob(".aec-staging-*")))

    def test_semantic_pending_documents_detects_new_aec_architecture_records_only(self):
        api = self.api()
        aec_output = self.base / "aec shard" / "graphify-out"
        aec_output.mkdir(parents=True)
        (aec_output / "manifest.json").write_text("{}", encoding="utf-8")
        self.source_file(self.project, "docs/architecture-updates/2026-12-29-update.md", "# AEC update\n")
        self.source_file(self.other_project, "docs/architecture-updates/2026-12-29-update.md", "# Project update\n")

        with patch.object(api, "_AEC_SOURCE_ROOT", self.project):
            pending_aec = api._semantic_pending_documents(self.project, aec_output / "graph.json")
            pending_other = api._semantic_pending_documents(self.other_project, aec_output / "graph.json")

        self.assertEqual(pending_aec, ["docs/architecture-updates/2026-12-29-update.md"])
        self.assertEqual(pending_other, [])

    def test_refresh_restores_verified_semantic_cache_after_native_update_clears_stage_cache(self):
        api, record, _, _ = self.registered_link()
        source = self.source_file(self.project, "README.md", "# Current docs\n")
        graph_out = self.graph_store / record["project_id"] / "graphify-out"
        manifest = self.write_fixture_manifest(self.project, graph_out)
        manifest["README.md"] = {"mtime": 1, "ast_hash": "", "semantic_hash": ""}
        (graph_out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (graph_out / "cache" / "semantic").mkdir(parents=True)
        calls = []
        cache_roots = []
        completed = subprocess.CompletedProcess(["graphify"], 0, "updated", "")

        def preserve_cache(root, staged_output, snapshot_path, pending, executable, environ, *, action, **kwargs):
            calls.append(action)
            cache_roots.append((action, Path(staged_output)))
            if action == "capture":
                return {"status": "CAPTURED", "source_count": 1, "source_cache_layout": "legacy_nested"}
            cache_dir = staged_output / "cache" / "semantic"
            cache_dir.mkdir(parents=True, exist_ok=True)
            (cache_dir / "restored-cache-entry.json").write_text("{}\n", encoding="utf-8")
            return {"status": "RESTORED", "source_count": 1, "source_cache_layout": "legacy_nested"}

        def native_run(args, *, env, **kwargs):
            if args[1] == "update":
                calls.append("update")
                cache_dir = Path(env["GRAPHIFY_OUT"]) / "cache" / "semantic"
                shutil.rmtree(cache_dir, ignore_errors=True)
            elif args[1] == "cluster-only":
                self.assertIn("--no-label", args)
                calls.append("cluster")
            return completed

        def merge_cached(root, staged_output, pending, executable, environ, **kwargs):
            calls.append("merge")
            self.assertEqual(pending, ["README.md"])
            self.assertTrue((staged_output / "cache" / "semantic" / "restored-cache-entry.json").is_file())
            current = json.loads((staged_output / "manifest.json").read_text(encoding="utf-8"))
            current["README.md"] = {
                "mtime": source.stat().st_mtime,
                "ast_hash": "",
                "semantic_hash": hashlib.md5(source.read_bytes(), usedforsecurity=False).hexdigest(),
            }
            (staged_output / "manifest.json").write_text(json.dumps(current), encoding="utf-8")
            return {"status": "MERGED", "merged_sources": ["README.md"]}

        def detect(root, staged_output, graphify_executable, environ, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 2, "total_words": 12}), encoding="utf-8",
            )
            return None

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api, "_preserve_semantic_cache_for_refresh", side_effect=preserve_cache), \
             patch.object(api, "_merge_cached_semantic_documents", side_effect=merge_cached), \
             patch.object(api.subprocess, "run", side_effect=native_run), \
             patch.object(api, "_run_graphify_detect", side_effect=detect):
            result = api.refresh_registered_root(
                self.project, registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "CURRENT", result)
        self.assertEqual(calls, ["capture", "update", "restore", "merge", "cluster"])
        self.assertEqual(result["semantic_cache_refresh"]["cache_snapshot"]["status"], "CAPTURED")
        self.assertEqual(result["semantic_cache_refresh"]["cache_restore"]["status"], "RESTORED")
        self.assertEqual(result["semantic_cache_refresh"]["cache_snapshot"]["source_cache_layout"], "legacy_nested")
        self.assertEqual(result["pending_semantic_documents"], [])
        self.assertEqual(cache_roots[0], ("capture", graph_out))
        self.assertEqual(cache_roots[1][0], "restore")
        self.assertNotEqual(cache_roots[1][1], graph_out)
        self.assertFalse(list((self.graph_store / record["project_id"]).glob(".aec-staging-*")))

    def test_semantic_cache_merge_blocks_when_external_cache_is_missing(self):
        api = self.api()
        staged_output = self.base / "semantic-cache-stage"
        staged_output.mkdir()

        result = api._merge_cached_semantic_documents(
            self.project,
            staged_output,
            ["README.md"],
            "/fake/graphify",
            {},
        )

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["missing_sources"], ["README.md"])
        self.assertIn("semantic cache is unavailable", result["reason"])

    def test_local_semantic_extraction_is_deterministic_and_uses_visible_structure_only(self):
        api = self.api()
        self.source_file(
            self.project,
            "docs/guide.md",
            "---\nprivate: ignored frontmatter\n---\n"
            "# Guide\n## Setup\n### API_KEY=do-not-store\n"
            "```md\n# Hidden code heading\n```\n",
        )
        self.source_file(
            self.project,
            "index.html",
            "<title>App</title><script><h1>Hidden script heading</h1></script>"
            "<h1>App</h1><h2>Visible <em>section</em></h2>",
        )

        first = api._extract_local_semantic_documents(
            self.project, ["docs/guide.md", "index.html"],
        )
        second = api._extract_local_semantic_documents(
            self.project, ["index.html", "docs/guide.md"],
        )

        self.assertEqual(first, second)
        self.assertEqual(len({node["id"] for node in first["nodes"]}), len(first["nodes"]))
        labels = [node["label"] for node in first["nodes"]]
        self.assertIn("Guide", labels)
        self.assertIn("Setup", labels)
        self.assertIn("API_KEY=[redacted]", labels)
        self.assertIn("App", labels)
        self.assertIn("Visible section", labels)
        self.assertNotIn("Hidden code heading", labels)
        self.assertNotIn("Hidden script heading", labels)
        self.assertTrue(all(node["attributes"]["aec_extraction_method"] == "local-structure-v1" for node in first["nodes"]))
        self.assertTrue(all(edge["relation"] == "contains" for edge in first["edges"]))
        self.assertTrue(all(edge["confidence_score"] == 1.0 for edge in first["edges"]))

    def test_local_semantic_extraction_fails_closed_for_unsupported_document_types(self):
        api = self.api()
        self.source_file(self.project, "paper.pdf", "not a PDF but unsupported here")

        with self.assertRaisesRegex(api.GraphifyRegistryError, r"does not support \.pdf documents"):
            api._extract_local_semantic_documents(self.project, ["paper.pdf"])

    def test_local_semantic_fallback_classifies_explicit_markdown_when_detector_skips_ignored_path(self):
        api = self.api()
        readme = self.source_file(self.project, "README.md", "# AEC\n")
        plan = self.source_file(
            self.project,
            "docs/superpowers/plans/ignored-plan.md",
            "# Plan\n## Acceptance\n",
        )
        unsupported = self.source_file(self.project, "docs/paper.pdf", "not a PDF")
        sources = {
            "README.md": readme,
            "docs/superpowers/plans/ignored-plan.md": plan,
            "docs/paper.pdf": unsupported,
        }
        detected = {"files": {"document": [str(readme)]}}

        classified, missing = api._classify_semantic_documents(
            self.project, sources, detected,
        )

        self.assertEqual(
            {Path(path).resolve() for path in classified["document"]},
            {readme.resolve(), plan.resolve()},
        )
        self.assertEqual(missing, ["docs/paper.pdf"])

    def test_local_semantic_extraction_enforces_the_source_read_limit(self):
        api = self.api()
        oversized = self.project / "docs" / "oversized.md"
        oversized.parent.mkdir(parents=True, exist_ok=True)
        with oversized.open("wb") as stream:
            stream.write(b"# Oversized\n")
            stream.truncate(api.MAX_LOCAL_SEMANTIC_SOURCE_BYTES + 1)

        with self.assertRaisesRegex(api.GraphifyRegistryError, "exceeds the 4 MiB limit"):
            api._extract_local_semantic_documents(self.project, ["docs/oversized.md"])

    def test_local_rebuild_rejects_source_count_over_limit_before_writing_graph_output(self):
        api = self.api()
        sources = [self.source_file(self.project, f"src/file-{index}.py", "x\n") for index in range(3)]
        staged_output = self.base / "bounded-count-stage"
        staged_output.mkdir()
        detected = {
            "files": {"code": [path.relative_to(self.project).as_posix() for path in sources]},
            "walk_errors": [],
        }

        with patch.object(api, "MAX_LOCAL_REBUILD_FILES", 2), \
             patch.object(api, "_graphify_python_candidates", return_value=[sys.executable]), \
             patch.object(api.subprocess, "run", return_value=subprocess.CompletedProcess(
                 [sys.executable], 0, json.dumps(detected), "",
             )) as detect:
            with self.assertRaisesRegex(api.GraphifyRegistryError, "source count exceeds the 2-file limit"):
                api._detect_graphify_rebuild_sources(
                    self.project, staged_output, "/fake/graphify", {},
                )

        detect.assert_called_once()
        self.assertEqual(list(staged_output.iterdir()), [])

    def test_local_rebuild_rejects_total_source_bytes_over_limit_before_writing_graph_output(self):
        api = self.api()
        sources = [self.source_file(self.project, f"src/file-{index}.py", "abc") for index in range(2)]
        staged_output = self.base / "bounded-bytes-stage"
        staged_output.mkdir()
        detected = {
            "files": {"code": [path.relative_to(self.project).as_posix() for path in sources]},
            "walk_errors": [],
        }

        with patch.object(api, "MAX_LOCAL_REBUILD_SOURCE_BYTES", 5), \
             patch.object(api, "_graphify_python_candidates", return_value=[sys.executable]), \
             patch.object(api.subprocess, "run", return_value=subprocess.CompletedProcess(
                 [sys.executable], 0, json.dumps(detected), "",
             )) as detect:
            with self.assertRaisesRegex(api.GraphifyRegistryError, "source bytes exceed the 5-byte limit"):
                api._detect_graphify_rebuild_sources(
                    self.project, staged_output, "/fake/graphify", {},
                )

        detect.assert_called_once()
        self.assertEqual(list(staged_output.iterdir()), [])

    @unittest.skipUnless(shutil.which("graphify"), "native Graphify CLI is unavailable")
    def test_native_refresh_reextracts_one_changed_file_and_publishes_current_shard(self):
        api = self.api()
        root = self.base / "single-file refresh fixture"
        source = root / "src" / "first.py"
        other_sources = [root / "src" / "second.py", root / "src" / "third.py"]
        source.parent.mkdir(parents=True)
        root.mkdir(exist_ok=True)
        source.write_text("def first():\n    return 1\n", encoding="utf-8")
        other_sources[0].write_text("def second():\n    return 2\n", encoding="utf-8")
        other_sources[1].write_text("def third():\n    return 3\n", encoding="utf-8")

        project_id = api.project_id_for_root(root)
        graph_out = self.graph_store / project_id / "graphify-out"
        env = api._without_semantic_credentials(os.environ)
        env.update({"GRAPHIFY_OUT": str(graph_out), "GRAPHIFY_NO_TIPS": "1"})
        initial = subprocess.run(
            [shutil.which("graphify"), "extract", str(root), "--code-only", "--out", str(graph_out), "--no-cluster", "--no-dedup"],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
        )
        self.assertEqual(initial.returncode, 0, initial.stderr or initial.stdout)
        api.register_root(root, registry_path=self.registry_path, graph_root=self.graph_store)
        graph_path = graph_out / "graph.json"
        before_hash = api._sha256_file(graph_path)

        source.write_text("def first_updated():\n    return 10\n", encoding="utf-8")
        refreshed = api.refresh_registered_root(
            root, registry_path=self.registry_path, graph_root=self.graph_store,
        )

        self.assertEqual(refreshed["status"], "UPDATED", refreshed)
        self.assertEqual(refreshed["root"]["status"], "READY")
        self.assertEqual(refreshed["root"]["freshness"], "CURRENT")
        self.assertEqual(refreshed["code_refresh"], "INCREMENTAL")
        self.assertTrue(refreshed["published"])
        self.assertEqual(refreshed["pending_indexed_sources"], [])
        self.assertEqual(refreshed["pending_semantic_documents"], [])
        self.assertNotEqual(api._sha256_file(graph_path), before_hash)
        self.assertIn("re-extracting 1 of 3 scanned files", refreshed["stdout"])
        labels = {node.get("label") for node in json.loads(graph_path.read_text(encoding="utf-8"))["nodes"]}
        self.assertIn("first_updated()", labels)
        self.assertIn("second()", labels)
        self.assertIn("third()", labels)

    def test_semantic_cache_merge_imports_registry_from_aec_not_project_root(self):
        api = self.api()
        staged_output = self.base / "semantic-cache-stage"
        staged_output.mkdir()
        (staged_output / "cache" / "semantic").mkdir(parents=True)
        completed = subprocess.CompletedProcess(
            [sys.executable], 0,
            json.dumps({"status": "BLOCKED", "reason": "current semantic cache entries are missing"}),
            "",
        )

        with patch.object(api, "_graphify_python_candidates", return_value=[sys.executable]), \
             patch.object(api.subprocess, "run", return_value=completed) as run:
            api._merge_cached_semantic_documents(
                self.project,
                staged_output,
                ["README.md"],
                "/fake/graphify",
                {},
            )

        command = run.call_args.args[0]
        aec_scripts = Path(api.__file__).resolve().parent
        self.assertEqual(Path(command[7]).resolve(), aec_scripts)
        self.assertFalse((self.project / "scripts" / "graphify_registry.py").exists())
        self.assertIn("aec_scripts = Path(sys.argv[5]).resolve(strict=True)", command[2])
        self.assertIn("sys.path.insert(0, str(aec_scripts))", command[2])
        self.assertNotIn("sys.path.insert(0, str(root / \"scripts\"))", command[2])

    def test_semantic_refresh_replaces_only_semantic_links_for_changed_sources(self):
        api = self.api()
        existing = [
            {
                "source": "old-readme",
                "target": "shared",
                "relation": "references",
                "source_file": "README.md",
                "source_location": None,
            },
            {
                "source": "readme-heading",
                "target": "readme-section",
                "relation": "contains",
                "source_file": "README.md",
                "source_location": "L1",
            },
            {
                "source": "other-source",
                "target": "shared",
                "relation": "references",
                "source_file": "docs/other.md",
                "source_location": None,
            },
            {"source": "external", "target": "shared", "relation": "references"},
        ]
        refreshed = [{
            "source": "new-readme",
            "target": "shared",
            "relation": "implements",
            "confidence": "EXTRACTED",
            "confidence_score": 1.0,
            "source_file": str(self.project / "README.md"),
            "source_location": "L219",
            "_origin": "semantic",
        }, {
            "source": "new-readme",
            "target": "shared",
            "relation": "implements",
            "confidence": "EXTRACTED",
            "confidence_score": 1.0,
            "source_file": str(self.project / "README.md"),
            "source_location": "L219",
            "_origin": "semantic",
        }]

        merged = api._semantic_refresh_links(
            existing, refreshed, ["README.md"], self.project,
        )

        self.assertEqual(
            [(link.get("source"), link.get("target")) for link in merged],
            [
                ("other-source", "shared"),
                ("external", "shared"),
                ("new-readme", "shared"),
            ],
        )
        self.assertEqual(merged[-1]["source_file"], "README.md")
        self.assertNotIn("_origin", merged[-1])

    def test_refresh_clears_pending_marker_after_semantic_stamp_is_verified(self):
        api, record, _, _ = self.registered_link()
        source = self.source_file(self.project, "README.md", "# Current docs\n")
        graph_out = self.graph_store / record["project_id"] / "graphify-out"
        semantic_hash = hashlib.md5(source.read_bytes(), usedforsecurity=False).hexdigest()
        manifest = self.write_fixture_manifest(self.project, graph_out)
        manifest["README.md"] = {"mtime": 1, "ast_hash": "", "semantic_hash": semantic_hash}
        (graph_out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        detect_data = {"total_files": 3, "total_words": 42}
        (graph_out / ".graphify_detect.json").write_text(json.dumps(detect_data), encoding="utf-8")
        marker = graph_out / "needs_update"
        marker.write_bytes(b"1\r\n")
        completed = subprocess.CompletedProcess(["graphify"], 0, "No relevant changes", "")

        def detect(root, staged_output, graphify_executable, environ, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps(detect_data), encoding="utf-8",
            )
            return None

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", return_value=completed), \
             patch.object(api, "_run_graphify_detect", side_effect=detect):
            result = api.refresh_registered_root(
                self.project, registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "CURRENT", result)
        self.assertEqual(result["pending_semantic_documents"], [])
        self.assertEqual(result["root"]["freshness"], "CURRENT")
        self.assertFalse(marker.exists())
        self.assertIsNone(result["rollback_snapshot"])
        self.assertFalse(list((self.graph_store / record["project_id"]).glob(".aec-staging-*")))

    def test_refresh_preserves_unrecognized_pending_marker(self):
        api, record, _, _ = self.registered_link()
        source = self.source_file(self.project, "README.md", "# Current docs\n")
        graph_out = self.graph_store / record["project_id"] / "graphify-out"
        semantic_hash = hashlib.md5(source.read_bytes(), usedforsecurity=False).hexdigest()
        (graph_out / "manifest.json").write_text(json.dumps({
            "README.md": {"mtime": 1, "ast_hash": "", "semantic_hash": semantic_hash},
        }), encoding="utf-8")
        marker = graph_out / "needs_update"
        marker.write_text("unrecognized marker contents\n", encoding="utf-8")
        completed = subprocess.CompletedProcess(["graphify"], 0, "No relevant changes", "")

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", return_value=completed):
            with self.assertRaisesRegex(api.GraphifyRegistryError, "pending marker"):
                api.refresh_registered_root(
                    self.project, registry_path=self.registry_path, graph_root=self.graph_store,
                )

        self.assertEqual(marker.read_text(encoding="utf-8"), "unrecognized marker contents\n")

    @unittest.skipUnless(shutil.which("graphify"), "native Graphify CLI is unavailable")
    def test_native_graphify_refresh_reextracts_changed_source_and_preserves_unindexed_source(self):
        api = self.api()
        root = self.base / "native refresh fixture"
        source = root / "src" / "entry.py"
        pending = root / "src" / "pending.py"
        unindexed = root / "src" / "unindexed.py"
        source.parent.mkdir(parents=True)
        root.mkdir(exist_ok=True)
        source.write_text(
            "def entry():\n    return first()\n\ndef first():\n    return 1\n",
            encoding="utf-8",
        )
        pending.write_text("def pending_worker():\n    return 'pending'\n", encoding="utf-8")
        project_id = api.project_id_for_root(root)
        graph_out = self.graph_store / project_id / "graphify-out"
        env = api._without_semantic_credentials(os.environ)
        env.update({"GRAPHIFY_OUT": str(graph_out), "GRAPHIFY_NO_TIPS": "1"})
        initial = subprocess.run(
            [shutil.which("graphify"), "extract", str(root), "--code-only", "--out", str(graph_out), "--no-cluster", "--no-dedup"],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
        )
        self.assertEqual(initial.returncode, 0, initial.stderr or initial.stdout)
        api.register_root(root, registry_path=self.registry_path, graph_root=self.graph_store)
        unindexed.write_text("def future_worker():\n    return 'future'\n", encoding="utf-8")

        manifest_path = graph_out / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertIn("src/pending.py", manifest)
        pending_stamp = dict(manifest["src/pending.py"])
        pending_stamp["ast_hash"] = ""
        manifest["src/pending.py"] = pending_stamp
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        source.write_text(
            "def entry():\n    return second()\n\ndef second():\n    return 2\n",
            encoding="utf-8",
        )
        graph_before_refresh = api._sha256_file(graph_out / "graph.json")
        readonly_paths = [root, *root.rglob("*")]
        original_modes = {path: stat.S_IMODE(path.stat().st_mode) for path in readonly_paths}
        source_before = {
            path.relative_to(root).as_posix(): api._sha256_file(path)
            for path in readonly_paths if path.is_file()
        }
        try:
            for path in readonly_paths:
                path.chmod(0o500 if path.is_dir() else 0o400)
            changed = api.refresh_registered_root(
                root, preserve_sources=["src/pending.py", "src/unindexed.py"],
                registry_path=self.registry_path, graph_root=self.graph_store,
            )
        finally:
            for path, mode in original_modes.items():
                path.chmod(mode)
        source_after = {
            path.relative_to(root).as_posix(): api._sha256_file(path)
            for path in root.rglob("*") if path.is_file()
        }
        self.assertEqual(source_after, source_before)
        self.assertEqual(changed["status"], "BLOCKED")
        self.assertFalse(changed["published"])
        self.assertEqual(changed["coverage_refresh"], "CURRENT")
        self.assertIn("src/pending.py", changed["pending_indexed_sources"])
        self.assertEqual(api._sha256_file(graph_out / "graph.json"), graph_before_refresh)
        self.assertIn("re-extracting 1 of 3 scanned files", changed["stdout"])
        graph_data = json.loads((graph_out / "graph.json").read_text(encoding="utf-8"))
        labels = {node.get("label") for node in graph_data["nodes"]}
        self.assertIn("first()", labels)
        self.assertNotIn("second()", labels)
        self.assertIn("pending_worker()", labels)
        self.assertNotIn("future_worker()", labels)
        final_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(final_manifest["src/pending.py"]["ast_hash"], "")
        self.assertNotIn("src/unindexed.py", final_manifest)

    def test_invalid_registry_update_does_not_replace_saved_parent_state(self):
        api = self.api()
        self.register()
        before = self.registry_path.read_bytes()
        invalid = api.load_registry(self.registry_path, graph_root=self.graph_store)
        invalid["schema_version"] = 99

        with self.assertRaises(api.GraphifyRegistryError):
            api.save_registry(invalid, self.registry_path, graph_root=self.graph_store)
        self.assertEqual(self.registry_path.read_bytes(), before)

    def test_oversized_registry_update_does_not_replace_saved_parent_state(self):
        api = self.api()
        self.register()
        before = self.registry_path.read_bytes()
        registry = api.load_registry(self.registry_path, graph_root=self.graph_store)

        with patch.object(api, "MAX_REGISTRY_BYTES", len(before) - 1):
            with self.assertRaisesRegex(api.GraphifyRegistryError, "16 MiB metadata limit"):
                api.save_registry(registry, self.registry_path, graph_root=self.graph_store)

        self.assertEqual(self.registry_path.read_bytes(), before)

    def test_storage_usage_applies_warning_threshold_and_projected_hard_pause(self):
        api = self.api()
        project_id = api.project_id_for_root(self.project)
        project_store = self.graph_store / project_id
        usage = type("Usage", (), {"total": 300 * 1024**3, "used": 100 * 1024**3, "free": 200 * 1024**3})()

        def allocated(path):
            path = Path(path)
            if path == project_store:
                return api.PER_ROOT_LIMIT_BYTES * 75 // 100
            if path == self.graph_store:
                return 800 * 1024**2
            return 0

        with patch.object(api, "_allocated_bytes", side_effect=allocated), patch.object(api.shutil, "disk_usage", return_value=usage):
            snapshot = api.storage_usage(self.graph_store, project_root=self.project)
            self.assertEqual(snapshot["status"], "WARNING")
            self.assertEqual(snapshot["project"]["status"], "WARNING")
            self.assertEqual(snapshot["aggregate"]["limit_bytes"], 8 * 1024**3)
            self.assertEqual(snapshot["filesystem"]["free_reserve_bytes"], 10 * 1024**3)
            with self.assertRaisesRegex(api.GraphifyRegistryError, "per-root hard pause"):
                api.preflight_storage(
                    self.graph_store,
                    project_id=project_id,
                    projected_bytes=api.PER_ROOT_LIMIT_BYTES // 4,
                )

    def test_storage_detail_reports_exact_categories_and_non_destructive_retention(self):
        api = self.api()
        record = self.register()
        project_id = record["project_id"]
        project_store = self.graph_store / project_id
        active = project_store / "graphify-out"
        active.mkdir(parents=True)
        (active / "graph.json").write_bytes(b"active graph payload" * 256)
        (active / "active-only.bin").write_bytes(b"active-only payload" * 128)

        rollback_root = project_store / ".aec-graphify-rollback"
        owned_id = "20261220T120000Z-aaaaaaaa"
        owned = rollback_root / owned_id
        owned.mkdir(parents=True)
        (owned / "graphify-out").mkdir()
        (owned / "graphify-out" / "graph.json").write_bytes(b"rollback graph payload" * 256)
        hardlink_target = owned / "graphify-out" / "active-shared.bin"
        try:
            os.link(active / "graph.json", hardlink_target)
            hardlink_created = True
        except OSError:
            hardlink_created = False
        api._write_json_atomic(owned / "snapshot.json", {
            "schema_version": 1,
            "owner": "aec-verified-graphify-rollback",
            "project_id": project_id,
            "files": [],
        })
        unknown = rollback_root / "20261221T120000Z-bbbbbbbb"
        unknown.mkdir()
        (unknown / "snapshot.json").write_text("user-owned metadata", encoding="utf-8")
        (project_store / ".aec-staging-test").mkdir()
        (project_store / ".aec-staging-test" / "marker").write_bytes(b"keep stage data")
        quarantine = project_store / ".aec-graphify-quarantine"
        quarantine.mkdir()
        (quarantine / "marker").write_bytes(b"keep quarantine data")
        (project_store / "unclassified.bin").write_bytes(b"other data")
        before = (project_store / ".aec-staging-test" / "marker").read_bytes()

        report = api.storage_usage(
            self.graph_store,
            project_id=project_id,
            include_breakdown=True,
        )
        project_report = report["project"]
        breakdown = project_report["allocation_breakdown_bytes"]
        retention = project_report["rollback_retention"]

        self.assertEqual(sum(breakdown.values()), project_report["allocated_bytes"])
        self.assertGreater(breakdown["active_graph"], 0)
        self.assertGreater(breakdown["rollback_store"], 0)
        self.assertGreater(breakdown["staging_paths"], 0)
        self.assertGreater(breakdown["quarantine_store"], 0)
        self.assertGreater(breakdown["other"], 0)
        self.assertEqual(retention["policy"], "PRESERVE_ALL_NO_AUTOPRUNE")
        self.assertEqual(retention["snapshot_directory_count"], 2)
        self.assertEqual(retention["owner_marked_count"], 1)
        self.assertEqual(retention["unverified_count"], 1)
        self.assertEqual(retention["checksum_verification"], "NOT_RUN")
        self.assertEqual((project_store / ".aec-staging-test" / "marker").read_bytes(), before)
        if hardlink_created:
            independently_counted = sum(
                api._allocated_bytes(project_store / name)
                for name in (
                    "graphify-out", ".aec-graphify-rollback", ".aec-staging-test",
                    ".aec-graphify-quarantine", "unclassified.bin",
                )
            ) + api._allocated_stat_bytes(project_store.lstat())
            self.assertLess(project_report["allocated_bytes"], independently_counted)

    def test_storage_hot_path_omits_expensive_breakdown_and_snapshot_inventory(self):
        api = self.api()
        record = self.register()

        report = api.storage_usage(self.graph_store, project_id=record["project_id"])

        self.assertNotIn("allocation_breakdown_bytes", report["project"])
        self.assertNotIn("rollback_retention", report["project"])

    def test_current_graph_store_plus_measured_refresh_stage_fits_per_root_policy(self):
        api = self.api()
        project_id = api.project_id_for_root(self.project)
        project_store = self.graph_store / project_id
        usage = type("Usage", (), {
            "total": 226_695_278_592,
            "used": 121_677_877_248,
            "free": 105_017_401_344,
        })()
        current_store_bytes = 1_035_456_512
        measured_stage_projection = 96 * 1024**2

        def allocated(path):
            path = Path(path)
            if path == project_store:
                return current_store_bytes
            if path == self.graph_store:
                return 1_064_452_096
            return 0

        with patch.object(api, "_allocated_bytes", side_effect=allocated), \
             patch.object(api.shutil, "disk_usage", return_value=usage):
            snapshot = api.preflight_storage(
                self.graph_store,
                project_id=project_id,
                projected_bytes=measured_stage_projection,
            )

        self.assertEqual(api.PER_ROOT_LIMIT_BYTES, 2 * 1024**3)
        self.assertEqual(snapshot["project"]["limit_bytes"], 2 * 1024**3)
        self.assertEqual(snapshot["project"]["projected_bytes"], current_store_bytes + measured_stage_projection)
        self.assertEqual(snapshot["status"], "OK")

    def test_registry_write_pauses_before_creating_parent_state_at_aggregate_limit(self):
        api = self.api()
        usage = type("Usage", (), {"total": 300 * 1024**3, "used": 100 * 1024**3, "free": 200 * 1024**3})()

        def allocated(path):
            return 8 * 1024**3 if Path(path) == self.graph_store else 0

        with patch.object(api, "_allocated_bytes", side_effect=allocated), patch.object(api.shutil, "disk_usage", return_value=usage):
            with self.assertRaisesRegex(api.GraphifyRegistryError, "aggregate hard pause"):
                api.save_registry(api._empty_registry(), self.registry_path, graph_root=self.graph_store)
        self.assertFalse(self.registry_path.exists())

    def test_registry_write_pauses_before_crossing_filesystem_reserve(self):
        api = self.api()
        reserve = api.MAX_FREE_SPACE_RESERVE_BYTES
        usage = type("Usage", (), {"total": 300 * 1024**3, "used": 100 * 1024**3, "free": reserve + 1})()

        with patch.object(api, "_allocated_bytes", return_value=0), patch.object(api.shutil, "disk_usage", return_value=usage):
            with self.assertRaisesRegex(api.GraphifyRegistryError, "free-space reserve"):
                api.save_registry(api._empty_registry(), self.registry_path, graph_root=self.graph_store)
        self.assertFalse(self.registry_path.exists())

    def test_failed_refresh_keeps_current_graph_and_creates_no_rollback(self):
        api, record, _, _ = self.registered_link()
        graph_path = self.graph_store / record["project_id"] / "graphify-out" / "graph.json"
        before = graph_path.read_bytes()
        failed = subprocess.CompletedProcess(["graphify"], 1, "update failed", "injected failure")
        with patch.object(api.shutil, "which", return_value="/fake/graphify"), patch.object(api.subprocess, "run", return_value=failed):
            with self.assertRaisesRegex(api.GraphifyRegistryError, "incremental refresh failed"):
                api.refresh_registered_root(self.project, registry_path=self.registry_path, graph_root=self.graph_store)
        self.assertEqual(graph_path.read_bytes(), before)
        project_store = self.graph_store / record["project_id"]
        self.assertFalse((project_store / ".aec-graphify-rollback").exists())
        self.assertFalse(list(project_store.glob(".aec-staging-*")))

    def test_refresh_quota_pause_happens_before_staging_or_graphify_write(self):
        api, record, _, _ = self.registered_link()
        graph_path = self.graph_store / record["project_id"] / "graphify-out" / "graph.json"
        before = graph_path.read_bytes()
        project_store = self.graph_store / record["project_id"]
        with patch.object(api, "PER_ROOT_LIMIT_BYTES", 1), \
             patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run") as run:
            with self.assertRaisesRegex(api.GraphifyRegistryError, "per-root hard pause"):
                api.refresh_registered_root(
                    self.project, registry_path=self.registry_path, graph_root=self.graph_store,
                )
        run.assert_not_called()
        self.assertEqual(graph_path.read_bytes(), before)
        self.assertFalse(list(project_store.glob(".aec-staging-*")))
        self.assertFalse((project_store / ".aec-graphify-rollback").exists())

    def test_refresh_rejects_expired_root_deadline_before_running_graphify(self):
        api, record, _, _ = self.registered_link()
        graph_path = self.graph_store / record["project_id"] / "graphify-out" / "graph.json"
        before = graph_path.read_bytes()
        project_store = graph_path.parent.parent
        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run") as run:
            with self.assertRaisesRegex(api.GraphifyRegistryError, "time budget exhausted"):
                api.refresh_registered_root(
                    self.project,
                    registry_path=self.registry_path,
                    graph_root=self.graph_store,
                    deadline_monotonic=api.time.monotonic() - 1,
                )
        run.assert_not_called()
        self.assertEqual(graph_path.read_bytes(), before)
        self.assertFalse(list(project_store.glob(".aec-staging-*")))

    def test_failure_classification_is_bounded_and_diagnostics_redact_paths_and_secrets(self):
        api = self.api()
        self.assertEqual(
            api._sync_failure_class(subprocess.TimeoutExpired(["graphify"], 1)),
            "TIMEOUT",
        )
        self.assertEqual(
            api._sync_failure_class(api.GraphifyRegistryError("another Graphify refresh is already running for this root")),
            "LOCK_CONTENTION",
        )
        self.assertEqual(
            api._sync_failure_class(api.GraphifyRegistryError("project per-root hard pause")),
            "QUOTA",
        )
        diagnostic = api._redact_sync_diagnostic(
            api.GraphifyRegistryError(f"source changed at {self.project}; api_key=fixture-secret"),
            root=self.project,
            graph_root=self.graph_store,
        )
        self.assertIn("<project-root>", diagnostic)
        self.assertIn("[REDACTED]", diagnostic)
        self.assertNotIn("fixture-secret", diagnostic)
        self.assertNotIn(str(self.project), diagnostic)

    def test_refresh_cleans_only_old_exact_owner_stages_and_reports_ambiguous_ones(self):
        api, record, _, _ = self.registered_link()
        project_store = self.graph_store / record["project_id"]
        stage_id = "a" * 32
        stale = project_store / f".aec-staging-{stage_id}"
        stale.mkdir()
        marker = stale / "owner.json"
        marker.write_text(json.dumps({
            "owner": "aec-graphify-staging", "project_id": record["project_id"],
            "stage_id": stage_id,
        }), encoding="utf-8")
        old = api.time.time() - api.STALE_STAGE_AGE_SECONDS - 10
        api.os.utime(marker, (old, old))

        ambiguous_id = "b" * 32
        ambiguous = project_store / f".aec-staging-{ambiguous_id}"
        ambiguous.mkdir()
        (ambiguous / "owner.json").write_text(json.dumps({
            "owner": "some-other-tool", "project_id": record["project_id"],
            "stage_id": ambiguous_id,
        }), encoding="utf-8")
        before_graph = (project_store / "graphify-out" / "graph.json").read_bytes()
        completed = subprocess.CompletedProcess(["graphify", "update"], 0, "unchanged", "")

        def detect(root, staged_output, graphify_executable, environ, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 1, "total_words": 4}), encoding="utf-8",
            )
            return None

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", return_value=completed), \
             patch.object(api, "_run_graphify_detect", side_effect=detect):
            result = api.refresh_registered_root(
                self.project, registry_path=self.registry_path, graph_root=self.graph_store,
            )

        self.assertEqual(result["status"], "CURRENT")
        self.assertEqual(result["stale_stage_recovery"]["removed"], 1)
        self.assertEqual(result["stale_stage_recovery"]["preserved"], 1)
        self.assertFalse(stale.exists())
        self.assertTrue(ambiguous.exists())
        self.assertEqual(
            (project_store / "graphify-out" / "graph.json").read_bytes(), before_graph,
        )

    def test_refresh_timeout_keeps_active_graph_and_cleans_stage(self):
        api, record, _, _ = self.registered_link()
        graph_path = self.graph_store / record["project_id"] / "graphify-out" / "graph.json"
        before = graph_path.read_bytes()
        project_store = graph_path.parent.parent
        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", side_effect=subprocess.TimeoutExpired(["graphify", "update"], 0.01)):
            with self.assertRaisesRegex(api.GraphifyRegistryError, "incremental refresh failed"):
                api.refresh_registered_root(
                    self.project, registry_path=self.registry_path, graph_root=self.graph_store,
                )
        self.assertEqual(graph_path.read_bytes(), before)
        self.assertFalse(list(project_store.glob(".aec-staging-*")))

    def test_refresh_interrupt_cleans_owned_stage_and_preserves_active_graph(self):
        api, record, _, _ = self.registered_link()
        graph_path = self.graph_store / record["project_id"] / "graphify-out" / "graph.json"
        before = graph_path.read_bytes()
        project_store = graph_path.parent.parent
        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                api.refresh_registered_root(
                    self.project, registry_path=self.registry_path, graph_root=self.graph_store,
                )
        self.assertEqual(graph_path.read_bytes(), before)
        self.assertFalse(list(project_store.glob(".aec-staging-*")))

    def test_refresh_rejects_source_race_at_publish_and_keeps_last_known_good_graph(self):
        api, record, _, _ = self.registered_link()
        graph_path = self.graph_store / record["project_id"] / "graphify-out" / "graph.json"
        before = graph_path.read_bytes()
        source = self.project / "src" / "a.py"
        real_publish = api._publish_staged_graphify_output

        def mutate_then_publish(*args, **kwargs):
            source.write_text("# changed during final publish window\n", encoding="utf-8")
            return real_publish(*args, **kwargs)

        def update(command, **kwargs):
            staged_graph = Path(kwargs["env"]["GRAPHIFY_OUT"]) / "graph.json"
            graph = json.loads(staged_graph.read_text(encoding="utf-8"))
            graph["nodes"][0]["label"] = "candidate"
            staged_graph.write_text(json.dumps(graph), encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, "updated", "")

        def detect(root, staged_output, graphify_executable, environ, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 1, "total_words": 4}), encoding="utf-8",
            )
            return None

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", side_effect=update), \
             patch.object(api, "_run_graphify_detect", side_effect=detect), \
             patch.object(api, "_publish_staged_graphify_output", side_effect=mutate_then_publish):
            with self.assertRaisesRegex(api.GraphifyRegistryError, "source changed or became pending"):
                api.refresh_registered_root(
                    self.project, registry_path=self.registry_path, graph_root=self.graph_store,
                )

        self.assertEqual(graph_path.read_bytes(), before)
        self.assertFalse(list(graph_path.parent.parent.glob(".aec-staging-*")))
        rollback_root = graph_path.parent.parent / ".aec-graphify-rollback"
        self.assertFalse(rollback_root.exists() and any(rollback_root.iterdir()))

    def test_refresh_preserves_unverified_legacy_snapshot_and_unrelated_root(self):
        api, record, _, _ = self.registered_link()
        project_store = self.graph_store / record["project_id"]
        legacy_snapshot = project_store / ".aec-graphify-rollback" / "legacy-unverified" / "graphify-out" / "legacy.bin"
        legacy_snapshot.parent.mkdir(parents=True)
        legacy_snapshot.write_bytes(b"preserve legacy snapshot")

        unrelated_root = self.base / "unrelated project"
        unrelated_root.mkdir()
        unrelated_graph = self.graph_file(unrelated_root, label="unrelated")
        api.register_root(unrelated_root, registry_path=self.registry_path, graph_root=self.graph_store)
        unrelated_before = unrelated_graph.read_bytes()

        self._refresh_with_changed_graph(api)

        self.assertEqual(legacy_snapshot.read_bytes(), b"preserve legacy snapshot")
        self.assertEqual(unrelated_graph.read_bytes(), unrelated_before)

    def _refresh_with_changed_graph(self, api, project=None):
        project = project or self.project
        project_id = api.project_id_for_root(project)

        def update(command, **kwargs):
            graph_path = Path(kwargs["env"]["GRAPHIFY_OUT"]) / "graph.json"
            graph = json.loads(graph_path.read_text(encoding="utf-8"))
            graph["nodes"][0]["label"] = "updated"
            graph_path.write_text(json.dumps(graph), encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, "updated fixture graph", "")

        def detect(root, staged_output, graphify_executable, environ, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 1, "total_words": 4}), encoding="utf-8",
            )
            return None

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", side_effect=update), \
             patch.object(api, "_run_graphify_detect", side_effect=detect):
            return api.refresh_registered_root(project, registry_path=self.registry_path, graph_root=self.graph_store)

    def test_refresh_creates_verified_rollback_and_restore_recovers_prior_graph(self):
        api, record, _, _ = self.registered_link()
        _, prior_snapshot_id, prior_snapshot_dir = self.snapshot_current_graph(self.project)
        graph_path = self.graph_store / record["project_id"] / "graphify-out" / "graph.json"
        before_hash = hashlib.sha256(graph_path.read_bytes()).hexdigest()

        refreshed = self._refresh_with_changed_graph(api)
        self.assertNotEqual(refreshed["root"]["graph_sha256"], before_hash)
        rollback = refreshed["rollback_snapshot"]
        self.assertTrue(rollback["verified"])
        self.assertEqual(rollback["storage_deduplication"]["status"], "COMPLETE")
        self.assertGreater(rollback["storage_deduplication"]["files_linked"], 0)
        self.assertTrue((self.graph_store / record["project_id"] / ".aec-graphify-rollback" / rollback["snapshot_id"] / "snapshot.json").is_file())
        prior_graph = prior_snapshot_dir / "graphify-out" / "graph.json"
        latest_graph = self.graph_store / record["project_id"] / ".aec-graphify-rollback" / rollback["snapshot_id"] / "graphify-out" / "graph.json"
        self.assertEqual((prior_graph.stat().st_dev, prior_graph.stat().st_ino), (latest_graph.stat().st_dev, latest_graph.stat().st_ino))
        self.assertNotEqual(rollback["snapshot_id"], prior_snapshot_id)

        restored = api.restore_graph_snapshot(
            self.project,
            snapshot_id=rollback["snapshot_id"],
            registry_path=self.registry_path,
            graph_root=self.graph_store,
        )
        self.assertEqual(restored["status"], "RESTORED")
        self.assertEqual(restored["root"]["graph_sha256"], before_hash)
        self.assertTrue(Path(restored["root"]["shard_path"]).name == "graph.json")

    def test_rollback_snapshot_dedup_shares_identical_files_without_removing_snapshots(self):
        api, record, _, _ = self.registered_link()
        project_store = self.graph_store / record["project_id"]
        active_output = project_store / "graphify-out"
        payload = b"same immutable Graphify cache payload" * 128
        (active_output / "shared-cache.bin").write_bytes(payload)
        snapshot_root = project_store / ".aec-graphify-rollback"
        snapshot_dirs = []
        for snapshot_id in ("20261220T120000Z-aaaaaaaa", "20261221T120000Z-bbbbbbbb"):
            snapshot_dir = snapshot_root / snapshot_id
            snapshot_dir.mkdir(parents=True)
            shutil.copytree(active_output, snapshot_dir / "graphify-out")
            if snapshot_id.endswith("aaaaaaaa"):
                (snapshot_dir / "graphify-out" / "unique.bin").write_bytes(b"unique payload")
            snapshot = api._snapshot_payload(snapshot_dir / "graphify-out", record["project_id"])
            api._write_json_atomic(snapshot_dir / "snapshot.json", snapshot)
            snapshot_dirs.append(snapshot_dir)

        unique_path = snapshot_dirs[0] / "graphify-out" / "unique.bin"
        before_bytes = api._allocated_bytes(project_store)
        result = api.deduplicate_rollback_snapshot_files(
            project_store, record["project_id"], snapshot_ids=[snapshot_dirs[1].name],
        )

        first = snapshot_dirs[0] / "graphify-out" / "shared-cache.bin"
        second = snapshot_dirs[1] / "graphify-out" / "shared-cache.bin"
        active = active_output / "shared-cache.bin"
        self.assertEqual(result["status"], "COMPLETE")
        self.assertEqual(result["snapshots_verified"], 1)
        self.assertGreaterEqual(result["files_linked"], 1)
        self.assertEqual(result["bytes_reclaimed"], before_bytes - api._allocated_bytes(project_store))
        self.assertEqual((first.stat().st_dev, first.stat().st_ino), (second.stat().st_dev, second.stat().st_ino))
        self.assertNotEqual((first.stat().st_dev, first.stat().st_ino), (active.stat().st_dev, active.stat().st_ino))
        self.assertEqual(unique_path.stat().st_nlink, 1)
        self.assertLess(api._allocated_bytes(project_store), before_bytes)
        self.assertEqual(len(list(snapshot_root.glob("20*T*-*"))), 2)
        for snapshot_dir in snapshot_dirs:
            api._verify_rollback_snapshot(snapshot_dir, record["project_id"])

    def test_rollback_snapshot_dedup_skips_unverified_snapshots_and_link_errors(self):
        api, record, _, _ = self.registered_link()
        project_store = self.graph_store / record["project_id"]
        active_output = project_store / "graphify-out"
        payload = b"link failure payload" * 128
        (active_output / "shared-cache.bin").write_bytes(payload)
        snapshot_root = project_store / ".aec-graphify-rollback"
        snapshot_dirs = []
        for snapshot_id in ("20261220T120000Z-cccccccc", "20261221T120000Z-dddddddd"):
            snapshot_dir = snapshot_root / snapshot_id
            snapshot_dir.mkdir(parents=True)
            shutil.copytree(active_output, snapshot_dir / "graphify-out")
            snapshot = api._snapshot_payload(snapshot_dir / "graphify-out", record["project_id"])
            api._write_json_atomic(snapshot_dir / "snapshot.json", snapshot)
            snapshot_dirs.append(snapshot_dir)
        invalid = snapshot_root / "legacy-unverified" / "graphify-out" / "old.bin"
        invalid.parent.mkdir(parents=True)
        invalid.write_bytes(b"preserve")

        with patch.object(api.os, "link", side_effect=OSError("hard links unavailable")):
            result = api.deduplicate_rollback_snapshot_files(project_store, record["project_id"])

        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["files_linked"], 0)
        self.assertEqual(invalid.read_bytes(), b"preserve")
        for snapshot_dir in snapshot_dirs:
            api._verify_rollback_snapshot(snapshot_dir, record["project_id"])

    def test_identical_refresh_skips_snapshot_and_preserves_allocated_storage(self):
        api, record, _, _ = self.registered_link()
        project_store = self.graph_store / record["project_id"]
        active_graph = project_store / "graphify-out" / "graph.json"
        self.write_fixture_manifest(self.project, active_graph.parent)
        (active_graph.parent / ".graphify_detect.json").write_text(
            json.dumps({"total_files": 2, "total_words": 35}), encoding="utf-8",
        )
        before_graph = active_graph.read_bytes()
        api.register_root(self.project, registry_path=self.registry_path, graph_root=self.graph_store)
        before_bytes = api._allocated_bytes(project_store)
        fake_run = subprocess.CompletedProcess(["graphify", "update"], 0, "unchanged fixture", "")

        def detect(root, staged_output, graphify_executable, environ, **kwargs):
            (staged_output / ".graphify_detect.json").write_text(
                json.dumps({"total_files": 2, "total_words": 35}), encoding="utf-8",
            )
            return None

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api.subprocess, "run", return_value=fake_run), \
             patch.object(api, "_run_graphify_detect", side_effect=detect):
            first = api.refresh_registered_root(
                self.project, registry_path=self.registry_path, graph_root=self.graph_store,
            )
            second = api.refresh_registered_root(
                self.project, registry_path=self.registry_path, graph_root=self.graph_store,
            )

        rollback_root = project_store / ".aec-graphify-rollback"
        self.assertEqual(first["status"], "CURRENT")
        self.assertEqual(second["status"], "CURRENT")
        self.assertIsNone(first["rollback_snapshot"])
        self.assertIsNone(second["rollback_snapshot"])
        self.assertFalse(rollback_root.exists())
        self.assertEqual(active_graph.read_bytes(), before_graph)
        self.assertEqual(api._allocated_bytes(project_store), before_bytes)
        self.assertFalse(list(project_store.glob(".aec-staging-*")))

    def test_rollback_checksum_failure_does_not_replace_current_graph(self):
        api, record, _, _ = self.registered_link()
        refreshed = self._refresh_with_changed_graph(api)
        rollback = refreshed["rollback_snapshot"]
        project_store = self.graph_store / record["project_id"]
        snapshot_graph = project_store / ".aec-graphify-rollback" / rollback["snapshot_id"] / "graphify-out" / "graph.json"
        snapshot_graph.write_text("tampered", encoding="utf-8")
        active = project_store / "graphify-out" / "graph.json"
        before = active.read_bytes()

        with self.assertRaisesRegex(api.GraphifyRegistryError, "checksum verification failed"):
            api.restore_graph_snapshot(
                self.project,
                snapshot_id=rollback["snapshot_id"],
                registry_path=self.registry_path,
                graph_root=self.graph_store,
            )
        self.assertEqual(active.read_bytes(), before)

    def test_temporary_merged_view_keeps_provenance_and_cleans_up(self):
        api, source, target, _ = self.registered_link()
        created = []

        def merge(command, **kwargs):
            output = Path(command[command.index("--out") + 1])
            created.append(output.parent)
            nodes = []
            for graph_path in command[2:command.index("--out")]:
                data = json.loads(Path(graph_path).read_text(encoding="utf-8"))
                repo = Path(graph_path).parent.parent.name
                for node in data["nodes"]:
                    nodes.append({**node, "id": f"{repo}::{node['id']}", "repo": repo, "local_id": node["id"]})
            output.write_text(json.dumps({"nodes": nodes, "links": [], "graph": {}}), encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, "merged", "")

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), patch.object(api.subprocess, "run", side_effect=merge):
            with api.temporary_merged_view(
                self.project,
                [target["project_id"]],
                graphify_executable="/fake/graphify",
                registry_path=self.registry_path,
                graph_root=self.graph_store,
            ) as view:
                self.assertTrue(Path(view["graph_path"]).is_file())
                self.assertEqual({row["project_id"] for row in view["sources"]}, {source["project_id"], target["project_id"]})
                self.assertEqual(len(view["node_refs"]), 2)
                self.assertTrue(Path(view["provenance_path"]).is_file())
        self.assertEqual(len(created), 1)
        self.assertFalse(created[0].exists())

    def test_temporary_merged_view_cleans_up_after_merge_failure(self):
        api, _, target, _ = self.registered_link()
        output_paths = []

        def fail_merge(command, **kwargs):
            output_paths.append(Path(command[command.index("--out") + 1]).parent)
            raise OSError("injected merge failure")

        with patch.object(api.shutil, "which", return_value="/fake/graphify"), patch.object(api.subprocess, "run", side_effect=fail_merge):
            with self.assertRaisesRegex(api.GraphifyRegistryError, "temporary Graphify view failed"):
                with api.temporary_merged_view(
                    self.project,
                    [target["project_id"]],
                    graphify_executable="/fake/graphify",
                    registry_path=self.registry_path,
                    graph_root=self.graph_store,
                ):
                    self.fail("merge failure must not yield a view")
        self.assertEqual(len(output_paths), 1)
        self.assertFalse(output_paths[0].exists())

    def test_temporary_view_storage_pause_happens_before_creating_view(self):
        api, source, target, _ = self.registered_link()
        temp_parent = self.graph_store / source["project_id"] / "temporary"
        with patch.object(api.shutil, "which", return_value="/fake/graphify"), \
             patch.object(api, "preflight_storage", side_effect=api.GraphifyRegistryError("storage quota hard pause")) as preflight, \
             patch.object(api.subprocess, "run") as run:
            with self.assertRaisesRegex(api.GraphifyRegistryError, "storage quota hard pause"):
                with api.temporary_merged_view(
                    self.project,
                    [target["project_id"]],
                    graphify_executable="/fake/graphify",
                    registry_path=self.registry_path,
                    graph_root=self.graph_store,
                ):
                    self.fail("quota refusal must not yield a temporary view")
        preflight.assert_called_once()
        run.assert_not_called()
        self.assertFalse(temp_parent.exists())

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("du"), "allocated-byte comparison needs Linux du")
    def test_allocated_byte_accounting_matches_du_within_one_megabyte(self):
        api = self.api()
        sample = self.base / "allocated fixture"
        (sample / "nested").mkdir(parents=True)
        (sample / "nested" / "payload.bin").write_bytes(os.urandom(32 * 1024))
        os.link(sample / "nested" / "payload.bin", sample / "hardlink.bin")
        measured = api._allocated_bytes(sample)
        reported = int(subprocess.run(["du", "-sB1", str(sample)], capture_output=True, text=True, check=True).stdout.split()[0])
        self.assertLessEqual(abs(measured - reported), 1024 * 1024)


if __name__ == "__main__":
    unittest.main()

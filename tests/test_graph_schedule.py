import plistlib
import os
import stat
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import graph_schedule


class GraphScheduleTests(unittest.TestCase):
    def _aec_script(self, home):
        script = home / "aec" / "scripts" / "aec"
        script.parent.mkdir(parents=True)
        script.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
        return script

    @staticmethod
    def _ok(stdout=""):
        return SimpleNamespace(returncode=0, stdout=stdout, stderr="")

    def test_status_is_read_only_and_disabled_by_default(self):
        with tempfile.TemporaryDirectory(prefix="aec-scheduler-") as temp:
            home = Path(temp) / "user"
            home.mkdir()
            calls = []

            def runner(args, **kwargs):
                calls.append(args)
                return self._ok()

            result = graph_schedule.schedule_status(home=home, system="Linux", runner=runner)

            self.assertEqual(result["status"], "NOT_INSTALLED")
            self.assertEqual(calls, [])
            self.assertEqual(list(home.iterdir()), [])

    def test_atomic_scheduler_file_does_not_require_fchmod(self):
        with tempfile.TemporaryDirectory(prefix="aec-scheduler-file-mode-") as temp:
            home = Path(temp).resolve()
            path = home / ".config" / "systemd" / "user" / graph_schedule.LINUX_SERVICE
            with patch.object(graph_schedule.os, "fchmod", side_effect=AttributeError, create=True):
                graph_schedule._atomic_user_file(path, graph_schedule.MANAGED_MARKER + "\n", home)

            self.assertEqual(path.read_text(encoding="utf-8"), graph_schedule.MANAGED_MARKER + "\n")
            if os.name != "nt":
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_linux_install_status_and_remove_are_user_scoped_and_owned(self):
        with tempfile.TemporaryDirectory(prefix="aec-scheduler-linux-") as temp:
            home = Path(temp) / "user"
            home.mkdir()
            aec = self._aec_script(Path(temp))
            project = Path(temp) / "project"
            project.mkdir()
            sentinel = project / "README.md"
            sentinel.write_text("user project content\n", encoding="utf-8")
            graph_home = Path(temp) / "external graphs"
            calls = []

            def runner(args, **kwargs):
                calls.append(args)
                if args[-2:] == ["is-enabled", "aec-graph-sync.timer"]:
                    return self._ok("enabled\n")
                if args[-2:] == ["is-active", "aec-graph-sync.timer"]:
                    return self._ok("active\n")
                return self._ok()

            result = graph_schedule.install_schedule(
                6, home=home, system="Linux", aec_executable=aec,
                graph_home=graph_home, runner=runner,
            )
            service, timer = graph_schedule._paths(home, "Linux")
            service_text = service.read_text(encoding="utf-8")
            timer_text = timer.read_text(encoding="utf-8")

            self.assertEqual(result["status"], "INSTALLED")
            self.assertIn(
                graph_schedule._systemd_quote("AEC_GRAPH_HOME=" + str(graph_home.resolve(strict=False))),
                service_text,
            )
            self.assertIn(graph_schedule._systemd_quote(str(aec.resolve(strict=False))), service_text)
            self.assertIn("OnUnitActiveSec=PT6H", timer_text)
            self.assertTrue(result["state"]["active"])
            self.assertTrue(all(path.parent.is_relative_to(home) for path in (service, timer)))
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "user project content\n")
            self.assertEqual([path.name for path in project.iterdir()], ["README.md"])
            self.assertEqual(graph_schedule.remove_schedule(home=home, system="Linux", runner=runner)["status"], "REMOVED")
            self.assertFalse(service.exists())
            self.assertFalse(timer.exists())
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "user project content\n")
            self.assertIn(["systemctl", "--user", "enable", "--now", "aec-graph-sync.timer"], calls)

    def test_install_refuses_unmanaged_file_without_partial_overwrite(self):
        with tempfile.TemporaryDirectory(prefix="aec-scheduler-conflict-") as temp:
            base = Path(temp)
            home = base / "user"
            aec = self._aec_script(base)
            service, timer = graph_schedule._paths(home, "Linux")
            service.parent.mkdir(parents=True)
            service.write_text("user-owned service\n", encoding="utf-8")

            with self.assertRaises(graph_schedule.GraphScheduleError):
                graph_schedule.install_schedule(
                    4, home=home, system="Linux", aec_executable=aec,
                    graph_home=base / "graphs", runner=lambda *a, **k: self._ok(),
                )

            self.assertEqual(service.read_text(encoding="utf-8"), "user-owned service\n")
            self.assertFalse(timer.exists())

    def test_mac_plist_is_valid_and_contains_explicit_user_schedule(self):
        with tempfile.TemporaryDirectory(prefix="aec-scheduler-mac-") as temp:
            base = Path(temp)
            home = base / "user"
            home.mkdir()
            aec = self._aec_script(base)
            calls = []

            def runner(args, **kwargs):
                calls.append(args)
                return self._ok()

            result = graph_schedule.install_schedule(
                2, home=home, system="Darwin", aec_executable=aec,
                graph_home=base / "graphs", runner=runner,
            )
            path = graph_schedule._paths(home, "Darwin")[0]
            data = plistlib.loads(path.read_bytes())

            self.assertEqual(result["status"], "INSTALLED")
            self.assertEqual(data["Label"], graph_schedule.MAC_LABEL)
            self.assertEqual(data["StartInterval"], 7200)
            self.assertEqual(data["AECManagedBy"], graph_schedule.MANAGED_MARKER)
            self.assertTrue(any(call[:2] == ["launchctl", "bootstrap"] for call in calls))
            self.assertEqual(graph_schedule.remove_schedule(
                home=home, system="Darwin", runner=runner,
            )["status"], "REMOVED")
            self.assertFalse(path.exists())

    def test_windows_install_and_remove_verify_exact_aec_action(self):
        with tempfile.TemporaryDirectory(prefix="aec-scheduler-windows-") as temp:
            base = Path(temp)
            home = base / "user"
            home.mkdir()
            aec = self._aec_script(base)
            installed = False
            graph_home = base / "graphs"
            resolved_aec = aec.resolve(strict=False)
            resolved_graph_home = graph_home.resolve(strict=False)
            expected_args = subprocess.list2cmdline([
                "-B", str(resolved_aec), "graph", "schedule", "run", "--graph-home", str(resolved_graph_home),
                "--aec-schedule-owner", "aec-graph-schedule-v1",
            ])
            action_xml = ("<Task><Actions><Exec><Command>" + escape(sys.executable)
                          + "</Command><Arguments>" + escape(expected_args)
                          + "</Arguments></Exec></Actions></Task>")

            def runner(args, **kwargs):
                nonlocal installed
                if args[:3] == ["schtasks.exe", "/Query", "/TN"]:
                    return self._ok(action_xml) if installed else SimpleNamespace(returncode=1, stdout="", stderr="missing")
                if args[:2] == ["schtasks.exe", "/Create"]:
                    installed = True
                    return self._ok()
                if args[:2] == ["schtasks.exe", "/Delete"]:
                    installed = False
                    return self._ok()
                return self._ok()

            result = graph_schedule.install_schedule(
                3, home=home, system="Windows", aec_executable=aec,
                graph_home=graph_home, runner=runner,
            )
            self.assertEqual(result["status"], "INSTALLED")
            self.assertTrue(installed)
            self.assertEqual(graph_schedule.remove_schedule(
                home=home, system="Windows", aec_executable=aec, runner=runner,
            )["status"], "REMOVED")
            self.assertFalse(installed)

    def test_windows_refuses_a_different_task_action(self):
        with tempfile.TemporaryDirectory(prefix="aec-scheduler-windows-conflict-") as temp:
            base = Path(temp)
            home = base / "user"
            home.mkdir()
            aec = self._aec_script(base)
            other_xml = "<Task><Actions><Exec><Command>python.exe</Command><Arguments>dangerous task</Arguments></Exec></Actions></Task>"
            runner = lambda args, **kwargs: self._ok(other_xml)

            with self.assertRaises(graph_schedule.GraphScheduleError):
                graph_schedule.install_schedule(
                    3, home=home, system="Windows", aec_executable=aec,
                    graph_home=base / "graphs", runner=runner,
                )

    def test_interval_is_bounded_and_bool_is_not_an_integer_interval(self):
        with tempfile.TemporaryDirectory(prefix="aec-scheduler-interval-") as temp:
            base = Path(temp)
            aec = self._aec_script(base)
            for value in (0, 24, True):
                with self.assertRaises(graph_schedule.GraphScheduleError):
                    graph_schedule.install_schedule(
                        value, home=base / "user", system="Linux", aec_executable=aec,
                        graph_home=base / "graphs", runner=lambda *a, **k: self._ok(),
                    )

    def test_scheduled_run_uses_only_the_selected_external_graph_root(self):
        graph_home = Path("/tmp/aec-schedule-external-store").resolve()
        with patch.object(graph_schedule, "sync_registered_graphs", return_value={"status": "READY"}) as sync:
            result, code = graph_schedule.run_registered_sync(graph_home)

        sync.assert_called_once_with(graph_root=graph_home)
        self.assertEqual(result["status"], "READY")
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()

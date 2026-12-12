"""Regression tests for AEC-owned test process cleanup."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
AEC = ROOT / "scripts" / "aec"
sys.path.insert(0, str(ROOT / "scripts"))
from test_runner import TestRunError, _prepare_command, _runtime_directory


def _process_is_running(pid):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        handle = kernel.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
        if not handle:
            error = ctypes.get_last_error()
            if error in {87, 1168}:  # INVALID_PARAMETER / NOT_FOUND
                return False
            raise OSError(error, "OpenProcess failed while checking test child")
        try:
            result = kernel.WaitForSingleObject(handle, 0)
            if result == 0:
                return False  # WAIT_OBJECT_0
            if result == 0x102:
                return True  # WAIT_TIMEOUT
            raise OSError("WaitForSingleObject returned unexpected status: " + str(result))
        finally:
            kernel.CloseHandle(handle)

    result = subprocess.run(
        ["ps", "-o", "stat=", "-p", str(pid)],
        capture_output=True, text=True, timeout=2, check=False,
    )
    state = result.stdout.strip()
    return bool(state and not state.startswith("Z"))


def _assert_process_stopped(test_case, pid, timeout=2):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and _process_is_running(pid):
        time.sleep(0.04)
    test_case.assertFalse(_process_is_running(pid), "AEC left the test-owned child running")


class AECTestRunTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="aec-test-run-")
        self.root = Path(self.temp.name)
        self.state = self.root / "state"
        self.project = self.root / "project"
        self.project.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def run_aec(self, command, timeout=None):
        env = os.environ.copy()
        env["AEC_HOME"] = str(ROOT)
        env["AEC_STATE_HOME"] = str(self.state)
        args = [sys.executable, str(AEC), "test", "run", "--cwd", str(self.project)]
        if timeout is not None:
            args.extend(["--timeout", str(timeout)])
        args.append("--")
        args.extend(command)
        return subprocess.run(args, cwd=self.project, env=env, capture_output=True, text=True, timeout=10)

    def records(self):
        root = self.state / "runtime" / "test-runs"
        return [json.loads(path.read_text()) for path in root.glob("*/session.json")]

    def test_run_records_ownership_and_preserves_test_exit_code_without_logging_arguments(self):
        secret = "private-test-argument-should-not-be-persisted"
        result = self.run_aec([sys.executable, "-c", "pass", secret])

        self.assertEqual(result.returncode, 0, result.stderr)
        rows = self.records()
        self.assertEqual(len(rows), 1)
        record = rows[0]
        self.assertEqual(record["status"], "completed")
        self.assertEqual(record["exit_code"], 0)
        self.assertEqual(record["cleanup"]["status"], "complete")
        self.assertTrue(record["cleanup"]["browser_profile_removed"])
        self.assertEqual(record["resources"]["ownership"], "aec_test_run")
        self.assertIn(record["resources"]["process_scope"], {"posix_process_group", "windows_job_object"})
        serialized = json.dumps(record)
        self.assertNotIn(secret, serialized)
        self.assertNotIn("pass", serialized)

    def test_test_failure_exit_code_is_preserved_after_cleanup(self):
        result = self.run_aec([sys.executable, "-c", "raise SystemExit(7)"])

        self.assertEqual(result.returncode, 7, result.stderr)
        record = self.records()[0]
        self.assertEqual(record["status"], "failed")
        self.assertEqual(record["exit_code"], 7)
        self.assertEqual(record["cleanup"]["status"], "complete")

    def test_timeout_terminates_the_owned_test_process(self):
        result = self.run_aec([sys.executable, "-c", "import time; time.sleep(20)"], timeout=0.15)

        self.assertEqual(result.returncode, 124, result.stderr)
        record = self.records()[0]
        self.assertEqual(record["status"], "timed_out")
        self.assertEqual(record["cleanup"]["status"], "complete")

    def test_leftover_child_is_terminated_when_test_command_exits(self):
        pid_file = self.project / "child.pid"
        child_code = "import time; time.sleep(60)"
        parent_code = (
            "import os,subprocess,sys; "
            "child=subprocess.Popen([sys.executable,'-c',sys.argv[1]]); "
            "open(sys.argv[2],'w').write(str(child.pid))"
        )
        result = self.run_aec([sys.executable, "-c", parent_code, child_code, str(pid_file)])

        self.assertEqual(result.returncode, 0, result.stderr)
        child_pid = int(pid_file.read_text())
        _assert_process_stopped(self, child_pid)

    @unittest.skipIf(os.name == "nt", "POSIX signal cleanup")
    def test_termination_signal_cleans_owned_descendants_before_returning(self):
        pid_file = self.project / "signal-child.pid"
        child_code = "import time; time.sleep(60)"
        parent_code = (
            "import os,subprocess,sys,time; "
            "child=subprocess.Popen([sys.executable,'-c',sys.argv[1]]); "
            "open(sys.argv[2],'w').write(str(child.pid)); time.sleep(60)"
        )
        env = os.environ.copy()
        env["AEC_HOME"] = str(ROOT)
        env["AEC_STATE_HOME"] = str(self.state)
        args = [
            sys.executable, str(AEC), "test", "run", "--cwd", str(self.project), "--",
            sys.executable, "-c", parent_code, child_code, str(pid_file),
        ]
        proc = subprocess.Popen(args, cwd=self.project, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not pid_file.exists() and proc.poll() is None:
            time.sleep(0.04)
        self.assertTrue(pid_file.exists(), "test child did not start")
        child_pid = int(pid_file.read_text())
        proc.send_signal(__import__("signal").SIGTERM)
        stdout, stderr = proc.communicate(timeout=5)
        self.assertEqual(proc.returncode, 143, stderr)
        record = self.records()[0]
        self.assertEqual(record["status"], "interrupted")
        self.assertEqual(record["cleanup"]["status"], "complete")
        _assert_process_stopped(self, child_pid)

    def test_cleanup_does_not_stop_a_sibling_user_process(self):
        unrelated = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            result = self.run_aec([sys.executable, "-c", "pass"])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIsNone(unrelated.poll(), "AEC stopped a process outside its test scope")
        finally:
            if unrelated.poll() is None:
                unrelated.terminate()
                unrelated.wait(timeout=3)

    @unittest.skipIf(os.name == "nt", "POSIX executable fixture")
    def test_direct_chrome_run_uses_and_removes_its_unique_profile(self):
        fake_chrome = self.project / "chromium"
        fake_chrome.write_text(
            "#!" + sys.executable + "\n"
            "import os, subprocess, sys\n"
            "open(os.path.join(os.environ['AEC_TEST_RUN_DIR'], 'args.txt'), 'w').write(' '.join(sys.argv[1:]))\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            "open(os.path.join(os.environ['AEC_TEST_RUN_DIR'], 'child.pid'), 'w').write(str(child.pid))\n"
        )
        fake_chrome.chmod(0o700)
        result = self.run_aec([str(fake_chrome), "about:blank"])

        self.assertEqual(result.returncode, 0, result.stderr)
        record = self.records()[0]
        self.assertTrue(record["resources"]["direct_chrome_isolated"])
        self.assertTrue(record["cleanup"]["browser_profile_removed"])
        args = (Path(record["resources"]["browser_profile"]).parent / "args.txt").read_text()
        self.assertIn("--user-data-dir=" + record["resources"]["browser_profile"], args)

    @unittest.skipIf(os.name == "nt", "symlink permissions vary on Windows")
    def test_runtime_state_refuses_symlink_escape(self):
        state = self.root / "state-link"
        state.mkdir()
        outside = self.root / "outside"
        outside.mkdir()
        (state / "runtime").symlink_to(outside, target_is_directory=True)

        with self.assertRaisesRegex(TestRunError, "symlinked AEC test-run directory"):
            _runtime_directory(state)
        self.assertFalse((outside / "test-runs").exists())

    def test_direct_chrome_gets_a_fresh_profile_and_existing_profile_is_refused(self):
        profile = self.project / "isolated-profile"
        profile.mkdir()
        command, isolated = _prepare_command(["google-chrome", "about:blank"], profile)
        self.assertTrue(isolated)
        self.assertIn("--user-data-dir=" + str(profile.resolve()), command)

        with self.assertRaisesRegex(ValueError, "refusing to run Chrome with a user profile"):
            _prepare_command(["chromium", "--user-data-dir", str(self.root / "user-chrome")], profile)


if __name__ == "__main__":
    unittest.main()

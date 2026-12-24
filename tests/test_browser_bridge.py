"""Focused portability and safety checks for AEC's local browser bridge."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import browser_bridge as bridge


class BrowserBridgePortabilityTests(unittest.TestCase):
    def test_default_profile_paths_follow_each_os_data_location(self):
        with tempfile.TemporaryDirectory(prefix="AEC browser paths ") as tmp:
            root = Path(tmp)
            home = root / "home"
            home.mkdir()
            cases = (
                ("Linux", {"XDG_STATE_HOME": str(root / "xdg-state")},
                 root / "xdg-state/ai-engineering/browser/chrome-profile"),
                ("Darwin", {}, home / "Library/Application Support/AI Engineering/browser/chrome-profile"),
                ("Windows", {"LOCALAPPDATA": str(root / "Local AppData")},
                 root / "Local AppData/AI Engineering/browser/chrome-profile"),
            )
            for system, environ, expected in cases:
                with self.subTest(system=system):
                    self.assertEqual(bridge._profile_path(home, environ, system), expected.resolve())

    def test_profile_override_cannot_overlap_normal_chrome_data_on_any_os(self):
        with tempfile.TemporaryDirectory(prefix="AEC Chrome roots ") as tmp:
            root = Path(tmp)
            home = root / "home"
            home.mkdir()
            cases = (
                ("Linux", {"XDG_CONFIG_HOME": str(home / ".config")},
                 home / ".config/google-chrome/AEC"),
                ("Darwin", {}, home / "Library/Application Support/Google/Chrome/AEC"),
                ("Windows", {"LOCALAPPDATA": str(home / "AppData/Local")},
                 home / "AppData/Local/Google/Chrome/User Data/AEC"),
            )
            for system, environ, profile in cases:
                with self.subTest(system=system), self.assertRaisesRegex(ValueError, "separate"):
                    bridge._profile_path(home, {**environ, "AEC_BROWSER_PROFILE": str(profile)}, system)

    def test_mcp_args_contain_one_idle_timeout(self):
        args = bridge._mcp_args(Path("/tmp/AEC profile"), "10m", None)
        self.assertEqual(args.count("--idleTimeout=10m"), 1)
        self.assertIn(f"--userDataDir={Path('/tmp/AEC profile')}", args)

    def test_windows_launcher_and_absolute_command_paths_are_recognized(self):
        profile = Path("C:/Users/example/Local App Data/AI Engineering/browser/chrome-profile")
        args = bridge._mcp_args(profile, "10m", None)
        command = bridge._client_command("codex", "codex.exe", args, "Windows")
        self.assertEqual(command[-len(args) - 3:], ["cmd", "/c", "npx", *args])
        entry = {"command": r"C:\Windows\System32\cmd.exe", "args": ["/c", "npx", *args]}
        self.assertTrue(bridge._entry_matches(entry, args, "Windows"))
        self.assertTrue(bridge._entry_is_aec_browser(entry, profile))

    def test_posix_clients_keep_direct_npx_launcher(self):
        args = bridge._mcp_args(Path("/tmp/aec-profile"), "10m", None)
        command = bridge._client_command("codex", "/usr/bin/codex", args, "Linux")
        self.assertEqual(command[-len(args) - 1:], ["npx", *args])

    def test_windows_cli_batch_shim_uses_python_shell_escaping(self):
        environment = {"COMSPEC": r"C:\Windows\System32\cmd.exe", "SystemRoot": r"C:\Windows"}
        with patch("browser_bridge.os.name", "nt"), patch.dict(bridge.os.environ, environment), \
             patch("browser_bridge.subprocess.run") as run:
            run.return_value.returncode = 0
            result = bridge._run_client([r"C:\Users\Alex & Sam\AppData\npm\claude.cmd",
                                         "mcp", "add", "aec-browser"])
        self.assertEqual(result, (0, ""))
        self.assertTrue(run.call_args.kwargs["shell"])
        self.assertEqual(run.call_args.kwargs["executable"], environment["COMSPEC"])

    def test_windows_cmd_shell_ignores_relative_comspec(self):
        shell = bridge._windows_command_shell({"COMSPEC": "cmd.exe", "SystemRoot": r"D:\Windows"})
        self.assertEqual(shell, r"D:\Windows\System32\cmd.exe")

    def test_windows_native_cli_remains_shell_free(self):
        with patch("browser_bridge.os.name", "nt"), patch("browser_bridge.subprocess.run") as run:
            run.return_value.returncode = 0
            bridge._run_client([r"C:\Program Files\Codex\codex.exe", "mcp", "add"])
        self.assertFalse(run.call_args.kwargs["shell"])

    def test_profile_marker_is_created_with_private_posix_permissions(self):
        with tempfile.TemporaryDirectory(prefix="AEC browser profile ") as tmp:
            profile = Path(tmp) / "managed"
            bridge._prepare_profile(profile, False)
            marker = profile / ".aec-managed-browser-profile.json"
            self.assertTrue(marker.is_file())
            if sys.platform != "win32":
                self.assertEqual(profile.stat().st_mode & 0o777, 0o700)
                self.assertEqual(marker.stat().st_mode & 0o777, 0o600)

    def test_git_worktree_marker_fallback_still_rejects_profile_path(self):
        with tempfile.TemporaryDirectory(prefix="AEC browser worktree ") as tmp:
            root = Path(tmp)
            marker = root / ".git"
            marker.mkdir()
            (marker / "HEAD").write_text("ref: refs/heads/main\n")
            with patch("browser_bridge.shutil.which", return_value="/usr/bin/git"), \
                 patch("browser_bridge.subprocess.run") as run:
                run.return_value.returncode = 128
                self.assertTrue(bridge._inside_git_worktree(root / "browser-profile"))

    def test_timeout_validation_rejects_shell_or_non_duration_values(self):
        self.assertEqual(bridge._validate_idle_timeout("15m"), "15m")
        for invalid in ("0m", "10 minutes", "1m; echo unsafe", "-2s"):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                bridge._validate_idle_timeout(invalid)

    def test_node_engine_range_matches_pinned_chrome_mcp(self):
        supported = ("v20.19.0", "20.30.1", "v22.12.0", "v22.20.0", "23.0.0", "v24.1.0")
        unsupported = (None, "v18.20.0", "v20.18.1", "v21.7.0", "v22.11.0",
                       "v22.12.0-rc.1", "nightly")
        for version in supported:
            with self.subTest(version=version):
                self.assertTrue(bridge._node_supported(version))
        for version in unsupported:
            with self.subTest(version=version):
                self.assertFalse(bridge._node_supported(version))


if __name__ == "__main__":
    unittest.main()

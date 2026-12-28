import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.workspace_write_guard import handle_workspace_write_guard


PROJECT_ID = "a" * 64


class WorkspaceWriteGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.active_root = patch(
            "scripts.workspace_write_guard._active_registered_root",
            return_value=(self.root, PROJECT_ID),
        )
        self.active_root.start()

    def tearDown(self):
        self.active_root.stop()
        self.temp.cleanup()

    def payload(self, client="codex", event="PreToolUse", tool="mcp__aec_workspace__write_probe", tool_input=None):
        return {
            "hook_event_name": event,
            "tool_name": tool,
            "cwd": str(self.root),
            "tool_input": {"root_id": PROJECT_ID} if tool_input is None else tool_input,
        }

    def test_codex_valid_call_abstains_to_native_approval_flow(self):
        result = handle_workspace_write_guard("codex", self.payload())
        self.assertIsNone(result)

    def test_claude_valid_call_requests_native_confirmation(self):
        result = handle_workspace_write_guard("claude", self.payload("claude"))
        self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "ask")
        self.assertNotEqual(result["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_mismatched_root_is_denied(self):
        result = handle_workspace_write_guard(
            "codex", self.payload(tool_input={"root_id": "b" * 64}),
        )
        self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_relative_path_escape_and_absolute_path_are_denied(self):
        base = {"root_id": PROJECT_ID, "content": "safe", "expected_sha256": None}
        for relative in ("../outside.txt", "/tmp/outside.txt", "src/../outside.txt", "src\\outside.txt"):
            with self.subTest(relative=relative):
                result = handle_workspace_write_guard("codex", self.payload(
                    tool="mcp__aec_workspace__write_file",
                    tool_input={**base, "relative_path": relative},
                ))
                self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_existing_file_requires_expected_hash(self):
        (self.root / "keep.txt").write_text("current")
        result = handle_workspace_write_guard("codex", self.payload(
            tool="mcp__aec_workspace__write_file",
            tool_input={"root_id": PROJECT_ID, "relative_path": "keep.txt",
                        "content": "next", "expected_sha256": None},
        ))
        self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_symlink_path_component_is_denied(self):
        with tempfile.TemporaryDirectory() as outside_tmp:
            outside = Path(outside_tmp)
            (self.root / "linked").symlink_to(outside, target_is_directory=True)
            result = handle_workspace_write_guard("codex", self.payload(
                tool="mcp__aec_workspace__write_file",
                tool_input={"root_id": PROJECT_ID, "relative_path": "linked/file.txt",
                            "content": "next", "expected_sha256": None},
            ))
            self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_unknown_tool_is_ignored(self):
        result = handle_workspace_write_guard("codex", self.payload(tool="mcp__other__write_file"))
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()

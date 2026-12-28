import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.chat_integrations import (
    _is_owned, _is_token_usage_owned, _owned_entry, hook_command,
    install_client_hooks, install_token_usage_hook, remove_client_hooks,
    remove_token_usage_hook, token_usage_hook_command, token_usage_hook_configured,
    _is_workspace_write_owned, install_workspace_write_hooks,
    remove_workspace_write_hooks, workspace_write_hook_command,
    workspace_write_hooks_configured,
)


class IntegrationTests(unittest.TestCase):
    def test_codex_usage_hook_installs_idempotently_and_removes_only_its_hook(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = Path("/opt/AEC Root")
            target = home / ".codex" / "hooks.json"
            target.parent.mkdir(parents=True)
            original = {"other": {"kept": True}, "hooks": {"Stop": [{"matcher": "user", "hooks": [
                {"type": "command", "command": "user-stop"}
            ]}]}}
            target.write_text(json.dumps(original))

            first = install_token_usage_hook(home, root)
            saved = json.loads(target.read_text())
            self.assertEqual(first.status, "INSTALLED")
            self.assertEqual(saved["other"], original["other"])
            self.assertEqual(saved["hooks"]["Stop"][0], original["hooks"]["Stop"][0])
            aec_entry = saved["hooks"]["Stop"][1]
            command = aec_entry["hooks"][0]
            self.assertEqual(command["timeout"], 3)
            self.assertTrue(_is_token_usage_owned(command, root, windows=False))
            self.assertTrue(_is_token_usage_owned(command, root, windows=True))
            self.assertTrue(token_usage_hook_configured(home, root)[0])

            before = target.read_bytes()
            second = install_token_usage_hook(home, root)
            self.assertEqual(second.status, "UNCHANGED")
            self.assertEqual(before, target.read_bytes())

            removed = remove_token_usage_hook(home, root)
            self.assertEqual(removed.status, "REMOVED")
            final = json.loads(target.read_text())
            self.assertEqual(final["other"], original["other"])
            self.assertEqual(final["hooks"]["Stop"], original["hooks"]["Stop"])
            self.assertFalse(token_usage_hook_configured(home, root)[0])

    def test_usage_hook_ownership_requires_exact_command(self):
        root = Path("/opt/AEC Root")
        command = token_usage_hook_command(Path("/usr/bin/python3"), root / "scripts" / "aec", windows=False)
        self.assertTrue(_is_token_usage_owned(command, root, windows=False))
        self.assertFalse(_is_token_usage_owned(command + " --extra", root, windows=False))

    def test_install_merges_existing_settings_idempotently_and_removes_only_aec(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            settings = home / '.claude' / 'settings.json'
            settings.parent.mkdir()
            original = {'permissions': {'allow': ['Read']}, 'hooks': {'UserPromptSubmit': [{'matcher': '', 'hooks': [{'type': 'command', 'command': 'user-hook'}]}]}}
            settings.write_text(json.dumps(original))
            first = install_client_hooks('claude', home, Path('/opt/aec'))
            installed = json.loads(settings.read_text())
            self.assertEqual(installed['permissions'], original['permissions'])
            self.assertEqual(installed['hooks']['UserPromptSubmit'][0], original['hooks']['UserPromptSubmit'][0])
            self.assertEqual(first.status, 'INSTALLED')
            before = settings.read_bytes()
            second = install_client_hooks('claude', home, Path('/opt/aec'))
            self.assertEqual(second.status, 'UNCHANGED')
            self.assertEqual(settings.read_bytes(), before)
            remove_client_hooks('claude', home, Path('/opt/aec'))
            removed = json.loads(settings.read_text())
            self.assertEqual(removed['permissions'], original['permissions'])
            self.assertEqual(removed['hooks']['UserPromptSubmit'], original['hooks']['UserPromptSubmit'])

    def test_malformed_config_refuses_without_mutation_and_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            target = home / '.codex' / 'hooks.json'
            target.parent.mkdir()
            target.write_text('{invalid')
            before = target.read_bytes()
            with self.assertRaises(ValueError):
                install_client_hooks('codex', home, Path('/opt/aec'))
            self.assertEqual(target.read_bytes(), before)
            target.unlink()
            result = install_client_hooks('codex', home, Path('/opt/aec'), dry_run=True)
            self.assertEqual(result.status, 'DRY_RUN')
            self.assertFalse(target.exists())

    def test_command_is_fixed_and_uses_client_argument_not_hook_input(self):
        command = hook_command('claude', Path('/usr/bin/python3'), Path('/opt/AEC Root/scripts/aec'))
        self.assertIn('memory hook claude', command)
        self.assertNotIn('transcript_path', command)

    def test_macos_posix_hook_command_round_trips_paths_with_spaces(self):
        python = Path('/opt/homebrew/bin/python3')
        script = Path('/Users/Example User/Library/Application Support/AEC Portable Test/scripts/aec')
        command = hook_command('codex', python, script, windows=False)

        self.assertEqual(shlex.split(command), [str(python), str(script), 'memory', 'hook', 'codex'])
        self.assertTrue(_is_owned(command, 'codex', script.parent.parent, windows=False))

    def test_owned_hook_command_requires_exact_token_sequence(self):
        root = Path('/opt/aec')
        exact = hook_command('codex', Path('/usr/bin/python3'), root / 'scripts' / 'aec')
        self.assertTrue(_is_owned(exact, 'codex', root))
        self.assertFalse(_is_owned(exact + ' --extra', 'codex', root))
        self.assertFalse(_is_owned('echo ' + exact, 'codex', root))

    def test_remove_preserves_a_user_command_that_only_contains_an_aec_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            target = home / '.codex' / 'hooks.json'
            target.parent.mkdir(parents=True)
            exact = hook_command('codex', Path('/usr/bin/python3'), Path('/opt/aec/scripts/aec'))
            extended = exact + ' --user-flag'
            target.write_text(json.dumps({'hooks': {'PreCompact': [{'matcher': '', 'hooks': [
                {'type': 'command', 'command': extended}
            ]}]}}))
            remove_client_hooks('codex', home, Path('/opt/aec'))
            saved = json.loads(target.read_text())
            self.assertEqual(saved['hooks']['PreCompact'][0]['hooks'][0]['command'], extended)

    def test_codex_session_end_uses_three_second_timeout(self):
        self.assertEqual(_owned_entry('SessionEnd', 'codex', 'cmd')['hooks'][0]['timeout'], 3)
        self.assertEqual(_owned_entry('PreCompact', 'codex', 'cmd')['hooks'][0]['timeout'], 5)

    def test_codex_hook_config_uses_supported_events_and_preserves_unknown_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            target = home / '.codex' / 'hooks.json'
            target.parent.mkdir()
            target.write_text(json.dumps({'custom': True, 'hooks': {'SessionStart': [{'matcher': 'startup', 'hooks': [{'type': 'command', 'command': 'custom'}]}]}}))
            install_client_hooks('codex', home, Path('/opt/aec'))
            result = json.loads(target.read_text())
            self.assertTrue(result['custom'])
            self.assertIn('PreCompact', result['hooks'])
            self.assertEqual(result['hooks']['SessionStart'][0]['matcher'], 'startup')
            compact = next(entry for entry in result['hooks']['SessionStart'] if entry.get('matcher') == '^compact$')
            self.assertTrue(all(hook.get('additionalContextLimit') == 2500 for hook in compact['hooks']))
            startup = next(entry for entry in result['hooks']['SessionStart']
                           if entry.get('matcher') == '^(startup|resume|clear|fork)$')
            self.assertTrue(startup['hooks'][0]['async'])
            post_tool = next(entry for entry in result['hooks']['PostToolUse']
                             if entry.get('matcher') == '^Bash$')
            self.assertTrue(post_tool['hooks'][0]['async'])
            self.assertNotIn('additionalContextLimit', post_tool['hooks'][0])

    def test_codex_hooks_include_a_windows_command_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = Path('/opt/AEC Root')
            install_client_hooks('codex', home, root)
            config = json.loads((home / '.codex' / 'hooks.json').read_text())
            hook = config['hooks']['PreCompact'][0]['hooks'][0]
            args = [sys.executable, str(root / 'scripts' / 'aec'), 'memory', 'hook', 'codex']
            self.assertEqual(hook['command'], shlex.join(args))
            self.assertEqual(hook['commandWindows'], subprocess.list2cmdline(args))
            self.assertTrue(_is_owned(hook, 'codex', root, windows=True))
            modified = dict(hook, commandWindows=hook['commandWindows'] + ' --extra')
            self.assertFalse(_is_owned(modified, 'codex', root, windows=True))

    def test_claude_hooks_use_direct_exec_arguments_and_are_removable(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = Path('/opt/AEC Root')
            install_client_hooks('claude', home, root)
            target = home / '.claude' / 'settings.json'
            config = json.loads(target.read_text())
            hook = config['hooks']['PreCompact'][0]['hooks'][0]
            self.assertEqual(hook['command'], sys.executable)
            self.assertEqual(hook['args'], [str(root / 'scripts' / 'aec'), 'memory', 'hook', 'claude'])
            self.assertTrue(_is_owned(hook, 'claude', root))
            hook['args'] = hook['args'] + ['unexpected']
            self.assertFalse(_is_owned(hook, 'claude', root))
            remove_client_hooks('claude', home, root)
            saved = json.loads(target.read_text())
            self.assertNotIn('PreCompact', saved.get('hooks', {}))

    def test_workspace_write_permission_hooks_are_scoped_idempotent_and_removable(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = Path('/opt/AEC Root')
            codex_path = home / '.codex' / 'hooks.json'
            codex_path.parent.mkdir(parents=True)
            original = {'other': {'kept': True}, 'hooks': {'PreToolUse': [{
                'matcher': '^Bash$', 'hooks': [{'type': 'command', 'command': 'user-guard'}]
            }]}}
            codex_path.write_text(json.dumps(original))

            installed = install_workspace_write_hooks('codex', home, root)
            saved = json.loads(codex_path.read_text())
            self.assertEqual(installed.status, 'INSTALLED')
            self.assertEqual(saved['other'], original['other'])
            self.assertEqual(saved['hooks']['PreToolUse'][0], original['hooks']['PreToolUse'][0])
            self.assertEqual(saved['hooks']['PreToolUse'][1]['matcher'],
                             r'^mcp__aec_workspace__(write_probe|write_file)$')
            self.assertEqual(saved['hooks']['PermissionRequest'][0]['matcher'],
                             r'^mcp__aec_workspace__(write_probe|write_file)$')
            command = saved['hooks']['PreToolUse'][1]['hooks'][0]
            self.assertTrue(_is_workspace_write_owned(command, 'codex', root, windows=False))
            self.assertTrue(_is_workspace_write_owned(command, 'codex', root, windows=True))
            self.assertTrue(workspace_write_hooks_configured('codex', home, root)[0])
            before = codex_path.read_bytes()
            self.assertEqual(install_workspace_write_hooks('codex', home, root).status, 'UNCHANGED')
            self.assertEqual(codex_path.read_bytes(), before)
            self.assertEqual(remove_workspace_write_hooks('codex', home, root).status, 'REMOVED')
            removed = json.loads(codex_path.read_text())
            self.assertEqual(removed['other'], original['other'])
            self.assertEqual(removed['hooks']['PreToolUse'], original['hooks']['PreToolUse'])
            self.assertNotIn('PermissionRequest', removed['hooks'])

    def test_claude_workspace_write_hook_asks_without_auto_approving(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = Path('/opt/AEC Root')
            install_workspace_write_hooks('claude', home, root)
            config = json.loads((home / '.claude' / 'settings.json').read_text())
            entries = config['hooks']['PreToolUse']
            entry = next(item for item in entries if item.get('matcher') ==
                         r'^mcp__aec_workspace__(write_probe|write_file)$')
            hook = entry['hooks'][0]
            self.assertEqual(hook['command'], sys.executable)
            self.assertEqual(hook['args'], [str(root / 'scripts' / 'aec'),
                                            'workspace', 'write', 'hook', 'claude'])
            self.assertTrue(_is_workspace_write_owned(hook, 'claude', root))
            self.assertTrue(workspace_write_hooks_configured('claude', home, root)[0])
            remove_workspace_write_hooks('claude', home, root)
            self.assertFalse(workspace_write_hooks_configured('claude', home, root)[0])


if __name__ == '__main__':
    unittest.main()

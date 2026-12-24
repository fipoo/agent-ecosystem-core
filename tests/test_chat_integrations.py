import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.chat_integrations import _is_owned, _owned_entry, hook_command, install_client_hooks, remove_client_hooks


class IntegrationTests(unittest.TestCase):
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
        script = Path('/Users/Mac User/Library/Application Support/AEC Portable Test/scripts/aec')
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


if __name__ == '__main__':
    unittest.main()

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.chat_hooks import handle_hook
from scripts.chat_import import import_batch
from scripts.chat_integrations import install_client_hooks
from scripts.chat_memory import MemoryStore


AEC = Path(__file__).resolve().parents[1] / 'scripts' / 'aec'


def codex_jsonl(session_id, cwd, text):
    return (json.dumps({'type': 'session_meta', 'payload': {'id': session_id, 'cwd': cwd}}) + '\n' +
            json.dumps({'type': 'response_item', 'payload': {'type': 'message', 'role': 'user', 'id': 'u1', 'content': [{'type': 'input_text', 'text': text}]}}) + '\n').encode()


class ChatMemoryE2ETests(unittest.TestCase):
    def test_top_level_aec_setup_registers_both_clients_in_an_isolated_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = home / '.config' / 'ai-engineering'
            root.mkdir(parents=True)
            source = AEC.parents[1]
            for name in ('core', 'skills', 'templates', 'adapters', 'integrations', 'schemas', 'scripts', 'reports', 'defaults'):
                if (source / name).is_dir():
                    shutil.copytree(source / name, root / name, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            for name in ('README.md', 'VERSION', 'manifest.json', 'config.toml'):
                if (source / name).is_file():
                    shutil.copy2(source / name, root / name)
            (root / 'VERSION').write_text('1.0.0\n')
            (root / 'config.toml').write_text('[aec]\n')
            claude_settings = home / '.claude' / 'settings.json'
            claude_settings.parent.mkdir()
            claude_settings.write_text(json.dumps({'autoCompact': True, 'hooks': {'UserPromptSubmit': [{'hooks': [{'type': 'command', 'command': 'my-hook'}]}]}}))
            env = dict(os.environ, HOME=str(home), AEC_HOME=str(root), AEC_STATE_HOME=str(home / 'aec-state'), CODEX_HOME=str(home / '.codex'),
                       CLAUDE_CONFIG_DIR=str(home / '.claude'), AEC_MEMORY_HOME=str(home / 'local-memory'))
            result = subprocess.run([sys.executable, str(AEC), 'setup'], cwd=home, env=env,
                                    capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            codex_hooks = json.loads((home / '.codex' / 'hooks.json').read_text())
            claude_result = json.loads(claude_settings.read_text())
            self.assertIn('PreCompact', codex_hooks['hooks'])
            self.assertIn('SessionStart', claude_result['hooks'])
            self.assertIn('PostToolUse', codex_hooks['hooks'])
            self.assertIn('PostToolUse', claude_result['hooks'])
            self.assertTrue(next(entry for entry in codex_hooks['hooks']['SessionStart']
                                 if entry.get('matcher') == '^(startup|resume|clear|fork)$')['hooks'][0]['async'])
            self.assertTrue(next(entry for entry in claude_result['hooks']['PostToolUse']
                                 if entry.get('matcher') == 'Bash')['hooks'][0]['async'])
            self.assertTrue(claude_result['autoCompact'])
            self.assertEqual(claude_result['hooks']['UserPromptSubmit'][0]['hooks'][0]['command'], 'my-hook')
            self.assertIn('chat_memory', json.loads(result.stdout))

    def test_both_clients_import_capture_recall_and_delete_without_network_or_compaction_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            codex = base / 'codex'
            claude = base / 'claude'
            codex_file = codex / 'sessions' / 'old.jsonl'
            codex_file.parent.mkdir(parents=True)
            codex_file.write_bytes(codex_jsonl('old', '/repo', 'Never push from AEC.'))
            claude_file = claude / 'projects' / 'repo' / 'old.jsonl'
            claude_file.parent.mkdir(parents=True)
            claude_file.write_text(json.dumps({'type': 'user', 'sessionId': 'claude-old', 'cwd': '/repo', 'uuid': 'u2', 'timestamp': '2026-01-01', 'message': {'content': 'Keep AEC memory local.'}}) + '\n')
            codex_config = codex / 'hooks.json'
            codex_config.parent.mkdir(parents=True, exist_ok=True)
            codex_config.write_text(json.dumps({'hooks': {'UserPromptSubmit': [{'hooks': [{'type': 'command', 'command': 'user-hook'}]}]}}))
            codex_compaction = codex / 'config.toml'
            codex_compaction.write_text('auto_compact = true\n')
            claude_settings = claude / 'settings.json'
            claude_settings.parent.mkdir(parents=True, exist_ok=True)
            claude_settings.write_text(json.dumps({'autoCompact': True, 'permissions': {'allow': ['Read']}}))
            before_codex_compaction = codex_compaction.read_bytes()
            before_claude_compaction = json.loads(claude_settings.read_text())['autoCompact']
            install_client_hooks('codex', base, base / 'aec')
            install_client_hooks('claude', base, base / 'aec')
            self.assertEqual(codex_compaction.read_bytes(), before_codex_compaction)
            self.assertEqual(json.loads(claude_settings.read_text())['autoCompact'], before_claude_compaction)
            store = MemoryStore(base / 'memory')
            self.addCleanup(store.close)
            env = {'CODEX_HOME': str(codex), 'CLAUDE_CONFIG_DIR': str(claude)}
            with patch('socket.socket', side_effect=AssertionError('network must remain unused')):
                import_batch(store, 'codex', {'codex': codex}, None, 10)
                import_batch(store, 'claude', {'claude': claude}, None, 10)
                codex_prompt = handle_hook('codex', {'hook_event_name': 'UserPromptSubmit', 'session_id': 'active', 'prompt': 'please never push from AEC', 'cwd': '/repo'}, store)
                self.assertIn('Never push from AEC', codex_prompt.context)
                handle_hook('codex', {'hook_event_name': 'UserPromptSubmit', 'session_id': 'active', 'prompt': 'never push from AEC', 'cwd': '/repo'}, store)
                restored = handle_hook('codex', {'hook_event_name': 'SessionStart', 'session_id': 'active', 'source': 'compact', 'cwd': '/repo'}, store)
                self.assertIn('Never push from AEC', restored.context)
                self.assertEqual(len(store.search('AEC memory local', '/repo')), 1)
                live_path = claude / 'projects' / 'repo' / 'live.jsonl'
                live_path.write_text(json.dumps({'type': 'user', 'sessionId': 'claude-live', 'cwd': '/repo', 'uuid': 'live-u1', 'timestamp': '2026-01-02', 'message': {'content': 'Keep archive local after compaction.'}}) + '\n')
                envpatch = patch.dict('os.environ', env)
                envpatch.start()
                try:
                    captured = handle_hook('claude', {'hook_event_name': 'PreCompact', 'session_id': 'claude-live', 'cwd': '/repo', 'transcript_path': str(live_path)}, store)
                finally:
                    envpatch.stop()
                self.assertTrue(captured.ok)
            self.assertEqual(store._read_compact_messages(store._session_dir('claude', 'claude-live'))[0]['text'],
                             'Keep archive local after compaction.')
            self.assertEqual(store.delete_session('codex', 'old'), 1)
            self.assertEqual(store.search('Never push from AEC', '/repo'), [])


if __name__ == '__main__':
    unittest.main()

import errno
import gzip
import json
import os
import platform
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


AEC = Path(__file__).resolve().parents[1] / 'scripts' / 'aec'
sys.path.insert(0, str(AEC.parent))
from chat_memory_cli import _hook_operation, _start_background_import
from chat_memory import MemoryStore, _write_json


class MemoryCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.memory = self.root / 'memory'
        self.codex = self.root / 'codex'
        self.claude = self.root / 'claude'
        self.env = dict(os.environ, HOME=str(self.root), AEC_MEMORY_HOME=str(self.memory),
                        CODEX_HOME=str(self.codex), CLAUDE_CONFIG_DIR=str(self.claude))

    def tearDown(self):
        self.tmp.cleanup()

    def run_aec(self, *args, input_text=None):
        return subprocess.run([sys.executable, str(AEC), *args], cwd=self.root, env=self.env,
                              input=input_text, capture_output=True, text=True, timeout=15)

    def test_backup_restore_round_trip_is_portable_and_preserves_existing_data(self):
        store = MemoryStore(self.memory)
        raw = (json.dumps({'type': 'session_meta', 'payload': {'id': 'portable-session', 'cwd': str(self.root)}}) + '\n' +
               json.dumps({'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                       'content': [{'type': 'input_text', 'text': 'Keep this portable conversation.'}]}}) + '\n').encode()
        store.archive_transcript('codex', 'portable-session', str(self.root), raw, 'local-session.jsonl')
        store.add_request_point('codex', 'portable-session', 'u1',
                                'Memory restoration keeps graph retrieval bounded.', '2026-12-19T00:00:00Z',
                                str(self.root), 'project', source_text='Memory restoration keeps graph retrieval bounded.')
        store.close()
        (self.memory / 'format.json').chmod(0o640)
        original_files = {path.relative_to(self.memory).as_posix(): path.read_bytes()
                          for path in self.memory.rglob('*') if path.is_file() and '.locks' not in path.parts}

        backup = self.root / 'portable memory backup.aecmem'
        created = self.run_aec('memory', 'backup', str(backup))
        self.assertEqual(created.returncode, 0, created.stderr)
        self.assertTrue(backup.is_file())
        if os.name != 'nt':
            self.assertEqual(backup.stat().st_mode & 0o077, 0)

        restored_root = self.root / 'restored memory 東京'
        relocated_project = self.root / 'relocated project'
        relocated_project.mkdir()
        restored = self.run_aec('memory', 'restore', str(backup), str(restored_root),
                                '--map-project-root', f'{self.root}={relocated_project}')
        self.assertEqual(restored.returncode, 0, restored.stderr)
        report = json.loads(restored.stdout)
        self.assertEqual(report['status'], 'RESTORED')
        self.assertEqual(Path(report['memory_root']), restored_root)
        if os.name != 'nt':
            self.assertEqual((restored_root / 'format.json').stat().st_mode & 0o777, 0o600)
        restored_store = MemoryStore(restored_root)
        hits = restored_store.search_relevant('memory restoration graph bounded', str(relocated_project), max_results=5)
        self.assertEqual([hit.text for hit in hits], ['Memory restoration keeps graph retrieval bounded.'])
        self.assertEqual(restored_store.search_relevant('memory restoration graph bounded', str(self.root)), [])
        restored_store.close()
        self.assertEqual(original_files, {path.relative_to(self.memory).as_posix(): path.read_bytes()
                                          for path in self.memory.rglob('*')
                                          if path.is_file() and '.locks' not in path.parts})

        occupied = self.root / 'occupied restore target'
        occupied.mkdir()
        sentinel = occupied / 'keep.txt'
        sentinel.write_text('preserve existing data', encoding='utf-8')
        refused = self.run_aec('memory', 'restore', str(backup), str(occupied))
        self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(sentinel.read_text(encoding='utf-8'), 'preserve existing data')

    def test_restore_rejects_corrupt_archive_without_creating_destination(self):
        archive = self.root / 'corrupt backup.aecmem'
        archive.write_bytes(b'not a memory backup')
        destination = self.root / 'must remain absent'

        result = self.run_aec('memory', 'restore', str(archive), str(destination))

        self.assertNotEqual(result.returncode, 0)
        self.assertIn('invalid or corrupted AEC memory backup', result.stderr)
        self.assertFalse(destination.exists())

    def test_backup_refuses_to_overwrite_an_existing_destination(self):
        destination = self.root / 'existing backup.aecmem'
        destination.write_bytes(b'preserve this backup')

        result = self.run_aec('memory', 'backup', str(destination))

        self.assertNotEqual(result.returncode, 0)
        self.assertIn('backup destination already exists', result.stderr)
        self.assertEqual(destination.read_bytes(), b'preserve this backup')

    def test_backup_and_restore_refuse_symlink_destinations(self):
        store = MemoryStore(self.memory)
        store.close()
        backup_link = self.root / 'backup-link.aecmem'
        backup_target = self.root / 'backup-target.aecmem'
        restore_link = self.root / 'restore-link'
        restore_target = self.root / 'restore-target'
        try:
            backup_link.symlink_to(backup_target)
            restore_link.symlink_to(restore_target)
        except (NotImplementedError, OSError):
            self.skipTest('symlink creation is unavailable on this platform')

        backup = self.root / 'valid backup.aecmem'
        made = self.run_aec('memory', 'backup', str(backup))
        self.assertEqual(made.returncode, 0, made.stderr)
        backup_result = self.run_aec('memory', 'backup', str(backup_link))
        self.assertNotEqual(backup_result.returncode, 0)
        self.assertTrue(backup_link.is_symlink())
        self.assertFalse(backup_target.exists())

        restore_result = self.run_aec('memory', 'restore', str(backup), str(restore_link))
        self.assertNotEqual(restore_result.returncode, 0)
        self.assertTrue(restore_link.is_symlink())
        self.assertFalse(restore_target.exists())

    def test_setup_status_search_show_export_and_confirmed_delete(self):
        result = self.run_aec('memory', 'setup')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.codex / 'hooks.json').is_file())
        self.assertTrue((self.claude / 'settings.json').is_file())
        source = self.codex / 'sessions' / 's.jsonl'
        source.parent.mkdir(parents=True)
        source.write_text(json.dumps({'type': 'session_meta', 'payload': {'id': 's', 'cwd': str(self.root)}}) + '\n' +
                          json.dumps({'type': 'response_item', 'payload': {'type': 'message', 'role': 'user', 'content': [{'type': 'input_text', 'text': 'Keep AEC local.'}]}}) + '\n')
        imported = self.run_aec('memory', 'import', '--resume')
        self.assertEqual(imported.returncode, 0, imported.stderr)
        self.assertTrue((self.memory / 'format.json').is_file())
        self.assertFalse((self.memory / 'memory.sqlite3').exists())
        self.assertTrue(list((self.memory / 'sessions').rglob('chat.jsonl.gz')))
        self.assertTrue(list((self.memory / 'sessions').rglob('report.json.gz')))
        self.assertFalse(list((self.memory / 'sessions').rglob('*.transcript.gz')))
        found = self.run_aec('memory', 'search', 'AEC local', '--json')
        self.assertEqual(found.returncode, 0, found.stderr)
        hit = json.loads(found.stdout)['results'][0]
        shown = self.run_aec('memory', 'show', hit['memory_id'], '--json')
        self.assertEqual(json.loads(shown.stdout)['source']['text'], 'Keep AEC local.')
        destination = self.root / 'export.jsonl'
        exported = self.run_aec('memory', 'export', 'codex:s', str(destination))
        self.assertEqual(exported.returncode, 0, exported.stderr)
        self.assertTrue(destination.exists())
        refused = self.run_aec('memory', 'delete', '--session', 'codex:s')
        self.assertNotEqual(refused.returncode, 0)
        deleted = self.run_aec('memory', 'delete', '--session', 'codex:s', '--confirm')
        self.assertEqual(deleted.returncode, 0, deleted.stderr)
        status = self.run_aec('memory', 'status', '--json')
        status_report = json.loads(status.stdout)
        self.assertEqual(status_report['enabled'], True)
        self.assertEqual(status_report['storage_format'], 'jsonl+compact-gzip')
        self.assertGreater(status_report['total_bytes'], 0)

    def test_compact_requires_confirmation_and_migrates_only_after_dry_run(self):
        raw = (json.dumps({'type': 'session_meta', 'payload': {'id': 'old', 'cwd': str(self.root)}}) + '\n' +
               json.dumps({'type': 'response_item', 'payload': {'type': 'message', 'role': 'user', 'id': 'u1',
                       'content': [{'type': 'input_text', 'text': 'Keep this history.'}]}}) + '\n').encode()
        store = MemoryStore(self.memory)
        _write_json(store.format_path, {'schema_version': 1, 'storage': 'jsonl+gzip'})
        store.format_version = 1
        legacy = store._archive_legacy_transcript('codex', 'old', str(self.root), raw, 'fixture-source')
        store.close()

        preview = self.run_aec('memory', 'compact', '--dry-run')
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(json.loads(preview.stdout)['status'], 'DRY_RUN')
        self.assertTrue(legacy.path.exists())
        refused = self.run_aec('memory', 'compact')
        self.assertEqual(refused.returncode, 2)
        self.assertTrue(legacy.path.exists())

        result = self.run_aec('memory', 'compact', '--confirm')
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['status'], 'COMPACTED')
        self.assertFalse(legacy.path.exists())
        status = json.loads(self.run_aec('memory', 'status', '--json').stdout)
        self.assertEqual(status['storage_format'], 'jsonl+compact-gzip')

    def test_hook_fails_open_and_never_exposes_destructive_cli_actions(self):
        result = self.run_aec('memory', 'hook', 'codex', input_text=json.dumps({'event_name': 'PreCompact'}))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, '')
        help_result = self.run_aec('memory', 'hook', '--help')
        self.assertEqual(help_result.returncode, 0)
        self.assertNotIn('delete', help_result.stdout)
        self.assertNotIn('export', help_result.stdout)

    def test_memory_setup_dry_run_creates_no_memory_or_client_files(self):
        result = self.run_aec('memory', 'setup', '--dry-run')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.memory.exists())
        self.assertFalse(self.codex.exists())
        self.assertFalse(self.claude.exists())

    def test_setup_starts_one_shot_worker_for_existing_local_histories(self):
        (self.codex / 'sessions').mkdir(parents=True)
        (self.claude / 'projects').mkdir(parents=True)
        with patch.dict('os.environ', self.env), patch('chat_memory_cli.platform.system', return_value=platform.system()), \
                patch('chat_memory_cli.subprocess.Popen') as popen:
            popen.return_value.pid = 4242
            self.assertTrue(_start_background_import(Path('/isolated/aec')))
        command = popen.call_args.args[0]
        expected_script = str(Path('/isolated/aec') / 'scripts' / 'aec')
        self.assertEqual(command, [sys.executable, expected_script, 'memory', 'import', '--resume', '--worker-loop'])
        self.assertEqual(popen.call_args.kwargs['stdin'], subprocess.DEVNULL)
        self.assertEqual(popen.call_args.kwargs['stdout'], subprocess.DEVNULL)
        self.assertFalse((self.memory / 'import-worker.pid').exists())

    def test_setup_does_not_start_a_second_worker_while_import_lock_is_held(self):
        (self.codex / 'sessions').mkdir(parents=True)
        helper = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from chat_integrations import import_worker_lock
with import_worker_lock(Path(sys.argv[2])):
    print('locked', flush=True)
    sys.stdin.read(1)
"""
        holder = subprocess.Popen([sys.executable, '-u', '-c', helper,
                                   str(AEC.parent), str(self.memory)],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(holder.stdout.readline().strip(), 'locked')
            # Python 3.11 on Windows can invoke "ver" during platform detection.
            with patch.dict('os.environ', self.env), patch('chat_memory_cli.platform.system', return_value=platform.system()), \
                    patch('chat_memory_cli.subprocess.Popen') as popen:
                self.assertFalse(_start_background_import(Path('/isolated/aec')))
            popen.assert_not_called()
        finally:
            holder.stdin.write('release')
            holder.stdin.flush()
            holder.wait(timeout=5)
            holder.stdin.close()
            holder.stdout.close()

    def test_disable_and_enable_are_reversible_and_status_truthful(self):
        self.assertEqual(self.run_aec('memory', 'setup').returncode, 0)
        self.assertEqual(self.run_aec('memory', 'disable').returncode, 0)
        status = json.loads(self.run_aec('memory', 'status', '--json').stdout)
        self.assertFalse(status['enabled'])
        self.assertEqual(self.run_aec('memory', 'enable').returncode, 0)
        status = json.loads(self.run_aec('memory', 'status', '--json').stdout)
        self.assertTrue(status['enabled'])

    def test_malformed_codex_config_does_not_block_claude_setup_or_status(self):
        (self.codex).mkdir(parents=True)
        bad = self.codex / 'hooks.json'
        bad.write_text('{broken')
        setup = self.run_aec('memory', 'setup')
        self.assertEqual(setup.returncode, 0, setup.stderr)
        setup_report = json.loads(setup.stdout)
        self.assertEqual(setup_report['hooks'][0]['status'], 'ERROR')
        self.assertEqual(setup_report['hooks'][1]['status'], 'INSTALLED')
        self.assertTrue((self.claude / 'settings.json').is_file())
        status = self.run_aec('memory', 'status', '--json')
        self.assertEqual(status.returncode, 0, status.stderr)
        report = json.loads(status.stdout)
        self.assertEqual(report['clients']['codex']['hooks_configured'], False)
        self.assertEqual(report['clients']['codex']['hook_error'], 'MALFORMED_OR_UNREADABLE_CONFIG')
        self.assertTrue(report['clients']['claude']['hooks_configured'])

    def test_hook_setup_reports_permission_blocker_without_mislabeling_config(self):
        def denied(*args):
            raise OSError(errno.EROFS, 'read-only configuration root')
        report = _hook_operation('codex', denied, self.root, Path('/isolated/aec'))
        self.assertEqual(report['status'], 'ERROR')
        self.assertEqual(report['error'], 'CLIENT_CONFIG_PERMISSION_DENIED')


if __name__ == '__main__':
    unittest.main()

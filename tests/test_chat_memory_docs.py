import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ChatMemoryDocsTests(unittest.TestCase):
    def test_macos_smoke_test_isolates_codex_claude_and_chat_memory_paths(self):
        guide = (ROOT / 'docs/portability/MACOS_SMOKE_TEST.md').read_text(encoding='utf-8')
        for value in ('CLAUDE_CONFIG_DIR', 'AEC_MEMORY_HOME', 'skill route --project', 'memory status --json'):
            with self.subTest(value=value):
                self.assertIn(value, guide)

    def test_guide_documents_commands_storage_limits_compaction_and_trust(self):
        guide = (ROOT / 'docs/CHAT_MEMORY.md').read_text(encoding='utf-8').lower()
        for phrase in ('aec memory setup', 'aec memory status', 'aec memory search', 'aec memory show',
                       'aec memory delete', 'aec memory disable', 'claude code', 'codex', 'local keyword matching',
                       'compaction settings', 'trust review', 'token', 'keyword', 'overflow',
                       'session starts or resumes', 'git pull', 'main', 'jsonl', 'gzip',
                       'no active database', 'total bytes', 'sha-256', 'aec memory compact --dry-run',
                       'aec memory compact --confirm', 'tool stdout/stderr', 'content-addressed',
                       'normalized compact chat jsonl', 'image references'):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, guide)

    def test_manifest_tracks_memory_runtime_without_third_party_dependency(self):
        manifest = json.loads((ROOT / 'manifest.json').read_text(encoding="utf-8"))
        components = {entry['path']: entry for entry in manifest['components']}
        for path in ('scripts/chat_memory.py', 'scripts/chat_archive.py', 'scripts/chat_memory_compact.py',
                     'scripts/chat_transcripts.py', 'scripts/chat_import.py',
                     'scripts/chat_hooks.py', 'scripts/chat_integrations.py', 'scripts/chat_memory_cli.py',
                     'scripts/chat_memory_migrate.py', 'scripts/file_locks.py'):
            with self.subTest(path=path):
                self.assertIn(path, components)
                self.assertEqual(components[path]['type'], 'script')
        runtime = manifest['runtime'].lower()
        self.assertIn('no new package', runtime)

    def test_status_links_split_verification_outcomes(self):
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        record = (ROOT / 'docs/VERIFICATION_RECORD.md').read_text(encoding='utf-8')
        self.assertIn('docs/VERIFICATION_RECORD.md', readme)
        self.assertIn('AEC development', record)
        self.assertIn('Third-party', record)
        for state in ('PASS', 'FAIL', 'BLOCKED', 'NOT RUN'):
            self.assertIn(state, record)
        self.assertIn('macOS', record)
        self.assertIn('Windows', record)
        self.assertTrue((ROOT / 'docs/decisions/0001-jsonl-chat-memory.md').is_file())

    def test_local_runtime_and_chat_archives_are_excluded_from_git(self):
        ignore = (ROOT / '.gitignore').read_text(encoding="utf-8")
        for pattern in ('/runtime/', '/sessions/', '/state.json', '/format.json', '*.sqlite3', '*.sqlite3-*',
                        '*.transcript', '*.transcript.gz', 'chat.jsonl.gz', 'report.json.gz', 'search.json.gz',
                        'points.jsonl', 'sources.jsonl',
                        'client-hooks.lock', 'import-worker.lock', 'import-worker.pid'):
            with self.subTest(pattern=pattern):
                self.assertIn(pattern, ignore)


if __name__ == '__main__':
    unittest.main()

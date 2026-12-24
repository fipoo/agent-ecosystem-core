import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from scripts.chat_memory import MemoryStore
from scripts.chat_memory_migrate import migrate_legacy_store


class ChatMemoryMigrationTests(unittest.TestCase):
    def _legacy_store(self, root: Path, *, valid_checksum: bool = True) -> tuple[bytes, Path]:
        raw = (json.dumps({'type': 'session_meta', 'payload': {'id': 's1', 'cwd': '/repo'}}) + '\n' +
               json.dumps({'type': 'response_item', 'payload': {'type': 'message', 'role': 'user', 'id': 'u1',
                       'content': [{'type': 'input_text', 'text': 'keep this history'}]}}) + '\n').encode()
        transcript = root / 'transcripts' / 'old' / 'session' / 'source.transcript'
        transcript.parent.mkdir(parents=True)
        transcript.write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        connection = sqlite3.connect(root / 'memory.sqlite3')
        connection.executescript('''
            CREATE TABLE transcripts (
                id INTEGER PRIMARY KEY, client TEXT, session_id TEXT, project_root TEXT,
                sha256 TEXT, path TEXT, source_ref TEXT, created_at TEXT
            );
            CREATE TABLE request_points (
                memory_id TEXT PRIMARY KEY, client TEXT, session_id TEXT, message_ref TEXT,
                text TEXT, created_at TEXT, project_root TEXT, scope TEXT, status TEXT,
                replacement_id TEXT, supersession_reason TEXT, source_text TEXT, source_offset INTEGER
            );
            CREATE TABLE import_state (
                client TEXT PRIMARY KEY, cursor TEXT, scanned INTEGER, imported INTEGER,
                warnings INTEGER, complete INTEGER, updated_at TEXT
            );
            CREATE TABLE memory_settings (name TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE client_observations (client TEXT PRIMARY KEY, last_seen TEXT);
            CREATE TABLE active_prompts (
                client TEXT, session_id TEXT, prompt TEXT, project_root TEXT, updated_at TEXT
            );
            CREATE TABLE memory_warnings (id INTEGER PRIMARY KEY, client TEXT, code TEXT, created_at TEXT);
        ''')
        connection.execute('INSERT INTO transcripts VALUES(1,?,?,?,?,?,?,?)',
                           ('codex', 's1', '/repo', digest if valid_checksum else '0' * 64,
                            str(transcript), 'source.jsonl', '2026-01-01T00:00:00Z'))
        original = 'same original message\n' * 100
        connection.executemany('INSERT INTO request_points VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)', [
            ('mem_' + '1' * 32, 'codex', 's1', 'u1#point-1', 'same original message',
             '2026-01-01T00:00:00Z', '/repo', 'project', 'active', None, None, original, 12),
            ('mem_' + '2' * 32, 'codex', 's1', 'u1#point-2', 'another request point',
             '2026-01-01T00:00:00Z', '/repo', 'project', 'active', None, None, original, 12),
        ])
        connection.execute('INSERT INTO import_state VALUES(?,?,?,?,?,?,?)',
                           ('codex', None, 1, 1, 0, 1, '2026-01-01T00:00:00Z'))
        connection.execute('INSERT INTO memory_settings VALUES(?,?)', ('enabled', 'false'))
        connection.execute('INSERT INTO client_observations VALUES(?,?)', ('codex', '2026-01-01T00:00:00Z'))
        connection.commit()
        connection.close()
        return raw, transcript

    def test_migration_compresses_and_verifies_every_record_before_removing_old_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'memory'
            root.mkdir()
            raw, old_transcript = self._legacy_store(root)
            result = migrate_legacy_store(root)
            self.assertEqual(result['transcripts'], 1)
            self.assertEqual(result['request_points'], 2)
            self.assertFalse((root / 'memory.sqlite3').exists())
            self.assertFalse(old_transcript.exists())
            store = MemoryStore(root)
            self.addCleanup(store.close)
            self.assertFalse(store.is_enabled())
            self.assertEqual(store.transcript_count(), 1)
            self.assertEqual(store.point_count(), 2)
            self.assertEqual(store.import_state('codex')['scanned'], 1)
            self.assertEqual(store.last_observed('codex'), '2026-01-01T00:00:00Z')
            source = store.get_source('mem_' + '2' * 32)
            self.assertEqual(source.source_text, 'same original message\n' * 100)
            transcript = store.get_transcript('codex', 's1')
            exported = store.export_transcript('codex', 's1', root / 'export.jsonl')
            self.assertEqual(json.loads(exported.read_text().splitlines()[0])['text'], 'keep this history')
            self.assertTrue((transcript.path.parent / 'report.json.gz').is_file())
            self.assertEqual(result['sessions'], 1)
            self.assertFalse((root / 'memory.sqlite3').exists())
            self.assertEqual(len(list((root / 'sessions').rglob('sources.jsonl'))), 1)

    def test_bad_legacy_checksum_keeps_original_database_and_transcript(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'memory'
            root.mkdir()
            _, old_transcript = self._legacy_store(root, valid_checksum=False)
            with self.assertRaisesRegex(ValueError, 'checksum failed'):
                migrate_legacy_store(root)
            self.assertTrue((root / 'memory.sqlite3').is_file())
            self.assertTrue(old_transcript.is_file())

    def test_migration_preserves_unreferenced_files_in_legacy_transcript_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'memory'
            root.mkdir()
            self._legacy_store(root)
            unrelated = root / 'transcripts' / 'notes.txt'
            unrelated.write_text('not listed in the legacy database', encoding='utf-8')

            migrate_legacy_store(root)

            self.assertEqual(unrelated.read_text(encoding='utf-8'), 'not listed in the legacy database')


if __name__ == '__main__':
    unittest.main()

import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from scripts.chat_import import ImportCursor, import_batch, run_import_worker
from scripts.chat_memory import MemoryStore
from scripts.chat_transcripts import parse_transcript


class ChatImportTests(unittest.TestCase):
    def test_missing_root_is_not_marked_complete_and_can_be_imported_later(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            store = MemoryStore(base / 'memory')
            self.addCleanup(store.close)
            with self.assertRaises(FileNotFoundError):
                import_batch(store, 'claude', {'claude': base / 'claude'}, None, 10)
            self.assertIsNone(store.import_state('claude'))
            root = base / 'claude' / 'projects' / 'repo'
            root.mkdir(parents=True)
            (root / 'later.jsonl').write_text(json.dumps({'type': 'user', 'sessionId': 'late', 'cwd': '/repo', 'message': {'content': 'Keep later history.'}}) + '\n')
            result = import_batch(store, 'claude', {'claude': base / 'claude'}, None, 10)
            self.assertTrue(result.complete)
            self.assertEqual(len(store.search('later history', '/repo')), 1)

    def test_read_error_does_not_advance_cursor_past_failed_transcript(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / 'codex' / 'sessions'
            root.mkdir(parents=True)
            (root / 'a.jsonl').write_text('{}\n')
            store = MemoryStore(base / 'memory')
            self.addCleanup(store.close)
            with mock.patch.object(Path, 'read_bytes', side_effect=OSError('read failure')):
                result = import_batch(store, 'codex', {'codex': base / 'codex'}, None, 10)
            self.assertFalse(result.complete)
            self.assertEqual(result.files_processed, 0)
            self.assertIsNone(result.cursor.last_path)

    def test_import_uses_archive_extraction_without_parsing_the_file_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / 'codex' / 'sessions'
            root.mkdir(parents=True)
            transcript = root / 'session.jsonl'
            transcript.write_text('\n'.join([
                json.dumps({'type': 'session_meta', 'payload': {'id': 's', 'cwd': '/repo'}}),
                json.dumps({'type': 'response_item', 'payload': {'type': 'message', 'role': 'user', 'id': 'u1',
                                                                   'content': [{'type': 'input_text', 'text': 'Keep imports lightweight.'}]}}),
                json.dumps({'type': 'response_item', 'payload': {'type': 'message', 'role': 'user', 'id': 'u2',
                                                                   'content': [{'type': 'input_text', 'text': 'Batch point writes.'}]}}),
            ]) + '\n')
            store = MemoryStore(base / 'memory')
            self.addCleanup(store.close)
            with mock.patch('scripts.chat_import.parse_transcript', wraps=parse_transcript) as parser:
                with mock.patch.object(store, 'add_request_points_count', wraps=store.add_request_points_count) as add_points:
                    result = import_batch(store, 'codex', {'codex': base / 'codex'}, None, 10)
            self.assertTrue(result.complete)
            self.assertEqual(result.imported_points, 2)
            self.assertEqual(parser.call_count, 0)
            self.assertEqual(add_points.call_count, 1)
            self.assertEqual(len(store.search('imports lightweight', '/repo')), 1)

    def test_batches_resume_after_malformed_line_and_are_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / 'claude' / 'projects' / 'repo'
            root.mkdir(parents=True)
            rows = [
                {'type': 'user', 'sessionId': 's1', 'cwd': '/repo', 'uuid': 'u1', 'timestamp': '2026-01-01', 'message': {'content': 'Keep old requests. Do not upload transcripts.'}},
                {'type': 'user', 'sessionId': 's2', 'cwd': '/repo', 'uuid': 'u2', 'timestamp': '2026-01-02', 'message': {'content': 'Never push.'}},
            ]
            (root / 'a.jsonl').write_text(json.dumps(rows[0]) + '\n{broken\n')
            (root / 'b.jsonl').write_text(json.dumps(rows[1]) + '\n')
            store = MemoryStore(base / 'memory')
            self.addCleanup(store.close)
            first = import_batch(store, 'claude', {'claude': base / 'claude'}, None, 1)
            self.assertEqual(first.files_processed, 1)
            self.assertEqual(first.warnings, 1)
            self.assertIsNotNone(first.cursor)
            second = import_batch(store, 'claude', {'claude': base / 'claude'}, first.cursor, 1)
            self.assertEqual(second.files_processed, 1)
            self.assertTrue(second.complete)
            self.assertEqual(len(store.search('old requests', '/repo')), 1)
            old_hit = store.search('old requests', '/repo')[0]
            self.assertEqual(store.get_source(old_hit.memory_id).source_text, 'Keep old requests. Do not upload transcripts.')
            self.assertEqual(len(store.search('push', '/repo')), 1)
            rerun = import_batch(store, 'claude', {'claude': base / 'claude'}, None, 20)
            self.assertEqual(rerun.imported_transcripts, 0)
            self.assertEqual(store.transcript_count(), 2)
            self.assertEqual(run_import_worker(store, 'claude', {'claude': base / 'claude'}), 0)

    def test_live_capture_winning_race_does_not_duplicate_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            codex = base / 'codex' / 'sessions'
            codex.mkdir(parents=True)
            raw = (json.dumps({'type': 'session_meta', 'payload': {'id': 's', 'cwd': '/repo'}}) + '\n' +
                   json.dumps({'type': 'response_item', 'payload': {'type': 'message', 'role': 'user', 'content': [{'type': 'input_text', 'text': 'Retain this.'}]}}) + '\n').encode()
            (codex / 'session.jsonl').write_bytes(raw)
            store = MemoryStore(base / 'memory')
            self.addCleanup(store.close)
            store.archive_transcript('codex', 's', '/repo', raw, 'live-hook')
            result = import_batch(store, 'codex', {'codex': base / 'codex'}, None, 5)
            self.assertEqual(result.imported_transcripts, 0)
            self.assertEqual(store.transcript_count(), 1)
            self.assertEqual(len(store.search('retain', '/repo')), 1)


if __name__ == '__main__':
    unittest.main()

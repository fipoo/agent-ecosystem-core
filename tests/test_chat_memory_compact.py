import gzip
import json
import tempfile
import unittest
from pathlib import Path

from scripts.chat_archive import compact_transcript
from scripts.chat_memory import MemoryStore, _write_json
from scripts.chat_memory_compact import compact_memory_store
from scripts.chat_transcripts import parse_transcript


def codex_raw(session_id='old-session'):
    rows = [
        {'type': 'session_meta', 'payload': {'id': session_id, 'cwd': '/repo'}},
        {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user', 'id': 'u1',
         'timestamp': '2026-01-01', 'content': [{'type': 'input_text', 'text': 'Keep this saved history.'}]}},
        {'type': 'response_item', 'payload': {'type': 'function_call', 'name': 'shell', 'arguments': 'discard this log'}},
        {'type': 'response_item', 'payload': {'type': 'function_output', 'output': 'discard this output', 'exit_code': 0}},
        {'type': 'compacted', 'payload': {'type': 'compacted', 'window_id': 'w1', 'replacement_history': [
            {'type': 'message', 'id': 'u2', 'role': 'user', 'content': [{'type': 'input_text', 'text': 'Recover this earlier user request.'}]},
            {'type': 'message', 'id': 'd1', 'role': 'developer', 'content': [{'type': 'input_text', 'text': 'Do not retain this internal context.'}]},
        ]}},
    ]
    return b''.join((json.dumps(row, separators=(',', ':')) + '\n').encode() for row in rows)


class ChatMemoryCompactTests(unittest.TestCase):
    def test_codex_wrapper_events_and_known_response_items_are_not_parser_warnings(self):
        rows = [
            {'type': 'session_meta', 'payload': {'id': 's', 'cwd': '/repo'}},
            {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user', 'id': 'u1',
             'content': [{'type': 'input_text', 'text': 'Keep wrapper events quiet.'}]}},
            {'type': 'event_msg', 'payload': {'type': 'assistant_reasoning', 'text': 'omitted'}},
            {'type': 'response_item', 'payload': {'type': 'reasoning', 'text': 'omitted'}},
            {'type': 'token_usage_record'},
            {'type': 'world_state'},
            {'type': 'inter_agent_communication_metadata'},
            {'type': 'realtime_item'},
            {'type': 'response_item', 'payload': {'type': 'custom_tool_call_output', 'exit_code': 0}},
            {'type': 'compaction', 'payload': {'type': 'compacted', 'window_id': 'w1',
             'replacement_history': [{'role': 'user', 'id': 'u2', 'content': 'Recover compacted request.'}]}},
            {'type': 'unrecognized_event'},
        ]
        raw = b''.join((json.dumps(row, separators=(',', ':')) + '\n').encode() for row in rows)
        with tempfile.TemporaryDirectory() as tmp:
            compact = compact_transcript('codex', raw, None, Path(tmp) / 'images')
        parsed = parse_transcript('codex', raw)
        self.assertEqual(sum(compact['report']['parser_warning_counts'].values()), len(parsed.warnings))
        self.assertEqual(sum(compact['report']['parser_warning_counts'].values()), 1)
        self.assertEqual(compact['report']['tool_outputs'], {'custom_tool_call_output': 1})
        self.assertEqual(compact['report']['explicit_exit_codes'], {'0': 1})
        self.assertIn('Recover compacted request.', {row['text'] for row in compact['messages']})

    def test_migration_verifies_candidate_preserves_chat_and_points_then_removes_raw_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / 'memory'
            source = base / 'codex' / 'sessions' / 'original.jsonl'
            source.parent.mkdir(parents=True)
            raw = codex_raw()
            source.write_bytes(raw)
            store = MemoryStore(root)
            self.addCleanup(store.close)
            _write_json(store.format_path, {'schema_version': 1, 'storage': 'jsonl+gzip'})
            store.format_version = 1
            legacy = store._archive_legacy_transcript('codex', 'old-session', '/repo', raw, str(source))
            point_id = store.add_request_point('codex', 'old-session', 'u1#point-1',
                                               'Keep this saved history.', '2026-01-01', '/repo', 'project')
            dry_run = compact_memory_store(store, dry_run=True)
            self.assertEqual(dry_run['legacy_archives'], 1)
            self.assertEqual(store.format_version, 1)
            self.assertTrue(legacy.path.is_file())

            result = compact_memory_store(store)
            self.assertEqual(result['status'], 'COMPACTED')
            self.assertEqual(result['sessions'], 1)
            self.assertEqual(result['sources'], 1)
            self.assertEqual(store.format_version, 2)
            self.assertFalse(legacy.path.exists())
            self.assertEqual(source.read_bytes(), raw)
            directory = store._session_dir('codex', 'old-session')
            rows = store._read_compact_messages(directory)
            self.assertEqual({row['text'] for row in rows}, {
                'Keep this saved history.', 'Recover this earlier user request.'})
            self.assertNotIn(b'discard this', gzip.decompress((directory / 'chat.jsonl.gz').read_bytes()))
            report = json.loads(gzip.decompress((directory / 'report.json.gz').read_bytes()))
            source_report = report['sources'][0]
            self.assertEqual(source_report['recovered_compaction_user_messages'], 1)
            self.assertEqual(source_report['tool_calls'], {'function_call': 1})
            self.assertEqual(source_report['tool_outputs'], {'function_output': 1})
            self.assertEqual(source_report['explicit_error_flags_or_nonzero_exit_codes'], 0)
            self.assertTrue((directory / 'search.json.gz').is_file())
            self.assertEqual({hit.memory_id for hit in store.search_all('saved history')}, {point_id})
            self.assertEqual(compact_memory_store(store)['status'], 'ALREADY_COMPACTED')

    def test_invalid_legacy_checksum_leaves_format_and_archive_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'memory'
            store = MemoryStore(root)
            self.addCleanup(store.close)
            _write_json(store.format_path, {'schema_version': 1, 'storage': 'jsonl+gzip'})
            store.format_version = 1
            raw = codex_raw()
            archive = store._archive_legacy_transcript('codex', 'old-session', '/repo', raw, 'source')
            archive.path.write_bytes(b'corrupt')
            with self.assertRaisesRegex(ValueError, 'checksum'):
                compact_memory_store(store)
            self.assertEqual(json.loads(store.format_path.read_text())['schema_version'], 1)
            self.assertTrue(archive.path.exists())


if __name__ == '__main__':
    unittest.main()

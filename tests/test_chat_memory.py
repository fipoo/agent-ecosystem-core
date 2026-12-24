import base64
import gzip
import hashlib
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

from scripts.chat_memory import MemoryStore, memory_root


def codex_raw(session_id, messages, extra=()):
    events = [{'type': 'session_meta', 'payload': {'id': session_id, 'cwd': '/project'}}]
    for row in messages:
        events.append({'type': 'response_item', 'payload': {
            'type': 'message', 'role': row['role'], 'id': row['id'],
            'timestamp': row.get('timestamp', '2026-01-01T00:00:00Z'), 'content': row['content']}})
    events.extend(extra)
    return b''.join((json.dumps(event, separators=(',', ':')) + '\n').encode() for event in events)


class MemoryStoreTests(unittest.TestCase):
    def test_memory_root_resolves_platform_defaults_and_override(self):
        home = Path.cwd() / 'users' / 'test'
        self.assertEqual(memory_root({}, home, 'Darwin'), home / 'Library/Application Support/AEC/chat-memory')
        mac_override = home / 'Library/Application Support/AEC Memory Test'
        self.assertEqual(memory_root({'AEC_MEMORY_HOME': str(mac_override)}, home, 'Darwin'), mac_override)
        self.assertEqual(memory_root({'LOCALAPPDATA': 'C:/Users/test/AppData/Local'}, home, 'Windows'), Path('C:/Users/test/AppData/Local/AEC/chat-memory'))
        self.assertEqual(memory_root({'XDG_DATA_HOME': '/data'}, home, 'Linux'), Path('/data/aec/chat-memory'))
        self.assertEqual(memory_root({}, home, 'Linux'), home / '.local/share/aec/chat-memory')
        custom = home / 'custom'
        self.assertEqual(memory_root({'AEC_MEMORY_HOME': str(custom)}, home, 'Linux'), custom)
        with self.assertRaises(ValueError):
            memory_root({'AEC_MEMORY_HOME': 'relative/path'}, home, 'Linux')

    def test_archive_is_private_hashed_idempotent_and_keeps_chat_and_compact_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'memory'
            store = MemoryStore(root)
            self.addCleanup(store.close)
            raw = codex_raw('one', [
                {'role': 'user', 'id': 'u1', 'content': [{'type': 'input_text', 'text': 'Keep this chat local.'}]},
                {'role': 'assistant', 'id': 'a1', 'content': [{'type': 'output_text', 'text': 'I will keep it local.'}]},
            ], [
                {'type': 'response_item', 'payload': {'type': 'function_call', 'name': 'shell', 'arguments': 'PRIVATE TOOL ARG'}},
                {'type': 'response_item', 'payload': {'type': 'function_output', 'output': 'PRIVATE TOOL OUTPUT', 'exit_code': 1}},
            ])
            first = store.archive_transcript('codex', 'one', '/project', raw, '/source/file.jsonl')
            second = store.archive_transcript('codex', 'one', '/project', raw, '/source/file.jsonl')
            self.assertEqual(first.sha256, second.sha256)
            self.assertTrue(first.path.is_file())
            rows = store._read_compact_messages(store._session_dir('codex', 'one'))
            self.assertEqual([row['text'] for row in rows], ['Keep this chat local.', 'I will keep it local.'])
            self.assertNotIn(b'PRIVATE TOOL', gzip.decompress(first.path.read_bytes()))
            self.assertEqual(first.duplicate, False)
            self.assertEqual(second.duplicate, True)
            if os.name == 'posix':
                self.assertEqual(root.stat().st_mode & 0o777, 0o700)
                self.assertEqual(first.path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(store.transcript_count(), 1)
            report_path = store._session_dir('codex', 'one') / 'report.json.gz'
            report = json.loads(gzip.decompress(report_path.read_bytes()))
            self.assertEqual(report['sources'][0]['tool_calls'], {'function_call': 1})
            self.assertEqual(report['sources'][0]['tool_outputs'], {'function_output': 1})
            self.assertEqual(report['sources'][0]['explicit_error_flags_or_nonzero_exit_codes'], 1)
            self.assertGreater(store.storage_usage()['transcript_bytes'], first.path.stat().st_size)
            self.assertFalse((root / 'memory.sqlite3').exists())

    def test_newer_append_only_snapshot_replaces_verified_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = MemoryStore(Path(tmp) / 'memory')
            self.addCleanup(store.close)
            old_raw = codex_raw('one', [{'role': 'user', 'id': 'u1', 'content': [{'type': 'input_text', 'text': 'First prompt.'}]}])
            new_raw = codex_raw('one', [
                {'role': 'user', 'id': 'u1', 'content': [{'type': 'input_text', 'text': 'First prompt.'}]},
                {'role': 'assistant', 'id': 'a1', 'content': [{'type': 'output_text', 'text': 'First reply.'}]},
            ])
            old = store.archive_transcript('codex', 'one', '/project', old_raw, '/source/file.jsonl')
            new = store.archive_transcript('codex', 'one', '/project', new_raw, '/source/file.jsonl')
            self.assertFalse(new.duplicate)
            self.assertEqual(old.path, new.path)
            self.assertEqual([row['text'] for row in store._read_compact_messages(store._session_dir('codex', 'one'))],
                             ['First prompt.', 'First reply.'])
            self.assertEqual(store.transcript_count(), 1)
            self.assertEqual(store.get_transcript('codex', 'one').sha256, new.sha256)

    def test_changed_source_snapshot_is_not_pruned_as_a_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = MemoryStore(Path(tmp) / 'memory')
            self.addCleanup(store.close)
            old_raw = codex_raw('one', [{'role': 'user', 'id': 'u1', 'content': [{'type': 'input_text', 'text': 'Keep first branch.'}]}])
            changed_raw = codex_raw('one', [{'role': 'user', 'id': 'u2', 'content': [{'type': 'input_text', 'text': 'Keep changed branch.'}]}])
            old = store.archive_transcript('codex', 'one', '/project', old_raw, '/source/file.jsonl')
            changed = store.archive_transcript('codex', 'one', '/project', changed_raw, '/source/file.jsonl')
            self.assertEqual(old.path, changed.path)
            manifest = store._read_manifest(store._session_dir('codex', 'one'))
            self.assertEqual(len(manifest['sources']), 2)
            self.assertEqual({row['text'] for row in store._read_compact_messages(store._session_dir('codex', 'one'))},
                             {'Keep first branch.', 'Keep changed branch.'})
            self.assertEqual(store.transcript_count(), 1)

    def test_images_are_content_addressed_losslessly_compressed_and_shared(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'memory'
            store = MemoryStore(root)
            self.addCleanup(store.close)
            image = b'fake-png-header' + bytes(range(64)) * 200
            data_uri = 'data:image/png;base64,' + base64.b64encode(image).decode()
            raw_one = codex_raw('images', [{'role': 'user', 'id': 'u1', 'content': [
                {'type': 'input_text', 'text': 'Look at this image.'}, {'type': 'input_image', 'image_url': data_uri}]}])
            raw_two = codex_raw('images', [{'role': 'user', 'id': 'u2', 'content': [
                {'type': 'input_text', 'text': 'Same image again.'}, {'type': 'input_image', 'image_url': data_uri}]}])
            store.archive_transcript('codex', 'images', '/project', raw_one, 'source-one')
            store.archive_transcript('codex', 'images', '/project', raw_two, 'source-two')
            rows = store._read_compact_messages(store._session_dir('codex', 'images'))
            refs = [row['attachments'][0] for row in rows]
            self.assertEqual(len(refs), 2)
            self.assertEqual(refs[0]['sha256'], hashlib.sha256(image).hexdigest())
            self.assertEqual(refs[0]['sha256'], refs[1]['sha256'])
            self.assertEqual(refs[0]['encoding'], 'gzip')
            path = root / refs[0]['path']
            self.assertEqual(gzip.decompress(path.read_bytes()), image)
            self.assertEqual(len(list((root / 'images').iterdir())), 1)
            self.assertEqual(store.storage_usage()['transcript_bytes'],
                             sum(p.stat().st_size for p in (root / 'images').glob('*')) +
                             sum((store._session_dir('codex', 'images') / name).stat().st_size
                                 for name in ('chat.jsonl.gz', 'report.json.gz')))

    def test_original_message_is_stored_once_for_many_request_points(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'memory'
            store = MemoryStore(root)
            self.addCleanup(store.close)
            original = 'one original prompt\n' * 1000
            records = [{'message_ref': f'user-1#point-{i}', 'text': f'point {i}', 'created_at': 'now',
                        'project_root': '/repo', 'scope': 'project', 'source_text': original}
                       for i in range(1, 101)]
            ids = store.add_request_points('codex', 's', records)
            session_dir = store._session_dir('codex', 's')
            sources = (session_dir / 'sources.jsonl').read_text(encoding='utf-8').splitlines()
            points = (session_dir / 'points.jsonl').read_text(encoding='utf-8').splitlines()
            self.assertEqual(len(ids), 100)
            self.assertEqual(len(sources), 1)
            self.assertEqual(len(points), 100)
            self.assertTrue(all('source_text' not in row for row in points))
            self.assertEqual(store.get_source(ids[-1]).source_text, original)
            self.assertLess(store.storage_usage()['index_bytes'], len(original) * 4)

    def test_search_provenance_scope_supersession_and_source_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = MemoryStore(Path(tmp))
            self.addCleanup(store.close)
            store.archive_transcript('claude', 's1', '/work/app', b'original', 'claude.jsonl')
            old = store.add_request_point('claude', 's1', 'message:4', 'Keep the CLI local and offline.', '2026-01-01T00:00:00Z', '/work/app', 'project')
            global_id = store.add_request_point('codex', 's2', 'message:2', 'Never commit or push from AEC.', '2026-01-02T00:00:00Z', None, 'global')
            other = store.add_request_point('codex', 's3', 'message:1', 'Use a blue button.', '2026-01-03T00:00:00Z', '/work/other', 'project')
            self.assertEqual({hit.memory_id for hit in store.search('local offline', '/work/app')}, {old})
            search_index = store._session_dir('claude', 's1') / 'search.json.gz'
            self.assertTrue(search_index.is_file())
            index_data = json.loads(gzip.decompress(search_index.read_bytes()))
            self.assertEqual(index_data['schema_version'], 3)
            self.assertNotIn('documents', index_data)
            self.assertIsInstance(index_data['locations'], list)
            self.assertEqual({hit.memory_id for hit in store.search('AEC', '/work/app')}, {global_id})
            self.assertEqual(store.search('blue button', '/work/app'), [])
            hit = store.search('local offline', '/work/app')[0]
            self.assertEqual((hit.client, hit.session_id, hit.message_ref, hit.created_at), ('claude', 's1', 'message:4', '2026-01-01T00:00:00Z'))
            new = store.add_request_point('claude', 's1', 'message:8', 'Use local storage only.', '2026-01-04T00:00:00Z', '/work/app', 'project')
            store.mark_superseded(old, new, 'User explicitly corrected the storage requirement')
            self.assertEqual(store.get_source(old).text, 'Keep the CLI local and offline.')
            self.assertEqual(store.search('local offline', '/work/app'), [])
            self.assertEqual(store.get_source(other).text, 'Use a blue button.')
            self.assertIsNone(store.get_source('../etc/passwd'))

    def test_relevant_search_uses_partial_overlap_rank_and_existing_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = MemoryStore(Path(tmp))
            self.addCleanup(store.close)
            strongest = store.add_request_point(
                'codex', 'current-1', 'u1',
                'Prior decision: keep skill search within this project; rank memories by overlapping routing and intent terms, then verify results.',
                '2026-01-01T00:00:00Z', '/work/app', 'project')
            global_point = store.add_request_point(
                'claude', 'global-1', 'u2',
                'Earlier decisions used skill routing and preserve results.',
                '2026-01-04T00:00:00Z', None, 'global')
            weaker = store.add_request_point(
                'codex', 'current-2', 'u3',
                'We discussed skill routing and output order earlier.',
                '2026-01-05T00:00:00Z', '/work/app', 'project')
            outside = store.add_request_point(
                'codex', 'outside-1', 'u4',
                'Prior decision: keep skill search within this project; rank memories by overlapping routing and intent terms, then verify results.',
                '2026-01-06T00:00:00Z', '/work/other', 'project')

            query = ('Trace the user intent; improve skill routing for the problem case, verify the final '
                     'outcome, and recall relevant prior decisions for this project.')
            self.assertEqual(store.search(query, '/work/app'), [])
            hits = store.search_relevant(query, '/work/app')

            self.assertEqual([hit.memory_id for hit in hits], [strongest, global_point, weaker])
            self.assertNotIn(outside, [hit.memory_id for hit in hits])
            self.assertEqual([hit.memory_id for hit in store.search_relevant(
                query, '/work/app', include_global=False)], [strongest, weaker])
            self.assertEqual([hit.memory_id for hit in store.search_relevant(
                query, '/work/app', max_results=1)], [strongest])
            self.assertEqual(store.search_relevant('routing', '/work/app'), [])
            self.assertEqual(store.search_relevant(query, None), [])

    def test_export_and_delete_are_explicit_store_operations(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = MemoryStore(Path(tmp) / 'memory')
            self.addCleanup(store.close)
            raw = codex_raw('session', [{'role': 'user', 'id': 'u1', 'content': [{'type': 'input_text', 'text': 'Export the compact chat.'}]}])
            store.archive_transcript('codex', 'session', '/project', raw, 'local.jsonl')
            destination = Path(tmp) / 'export.jsonl'
            self.assertEqual(store.export_transcript('codex', 'session', destination), destination)
            exported_rows = [json.loads(line) for line in destination.read_text().splitlines()]
            self.assertEqual(exported_rows[0]['text'], 'Export the compact chat.')
            self.assertEqual(store.delete_session('codex', 'session'), 1)
            self.assertTrue(destination.exists())
            self.assertIsNone(store.get_transcript('codex', 'session'))

    def test_concurrent_archives_for_same_session_and_hash_are_unique(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'memory'
            stores = [MemoryStore(root), MemoryStore(root)]
            for store in stores:
                self.addCleanup(store.close)
            barrier = threading.Barrier(2)
            results = []
            failures = []

            def archive(store):
                try:
                    barrier.wait()
                    results.append(store.archive_transcript('codex', 'same', '/repo', b'same bytes', 'fixture'))
                except Exception as exc:
                    failures.append(exc)

            threads = [threading.Thread(target=archive, args=(store,)) for store in stores]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=5)
            self.assertEqual(failures, [])
            self.assertEqual(len(results), 2)
            self.assertEqual(sum(result.duplicate for result in results), 1)
            self.assertEqual(stores[0].transcript_count(), 1)


if __name__ == '__main__':
    unittest.main()

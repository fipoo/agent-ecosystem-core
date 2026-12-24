import json
import tempfile
import unittest
from pathlib import Path

from scripts.chat_transcripts import discover_transcripts, parse_transcript, split_request_points


class TranscriptTests(unittest.TestCase):
    def test_parse_codex_mixed_events_with_source_offsets(self):
        raw = b'\n'.join([
            json.dumps({'type': 'session_meta', 'payload': {'id': 'c1', 'cwd': '/work/app'}}).encode(),
            json.dumps({'type': 'response_item', 'payload': {'type': 'message', 'role': 'user', 'content': [{'type': 'input_text', 'text': 'Keep this local.'}]}}).encode(),
            b'{malformed',
            json.dumps({'type': 'new_future_event', 'payload': {'data': 'preserve'}}).encode(),
            json.dumps({'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': 'Okay'}]}}).encode(),
        ]) + b'\n'
        parsed = parse_transcript('codex', raw)
        self.assertEqual(parsed.session_id, 'c1')
        self.assertEqual(parsed.project_root, '/work/app')
        self.assertEqual([(m.role, m.text) for m in parsed.messages], [('user', 'Keep this local.'), ('assistant', 'Okay')])
        self.assertEqual(parsed.messages[0].source_offset, len(raw.splitlines(keepends=True)[0]))
        self.assertEqual(len(parsed.warnings), 2)

    def test_parse_claude_jsonl_user_assistant_tool_content(self):
        raw = (json.dumps({'type': 'user', 'sessionId': 'a1', 'cwd': '/repo', 'uuid': 'u1', 'timestamp': '2026-01-01T00:00:00Z', 'message': {'content': [{'type': 'text', 'text': 'First request.'}]}}) + '\n' +
               json.dumps({'type': 'assistant', 'sessionId': 'a1', 'message': {'content': [{'type': 'tool_use', 'name': 'Bash', 'input': {'command': 'echo hi'}}]}}) + '\n').encode()
        parsed = parse_transcript('claude', raw)
        self.assertEqual(parsed.session_id, 'a1')
        self.assertEqual(parsed.project_root, '/repo')
        self.assertEqual(parsed.messages[0].message_ref, 'u1')
        self.assertEqual(parsed.messages[0].text, 'First request.')
        self.assertEqual(parsed.messages[1].role, 'assistant')

    def test_discovery_is_scoped_to_configured_roots_and_skips_escaping_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            codex = base / 'codex'
            claude = base / 'claude'
            outside = base / 'outside.jsonl'
            outside.write_text('{}\n')
            (codex / 'sessions').mkdir(parents=True)
            (codex / 'sessions' / 'a.jsonl').write_text('{}\n')
            (codex / 'sessions' / 'escape.jsonl').symlink_to(outside)
            (claude / 'projects' / 'work').mkdir(parents=True)
            (claude / 'projects' / 'work' / 'b.jsonl').write_text('{}\n')
            cfiles = list(discover_transcripts('codex', {'CODEX_HOME': str(codex)}, base))
            afiles = list(discover_transcripts('claude', {'CLAUDE_CONFIG_DIR': str(claude)}, base))
            self.assertEqual([item.path.name for item in cfiles], ['a.jsonl'])
            self.assertEqual([item.path.name for item in afiles], ['b.jsonl'])

    def test_request_split_preserves_verbatim_segments(self):
        self.assertEqual(split_request_points('Please keep local.\n- Do not upload data.\n-  Preserve full history!'),
                         ['Please keep local.', 'Do not upload data.', 'Preserve full history!'])


if __name__ == '__main__':
    unittest.main()

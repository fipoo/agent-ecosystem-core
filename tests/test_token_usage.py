import json
import tempfile
import unittest
from pathlib import Path

from scripts.token_usage import measure_codex_turn, render_usage, stop_hook_result


def usage_record(session, turn, response, usage, snapshot):
    return {
        "type": "token_usage_record",
        "payload": {
            "session_id": session,
            "turn_id": turn,
            "response_id": response,
            "usage": usage,
            "turn_token_usage": snapshot,
        },
    }


def counters(input_tokens, output_tokens, cached_input_tokens, reasoning_output_tokens, cache_write_input_tokens=0):
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cached_input_tokens": cached_input_tokens,
        "cache_write_input_tokens": cache_write_input_tokens,
        "reasoning_output_tokens": reasoning_output_tokens,
        "total_tokens": input_tokens + output_tokens,
    }


class TokenUsageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name) / "codex"
        self.sessions = self.home / "sessions"
        self.sessions.mkdir(parents=True)
        self.transcript = self.sessions / "session.jsonl"
        self.payload = {
            "hook_event_name": "Stop",
            "session_id": "session-1",
            "turn_id": "turn-1",
            "transcript_path": str(self.transcript),
        }

    def tearDown(self):
        self.temp.cleanup()

    def write_records(self, records):
        self.transcript.write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf-8")

    def test_sums_all_native_responses_and_cross_checks_turn_snapshot(self):
        first = counters(10, 2, 3, 0, 1)
        second = counters(8, 5, 5, 2, 2)
        self.write_records([
            {"type": "event_msg", "payload": {"text": "private prompt fixture"}},
            usage_record("session-1", "older-turn", "old", counters(4, 1, 1, 0), counters(4, 1, 1, 0)),
            usage_record("session-1", "turn-1", "response-1", first, first),
            usage_record("session-1", "turn-1", "response-2", second, counters(18, 7, 8, 2, 3)),
        ])

        result = measure_codex_turn(self.payload, codex_home=self.home)

        self.assertEqual(result, {
            "status": "MEASURED",
            "source": "CODEX_NATIVE_TURN_COUNTERS",
            "input_tokens": 18,
            "output_tokens": 7,
            "cached_input_tokens": 8,
            "cache_write_input_tokens": 3,
            "reasoning_output_tokens": 2,
            "total_tokens": 25,
        })
        self.assertNotIn("private prompt fixture", render_usage(result))

    def test_render_usage_uses_compact_indonesian_number_format(self):
        result = {
            "status": "MEASURED",
            "input_tokens": 2_027_208,
            "output_tokens": 24_652,
            "cached_input_tokens": 1_960_884,
            "cache_write_input_tokens": 0,
            "reasoning_output_tokens": 20_454,
            "total_tokens": 2_051_860,
        }

        self.assertEqual(
            render_usage(result),
            "AEC token usage — input 2.027.208; output 24.652; cached input 1.960.884; "
            "cache-write input 0; reasoning output 20.454; total 2.051.860 token.",
        )

    def test_mismatch_with_turn_snapshot_fails_closed(self):
        response = counters(10, 2, 3, 0)
        self.write_records([usage_record("session-1", "turn-1", "response-1", response,
                                         counters(11, 2, 3, 0))])
        self.assertEqual(measure_codex_turn(self.payload, codex_home=self.home)["status"], "UNMEASURED")
        self.assertIn("DO_NOT_MATCH", measure_codex_turn(self.payload, codex_home=self.home)["reason"])

    def test_unknown_counter_shape_is_unmeasured(self):
        self.write_records([{
            "type": "token_usage_record",
            "payload": {"session_id": "session-1", "turn_id": "turn-1", "response_id": "r1",
                        "usage": {"input_tokens": 2}, "turn_token_usage": {"input_tokens": 2}},
        }])
        self.assertEqual(measure_codex_turn(self.payload, codex_home=self.home)["reason"],
                         "TOKEN_RECORD_SCHEMA_UNSUPPORTED")

    def test_duplicate_response_is_not_double_counted(self):
        record = usage_record("session-1", "turn-1", "same", counters(10, 2, 3, 0), counters(10, 2, 3, 0))
        self.write_records([record, record])
        result = measure_codex_turn(self.payload, codex_home=self.home)
        self.assertEqual(result["status"], "MEASURED")
        self.assertEqual(result["total_tokens"], 12)

    def test_unavailable_optional_counter_is_not_reported_as_zero(self):
        response = counters(10, 2, 3, 0)
        snapshot = dict(response)
        response.pop("cache_write_input_tokens")
        snapshot.pop("cache_write_input_tokens")
        self.write_records([usage_record("session-1", "turn-1", "response-1", response, snapshot)])

        result = measure_codex_turn(self.payload, codex_home=self.home)

        self.assertEqual(result["status"], "MEASURED")
        self.assertIsNone(result["cache_write_input_tokens"])
        self.assertIn("cache-write input not exposed", render_usage(result))

    def test_transcript_outside_codex_home_is_refused(self):
        other = Path(self.temp.name) / "outside.jsonl"
        other.write_text("{}\n", encoding="utf-8")
        self.payload["transcript_path"] = str(other)
        self.assertEqual(measure_codex_turn(self.payload, codex_home=self.home)["reason"],
                         "TRANSCRIPT_OUTSIDE_CODEX_HOME")

    def test_symlinked_transcript_is_refused(self):
        target = self.sessions / "real.jsonl"
        target.write_text("{}\n", encoding="utf-8")
        self.transcript.symlink_to(target)
        self.assertEqual(measure_codex_turn(self.payload, codex_home=self.home)["reason"],
                         "TRANSCRIPT_SYMLINK_REFUSED")

    def test_malformed_native_record_is_unmeasured_without_echoing_data(self):
        self.transcript.write_text('{"type":"token_usage_record", broken prompt text\n', encoding="utf-8")
        result = measure_codex_turn(self.payload, codex_home=self.home)
        self.assertEqual(result["reason"], "TOKEN_RECORD_MALFORMED")
        self.assertNotIn("broken prompt text", render_usage(result))

    def test_stop_hook_reports_only_for_completed_turn_and_never_blocks(self):
        self.assertIsNone(stop_hook_result({"hook_event_name": "UserPromptSubmit"}, codex_home=self.home))
        self.write_records([])
        result = stop_hook_result(self.payload, codex_home=self.home)
        self.assertEqual(set(result), {"systemMessage"})
        self.assertIn("UNMEASURED", result["systemMessage"])
        self.assertNotIn("decision", result)
        self.assertNotIn("additionalContext", result)

    def test_missing_turn_identity_is_unmeasured(self):
        self.write_records([])
        payload = dict(self.payload, turn_id=None)
        self.assertEqual(measure_codex_turn(payload, codex_home=self.home)["reason"], "SESSION_OR_TURN_ID_MISSING")


if __name__ == "__main__":
    unittest.main()

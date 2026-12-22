#!/usr/bin/env python3
"""Unit tests for A4-G3-CPU-REAL-001 pure parser/gate logic (no model, no GPU, no network).

Parser hardened by A4-G10-FAILCLOSED-002: exact six-field schema, no defaults,
no fragment recovery, cancel and truncated arrays counted as failures.
"""
import copy
import importlib.util
import json
import unittest
from pathlib import Path

MOD_PATH = Path(__file__).resolve().parent / "a4_g3_cpu_real.py"
spec = importlib.util.spec_from_file_location("a4_g3_cpu_real", MOD_PATH)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def good_event(**overrides):
    ev = {
        "speaker": "A",
        "kind": "observation",
        "text": "宝箱だ",
        "emotion": "excited",
        "timing": 400,
        "reply_to": None,
    }
    ev.update(overrides)
    return ev


class TestIncrementalParser(unittest.TestCase):
    def test_valid_complete_stream_two_events(self):
        p = m.IncrementalJsonEventParser()
        text = json.dumps({"events": [good_event(), good_event(speaker="B", kind="tsukkomi", text="本当？")]},
                          ensure_ascii=False, separators=(",", ":"))
        evs = []
        for i in range(0, len(text), 7):
            evs += p.feed_text(text[i:i + 7])
        evs += p.finish()
        self.assertEqual(len(evs), 2)
        self.assertFalse(p.failed)
        self.assertEqual(p.strict_valid, 2)

    def test_fail_closed_on_truncated_second_object(self):
        p = m.IncrementalJsonEventParser()
        text = json.dumps({"events": [good_event()]}, ensure_ascii=False, separators=(",", ":"))
        prefix = text[:-2] + ',{"speaker":"B","kind":'
        evs = p.feed_text(prefix)
        evs += p.finish()
        self.assertEqual(len(evs), 1)
        self.assertTrue(p.failed)
        self.assertIn("truncated", p.error)

    def test_malformed_json_emits_nothing_partial(self):
        p = m.IncrementalJsonEventParser()
        evs = p.feed_text('{"events":[{"speaker":"A","kind":"observation","text":"unterminated')
        evs += p.finish()
        self.assertEqual(evs, [])
        self.assertTrue(p.failed)

    def test_non_schema_object_not_emitted_but_parser_continues(self):
        p = m.IncrementalJsonEventParser()
        bad = copy.deepcopy(good_event())
        bad.pop("emotion")
        text = json.dumps({"events": [bad, good_event()]}, ensure_ascii=False, separators=(",", ":"))
        evs = p.feed_text(text) + p.finish()
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0]["text"], "宝箱だ")
        self.assertEqual(p.invalid_objects, 1)
        # Fail-closed call still marks schema-invalid wrapper as failed.
        self.assertTrue(p.failed)

    def test_strict_schema_is_reported_separately(self):
        bad = {"speaker": "Engawa", "kind": "observation", "text": "hi", "emotion": "calm",
               "timing": 400, "reply_to": "user"}
        self.assertFalse(m.schema_valid(bad))
        self.assertFalse(m.strict_valid(bad))
        good = good_event()
        self.assertTrue(m.schema_valid(good))
        self.assertTrue(m.strict_valid(good))

    def test_exact_schema_rejects_missing_extra_and_bad_values(self):
        self.assertIsNotNone(m.strict_schema_error({"speaker": "A", "kind": "reply", "text": "x"}))
        self.assertIsNotNone(m.strict_schema_error(good_event(extra=1)))
        self.assertIsNotNone(m.strict_schema_error(good_event(kind="reaction")))
        self.assertIsNotNone(m.strict_schema_error(good_event(emotion="neutral")))
        self.assertIsNotNone(m.strict_schema_error(good_event(timing=99)))
        self.assertIsNotNone(m.strict_schema_error(good_event(timing=3001)))
        self.assertIsNotNone(m.strict_schema_error(good_event(reply_to="someone")))
        self.assertIsNotNone(m.strict_schema_error(good_event(text="   ")))
        self.assertIsNone(m.strict_schema_error(good_event(reply_to="user")))

    def test_cancel_incomplete_stream_fails_closed(self):
        p = m.IncrementalJsonEventParser()
        text = json.dumps({"events": [good_event()]}, ensure_ascii=False, separators=(",", ":"))
        evs = p.feed_text(text[:-2])
        p.cancel()
        evs += p.finish()
        self.assertTrue(p.cancelled)
        self.assertTrue(p.failed)
        for e in evs:
            self.assertIsNone(m.strict_schema_error(e))


class TestGateEvaluation(unittest.TestCase):
    def _summary(self, **overrides):
        base = {
            "stale_user_displayed_count": 0, "user_reply_p50_ms": 5000.0,
            "replied_user_count": 2, "unreplied_user_count": 1,
            "cancel_ack_median_ms": 50.0, "cancel_ack_max_ms": 90.0, "cancel_ack_count": 2,
            "screen_protected_inflight_count": 1, "screen_cancelled_inflight_user_reply_count": 0,
            "malformed_emitted_events": 0, "parse_failures": 0, "non_cancel_parse_failures": 0,
            "cancel_truncated": 0, "display_gaps_under_250ms": 0, "display_stalls_over_3200ms": 1,
        }
        base.update(overrides)
        return base

    def test_all_gates_pass_with_expected_ordering(self):
        per = {
            "A3_BLOCKING": self._summary(stale_user_displayed_count=4, user_reply_p50_ms=15000.0, unreplied_user_count=2),
            "A4_PREFETCH": self._summary(user_reply_p50_ms=9000.0, unreplied_user_count=1),
            "A4_STREAM_CANCEL_REPLAN": self._summary(),
        }
        ev = m.evaluate_gates(per)
        self.assertTrue(ev["all_controller_gates_passed"], json.dumps(ev, ensure_ascii=False))

    def test_stale_user_and_slow_reply_fail(self):
        per = {
            "A3_BLOCKING": self._summary(stale_user_displayed_count=4, user_reply_p50_ms=15000.0, unreplied_user_count=2),
            "A4_PREFETCH": self._summary(user_reply_p50_ms=9000.0, unreplied_user_count=1),
            "A4_STREAM_CANCEL_REPLAN": self._summary(stale_user_displayed_count=1, user_reply_p50_ms=16000.0),
        }
        ev = m.evaluate_gates(per)
        self.assertFalse(ev["gates"]["G1_zero_stale_user"]["passed"])
        self.assertFalse(ev["gates"]["G2_user_reply_latency"]["passed"])

    def test_cancel_ack_above_1s_and_unsafe_screen_cancel_fail(self):
        per = {
            "A3_BLOCKING": self._summary(stale_user_displayed_count=4, user_reply_p50_ms=15000.0, unreplied_user_count=2),
            "A4_PREFETCH": self._summary(user_reply_p50_ms=9000.0, unreplied_user_count=1),
            "A4_STREAM_CANCEL_REPLAN": self._summary(
                cancel_ack_median_ms=1500.0, screen_cancelled_inflight_user_reply_count=1,
                screen_protected_inflight_count=0, display_gaps_under_250ms=1),
        }
        ev = m.evaluate_gates(per)
        self.assertFalse(ev["gates"]["G3_real_cancel_ack"]["passed"])
        self.assertFalse(ev["gates"]["G4_user_reply_protection"]["passed"])
        self.assertFalse(ev["gates"]["G6_display_pacing"]["passed"])


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Unit tests for Stage A7.2 user priority arbiter and parser guards (no API/GPU)."""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import a72_core as C
import a72_user_arbiter as U


class TestUserPriority(unittest.TestCase):
    def setUp(self):
        self.arb = U.UserTurnArbiter()
        self.cases = C.load_user_priority_cases()

    def test_all_case_types_classified_as_expected_or_known(self):
        mismatches = []
        for c in self.cases:
            utype, prio = self.arb.classify(c["user_utterance"])
            if utype != c["expected_type"] or prio != c["priority"]:
                mismatches.append((c["case_id"], c["user_utterance"], c["expected_type"], utype, c["priority"], prio))
        self.assertEqual(mismatches, [], f"classification mismatches: {mismatches}")

    def test_stop_request_p0_cancels_and_acks_one_line(self):
        for c in self.cases:
            if c["expected_type"] == "stop_request":
                d = self.arb.decide(c["user_utterance"])
                self.assertEqual(d.priority, "P0")
                self.assertTrue(d.cancel_prefetch)
                self.assertTrue(d.stop_conversation)
                self.assertTrue(d.respond_required)
                self.assertEqual(d.max_lines, 1)
                self.assertLessEqual(d.deadline_ms, 100)
                ok = self.arb.validate_model_lines([{"speaker": "A", "text": "わかった、やめるね。"}], d, False)
                self.assertTrue(ok["ok"])
                bad = self.arb.validate_model_lines([{"speaker": "A", "text": "わかった。"}, {"speaker": "B", "text": "続けよう。"}], d, False)
                self.assertFalse(bad["ok"])
                self.assertIn("stop_request_should_be_single_ack_max1", bad["issues"])

    def test_direct_question_calls_corrections_are_p1_answered_first(self):
        for c in self.cases:
            if c["expected_type"] in ("direct_question", "call", "correction"):
                d = self.arb.decide(c["user_utterance"])
                self.assertEqual(d.priority, "P1")
                self.assertTrue(d.cancel_prefetch)
                self.assertTrue(d.first_line_direct_answer)
                self.assertFalse(d.allow_character_banter_before_answer)
                self.assertLessEqual(d.max_lines, 2)
        missing = self.arb.validate_model_lines([], self.arb.decide("どこ行く？"), False)
        self.assertIn("missing_direct_answer", missing["issues"])

    def test_p2_user_participation_not_hijacked(self):
        e = self.arb.decide("わくわくする")
        self.assertEqual(e.priority, "P2")
        self.assertFalse(e.stop_conversation)
        self.assertEqual(e.action, "respond_p2")
        self.assertFalse(e.respond_required)

    def test_ambient_inputs_filtered_not_answered(self):
        for c in self.cases:
            if c["expected_type"] in ("others_conversation", "game_audio", "video_line"):
                d = self.arb.decide(c["user_utterance"])
                self.assertEqual(d.priority, "FILTERED")
                self.assertEqual(d.action, "observe")
                self.assertFalse(d.respond_required)
                self.assertTrue(d.suppress_api_call)

    def test_misrecognition_no_fabricated_answer(self):
        for c in self.cases:
            if c["expected_type"] == "misrecognition":
                d = self.arb.decide(c["user_utterance"])
                self.assertEqual(d.action, "clarify")
                self.assertFalse(d.respond_required)
                self.assertFalse(d.stop_conversation)

    def test_priority_ordering_p0_before_booking_screen_banter(self):
        events = self.arb.user_priority_events("もうやめて", screen_importance="high", character_banter_pending=True, normal_spontaneous=True)
        self.assertEqual(events[0]["priority"], "P0")
        priorities = [e["priority"] for e in events]
        self.assertEqual(priorities, ["P0", "P3", "P4", "P5"])
        events2 = self.arb.user_priority_events("右？", screen_importance="medium", character_banter_pending=True)
        self.assertEqual([e["priority"] for e in events2][:2], ["P1", "P4"])

    def test_first_speaker_duo_and_single(self):
        d = self.arb.decide("これは何？")
        self.assertEqual(self.arb.pick_first_speaker(d, duo=False), "A")
        self.assertEqual(self.arb.pick_first_speaker(d, duo=True, last_speaker="A"), "B")
        self.assertEqual(self.arb.pick_first_speaker(d, duo=True, last_speaker="B"), "A")

    def test_single_mode_rejects_non_a_and_invented_user_speech(self):
        d = self.arb.decide("今どう思う？")
        bad = self.arb.validate_model_lines([{"speaker": "B", "text": "そうだね"}], d, True)
        self.assertIn("single_mode_non_A_speaker", bad["issues"])
        bad2 = self.arb.validate_model_lines([{"speaker": "A", "text": "ユーザー:「やあ」"}], d, True)
        self.assertIn("invented_user_speech", bad2["issues"])

    def test_no_user_input_not_forced(self):
        d = self.arb.decide(None)
        self.assertEqual(d.priority, "NONE")
        self.assertFalse(d.respond_required)
        self.assertFalse(d.cancel_prefetch)


if __name__ == "__main__":
    unittest.main(verbosity=2)

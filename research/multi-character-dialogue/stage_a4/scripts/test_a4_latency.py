#!/usr/bin/env python3
"""Unit tests for A4 latency benchmark core/parsers/scheduler (CPU only; no GPU/API)."""
from __future__ import annotations
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C


class TestParsers(unittest.TestCase):
    def test_json_min_streaming_complete(self):
        p = C.make_parser("json_min")
        full = '{"e":[{"s":"A","t":"足場が崩れた！"},{"s":"B","t":"下が危ないぞ。"}]}'
        got = []
        for ch in [full[:12], full[12:30], full[30:]]:
            got += p.feed(ch)
        self.assertEqual([e["speaker"] for e in got], ["A", "B"])
        r = p.finalize(hit_cap=False)
        self.assertTrue(r["strict_parse_valid"])
        self.assertTrue(r["strict_success"])
        self.assertEqual(r["meaningful_count"], 2)

    def test_json_min_truncated_is_not_repaired(self):
        p = C.make_parser("json_min")
        p.feed('{"e":[{"s":"A","t":"足場が崩れた！"},{"s":"B","t":"下が危ない')
        r = p.finalize(hit_cap=True)
        self.assertFalse(r["strict_parse_valid"])
        self.assertFalse(r["strict_success"])
        self.assertTrue(r["hit_cap"])
        self.assertEqual(len(r["events"]), 1)

    def test_json_min_single_utterance_not_success(self):
        p = C.make_parser("json_min")
        p.feed('{"e":[{"s":"A","t":"足場が崩れた！"}]}')
        r = p.finalize(hit_cap=False)
        self.assertTrue(r["strict_parse_valid"])
        self.assertFalse(r["strict_success"])  # <2 meaningful utterances

    def test_ndjson_streaming_and_truncated_tail(self):
        p = C.make_parser("ndjson")
        got = p.feed('{"s":"A","t":"まずい、崩れる！"}\n{"s":"B","t":"走って！')
        self.assertEqual(len(got), 1)
        r = p.finalize(hit_cap=True)
        self.assertFalse(r["strict_parse_valid"])
        self.assertFalse(r["strict_success"])
        self.assertEqual(len(r["events"]), 1)

    def test_ndjson_success(self):
        p = C.make_parser("ndjson")
        p.feed('{"s":"A","t":"まずい、崩れる！"}\n{"s":"B","t":"走って！"}\n')
        r = p.finalize(hit_cap=False)
        self.assertTrue(r["strict_parse_valid"])
        self.assertTrue(r["strict_success"])

    def test_custom_streaming(self):
        p = C.make_parser("custom")
        got = []
        got += p.feed("A|足場が崩れた！\n")
        got += p.feed("B|下が危ないってば。\n")
        self.assertEqual([(e["speaker"], e["text"]) for e in got],
                         [("A", "足場が崩れた！"), ("B", "下が危ないってば。")])
        r = p.finalize(hit_cap=False)
        self.assertTrue(r["strict_success"])

    def test_custom_truncated_incomplete_tail_rejected(self):
        p = C.make_parser("custom")
        got = p.feed("A|足場が崩れた！\nB|下が危ないってば、")
        self.assertEqual(len(got), 1)
        r = p.finalize(hit_cap=True)
        self.assertFalse(r["strict_success"])
        self.assertEqual(len(r["events"]), 1)

    def test_custom_rejects_json_or_bullets(self):
        p = C.make_parser("custom")
        p.feed('A|{"s":"A","t":"だめ"}\n')
        r = p.finalize(hit_cap=False)
        self.assertFalse(r["strict_success"])
        self.assertEqual(len(r["events"]), 0)


class TestMeaningfulness(unittest.TestCase):
    def test_fillers_rejected(self):
        for t in ["", "あ", "うん", "うん。", "なるほど", "……", "！？", "<本文>", "短い発言", "本文"]:
            self.assertFalse(C.is_meaningful_utterance(t), t)
        for t in ["足場が崩れた！", "今の魚、大きかった？", "まずい、下が崩れる"]:
            self.assertTrue(C.is_meaningful_utterance(t), t)

    def test_completeness(self):
        self.assertTrue(C.text_is_semantically_complete("足場が崩れた！"))
        self.assertTrue(C.text_is_semantically_complete("今の魚、大きかった？"))
        self.assertTrue(C.text_is_semantically_complete("やばい"))
        self.assertFalse(C.text_is_semantically_complete("下が危ないってば、"))
        self.assertFalse(C.text_is_semantically_complete("下が危な"))
        self.assertFalse(C.text_is_semantically_complete("これは"))
        self.assertFalse(C.text_is_semantically_complete("開いた「扉"))


class TestMetadataAndScheduler(unittest.TestCase):
    def setUp(self):
        self.events = [
            {"speaker": "A", "text": "足場が崩れた！", "meaningful": True, "complete": True},
            {"speaker": "B", "text": "下が危ないってば。", "meaningful": True, "complete": True},
            {"speaker": "A", "text": "急いで戻ろう。", "meaningful": True, "complete": True},
        ]

    def test_local_metadata_no_llm(self):
        md = C.infer_local_metadata("足場が崩れた！", "A", {"tension": 9})
        self.assertEqual(md["source"], "local_rules_v1_no_llm")
        self.assertIn(md["emotion"], ("tense", "excited", "amused", "calm"))
        self.assertTrue(150 <= md["gap_ms"] <= 600)
        self.assertTrue(md["expires_on_screen_change"])
        self.assertGreater(md["display_ms"], 0)

    def test_display_gap_target(self):
        # All ready immediately -> display gaps must be within 150..600ms.
        sched = C.schedule_display(self.events, [0, 0, 0])
        self.assertEqual(len(sched["display_gaps_actual_ms"]), 2)
        for g in sched["display_gaps_actual_ms"]:
            self.assertTrue(150 <= g <= 600, g)
        self.assertEqual(sched["gap_within_target_rate"], 1.0)

    def test_slow_arrival_recorded(self):
        sched = C.schedule_display(self.events, [0, 1200, 2500])
        self.assertEqual(sched["display_times_ms"][1], 1200)
        self.assertGreater(sched["display_gaps_actual_ms"][0], 600)
        self.assertLess(sched["gap_within_target_rate"], 1.0)

    def test_quality_repetition_and_user_reply(self):
        sc = C.SCENARIOS[1]
        fake = {"events": [
            {"speaker": "A", "text": "今2位だよ！", "meaningful": True},
            {"speaker": "B", "text": "今2位だよ！", "meaningful": True},
        ]}
        q = C.quality_heuristics(fake, sc)
        self.assertTrue(q["user_reply_heuristic"])
        self.assertTrue(q["repetition_flag"])

    def test_percentile(self):
        self.assertEqual(C.percentile([1, 2, 3, 4, 5], 50), 3.0)
        self.assertAlmostEqual(C.percentile([1, 2, 3, 4, 5], 95), 4.8)
        self.assertIsNone(C.percentile([], 50))

    def test_summary_stratified(self):
        rows = [
            {"cap": 24, "format": "custom", "mode": "duo", "first_meaningful_ms": 500, "full_generation_ms": 1500, "strict_success": True, "failure": False, "timeout": False, "gap_within_target_rate": 1.0, "user_question_present": False, "screen_grounded_heuristic": True, "repetition_flag": False, "mean_chars": 12},
            {"cap": 24, "format": "custom", "mode": "duo", "first_meaningful_ms": 1200, "full_generation_ms": 3500, "strict_success": False, "failure": True, "timeout": True, "gap_within_target_rate": 0.0, "user_question_present": False, "screen_grounded_heuristic": False, "repetition_flag": True, "mean_chars": 10},
        ]
        s = C.summarize(rows)
        self.assertEqual(s["overall"]["n"], 2)
        self.assertEqual(s["overall"]["failures"], 1)
        self.assertIn("cap=24|fmt=custom|mode=duo", s["by_config"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

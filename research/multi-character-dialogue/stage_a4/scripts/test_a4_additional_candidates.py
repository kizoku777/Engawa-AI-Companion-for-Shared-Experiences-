#!/usr/bin/env python3
"""CPU unit tests for A4-E2 additional candidates (no GPU/model/API)."""
from __future__ import annotations
import sys
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C
import run_a4_e2_bench as E2
import run_a4_constrained_packages as CP
import run_a4_speculative_probe as SP


class TestConstrainedSchema(unittest.TestCase):
    def test_minimal_schema_mode(self):
        duo = CP.minimal_schema("duo")
        single = CP.minimal_schema("single")
        e_duo = duo["properties"]["e"]
        self.assertEqual(e_duo["minItems"], 2)
        self.assertEqual(e_duo["maxItems"], 4)
        self.assertEqual(e_duo["items"]["properties"]["s"]["enum"], ["A", "B"])
        self.assertEqual(single["properties"]["e"]["items"]["properties"]["s"]["enum"], ["A"])
        self.assertFalse(duo["additionalProperties"])
        self.assertEqual(duo["properties"]["e"]["items"]["properties"]["t"]["maxLength"], 30)

    def test_constrained_prompt_has_ignore_schema_once(self):
        sys_text, user_text = CP.constrained_prompt(C.SCENARIOS[0], "duo")
        full = sys_text + "\n" + user_text
        self.assertEqual(full.count("【厳密スキーマ】"), 1)
        self.assertEqual(full.count(C.FORMAT_INSTRUCTIONS["json_min"]), 1)

    def test_summarize_parse_failure(self):
        rows = [
            {"backend": "xgrammar", "cap": 48, "mode": "duo", "parse_failure": False, "strict_success": True, "failure": False, "timeout": False, "hit_cap": False, "eos_hit": True, "tokens_out": 30, "first_meaningful_ms": 400, "full_generation_ms": 1200, "mask_ms": 5, "screen_grounded_heuristic": True, "repetition_flag": False},
            {"backend": "xgrammar", "cap": 48, "mode": "duo", "parse_failure": True, "strict_success": False, "failure": True, "timeout": True, "hit_cap": False, "eos_hit": False, "tokens_out": 48, "first_meaningful_ms": None, "full_generation_ms": 8000, "mask_ms": 4, "screen_grounded_heuristic": False, "repetition_flag": False},
        ]
        s = CP.summarize(rows)
        self.assertEqual(s["by_backend"]["xgrammar"]["parse_failure_rate"], 0.5)
        self.assertIsNotNone(s["reference_schema_fsm_prior"])


class FakeParallelEngine:
    model_name = "dummy"
    gpu_name = "fake"
    def __init__(self, ready1=500.0, ready2=900.0, strict2=True):
        self.ready1, self.ready2, self.strict2 = ready1, ready2, strict2
        self.calls = []
    def generate_request(self, scenario, fmt, cap, mode, seed, **kw):
        self.calls.append((scenario["id"], scenario.get("screen", {}).get("event")))
        if len(self.calls) == 1:
            return {
                "schema": "engawa-a4-latency-v1", "model": "dummy", "scenario_id": scenario["id"], "mode": mode,
                "full_generation_ms": self.ready1, "first_meaningful_ms": self.ready1 * 0.4, "tokens_out": 20,
                "strict_success": True, "timeout": False, "error": None, "raw": "A|古い画面だよ。\nB|どうする？",
                "events": [{"speaker": "A", "text": "古い画面だよ。", "meaningful": True, "complete": True}, {"speaker": "B", "text": "どうする？", "meaningful": True, "complete": True}],
                "screen": scenario.get("screen", {}), "history": scenario.get("history", []),
                "quality": {"screen_grounded_heuristic": True, "repetition_flag": False, "user_reply_heuristic": None, "mean_chars": 10},
                "display_times_ms": [200.0], "display_gaps_actual_ms": [], "gap_within_target_rate": None,
            }
        return {
            "schema": "engawa-a4-latency-v1", "model": "dummy", "scenario_id": scenario["id"], "mode": mode,
            "full_generation_ms": self.ready2, "first_meaningful_ms": self.ready2 * 0.4, "tokens_out": 24,
            "strict_success": self.strict2, "timeout": False, "error": None, "raw": "A|新しい画面だ！\nB|今がチャンス。",
            "events": [{"speaker": "A", "text": "新しい画面だ！", "meaningful": True, "complete": True}, {"speaker": "B", "text": "今がチャンス。", "meaningful": True, "complete": True}],
            "screen": scenario.get("screen", {}), "history": scenario.get("history", []),
            "quality": {"screen_grounded_heuristic": True, "repetition_flag": False, "user_reply_heuristic": None, "mean_chars": 10},
            "display_times_ms": [200.0], "display_gaps_actual_ms": [], "gap_within_target_rate": None,
        }


class TestParallelPolicies(unittest.TestCase):
    def args(self):
        return types.SimpleNamespace(cap=64, timeout_s=8.0, temperature=0.75, top_p=0.9, parallel_playback_ms=1500.0)

    def test_latest_selects_newer_and_no_stale(self):
        eng = FakeParallelEngine(ready1=500, ready2=900)
        rec = E2.run_parallel_policy(eng, C.SCENARIOS[0], "duo", self.args(), seed=1, idx=0, policy="latest")
        self.assertEqual(rec["e2_method"], "H_parallel_latest")
        self.assertFalse(rec["stale_selection"])
        self.assertTrue(rec["screen_match_at_boundary"])
        self.assertEqual(rec["selected_ready_ms"], 1400.0)
        self.assertEqual(rec["inter_utterance_silence_ms"], 0.0)
        self.assertTrue(rec["method_success"])
        self.assertEqual(rec["calls"], 2)
        self.assertEqual(rec["tokens_total"], 44)
        self.assertEqual(rec["selected_candidate"], "candidate_B_newer_screen")

    def test_oldest_is_stale(self):
        eng = FakeParallelEngine(ready1=500, ready2=1300)
        rec = E2.run_parallel_policy(eng, C.SCENARIOS[0], "duo", self.args(), seed=1, idx=0, policy="oldest")
        self.assertEqual(rec["e2_method"], "I_parallel_oldest")
        self.assertTrue(rec["stale_selection"])
        self.assertFalse(rec["screen_match_at_boundary"])
        self.assertFalse(rec["method_success"])
        self.assertEqual(rec["inter_utterance_silence_ms"], 0.0)

    def test_latest_waits_when_newest_not_ready(self):
        eng = FakeParallelEngine(ready1=1000, ready2=1800)  # c2_ready=2800 > boundary 1500
        rec = E2.run_parallel_policy(eng, C.SCENARIOS[0], "duo", self.args(), seed=1, idx=0, policy="latest")
        self.assertEqual(rec["inter_utterance_silence_ms"], 1300.0)
        self.assertEqual(rec["first_visible_ms"], 2800.0)
        self.assertFalse(rec["stale_selection"])

    def test_random_deterministic(self):
        eng1 = FakeParallelEngine(ready1=500, ready2=900)
        eng2 = FakeParallelEngine(ready1=500, ready2=900)
        r1 = E2.run_parallel_policy(eng1, C.SCENARIOS[0], "duo", self.args(), seed=3, idx=0, policy="random")
        r2 = E2.run_parallel_policy(eng2, C.SCENARIOS[0], "duo", self.args(), seed=3, idx=0, policy="random")
        self.assertEqual(r1["selected_candidate"], r2["selected_candidate"])
        self.assertEqual(r1["e2_method"], "J_parallel_random")

    def test_summary_stale_selection_metric(self):
        eng = FakeParallelEngine()
        h = E2.run_parallel_policy(eng, C.SCENARIOS[0], "duo", self.args(), seed=1, idx=0, policy="latest")
        i = E2.run_parallel_policy(FakeParallelEngine(), C.SCENARIOS[0], "duo", self.args(), seed=1, idx=0, policy="oldest")
        s = E2.summarize_e2([h, i])
        self.assertEqual(s["by_method"]["H_parallel_latest"]["stale_selection_rate"], 0.0)
        self.assertEqual(s["by_method"]["I_parallel_oldest"]["stale_selection_rate"], 1.0)
        self.assertEqual(s["by_method"]["I_parallel_oldest"]["mean_inter_utterance_silence_ms"], 0.0)


class TestSpeculativeProbeMetadata(unittest.TestCase):
    def test_license_policy(self):
        by_repo = {c["repo"]: c for c in SP.DRAFT_HEADS}
        self.assertTrue(by_repo["thoughtworks/Qwen3-8B-Eagle3"]["eligible"])
        self.assertTrue(by_repo["RedHatAI/Qwen3-8B-speculator.eagle3"]["eligible"])
        self.assertFalse(by_repo["AngelSlim/Qwen3-4B_eagle3"]["eligible"])
        self.assertFalse(by_repo["AngelSlim/Qwen3-8B_eagle3"]["eligible"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

from __future__ import annotations

import json
import unittest
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]
RES = RESEARCH_DIR / "results"


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


class ResultIntegrityTest(unittest.TestCase):
    def test_nemotron_results(self):
        j = load(RES / "nemotron" / "eval_summary.json")
        self.assertEqual(j["accuracy_mode"]["n_flat"], 538)
        self.assertEqual(j["accuracy_mode"]["n_references"], 538)
        acc = j["accuracy_mode"]["by_axis"]
        self.assertAlmostEqual(acc["humor_reaction"]["test"]["accuracy"], 0.8708333333333333, places=5)
        self.assertAlmostEqual(acc["humor_reaction"]["stage12_derived_test"]["decision_accuracy_4class"], 0.9166666666666666, places=5)
        self.assertEqual(acc["humor_reaction"]["stage12_derived_test"]["raw_joke_on_disallowed"], 0)
        self.assertEqual(acc["api_route"]["routing_test"]["raw_hold_violations"], 1)
        self.assertEqual(acc["api_route"]["routing_test"]["guard_enforced_hold_violations"], 0)
        self.assertEqual(acc["body_animation"]["test"]["accuracy"], 0.3)
        self.assertTrue(all(v["eligible_for_distillation"] is False for v in j["distillation_eligibility"].values()))
        self.assertAlmostEqual(j["mode_comparison"]["choice_agreement"], 0.9089219330855018, places=5)

    def test_glimmer_results(self):
        s = load(RES / "glimmer" / "screen_eval.json")
        self.assertEqual(s["n_test"], 79)
        self.assertEqual(s["glimmer"]["n"], 79)
        self.assertEqual(s["glimmer"]["parse_errors"], 0)
        self.assertAlmostEqual(s["glimmer"]["category_accuracy"], 0.8860759493670886, places=5)
        self.assertAlmostEqual(s["glimmer"]["title_accuracy"], 0.6329113924050633, places=5)
        c = s["matched_comparisons"]["C_ax_ocr_title_rules"]
        self.assertEqual(c["n_matched"], 79)
        self.assertLess(c["title_correct"]["diff"], -0.2)
        v = load(RES / "glimmer" / "video_eval.json")
        self.assertEqual(v["n_items"], 36)
        self.assertEqual(v["overall"]["n_answerable"], 24)
        self.assertEqual(v["overall"]["n_unanswerable"], 12)
        self.assertAlmostEqual(v["overall"]["answer_accuracy"], 2 / 3, places=5)
        self.assertEqual(v["overall"]["abstention_recall_unanswerable"], 1.0)
        self.assertEqual(v["input_usage"]["n_items_with_parse_error"], 3)
        e = v["matched_stage15_methods"]["stage15_E_same_qids"]
        self.assertEqual(e["answer_accuracy"], 0.9166666666666666)

    def test_state_and_capacity(self):
        st = load(RESEARCH_DIR / "RESEARCH_STATE.json")
        self.assertEqual(st["status"], "pilot_completed_no_distillation")
        self.assertEqual(st["compute"]["cu_consumed_cu"], 2.93)
        self.assertLessEqual(st["compute"]["cu_consumed_cu"], st["compute"]["pilot_cap_cu"])
        self.assertGreaterEqual(st["compute"]["balance_after_stop_cu"], st["compute"]["reserve_floor_cu"])
        self.assertEqual(st["adopted_models"], [])
        self.assertTrue(st["compute"]["own_session_stopped"])
        self.assertFalse(st["compute"]["gpu_allocated"] is False)
        rows = (RESEARCH_DIR / "CAPACITY_ACCURACY_TRADEOFF.csv").read_text(encoding="utf-8")
        self.assertIn("NOT_TRAINED_TEACHER_NOT_SUPERIOR", rows)
        self.assertNotIn("EXECUTED_PILOT_CAPACITY_SWEEP", rows)

    def test_teacher_weights_absent(self):
        big = []
        for ext in ("*.gguf", "*.safetensors", "*.bin", "*.pt", "*.pth"):
            big.extend(RESEARCH_DIR.rglob(ext))
        self.assertEqual(big, [])


if __name__ == "__main__":
    unittest.main()

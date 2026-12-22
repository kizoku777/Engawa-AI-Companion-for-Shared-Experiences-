#!/usr/bin/env python3
"""CPU-only tests for the G18 fallback feasibility audit (no GPU/model inference/API)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_g18_cpu_feasibility as F  # noqa: E402


class TestG18CpuFeasibility(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prereg = json.loads(F.PREREG_PATH.read_text(encoding="utf-8"))
        cls.results = json.loads(F.DEFAULT_OUT.read_text(encoding="utf-8"))

    def test_prereg_and_provenance(self):
        self.assertEqual(self.prereg["goal_id"], "G18")
        self.assertFalse(self.prereg["research_evidence"])
        self.assertIn("15m", self.prereg["primary_failure"]["reason"])
        self.assertIn("CPU-only", self.prereg["alternative_method"])
        p1 = self.results["predictions"]["P1_provenance"]
        self.assertTrue(p1["passed"])
        self.assertEqual(p1["actual"]["teacher_sha256"], self.prereg["data_sources"]["e1_teacher_jsonl"]["sha256"])
        self.assertEqual(self.results["data_provenance"]["e1_teacher_jsonl_sha256"], p1["actual"]["teacher_sha256"])
        self.assertEqual(self.results["prereg_sha256"], F.sha256_file(F.PREREG_PATH))

    def test_e1_baseline_capacity_and_infeasibility(self):
        e1 = self.results["e1_measured_projection"]
        self.assertEqual(e1["records"], 72)
        self.assertEqual(e1["tokens_out"], 23364)
        self.assertAlmostEqual(e1["baseline_tok_per_sec"], 13.8077, places=3)
        self.assertEqual(e1["max_tokens_in_3000ms_at_baseline"], 41)
        self.assertEqual(e1["max_tokens_in_1000ms_at_baseline"], 13)
        self.assertEqual(e1["tokens_over_41_count"], 72)
        self.assertEqual(e1["projected_under_3000ms_rate"], 0.0)
        self.assertGreater(e1["projected_decode_only_ms_p50"], 20000)
        self.assertGreater(e1["projected_decode_only_ms_p95"], 30000)
        self.assertTrue(self.results["predictions"]["P4_baseline_capacity"]["passed"])
        self.assertTrue(self.results["predictions"]["P5_e1_infeasible_at_baseline"]["passed"])

    def test_format_order_prediction_failed_honestly(self):
        # Pre-registered P3 predicted custom < ndjson < json_min in every group.
        # It failed at n=4 where ndjson == json_min; failure must remain recorded.
        p3 = self.results["predictions"]["P3_format_order"]
        self.assertFalse(p3["passed"])
        self.assertEqual(len(p3["violations"]), 6)
        self.assertTrue(all(v.endswith("|n4") for v in p3["violations"]))
        groups = self.results["token_matrix_summary"]["format_order_check"]["groups"]
        for key, g in groups.items():
            m = g["mean_output_tokens"]
            self.assertLess(m["custom"], m["ndjson"], key)
            self.assertLessEqual(m["ndjson"], m["json_min"], key)
            if key.endswith("|n4"):
                self.assertEqual(m["ndjson"], m["json_min"], key)
                self.assertFalse(g["custom_lt_ndjson_lt_json_min"])

    def test_required_throughput_reported(self):
        p6 = self.results["predictions"]["P6_required_throughput"]
        self.assertTrue(p6["passed"])
        s = p6["summary"]
        self.assertEqual(s["n_configs"], 54)
        self.assertGreater(s["required_full_p95_tok_per_sec_max"], 13.81)
        self.assertGreaterEqual(s["required_full_p95_tok_per_sec_min"], 0.0)
        req = self.results["token_matrix_summary"]["required_throughput_by_config"]
        self.assertEqual(len(req), 54)
        for row in req.values():
            self.assertGreater(row["required_tok_per_sec_full_p95_3s"], 0.0)
            self.assertAlmostEqual(row["required_tok_per_sec_first_p50_1s"],
                                   row["first_event_tokens_p50"], places=2)

    def test_display_pacing_prediction(self):
        p7 = self.results["predictions"]["P7_display_pacing"]
        self.assertTrue(p7["passed"])
        for v in p7["baseline_gap_rates"].values():
            self.assertEqual(v, 0.0)
        for v in p7["rate100_gap_rates"].values():
            self.assertEqual(v, 1.0)
        sim = self.results["display_pacing_simulation"]
        for key, row in sim.items():
            if row["rate_tok_per_sec"] == 100.0:
                for g in row["display_gaps_actual_ms"]:
                    self.assertTrue(150 <= g <= 600, (key, g))
            if row["rate_tok_per_sec"] == 13.81:
                self.assertTrue(all(g > 600 for g in row["display_gaps_actual_ms"]), key)

    def test_no_gpu_no_claim_no_model_inference(self):
        self.assertFalse(self.results["achievedClaim"])
        self.assertFalse(self.results["research_evidence"])
        self.assertFalse(self.results["gpuUsed"])
        self.assertFalse(self.results["model_inference_used"])
        self.assertEqual(self.results["paid_api_usd"], 0.0)
        self.assertIn("no gpu", self.results["gpuSession"].lower())
        self.assertIn("15m", self.results["primary_failure"]["reason"])
        self.assertTrue(self.results["unresolved"])

    def test_rebuild_matches_stored_and_is_deterministic(self):
        rebuilt = F.build_results()
        rebuilt_hash = F.canonical_sha256(rebuilt)
        stored_hash = self.results["determinism"]["base_canonical_sha256"]
        self.assertEqual(rebuilt_hash, stored_hash)
        self.assertTrue(self.results["determinism"]["two_in_process_runs_identical"])
        self.assertTrue(self.results["predictions"]["P2_determinism"]["passed"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

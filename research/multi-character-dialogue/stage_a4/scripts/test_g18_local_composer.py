#!/usr/bin/env python3
"""CPU-only tests for the G18 local deterministic composer baseline."""
from __future__ import annotations
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_g18_local_composer as L
import a4_latency_core as C
import g18_staged as G


class TestLocalComposer(unittest.TestCase):
    def test_composes_all_scenarios_single_and_duo(self):
        for sc in C.SCENARIOS:
            for mode in ("single", "duo"):
                evs = L.compose_events(C.scenario_for_mode(sc, mode), mode)
                self.assertEqual(len(evs), 3)
                self.assertTrue(all(e["meaningful"] and e["complete"] for e in evs))
                self.assertTrue(all(len(e["text"]) <= 25 for e in evs))
                if mode == "single":
                    self.assertTrue(all(e["speaker"] == "A" for e in evs))

    def test_all_formats_strict_parse_and_user_question_first(self):
        for sc in C.SCENARIOS:
            for mode in ("single", "duo"):
                scm = C.scenario_for_mode(sc, mode)
                evs = L.compose_events(scm, mode)
                for fmt in C.FORMAT_KEYS:
                    raw = L.serialize_events(evs, fmt)
                    p = C.make_parser(fmt, mode)
                    p.feed(raw)
                    res = p.finalize(hit_cap=False, early_stop=False)
                    self.assertTrue(res["strict_success"], (sc["id"], mode, fmt, res))
                    self.assertGreaterEqual(res["meaningful_count"], 2)
                    q = C.quality_heuristics(res, scm)
                    self.assertFalse(q["repetition_flag"], (sc["id"], mode, fmt))
                    if scm.get("user_question"):
                        self.assertTrue(q["user_reply_heuristic"], (sc["id"], mode, fmt))

    def test_run_request_timing_and_display_pacing(self):
        sc = C.SCENARIOS[0]
        row = L.run_request(sc, "custom", "duo", 48, 20261222, repeat=0)
        self.assertTrue(row["strict_success"])
        self.assertFalse(row["failure"])
        self.assertFalse(row["research_evidence"])
        self.assertLess(row["full_generation_ms"], 100.0)
        self.assertLess(row["first_meaningful_ms"], 100.0)
        self.assertEqual(row["tokens_out"], 0)
        self.assertEqual(row["decode_compute_ms"], 0.0)
        self.assertEqual(row["gap_within_target_rate"], 1.0)
        self.assertTrue(all(150 <= g <= 600 for g in row["display_gaps_actual_ms"]))

    def test_frozen_gate_check_is_not_research_evidence_and_not_achieved(self):
        prereg = G.load_prereg()
        ok, sha = G.verify_prereg_sha256(G.DEFAULT_PREREG)
        self.assertTrue(ok)
        rows = L.frozen_screen_gate_rows(prereg)
        self.assertEqual(len(rows), 32)
        self.assertTrue(all(not r["research_evidence"] for r in rows))
        ev = G.evaluate_screen(rows, prereg, research_evidence=False)
        self.assertEqual(ev["verdict"], "FAIL")  # lat_001 template screen_grounded 0.75 < 0.80
        self.assertAlmostEqual(ev["metrics"]["screen_grounded_rate"], 0.75)
        self.assertTrue(all(g["passed"] for g in ev["gates"] if g["group"] != "quality_heuristic"))
        final = G.final_achieved(ev, None, {"verdict": "FAIL"}, {"verdict": "PENDING"}, research_evidence=False)
        self.assertFalse(final["achieved_claim"])
        self.assertIn("not_real_owned_gpu_research_evidence", final["reasons"])

    def test_prereg_exists_and_sha_matches_results_if_present(self):
        self.assertTrue(L.PREREG_PATH.is_file())
        prereg = json.loads(L.PREREG_PATH.read_text(encoding="utf-8"))
        self.assertEqual(prereg["experiment_id"], "A4-G18-LOCAL-COMPOSER-001")
        self.assertFalse(prereg["evidence_rules"]["research_evidence"])
        self.assertFalse(prereg["evidence_rules"]["achievedClaim"])
        res_path = L.RESULTS / "g18_local_composer_results.json"
        if res_path.exists():
            res = json.loads(res_path.read_text(encoding="utf-8"))
            self.assertFalse(res["research_evidence"])
            self.assertFalse(res["achievedClaim"])
            self.assertFalse(res["gpuUsed"])
            self.assertFalse(res["frozen_screen_gate_check"]["research_evidence"])


if __name__ == "__main__":
    unittest.main()

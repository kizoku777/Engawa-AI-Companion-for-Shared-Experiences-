#!/usr/bin/env python3
"""Tests for A4-E2-MOCK-02 local mock SSE server validation (loopback only, 0 paid calls)."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import a4_e2_mock_sse_a72 as M


class TestMockSseE2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = M.run_all()

    def test_all_mock_cases_pass(self):
        self.assertTrue(self.result["all_passed"])
        self.assertEqual(self.result["cases_passed"], self.result["cases_total"])

    def test_labels_and_zero_paid_calls(self):
        self.assertEqual(self.result["evidence_label"], "MOCK_ONLY_NOT_LIVE_EVIDENCE")
        self.assertEqual(self.result["paid_api_calls"], 0)
        self.assertEqual(self.result["paid_api_usd"], 0.0)

    def test_request_start_and_timings_validated(self):
        c = next(x for x in self.result["cases"] if x["case"] == "normal_pipe")
        self.assertTrue(c["all_ok"])
        r = c["result"]
        self.assertLessEqual(r["ttft_ms"], r["first_complete_utterance_ms"])
        self.assertLessEqual(r["first_complete_utterance_ms"], r["full_ms"])
        self.assertGreaterEqual(r["request_start_to_server_ms"], 0.0)

    def test_timeout_and_guards_validated(self):
        names = {c["case"]: c for c in self.result["cases"]}
        self.assertTrue(names["slow_timeout"]["all_ok"])
        self.assertTrue(names["slow_after_first"]["all_ok"])
        self.assertTrue(names["kill_switch"]["all_ok"])
        self.assertTrue(names["budget_exceeded"]["all_ok"])
        self.assertTrue(names["dry_run_default_block"]["all_ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

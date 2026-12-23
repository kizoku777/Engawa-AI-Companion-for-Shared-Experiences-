#!/usr/bin/env python3
"""Unit tests for G19 CPU retry 5 Stage A7.2 cost/long-session audit."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import unittest

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
SCRIPTS = STAGE / "scripts"
RESULT_PATH = STAGE / "results" / "g19_cpu_retry_5_cost_long_session_audit.json"
REPORT_PATH = STAGE / "G19_CPU_RETRY_5_COST_LONG_SESSION_REPORT.md"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AUDIT = load_module("audit_a72_cost_long_session_g19_retry", SCRIPTS / "audit_a72_cost_long_session_g19_retry.py")


class TestCostLongSessionAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(RESULT_PATH.read_text(encoding="utf-8"))
        cls.report = REPORT_PATH.read_text(encoding="utf-8")
        cls.findings = {f["id"]: f for f in cls.data["findings"]}

    def test_01_input_hashes_match_disk(self):
        self.assertEqual(len(self.data["inputs"]), 9)
        for rel, meta in self.data["inputs"].items():
            path = STAGE / rel
            self.assertTrue(path.is_file(), rel)
            h = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(h, meta["sha256"], rel)
            self.assertEqual(path.stat().st_size, meta["bytes"], rel)

    def test_02_scope_and_budget_zero(self):
        rc = self.data["retry_context"]
        self.assertEqual(self.data["audit_id"], "G19-CPU-RETRY-5")
        self.assertEqual(self.data["model"], "opencode-go/deepseek-v4.1-flash")
        self.assertEqual(rc["new_model_generations"], 0)
        self.assertEqual(rc["gpu_cu"], 0.0)
        self.assertIsNone(rc["gpu_session"])
        self.assertEqual(rc["paid_api_calls"], 0)
        self.assertEqual(rc["paid_api_usd"], 0.0)
        self.assertEqual(rc["network_calls"], 0)
        self.assertEqual(rc["canonical_ledger_edits"], 0)
        self.assertIn("15 minutes", rc["primary_failure_reason"])
        self.assertIn("CPU-only", rc["alternative_method"])

    def test_03_measured_a7_stats_recomputed(self):
        check = self.data["checks"]["a7_measured_stats_recomputed"]
        self.assertEqual(check["checked"], 22)
        self.assertEqual(check["mismatches"], [])
        for mode in ("single", "duo"):
            self.assertEqual(check["recomputed"][mode]["n"], 460)

    def test_04_cost_arithmetic_and_report_tables_clean(self):
        ca = self.data["checks"]["cost_arithmetic"]
        self.assertEqual(ca["savings_formula"]["checked"], 30)
        self.assertEqual(ca["savings_formula"]["mismatches"], [])
        hr = ca["horizon_reconstruction"]
        self.assertEqual(hr["checked_rows"], 180)
        for key in ("calls_mismatch", "valid_lines_mismatch", "tokens_input_mismatch",
                    "tokens_output_mismatch", "cost_off_mismatch", "cost_peak_mismatch",
                    "jpy_mismatch", "param_mismatch_count"):
            self.assertEqual(hr[key], 0, key)
        report = self.data["checks"]["cost_report_tables"]
        self.assertEqual(report["monthly_rows"], 60)
        self.assertEqual(report["checked_monthly_values"], 420)
        self.assertEqual(report["savings_rows"], 10)
        self.assertEqual(report["checked_savings_values"], 30)
        self.assertEqual(report["mismatches"], [])

    def test_05_long_session_reproduced_exactly_and_internally_consistent(self):
        rep = self.data["checks"]["long_session_exact_reproduction"]
        self.assertTrue(rep["rows_exact"])
        self.assertTrue(rep["duration_summary_exact"])
        self.assertTrue(rep["traces_exact"])
        self.assertEqual(rep["sessions"], 88)
        self.assertEqual(rep["virtual_turns_total"], 18480)
        self.assertEqual(rep["simulated_virtual_hours"], 102.67)
        lm = self.data["checks"]["long_session_metrics"]
        self.assertEqual(lm["mismatch_count_total"], 0)
        self.assertEqual(lm["summary_recomputation"]["mismatch_count"], 0)
        self.assertEqual(lm["csv_vs_json"]["mismatch_count"], 0)
        self.assertEqual(lm["csv_vs_json"]["checked_values"], 2112)
        self.assertTrue(lm["traces_match_json"])
        self.assertEqual(lm["traces_count"], 22)

    def test_06_empty_turns_are_gate_suppressed_turns(self):
        relation = self.data["checks"]["long_session_metrics"]["gate_suppressed_also_empty"]
        self.assertEqual(relation["rows_with_nonzero_empty_or_gate"], 8)
        self.assertEqual(relation["rows_empty_equals_gate"], 8)
        self.assertEqual(relation["all_rows"], 88)
        self.assertEqual(
            self.data["checks"]["long_session_metrics"]["spoken_plus_empty_equals_virtual"]["mismatch_count"], 0
        )
        self.assertIn("R5-F5", self.findings)
        self.assertIn("empty_turns == gate_suppressed_turns", self.findings["R5-F5"]["evidence"])

    def test_07_lookahead_h_is_additive_overhead(self):
        sm = self.data["strategy_metrics"]
        for mode in ("single", "duo"):
            self.assertGreater(sm[mode]["H_dynamic_lookahead"]["calls"], sm[mode]["D_batch4"]["calls"])
            self.assertGreater(sm[mode]["H_dynamic_lookahead"]["cost_usd_off_peak"],
                               sm[mode]["D_batch4"]["cost_usd_off_peak"])
        self.assertEqual(sm["single"]["H_dynamic_lookahead"]["prefetch_calls"], 1203)
        self.assertEqual(sm["single"]["H_dynamic_lookahead"]["cancelled_prefetch_calls"], 715)
        self.assertEqual(self.findings["R5-F2"]["severity"], "high")
        self.assertIn("additive prefetch overhead", self.findings["R5-F2"]["title"])

    def test_08_g_definition_duplicates_d(self):
        source = (SCRIPTS / "simulate_cost_long_session_a72.py").read_text(encoding="utf-8").splitlines()
        lines = self.data["checks"]["source_line_numbers"]
        self.assertIn('("D_batch4", 4, dict(max_retries=1))', source[lines["D_definition"] - 1])
        self.assertIn('("G_dynamic_observed", 4, dict(max_retries=1))', source[lines["G_definition"] - 1])
        self.assertIn("random.Random(1000 + hash(name) % 9999)", source[lines["hash_seed"] - 1])
        sm = self.data["strategy_metrics"]["single"]
        self.assertLess(abs(sm["D_batch4"]["calls"] - sm["G_dynamic_observed"]["calls"]), 100)
        self.assertEqual(self.findings["R5-F3"]["severity"], "medium")

    def test_09_cost_nondeterminism_probe(self):
        probe = self.findings["R5-F1"]["probe"]
        self.assertEqual(probe["errors"], {})
        self.assertEqual(sorted(probe["results"].keys()), ["1", "2", "3"])
        calls = [v["single_D_calls"] for v in probe["results"].values()]
        costs = [v["single_D_cost"] for v in probe["results"].values()]
        self.assertGreater(len(set(calls)), 1)
        self.assertGreater(len(set(costs)), 1)
        self.assertGreater(max(costs) - min(costs), 0.01)
        self.assertNotEqual(calls, [self.data["strategy_metrics"]["single"]["D_batch4"]["calls"]] * 3)
        self.assertEqual(self.findings["R5-F1"]["severity"], "high")

    def test_10_long_session_event_and_user_reply_claims(self):
        lm = self.data["checks"]["long_session_metrics"]
        ev = lm["event_totals"]
        self.assertEqual(ev["turns"], 18480)
        self.assertEqual(ev["p0"], 0)
        self.assertEqual(ev["p1"], 6585)
        self.assertAlmostEqual(ev["p1_share_of_turns"], 0.35633, places=5)
        self.assertEqual(ev["p2"], 3361)
        self.assertEqual(ev["filtered"], 0)
        ur = lm["user_reply"]
        self.assertEqual(ur["pooled_replies"], 9674)
        self.assertEqual(ur["pooled_user_turns"], 9946)
        self.assertEqual(ur["sessions_at_1_0"], 76)
        self.assertEqual(len(ur["low_reply_rows"]), 4)
        self.assertEqual({(x["genre"], x["mode"]) for x in ur["low_reply_rows"]}, {("strategy", "single")})
        self.assertEqual(ur["low_reply_total_estimated_replies"], 285)
        self.assertEqual(ur["low_reply_total_turns"], 557)
        self.assertIn("R5-F6", self.findings)
        self.assertIn("R5-F7", self.findings)

    def test_11_prefetch_share_denominator_issue(self):
        pf = self.data["checks"]["long_session_metrics"]["prefetch"]
        self.assertEqual(pf["overall_unused"], 2604956)
        self.assertEqual(pf["overall_delivered_tokens"], 33927204)
        for dur in ("10", "30", "60", "180"):
            row = pf["by_duration"][dur]
            self.assertLess(row["share_if_total_includes_unused"], row["stored_share_of_delivered"])
        self.assertIn("R5-F8", self.findings)
        self.assertEqual(self.findings["R5-F8"]["severity"], "low")

    def test_12_decision_and_report_framing(self):
        self.assertEqual(self.data["decision"]["goal_id"], "G19")
        self.assertEqual(self.data["decision"]["status"], "RESEARCHING")
        self.assertFalse(self.data["decision"]["achieved_claim"])
        self.assertEqual(len(self.data["findings"]), 8)
        self.assertEqual(
            self.data["finding_ids"],
            ["R5-F1", "R5-F2", "R5-F3", "R5-F4", "R5-F5", "R5-F6", "R5-F7", "R5-F8"],
        )
        self.assertIn("Primary failure reason", self.report)
        self.assertIn("Alternative method", self.report)
        self.assertIn("15 minutes", self.report)
        self.assertIn("opencode-go/deepseek-v4.1-flash", self.report)
        self.assertIn("G19 stays RESEARCHING", self.report)
        self.assertIn("achievedClaim=false", self.report)
        self.assertNotIn("G19 is achieved", self.report)


if __name__ == "__main__":
    unittest.main(verbosity=2)

#!/usr/bin/env python3
"""Tests for G18-E0 prompt preflight and read-only GPU CU reconciliation."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_g18_e0_preflight as P
import reconcile_g18_gpu_ledger as R


class TestGpuLedgerReconciliation(unittest.TestCase):
    def test_reconciliation_separates_owned_spend_from_unowned_drift(self):
        rec = R.build_reconciliation(
            research_root=R.RESEARCH,
            latest_balance=255.06,
            latest_account_total=16.01,
            latest_label="test_latest_snapshot",
        )
        self.assertTrue(rec["passed"])
        self.assertFalse(rec["canonical_ledgers_modified"])
        self.assertEqual(rec["owned_cumulative_cu"], 14.19)
        self.assertEqual(rec["stage_a4_owned_cumulative_cu"], 2.09)
        self.assertEqual(rec["prior_a4_components_cu"]["workflow_v2_cycle1_g3"], 0.44)
        drift = rec["unowned_concurrent_drift"]
        self.assertEqual(drift["latest_cu"], 1.82)
        self.assertFalse(drift["attributed_to_g18"])
        g18 = rec["g18_budget"]
        self.assertEqual(g18["g18_dedicated_gpu_cu_spent"], 0.0)
        self.assertEqual(g18["g18_room_before_cap_owned_only_cu"], 65.81)
        self.assertEqual(g18["g18_room_before_cap_account_side_latest_cu"], 63.99)
        self.assertTrue(g18["reserve_ok_latest"])
        self.assertEqual(rec["checks"][4]["name"], "missing_0_44_explained_by_cu_log")
        self.assertTrue(rec["checks"][4]["passed"])


class TestE0Preflight(unittest.TestCase):
    def test_preflight_equalizes_prompts_without_tokenizer_cache(self):
        with tempfile.TemporaryDirectory() as td:
            out = P.build_preflight(
                research_root=P.STAGE_A4.parent,
                cache_root=Path(td),
                reconciliation_path=P.STAGE_A4 / "results" / "g18_gpu_cu_reconciliation.json",
            )
        scope = out["scope"]
        self.assertEqual(scope["scenario_count"], 12)
        self.assertEqual(scope["configs_without_cap"], 288)
        self.assertEqual(scope["configs_with_cap"], 1440)
        self.assertTrue(out["checks"]["format_instructions_once_all_formats_modes"])
        self.assertTrue(out["checks"]["prompts_identical_across_caps_24_48_64_96_128"])
        self.assertTrue(out["checks"]["mode_rules_preserved"])
        self.assertTrue(out["checks"]["proxy_token_count_regression_ndjson_custom_removed"])
        self.assertIsNone(out["checks"]["actual_tokenizer_token_count_regression"])
        self.assertTrue(out["checks"]["all_available_checks_passed"])
        self.assertFalse(out["g18_achievement_evidence"])
        self.assertFalse(out["gpuUsed"])
        for cap, audit in out["cap_equalization"].items():
            self.assertTrue(audit["passed"], cap)
            self.assertEqual(audit["configs_checked"], 288)

    def test_preflight_is_deterministic_for_prompt_matrix(self):
        with tempfile.TemporaryDirectory() as td:
            a = P.build_preflight(research_root=P.STAGE_A4.parent, cache_root=Path(td))
            b = P.build_preflight(research_root=P.STAGE_A4.parent, cache_root=Path(td))
        self.assertEqual(a["scope"]["prompt_matrix_sha256"], b["scope"]["prompt_matrix_sha256"])
        self.assertEqual(a["proxy_token_audit"], b["proxy_token_audit"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

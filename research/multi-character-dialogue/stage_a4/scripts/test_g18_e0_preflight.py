#!/usr/bin/env python3
"""Tests for G18-E0 prompt preflight and read-only GPU CU reconciliation."""
from __future__ import annotations

import json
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
        self.assertEqual(rec["schema"], "engawa-g18-gpu-cu-reconciliation-v2")
        self.assertEqual(rec["owned_cumulative_cu"], 14.19)
        self.assertEqual(rec["owned_final_balance_cu"], 256.88)
        self.assertEqual(rec["owned_balance_chain_delta_cu"], 14.19)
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
        self.assertEqual(rec["checks"][5]["name"], "owned_balance_chain_matches")
        self.assertTrue(rec["checks"][5]["passed"])

    def _copy_research_root(self, td: str) -> Path:
        src = R.RESEARCH
        root = Path(td) / "research"
        for rel in [
            "stage_a2/GPU_RESOURCE_LEDGER.json",
            "stage_a3/GPU_RESOURCE_LEDGER.json",
            "GPU_RESOURCE_LEDGER.json",
            "stage_a4/logs/cu_usage_log.jsonl",
            "stage_a4/GPU_ACQUISITION.json",
            "CURRENT_EXPERIMENT.md",
        ]:
            dst = root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes((src / rel).read_bytes())
        return root

    def test_owned_components_validate_when_ledger_total_folds_in_unowned_drift(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._copy_research_root(td)
            ledger_path = root / "GPU_RESOURCE_LEDGER.json"
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            ledger["usage"]["total_used_cu"] = 16.01
            ledger["usage"]["remaining_cu"] = 63.99
            ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
            rec = R.build_reconciliation(
                research_root=root,
                latest_balance=255.06,
                latest_account_total=16.01,
                latest_label="account_side_16_01",
            )
        self.assertTrue(rec["passed"], rec["checks"])
        self.assertEqual(rec["owned_cumulative_cu"], 14.19)
        self.assertEqual(rec["owned_final_balance_cu"], 256.88)
        self.assertEqual(rec["ledger_reported_total_used_cu"], 16.01)
        self.assertEqual(rec["ledger_total_minus_owned_cu"], 1.82)
        self.assertTrue(rec["ledger_total_includes_unowned_drift"])
        self.assertEqual(rec["unowned_concurrent_drift"]["latest_cu"], 1.82)
        by_name = {c["name"]: c for c in rec["checks"]}
        self.assertTrue(by_name["missing_0_44_explained_by_cu_log"]["passed"])
        self.assertTrue(by_name["owned_balance_chain_matches"]["passed"])
        self.assertTrue(by_name["ledger_total_reconciles_owned_plus_drift"]["passed"])
        self.assertEqual(rec["g18_budget"]["g18_room_before_cap_owned_only_cu"], 65.81)
        self.assertEqual(rec["g18_budget"]["g18_room_before_cap_account_side_latest_cu"], 63.99)

    def test_observations_are_chronologically_ordered_with_undated_snapshot_last(self):
        rec = R.build_reconciliation(
            research_root=R.RESEARCH,
            latest_balance=255.06,
            latest_account_total=16.01,
            latest_label="test_latest_snapshot",
        )
        observations = rec["unowned_concurrent_drift"]["observations"]
        dated = [o for o in observations if o.get("verified_at_jst")]
        self.assertEqual(len(dated), 3)
        self.assertEqual(
            [o["label"] for o in dated],
            [
                "canonical_ledger_snapshot",
                "gpu_acquisition_scout",
                "current_experiment_snapshot_2314_jst",
            ],
        )
        timestamps = [o["verified_at_jst"] for o in dated]
        self.assertEqual(timestamps, sorted(timestamps))
        self.assertIsNone(observations[-1].get("verified_at_jst"))
        self.assertEqual(observations[-1]["label"], "test_latest_snapshot")

    def test_latest_snapshot_selection_uses_newest_timestamp_not_construction_order(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._copy_research_root(td)
            ledger_path = root / "GPU_RESOURCE_LEDGER.json"
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            ledger["current_balance"]["verified_at_jst"] = "2026-12-23T00:10:00+09:00"
            ledger["current_balance"]["balance_cu"] = 255.0
            ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
            rec = R.build_reconciliation(research_root=root)
        observations = rec["unowned_concurrent_drift"]["observations"]
        self.assertEqual(observations[-1]["label"], "canonical_ledger_snapshot")
        self.assertEqual(rec["unowned_concurrent_drift"]["latest_cu"], 1.88)
        self.assertEqual(rec["g18_budget"]["latest_balance_cu"], 255.0)

    def test_ledger_total_with_unexplained_drift_fails(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._copy_research_root(td)
            ledger_path = root / "GPU_RESOURCE_LEDGER.json"
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            ledger["usage"]["total_used_cu"] = 16.01
            ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
            rec = R.build_reconciliation(
                research_root=root,
                latest_balance=255.28,
                latest_account_total=15.79,
                latest_label="account_side_15_79",
            )
        self.assertFalse(rec["passed"])
        by_name = {c["name"]: c for c in rec["checks"]}
        self.assertFalse(by_name["ledger_total_reconciles_owned_plus_drift"]["passed"])
        self.assertTrue(by_name["owned_balance_chain_matches"]["passed"])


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
        self.assertIsNone(out["tokenizer_system_cross_format_check"]["passed"])
        for cap, audit in out["cap_equalization"].items():
            self.assertTrue(audit["passed"], cap)
            self.assertEqual(audit["configs_checked"], 288)

    def test_system_token_equality_is_cross_format_not_per_format_min_max(self):
        rows = []
        for sid in ("lat_001", "lat_002"):
            for mode in ("single", "duo"):
                for n in (2, 3):
                    for fmt in P.C.FORMAT_KEYS:
                        # Per-format count is constant within each format, but
                        # ndjson differs across formats: the old per-format
                        # min==max logic would wrongly pass this.
                        count = 11 if fmt == "ndjson" else 10
                        rows.append({
                            "scenario_id": sid,
                            "mode": mode,
                            "n_utterances": n,
                            "format": fmt,
                            "tokenizer_tokens": {
                                "tok": {"fixed_system_tokens": count},
                            },
                        })
        bad = P.evaluate_system_token_equality(rows)
        self.assertFalse(bad["passed"])
        self.assertEqual(bad["mismatch_count"], 8)
        self.assertEqual(bad["groups_checked"], 8)
        for row in rows:
            row["tokenizer_tokens"]["tok"]["fixed_system_tokens"] = 10
        good = P.evaluate_system_token_equality(rows)
        self.assertTrue(good["passed"])
        self.assertEqual(good["mismatch_count"], 0)
        self.assertEqual(good["groups_checked"], 8)
        # Missing a format must also fail.
        missing = [r for r in rows if not (r["scenario_id"] == "lat_001" and r["format"] == "custom")]
        self.assertFalse(P.evaluate_system_token_equality(missing)["passed"])

    def test_preflight_is_deterministic_for_prompt_matrix(self):
        with tempfile.TemporaryDirectory() as td:
            a = P.build_preflight(research_root=P.STAGE_A4.parent, cache_root=Path(td))
            b = P.build_preflight(research_root=P.STAGE_A4.parent, cache_root=Path(td))
        self.assertEqual(a["scope"]["prompt_matrix_sha256"], b["scope"]["prompt_matrix_sha256"])
        self.assertEqual(a["proxy_token_audit"], b["proxy_token_audit"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

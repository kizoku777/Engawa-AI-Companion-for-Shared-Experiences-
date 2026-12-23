#!/usr/bin/env python3
"""Unit tests for measured Stage A7.2 G19-ALT-002/003 protocol pilot outputs.

CPU-only, offline: verifies the stored measured pilot rows and frozen gate
result without network/API/GPU calls.
"""
from __future__ import annotations
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))
import protocol_eval_a72 as EV  # noqa: E402


class ProtocolPilotResultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = [json.loads(l) for l in (ROOT / "data" / "deepseek_protocol.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        cls.meta = json.loads((ROOT / "data" / "deepseek_protocol_meta.json").read_text(encoding="utf-8"))
        cls.results = json.loads((ROOT / "results" / "protocol_pilot_results.json").read_text(encoding="utf-8"))
        cls.manifest = json.loads((ROOT / "data" / "protocol_pilot_manifest.json").read_text(encoding="utf-8"))
        cls.scenarios = {r["id"]: r for r in [json.loads(l) for l in (ROOT / "data" / "scenarios_a72_protocol.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]}

    def test_pilot_stopped_early_after_8_and_did_not_run_remaining_40(self):
        self.assertEqual(len(self.rows), 8)
        self.assertEqual(len({(r["scenario_id"], r["method"]) for r in self.rows}), 8)
        self.assertTrue(self.meta["stopped_early"])
        self.assertFalse(self.meta["complete"])
        self.assertTrue(self.meta["early_stop"]["rule_triggered"])
        self.assertEqual(self.meta["early_stop"]["failures"], 4)
        self.assertEqual(self.meta["early_stop"]["failure_rate"], 0.5)
        self.assertEqual(self.meta["attempts_recorded"], 8)
        self.assertEqual(self.meta["attempts_expected"], 48)
        self.assertEqual(self.meta["paid_api_calls"], 0)
        self.assertEqual(self.meta["gpu_cu"], 0.0)
        self.assertEqual(self.meta["retries"], 0)
        self.assertEqual(self.meta["workers"], 1)

    def test_measured_tokens_include_failures_and_empty_outputs(self):
        tb = self.results["tokens_measured_all_attempts_including_failures"]
        self.assertEqual(tb["input"], 12489)
        self.assertEqual(tb["output"], 244)
        self.assertEqual(tb["reasoning"], 4761)
        self.assertEqual(tb["total_input_output_reasoning"], 17494)
        self.assertEqual(tb["cache_read"], 46848)
        self.assertEqual(self.meta["tokens_total_this_file"], 17494)
        # Recompute directly from all 8 rows (including empty/meta-leak failures).
        self.assertEqual(sum(int((r.get("tokens") or {}).get("input") or 0) for r in self.rows), 12489)
        self.assertEqual(sum(int((r.get("tokens") or {}).get("output") or 0) for r in self.rows), 244)
        self.assertEqual(sum(int((r.get("tokens") or {}).get("reasoning") or 0) for r in self.rows), 4761)

    def test_outcomes_and_gate_fail_closed(self):
        evals = [EV.evaluate_row(r, self.scenarios[r["scenario_id"]], split=self.manifest["splits"][r["scenario_id"]]) for r in self.rows]
        outcomes = {"strict_success": 0, "parse_failure": 0, "timeout": 0, "empty_output": 0, "contamination/meta_leak": 0, "hit_cap": 0, "other": 0}
        for e in evals:
            outcomes[e["attempt_outcome"]] += 1
        self.assertEqual(outcomes, {"strict_success": 4, "parse_failure": 0, "timeout": 0, "empty_output": 3, "contamination/meta_leak": 1, "hit_cap": 0, "other": 0})
        gv = self.results["gate_verdict"]
        self.assertFalse(gv["all_preregistered_conditions_pass"])
        self.assertFalse(gv["complete_48_rows"])
        self.assertTrue(gv["stopped_early"])
        self.assertFalse(gv["primary_gate_any_protocol_ge_7_of_8_paired_strict"])
        self.assertFalse(gv["overall_failure_guard"]["pass"])
        self.assertEqual(gv["decision"], "STOP_PROMPT_ONLY_FORMAT_ITERATION_PRESERVE_NEGATIVE_RESULT")
        # Only first 4 paired scenes were attempted; remaining 20 frozen scenes absent.
        attempted = {r["scenario_id"] for r in self.rows}
        self.assertEqual(len(attempted), 4)
        self.assertTrue(attempted.issubset(set(self.manifest["paired_format_ids"])))
        self.assertFalse(gv["primary_gate_any_protocol_ge_7_of_8_paired_strict"])
        # No raw-row claims of 99.5/98 targets.
        self.assertFalse(self.results["gate_verdict"]["claims"]["target_99_5_met"])
        self.assertFalse(self.results["gate_verdict"]["claims"]["target_98_user_reply_met"])

    def test_frozen_scenario_sha_and_wall_time_label(self):
        import hashlib
        sha = hashlib.sha256((ROOT / "data" / "scenarios_a72_protocol.jsonl").read_bytes()).hexdigest()
        self.assertEqual(sha, self.manifest["scenario_file_sha256"])
        self.assertTrue(self.results["frozen_scenario_sha256_match"])
        self.assertIn("NOT direct", self.results["wall_time_T3_OpenCode_CLI_NOT_direct_API"]["label"])
        self.assertEqual(self.results["gate_verdict"]["on_gate_failure_action"].find("human-evaluation") >= 0, True)


if __name__ == "__main__":
    unittest.main()

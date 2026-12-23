#!/usr/bin/env python3
"""Tests for the bounded CPU-only G19 Stage A7.2 format/retry audit."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_a72_format_retry_g19 as A


class TestG19FormatRetryAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = A.build_audit()

    def test_all_mechanical_checks_pass_and_manifest(self):
        a = self.audit
        self.assertTrue(a["all_mechanical_checks_passed"])
        self.assertTrue(all(a["mechanical_checks"].values()))
        self.assertEqual(len(a["input_manifest"]), len(A.INPUT_PATHS))
        self.assertGreaterEqual(len(a["input_manifest"]), 20)
        for entry in a["input_manifest"]:
            self.assertEqual(len(entry["sha256"]), 64)
            self.assertGreater(entry["bytes"], 0)
        self.assertEqual(len(a["input_manifest_sha256"]), 64)

    def test_format_reparse_prompt_and_meta_verified(self):
        f = self.audit["format_experiment"]
        self.assertEqual(f["rows_in_file"], 48)
        self.assertEqual(f["unique_rows"], 48)
        self.assertEqual(f["scenarios"], 8)
        self.assertEqual(f["raw_strict_successes"], 34)
        self.assertEqual(f["raw_strict_rate"], 0.7083)
        self.assertEqual(f["raw_strict_failures"], 14)
        self.assertEqual(f["empty_failure_rows"], 7)
        self.assertEqual(f["reparse_mismatches"], [])
        self.assertEqual(f["prompt_mismatches"], [])
        self.assertEqual(f["meta_mismatches"], [])
        self.assertEqual(f["aggregate_mismatches"], [])
        self.assertEqual(f["token_totals"]["total_accounted"], 104609)
        self.assertEqual(f["token_totals"]["input"], 87564)
        self.assertEqual(f["token_totals"]["output"], 3052)
        self.assertEqual(f["token_totals"]["reasoning"], 13993)

    def test_normalization_bug_and_corrected_rates(self):
        f = self.audit["format_experiment"]
        formats = f["formats"]
        expected = {
            "json_full": (0.75, 0.875, 0.875, 0.125, 0.125, 0),
            "json_compact": (0.625, 0.625, 0.625, 0.0, 0.0, 0),
            "ndjson": (0.625, 0.0, 0.625, -0.625, 0.0, 5),
            "pipe": (0.75, 0.0, 0.75, -0.75, 0.0, 6),
            "quote": (0.75, 0.0, 0.75, -0.75, 0.0, 6),
            "stream_end": (0.75, 0.0, 0.75, -0.75, 0.0, 6),
        }
        for fmt, (raw, stored, corrected, sgain, cgain, dropped) in expected.items():
            row = formats[fmt]
            self.assertEqual(row["raw_strict_rate"], raw, fmt)
            self.assertEqual(row["stored_normalized_strict_rate"], stored, fmt)
            self.assertEqual(row["corrected_normalized_strict_rate"], corrected, fmt)
            self.assertEqual(row["stored_normalization_gain"], sgain, fmt)
            self.assertEqual(row["corrected_normalization_gain"], cgain, fmt)
            self.assertEqual(row["raw_strict_rows_marked_normalized_failure"], dropped, fmt)
        self.assertEqual(sum(x["raw_strict_rows_marked_normalized_failure"] for x in formats.values()), 23)
        self.assertEqual(f["stored_normalized_strict_successes"], 12)
        self.assertEqual(f["corrected_normalized_strict_successes"], 35)
        self.assertEqual(f["corrected_normalized_strict_rate"], 0.7292)
        self.assertEqual(formats["json_full"]["recovered_rows"], ["a7_c0095"])
        self.assertTrue(self.audit["mechanical_checks"]["format_normalization_bug_reproduced"])

    def test_recovered_row_and_format_meta_contamination(self):
        f = self.audit["format_experiment"]
        scans = f["meta_scan_rows"]
        self.assertEqual(len(scans), 7)
        self.assertEqual(f["empty_failure_rows"], 7)
        self.assertTrue(all(not x["strict_parse"] for x in scans))
        recovered = [x for x in scans if x["scenario_id"] == "a7_c0095" and x["method"] == "FMT_json_full"]
        self.assertEqual(len(recovered), 1)
        self.assertTrue(recovered[0]["normalized_recovered"])
        self.assertIn("model_or_prompt_reasoning", recovered[0]["meta_markers"])
        self.assertEqual(recovered[0]["text_chars"], 2433)
        self.assertEqual(len(self._finding("G19-CPU-FMT-RETRY-F2")["evidence"]["format_meta_scan_rows"]), 7)
        self.assertEqual(
            self._finding("G19-CPU-FMT-RETRY-F2")["evidence"]["format_strict_successes_with_meta_markers"], 0
        )

    def test_retry_scope_identity_and_recomputation(self):
        r = self.audit["retry_experiment"]
        self.assertEqual(r["rows_in_file"], 16)
        self.assertEqual(r["unique_rows"], 16)
        self.assertEqual(r["scenarios"], 16)
        self.assertEqual(r["targets"], 16)
        self.assertEqual(r["a7_H_unique"], 100)
        self.assertEqual(r["a7_H_failures"], 34)
        self.assertEqual(r["target_share_of_H_failures"], 0.4706)
        self.assertEqual(r["n_retried_found"], 16)
        self.assertEqual(r["success_count"], 7)
        self.assertEqual(r["success_rate"], 0.4375)
        self.assertEqual(r["wilson_95_ci"], [0.231, 0.6682])
        self.assertEqual(r["timeouts"], 0)
        self.assertEqual(r["empty_outputs"], 6)
        self.assertEqual(r["tokens_spent_on_retry"], 31849)
        self.assertEqual(r["converted_rows"], [
            "a7_c0023", "a7_c0024", "a7_c0033", "a7_c0040", "a7_c0050", "a7_c0058", "a7_c0069"
        ])
        self.assertEqual(r["target_original_error_counts"], {
            "json_error:JSONDecodeError": 8, "empty_output": 7, "too_many_lines:5": 1
        })
        self.assertEqual(r["conversion_by_original_error"], {
            "empty_output": {"n": 7, "success": 3},
            "json_error:JSONDecodeError": {"n": 8, "success": 3},
            "too_many_lines:5": {"n": 1, "success": 1},
        })
        self.assertEqual(r["target_errors"], [])
        self.assertEqual(r["scenario_mismatches"], [])
        self.assertEqual(r["prompt_hash_matches_original_H"], 16)
        self.assertEqual(r["reparse_mismatches"], [])
        self.assertEqual(r["prompt_mismatches"], [])
        self.assertEqual(r["meta_mismatches"], [])
        self.assertTrue(r["analysis_exact_match"])
        self.assertEqual(r["token_totals"]["total_accounted"], 31849)

    def test_retry_tool_event_and_text_contamination(self):
        r = self.audit["retry_experiment"]
        self.assertEqual(r["tool_calls"], 1)
        self.assertEqual(r["tool_use_events"], 1)
        self.assertEqual(len(r["tool_event_rows"]), 1)
        row = r["tool_event_rows"][0]
        self.assertEqual(row["scenario_id"], "a7_c0037")
        self.assertEqual(row["tool_calls"], 1)
        self.assertEqual(row["event_types"], ["step_start", "tool_use", "step_finish"])
        self.assertFalse(row["strict_parse"])
        self.assertEqual(row["parse_error"], "empty_output")
        self.assertEqual(row["assistant_text_chars"], 0)
        self.assertEqual(row["returncode"], 0)
        self.assertEqual(row["tokens"]["output"], 0)
        self.assertEqual(row["tokens"]["reasoning"], 45)
        self.assertEqual(r["dsml_tool_call_rows"], ["a7_c0072", "a7_c0080"])
        f2 = self._finding("G19-CPU-FMT-RETRY-F2")["evidence"]
        self.assertEqual(f2["format_nonempty_failures"], 7)
        self.assertEqual(f2["format_nonempty_failures_with_meta_markers"], 7)
        self.assertEqual(f2["retry_nonempty_failures"], 3)
        self.assertEqual(f2["retry_nonempty_failures_with_meta_markers"], 3)
        self.assertEqual(f2["retry_strict_successes_with_meta_markers"], 0)
        self.assertEqual(self._finding("G19-CPU-FMT-RETRY-F3")["evidence"]["format_tool_calls"], 0)

    def test_findings_status_and_retry_context(self):
        a = self.audit
        self.assertEqual([f["id"] for f in a["findings"]], [
            "G19-CPU-FMT-RETRY-F1", "G19-CPU-FMT-RETRY-F2",
            "G19-CPU-FMT-RETRY-F3", "G19-CPU-FMT-RETRY-F4",
        ])
        self.assertEqual(a["g19_status"]["status"], "RESEARCHING")
        self.assertFalse(a["g19_status"]["achieved_claim"])
        ctx = a["retry_context"]
        self.assertIn("15 minutes", ctx["primary_failure_reason"])
        self.assertIn("CPU-only", ctx["alternative_method"])
        self.assertEqual(ctx["new_model_generations"], 0)
        self.assertFalse(ctx["gpu_used"])
        self.assertEqual(ctx["gpu_cu"], 0.0)
        self.assertEqual(ctx["paid_api_calls"], 0)
        self.assertEqual(ctx["paid_api_usd"], 0.0)
        self.assertFalse(ctx["canonical_ledgers_modified"])
        self.assertEqual(a["mode"], "bounded_cpu_only_post_hoc_audit_replay")
        self.assertEqual(a["model"], "opencode-go/deepseek-v4.1-flash")

    def test_committed_audit_json_is_current_and_deterministic(self):
        self.assertTrue(A.OUT_PATH.exists())
        committed = json.loads(A.OUT_PATH.read_text(encoding="utf-8"))
        self.assertEqual(committed, self.audit)
        self.assertEqual(
            json.dumps(committed, ensure_ascii=False, indent=2) + "\n",
            A.OUT_PATH.read_text(encoding="utf-8"),
        )

    def _finding(self, fid: str) -> dict:
        return next(f for f in self.audit["findings"] if f["id"] == fid)


if __name__ == "__main__":
    unittest.main()

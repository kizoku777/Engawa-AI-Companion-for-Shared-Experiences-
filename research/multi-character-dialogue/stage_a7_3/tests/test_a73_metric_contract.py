#!/usr/bin/env python3
"""Unit tests for Stage A7.3 metric-contract helpers and generated artifacts."""
from __future__ import annotations

import hashlib
import json
import math
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
MULTI = STAGE.parent
sys.path.insert(0, str(STAGE / "scripts"))

import a73_metric_contract as M  # noqa: E402


class AttemptContractTests(unittest.TestCase):
    def test_timeout_has_highest_priority(self):
        self.assertEqual(M.classify_attempt("", True, False, 0), "timeout")
        self.assertEqual(M.classify_attempt('{"lines":[]}', True, True, 0), "timeout")

    def test_empty_output_separate_from_silence(self):
        self.assertEqual(M.classify_attempt("   \n", False, False, 0), "empty_output")

    def test_strict_empty_is_intended_silence(self):
        self.assertEqual(M.classify_attempt('{"lines":[]}', False, True, 0), "strict_empty_intended_silence")

    def test_strict_nonempty(self):
        self.assertEqual(M.classify_attempt('{"lines":[{"speaker":"A","text":"やあ。"}]}', False, True, 1),
                         "strict_nonempty")

    def test_parse_failed_nonempty_never_silence(self):
        self.assertEqual(M.classify_attempt('{"lines":', False, False, 0), "parse_failed_nonempty")

    def test_meta_heuristic_markers(self):
        hit, marks = M.is_raw_meta_heuristic("やったこと: 会話生成\n```json\n{}\n```")
        self.assertTrue(hit)
        self.assertIn("やったこと", marks)
        self.assertIn("```", marks)
        miss, marks2 = M.is_raw_meta_heuristic("今日はいい天気だね。")
        self.assertFalse(miss)
        self.assertEqual(marks2, [])


class ParseErrorShapeTests(unittest.TestCase):
    def test_timeout_and_empty(self):
        self.assertEqual(M.parse_error_shape("", None, True), "timeout")
        self.assertEqual(M.parse_error_shape("  ", None, False), "empty_output")

    def test_json_error_shapes(self):
        self.assertEqual(M.parse_error_shape("```json\n{}\n```", "json_error:JSONDecodeError"),
                         "json_error_code_fence")
        self.assertEqual(M.parse_error_shape("{bad", "json_error:JSONDecodeError"), "json_error_object_start")
        self.assertEqual(M.parse_error_shape("前置き\n{}", "json_error:JSONDecodeError"),
                         "json_error_non_object_preamble")

    def test_format_and_schema_shapes(self):
        self.assertEqual(M.parse_error_shape("A|やあ", "stream_line_format"), "format_strict_violation")
        self.assertEqual(M.parse_error_shape("A|やあ", "missing_END_marker"), "format_strict_violation")
        self.assertEqual(M.parse_error_shape('{"lines":[]}', "top_keys_mismatch:['lines']"),
                         "schema_or_other_violation")


class EmbeddedJsonTests(unittest.TestCase):
    def test_scan_finds_embedded_object(self):
        raw = '前置きです。\n{"lines":[{"speaker":"A","text":"やあ。"}]}\n残っていること: なし'
        objs = list(M.iter_embedded_json_objects(raw))
        self.assertEqual(len(objs), 1)
        self.assertEqual(objs[0]["lines"][0]["speaker"], "A")

    def test_scan_ignores_malformed_braces(self):
        raw = '壊れた { と } の後で {"lines":[{"speaker":"A","text":"ok。"}]}'
        objs = list(M.iter_embedded_json_objects(raw))
        self.assertEqual(len(objs), 1)

    def test_find_exact_schema_picks_matching_object(self):
        raw = '{"note":"no"}\n{"lines":[{"speaker":"A","text":"ok。"}]}'
        seen = []

        def check(obj):
            seen.append(obj.get("lines") is not None)
            return "lines" in obj

        ok, scanned, obj = M.find_embedded_exact_schema(raw, check)
        self.assertTrue(ok)
        self.assertEqual(scanned, 2)
        self.assertIn("lines", obj)
        self.assertEqual(seen, [False, True])

    def test_find_exact_schema_none_when_no_object(self):
        ok, scanned, obj = M.find_embedded_exact_schema("テキストのみ", lambda o: True)
        self.assertFalse(ok)
        self.assertEqual(scanned, 0)
        self.assertIsNone(obj)


class ProjectionTests(unittest.TestCase):
    def test_rate_validation(self):
        with self.assertRaises(ValueError):
            M.validate_rate(1.5, "x")
        with self.assertRaises(ValueError):
            M.validate_rate(-0.1, "x")

    def test_project_parse_success_measured_retry(self):
        self.assertAlmostEqual(M.project_parse_success(0.75, 0.4375, 1), 0.859375)
        self.assertAlmostEqual(M.project_parse_success(0.75, 0.4375, 2), 0.9208984375)
        self.assertAlmostEqual(M.project_parse_success(0.875, 0.4375, 1), 0.9296875)

    def test_project_parse_success_edges(self):
        self.assertEqual(M.project_parse_success(0.4, 0.5, 0), 0.4)
        self.assertEqual(M.project_parse_success(0.4, 1.0, 1), 1.0)
        self.assertEqual(M.project_parse_success(1.0, 0.0, 5), 1.0)

    def test_project_quality(self):
        qc = 36 / 37
        got = M.project_quality(37 / 61, 7 / 16, qc, 1)
        expected = (1 - (1 - 37 / 61) * (1 - 7 / 16)) * qc
        self.assertAlmostEqual(got, expected)
        self.assertLess(got, 0.98)

    def test_required_base_rate_inverts_projection(self):
        req = M.required_base_rate_for_target(0.995, 0.4375, 1)
        self.assertAlmostEqual(req, 0.9911111111111112)
        self.assertGreaterEqual(M.project_parse_success(req, 0.4375, 1), 0.995 - 1e-12)
        req2 = M.required_base_rate_for_target(0.995, 0.4375, 2)
        self.assertAlmostEqual(req2, 0.9841975308641976)
        self.assertGreaterEqual(M.project_parse_success(req2, 0.4375, 2), 0.995 - 1e-12)

    def test_required_base_rate_edges(self):
        self.assertEqual(M.required_base_rate_for_target(0.0, 0.4, 1), 0.0)
        self.assertEqual(M.required_base_rate_for_target(1.0, 0.4, 1), 1.0)
        self.assertEqual(M.required_base_rate_for_target(0.5, 1.0, 1), 0.0)

    def test_min_retries_for_target(self):
        self.assertEqual(M.min_retries_for_target(0.75, 0.4375, 0.995), 7)
        self.assertEqual(M.min_retries_for_target(0.875, 0.4375, 0.995), 6)
        self.assertEqual(M.min_retries_for_target(0.999, 0.4375, 0.995), 0)
        self.assertIsNone(M.min_retries_for_target(0.5, 0.0, 0.9))
        self.assertTrue(math.isclose(M.project_parse_success(0.75, 0.4375, 7) >= 0.995, True))

    def test_required_conditional_quality(self):
        self.assertAlmostEqual(M.required_conditional_quality_for_target(0.98, 1.0), 0.98)
        self.assertAlmostEqual(M.required_conditional_quality_for_target(0.98, 0.973), 0.98 / 0.973)
        self.assertIsNone(M.required_conditional_quality_for_target(0.98, 0.0))


class ArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads((STAGE / "results" / "a73_metric_contract_audit.json").read_text(encoding="utf-8"))
        cls.feas = json.loads((STAGE / "results" / "a73_combined_feasibility.json").read_text(encoding="utf-8"))
        cls.manifest = json.loads((STAGE / "results" / "a73_input_sha256.json").read_text(encoding="utf-8"))

    def test_scope_flags_and_failure_record(self):
        scope = self.audit["scope"]
        self.assertEqual(scope["goal_id"], "G19")
        self.assertFalse(scope["gpu_used"])
        self.assertEqual(scope["paid_api_calls"], 0)
        self.assertEqual(scope["paid_api_usd"], 0)
        self.assertEqual(scope["new_model_generations"], 0)
        self.assertEqual(scope["canonical_ledger_edits"], 0)
        self.assertFalse(scope["achieved_claim"])
        self.assertIn("stopped", self.audit["primary_failure_reason"])
        self.assertIn("15 minutes", self.audit["primary_failure_reason"])
        self.assertIn("CPU-only", self.audit["alternative_method"])
        self.assertEqual(self.audit["model"], "opencode-go/deepseek-v4.1-flash")
        self.assertIn("CPU-only", self.feas["alternative_method"])

    def test_stored_cross_checks_all_match(self):
        cc = self.audit["stored_cross_checks"]
        self.assertTrue(cc["meta_files_all_match"])
        self.assertTrue(cc["stored_strict_fields_all_match"])
        self.assertTrue(cc["stored_analyses"]["all_match"])
        self.assertEqual(cc["stored_analyses"]["match_count"], cc["stored_analyses"]["total"])
        self.assertGreaterEqual(cc["stored_analyses"]["total"], 30)

    def test_input_manifest_hashes_match_disk(self):
        files = self.manifest["files"]
        self.assertGreaterEqual(len(files), 18)
        for entry in files:
            p = MULTI / entry["path"]
            self.assertTrue(p.exists(), entry["path"])
            self.assertEqual(p.stat().st_size, entry["bytes"], entry["path"])
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            self.assertEqual(h, entry["sha256"], entry["path"])

    def test_measured_values_consistent_across_outputs(self):
        u = self.audit["experiments"]["U_user_priority"]["quality"]["all"]
        self.assertEqual(u["n"], 61)
        self.assertEqual(u["strict_n"], 37)
        self.assertAlmostEqual(u["strict_parse_rate"], 37 / 61, places=6)
        self.assertAlmostEqual(u["strict_conditional_refined_reply_rate"], 36 / 37, places=6)
        self.assertAlmostEqual(u["all_attempt_refined_reply_rate"], 36 / 61, places=6)
        self.assertEqual(u["embedded_exact_json_n"], 9)
        m = self.feas["measured_inputs"]
        self.assertAlmostEqual(m["u_strict_parse_rate"], u["strict_parse_rate"], places=6)
        self.assertAlmostEqual(m["u_strict_conditional_refined_rate"],
                               u["strict_conditional_refined_reply_rate"], places=6)
        self.assertAlmostEqual(m["u_all_attempt_refined_rate"], u["all_attempt_refined_reply_rate"], places=6)
        self.assertEqual(m["retry_success_n"], 7)
        self.assertEqual(m["retry_n"], 16)
        self.assertAlmostEqual(m["retry_success_rate"], 7 / 16, places=6)

    def test_combined_targets_not_met(self):
        p = self.feas["projections"]
        self.assertFalse(p["format_best_raw"]["target_99_5_met_with_1_retry"])
        self.assertFalse(p["format_best_raw"]["target_99_5_met_with_2_retries"])
        self.assertFalse(p["format_best_normalized"]["target_99_5_met_with_1_retry"])
        self.assertFalse(p["format_best_normalized"]["target_99_5_met_with_2_independent_attempts"])
        self.assertFalse(p["u_user_priority_all_attempt_refined"]["target_98_met_with_1_retry"])
        self.assertFalse(p["u_user_priority_all_attempt_refined"]["target_98_met_at_unlimited_retry_ceiling"])
        self.assertFalse(p["u_after_nondestructive_extraction"]["target_98_met_with_1_retry"])
        self.assertEqual(p["format_best_raw"]["min_retries_after_base_for_99_5"], 7)
        self.assertEqual(p["format_best_normalized"]["min_retries_after_base_for_99_5"], 6)

    def test_no_canonical_ledgers_listed_as_inputs(self):
        forbidden = {
            "GOAL_REGISTRY.json", "EXPERIMENT_LEDGER.json", "RESEARCH_STATE.json",
            "GPU_RESOURCE_LEDGER.json", "TOKEN_USAGE_LEDGER.json",
        }
        for entry in self.manifest["files"]:
            self.assertNotIn(Path(entry["path"]).name, forbidden)


if __name__ == "__main__":
    unittest.main()

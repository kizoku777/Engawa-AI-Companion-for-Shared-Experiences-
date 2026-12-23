#!/usr/bin/env python3
"""Tests for A7-EVAL-PACKAGE-001 preparation artifacts (no ratings claimed)."""
from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
warnings.filterwarnings("ignore", category=ResourceWarning)
import build_eval_package_a7_2 as be  # noqa: E402


class EvalPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.TemporaryDirectory()
        cls.out = Path(cls.td.name) / "eval"
        cls.manifest, cls.items, cls.key, cls.audit = be.build_package(cls.out)
        with (cls.out / "HUMAN_BLIND_SHEET.csv").open(encoding="utf-8") as f:
            cls.sheet_rows = list(csv.DictReader(f))
        cls.key_doc = json.loads((cls.out / "HUMAN_BLIND_KEY.json").read_text(encoding="utf-8"))
        cls.ui = (cls.out / "human_blind_ui.html").read_text(encoding="utf-8")
        cls.protocol_md = (cls.out / "INDEPENDENT_JUDGE_PROTOCOL.md").read_text(encoding="utf-8")
        cls.rubric = json.loads((cls.out / "judge_rubric.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def test_screening_audit_covers_920_rows_with_flags(self):
        self.assertEqual(self.audit["source_rows"], 920)
        self.assertEqual(self.audit["outcome_counts"]["strict_success"], 644)
        self.assertEqual(self.audit["outcome_counts"]["contamination/meta_leak"], 82)
        for r in self.audit["rows"]:
            self.assertIn("attempt_outcome", r)
            self.assertIn("strict_success", r)
            self.assertIn("intended_silence", r)
            self.assertIn("eligible_for_human_quality_rating", r)
            self.assertIn("flag_strings", r)
        # intended silence never inferred from zero lines
        self.assertTrue(all(r["intended_silence"] is False for r in self.audit["rows"]))

    def test_blind_sheet_48_items_unique_scenes_and_methods_hidden(self):
        self.assertEqual(len(self.sheet_rows), 48)
        self.assertEqual(len({r["item_id"] for r in self.sheet_rows}), 48)
        self.assertEqual(len({k["scenario_id"] for k in self.key}), 48)
        self.assertEqual(set(k["method"] for k in self.key), set("ABCDEFGHIJKL"))
        for m in "ABCDEFGHIJKL":
            self.assertEqual(sum(1 for k in self.key if k["method"] == m), 4)
        self.assertEqual(sum(1 for r in self.sheet_rows if r["mode"] == "single"), 24)
        self.assertEqual(sum(1 for r in self.sheet_rows if r["mode"] == "duo"), 24)
        text = (self.out / "HUMAN_BLIND_SHEET.csv").read_text(encoding="utf-8")
        for k in self.key:
            self.assertNotIn(k["scenario_id"], text)
            self.assertNotIn(k["method_name"], text)
        for r in self.sheet_rows:
            self.assertNotIn("method", r)
            self.assertEqual(r["dialogue"].strip() != "", True)
            for c in be.SCORING:
                self.assertEqual(r[c], "")
            self.assertEqual(r["total_100"], "")
            self.assertTrue(r["screening_flags"])

    def test_key_is_separate_and_hidden_from_ui(self):
        self.assertEqual(self.key_doc["ratings_status"], "NOT_RUN_ZERO_HUMAN_RATINGS")
        self.assertEqual(self.key_doc["n_items"], 48)
        self.assertEqual(len(self.key_doc["key"]), 48)
        for it in self.items:
            self.assertIn(it["item_id"], self.ui)
        for k in self.key:
            self.assertNotIn(k["method_name"], self.ui)
            self.assertNotIn(k["scenario_id"], self.ui)
        self.assertNotIn('"method"', self.ui)
        self.assertNotIn("http://", self.ui)
        self.assertNotIn("https://", self.ui)
        self.assertIn("Export CSV", self.ui)
        self.assertIn("localStorage", self.ui)

    def test_independent_judge_protocol_excludes_deepseek_family(self):
        ji = self.rubric["judge_independence"]
        self.assertTrue(ji["must_not_be_same_family_as_generator"])
        self.assertIn("deepseek", ji["excluded_judge_patterns"])
        self.assertIn("DeepSeek", self.protocol_md)
        self.assertIn("0 human ratings", self.protocol_md)
        self.assertIn("0 independent-judge ratings", self.protocol_md)
        self.assertEqual(self.rubric["holds"]["a6_commentary_data"], "HELD_PENDING_RIGHTS_CONTRACT_CONFIRMATION")
        self.assertEqual(self.rubric["holds"]["opencode_go_deepseek_training_use"], "HELD_PENDING_TERMS_CONFIRMATION")
        self.assertFalse(self.rubric["holds"]["ratings_present"])
        self.assertEqual(self.rubric["scoring_weights"], be.SCORING)

    def test_future_direct_api_template_blank(self):
        with (self.out / "future_direct_api_sheet_template.csv").open(encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            self.assertIn("request_id", reader.fieldnames)
            self.assertIn("natural_20", reader.fieldnames)
            self.assertEqual(rows, [])

    def test_manifest_no_claims_and_hashes_match(self):
        self.assertEqual(self.manifest["status"], "FROZEN_PREPARATION_ONLY_NO_RATINGS")
        self.assertEqual(self.manifest["counts"]["human_ratings"], 0)
        self.assertEqual(self.manifest["counts"]["independent_judge_ratings"], 0)
        self.assertFalse(self.manifest["claims"]["human_evaluation_claimed"])
        self.assertFalse(self.manifest["claims"]["independent_judge_claimed"])
        self.assertEqual(self.manifest["hold_flags"]["a6_commentary_data"], "HELD_PENDING_RIGHTS_CONTRACT_CONFIRMATION")
        for name, meta in self.manifest["files"].items():
            self.assertEqual(be.sha256_file(self.out / name), meta["sha256"])

    def test_deterministic_rebuild(self):
        with tempfile.TemporaryDirectory() as td2:
            out2 = Path(td2) / "eval"
            be.build_package(out2)
            for name in ("HUMAN_BLIND_SHEET.csv", "HUMAN_BLIND_KEY.json", "human_blind_ui.html"):
                self.assertEqual((self.out / name).read_bytes(), (out2 / name).read_bytes())


if __name__ == "__main__":
    unittest.main()

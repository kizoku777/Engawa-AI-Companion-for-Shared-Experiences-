#!/usr/bin/env python3
"""Tests for A7.2 Android contract handoff artifacts."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_android_handoff_a7_2 as bh  # noqa: E402


class AndroidHandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.TemporaryDirectory()
        cls.out = Path(cls.td.name) / "android"
        cls.summary, cls.vectors = bh.build(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def test_vector_counts_and_actions(self):
        self.assertEqual(self.summary["vectors_total"], 926)
        self.assertEqual(self.summary["stage_a7_vectors"], 920)
        self.assertEqual(self.summary["synthetic_vectors"], 6)
        self.assertEqual(len(self.vectors), 926)
        self.assertEqual(len({v["vector_id"] for v in self.vectors}), 926)
        self.assertTrue(self.summary["all_display_gap_bounds_ok"])
        counts = self.summary["expected_action_counts"]
        self.assertEqual(counts["display"], 644)
        self.assertEqual(counts["reject_empty_output"], 152)  # 151 empty + 1 synthetic zero-line
        self.assertEqual(counts["reject_timeout"], 6)
        self.assertEqual(counts["reject_contamination_meta_leak"], 83)
        self.assertEqual(counts["reject_parse_failure"], 39)
        self.assertEqual(counts["intended_silence_no_display"], 1)

    def test_intended_silence_only_explicit(self):
        silence = [v for v in self.vectors if v["intended_silence"]]
        self.assertEqual(len(silence), 1)
        self.assertEqual(silence[0]["vector_id"], "synthetic_explicit_intended_silence")
        self.assertEqual(silence[0]["expected_action"], "intended_silence_no_display")
        zero_line_non_silence = [v for v in self.vectors if v["line_count"] == 0 and v["vector_id"] != "synthetic_explicit_intended_silence"]
        self.assertTrue(all(not v["intended_silence"] for v in zero_line_non_silence))

    def test_display_vectors_have_bounded_gaps(self):
        for v in self.vectors:
            if v["expected_action"] == "display":
                self.assertTrue(v["strict_success"])
                self.assertTrue(v["parsed_lines"])
                self.assertTrue(all(150 <= g <= 600 for g in v["display_gaps_ms"]))
                self.assertEqual(len(v["display_gaps_ms"]), max(0, len(v["parsed_lines"]) - 1))

    def test_status_no_device_or_product_claims(self):
        self.assertEqual(self.summary["android_device_e2e"], "UNVERIFIED_NOT_RUN")
        self.assertFalse(self.summary["product_wiring"])
        self.assertFalse(self.summary["main_merge"])
        self.assertFalse(self.summary["psd_modified"])
        self.assertFalse(self.summary["irodori_tts"])

    def test_files_written_and_handoff_exists(self):
        self.assertTrue((self.out / "android_contract_vectors.jsonl").exists())
        self.assertTrue((self.out / "android_contract_summary.json").exists())
        self.assertTrue((HERE.parent / "ANDROID_HANDOFF.md").exists())


if __name__ == "__main__":
    unittest.main()

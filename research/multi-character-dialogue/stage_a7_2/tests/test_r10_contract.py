#!/usr/bin/env python3
"""Unit tests for R10 frozen contract parser/evaluator (no model calls)."""
from __future__ import annotations
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))
import r10_prompts as RP
import a72_core as C


class R10ContractTests(unittest.TestCase):
    def test_ndjson_valid_duo(self):
        ev = RP.evaluate_output('{"s":"A","t":"やあ"}\n{"s":"B","t":"どうも"}', "duo", "combined")
        self.assertTrue(ev["strict_parse"])
        self.assertTrue(ev["contract_pass"])
        self.assertEqual([x["speaker"] for x in ev["lines"]], ["A", "B"])

    def test_ndjson_valid_single(self):
        ev = RP.evaluate_output('{"s":"A","t":"了解、止めるね。"}', "single", "combined")
        self.assertTrue(ev["contract_pass"])

    def test_ndjson_invalid_speaker_single(self):
        ev = RP.evaluate_output('{"s":"B","t":"だめ"}', "single", "combined")
        self.assertFalse(ev["contract_pass"])
        self.assertEqual(ev["failure_category"], "schema_invalid")

    def test_ndjson_extra_key(self):
        ev = RP.evaluate_output('{"s":"A","t":"やあ","extra":1}', "duo", "combined")
        self.assertFalse(ev["contract_pass"])
        self.assertEqual(ev["failure_category"], "schema_invalid")

    def test_ndjson_code_fence(self):
        ev = RP.evaluate_output('```json\n{"s":"A","t":"やあ"}\n```', "duo", "combined")
        self.assertFalse(ev["contract_pass"])

    def test_ndjson_empty(self):
        ev = RP.evaluate_output("", "duo", "combined")
        self.assertFalse(ev["contract_pass"])
        self.assertEqual(ev["failure_category"], "empty_output")

    def test_ndjson_truncated(self):
        ev = RP.evaluate_output('{"s":"A","t":"途中', "duo", "combined")
        self.assertFalse(ev["contract_pass"])
        self.assertEqual(ev["failure_category"], "truncated_or_invalid_json")

    def test_ndjson_filler_only(self):
        ev = RP.evaluate_output('{"s":"A","t":"うん"}', "single", "combined")
        self.assertTrue(ev["strict_parse"])
        self.assertFalse(ev["contract_pass"])
        self.assertEqual(ev["failure_category"], "filler_only")

    def test_timeout_fails(self):
        ev = RP.evaluate_output('{"s":"A","t":"やあ"}', "single", "combined", timed_out=True)
        self.assertFalse(ev["contract_pass"])
        self.assertEqual(ev["failure_category"], "timeout")

    def test_baseline_valid(self):
        ev = RP.evaluate_output('{"lines":[{"speaker":"A","text":"やあ。"}]}', "single", "baseline")
        self.assertTrue(ev["contract_pass"])

    def test_baseline_fence_fails(self):
        ev = RP.evaluate_output('```json\n{"lines":[{"speaker":"A","text":"やあ。"}]}\n```', "single", "baseline")
        self.assertFalse(ev["contract_pass"])

    def test_prompts_contain_head_and_reminder(self):
        sc = C.load_scenarios()["a7_c0001"]
        p = RP.build_combined_prompt(sc)
        self.assertTrue(p.startswith(RP.FORMAT_HEAD))
        self.assertIn("出力リマインダー", p)
        self.assertNotIn("JSONオブジェクトのみ: {\"lines\"", p)
        rp = RP.build_retry_prompt(p)
        self.assertTrue(rp.startswith(p))
        self.assertIn("形式のみ", rp)


if __name__ == "__main__":
    unittest.main()

"""Unit tests for Stage 2 real-screen pipeline (no GPU/API needed)."""
from __future__ import annotations

import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stage2_eval import attr_match, eval_ocr, norm_cat, rule_category  # noqa: E402


class TestReferenceAndEvaluation(unittest.TestCase):
    def test_dataset_counts_and_coverage(self):
        screens = json.loads((ROOT / "data" / "real_screens.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(screens), 200)
        self.assertLessEqual(len(screens), 500)
        cat = Counter(x["category"] for x in screens)
        self.assertGreaterEqual(cat["x_sns"], 80)
        self.assertGreaterEqual(cat["youtube"], 60)
        self.assertGreaterEqual(cat["web"], 60)
        self.assertGreaterEqual(cat["unknown_site"], 30)
        self.assertEqual({x["language"] for x in screens}, {"ja", "en", "zh-Hant", "zh-Hans"})
        self.assertEqual({x["split"] for x in screens}, {"train", "calib", "test"})
        urls = [x["final_url"] or x["url"] for x in screens]
        self.assertGreater(len(urls), 0)
        # split isolation by URL: no URL in more than one split
        url_splits = {}
        for x in screens:
            url_splits.setdefault(x["final_url"] or x["url"], set()).add(x["split"])
        self.assertTrue(all(len(v) == 1 for v in url_splits.values()))
        allowed = list((ROOT / "fixtures" / "real_screens_allowed").glob("*.jpg"))
        self.assertGreaterEqual(len(allowed), 50)

    def test_reference_extraction_shapes(self):
        screens = json.loads((ROOT / "data" / "real_screens.json").read_text(encoding="utf-8"))
        refs = json.loads((ROOT / "data" / "reference_screens.json").read_text(encoding="utf-8"))
        for s in screens[:20]:
            r = refs[s["screen_id"]]
            self.assertIn("reference_attribution", r)
            self.assertIsInstance(r["reference_lines"], list)
            self.assertGreater(len(r["reference_text"]), 0)

    def test_attr_match_and_category(self):
        self.assertTrue(attr_match("@ruiscience", "@RuiScience"))
        self.assertFalse(attr_match("@ruiscience", "someone_else"))
        self.assertTrue(attr_match("wikipedia:図書館", "Wikipedia - 図書館"))
        self.assertTrue(attr_match("mastodon.social", "www.mastodon.social"))
        self.assertEqual(norm_cat("sns"), "sns")
        self.assertEqual(norm_cat("YouTube"), "youtube")
        self.assertEqual(norm_cat("other website"), "other")
        self.assertEqual(rule_category("チャンネル登録 高評価 視聴回数 YouTube"), "youtube")
        self.assertEqual(rule_category("@someone Follow 123 posts replies"), "sns")

    def test_ocr_metric_sanity(self):
        ref = {"reference_lines": ["Hello world", "Second line 123"], "reference_text": "Hello world\nSecond line 123"}
        lines = [{"text": "Hello world", "bbox": [0, 0, 50, 10]}, {"text": "Second line 123", "bbox": [0, 20, 50, 10]}]
        # eval_ocr requires screens/refs dict keyed by screen_id
        screens = [{"screen_id": "x", "category": "web", "language": "en", "split": "test", "source_kind": "wikipedia"}]
        ev = eval_ocr({"x": lines}, screens, {"x": ref}, "perfect")
        self.assertAlmostEqual(ev["overall"]["cer"], 0.0, places=5)
        self.assertAlmostEqual(ev["overall"]["line_f1"], 1.0, places=5)
        bad = eval_ocr({"x": [{"text": "nothing", "bbox": [0, 0, 10, 10]}]}, screens, {"x": ref}, "bad")
        self.assertGreater(bad["overall"]["cer"], 0.5)


if __name__ == "__main__":
    unittest.main()

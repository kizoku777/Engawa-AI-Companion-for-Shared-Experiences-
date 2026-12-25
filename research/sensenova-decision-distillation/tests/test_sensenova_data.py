#!/usr/bin/env python3
"""Leakage/label/schema tests for the SenseNova-Decision screen benchmark."""
import json, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "dataset_manifest.jsonl"
SCENES = {"gameplay_combat", "gameplay_menu", "video_dialogue", "sns_feed", "web_article", "blackout_drm", "unknown"}


class TestSenseNovaData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recs = [json.loads(l) for l in MANIFEST.read_text(encoding="utf-8").splitlines() if l.strip()]

    def test_counts_and_unique_ids(self):
        self.assertEqual(len(self.recs), 600)
        self.assertEqual(len({r["id"] for r in self.recs}), 600)
        self.assertEqual(len({r["source_id"] for r in self.recs}), 200)
        for sp, n in [("train", 360), ("val", 90), ("test", 150)]:
            self.assertEqual(sum(1 for r in self.recs if r["split"] == sp), n)

    def test_source_session_split_has_no_leak(self):
        by_src = {}
        for r in self.recs:
            by_src.setdefault(r["source_id"], set()).add(r["split"])
        leaks = {k: v for k, v in by_src.items() if len(v) > 1}
        self.assertEqual(leaks, {})

    def test_label_schema(self):
        for r in self.recs:
            self.assertIn(r["scene_gt"], SCENES)
            self.assertIn(r["speak_gt"], (0, 1))
            self.assertEqual(len(r["bbox_gt"]), 4)
            for x in r["bbox_gt"]:
                self.assertGreaterEqual(x, 0.0); self.assertLessEqual(x, 1.0)
            self.assertTrue(r["bbox_valid"] == bool(r["is_positive"]))
            self.assertIn("features", r)
            for k in ["mc_residual", "hsv_dist", "ocr_chars_norm", "ocr_conf", "dhash_hamming", "raw_diff"]:
                self.assertIn(k, r["features"])

    def test_negative_categories_and_baseline_present(self):
        neg = {"static_idle", "pan_scroll", "flashing_ui_loop", "blackout_drm", "blurry_unreadable"}
        got = {r["category"] for r in self.recs if r["speak_gt"] == 0}
        self.assertEqual(got, neg)
        for r in self.recs:
            self.assertIn("baseline", r)
            self.assertIn("allowed", r["baseline"])

    def test_test_set_has_all_7_scene_classes(self):
        self.assertEqual({r["scene_gt"] for r in self.recs if r["split"] == "test"}, SCENES)

    def test_bbox_valid_only_positives(self):
        for r in self.recs:
            self.assertEqual(r["bbox_valid"], bool(r["speak_gt"]))


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Unit tests for realistic Japanese virtual screen dataset & real Wikipedia OOD manifest."""
from __future__ import annotations
import json, unittest
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
EXPECTED_FEATURES = {
    "first_frame", "raw_diff", "mc_residual", "hsv_dist", "dhash_hamming",
    "ocr_chars_norm", "ocr_conf", "luma_mean_norm", "luma_std_norm",
    "blackout_flag", "high_freq_energy", "shift_x_norm", "shift_y_norm",
}


class TestJpVirtualDataset(unittest.TestCase):
    def setUp(self):
        self.jp = [json.loads(l) for l in (DATA_DIR / "jp_virtual_manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        self.wiki = [json.loads(l) for l in (DATA_DIR / "real_wiki_ja_ood_manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

    def test_jp_count_and_splits(self):
        self.assertEqual(len(self.jp), 600)
        splits = {}
        for r in self.jp:
            splits[r["split"]] = splits.get(r["split"], 0) + 1
        self.assertEqual(splits, {"train": 360, "val": 90, "test": 150})

    def test_zero_source_leakage(self):
        by_src = {}
        for r in self.jp:
            by_src.setdefault(r["source_id"], set()).add(r["split"])
        leaks = {k: v for k, v in by_src.items() if len(v) > 1}
        self.assertEqual(leaks, {})

    def test_feature_contract(self):
        for r in self.jp:
            self.assertEqual(set(r["features"].keys()), EXPECTED_FEATURES)
            self.assertEqual(len(r["bbox_gt"]), 4)
            self.assertLess(r["bbox_gt"][0], r["bbox_gt"][2])
            self.assertLess(r["bbox_gt"][1], r["bbox_gt"][3])

    def test_real_wiki_ood_roles(self):
        roles = {}
        for r in self.wiki:
            roles[r["eval_role"]] = roles.get(r["eval_role"], 0) + 1
        self.assertEqual(roles.get("pos_fresh"), 15)
        self.assertEqual(roles.get("neg_static"), 15)
        self.assertEqual(roles.get("neg_scroll"), 15)

    def test_combat_bbox_diversity(self):
        boxes = {tuple(r["bbox_gt"]) for r in self.jp if r["category"] == "gameplay_combat"}
        self.assertGreaterEqual(len(boxes), 3, "HUD bbox should vary across layouts")


if __name__ == "__main__":
    unittest.main()

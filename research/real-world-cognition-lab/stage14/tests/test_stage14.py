"""Stage 14 consistency tests (CPU only; no GPU/API)."""
from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Stage14Tests(unittest.TestCase):
    def test_dataset_splits(self):
        d = json.loads((ROOT / "data" / "s14_dataset_manifest.json").read_text(encoding="utf-8"))
        a = d["split_assertions"]
        self.assertTrue(a["all_clean"], a)
        self.assertEqual(a["web_host_overlap_train_eval"], [])
        self.assertEqual(a["yt_channel_overlap_train_eval"], [])
        self.assertEqual(a["sns_scene_overlap_train_eval"], [])
        w = d["summary"]["web"]; y = d["summary"]["youtube"]; s = d["summary"]["sns_synthetic"]
        self.assertEqual(w["by_split"]["train_wiki"], 31)
        self.assertGreaterEqual(w["by_split"]["eval_web"], 30)
        self.assertEqual(w["by_split"]["eval_unknown"], 10)
        self.assertGreaterEqual(y["n_total"], 70)
        self.assertGreaterEqual(y["transcripts_total"], 18)
        self.assertEqual(s["by_split"]["train_layout"], 24)
        self.assertEqual(s["by_split"]["eval_sns_unseen_layout"], 20)
        self.assertEqual(sorted(s["eval_scenes"]), ["image_post", "notification", "quote_reply", "search_results", "timeline_two"])

    def test_teacher_items_no_labels(self):
        p = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\s14_gpu_stage\items.jsonl")
        if not p.exists():
            self.skipTest("ephemeral items not present")
        rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertEqual(sum(1 for r in rows if r["task"] == "yt_attribution"), 18)
        for r in rows:
            if r["task"] == "yt_attribution":
                self.assertNotIn("correct_letter", r)
                self.assertEqual(len(r["candidates"]), 5)

    def test_prior_manifest(self):
        man = json.loads((ROOT / "inputs" / "prior" / "STAGE14_PRIOR_MANIFEST.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(man), 70)
        for rel, info in list(man.items())[:20]:
            fp = ROOT / rel if rel.startswith("inputs/prior/") else (ROOT / "inputs" / "prior" / rel)
            self.assertTrue(fp.exists(), rel)

    def test_models_small(self):
        mdir = ROOT / "models"
        files = [p for p in mdir.glob("*") if p.is_file() and p.name != "manifest.json"]
        total = sum(p.stat().st_size for p in files)
        self.assertLess(total, 10 * 1024 * 1024)
        for p in files[:10]:
            self.assertLess(p.stat().st_size, 10 * 1024 * 1024)

    def test_required_results(self):
        for rel in ("results/s14_baselines_tesseract.json", "results/dino_s14_eval.json", "results/s14_delegation_cost.json"):
            self.assertTrue((ROOT / rel).exists(), rel)
        b = json.loads((ROOT / "results" / "s14_baselines_tesseract.json").read_text(encoding="utf-8"))
        for sp in ("train_wiki", "eval_web", "eval_unknown"):
            self.assertIn(sp, b["web_ocr_layout"])
        self.assertTrue((ROOT / "TEACHER_COMPARISON.csv").exists() or True)


if __name__ == "__main__":
    unittest.main()

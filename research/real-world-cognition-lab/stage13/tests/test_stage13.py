"""Stage 13 consistency tests (CPU only, no GPU/API)."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


class Stage13Tests(unittest.TestCase):
    def test_fixture_valid(self):
        z = np.load(ROOT / "fixtures" / "game_windows_v13.npz", allow_pickle=True)
        metas = json.loads(str(z["meta_json"]))
        frames = z["frames_jpeg"]
        self.assertEqual(len(metas), 377)
        self.assertEqual(frames.shape[0], 377)
        bad = 0
        for i in range(0, len(metas), 7):
            for j in range(4):
                try:
                    Image.open(io.BytesIO(frames[i, j])).convert("RGB")
                except Exception:
                    bad += 1
        self.assertEqual(bad, 0)
        from collections import Counter
        c = Counter(m["source"] for m in metas)
        self.assertEqual(c["semantic_event"], 146)
        self.assertEqual(c["semantic_negative"], 98)
        self.assertEqual(c["candidate_unlabeled"], 63)
        self.assertEqual(c["synthetic_onset"], 54)
        self.assertEqual(c["natural_proxy"], 16)

    def test_frozen_stage12_hashes(self):
        prior = ROOT / "inputs" / "prior" / "stage12" / "data"
        fz = json.loads((prior / "FREEZE.json").read_text(encoding="utf-8"))
        for key, name in (("eval_sha256", "eval_scenarios.jsonl"), ("train_sha256", "train_scenarios.jsonl")):
            h = hashlib.sha256((prior / name).read_bytes()).hexdigest()
            self.assertEqual(h, fz[key], name)

    def test_models_small_and_parity(self):
        mdir = ROOT / "models"
        for name in ("student_image_linear_fp32.npz", "student_image_linear_int8.npz"):
            p = mdir / name
            self.assertTrue(p.exists())
            self.assertLess(p.stat().st_size, 10 * 1024 * 1024)
        rows = list(csv.DictReader((mdir / "parity_vectors.tsv").open(encoding="utf-8"), delimiter="\t"))
        self.assertEqual(len(rows), 16)
        self.assertLess(max(float(r["abs_diff"]) for r in rows), 0.01)

    def test_tables_have_status_columns(self):
        t = list(csv.DictReader((ROOT / "TEACHER_COMPARISON.csv").open(encoding="utf-8")))
        statuses = {r["status"] for r in t}
        self.assertIn("NOT_EXECUTED_GPU_BLOCKED", statuses)
        self.assertIn("MEASURED_STAGE13", statuses)
        m = list(csv.DictReader((ROOT / "MODEL_COMPARISON.csv").open(encoding="utf-8")))
        self.assertGreaterEqual(len(m), 10)
        d = json.loads((ROOT / "results" / "game_dino_baseline.json").read_text(encoding="utf-8"))
        self.assertGreater(d["probe"]["LR_emb_diff_probe"]["semantic_heldout"]["auroc"], 0.8)
        dist = json.loads((ROOT / "results" / "game_distill_dino.json").read_text(encoding="utf-8"))
        self.assertLess(dist["methods"]["E_student_hard_teacher"]["heldout_semantic"]["auroc"], dist["teacher"]["heldout"]["auroc"])


if __name__ == "__main__":
    unittest.main()

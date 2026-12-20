"""CPU tests for Stage 10.5 semantic dataset, teacher parser, and Phase 1 ablation CSV."""
import csv, json, sys, unittest
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_5_common as S


class Stage105Test(unittest.TestCase):
    def test_semantic_dataset_schema_and_split_isolation(self):
        doc = json.loads((S.INPUTS / "semantic_events.json").read_text(encoding="utf-8"))
        ev = doc["events"]; negatives = doc["negatives"]
        self.assertGreaterEqual(len(ev), 100)
        self.assertGreaterEqual(len(negatives), 50)
        allowed = set(S.SEMANTIC_EVENTS)
        games_by_split = {}
        for e in ev:
            for k in ("event_id", "video_key", "game", "genre", "split", "t_s", "event_type", "subject", "evidence", "evidence_source", "confidence"):
                self.assertIn(k, e)
            self.assertIn(e["event_type"], allowed)
            self.assertGreaterEqual(e["t_s"], 0.0)
            self.assertTrue(len(e["evidence"]) > 5)
            games_by_split.setdefault(e["split"], set()).add(e["game"])
        # no game title shared across splits
        sets = list(games_by_split.values())
        for i in range(len(sets)):
            for j in range(i + 1, len(sets)):
                self.assertEqual(len(sets[i] & sets[j]), 0)
        ids = {e["event_id"] for e in ev}
        self.assertEqual(len(ids), len(ev))
        # evidence thumbnails cover every event
        z = np.load(S.FIX / "semantic_evidence.npz", allow_pickle=True)
        self.assertEqual(set(str(x) for x in z["ids"].tolist()), ids)
        self.assertTrue(all(len(b) > 100 for b in z["jpegs"].tolist()))

    def test_phase1_ablation_csv(self):
        rows = list(csv.DictReader((ROOT / "RESOLUTION_FPS_ABLATION.csv").open(encoding="utf-8")))
        full = [r for r in rows if r["setting_type"] == "full_frame"]
        roi = [r for r in rows if r["setting_type"] == "native_ROI_OCR_only"]
        self.assertEqual(len(full), 16)
        self.assertEqual(len(roi), 4)
        for r in full:
            self.assertTrue(float(r["auroc_frame_diff_max"]) > 0.5)
            self.assertGreater(float(r["feature_ms_p50"]), 0)
        # OCR non-empty rate should increase with resolution (160 < 320 < 640 < 960 < native ROI)
        by_res = {r["resolution"]: float(r["ocr_nonempty_rate"]) for r in full if r["fps"] == "1"}
        self.assertLess(by_res["160x90"], by_res["320x180"])
        self.assertLess(by_res["320x180"], by_res["640x360"])
        self.assertLess(by_res["640x360"], by_res["960x540"])
        self.assertLess(by_res["960x540"], float(roi[0]["ocr_nonempty_rate"]))

    def test_teacher_windows_and_parser(self):
        z = np.load(S.FIX / "teacher_windows.npz", allow_pickle=True)
        metas = json.loads(str(z["meta_json"])); fr = z["frames_jpeg"]
        self.assertEqual(fr.shape[0], len(metas)); self.assertEqual(fr.shape[1], 4)
        srcs = {m["source"] for m in metas}
        self.assertTrue({"synthetic_onset", "semantic_event", "semantic_negative", "natural_proxy"} <= srcs)
        for m in metas:
            self.assertIn("label_event", m); self.assertIn("frames_times", m)
            self.assertEqual(len(m["frames_times"]), 4)
            if "t_s" in m: self.assertLessEqual(max(m["frames_times"]), m["t_s"] + 1e-6)
        sys.path.insert(0, str(ROOT / "scripts"))
        import teacher_vlm_run as T
        p = T.extract_json('prefix ```json\n{"observed_facts":["a"],"primary_event_type":"damage","is_important":true,"win_loss":"none","confidence":0.8}\n```')
        self.assertEqual(p["primary_event_type"], "damage")
        norm = T.normalize_prediction(p)
        self.assertTrue(norm["valid"]); self.assertTrue(norm["is_important"]); self.assertEqual(norm["primary_event_type"], "damage")
        bad = T.normalize_prediction({"primary_event_type": "victory", "is_important": True, "importance": 0.9, "win_loss": "win"})
        self.assertTrue(bad["win_loss"] == "win")

    def test_teacher_comparison_has_no_fabricated_measurements(self):
        rows = list(csv.DictReader((ROOT / "TEACHER_COMPARISON.csv").open(encoding="utf-8")))
        self.assertGreaterEqual(len(rows), 4)
        # if no teacher predictions exist, every VLM row must be explicitly NOT_EXECUTED or reference-only
        preds = list((ROOT / "results").glob("teacher_predictions_*.json"))
        if not preds:
            for r in rows:
                if "Qwen" in r["model"]:
                    self.assertTrue(r["stage10_5_status"].startswith("NOT_EXECUTED") or r["stage10_5_status"].startswith("REFERENCE_ONLY"), r["model"])


if __name__ == "__main__":
    unittest.main()

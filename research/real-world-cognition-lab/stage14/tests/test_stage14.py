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
        for rel in ("results/s14_baselines_tesseract.json", "results/dino_s14_eval.json", "results/s14_delegation_cost.json",
                    "results/s14_baselines_rapidocr.json", "results/s14_dedupe_eval.json", "results/s14_matched_comparisons.json",
                    "results/s14_delegation_cost.json", "results/s14_teacher_eval_prior_b38293d_Qwen3-VL-2B.json"):
            self.assertTrue((ROOT / rel).exists(), rel)
        b = json.loads((ROOT / "results" / "s14_baselines_tesseract.json").read_text(encoding="utf-8"))
        for sp in ("train_wiki", "eval_web", "eval_unknown"):
            self.assertIn(sp, b["web_ocr_layout"])
            self.assertIn("n_headline_ref_ok", b["web_ocr_layout"][sp])
            self.assertIn("n_body_ref_ok", b["web_ocr_layout"][sp])
        self.assertEqual(b["web_ocr_layout"]["eval_web"]["n_headline_ref_ok"], 25)
        self.assertEqual(b["web_ocr_layout"]["eval_unknown"]["n_headline_ref_ok"], 9)
        r = json.loads((ROOT / "results" / "s14_baselines_rapidocr.json").read_text(encoding="utf-8"))
        self.assertEqual(r["web_ocr_layout"]["eval_web"]["n_headline_ref_ok"], 25)

    def test_prompt_build_no_format_crash(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("s14_teacher_run", ROOT / "gpu" / "s14_teacher_run.py")
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except Exception as e:  # torch/PIL may be absent in some envs
            self.skipTest(f"cannot import gpu runner locally: {e!r}")
        p = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\s14_gpu_stage\items.jsonl")
        if not p.exists():
            self.skipTest("ephemeral items not present")
        items = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        seen = set()
        for it in items:
            if it["task"] in seen:
                continue
            seen.add(it["task"])
            pr = mod.build_prompt(it)
            self.assertIsInstance(pr, str)
            self.assertNotIn("{lang}", pr); self.assertNotIn("{excerpt}", pr)
            if it["task"] == "web_structure":
                self.assertIn('{"app_or_site_type"', pr)
                self.assertIn("apparent language=", pr)
            if it["task"] == "yt_attribution":
                for c in it["candidates"]:
                    self.assertIn(str(c["title"]), pr)
        self.assertEqual(len(seen), 4)

    def test_models_not_adopted(self):
        m = json.loads((ROOT / "models" / "manifest.json").read_text(encoding="utf-8"))
        self.assertFalse(m["adopted_for_android"])
        self.assertEqual(m["n_adopted"], 0)
        self.assertLess(m["total_bytes"], 10 * 1024 * 1024)
        self.assertEqual(m["n_files"], len(m["files"]))

    def test_distill_decisions_not_adopted(self):
        for f in sorted((ROOT / "results").glob("s14_distill_*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            hs = d.get("headline_selector") or {}
            if not hs:
                continue
            rule = hs["heuristic_C_font_rank"]["eval"]["headline_hit_vs_dom"]
            for m in ("LR_teacher_distilled", "MLP8_teacher_distilled"):
                h = hs[m]["eval"]["headline_hit_vs_dom"]; mc = hs[m]["eval_vs_heuristic_C_mcnemar_exact"]
                self.assertFalse(h > rule and mc["p_exact_two_sided"] < 0.05, f"{f.name} {m} would be adopted")

    def test_teacher_pred_2b_present_and_clean(self):
        p = ROOT / "results" / "s14_teacher_pred_Qwen3-VL-2B.jsonl"
        if not p.exists():
            self.skipTest("2B predictions not present")
        rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertEqual(len(rows), 202)
        self.assertGreater(sum(1 for r in rows if r.get("valid")), 150)
        ev = json.loads((ROOT / "results" / "s14_teacher_eval_s14_Qwen3-VL-2B.json").read_text(encoding="utf-8"))
        self.assertEqual(ev["web_structure"]["by_split"]["eval_web"]["json_valid_rate"], 1.0)
        self.assertAlmostEqual(ev["yt_attribution"]["by_split"]["eval_channel"]["accuracy"], 1.0)

    def test_dom_labels_for_new_pages(self):
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import s14_features as F
        p = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\s14-data\dom_raw")
        if not p.exists():
            self.skipTest("ephemeral dom_raw not present")
        d = json.loads((ROOT / "data" / "s14_dataset_manifest.json").read_text(encoding="utf-8"))
        new_ids = [w["id"] for w in d["web"] if w.get("origin") == "new_s14"]
        with_html = sum(1 for i in new_ids if (p / f"{i}.html").exists())
        self.assertGreaterEqual(with_html, 35)
        ok = sum(1 for i in new_ids if (F.dom_labels_for(i).get("h1") or F.dom_labels_for(i).get("title")))
        self.assertGreaterEqual(ok, 35)


if __name__ == "__main__":
    unittest.main()

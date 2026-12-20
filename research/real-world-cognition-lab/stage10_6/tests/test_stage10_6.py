"""CPU tests for Stage 10.6 artifacts (no GPU, no paid API, read-only on sibling stages).
Run from the stage10_6 directory:
    python -X utf8 -m unittest discover -s tests -p "test_stage10_6.py" -v
"""
from __future__ import annotations
import csv, hashlib, json, sys, unittest
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S  # noqa: E402
import teacher_vlm_run_v2 as T  # noqa: E402


def lj(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


class TestDatasetV2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = lj(ROOT / "inputs" / "semantic_events_v2.json")
        cls.stats = lj(ROOT / "results" / "dataset_v2_stats.json")

    def test_counts_and_tiers(self):
        se, pe, neg = self.ds["semantic_events"], self.ds["ocr_proxy_events"], self.ds["negatives"]
        self.assertEqual(len(se), 147)
        self.assertEqual(len(pe), 718)
        self.assertEqual(len(se) + len(pe), 865)
        self.assertEqual(len(neg), 164)
        self.assertEqual({e["tier"] for e in se}, {"analyst_semantic"})
        self.assertEqual({e["tier"] for e in pe}, {"ocr_proxy"})
        self.assertEqual(sum(self.stats["semantic_by_type"].values()), 147)
        self.assertEqual(sum(self.stats["semantic_by_split"].values()), 147)
        self.assertEqual(sum(self.stats["proxy_by_split"].values()), 718)
        self.assertEqual(self.stats["n_negatives"], 164)

    def test_title_disjoint_splits(self):
        tr, va, te = set(S.TRAIN_TITLES), set(S.VAL_TITLES), set(S.FINAL_TEST_TITLES)
        self.assertFalse(tr & va)
        self.assertFalse(tr & te)
        self.assertFalse(va & te)
        self.assertEqual(tr | va | te, set(S.TRAIN_TITLES) | set(S.VAL_TITLES) | set(S.FINAL_TEST_TITLES))
        ev = self.ds["semantic_events"] + self.ds["ocr_proxy_events"] + self.ds["negatives"]
        for e in ev:
            sp, g = e.get("split"), e.get("game")
            if sp == "train":
                self.assertIn(g, tr, f"{g} in train")
            elif sp == "val":
                self.assertIn(g, va, f"{g} in val")
            elif sp == "final_test":
                self.assertIn(g, te, f"{g} in final_test")
            else:
                self.fail(f"unexpected split {sp}")
        self.assertEqual(self.stats["title_splits"]["unit"], "game title")


class TestTeacherFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        z = np.load(ROOT / "fixtures" / "teacher_windows_v2.npz", allow_pickle=True)
        cls.z = z
        cls.metas = json.loads(str(z["meta_json"]))
        cls.stats = lj(ROOT / "results" / "teacher_windows_v2_stats.json")
        cls.subsets = lj(ROOT / "fixtures" / "teacher_subsets_v2.json")

    def test_fixture_shape(self):
        self.assertEqual(len(self.metas), 294)
        self.assertEqual(self.z["frames_jpeg"].shape[:2], (294, 4))
        self.assertEqual(self.z["frame_now_hi_jpeg"].shape[0], 294)
        self.assertEqual(self.stats["n_windows"], 294)
        self.assertEqual(sum(self.stats["by_split"].values()), 294)
        self.assertEqual(sum(self.stats["by_important"].values()), 294)
        self.assertEqual(self.stats["by_important"]["1"], 245)
        self.assertEqual(self.stats["by_important"]["0"], 49)

    def test_no_nearby_frame_leakage_claim(self):
        # Every meta has 4 frame timestamps and a 6 s selection spacing policy recorded.
        for m in self.metas:
            self.assertEqual(len(m.get("frames_times") or []), 4)
        self.assertEqual(self.stats["selection"]["semantic_spacing_s"], 6.0)
        self.assertEqual(self.stats["selection"]["proxy_spacing_s"], 6.0)

    def test_subsets_nested_and_valid(self):
        ids = {m["window_id"] for m in self.metas}
        mode = self.subsets["mode42"]["window_ids"]
        model = self.subsets["model30"]["window_ids"]
        self.assertEqual(len(mode), 42)
        self.assertEqual(len(set(mode)), 42)
        self.assertEqual(len(model), 30)
        self.assertEqual(len(set(model)), 30)
        self.assertTrue(set(model) <= set(mode) <= ids)


class TestTeacherPromptAndParser(unittest.TestCase):
    def test_prompt_has_no_labels_title_or_future(self):
        meta = {"window_id": "x", "game": "SECRET_TITLE_ZZZ", "genre": "fps", "coarse_group": "shooter",
                "label_event": "victory", "label_important": 1, "ocr_texts": ["", "", "", "VICTORY"],
                "past_ocr_events": [], "hud_context": {"a": 1}}
        for mode in "ABCDEFG":
            vis = {"A": "single", "B": "hi", "C": "comp", "D": "roi", "E": "comp", "F": "comp", "G": "comp"}[mode]
            p = T.prompt_for(mode, meta, vis)
            self.assertIn("Return ONLY one valid JSON object", p)
            self.assertNotIn("SECRET_TITLE_ZZZ", p, f"game title leaked in mode {mode}")
            self.assertNotIn("label_event", p)
            self.assertNotIn('"label_important"', p)
            # labels are never injected as text; the word victory appears only in the allowed enum list
            self.assertNotIn("ground truth: victory", p.lower())

    def test_extract_json_variants(self):
        self.assertEqual(T.extract_json('{"a": 1}'), {"a": 1})
        self.assertEqual(T.extract_json('```json\n{"a": 2}\n```'), {"a": 2})
        self.assertEqual(T.extract_json('prefix {"a": {"b": 3}} suffix'), {"a": {"b": 3}})
        self.assertIsNone(T.extract_json('{"a": 1, "b": "trunc'))
        self.assertIsNone(T.extract_json("not json"))

    def test_normalize(self):
        parsed = {"observed_facts": ["f1"], "current_state": "play", "important_events": [{"event_type": "Victory", "evidence": "banner", "confidence": 0.9}],
                  "change_since_previous": "score", "causal_candidates": ["player won"], "relation_to_past": "none",
                  "win_loss_evidence": "victory banner", "importance": "0.8", "uncertainty": 0.2, "abstain": "false",
                  "unknown": False, "primary_event_type": "victory", "is_important": True, "win_loss": "win", "consult_cloud_llm": False}
        n = T.normalize(parsed)
        self.assertTrue(n["valid"])
        self.assertEqual(n["primary_event_type"], "victory")
        self.assertEqual(n["event_types"], ["victory"])
        self.assertTrue(n["is_important"])
        self.assertEqual(n["win_loss"], "win")
        self.assertAlmostEqual(n["importance"], 0.8)
        self.assertFalse(n["consult_cloud_llm"])
        self.assertFalse(T.normalize(None)["valid"])

    def test_normalize_defaults_and_invalid_wl(self):
        n = T.normalize({"primary_event_type": "reward", "is_important": "yes", "win_loss": "draw"})
        self.assertEqual(n["win_loss"], "uncertain")
        self.assertTrue(n["is_important"])
        self.assertFalse(n["abstain"])

    def test_hud_roi_and_inputs(self):
        from PIL import Image
        import io
        buf = io.BytesIO(); Image.new("RGB", (320, 180), (200, 10, 10)).save(buf, format="JPEG"); jb = buf.getvalue()
        frames = [np.frombuffer(jb, dtype=np.uint8)] * 4
        meta = {"frames_times": [-4.0, -2.0, -1.0, 0.0]}
        for mode, expect in [("A", (320, 180)), ("B", (320, 180)), ("C", (960, 560)), ("D", (960, 560)), ("E", (960, 560)), ("F", (960, 560)), ("G", (960, 560))]:
            imgs, desc = T.build_inputs(mode, meta, frames, jb)
            self.assertEqual(len(imgs), 1)
            self.assertEqual(imgs[0].size, expect, f"mode {mode}")


class TestTablesAndArtifacts(unittest.TestCase):
    def test_tables_exist_with_rows(self):
        for name, min_rows in [("TEACHER_COMPARISON.csv", 10), ("MODEL_COMPARISON.csv", 30), ("ABLATION_RESULTS.csv", 30)]:
            p = ROOT / name
            self.assertTrue(p.exists(), name)
            with p.open(encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertGreaterEqual(len(rows), min_rows, name)
        with (ROOT / "TEACHER_COMPARISON.csv").open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        statuses = {r["execution_status"] for r in rows}
        self.assertTrue(any("PENDING_GPU" in s for s in statuses) or any("measured_gpu" in s for s in statuses))

    def test_failure_cases_and_scored(self):
        fc = lj(ROOT / "FAILURE_CASES.json")
        self.assertGreaterEqual(len(fc["cases"]), 10)
        for c in fc["cases"]:
            for k in ("case_id", "phase", "category", "title", "status"):
                self.assertIn(k, c)
        sc = lj(ROOT / "results" / "teacher_v2_scored.json")
        self.assertIn(sc["status"], ("measured", "PENDING_GPU_ALLOCATION"))

    def test_required_deliverables_present(self):
        for name in ["FINAL_REPORT.md", "OSS_TECHNOLOGY_SURVEY.md", "DATASET_MANIFEST.json", "TEACHER_COMPARISON.csv", "TEACHER_FAILURE_ANALYSIS.md",
                     "SEMANTIC_GAME_UNDERSTANDING_REPORT.md", "ACTIVE_PERCEPTION_REPORT.md", "OCR_MULTILINGUAL_REPORT.md", "DISTILLATION_REPORT.md",
                     "MODEL_COMPARISON.csv", "ABLATION_RESULTS.csv", "MEMORY_INTEGRATION_SPEC.md", "HUMOR_INTEGRATION_SPEC.md",
                     "ANDROID_INTEGRATION_HANDOFF.md", "API_COST_ESTIMATION.md", "FAILURE_CASES.json", "LICENSE_AUDIT.md", "CU_USAGE.md",
                     "REPRODUCE.md", "PROGRESS.md", "RESEARCH_STATE.json", "SHA256SUMS.txt"]:
            self.assertTrue((ROOT / name).exists(), f"missing {name}")

    def test_sha256sums_verify(self):
        p = ROOT / "SHA256SUMS.txt"
        lines = [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertGreater(len(lines), 30)
        bad = []
        for ln in lines:
            h, rel = ln.split("  ", 1)
            f = ROOT / rel.strip()
            if not f.exists():
                bad.append(rel); continue
            got = hashlib.sha256(f.read_bytes()).hexdigest()
            if got != h:
                bad.append(rel)
        self.assertEqual(bad, [], f"SHA256 mismatch: {bad[:5]}")


if __name__ == "__main__":
    unittest.main(verbosity=2)

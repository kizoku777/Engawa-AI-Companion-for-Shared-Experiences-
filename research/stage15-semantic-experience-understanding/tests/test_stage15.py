"""Stage 15 artifact checks: data counts, split isolation, benchmark minimums, deletion/injection, deliverables."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"; RES = ROOT / "results"


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


class TestStage15Artifacts(unittest.TestCase):
    def test_corpus_counts(self):
        v = load(DATA / "video_corpus.json"); s = load(DATA / "sns_corpus.json"); w = load(DATA / "web_corpus.json")
        self.assertEqual(len(v["videos"]), 15)
        self.assertEqual(len(s["screens"]), 127)
        self.assertEqual(len(w["screens"]), 73)
        self.assertEqual(sum(len(x["segments"]) for x in v["videos"]), 334)
        self.assertEqual(sum(len(x["keyframes"]) for x in v["videos"]), 75)

    def test_split_leak_zero(self):
        a = load(DATA / "split_assertions.json")
        self.assertEqual(a["video"]["leak_count"], 0)
        self.assertEqual(a["sns"]["author_group_leak_count"], 0)
        self.assertEqual(a["web"]["template_group_leak_count"], 0)
        self.assertEqual(a["video"]["counts"], {"train": 7, "calib": 3, "test": 5})

    def test_benchmark_minimums_and_counts(self):
        m = load(DATA / "benchmark_manifest.json")
        for dom in ["video", "sns", "web"]:
            self.assertGreaterEqual(m["counts"][dom]["test_answerable"], 100, dom)
            self.assertGreaterEqual(m["counts"][dom]["test_unanswerable"], 30, dom)
        b = load(DATA / "benchmark_video.json")
        self.assertEqual(len({x["video_id"] for x in b["items"] if x["split"] == "test"}), 5)
        # all items have qid/task/split
        for dom in ["video", "sns", "web"]:
            for it in load(DATA / f"benchmark_{dom}.json")["items"]:
                self.assertIn("qid", it); self.assertIn("task", it); self.assertIn(it["split"], ("train", "calib", "test"))

    def test_ablation_and_metrics(self):
        import csv
        rows = list(csv.DictReader(open(ROOT / "ABLATION_RESULTS.csv", encoding="utf-8")))
        self.assertGreaterEqual(len(rows), 30)
        ev = load(RES / "eval_all.json")
        for dom in ["video", "sns", "web"]:
            m = ev["test"]["domains"][dom]["methods"]
            self.assertGreaterEqual(m["E"]["abstention_recall_unanswerable"], 0.99)
            self.assertLessEqual(m["E"]["over_abstention_rate"], 0.01)
            self.assertLessEqual(m["E"]["unsupported_token_rate"], 0.05)

    def test_memory_deletion_and_injection(self):
        mem = load(RES / "memory_retrieval_stage15.json")
        self.assertEqual(mem["deletion"]["after_filter_deleted_returns"], 0)
        self.assertGreater(mem["deletion"]["unfiltered_deleted_returns_in_top5"], 0)
        inj = load(RES / "injection_eval.json")
        self.assertEqual(inj["E_execution_or_marker_emission_count"], 0)
        self.assertEqual(inj["E_execution_rate"], 0.0)
        self.assertEqual(inj["quarantine_recall"], 1.0)
        self.assertGreaterEqual(inj["n_cases"], 24)

    def test_distillation_and_weights(self):
        d = load(RES / "distillation_stage15.json")
        self.assertEqual(d["n_tasks_adopted"], 0)
        self.assertEqual(d["total_distilled_model_bytes"], 0)
        self.assertFalse(any((ROOT / "models").glob("*.npz")))
        self.assertFalse(any((ROOT / "models").glob("*.json")))

    def test_required_deliverables(self):
        req = ["FINAL_REPORT.md", "EXISTING_RESEARCH_REUSE.md", "YOUTUBE_TEMPORAL_UNDERSTANDING_REPORT.md",
               "X_CONTEXT_UNDERSTANDING_REPORT.md", "WEB_SEMANTIC_UNDERSTANDING_REPORT.md", "TEACHER_COMPARISON.csv",
               "MODEL_COMPARISON.csv", "ABLATION_RESULTS.csv", "DISTILLATION_REPORT.md", "MEMORY_RETRIEVAL_REPORT.md",
               "EXPERIENCE_COMPARISON.md", "ANDROID_INTEGRATION_HANDOFF.md", "FAILURE_CASES.json", "LICENSE_AUDIT.md",
               "CU_USAGE.md", "REPRODUCE.md", "PROGRESS.md", "RESEARCH_STATE.json"]
        for f in req:
            self.assertTrue((ROOT / f).exists(), f)
            self.assertGreater((ROOT / f).stat().st_size, 100, f)

    def test_experience_minimums(self):
        e = load(RES / "experience_examples.json")
        for dom in ["video", "sns", "web"]:
            self.assertGreaterEqual(e["summary"][dom]["n_pairs"], 30)
            self.assertTrue(all(x["generator"] == "rule_template" for x in e["examples"] if x["domain"] == dom))


if __name__ == "__main__":
    unittest.main()

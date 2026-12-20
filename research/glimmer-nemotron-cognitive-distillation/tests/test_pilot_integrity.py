from __future__ import annotations

import hashlib
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]
PRIOR = RESEARCH_DIR / "inputs" / "prior"
PILOT = RESEARCH_DIR / "data" / "pilot"
sys.path.insert(0, str(RESEARCH_DIR / "scripts"))

import evaluate_glimmer as eg  # noqa: E402
import evaluate_nemotron as en  # noqa: E402


def load_jsonl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def walk_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from walk_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk_keys(v)


class PriorInputsTest(unittest.TestCase):
    def test_manifest_checksums(self):
        manifest = json.loads((PRIOR / "PRIOR_MANIFEST.json").read_text(encoding="utf-8"))
        self.assertGreater(len(manifest["files"]), 100)
        for rec in manifest["files"]:
            p = PRIOR / rec["path"]
            self.assertTrue(p.exists(), rec["path"])
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            self.assertEqual(h, rec["sha256"], rec["path"])

    def test_license_files(self):
        lic = RESEARCH_DIR / "licenses" / "LICENSE_FILES_MANIFEST.json"
        m = json.loads(lic.read_text(encoding="utf-8"))
        for name, rec in m.items():
            p = RESEARCH_DIR / "licenses" / name
            self.assertTrue(p.exists(), name)
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), rec["sha256"])


class GlimmerPilotTest(unittest.TestCase):
    def test_screen_inputs_no_reference_leak(self):
        items = load_jsonl(PILOT / "glimmer_screen_inputs.jsonl")
        refs = json.loads((PILOT / "glimmer_screen_references.json").read_text(encoding="utf-8"))
        self.assertEqual(len(items), 302)
        self.assertEqual(len(refs), 302)
        bad = {"expected_option", "reference_text", "reference_important_lines", "reference_attribution", "gold_answer_tokens", "gold_answer_text", "query_keywords"}
        for x in items:
            self.assertEqual(len(set(walk_keys(x)) & bad), 0, x["item_id"])
        self.assertEqual(Counter(x["split"] for x in items), {"train": 168, "calib": 55, "test": 79})
        test = [x for x in items if x["split"] == "test"]
        self.assertEqual(Counter(x["category"] for x in test), {"x_sns": 32, "youtube": 19, "web": 17, "unknown_site": 11})
        self.assertEqual(set(x["language"] for x in test), {"ja", "en", "zh-Hant", "zh-Hans"})

    def test_video_inputs_future_blind(self):
        items = load_jsonl(PILOT / "glimmer_video_inputs.jsonl")
        refs = json.loads((PILOT / "glimmer_video_references.json").read_text(encoding="utf-8"))
        self.assertEqual(len(items), 65)
        self.assertEqual(set(x["video_id"] for x in items), {"4-H_and_NASA", "SpaceToGround"})
        bad = {"gold_answer_tokens", "gold_answer_text", "gold_evidence_ids", "expected_abstain", "gold_label"}
        for x in items:
            self.assertEqual(len(set(walk_keys(x)) & bad), 0, x["item_id"])
            self.assertFalse(x["uses_future_media"])
            for sec in x["frame_seconds"]:
                self.assertLessEqual(sec, x["cutoff"] + 1e-6)
                self.assertGreaterEqual(sec, 0)
            for s in x["transcript_segments"]:
                self.assertLessEqual(s["start"], x["cutoff"] + 1e-6)
        man = json.loads((PILOT / "PILOT_MANIFEST.json").read_text(encoding="utf-8"))
        self.assertEqual(man["video"]["pilot_core_n"], 36)
        self.assertTrue(set(man["video"]["pilot_core_ids"]).issubset({x["item_id"] for x in items}))
        self.assertEqual(len(refs), 65)


class NemotronPilotTest(unittest.TestCase):
    def test_inputs_no_expected_labels(self):
        items = load_jsonl(PILOT / "nemotron_inputs.jsonl")
        refs = json.loads((PILOT / "nemotron_references.json").read_text(encoding="utf-8"))
        self.assertEqual(len(items), len(refs))
        self.assertEqual(len(items), 538)
        bad = {"expected_option", "expected", "correct", "label_provenance", "gold_answer_tokens", "gold_evidence_ids"}
        for x in items:
            self.assertEqual(len(set(walk_keys(x)) & bad), 0, x["item_id"])
        counts = Counter((x["axis"], x["split"]) for x in items)
        self.assertEqual(counts[("humor_reaction", "calib")], 120)
        self.assertEqual(counts[("humor_reaction", "test")], 240)
        self.assertEqual(counts[("body_animation", "calib")], 20)
        self.assertEqual(counts[("body_animation", "test")], 40)
        for iid, r in refs.items():
            self.assertIn(r["expected_option"], en.OPTIONS_BY_AXIS[r["axis"]], iid)

    def test_stage12_split_per_category(self):
        items = load_jsonl(PILOT / "nemotron_inputs.jsonl")
        refs = json.loads((PILOT / "nemotron_references.json").read_text(encoding="utf-8"))
        per = Counter()
        for x in items:
            if x["axis"] == "humor_reaction":
                cat = refs[x["item_id"]]["category"]
                per[(cat, x["split"])] += 1
        cats = sorted({k[0] for k in per})
        self.assertEqual(len(cats), 20)
        for c in cats:
            self.assertEqual(per[(c, "calib")], 6, c)
            self.assertEqual(per[(c, "test")], 12, c)


class MetricTest(unittest.TestCase):
    def test_tokens_and_mcnemar(self):
        self.assertEqual(eg.content_tokens("The library has books 図書館"), ["library", "books", "図書", "書館"])
        self.assertAlmostEqual(eg.exact_mcnemar(0, 0), 1.0)
        self.assertAlmostEqual(eg.exact_mcnemar(5, 0), 0.0625)

    def test_video_eval_item(self):
        item = {"qid": "q", "task": "current_topic", "gold_evidence_ids": ["v:s0"], "gold_answer_tokens": ["astronaut", "whitson"]}
        good = {"abstain": False, "answer": "astronaut Peggy Whitson", "evidence_ids": ["v:s0"]}
        r = eg.eval_video_item(item, good)
        self.assertTrue(r["answer_correct"])
        self.assertTrue(r["evidence_correct"])
        self.assertFalse(r["over_abstain"])
        un = {"qid": "q2", "task": "unanswerable_future", "expected_abstain": True, "gold_evidence_ids": []}
        self.assertTrue(eg.eval_video_item(un, {"abstain": True, "answer": ""})["abstain_correct"])
        self.assertTrue(eg.eval_video_item(un, {"abstain": False, "answer": "later"})["hallucinated"])

    def test_nemotron_helpers(self):
        self.assertEqual(en.prov_group("authored synthetic protocol probe (API routing/guard reference)"), "authored_probe")
        rows = [{"expected": "a", "predicted": "a", "probabilities": {"a": .8, "b": .2}, "confidence_model": .5},
                {"expected": "b", "predicted": "a", "probabilities": {"a": .6, "b": .4}, "confidence_model": .2}]
        cal = en.calibration_metrics(rows, ["a", "b"])
        self.assertAlmostEqual(cal["accuracy"], .5)
        self.assertGreater(cal["ece_top_prob_10bin"], 0)
        self.assertAlmostEqual(en.macro_f1(["a", "a", "b"], ["a", "b", "b"], ["a", "b"]), 2 / 3)

    def test_screen_metric_helpers_import(self):
        # stage2_eval functions are importable from frozen prior source
        self.assertTrue(callable(eg.evaluate_predictions))
        self.assertTrue(callable(eg.concat_lines))


class NoBigWeightsTest(unittest.TestCase):
    def test_no_teacher_weights_in_repo(self):
        for ext in ("*.safetensors", "*.gguf", "*.bin", "*.pt", "*.pth"):
            hits = list(RESEARCH_DIR.rglob(ext))
            self.assertEqual(hits, [], f"large model weights must not be committed: {hits[:3]}")


if __name__ == "__main__":
    unittest.main()

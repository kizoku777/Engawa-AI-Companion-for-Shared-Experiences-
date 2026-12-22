#!/usr/bin/env python3
"""Unit tests for G1-DIAG-002 and G1-DATA-001 (CPU-only, no model calls)."""
from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
for _p in (HERE, RESEARCH_DIR / "stage_a3" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import g1_build_dataset as ds  # noqa: E402
import g1_diagnose_e1 as diag  # noqa: E402


class TestG1Diag002(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stored = json.loads((STAGE_A4 / "results" / "g1_diag_e1.json").read_text(encoding="utf-8"))

    def test_diag_honesty_and_schema(self):
        d = self.stored
        self.assertEqual(d["schema"], "engawa-g1-diag-e1-v1")
        self.assertEqual(d["goal_id"], "G1")
        self.assertEqual(d["experiment_id"], "G1-DIAG-002")
        self.assertFalse(d["g1_evidence"])
        self.assertFalse(d["gpu_used"])
        self.assertEqual(d["paid_api_calls"], 0)
        self.assertFalse(d["achieved_claim"])
        self.assertFalse(d["passed"])
        self.assertEqual(d["goal_status"], "RESEARCHING")
        self.assertEqual(d["inputs"]["teacher"]["records"], 72)
        self.assertEqual(d["inputs"]["judge"]["records"], 24)

    def test_diag_raw_metrics_match_e1_and_findings(self):
        d = self.stored
        tm = d["teacher"]["by_method"]
        jm = d["judge"]["by_method"]
        self.assertEqual(tm["C_normal"]["strict_json_records"], 24)
        self.assertEqual(tm["D_A3"]["strict_json_records"], 7)
        self.assertEqual(tm["D_A4"]["strict_json_records"], 18)
        self.assertEqual(tm["C_normal"]["user_explicit_reply_visible_count"], 3)
        self.assertEqual(tm["D_A3"]["user_explicit_reply_visible_count"], 3)
        self.assertEqual(tm["D_A4"]["user_explicit_reply_visible_count"], 1)
        self.assertAlmostEqual(tm["D_A4"]["user_explicit_reply_visible_rate"], 0.1667, places=4)
        self.assertEqual(tm["C_normal"]["visible_spoken"], 96)
        self.assertEqual(tm["D_A3"]["visible_spoken"], 43)
        self.assertEqual(tm["D_A4"]["visible_spoken"], 46)
        self.assertEqual(jm["C_normal"]["overall"], 3.5)
        self.assertEqual(jm["D_A3"]["overall"], 3.25)
        self.assertEqual(jm["D_A4"]["overall"], 3.25)
        self.assertEqual(jm["C_normal"]["user_reply_null_when_user_present"], 2)
        self.assertEqual(jm["D_A3"]["user_reply_null_when_user_present"], 1)
        self.assertEqual(jm["D_A4"]["user_reply_null_when_user_present"], 2)
        ci = d["judge"]["paired"]["D_A4_minus_C_normal"]["overall_bootstrap_ci95"]
        self.assertEqual(ci["n"], 8)
        self.assertEqual(ci["ci95_low"], -0.75)
        self.assertEqual(ci["ci95_high"], 0.25)
        self.assertLess(ci["ci95_low"], 0.0)
        self.assertGreater(ci["ci95_high"], 0.0)
        findings = {f["finding_id"]: f for f in d["findings"]}
        self.assertEqual(findings["F1_D_A4_USER_EXPLICIT_REPLY_LOW"]["primary_category"], "prompt_schema")
        self.assertEqual(findings["F2_D_A4_STRICT_JSON_AND_FRAGMENT_FAILURES"]["primary_category"], "prompt_schema")
        self.assertEqual(findings["F3_D_A4_OVERALL_BELOW_C_NORMAL_AND_DIMENSION_DROP"]["primary_category"], "judging_artifact")
        self.assertEqual(findings["F4_JUDGE_USER_REPLY_NULLS"]["primary_category"], "judging_artifact")
        for f in d["findings"]:
            allowed = {"prompt_schema", "model_capability", "judging_artifact", "none_observed"}
            self.assertIn(f["primary_category"], allowed)
            for c in f["secondary_categories"]:
                self.assertIn(c, {"prompt_schema", "model_capability", "judging_artifact"})

    def test_diag_preregisters_alternative_fix_contract(self):
        d = self.stored
        c = d["alternative_fix_contract"]
        self.assertEqual(c["schema"], "engawa-g1-alignment-fix-contract-v1")
        self.assertEqual(c["status"], "PREREGISTERED_BEFORE_GPU_ALIGNMENT")
        self.assertFalse(c["gpu_used"])
        self.assertGreaterEqual(len(c["factors_required_to_fix"]), 5)
        joined = " ".join(str(x) for x in c["factors_required_to_fix"])
        self.assertIn("strict JSON", joined)
        self.assertIn("reply_to='user'", joined)
        self.assertIn("different-model-family", joined)
        self.assertIn("human", joined.lower())
        self.assertEqual(d["alternative_fix_contract"]["g1_status_after_diagnosis"]["goal_status"], "RESEARCHING")
        self.assertFalse(d["alternative_fix_contract"]["g1_status_after_diagnosis"]["achieved"])
        routing = c["protocol_routing"]
        self.assertIn("g1_run_single_event.py", routing["G1-A4-E1"])
        self.assertIn("G1-RERANK-ALT-001", routing["four_event_reply_first_contract"])
        self.assertIn("parked", routing["sft_gate"])

    def test_diag_is_deterministic_and_recomputable(self):
        fresh = diag.run_diagnosis()
        stored_cmp = dict(self.stored)
        fresh_cmp = dict(fresh)
        stored_cmp.pop("generated_jst", None)
        fresh_cmp.pop("generated_jst", None)
        self.assertEqual(stored_cmp, fresh_cmp)

    def test_diag_hygiene_prose_and_f6_denominator(self):
        d = self.stored
        tm = d["teacher"]["by_method"]
        self.assertEqual(tm["D_A4"]["raw_complete_records"], 24)
        self.assertEqual(tm["D_A4"]["raw_complete_no_fence_strip_records"], 23)
        findings = {f["finding_id"]: f for f in d["findings"]}
        f1 = findings["F1_D_A4_USER_EXPLICIT_REPLY_LOW"]["reasoning"]
        self.assertIn("3.26x-longer", f1)
        self.assertNotIn(" 6x-longer", f1)
        f6 = findings["F6_POSITIVE_PRESERVED_SIGNALS"]["reasoning"]
        self.assertIn("24/24", f6)
        self.assertIn("1/24", f6)
        self.assertNotIn("1/72", f6)
        # recomputation is deterministic with new fields
        fresh = diag.run_diagnosis()
        self.assertEqual(tm["D_A4"]["raw_complete_no_fence_strip_records"], fresh["teacher"]["by_method"]["D_A4"]["raw_complete_no_fence_strip_records"])


class TestG1Data001(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prov = json.loads((STAGE_A4 / "results" / "g1_dataset_provenance.json").read_text(encoding="utf-8"))
        cls.seeds = [json.loads(l) for l in (STAGE_A4 / "data" / "g1_alignment_seeds.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        cls.negs = [json.loads(l) for l in (STAGE_A4 / "data" / "g1_alignment_hard_negatives.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        cls.source = json.loads((STAGE_A4 / "data" / "g1_alignment_seed_source.json").read_text(encoding="utf-8"))

    def test_provenance_hashes_and_license_audit(self):
        p = self.prov
        self.assertEqual(p["schema"], "engawa-g1-dataset-provenance-v1")
        self.assertEqual(p["experiment_id"], "G1-DATA-001")
        self.assertEqual(p["goal_status"], "RESEARCHING")
        self.assertEqual(p["status"], "PARKED_FOR_SFT_PENDING_INDEPENDENT_HUMAN_REVIEW")
        self.assertTrue(p["dataset_parked_for_sft"])
        self.assertTrue(p["sft_blocked"])
        self.assertFalse(p["g1_evidence"])
        self.assertFalse(p["gpu_used"])
        self.assertEqual(p["paid_api_calls"], 0)
        self.assertFalse(p["passed"])
        self.assertFalse(p["achieved_claim"])
        self.assertEqual(p["license_audit"]["dataset_license"], "CC0-1.0")
        self.assertEqual(p["license_audit"]["third_party_sources"], [])
        self.assertFalse(p["license_audit"]["human_authored"])
        self.assertTrue(p["license_audit"]["reviewer_verification"]["automated_checks_passed"])
        self.assertFalse(p["license_audit"]["reviewer_verification"]["independent_human_review"])
        self.assertEqual(p["license_audit"]["reviewer_verification"]["status"], "PENDING_INDEPENDENT_HUMAN_REVIEW")
        src_bytes = (STAGE_A4 / "data" / "g1_alignment_seed_source.json").read_bytes()
        self.assertEqual(p["source"]["sha256"], hashlib.sha256(src_bytes).hexdigest())
        self.assertEqual(p["builder"]["sha256"], hashlib.sha256((HERE / "g1_build_dataset.py").read_bytes()).hexdigest())
        seeds_bytes = (STAGE_A4 / "data" / "g1_alignment_seeds.jsonl").read_bytes()
        negs_bytes = (STAGE_A4 / "data" / "g1_alignment_hard_negatives.jsonl").read_bytes()
        self.assertEqual(p["artifacts"]["seeds_jsonl_sha256"], hashlib.sha256(seeds_bytes).hexdigest())
        self.assertEqual(p["artifacts"]["hard_negatives_jsonl_sha256"], hashlib.sha256(negs_bytes).hexdigest())

    def test_accepted_seed_contract_reply_first_and_strict_json(self):
        self.assertEqual(len(self.seeds), 32)
        self.assertEqual(len({r["record_id"] for r in self.seeds}), 32)
        self.assertEqual(self.prov["stats"]["accepted_seeds"], 32)
        self.assertEqual(self.prov["stats"]["user_records_reply_first_rate"], 1.0)
        self.assertEqual(self.prov["stats"]["non_user_records_with_reply_to_user"], 0)
        user_records = 0
        for r in self.seeds:
            self.assertEqual(r["license"], "CC0-1.0")
            self.assertEqual(r["format"], "C_normal_reply_first_json_events_v1")
            self.assertTrue(r["filter"]["passed"])
            self.assertEqual(r["filter"]["violations"], {})
            self.assertTrue(r["provenance"]["source_sha256"])
            self.assertTrue(r["leak_check"]["passed"])
            self.assertEqual(r["leak_check"]["shared_8grams_vs_heldout_contexts"], 0)
            self.assertEqual(r["leak_check"]["shared_8grams_vs_existing_outputs"], 0)
            self.assertEqual(r["leak_check"]["exact_matches_vs_heldout_contexts"], 0)
            self.assertEqual(r["leak_check"]["exact_matches_vs_existing_outputs"], 0)
            parsed = json.loads(r["completion"])
            self.assertEqual(list(parsed.keys()), ["events"])
            self.assertEqual(parsed["events"], r["target_events"])
            self.assertIn(len(r["target_events"]), (2, 3, 4))
            required_fields = {"speaker", "kind", "text", "emotion", "stance", "reply_to", "timing_ms", "memory_ids", "validity_condition"}
            for ev in r["target_events"]:
                self.assertEqual(set(ev.keys()), required_fields)
                self.assertIn(ev["speaker"], ("A", "B"))
                self.assertIsInstance(ev["timing_ms"], int)
                self.assertIsInstance(ev["memory_ids"], list)
                self.assertTrue(ev["kind"])
                self.assertTrue(ev["validity_condition"])
            if r["meta"]["user_text"]:
                user_records += 1
                self.assertEqual(r["target_events"][0]["reply_to"], "user")
                self.assertEqual(r["meta"]["user_text"] in r["prompt"], True)
            else:
                self.assertTrue(all(ev["reply_to"] != "user" for ev in r["target_events"]))
        self.assertEqual(user_records, 16)
        self.assertIn("キャラクターA:", self.seeds[0]["prompt"])
        self.assertIn("ユーザーの最新発言:", self.seeds[0]["prompt"])
        self.assertIn("出力は次の構造のJSONオブジェクトのみ", self.seeds[0]["prompt"])

    def test_hard_negative_filter_rejects_all_categories(self):
        self.assertEqual(len(self.negs), 10)
        cats = {r["expected_violation"] for r in self.negs}
        self.assertEqual(cats, set(ds.FILTER_CATEGORIES))
        for r in self.negs:
            self.assertFalse(r["filter_passed"])
            self.assertIn(r["expected_violation"], r["violation_categories"])
            self.assertTrue(r["detected_violations"])
        detected = self.prov["filtering"]["detected_rejection_category_counts"]
        for c in ds.FILTER_CATEGORIES:
            self.assertGreaterEqual(detected[c], 2, c)
        self.assertTrue(self.prov["filtering"]["all_five_categories_demonstrated"])
        self.assertTrue(self.prov["filtering"]["hard_negatives_all_rejected"])
        self.assertTrue(self.prov["filtering"]["accepted_zero_violations"])

    def test_dataset_leak_check_covers_all_heldout_sources(self):
        lc = self.prov["leak_check"]
        self.assertEqual(lc["accepted_records_checked"], 32)
        self.assertEqual(lc["exact_matches_vs_heldout_contexts"], 0)
        self.assertEqual(lc["shared_8grams_vs_heldout_contexts"], 0)
        self.assertEqual(lc["exact_matches_vs_existing_outputs"], 0)
        self.assertEqual(lc["shared_8grams_vs_existing_outputs"], 0)
        self.assertEqual(lc["context_id_overlap_with_heldout"], 0)
        self.assertTrue(lc["all_accepted_records_passed"])
        sources = lc["heldout_context_sources"]
        self.assertIn("g1_authored_16", sources)
        self.assertEqual(sources["g1_authored_16"]["n_contexts"], 16)
        self.assertIn("legacy_a3_a4_offsets_0_40_80_100_200_300_400", sources)
        self.assertIn("g10_contexts", sources)
        self.assertTrue(sources["g10_contexts"]["available"])
        self.assertTrue(sources["g10_one_shot_outputs"]["available"])
        self.assertGreater(lc["counts"]["g10_one_shot_output_strings"], 0)
        self.assertLess(lc["max_bigram_jaccard_vs_heldout_contexts"], 0.35)
        self.assertLess(lc["max_bigram_jaccard_vs_existing_outputs"], 0.35)

    def test_builder_rebuild_is_deterministic(self):
        bundle = ds.build_dataset()
        self.assertEqual(bundle["stats"], self.prov["stats"])
        self.assertEqual([r["record_id"] for r in bundle["seeds"]], [r["record_id"] for r in self.seeds])
        self.assertEqual([r["completion"] for r in bundle["seeds"]], [r["completion"] for r in self.seeds])
        self.assertEqual([r["candidate_id"] for r in bundle["hard_negatives"]], [r["candidate_id"] for r in self.negs])
        self.assertEqual([r["violation_categories"] for r in bundle["hard_negatives"]], [r["violation_categories"] for r in self.negs])

    def test_data_002_diversity_balance_and_naturalness_fixes(self):
        stats = self.prov["stats"]
        self.assertEqual(stats["first_speaker_counts"], {"A": 16, "B": 16})
        self.assertEqual(stats["event_count_distribution"], {"2": 8, "3": 8, "4": 16})
        self.assertGreaterEqual(len(stats["kind_distribution"]), 4)
        self.assertGreaterEqual(stats["timing_ms_unique_count"], 20)
        self.assertGreater(stats["events_with_memory_ids"], 0)
        self.assertGreaterEqual(len(stats["validity_condition_distribution"]), 3)
        self.assertEqual(stats["accepted_seeds"], 32)
        self.assertEqual(stats["utterances"], 104)
        # concrete Japanese flaws in g1d_ctx01 are fixed
        ctx1 = self.source["contexts"][0]
        texts = [e["text"] for t in ctx1["turns"] for e in t["events"]]
        users = [t.get("user_text") for t in ctx1["turns"] if t.get("user_text")]
        self.assertFalse(any("一本ください" in t for t in texts))
        self.assertTrue(any("一個ください" in t for t in texts))
        self.assertTrue(any("もう食べたことある？" in (u or "") for u in users))
        self.assertFalse(any("エコバッグ" in t for t in texts))
        self.assertEqual(self.source["created_jst"], "2026-12-22T13:00:00+09:00")
        # provenance paths are POSIX relative and e1 output count is no longer double-counted
        self.assertNotIn("\\", self.prov["source"]["path"])
        self.assertNotIn("\\", self.prov["taxonomy"]["path"])
        self.assertNotIn("\\", self.prov["artifacts"]["seeds_jsonl"])
        self.assertEqual(self.prov["leak_check"]["existing_output_sources"]["stage_a4_e1_teacher"]["n_strings"], 413)
        self.assertEqual(self.prov["leak_check"]["counts"]["existing_g1_a3_output_strings"], 1491)
        # builder/audit use AST parsing instead of exec on g10 source
        self.assertNotIn("exec(", (HERE / "g1_build_dataset.py").read_text(encoding="utf-8"))
        self.assertNotIn("exec(", (HERE / "g1_failure_audit.py").read_text(encoding="utf-8"))
        self.assertIn("parse_g10_contexts_source", (HERE / "g1_build_dataset.py").read_text(encoding="utf-8"))
        self.assertIn("parse_g10_contexts_source", (HERE / "g1_failure_audit.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)

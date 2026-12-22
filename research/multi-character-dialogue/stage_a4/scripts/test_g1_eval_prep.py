#!/usr/bin/env python3
"""Unit tests for G1-EVAL-PREP and G1-FAILURE-AUDIT (no GPU, no model calls)."""
from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
if str(RESEARCH_DIR / "stage_a3" / "scripts") not in sys.path:
    sys.path.insert(0, str(RESEARCH_DIR / "stage_a3" / "scripts"))

import g1_eval_prep as prep  # noqa: E402
import g1_failure_audit as audit  # noqa: E402


class TestG1PrepArtifacts(unittest.TestCase):
    def test_prereg_rubric_taxonomy_contract(self):
        v = prep.validate_prep_artifacts()
        prereg, rubric, taxonomy = v["prereg"], v["rubric"], v["taxonomy"]
        self.assertEqual(prereg["goal_id"], "G1")
        self.assertEqual(prereg["goal_status"], "RESEARCHING")
        self.assertFalse(prereg["passed"])
        self.assertFalse(prereg["achieved"])
        self.assertFalse(prereg["achieved_claim"])
        self.assertEqual(prereg["resource_gate"]["status"], "BLOCKED_GPU")
        self.assertFalse(prereg["resource_gate"]["gpu_used_this_turn"])
        self.assertEqual(prereg["resource_gate"]["paid_api_calls"], 0)
        self.assertFalse(prereg["decision_gate"]["current_gate_status"]["judge_gate_passed"])
        self.assertFalse(prereg["decision_gate"]["current_gate_status"]["human_gate_passed"])
        self.assertEqual(prereg["experiment"]["generation_protocol"]["events_per_call"], 1)
        self.assertTrue(prereg["experiment"]["generation_protocol"]["no_schema_fsm"])
        self.assertTrue(prereg["experiment"]["generation_protocol"]["no_multi_event_oneshot"])
        self.assertEqual(prereg["experiment"]["fresh_held_out_contexts"]["offset"], 400)
        dims = {d["key"] for d in rubric["dimensions"]}
        self.assertTrue({"naturalness_jp", "coherence", "repetition", "example_mimicry", "user_reply_quality"}.issubset(dims))
        self.assertTrue(rubric["locked"])
        self.assertTrue(rubric["blind_to_condition"])
        self.assertEqual(rubric["response_format"]["forbid_placeholder_reason"], True)
        self.assertFalse(taxonomy["achievement_claim_allowed"])
        self.assertEqual(
            set(taxonomy["categories"]),
            {"example_mimicry", "semantic_repetition", "user_echo", "mid_utterance_truncation", "prompt_meta_leakage"},
        )

    def test_human_sheet_blinding_blank_and_randomization(self):
        sheet_path = STAGE_A4 / "human_eval" / "g1_human_rating_sheet.csv"
        key_path = STAGE_A4 / "human_eval" / "g1_human_scoring_key.json"
        key = json.loads(key_path.read_text(encoding="utf-8"))
        sheet_bytes = sheet_path.read_bytes()
        text = sheet_bytes.decode("utf-8-sig")
        rows = list(csv.DictReader(text.splitlines()))
        self.assertEqual(len(rows), 48)
        self.assertEqual(len({r["sample_id"] for r in rows}), 48)
        for method in prep.METHODS:
            self.assertNotIn(method, text)
        self.assertNotIn("a3_c", text)
        self.assertTrue(all(r["dialogue"] == "" for r in rows))
        for r in rows:
            for col in prep.SCORE_COLUMNS:
                self.assertEqual(r[col], "")
        self.assertEqual(key["n"], 48)
        self.assertEqual(key["status"], "BLOCKED_GPU_NO_G1_SINGLE_EVENT_OUTPUTS")
        self.assertEqual(key["condition_counts"], {"C_normal": 16, "D_A3": 16, "D_A4": 16})
        self.assertFalse(key["blinding_check"]["method_names_in_sheet"])
        self.assertFalse(key["blinding_check"]["context_ids_in_sheet"])
        self.assertTrue(key["blinding_check"]["all_score_cells_blank"])
        self.assertEqual(key["sheet_sha256"], prep.sha256_bytes(sheet_bytes))
        # fresh offset=400 contexts, each appears once per condition
        ctx_ids = key["fresh_contexts"]["context_ids"]
        self.assertEqual(ctx_ids[0], "a3_c00400")
        self.assertEqual(ctx_ids[-1], "a3_c00415")
        self.assertEqual(len(set(ctx_ids)), 16)
        self.assertTrue(all(cid not in text for cid in ctx_ids))
        # deterministic Fisher-Yates order
        samples, contexts, status, missing = prep.build_blind_items(16, 400, prep.DEFAULT_SEED)
        self.assertEqual([s["sample_id"] for s in samples], [s["sample_id"] for s in key["samples"]])
        self.assertEqual([s["context_id"] for s in samples], [s["context_id"] for s in key["samples"]])
        self.assertEqual([s["method"] for s in samples], [s["_method"] for s in key["samples"]])
        self.assertEqual(status, "BLOCKED_GPU_NO_G1_SINGLE_EVENT_OUTPUTS")
        self.assertEqual(missing, [])

    def test_fresh_contexts_disjoint_from_prior_a3_and_a4_attempts(self):
        _, contexts, _, _ = prep.build_blind_items(16, 400, prep.DEFAULT_SEED)
        fresh = {c["context_id"] for c in contexts}
        used = set()
        for fn in [
            RESEARCH_DIR / "stage_a3" / "data" / "teacher_runs" / "continuous.jsonl",
            RESEARCH_DIR / "stage_a3" / "data" / "teacher_runs" / "lookahead.jsonl",
            RESEARCH_DIR / "stage_a3" / "data" / "teacher_runs" / "preference_candidates.jsonl",
            RESEARCH_DIR / "stage_a4" / "data" / "e1_teacher.jsonl",
        ]:
            if fn.exists():
                for line in fn.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        row = json.loads(line)
                        if row.get("context_id"):
                            used.add(row["context_id"])
        self.assertEqual(fresh & used, set())
        self.assertTrue(all(cid not in used for cid in fresh))

    def test_populated_sheet_is_deterministic_and_still_blind(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            teacher = td_path / "teacher.jsonl"
            rows = []
            for i in range(16):
                cid = f"a3_c{400 + i:05d}"
                for method in prep.METHODS:
                    for turn in range(3):
                        rows.append(
                            {
                                "context_id": cid,
                                "method": method,
                                "turn": turn,
                                "user_text": None,
                                "parsed": [
                                    {
                                        "speaker": "A" if turn % 2 == 0 else "B",
                                        "kind": "statement",
                                        "text": f"テスト発言{i}-{turn}",
                                    }
                                ],
                            }
                        )
            teacher.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
            samples, contexts, status, missing = prep.build_blind_items(16, 400, prep.DEFAULT_SEED, teacher)
            self.assertEqual(status, "POPULATED_FROM_G1_SINGLE_EVENT_OUTPUTS")
            self.assertEqual(missing, [])
            sheet, key_path, key = prep.write_outputs(samples, contexts, status, missing, td_path, prep.DEFAULT_SEED, 400, 16)
            self.assertEqual(key["n"], 48)
            text = sheet.read_text(encoding="utf-8-sig")
            for method in prep.METHODS:
                self.assertNotIn(method, text)
            parsed = list(csv.DictReader(text.splitlines()))
            self.assertTrue(all(r["dialogue"] for r in parsed))
            self.assertTrue(all(r[col] == "" for r in parsed for col in prep.SCORE_COLUMNS))
            # same order as the preregistered blank sheet
            prereg_key = json.loads((STAGE_A4 / "human_eval" / "g1_human_scoring_key.json").read_text(encoding="utf-8"))
            self.assertEqual([s["sample_id"] for s in key["samples"]], [s["sample_id"] for s in prereg_key["samples"]])
            self.assertEqual([s["_method"] for s in key["samples"]], [s["_method"] for s in prereg_key["samples"]])


class TestG1FailureAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.taxonomy = json.loads(audit.DEFAULT_TAXONOMY.read_text(encoding="utf-8"))
        cls.compiled = audit.compile_meta_patterns(cls.taxonomy)

    def test_taxonomy_detectors(self):
        th = self.taxonomy["thresholds"]
        self.assertEqual(audit.example_mimicry_kind("え、今の見た？", self.taxonomy), "exact")
        self.assertIsNone(audit.example_mimicry_kind("今日はいい天気ですね。", self.taxonomy))
        self.assertTrue(audit.intra_repetition("これは同じ文です。これは同じ文です。これは同じ文です。", th))
        self.assertFalse(audit.intra_repetition("その足は……秘密の宝庫のドアに履きつける「あなた」の足だよ！", th))
        self.assertTrue(audit.user_echo_hit("問題はまだ残ってる？", "問題はまだ残ってる？", th))
        self.assertFalse(audit.user_echo_hit("今のキャラクターは私達の二人です。", "今のキャラ誰？", th))
        self.assertTrue(audit.meta_leakage_matches("出力はJSONのみ", self.compiled))
        self.assertTrue(audit.meta_leakage_matches("（Aが100秒後にBが120秒後に話しています）", self.compiled))
        self.assertTrue(audit.meta_leakage_matches("B: 「思ったより大きいね。」", self.compiled))
        self.assertFalse(audit.meta_leakage_matches("サッカーの試合で、キードがペナルティキックを指先で飛ばされた。", self.compiled))

    def test_stored_audit_honesty_and_schema(self):
        stored = json.loads((STAGE_A4 / "results" / "g1_failure_audit.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["schema"], "engawa-g1-failure-audit-v1")
        self.assertEqual(stored["goal_id"], "G1")
        self.assertFalse(stored["achieved_claim"])
        self.assertFalse(stored["passed"])
        self.assertEqual(stored["evidence_role"], "DIAGNOSTIC_SCREENING_ONLY")
        self.assertEqual(stored["goal_status"], "RESEARCHING")
        self.assertFalse(stored["gpu_used"])
        self.assertEqual(stored["paid_api_calls"], 0)
        self.assertFalse(stored["taxonomy"]["achievement_claim_allowed"])
        self.assertIn("semantic_repetition", stored["taxonomy"]["categories"])
        self.assertIn("example_mimicry", stored["taxonomy"]["categories"])
        self.assertIn("a3_continuous", stored["corpora"])
        self.assertIn("a3_realtime", stored["corpora"])
        self.assertIn("a2_realtime_baseline", stored["corpora"])
        self.assertIn("a4_g10_repair_001", stored["corpora"])
        for key, corpus in stored["corpora"].items():
            self.assertFalse(corpus["g1_evidence"], key)
            self.assertIn("metrics", corpus)
            for cond, block in corpus["by_condition"].items():
                self.assertIn("metrics", block)
        g10 = stored["corpora"]["a4_g10_repair_001"]
        self.assertTrue(g10["excluded_from_g1_evidence"])
        self.assertEqual(set(g10["by_condition"]), {"baseline_compact_schema_prompt", "constrained_schema_fsm"})
        # A2 legacy baseline should flag known example mimicry near 24%+
        self.assertGreater(stored["headline_metrics"]["a2_realtime_baseline"]["example_mimicry_rate"], 0.20)
        # constrained G10 diagnostic shows repetition/truncation/meta leakage, as excluded material
        g10c = stored["headline_metrics"]["a4_g10_repair_001:constrained_schema_fsm"]
        self.assertGreater(g10c["semantic_repetition_event_rate"], 0.20)
        self.assertGreater(g10c["record_truncation_rate"], 0.50)
        self.assertGreater(g10c["prompt_meta_leakage_rate"], 0.05)

    def test_audit_is_recomputable_and_deterministic(self):
        stored = json.loads((STAGE_A4 / "results" / "g1_failure_audit.json").read_text(encoding="utf-8"))
        fresh = audit.run_audit(audit.DEFAULT_TAXONOMY)
        self.assertEqual(stored["headline_metrics"], fresh["headline_metrics"])
        self.assertEqual(stored["taxonomy"]["sha256"], fresh["taxonomy"]["sha256"])
        self.assertEqual(stored["corpora"]["a3_continuous"]["source_sha256"], fresh["corpora"]["a3_continuous"]["source_sha256"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

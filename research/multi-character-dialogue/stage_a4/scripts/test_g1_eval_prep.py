#!/usr/bin/env python3
"""Unit tests for G1-EVAL-FIX-002 artifacts, audit, and authored scenarios.

No GPU, no model calls, no network.
"""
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
for _p in (HERE, RESEARCH_DIR / "stage_a3" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import g1_authored_contexts as authored  # noqa: E402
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
        # G1-EVAL-FIX-002: explicit authored scenarios replace cycling offset=400.
        fresh = prereg["experiment"]["fresh_held_out_contexts"]
        self.assertEqual(fresh["generator"], "stage_a4/scripts/g1_authored_contexts.py:make_g1_contexts")
        self.assertEqual(fresh["n_contexts"], 16)
        self.assertEqual(fresh["context_ids"], [f"g1_c{i:03d}" for i in range(1, 17)])
        self.assertTrue(fresh["disjointness_verified"])
        self.assertNotIn("offset", fresh)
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
        self.assertNotIn("イベント", taxonomy["meta_leakage_patterns"])

    def test_authored_contexts_16_unique_and_non_cycling(self):
        contexts = authored.make_g1_contexts()
        report = authored.validate_g1_contexts(contexts)
        self.assertEqual(report["n_contexts"], 16)
        self.assertEqual([c["context_id"] for c in contexts], [f"g1_c{i:03d}" for i in range(1, 17)])
        self.assertEqual(len({c["scenario"] for c in contexts}), 16)
        self.assertEqual(len({c["relationship_stage"] for c in contexts}) >= 4, True)
        self.assertEqual(len({authored.scenario_fingerprint(c) for c in contexts}), 16)
        # Every row carries its own explicit scene/memory/relationship values and 3 events.
        for c in contexts:
            self.assertTrue(c["persona_a"] and c["persona_b"])
            self.assertTrue(c["scene"]["world"] and c["scene"]["event_desc"])
            self.assertEqual(len(c["memories"]), 2)
            self.assertEqual(len(c["events"]), 3)
            self.assertEqual(set(c["relationship_init"]), {"u_a", "u_b", "a_b"})
        # Authored module must not use legacy modulo cycling tables.
        src = (HERE / "g1_authored_contexts.py").read_text(encoding="utf-8")
        self.assertNotIn("PERSONA_PAIRS", src)
        self.assertNotIn("rel_stage = ", src)
        self.assertNotIn("idx % len(", src)

    def test_authored_contexts_zero_overlap_with_legacy_offsets(self):
        overlap = authored.assert_no_overlap_with_legacy_contexts(offsets=(0, 200, 400), n=16)
        self.assertTrue(overlap["zero_overlap"])
        self.assertEqual(overlap["legacy_offsets_checked"], [0, 200, 400])
        for off in ("0", "200", "400"):
            block = overlap["overlap_counts"][off]
            self.assertEqual(block["context_ids"], [])
            self.assertEqual(block["personas"], [])
            self.assertEqual(block["worlds"], [])
            self.assertEqual(block["memories"], [])
            self.assertEqual(block["event_descriptions"], [])
            self.assertEqual(block["scenario_fingerprints"], 0)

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
        self.assertNotIn("g1_c0", text)
        self.assertTrue(all(r["dialogue"] == "" for r in rows))
        for r in rows:
            for col in prep.SCORE_COLUMNS:
                self.assertEqual(r[col], "")
        self.assertEqual(key["n"], 48)
        self.assertEqual(key["status"], "BLOCKED_GPU_NO_G1_SINGLE_EVENT_OUTPUTS")
        self.assertEqual(key["g1_a4_e1_status"], "BLOCKED_GPU")
        self.assertEqual(key["condition_counts"], {"C_normal": 16, "D_A3": 16, "D_A4": 16})
        self.assertFalse(key["blinding_check"]["method_names_in_sheet"])
        self.assertFalse(key["blinding_check"]["context_ids_in_sheet"])
        self.assertTrue(key["blinding_check"]["all_score_cells_blank"])
        self.assertEqual(key["sheet_sha256"], prep.sha256_bytes(sheet_bytes))
        # Item-aware H3 metadata: exactly every third context has a user turn.
        self.assertTrue(all(isinstance(s.get("has_user_turn"), bool) for s in key["samples"]))
        self.assertTrue(all(s.get("user_turns") == ([1, 2] if s["has_user_turn"] else []) for s in key["samples"]))
        self.assertEqual(sum(1 for s in key["samples"] if s["has_user_turn"]), 18)
        # 16 authored held-out contexts, each appears once per condition.
        ctx_ids = key["fresh_contexts"]["context_ids"]
        self.assertEqual(ctx_ids[0], "g1_c001")
        self.assertEqual(ctx_ids[-1], "g1_c016")
        self.assertEqual(len(set(ctx_ids)), 16)
        self.assertEqual(key["fresh_contexts"]["generator"], "stage_a4/scripts/g1_authored_contexts.py:make_g1_contexts")
        self.assertTrue(key["fresh_contexts"]["pairwise_distinct"])
        self.assertTrue(key["fresh_contexts"]["zero_overlap_with_legacy_offsets_0_200_400"])
        self.assertTrue(all(cid not in text for cid in ctx_ids))
        # 16 distinct rater-visible context summaries (each repeated for 3 methods).
        self.assertEqual(len({r["context_summary"] for r in rows}), 16)
        # deterministic Fisher-Yates order (seed 20261222)
        samples, contexts, status, missing = prep.build_blind_items(16, prep.DEFAULT_SEED)
        self.assertEqual([s["sample_id"] for s in samples], [s["sample_id"] for s in key["samples"]])
        self.assertEqual([s["context_id"] for s in samples], [s["context_id"] for s in key["samples"]])
        self.assertEqual([s["method"] for s in samples], [s["_method"] for s in key["samples"]])
        self.assertEqual(status, "BLOCKED_GPU_NO_G1_SINGLE_EVENT_OUTPUTS")
        self.assertEqual(missing, [])
        self.assertEqual(len(contexts), 16)

    def test_fresh_contexts_disjoint_from_prior_a3_and_a4_attempts(self):
        _, contexts, _, _ = prep.build_blind_items(16, prep.DEFAULT_SEED)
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

    def _teacher_rows(self, context_ids, methods=prep.METHODS, turns=3):
        rows = []
        for i, cid in enumerate(context_ids):
            for method in methods:
                for turn in range(turns):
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
        return rows

    def test_populated_sheet_is_deterministic_still_blind_and_sets_real_teacher_status(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            teacher = td_path / "teacher.jsonl"
            rows = self._teacher_rows([f"g1_c{i:03d}" for i in range(1, 17)])
            teacher.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
            samples, contexts, status, missing = prep.build_blind_items(16, prep.DEFAULT_SEED, teacher)
            self.assertEqual(status, "POPULATED_FROM_G1_SINGLE_EVENT_OUTPUTS")
            self.assertEqual(missing, [])
            sheet, key_path, key = prep.write_outputs(samples, contexts, status, missing, td_path, prep.DEFAULT_SEED, 16)
            self.assertEqual(key["n"], 48)
            # regression: --teacher path must not keep hardcoded BLOCKED_GPU status
            self.assertEqual(key["g1_a4_e1_status"], "POPULATED_FROM_G1_SINGLE_EVENT_OUTPUTS")
            self.assertEqual(key["teacher_dialogue_status"], "POPULATED_FROM_G1_SINGLE_EVENT_OUTPUTS")
            text = sheet.read_text(encoding="utf-8-sig")
            for method in prep.METHODS:
                self.assertNotIn(method, text)
            for cid in key["fresh_contexts"]["context_ids"]:
                self.assertNotIn(cid, text)
            parsed = list(csv.DictReader(text.splitlines()))
            self.assertTrue(all(r["dialogue"] for r in parsed))
            self.assertTrue(all(r[col] == "" for r in parsed for col in prep.SCORE_COLUMNS))
            # same order as the preregistered blank sheet
            prereg_key = json.loads((STAGE_A4 / "human_eval" / "g1_human_scoring_key.json").read_text(encoding="utf-8"))
            self.assertEqual([s["sample_id"] for s in key["samples"]], [s["sample_id"] for s in prereg_key["samples"]])
            self.assertEqual([s["_method"] for s in key["samples"]], [s["_method"] for s in prereg_key["samples"]])

            # Incomplete teacher output must report its real incomplete status, never BLOCKED_GPU.
            incomplete = td_path / "teacher_incomplete.jsonl"
            partial_rows = rows[:-1]
            incomplete.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in partial_rows) + "\n", encoding="utf-8")
            samples2, contexts2, status2, missing2 = prep.build_blind_items(16, prep.DEFAULT_SEED, incomplete)
            self.assertEqual(status2, "INCOMPLETE_TEACHER_OUTPUTS")
            self.assertEqual(len(missing2), 1)
            _, _, key2 = prep.write_outputs(samples2, contexts2, status2, missing2, td_path, prep.DEFAULT_SEED, 16)
            self.assertEqual(key2["g1_a4_e1_status"], "INCOMPLETE_TEACHER_OUTPUTS")
            self.assertEqual(key2["teacher_dialogue_status"], "INCOMPLETE_TEACHER_OUTPUTS")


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
        # regression: bare 'イベント' is natural dialogue, not prompt-meta leakage.
        self.assertFalse(audit.meta_leakage_matches("次のイベントが楽しみだね。", self.compiled))
        self.assertFalse(audit.meta_leakage_matches("夏のイベントに一緒に行こう。", self.compiled))
        # prompt/internal/schema context around イベント must still be caught.
        self.assertTrue(audit.meta_leakage_matches("プロンプトのイベントを確認します。", self.compiled))
        self.assertTrue(audit.meta_leakage_matches("イベント一覧を出力します。", self.compiled))
        self.assertTrue(audit.meta_leakage_matches("event_jsonを埋めてください。", self.compiled))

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

    def test_a3_continuous_conversations_are_keyed_by_method_and_context(self):
        stored = json.loads((STAGE_A4 / "results" / "g1_failure_audit.json").read_text(encoding="utf-8"))
        corpus = stored["corpora"]["a3_continuous"]
        dc = corpus["by_condition"]["D_continuous"]["metrics"]["semantic_repetition"]
        cn = corpus["by_condition"]["C_normal"]["metrics"]["semantic_repetition"]
        self.assertEqual(cn["adjacent_pairs_total"], 149)
        self.assertEqual(dc["adjacent_pairs_total"], 78)
        self.assertEqual(dc["adjacent_pairs_high_overlap"], 1)
        self.assertEqual(dc["repetition_event_count"], 2)
        self.assertEqual(dc["repetition_event_rate"], 0.021277)
        self.assertEqual(dc["examples"][0]["conversation_id"], "D_continuous:a3_c00005")
        # top-level no longer loses the D_continuous pair via cross-method interleaving
        top = corpus["metrics"]["semantic_repetition"]
        self.assertEqual(top["adjacent_pairs_total"], 227)
        self.assertEqual(top["adjacent_pairs_high_overlap"], 1)
        self.assertEqual(top["repetition_event_count"], 2)
        self.assertEqual(top["repetition_event_rate"], 0.007722)
        self.assertEqual(stored["headline_metrics"]["a3_continuous"]["semantic_repetition_event_rate"], 0.007722)

    def test_audit_is_recomputable_and_deterministic(self):
        stored = json.loads((STAGE_A4 / "results" / "g1_failure_audit.json").read_text(encoding="utf-8"))
        fresh = audit.run_audit(audit.DEFAULT_TAXONOMY)
        self.assertEqual(stored["headline_metrics"], fresh["headline_metrics"])
        self.assertEqual(stored["taxonomy"]["sha256"], fresh["taxonomy"]["sha256"])
        self.assertEqual(stored["corpora"]["a3_continuous"]["source_sha256"], fresh["corpora"]["a3_continuous"]["source_sha256"])
        stored_cmp = dict(stored)
        fresh_cmp = dict(fresh)
        stored_cmp.pop("generated_jst", None)
        fresh_cmp.pop("generated_jst", None)
        self.assertEqual(stored_cmp, fresh_cmp)


if __name__ == "__main__":
    unittest.main(verbosity=2)

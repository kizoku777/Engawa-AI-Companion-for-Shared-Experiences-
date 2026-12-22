#!/usr/bin/env python3
"""Unit tests for G1-PROTOCOL-FIX-001, G1-RERANK-ALT-001, and G1-EVAL-INDEP-003.

CPU-only, no model calls, no GPU, no network.
"""
from __future__ import annotations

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

import g1_eval_indep as indep  # noqa: E402
import g1_rerank_policy as policy  # noqa: E402
import g1_run_single_event as runner  # noqa: E402


class TestG1ProtocolFix(unittest.TestCase):
    def test_prereg_protocol_fields_and_reconciliation(self):
        prereg = json.loads((STAGE_A4 / "results" / "g1_preregistration.json").read_text(encoding="utf-8"))
        proto = runner.validate_protocol(prereg)
        self.assertEqual(proto["events_per_call"], 1)
        self.assertTrue(proto["no_schema_fsm"])
        self.assertTrue(proto["no_multi_event_oneshot"])
        self.assertLessEqual(proto["max_new_tokens_max"], 160)
        self.assertEqual(proto["compute_dtype"], "float16")
        self.assertTrue(proto["forbid_other_compute_dtypes"])
        self.assertEqual(proto["dedicated_runner"], "stage_a4/scripts/g1_run_single_event.py")
        rec = prereg["protocol_reconciliation"]
        self.assertEqual(rec["status"], "RECONCILED_BEFORE_EXECUTION")
        self.assertFalse(rec["gpu_used"])
        self.assertEqual(rec["paid_api_calls"], 0)
        self.assertEqual(rec["goal_status"], "RESEARCHING")
        self.assertFalse(rec["achieved"])
        self.assertIn("G1-RERANK-ALT-001", rec["resolution"]["four_event_reply_first_objective"])

    def test_context_ids_are_fresh_authored_16(self):
        ctxs = runner.load_contexts(16)
        self.assertEqual([c["context_id"] for c in ctxs], [f"g1_c{i:03d}" for i in range(1, 17)])
        self.assertEqual(len({c["scenario"] for c in ctxs}), 16)
        with self.assertRaises(ValueError):
            runner.load_contexts(0)
        with self.assertRaises(ValueError):
            runner.load_contexts(17)

    def test_dtype_selection_forced_float16(self):
        class FakeTorch:
            float16 = "F16"
            bfloat16 = "BF16"

        self.assertEqual(runner.resolve_compute_dtype(FakeTorch(), "float16"), "F16")
        self.assertEqual(runner.resolve_compute_dtype(FakeTorch(), "fp16"), "F16")
        for bad in ("bfloat16", "bf16", "float32", "auto", ""):
            with self.assertRaises(ValueError):
                runner.resolve_compute_dtype(FakeTorch(), bad)

    def test_runner_has_no_legacy_context_or_g10_coupling(self):
        src = (HERE / "g1_run_single_event.py").read_text(encoding="utf-8")
        self.assertIn("from g1_authored_contexts import make_g1_contexts", src)
        self.assertNotIn("from a3_contexts import make_contexts", src)
        self.assertNotIn("make_contexts(", src)
        self.assertNotIn("g10_contexts", src)
        self.assertNotIn("SchemaFsm", src)
        self.assertNotIn("g10_repair", src)
        self.assertNotIn("bfloat16", src)

    def test_prereg_hashed_before_execution_and_prompt_is_single_event(self):
        h = runner.hash_prereg()
        self.assertEqual(len(h["sha256"]), 64)
        self.assertEqual(h["goal_id"], "G1")
        self.assertEqual(h["goal_status"], "RESEARCHING")
        self.assertEqual(h["events_per_call"], 1)
        ctx = runner.load_contexts(1)[0]
        prompt = runner.build_single_event_prompt(ctx, ctx["events"][0], None, "C_normal")
        self.assertNotIn('"events"', prompt)
        self.assertIn("一つだけ", prompt)
        parsed = runner.parse_single_utterance("```\nA: こんにちは、いい天気ですね。\n```")
        self.assertEqual(parsed[0]["speaker"], "A")
        self.assertTrue(parsed[0]["text"].startswith("こんにちは"))
        blind = runner.render_blinded_dialogue(
            [{"turn": 0, "user_text": None, "method": "C_normal", "parsed": [{"speaker": "A", "text": "やあ。"}]}]
        )
        self.assertEqual(blind, "A: やあ。")
        self.assertNotIn("C_normal", blind)


class TestG1RerankAlt001(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.taxonomy, cls.compiled = policy.load_taxonomy()

    def screen(self, text, **kw):
        return policy.screen_candidate(text, taxonomy=self.taxonomy, compiled=self.compiled, **kw)

    def test_rerank_prereg_is_separate_and_complete(self):
        d = policy.validate_rerank_prereg()
        self.assertEqual(d["experiment_id"], "G1-RERANK-ALT-001")
        self.assertTrue(d["separate_from_g1_a4_e1"])
        self.assertEqual(len(d["held_out_contexts"]["context_ids"]), 16)
        self.assertFalse(d["resource_gate"]["gpu_used_this_turn"])
        self.assertEqual(d["resource_gate"]["paid_api_calls"], 0)
        self.assertFalse(d["achieved"])
        self.assertEqual(d["status_after_preregistration"]["model_calls"], 0)

    def test_screening_rejects_all_failure_categories(self):
        self.assertIn("near_duplicate_0.80_guard", self.screen("今日はいい天気ですね。", prior_texts=["今日はいい天気ですね。"])["violations"])
        self.assertIn("example_mimicry", self.screen("え、今の見た？")["violations"])
        self.assertIn("prompt_meta_leakage", self.screen("出力はJSONのみでお願いします。")["violations"])
        self.assertIn("user_echo", self.screen("雨、降ってる？", user_text="雨、降ってる？")["violations"])
        self.assertIn("fragmented_ending", self.screen("これは途中で終わって")["violations"])

    def test_explicit_reply_signal_and_rerank_prefers_reply(self):
        user = "その本、どんな話なの？"
        good = "時計職人が失踪した事件を、弟子が追う話なんだよ。"
        unrelated = "今日はいい天気ですね。"
        self.assertTrue(policy.explicit_reply_signal(good, user, self.taxonomy["thresholds"]))
        self.assertFalse(policy.explicit_reply_signal(unrelated, user, self.taxonomy["thresholds"]))
        res = policy.rerank_candidates([unrelated, good], user_text=user, taxonomy=self.taxonomy, compiled=self.compiled)
        self.assertEqual(res["selected"][0]["text"], good)
        self.assertTrue(res["hard_reply_first_postcondition_satisfied"])
        self.assertIn("no_explicit_reply_signal", res["candidates"][0]["violations"] if res["candidates"][0]["text"] == unrelated else next(c for c in res["candidates"] if c["text"] == unrelated)["violations"])

    def test_prompt_has_no_json_events_wrapper(self):
        import g1_authored_contexts as authored

        ctx = authored.make_g1_contexts()[0]
        prompt = policy.build_rerank_prompt(ctx, ctx["events"][0], "それ、もう食べたことある？")
        self.assertNotIn('"events"', prompt)
        self.assertNotIn("events_per_call", prompt)
        self.assertIn("直接答えてください", prompt)


class TestG1EvalIndep003(unittest.TestCase):
    @staticmethod
    def _item(cid, method, user_present, natural=4, overall=4, urq=4):
        return {
            "context_id": cid,
            "method": method,
            "judge_model": "meta-llama/Llama-3.1-8B-Instruct",
            "user_present": user_present,
            "user_texts": ["質問"] if user_present else [],
            "parse_ok": True,
            "scores": {
                "naturalness_jp": natural,
                "coherence": 4,
                "repetition": 4,
                "overall_g1": overall,
                "example_mimicry": False,
                "incoherence_flag": False,
                "meta_leakage_flag": False,
                "user_reply_quality": urq if user_present else None,
                "reason": "自然な会話で応答も的確だった",
            },
        }

    def test_judge_user_reply_null_on_user_present_is_hard_error(self):
        good = self._item("g1_c001", "D_A4", True)
        v = indep.validate_judge_item(good)
        self.assertEqual(v["user_reply_quality"], 4)
        bad = self._item("g1_c001", "D_A4", True, urq=None)
        with self.assertRaisesRegex(ValueError, "USER_REPLY_NULL_ON_USER_PRESENT"):
            indep.validate_judge_item(bad)
        no_user = self._item("g1_c001", "D_A4", False, urq=None)
        self.assertIsNone(indep.validate_judge_item(no_user)["user_reply_quality"])
        qwen = self._item("g1_c001", "D_A4", True)
        qwen["judge_model"] = "Qwen/Qwen2.5-14B-Instruct"
        with self.assertRaisesRegex(ValueError, "non-Qwen"):
            indep.validate_judge_item(qwen)

    def test_judge_gates_and_bootstrap_deterministic(self):
        items = []
        for i in range(1, 17):
            cid = f"g1_c{i:03d}"
            for method in ("C_normal", "D_A3", "D_A4"):
                nat = 4 if method != "C_normal" else 3
                ov = 4 if method != "C_normal" else 3
                items.append(self._item(cid, method, i % 3 == 0, natural=nat, overall=ov, urq=4))
        screening = {
            "C_normal": {"semantic_repetition": 0.0, "mid_utterance_truncation": 0.0, "user_echo": 0.0},
            "D_A4": {"semantic_repetition": 0.0, "mid_utterance_truncation": 0.0, "user_echo": 0.0},
        }
        gate = indep.apply_judge_gates(items, screening)
        self.assertTrue(gate["judge_gate_passed"])
        self.assertTrue(all(gate["gates"].values()))
        self.assertEqual(gate["naturalness_jp"]["bootstrap"]["resamples"], 10000)
        self.assertEqual(gate["naturalness_jp"]["bootstrap"]["seed"], 20261222)
        self.assertEqual(gate["user_reply_nonnull_items"], gate["user_present_items"])
        gate2 = indep.apply_judge_gates(list(items), screening)
        self.assertEqual(gate, gate2)
        # J4 fails closed when screening_flags are omitted or malformed.
        with self.assertRaises(ValueError):
            indep.apply_judge_gates(items)
        with self.assertRaises(ValueError):
            indep.apply_judge_gates(items, {"C_normal": {}, "D_A4": {}})
        # break J1: make D_A4 naturalness lower than C_normal
        broken = []
        for it in items:
            it2 = json.loads(json.dumps(it))
            if it2["method"] == "D_A4":
                it2["scores"]["naturalness_jp"] = 2
            broken.append(it2)
        self.assertFalse(indep.apply_judge_gates(broken, screening)["gates"]["J1_non_inferior_naturalness"])
        # break J4 via screening threshold and via relative gap
        bad_screen = {
            "C_normal": {"semantic_repetition": 0.0, "mid_utterance_truncation": 0.0, "user_echo": 0.0},
            "D_A4": {"semantic_repetition": 0.06, "mid_utterance_truncation": 0.0, "user_echo": 0.0},
        }
        self.assertFalse(indep.apply_judge_gates(items, bad_screen)["gates"]["J4_quality_flags"])
        # screening absolute caps apply to all three screening metrics
        for key, over, ok in (
            ("semantic_repetition", 0.051, 0.05),
            ("mid_utterance_truncation", 0.021, 0.02),
            ("user_echo", 0.051, 0.05),
        ):
            all_zero = {"semantic_repetition": 0.0, "mid_utterance_truncation": 0.0, "user_echo": 0.0}
            sf_over = {
                "C_normal": dict(all_zero),
                "D_A4": {**all_zero, key: over},
            }
            sf_ok = {
                "C_normal": dict(all_zero),
                "D_A4": {**all_zero, key: ok},
            }
            self.assertFalse(indep.apply_judge_gates(items, sf_over)["gates"]["J4_quality_flags"], key)
            self.assertTrue(indep.apply_judge_gates(items, sf_ok)["gates"]["J4_quality_flags"], key)
        # High C_normal screening rate does not penalize a compliant D_A4.
        high_c = {
            "C_normal": {"semantic_repetition": 0.5, "mid_utterance_truncation": 0.4, "user_echo": 0.3},
            "D_A4": {"semantic_repetition": 0.0, "mid_utterance_truncation": 0.0, "user_echo": 0.0},
        }
        self.assertTrue(indep.apply_judge_gates(items, high_c)["gates"]["J4_quality_flags"])
        # exact context coverage / duplicate rejection
        dup = items + [json.loads(json.dumps(items[0]))]
        with self.assertRaises(ValueError):
            indep.apply_judge_gates(dup, screening)
        wrong_ctx = json.loads(json.dumps(items))
        wrong_ctx[0]["context_id"] = "g1_c017"
        with self.assertRaises(ValueError):
            indep.apply_judge_gates(wrong_ctx, screening)

    def test_human_gate_requires_frozen_ratings_and_coverage(self):
        key = json.loads((STAGE_A4 / "human_eval" / "g1_human_scoring_key.json").read_text(encoding="utf-8"))
        full = {
            "rater_id": "r1",
            "naturalness_jp_1to5": 4,
            "coherence_1to5": 4,
            "repetition_1to5": 4,
            "example_mimicry_0_1": 0,
            "user_reply_quality_1to5": 4,
            "overall_g1_1to5": 4,
        }
        full2 = dict(full, rater_id="r2")
        ratings = {s["sample_id"]: [dict(full), dict(full2)] for s in key["samples"]}
        with self.assertRaises(ValueError):
            indep.apply_human_gates(ratings, frozen_before_unblind=False)
        h = indep.apply_human_gates(ratings, frozen_before_unblind=True)
        self.assertTrue(h["human_gate_passed"])
        self.assertEqual(h["n_raters"], 2)
        self.assertEqual(h["coverage"], 1.0)
        partial = {k: v[:1] for k, v in list(ratings.items())[:10]}
        h2 = indep.apply_human_gates(partial, frozen_before_unblind=True)
        self.assertFalse(h2["human_gate_passed"])

    def test_readiness_status_is_honest_and_not_achieved(self):
        stored = json.loads((STAGE_A4 / "results" / "g1_eval_indep_status.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["status"], "BLOCKED_NO_INDEPENDENT_JUDGE_OR_HUMAN_RATINGS")
        self.assertFalse(stored["judge_gate_passed"])
        self.assertFalse(stored["human_gate_passed"])
        self.assertFalse(stored["passed"])
        self.assertFalse(stored["achieved"])
        self.assertFalse(stored["achieved_claim"])
        self.assertFalse(stored["g1_evidence"])
        self.assertFalse(stored["gpu_used"])
        self.assertEqual(stored["paid_api_calls"], 0)
        self.assertEqual(stored["goal_status"], "RESEARCHING")
        self.assertEqual(stored["rubric_version"], "1.0.0")
        self.assertEqual(stored["primary_endpoint"], "naturalness_jp")
        self.assertIn("USER_REPLY_NULL_ON_USER_PRESENT", stored["f4_user_reply_null_fix"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

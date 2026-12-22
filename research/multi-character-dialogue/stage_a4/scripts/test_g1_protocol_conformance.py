#!/usr/bin/env python3
"""CPU-only conformance and adversarial calibration unit tests for G1.

No GPU, no model calls, no network, no paid API.
"""
from __future__ import annotations

import copy
import hashlib
import json
import subprocess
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

import g1_adversarial_calibration as calib  # noqa: E402
import g1_authored_contexts as authored  # noqa: E402
import g1_eval_indep as indep  # noqa: E402
import g1_rerank_policy as policy  # noqa: E402
import g1_run_single_event as runner  # noqa: E402


class TestG1RunnerConformance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contexts = authored.make_g1_contexts()
        cls.ctx0 = cls.contexts[0]
        cls.mem_texts = [m["text"] for m in cls.ctx0["memories"]]
        cls.canned = ["最初の合図だよ。", "次の反応を返すよ。", "三回目の一言だよ。"]

    def _ctx0_snaps(self, method):
        snaps = runner.simulate_prompt_state_snapshots(self.contexts, method, canned_texts=self.canned)
        return [s for s in snaps if s["context_id"] == self.ctx0["context_id"]]

    def test_c_normal_no_relationship_memory_history_scaffolding(self):
        snaps = self._ctx0_snaps("C_normal")
        self.assertEqual([s["history_len_before"] for s in snaps], [0, 0, 0])
        for s in snaps:
            p = s["prompt"]
            self.assertNotIn("関係:", p)
            self.assertNotIn("共有記憶:", p)
            self.assertNotIn("これまでの会話:", p)
            self.assertNotIn("会話履歴", p)
            for mt in self.mem_texts:
                self.assertNotIn(mt, p)
        # prior-turn utterances must never leak into C_normal's next-turn prompt
        self.assertNotIn(self.canned[0], snaps[1]["prompt"])
        self.assertNotIn(self.canned[1], snaps[2]["prompt"])

    def test_d_a3_accumulates_history_across_turns_0_1_2(self):
        snaps = self._ctx0_snaps("D_A3")
        self.assertEqual([s["history_len_before"] for s in snaps], [0, 1, 2])
        self.assertIn("関係:", snaps[0]["prompt"])
        for mt in self.mem_texts:
            self.assertIn(mt, snaps[1]["prompt"])
        self.assertIn("これまでの会話: なし", snaps[0]["prompt"])
        self.assertIn(self.canned[0], snaps[1]["prompt"])
        self.assertIn(self.canned[0], snaps[1]["prompt"])
        self.assertIn(self.canned[0], snaps[2]["prompt"])
        self.assertIn(self.canned[1], snaps[2]["prompt"])

    def test_d_a4_accumulates_history_and_enforces_guard_instruction(self):
        a3 = self._ctx0_snaps("D_A3")
        a4 = self._ctx0_snaps("D_A4")
        self.assertEqual([s["history_len_before"] for s in a4], [0, 1, 2])
        self.assertIn("関係:", a4[0]["prompt"])
        for mt in self.mem_texts:
            self.assertIn(mt, a4[0]["prompt"])
        self.assertIn(self.canned[0], a4[1]["prompt"])
        self.assertIn(self.canned[1], a4[2]["prompt"])
        self.assertIn("類似度0.80以上", a4[0]["prompt"])
        self.assertNotEqual(a4[0]["prompt"], a3[0]["prompt"])
        self.assertNotEqual(a4[1]["prompt"], a3[1]["prompt"])

    def test_near_duplicate_boundaries_079_080_081(self):
        for label, num, den, expected in (("0.79", 79, 100, 0.79), ("0.80", 80, 100, 0.80), ("0.81", 81, 100, 0.81)):
            a, b, jac, cont = calib.make_jaccard_pair(num, den)
            self.assertAlmostEqual(jac, expected, places=9, msg=label)
            self.assertLess(cont, 0.90, msg=label)
            violated = runner.near_duplicate_violation(b, [a])
            self.assertEqual(violated, expected >= 0.80, msg=label)

    def test_runner_source_has_no_legacy_or_g10_coupling(self):
        src = (HERE / "g1_run_single_event.py").read_text(encoding="utf-8")
        self.assertNotIn("from a3_contexts import make_contexts", src)
        self.assertNotIn("make_contexts(", src)
        self.assertNotIn("g10_contexts", src)
        self.assertNotIn("SchemaFsm", src)
        self.assertNotIn("bfloat16", src)


class TestG1JudgeGateConformance(unittest.TestCase):
    def setUp(self):
        self.items = calib.golden_judge_items()
        self.screen = calib.golden_screening_flags()

    def test_screening_flags_required_and_thresholds(self):
        with self.assertRaises(ValueError):
            indep.apply_judge_gates(self.items, None)
        with self.assertRaises(ValueError):
            indep.apply_judge_gates(self.items, {"C_normal": self.screen["C_normal"]})
        bad = copy.deepcopy(self.screen)
        bad["D_A4"]["semantic_repetition"] = 0.051
        self.assertFalse(indep.apply_judge_gates(self.items, bad)["gates"]["J4_quality_flags"])
        for key, over in (("mid_utterance_truncation", 0.021), ("user_echo", 0.051), ("semantic_repetition", 0.051)):
            bad = copy.deepcopy(self.screen)
            bad["D_A4"][key] = over
            g = indep.apply_judge_gates(self.items, bad)
            self.assertFalse(g["gates"]["J4_quality_flags"], key)
            self.assertFalse(g["judge_gate_passed"], key)
        self.assertTrue(indep.apply_judge_gates(self.items, self.screen)["judge_gate_passed"])

    def test_exact_context_coverage_and_duplicates(self):
        dup = self.items[:-1] + [copy.deepcopy(self.items[0])]
        with self.assertRaises(ValueError):
            indep.apply_judge_gates(dup, self.screen)
        missing = self.items[:-1]
        with self.assertRaises(ValueError):
            indep.apply_judge_gates(missing, self.screen)
        swapped = copy.deepcopy(self.items)
        swapped[0]["context_id"] = "g1_c017"
        with self.assertRaises(ValueError):
            indep.apply_judge_gates(swapped, self.screen)

    def test_human_h2_numeric_parsing_and_relative_not_penalizing_d_a4(self):
        samples = calib.key_samples()
        ratings = {}
        # D_A4 is perfect; C_normal has 2/16 contexts (12.5%) rejected.
        for s in samples:
            sid = s["sample_id"]
            idx = int(s["context_id"].split("c")[1]) - 1
            if s["_method"] == "C_normal" and idx in (0, 1):
                ratings[sid] = [
                    calib.rater_row("r1", nat="1.0", overall=2.0),
                    calib.rater_row("r2", nat=2.0, overall="2.0"),
                ]
            else:
                ratings[sid] = [
                    calib.rater_row("r1", nat="4.0"),
                    calib.rater_row("r2", nat=4),
                ]
        h = indep.apply_human_gates(ratings, frozen_before_unblind=True)
        self.assertEqual(h["h2_bad_counts"], {"D_A4": 0, "C_normal": 2})
        self.assertGreater(h["h2_rates"]["C_normal"], 0.10)
        self.assertTrue(h["gates"]["H2_no_majority_rejection"])
        self.assertTrue(h["gates"]["H1_non_inferior_naturalness"])
        self.assertTrue(h["gates"]["H3_no_placeholder_or_missing_scores"])
        self.assertTrue(h["human_gate_passed"])
        self.assertEqual(
            indep.parse_human_number(" 2.0 "),
            2.0,
        )

    def test_h2_fails_d_a4_over_cap(self):
        ratings = calib.golden_ratings()
        d4_samples = [s for s in calib.key_samples() if s["_method"] == "D_A4"]
        for s in d4_samples[:2]:
            ratings[s["sample_id"]][0]["naturalness_jp_1to5"] = "1.0"
            ratings[s["sample_id"]][1]["naturalness_jp_1to5"] = 2.0
        h = indep.apply_human_gates(ratings, frozen_before_unblind=True)
        self.assertEqual(h["h2_bad_counts"]["D_A4"], 2)
        self.assertFalse(h["gates"]["H2_no_majority_rejection"])

    def test_h3_requires_all_six_columns_nonblank_per_rater(self):
        ratings = calib.golden_ratings()
        sid = next(iter(ratings))
        ratings[sid][0]["coherence_1to5"] = "   "
        h = indep.apply_human_gates(ratings, frozen_before_unblind=True)
        self.assertFalse(h["gates"]["H3_no_placeholder_or_missing_scores"])
        self.assertFalse(h["human_gate_passed"])
        self.assertTrue(any(e["type"] == "blank_value" for e in h["h3_row_errors"]))
        ratings2 = calib.golden_ratings()
        del ratings2[sid][1]["example_mimicry_0_1"]
        h2 = indep.apply_human_gates(ratings2, frozen_before_unblind=True)
        self.assertFalse(h2["gates"]["H3_no_placeholder_or_missing_scores"])
        self.assertTrue(any(e["type"] == "missing_column" for e in h2["h3_row_errors"]))

    def test_build_status_judge_without_screening_fails_closed(self):
        with self.assertRaises(ValueError):
            indep.build_status(judge_items=self.items, screening_flags=None)
        status = indep.build_status(judge_items=self.items, screening_flags=self.screen, human_ratings=calib.golden_ratings(), human_frozen=True)
        self.assertTrue(status["judge_gate_passed"])
        self.assertTrue(status["human_gate_passed"])
        self.assertEqual(status["status"], "GATES_PASSED")

    def test_cli_requires_explicit_human_freeze_flag_or_hash(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            ratings_path = td_path / "ratings.json"
            ratings_path.write_text(json.dumps(calib.golden_ratings(), ensure_ascii=False), encoding="utf-8")
            out_path = td_path / "out.json"
            base = [sys.executable, str(HERE / "g1_eval_indep.py"), "--human-ratings", str(ratings_path), "--out", str(out_path)]
            p0 = subprocess.run(base, capture_output=True, text=True)
            self.assertNotEqual(p0.returncode, 0)
            self.assertIn("human-frozen", p0.stderr + p0.stdout)
            p1 = subprocess.run(base + ["--human-frozen"], capture_output=True, text=True)
            self.assertEqual(p1.returncode, 0, p1.stderr)
            sha = hashlib.sha256(ratings_path.read_bytes()).hexdigest()
            p_bad = subprocess.run(base + ["--human-frozen-sha256", "0" * 64], capture_output=True, text=True)
            self.assertNotEqual(p_bad.returncode, 0)
            p_ok = subprocess.run(base + ["--human-frozen-sha256", sha], capture_output=True, text=True)
            self.assertEqual(p_ok.returncode, 0, p_ok.stderr)


class TestG1RerankConformance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.taxonomy, cls.compiled = policy.load_taxonomy()
        cls.user = "その本、どんな話なの？"

    def test_explicit_reply_signal_rejects_particle_function_only_overlap(self):
        th = self.taxonomy["thresholds"]
        self.assertFalse(policy.explicit_reply_signal("それはね、そうなんだよ。", self.user, th))
        self.assertFalse(policy.explicit_reply_signal("それはね、そうですよ。", "それは何ですか？", th))
        self.assertFalse(policy.explicit_reply_signal("今日はいい天気ですね。", self.user, th))

    def test_explicit_reply_signal_requires_content_evidence(self):
        th = self.taxonomy["thresholds"]
        good = "時計職人が失踪した事件を、弟子が追う話なんだよ。"
        ev = policy.reply_signal_evidence(good, self.user)
        self.assertTrue(ev["kanji"])
        self.assertTrue(policy.explicit_reply_signal(good, self.user, th))
        ev_kata = policy.reply_signal_evidence("画面のキャラは二人だよ。", "今のキャラ誰？")
        self.assertTrue(ev_kata["katakana"])
        self.assertTrue(policy.explicit_reply_signal("画面のキャラは二人だよ。", "今のキャラ誰？", th))
        ev_q = policy.reply_signal_evidence("サチコさんだよ。", "今のキャラ誰？")
        self.assertTrue(ev_q["question_type"])
        self.assertTrue(policy.explicit_reply_signal("サチコさんだよ。", "今のキャラ誰？", th))
        self.assertTrue(policy.explicit_reply_signal("うん、おいしいよ。", "それ、おいしい？", th))

    def test_precondition_violating_candidates_never_selected(self):
        bad = ["それはね、そうなんだよ。", "今日はいい天気ですね。", "これは途中で終わって"]
        res = policy.rerank_candidates(bad, user_text=self.user, taxonomy=self.taxonomy, compiled=self.compiled)
        self.assertEqual(res["selected"], [])
        self.assertTrue(res["fallback_used"])
        self.assertTrue(res["rejected_fallback_suppressed"])
        self.assertFalse(res["hard_reply_first_postcondition_satisfied"])
        for c in res["candidates"]:
            self.assertFalse(c["accepted"])
            self.assertIn("no_explicit_reply_signal", c["violations"])

    def test_rerank_sort_order_matches_preregistered_order(self):
        fake = [
            {"text": "bbbb", "score": 1.0, "accepted": True},
            {"text": "aaaa", "score": 1.0, "accepted": True},
            {"text": "aa", "score": 1.0, "accepted": True},
            {"text": "cccc", "score": 1.0, "accepted": False},
            {"text": "zzzz", "score": 2.0, "accepted": False},
        ]
        ordered = sorted(fake, key=policy.rerank_sort_key)
        self.assertEqual([r["text"] for r in ordered], ["zzzz", "aaaa", "bbbb", "aa", "cccc"])
        good = "時計職人が失踪した事件を、弟子が追う話なんだよ。"
        res = policy.rerank_candidates([good, "それはね、そうなんだよ。", "今日はいい天気ですね。"], user_text=self.user, taxonomy=self.taxonomy, compiled=self.compiled)
        keys = [policy.rerank_sort_key(c) for c in res["candidates"]]
        self.assertEqual(keys, sorted(keys))

    def test_rerank_prereg_alignment_and_single_utterance(self):
        d = policy.validate_rerank_prereg()
        self.assertTrue(d["policy"]["single_utterance_per_call"])
        self.assertTrue(d["policy"]["no_json_events_wrapper"])
        self.assertTrue(d["policy"]["no_schema_fsm"])
        self.assertEqual(d["policy"]["events_per_call"], 1)
        self.assertEqual(d["resource_gate"]["spend_caps"]["max_total_calls_if_scaled"], 336)
        self.assertEqual(sum(d["call_accounting"]["calls_by_condition"].values()), 336)
        ctx = authored.make_g1_contexts()[0]
        p = policy.build_rerank_prompt(ctx, ctx["events"][0], "それ、もう食べたことある？")
        self.assertNotIn("関係:", p)
        self.assertNotIn("共有記憶:", p)
        self.assertNotIn("これまでの会話:", p)
        self.assertNotIn('"events"', p)


class TestG1CalibrationArtifact(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stored = json.loads((STAGE_A4 / "results" / "g1_adversarial_calibration.json").read_text(encoding="utf-8"))
        cls.contract = json.loads((STAGE_A4 / "results" / "g1_protocol_conformance_contract.json").read_text(encoding="utf-8"))

    def test_stored_calibration_passed_and_honest(self):
        d = self.stored
        self.assertEqual(d["schema"], "engawa-g1-adversarial-calibration-v1")
        self.assertEqual(d["experiment_id"], "G1-GATE-ADVERSARIAL-CALIBRATION-001")
        self.assertTrue(d["passed"])
        self.assertEqual(d["failed_checks"], [])
        self.assertFalse(d["achieved"])
        self.assertFalse(d["achieved_claim"])
        self.assertFalse(d["g1_evidence"])
        self.assertFalse(d["gpu_used"])
        self.assertEqual(d["paid_api_calls"], 0)
        self.assertEqual(d["model_calls"], 0)
        self.assertEqual(d["goal_status"], "RESEARCHING")
        ids = {c["check_id"] for c in d["checks"]}
        for required in (
            "runner_c_normal_no_relationship_memory_history",
            "runner_d_a3_stateful_history_turns_0_1_2",
            "runner_d_a4_stateful_history_and_guard_differs_from_d_a3",
            "near_duplicate_0.79_boundary_passes",
            "near_duplicate_0.80_boundary_rejected",
            "near_duplicate_0.81_boundary_rejected",
            "complete_screening_failure_flips_J4_false_all_three",
            "float_string_1.0_2.0_human_ratings_parsed_and_h2_correct",
            "blank_incomplete_rater_rows_fail_closed_H3",
            "d_a4_perfect_with_c_normal_over_10pct_rejected_not_penalized",
            "visibility_empty_displayed_hides_duplicate_in_both_renderers",
            "human_example_mimicry_non_binary_0_5_rejected",
            "human_h2_combined_per_rater_split_rejection_counts_two",
            "human_h3_user_reply_required_only_on_user_items",
            "precondition_violating_rerank_candidates_rejected_never_selected",
            "omitted_human_freeze_flag_cli_fails_closed",
            "negative_outputs_replay_honest_and_fail_closed",
        ):
            self.assertIn(required, ids)

    def test_contract_is_honest_and_hashes_targets(self):
        c = self.contract
        self.assertEqual(c["schema"], "engawa-g1-protocol-conformance-contract-v1")
        self.assertFalse(c["passed"])
        self.assertFalse(c["achieved"])
        self.assertFalse(c["gpu_used"])
        self.assertEqual(c["model_calls"], 0)
        self.assertEqual(c["screening_j4"]["required_keys"], list(indep.SCREENING_KEYS))
        self.assertEqual(c["human_gates"]["h3"]["required_columns"], list(indep.HUMAN_REQUIRED_COLUMNS))
        self.assertTrue(c["visibility_selector"]["empty_list_is_sentinel"])
        self.assertTrue(c["visibility_selector"]["never_falls_back_to_parsed_when_displayed_present"])
        self.assertTrue(c["human_gates"]["h2"]["example_mimicry_binary_0_1"])
        self.assertTrue(c["human_gates"]["h3"]["user_reply_quality_required_only_on_user_items"])
        self.assertEqual(c["rerank_policy"]["max_total_calls_if_scaled"], 336)
        for rel, expected in c["locked_artifact_sha256"].items():
            path = STAGE_A4 / rel
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected, rel)

    def test_calibration_recomputable(self):
        fresh = calib.run_calibration()
        self.assertEqual(self.stored, fresh)


if __name__ == "__main__":
    unittest.main(verbosity=2)

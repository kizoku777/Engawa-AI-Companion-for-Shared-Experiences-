#!/usr/bin/env python3
"""CPU-only unit tests for G18 staged preregistration logic (no GPU/model/API)."""
from __future__ import annotations
import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import g18_staged as G


def make_row(sid="lat_001", fmt="ndjson", mode="single", cap=48, seed=20261222,
             first=500.0, full=1800.0, phase="gate", has_q=False, strict=True, failure=False,
             gap_rate=1.0, repetition=False, grounded=True, user_reply=True, raw="A|画面がすごい！",
             events=None, **extra):
    if events is None:
        if mode == "single":
            events = [
                {"speaker": "A", "text": "足場が崩れた、まずい！", "meaningful": True, "complete": True},
                {"speaker": "A", "text": "急いで戻ろう。", "meaningful": True, "complete": True},
            ]
        else:
            events = [
                {"speaker": "A", "text": "足場が崩れた、まずい！", "meaningful": True, "complete": True},
                {"speaker": "B", "text": "下が危ない、戻ろう。", "meaningful": True, "complete": True},
            ]
    row = {
        "request_key": G.make_request_key("m", sid, mode, fmt, cap, seed),
        "phase": phase, "scenario_id": sid, "format": fmt, "mode": mode, "cap": cap, "seed": seed,
        "first_meaningful_ms": first, "full_generation_ms": full, "strict_success": strict,
        "failure": failure, "timeout": False, "truncated": False, "raw": raw, "events": events,
        "user_question_present": has_q,
        "user_question": "今って何位？" if has_q else None,
        "gap_within_target_rate": gap_rate,
        "display_gaps_actual_ms": [300.0], "prefill_ms": 100.0, "decode_compute_ms": 1200.0,
        "parse_ms": 1.0, "preprocess_ms": 5.0, "ttft_ms": 200.0, "tokens_out": 30,
        "decode_tok_per_sec": 25.0, "full_display_start_ms": full + 200.0,
        "quality": {
            "repetition_flag": repetition, "screen_grounded_heuristic": grounded,
            "user_reply_heuristic": user_reply, "mean_chars": 12.0,
        },
    }
    row.update(extra)
    return row


def pass_screen_rows(n=32, **overrides):
    rows = []
    for i in range(n):
        sid = ["lat_001", "lat_002", "lat_009", "lat_010"][i % 4]
        rows.append(make_row(
            sid=sid, fmt=["ndjson", "custom"][(i // 4) % 2], mode=["single", "duo"][(i // 8) % 2],
            seed=20261222 + (i // 16), has_q=sid in ("lat_002", "lat_009"),
            **overrides,
        ))
    return rows


class TestPreregAndPlans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prereg = G.load_prereg()

    def test_prereg_frozen_and_thresholds(self):
        self.assertEqual(self.prereg["schema"], "g18_staged_preregistration_v2")
        self.assertEqual(self.prereg["version"], 2)
        self.assertEqual(self.prereg["refreeze_id"], "A4-G18-PRE-GPU-HARDEN-002")
        self.assertEqual(self.prereg["status"], "REFROZEN_CORRECTNESS_ONLY_BEFORE_GPU_RUN")
        self.assertEqual(self.prereg["goal_id"], "G18")
        thresholds = {g["metric"]: (g["op"], g["threshold"]) for g in self.prereg["screen"]["gates"]}
        self.assertEqual(thresholds["first_meaningful_p50_ms"], ("<=", 1000))
        self.assertEqual(thresholds["full_generation_p95_ms"], ("<=", 3000))
        self.assertEqual(self.prereg["budget"]["paid_api_usd"], 0.0)
        self.assertTrue(self.prereg["evidence_rules"]["real_oss_gpu_required_for_achieved"])

    def test_prereg_v2_changes_only_correctness_and_v1_is_queryable(self):
        import hashlib
        v1_path = G.LEGACY_PREREG_V1
        self.assertTrue(v1_path.is_file())
        v1_bytes = v1_path.read_bytes()
        self.assertEqual(hashlib.sha256(v1_bytes).hexdigest(),
                         "3f0556773a81c0d8b55000e932c559bcb969be48bd800f56cd17f9cf866e2a66")
        v1 = G.load_prereg(v1_path)
        self.assertEqual(v1["schema"], "g18_staged_preregistration_v1")
        self.assertEqual(self.prereg["supersedes"]["sha256"],
                         "3f0556773a81c0d8b55000e932c559bcb969be48bd800f56cd17f9cf866e2a66")
        self.assertTrue(self.prereg["supersedes"]["retained_queryable"])
        # Thresholds, splits, statistical rules and all measurement definitions unchanged.
        for section in ("hypothesis", "evidence_rules", "scenarios", "models", "generation", "budget",
                        "screen", "fallback", "expand", "e2", "human_review", "achieved_rule"):
            self.assertEqual(self.prereg[section], v1[section], section)
        self.assertFalse(self.prereg["amendment_invariance"]["thresholds_changed"])
        self.assertFalse(self.prereg["amendment_invariance"]["splits_changed"])
        self.assertFalse(self.prereg["amendment_invariance"]["statistical_rules_changed"])

    def test_prereg_v2_hash_is_pinned_and_tamper_rejected(self):
        ok, actual = G.verify_prereg_sha256(G.DEFAULT_PREREG)
        self.assertTrue(ok)
        self.assertEqual(actual, G.EXPECTED_PREREG_V2_SHA256)
        self.assertEqual(actual, "7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c")
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "g18_staged_preregistration_v2.json"
            p.write_bytes(G.DEFAULT_PREREG.read_bytes() + b"\n")
            ok2, actual2 = G.verify_prereg_sha256(p)
            self.assertFalse(ok2)
            self.assertNotEqual(actual2, G.EXPECTED_PREREG_V2_SHA256)
            r = subprocess.run(
                [sys.executable, str(HERE / "run_a4_g18_staged.py"), "--stage", "plan", "--prereg", str(p)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("hash mismatch", (r.stderr or r.stdout).lower())

    def test_worker_prereg_pin_and_plan(self):
        import a4_gpu_worker as W
        ok, actual = W.verify_prereg_pin()
        self.assertTrue(ok)
        self.assertEqual(actual, W.EXPECTED_PREREG_V2_SHA256)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "v2.json"
            p.write_bytes(W.PREREG_V2_PATH.read_bytes() + b"\n")
            ok2, actual2 = W.verify_prereg_pin(p)
            self.assertFalse(ok2)
            self.assertNotEqual(actual2, W.EXPECTED_PREREG_V2_SHA256)

    def test_screen_plan_counts_and_uniqueness(self):
        model = self.prereg["models"]["primary"]["id"]
        plan = G.build_screen_plan(self.prereg, model)
        smoke = [p for p in plan if p["phase"] == "smoke"]
        gate = [p for p in plan if p["phase"] == "gate"]
        self.assertEqual(len(smoke), 2)
        self.assertEqual(len(gate), 32)
        self.assertEqual(len({p["request_key"] for p in plan}), 34)
        self.assertEqual({p["format"] for p in gate}, {"ndjson", "custom"})
        self.assertEqual({p["mode"] for p in gate}, {"single", "duo"})
        self.assertEqual({p["seed"] for p in gate}, {20261222, 20261223})
        self.assertEqual({p["scenario_id"] for p in gate}, {"lat_001", "lat_002", "lat_009", "lat_010"})
        self.assertTrue(all(p["cap"] == 48 for p in plan))
        # early stop at n=16 sees all four configs per seed
        first16 = gate[:16]
        self.assertEqual({(p["format"], p["mode"]) for p in first16},
                         {("ndjson", "single"), ("ndjson", "duo"), ("custom", "single"), ("custom", "duo")})

    def test_fallback_and_expand_and_e2_counts(self):
        for m in self.prereg["fallback"]["models"]:
            self.assertEqual(len(G.build_screen_plan(self.prereg, m)), 34)
        exp = G.build_expand_plan(self.prereg, "m")
        self.assertEqual(len(exp), 150)
        self.assertEqual(len({p["request_key"] for p in exp}), 150)
        self.assertEqual([p["cap"] for p in exp[:30]], [24] * 30)
        e2 = G.build_e2_plan(self.prereg, "m", "ndjson")
        self.assertEqual(len(e2), 56)
        self.assertEqual({p["e2_method"] for p in e2}, set("ABCDEFG"))
        self.assertEqual({p["format"] for p in e2}, {"ndjson"})


class TestScreenGates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prereg = G.load_prereg()

    def test_screen_pass(self):
        ev = G.evaluate_screen(pass_screen_rows(), self.prereg)
        self.assertEqual(ev["verdict"], "PASS")
        self.assertTrue(ev["all_gates_pass"])
        self.assertEqual(ev["completed_requests"], 32)
        self.assertAlmostEqual(ev["metrics"]["first_meaningful_p50_ms"], 500.0)
        self.assertAlmostEqual(ev["metrics"]["full_generation_p95_ms"], 1800.0)

    def test_screen_near_miss_and_fail(self):
        ev = G.evaluate_screen(pass_screen_rows(full=3200.0, first=900.0), self.prereg)
        self.assertEqual(ev["verdict"], "NEAR_MISS")
        self.assertTrue(ev["near_miss"])
        ev2 = G.evaluate_screen(pass_screen_rows(full=3500.0), self.prereg)
        self.assertEqual(ev2["verdict"], "FAIL")

    def test_screen_quality_and_failure_gates(self):
        ev = G.evaluate_screen(pass_screen_rows(repetition=True), self.prereg)
        self.assertEqual(ev["verdict"], "FAIL")
        self.assertFalse(ev["quality_ok"])
        ev2 = G.evaluate_screen(pass_screen_rows(raw="<think>考え中</think>\nA|やばい！"), self.prereg)
        self.assertEqual(ev2["verdict"], "FAIL")
        self.assertGreater(ev2["metrics"]["thinking_leak_rate"], 0.0)
        ev3 = G.evaluate_screen(pass_screen_rows(user_reply=False), self.prereg)
        self.assertEqual(ev3["verdict"], "FAIL")
        self.assertEqual(ev3["metrics"]["user_reply_heuristic_rate"], 0.0)

    def test_single_mode_non_a_speaker_rejected_by_evaluator(self):
        rows = pass_screen_rows()
        for r in rows:
            if r["mode"] == "single":
                r["events"] = [
                    {"speaker": "A", "text": "足場が崩れた、まずい！", "meaningful": True, "complete": True},
                    {"speaker": "B", "text": "下が危ない、戻ろう。", "meaningful": True, "complete": True},
                ]
        ev = G.evaluate_screen(rows, self.prereg)
        self.assertEqual(ev["verdict"], "FAIL")
        self.assertEqual(ev["metrics"]["single_mode_speaker_violation_count"], 16)
        self.assertAlmostEqual(ev["metrics"]["strict_success_rate"], 0.5)
        self.assertAlmostEqual(ev["metrics"]["failure_rate"], 0.5)

    def test_early_stop_and_fallback_trigger(self):
        rows = pass_screen_rows(n=16, full=3600.0)
        es = G.should_early_stop(rows, self.prereg)
        self.assertIsNotNone(es)
        self.assertEqual(es["reason"], "full_generation_p95_gt_3000ms")
        self.assertEqual(es["at_n"], 16)
        # not checked before min_gate_requests
        self.assertIsNone(G.should_early_stop(rows[:8], self.prereg))
        ev = G.evaluate_screen(rows, self.prereg, early_stop_info=es)
        self.assertEqual(ev["verdict"], "FAIL_EARLY_STOP")
        self.assertTrue(G.fallback_triggered(ev, self.prereg))

    def test_incomplete_and_cpu_not_achieved(self):
        rows = pass_screen_rows(n=24)
        ev = G.evaluate_screen(rows, self.prereg)
        self.assertEqual(ev["verdict"], "INCOMPLETE")
        ev_cpu = G.evaluate_screen(pass_screen_rows(), self.prereg, research_evidence=False)
        self.assertEqual(ev_cpu["verdict"], "PASS")
        final = G.final_achieved(ev_cpu, None, {"verdict": "PASS"}, {"verdict": "PASS"}, research_evidence=False)
        self.assertFalse(final["achieved_claim"])
        self.assertIn("not_real_owned_gpu_research_evidence", final["reasons"])

    def test_smoke_rows_excluded(self):
        rows = [make_row(phase="smoke", full=9999.0, failure=True)] + pass_screen_rows()
        ev = G.evaluate_screen(rows, self.prereg)
        self.assertEqual(ev["verdict"], "PASS")
        self.assertEqual(ev["completed_requests"], 32)
        self.assertEqual(ev["smoke_requests"], 1)
        self.assertEqual(ev["smoke_failures"], 1)


class TestExpandGates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prereg = G.load_prereg()

    def make_expand_rows(self, cap_values, full_by_cap=None):
        rows = []
        full_by_cap = full_by_cap or {}
        for cap in cap_values:
            for fmt in ("json_min", "ndjson", "custom"):
                for mode in ("single", "duo"):
                    for sid in ("lat_001", "lat_002", "lat_003", "lat_009", "lat_010"):
                        rows.append(make_row(
                            sid=sid, fmt=fmt, mode=mode, cap=cap, has_q=sid in ("lat_002", "lat_009"),
                            full=full_by_cap.get(cap, 1800.0),
                        ))
        return rows

    def test_expand_pass_best_config_and_early_stop(self):
        rows = self.make_expand_rows([24, 48])
        self.assertIsNotNone(G.should_stop_higher_caps(self.make_expand_rows([24], {24: 3600.0}), self.prereg))
        self.assertIsNone(G.should_stop_higher_caps(self.make_expand_rows([24]), self.prereg))
        ev = G.evaluate_expand(rows, self.prereg)
        self.assertEqual(ev["verdict"], "INCOMPLETE")
        rows_all = self.make_expand_rows([24, 48, 64, 96, 128])
        ev_all = G.evaluate_expand(rows_all, self.prereg)
        self.assertEqual(ev_all["verdict"], "PASS")
        self.assertEqual(ev_all["best_config"]["cap"], 24)
        self.assertEqual(ev_all["best_config"]["format"], "ndjson")
        self.assertEqual(ev_all["best_config"]["mode"], "single")

    def test_expand_early_stop_higher_caps(self):
        rows = self.make_expand_rows([24, 48], {24: 1800.0, 48: 3600.0})
        es = G.should_stop_higher_caps(rows, self.prereg)
        self.assertIsNotNone(es)
        self.assertEqual(es["cap"], 48)
        ev = G.evaluate_expand(rows, self.prereg, early_stop_info={"stop_higher_caps": True, "cap": 48})
        self.assertEqual(ev["verdict"], "PASS")  # cap24 config passes; early stop at 48 expected
        self.assertEqual(ev["best_config"]["cap"], 24)

    def test_expand_fail_diagnostic_requires_failure_rate_le_010(self):
        rows = self.make_expand_rows([24], {24: 3600.0})
        for r in rows:
            r["failure"] = True
            r["strict_success"] = False
        ev = G.evaluate_expand(rows, self.prereg, early_stop_info={"stop_higher_caps": True, "cap": 24})
        self.assertEqual(ev["verdict"], "FAIL")
        self.assertIsNone(ev["best_config"])
        # With low failure rate, lowest full-P95 config is kept for diagnostics only.
        rows_ok = self.make_expand_rows([24], {24: 3600.0})
        ev2 = G.evaluate_expand(rows_ok, self.prereg, early_stop_info={"stop_higher_caps": True, "cap": 24})
        self.assertEqual(ev2["verdict"], "FAIL")
        self.assertIsNotNone(ev2["best_config"])
        self.assertEqual(ev2["best_config"]["cap"], 24)

    def test_screen_metrics_report_filler_and_forced_json_closure_rates(self):
        rows = [
            make_row(fmt="custom", raw="A|うん。", events=[
                {"speaker": "A", "text": "うん", "meaningful": False, "complete": True},
                {"speaker": "A", "text": "うん。", "meaningful": False, "complete": True},
            ], failure_reasons=["meaningless_filler_or_empty", "lt2_meaningful_utterances"],
                quality={"repetition_flag": False, "screen_grounded_heuristic": False,
                         "user_reply_heuristic": False, "mean_chars": 3.0}),
            make_row(fmt="json_min", raw='{"e":[{"s":"A","t":"途中', failure_reasons=["truncated", "strict_parse_invalid"],
                     truncated=True, strict_parse_valid=False),
            make_row(fmt="ndjson", raw='{"s":"A","t":"ok"}\n{"s":"A"', failure_reasons=["strict_parse_invalid"],
                     strict_parse_valid=False),
        ]
        m = G.compute_metrics(rows)
        self.assertEqual(m["filler_or_meaningless_count"], 1)
        self.assertAlmostEqual(m["filler_or_meaningless_rate"], 0.3333, places=4)
        self.assertEqual(m["strict_parse_invalid_count"], 2)
        self.assertEqual(m["forced_json_closure_required_count"], 1)
        self.assertAlmostEqual(m["forced_json_closure_required_rate"], 0.3333, places=4)
        self.assertEqual(m["incomplete_last_utterance_count"], 0)


class TestE2AndReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prereg = G.load_prereg()

    def make_e2_rows(self, interrupt=60.0, success=True, incomplete_method=None):
        rows = []
        for method in "ABCDEFG":
            for mode in ("duo", "single"):
                for sid in ("lat_001", "lat_002", "lat_003", "lat_009"):
                    r = {
                        "request_key": f"{method}|{sid}|{mode}|20261222", "phase": "gate",
                        "e2_method": method, "scenario_id": sid, "mode": mode, "seed": 20261222,
                        "first_meaningful_ms": 500.0, "full_generation_ms": 1900.0,
                        "method_success": success, "timeout": False, "calls": 1, "tokens_total": 30,
                        "gap_within_target_rate": 1.0, "stale_discard_rate": 0.0,
                        "wasted_tokens_after_event": 0,
                        "user_question_present": sid == "lat_002", "user_reply_heuristic": True,
                        "repetition_flag": False, "screen_grounded_heuristic": True,
                    }
                    if method in ("E", "F", "G"):
                        r["interrupt_processing_ms"] = interrupt
                        r["user_response_from_interrupt_ms"] = 900.0
                    if method == incomplete_method:
                        r["_skip"] = True
                    rows.append(r)
        if incomplete_method:
            rows = [r for r in rows if not r.get("_skip")]
        return rows

    def test_e2_pass_and_winner(self):
        rows = self.make_e2_rows(interrupt=60.0)
        ev = G.evaluate_e2(rows, self.prereg)
        self.assertEqual(ev["verdict"], "PASS")
        self.assertEqual(ev["winner_method"], "G")
        self.assertEqual(ev["completed_requests"], 56)
        ev_prov = G.evaluate_e2(rows, self.prereg, provisional=True)
        self.assertEqual(ev_prov["verdict"], "PASS_PROVISIONAL")

    def test_e2_interrupt_fail_and_incomplete(self):
        # Frozen prereg e2.winner_selection: event methods fail interrupt gates
        # here, but non-event A-D pass all method gates and remain eligible
        # (ranked with non-event interrupt=inf); D wins the A-D tie-break.
        rows = self.make_e2_rows(interrupt=180.0)
        ev = G.evaluate_e2(rows, self.prereg)
        self.assertEqual(ev["verdict"], "PASS")
        self.assertEqual(ev["eligible_methods"], ["A", "B", "C", "D"])
        self.assertEqual(ev["winner_method"], "D")
        self.assertFalse(ev["method_evals"]["E"]["eligible"])
        self.assertEqual(ev["method_evals"]["E"]["reason"], "gates_failed")
        rows_inc = self.make_e2_rows(interrupt=60.0, incomplete_method="G")
        ev_inc = G.evaluate_e2(rows_inc, self.prereg)
        self.assertEqual(ev_inc["verdict"], "INCOMPLETE")

    def test_e2_fail_when_all_methods_fail_and_thinking_leak_excluded(self):
        rows = self.make_e2_rows(interrupt=60.0, success=False)
        ev = G.evaluate_e2(rows, self.prereg)
        self.assertEqual(ev["verdict"], "FAIL")
        self.assertIsNone(ev["winner_method"])
        rows_leak = self.make_e2_rows(interrupt=60.0)
        for r in rows_leak:
            if r["e2_method"] == "G" and r["scenario_id"] == "lat_001" and r["mode"] == "duo":
                r["raw"] = "\n".join(["A|", "hidden"]) + "\nA|ok"
                r["thinking_leak"] = True
        s = G.summarize_e2_methods(rows_leak)
        self.assertEqual(s["G"]["method_success_count"], 7)
        self.assertGreater(s["G"]["thinking_leak_rate"], 0.0)

    def test_e2_summary_normalizes_runner_method_labels(self):
        rows = [
            {"e2_method": "A_serial", "method_success": True, "full_generation_ms": 3600.0},
            {"e2_method": "E_stream_cancel", "method_success": True, "interrupt_processing_ms": 40.0},
            {"e2_method": "G_variable_prefetch", "method_success": True, "interrupt_processing_ms": 35.0},
        ]
        s = G.summarize_e2_methods(rows)
        self.assertEqual(set(s), {"A", "E", "G"})
        self.assertEqual(s["E"]["interrupt_samples"], 1)
        s2 = G.summarize_e2_methods([
            {"e2_method": "E", "method_success": True, "event_not_triggered": True},
            {"e2_method": "E", "method_success": True, "event_not_triggered": False, "interrupt_processing_ms": 40.0},
        ])
        self.assertEqual(s2["E"]["event_not_triggered_count"], 1)
        self.assertEqual(s2["E"]["interrupt_samples"], 1)

    def test_blind_review_hides_config_and_scores(self):
        rows = pass_screen_rows()
        packet, keymap = G.build_blind_review(rows, self.prereg)
        self.assertEqual(len(packet["items"]), 32)
        self.assertEqual(len(keymap["key"]), 32)
        blob = json.dumps(packet, ensure_ascii=False)
        for forbidden in ("ndjson", "custom", "single", "duo", "cap", "request_key", "Qwen", "first_meaningful"):
            self.assertNotIn(forbidden, blob)
        ratings = []
        for it in packet["items"]:
            ratings.append({
                "blind_id": it["blind_id"], "reviewer_id": "human_reviewer_1",
                "naturalness": 4, "interest": 4, "screen_fit": 4,
                "major_issue": False,
                "user_answer_correct": True if it.get("user_question") else None,
            })
        doc = {"reviewers": [{"reviewer_id": "human_reviewer_1", "independent": True, "conflict_of_interest": False}],
               "ratings": ratings}
        ev = G.evaluate_review(packet, doc, self.prereg)
        self.assertEqual(ev["verdict"], "PASS")
        self.assertEqual(ev["metrics"]["coverage"], 1.0)
        self.assertAlmostEqual(ev["metrics"]["naturalness_mean"], 4.0)
        # forbidden reviewer cannot pass
        doc_bad = json.loads(json.dumps(doc))
        doc_bad["reviewers"][0]["reviewer_id"] = "a4_latency_author"
        for r in doc_bad["ratings"]:
            r["reviewer_id"] = "a4_latency_author"
        ev_bad = G.evaluate_review(packet, doc_bad, self.prereg)
        self.assertNotEqual(ev_bad["verdict"], "PASS")
        # low quality fails
        doc_low = json.loads(json.dumps(doc))
        for r in doc_low["ratings"]:
            r["naturalness"] = 2
        ev_low = G.evaluate_review(packet, doc_low, self.prereg)
        self.assertEqual(ev_low["verdict"], "FAIL")
        # missing items -> pending
        doc_missing = json.loads(json.dumps(doc))
        doc_missing["ratings"] = doc_missing["ratings"][:10]
        ev_missing = G.evaluate_review(packet, doc_missing, self.prereg)
        self.assertEqual(ev_missing["verdict"], "PENDING")

    def test_final_achieved_requires_all(self):
        screen = G.evaluate_screen(pass_screen_rows(), self.prereg)
        e2 = G.evaluate_e2(self.make_e2_rows(), self.prereg)
        review = {"verdict": "PASS"}
        ok = G.final_achieved(screen, None, e2, review, research_evidence=True)
        self.assertTrue(ok["achieved_claim"])
        self.assertTrue(ok["interrupt_evidence_ok"])
        self.assertFalse(G.final_achieved(screen, None, e2, {"verdict": "PENDING"}, True)["achieved_claim"])
        self.assertFalse(G.final_achieved(screen, None, {"verdict": "FAIL"}, review, True)["achieved_claim"])
        self.assertFalse(G.final_achieved({"verdict": "NEAR_MISS"}, None, e2, review, True)["achieved_claim"])
        self.assertFalse(G.final_achieved(screen, None, e2, review, False)["achieved_claim"])

    def test_final_achieved_rejects_non_event_e2_pass_without_interrupt_evidence(self):
        # Frozen prereg e2.verdict_rule allows D to win when E/F/G fail the
        # 100ms interrupt gate. That E2 PASS must NOT be enough for G18
        # achieved=true because no event method demonstrated interrupt latency.
        screen = G.evaluate_screen(pass_screen_rows(), self.prereg)
        e2_non_event = G.evaluate_e2(self.make_e2_rows(interrupt=180.0), self.prereg)
        self.assertEqual(e2_non_event["verdict"], "PASS")
        self.assertEqual(e2_non_event["winner_method"], "D")
        self.assertIn("event_methods", e2_non_event)
        self.assertEqual(e2_non_event["event_methods"], ["E", "F", "G"])
        self.assertFalse(G.e2_has_event_interrupt_evidence(e2_non_event))
        res = G.final_achieved(screen, None, e2_non_event, {"verdict": "PASS"}, research_evidence=True)
        self.assertFalse(res["achieved_claim"])
        self.assertFalse(res["interrupt_evidence_ok"])
        self.assertTrue(res["e2_pass"])
        self.assertIn("e2_interrupt_evidence_not_demonstrated", res["reasons"])
        # No method_evals at all (e.g. minimal/legacy summary) fails closed.
        self.assertFalse(G.e2_has_event_interrupt_evidence({"verdict": "PASS"}))
        self.assertFalse(G.final_achieved(screen, None, {"verdict": "PASS"}, {"verdict": "PASS"}, True)["achieved_claim"])
        # Event method with no interrupt sample is not eligible evidence.
        rows_no_sample = self.make_e2_rows(interrupt=60.0)
        for r in rows_no_sample:
            if r["e2_method"] in ("E", "F", "G"):
                r.pop("interrupt_processing_ms", None)
        e2_no_samples = G.evaluate_e2(rows_no_sample, self.prereg)
        self.assertEqual(e2_no_samples["winner_method"], "D")
        self.assertFalse(G.e2_has_event_interrupt_evidence(e2_no_samples))
        self.assertFalse(G.final_achieved(screen, None, e2_no_samples, {"verdict": "PASS"}, True)["achieved_claim"])

    def test_cli_plan_stage_no_model(self):
        r = subprocess.run([sys.executable, str(HERE / "run_a4_g18_staged.py"), "--stage", "plan"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(data["screen_primary"]["count"], 34)
        self.assertEqual(data["expand"]["count"], 150)
        self.assertEqual(data["e2"]["count"], 56)

    def test_worker_plan_is_staged_screen_only(self):
        import a4_gpu_worker as W
        p = W.build_plan("test_run", "T4", {"session": "owned_session"})
        self.assertEqual(p["schema"], "engawa-a4-latency-plan-v2")
        self.assertEqual(len(p["commands"]), 1)
        c = p["commands"][0]
        self.assertEqual(c["script"], "run_a4_g18_staged.py")
        self.assertEqual(c["out_dir"], "g18_screen")
        self.assertIn("--stage", c["args"])
        self.assertEqual(c["args"][c["args"].index("--stage") + 1], "screen")
        self.assertTrue(any("g18_staged_preregistration_v2.json" in a for a in c["args"]))
        self.assertIn("g18_staged_preregistration_v2.json", p["prereg_path"])
        pin_idx = c["args"].index("--expected-prereg-sha256")
        self.assertEqual(c["args"][pin_idx + 1], W.EXPECTED_PREREG_V2_SHA256)
        self.assertFalse(any("run_a4_e2_bench.py" == c["script"] or "run_a4_latency_bench.py" == c["script"] for c in p["commands"]))


class FakeEngine:
    def __init__(self, *a, **kw):
        self.model_name = a[0] if a else kw.get("model_name", "fake")
        self.gpu_name = "CPU"
        self.cuda = False
        self.capability = None
        self.compute_dtype = "fake32"
        self.transformers_version = "fake"
        self.torch = types.SimpleNamespace(__version__="0.0")
        self.load_seconds = 0.0
        self.use_prefix_cache = bool(kw.get("use_prefix_cache", False))
        self.prefix_cache = {}
        self.mode = kw.get("mode", "pass")

    def generate_request(self, scenario, fmt, cap, mode, seed, **kw):
        key = kw.get("request_key", "")
        if self.mode == "smoke_timeout" and key.startswith("smoke|"):
            return {"request_key": key, "scenario_id": scenario["id"], "format": fmt, "cap": cap,
                    "mode": mode, "seed": seed, "error": "timeout>8.0s", "timeout": True,
                    "failure": True, "strict_success": False, "events": [], "raw": "",
                    "full_generation_ms": 8001.0, "user_question_present": bool(scenario.get("user_question")),
                    "quality": {}}
        if self.mode == "smoke_soft_fail" and key.startswith("smoke|"):
            return {"request_key": key, "scenario_id": scenario["id"], "format": fmt, "cap": cap,
                    "mode": mode, "seed": seed, "error": None, "timeout": False,
                    "failure": True, "strict_success": False, "strict_parse_valid": False,
                    "events": [], "raw": "", "full_generation_ms": 12.0,
                    "user_question_present": bool(scenario.get("user_question")), "quality": {}}
        if self.mode == "raise_gate" and not key.startswith("smoke|"):
            raise RuntimeError("boom")
        if self.mode == "single_b_violation" and not key.startswith("smoke|"):
            events = [{"speaker": "A", "text": "足場が崩れた、まずい！", "meaningful": True, "complete": True},
                      {"speaker": "B", "text": "下が危ない、戻ろう。", "meaningful": True, "complete": True}]
            raw = "A|足場が崩れた、まずい！\nB|下が危ない、戻ろう。"
        elif mode == "single":
            events = [{"speaker": "A", "text": "足場が崩れた、まずい！", "meaningful": True, "complete": True},
                      {"speaker": "A", "text": "急いで戻ろう。", "meaningful": True, "complete": True}]
            raw = "A|足場が崩れた、まずい！\nA|急いで戻ろう。"
        else:
            events = [{"speaker": "A", "text": "足場が崩れた、まずい！", "meaningful": True, "complete": True},
                      {"speaker": "B", "text": "下が危ない、戻ろう。", "meaningful": True, "complete": True}]
            raw = "A|足場が崩れた、まずい！\nB|下が危ない、戻ろう。"
        full = 3500.0 if self.mode == "slow" else 1800.0
        rec = {
            "request_key": key, "scenario_id": scenario["id"], "format": fmt, "cap": cap,
            "mode": mode, "seed": seed, "first_meaningful_ms": 500.0, "full_generation_ms": full,
            "strict_success": True, "strict_parse_valid": True, "failure": False, "timeout": False,
            "truncated": False,
            "raw": raw,
            "events": events,
            "meaningful_count": 2, "complete_count": 2, "all_events_meaningful": True,
            "user_question_present": bool(scenario.get("user_question")),
            "user_question": scenario.get("user_question"),
            "gap_within_target_rate": 1.0, "display_gaps_actual_ms": [300.0],
            "full_display_start_ms": full + 200.0,
            "prefill_ms": 100.0, "decode_compute_ms": 1000.0, "decode_ms": 1100.0, "parse_ms": 1.0,
            "preprocess_ms": 5.0, "ttft_ms": 150.0, "tokens_out": 30, "decode_tok_per_sec": 25.0,
            "quality": {"repetition_flag": False, "screen_grounded_heuristic": True,
                        "user_reply_heuristic": True, "mean_chars": 12.0},
        }
        ev = kw.get("event")
        if isinstance(ev, dict):
            t_ms = float(ev.get("time_ms") or 600.0)
            rec.update({
                "event": ev, "event_type": ev.get("type"), "event_time_ms": t_ms,
                "event_fired": True, "event_ack_ms": round(t_ms + 40.0, 2),
                "event_not_triggered": False, "interrupt_processing_ms": 40.0,
                "cancelled": True, "cancel_mode": ev.get("cancel_mode") or "immediate",
                "stale_discard_rate": 0.0, "wasted_tokens_after_event": 0,
            })
        return rec


def make_runner_args(out_dir, **kw):
    base = dict(
        model="", load_4bit=False, allow_cpu=True, resume=False, overwrite=True,
        max_wall_seconds=0.0, max_requests=0, no_auto_fallback=False,
        include_fallback_models=False, provisional=False,
    )
    base.update(kw)
    return types.SimpleNamespace(**base)


class TestStagedRunnerWithFakeEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prereg = G.load_prereg()
        cls.prereg_path = G.DEFAULT_PREREG

    def test_runner_without_gpu_runs_screen_and_marks_not_evidence(self):
        import run_a4_g18_staged as R
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "attempt"
            args = make_runner_args(out, model=self.prereg["models"]["primary"]["id"], max_requests=4)
            with mock.patch("run_a4_latency_bench.HFStreamEngine", FakeEngine):
                res = R.run_screen_attempt(self.prereg["models"]["primary"]["id"], out, args, self.prereg, self.prereg_path)
            self.assertEqual(res["verdict"], "FAIL_BUDGET_STOP")
            self.assertFalse(res["research_evidence"])
            rows = R.read_jsonl(out / "results.jsonl")
            self.assertEqual(len([r for r in rows if r["phase"] == "smoke"]), 2)
            self.assertEqual(len([r for r in rows if r["phase"] == "gate"]), 2)
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertFalse(summary["meta"]["research_evidence"])
            self.assertEqual(summary["meta"]["preregistration_sha256"], R.sha256_file(self.prereg_path))
            self.assertTrue((out / "blind_review.json").exists())
            self.assertTrue((out / "blind_key.json").exists())

    def test_runner_early_stop_and_smoke_abort(self):
        import run_a4_g18_staged as R
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "slow"
            args = make_runner_args(out, model=self.prereg["models"]["primary"]["id"])
            with mock.patch("run_a4_latency_bench.HFStreamEngine", lambda *a, **kw: FakeEngine(*a, mode="slow", **kw)):
                res = R.run_screen_attempt(self.prereg["models"]["primary"]["id"], out, args, self.prereg, self.prereg_path)
            self.assertEqual(res["verdict"], "FAIL_EARLY_STOP")
            rows = R.read_jsonl(out / "results.jsonl")
            self.assertEqual(len([r for r in rows if r["phase"] == "gate"]), 16)
            out2 = Path(td) / "smoke_fail"
            args2 = make_runner_args(out2, model=self.prereg["models"]["primary"]["id"])
            with mock.patch("run_a4_latency_bench.HFStreamEngine", lambda *a, **kw: FakeEngine(*a, mode="smoke_timeout", **kw)):
                res2 = R.run_screen_attempt(self.prereg["models"]["primary"]["id"], out2, args2, self.prereg, self.prereg_path)
            self.assertEqual(res2["verdict"], "SMOKE_FAILED")
            rows2 = R.read_jsonl(out2 / "results.jsonl")
            self.assertEqual(len([r for r in rows2 if r["phase"] == "gate"]), 0)
            self.assertTrue(R.G.fallback_triggered(json.loads((out2 / "summary.json").read_text(encoding="utf-8"))["evaluation"], self.prereg))

    def test_fallback_wall_cap_uses_fallback_budget(self):
        import run_a4_g18_staged as R
        fb = self.prereg["fallback"]["models"][0]
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "fb"
            args = make_runner_args(out, model=fb, max_requests=2)
            with mock.patch("run_a4_latency_bench.HFStreamEngine", FakeEngine):
                R.run_screen_attempt(fb, out, args, self.prereg, self.prereg_path)
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["meta"]["wall_cap_seconds"], float(self.prereg["fallback"]["hard_caps"]["max_wall_seconds"]))

    def test_runner_resume_respects_previous_screen_early_stop(self):
        import run_a4_g18_staged as R
        model = self.prereg["models"]["primary"]["id"]
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "slow"
            args = make_runner_args(out, model=model, overwrite=True)
            with mock.patch("run_a4_latency_bench.HFStreamEngine", lambda *a, **kw: FakeEngine(*a, mode="slow", **kw)):
                res1 = R.run_screen_attempt(model, out, args, self.prereg, self.prereg_path)
            self.assertEqual(res1["verdict"], "FAIL_EARLY_STOP")
            rows1 = R.read_jsonl(out / "results.jsonl")
            self.assertEqual(len([r for r in rows1 if r["phase"] == "gate"]), 16)
            args2 = make_runner_args(out, model=model, overwrite=False, resume=True)
            with mock.patch("run_a4_latency_bench.HFStreamEngine", FakeEngine):
                res2 = R.run_screen_attempt(model, out, args2, self.prereg, self.prereg_path)
            rows2 = R.read_jsonl(out / "results.jsonl")
            self.assertEqual(len([r for r in rows2 if r["phase"] == "gate"]), 16)
            self.assertEqual(res2["verdict"], "FAIL_EARLY_STOP")
            summary2 = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary2["meta"]["new_requests"], 0)
            self.assertEqual(summary2["meta"]["early_stop"]["reason"], "full_generation_p95_gt_3000ms")

    def test_runner_smoke_failure_without_error_signal_aborts_gates(self):
        import run_a4_g18_staged as R
        model = self.prereg["models"]["primary"]["id"]
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "soft_fail"
            args = make_runner_args(out, model=model, overwrite=True)
            with mock.patch("run_a4_latency_bench.HFStreamEngine", lambda *a, **kw: FakeEngine(*a, mode="smoke_soft_fail", **kw)):
                res = R.run_screen_attempt(model, out, args, self.prereg, self.prereg_path)
            self.assertEqual(res["verdict"], "SMOKE_FAILED")
            rows = R.read_jsonl(out / "results.jsonl")
            self.assertEqual(len([r for r in rows if r["phase"] == "gate"]), 0)
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertTrue(R.G.fallback_triggered(summary["evaluation"], self.prereg))

    def test_runner_unhandled_error_keeps_elapsed_latency(self):
        import run_a4_g18_staged as R
        model = self.prereg["models"]["primary"]["id"]
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "raise"
            args = make_runner_args(out, model=model, overwrite=True)
            with mock.patch("run_a4_latency_bench.HFStreamEngine", lambda *a, **kw: FakeEngine(*a, mode="raise_gate", **kw)):
                res = R.run_screen_attempt(model, out, args, self.prereg, self.prereg_path)
            self.assertEqual(res["verdict"], "FAIL_EARLY_STOP")
            gate_rows = [r for r in R.read_jsonl(out / "results.jsonl") if r["phase"] == "gate"]
            self.assertEqual(len(gate_rows), 16)
            for r in gate_rows:
                self.assertIsInstance(r.get("full_generation_ms"), (int, float))
                self.assertTrue(r["failure"])
                self.assertIn("unhandled:RuntimeError:boom", r["error"])

    def test_runner_rejects_single_mode_speaker_b_even_if_engine_claims_success(self):
        import run_a4_g18_staged as R
        model = self.prereg["models"]["primary"]["id"]
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "single_b"
            args = make_runner_args(out, model=model, overwrite=True)
            with mock.patch("run_a4_latency_bench.HFStreamEngine", lambda *a, **kw: FakeEngine(*a, mode="single_b_violation", **kw)):
                res = R.run_screen_attempt(model, out, args, self.prereg, self.prereg_path)
            self.assertEqual(res["verdict"], "FAIL_EARLY_STOP")
            gate_rows = [r for r in R.read_jsonl(out / "results.jsonl") if r["phase"] == "gate"]
            self.assertEqual(len(gate_rows), 16)
            single_rows = [r for r in gate_rows if r["mode"] == "single"]
            self.assertEqual(len(single_rows), 8)
            for r in single_rows:
                self.assertTrue(r["failure"])
                self.assertFalse(r["strict_success"])
                self.assertTrue(r["single_mode_speaker_violation"])
                self.assertIn("single_mode_speaker_violation", r["failure_reasons"])
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["evaluation"]["metrics"]["single_mode_speaker_violation_count"], 8)

    def test_runner_resume_respects_previous_expand_cap_early_stop(self):
        import run_a4_g18_staged as R
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "expand"
            args = make_runner_args(out, overwrite=True)
            with mock.patch("run_a4_latency_bench.HFStreamEngine", lambda *a, **kw: FakeEngine(*a, mode="slow", **kw)):
                res1 = R.run_expand("m", out, args, self.prereg, self.prereg_path)
            self.assertEqual(res1["verdict"], "FAIL")
            self.assertEqual(len(R.read_jsonl(out / "results.jsonl")), 30)
            args2 = make_runner_args(out, overwrite=False, resume=True)
            with mock.patch("run_a4_latency_bench.HFStreamEngine", FakeEngine):
                res2 = R.run_expand("m", out, args2, self.prereg, self.prereg_path)
            self.assertEqual(len(R.read_jsonl(out / "results.jsonl")), 30)
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertTrue(summary["evaluation"]["early_stop"]["stop_higher_caps"])
            self.assertEqual(summary["evaluation"]["early_stop"]["cap"], 24)
            self.assertEqual(summary["meta"]["new_requests"], 0)
            self.assertEqual(res2["verdict"], "FAIL")

    def test_runner_e2_normalizes_methods_and_passes_with_fake_engine(self):
        import run_a4_g18_staged as R
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "e2"
            args = make_runner_args(out, overwrite=True)
            with mock.patch("run_a4_latency_bench.HFStreamEngine", FakeEngine):
                res = R.run_e2("m", "ndjson", out, args, self.prereg, self.prereg_path)
            self.assertEqual(res["verdict"], "PASS")
            self.assertEqual(res["winner_method"], "G")
            rows = R.read_jsonl(out / "results.jsonl")
            self.assertEqual(len(rows), 56)
            self.assertEqual({r["e2_method"] for r in rows}, set("ABCDEFG"))
            self.assertTrue(any(r.get("e2_method_label") == "G_variable_prefetch" for r in rows))
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(set(summary["evaluation"]["by_method"]), set("ABCDEFG"))
            packet = json.loads((out / "blind_review.json").read_text(encoding="utf-8"))
            self.assertEqual(len(packet["items"]), 8)
            self.assertFalse(res["research_evidence"])

    def test_runner_e2_rejects_single_mode_speaker_b_defense_in_depth(self):
        import run_a4_g18_staged as R
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "e2_single_b"
            args = make_runner_args(out, overwrite=True)
            with mock.patch("run_a4_latency_bench.HFStreamEngine", lambda *a, **kw: FakeEngine(*a, mode="single_b_violation", **kw)):
                res = R.run_e2("m", "ndjson", out, args, self.prereg, self.prereg_path)
            self.assertEqual(res["verdict"], "FAIL")
            rows = R.read_jsonl(out / "results.jsonl")
            single_rows = [r for r in rows if r["mode"] == "single"]
            self.assertEqual(len(single_rows), 28)
            for r in single_rows:
                self.assertTrue(r["single_mode_speaker_violation"])
                self.assertFalse(r["method_success"])
                self.assertTrue(r["method_failure"])
                self.assertTrue(r["failure"])
                self.assertIn("single_mode_speaker_violation", r["failure_reasons"])
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            for m, stats in summary["evaluation"]["by_method"].items():
                self.assertAlmostEqual(stats["method_success_rate"], 0.5, msg=m)


if __name__ == "__main__":
    unittest.main(verbosity=2)

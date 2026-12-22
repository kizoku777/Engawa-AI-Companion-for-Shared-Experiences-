#!/usr/bin/env python3
"""CPU-only tests for A4-G18-DEADLINE-HYBRID-001 (no model, no GPU)."""
from __future__ import annotations

import hashlib
import json
import random
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_g18_deadline_hybrid as H
import a4_latency_core as C
import g18_staged as G


class TestDeadlineHybridLocalComposer(unittest.TestCase):
    def test_local_composer_all_scenarios_formats_heuristics(self):
        for sc in C.SCENARIOS:
            for mode in ("single", "duo"):
                scm = C.scenario_for_mode(sc, mode)
                evs = H.compose_events_v2(scm, mode)
                self.assertEqual(len(evs), 3)
                self.assertTrue(all(e["meaningful"] and e["complete"] for e in evs), (sc["id"], mode, evs))
                self.assertTrue(all(len(e["text"]) <= 25 for e in evs), (sc["id"], mode))
                if mode == "single":
                    self.assertTrue(all(e["speaker"] == "A" for e in evs))
                for fmt in C.FORMAT_KEYS:
                    raw = H.serialize_events(evs, fmt)
                    p = C.make_parser(fmt, mode)
                    p.feed(raw)
                    res = p.finalize(hit_cap=False, early_stop=False)
                    self.assertTrue(res["strict_success"], (sc["id"], mode, fmt, res))
                    self.assertGreaterEqual(res["meaningful_count"], 2)
                    q = C.quality_heuristics(res, scm)
                    self.assertFalse(q["repetition_flag"], (sc["id"], mode, fmt, q))
                    self.assertTrue(q["screen_grounded_heuristic"], (sc["id"], mode, fmt, q))
                    if scm.get("user_question"):
                        self.assertTrue(q["user_reply_heuristic"], (sc["id"], mode, fmt, q))
                        self.assertFalse(q["user_question_echo"], (sc["id"], mode, fmt, q))

    def test_generic_fallback_for_unknown_event(self):
        sc = {
            "id": "custom_999", "mode": "duo", "persona_a": "a", "persona_b": "b",
            "world": "test", "screen": {"event": "UNKNOWN_EVENT", "description": "何かが起きた", "tension": 5},
            "history": [], "user_question": "どうしたの？",
        }
        evs = H.compose_events_v2(sc, "duo")
        self.assertEqual(len(evs), 3)
        res = {"events": evs}
        q = C.quality_heuristics(res, sc)
        self.assertFalse(q["repetition_flag"])
        self.assertTrue(q["screen_grounded_heuristic"])
        self.assertTrue(q["user_reply_heuristic"])

    def test_local_request_timing_pacing_and_boundary(self):
        sc = C.SCENARIOS[0]
        row = H.run_local_request(sc, "custom", "duo", 48, 20261222, repeat=0)
        self.assertTrue(row["strict_success"])
        self.assertFalse(row["failure"])
        self.assertFalse(row["research_evidence"])
        self.assertLess(row["full_generation_ms"], 100.0)
        self.assertLess(row["first_meaningful_ms"], 100.0)
        self.assertEqual(row["tokens_out"], 0)
        self.assertEqual(row["decode_compute_ms"], 0.0)
        self.assertEqual(row["gap_within_target_rate"], 1.0)
        self.assertTrue(all(150 <= g <= 600 for g in row["display_gaps_actual_ms"]))

    def test_frozen_screen_gate_passes_heuristics_but_not_achieved(self):
        prereg = G.load_prereg()
        ok, sha = G.verify_prereg_sha256(G.DEFAULT_PREREG)
        self.assertTrue(ok)
        rows = H.frozen_screen_gate_rows()
        self.assertEqual(len(rows), 32)
        self.assertTrue(all(not r["research_evidence"] for r in rows))
        ev = G.evaluate_screen(rows, prereg, research_evidence=False)
        self.assertEqual(ev["verdict"], "PASS", ev.get("gates"))
        self.assertTrue(ev["all_gates_pass"])
        self.assertEqual(ev["metrics"]["failure_rate"], 0.0)
        self.assertEqual(ev["metrics"]["screen_grounded_rate"], 1.0)
        self.assertFalse(ev["research_evidence"])
        final = G.final_achieved(ev, None, {"verdict": "PENDING"}, {"verdict": "PENDING"}, research_evidence=False)
        self.assertFalse(final["achieved_claim"])
        self.assertFalse(final["achieved"])
        self.assertIn("not_real_owned_gpu_research_evidence", final["reasons"])
        self.assertIn("human_blind_review_not_pass", final["reasons"])


class TestDeadlineHybridController(unittest.TestCase):
    def test_fast_profile_uses_llm_only_and_meets_deadlines(self):
        sc = C.SCENARIOS[0]
        row = H.run_hybrid_request(sc, "custom", "duo", H.build_trace_profile("fast_gpu_like", sc, "duo"))
        self.assertEqual(row["used_mode"], "llm_only")
        self.assertEqual(row["llm_events_used"], 3)
        self.assertEqual(row["local_events_used"], 0)
        self.assertFalse(row["fallback_triggered"])
        self.assertLessEqual(row["first_meaningful_ms"], 1000.0)
        self.assertLessEqual(row["full_generation_ms"], 3000.0)
        self.assertLessEqual(row["full_generation_ms"], 1050.0 + row["parse_ms"] + 0.01)
        self.assertEqual(row["hard_deadline_violations"], [])
        self.assertEqual(row["design_deadline_violations"], [])
        self.assertFalse(row["failure"])
        self.assertTrue(all(150 <= g <= 600 for g in row["display_gaps_actual_ms"]))

    def test_slow_cpu_like_profile_falls_back_at_first_deadline(self):
        sc = C.SCENARIOS[1]
        row = H.run_hybrid_request(sc, "ndjson", "single", H.build_trace_profile("slow_cpu_like", sc, "single"))
        self.assertEqual(row["used_mode"], "local_only")
        self.assertEqual(row["llm_events_used"], 0)
        self.assertEqual(row["local_events_used"], 3)
        self.assertTrue(row["fallback_triggered"])
        self.assertGreaterEqual(row["first_meaningful_ms"], 950.0)
        self.assertLessEqual(row["first_meaningful_ms"], 1000.0)
        self.assertLessEqual(row["full_generation_ms"], 1000.0)
        self.assertEqual(row["failure_reasons"], [])
        self.assertEqual(row["llm_events_discarded_pending"], 3)

    def test_borderline_profile_mixes_and_keeps_gap(self):
        sc = C.SCENARIOS[2]
        row = H.run_hybrid_request(sc, "custom", "duo", H.build_trace_profile("borderline_gpu_like", sc, "duo"))
        self.assertEqual(row["used_mode"], "hybrid")
        self.assertEqual(row["llm_events_used"], 1)
        self.assertEqual(row["local_events_used"], 2)
        self.assertTrue(row["fallback_triggered"])
        self.assertLessEqual(row["first_meaningful_ms"], 1000.0)
        self.assertLessEqual(row["full_generation_ms"], 2100.0)
        self.assertTrue(all(150 <= g <= 600 for g in row["display_gaps_actual_ms"]), row["display_gaps_actual_ms"])
        self.assertFalse(row["failure"])
        reasons = [e.get("reason") for e in row["ignored_llm_events"]]
        self.assertEqual(reasons, ["duplicate"])

    def test_stream_ended_empty_falls_back_within_200ms(self):
        sc = C.SCENARIOS[3]
        row = H.run_hybrid_request(sc, "json_min", "single", H.build_trace_profile("stream_ended_empty", sc, "single"))
        self.assertEqual(row["used_mode"], "local_only")
        self.assertLessEqual(row["full_generation_ms"], 200.0)
        self.assertLessEqual(row["first_meaningful_ms"], 200.0)
        self.assertFalse(row["failure"])

    def test_invalid_echo_and_filler_rejected_then_valid_used(self):
        for sc in (C.SCENARIOS[1], C.SCENARIOS[0]):  # one with user question, one without
            row = H.run_hybrid_request(sc, "custom", "duo", H.build_trace_profile("invalid_first_then_valid", sc, "duo"))
            self.assertEqual(row["used_mode"], "llm_only", sc["id"])
            self.assertEqual(row["llm_events_used"], 3)
            self.assertEqual(row["llm_events_ignored_invalid"], 1)
            self.assertEqual(len(row["ignored_llm_events"]), 1)
            reasons = [e["reason"] for e in row["ignored_llm_events"]]
            if sc.get("user_question"):
                self.assertIn("user_question_echo", reasons)
            else:
                self.assertIn("filler_or_not_meaningful", reasons)
            self.assertGreaterEqual(row["first_meaningful_ms"], 700.0)
            self.assertLessEqual(row["first_meaningful_ms"], 1000.0)
            self.assertFalse(row["failure"])

    def test_interrupt_cancels_pending_and_under_100ms(self):
        sc = C.SCENARIOS[1]
        row = H.run_hybrid_request(sc, "ndjson", "duo", H.build_trace_profile("interrupt_at_600", sc, "duo"))
        self.assertEqual(row["used_mode"], "hybrid")
        self.assertEqual(row["llm_events_used"], 1)
        self.assertEqual(row["local_events_used"], 2)
        self.assertIsNotNone(row["interrupt_processing_ms"])
        self.assertLessEqual(row["interrupt_processing_ms"], 100.0)
        self.assertTrue(row["interrupt_cancelled_pending"])
        self.assertGreaterEqual(row["llm_events_discarded_pending"], 1)
        self.assertLessEqual(row["full_generation_ms"], 650.0)
        self.assertFalse(row["failure"])
        self.assertTrue(all(150 <= g <= 600 for g in row["display_gaps_actual_ms"]))

    def test_interrupt_before_first_deadline_uses_local(self):
        sc = C.SCENARIOS[2]
        trace = {
            "profile": "late_stream_interrupt",
            "llm_events": [{"arrival_ms": 2000.0, "speaker": "A", "text": H.compose_events_v2(sc, "duo")[0]["text"]}],
            "llm_done_ms": 2100.0,
            "interrupt_ms": 500.0,
        }
        row = H.run_hybrid_request(sc, "custom", "duo", trace)
        self.assertEqual(row["used_mode"], "local_only")
        self.assertEqual(row["llm_events_used"], 0)
        self.assertTrue(row["interrupt_cancelled_pending"])
        self.assertLessEqual(row["full_generation_ms"], 550.0)
        self.assertLessEqual(row["interrupt_processing_ms"], 100.0)
        self.assertFalse(row["failure"])

    def test_duplicate_and_disallowed_speaker_rejected(self):
        sc = C.SCENARIOS[2]
        local = H.compose_events_v2(sc, "single")
        other = H.compose_events_v2(C.SCENARIOS[4], "single")[1]["text"]
        trace = {
            "profile": "dedupe_speaker",
            "llm_events": [
                {"arrival_ms": 300.0, "speaker": "A", "text": local[0]["text"]},
                {"arrival_ms": 400.0, "speaker": "A", "text": local[0]["text"]},
                {"arrival_ms": 500.0, "speaker": "B", "text": other},
                {"arrival_ms": 600.0, "speaker": "A", "text": local[1]["text"]},
            ],
            "llm_done_ms": 700.0,
            "interrupt_ms": None,
        }
        row = H.run_hybrid_request(sc, "ndjson", "single", trace)
        reasons = [e["reason"] for e in row["ignored_llm_events"]]
        self.assertIn("duplicate", reasons)
        self.assertIn("disallowed_speaker", reasons)
        self.assertEqual(row["used_mode"], "hybrid")
        self.assertEqual(row["llm_events_used"], 2)
        self.assertEqual(row["local_events_used"], 1)
        self.assertFalse(row["failure"])

    def test_controller_hard_bounds_randomized_traces(self):
        rng = random.Random(20261223)
        profiles = H.TRACE_PROFILES
        for i in range(180):
            sc = C.SCENARIOS[i % len(C.SCENARIOS)]
            mode = "single" if i % 2 else "duo"
            fmt = C.FORMAT_KEYS[i % 3]
            profile = profiles[i % len(profiles)]
            trace = H.build_trace_profile(profile, sc, mode)
            if i >= len(profiles):
                # randomized valid arrival stream, sometimes with echo/filler/late events
                local = H.compose_events_v2(sc, mode)
                events = []
                t = rng.choice([80, 150, 300, 500, 800, 940, 960, 1100])
                for j in range(rng.randint(1, 4)):
                    idx = rng.randrange(len(local))
                    events.append({
                        "arrival_ms": float(t),
                        "speaker": local[idx]["speaker"],
                        "text": local[idx]["text"],
                    })
                    t += rng.choice([50, 120, 250, 450, 620, 900])
                trace = {
                    "profile": "random_controller_test",
                    "llm_events": events,
                    "llm_done_ms": t + rng.choice([0, 20, 100]) if rng.random() < 0.8 else None,
                    "interrupt_ms": rng.choice([None, None, 200.0, 600.0, 900.0, 1400.0]),
                }
            row = H.run_hybrid_request(sc, fmt, mode, trace, repeat=i)
            self.assertEqual(row["hard_deadline_violations"], [], (i, trace, row["first_meaningful_ms"], row["full_generation_ms"], row["display_gaps_actual_ms"]))
            self.assertLessEqual(row["first_meaningful_ms"], 1000.0)
            self.assertLessEqual(row["full_generation_ms"], 3000.0)
            self.assertTrue(all(150 <= g <= 600 for g in row["display_gaps_actual_ms"]), (i, row["display_gaps_actual_ms"]))
            self.assertTrue(row["strict_success"], (i, row["failure_reasons"]))
            self.assertFalse(row["failure"], (i, trace, row["failure_reasons"]))
            if row["interrupt_processing_ms"] is not None:
                self.assertLessEqual(row["interrupt_processing_ms"], 100.0)


class TestDeadlineHybridArtifacts(unittest.TestCase):
    def test_operating_envelope_is_controller_only(self):
        env = H.build_operating_envelope(C.SCENARIOS[:1])
        self.assertEqual(len(env["grid"]), 35)
        self.assertIn("NOT GPU/model research evidence", env["note"])
        self.assertTrue(all(g["hard_deadline_violations"] == 0 for g in env["grid"]))

    def test_prereg_and_results_boundaries(self):
        self.assertTrue(H.DEFAULT_PREREG.is_file())
        prereg = json.loads(H.DEFAULT_PREREG.read_text(encoding="utf-8"))
        self.assertEqual(prereg["experiment_id"], H.EXPERIMENT_ID)
        self.assertFalse(prereg["evidence_rules"]["research_evidence"])
        self.assertFalse(prereg["evidence_rules"]["achievedClaim"])
        res_path = H.RESULTS / "g18_deadline_hybrid_results.json"
        if res_path.exists():
            res = json.loads(res_path.read_text(encoding="utf-8"))
            actual_sha = hashlib.sha256(H.DEFAULT_PREREG.read_bytes()).hexdigest()
            self.assertEqual(res["preregistration_sha256"], actual_sha)
            self.assertFalse(res["research_evidence"])
            self.assertFalse(res["achievedClaim"])
            self.assertFalse(res["gpuUsed"])
            self.assertEqual(res["gpuSession"], "none")
            self.assertEqual(res["paid_api_usd"], 0.0)
            self.assertEqual(res["local_composer"]["frozen_screen_gate_check"]["verdict"], "PASS")
            self.assertFalse(res["local_composer"]["frozen_screen_gate_check"]["research_evidence"])
            self.assertTrue(all(p["passed"] for p in res["predictions"]), res["predictions"])
            self.assertFalse(res["final_achieved"]["achieved_claim"])


if __name__ == "__main__":
    unittest.main()

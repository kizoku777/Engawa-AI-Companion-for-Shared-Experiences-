#!/usr/bin/env python3
"""Unit/integration tests for A4-RT replay, streaming runtime, and gate evaluator (CPU only)."""
from __future__ import annotations
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_prefetch_controller as C  # noqa: E402
import a4_rt_replay as R  # noqa: E402
import a4_rt_stream as S  # noqa: E402
import a4_rt_gate as G  # noqa: E402


class FakeEngine:
    def __init__(self):
        self.world_revision = 0
        self.undisplayed = []
        self.applied = 0
        self.removed = 0

    def build_prompt(self, n):
        return f"p n={n}"

    def apply_generated(self, events, gen_id=None):
        self.applied += 1
        self.undisplayed.extend(events)
        return events

    def display_next(self, now_ms):
        return self.undisplayed.pop(0) if self.undisplayed else None

    def add_user_message(self, text):
        self.world_revision += 1

    def ingest_screen_event(self, event, time_ms=None):
        self.world_revision += 1
        return {"event_changed": True}

    def replan_after_screen_change(self, delta, replan_model=None, reason=""):
        n = len(self.undisplayed)
        self.undisplayed.clear()
        self.removed += n
        return {"action": "REGENERATE_NOW" if delta.get("user_interrupt") else "PARTIAL_DISCARD",
                "discarded": n, "kept": 0}


class ControllerSchedulerTests(unittest.TestCase):
    def test_virtual_scheduler_prefetch_and_completion(self):
        sched = R.VirtualScheduler(0)
        eng = FakeEngine()
        c = C.PrefetchController(eng, lambda p, n: [{"text": "new"}], n_events=3, async_mode=True,
                                 scheduler=sched, latency_fn=lambda p, n: 500.0, cancel_inflight=False)
        self.assertTrue(c.prefetch_blocking(force=True))
        self.assertTrue(c.inflight)
        sched.run_until(400); self.assertEqual(eng.applied, 0)
        sched.run_until(500); self.assertFalse(c.inflight)
        self.assertEqual(eng.applied, 1)
        self.assertEqual(c.stats["generation_calls"], 1)

    def test_immediate_cancel_prevents_stale_apply_and_allows_fresh(self):
        sched = R.VirtualScheduler(0)
        eng = FakeEngine()
        outputs = iter([[{"text": "stale"}], [{"text": "fresh"}]])
        c = C.PrefetchController(eng, lambda p, n: next(outputs), n_events=3, async_mode=True,
                                 scheduler=sched, latency_fn=lambda p, n: 1000.0, cancel_inflight=True)
        c.prefetch_blocking(force=True)
        sched.run_until(100)
        c.on_user_message("hello", 100)
        self.assertFalse(c.inflight)
        self.assertEqual(c.stats["cancelled_batches"], 1)
        self.assertEqual(c.stats["cancel_acks"], 1)
        self.assertEqual(c.stats["cancel_ack_latencies_ms"], [0.0])
        # fresh generation starts immediately and completes independently of stale callback
        self.assertTrue(c.prefetch_blocking())
        sched.run_until(1100)
        self.assertEqual(eng.applied, 1)
        self.assertEqual(eng.undisplayed[0]["text"], "fresh")
        self.assertEqual(c.stats["stale_discarded_batches"], 0)
        self.assertEqual(sched.cancelled_count, 1)

    def test_controller_no_cancel_waits_for_stale_completion(self):
        sched = R.VirtualScheduler(0)
        eng = FakeEngine()
        c = C.PrefetchController(eng, lambda p, n: [{"text": "x"}], n_events=3, async_mode=True,
                                 scheduler=sched, latency_fn=lambda p, n: 1000.0, cancel_inflight=False)
        c.prefetch_blocking(force=True)
        sched.run_until(100)
        c.on_user_message("hello", 100)
        self.assertTrue(c.inflight)
        self.assertFalse(c.prefetch_blocking())
        sched.run_until(1000)
        self.assertFalse(c.inflight)
        self.assertEqual(c.stats["stale_discarded_batches"], 1)
        self.assertEqual(eng.applied, 0)


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.prov = R.check_provenance()
        cls.script = R.build_trace_script(cls.rows)
        cls.runs = R.run_all(cls.rows, scale=1.0)

    def test_provenance_counts_and_sha(self):
        self.assertEqual(self.prov["observed_counts"], R.EXPECTED)
        self.assertEqual(len(self.prov["trace_sha256"]), 64)
        self.assertEqual(self.prov["mismatches"], {})
        self.assertTrue(self.prov["read_only"])

    def test_replay_determinism_and_stale_behaviour(self):
        runs2 = R.run_all(self.rows, scale=1.0)
        self.assertEqual(R.canonical_hash(self.runs), R.canonical_hash(runs2))
        for pol in ("A4_E2_PREFETCH", "A4_RT_IMMEDIATE_CANCEL_REPLAN"):
            self.assertEqual(self.runs[pol]["stale_displayed_total"], 0, pol)
            self.assertEqual(self.runs[pol]["stale_burst_count"], 0, pol)
            self.assertEqual(self.runs[pol]["stale_lines_before_reply"]["max"], 0, pol)
        self.assertGreater(self.runs["A3_BLOCKING"]["stale_displayed_total"], 0)
        self.assertGreaterEqual(self.runs["A3_BLOCKING"]["stale_lines_before_reply"]["max"], 1)

    def test_replay_pacing_and_cancel_latency(self):
        for pol, m in self.runs.items():
            self.assertEqual(m["display_gap_ms"]["non_stall_out_band"], 0, pol)
        cancel = self.runs["A4_RT_IMMEDIATE_CANCEL_REPLAN"]
        a3 = self.runs["A3_BLOCKING"]
        self.assertLess(cancel["explicit_user_reply"]["mean_ms"], a3["explicit_user_reply"]["mean_ms"])
        self.assertEqual(cancel["fresh_generation_start_latency"]["mean_ms"], 0.0)
        self.assertLess(cancel["fresh_generation_start_latency"]["mean_ms"],
                        self.runs["A4_E2_PREFETCH"]["fresh_generation_start_latency"]["mean_ms"])
        self.assertEqual(cancel["controller_stats"]["cancelled_batches"], cancel["controller_stats"]["cancel_acks"])

    def test_replay_sensitivity_scales(self):
        for scale in (0.75, 1.25):
            runs = R.run_all(self.rows, scale=scale)
            for pol in ("A4_E2_PREFETCH", "A4_RT_IMMEDIATE_CANCEL_REPLAN"):
                self.assertEqual(runs[pol]["stale_displayed_total"], 0)
            self.assertLess(runs["A4_RT_IMMEDIATE_CANCEL_REPLAN"]["explicit_user_reply"]["mean_ms"],
                            runs["A3_BLOCKING"]["explicit_user_reply"]["mean_ms"])


class StreamParserTests(unittest.TestCase):
    def test_emits_only_complete_validated_events(self):
        raw = S.make_chunk_trace("normal", seed=0)["raw"]
        em = S.IncrementalEventEmitter()
        emitted = []
        # feed first event only partially -> nothing emitted
        idx = raw.index("},") + 1
        emitted += em.feed_text(raw[:idx - 1], 100)
        self.assertEqual(emitted, [])
        emitted += em.feed_text(raw[idx - 1:idx], 110)
        self.assertEqual(len(emitted), 1)
        self.assertEqual(emitted[0]["text"], S.BASE_EVENTS[0]["text"])
        emitted += em.feed_text(raw[idx:], 200)
        emitted += em.finish(300)
        self.assertEqual(len(emitted), 4)
        self.assertFalse(em.failed)

    def test_malformed_and_truncated_fail_closed(self):
        probes = S.parser_probes()
        self.assertEqual(probes["malformed_first_object"]["emitted"], 0)
        self.assertTrue(probes["malformed_first_object"]["failed"])
        self.assertEqual(probes["truncated_mid_first_object"]["emitted"], 0)
        self.assertTrue(probes["truncated_mid_first_object"]["failed"])
        self.assertEqual(probes["truncated_mid_second_object"]["emitted"], 1)
        self.assertTrue(probes["truncated_mid_second_object"]["failed"])
        self.assertEqual(probes["truncated_mid_second_object"]["emitted_texts"], [S.BASE_EVENTS[0]["text"]])
        self.assertEqual(probes["cancelled_partial"]["emitted_after_cancel"], 0)
        self.assertTrue(probes["cancelled_partial"]["cancelled"])

    def test_cancel_clears_partial_buffer_and_no_stale_emit(self):
        em = S.IncrementalEventEmitter()
        trace = S.make_chunk_trace("normal", seed=0)
        for ch in trace["chunks"][:4]:
            em.feed_text(ch["text"], ch["t_ms"])
        self.assertGreater(len(em.buf), 0)
        em.cancel()
        self.assertEqual(em.feed_text(trace["raw"], 999), [])
        self.assertEqual(em.finish(1000), [])
        self.assertGreater(em.partial_buffer_discarded, 0)


class StreamScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = {}
        for scen in S.SCENARIOS:
            cls.res[scen] = {pol: S.StreamRunner(pol, scen, seed=0, scale=1.0).run() for pol in S.POLICIES}

    def test_streaming_ttft_lower_than_blocking_all_scenarios(self):
        for scen in S.SCENARIOS:
            b = self.res[scen]["BLOCKING_BATCH"]["ttft_first_gen_ms"]
            s = self.res[scen]["STREAMING_PREFETCH"]["ttft_first_gen_ms"]
            self.assertLess(s, b, scen)
            self.assertLess(self.res[scen]["STREAMING_PREFETCH"]["time_to_first_displayed_line_ms"],
                            self.res[scen]["BLOCKING_BATCH"]["time_to_first_displayed_line_ms"], scen)

    def test_streaming_display_decoupled_from_generation(self):
        m = self.res["normal"]["STREAMING_PREFETCH"]
        gen_end = m["ttft_by_generation"][0]["ttft_ms"]
        # first event emitted/displayed long before modeled generation end (38s)
        self.assertLess(m["time_to_first_displayed_line_ms"], 38000)
        self.assertEqual(m["emitted_events_total"], m["displayed_total"])
        self.assertGreaterEqual(m["emitted_events_total"], 4)

    def test_zero_stale_a4_policies_and_pacing_band(self):
        for scen in S.SCENARIOS:
            for pol in ("NONSTREAM_PREFETCH", "STREAMING_PREFETCH"):
                m = self.res[scen][pol]
                self.assertEqual(m["stale_displayed_total"], 0, (scen, pol))
                self.assertEqual(m["stale_burst_count"], 0, (scen, pol))
                self.assertEqual(m["display_gap_ms"]["non_stall_out_band"], 0, (scen, pol))
        self.assertGreater(self.res["user_interrupt"]["BLOCKING_BATCH"]["stale_displayed_total"], 0)
        self.assertGreater(self.res["screen_change"]["BLOCKING_BATCH"]["stale_displayed_total"], 0)
        for pol, m in self.res["burst"].items():
            gd = m["display_gap_ms"]
            if gd["non_stall_n"]:
                self.assertGreaterEqual(gd["non_stall_mean"], 250.0, pol)

    def test_user_interrupt_reply_latency_and_stale_discard(self):
        m = self.res["user_interrupt"]
        self.assertLess(m["STREAMING_PREFETCH"]["user_reply_delay_ms"],
                        m["BLOCKING_BATCH"]["user_reply_delay_ms"])
        self.assertLess(m["STREAMING_PREFETCH"]["user_reply_delay_ms"],
                        m["NONSTREAM_PREFETCH"]["user_reply_delay_ms"])
        self.assertEqual(m["STREAMING_PREFETCH"]["stale_cancelled_streams"], 1)
        self.assertEqual(m["STREAMING_PREFETCH"]["user_reply_delay_ms"], 3500.0)
        self.assertGreater(m["STREAMING_PREFETCH"]["partial_buffers_discarded_chars"], 0)
        self.assertEqual(m["STREAMING_PREFETCH"]["cancel_ack"]["ack_mean_ms"], 0.0)

    def test_screen_change_discards_partial_and_queue(self):
        m = self.res["screen_change"]
        s = m["STREAMING_PREFETCH"]
        self.assertEqual(s["stale_displayed_total"], 0)
        self.assertEqual(s["stale_cancelled_streams"], 1)
        self.assertGreater(s["partial_buffers_discarded_chars"], 0)
        self.assertEqual(s["screen_change_ack_display_latency_ms"], 3500.0)
        self.assertLess(s["screen_change_ack_display_latency_ms"],
                        m["NONSTREAM_PREFETCH"]["screen_change_ack_display_latency_ms"])
        self.assertLess(s["screen_change_ack_display_latency_ms"],
                        m["BLOCKING_BATCH"]["screen_change_ack_display_latency_ms"])

    def test_seed_determinism_displayed_metrics(self):
        for scen in ("user_interrupt", "screen_change", "burst"):
            for pol in S.POLICIES:
                a = S.StreamRunner(pol, scen, seed=0, scale=1.0).run()
                b = S.StreamRunner(pol, scen, seed=2, scale=1.0).run()
                a2 = {k: v for k, v in a.items() if k not in ("seed", "partial_buffers_discarded_chars")}
                b2 = {k: v for k, v in b.items() if k not in ("seed", "partial_buffers_discarded_chars")}
                self.assertEqual(S.canonical_hash(a2), S.canonical_hash(b2), (scen, pol))

    def test_scale_sensitivity_streaming_ttft(self):
        for scale in (0.75, 1.25):
            for scen in S.SCENARIOS:
                b = S.StreamRunner("BLOCKING_BATCH", scen, 0, scale).run()["ttft_first_gen_ms"]
                s = S.StreamRunner("STREAMING_PREFETCH", scen, 0, scale).run()["ttft_first_gen_ms"]
                self.assertLess(s, b, (scale, scen))


class GateEvaluatorTests(unittest.TestCase):
    def test_gate_evaluation_reads_results(self):
        res = G.evaluate()
        self.assertIn("G1_ZERO_STALE_LINES", res["gates"])
        self.assertTrue(res["gates"]["G1_ZERO_STALE_LINES"]["passed"])
        self.assertTrue(res["gates"]["G4_DISPLAY_PACING_BAND"]["passed"])
        self.assertTrue(res["gates"]["G5_DETERMINISM"]["passed"])
        # preregistered replay ordering E2 < A3 fails under conservative screen invalidation
        self.assertFalse(res["gates"]["G3_LATENCY_IMPROVEMENT"]["subgates"]["replay_user_reply_latency_cancel_lt_E2_lt_A3"]["passed"])
        self.assertFalse(res["real_model_validation"]["executed"])
        self.assertFalse(res["goal_status_recommendation"]["achievedClaim"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

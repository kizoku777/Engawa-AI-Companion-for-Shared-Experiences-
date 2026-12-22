#!/usr/bin/env python3
"""Unit tests for A4-G3-CPU-REAL-001 pure parser/gate logic (no model, no GPU, no network)."""
import importlib.util
import json
import statistics
import time
import unittest
from pathlib import Path

MOD_PATH = Path(__file__).resolve().parent / "a4_g3_cpu_real.py"
spec = importlib.util.spec_from_file_location("a4_g3_cpu_real", MOD_PATH)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class TestIncrementalParser(unittest.TestCase):
    def test_valid_complete_stream_two_events(self):
        p = m.IncrementalJsonEventParser()
        text = '{"events":[{"speaker":"A","kind":"observation","text":"宝箱だ"},{"speaker":"B","kind":"tsukkomi","text":"本当？"}]}'
        evs = []
        for i in range(0, len(text), 7):
            evs += p.feed_text(text[i:i + 7])
        evs += p.finish()
        self.assertEqual(len(evs), 2)
        self.assertFalse(p.failed)
        self.assertEqual(p.strict_valid, 2)

    def test_fail_closed_on_truncated_second_object(self):
        p = m.IncrementalJsonEventParser()
        evs = p.feed_text('{"events":[{"speaker":"A","kind":"observation","text":"ok"},{"speaker":"B","kind":')
        evs += p.finish()
        self.assertEqual(len(evs), 1)
        self.assertTrue(p.failed)
        self.assertIn("truncated", p.error)

    def test_malformed_json_emits_nothing_partial(self):
        p = m.IncrementalJsonEventParser()
        evs = p.feed_text('{"events":[{"speaker":"A","kind":"observation","text":"unterminated')
        evs += p.finish()
        self.assertEqual(evs, [])
        self.assertTrue(p.failed)

    def test_non_schema_object_not_emitted_but_parser_continues(self):
        p = m.IncrementalJsonEventParser()
        text = '{"events":[{"speaker":"A","text":"missing kind"},{"speaker":"A","kind":"observation","text":"ok"}]}'
        evs = p.feed_text(text) + p.finish()
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0]["text"], "ok")
        self.assertEqual(p.invalid_objects, 1)
        self.assertFalse(p.failed)

    def test_strict_schema_is_reported_separately(self):
        obj = {"speaker": "Engawa", "kind": "observation", "text": "hi", "reply_to": "user"}
        self.assertTrue(m.schema_valid(obj))
        self.assertFalse(m.strict_valid(obj))
        good = {"speaker": "A", "kind": "observation", "text": "hi", "reply_to": None}
        self.assertTrue(m.strict_valid(good))


class TestGateEvaluation(unittest.TestCase):
    def _summary(self, **overrides):
        base = {
            "stale_user_displayed_count": 0, "user_reply_p50_ms": 5000.0,
            "replied_user_count": 2, "unreplied_user_count": 1,
            "cancel_ack_median_ms": 50.0, "cancel_ack_max_ms": 90.0, "cancel_ack_count": 2,
            "screen_protected_inflight_count": 1, "screen_cancelled_inflight_user_reply_count": 0,
            "malformed_emitted_events": 0, "parse_failures": 0, "non_cancel_parse_failures": 0,
            "cancel_truncated": 0, "display_gaps_under_250ms": 0, "display_stalls_over_3200ms": 1,
        }
        base.update(overrides)
        return base

    def test_all_gates_pass_with_expected_ordering(self):
        per = {
            "A3_BLOCKING": self._summary(stale_user_displayed_count=4, user_reply_p50_ms=15000.0, unreplied_user_count=2),
            "A4_PREFETCH": self._summary(user_reply_p50_ms=9000.0, unreplied_user_count=1),
            "A4_STREAM_CANCEL_REPLAN": self._summary(),
        }
        ev = m.evaluate_gates(per)
        self.assertTrue(ev["all_controller_gates_passed"], json.dumps(ev, ensure_ascii=False))

    def test_stale_user_and_slow_reply_fail(self):
        per = {
            "A3_BLOCKING": self._summary(stale_user_displayed_count=4, user_reply_p50_ms=15000.0, unreplied_user_count=2),
            "A4_PREFETCH": self._summary(user_reply_p50_ms=9000.0, unreplied_user_count=1),
            "A4_STREAM_CANCEL_REPLAN": self._summary(stale_user_displayed_count=1, user_reply_p50_ms=16000.0),
        }
        ev = m.evaluate_gates(per)
        self.assertFalse(ev["gates"]["G1_zero_stale_user"]["passed"])
        self.assertFalse(ev["gates"]["G2_user_reply_latency"]["passed"])

    def test_cancel_ack_above_1s_and_unsafe_screen_cancel_fail(self):
        per = {
            "A3_BLOCKING": self._summary(stale_user_displayed_count=4, user_reply_p50_ms=15000.0, unreplied_user_count=2),
            "A4_PREFETCH": self._summary(user_reply_p50_ms=9000.0, unreplied_user_count=1),
            "A4_STREAM_CANCEL_REPLAN": self._summary(
                cancel_ack_median_ms=1500.0, screen_cancelled_inflight_user_reply_count=1,
                screen_protected_inflight_count=0, display_gaps_under_250ms=1),
        }
        ev = m.evaluate_gates(per)
        self.assertFalse(ev["gates"]["G3_real_cancel_ack"]["passed"])
        self.assertFalse(ev["gates"]["G4_user_reply_protection"]["passed"])
        self.assertFalse(ev["gates"]["G6_display_pacing"]["passed"])


class TestHarnessRegressions(unittest.TestCase):
    def test_p95_p99_never_below_median_or_min(self):
        samples = [[100.0, 200.0], [10.0, 20.0, 30.0], [5.0], [1.0, 2.0, 3.0, 4.0],
                   [float(i) for i in range(1, 25)]]
        for xs in samples:
            p50 = m.percentile_nearest_rank(xs, 50)
            p95 = m.percentile_nearest_rank(xs, 95)
            p99 = m.percentile_nearest_rank(xs, 99)
            self.assertGreaterEqual(p95, statistics.median(xs), xs)
            self.assertGreaterEqual(p99, p95, xs)
            self.assertGreaterEqual(p95, p50, xs)
            self.assertGreaterEqual(p50, min(xs), xs)
        # Old int(0.95 * (n - 1)) indexing returned 100 here (p95 < median 150).
        self.assertEqual(m.percentile_nearest_rank([100.0, 200.0], 95), 200.0)
        self.assertEqual(m.percentile_nearest_rank([100.0, 200.0], 99), 200.0)

    def _gate_summary(self, **overrides):
        base = {
            "stale_user_displayed_count": 0, "user_reply_p50_ms": 5000.0,
            "replied_user_count": 2, "unreplied_user_count": 1,
            "cancel_ack_median_ms": 50.0, "cancel_ack_max_ms": 90.0, "cancel_ack_count": 2,
            "screen_protected_inflight_count": 1, "screen_cancelled_inflight_user_reply_count": 0,
            "malformed_emitted_events": 0, "malformed_displayed_events": 0,
            "parse_failures": 0, "non_cancel_parse_failures": 0,
            "cancel_truncated": 0, "display_gaps_under_250ms": 0, "display_stalls_over_3200ms": 1,
        }
        base.update(overrides)
        return base

    def test_gate_g5_fails_on_malformed_emitted_or_displayed_event(self):
        for field in ("malformed_emitted_events", "malformed_displayed_events"):
            per = {
                "A3_BLOCKING": self._gate_summary(stale_user_displayed_count=4, user_reply_p50_ms=15000.0,
                                                   unreplied_user_count=2),
                "A4_PREFETCH": self._gate_summary(user_reply_p50_ms=9000.0, unreplied_user_count=1),
                "A4_STREAM_CANCEL_REPLAN": self._gate_summary(**{field: 1}),
            }
            ev = m.evaluate_gates(per)
            self.assertFalse(ev["gates"]["G5_fail_closed_parse"]["passed"], field)
            self.assertFalse(ev["all_controller_gates_passed"], field)

    def test_forced_malformed_emitted_event_is_counted_and_fail_closed(self):
        run = m.PolicyRun("A4_PREFETCH", model=None)
        job = m.Job(job_id=1, policy="A4_PREFETCH", purpose="user_reply", prompt_kind="user",
                    screen_text="s", user_text="u", user_epoch=1, screen_epoch=0, trigger_event_index=0)
        run.jobs[1] = job
        run.out_q.put(("event", 1, {"speaker": "A", "kind": "observation"}, 0.0, False))
        run._process_queue(0.0)
        self.assertEqual(run.malformed_emitted_events, 1)
        self.assertEqual(len(run.display_queue), 0)
        summary = run.summarize()
        self.assertEqual(summary["malformed_emitted_events"], 1)

    def test_forced_malformed_displayed_event_is_counted_and_not_displayed(self):
        run = m.PolicyRun("A4_PREFETCH", model=None)
        job = m.Job(job_id=1, policy="A4_PREFETCH", purpose="user_reply", prompt_kind="user",
                    screen_text="s", user_text="u", user_epoch=1, screen_epoch=0, trigger_event_index=0)
        job.start_t = 0.0
        run.jobs[1] = job
        run.display_queue.append({
            "job_id": 1, "purpose": "user_reply", "prompt_kind": "user",
            "speaker": "A", "kind": "observation", "text": "", "reply_to": "user",
            "strict_valid": False, "user_epoch": 1, "screen_epoch": 0,
            "screen_exempt": False, "emitted_t": 0.0, "emitted_rel": 0.0, "enqueued_t": 0.0,
        })
        run._display_tick(1.0)
        self.assertEqual(run.malformed_displayed_events, 1)
        self.assertEqual(len(run.displayed), 0)
        self.assertEqual(run.summarize()["malformed_displayed_events"], 1)

    def test_pending_user_reply_not_overwritten_by_screen_commentary(self):
        for policy in ("A4_PREFETCH", "A4_STREAM_CANCEL_REPLAN"):
            with self.subTest(policy=policy):
                run = m.PolicyRun(policy, model=None)
                run.t0 = 0.0
                active = m.Job(job_id=1, policy=policy, purpose="screen_commentary",
                               prompt_kind="screen", screen_text="old", user_text=None,
                               user_epoch=0, screen_epoch=1, trigger_event_index=0)
                run.jobs[1] = active
                run.active = active
                run.next_job_id = 2
                # User arrives while a generation is active -> pending user_reply.
                run.on_event("user", "viewer question", 1, 1.0)
                pending = run.desired
                self.assertIsNotNone(pending)
                self.assertEqual(pending.purpose, "user_reply")
                self.assertEqual(pending.user_epoch, 1)
                if policy == "A4_STREAM_CANCEL_REPLAN":
                    self.assertTrue(active.cancel_requested)
                    self.assertEqual(active.cancel_reason, "user_interrupt")
                # Screen revision arrives before active finishes/acks cancel.
                run.on_event("screen", "screen revision", 2, 1.05)
                self.assertIsNotNone(run.desired)
                self.assertEqual(run.desired.job_id, pending.job_id)
                self.assertEqual(run.desired.purpose, "user_reply")
                self.assertEqual(run.desired.user_epoch, 1)
                self.assertEqual(run.pending_user_overwrite_blocked_count, 1)


if __name__ == "__main__":
    unittest.main()

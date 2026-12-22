#!/usr/bin/env python3
"""Unit tests for A4-G3-PAIRED-REPLAY-001 deterministic paired replay (no model/GPU/API)."""
import importlib.util
import statistics
import unittest
from pathlib import Path

MOD_PATH = Path(__file__).resolve().parent / "a4_g3_paired_replay.py"
spec = importlib.util.spec_from_file_location("a4_g3_paired_replay", MOD_PATH)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class TestScenarioGeneration(unittest.TestCase):
    def test_deterministic_and_covers_counts(self):
        a = m.generate_scenario(1)
        b = m.generate_scenario(1)
        c = m.generate_scenario(2)
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertEqual(sum(1 for e in a["events"] if e["kind"] == "screen"), 12)
        self.assertEqual(sum(1 for e in a["events"] if e["kind"] == "user"), 5)
        times = [e["t_ms"] for e in a["events"]]
        self.assertEqual(times, sorted(times))
        self.assertEqual(len(set(times)), len(times))
        # Screen events placed 20-80 ms after user messages for cancel-ack coverage.
        for i, ev in enumerate(a["events"]):
            if ev["kind"] == "user" and i + 1 < len(a["events"]):
                nxt = a["events"][i + 1]
                if "cancel-ack" in nxt["text"]:
                    delta = nxt["t_ms"] - ev["t_ms"]
                    self.assertGreaterEqual(delta, 20)
                    self.assertLessEqual(delta, 80)

    def test_percentile_monotone(self):
        vals = [100.0, 200.0]
        self.assertEqual(m.percentile_nearest_rank(vals, 95), 200.0)
        self.assertEqual(m.percentile_nearest_rank(vals, 99), 200.0)
        for n in range(1, 30):
            xs = [float(i) for i in range(1, n + 1)]
            p50 = m.percentile_nearest_rank(xs, 50)
            p95 = m.percentile_nearest_rank(xs, 95)
            p99 = m.percentile_nearest_rank(xs, 99)
            self.assertGreaterEqual(p95, statistics.median(xs))
            self.assertGreaterEqual(p99, p95)
            self.assertGreaterEqual(p50, min(xs))


class TestPolicyReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenario = m.generate_scenario(1)
        cls.metrics = {}
        for policy in m.POLICIES:
            rows = m.SimRun(policy, cls.scenario).run()
            cls.metrics[policy] = (rows, m.compute_seed_metrics(1, policy, rows))

    def test_streaming_filters_stale_and_keeps_pending_user(self):
        rows, met = self.metrics["A4_STREAM_CANCEL_REPLAN"]
        self.assertEqual(met["stale_user_displayed_count"], 0)
        self.assertEqual(met["stale_screen_displayed_count"], 0)
        self.assertEqual(met["pending_user_overwrite_count"], 0)
        self.assertEqual(met["orphaned_user_reply_count"], 0)
        self.assertGreaterEqual(met["replied_user_count"], 1)
        self.assertGreaterEqual(met["cancel_ack_count"], 1)
        self.assertEqual(met["screen_cancelled_inflight_user_reply_count"], 0)
        self.assertGreater(met["strict_schema_rate"], 0)

    def test_blocking_displays_stale_lines_and_is_slower(self):
        rows, a3 = self.metrics["A3_BLOCKING"]
        _, st = self.metrics["A4_STREAM_CANCEL_REPLAN"]
        self.assertGreater(a3["stale_user_displayed_count"], 0)
        self.assertIsNotNone(a3["user_reply_p50_ms"])
        self.assertIsNotNone(st["user_reply_p50_ms"])
        self.assertGreaterEqual(st["user_reply_p50_ms"], 0)
        # Stream first-event release should beat blocking's full-generation display.
        self.assertLess(st["user_reply_p50_ms"], a3["user_reply_p50_ms"])

    def test_pending_user_overwrite_blocked_is_observable(self):
        total_blocked = 0
        for seed in range(1, 9):
            sc = m.generate_scenario(seed)
            for policy in ("A4_PREFETCH", "A4_STREAM_CANCEL_REPLAN"):
                rows = m.SimRun(policy, sc).run()
                met = m.compute_seed_metrics(seed, policy, rows)
                self.assertEqual(met["pending_user_overwrite_count"], 0)
                self.assertEqual(met["orphaned_user_reply_count"], 0)
                total_blocked += met["pending_user_overwrite_blocked_count"]
        self.assertGreater(total_blocked, 0)


if __name__ == "__main__":
    unittest.main()

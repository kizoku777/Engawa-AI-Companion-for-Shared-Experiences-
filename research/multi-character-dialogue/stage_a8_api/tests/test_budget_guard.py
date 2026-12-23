#!/usr/bin/env python3
"""Mock tests for Stage A8-API hard budget guard. No network / no paid API calls."""
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import budget_guard as BG


class BudgetGuardTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = Path(self.td.name)
        self.ledger = self.dir / "API_BUDGET_LEDGER.json"
        self.stop = self.dir / "EMERGENCY_STOP"
        self.guard = BG.BudgetGuard(self.ledger, emergency_stop_path=self.stop)

    def tearDown(self):
        self.td.cleanup()

    def test_worst_case_formula_and_absolute_caps(self):
        self.assertEqual(self.guard.cap_jpy, 10.0)
        self.assertEqual(self.guard.usable_jpy, 8.5)
        self.assertEqual(self.guard.fx_guard, 170.0)
        wc = BG.worst_case_cost_usd(1000, 220, self.guard.pricing)
        # max(2*1000, .8*3000)+512 = 2912 input tokens at peak miss $0.3/M + 220 output at $1.2/M
        self.assertEqual(wc["input_tokens_upper"], 2912)
        expected = (2912 * 0.3 + 220 * 1.2) / 1e6
        self.assertAlmostEqual(wc["cost_usd"], expected, places=12)
        self.assertAlmostEqual(wc["cost_jpy_guard"], expected * 170.0, places=9)
        # next-call worst case must never cross absolute cap 10 JPY (reservation guard is stricter: 8.5)
        self.assertLess(wc["cost_jpy_guard"], 1.0)

    def test_input_and_token_limits(self):
        with self.assertRaises(BG.InputLimitError):
            self.guard.reserve("r_too_long", BG.MAX_PROMPT_CHARS + 1, max_tokens=100)
        with self.assertRaises(BG.InputLimitError):
            self.guard.reserve("r_tokens", 100, max_tokens=BG.MAX_TOKENS_HARD_CAP + 1)
        with self.assertRaises(BG.InputLimitError):
            self.guard.reserve("r_model", 100, max_tokens=100, model="deepseek-v4-pro")
        self.assertEqual(self.guard.snapshot()["calls_reserved"], 0)

    def test_reserve_settle_actual_usage_and_ledger(self):
        r = self.guard.reserve("req1", 800, max_tokens=200, purpose="unit")
        self.assertEqual(r["status"], "reserved")
        self.assertGreater(r["reserved_jpy_guard"], 0)
        usage = {"input_tokens": 900, "cache_hit_input_tokens": 600, "cache_miss_input_tokens": 300,
                 "completion_tokens": 90, "reasoning_tokens": 0, "visible_output_tokens": 90}
        entry = self.guard.settle("req1", normalized_usage=usage, peak=False, status="ok")
        self.assertEqual(entry["charge_source"], "actual_usage")
        expected = (600 * 0.003 + 300 * 0.15 + 90 * 0.6) / 1e6
        self.assertAlmostEqual(entry["charged_usd"], expected, places=12)
        self.assertLess(entry["charged_usd"], r["reserved_usd"])
        s = self.guard.snapshot()
        self.assertEqual(s["calls_reserved"], 1)
        self.assertEqual(s["calls_settled"], 1)
        self.assertEqual(s["open_reserved_jpy_guard"], 0.0)
        self.assertAlmostEqual(s["committed_usd"], expected, places=10)
        # persistent ledger written on disk
        d = json.loads(self.ledger.read_text(encoding="utf-8"))
        self.assertEqual(d["cap_jpy_absolute"], 10.0)
        self.assertEqual(len(d["requests"]), 1)

    def test_reasoning_tokens_not_double_counted_and_charged_as_output(self):
        usage = {"input_tokens": 1000, "cache_hit_input_tokens": 0, "cache_miss_input_tokens": 1000,
                 "completion_tokens": 120, "reasoning_tokens": 100, "visible_output_tokens": 20}
        c = BG.actual_cost_usd(usage, self.guard.pricing, peak=False)
        self.assertEqual(c["charged_output_tokens"], 120)  # not 220
        expected = (1000 * 0.15 + 120 * 0.6) / 1e6
        self.assertAlmostEqual(c["cost_usd"], expected, places=12)

    def test_timeout_and_error_charge_full_reservation(self):
        r1 = self.guard.reserve("req_timeout", 1000, max_tokens=200)
        e1 = self.guard.settle("req_timeout", normalized_usage=None, timed_out=True, error="timeout", status="timeout")
        self.assertEqual(e1["charge_source"], "reserved_worst_case_conservative")
        self.assertAlmostEqual(e1["charged_usd"], r1["reserved_usd"], places=12)
        # retry is a separate call and separately charged
        r2 = self.guard.reserve("req_timeout_retry", 1000, max_tokens=200)
        e2 = self.guard.settle("req_timeout_retry", normalized_usage={"input_tokens": 1000, "cache_hit_input_tokens": 0,
                                                                      "cache_miss_input_tokens": 1000,
                                                                      "completion_tokens": 100, "reasoning_tokens": 0}, peak=True)
        self.assertEqual(e2["charge_source"], "actual_usage")
        s = self.guard.snapshot()
        self.assertEqual(s["calls_settled"], 2)
        self.assertGreater(s["committed_usd"], e1["charged_usd"])

    def test_missing_usage_on_error_charges_reserved(self):
        r = self.guard.reserve("req_err", 500, max_tokens=100)
        e = self.guard.settle("req_err", normalized_usage={}, error="api_error", status="api_error")
        self.assertEqual(e["charge_source"], "reserved_worst_case_conservative")
        self.assertAlmostEqual(e["charged_usd"], r["reserved_usd"], places=12)

    def test_next_call_blocked_before_cap_and_auto_stop(self):
        # small usable cap for deterministic exhaustion; timeouts charge full reservation
        g = BG.BudgetGuard(self.dir / "small.json", usable_jpy=0.50, emergency_stop_path=self.stop)
        wc = BG.worst_case_cost_usd(500, 100, g.pricing)["cost_jpy_guard"]
        count = 0
        while True:
            try:
                g.reserve(f"r{count}", 500, max_tokens=100)
                g.settle(f"r{count}", normalized_usage=None, timed_out=True, error="timeout", status="timeout")
                count += 1
            except BG.BudgetLimitExceeded as e:
                self.assertIn("exceed_usable_cap", str(e))
                break
        self.assertGreaterEqual(count, 1)
        self.assertEqual(count, int(0.50 // wc))
        s = g.snapshot()
        self.assertTrue(s["auto_stopped"])
        self.assertLessEqual(s["committed_jpy_guard"], 0.50 + 1e-12)
        self.assertLessEqual(s["committed_jpy_guard"], 10.0)
        with self.assertRaises(BG.BudgetLimitExceeded):
            g.reserve("after_stop", 100, max_tokens=100)

    def test_concurrent_reservations_never_exceed_cap(self):
        g = BG.BudgetGuard(self.dir / "conc.json", usable_jpy=0.30, emergency_stop_path=self.stop)
        # each reservation ~0.105 JPY? compute
        per = BG.worst_case_cost_usd(1000, 200, g.pricing)["cost_jpy_guard"]
        expected_max_open = int(0.30 // per)
        results = []
        lock = threading.Lock()

        def worker(i):
            try:
                g.reserve(f"c{i}", 1000, max_tokens=200)
                with lock:
                    results.append(("ok", i))
            except BG.BudgetLimitExceeded:
                with lock:
                    results.append(("blocked", i))

        ts = [threading.Thread(target=worker, args=(i,)) for i in range(12)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        ok = [x for x in results if x[0] == "ok"]
        self.assertLessEqual(len(ok), expected_max_open)
        self.assertGreaterEqual(len(ok), 1)
        s = g.snapshot()
        self.assertLessEqual(s["open_reserved_jpy_guard"], 0.30 + 1e-9)
        self.assertLessEqual(s["committed_jpy_guard"] + s["open_reserved_jpy_guard"], 0.30 + 1e-9)
        self.assertLessEqual(s["committed_jpy_guard"] + s["open_reserved_jpy_guard"], g.cap_jpy)

    def test_restart_continuity_preserves_spend_and_open_reservations(self):
        r = self.guard.reserve("persist1", 500, max_tokens=100)
        self.guard.settle("persist1", normalized_usage={"input_tokens": 500, "cache_hit_input_tokens": 0,
                                                       "cache_miss_input_tokens": 500, "completion_tokens": 50,
                                                       "reasoning_tokens": 0}, peak=False)
        g2 = BG.BudgetGuard(self.ledger, emergency_stop_path=self.stop)
        s2 = g2.snapshot()
        self.assertEqual(s2["calls_settled"], 1)
        self.assertGreater(s2["committed_usd"], 0)
        # open reservation persists across restart and remains counted
        r2 = g2.reserve("persist2_open", 500, max_tokens=100)
        g3 = BG.BudgetGuard(self.ledger, emergency_stop_path=self.stop)
        s3 = g3.snapshot()
        self.assertEqual(s3["calls_reserved"], 2)
        self.assertAlmostEqual(s3["open_reserved_jpy_guard"], r2["reserved_jpy_guard"], places=8)
        self.assertAlmostEqual(s3["committed_usd"], s2["committed_usd"], places=10)
        # settling after restart works
        e = g3.settle("persist2_open", normalized_usage={"input_tokens": 500, "cache_hit_input_tokens": 0,
                                                         "cache_miss_input_tokens": 500, "completion_tokens": 50,
                                                         "reasoning_tokens": 0}, peak=True)
        self.assertEqual(e["status"], "ok")

    def test_emergency_stop_file_blocks_without_call(self):
        self.stop.write_text("stop", encoding="utf-8")
        with self.assertRaises(BG.EmergencyStop):
            self.guard.reserve("blocked", 100, max_tokens=100)
        self.assertEqual(self.guard.snapshot()["calls_reserved"], 0)

    def test_cancel_unsent_reservation_releases_budget(self):
        r = self.guard.reserve("unsent", 500, max_tokens=100)
        self.guard.cancel_reservation("unsent")
        s = self.guard.snapshot()
        self.assertEqual(s["open_reserved_jpy_guard"], 0.0)
        self.assertEqual(s["calls_reserved"], 1)
        self.assertEqual(s["calls_settled"], 0)
        # can reserve again
        self.guard.reserve("next", 500, max_tokens=100)

    def test_peak_hours(self):
        import datetime
        self.assertTrue(BG.is_peak_utc(datetime.datetime(2026, 12, 23, 2, 0, tzinfo=datetime.timezone.utc)))
        self.assertFalse(BG.is_peak_utc(datetime.datetime(2026, 12, 23, 4, 30, tzinfo=datetime.timezone.utc)))
        self.assertFalse(BG.is_peak_utc(datetime.datetime(2026, 12, 26, 2, 0, tzinfo=datetime.timezone.utc)))  # Saturday


if __name__ == "__main__":
    unittest.main(verbosity=2)

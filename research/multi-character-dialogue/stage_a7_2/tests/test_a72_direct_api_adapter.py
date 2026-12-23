#!/usr/bin/env python3
"""Tests for Stage A7.2 direct-API candidate adapter (mock transport only; 0 network/paid calls)."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import direct_api_adapter as D


def fake_sse(chunks, usage=None):
    lines = []
    for c in chunks:
        lines.append("data: " + json.dumps({"choices": [{"delta": {"content": c}, "finish_reason": None}]}, ensure_ascii=False))
    if usage is not None:
        lines.append("data: " + json.dumps({"choices": [], "usage": usage}))
    lines.append("data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}]}))
    lines.append("data: [DONE]")
    return lines


class TestDirectApiAdapter(unittest.TestCase):
    def test_official_price_formula(self):
        p = D.load_pricing()
        u = {"input_tokens": 1_000_000, "cache_hit_input_tokens": 0, "cache_miss_input_tokens": 1_000_000, "output_tokens": 1_000_000}
        self.assertAlmostEqual(D.compute_cost_usd(u, p, peak=False), 0.75, places=9)
        self.assertAlmostEqual(D.compute_cost_usd(u, p, peak=True), 1.50, places=9)
        u2 = {"input_tokens": 1_000_000, "cache_hit_input_tokens": 500_000, "cache_miss_input_tokens": 500_000, "output_tokens": 1_000_000}
        self.assertAlmostEqual(D.compute_cost_usd(u2, p, peak=False), 0.0015 + 0.075 + 0.6, places=9)

    def test_budget_guard_jpy_call_cap_and_kill_switch(self):
        with tempfile.TemporaryDirectory() as td:
            kill = Path(td) / "STOP"
            g = D.BudgetGuard(max_calls=2, jpy_allocated=10.0, kill_switch_path=str(kill), ledger_path=str(Path(td) / "ledger.jsonl"))
            self.assertAlmostEqual(g.max_usd, 10.0 / 150.0, places=9)
            g.check_before_call()
            g.record({"input_tokens": 1000, "output_tokens": 100}, peak=False)
            self.assertEqual(g.calls, 1)
            self.assertGreater(g.usd_spent_estimate, 0)
            self.assertTrue((Path(td) / "ledger.jsonl").exists())
            g.record({"input_tokens": 1000, "output_tokens": 100}, peak=False)
            with self.assertRaises(D.BudgetExceeded):
                g.check_before_call()
            g2 = D.BudgetGuard(max_calls=10, jpy_allocated=10.0, kill_switch_path=str(kill))
            kill.write_text("stop", encoding="utf-8")
            with self.assertRaises(D.BudgetExceeded):
                g2.check_before_call()

    def test_dry_run_blocks_without_call(self):
        g = D.BudgetGuard(max_calls=1, jpy_allocated=10.0)
        ad = D.DeepSeekDirectAdapter(g, dry_run=True, transport=lambda *a: fake_sse(["A|やあ"]))
        with self.assertRaises(D.PaidApiDisabled):
            ad.stream_chat("prompt")
        self.assertEqual(g.calls, 0)

    def test_streaming_parse_first_utterance_and_usage(self):
        usage = {"prompt_tokens": 1200, "prompt_cache_hit_tokens": 800, "prompt_cache_miss_tokens": 400,
                 "completion_tokens": 30, "completion_tokens_details": {"reasoning_tokens": 10}}
        chunks = ["A|やあ\n", "B|どう", "も\n", "END\n"]
        g = D.BudgetGuard(max_calls=5, jpy_allocated=10.0)
        ad = D.DeepSeekDirectAdapter(g, dry_run=False, api_key="test-key", transport=lambda payload, headers, timeout, t0: fake_sse(chunks, usage))
        res = ad.stream_chat("prompt", fmt="stream_end")
        self.assertEqual(res.status, "ok")
        self.assertEqual([(x["speaker"], x["text"]) for x in res.utterance_lines], [("A", "やあ"), ("B", "どうも")])
        self.assertIsNotNone(res.ttft_ms)
        self.assertIsNotNone(res.first_complete_utterance_ms)
        self.assertLessEqual(res.first_complete_utterance_ms, res.full_ms)
        self.assertEqual(res.usage["cache_hit_input_tokens"], 800)
        self.assertEqual(res.usage["output_tokens"], 20)
        self.assertEqual(res.usage["reasoning_tokens"], 10)
        self.assertEqual(g.calls, 1)
        self.assertGreater(g.usd_spent_estimate, 0)

    def test_streaming_does_not_emit_partial_utterance(self):
        inc = D.IncrementalLineParser(fmt="pipe", mode="duo")
        self.assertEqual(inc.feed("A|や"), [])
        self.assertEqual(inc.lines, [])
        got = inc.feed("あ\nB|どう")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["text"], "やあ")
        self.assertEqual(inc.feed("も\n"), [{"speaker": "B", "text": "どうも"}])

    def test_incremental_single_rejects_b_speaker(self):
        inc = D.IncrementalLineParser(fmt="pipe", mode="single")
        inc.feed("B|だめ\n")
        self.assertEqual(inc.lines, [])
        self.assertIn("invalid_speaker", inc.error)

    def test_ndjson_and_quote_incremental(self):
        inc = D.IncrementalLineParser(fmt="ndjson", mode="duo")
        out = inc.feed('{"s":"A","t":"やあ"}\n{"s":"B"')
        self.assertEqual(len(out), 1)
        out2 = inc.feed(',"t":"どうも"}\n')
        self.assertEqual(len(out2), 1)
        self.assertEqual(out2[0]["speaker"], "B")
        inc2 = D.IncrementalLineParser(fmt="quote", mode="duo")
        self.assertEqual(inc2.feed("A「やあ」\n"), [{"speaker": "A", "text": "やあ"}])

    def test_timeout_and_api_error_safe_return(self):
        g = D.BudgetGuard(max_calls=5, jpy_allocated=10.0)
        def timeout_transport(payload, headers, timeout, t0):
            raise TimeoutError("simulated")
        ad = D.DeepSeekDirectAdapter(g, dry_run=False, api_key="k", transport=timeout_transport)
        res = ad.stream_chat("prompt", fmt="pipe")
        self.assertEqual(res.status, "timeout")
        # R8-F2 repair: every attempt (including timeout) is reserved/recorded before transport.
        self.assertEqual(g.calls, 1)
        def err_lines():
            yield "data: " + json.dumps({"error": {"message": "rate limited"}})
        ad2 = D.DeepSeekDirectAdapter(g, dry_run=False, api_key="k", transport=lambda *a: err_lines())
        res2 = ad2.stream_chat("prompt", fmt="pipe")
        self.assertEqual(res2.status, "api_error")
        self.assertIsNotNone(res2.error)
        self.assertEqual(g.calls, 2)

    def test_budget_stop_propagates(self):
        usage = {"prompt_tokens": 1000, "completion_tokens": 100}
        g = D.BudgetGuard(max_calls=1, jpy_allocated=10.0)
        ad = D.DeepSeekDirectAdapter(g, dry_run=False, api_key="k", transport=lambda *a: fake_sse(["A|やあ\n"], usage))
        ad.stream_chat("prompt", fmt="pipe")
        with self.assertRaises(D.BudgetExceeded):
            ad.stream_chat("prompt", fmt="pipe")

    def test_peak_hours_utc(self):
        import datetime
        dt_mon_2utc = datetime.datetime(2026, 12, 21, 2, 0, tzinfo=datetime.timezone.utc)
        dt_mon_5utc = datetime.datetime(2026, 12, 21, 5, 0, tzinfo=datetime.timezone.utc)
        dt_sat_2utc = datetime.datetime(2026, 12, 19, 2, 0, tzinfo=datetime.timezone.utc)
        self.assertTrue(D.is_peak_utc(dt_mon_2utc))
        self.assertFalse(D.is_peak_utc(dt_mon_5utc))
        self.assertFalse(D.is_peak_utc(dt_sat_2utc))


if __name__ == "__main__":
    unittest.main(verbosity=2)

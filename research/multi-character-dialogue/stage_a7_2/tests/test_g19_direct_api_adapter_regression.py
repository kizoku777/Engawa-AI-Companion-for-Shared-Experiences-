#!/usr/bin/env python3
"""G19-R9 regression tests for the Stage A7.2 direct-API adapter audit findings (R8-F1..F6).

Mock transports and temporary ledgers only: 0 network calls, 0 paid API calls, 0 GPU.
"""
import inspect
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import direct_api_adapter as D
import prompts_a72 as P
import a72_core as C


def fake_sse(chunks, usage=None, finish="stop"):
    lines = []
    for c in chunks:
        lines.append("data: " + json.dumps({"choices": [{"delta": {"content": c}, "finish_reason": None}]}, ensure_ascii=False))
    if usage is not None:
        lines.append("data: " + json.dumps({"choices": [], "usage": usage}))
    if finish is not None:
        lines.append("data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": finish}]}))
    lines.append("data: [DONE]")
    return lines


def read_ledger(path):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


class TestR8F1CacheHitCost(unittest.TestCase):
    def test_explicit_zero_miss_preserved_all_hit_cost(self):
        p = D.load_pricing()
        all_hit = {"input_tokens": 1_000_000, "cache_hit_input_tokens": 1_000_000,
                   "cache_miss_input_tokens": 0, "output_tokens": 0}
        self.assertAlmostEqual(D.compute_cost_usd(all_hit, p, peak=False), 0.003, places=9)
        self.assertAlmostEqual(D.compute_cost_usd(all_hit, p, peak=True), 0.006, places=9)
        mixed = {"input_tokens": 1_000_000, "cache_hit_input_tokens": 500_000,
                 "cache_miss_input_tokens": 500_000, "output_tokens": 1_000_000}
        self.assertAlmostEqual(D.compute_cost_usd(mixed, p, peak=False), 0.0015 + 0.075 + 0.6, places=9)
        all_miss = {"input_tokens": 1_000_000, "cache_hit_input_tokens": 0,
                    "cache_miss_input_tokens": 1_000_000, "output_tokens": 1_000_000}
        self.assertAlmostEqual(D.compute_cost_usd(all_miss, p, peak=False), 0.75, places=9)
        # Missing miss key on an all-hit usage must not charge the prompt as miss.
        no_miss_key = {"input_tokens": 1_000_000, "cache_hit_input_tokens": 1_000_000, "output_tokens": 0}
        self.assertAlmostEqual(D.compute_cost_usd(no_miss_key, p, peak=False), 0.003, places=9)

    def test_normalize_usage_preserves_explicit_zero_miss(self):
        p = D.load_pricing()
        norm = D.normalize_usage({"prompt_tokens": 1_000_000, "prompt_cache_hit_tokens": 1_000_000,
                                  "prompt_cache_miss_tokens": 0, "completion_tokens": 0})
        self.assertEqual(norm["cache_hit_input_tokens"], 1_000_000)
        self.assertEqual(norm["cache_miss_input_tokens"], 0)
        self.assertAlmostEqual(D.compute_cost_usd(norm, p, peak=False), 0.003, places=9)

    def test_no_false_budget_exceeded_under_10jpy_guard(self):
        with tempfile.TemporaryDirectory() as td:
            ledger = Path(td) / "ledger.jsonl"
            g = D.BudgetGuard(max_calls=5, jpy_allocated=10.0, ledger_path=str(ledger))
            self.assertAlmostEqual(g.max_usd, 10.0 / 150.0, places=9)
            rec = g.record({"input_tokens": 1_000_000, "cache_hit_input_tokens": 1_000_000,
                            "cache_miss_input_tokens": 0, "output_tokens": 0}, peak=False)
            self.assertAlmostEqual(rec["cost_usd_estimate"], 0.003, places=9)
            self.assertLess(g.usd_spent_estimate, g.max_usd)
            self.assertEqual(g.calls, 1)

            usage = {"prompt_tokens": 1_000_000, "prompt_cache_hit_tokens": 1_000_000,
                     "prompt_cache_miss_tokens": 0, "completion_tokens": 0}
            ledger2 = Path(td) / "ledger2.jsonl"
            g2 = D.BudgetGuard(max_calls=5, jpy_allocated=10.0, ledger_path=str(ledger2))
            ad = D.DeepSeekDirectAdapter(
                g2, dry_run=False, api_key="k", ledger_path=str(ledger2),
                transport=lambda *a: fake_sse(["A|やあ\n"], usage))
            with mock.patch.object(D, "is_peak_utc", return_value=False):
                res = ad.stream_chat("prompt", fmt="pipe")
            self.assertEqual(res.status, "ok")
            self.assertAlmostEqual(g2.usd_spent_estimate, 0.003, places=9)
            entries = read_ledger(ledger2)
            ends = [e for e in entries if e["event"] == "attempt_end"]
            self.assertEqual(len(ends), 1)
            self.assertAlmostEqual(ends[0]["cost_usd_estimate"], 0.003, places=9)
            self.assertEqual(ends[0]["cache_miss_input_tokens"], 0)


class TestR8F2AttemptBudget(unittest.TestCase):
    def _run_kind(self, kind):
        usage = {"prompt_tokens": 1000, "prompt_cache_hit_tokens": 800,
                 "prompt_cache_miss_tokens": 200, "completion_tokens": 30}
        transport_calls = {"n": 0}

        def transport(payload, headers, timeout, t0):
            transport_calls["n"] += 1
            if kind == "with_usage":
                return fake_sse(["A|やあ\n"], usage)
            if kind == "finish_no_usage":
                return fake_sse(["A|やあ\n"], None)
            if kind == "empty_stream":
                return iter([])
            if kind == "api_error":
                return iter(["data: " + json.dumps({"error": {"message": "rate limited"}})])
            if kind == "timeout":
                raise TimeoutError("simulated")
            raise AssertionError(kind)

        with tempfile.TemporaryDirectory() as td:
            ledger = Path(td) / "ledger.jsonl"
            g = D.BudgetGuard(max_calls=1, jpy_allocated=10.0, ledger_path=str(ledger))
            ad = D.DeepSeekDirectAdapter(g, dry_run=False, api_key="k", transport=transport,
                                         ledger_path=str(ledger))
            statuses = []
            blocked = 0
            for _ in range(5):
                try:
                    res = ad.stream_chat("prompt", fmt="pipe")
                    statuses.append(res.status)
                except D.BudgetExceeded:
                    blocked += 1
            entries = read_ledger(ledger)
            starts = [e for e in entries if e["event"] == "attempt_start"]
            ends = [e for e in entries if e["event"] == "attempt_end"]
            return {"transport_calls": transport_calls["n"], "guard_calls": g.calls,
                    "statuses": statuses, "blocked": blocked, "starts": starts, "ends": ends}

    def test_max_calls_one_caps_and_records_every_attempt_kind(self):
        expected = {
            "with_usage": ("ok", True),
            "finish_no_usage": ("ok", False),
            "empty_stream": ("parse_error", False),
            "api_error": ("api_error", False),
            "timeout": ("timeout", False),
        }
        for kind, (exp_status, exp_has_usage) in expected.items():
            with self.subTest(kind=kind):
                out = self._run_kind(kind)
                self.assertEqual(out["transport_calls"], 1)
                self.assertEqual(out["guard_calls"], 1)
                self.assertEqual(out["statuses"], [exp_status])
                self.assertEqual(out["blocked"], 4)
                self.assertEqual(len(out["starts"]), 1)
                self.assertEqual(len(out["ends"]), 1)
                self.assertEqual(out["starts"][0]["attempt"], out["ends"][0]["attempt"])
                self.assertEqual(out["starts"][0]["outcome"], "in_flight")
                self.assertEqual(out["ends"][0]["outcome"], exp_status)
                self.assertEqual(out["ends"][0]["has_usage"], exp_has_usage)
                if not exp_has_usage:
                    self.assertEqual(out["ends"][0]["cost_usd_estimate"], 0.0)

    def test_attempt_reserved_before_transport(self):
        with tempfile.TemporaryDirectory() as td:
            ledger = Path(td) / "ledger.jsonl"
            g = D.BudgetGuard(max_calls=2, jpy_allocated=10.0, ledger_path=str(ledger))
            seen = {}

            def transport(payload, headers, timeout, t0):
                entries = read_ledger(ledger)
                seen["entries_at_transport"] = list(entries)
                seen["guard_calls"] = g.calls
                return fake_sse(["A|やあ\n"])

            ad = D.DeepSeekDirectAdapter(g, dry_run=False, api_key="k", transport=transport,
                                         ledger_path=str(ledger))
            res = ad.stream_chat("prompt", fmt="pipe")
            self.assertEqual(res.status, "ok")
            self.assertEqual(seen["guard_calls"], 1)
            self.assertEqual(len(seen["entries_at_transport"]), 1)
            self.assertEqual(seen["entries_at_transport"][0]["event"], "attempt_start")
            self.assertEqual(seen["entries_at_transport"][0]["outcome"], "in_flight")

    def test_multi_attempt_mixed_failures_are_capped_and_logged(self):
        with tempfile.TemporaryDirectory() as td:
            ledger = Path(td) / "ledger.jsonl"
            g = D.BudgetGuard(max_calls=3, jpy_allocated=10.0, ledger_path=str(ledger))
            calls = {"n": 0}

            def transport(payload, headers, timeout, t0):
                calls["n"] += 1
                if calls["n"] == 1:
                    return iter([])
                if calls["n"] == 2:
                    raise TimeoutError("simulated")
                return iter(["data: " + json.dumps({"error": {"message": "rate limited"}})])

            ad = D.DeepSeekDirectAdapter(g, dry_run=False, api_key="k", transport=transport,
                                         ledger_path=str(ledger))
            for _ in range(5):
                try:
                    ad.stream_chat("prompt", fmt="pipe")
                except D.BudgetExceeded:
                    pass
            self.assertEqual(calls["n"], 3)
            self.assertEqual(g.calls, 3)
            entries = read_ledger(ledger)
            ends = [e for e in entries if e["event"] == "attempt_end"]
            self.assertEqual([e["outcome"] for e in ends], ["parse_error", "timeout", "api_error"])
            self.assertEqual(len([e for e in entries if e["event"] == "attempt_start"]), 3)


class TestR8F3EOFFinalization(unittest.TestCase):
    def test_final_line_not_dropped_for_each_format(self):
        cases = [
            ("pipe", "A|こんにちは\nB|元気？", 2),
            ("quote", "A「やあ」\nB「元気？」", 2),
            ("ndjson", '{"s":"A","t":"やあ"}\n{"s":"B","t":"元気？"}', 2),
            ("stream_end", "A|こんにちは\nB|元気？\nEND", 2),
        ]
        for fmt, text, n in cases:
            with self.subTest(fmt=fmt):
                inc = D.IncrementalLineParser(fmt=fmt, mode="duo")
                first = inc.feed(text)
                tail = inc.finish()
                self.assertEqual(len(inc.lines), n)
                self.assertEqual(len(first) + len(tail), n)
                self.assertIsNone(inc.error)
                self.assertTrue(inc.done)
                # flush() is an idempotent alias after finish().
                self.assertEqual(inc.flush(), [])

    def test_flush_alias_finalizes_eof(self):
        inc = D.IncrementalLineParser(fmt="pipe", mode="duo")
        self.assertEqual(inc.feed("A|やあ\nB|どうも"), [{"speaker": "A", "text": "やあ"}])
        self.assertEqual(inc.flush(), [{"speaker": "B", "text": "どうも"}])
        self.assertEqual(inc.error, None)

    def test_stream_chat_finalizes_eof_and_requires_END(self):
        with tempfile.TemporaryDirectory() as td:
            ledger = Path(td) / "ledger.jsonl"
            g = D.BudgetGuard(max_calls=20, jpy_allocated=10.0, ledger_path=str(ledger))
            usage = {"prompt_tokens": 500, "completion_tokens": 20}

            def run(fmt, text):
                ad = D.DeepSeekDirectAdapter(
                    g, dry_run=False, api_key="k", ledger_path=str(ledger),
                    transport=lambda *a: fake_sse([text], usage))
                return ad.stream_chat("prompt", fmt=fmt)

            res_pipe = run("pipe", "A|こんにちは\nB|元気？")
            self.assertEqual(res_pipe.status, "ok")
            self.assertEqual([(x["speaker"], x["text"]) for x in res_pipe.utterance_lines],
                             [("A", "こんにちは"), ("B", "元気？")])
            res_quote = run("quote", "A「やあ」\nB「元気？」")
            self.assertEqual(res_quote.status, "ok")
            self.assertEqual(len(res_quote.utterance_lines), 2)
            res_nd = run("ndjson", '{"s":"A","t":"やあ"}\n{"s":"B","t":"元気？"}')
            self.assertEqual(res_nd.status, "ok")
            self.assertEqual(len(res_nd.utterance_lines), 2)
            res_end = run("stream_end", "A|こんにちは\nB|元気？\nEND")
            self.assertEqual(res_end.status, "ok")
            self.assertEqual(len(res_end.utterance_lines), 2)

            res_missing = run("stream_end", "A|こんにちは\n")
            self.assertEqual(res_missing.status, "parse_error")
            self.assertEqual(res_missing.error, "missing_END_marker")
            self.assertEqual(res_missing.utterance_lines, [])
            res_partial = run("stream_end", "A|こんにちは\nEN")
            self.assertEqual(res_partial.status, "parse_error")
            self.assertEqual(res_partial.error, "missing_END_marker")
            self.assertEqual(res_partial.utterance_lines, [])

    def test_parity_with_prompts_a72_on_committed_format_rows(self):
        rows = C.load_jsonl(ROOT / "data" / "deepseek_formats.jsonl")
        line_rows = 0
        success_rows = 0
        for r in rows:
            fmt = P.FORMAT_PARSE.get(r.get("method"))
            if fmt not in ("ndjson", "pipe", "quote", "stream_end"):
                continue
            line_rows += 1
            text = r.get("assistant_text", "")
            strict = P.parse_output(text, r["mode"], fmt)

            inc = D.IncrementalLineParser(fmt=fmt, mode=r["mode"])
            inc.feed(text)
            inc.finish()
            self.assertEqual(strict["strict_parse"], inc.error is None, r["scenario_id"])
            self.assertEqual(strict["error"], inc.error, r["scenario_id"])
            self.assertEqual(strict["lines"], inc.lines, r["scenario_id"])

            # Chunk-invariant streaming parity (4-char chunks + EOF finalization).
            inc2 = D.IncrementalLineParser(fmt=fmt, mode=r["mode"])
            for i in range(0, len(text), 4):
                inc2.feed(text[i:i + 4])
            inc2.finish()
            self.assertEqual(strict["error"], inc2.error, r["scenario_id"])
            self.assertEqual(strict["lines"], inc2.lines, r["scenario_id"])
            if strict["strict_parse"]:
                success_rows += 1
        self.assertEqual(line_rows, 32)
        self.assertEqual(success_rows, 23)


class TestR8F4FailClosedAndNdjson(unittest.TestCase):
    def test_post_end_content_rejected_chunk_invariant(self):
        text = "A|こんにちは\nEND\nB|元気？\n"
        variants = [
            [text],
            ["A|こんにちは\nEND\n", "B|元気？\n"],
            list(text),
        ]
        results = []
        for chunks in variants:
            inc = D.IncrementalLineParser(fmt="stream_end", mode="duo")
            for c in chunks:
                inc.feed(c)
            inc.finish()
            results.append((inc.error, inc.lines, inc.done))
        for res in results:
            self.assertEqual(res, ("missing_END_marker", [], False))
        strict = P.parse_output(text, "duo", "stream_end")
        self.assertEqual(strict["error"], results[0][0])
        self.assertEqual(strict["lines"], results[0][1])

    def test_whitespace_after_end_allowed_chunk_invariant(self):
        text = "A|こんにちは\nEND\n\n  \n"
        for chunks in ([text], ["A|こんにちは\nEND\n", "\n  \n"]):
            inc = D.IncrementalLineParser(fmt="stream_end", mode="duo")
            for c in chunks:
                inc.feed(c)
            inc.finish()
            self.assertIsNone(inc.error)
            self.assertTrue(inc.done)
            self.assertEqual(inc.lines, [{"speaker": "A", "text": "こんにちは"}])

    def test_done_and_error_latches_stop_further_emission(self):
        inc = D.IncrementalLineParser(fmt="stream_end", mode="duo")
        self.assertEqual(inc.feed("A|こんにちは\nEND\n"), [{"speaker": "A", "text": "こんにちは"}])
        self.assertTrue(inc.done)
        self.assertEqual(inc.feed("B|元気？\n"), [])
        inc.finish()
        self.assertEqual(inc.lines, [])
        self.assertEqual(inc.error, "missing_END_marker")

        inc2 = D.IncrementalLineParser(fmt="pipe", mode="duo")
        inc2.feed("A|a\nC|bad\n")
        self.assertIsNotNone(inc2.error)
        self.assertEqual(inc2.lines, [])
        self.assertEqual(inc2.feed("B|b\n"), [])
        inc2.finish()
        self.assertEqual(inc2.lines, [])
        self.assertEqual(inc2.error, P.parse_output("A|a\nC|bad\nB|b\n", "duo", "pipe")["error"])

    def test_too_many_lines_fails_closed(self):
        text = "A|1\nA|2\nA|3\nA|4\nA|5\n"
        inc = D.IncrementalLineParser(fmt="pipe", mode="duo")
        inc.feed(text)
        inc.finish()
        self.assertEqual(inc.lines, [])
        self.assertEqual(inc.error, "too_many_lines:5")
        self.assertEqual(inc.error, P.parse_output(text, "duo", "pipe")["error"])

    def test_ndjson_exact_string_only_schema(self):
        bad_cases = [
            ('{"s":"A","t":"やあ","extra":1}', "ndjson_item_schema_mismatch"),
            ('{"s":"A"}', "ndjson_item_schema_mismatch"),
            ('["A","やあ"]', "ndjson_item_schema_mismatch"),
            ('{"s":"A","t":123}', "line_0_type"),
            ('{"s":1,"t":"やあ"}', "line_0_type"),
            ('{"s":"A","t":null}', "line_0_type"),
        ]
        for text, exp_err in bad_cases:
            with self.subTest(text=text):
                inc = D.IncrementalLineParser(fmt="ndjson", mode="duo")
                inc.feed(text)
                inc.finish()
                self.assertEqual(inc.error, exp_err)
                self.assertEqual(inc.lines, [])
                self.assertEqual(P.parse_output(text, "duo", "ndjson")["error"], exp_err)

    def test_stream_chat_ndjson_extra_key_is_parse_error(self):
        with tempfile.TemporaryDirectory() as td:
            ledger = Path(td) / "ledger.jsonl"
            g = D.BudgetGuard(max_calls=2, jpy_allocated=10.0, ledger_path=str(ledger))
            text = '{"s":"A","t":"やあ","extra":1}'
            ad = D.DeepSeekDirectAdapter(
                g, dry_run=False, api_key="k", ledger_path=str(ledger),
                transport=lambda *a: fake_sse([text], {"prompt_tokens": 100, "completion_tokens": 10}))
            res = ad.stream_chat("prompt", fmt="ndjson")
            self.assertEqual(res.status, "parse_error")
            self.assertEqual(res.error, "ndjson_item_schema_mismatch")
            self.assertEqual(res.utterance_lines, [])
            self.assertEqual(g.calls, 1)

    def test_chunk_invariance_valid_formats(self):
        samples = [
            ("pipe", "A|やあ\nB|どうも"),
            ("pipe", "A|やあ\nB|どうも\n"),
            ("quote", "A「やあ」\nB「どうも」"),
            ("ndjson", '{"s":"A","t":"やあ"}\n{"s":"B","t":"どうも"}'),
            ("stream_end", "A|やあ\nB|どうも\nEND"),
            ("stream_end", "A|やあ\nB|どうも\nEND\n"),
        ]
        for fmt, text in samples:
            with self.subTest(fmt=fmt, text=text):
                finals = []
                for chunks in ([text], list(text), [text[i:i + 3] for i in range(0, len(text), 3)]):
                    inc = D.IncrementalLineParser(fmt=fmt, mode="duo")
                    for c in chunks:
                        inc.feed(c)
                    inc.finish()
                    finals.append((inc.error, inc.lines, inc.done))
                self.assertEqual(finals[0], finals[1])
                self.assertEqual(finals[0], finals[2])
                self.assertIsNone(finals[0][0])
                self.assertEqual(len(finals[0][1]), 2)


class TestR8F5GateDocsKillSwitch(unittest.TestCase):
    def test_constructor_and_docs_agree_on_dry_run_gate(self):
        params = inspect.signature(D.DeepSeekDirectAdapter.__init__).parameters
        self.assertIn("dry_run", params)
        self.assertNotIn("allow_paid", params)
        self.assertTrue(params["dry_run"].default is True)
        src = Path(D.__file__).read_text(encoding="utf-8")
        self.assertNotIn("allow_paid", src)
        plan = (ROOT / "DIRECT_API_APPROVAL_PLAN.md").read_text(encoding="utf-8")
        self.assertNotIn("allow_paid", plan)
        self.assertIn("dry_run=False", plan)
        self.assertIn("pre-call", plan)
        self.assertIn("in-flight", plan)

    def test_dry_run_blocks_before_guard_and_transport(self):
        with tempfile.TemporaryDirectory() as td:
            ledger = Path(td) / "ledger.jsonl"
            g = D.BudgetGuard(max_calls=1, jpy_allocated=10.0, ledger_path=str(ledger))
            calls = {"n": 0}

            def transport(payload, headers, timeout, t0):
                calls["n"] += 1
                return fake_sse(["A|やあ\n"])

            ad = D.DeepSeekDirectAdapter(g, dry_run=True, transport=transport, ledger_path=str(ledger))
            with self.assertRaises(D.PaidApiDisabled):
                ad.stream_chat("prompt")
            self.assertEqual(calls["n"], 0)
            self.assertEqual(g.calls, 0)
            self.assertEqual(read_ledger(ledger), [])

    def test_kill_switch_is_pre_call_not_in_flight(self):
        with tempfile.TemporaryDirectory() as td:
            kill = Path(td) / "STOP"
            ledger = Path(td) / "ledger.jsonl"
            g = D.BudgetGuard(max_calls=5, jpy_allocated=10.0, kill_switch_path=str(kill),
                              ledger_path=str(ledger))

            def transport(payload, headers, timeout, t0):
                kill.write_text("stop", encoding="utf-8")
                return fake_sse(["A|やあ\n"], {"prompt_tokens": 100, "completion_tokens": 10})

            ad = D.DeepSeekDirectAdapter(g, dry_run=False, api_key="k", transport=transport,
                                         ledger_path=str(ledger))
            res = ad.stream_chat("prompt", fmt="pipe")
            self.assertEqual(res.status, "ok")
            self.assertEqual(g.calls, 1)
            with self.assertRaises(D.BudgetExceeded) as cm:
                ad.stream_chat("prompt", fmt="pipe")
            self.assertIn("kill_switch_file_present", str(cm.exception))
            self.assertEqual(g.calls, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

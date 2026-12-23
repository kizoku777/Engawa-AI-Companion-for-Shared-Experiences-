#!/usr/bin/env python3
"""Mock end-to-end tests for Stage A8-API client/parser/prompts. No network / no paid calls."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import budget_guard as BG
import direct_api_a8 as D
import parsers_a8 as P
import prompts_a8 as PR


def fake_sse_stream(chunks, usage=None, include_reasoning=False):
    lines = []
    for c in chunks:
        delta = {"content": c}
        if include_reasoning:
            delta["reasoning_content"] = "SECRET_INTERNAL_REASONING_DO_NOT_COLLECT"
        lines.append("data: " + json.dumps({"choices": [{"delta": delta, "finish_reason": None}]}, ensure_ascii=False))
    if usage is not None:
        lines.append("data: " + json.dumps({"choices": [], "usage": usage}))
    lines.append("data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}]}))
    lines.append("data: [DONE]")
    return lines


def usage(hit=500, miss=500, completion=50, reasoning=0):
    return {"prompt_tokens": hit + miss, "prompt_cache_hit_tokens": hit, "prompt_cache_miss_tokens": miss,
            "completion_tokens": completion, "total_tokens": hit + miss + completion,
            "completion_tokens_details": {"reasoning_tokens": reasoning}}


class A8ClientTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory(); self.dir = Path(self.td.name)
        self.guard = BG.BudgetGuard(self.dir / "ledger.json", usable_jpy=1.0,
                                    emergency_stop_path=self.dir / "STOP")
        self.raw = self.dir / "raw.jsonl"

    def tearDown(self):
        self.td.cleanup()

    def make_client(self, transport):
        return D.DirectDeepSeekClient(self.guard, raw_path=self.raw, api_key_loader=lambda: "test-fake-key-not-real",
                                      transport=transport)

    def test_streaming_timings_usage_cost_and_parse(self):
        chunks = ["A|足場", "が崩れた！\n", "B|下", "が危ない！\n"]
        u = usage(hit=800, miss=200, completion=40, reasoning=0)
        tr = lambda payload, headers, timeout: iter(fake_sse_stream(chunks, u))
        c = self.make_client(tr)
        rec = c.call("r1", prompt="synthetic prompt", experiment="unit", method="V", scenario_id="s1",
                     mode="duo", output_format="pipe", stream=True, max_tokens=120)
        self.assertEqual(rec["status"], "ok")
        self.assertTrue(rec["raw_parse_success"])
        self.assertEqual([x["text"] for x in rec["raw_parse"]["lines"]], ["足場が崩れた！", "下が危ない！"])
        self.assertIsNotNone(rec["ttft_ms"]); self.assertIsNotNone(rec["first_meaningful_utterance_ms"])
        self.assertIsNotNone(rec["first_displayable_ms"]); self.assertIsNotNone(rec["full_ms"])
        self.assertLessEqual(rec["ttft_ms"], rec["first_meaningful_utterance_ms"])
        self.assertLessEqual(rec["first_meaningful_utterance_ms"], rec["full_ms"])
        self.assertEqual(rec["usage"]["cache_hit_input_tokens"], 800)
        self.assertEqual(rec["usage"]["cache_miss_input_tokens"], 200)
        self.assertEqual(rec["budget_settlement"]["charge_source"], "actual_usage")
        self.assertGreater(rec["cost_usd"], 0)
        self.assertLess(rec["cost_usd"], rec["budget_settlement"]["reserved_usd"])
        self.assertTrue(self.raw.exists())
        s = self.guard.snapshot()
        self.assertEqual(s["calls_settled"], 1)
        self.assertEqual(s["open_reserved_jpy_guard"], 0.0)
        # key must not appear in raw output
        self.assertNotIn("test-fake-key-not-real", self.raw.read_text(encoding="utf-8"))

    def test_streaming_json_full_incremental_and_no_reasoning_text_collected(self):
        chunks = ['{"lines":[{"speaker":"A","text":"やあ。")'.replace(")", ""), '},{"speaker":"B","text":"どうも。"}]}']
        u = usage(hit=0, miss=1000, completion=60, reasoning=20)
        tr = lambda payload, headers, timeout: iter(fake_sse_stream(chunks, u, include_reasoning=True))
        c = self.make_client(tr)
        rec = c.call("r2", prompt="p", experiment="unit", method="V", scenario_id="s2", mode="duo",
                     output_format="json_full", stream=True, max_tokens=150)
        self.assertEqual(rec["status"], "ok")
        self.assertTrue(rec["raw_parse_success"])
        self.assertEqual(len(rec["raw_parse"]["lines"]), 2)
        self.assertIsNotNone(rec["first_meaningful_utterance_ms"])
        self.assertNotIn("SECRET_INTERNAL_REASONING", json.dumps(rec, ensure_ascii=False))
        self.assertEqual(rec["usage"]["reasoning_tokens"], 20)
        # completion_tokens=60 includes reasoning; charged output should be 60, not 80
        self.assertEqual(rec["budget_settlement"]["usage"]["charged_output_tokens"], 60)

    def test_non_streaming_response(self):
        body = json.dumps({"choices": [{"message": {"content": '{"lines":[{"speaker":"A","text":"いいね。"}]}'},
                                        "finish_reason": "stop"}], "usage": usage()}, ensure_ascii=False)
        tr = lambda payload, headers, timeout: [body]
        c = self.make_client(tr)
        rec = c.call("r3", prompt="p", experiment="unit", method="X", scenario_id="s3", mode="single",
                     output_format="json_full", stream=False, max_tokens=120)
        self.assertEqual(rec["status"], "ok")
        self.assertIsNone(rec["ttft_ms"])
        self.assertIsNone(rec["first_meaningful_utterance_ms"])
        self.assertIsNotNone(rec["full_ms"])
        self.assertTrue(rec["raw_parse_success"])

    def test_raw_vs_normalized_parse(self):
        # fenced JSON fails raw, passes normalized (wrapper only)
        txt = '```json\n{"lines":[{"speaker":"A","text":"やあ。"}]}\n```'
        raw = P.parse_output(txt, "single", "json_full")
        norm = P.parse_output_normalized(txt, "single", "json_full")
        self.assertFalse(raw["strict_parse"]); self.assertTrue(norm["strict_parse"])
        # invalid speaker still fails normalized
        bad = '{"lines":[{"speaker":"B","text":"だめ。"}]}'
        self.assertFalse(P.parse_output_normalized(bad, "single", "json_full")["strict_parse"])
        # pipe code fence wrapper normalized
        pipe_txt = "```\nA|やあ。\n```"
        self.assertFalse(P.parse_output(pipe_txt, "single", "pipe")["strict_parse"])
        self.assertTrue(P.parse_output_normalized(pipe_txt, "single", "pipe")["strict_parse"])

    def test_budget_stop_does_not_call_transport(self):
        g = BG.BudgetGuard(self.dir / "tiny.json", usable_jpy=0.001, emergency_stop_path=self.dir / "STOP")
        called = {"n": 0}
        def tr(payload, headers, timeout):
            called["n"] += 1
            return fake_sse_stream(["A|やあ。\n"], usage())
        c = D.DirectDeepSeekClient(g, raw_path=self.dir / "raw2.jsonl",
                                   api_key_loader=lambda: "fake-key", transport=tr)
        rec = c.call("stop1", prompt="p", stream=True, output_format="pipe", max_tokens=100)
        self.assertEqual(rec["status"], "budget_stopped")
        self.assertEqual(called["n"], 0)
        self.assertEqual(g.snapshot()["calls_reserved"], 0)  # rejected before reservation

    def test_timeout_charges_reserved(self):
        def tr(payload, headers, timeout):
            raise TimeoutError("simulated timeout")
        c = self.make_client(tr)
        rec = c.call("timeout1", prompt="p", stream=True, output_format="pipe", max_tokens=100)
        self.assertEqual(rec["status"], "timeout")
        self.assertEqual(rec["budget_settlement"]["charge_source"], "reserved_worst_case_conservative")
        self.assertGreater(rec["cost_usd"], 0)
        self.assertEqual(self.guard.snapshot()["calls_settled"], 1)

    def test_prompts_build_and_sizes(self):
        scs = [json.loads(l) for l in (Path(__file__).resolve().parent.parent / "data" / "scenarios_a8.jsonl").open(encoding="utf-8")]
        by = {(r["theme"], r["mode"]): r for r in scs}
        sc = by[("action_enemy_approach", "duo")]
        for m in PR.METHODS:
            p = PR.build_method_prompt(sc, m)
            self.assertGreater(len(p), 100)
            self.assertLess(len(p), BG.MAX_PROMPT_CHARS)
        # compact input should be shorter than full V prompt
        self.assertLess(len(PR.build_v_prompt(sc, input_mode="compact")), len(PR.build_v_prompt(sc, input_mode="full")))
        for fmt in PR.FORMATS:
            p = PR.build_format_prompt(sc, fmt)
            self.assertGreater(len(p), 100)
        msgs = PR.build_cache_messages(sc, stable=True, turn_index=0,
                                       personas_pool=[by[("boss_victory", "duo")], by[("casual_chat", "duo")]])
        self.assertEqual(msgs[0]["role"], "system"); self.assertEqual(msgs[1]["role"], "user")
        self.assertIn("現在の画面観測", msgs[1]["content"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

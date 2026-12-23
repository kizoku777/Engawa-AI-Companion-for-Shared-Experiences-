#!/usr/bin/env python3
"""Mock-branch and gate tests for A7-DIRECT-API-PREREG-001 (zero network calls)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import direct_api_prereg_a7_2 as d  # noqa: E402


def req(scenario_id="a7_c0000", mode="single", fmt="custom_a7_json", method="D", cap=96, idx=0):
    return {
        "request_id": f"test_{idx}", "phase": "test", "matrix_index": idx,
        "scenario_id": scenario_id, "mode": mode, "genre": "action",
        "method": method, "format": fmt, "max_tokens": cap,
        "stream": True, "non_thinking": True, "prefix_cache": False, "repeat_index": 0,
    }


def run_branch(branch, request=None):
    r = request or req()
    t = d.MockTransport(branch=branch)
    return d.execute_request(r, t)


class CostAndGateTests(unittest.TestCase):
    def test_cost_model_known_values(self):
        self.assertEqual(d.compute_cost_usd(1_000_000, 0, 1_000_000), 0.75)
        self.assertEqual(d.compute_cost_usd(1_000_000, 1_000_000, 0), 0.003)
        self.assertEqual(d.compute_cost_usd(2_000_000, 1_000_000, 1_000_000), 0.753)
        self.assertEqual(d.compute_cost_usd(2_000_000, 1_000_000, 1_000_000, peak=True), 1.506)
        self.assertEqual(d.compute_cost_usd(1_000_000, 0, 0, reasoning_tokens=1_000_000, reasoning_as_output=True), 0.75)
        self.assertEqual(d.compute_cost_usd(1_000_000, 0, 0, reasoning_tokens=1_000_000, reasoning_as_output=False), 0.15)

    def test_missing_approval_blocks_paid_api(self):
        self.assertIsNone(d.load_approval(d.APPROVAL_DEFAULT))
        with self.assertRaises(d.PaidAPIGateBlocked):
            d.assert_paid_api_approved(d.APPROVAL_DEFAULT)
        with self.assertRaises(d.PaidAPIGateBlocked):
            d.LiveTransport().send(req())
        blocked = d.run_benchmark(live=True, approval_path=d.APPROVAL_DEFAULT)
        self.assertEqual(blocked["status"], "BLOCKED_PAID_API")
        self.assertEqual(blocked["paid_api_calls"], 0)
        self.assertEqual(blocked["paid_api_usd"], 0.0)

    def test_template_is_not_approval(self):
        self.assertIsNone(d.load_approval(d.APPROVAL_TEMPLATE))

    def test_fake_approval_still_no_live_transport_and_zero_calls(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "approval.json"
            p.write_text(json.dumps({
                "approved": True, "approver": "test", "approved_at": "2026-12-23T00:00:00+09:00",
                "max_calls": 10, "max_usd": 1.0,
            }), encoding="utf-8")
            self.assertIsNotNone(d.load_approval(p))
            with self.assertRaises(d.LiveTransportDisabled):
                d.LiveTransport().send(dict(req(), approval_path=str(p)))
            blocked = d.run_benchmark(live=True, approval_path=p)
            self.assertEqual(blocked["status"], "BLOCKED_LIVE_TRANSPORT_NOT_IMPLEMENTED")
            self.assertEqual(blocked["paid_api_calls"], 0)
            self.assertEqual(blocked["paid_api_usd"], 0.0)

    def test_no_network_client_imported(self):
        src = (HERE / "direct_api_prereg_a7_2.py").read_text(encoding="utf-8")
        for forbidden in ("import requests", "import urllib", "import socket", "import httpx", "from urllib", "import http.client"):
            self.assertNotIn(forbidden, src)


class FormatParserTests(unittest.TestCase):
    def test_custom_json_strict(self):
        r = d.parse_format('{"lines":[{"speaker":"A","text":"危ない！"}]}', "single", "custom_a7_json")
        self.assertTrue(r["strict_parse"])
        self.assertEqual(r["lines"][0]["text"], "危ない！")

    def test_json_min_strict_and_single_speaker(self):
        r = d.parse_format('{"lines":[{"s":"A","t":"危ない！"}]}', "single", "json_min")
        self.assertTrue(r["strict_parse"])
        bad = d.parse_format('{"lines":[{"s":"B","t":"危ない！"}]}', "single", "json_min")
        self.assertFalse(bad["strict_parse"])
        duo = d.parse_format('{"lines":[{"s":"B","t":"危ない！"}]}', "duo", "json_min")
        self.assertTrue(duo["strict_parse"])

    def test_ndjson_strict_and_malformed(self):
        good = d.parse_format('{"speaker":"A","text":"危ない！"}\n{"speaker":"A","text":"下がって！"}', "single", "ndjson")
        self.assertTrue(good["strict_parse"])
        self.assertEqual(good["line_count"], 2)
        bad = d.parse_format('{"speaker":"A","text":"危ない！"}\nnot-json', "single", "ndjson")
        self.assertFalse(bad["strict_parse"])
        fence = d.parse_format('```json\n{"speaker":"A","text":"x"}\n```', "single", "ndjson")
        self.assertFalse(fence["strict_parse"])

    def test_extra_keys_and_too_many_lines_rejected(self):
        self.assertFalse(d.parse_format('{"lines":[{"s":"A","t":"x","extra":1}]}', "single", "json_min")["strict_parse"])
        lines = "\n".join('{"speaker":"A","text":"あ"}' for _ in range(5))
        self.assertFalse(d.parse_format(lines, "single", "ndjson")["strict_parse"])


class MockBranchTests(unittest.TestCase):
    def test_success_fast_timing_split_and_quality(self):
        r = run_branch("success_fast")
        self.assertEqual(r["attempt_outcome"], "strict_success")
        self.assertTrue(r["strict_success"])
        self.assertEqual(r["ttft_ms"], 150.0)
        self.assertEqual(r["first_meaningful_utterance_ms"], 360.0)
        self.assertEqual(r["first_meaningful_source"], "stream_utterance_complete")
        self.assertEqual(r["all_utterances_complete_ms"], 820.0)
        self.assertGreaterEqual(r["parse_done_ms"], 820.0)
        self.assertGreaterEqual(r["display_last_ms"], r["parse_done_ms"])
        self.assertTrue(all(150 <= g <= 600 for g in r["utterance_gaps_ms"]))
        self.assertEqual(r["interrupt_ack_ms"], 40.0)
        self.assertEqual(r["cache_status"], "miss")
        self.assertGreater(r["cost_usd_off_peak"], 0.0)
        self.assertTrue(r["quality_gate_pass"], r["quality_fail_reasons"])
        agg = d.aggregate_results([r])
        self.assertTrue(agg["target_checks"]["first_meaningful_utterance_p50_ms_le_1000"])
        self.assertTrue(agg["target_checks"]["all_utterances_complete_p95_ms_le_3000"])
        self.assertTrue(agg["target_checks"]["normal_utterance_gap_within_150_600ms"])
        self.assertTrue(agg["target_checks"]["interrupt_ack_all_le_100ms"])

    def test_success_cache_hit_lower_cost(self):
        hit = run_branch("success_cache_hit")
        miss = run_branch("success_fast")
        self.assertEqual(hit["cache_status"], "partial")
        self.assertEqual(hit["usage"]["cache_hit_tokens"], 1100)
        self.assertLess(hit["cost_usd_off_peak"], miss["cost_usd_off_peak"])
        self.assertTrue(hit["strict_success"])

    def test_slow_first_meaningful_fails_target(self):
        r = run_branch("slow_first_meaningful")
        self.assertEqual(r["first_meaningful_utterance_ms"], 1400.0)
        agg = d.aggregate_results([r])
        self.assertFalse(agg["target_checks"]["first_meaningful_utterance_p50_ms_le_1000"])

    def test_slow_full_fails_p95_target(self):
        r = run_branch("slow_full")
        self.assertEqual(r["all_utterances_complete_ms"], 3400.0)
        agg = d.aggregate_results([r])
        self.assertFalse(agg["target_checks"]["all_utterances_complete_p95_ms_le_3000"])

    def test_timeout_failure(self):
        r = run_branch("timeout")
        self.assertEqual(r["attempt_outcome"], "timeout")
        self.assertTrue(r["timed_out"])
        self.assertIsNone(r["first_meaningful_utterance_ms"])
        self.assertFalse(r["quality_gate_pass"])
        self.assertGreater(r["cost_usd_off_peak"], 0.0)

    def test_empty_output_failure(self):
        r = run_branch("empty_output")
        self.assertEqual(r["attempt_outcome"], "empty_output")
        self.assertFalse(r["strict_success"])
        self.assertEqual(r["line_count"], 0)

    def test_parse_failure(self):
        r = run_branch("parse_failure")
        self.assertEqual(r["attempt_outcome"], "parse_failure")
        self.assertFalse(r["strict_success"])
        self.assertIsNotNone(r["parse_error"])

    def test_contamination_meta_leak(self):
        r = run_branch("contamination_meta_leak")
        self.assertEqual(r["attempt_outcome"], "contamination/meta_leak")
        self.assertTrue(r["contamination_meta_leak"])
        self.assertFalse(r["strict_success"])

    def test_truncated_hit_cap(self):
        r = run_branch("truncated_hit_cap")
        self.assertEqual(r["attempt_outcome"], "hit_cap")
        self.assertTrue(r["truncated_hit_cap"])
        self.assertFalse(r["strict_success"])

    def test_filler_forced_closure(self):
        r = run_branch("filler_forced_closure")
        self.assertEqual(r["attempt_outcome"], "filler_forced_closure")
        self.assertTrue(r["filler_or_forced_closure"])
        self.assertFalse(r["strict_success"])

    def test_retry_then_success_counts_retry_and_both_costs(self):
        t = d.MockTransport(branch="retry_then_success")
        r = d.execute_request(req(), t)
        self.assertEqual(r["attempt_outcome"], "strict_success")
        self.assertEqual(r["retry_count"], 1)
        self.assertEqual(len(r["attempts"]), 2)
        self.assertEqual(r["usage"]["input_tokens"], 1800)
        self.assertEqual(t.calls, 2)
        self.assertGreater(r["cost_usd_off_peak"], run_branch("success_fast")["cost_usd_off_peak"])

    def test_retry_exhausted(self):
        t = d.MockTransport(branch="retry_exhausted")
        r = d.execute_request(req(), t)
        self.assertEqual(r["attempt_outcome"], "other")
        self.assertTrue(r["retry_exhausted"])
        self.assertEqual(r["retry_count"], 1)
        self.assertEqual(len(r["attempts"]), 2)
        self.assertFalse(r["strict_success"])

    def test_cancelled(self):
        r = run_branch("cancelled")
        self.assertEqual(r["attempt_outcome"], "cancelled")
        self.assertTrue(r["cancelled"])
        self.assertIsNone(r["first_meaningful_utterance_ms"])
        self.assertGreater(r["usage"]["input_tokens"], 0)

    def test_interrupt_late_ack_fails_target(self):
        r = run_branch("interrupt_late_ack")
        self.assertEqual(r["interrupt_ack_ms"], 180.0)
        agg = d.aggregate_results([r])
        self.assertFalse(agg["target_checks"]["interrupt_ack_all_le_100ms"])
        self.assertFalse(agg["target_checks"]["interrupt_ack_p95_le_100ms"])

    def test_user_priority_miss_is_quality_failure(self):
        r = run_branch("user_priority_miss", req(scenario_id="a7_c0001", mode="single"))
        self.assertEqual(r["attempt_outcome"], "strict_success")
        self.assertFalse(r["user_priority_ok"])
        self.assertFalse(r["quality_gate_pass"])
        self.assertIn("user_priority_miss", r["quality_fail_reasons"])

    def test_user_priority_helper_rejects_echo_and_accepts_reply(self):
        sc = {"user_utterance": "右？"}
        self.assertTrue(d._user_priority_ok(sc, [{"speaker": "A", "text": "右だよ、危ない！"}]))
        self.assertFalse(d._user_priority_ok(sc, [{"speaker": "A", "text": "右？"}]))
        self.assertFalse(d._user_priority_ok(sc, [{"speaker": "A", "text": "空が青いね"}]))

    def test_duo_both_speakers(self):
        r = run_branch("success_fast", req(scenario_id="a7_c0003", mode="duo"))
        self.assertEqual(r["attempt_outcome"], "strict_success")
        self.assertTrue(r["duo_both_speakers"])
        agg = d.aggregate_results([r])
        self.assertEqual(agg["strict_conditional"]["duo_both_speakers_rate"], 1.0)


class MatrixAndAggregateTests(unittest.TestCase):
    def test_protocol_matrix_shape_and_gate(self):
        protocol, matrix = d.build_protocol()
        self.assertEqual(matrix["total_requests"], 324)
        self.assertEqual(sum(p["requests"] for p in matrix["phases"]), 324)
        self.assertEqual(protocol["paid_api_calls"], 0)
        self.assertEqual(protocol["paid_api_usd"], 0.0)
        self.assertFalse(protocol["execution_gate"]["live_transport_implemented"])
        self.assertEqual(protocol["status"], "FROZEN_PREREGISTERED_NOT_EXECUTED")
        reqs = matrix["requests"]
        self.assertTrue(all(r["stream"] and r["non_thinking"] for r in reqs))
        self.assertEqual({r["mode"] for r in reqs}, {"single", "duo"})
        self.assertEqual({r["format"] for r in reqs}, set(d.FORMATS))
        self.assertEqual({r["max_tokens"] for r in reqs}, {24, 48, 64, 96, 128})
        self.assertEqual({r["method"] for r in reqs}, {"D", "G", "H", "E"})
        self.assertTrue(any(r["prefix_cache"] for r in reqs))
        self.assertTrue(all(v > 0 for v in protocol["planning_cost_estimate_not_billed"]["estimates_usd"].values()))

    def test_matrix_dry_run_zero_paid_calls_and_all_branches_exercised(self):
        dry = d.run_benchmark(transport="mock", matrix_mode=True)
        self.assertEqual(dry["mode"], "mock_dry_run")
        self.assertEqual(dry["evidence_label"], "MOCK_ONLY_NOT_LIVE_EVIDENCE")
        self.assertEqual(dry["paid_api_calls"], 0)
        self.assertEqual(dry["paid_api_usd"], 0.0)
        self.assertEqual(dry["mock_requests"], 324)
        counts = dry["aggregate"]["all_attempt"]["attempt_outcome_counts"]
        for outcome in ("strict_success", "parse_failure", "timeout", "empty_output",
                        "contamination/meta_leak", "hit_cap", "filler_forced_closure", "cancelled", "other"):
            self.assertGreater(counts[outcome], 0, outcome)
        self.assertFalse(dry["aggregate"]["all_targets_met"])

    def test_aggregate_all_attempt_vs_strict_conditional(self):
        ok = run_branch("success_fast")
        bad = run_branch("parse_failure")
        agg = d.aggregate_results([ok, bad])
        self.assertEqual(agg["all_attempt"]["n"], 2)
        self.assertEqual(agg["all_attempt"]["strict_n"], 1)
        self.assertEqual(agg["all_attempt"]["strict_parse_rate"], 0.5)
        self.assertEqual(agg["all_attempt"]["screen_grounded_rate"], 0.5)
        self.assertEqual(agg["strict_conditional"]["screen_grounded_rate"], 1.0)
        self.assertEqual(agg["all_attempt"]["attempt_outcome_counts"]["parse_failure"], 1)


if __name__ == "__main__":
    unittest.main()

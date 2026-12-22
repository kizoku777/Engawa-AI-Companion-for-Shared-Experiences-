#!/usr/bin/env python3
"""Unit tests for G18 CPU-only contract/stress audit (no GPU/model/API)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C  # noqa: E402
import a4_g18_cpu_contract as A  # noqa: E402


class TestG18CpuContract(unittest.TestCase):
    def test_encoders_produce_strict_success_for_all_formats_and_modes(self):
        for mode in A.MODES:
            events = A.valid_events(mode)
            for fmt in A.FORMATS:
                parsed = A.parse_payload(fmt, mode, A.encode_payload(fmt, events))
                self.assertTrue(parsed["strict_parse_valid"], (mode, fmt, parsed))
                self.assertTrue(parsed["strict_success"], (mode, fmt, parsed))
                self.assertEqual(len(parsed["events"]), 3)

    def test_truncated_and_filler_payload_are_not_strict_success(self):
        for fmt in A.FORMATS:
            raw = A.encode_payload(fmt, A.valid_events("duo"))
            trunc = A.parse_payload(fmt, "duo", raw[:-3], hit_cap=True)
            self.assertFalse(trunc["strict_success"], (fmt, trunc))
            filler = A.parse_payload(
                fmt, "duo", A.encode_payload(fmt, [("A", "あ。"), ("B", "えー。")])
            )
            self.assertFalse(filler["strict_success"], (fmt, filler))

    def test_single_mode_rejects_speaker_b(self):
        for fmt in A.FORMATS:
            raw = A.encode_payload(fmt, [("A", "足場が崩れた！"), ("B", "下まで落ちるよ！")])
            parsed = A.parse_payload(fmt, "single", raw)
            self.assertFalse(parsed["strict_success"], (fmt, parsed))
            self.assertIn("B", parsed["disallowed_speakers"])

    def test_audit_is_deterministic_and_claim_boundary_is_false(self):
        r1 = A.run_audit()
        r2 = A.run_audit()
        self.assertEqual(r1["records"], r2["records"])
        self.assertEqual(r1["scheduler_by_profile"], r2["scheduler_by_profile"])
        self.assertTrue(r1["all_predictions_passed"], r1["predictions"])
        self.assertFalse(r1["claim_boundary"]["achievedClaim"])
        self.assertFalse(r1["claim_boundary"]["research_evidence"])
        self.assertFalse(r1["claim_boundary"]["gpuUsed"])
        self.assertEqual(r1["claim_boundary"]["gpuSession"], "none")
        self.assertFalse(r1["model"]["model_weights_loaded"])
        self.assertEqual(r1["model"]["agent_model"], "opencode-go/deepseek-v4.1-flash")

    def test_prereg_contract_contains_required_predictions_and_claim_boundary(self):
        self.assertEqual(A.PREREG["experiment_id"], "A4-G18-CPU-CONTRACT-002")
        self.assertEqual(A.PREREG["model"]["agent_model"], "opencode-go/deepseek-v4.1-flash")
        self.assertIsNone(A.PREREG["model"]["experiment_model"])
        self.assertFalse(A.PREREG["claim_boundary"]["achievedClaim"])
        self.assertEqual(len(A.PREREG["predictions"]), 5)
        self.assertIn("15m", A.PREREG["primary_failure"]["reason"])


if __name__ == "__main__":
    unittest.main()

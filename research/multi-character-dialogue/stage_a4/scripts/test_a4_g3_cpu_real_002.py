#!/usr/bin/env python3
"""Unit tests for A4-G3-CPU-REAL-002 bounded validation setup (no model/GPU/API)."""
import importlib.util
import json
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
MOD_PATH = HERE / "a4_g3_cpu_real_002.py"
spec = importlib.util.spec_from_file_location("a4_g3_cpu_real_002", MOD_PATH)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class TestCpuReal002Setup(unittest.TestCase):
    def test_prereg_matches_script_schedule_and_counts(self):
        prereg = json.loads(m.PREREG_PATH.read_text(encoding="utf-8"))
        self.assertEqual(prereg["experiment_id"], m.EXPERIMENT_ID)
        self.assertEqual(prereg["schedule"], m.SCHEDULE)
        self.assertEqual(sum(1 for e in m.SCHEDULE if e["kind"] == "user"), 10)
        self.assertEqual(sum(1 for e in m.SCHEDULE if e["kind"] == "screen"), 10)
        self.assertEqual(prereg["horizon_seconds"], m.HORIZON_S)
        self.assertEqual(prereg["drain_seconds"], m.DRAIN_S)

    def test_annotate_job_metrics_prefill_decode_split(self):
        job = {
            "duration_ms": 9000.0, "first_token_ms": 1500.0, "output_tokens": 41,
            "first_complete_event_ms": 8500.0,
        }
        out = m.annotate_job_metrics(job, {})
        self.assertEqual(out["prefill_plus_first_token_proxy_ms"], 1500.0)
        self.assertEqual(out["ttft_first_token_ms"], 1500.0)
        self.assertEqual(out["decode_ms_after_first_token"], 7500.0)
        self.assertEqual(out["decode_steps"], 40)
        self.assertEqual(out["decode_ms_per_token"], 187.5)
        self.assertAlmostEqual(out["decode_tokens_per_s"], 5.333, places=3)


if __name__ == "__main__":
    unittest.main()

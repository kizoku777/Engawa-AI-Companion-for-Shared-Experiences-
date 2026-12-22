#!/usr/bin/env python3
"""CPU-only unit tests for the G18 bounded CPU micro-pilot (no model load)."""
from __future__ import annotations
import copy
import hashlib
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_g18_cpu_micro as M  # noqa: E402


def _fake_row(scenario, fmt, cap, mode, seed, timeout_s, temperature, top_p, stop_after_utterances, request_key):
    user_q = bool(scenario.get("user_question"))
    return {
        "schema": "engawa-a4-latency-v1",
        "request_key": request_key,
        "model": "Qwen/Qwen2.5-0.5B-Instruct",
        "gpu": "CPU",
        "dtype": "torch.float32",
        "scenario_id": scenario["id"],
        "mode": mode,
        "format": fmt,
        "cap": cap,
        "seed": seed,
        "timeout_s": timeout_s,
        "temperature": temperature,
        "top_p": top_p,
        "user_question_present": user_q,
        "raw": "A|足場が崩れた！\nB|走って！\n",
        "events": [
            {"speaker": "A", "text": "足場が崩れた！", "meaningful": True, "complete": True},
            {"speaker": "B", "text": "走って！", "meaningful": True, "complete": True},
        ],
        "strict_parse_valid": True,
        "strict_success": True,
        "truncated": False,
        "meaningful_count": 2,
        "complete_count": 2,
        "all_events_meaningful": True,
        "hit_cap": False,
        "eos_hit": True,
        "early_stop": True,
        "timeout": False,
        "error": None,
        "tokens_out": 12,
        "steps": 12,
        "first_utterance_ms": 9450.0,
        "first_meaningful_ms": 9500.0,
        "full_generation_ms": 12000.0,
        "ttft_ms": 9000.0,
        "preprocess_ms": 5.0,
        "prefill_ms": 9000.0,
        "decode_ms": 2995.0,
        "decode_compute_ms": 2500.0,
        "parse_ms": 1.0,
        "display_schedule_ms": 0.0,
        "decode_tok_per_sec": 4.4,
        "display_gaps_actual_ms": [300.0],
        "display_times_ms": [9500.0, 9800.0],
        "gap_within_target_rate": 1.0,
        "mean_chars": 12.0,
        "screen_grounded_heuristic": True,
        "repetition_flag": False,
        "user_reply_heuristic": True if user_q else None,
        "failure": False,
        "failure_reasons": [],
        "quality": {"meaningful_count": 2},
    }


class FakeEngine:
    def generate_request(self, scenario, fmt, cap, mode, seed, timeout_s=120.0,
                         temperature=0.0, top_p=1.0, stop_after_utterances=4,
                         request_key=""):
        return _fake_row(scenario, fmt, cap, mode, seed, timeout_s, temperature,
                         top_p, stop_after_utterances, request_key)


class TestG18CpuMicro(unittest.TestCase):
    def setUp(self):
        self.prereg_path = M.DEFAULT_PREREG
        self.prereg = M.load_prereg(self.prereg_path)

    def test_prereg_contract_and_unique_requests(self):
        M.validate_prereg(self.prereg, check_model_path=False)
        self.assertEqual(self.prereg["goal_id"], "G18")
        self.assertFalse(self.prereg["research_evidence"])
        self.assertFalse(self.prereg["achieved_claim"])
        self.assertEqual(len(self.prereg["requests"]), 8)
        keys = [M.make_request_key(self.prereg, r) for r in self.prereg["requests"]]
        self.assertEqual(len(set(keys)), 8)
        self.assertEqual(self.prereg["model"]["device"], "CPU")
        self.assertEqual(self.prereg["model"]["dtype"], "float32")

    def test_model_path_validation_checks_hash_and_size(self):
        with tempfile.TemporaryDirectory() as td:
            model_dir = Path(td) / "model"
            model_dir.mkdir()
            cfg = b'{"model_type":"qwen2"}\n'
            (model_dir / "config.json").write_bytes(cfg)
            (model_dir / "model.safetensors").write_bytes(b"abc")
            p = copy.deepcopy(self.prereg)
            p["model"]["local_path"] = str(model_dir)
            p["model"]["config_sha256"] = hashlib.sha256(cfg).hexdigest()
            p["model"]["model_safetensors_bytes"] = 3
            M.validate_prereg(p, check_model_path=True)
            (model_dir / "config.json").write_bytes(b'{"tampered":true}\n')
            with self.assertRaises(ValueError):
                M.validate_prereg(p, check_model_path=True)

    def test_execute_micro_with_fake_engine_writes_results(self):
        p = copy.deepcopy(self.prereg)
        p["runtime"]["wall_budget_s"] = 600.0
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "g18_micro_results.json"
            summary = M.execute_micro(
                p,
                self.prereg_path,
                out,
                FakeEngine(),
                time.perf_counter(),
                load_seconds=0.25,
                engine_meta={"device": "CPU", "dtype": "torch.float32", "torch": "fake", "transformers": "fake"},
                progress_fn=lambda *_a, **_k: None,
            )
            self.assertTrue(out.is_file())
            saved = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(saved["experiment_id"], "A4-G18-CPU-MICRO-001")
            self.assertFalse(saved["research_evidence"])
            self.assertFalse(saved["achieved_claim"])
            self.assertFalse(saved["gpu_used"])
            self.assertIsNone(saved["gpu_session"])
            self.assertEqual(saved["paid_api_usd"], 0.0)
            self.assertEqual(saved["completion"]["completed_requests"], 8)
            self.assertTrue(saved["completion"]["complete"])
            self.assertEqual(saved["counts"]["tokens_out_total"], 96)
            self.assertEqual(saved["counts"]["strict_success_count"], 8)
            self.assertEqual(saved["counts"]["timeout_count"], 0)
            self.assertEqual(saved["base_summary"]["overall"]["n"], 8)
            self.assertEqual(saved["base_summary"]["overall"]["strict_success_rate"], 1.0)
            self.assertFalse(saved["g18_speed_checks_cpu_only"]["g18_achieved"])
            self.assertTrue(all(row["passed"] for row in saved["predictions"]))
            rows_file = out.with_name(out.stem + ".rows.jsonl")
            self.assertEqual(len(rows_file.read_text(encoding="utf-8").strip().splitlines()), 8)
            self.assertEqual(summary["completion"]["completed_requests"], 8)

    def test_evaluate_predictions_detects_failures(self):
        pr = copy.deepcopy(self.prereg)
        pr["requests"] = pr["requests"][:2]
        pr["runtime"]["expected_requests"] = 2
        base = _fake_row(M.C.SCENARIOS[0], "custom", 48, "duo", 1, 120.0, 0.0, 1.0, 4, "k")
        rows = []
        for i in range(2):
            r = dict(base)
            r["cap"] = 48 + i
            rows.append(r)
        self.assertTrue(all(p["passed"] for p in M.evaluate_predictions(rows, pr)))
        # P1 fails on timeout/zero tokens.
        r = dict(rows[0])
        r["timeout"] = True
        r["tokens_out"] = 0
        self.assertFalse(next(p for p in M.evaluate_predictions([r, rows[1]], pr) if p["id"] == "P1")["passed"])
        # P2a fails when first meaningful <= 1000ms.
        r = dict(rows[0])
        r["first_meaningful_ms"] = 500.0
        self.assertFalse(next(p for p in M.evaluate_predictions([r, rows[1]], pr) if p["id"] == "P2a")["passed"])
        # P2b fails when full generation <= 3000ms.
        r = dict(rows[0])
        r["full_generation_ms"] = 2500.0
        self.assertFalse(next(p for p in M.evaluate_predictions([r, rows[1]], pr) if p["id"] == "P2b")["passed"])
        # P3 fails when prefill <= 8000ms.
        r = dict(rows[0])
        r["prefill_ms"] = 7000.0
        self.assertFalse(next(p for p in M.evaluate_predictions([r, rows[1]], pr) if p["id"] == "P3")["passed"])
        # P4 fails if a capped/truncated row is accepted as success (fake closure).
        r = dict(rows[0])
        r["hit_cap"] = True
        r["strict_success"] = True
        self.assertFalse(next(p for p in M.evaluate_predictions([r, rows[1]], pr) if p["id"] == "P4")["passed"])

    def test_summary_keeps_cpu_claim_boundary(self):
        rows = [_fake_row(M.C.SCENARIOS[0], "custom", 48, "duo", 1, 120.0, 0.0, 1.0, 4, "k")]
        summary = M.summarize_micro(
            rows,
            self.prereg,
            "deadbeef",
            {"finished_jst": "2026-12-23T01:20:00+09:00", "prereg_path": str(self.prereg_path),
             "device": "CPU", "dtype": "torch.float32", "load_seconds": 1.0, "wall_seconds": 2.0,
             "torch": "2.16.0+cpu", "transformers": "5.27.1", "stopped_by_budget": False, "unhandled_errors": 0},
        )
        self.assertFalse(summary["research_evidence"])
        self.assertFalse(summary["achieved_claim"])
        self.assertFalse(summary["gpu_used"])
        self.assertFalse(summary["g18_speed_checks_cpu_only"]["g18_achieved"])
        self.assertEqual(summary["goal_id"], "G18")
        self.assertEqual(summary["counts"]["n"], 1)
        self.assertEqual(summary["by_format"]["custom"]["n"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

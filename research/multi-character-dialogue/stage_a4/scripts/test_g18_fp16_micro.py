#!/usr/bin/env python3
"""CPU-only unit tests for the G18 alternative FP16 batch-1 micro-screen.

No GPU, no Colab, no real model weights, no paid API.  The fake engines below
write only to temporary directories and are never recorded in results/.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import g18_staged as G
import g18_fp16_micro as M
import run_a4_g18_fp16_micro as R


def make_rec(model, scenario, fmt, cap, mode, seed, request_key, *,
             first=450.0, full=1700.0, strict=True, failure=False,
             grounded=True, failed_reason=None):
    sid = scenario["id"]
    if mode == "single":
        events = [
            {"speaker": "A", "text": "足場が崩れた、まずい！", "meaningful": True, "complete": True},
            {"speaker": "A", "text": "急いで戻ろう！", "meaningful": True, "complete": True},
        ]
    else:
        events = [
            {"speaker": "A", "text": "足場が崩れた、まずい！", "meaningful": True, "complete": True},
            {"speaker": "B", "text": "下が危ない、戻ろう！", "meaningful": True, "complete": True},
        ]
    has_q = bool(scenario.get("user_question"))
    quality = {
        "repetition_flag": False,
        "screen_grounded_heuristic": bool(grounded),
        "user_reply_heuristic": True if has_q else None,
        "mean_chars": 11.0,
        "single_mode_speaker_violation": False,
    }
    reasons = []
    if failure:
        reasons.append(failed_reason or "strict_success_false")
    rec = {
        "schema": "engawa-a4-latency-v1",
        "run_id": "unit-test-temp",
        "request_key": request_key,
        "model": model,
        "backend": "unit_test_fake",
        "quantization": "none",
        "dtype": "torch.float16",
        "gpu": "FakeGPU",
        "scenario_id": sid,
        "mode": mode,
        "format": fmt,
        "cap": cap,
        "seed": seed,
        "user_question_present": has_q,
        "user_question": scenario.get("user_question"),
        "screen": scenario.get("screen"),
        "history": scenario.get("history"),
        "tokens_out": 30,
        "eos_hit": True,
        "hit_cap": False,
        "early_stop": True,
        "timeout": False,
        "error": None,
        "raw": "A|足場が崩れた、まずい！\n",
        "thinking_leak": False,
        "non_thinking": True,
        "events": events,
        "strict_parse_valid": bool(strict),
        "strict_error": None if strict else "fake_invalid",
        "parse_errors": [] if strict else ["strict_parse_invalid"],
        "disallowed_speakers": [],
        "strict_success": bool(strict),
        "truncated": False,
        "meaningful_count": 2,
        "complete_count": 2,
        "all_events_meaningful": True,
        "ttft_ms": 180.0,
        "preprocess_ms": 5.0,
        "comms_ms": 0.0,
        "queue_wait_ms": 0.0,
        "prefill_ms": 90.0,
        "decode_ms": 1100.0,
        "decode_compute_ms": 1000.0,
        "sample_ms": 5.0,
        "detok_ms": 5.0,
        "parse_ms": 1.0,
        "other_overhead_ms": 0.0,
        "first_utterance_ms": first,
        "first_meaningful_ms": first,
        "full_generation_ms": full,
        "display_schedule_ms": 0.0,
        "event_arrivals_ms": [first, full],
        "display_times_ms": [first, first + 300.0],
        "display_gaps_actual_ms": [300.0],
        "display_gaps_target_ms": [300.0],
        "gap_within_target_rate": 1.0,
        "first_display_ms": first,
        "full_display_start_ms": first + 300.0,
        "full_display_finish_estimate_ms": first + 600.0,
        "decode_tok_per_sec": 29.0,
        "quality": quality,
        "screen_grounded_heuristic": quality["screen_grounded_heuristic"],
        "repetition_flag": False,
        "user_reply_heuristic": quality["user_reply_heuristic"],
        "mean_chars": 11.0,
        "failure": bool(failure),
        "failure_reasons": reasons,
    }
    return rec


class FakeEngine:
    def __init__(self, model_name=M.PRIMARY_MODEL, cuda=True, fail_smoke=False,
                 slow_gate=False, grounded_gate=True, strict_gate=True):
        self.model_name = model_name
        self.cuda = bool(cuda)
        self.gpu_name = "FakeGPU" if cuda else "CPU"
        self.capability = (8, 0) if cuda else None
        self.compute_dtype = "torch.float16"
        self.transformers_version = "5.27.1"
        self.torch = types.SimpleNamespace(__version__="2.16.0")
        self.load_seconds = 0.5
        self.fail_smoke = fail_smoke
        self.slow_gate = slow_gate
        self.grounded_gate = grounded_gate
        self.strict_gate = strict_gate
        self.calls = []

    def generate_request(self, scenario, fmt, cap, mode, seed, timeout_s=8.0,
                         temperature=0.75, top_p=0.9, stop_after_utterances=4,
                         request_key="", n_utterances=3):
        self.calls.append((scenario["id"], fmt, cap, mode, seed, request_key))
        is_smoke = request_key.startswith("smoke|")
        if is_smoke:
            return make_rec(self.model_name, scenario, fmt, cap, mode, seed, request_key,
                            first=400.0, full=1500.0,
                            failure=bool(self.fail_smoke),
                            failed_reason="fake_smoke_failure" if self.fail_smoke else None)
        if self.slow_gate:
            return make_rec(self.model_name, scenario, fmt, cap, mode, seed, request_key,
                            first=1200.0, full=3500.0)
        if not self.strict_gate:
            return make_rec(self.model_name, scenario, fmt, cap, mode, seed, request_key,
                            strict=False, failure=True, failed_reason="strict_parse_invalid")
        return make_rec(self.model_name, scenario, fmt, cap, mode, seed, request_key,
                        grounded=self.grounded_gate)


def make_args(out_dir, **overrides):
    base = dict(
        out_dir=str(out_dir), model="", no_auto_fallback=False,
        include_fallback_models=False, max_requests=0, allow_cpu=True,
        resume=False, overwrite=False, max_wall_seconds=0.0,
    )
    base.update(overrides)
    return types.SimpleNamespace(**base)


class TestPreregDesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prereg = M.load_prereg()
        cls.v2 = G.load_prereg(G.DEFAULT_PREREG)

    def test_frozen_v2_and_micro_pins(self):
        self.assertEqual(G.sha256_file(G.DEFAULT_PREREG),
                         "7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c")
        ok, actual = M.verify_prereg_sha256()
        self.assertTrue(ok)
        self.assertEqual(actual, M.EXPECTED_PREREG_SHA256)
        self.assertEqual(actual, "8b13a75a35c65f7d2ec1e49af6a7ab1ed8325f2074759240e7dc545c9b034b8a")
        self.assertNotIn(b"\r", M.DEFAULT_PREREG.read_bytes())
        self.assertEqual(M.validate_prereg_design(self.prereg), [])
        with tempfile.TemporaryDirectory() as td:
            crlf = Path(td) / "crlf_prereg.json"
            crlf.write_bytes(M.DEFAULT_PREREG.read_bytes().replace(b"\n", b"\r\n"))
            self.assertIn(b"\r\n", crlf.read_bytes())
            ok_crlf, actual_crlf = M.verify_prereg_sha256(crlf)
            self.assertTrue(ok_crlf)
            self.assertEqual(actual_crlf, "8b13a75a35c65f7d2ec1e49af6a7ab1ed8325f2074759240e7dc545c9b034b8a")

    def test_separate_prereg_does_not_edit_v2_and_copies_strict_gates(self):
        self.assertEqual(self.prereg["relationship_to_frozen_v2"]["frozen_v2_sha256"], M.G.EXPECTED_PREREG_V2_SHA256)
        self.assertTrue(self.prereg["relationship_to_frozen_v2"]["does_not_edit_frozen_v2"])
        self.assertIsNone(self.prereg["relationship_to_frozen_v2"]["supersedes"])
        self.assertEqual(self.prereg["screen"]["gates"], self.v2["screen"]["gates"])
        self.assertEqual(self.prereg["human_review"]["gates"], self.v2["human_review"]["gates"])
        self.assertEqual(self.prereg["human_review"]["rubric"], self.v2["human_review"]["rubric"])
        self.assertEqual(self.prereg["evidence_rules"], self.v2["evidence_rules"])
        self.assertEqual(self.prereg["achieved_rule"], self.v2["achieved_rule"])
        for key in ("full_generation_p95_ms_max", "first_meaningful_p50_ms_max", "failure_rate_max",
                    "strict_success_rate_min", "all_quality_pacing_reliability_gates_pass"):
            self.assertEqual(self.prereg["screen"]["near_miss"][key], self.v2["screen"]["near_miss"][key])
        self.assertIn("24-request", self.prereg["screen"]["near_miss"]["note"])
        self.assertFalse(self.prereg["amendment_invariance"]["thresholds_changed_from_v2"])

    def test_fp16_batch1_non_quantized_models_and_caps(self):
        primary = self.prereg["models"]["primary"]
        self.assertEqual(primary["id"], "Qwen/Qwen2.5-1.5B-Instruct")
        self.assertFalse(primary["load_4bit"])
        self.assertEqual(primary["quantization"], "none")
        self.assertEqual(primary["dtype"], "float16")
        self.assertEqual(primary["batch_size"], 1)
        self.assertTrue(primary["non_thinking"])
        fallback = self.prereg["models"]["fallback"]
        self.assertEqual([m["id"] for m in fallback], ["Qwen/Qwen2.5-0.5B-Instruct"])
        for m in fallback:
            self.assertFalse(m["load_4bit"])
            self.assertEqual(m["dtype"], "float16")
            self.assertEqual(m["batch_size"], 1)
        self.assertEqual(self.prereg["screen"]["caps"], [24, 48])
        self.assertEqual(self.prereg["screen"]["formats"], ["ndjson", "custom"])
        self.assertEqual(self.prereg["screen"]["modes"], ["single", "duo"])
        self.assertEqual(self.prereg["screen"]["hard_caps"]["max_wall_seconds"], 420)
        self.assertEqual(self.prereg["screen"]["hard_caps"]["max_stage_cu"], 1.0)
        self.assertEqual(self.prereg["fallback"]["hard_caps"]["max_wall_seconds"], 300)
        self.assertEqual(self.prereg["fallback"]["hard_caps"]["max_stage_cu"], 1.0)
        self.assertEqual(self.prereg["generation"]["batch_size"], 1)
        self.assertEqual(self.prereg["budget"]["paid_api_usd"], 0.0)

    def test_gate_thresholds_and_evidence_rules(self):
        gates = {g["metric"]: (g["op"], g["threshold"]) for g in self.prereg["screen"]["gates"]}
        self.assertEqual(gates["first_meaningful_p50_ms"], ("<=", 1000))
        self.assertEqual(gates["full_generation_p95_ms"], ("<=", 3000))
        self.assertEqual(gates["display_gap_within_150_600_rate"], (">=", 0.9))
        self.assertEqual(gates["failure_rate"], ("<=", 0.1))
        self.assertEqual(gates["strict_success_rate"], (">=", 0.9))
        self.assertEqual(gates["thinking_leak_rate"], ("<=", 0.0))
        self.assertEqual(gates["repetition_flag_rate"], ("<=", 0.1))
        self.assertEqual(gates["screen_grounded_rate"], (">=", 0.8))
        self.assertEqual(gates["user_reply_heuristic_rate"], (">=", 0.8))
        self.assertEqual(gates["mean_chars"], ("<=", 25.0))
        p95 = next(g for g in self.prereg["screen"]["gates"] if g["metric"] == "full_generation_p95_ms")
        self.assertEqual(p95["stretch"], 2000)
        self.assertTrue(self.prereg["evidence_rules"]["real_oss_gpu_required_for_achieved"])
        self.assertFalse(self.prereg["evidence_rules"]["paid_api_allowed"])
        self.assertTrue(self.prereg["evidence_rules"]["cpu_runs_are_pipeline_validation_only"])
        self.assertTrue(self.prereg["evidence_rules"]["mock_runs_are_not_research_evidence"])
        self.assertEqual(self.prereg["status"], "FROZEN_BEFORE_OWNED_GPU_RUN")


class TestPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prereg = M.load_prereg()
        cls.model = cls.prereg["models"]["primary"]["id"]

    def test_plan_counts_unique_and_coverage(self):
        plan = M.build_fp16_plan(self.prereg, self.model)
        self.assertEqual(M.plan_counts(self.prereg, self.model), {"smoke": 2, "gate": 24, "total": 26})
        gates = [p for p in plan if p["phase"] == "gate"]
        smoke = [p for p in plan if p["phase"] == "smoke"]
        self.assertEqual(len(plan), len({p["request_key"] for p in plan}))
        self.assertEqual(len(smoke), 2)
        self.assertEqual(len(gates), 24)
        self.assertEqual({p["cap"] for p in gates}, {24, 48})
        self.assertEqual({p["format"] for p in gates}, {"ndjson", "custom"})
        self.assertEqual({p["mode"] for p in gates}, {"single", "duo"})
        self.assertEqual({p["scenario_id"] for p in gates}, {"lat_001", "lat_002", "lat_009"})
        self.assertEqual({p["seed"] for p in gates}, {20261222})
        for i in range(0, 24, 8):
            block = gates[i:i + 8]
            self.assertEqual(len({(p["cap"], p["format"], p["mode"]) for p in block}), 8)
            self.assertEqual(len({p["scenario_id"] for p in block}), 1)
        self.assertEqual(sum(1 for p in gates if p["scenario_id"] in ("lat_002", "lat_009")), 16)
        self.assertEqual({(p["format"], p["mode"], p["cap"]) for p in smoke}, {("custom", "duo", 24), ("ndjson", "single", 48)})

    def test_plan_cli_pin_and_reject(self):
        r = subprocess.run(
            [sys.executable, str(HERE / "run_a4_g18_fp16_micro.py"), "--stage", "plan"],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertTrue(out["preregistration_sha256_verified"])
        self.assertEqual(out["primary_plan"], {"total": 26, "smoke": 2, "gate": 24})
        self.assertTrue(out["design_valid"])
        self.assertFalse(out["gpu_used"])
        self.assertFalse(out["research_evidence"])
        self.assertEqual(out["preregistration_sha256"], M.EXPECTED_PREREG_SHA256)
        self.assertEqual(out["preregistration"], "stage_a4/results/g18_fp16_micro_preregistration.json")
        self.assertNotIn(":", out["preregistration"])
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "tampered.json"
            p.write_bytes(M.DEFAULT_PREREG.read_bytes() + b"\n")
            r2 = subprocess.run(
                [sys.executable, str(HERE / "run_a4_g18_fp16_micro.py"), "--stage", "plan",
                 "--prereg", str(p), "--expected-prereg-sha256", M.EXPECTED_PREREG_SHA256],
                capture_output=True, text=True, timeout=60,
            )
            self.assertNotEqual(r2.returncode, 0)
            self.assertIn("hash mismatch", (r2.stderr or r2.stdout).lower())
            r3 = subprocess.run(
                [sys.executable, str(HERE / "run_a4_g18_fp16_micro.py"), "--stage", "screen",
                 "--prereg", str(p), "--out-dir", str(Path(td) / "out"), "--allow-cpu"],
                capture_output=True, text=True, timeout=60,
            )
            self.assertNotEqual(r3.returncode, 0)
            self.assertIn("expected-prereg-sha256", (r3.stderr or r3.stdout).lower())


class TestScreenRunnerWithFakeEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prereg = M.load_prereg()
        cls.prereg_path = M.DEFAULT_PREREG

    def test_cpu_marked_not_research_evidence_and_passes_with_fake(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(R, "get_engine", lambda model, args: FakeEngine(model, cuda=False)):
            out = Path(td) / "out"
            verdict = R.cmd_screen(make_args(out, allow_cpu=True, no_auto_fallback=True), self.prereg, self.prereg_path)
            self.assertEqual(verdict["selected_verdict"], "PASS")
            self.assertFalse(verdict["research_evidence"])
            self.assertEqual(len(verdict["attempts"]), 1)
            self.assertFalse(verdict["attempts"][0]["research_evidence"])
            summary = json.loads((out / "attempt_0_Qwen25_15B_Instruct" / "summary.json").read_text(encoding="utf-8"))
            self.assertFalse(summary["meta"]["research_evidence"])
            self.assertEqual(summary["meta"]["evidence_kind"], "cpu_pipeline_validation_not_research_evidence")
            self.assertFalse(summary["meta"]["load_4bit"])
            self.assertEqual(summary["meta"]["quantization"], "none")
            self.assertEqual(summary["meta"]["batch_size"], 1)
            self.assertEqual(summary["evaluation"]["completed_requests"], 24)
            self.assertTrue(all(g["passed"] for g in summary["evaluation"]["gates"]))
            rows = [json.loads(l) for l in (out / "attempt_0_Qwen25_15B_Instruct" / "results.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
            self.assertEqual(len(rows), 26)
            self.assertEqual(sum(1 for r in rows if r["phase"] == "smoke"), 2)
            self.assertEqual(sum(1 for r in rows if r["phase"] == "gate"), 24)

    def test_simulated_gpu_marks_research_evidence_only_in_temp(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(R, "get_engine", lambda model, args: FakeEngine(model, cuda=True)):
            out = Path(td) / "out"
            verdict = R.cmd_screen(make_args(out, allow_cpu=False, no_auto_fallback=True), self.prereg, self.prereg_path)
            self.assertEqual(verdict["selected_verdict"], "PASS")
            self.assertTrue(verdict["research_evidence"])
            summary = json.loads((out / "attempt_0_Qwen25_15B_Instruct" / "summary.json").read_text(encoding="utf-8"))
            self.assertTrue(summary["meta"]["research_evidence"])
            self.assertEqual(summary["meta"]["evidence_kind"], "real_oss_gpu_inference")
            self.assertTrue(summary["meta"]["fp16"])

    def test_smoke_failure_aborts_before_gate(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(R, "get_engine", lambda model, args: FakeEngine(model, cuda=False, fail_smoke=True)):
            out = Path(td) / "out"
            verdict = R.cmd_screen(make_args(out, allow_cpu=True, no_auto_fallback=True), self.prereg, self.prereg_path)
            self.assertEqual(verdict["attempts"][0]["verdict"], "SMOKE_FAILED")
            self.assertIsNone(verdict["selected_verdict"])
            summary = json.loads((out / "attempt_0_Qwen25_15B_Instruct" / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["evaluation"]["smoke_requests"], 2)
            self.assertEqual(summary["evaluation"]["completed_requests"], 0)
            self.assertTrue(summary["evaluation"]["smoke_aborted"])
            rows = [json.loads(l) for l in (out / "attempt_0_Qwen25_15B_Instruct" / "results.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(r["phase"] == "smoke" for r in rows))

    def test_slow_gate_early_stops_at_n8(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(R, "get_engine", lambda model, args: FakeEngine(model, cuda=False, slow_gate=True)):
            out = Path(td) / "out"
            verdict = R.cmd_screen(make_args(out, allow_cpu=True, no_auto_fallback=True), self.prereg, self.prereg_path)
            self.assertEqual(verdict["attempts"][0]["verdict"], "FAIL_EARLY_STOP")
            self.assertIsNone(verdict["selected_verdict"])
            summary = json.loads((out / "attempt_0_Qwen25_15B_Instruct" / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["evaluation"]["completed_requests"], 8)
            self.assertEqual(summary["evaluation"]["early_stop"]["at_n"], 8)
            self.assertEqual(summary["evaluation"]["early_stop"]["reason"], "full_generation_p95_gt_3000ms")
            self.assertFalse(summary["evaluation"]["all_gates_pass"])

    def test_primary_slow_triggers_fallback_and_stops_on_fallback_pass(self):
        created = []

        def factory(model, args):
            eng = FakeEngine(model, cuda=False, slow_gate=(model == M.PRIMARY_MODEL))
            created.append(eng)
            return eng

        with tempfile.TemporaryDirectory() as td, mock.patch.object(R, "get_engine", factory):
            out = Path(td) / "out"
            verdict = R.cmd_screen(make_args(out, allow_cpu=True), self.prereg, self.prereg_path)
            self.assertEqual(len(verdict["attempts"]), 2)
            self.assertEqual(verdict["attempts"][0]["verdict"], "FAIL_EARLY_STOP")
            self.assertEqual(verdict["attempts"][1]["verdict"], "PASS")
            self.assertEqual(verdict["selected_model"], M.FALLBACK_MODEL)
            self.assertEqual(verdict["selected_verdict"], "PASS")
            self.assertEqual(verdict["next_action"], "HUMAN_REVIEW_THEN_EXPAND")
            self.assertEqual(len(created), 2)
            self.assertEqual(verdict["attempts"][1]["completed_requests"], 24)

    def test_quality_only_failure_does_not_trigger_fallback(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(R, "get_engine", lambda model, args: FakeEngine(model, cuda=False, grounded_gate=False)):
            out = Path(td) / "out"
            verdict = R.cmd_screen(make_args(out, allow_cpu=True), self.prereg, self.prereg_path)
            self.assertEqual(len(verdict["attempts"]), 1)
            self.assertEqual(verdict["attempts"][0]["verdict"], "FAIL")
            self.assertIsNone(verdict["selected_verdict"])
            self.assertEqual(verdict["next_action"], "SCREEN_FAILED_STOP_NO_BULK_DATA")
            summary = json.loads((out / "attempt_0_Qwen25_15B_Instruct" / "summary.json").read_text(encoding="utf-8"))
            self.assertTrue(summary["evaluation"]["speed_ok"])
            self.assertFalse(summary["evaluation"]["all_gates_pass"])
            self.assertEqual(summary["evaluation"]["completed_requests"], 24)

    def test_strict_parse_failures_early_stop_and_count_as_failures(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(R, "get_engine", lambda model, args: FakeEngine(model, cuda=False, strict_gate=False)):
            out = Path(td) / "out"
            verdict = R.cmd_screen(make_args(out, allow_cpu=True, no_auto_fallback=True), self.prereg, self.prereg_path)
            self.assertEqual(verdict["attempts"][0]["verdict"], "FAIL_EARLY_STOP")
            self.assertIsNone(verdict["selected_verdict"])
            summary = json.loads((out / "attempt_0_Qwen25_15B_Instruct" / "summary.json").read_text(encoding="utf-8"))
            m = summary["evaluation"]["metrics"]
            self.assertEqual(m["n"], 8)
            self.assertEqual(m["failure_rate"], 1.0)
            self.assertEqual(m["strict_success_rate"], 0.0)


if __name__ == "__main__":
    unittest.main()

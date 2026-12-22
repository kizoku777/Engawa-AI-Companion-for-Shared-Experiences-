#!/usr/bin/env python3
"""CPU-only tests for G18 pre-GPU budget/manual-review safety guards.

No GPU, no Colab call, no model weights, no paid API. All fixtures are
temporary files; these tests are pipeline safety validation, not research
evidence for G18 latency/quality.
"""
from __future__ import annotations
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_gpu_worker as W
import gpu_scout as S
import g18_fp16_micro as M


def write_json(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


class TestManualReviewHold(unittest.TestCase):
    def test_reason_markers_and_explicit_override(self):
        self.assertTrue(W.requires_manual_review("primary_screen_PASS_manual_next_stage"))
        self.assertTrue(W.requires_manual_review("primary_screen_NEAR_MISS_manual_next_stage"))
        self.assertTrue(W.requires_manual_review("fp16_micro_verdict_exists_manual_review_required"))
        self.assertTrue(W.requires_manual_review("primary_verdict_unreadable_manual_review_required"))
        self.assertFalse(W.requires_manual_review("primary_screen_failed_trigger"))
        self.assertFalse(W.requires_manual_review("primary_run_failed_before_verdict_trigger"))
        self.assertFalse(W.requires_manual_review("explicit_screen_variant:fp16_micro"))
        self.assertFalse(W.requires_manual_review("primary_default_no_prior_screen_verdict"))

    def test_select_variant_marks_pass_and_alt_verdict_as_manual_review(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            write_json(root / "a4_latency_r1" / "g18_screen" / "screen_verdict.json",
                       {"selected_verdict": "PASS", "attempts": []})
            v, reason = W.select_screen_variant({}, root, env={})
            self.assertEqual(v, "primary")
            self.assertTrue(W.requires_manual_review(reason))
            self.assertIn("manual_next_stage", reason)
            # Primary failed then an FP16 micro verdict already exists.
            write_json(root / "a4_latency_r2" / "g18_screen" / "screen_verdict.json",
                       {"selected_verdict": "FAIL", "attempts": []})
            write_json(root / "a4_latency_r3" / "g18_screen_fp16_micro" / "screen_verdict.json",
                       {"selected_verdict": "PASS", "attempts": []})
            v2, reason2 = W.select_screen_variant({}, root, env={})
            self.assertEqual(v2, "primary")
            self.assertTrue(W.requires_manual_review(reason2))
            self.assertIn("manual_review", reason2)
            # Unreadable primary verdict also fails closed to manual review.
            bad_root = root / "bad"
            p = bad_root / "a4_latency_r1" / "g18_screen" / "screen_verdict.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("{not json", encoding="utf-8")
            v3, reason3 = W.select_screen_variant({}, bad_root, env={})
            self.assertEqual(v3, "primary")
            self.assertTrue(W.requires_manual_review(reason3))
            self.assertEqual(reason3, "primary_verdict_unreadable_manual_review_required")

    def test_scout_manual_review_hold_helper_and_main_guard(self):
        self.assertIsNone(S.manual_review_hold({}))
        self.assertIsNone(S.manual_review_hold({"status": "CLAIMED", "session": "engawa-owned"}))
        self.assertEqual(
            S.manual_review_hold({"status": "BLOCKED_MANUAL_REVIEW",
                                  "manual_review_reason": "primary_screen_PASS_manual_next_stage"}),
            "primary_screen_PASS_manual_next_stage",
        )
        self.assertEqual(
            S.manual_review_hold({"manual_review_required": True}),
            "manual_review_required",
        )
        with tempfile.TemporaryDirectory() as td:
            out = write_json(Path(td) / "GPU_ACQUISITION.json", {
                "status": "BLOCKED_MANUAL_REVIEW",
                "manual_review_required": True,
                "manual_review_reason": "fp16_micro_verdict_exists_manual_review_required",
            })
            with mock.patch.object(S, "OUT", out), \
                 mock.patch.object(S, "usage", side_effect=AssertionError("scout must not query usage while held")), \
                 mock.patch.object(S, "wsl", side_effect=AssertionError("scout must not call colab while held")):
                S.main()
            saved = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "BLOCKED_MANUAL_REVIEW")


class TestWorkerManualReviewBlock(unittest.TestCase):
    def _run_blocked(self, verdict_path: Path, verdict_obj, reason_expected: str):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            data = td / "data"
            write_json(data / verdict_path, verdict_obj)
            status_p, acq_p = td / "status.json", td / "acq.json"
            stops = []
            acq = {"status": "AVAILABLE", "session": "engawa-test-owned", "gpu": "T4"}
            with mock.patch.object(W, "DATA", data), \
                 mock.patch.object(W, "STATUS_PATH", status_p), \
                 mock.patch.object(W, "ACQ_PATH", acq_p), \
                 mock.patch.object(W, "colab_stop_owned",
                                   side_effect=lambda s: stops.append(s) or {"still_active": False}), \
                 mock.patch.object(W.g18_launch_gate, "evaluate_launch_gate",
                                   side_effect=AssertionError("gate must not run")), \
                 mock.patch.object(W, "colab_usage", side_effect=AssertionError("usage must not run")), \
                 mock.patch.object(W, "colab_upload", side_effect=AssertionError("upload must not run")), \
                 mock.patch.object(W, "colab_exec_file", side_effect=AssertionError("exec must not run")):
                W.start_job(acq)
            status = json.loads(status_p.read_text(encoding="utf-8"))
            saved_acq = json.loads(acq_p.read_text(encoding="utf-8"))
            self.assertEqual(status["state"], "BLOCKED_MANUAL_REVIEW")
            self.assertTrue(status["manual_review_required"])
            self.assertIn(reason_expected, status["trigger_reason"])
            self.assertNotIn("uploads", status)
            self.assertEqual(status["stop_result"], {"still_active": False})
            self.assertEqual(stops, ["engawa-test-owned"])
            self.assertEqual(saved_acq["status"], "BLOCKED_MANUAL_REVIEW")
            self.assertTrue(saved_acq["manual_review_required"])
            self.assertIsNone(saved_acq["session"])
            self.assertIsNone(saved_acq["gpu"])

    def test_start_job_blocks_after_primary_pass_without_upload(self):
        self._run_blocked(
            Path("a4_latency_r1") / "g18_screen" / "screen_verdict.json",
            {"selected_verdict": "PASS", "attempts": []},
            "primary_screen_PASS_manual_next_stage",
        )

    def test_start_job_blocks_when_fp16_verdict_already_exists(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            data = td / "data"
            write_json(data / "a4_latency_r1" / "g18_screen" / "screen_verdict.json",
                       {"selected_verdict": "FAIL_EARLY_STOP", "attempts": []})
            write_json(data / "a4_latency_r2" / "g18_screen_fp16_micro" / "screen_verdict.json",
                       {"selected_verdict": "PASS", "attempts": []})
            status_p, acq_p = td / "status.json", td / "acq.json"
            acq = {"status": "AVAILABLE", "session": "engawa-test-owned", "gpu": "T4"}
            with mock.patch.object(W, "DATA", data), \
                 mock.patch.object(W, "STATUS_PATH", status_p), \
                 mock.patch.object(W, "ACQ_PATH", acq_p), \
                 mock.patch.object(W, "colab_stop_owned", return_value={"still_active": False}), \
                 mock.patch.object(W.g18_launch_gate, "evaluate_launch_gate",
                                   side_effect=AssertionError("gate must not run")), \
                 mock.patch.object(W, "colab_upload", side_effect=AssertionError("upload must not run")), \
                 mock.patch.object(W, "colab_exec_file", side_effect=AssertionError("exec must not run")):
                W.start_job(acq)
            status = json.loads(status_p.read_text(encoding="utf-8"))
            self.assertEqual(status["state"], "BLOCKED_MANUAL_REVIEW")
            self.assertEqual(status["trigger_reason"], "fp16_micro_verdict_exists_manual_review_required")
            self.assertNotIn("uploads", status)

    def test_start_job_blocks_unreadable_primary_verdict(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            data = td / "data"
            p = data / "a4_latency_r1" / "g18_screen" / "screen_verdict.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("{broken", encoding="utf-8")
            status_p, acq_p = td / "status.json", td / "acq.json"
            acq = {"status": "AVAILABLE", "session": "engawa-test-owned", "gpu": "T4"}
            with mock.patch.object(W, "DATA", data), \
                 mock.patch.object(W, "STATUS_PATH", status_p), \
                 mock.patch.object(W, "ACQ_PATH", acq_p), \
                 mock.patch.object(W, "colab_stop_owned", return_value={"still_active": False}), \
                 mock.patch.object(W, "colab_upload", side_effect=AssertionError("upload must not run")), \
                 mock.patch.object(W, "colab_exec_file", side_effect=AssertionError("exec must not run")):
                W.start_job(acq)
            status = json.loads(status_p.read_text(encoding="utf-8"))
            self.assertEqual(status["state"], "BLOCKED_MANUAL_REVIEW")
            self.assertEqual(status["trigger_reason"], "primary_verdict_unreadable_manual_review_required")

    def test_start_job_still_auto_selects_fp16_after_failed_primary(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            data = td / "data"
            write_json(data / "a4_latency_r1" / "g18_screen" / "screen_verdict.json",
                       {"selected_verdict": "FAIL_EARLY_STOP", "attempts": []})
            status_p, acq_p = td / "status.json", td / "acq.json"
            acq = {"status": "AVAILABLE", "session": "engawa-test-owned", "gpu": "T4"}
            gate_calls = []
            blocked_gate = {"ok": False, "gate_status": "BLOCKED_NO_OWNED_GPU_SLOT",
                            "checks": {}, "blocking_reasons": ["waiting_session_slot"]}
            with mock.patch.object(W, "DATA", data), \
                 mock.patch.object(W, "STATUS_PATH", status_p), \
                 mock.patch.object(W, "ACQ_PATH", acq_p), \
                 mock.patch.object(W, "run_launch_gate_check",
                                   side_effect=lambda acq, variant="primary": gate_calls.append(variant) or blocked_gate), \
                 mock.patch.object(W, "verify_prereg_pin", return_value=(True, W.EXPECTED_FP16_MICRO_SHA256)), \
                 mock.patch.object(W, "colab_stop_owned", return_value={"still_active": False}), \
                 mock.patch.object(W, "colab_upload", side_effect=AssertionError("upload must not run")), \
                 mock.patch.object(W, "colab_exec_file", side_effect=AssertionError("exec must not run")):
                W.start_job(acq)
            status = json.loads(status_p.read_text(encoding="utf-8"))
            self.assertEqual(gate_calls, ["fp16_micro"])
            self.assertEqual(status["state"], "BLOCKED_LAUNCH_GATE")
            self.assertEqual(status["screen_variant"], "fp16_micro")
            self.assertEqual(status["trigger_reason"], "primary_screen_failed_trigger")
            self.assertEqual(status["experiment_id"], M.EXPERIMENT_ID)


class TestStageCuCap(unittest.TestCase):
    def test_evaluate_stage_cu_cap_thresholds_and_fail_open(self):
        below = W.evaluate_stage_cu_cap(200.0, {"ok": True, "balance_cu": 199.4}, 1.0)
        self.assertEqual(below["used_cu"], 0.6)
        self.assertFalse(below["exceeded"])
        at = W.evaluate_stage_cu_cap(200.0, {"ok": True, "balance_cu": 199.0}, 1.0)
        self.assertEqual(at["used_cu"], 1.0)
        self.assertTrue(at["exceeded"])
        over = W.evaluate_stage_cu_cap(200.0, {"ok": True, "balance_cu": 198.2}, 1.0)
        self.assertEqual(over["used_cu"], 1.8)
        self.assertTrue(over["exceeded"])
        fail = W.evaluate_stage_cu_cap(200.0, {"ok": False, "balance_cu": None}, 1.0)
        self.assertIsNone(fail["used_cu"])
        self.assertFalse(fail["exceeded"])
        fail2 = W.evaluate_stage_cu_cap(None, {"ok": True, "balance_cu": 199.0}, 1.0)
        self.assertIsNone(fail2["used_cu"])
        self.assertFalse(fail2["exceeded"])
        fail3 = W.evaluate_stage_cu_cap(200.0, {"ok": True, "balance_cu": 199.0}, None)
        self.assertFalse(fail3["exceeded"])

    def test_poll_job_stops_when_stage_cu_cap_reached(self):
        status = {
            "schema": "engawa-a4-latency-run-status-v1", "state": "RUNNING",
            "session": "engawa-test-owned", "run_id": "lat_test_cu",
            "started_jst": W.now_iso(), "balance_before": 200.0, "stage_cu_cap": 1.0,
        }
        stops = []
        with mock.patch.object(W, "colab_usage", return_value={"ok": True, "balance_cu": 198.9}), \
             mock.patch.object(W, "probe_remote", side_effect=AssertionError("probe must not run after cap stop")), \
             mock.patch.object(W, "stop_and_finish",
                               side_effect=lambda st, acq, state, note="", probe=None: stops.append((st, state, note))):
            W.poll_job(status)
        self.assertEqual(len(stops), 1)
        self.assertEqual(stops[0][1], "STAGE_CU_CAP_EXCEEDED")
        self.assertIn("1.1", stops[0][2])
        self.assertTrue(status["last_cu_check"]["exceeded"])
        self.assertEqual(status["last_cu_check"]["used_cu"], 1.1)

    def test_poll_job_continues_under_cap_and_on_usage_failure(self):
        with tempfile.TemporaryDirectory() as td:
            status_p = Path(td) / "status.json"
            status = {
                "schema": "engawa-a4-latency-run-status-v1", "state": "RUNNING",
                "session": "engawa-test-owned", "run_id": "lat_test_ok",
                "started_jst": W.now_iso(), "balance_before": 200.0, "stage_cu_cap": 1.0,
            }
            with mock.patch.object(W, "STATUS_PATH", status_p), \
                 mock.patch.object(W, "colab_usage", return_value={"ok": True, "balance_cu": 199.5}), \
                 mock.patch.object(W, "probe_remote", return_value={"log_tail": "running", "pid_alive": True}), \
                 mock.patch.object(W, "stop_and_finish", side_effect=AssertionError("must not stop under cap")):
                W.poll_job(status)
            self.assertEqual(status["last_cu_check"]["used_cu"], 0.5)
            self.assertFalse(status["last_cu_check"]["exceeded"])
            self.assertEqual(status["state"], "RUNNING")
            # Transient usage failure fails open and keeps polling.
            status2 = dict(status)
            status2["last_cu_check"] = None
            with mock.patch.object(W, "STATUS_PATH", status_p), \
                 mock.patch.object(W, "colab_usage", return_value={"ok": False, "balance_cu": None}), \
                 mock.patch.object(W, "probe_remote", return_value={"log_tail": "running", "pid_alive": True}), \
                 mock.patch.object(W, "stop_and_finish", side_effect=AssertionError("must not stop on usage failure")):
                W.poll_job(status2)
            self.assertIsNone(status2["last_cu_check"]["used_cu"])
            self.assertFalse(status2["last_cu_check"]["exceeded"])

    def test_plan_and_status_carry_stage_cu_cap(self):
        primary = W.build_plan("r1", "T4", {"session": "engawa-owned"})
        fp16 = W.build_plan("r2", "T4", {"session": "engawa-owned"}, screen_variant="fp16_micro")
        self.assertEqual(primary["stage_cu_cap"], 1.0)
        self.assertEqual(fp16["stage_cu_cap"], 1.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

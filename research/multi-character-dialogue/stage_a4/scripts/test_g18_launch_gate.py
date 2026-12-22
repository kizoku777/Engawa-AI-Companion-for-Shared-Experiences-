#!/usr/bin/env python3
"""CPU-only tests for the offline G18 owned-GPU launch gate (no GPU/Colab/API)."""
from __future__ import annotations
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import g18_launch_gate as L
import g18_staged as G

NOW = "2026-12-23T04:05:00+09:00"


def write_json(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def make_research_fixture(root: Path, *, a2_start=100.0, a2_used=10.0, a3_used=5.0,
                          a3_final=85.0, attempt=0.5, e1_before=84.1, e1_after=82.9,
                          reported_total=None, reported_remaining=None,
                          ledger_balance=200.0, write_cu_log=True) -> Path:
    """Create a minimal research tree with consistent owned-spend sources."""
    write_json(root / "stage_a2" / "GPU_RESOURCE_LEDGER.json", {
        "cu_start": a2_start, "cu_end": a2_start - a2_used, "cu_used_total": a2_used,
    })
    write_json(root / "stage_a3" / "GPU_RESOURCE_LEDGER.json", {
        "final_balance_cu": a3_final, "a3_additional_cu": a3_used,
    })
    e1_delta = round(e1_before - e1_after, 2)
    owned = round(a2_used + a3_used + attempt + round(a3_final - attempt - e1_before, 2) + e1_delta, 2)
    if reported_total is None:
        reported_total = owned
    if reported_remaining is None:
        reported_remaining = round(80.0 - reported_total, 2)
    ledger = {
        "schema": "engawa-gpu-resource-ledger-v1",
        "budget": {"gpu_cu_total_cap": 80, "reserve_min_cu": 30},
        "usage": {
            "stage_a2_cu": a2_used,
            "stage_a3_cu": a3_used,
            "stage_a4_attempted_cu": attempt,
            "stage_a4_cu_attempted": attempt,
            "stage_a4_e1_gpu_cu": e1_delta,
            "total_used_cu": reported_total,
            "remaining_cu": reported_remaining,
        },
        "current_balance": {"balance_cu": ledger_balance},
        "stage_a4": {
            "cu_used": attempt,
            "sessions": [{"session": "engawa-mcd-a4e1", "cu_delta": attempt}],
        },
        "stage_a4_gpu": {
            "cu_used": e1_delta,
            "balance_before": e1_before,
            "balance_after": e1_after,
        },
    }
    ledger_path = write_json(root / "GPU_RESOURCE_LEDGER.json", ledger)
    if write_cu_log:
        log_path = root / "stage_a4" / "logs" / "cu_usage_log.jsonl"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(json.dumps({"balance_cu": e1_before, "note": "workflow cycle spend"}) + "\n",
                            encoding="utf-8")
    return ledger_path


class TestLaunchGate(unittest.TestCase):
    def write_json(self, path: Path, obj) -> Path:
        return write_json(path, obj)

    def fresh_acq(self, td: Path, **overrides) -> Path:
        payload = {
            "status": "AVAILABLE",
            "session": "engawa-scout-g4-1",
            "gpu": "G4",
            "acquired_at_jst": "2026-12-23T04:00:00+09:00",
            "checked_at_jst": "2026-12-23T04:00:00+09:00",
            "usage": {"balance_cu": 200.0, "active": 1},
        }
        payload.update(overrides)
        return self.write_json(td / "GPU_ACQUISITION.json", payload)

    def test_current_workspace_records_blocked_no_owned_slot_and_recomputed_budget(self):
        out = L.evaluate_launch_gate()
        self.assertEqual(out["status"], "BLOCKED_NO_OWNED_GPU_SLOT")
        self.assertEqual(out["schema"], "g18_launch_gate_v2")
        self.assertFalse(out["launch_allowed"])
        self.assertFalse(out["gpu_used"])
        self.assertFalse(out["research_evidence"])
        self.assertTrue(out["preregistration"]["pin_ok"])
        self.assertEqual(out["preregistration"]["actual_sha256"], G.EXPECTED_PREREG_V2_SHA256)
        self.assertTrue(out["checks"]["plan_counts_ok"])
        self.assertEqual(out["plans"], {"screen_primary": 34, "screen_smoke": 2, "screen_gate": 32,
                                        "expand": 150, "e2": 56})
        self.assertFalse(out["acquisition"]["owned_slot_present"])
        self.assertIn("waiting_session_slot", out["blocking_reasons"])
        self.assertTrue(out["budget"]["spend_recompute_ok"])
        self.assertEqual(out["budget"]["recomputed_owned_cu"], 14.19)
        self.assertEqual(out["budget"]["owned_room_cu"], 65.81)
        self.assertTrue(out["budget"]["cap_ok"])
        self.assertTrue(out["budget"]["reserve_ok"])
        self.assertTrue(out["checks"]["budget_reserve_ok"])
        self.assertGreaterEqual(out["budget"]["min_account_balance_cu"], 30.0)

    def test_fresh_available_owned_slot_is_ready(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            acq = self.fresh_acq(td)
            out = L.evaluate_launch_gate(acquisition_path=acq, now_jst=NOW)
            self.assertEqual(out["status"], "READY_FOR_OWNED_GPU_LAUNCH")
            self.assertTrue(out["launch_allowed"])
            self.assertTrue(out["acquisition"]["owned_slot_present"])
            self.assertTrue(out["checks"]["acquisition_fresh"])
            self.assertEqual(out["acquisition"]["acquired_age_seconds"], 300.0)
            self.assertFalse(out["gpu_used"])

    def test_missing_session_or_waiting_slot_is_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            for payload in (
                {"status": "WAITING_SESSION_SLOT", "session": None, "gpu": None},
                {"status": "AVAILABLE", "session": None, "gpu": "G4", "acquired_at_jst": "2026-12-23T04:00:00+09:00"},
                {"status": "AVAILABLE", "session": "engawa-scout-g4-1", "gpu": None, "acquired_at_jst": "2026-12-23T04:00:00+09:00"},
                {"status": "AVAILABLE", "session": "foreign-session", "gpu": "G4", "acquired_at_jst": "2026-12-23T04:00:00+09:00"},
                {"status": "EXPIRED_AND_STOPPED", "session": None, "gpu": None},
                {"status": "CLAIMED", "session": "engawa-scout-g4-1", "gpu": "G4", "acquired_at_jst": "2026-12-23T04:00:00+09:00"},
            ):
                acq = self.write_json(td / "acq.json", payload)
                out = L.evaluate_launch_gate(acquisition_path=acq, now_jst=NOW)
                self.assertFalse(out["launch_allowed"], payload)
                self.assertIn(out["status"], ("BLOCKED_NO_OWNED_GPU_SLOT", "BLOCKED_OWNED_SLOT_ALREADY_CLAIMED"), payload)
                self.assertFalse(out["gpu_used"])

    def test_stale_future_or_untimestamped_available_slot_is_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            # age 1200s is at the inclusive limit (fresh); 1201s is stale.
            acq = self.fresh_acq(td, acquired_at_jst="2026-12-23T03:45:00+09:00")
            out = L.evaluate_launch_gate(acquisition_path=acq, now_jst=NOW)
            self.assertEqual(out["status"], "READY_FOR_OWNED_GPU_LAUNCH")
            acq_stale = self.fresh_acq(td, acquired_at_jst="2026-12-23T03:44:59+09:00")
            out2 = L.evaluate_launch_gate(acquisition_path=acq_stale, now_jst=NOW)
            self.assertEqual(out2["status"], "BLOCKED_STALE_ACQUISITION")
            self.assertFalse(out2["launch_allowed"])
            self.assertFalse(out2["checks"]["acquisition_fresh"])
            self.assertIn("acquisition_stale_or_future_or_missing_timestamp", out2["blocking_reasons"])
            # Missing timestamp fails closed.
            acq_missing = self.fresh_acq(td, acquired_at_jst=None, checked_at_jst=None)
            out3 = L.evaluate_launch_gate(acquisition_path=acq_missing, now_jst=NOW)
            self.assertEqual(out3["status"], "BLOCKED_STALE_ACQUISITION")
            # Acquisition timestamp in the far future fails closed; minor skew accepted.
            acq_future = self.fresh_acq(td, acquired_at_jst="2026-12-23T05:00:00+09:00")
            self.assertEqual(L.evaluate_launch_gate(acquisition_path=acq_future, now_jst=NOW)["status"],
                             "BLOCKED_STALE_ACQUISITION")
            acq_skew = self.fresh_acq(td, acquired_at_jst="2026-12-23T04:06:00+09:00")
            self.assertEqual(L.evaluate_launch_gate(acquisition_path=acq_skew, now_jst=NOW)["status"],
                             "READY_FOR_OWNED_GPU_LAUNCH")

    def test_check_captures_fresh_timestamp_for_available_without_acquired_at(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            acq = self.fresh_acq(td, acquired_at_jst=None, checked_at_jst="2026-12-23T04:04:00+09:00")
            out = L.evaluate_launch_gate(acquisition_path=acq, now_jst=NOW)
            self.assertEqual(out["status"], "READY_FOR_OWNED_GPU_LAUNCH")
            self.assertEqual(out["acquisition"]["freshness_timestamp_source"], "checked_at_jst")
            self.assertEqual(out["acquisition"]["acquired_age_seconds"], 60.0)

    def test_prereg_tamper_plan_mismatch_and_budget_cap_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            bad_prereg = td / "g18_staged_preregistration_v2.json"
            bad_prereg.write_bytes(G.DEFAULT_PREREG.read_bytes() + b"\n")
            acq = self.fresh_acq(td)
            out = L.evaluate_launch_gate(prereg_path=bad_prereg, acquisition_path=acq, now_jst=NOW)
            self.assertEqual(out["status"], "BLOCKED_PREREG_HASH_MISMATCH")
            self.assertFalse(out["preregistration"]["pin_ok"])
            self.assertFalse(out["launch_allowed"])
            with mock.patch.object(G, "build_expand_plan", return_value=[]):
                out_plan = L.evaluate_launch_gate(acquisition_path=acq, now_jst=NOW)
            self.assertEqual(out_plan["status"], "BLOCKED_PLAN_COUNT_MISMATCH")
            self.assertFalse(out_plan["checks"]["plan_counts_ok"])
            self.assertFalse(out_plan["launch_allowed"])
            ledger = self.write_json(td / "ledger.json", {
                "usage": {"total_used_cu": 80.0, "remaining_cu": 0.0},
                "current_balance": {"balance_cu": 200.0},
            })
            out2 = L.evaluate_launch_gate(acquisition_path=acq, ledger_path=ledger, now_jst=NOW)
            self.assertEqual(out2["status"], "BLOCKED_BUDGET")
            self.assertFalse(out2["launch_allowed"])

    def test_recomputed_owned_spend_ignores_reported_unowned_drift(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            acq = self.fresh_acq(td)
            # True owned spend 17.1; reported total 19.0 includes 1.9 drift.
            ledger = make_research_fixture(td / "r", reported_total=19.0, reported_remaining=61.0)
            out = L.evaluate_launch_gate(acquisition_path=acq, ledger_path=ledger, now_jst=NOW)
            self.assertEqual(out["status"], "READY_FOR_OWNED_GPU_LAUNCH")
            self.assertTrue(out["budget"]["spend_recompute_ok"])
            self.assertEqual(out["budget"]["recomputed_owned_cu"], 17.1)
            self.assertEqual(out["budget"]["reported_minus_recomputed_cu"], 1.9)
            self.assertEqual(out["budget"]["owned_room_cu"], 62.9)
            self.assertTrue(out["budget"]["cap_ok"])
            self.assertTrue(out["budget"]["reserve_ok"])

    def test_budget_reserve_and_cap_and_unverifiable_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            acq = self.fresh_acq(td)
            # Owned spend 55 -> 25 CU room, below the 30 CU reserve.
            ledger_reserve = make_research_fixture(
                td / "r_reserve", a2_start=120.0, a2_used=30.0, a3_used=10.0, a3_final=80.0,
                attempt=5.0, e1_before=75.0, e1_after=65.0, reported_total=55.0, reported_remaining=25.0,
            )
            out = L.evaluate_launch_gate(acquisition_path=acq, ledger_path=ledger_reserve, now_jst=NOW)
            self.assertEqual(out["status"], "BLOCKED_BUDGET")
            self.assertTrue(out["budget"]["cap_ok"])
            self.assertFalse(out["budget"]["reserve_room_ok"])
            self.assertFalse(out["budget"]["reserve_ok"])
            self.assertIn("owned_room_below_30_reserve", out["blocking_reasons"])
            self.assertFalse(out["launch_allowed"])
            # Owned spend 80 -> cap reached.
            ledger_cap = make_research_fixture(
                td / "r_cap", a2_start=150.0, a2_used=50.0, a3_used=10.0, a3_final=90.0,
                attempt=5.0, e1_before=85.0, e1_after=70.0, reported_total=80.0, reported_remaining=0.0,
            )
            out_cap = L.evaluate_launch_gate(acquisition_path=acq, ledger_path=ledger_cap, now_jst=NOW)
            self.assertEqual(out_cap["status"], "BLOCKED_BUDGET")
            self.assertFalse(out_cap["budget"]["cap_ok"])
            self.assertIn("gpu_cap_80_exceeded", out_cap["blocking_reasons"])
            # Account balance below 30 CU reserve.
            ledger_lowbal = make_research_fixture(td / "r_lowbal", ledger_balance=29.99)
            out_low = L.evaluate_launch_gate(acquisition_path=acq, ledger_path=ledger_lowbal, now_jst=NOW)
            self.assertEqual(out_low["status"], "BLOCKED_BUDGET")
            self.assertFalse(out_low["budget"]["reserve_balance_ok"])
            # Inconsistent primary sources fail as unverifiable.
            ledger_bad = make_research_fixture(td / "r_bad", a2_start=101.0)
            out_bad = L.evaluate_launch_gate(acquisition_path=acq, ledger_path=ledger_bad, now_jst=NOW)
            self.assertEqual(out_bad["status"], "BLOCKED_BUDGET_UNVERIFIABLE")
            self.assertFalse(out_bad["checks"]["spend_recompute_ok"])
            self.assertIn("owned_component_chain_mismatch", out_bad["budget"]["spend_recompute_errors"])

    def test_cli_writes_artifact_and_marks_non_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = Path(td) / "readiness.json"
            r = subprocess.run(
                [sys.executable, str(HERE / "g18_launch_gate.py"), "--out", str(out_path)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            self.assertEqual(data["status"], "BLOCKED_NO_OWNED_GPU_SLOT")
            self.assertTrue(out_path.exists())
            saved = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "BLOCKED_NO_OWNED_GPU_SLOT")
            self.assertEqual(saved["schema"], "g18_launch_gate_v2")
            self.assertFalse(saved["launch_allowed"])


class TestWorkerLaunchGateWiring(unittest.TestCase):
    EXPECTED = "7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c"

    def ready_gate(self):
        return {
            "status": "READY_FOR_OWNED_GPU_LAUNCH",
            "launch_allowed": True,
            "checks": {
                "pin_ok": True, "plan_counts_ok": True, "spend_recompute_ok": True,
                "budget_cap_ok": True, "budget_reserve_ok": True,
                "acquisition_fresh": True, "owned_slot_present": True,
            },
            "blocking_reasons": [],
            "preregistration": {
                "expected_sha256": self.EXPECTED,
                "actual_sha256": self.EXPECTED,
                "pin_ok": True,
            },
            "acquisition": {
                "status": "AVAILABLE", "session": "engawa-test-owned", "gpu": "T4",
                "owned_slot_present": True, "fresh": True, "acquired_age_seconds": 12.0,
                "freshness_timestamp_source": "acquired_at_jst",
            },
            "budget": {
                "gpu_cap_cu": 80.0, "reserve_min_cu": 30.0, "recomputed_owned_cu": 14.19,
                "owned_room_cu": 65.81, "min_account_balance_cu": 250.0,
                "cap_ok": True, "reserve_ok": True,
            },
            "plans": {"screen_primary": 34, "screen_smoke": 2, "screen_gate": 32,
                      "expand": 150, "e2": 56},
            "generated_jst": NOW,
        }

    def test_worker_gate_check_current_workspace_is_not_ready(self):
        import a4_gpu_worker as W
        res = W.run_launch_gate_check({"session": "engawa-not-on-disk"})
        self.assertFalse(res["ok"])
        self.assertEqual(res["gate_status"], "BLOCKED_NO_OWNED_GPU_SLOT")
        self.assertTrue(res["pin_verified"])
        self.assertEqual(res["pin_sha256"], self.EXPECTED)
        self.assertFalse(res["acquisition"]["owned_slot_present"])
        self.assertFalse(res["acquisition"]["fresh"])

    def test_worker_start_job_blocks_before_any_upload_when_gate_not_ready(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            status_p, acq_p = td / "status.json", td / "acq.json"
            stopped = []
            import a4_gpu_worker as W
            acq = {"status": "AVAILABLE", "session": "engawa-test-owned", "gpu": "T4"}
            with mock.patch.object(W, "STATUS_PATH", status_p), \
                 mock.patch.object(W, "ACQ_PATH", acq_p), \
                 mock.patch.object(W, "colab_stop_owned", side_effect=lambda s: stopped.append(s) or {"still_active": False}), \
                 mock.patch.object(W, "colab_upload", side_effect=AssertionError("upload must not run")), \
                 mock.patch.object(W, "colab_exec_file", side_effect=AssertionError("exec must not run")), \
                 mock.patch.object(W, "colab_usage", side_effect=AssertionError("usage must not run")):
                W.start_job(acq)
            status = json.loads(status_p.read_text(encoding="utf-8"))
            saved_acq = json.loads(acq_p.read_text(encoding="utf-8"))
            self.assertEqual(status["state"], "BLOCKED_LAUNCH_GATE")
            self.assertEqual(status["gate_status"], "BLOCKED_NO_OWNED_GPU_SLOT")
            self.assertFalse(status["launch_gate"]["ok"])
            self.assertNotIn("uploads", status)
            self.assertEqual(stopped, ["engawa-test-owned"])
            self.assertEqual(saved_acq["status"], "BLOCKED_LAUNCH_GATE")
            self.assertIsNone(saved_acq["session"])

    def test_worker_start_job_blocks_when_acquisition_stale_gate(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            status_p, acq_p = td / "status.json", td / "acq.json"
            stale_gate = self.ready_gate()
            stale_gate.update({"status": "BLOCKED_STALE_ACQUISITION", "launch_allowed": False,
                               "checks": {**stale_gate["checks"], "acquisition_fresh": False}})
            import a4_gpu_worker as W
            acq = {"status": "AVAILABLE", "session": "engawa-test-owned", "gpu": "T4"}
            with mock.patch.object(W, "STATUS_PATH", status_p), \
                 mock.patch.object(W, "ACQ_PATH", acq_p), \
                 mock.patch.object(W.g18_launch_gate, "evaluate_launch_gate", return_value=stale_gate), \
                 mock.patch.object(W, "verify_prereg_pin", return_value=(True, self.EXPECTED)), \
                 mock.patch.object(W, "colab_stop_owned", return_value={"still_active": False}), \
                 mock.patch.object(W, "colab_upload", side_effect=AssertionError("upload must not run")), \
                 mock.patch.object(W, "colab_exec_file", side_effect=AssertionError("exec must not run")), \
                 mock.patch.object(W, "colab_usage", side_effect=AssertionError("usage must not run")):
                W.start_job(acq)
            status = json.loads(status_p.read_text(encoding="utf-8"))
            self.assertEqual(status["state"], "BLOCKED_LAUNCH_GATE")
            self.assertEqual(status["gate_status"], "BLOCKED_STALE_ACQUISITION")
            self.assertNotIn("uploads", status)

    def test_worker_start_job_tampered_prereg_fails_before_colab(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            status_p, acq_p = td / "status.json", td / "acq.json"
            tampered = td / "g18_staged_preregistration_v2.json"
            tampered.write_bytes(G.DEFAULT_PREREG.read_bytes() + b"\n")
            import a4_gpu_worker as W
            acq = {"status": "AVAILABLE", "session": "engawa-test-owned", "gpu": "T4"}
            with mock.patch.object(W, "STATUS_PATH", status_p), \
                 mock.patch.object(W, "ACQ_PATH", acq_p), \
                 mock.patch.object(W, "PREREG_V2_PATH", tampered), \
                 mock.patch.object(W.g18_launch_gate, "evaluate_launch_gate", return_value=self.ready_gate()), \
                 mock.patch.object(W, "colab_stop_owned", return_value={"still_active": False}), \
                 mock.patch.object(W, "colab_upload", side_effect=AssertionError("upload must not run")), \
                 mock.patch.object(W, "colab_exec_file", side_effect=AssertionError("exec must not run")), \
                 mock.patch.object(W, "colab_usage", side_effect=AssertionError("usage must not run")):
                W.start_job(acq)
            status = json.loads(status_p.read_text(encoding="utf-8"))
            self.assertEqual(status["state"], "FAILED_PREREG_HASH_MISMATCH")
            self.assertNotEqual(status["actual_prereg_sha256"], self.EXPECTED)
            self.assertNotIn("uploads", status)

    def test_worker_start_job_verifies_pin_at_launch_after_uploads(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            status_p, acq_p = td / "status.json", td / "acq.json"
            uploads, execs, stops = [], [], []
            import a4_gpu_worker as W
            acq = {"status": "AVAILABLE", "session": "engawa-test-owned", "gpu": "T4"}
            def fake_exec(session, local_script, timeout_s=45):
                text = Path(local_script).read_text(encoding="utf-8")
                execs.append(Path(local_script).name)
                if "makedirs" in text:
                    return "REMOTE_DIRS_READY", 0, False
                if "LAUNCHED_PID" in text:
                    return "LAUNCHED_PID 12345", 0, False
                return "", 0, False
            with mock.patch.object(W, "STATUS_PATH", status_p), \
                 mock.patch.object(W, "ACQ_PATH", acq_p), \
                 mock.patch.object(W.g18_launch_gate, "evaluate_launch_gate", return_value=self.ready_gate()), \
                 mock.patch.object(W, "verify_prereg_pin", side_effect=[
                     (True, self.EXPECTED), (True, self.EXPECTED), (False, "tampered-at-launch")]), \
                 mock.patch.object(W, "colab_stop_owned", side_effect=lambda s: stops.append(s) or {"still_active": False}), \
                 mock.patch.object(W, "colab_usage", return_value={"ok": True, "balance_cu": 200.0}), \
                 mock.patch.object(W, "ledger_budget", return_value=(14.19, 65.81)), \
                 mock.patch.object(W, "colab_sessions", return_value=["engawa-test-owned"]), \
                 mock.patch.object(W, "colab_upload", side_effect=lambda s, p, r: uploads.append((str(p), r)) or {"rc": 0}), \
                 mock.patch.object(W, "colab_exec_file", side_effect=fake_exec):
                W.start_job(acq)
            status = json.loads(status_p.read_text(encoding="utf-8"))
            saved_acq = json.loads(acq_p.read_text(encoding="utf-8"))
            self.assertEqual(status["state"], "FAILED_PREREG_HASH_MISMATCH")
            self.assertEqual(status["actual_prereg_sha256"], "tampered-at-launch")
            self.assertGreater(len(uploads), 0)
            self.assertEqual(len(execs), 1)  # setup only; no LAUNCHED_PID exec
            self.assertEqual(stops, ["engawa-test-owned"])
            self.assertEqual(saved_acq["status"], "FAILED_PREREG_HASH_MISMATCH")

    def test_worker_start_job_ready_gate_uploads_and_launches(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            status_p, acq_p = td / "status.json", td / "acq.json"
            uploads, execs = [], []
            import a4_gpu_worker as W
            acq = {"status": "AVAILABLE", "session": "engawa-test-owned", "gpu": "T4"}
            def fake_exec(session, local_script, timeout_s=45):
                text = Path(local_script).read_text(encoding="utf-8")
                execs.append(Path(local_script).name)
                if "makedirs" in text:
                    return "REMOTE_DIRS_READY", 0, False
                if "LAUNCHED_PID" in text:
                    return "LAUNCHED_PID 12345", 0, False
                return "", 0, False
            with mock.patch.object(W, "STATUS_PATH", status_p), \
                 mock.patch.object(W, "ACQ_PATH", acq_p), \
                 mock.patch.object(W.g18_launch_gate, "evaluate_launch_gate", return_value=self.ready_gate()), \
                 mock.patch.object(W, "verify_prereg_pin", return_value=(True, self.EXPECTED)), \
                 mock.patch.object(W, "colab_usage", return_value={"ok": True, "balance_cu": 200.0}), \
                 mock.patch.object(W, "ledger_budget", return_value=(14.19, 65.81)), \
                 mock.patch.object(W, "colab_sessions", return_value=["engawa-test-owned"]), \
                 mock.patch.object(W, "colab_upload", side_effect=lambda s, p, r: uploads.append((str(p), r)) or {"rc": 0}), \
                 mock.patch.object(W, "colab_exec_file", side_effect=fake_exec):
                W.start_job(acq)
            status = json.loads(status_p.read_text(encoding="utf-8"))
            saved_acq = json.loads(acq_p.read_text(encoding="utf-8"))
            self.assertEqual(status["state"], "RUNNING")
            self.assertEqual(status["remote_pid"], 12345)
            self.assertTrue(status["launch_gate"]["ok"])
            self.assertTrue(status["preregistration_sha256_verified_at_launch"])
            self.assertEqual(saved_acq["status"], "CLAIMED")
            self.assertEqual(saved_acq["session"], "engawa-test-owned")
            self.assertGreater(len(uploads), 0)
            self.assertTrue(any(r.endswith("/g18_staged_preregistration_v2.json") for _, r in uploads))
            self.assertEqual(len(execs), 2)
            # Plan remains the frozen staged screen only.
            self.assertEqual([c["name"] for c in status["plan"]["commands"]], ["g18_screen"])
            launch_args = status["plan"]["commands"][0]["args"]
            self.assertEqual(launch_args[launch_args.index("--expected-prereg-sha256") + 1], self.EXPECTED)


if __name__ == "__main__":
    unittest.main(verbosity=2)

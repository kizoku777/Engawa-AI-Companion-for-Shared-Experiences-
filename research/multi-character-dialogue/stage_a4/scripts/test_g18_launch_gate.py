#!/usr/bin/env python3
"""CPU-only tests for the offline G18 owned-GPU launch gate (no GPU/Colab/API)."""
from __future__ import annotations
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import g18_launch_gate as L
import g18_staged as G


class TestLaunchGate(unittest.TestCase):
    def write_json(self, path: Path, obj) -> Path:
        path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path

    def test_current_workspace_records_blocked_no_owned_slot(self):
        out = L.evaluate_launch_gate()
        self.assertEqual(out["status"], "BLOCKED_NO_OWNED_GPU_SLOT")
        self.assertFalse(out["launch_allowed"])
        self.assertFalse(out["gpu_used"])
        self.assertFalse(out["research_evidence"])
        self.assertTrue(out["preregistration"]["pin_ok"])
        self.assertEqual(out["plans"]["screen_primary"], 34)
        self.assertEqual(out["plans"]["screen_smoke"], 2)
        self.assertEqual(out["plans"]["screen_gate"], 32)
        self.assertEqual(out["plans"]["expand"], 150)
        self.assertEqual(out["plans"]["e2"], 56)
        self.assertFalse(out["acquisition"]["owned_slot_present"])

    def test_available_owned_slot_is_ready(self):
        with tempfile.TemporaryDirectory() as td:
            acq = self.write_json(Path(td) / "GPU_ACQUISITION.json", {
                "status": "AVAILABLE", "session": "engawa-scout-g4-1", "gpu": "G4",
                "checked_at_jst": "2026-12-23T04:00:00+09:00",
            })
            out = L.evaluate_launch_gate(acquisition_path=acq)
            self.assertEqual(out["status"], "READY_FOR_OWNED_GPU_LAUNCH")
            self.assertTrue(out["launch_allowed"])
            self.assertTrue(out["acquisition"]["owned_slot_present"])
            self.assertFalse(out["gpu_used"])

    def test_missing_session_or_waiting_slot_is_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            for payload in (
                {"status": "WAITING_SESSION_SLOT", "session": None, "gpu": None},
                {"status": "AVAILABLE", "session": None, "gpu": "G4"},
                {"status": "AVAILABLE", "session": "engawa-scout-g4-1", "gpu": None},
                {"status": "EXPIRED_AND_STOPPED", "session": None, "gpu": None},
                {"status": "CLAIMED", "session": "engawa-scout-g4-1", "gpu": "G4"},
            ):
                acq = self.write_json(Path(td) / "acq.json", payload)
                out = L.evaluate_launch_gate(acquisition_path=acq)
                self.assertFalse(out["launch_allowed"], payload)
                self.assertIn(out["status"], ("BLOCKED_NO_OWNED_GPU_SLOT", "BLOCKED_OWNED_SLOT_ALREADY_CLAIMED"))
                self.assertFalse(out["gpu_used"])

    def test_prereg_tamper_and_budget_cap_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            bad_prereg = td / "g18_staged_preregistration_v2.json"
            bad_prereg.write_bytes(G.DEFAULT_PREREG.read_bytes() + b"\n")
            acq = self.write_json(td / "acq.json", {"status": "AVAILABLE", "session": "s", "gpu": "G4"})
            out = L.evaluate_launch_gate(prereg_path=bad_prereg, acquisition_path=acq)
            self.assertEqual(out["status"], "BLOCKED_PREREG_HASH_MISMATCH")
            self.assertFalse(out["preregistration"]["pin_ok"])
            self.assertFalse(out["launch_allowed"])
            ledger = self.write_json(td / "ledger.json", {"usage": {"total_used_cu": 80.0, "remaining_cu": 0.0}})
            out2 = L.evaluate_launch_gate(acquisition_path=acq, ledger_path=ledger)
            self.assertEqual(out2["status"], "BLOCKED_BUDGET")
            self.assertFalse(out2["launch_allowed"])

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
            self.assertEqual(json.loads(out_path.read_text(encoding="utf-8"))["status"],
                             "BLOCKED_NO_OWNED_GPU_SLOT")


if __name__ == "__main__":
    unittest.main(verbosity=2)

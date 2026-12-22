#!/usr/bin/env python3
"""CPU-only tests for wiring the pre-registered FP16 micro-screen alternative.

No GPU, no Colab call, no model weights, no paid API. All fake Colab/engine
fixtures live in temporary directories and are never research evidence.
"""
from __future__ import annotations
import json
import os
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
import g18_fp16_micro as M
import a4_gpu_worker as W
import a4_remote_driver as D

NOW = "2026-12-23T04:05:00+09:00"
ALT_SHA = "8b13a75a35c65f7d2ec1e49af6a7ab1ed8325f2074759240e7dc545c9b034b8a"


def write_json(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def fresh_acq(td: Path) -> Path:
    return write_json(td / "GPU_ACQUISITION.json", {
        "status": "AVAILABLE",
        "session": "engawa-scout-g4-1",
        "gpu": "G4",
        "acquired_at_jst": "2026-12-23T04:00:00+09:00",
        "checked_at_jst": "2026-12-23T04:00:00+09:00",
        "usage": {"balance_cu": 200.0, "active": 1},
    })


def ready_alt_gate() -> dict:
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
            "expected_sha256": ALT_SHA,
            "actual_sha256": ALT_SHA,
            "pin_ok": True,
            "frozen_v2_unchanged": True,
            "design_ok": True,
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
        "plans": {"smoke": 2, "gate": 24, "total": 26},
        "generated_jst": NOW,
    }


class TestFp16LaunchGate(unittest.TestCase):
    def test_fp16_gate_current_workspace_blocked_with_alt_pin_and_counts(self):
        out = L.evaluate_launch_gate(screen_variant="fp16_micro")
        self.assertEqual(out["schema"], "g18_launch_gate_fp16_micro_v1")
        self.assertEqual(out["experiment_id"], "A4-LAT-GPU-SCREEN-FP16-MICRO-001")
        self.assertEqual(out["screen_variant"], "fp16_micro")
        self.assertEqual(out["status"], "BLOCKED_NO_OWNED_GPU_SLOT")
        self.assertFalse(out["launch_allowed"])
        self.assertFalse(out["gpu_used"])
        self.assertFalse(out["research_evidence"])
        self.assertTrue(out["checks"]["pin_ok"])
        self.assertTrue(out["checks"]["plan_counts_ok"])
        self.assertEqual(out["preregistration"]["actual_sha256"], ALT_SHA)
        self.assertEqual(out["preregistration"]["expected_sha256"], ALT_SHA)
        self.assertEqual(out["preregistration"]["design_errors"], [])
        self.assertTrue(out["preregistration"]["frozen_v2_unchanged"])
        self.assertEqual(out["preregistration"]["frozen_v2_sha256_expected"], G.EXPECTED_PREREG_V2_SHA256)
        self.assertEqual(out["plans"], {"smoke": 2, "gate": 24, "total": 26})
        self.assertEqual(out["required_plans"], {"smoke": 2, "gate": 24, "total": 26})
        self.assertTrue(out["budget"]["spend_recompute_ok"])
        self.assertEqual(out["budget"]["recomputed_owned_cu"], 14.19)
        self.assertIn("waiting_session_slot", out["blocking_reasons"])

    def test_fp16_gate_fresh_owned_slot_ready(self):
        with tempfile.TemporaryDirectory() as td:
            acq = fresh_acq(Path(td))
            out = L.evaluate_launch_gate(acquisition_path=acq, now_jst=NOW, screen_variant="fp16_micro")
        self.assertEqual(out["status"], "READY_FOR_OWNED_GPU_LAUNCH")
        self.assertTrue(out["launch_allowed"])
        self.assertTrue(out["checks"]["acquisition_fresh"])
        self.assertIn("A4-LAT-GPU-SCREEN-FP16-MICRO-001", out["next_action"])
        self.assertIn("wall<=420s", out["next_action"])
        self.assertIn("stage CU<=1.0", out["next_action"])

    def test_fp16_gate_tampered_prereg_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            acq = fresh_acq(Path(td))
            bad = Path(td) / "g18_fp16_micro_preregistration.json"
            bad.write_bytes(M.DEFAULT_PREREG.read_bytes() + b"\n")
            out = L.evaluate_launch_gate(prereg_path=bad, acquisition_path=acq,
                                         now_jst=NOW, screen_variant="fp16_micro")
        self.assertEqual(out["status"], "BLOCKED_PREREG_HASH_MISMATCH")
        self.assertFalse(out["launch_allowed"])
        self.assertFalse(out["checks"]["pin_ok"])
        self.assertIn("prereg_sha256_mismatch", out["blocking_reasons"])

    def test_fp16_gate_detects_frozen_v2_change(self):
        with tempfile.TemporaryDirectory() as td:
            acq = fresh_acq(Path(td))
            bad_v2 = Path(td) / "g18_staged_preregistration_v2.json"
            bad_v2.write_bytes(G.DEFAULT_PREREG.read_bytes() + b"\n")
            with mock.patch.object(L.G, "DEFAULT_PREREG", bad_v2):
                out = L.evaluate_launch_gate(acquisition_path=acq, now_jst=NOW, screen_variant="fp16_micro")
        self.assertEqual(out["status"], "BLOCKED_PREREG_HASH_MISMATCH")
        self.assertFalse(out["preregistration"]["frozen_v2_unchanged"])
        self.assertIn("frozen_v2_sha256_changed", out["blocking_reasons"])

    def test_fp16_gate_cli_writes_artifact_without_colab(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = Path(td) / "gate.json"
            r = subprocess.run(
                [sys.executable, str(HERE / "g18_launch_gate.py"),
                 "--screen-variant", "fp16_micro", "--now-jst", NOW, "--out", str(out_path)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            saved = json.loads(out_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["schema"], "g18_launch_gate_fp16_micro_v1")
        self.assertEqual(saved["preregistration"]["actual_sha256"], ALT_SHA)
        self.assertEqual(saved["plans"], {"smoke": 2, "gate": 24, "total": 26})
        self.assertFalse(saved["gpu_used"])


class TestVariantSelectionAndPlan(unittest.TestCase):
    def test_select_variant_default_and_failed_primary_trigger(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            v, reason = W.select_screen_variant({}, root, env={})
            self.assertEqual(v, "primary")
            self.assertIn("no_prior_screen_verdict", reason)
            write_json(root / "a4_latency_r1" / "g18_screen" / "screen_verdict.json",
                       {"selected_verdict": "FAIL_EARLY_STOP", "attempts": []})
            v, reason = W.select_screen_variant({}, root, env={})
            self.assertEqual(v, "fp16_micro")
            self.assertEqual(reason, "primary_screen_failed_trigger")
            # Once an FP16 micro verdict exists, do not auto-chain blindly.
            write_json(root / "a4_latency_r2" / "g18_screen_fp16_micro" / "screen_verdict.json",
                       {"selected_verdict": "PASS", "attempts": []})
            v, reason = W.select_screen_variant({}, root, env={})
            self.assertEqual(v, "primary")
            self.assertIn("manual_review", reason)

    def test_select_variant_pass_and_explicit_overrides(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            write_json(root / "a4_latency_r1" / "g18_screen" / "screen_verdict.json",
                       {"selected_verdict": "PASS", "attempts": []})
            v, reason = W.select_screen_variant({}, root, env={})
            self.assertEqual(v, "primary")
            self.assertIn("PASS", reason)
            v, reason = W.select_screen_variant({"screen_variant": "fp16_micro"}, root, env={})
            self.assertEqual(v, "fp16_micro")
            self.assertIn("explicit", reason)
            v, reason = W.select_screen_variant({}, root, env={"G18_SCREEN_VARIANT": "fp16_micro"})
            self.assertEqual(v, "fp16_micro")

    def test_fp16_plan_command_and_no_quantization_flag(self):
        plan = W.build_plan("run1", "T4", {"session": "engawa-owned"},
                            screen_variant="fp16_micro", trigger_reason="primary_screen_failed_trigger")
        self.assertEqual(plan["screen_variant"], "fp16_micro")
        self.assertEqual(plan["experiment_id"], M.EXPERIMENT_ID)
        self.assertEqual(plan["trigger_reason"], "primary_screen_failed_trigger")
        self.assertEqual(plan["models"], [M.PRIMARY_MODEL])
        self.assertEqual(plan["fallback_models"], [M.FALLBACK_MODEL])
        self.assertEqual(plan["attempt_dirs"],
                         ["attempt_0_Qwen25_15B_Instruct", "attempt_1_Qwen25_05B_Instruct"])
        self.assertEqual(len(plan["commands"]), 1)
        c = plan["commands"][0]
        self.assertEqual(c["name"], "g18_screen_fp16_micro")
        self.assertEqual(c["script"], "run_a4_g18_fp16_micro.py")
        self.assertEqual(c["out_dir"], "g18_screen_fp16_micro")
        self.assertNotIn("--load-4bit", c["args"])
        self.assertEqual(c["args"][c["args"].index("--stage") + 1], "screen")
        self.assertIn("g18_fp16_micro_preregistration.json", plan["prereg_path"])
        pin_idx = c["args"].index("--expected-prereg-sha256")
        self.assertEqual(c["args"][pin_idx + 1], ALT_SHA)

    def test_primary_plan_stays_unchanged(self):
        plan = W.build_plan("run2", "T4", {"session": "engawa-owned"})
        self.assertEqual(plan["screen_variant"], "primary")
        self.assertEqual(plan["experiment_id"], "A4-LAT-GPU-SCREEN-001")
        c = plan["commands"][0]
        self.assertEqual(c["script"], "run_a4_g18_staged.py")
        self.assertIn("--load-4bit", c["args"])
        pin_idx = c["args"].index("--expected-prereg-sha256")
        self.assertEqual(c["args"][pin_idx + 1], W.EXPECTED_PREREG_V2_SHA256)

    def test_remote_download_uses_micro_attempt_dirs(self):
        plan = W.build_plan("run3", "T4", {"session": "engawa-owned"}, screen_variant="fp16_micro")
        seen = []
        def fake_download(session, remote, local):
            seen.append(remote)
            return {"rc": 0, "exists": True}
        with mock.patch.object(W, "colab_download", side_effect=fake_download):
            W.download_artifacts("engawa-owned", "run3", {"plan": plan})
        self.assertTrue(any(r.endswith("g18_screen_fp16_micro/attempt_0_Qwen25_15B_Instruct/summary.json") for r in seen))
        self.assertTrue(any(r.endswith("g18_screen_fp16_micro/attempt_1_Qwen25_05B_Instruct/summary.json") for r in seen))
        self.assertFalse(any("g18_screen_fp16_micro/attempt_0_Qwen3_17B" in r for r in seen))


class TestWorkerFp16Wiring(unittest.TestCase):
    def test_worker_gate_check_for_fp16_variant(self):
        res = W.run_launch_gate_check({"session": "engawa-not-on-disk"}, variant="fp16_micro")
        self.assertFalse(res["ok"])
        self.assertEqual(res["gate_status"], "BLOCKED_NO_OWNED_GPU_SLOT")
        self.assertEqual(res["screen_variant"], "fp16_micro")
        self.assertEqual(res["experiment_id"], M.EXPERIMENT_ID)
        self.assertTrue(res["pin_verified"])
        self.assertEqual(res["pin_sha256"], ALT_SHA)
        self.assertEqual(res["plans"], {"smoke": 2, "gate": 24, "total": 26})

    def test_worker_start_job_fp16_uploads_and_launches(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            status_p, acq_p = td / "status.json", td / "acq.json"
            uploads, execs = [], []
            acq = {"status": "AVAILABLE", "session": "engawa-test-owned", "gpu": "T4",
                   "screen_variant": "fp16_micro"}
            def fake_exec(session, local_script, timeout_s=45):
                text = Path(local_script).read_text(encoding="utf-8")
                execs.append(Path(local_script).name)
                if "makedirs" in text:
                    return "REMOTE_DIRS_READY", 0, False
                if "LAUNCHED_PID" in text:
                    return "LAUNCHED_PID 54321", 0, False
                return "", 0, False
            with mock.patch.object(W, "STATUS_PATH", status_p), \
                 mock.patch.object(W, "ACQ_PATH", acq_p), \
                 mock.patch.object(W, "TEMP_DIR", td), \
                 mock.patch.object(W.g18_launch_gate, "evaluate_launch_gate", return_value=ready_alt_gate()), \
                 mock.patch.object(W, "verify_prereg_pin", return_value=(True, ALT_SHA)), \
                 mock.patch.object(W, "colab_usage", return_value={"ok": True, "balance_cu": 200.0}), \
                 mock.patch.object(W, "ledger_budget", return_value=(14.19, 65.81)), \
                 mock.patch.object(W, "colab_sessions", return_value=["engawa-test-owned"]), \
                 mock.patch.object(W, "colab_upload", side_effect=lambda s, p, r: uploads.append((str(p), r)) or {"rc": 0}), \
                 mock.patch.object(W, "colab_exec_file", side_effect=fake_exec):
                W.start_job(acq)
            status = json.loads(status_p.read_text(encoding="utf-8"))
            saved_acq = json.loads(acq_p.read_text(encoding="utf-8"))
            self.assertEqual(status["state"], "RUNNING")
            self.assertEqual(status["screen_variant"], "fp16_micro")
            self.assertEqual(status["experiment_id"], M.EXPERIMENT_ID)
            self.assertEqual(status["trigger_reason"], "explicit_screen_variant:fp16_micro")
            self.assertEqual(status["remote_pid"], 54321)
            self.assertTrue(status["launch_gate"]["ok"])
            self.assertEqual(saved_acq["status"], "CLAIMED")
            self.assertEqual(saved_acq["screen_variant"], "fp16_micro")
            targets = [r for _, r in uploads]
            self.assertTrue(any(r.endswith("/g18_fp16_micro_preregistration.json") for r in targets))
            self.assertTrue(any(r.endswith("/run_a4_g18_fp16_micro.py") for r in targets))
            self.assertTrue(any(r.endswith("/g18_fp16_micro.py") for r in targets))
            self.assertEqual([c["name"] for c in status["plan"]["commands"]], ["g18_screen_fp16_micro"])
            launch_args = status["plan"]["commands"][0]["args"]
            self.assertNotIn("--load-4bit", launch_args)
            self.assertEqual(launch_args[launch_args.index("--expected-prereg-sha256") + 1], ALT_SHA)
            self.assertEqual(len(execs), 2)

    def test_worker_start_job_fp16_tampered_prereg_fails_before_colab(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            status_p, acq_p = td / "status.json", td / "acq.json"
            tampered = td / "g18_fp16_micro_preregistration.json"
            tampered.write_bytes(M.DEFAULT_PREREG.read_bytes() + b"\n")
            acq = {"status": "AVAILABLE", "session": "engawa-test-owned", "gpu": "T4",
                   "screen_variant": "fp16_micro"}
            with mock.patch.object(W, "STATUS_PATH", status_p), \
                 mock.patch.object(W, "ACQ_PATH", acq_p), \
                 mock.patch.object(W, "FP16_MICRO_PREREG_PATH", tampered), \
                 mock.patch.object(W.g18_launch_gate, "evaluate_launch_gate", return_value=ready_alt_gate()), \
                 mock.patch.object(W, "colab_stop_owned", return_value={"still_active": False}), \
                 mock.patch.object(W, "colab_upload", side_effect=AssertionError("upload must not run")), \
                 mock.patch.object(W, "colab_exec_file", side_effect=AssertionError("exec must not run")), \
                 mock.patch.object(W, "colab_usage", side_effect=AssertionError("usage must not run")):
                W.start_job(acq)
            status = json.loads(status_p.read_text(encoding="utf-8"))
            self.assertEqual(status["state"], "FAILED_PREREG_HASH_MISMATCH")
            self.assertNotEqual(status["actual_prereg_sha256"], ALT_SHA)
            self.assertNotIn("uploads", status)

    def test_worker_auto_selects_fp16_after_failed_primary(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            write_json(root / "a4_latency_r1" / "g18_screen" / "screen_verdict.json",
                       {"selected_verdict": "LOAD_ERROR", "attempts": []})
            with mock.patch.object(W, "DATA", root):
                variant, reason = W.select_screen_variant({}, root, env={})
        self.assertEqual(variant, "fp16_micro")
        self.assertEqual(reason, "primary_screen_failed_trigger")

    def test_worker_auto_selects_fp16_after_primary_setup_failure_without_verdict(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            write_json(root / "a4_latency_r1" / "DONE.json", {
                "status": "SETUP_ERROR",
                "plan": {"screen_variant": "primary"},
                "commands": [],
            })
            variant, reason = W.select_screen_variant({}, root, env={})
            self.assertEqual(variant, "fp16_micro")
            self.assertEqual(reason, "primary_run_failed_before_verdict_trigger")
            # A primary pass verdict takes precedence over stale failed DONE files.
            write_json(root / "a4_latency_r2" / "g18_screen" / "screen_verdict.json",
                       {"selected_verdict": "PASS", "attempts": []})
            variant2, reason2 = W.select_screen_variant({}, root, env={})
            self.assertEqual(variant2, "primary")
            self.assertIn("PASS", reason2)


class TestRemoteDriverSetup(unittest.TestCase):
    def test_setup_requires_bitsandbytes_only_for_4bit_plan(self):
        primary = W.build_plan("r1", "T4", {"session": "engawa-owned"})
        fp16 = W.build_plan("r2", "T4", {"session": "engawa-owned"}, screen_variant="fp16_micro")
        self.assertTrue(D.plan_requires_bitsandbytes(primary))
        self.assertFalse(D.plan_requires_bitsandbytes(fp16))
        self.assertEqual(D.SETUP_CODE, D.SETUP_CODE_TEMPLATE.replace("__REQUIRE_BITSANDBYTES__", "True"))
        self.assertIn("REQUIRE_BITSANDBYTES = True", D.build_setup_code(primary))
        self.assertIn("REQUIRE_BITSANDBYTES = False", D.build_setup_code(fp16))

    def test_fp16_setup_code_runs_without_bitsandbytes_installed(self):
        fp16 = W.build_plan("r2", "T4", {"session": "engawa-owned"}, screen_variant="fp16_micro")
        code = D.build_setup_code(fp16)
        with tempfile.TemporaryDirectory() as td:
            stub = Path(td)
            (stub / "packaging").mkdir()
            (stub / "packaging" / "__init__.py").write_text("", encoding="utf-8")
            (stub / "packaging" / "version.py").write_text(
                "class Version:\n"
                "    def __init__(self, s): self.p = tuple(int(x) for x in s.split('.')[:2])\n"
                "    def __lt__(self, o): return self.p < o.p\n", encoding="utf-8")
            (stub / "torch.py").write_text(
                "class _Cuda:\n"
                "    @staticmethod\n"
                "    def is_available(): return False\n"
                "    @staticmethod\n"
                "    def get_device_name(i): return 'none'\n"
                "__version__ = '2.0.stub'\n"
                "cuda = _Cuda()\n", encoding="utf-8")
            (stub / "transformers.py").write_text("__version__ = '4.51.0'\n", encoding="utf-8")
            (stub / "accelerate.py").write_text("__version__ = '1.0.stub'\n", encoding="utf-8")
            env = os.environ.copy()
            env["PYTHONPATH"] = str(stub)
            r = subprocess.run([sys.executable, "-S", "-c", code], env=env,
                               capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + "\n" + r.stderr)
        self.assertIn('"require_bitsandbytes": false', r.stdout)
        self.assertIn('"bitsandbytes": "not_required_skipped"', r.stdout)
        self.assertIn("ACCEL_OK_NO_BITSANDBYTES", r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)

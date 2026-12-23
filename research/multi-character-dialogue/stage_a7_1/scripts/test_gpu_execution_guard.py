#!/usr/bin/env python3
"""Tests for plan-based deterministic experiment IDs and GPU launch guard."""
from __future__ import annotations
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import experiment_registry as ER
import gpu_execution_guard as GEG


def plan(run_id="lat_20261223_040930", extra_arg="48,64"):
    return {
        "schema": "engawa-a4-latency-plan-v1", "plan_version": "A4-LAT-002", "run_id": run_id, "gpu": "L4", "session": "s1",
        "models": ["Qwen/Qwen3-1.7B"],
        "commands": [{"name": "latency_custom_Qwen3_17B", "script": "run_a4_latency_bench.py",
                      "out_dir": "latency_custom_Qwen3_17B",
                      "args": ["--out-dir", "{OUT_DIR}", "--model", "Qwen/Qwen3-1.7B", "--caps", extra_arg,
                               "--results", "{RUN_DIR}/x/results.jsonl"]}],
    }


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="a71_guard_"))
        self.reg_path = self.tmp / "EXPERIMENT_REGISTRY.json"
        self.reg = ER.ExperimentRegistry(self.reg_path)

    def tearDown(self):
        import shutil; shutil.rmtree(self.tmp, ignore_errors=True)

    def test_plan_id_ignores_run_id_but_tracks_semantics(self):
        s1 = GEG.spec_from_plan(plan(run_id="lat_A"), gpu="L4", code_revision="c1")
        s2 = GEG.spec_from_plan(plan(run_id="lat_B"), gpu="L4", code_revision="c1")
        id1 = ER.compute_experiment_id(s1["experiment_name"], s1["model"], s1["model_revision"], s1["dataset_sha256"], s1["code_revision"], s1["hyperparameters"], s1["seed"], s1["evaluation_conditions"], s1["purpose"])
        id2 = ER.compute_experiment_id(s2["experiment_name"], s2["model"], s2["model_revision"], s2["dataset_sha256"], s2["code_revision"], s2["hyperparameters"], s2["seed"], s2["evaluation_conditions"], s2["purpose"])
        self.assertEqual(id1, id2)
        s3 = GEG.spec_from_plan(plan(extra_arg="96,128"), gpu="L4", code_revision="c1")
        id3 = ER.compute_experiment_id(s3["experiment_name"], s3["model"], s3["model_revision"], s3["dataset_sha256"], s3["code_revision"], s3["hyperparameters"], s3["seed"], s3["evaluation_conditions"], s3["purpose"])
        self.assertNotEqual(id1, id3)
        self.assertTrue(s1["dataset_sha256"] and len(s1["dataset_sha256"]) == 64)

    def test_completed_plan_blocks_reacquire_and_no_runnable(self):
        spec = GEG.spec_from_plan(plan(), gpu="L4", code_revision="c1")
        self.assertFalse(GEG.registry_has_runnable(self.reg_path))
        GEG.register_pending(spec, self.reg_path)
        self.assertTrue(GEG.registry_has_runnable(self.reg_path))
        rec = self.reg.claim(spec, owner="w1")
        eid, tok = rec["experiment_id"], rec["claim_token"]
        self.reg.mark_running(eid, tok)
        rp = self.tmp / "done.json"; rp.write_text('{"status":"DONE"}\n', encoding="utf-8")
        self.reg.complete(eid, tok, str(rp))
        self.assertFalse(GEG.registry_has_runnable(self.reg_path))
        with self.assertRaises(ER.ExperimentAlreadyCompleted):
            self.reg.claim(spec, owner="w2")
        # intentional reproduction with new purpose allowed -> new ID
        spec2 = GEG.spec_from_plan(plan(), gpu="L4", code_revision="c1", purpose="intentional reproduction A7.1")
        self.assertNotEqual(spec["experiment_name"], spec2["experiment_name"] + "_never")
        rec2 = self.reg.claim(spec2, owner="w2")
        self.assertNotEqual(rec2["experiment_id"], eid)
        self.reg.cancel(rec2["experiment_id"], "test cleanup")


if __name__ == "__main__":
    unittest.main(verbosity=2)

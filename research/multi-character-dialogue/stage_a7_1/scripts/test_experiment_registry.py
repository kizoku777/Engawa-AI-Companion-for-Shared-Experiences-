#!/usr/bin/env python3
"""CPU fault-injection tests for Stage A7.1 experiment registry / GPU duplicate guard."""
from __future__ import annotations
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import experiment_registry as R


def make_spec(name="A4-LAT-002", model="Qwen/Qwen3-1.7B", purpose="speed screen", seed=1, max_attempts=3, hp=None):
    return {
        "experiment_name": name, "model": model, "model_revision": "rev1",
        "dataset_sha256": "d" * 64, "code_revision": "c" * 40,
        "hyperparameters": hp or {"caps": [48, 64], "formats": ["custom"], "workers": 6},
        "seed": seed, "evaluation_conditions": {"gpu": "L4", "mode": "single+duo"},
        "purpose": purpose, "max_attempts": max_attempts,
    }


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="a71_reg_"))
        self.path = self.tmp / "EXPERIMENT_REGISTRY.json"
        self.t = [1000000.0]
        self.reg = R.ExperimentRegistry(self.path, clock=lambda: self.t[0], lock_timeout=5)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_deterministic_unique_id(self):
        s = make_spec()
        i1 = R.compute_experiment_id(s["experiment_name"], s["model"], s["model_revision"], s["dataset_sha256"], s["code_revision"], s["hyperparameters"], s["seed"], s["evaluation_conditions"], s["purpose"])
        i2 = R.compute_experiment_id(**{k: s[k] for k in ["experiment_name", "model", "model_revision", "dataset_sha256", "code_revision", "hyperparameters", "seed", "evaluation_conditions", "purpose"]})
        self.assertEqual(i1, i2)
        s2 = make_spec(seed=2)
        i3 = R.compute_experiment_id(s2["experiment_name"], s2["model"], s2["model_revision"], s2["dataset_sha256"], s2["code_revision"], s2["hyperparameters"], s2["seed"], s2["evaluation_conditions"], s2["purpose"])
        self.assertNotEqual(i1, i3)
        s3 = make_spec(purpose="intentional reproduction")
        i4 = R.compute_experiment_id(s3["experiment_name"], s3["model"], s3["model_revision"], s3["dataset_sha256"], s3["code_revision"], s3["hyperparameters"], s3["seed"], s3["evaluation_conditions"], s3["purpose"])
        self.assertNotEqual(i1, i4)

    def test_completed_blocks_automatic_rerun_and_reproduction_allowed_new_id(self):
        spec = make_spec()
        rec = self.reg.claim(spec, owner="worker1")
        eid, token = rec["experiment_id"], rec["claim_token"]
        self.reg.mark_running(eid, token)
        rp = self.tmp / "result.json"; rp.write_text('{"ok":true}\n', encoding="utf-8")
        self.reg.complete(eid, token, str(rp))
        with self.assertRaises(R.ExperimentAlreadyCompleted):
            self.reg.claim(spec, owner="worker1")
        repro = make_spec(purpose="manual reproduction 2026-12-23")
        rec2 = self.reg.claim(repro, owner="worker1")
        self.assertNotEqual(rec2["experiment_id"], eid)
        # completed result integrity check
        self.assertTrue(self.reg.verify_completed_result(eid)["ok"])
        rp.write_text('{"ok":false}\n', encoding="utf-8")
        with self.assertRaises(R.ResultIntegrityError):
            self.reg.verify_completed_result(eid)

    def test_two_workers_concurrent_claim_only_one_wins(self):
        spec = make_spec()
        results = []

        def worker(name):
            try:
                r = self.reg.claim(spec, owner=name, lease_seconds=600)
                results.append(("ok", name, r["claim_token"]))
            except Exception as e:
                results.append(("err", name, type(e).__name__))

        threads = [threading.Thread(target=worker, args=(f"w{i}",)) for i in range(2)]
        for th in threads: th.start()
        for th in threads: th.join()
        self.assertEqual(sum(1 for x in results if x[0] == "ok"), 1, results)
        self.assertEqual(sum(1 for x in results if x[0] == "err"), 1, results)

    def test_worker_forced_termination_stale_claim_recovered_with_retry_cap(self):
        spec = make_spec(max_attempts=2)
        rec = self.reg.claim(spec, owner="dead-worker", lease_seconds=10)
        eid = rec["experiment_id"]
        # Lease still valid: other worker blocked
        with self.assertRaises(R.ExperimentClaimConflict):
            self.reg.claim(spec, owner="new-worker")
        # Simulate worker death + time passing > lease -> stale claim recovered, attempt increments
        self.t[0] += 20
        rec2 = self.reg.claim(spec, owner="new-worker", lease_seconds=10)
        self.assertEqual(rec2["attempts"], 2)
        self.assertEqual(rec2["state"], "CLAIMED")
        # New worker also dies; max_attempts=2 reached -> no infinite retry
        self.t[0] += 20
        with self.assertRaises(R.RetryLimitExceeded):
            self.reg.claim(spec, owner="third-worker")

    def test_failure_retry_and_nonretryable_block(self):
        spec = make_spec(max_attempts=3)
        rec = self.reg.claim(spec, owner="w1")
        eid, tok = rec["experiment_id"], rec["claim_token"]
        f1 = self.reg.fail(eid, tok, "network disconnect", retryable=True)
        self.assertEqual(f1["state"], "FAILED")
        rec2 = self.reg.claim(spec, owner="w2")
        eid2, tok2 = rec2["experiment_id"], rec2["claim_token"]
        self.assertEqual(rec2["attempts"], 2)
        f2 = self.reg.fail(eid2, tok2, "ownership lost", retryable=False)
        self.assertEqual(f2["state"], "BLOCKED")
        with self.assertRaises(R.ExperimentStateError):
            self.reg.claim(spec, owner="w3")

    def test_checkpoint_and_invalid_token(self):
        spec = make_spec()
        rec = self.reg.claim(spec, owner="w1"); eid, tok = rec["experiment_id"], rec["claim_token"]
        self.reg.mark_running(eid, tok)
        ck = self.tmp / "ckpt.json"; ck.write_text('{"step":1}\n', encoding="utf-8")
        rec = self.reg.checkpoint(eid, tok, str(ck), {"step": 1})
        self.assertEqual(rec["state"], "CHECKPOINTED")
        self.assertEqual(rec["checkpoint"]["sha256"], R.sha256_file(ck))
        with self.assertRaises(R.ExperimentStateError):
            self.reg.mark_running(eid, "wrong-token")
        # lease expiry invalidates token
        self.t[0] += 5000
        with self.assertRaises(R.ExperimentStateError):
            self.reg.complete(eid, tok)

    def test_corrupt_registry_and_lease_renewal(self):
        spec = make_spec()
        rec = self.reg.claim(spec, owner="w1", lease_seconds=10); eid, tok = rec["experiment_id"], rec["claim_token"]
        self.reg.mark_running(eid, tok, lease_seconds=10)
        self.t[0] += 5
        # resume claim works before lease expiry and extends when marking running
        r = self.reg.resume_claim(eid, "w1", lease_seconds=10)
        self.assertEqual(r["claim_token"], tok)
        # corrupt file detection
        self.path.write_text("{broken json", encoding="utf-8")
        with self.assertRaises(R.ExperimentStateError):
            self.reg.list()

    def test_atomic_registry_json_and_state_file_contents(self):
        spec = make_spec()
        rec = self.reg.claim(spec, owner="w1")
        d = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(d["experiments"][rec["experiment_id"]]["state"], "CLAIMED")
        # no temp files left behind
        self.assertEqual([p.name for p in self.tmp.iterdir() if p.name.endswith(".tmp")], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)

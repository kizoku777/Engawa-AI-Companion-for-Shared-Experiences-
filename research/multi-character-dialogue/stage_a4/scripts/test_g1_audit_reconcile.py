#!/usr/bin/env python3
"""Unit tests for G1 ledger reconciliation and read-only self-audit."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
for _p in (HERE, RESEARCH_DIR / "stage_a3" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import g1_reconcile_ledgers as recon  # noqa: E402
import g1_self_audit as selfaudit  # noqa: E402


class TestG1LedgerReconciliation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stored = json.loads((STAGE_A4 / "results" / "g1_ledger_reconciliation.json").read_text(encoding="utf-8"))

    def test_reconciliation_values_and_honesty(self):
        r = self.stored
        self.assertEqual(r["schema"], "engawa-g1-ledger-reconciliation-v1")
        self.assertFalse(r["canonical_ledgers_modified_by_this_script"])
        self.assertFalse(r["canonical_ledgers_git_dirty"])
        self.assertFalse(r["g1_evidence"])
        self.assertFalse(r["achieved_claim"])
        self.assertEqual(r["goal_status"], "RESEARCHING")
        s = r["summary"]
        self.assertEqual(s["gpu_total_used_cu_recomputed"], 14.19)
        self.assertEqual(s["gpu_remaining_cu_recomputed"], 65.81)
        self.assertEqual(s["gpu_balance_cu_current"], 256.88)
        self.assertTrue(s["gpu_canonical_total_ok"])
        self.assertEqual(s["gpu_explicit_components_sum"], 13.75)
        self.assertEqual(s["gpu_explicit_component_gap"], 0.44)
        self.assertTrue(s["gpu_research_state_stale"])
        self.assertEqual(s["tokens_total_measured_recomputed"], 4099547)
        self.assertEqual(s["tokens_remaining_recomputed"], 995900453)
        self.assertEqual(s["stage_a4_tokens_recomputed"], 124398)
        self.assertTrue(s["token_ledger_total_ok"])
        self.assertTrue(s["token_stage_a4_fields_stale"])
        self.assertTrue(s["live_status_tokens_stale"])
        self.assertTrue(s["research_state_tokens_stale"])
        self.assertTrue(s["all_recomputed_values_consistent"])
        self.assertEqual(len(r["gpu"]["discrepancies"]), 3)
        self.assertEqual(len(r["tokens"]["discrepancies"]), 3)
        self.assertTrue(r["tokens"]["source_anchors"]["e1_teacher_summary_matches_jsonl"])
        self.assertTrue(r["tokens"]["source_anchors"]["e1_judge_summary_matches_jsonl"])
        self.assertTrue(r["tokens"]["source_anchors"]["stage_a4_e1_gpu_ledger_matches_jsonl"])

    def test_reconciliation_is_recomputable(self):
        fresh = recon.reconcile()
        a = dict(self.stored)
        b = dict(fresh)
        a.pop("generated_jst", None)
        b.pop("generated_jst", None)
        self.assertEqual(a, b)

    def test_canonical_ledgers_untouched(self):
        dirty = recon.git_status_porcelain(recon.CANONICAL_LEDGERS)
        self.assertEqual(dirty, [])


class TestG1SelfAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stored = json.loads((STAGE_A4 / "results" / "g1_self_audit.json").read_text(encoding="utf-8"))

    def test_self_audit_honesty_and_gates(self):
        a = self.stored
        self.assertEqual(a["schema"], "engawa-g1-self-audit-v1")
        self.assertEqual(a["audit_role"], "SELF_AUDIT_NOT_INDEPENDENT")
        self.assertTrue(a["independent_audit_required"])
        self.assertFalse(a["gpu_allowed_before_independent_audit"])
        self.assertFalse(a["gpu_used"])
        self.assertEqual(a["paid_api_calls"], 0)
        self.assertFalse(a["achieved_claim"])
        self.assertEqual(a["goal_status"], "RESEARCHING")
        self.assertTrue(a["eval_substrate_passed_self_audit"])
        self.assertEqual(a["failed_checks"], [])
        self.assertGreaterEqual(len(a["checks"]), 30)
        d = a["g1_decision"]
        self.assertEqual(d["goal_status"], "RESEARCHING")
        self.assertFalse(d["passed"])
        self.assertFalse(d["achieved"])
        self.assertFalse(d["achieved_claim"])
        self.assertFalse(d["g1_evidence"])
        self.assertFalse(d["judge_gate_passed"])
        self.assertFalse(d["human_gate_passed"])
        self.assertEqual(d["human_ratings"], 0)
        self.assertFalse(d["independent_audit_completed"])
        self.assertFalse(d["gpu_spend_authorized"])
        ids = {c["check_id"] for c in a["checks"]}
        for required in (
            "contexts_16_unique",
            "contexts_zero_overlap_offsets_0_200_400",
            "sheet_zero_method_leaks",
            "sheet_zero_context_id_leaks",
            "failure_audit_recomputation_matches",
            "diag_e1_recomputation_including_bootstrap_matches",
            "dataset_leak_check_zero_copies",
            "canonical_ledgers_clean_in_worktree",
            "canonical_ledgers_zero_edits_from_work_base",
        ):
            self.assertIn(required, ids)

    def test_self_audit_recomputable(self):
        fresh = selfaudit.run_self_audit(selfaudit.SELF_AUDIT_WORK_BASE)
        a = dict(self.stored)
        b = dict(fresh)
        a.pop("generated_jst", None)
        b.pop("generated_jst", None)
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main(verbosity=2)

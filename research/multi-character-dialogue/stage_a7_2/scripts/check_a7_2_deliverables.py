#!/usr/bin/env python3
"""Deliverable checker for Stage A7.2 (CPU-only, no network)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent


def load(rel):
    return json.loads((STAGE / rel).read_text(encoding="utf-8"))


def main():
    errors = []

    def check(cond, msg):
        if not cond:
            errors.append(msg)

    required = [
        "README.md", "CONTRACT_REPORT.md", "DIRECT_API_PREREG.md", "EVALUATION_PACKAGE_REPORT.md",
        "ANDROID_HANDOFF.md", "GPU_CONTROL_MODEL_PLAN.md", "CURRENT_EXPERIMENT.md", "PROGRESS.md",
        "RESEARCH_STATE.json", "LEDGER_UPDATE_PROPOSAL.json", "data_freeze_manifest.json",
        "results/a7_2_contract_metrics.json", "results/a7_2_model_comparison.csv",
        "results/a7_2_leak_diagnostic.json", "results/direct_api_protocol.json",
        "results/direct_api_cost_estimate.json", "results/direct_api_dry_run_report.json",
        "results/gpu_control_status.json", "evaluation/SCREENING_AUDIT.json",
        "evaluation/HUMAN_BLIND_SHEET.csv", "evaluation/HUMAN_BLIND_KEY.json",
        "evaluation/human_blind_ui.html", "evaluation/INDEPENDENT_JUDGE_PROTOCOL.md",
        "evaluation/judge_rubric.json", "evaluation/future_direct_api_sheet_template.csv",
        "evaluation/evaluation_package_manifest.json", "android/android_contract_vectors.jsonl",
        "android/android_contract_summary.json",
        "state/GOAL_REGISTRY.json", "state/EXPERIMENT_LEDGER.json",
        "state/GPU_RESOURCE_LEDGER.json", "state/TOKEN_USAGE_LEDGER.json",
        "state/RESEARCH_STATE.json", "state/CURRENT_EXPERIMENT.md",
        "scripts/contract_eval_a7_2.py", "scripts/direct_api_prereg_a7_2.py",
        "scripts/build_eval_package_a7_2.py", "scripts/build_android_handoff_a7_2.py",
        "scripts/build_reports_a7_2.py",
        "scripts/test_contract_a7_2.py", "scripts/test_direct_api_a7_2.py",
        "scripts/test_eval_package_a7_2.py", "scripts/test_android_handoff_a7_2.py",
    ]
    for rel in required:
        check((STAGE / rel).exists(), f"missing {rel}")

    metrics = load("results/a7_2_contract_metrics.json")
    o = metrics["overall"]
    check(metrics["scope"]["evaluated_rows"] == 920, "evaluated rows != 920")
    check(metrics["scope"]["duplicates_ignored_latest_wins"] == 41, "duplicates != 41")
    check(o["strict_n"] == 644, "strict_n != 644")
    check(o["attempt_outcome_counts"] == {
        "strict_success": 644, "parse_failure": 38, "timeout": 5, "empty_output": 151,
        "contamination/meta_leak": 82, "hit_cap": 0, "other": 0,
    }, "outcome counts mismatch")
    check(o["intended_silence_n"] == 0, "intended_silence_n != 0")
    check(metrics["leak_diagnostic"]["total_rows"] == 82, "leak diagnostic != 82")
    check(metrics["stored_metrics_reproduction"]["matches"] is True, "stored metrics not reproduced")
    check(metrics["decision"]["achieved"] is False, "contract decision achieved not false")
    check("empty_silence_rate" not in o and "meta_leak_rate" not in o, "misleading keys present")

    protocol = load("results/direct_api_protocol.json")
    check(protocol["matrix"]["total_requests"] == 324, "matrix total != 324")
    check(protocol["paid_api_calls"] == 0 and protocol["paid_api_usd"] == 0.0, "protocol paid != 0")
    check(protocol["execution_gate"]["live_transport_implemented"] is False, "live transport not blocked")
    dry = load("results/direct_api_dry_run_report.json")
    check(dry["mode"] == "mock_dry_run" and dry["evidence_label"] == "MOCK_ONLY_NOT_LIVE_EVIDENCE", "dry run label")
    check(dry["paid_api_calls"] == 0 and dry["paid_api_usd"] == 0.0, "dry run paid != 0")
    check(dry["mock_requests"] == 324, "dry run mock requests != 324")

    manifest = load("evaluation/evaluation_package_manifest.json")
    check(manifest["counts"]["screening_rows"] == 920, "screening rows != 920")
    check(manifest["counts"]["blind_human_items"] == 48, "blind items != 48")
    check(manifest["counts"]["human_ratings"] == 0, "human ratings != 0")
    check(manifest["counts"]["independent_judge_ratings"] == 0, "judge ratings != 0")
    check(manifest["claims"]["human_evaluation_claimed"] is False, "human claim")
    check(manifest["claims"]["independent_judge_claimed"] is False, "judge claim")
    check(manifest["hold_flags"]["a6_commentary_data"].startswith("HELD"), "A6 hold")
    check(manifest["hold_flags"]["opencode_go_deepseek_training_use"].startswith("HELD"), "DeepSeek hold")

    audit = load("evaluation/SCREENING_AUDIT.json")
    check(audit["source_rows"] == 920, "audit rows != 920")

    android = load("android/android_contract_summary.json")
    check(android["vectors_total"] == 926, "android vectors != 926")
    check(android["android_device_e2e"] == "UNVERIFIED_NOT_RUN", "android e2e claim")
    check(android["main_merge"] is False and android["product_wiring"] is False, "android wiring")

    gpu = load("results/gpu_control_status.json")
    check(gpu["gpu_used"] is False and gpu["gpu_cu_this_stage"] == 0.0, "gpu not zero")
    check(gpu["paid_api_calls"] == 0 and gpu["paid_api_usd"] == 0.0, "gpu status paid")

    state = load("RESEARCH_STATE.json")
    check(state["status"] == "researching_unvalidated", "state status")
    check(state["budgets"]["paid_api_calls"] == 0 and state["budgets"]["paid_api_usd"] == 0.0, "state paid")
    check(state["budgets"]["token_measured_total"] == 9121182, "root state token total")
    check(state["budgets"]["gpu_used_cu"] == 30.4, "root state gpu cu")
    pilot = load("results/protocol_pilot_results.json")
    check(pilot["attempts_recorded"] == 8 and pilot["attempts_expected"] == 48, "pilot attempts")
    check(pilot["stopped_early"] is True and pilot["complete_48_rows"] is False, "pilot early stop")
    check(pilot["gate_verdict"]["all_preregistered_conditions_pass"] is False, "pilot gate should fail")
    check(pilot["tokens_measured_all_attempts_including_failures"]["total_input_output_reasoning"] == 17494, "pilot tokens")
    check(pilot["gate_verdict"]["decision"] == "STOP_PROMPT_ONLY_FORMAT_ITERATION_PRESERVE_NEGATIVE_RESULT", "pilot decision")
    check((STAGE / "PROTOCOL_PILOT_REPORT.md").exists(), "missing PROTOCOL_PILOT_REPORT.md")
    check((STAGE / "data" / "deepseek_protocol.jsonl").exists(), "missing pilot raw rows")
    state_snapshot = load("state/RESEARCH_STATE.json")
    check(state_snapshot["goal_id"] == "G19" and state_snapshot["achieved"] is False, "state snapshot status")

    proposal = load("LEDGER_UPDATE_PROPOSAL.json")
    check(proposal["canonical_ledgers_modified"] is False, "proposal says canonical modified")
    g19 = [g for g in load("state/GOAL_REGISTRY.json")["goals"] if g["id"] == "G19"][0]
    check(g19["status"] == "RESEARCHING" and g19["achieved"] is False, "state G19 status")

    if errors:
        print("A7_2_DELIVERABLES_FAIL", json.dumps(errors, ensure_ascii=False))
        sys.exit(1)
    print("A7_2_DELIVERABLES_PASS", json.dumps({
        "required_files": len(required),
        "evaluated_rows": 920, "strict_success": 644, "intended_silence": 0,
        "leak_diagnostic_non_human": 82, "direct_api_requests": 324,
        "paid_api_calls": 0, "blind_items": 48, "ratings": 0,
        "android_vectors": 926, "gpu_cu": 0.0,
        "protocol_pilot_attempts": 8, "protocol_pilot_stopped_early": True,
        "protocol_pilot_tokens": 17494, "protocol_pilot_gate_pass": False,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

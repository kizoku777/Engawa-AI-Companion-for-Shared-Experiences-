#!/usr/bin/env python3
"""Final existence/consistency check for Stage A7.1 deliverables (read-only)."""
from __future__ import annotations
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent
sys.path.insert(0, str(HERE))
import gpu_execution_guard as GEG  # noqa: E402

REQUIRED = [
    "README.md", "OSS_TECHNOLOGY_AUDIT.md", "DEEPSEEK_PROMPT_COMPARISON.md", "DYNAMIC_BATCH_POLICY_REPORT.md",
    "INPUT_TOKEN_OPTIMIZATION.md", "OUTPUT_FORMAT_OPTIMIZATION.md", "API_COST_OPTIMIZATION.md",
    "CONVERSATION_RECOVERY_REPORT.md", "TURN_TAKING_REPORT.md", "JUDGE_META_EVALUATION.md",
    "ON_DEVICE_MICRO_MODEL_REPORT.md", "SCREEN_GROUNDING_REPORT.md", "GPU_TRAINING_REPORT.md",
    "GPU_DUPLICATION_ROOT_CAUSE.md", "GPU_EXECUTION_GUARD_REPORT.md", "PRIOR_RESEARCH_CROSSWALK_A7_1.md",
    "MODEL_COMPARISON.csv", "FAILURE_CASES.json", "ANDROID_INTEGRATION_HANDOFF.md", "ANTIGRAVITY_HANDOFF.md",
    "RESEARCH_STATE.json", "PROGRESS.md", "FINAL_REPORT.md", "EXPERIMENT_REGISTRY.json",
    "HUMAN_REVIEW/README.md", "HUMAN_REVIEW/PROTOCOL.md", "HUMAN_REVIEW/blind_sheet_A7_1.csv",
    "HUMAN_REVIEW/blind_key_A7_1.json", "HUMAN_REVIEW/STATUS.json",
    "results/prompt_metrics.json", "results/prompt_row_metrics.csv", "results/prompt_comparison.csv",
    "results/screen_grounding.json", "results/conversation_recovery.json", "results/judge_meta_eval.json",
    "results/dynamic_batch_policy.json", "results/on_device_micro.json",
    "data/deepseek_mr_full.jsonl", "data/deepseek_mr_full_meta.json", "data/deepseek_mr_pilot_v2.jsonl",
    "data/deepseek_mr_pilot_CORRUPTED_PROMPT_ENCODING.jsonl",
    "scripts/experiment_registry.py", "scripts/gpu_execution_guard.py", "scripts/dialogue_state_machine.py",
    "scripts/test_experiment_registry.py", "scripts/test_gpu_execution_guard.py", "scripts/test_dialogue_state_machine.py",
    "scripts/eval_prompts_a7_1.py", "scripts/eval_screen_grounding.py", "scripts/eval_conversation_recovery.py",
    "scripts/eval_judge_meta.py", "scripts/eval_dynamic_batch_policy.py", "scripts/eval_on_device_micro.py",
    "scripts/make_human_review_a7_1.py", "scripts/reconcile_a7_1_ledgers.py", "scripts/check_a7_1_deliverables.py",
]


def main():
    missing = [f for f in REQUIRED if not (STAGE / f).exists()]
    empty = [f for f in REQUIRED if (STAGE / f).exists() and (STAGE / f).is_file() and (STAGE / f).stat().st_size == 0]
    # JSON validity
    bad_json = []
    for f in REQUIRED:
        p = STAGE / f
        if p.exists() and p.suffix == ".json":
            try:
                json.loads(p.read_text(encoding="utf-8"))
            except Exception as e:
                bad_json.append(f"{f}: {type(e).__name__}")
    # data rows
    full_rows = 0
    fp = STAGE / "data" / "deepseek_mr_full.jsonl"
    if fp.exists():
        full_rows = sum(1 for l in fp.open(encoding="utf-8") if l.strip())
    pm = json.loads((STAGE / "results" / "prompt_metrics.json").read_text(encoding="utf-8")) if (STAGE / "results" / "prompt_metrics.json").exists() else {}
    reg = json.loads((STAGE / "EXPERIMENT_REGISTRY.json").read_text(encoding="utf-8"))
    runnable = GEG.registry_has_runnable(STAGE / "EXPERIMENT_REGISTRY.json")
    tl = json.loads((ROOT / "TOKEN_USAGE_LEDGER.json").read_text(encoding="utf-8"))
    gl = json.loads((ROOT / "GPU_RESOURCE_LEDGER.json").read_text(encoding="utf-8"))
    hr = json.loads((STAGE / "HUMAN_REVIEW" / "STATUS.json").read_text(encoding="utf-8"))
    checks = {
        "missing": missing, "empty": empty, "bad_json": bad_json,
        "mr_full_rows": full_rows, "mr_full_rows_ok": full_rows == 600,
        "prompt_evaluated_rows": pm.get("evaluated_rows"), "prompt_methods": len(pm.get("methods", [])),
        "registry_records": len(reg.get("experiments", {})), "registry_has_runnable": runnable,
        "token_total": tl.get("usage", {}).get("total_measured_tokens"),
        "paid_api": tl.get("paid_api"),
        "gpu_used_cu": gl.get("usage", {}).get("total_used_cu"),
        "gpu_remaining_cu": gl.get("usage", {}).get("remaining_cu"),
        "balance_cu": gl.get("current_balance", {}).get("balance_cu"),
        "human_review_scores_collected": hr.get("scores_collected"),
    }
    ok = (not missing and not empty and not bad_json and full_rows == 600 and not runnable
          and checks["token_total"] is not None and checks["paid_api"].get("calls") == 0
          and gl.get("current_balance", {}).get("balance_cu", 0) >= 30
          and gl.get("usage", {}).get("total_used_cu", 999) <= 80
          and hr.get("scores_collected") == 0)
    checks["OK"] = bool(ok)
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

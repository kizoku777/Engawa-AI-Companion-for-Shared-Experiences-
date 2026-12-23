#!/usr/bin/env python3
"""Consistency smoke check for Stage A7 required deliverables (no GPU/API calls)."""
from __future__ import annotations
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RD = ROOT.parent
REQUIRED = [
    "A7_RESEARCH_PLAN.md", "DEEPSEEK_GENERATION_REPORT.md", "PROMPT_OPTIMIZATION_REPORT.md",
    "NATURAL_DIALOGUE_REPORT.md", "BANTER_EVALUATION_REPORT.md", "SINGLE_DUO_ENGINE_REPORT.md",
    "API_OPTIMIZATION_REPORT.md", "LATENCY_REPORT.md", "GPU_TRAINING_REPORT.md", "DISTILLATION_REPORT.md",
    "MODEL_COMPARISON.csv", "LONG_SESSION_REPORT.md", "FAILURE_CASES.json", "ANDROID_INTEGRATION_HANDOFF.md",
    "ANTIGRAVITY_HANDOFF.md", "FINAL_REPORT.md", "PROGRESS.md", "RESEARCH_STATE.json",
]


def main():
    errors = []
    for fn in REQUIRED:
        p = ROOT / fn
        if not p.exists() or p.stat().st_size < 50:
            errors.append(f"missing_or_empty:{fn}")
    try:
        M = json.loads((ROOT / "results" / "a7_metrics.json").read_text(encoding="utf-8"))
        X = json.loads((ROOT / "results" / "a7_extra.json").read_text(encoding="utf-8"))
        G = json.loads((ROOT / "results" / "gpu" / "gpu_metrics.json").read_text(encoding="utf-8"))
        A = json.loads((ROOT / "results" / "android_runtime_parity.json").read_text(encoding="utf-8"))
        S = json.loads((ROOT / "RESEARCH_STATE.json").read_text(encoding="utf-8"))
        g = json.loads((RD / "GPU_RESOURCE_LEDGER.json").read_text(encoding="utf-8"))
        t = json.loads((RD / "TOKEN_USAGE_LEDGER.json").read_text(encoding="utf-8"))
    except Exception as e:
        print("A7_CHECK_FAIL", repr(e)); return 1
    if M.get("evaluated_rows") != 920:
        errors.append(f"expected_920_rows_got:{M.get('evaluated_rows')}")
    if not all(m in M.get("overall_by_method", {}) for m in "ABCDEFGHIJKL"):
        errors.append("missing_method")
    if G.get("gpu") != "Tesla T4" or len(G.get("models", {})) != 5:
        errors.append("gpu_models_or_gpu_name_mismatch")
    if A.get("parser_agreement_rate") != 1.0 or A.get("vectors") != 920:
        errors.append(f"android_parity:{A.get('parser_agreement_rate')}/{A.get('vectors')}")
    if not (A.get("scheduler_gap_bounds_ok") and A.get("scheduler_plan_ok") and A.get("scheduler_cancel_ok")):
        errors.append("android_scheduler_check_failed")
    if t.get("paid_api", {}).get("calls") != 0 or t.get("paid_api", {}).get("usd_spent") != 0:
        errors.append("paid_api_not_zero")
    if g.get("usage", {}).get("stage_a7_gpu_cu") != 0.07:
        errors.append("gpu_cu_mismatch")
    if S.get("budgets", {}).get("token_measured_total_from_ledger") != t.get("usage", {}).get("total_measured_tokens"):
        errors.append("stage_state_token_ledger_mismatch")
    with open(ROOT / "MODEL_COMPARISON.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not any(r["kind"] == "gpu_weak_label_policy" for r in rows) or not any(r["kind"] == "deepseek_prompt_method" for r in rows):
        errors.append("model_comparison_kinds_missing")
    if errors:
        print("A7_CHECK_FAIL", json.dumps(errors, ensure_ascii=False)); return 1
    print("A7_CHECK_OK", json.dumps({"rows": 920, "methods": 12, "gpu_models": 5, "android_vectors": 920,
                                     "token_total": t["usage"]["total_measured_tokens"], "paid_api_calls": 0}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

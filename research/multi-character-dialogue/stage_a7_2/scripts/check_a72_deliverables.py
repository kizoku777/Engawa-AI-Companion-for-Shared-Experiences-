#!/usr/bin/env python3
"""Stage A7.2 consistency smoke check (no API/GPU)."""
from __future__ import annotations
import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RD = ROOT.parent
REQ = ["README.md", "FAILURE_ROOT_CAUSE_REPORT.md", "FAILURE_TAXONOMY.csv", "RECOVERABLE_FAILURES.csv",
       "EVALUATOR_FALSE_POSITIVE_REPORT.md", "USER_RESPONSE_REPORT.md", "OUTPUT_STABILITY_REPORT.md",
       "BANTER_QUALITY_REPORT.md", "SINGLE_CHARACTER_REPORT.md", "MULTI_CHARACTER_REPORT.md",
       "GPU_MODEL_IMPROVEMENT_REPORT.md", "API_COST_REALISTIC_REPORT.md", "LATENCY_OPTIMIZATION_REPORT.md",
       "MODEL_COMPARISON.csv", "LONG_SESSION_REPORT.md", "DIRECT_API_APPROVAL_PLAN.md",
       "ANDROID_INTEGRATION_HANDOFF.md", "ANTIGRAVITY_HANDOFF.md", "GPU_RESOURCE_LEDGER.json",
       "RESEARCH_STATE.json", "PROGRESS.md", "FINAL_REPORT.md", "HUMAN_BLIND_EVALUATION/index.html",
       "HUMAN_BLIND_EVALUATION/pairs.json", "HUMAN_BLIND_EVALUATION/pairs.js", "HUMAN_BLIND_EVALUATION/blind_key.json"]


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def main():
    errs = []
    for f in REQ:
        p = ROOT / f
        if not p.exists() or p.stat().st_size < 50:
            errs.append("missing:" + f)
    F = load(ROOT / "results" / "failure_analysis.json")
    U = load(ROOT / "results" / "user_response_analysis.json")
    FM = load(ROOT / "results" / "format_analysis.json")
    RT = load(ROOT / "results" / "retry_analysis.json")
    G = load(ROOT / "results" / "gpu" / "gpu_metrics.json")
    GB = load(ROOT / "results" / "gpu" / "gbdt_metrics.json")
    A = load(ROOT / "results" / "android_a72_runtime_parity.json")
    API = load(ROOT / "results" / "api_cost_simulation.json")
    LS = load(ROOT / "results" / "long_session_a72.json")
    HM = load(ROOT / "results" / "human_eval_manifest.json")
    t = load(RD / "TOKEN_USAGE_LEDGER.json")
    g = load(RD / "GPU_RESOURCE_LEDGER.json")
    st = load(ROOT / "RESEARCH_STATE.json")
    rs = load(RD / "RESEARCH_STATE.json")
    if F.get("total_rows") != 920: errs.append("failure_total")
    with open(ROOT / "FAILURE_TAXONOMY.csv", encoding="utf-8") as fh:
        tr = list(csv.DictReader(fh))
    if len(tr) != 920: errs.append(f"taxonomy_rows:{len(tr)}")
    if not all(k in tr[0] for k in [f"F{i:02d}" for i in range(1, 18)]): errs.append("taxonomy_F01_F17_missing")
    if U.get("a7_existing_all", {}).get("n") != 480: errs.append("user_rows")
    if abs(U.get("a7_existing_all", {}).get("duo_strict_legacy_reply_rate", 0) - 0.5593) > 0.002: errs.append("duo_strict_55_9_not_reproduced")
    if U.get("new_u_overall", {}).get("n") != 61: errs.append("U_rows")
    if len(FM.get("formats", {})) != 6 or FM.get("unique_rows") != 48: errs.append("format_rows")
    if RT.get("n_targets") != 16 or RT.get("success_count") != 7: errs.append("retry")
    if G.get("gpu") is None or len(G.get("models_summary_rows", [])) < 6: errs.append("gpu_metrics")
    if not (ROOT / "results" / "gpu" / "models" / "shared_mlp_h64_50k.pt").exists(): errs.append("gpu_model_missing")
    if GB.get("n_train") != 10000: errs.append("gbdt_10k")
    if A.get("parser_agreement_rate") != 1.0 or A.get("user_decision_agree") != 45 or not A.get("incremental_streaming_ok"):
        errs.append(f"android_parity:{A.get('parser_agreement_rate')}/{A.get('user_decision_agree')}/{A.get('incremental_streaming_ok')}")
    if LS.get("simulated_virtual_hours") != 102.67 or LS.get("virtual_turns_total") != 18480: errs.append("long_session")
    if t.get("paid_api", {}).get("calls") != 0 or t.get("paid_api", {}).get("usd_spent") != 0: errs.append("paid_api_nonzero")
    a7 = t.get("stage_a7_deepseek", {}).get("tokens_total")
    a72 = t.get("stage_a7_2_deepseek", {}).get("tokens_total")
    expected_min = 5732724 + a7 + a72
    if t.get("usage", {}).get("total_measured_tokens", 0) < expected_min: errs.append("token_ledger_sum")
    if g.get("usage", {}).get("stage_a7_2_gpu_cu") != 0.08: errs.append("gpu_ledger_stage_a72")
    if g.get("usage", {}).get("total_used_cu") != round(30.32 + 0.08, 2): errs.append("gpu_ledger_total")
    if st.get("budgets", {}).get("a72_tokens") != a72: errs.append("stage_state_a72_tokens")
    if rs.get("stage_a7_2") is None: errs.append("root_state_stage_a7_2_missing")
    pairs = load(ROOT / "HUMAN_BLIND_EVALUATION" / "pairs.json")
    key = load(ROOT / "HUMAN_BLIND_EVALUATION" / "blind_key.json")
    if not (50 <= len(pairs["pairs"]) <= 100): errs.append("human_pairs_count")
    if len(key) != len(pairs["pairs"]): errs.append("blind_key_count")
    ptext = json.dumps(pairs, ensure_ascii=False)
    if any(re.search(r"U_user_priority|S1_single_natural|T1_banter_chemistry|T2_long_session|\"method\"|FMT_", ptext) for _ in [0]):
        # pair_id/genre should not contain method names; anonymous ids only
        if re.search(r"U_user_priority|S1_single_natural|T1_banter_chemistry|T2_long_session|\"method\"|FMT_", ptext):
            errs.append("method_leaked_in_pairs")
    if HM.get("pairs_total") != len(pairs["pairs"]): errs.append("human_manifest")
    if not any(r.get("strategy") == "D_batch4" for r in API.get("horizon_rows", [])):
        # horizon_rows not saved in API JSON; check CSV exists
        if not (ROOT / "results" / "api_cost_horizons.csv").exists(): errs.append("api_cost_csv")
    if errs:
        print("A72_CHECK_FAIL", json.dumps(errs, ensure_ascii=False)); return 1
    print("A72_CHECK_OK", json.dumps({"rows_total": 920, "a7_2_rows": t["stage_a7_2_deepseek"]["generation_rows_including_retries"],
        "a72_tokens": a72, "token_total": t["usage"]["total_measured_tokens"], "gpu_used": g["usage"]["total_used_cu"],
        "gpu_balance": g["current_balance"]["balance_cu"], "gpu_models": len(G["models_summary_rows"]),
        "android_vectors": A["vectors"], "human_pairs": len(pairs["pairs"]), "paid_api_calls": 0}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

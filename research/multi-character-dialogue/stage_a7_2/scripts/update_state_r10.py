#!/usr/bin/env python3
"""Update stage_a7_2/RESEARCH_STATE.json from measured R10 artifacts only.

Does NOT modify canonical repo-wide ledgers (workflow updates those) and only
adds measured R10 calls/tokens/results (paid API 0, GPU 0 for this cycle).
"""
from __future__ import annotations
import json
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RES = ROOT / "results"
STATE = ROOT / "RESEARCH_STATE.json"


def now_jst():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def main():
    state = json.loads(STATE.read_text(encoding="utf-8"))
    gen_rows = [json.loads(l) for l in (DATA / "r10_generations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    metrics = json.loads((RES / "r10_metrics.json").read_text(encoding="utf-8"))
    gate = json.loads((RES / "r10_gate.json").read_text(encoding="utf-8"))
    meta = json.loads((DATA / "r10_generation_meta.json").read_text(encoding="utf-8"))
    calls = len(gen_rows)
    tokens_total = sum(int((r.get("tokens") or {}).get("total_accounted") or 0) for r in gen_rows)
    breakdown = {k: sum(int((r.get("tokens") or {}).get(k) or 0) for r in gen_rows)
                 for k in ("input", "output", "reasoning", "cache_read", "cache_write")}
    assert tokens_total == breakdown["input"] + breakdown["output"] + breakdown["reasoning"] == meta["tokens_total_this_file"]
    assert calls == metrics["integrity"]["total_calls"] == 30

    nd = state["new_deepseek_experiments"]
    old_exp = nd["experiments"]
    exp_key = "r10_generations.jsonl"
    prev_r10 = old_exp.get(exp_key, {})
    prev_rows = prev_r10.get("rows_in_file", 0)
    delta_tokens = tokens_total - int(prev_r10.get("tokens_total", 0))
    delta_rows = calls - int(prev_rows)
    old_exp[exp_key] = {
        "file": "r10_generations.jsonl",
        "rows_in_file": calls,
        "unique_keys": len({r.get("call_id") for r in gen_rows}),
        "tokens_total": tokens_total,
        "breakdown": breakdown,
        "missing": False,
        "experiment_id": "G19-R10-COMBINED-CONTRACT-001",
        "note": "combined condition only (20 scenes, 20 base + 10 schema-only retries); early-stopped per preregistered negative gate; baseline condition 0 calls; calls = rows including retries",
    }
    nd["generation_rows_including_retries"] = int(nd.get("generation_rows_including_retries", 0)) + delta_rows
    nd["unique_keys"] = nd["generation_rows_including_retries"]
    nd["tokens_total"] = int(nd.get("tokens_total", 0)) + delta_tokens
    for k in ("input", "output", "reasoning", "cache_read", "cache_write"):
        nd["tokens_breakdown"][k] = int(nd["tokens_breakdown"].get(k, 0)) + (breakdown[k] - int((prev_r10.get("breakdown") or {}).get(k, 0)))
    nd["note"] = (
        "A7.2 actual OpenCode Go generations (user priority 61, formats 48, single 12, banter 24, retry_H 16, "
        "R10 combined 30 calls incl. 10 retries) all counted including retry attempts. Stream probe 4 calls token usage "
        "not instrumented -> excluded, not fabricated. Direct paid API 0 calls/$0. Does not include concurrent A7.1 agent generation."
    )

    c = metrics["conditions"]["combined"]
    r10 = {
        "experiment_id": "G19-R10-COMBINED-CONTRACT-001",
        "gate_record": "G19-R10-QUALITY-GATE-002",
        "validation_003": "NOT_STARTED_EARLY_STOP_NEGATIVE",
        "scenes_planned": 100, "scenes_evaluated": metrics["conditions"]["combined"]["n_scenes"],
        "early_stop_triggered": metrics["early_stop"]["triggered"],
        "status": gate["status"], "gate_passed": gate["gate_passed"],
        "early_stop": metrics["early_stop"],
        "after_retry_strict_contract": c["after_retry_contract_pass"],
        "first_attempt_strict_contract": c["first_attempt_contract_pass"],
        "p1_user_addressing_all_rows": c["user_response"]["p1_all_rows"]["responded"],
        "p1_user_addressing_strict_only": c["user_response"]["p1_all_rows"]["responded_strict_only"],
        "all_user_rows_addressed": c["user_response"]["all_user_rows"]["responded"],
        "retry_called": c["retry_called"], "retry_rate": c["retry_rate"],
        "retry_success_given_retry": c["retry_success_given_retry"],
        "first_attempt_failure_categories": c["first_attempt_failure_categories"],
        "final_failure_categories": c["final_failure_categories"],
        "combined_calls": c["calls"], "baseline_calls": 0,
        "tokens_total": tokens_total, "tokens_breakdown": breakdown,
        "harness_wall_ms_p50": c["tokens_and_harness_latency"]["harness_wall_ms_p50"],
        "harness_wall_ms_p95": c["tokens_and_harness_latency"]["harness_wall_ms_p95"],
        "failed_first_attempt_cli_error_rc1_empty_output": 8,
        "failed_first_attempt_nonempty_contract_violation": 2,
        "separate_metrics": {
            "banter": c["banter_separate"], "repetition": c["repetition_separate"],
            "persona_memory": c["persona_memory_separate"], "format": c["format"],
        },
        "note": "OpenCode Go isolated sessions; paid direct API 0/$0; GPU 0; T3/OpenCode wall is harness latency not direct API latency; quality heuristic/unvalidated; no tuning on holdout after early stop.",
    }
    state["key_results"]["r10_combined_contract"] = r10

    b = state["budgets"]
    measured = int(b["token_measured_total"]) + delta_tokens
    b["token_measured_total"] = measured
    b["token_remaining"] = int(b["token_cap"]) - measured
    b["a72_tokens"] = int(b.get("a72_tokens", 0)) + delta_tokens
    b["gpu_used_cu"] = 30.4
    b["gpu_remaining_cu"] = 49.6
    b["paid_api_calls"] = 0
    b["paid_api_usd"] = 0
    b["additional_cu_purchase"] = False

    arts = state.setdefault("artifacts", [])
    for a in ["R10_COMBINED_CONTRACT_REPORT.md", "data/r10_holdout.jsonl", "data/r10_prompts_frozen.json",
              "data/r10_preregistration.json", "data/r10_generations.jsonl", "data/r10_generation_meta.json",
              "results/r10_metrics.json", "results/r10_gate.json", "results/r10_early_stop.json",
              "results/r10_cost_latency.json", "results/r10_rows.csv", "results/r10_examples.json",
              "results/r10_failure_analysis.json", "results/r10_post_freeze_notes.json",
              "scripts/r10_prompts.py", "scripts/build_r10_holdout.py", "scripts/generate_r10.py",
              "scripts/evaluate_r10.py", "scripts/analyze_r10_failures.py", "tests/test_r10_contract.py"]:
        if a not in arts:
            arts.append(a)

    unv = state.setdefault("unverified", [])
    note_u = "G19-R10 validation-003 (100 new scenes replication + 40-pair blind sample + non-DeepSeek judge) not started: primary early-stopped negative at 20 scenes"
    if note_u not in unv:
        unv.append(note_u)

    state["next_priorities"] = [
        "R10 negative early-stop: do not tune on holdout; separately diagnose OpenCode CLI returncode=1 error-event empty outputs (store error payload) and preregister a split transport-vs-format retry study on new scenes",
        "Owner approval for direct API Pilot1<=10JPY using existing adapter (unchanged); measure real TTFT/usage/cache/billing",
        "Human evaluation of existing 60 blind pairs + Antigravity Neon independent judge (0 raters so far; R10 blind sample not created because gate failed)",
        "Android device integration/E2E + PSD regression + 6 demos (evidence labels); existing candidate unchanged",
        "After terms confirmation: real DeepSeek/human labels for GPU distillation; compare pretrained tiny Japanese encoder",
    ]
    state["updated"] = now_jst()
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"calls": calls, "tokens_total": tokens_total, "breakdown": breakdown,
                      "state_tokens_total": nd["tokens_total"], "budget_measured": measured,
                      "budget_remaining": b["token_remaining"], "a72_tokens": b["a72_tokens"],
                      "status": gate["status"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

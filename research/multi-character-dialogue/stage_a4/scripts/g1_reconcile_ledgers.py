#!/usr/bin/env python3
"""Read-only CU/token rollup reconciliation for G1 CPU prep.

Canonical ledgers are owned by the workflow; this script NEVER writes them.
It recomputes expected CU and token totals from source ledgers/artifacts and
records every stale field plus recommended updates for the workflow in
stage_a4/results/g1_ledger_reconciliation.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
REPO_ROOT = RESEARCH_DIR.parents[1]
DEFAULT_OUT = STAGE_A4 / "results" / "g1_ledger_reconciliation.json"
JST = timezone(timedelta(hours=9))

CANONICAL_LEDGERS = [
    "research/multi-character-dialogue/GOAL_REGISTRY.json",
    "research/multi-character-dialogue/EXPERIMENT_LEDGER.json",
    "research/multi-character-dialogue/RESEARCH_STATE.json",
    "research/multi-character-dialogue/GPU_RESOURCE_LEDGER.json",
    "research/multi-character-dialogue/TOKEN_USAGE_LEDGER.json",
    "research/multi-character-dialogue/LIVE_STATUS.json",
    "research/multi-character-dialogue/GPU_LIVE_STATUS.json",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(rel: str) -> dict:
    return json.loads((REPO_ROOT / rel).read_text(encoding="utf-8"))


def git_status_porcelain(paths: list[str]) -> list[str]:
    try:
        out = subprocess.check_output(["git", "status", "--porcelain", "--", *paths], cwd=str(REPO_ROOT), text=True)
    except Exception:
        return ["git_status_unavailable"]
    return [line for line in out.splitlines() if line.strip()]


def reconcile() -> dict:
    gpu_ledger = load("research/multi-character-dialogue/GPU_RESOURCE_LEDGER.json")
    tok_ledger = load("research/multi-character-dialogue/TOKEN_USAGE_LEDGER.json")
    state = load("research/multi-character-dialogue/RESEARCH_STATE.json")
    live = load("research/multi-character-dialogue/LIVE_STATUS.json")
    gpu_live = load("research/multi-character-dialogue/GPU_LIVE_STATUS.json")
    a2_gpu = load("research/multi-character-dialogue/stage_a2/GPU_RESOURCE_LEDGER.json")
    a3_gpu = load("research/multi-character-dialogue/stage_a3/GPU_RESOURCE_LEDGER.json")
    e1_teacher_summary = load("research/multi-character-dialogue/stage_a4/data/e1_teacher.summary.json")
    e1_judge_summary = load("research/multi-character-dialogue/stage_a4/data/e1_judge.summary.json")
    e1_teacher_lines = [
        json.loads(l)
        for l in (RESEARCH_DIR / "stage_a4" / "data" / "e1_teacher.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    e1_judge_lines = [
        json.loads(l)
        for l in (RESEARCH_DIR / "stage_a4" / "data" / "e1_judge.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]

    # --- CU reconciliation anchored on Colab balance snapshots ---
    a2_start = float(a2_gpu["cu_start"])
    a2_end = float(a2_gpu["cu_end"])
    a2_used = round(a2_start - a2_end, 2)
    a3_start = float(a3_gpu["baseline_before_a3_cu"])
    a3_end = float(a3_gpu["final_balance_cu"])
    a3_used = round(a3_start - a3_end, 2)
    pre_e1_start = float(gpu_ledger["stage_a4"]["balance_start_cu"])
    pre_e1_end = float(gpu_ledger["stage_a4"]["balance_end_cu"])
    pre_e1_explicit = round(float(gpu_ledger["stage_a4"]["cu_used"]), 2)
    pre_e1_implied = round(pre_e1_start - pre_e1_end, 2)
    e1_before = float(gpu_ledger["stage_a4_gpu"]["balance_before"])
    e1_after = float(gpu_ledger["stage_a4_gpu"]["balance_after"])
    e1_used = round(e1_before - e1_after, 2)
    e1_reported = round(float(gpu_ledger["stage_a4_gpu"]["cu_used"]), 2)
    current_balance = float(gpu_ledger["current_balance"]["balance_cu"])
    total_from_balance = round(a2_start - current_balance, 2)
    cap = int(gpu_ledger["budget"]["gpu_cu_total_cap"])
    reserve_min = int(gpu_ledger["budget"]["reserve_min_cu"])
    expected_remaining = round(cap - total_from_balance, 2)
    gap_pre_to_e1 = round(pre_e1_end - e1_before, 2)
    stage_a4_total_implied = round(total_from_balance - a2_used - a3_used, 2)
    sum_explicit_components = round(a2_used + a3_used + pre_e1_explicit + e1_reported, 2)
    gpu_reconciled = {
        "source_anchors": {
            "stage_a2_start_balance_cu": a2_start,
            "stage_a2_end_balance_cu": a2_end,
            "stage_a2_cu_derived": a2_used,
            "stage_a3_start_balance_cu": a3_start,
            "stage_a3_end_balance_cu": a3_end,
            "stage_a3_cu_derived": a3_used,
            "stage_a4_pre_e1_start_balance_cu": pre_e1_start,
            "stage_a4_pre_e1_end_balance_cu": pre_e1_end,
            "stage_a4_pre_e1_explicit_cu": pre_e1_explicit,
            "stage_a4_pre_e1_balance_implied_cu": pre_e1_implied,
            "unexplained_gap_pre_e1_end_to_e1_start_cu": gap_pre_to_e1,
            "stage_a4_e1_start_balance_cu": e1_before,
            "stage_a4_e1_end_balance_cu": e1_after,
            "stage_a4_e1_cu_derived": e1_used,
            "stage_a4_e1_reported_cu": e1_reported,
            "current_balance_cu": current_balance,
            "cap_cu": cap,
            "reserve_min_cu": reserve_min,
        },
        "recomputed_totals": {
            "total_used_cu_from_balance": total_from_balance,
            "remaining_cu": expected_remaining,
            "stage_a4_total_cu_implied": stage_a4_total_implied,
            "sum_of_explicit_components_cu": sum_explicit_components,
            "explicit_component_gap_cu": round(total_from_balance - sum_explicit_components, 2),
            "reserve_ok": current_balance >= reserve_min,
        },
        "canonical_values": {
            "gpu_resource_ledger_usage_total_used_cu": gpu_ledger["usage"]["total_used_cu"],
            "gpu_resource_ledger_usage_remaining_cu": gpu_ledger["usage"]["remaining_cu"],
            "gpu_resource_ledger_current_balance_cu": gpu_ledger["current_balance"]["balance_cu"],
            "gpu_resource_ledger_stage_a4_cu_attempted": gpu_ledger["usage"]["stage_a4_cu_attempted"],
            "gpu_resource_ledger_stage_a4_e1_gpu_cu": gpu_ledger["usage"]["stage_a4_e1_gpu_cu"],
            "gpu_resource_ledger_stage_a4_cu_used": gpu_ledger["stage_a4"]["cu_used"],
            "live_status_gpu_used_cu": live["gpu"]["used_cu"],
            "live_status_gpu_remaining_cu": live["gpu"]["remaining_cu"],
            "live_status_gpu_balance_cu": live["gpu"]["balance_cu"],
            "gpu_live_status_gpu_used_cu": gpu_live["gpu_used_cu"],
            "gpu_live_status_gpu_remaining_cu": gpu_live["gpu_remaining_cu"],
            "gpu_live_status_gpu_balance_cu": gpu_live["gpu_balance_cu"],
            "research_state_gpu_total_used_cu": state["budget"]["gpu_total_used_cu"],
            "research_state_gpu_remaining_cu": state["budget"]["gpu_remaining_cu"],
            "research_state_gpu_balance_cu": state["budget"]["gpu_current_balance_cu"],
            "research_state_gpu_used_cu_stage_a4": state["budget"]["gpu_used_cu_stage_a4"],
        },
        "canonical_ok": {
            "gpu_resource_ledger_total_matches_balance": float(gpu_ledger["usage"]["total_used_cu"]) == total_from_balance,
            "gpu_resource_ledger_remaining_matches_balance": float(gpu_ledger["usage"]["remaining_cu"]) == expected_remaining,
            "gpu_resource_ledger_balance_matches": float(gpu_ledger["current_balance"]["balance_cu"]) == current_balance,
            "live_status_gpu_matches": float(live["gpu"]["used_cu"]) == total_from_balance and float(live["gpu"]["remaining_cu"]) == expected_remaining,
            "gpu_live_status_matches": float(gpu_live["gpu_used_cu"]) == total_from_balance and float(gpu_live["gpu_remaining_cu"]) == expected_remaining,
            "research_state_gpu_stale": not (
                float(state["budget"]["gpu_total_used_cu"]) == total_from_balance
                and float(state["budget"]["gpu_remaining_cu"]) == expected_remaining
                and float(state["budget"]["gpu_current_balance_cu"]) == current_balance
            ),
        },
        "discrepancies": [
            {
                "field": "GPU_RESOURCE_LEDGER.usage.total_used_cu vs explicit component sum",
                "canonical": gpu_ledger["usage"]["total_used_cu"],
                "recomputed": total_from_balance,
                "component_sum": sum_explicit_components,
                "explanation": "Total 14.19 equals cumulative balance drop 271.07 -> 256.88 and is correct. Explicit components sum to 13.75 because the pre-E1 stage_a4 attempt is recorded as 0.36 (258.97 -> 258.61 = 0.36) while the balance-implied pre-E1 spend to 258.17 is 0.80 (258.97 -> 258.17); the 0.44 gap is between pre-E1 end 258.61 and E1 start 258.17, a ledger bookkeeping gap, not extra GPU spend.",
                "recommended_workflow_action": "Keep total_used_cu=14.19, remaining_cu=65.81, balance_cu=256.88 (balance-anchored). Annotate stage_a4 pre-E1 implied CU=0.80 (or reconcile the 0.44 gap) and stage_a4_cu_implied_total=2.09. Do not alter canonical ledgers from an experiment branch.",
            },
            {
                "field": "GPU_RESOURCE_LEDGER.usage.stage_a4_cu_attempted / stage_a4.cu_used / stage_a4.outcome",
                "canonical": {
                    "stage_a4_cu_attempted": gpu_ledger["usage"]["stage_a4_cu_attempted"],
                    "stage_a4_cu_used": gpu_ledger["stage_a4"]["cu_used"],
                    "stage_a4_outcome": gpu_ledger["stage_a4"]["outcome"],
                },
                "recomputed": {
                    "stage_a4_total_cu_implied": stage_a4_total_implied,
                    "stage_a4_e1_cu": e1_used,
                    "stage_a4_gpu_status": gpu_ledger["stage_a4_gpu"]["status"],
                },
                "explanation": "stage_a4.outcome still says A4-E1_GPU_BLOCKED_NO_RESULT (pre-E1 attempt) although stage_a4_gpu records the completed A4-E1 T4 run (1.29 CU). The 0.36 field covers only the earlier attempted run (explicit 0.36; balance-implied pre-E1 0.80).",
                "recommended_workflow_action": "Relabel stage_a4 as pre-E1 attempted run (0.36 explicit / 0.80 balance-implied) and record completed stage_a4_gpu 1.29 CU separately; total stage_a4=2.09 CU.",
            },
            {
                "field": "RESEARCH_STATE.budget GPU rollup",
                "canonical": {k: state["budget"].get(k) for k in ("gpu_total_used_cu", "gpu_remaining_cu", "gpu_balance_cu", "gpu_used_cu_stage_a4", "gpu_used_cu_total", "gpu_current_balance_cu")},
                "recomputed": {
                    "gpu_total_used_cu": total_from_balance,
                    "gpu_remaining_cu": expected_remaining,
                    "gpu_balance_cu": current_balance,
                    "gpu_used_cu_stage_a4": stage_a4_total_implied,
                    "gpu_current_balance_cu": current_balance,
                },
                "explanation": "RESEARCH_STATE.budget is stale relative to GPU_RESOURCE_LEDGER and current balance 256.88; it still reflects the pre-E1 0.36 attempt at balance 258.61.",
                "recommended_workflow_action": "Set gpu_total_used_cu=14.19, gpu_remaining_cu=65.81, gpu_balance_cu=256.88, gpu_used_cu_stage_a4=2.09 (or explicit 0.36 + implied gap 0.44 + E1 1.29 with note), gpu_current_balance_cu=256.88.",
            },
        ],
    }

    # --- token reconciliation from JSONL and summaries ---
    teacher_in = sum(int(r.get("tokens_in", 0) or 0) for r in e1_teacher_lines)
    teacher_out = sum(int(r.get("tokens_out", 0) or 0) for r in e1_teacher_lines)
    judge_in = sum(int(r.get("tokens_in", 0) or 0) for r in e1_judge_lines)
    judge_out = sum(int(r.get("tokens_out", 0) or 0) for r in e1_judge_lines)
    teacher_total = teacher_in + teacher_out
    judge_total = judge_in + judge_out
    stage_a4_tokens = teacher_total + judge_total
    a2_tokens = int(tok_ledger["usage"]["stage_a2_research_tokens_reported"])
    a3_tokens = int(tok_ledger["usage"]["stage_a3_measured_tokens"]["total"])
    cap_tokens = int(tok_ledger["budget"]["research_token_cap"])
    total_tokens = a2_tokens + a3_tokens + stage_a4_tokens
    remaining_tokens = cap_tokens - total_tokens
    tok_reconciled = {
        "source_anchors": {
            "e1_teacher_records": len(e1_teacher_lines),
            "e1_teacher_tokens_in": teacher_in,
            "e1_teacher_tokens_out": teacher_out,
            "e1_teacher_total": teacher_total,
            "e1_judge_records": len(e1_judge_lines),
            "e1_judge_tokens_in": judge_in,
            "e1_judge_tokens_out": judge_out,
            "e1_judge_total": judge_total,
            "e1_teacher_summary_matches_jsonl": (
                sum(int(m.get("tokens_in", 0)) for m in e1_teacher_summary["methods"].values()) == teacher_in
                and sum(int(m.get("tokens_out", 0)) for m in e1_teacher_summary["methods"].values()) == teacher_out
            ),
            "e1_judge_summary_matches_jsonl": (
                e1_judge_summary["tokens_in"] == judge_in and e1_judge_summary["tokens_out"] == judge_out
            ),
            "stage_a4_e1_gpu_ledger_matches_jsonl": (
                tok_ledger["stage_a4_e1_gpu"]["teacher"]["input"] == teacher_in
                and tok_ledger["stage_a4_e1_gpu"]["teacher"]["output"] == teacher_out
                and tok_ledger["stage_a4_e1_gpu"]["judge"]["input"] == judge_in
                and tok_ledger["stage_a4_e1_gpu"]["judge"]["output"] == judge_out
                and tok_ledger["stage_a4_e1_gpu"]["total"] == stage_a4_tokens
            ),
            "stage_a4_a4e1_teacher_record_matches": (
                tok_ledger["stage_a4_a4e1_teacher"]["tokens_in"] == teacher_in
                and tok_ledger["stage_a4_a4e1_teacher"]["tokens_out"] == teacher_out
                and tok_ledger["stage_a4_a4e1_teacher"]["total"] == teacher_total
            ),
        },
        "recomputed_totals": {
            "stage_a2_tokens": a2_tokens,
            "stage_a3_tokens": a3_tokens,
            "stage_a4_tokens": stage_a4_tokens,
            "total_measured_tokens": total_tokens,
            "remaining_measured_tokens": remaining_tokens,
            "token_cap": cap_tokens,
        },
        "canonical_values": {
            "token_ledger_total_measured_tokens": tok_ledger["usage"]["total_measured_tokens"],
            "token_ledger_remaining_measured_tokens": tok_ledger["usage"]["remaining_measured_tokens"],
            "token_ledger_usage_stage_a4_measured_tokens": tok_ledger["usage"]["stage_a4_measured_tokens"],
            "token_ledger_stage_a4_measured_tokens": tok_ledger["stage_a4"]["measured_tokens"],
            "token_ledger_stage_a4_gpu_attempts_cu": tok_ledger["stage_a4"]["gpu_attempts_cu"],
            "live_status_measured_total": live["tokens"]["measured_total"],
            "live_status_remaining": live["tokens"]["remaining"],
            "research_state_tokens_total_accounted": state["budget"]["tokens_total_accounted"],
            "research_state_tokens_remaining": state["budget"]["tokens_remaining"],
            "gpu_live_status_token_sum": (
                gpu_live["teacher_tokens_in"] + gpu_live["teacher_tokens_out"] + gpu_live["judge_tokens_in"] + gpu_live["judge_tokens_out"]
            ),
        },
        "canonical_ok": {
            "token_ledger_total_matches_recomputed": int(tok_ledger["usage"]["total_measured_tokens"]) == total_tokens,
            "token_ledger_remaining_matches_recomputed": int(tok_ledger["usage"]["remaining_measured_tokens"]) == remaining_tokens,
            "token_ledger_stage_a4_measured_stale": int(tok_ledger["usage"]["stage_a4_measured_tokens"]) != stage_a4_tokens,
            "live_status_tokens_stale": int(live["tokens"]["measured_total"]) != total_tokens,
            "research_state_tokens_stale": int(state["budget"]["tokens_total_accounted"]) != total_tokens,
            "gpu_live_status_token_sum_matches": (
                gpu_live["teacher_tokens_in"] + gpu_live["teacher_tokens_out"] + gpu_live["judge_tokens_in"] + gpu_live["judge_tokens_out"]
            )
            == stage_a4_tokens,
        },
        "discrepancies": [
            {
                "field": "TOKEN_USAGE_LEDGER.usage.stage_a4_measured_tokens",
                "canonical": tok_ledger["usage"]["stage_a4_measured_tokens"],
                "recomputed": stage_a4_tokens,
                "explanation": "Top-level total_measured_tokens=4,099,547 already includes stage_a4 124,398 (3,414,744 + 560,405 + 124,398), but the stage_a4 breakdown field and note still say 0 / no saved outputs, and stage_a4.measured_tokens=0.",
                "recommended_workflow_action": "Set usage.stage_a4_measured_tokens=124398 and stage_a4.measured_tokens=124398; update stage_a4_note and stage_a4_a4e1_teacher.note to note completed T4 teacher+judge tokens (teacher 99,483; judge 24,915; total 124,398), and set updated_jst.",
            },
            {
                "field": "RESEARCH_STATE.budget token rollup",
                "canonical": {
                    "tokens_total_accounted": state["budget"]["tokens_total_accounted"],
                    "tokens_remaining": state["budget"]["tokens_remaining"],
                },
                "recomputed": {"tokens_total_accounted": total_tokens, "tokens_remaining": remaining_tokens},
                "explanation": "RESEARCH_STATE still reports the pre-E1 total 3,975,149 / remaining 996,024,851; it omits the 124,398 measured A4-E1 teacher+judge tokens.",
                "recommended_workflow_action": "Set tokens_total_accounted=4099547, tokens_remaining=995900453; add tokens_stage_a4_measured=124398 if the schema is extended.",
            },
            {
                "field": "LIVE_STATUS.tokens",
                "canonical": {"measured_total": live["tokens"]["measured_total"], "remaining": live["tokens"]["remaining"]},
                "recomputed": {"measured_total": total_tokens, "remaining": remaining_tokens},
                "explanation": "LIVE_STATUS tokens block still reports 3,975,149 measured / 996,024,851 remaining, omitting A4-E1 tokens, while its GPU block already reflects 14.19 CU and balance 256.88.",
                "recommended_workflow_action": "Set measured_total=4099547 and remaining=995900453; preserve conservative reserved_unmeasured_store_tokens unless workflow policy changes.",
            },
        ],
    }

    canonical_hashes = {
        rel: sha256_file(REPO_ROOT / rel)
        for rel in CANONICAL_LEDGERS
        if (REPO_ROOT / rel).exists()
    }
    dirty = git_status_porcelain(CANONICAL_LEDGERS)
    return {
        "schema": "engawa-g1-ledger-reconciliation-v1",
        "experiment_id": "G1-EVAL-FIX-002/G1-AUDIT-002",
        "generated_jst": datetime.now(JST).isoformat(timespec="seconds"),
        "status": "READ_ONLY_RECONCILIATION_PROPOSED_TO_WORKFLOW",
        "g1_evidence": False,
        "gpu_used": False,
        "paid_api_calls": 0,
        "achieved_claim": False,
        "passed": False,
        "goal_status": "RESEARCHING",
        "canonical_ledgers_modified_by_this_script": False,
        "canonical_ledgers_git_dirty": bool(dirty),
        "canonical_ledgers_git_status": dirty,
        "canonical_ledger_sha256": canonical_hashes,
        "policy_note": "Per task rule, experiment branches must not edit canonical root ledgers; the workflow owns updates. This artifact records exact stale fields and recomputed values for the workflow to apply.",
        "gpu": gpu_reconciled,
        "tokens": tok_reconciled,
        "summary": {
            "gpu_total_used_cu_recomputed": total_from_balance,
            "gpu_remaining_cu_recomputed": expected_remaining,
            "gpu_balance_cu_current": current_balance,
            "gpu_canonical_total_ok": float(gpu_ledger["usage"]["total_used_cu"]) == total_from_balance,
            "gpu_explicit_components_sum": sum_explicit_components,
            "gpu_explicit_component_gap": round(total_from_balance - sum_explicit_components, 2),
            "gpu_research_state_stale": gpu_reconciled["canonical_ok"]["research_state_gpu_stale"],
            "tokens_total_measured_recomputed": total_tokens,
            "tokens_remaining_recomputed": remaining_tokens,
            "stage_a4_tokens_recomputed": stage_a4_tokens,
            "token_ledger_total_ok": int(tok_ledger["usage"]["total_measured_tokens"]) == total_tokens,
            "token_stage_a4_fields_stale": tok_reconciled["canonical_ok"]["token_ledger_stage_a4_measured_stale"],
            "live_status_tokens_stale": tok_reconciled["canonical_ok"]["live_status_tokens_stale"],
            "research_state_tokens_stale": tok_reconciled["canonical_ok"]["research_state_tokens_stale"],
            "all_recomputed_values_consistent": (
                total_tokens == a2_tokens + a3_tokens + stage_a4_tokens
                and remaining_tokens == cap_tokens - total_tokens
                and total_from_balance == round(a2_used + a3_used + stage_a4_total_implied, 2)
            ),
            "stale_rollups_identified": 6,
            "canonical_ledgers_modified": False,
        },
        "workflow_update_checklist": [
            "TOKEN_USAGE_LEDGER: stage_a4_measured_tokens=124398, stage_a4.measured_tokens=124398, notes/updated_jst.",
            "RESEARCH_STATE.budget: GPU total 14.19 / remaining 65.81 / balance 256.88 / stage_a4 2.09 (with 0.44 gap note); tokens 4,099,547 / remaining 995,900,453.",
            "LIVE_STATUS.tokens: measured_total=4099547, remaining=995900453.",
            "GPU_RESOURCE_LEDGER: annotate pre-E1 implied 0.80 vs explicit 0.36 and completed stage_a4_gpu 1.29 (total stage_a4 2.09); keep balance-anchored total 14.19.",
        ],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    result = reconcile()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("G1_RECONCILE_LEDGERS_DONE", out)
    print("summary", json.dumps(result["summary"], ensure_ascii=False))
    print("canonical_dirty", result["canonical_ledgers_git_dirty"], result["canonical_ledgers_git_status"])


if __name__ == "__main__":
    main()

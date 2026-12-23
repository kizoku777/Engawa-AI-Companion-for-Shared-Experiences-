#!/usr/bin/env python3
"""Stage A8-API prompt comparison: A,D,G,U,V,W,X,Y,Z on 8 shared scenes + V/Y on all 26 scenes."""
from __future__ import annotations
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
sys.path.insert(0, str(HERE))
import budget_guard as BG  # noqa: E402
import direct_api_a8 as D  # noqa: E402
import prompts_a8 as PR  # noqa: E402

SHARED = [
    "a8_user_game_failure_single", "a8_user_question_single", "a8_quiet_viewing_single", "a8_boss_victory_single",
    "a8_action_enemy_approach_duo", "a8_user_interruption_duo", "a8_character_disagreement_duo", "a8_user_joke_duo",
]
METHODS_SHARED = ["A", "D", "G", "U", "V", "W", "X", "Y", "Z"]


def load_scenarios():
    p = STAGE / "data" / "scenarios_a8.jsonl"
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def run_one(client, req_id, sc, method, fmt, stream, max_tokens):
    prompt = PR.build_method_prompt(sc, method, fmt=fmt if method == "V" else None)
    return client.call(req_id, prompt=prompt, experiment="prompt_comparison", method=method,
                       scenario_id=sc["id"], mode=sc["mode"], output_format=fmt, stream=stream,
                       max_tokens=max_tokens, timeout_s=25.0, purpose=f"Stage A8 prompt comparison {method}")


def main():
    scs = {r["id"]: r for r in load_scenarios()}
    guard = BG.BudgetGuard()
    client = D.DirectDeepSeekClient(guard)
    done = set()
    summary = {"schema": "engawa-a8-prompt-comparison-run-v1", "generated_at_jst": BG.iso_jst(), "calls": []}
    # 1) shared 8 scenes x 9 methods
    for sid in SHARED:
        sc = scs[sid]
        for m in METHODS_SHARED:
            req_id = f"pc_{sid}_{m}"
            if (STAGE / "data" / "raw_calls.jsonl").exists():
                # avoid duplicate paid re-run on restart
                if any((json.loads(l).get("request_id") == req_id) for l in open(STAGE / "data" / "raw_calls.jsonl", encoding="utf-8") if l.strip()):
                    continue
            fmt = "pipe" if m == "W" else "json_full"
            stream = (m != "X")
            max_tokens = 180 if m == "W" else (240 if m == "Z" else 220)
            rec = run_one(client, req_id, sc, m, fmt, stream, max_tokens)
            summary["calls"].append({"request_id": req_id, "method": m, "scenario_id": sid, "mode": sc["mode"],
                                     "status": rec["status"], "raw_parse": rec["raw_parse_success"],
                                     "ttft_ms": rec["ttft_ms"], "full_ms": rec["full_ms"],
                                     "cost_jpy": rec["cost_jpy_accounting"]})
            if rec["status"] == "budget_stopped":
                print("A8_BUDGET_STOP during prompt_comparison")
                break
        if summary["calls"] and summary["calls"][-1]["status"] == "budget_stopped":
            break
    # 2) V and Y on all 26 scenes (reuse already-run shared ones; run remaining scene ids only)
    ordered = [r["id"] for r in load_scenarios()]
    for sid in ordered:
        for m in ("V", "Y"):
            req_id = f"pc_{sid}_{m}"
            if any(c["request_id"] == req_id for c in summary["calls"]):
                continue
            if (STAGE / "data" / "raw_calls.jsonl").exists():
                if any((json.loads(l).get("request_id") == req_id) for l in open(STAGE / "data" / "raw_calls.jsonl", encoding="utf-8") if l.strip()):
                    continue
            sc = scs[sid]
            rec = run_one(client, req_id, sc, m, "json_full", True, 220)
            summary["calls"].append({"request_id": req_id, "method": m, "scenario_id": sid, "mode": sc["mode"],
                                     "status": rec["status"], "raw_parse": rec["raw_parse_success"],
                                     "ttft_ms": rec["ttft_ms"], "full_ms": rec["full_ms"],
                                     "cost_jpy": rec["cost_jpy_accounting"]})
            if rec["status"] == "budget_stopped":
                print("A8_BUDGET_STOP during V/Y all26")
                break
        if summary["calls"] and summary["calls"][-1]["status"] == "budget_stopped":
            break
    summary["guard_snapshot"] = guard.snapshot()
    (STAGE / "results" / "prompt_comparison_run.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A8_PROMPT_COMPARISON_DONE", json.dumps({"calls": len(summary["calls"]),
                                                   "guard": {k: summary["guard_snapshot"][k] for k in ("calls_settled", "committed_jpy_guard", "committed_jpy_accounting", "remaining_usable_jpy", "auto_stopped")}}, ensure_ascii=False))


if __name__ == "__main__":
    main()

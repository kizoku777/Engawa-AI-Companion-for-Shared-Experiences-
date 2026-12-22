#!/usr/bin/env python3
"""Build Stage A3 token/GPU ledgers from actual local artifacts."""
from __future__ import annotations
import argparse, json, sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
A3 = HERE.parent


def load_jsonl(p):
    if not Path(p).exists(): return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--final-balance", type=float, required=True)
    ap.add_argument("--final-rate", type=float, default=0.0)
    ap.add_argument("--final-active", type=int, default=0)
    ap.add_argument("--sessions-json", default="")
    args = ap.parse_args()
    files = {
        "continuous": A3 / "data/teacher_runs/continuous.jsonl",
        "lookahead": A3 / "data/teacher_runs/lookahead.jsonl",
        "longterm": A3 / "data/teacher_runs/longterm.jsonl",
        "preference_candidates": A3 / "data/teacher_runs/preference_candidates.jsonl",
    }
    teacher = {}
    tot_in = tot_out = 0; tot_rows = tot_events = 0; tot_sec = 0.0
    for k, p in files.items():
        rows = load_jsonl(p)
        tin = sum(int(r.get("tokens_in", 0) or 0) for r in rows)
        tout = sum(int(r.get("tokens_out", 0) or 0) for r in rows)
        ev = sum(len(r.get("parsed", []) or []) for r in rows)
        sec = sum(float(r.get("seconds", 0) or 0) for r in rows)
        teacher[k] = {"path": str(p.relative_to(A3)).replace("\\", "/"), "records": len(rows), "parsed_events": ev,
                      "tokens_in": tin, "tokens_out": tout, "generation_seconds": round(sec, 2),
                      "role": "training_data_generation_pilot"}
        tot_in += tin; tot_out += tout; tot_rows += len(rows); tot_events += ev; tot_sec += sec
    teacher["total"] = {"records": tot_rows, "parsed_events": tot_events, "tokens_in": tot_in, "tokens_out": tot_out, "generation_seconds": round(tot_sec, 2),
                        "note": "lookahead is the retry run (teacher_runs2 identical copy, not double counted). An initial lookahead run truncated and was overwritten; its tokens were not logged separately and are omitted from the measured total."}
    # judge
    judge = {}
    for name, rel in (("preference_judge", "results/preference_judge.jsonl"), ("continuous_judge", "results/continuous_judge.jsonl")):
        rows = load_jsonl(A3 / rel)
        judge[name] = {"path": rel, "records": len(rows), "parse_ok": sum(1 for r in rows if r.get("parse_ok")),
                       "model": rows[0].get("judge_model") if rows else "Qwen/Qwen2.5-14B-Instruct",
                       "tokens_in": None, "tokens_out": None,
                       "token_note": "NOT INSTRUMENTED: run_a3_judge.py did not accumulate tokenizer token counts. Raw output text avg chars=%.1f; prompt includes rubric+candidate. Not included in measured token total." % (sum(len(r.get("raw", "") or "") for r in rows) / max(1, len(rows))),
                       "role": "independent_evaluation_synthetic_not_human_gt"}
    # realtime
    rt_rows = load_jsonl(A3 / "data/realtime/realtime.jsonl")
    gens = [r for r in rt_rows if r.get("kind") == "generation"]
    summary_p = A3 / "data/realtime/realtime.summary.json"
    summary = json.loads(summary_p.read_text(encoding="utf-8")) if summary_p.exists() else None
    status_p = A3 / "data/realtime/realtime.status.json"
    status = json.loads(status_p.read_text(encoding="utf-8")) if status_p.exists() else None
    rt_in = sum(int(g.get("tokens_in", 0) or 0) for g in gens)
    rt_out = sum(int(g.get("tokens_out", 0) or 0) for g in gens)
    rt = {"path": "data/realtime/realtime.jsonl", "kind": "actual_wallclock_runtime_demo_not_training",
          "records_generation_calls": len(gens), "displayed_events": sum(1 for r in rt_rows if r.get("kind") == "displayed"),
          "user_messages": sum(1 for r in rt_rows if r.get("kind") == "user_message"),
          "perception_events": sum(1 for r in rt_rows if r.get("kind") == "perception"),
          "wall_minutes_observed": (summary or {}).get("wall_minutes_observed") or (status or {}).get("wall_minutes"),
          "complete": bool(summary and summary.get("complete")),
          "tokens_in": rt_in, "tokens_out": rt_out,
          "note": "actual Qwen3-8B 4bit calls during 30-min real-time demo; tokens counted per logged generation record (input includes prompt/history, output includes generation)."}
    measured_in = tot_in + rt_in; measured_out = tot_out + rt_out
    token_ledger = {
        "schema": "engawa_a3_token_usage_v1",
        "generated_at_jst": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
        "budget": {"stage_a3_token_cap_total": 1000000000, "note": "total A3 tokens <= 1B instruction; measured subtotal far below cap; judge token counts not instrumented."},
        "separation": {
            "training_data_generation_pilot": teacher["total"],
            "independent_evaluation_synthetic_judge": judge,
            "runtime_demo_actual_wallclock": rt,
            "model_training_tokens": {"preference_ranker_training": {"tokens": 0, "note": "local CPU TF-IDF / e5-small embedding pairwise logistic; no LLM token consumption; e5 inputs not counted as API tokens"}},
            "unique_vs_epoch": {"unique_teacher_records": tot_rows, "unique_student_epochs": 0, "note": "no SFT/LoRA epochs were run in A3; teacher records are unique; lookahead retry copy not double counted."},
        },
        "measured_subtotal": {"tokens_in": measured_in, "tokens_out": measured_out, "total": measured_in + measured_out,
                             "includes": "teacher_runs 4 files + realtime demo generations; excludes judge (not instrumented) and initial overwritten lookahead run."},
        "judge_not_instrumented": True,
        "paid_api_tokens": {"deepseek_api_calls": 0, "cost_usd": 0},
    }
    (A3 / "TOKEN_USAGE_LEDGER.json").write_text(json.dumps(token_ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # GPU ledger
    start_balance = 263.18
    final_balance = args.final_balance
    a3_used = round(start_balance - final_balance, 2)
    sessions = json.loads(args.sessions_json) if args.sessions_json else [
        {"session": "engawa-mcd-a3a", "role": "teacher generation continuous/longterm/preference", "cu_note": "combined a3a+a3b drop 263.18 -> 261.29 = 1.89 CU"},
        {"session": "engawa-mcd-a3b", "role": "independent judge + lookahead retry completed earlier", "cu_note": "included in combined a3a+a3b drop"},
        {"session": "engawa-mcd-a3c", "role": "first realtime demo attempt (crashed at 0.41 min due to dict attribute bug)", "cu_delta": 0.95},
        {"session": "engawa-mcd-a3d", "role": "final 30-min realtime demo Qwen3-8B 4bit", "cu_delta": round(260.34 - final_balance, 2)},
    ]
    gpu = {
        "schema": "engawa_a3_gpu_resource_v1",
        "generated_at_jst": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
        "baseline_before_a3_cu": start_balance,
        "baseline_note": "balance before A3 extra GPU work (after Stage A2 stopped); from logs/cu_usage_log.jsonl",
        "sessions": sessions,
        "a3_additional_cu": a3_used,
        "a3_additional_cu_cap": 42.11,
        "a3_additional_cu_within_cap": a3_used <= 42.11,
        "total_stage_gpu_cap_note": "A3 total <= 50 CU budget（A3追加42.11 CU上限）; A3 actual addition ~= a3_additional_cu; Stage A/A2 historical usage not re-counted here",
        "final_balance_cu": final_balance,
        "final_rate_cu_per_hr": args.final_rate,
        "final_active_assignments": args.final_active,
        "reserve_min_cu": 30.0,
        "reserve_ok": final_balance >= 30.0,
        "paid_api_usd": 0,
        "rate_card_note": "Colab free L4 session observed rate ~2.73 CU/hr while active; free-tier CU balance observed via `colab --auth adc usage`",
        "evidence": ["stage_a3/logs/cu_usage_log.jsonl", "stage_a3/logs/*download*.log", "A3_FINAL verification command output recorded in FINAL_REPORT.md"],
    }
    (A3 / "GPU_RESOURCE_LEDGER.json").write_text(json.dumps(gpu, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # append cu log
    logp = A3 / "logs" / "cu_usage_log.jsonl"
    logp.parent.mkdir(parents=True, exist_ok=True)
    with open(logp, "a", encoding="utf-8") as f:
        f.write(json.dumps({"time_jst": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"), "balance_cu": final_balance,
                            "rate_cu_per_hr": args.final_rate, "active": args.final_active,
                            "note": "Stage A3 final verification: sessions stopped, active 0, balance/rate recorded; A3 additional CU %.2f" % a3_used}, ensure_ascii=False) + "\n")
    print("LEDGERS_DONE", "teacher_tokens", tot_in, tot_out, "rt_tokens", rt_in, rt_out, "a3_cu", a3_used, "final_balance", final_balance)


if __name__ == "__main__":
    main()

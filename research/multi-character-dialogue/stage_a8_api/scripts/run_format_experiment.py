#!/usr/bin/env python3
"""Stage A8-API output-format experiment: json_full, json_compact, ndjson, pipe on 4 shared scenes."""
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

SCENES = ["a8_user_question_duo", "a8_boss_victory_duo", "a8_calm_exploration_single", "a8_user_game_failure_single"]
FORMATS = ["json_full", "json_compact", "ndjson", "pipe"]


def main():
    p = STAGE / "data" / "scenarios_a8.jsonl"
    scs = {r["id"]: r for r in (json.loads(l) for l in open(p, encoding="utf-8") if l.strip())}
    rawp = STAGE / "data" / "raw_calls.jsonl"
    existing = {json.loads(l).get("request_id") for l in open(rawp, encoding="utf-8") if l.strip()} if rawp.exists() else set()
    guard = BG.BudgetGuard(); client = D.DirectDeepSeekClient(guard)
    results = []
    for sid in SCENES:
        for fmt in FORMATS:
            req_id = f"fmt_{sid}_{fmt}"
            if req_id in existing:
                continue
            sc = scs[sid]
            prompt = PR.build_format_prompt(sc, fmt)
            rec = client.call(req_id, prompt=prompt, experiment="format", method=f"FMT_{fmt}",
                              scenario_id=sid, mode=sc["mode"], output_format=fmt, stream=True,
                              max_tokens=220, timeout_s=25.0, purpose=f"Stage A8 format experiment {fmt}",
                              extra_meta={"format": fmt})
            results.append({"request_id": req_id, "scenario_id": sid, "mode": sc["mode"], "format": fmt,
                            "status": rec["status"], "raw_parse": rec["raw_parse_success"],
                            "normalized_parse": rec["normalized_parse_success"],
                            "raw_error": (rec.get("raw_parse") or {}).get("error"),
                            "norm_error": (rec.get("normalized_parse") or {}).get("error"),
                            "ttft_ms": rec["ttft_ms"], "first_utterance_ms": rec["first_meaningful_utterance_ms"],
                            "full_ms": rec["full_ms"], "empty_output": rec["empty_output"],
                            "cost_jpy": rec["cost_jpy_accounting"], "assistant_text": rec.get("assistant_text")})
            if rec["status"] == "budget_stopped":
                break
        if results and results[-1]["status"] == "budget_stopped":
            break
    out = {"schema": "engawa-a8-format-run-v1", "generated_at_jst": BG.iso_jst(),
           "results": results, "guard_snapshot": guard.snapshot()}
    (STAGE / "results" / "format_run.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    g = guard.snapshot()
    print("A8_FORMAT_DONE", json.dumps({"new_calls": len(results), "committed_jpy": g["committed_jpy_accounting"],
                                        "remaining_usable_jpy": g["remaining_usable_jpy"], "auto_stopped": g["auto_stopped"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

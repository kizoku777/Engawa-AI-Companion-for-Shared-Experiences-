#!/usr/bin/env python3
"""Stage A8-API utterance-count experiment: 1,2,3,4,6,dynamic lines on 4 shared scenes."""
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

SCENES = ["a8_user_question_duo", "a8_character_disagreement_duo", "a8_quiet_viewing_single", "a8_user_game_failure_single"]
TARGETS = [1, 2, 3, 4, 6, "dynamic"]


def main():
    p = STAGE / "data" / "scenarios_a8.jsonl"
    scs = {r["id"]: r for r in (json.loads(l) for l in open(p, encoding="utf-8") if l.strip())}
    existing = set()
    rawp = STAGE / "data" / "raw_calls.jsonl"
    if rawp.exists():
        existing = {json.loads(l).get("request_id") for l in open(rawp, encoding="utf-8") if l.strip()}
    guard = BG.BudgetGuard(); client = D.DirectDeepSeekClient(guard)
    results = []
    for sid in SCENES:
        for target in TARGETS:
            req_id = f"lc_{sid}_{target}"
            if req_id in existing:
                continue
            sc = scs[sid]
            prompt = PR.build_line_count_prompt(sc, target)
            rec = client.call(req_id, prompt=prompt, experiment="line_count", method=f"LINES_{target}",
                              scenario_id=sid, mode=sc["mode"], output_format="pipe", stream=True,
                              max_tokens=320, max_lines=6, timeout_s=25.0,
                              purpose=f"Stage A8 line-count experiment target={target}",
                              extra_meta={"target_lines": target})
            results.append({"request_id": req_id, "scenario_id": sid, "mode": sc["mode"], "target": target,
                            "status": rec["status"], "line_count": (rec.get("raw_parse") or {}).get("line_count"),
                            "raw_parse": rec["raw_parse_success"], "ttft_ms": rec["ttft_ms"],
                            "first_utterance_ms": rec["first_meaningful_utterance_ms"], "full_ms": rec["full_ms"],
                            "line_offsets_ms": rec["line_completion_offsets_ms"],
                            "cost_jpy": rec["cost_jpy_accounting"]})
            if rec["status"] == "budget_stopped":
                break
        if results and results[-1]["status"] == "budget_stopped":
            break
    out = {"schema": "engawa-a8-line-count-run-v1", "generated_at_jst": BG.iso_jst(),
           "results": results, "guard_snapshot": guard.snapshot()}
    (STAGE / "results" / "line_count_run.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    g = guard.snapshot()
    print("A8_LINE_COUNT_DONE", json.dumps({"new_calls": len(results), "committed_jpy": g["committed_jpy_accounting"],
                                            "remaining_usable_jpy": g["remaining_usable_jpy"], "auto_stopped": g["auto_stopped"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

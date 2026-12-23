#!/usr/bin/env python3
"""Stage A8-API thinking vs non-thinking comparison (2 guarded calls, same scene)."""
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


def main():
    p = STAGE / "data" / "scenarios_a8.jsonl"
    scs = {r["id"]: r for r in (json.loads(l) for l in open(p, encoding="utf-8") if l.strip())}
    sc = scs["a8_boss_victory_duo"]
    prompt = PR.build_method_prompt(sc, "V")
    rawp = STAGE / "data" / "raw_calls.jsonl"
    existing = {json.loads(l).get("request_id") for l in open(rawp, encoding="utf-8") if l.strip()} if rawp.exists() else set()
    guard = BG.BudgetGuard(); client = D.DirectDeepSeekClient(guard)
    out = []
    for req_id, thinking in (("think_disabled_01", False), ("think_enabled_01", True)):
        if req_id in existing:
            continue
        rec = client.call(req_id, prompt=prompt, experiment="thinking_mode", method="V",
                          scenario_id=sc["id"], mode=sc["mode"], output_format="json_full", stream=True,
                          max_tokens=400, thinking=thinking, timeout_s=40.0,
                          purpose="Stage A8 thinking vs non-thinking comparison")
        out.append({"request_id": req_id, "thinking": thinking, "status": rec["status"],
                    "reasoning_tokens": (rec.get("usage") or {}).get("reasoning_tokens"),
                    "completion_tokens": (rec.get("usage") or {}).get("completion_tokens"),
                    "input_tokens": (rec.get("usage") or {}).get("input_tokens"),
                    "ttft_ms": rec["ttft_ms"], "first_utterance_ms": rec["first_meaningful_utterance_ms"],
                    "full_ms": rec["full_ms"], "raw_parse": rec["raw_parse_success"],
                    "finish_reason": rec["finish_reason"], "cost_usd": rec["cost_usd"],
                    "cost_jpy": rec["cost_jpy_accounting"], "assistant_text": rec.get("assistant_text")})
        if rec["status"] == "budget_stopped":
            break
    result = {"schema": "engawa-a8-thinking-run-v1", "generated_at_jst": BG.iso_jst(), "results": out,
              "guard_snapshot": guard.snapshot()}
    (STAGE / "results" / "thinking_run.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    g = guard.snapshot()
    print("A8_THINKING_DONE", json.dumps({"new_calls": len(out), "committed_jpy": g["committed_jpy_accounting"],
                                          "remaining_usable_jpy": g["remaining_usable_jpy"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

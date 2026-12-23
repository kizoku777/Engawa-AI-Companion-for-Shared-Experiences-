#!/usr/bin/env python3
"""Stage A8-API smoke test: 2 guarded direct DeepSeek API requests (streaming)."""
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


def load_scenarios():
    p = STAGE / "data" / "scenarios_a8.jsonl"
    return [json.loads(l) for l in p.open(encoding="utf-8") if l.strip()]


def main():
    scs = {r["id"]: r for r in load_scenarios()}
    guard = BG.BudgetGuard()
    client = D.DirectDeepSeekClient(guard)
    results = []
    plan = [
        ("smoke_01_v_json_action_duo", "a8_action_enemy_approach_duo", "V", "json_full", True, 180),
        ("smoke_02_y_compact_user_question_duo", "a8_user_question_duo", "Y", "json_full", True, 180),
    ]
    for req_id, sid, method, fmt, stream, max_tokens in plan:
        sc = scs[sid]
        prompt = PR.build_method_prompt(sc, method)
        rec = client.call(req_id, prompt=prompt, experiment="smoke", method=method, scenario_id=sid,
                          mode=sc["mode"], output_format=fmt, stream=stream, max_tokens=max_tokens,
                          timeout_s=25.0, purpose="smoke connectivity/streaming/usage/parse check")
        results.append({
            "request_id": req_id, "scenario_id": sid, "method": method, "output_format": fmt,
            "status": rec.get("status"), "error": rec.get("error"), "finish_reason": rec.get("finish_reason"),
            "ttft_ms": rec.get("ttft_ms"), "first_meaningful_utterance_ms": rec.get("first_meaningful_utterance_ms"),
            "first_displayable_ms": rec.get("first_displayable_ms"), "full_ms": rec.get("full_ms"),
            "tokens_per_sec": rec.get("tokens_per_sec"), "usage": rec.get("usage"),
            "raw_parse_success": rec.get("raw_parse_success"), "normalized_parse_success": rec.get("normalized_parse_success"),
            "parse_error": (rec.get("raw_parse") or {}).get("error"),
            "empty_output": rec.get("empty_output"), "mojibake": rec.get("mojibake"),
            "assistant_text": rec.get("assistant_text"), "parsed_lines": (rec.get("raw_parse") or {}).get("lines"),
            "cost_usd": rec.get("cost_usd"), "cost_jpy_guard": rec.get("cost_jpy_guard"),
            "cost_jpy_accounting": rec.get("cost_jpy_accounting"), "charge_source": rec.get("charge_source"),
            "peak": rec.get("peak"), "prompt_chars": rec.get("prompt_chars"),
        })
        if rec.get("status") == "budget_stopped":
            break
    summary = {
        "schema": "engawa-a8-smoke-summary-v1",
        "generated_at_jst": BG.iso_jst(),
        "requests": results,
        "guard_snapshot": guard.snapshot(),
        "note": "Smoke only; direct DeepSeek API deepseek-flash non-thinking, stream=true. Not human evaluation.",
    }
    (STAGE / "results" / "smoke_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A8_SMOKE_DONE", json.dumps({
        "guard": guard.snapshot(),
        "requests": [{k: r[k] for k in ("request_id", "status", "ttft_ms", "first_meaningful_utterance_ms", "full_ms",
                                        "raw_parse_success", "normalized_parse_success", "empty_output",
                                        "cost_usd", "cost_jpy_accounting", "charge_source")} for r in results],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

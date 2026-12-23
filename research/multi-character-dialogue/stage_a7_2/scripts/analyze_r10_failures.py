#!/usr/bin/env python3
"""Post-generation analysis notes for R10 (no further model calls, no tuning)."""
from __future__ import annotations
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "results"


def now_jst():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def main():
    rows = [json.loads(l) for l in (DATA / "r10_generations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    metrics = json.loads((OUT / "r10_metrics.json").read_text(encoding="utf-8"))
    failures = [r for r in rows if not r.get("contract_pass")]
    first_fail = [r for r in rows if r.get("attempt") == 1 and not r.get("contract_pass")]
    retry_fail = [r for r in rows if r.get("attempt") == 2 and not r.get("contract_pass")]
    analysis = {
        "schema": "engawa-a72-r10-failure-analysis-v1",
        "generated_at_jst": now_jst(),
        "note": "Post-hoc diagnosis of measured outputs only; early-stop negative result is not changed and no tuning on holdout was performed. No further holdout calls were made.",
        "total_calls": len(rows),
        "first_attempt_failures": len(first_fail),
        "retry_failures": len(retry_fail),
        "first_attempt_failure_breakdown": dict(Counter(
            ("cli_error_rc1_empty_output" if (r.get("returncode") == 1 and "error" in (r.get("event_types") or []) and not (r.get("assistant_text") or "").strip())
             else ("nonempty_text_contract_violation" if (r.get("assistant_text") or "").strip() else "empty_output_other"))
            for r in first_fail)),
        "retry_failure_breakdown": dict(Counter(
            ("cli_error_rc1_empty_output" if (r.get("returncode") == 1 and "error" in (r.get("event_types") or []) and not (r.get("assistant_text") or "").strip())
             else ("nonempty_text_contract_violation" if (r.get("assistant_text") or "").strip() else "empty_output_other"))
            for r in retry_fail)),
        "cli_error_evidence": [
            {"call_id": r["call_id"], "returncode": r.get("returncode"), "timed_out": r.get("timed_out"),
             "event_types": r.get("event_types"), "output_tokens": (r.get("tokens") or {}).get("output"),
             "reasoning_tokens": (r.get("tokens") or {}).get("reasoning"),
             "input_tokens": (r.get("tokens") or {}).get("input"),
             "assistant_text_len": len(r.get("assistant_text") or "")}
            for r in failures if r.get("returncode") == 1 and "error" in (r.get("event_types") or [])
        ],
        "nonempty_contract_violations": [
            {"call_id": r["call_id"], "failure_category": r.get("failure_category"),
             "parse_error": r.get("parse_error"), "assistant_text": r.get("assistant_text")}
            for r in failures if r.get("returncode") != 1 and (r.get("assistant_text") or "").strip()
        ],
        "timeouts": sum(1 for r in rows if r.get("timed_out")),
        "tool_calls": sum(int(r.get("tool_calls") or 0) for r in rows),
        "unique_sessions": len({tuple(r.get("session_ids") or []) for r in rows}),
        "p1_note": "P1 gate denominator includes parse/contract failures as failures. One of two P1 misses (a7_c0023) is a heuristic false negative: first line reports current status metrics (満足度62%, 観測車の迷子, スタッフ2名) without cue tokens matched by a72_core.assess_user_response; the other (a7_c0058) is a final parse failure. Heuristic is NOT human/LLM truth.",
    }
    (OUT / "r10_failure_analysis.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    prereg = json.loads((DATA / "r10_preregistration.json").read_text(encoding="utf-8"))
    script_status = {}
    for name, old in prereg["hashes"]["scripts"].items():
        p = ROOT / "scripts" / name
        new = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
        script_status[name] = {"prereg_sha256": old, "current_sha256": new, "changed_after_freeze": new != old}
    notes = {
        "schema": "engawa-a72-r10-post-freeze-notes-v1",
        "recorded_at_jst": now_jst(),
        "prereg_frozen_hashes": prereg["hashes"],
        "current_script_hashes": script_status,
        "prompt_file_unchanged": hashlib.sha256((DATA / "r10_prompts_frozen.json").read_bytes()).hexdigest() == prereg["hashes"]["r10_prompts_frozen.json"],
        "holdout_file_unchanged": hashlib.sha256((DATA / "r10_holdout.jsonl").read_bytes()).hexdigest() == prereg["holdout"]["sha256"],
        "note": "evaluate_r10.py was fixed after the first 20 combined scenes were generated (before any further generation): initial grouping overwrote attempt 1 with attempt 2 in memory, so the first evaluation undercounted completed first attempts. Fix only corrects attempt-keyed grouping in the evaluator; generator, frozen prompts, holdout, parser thresholds and gates were not changed. Re-evaluation used the unchanged raw r10_generations.jsonl (30 calls). No additional model calls were made.",
    }
    (OUT / "r10_post_freeze_notes.json").write_text(json.dumps(notes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"first_breakdown": analysis["first_attempt_failure_breakdown"],
                      "retry_breakdown": analysis["retry_failure_breakdown"],
                      "changed_scripts": [k for k, v in script_status.items() if v["changed_after_freeze"]]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

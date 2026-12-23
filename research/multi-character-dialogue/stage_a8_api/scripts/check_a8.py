#!/usr/bin/env python3
"""Final Stage A8-API deliverable/budget/secret-leak consistency check (read-only)."""
from __future__ import annotations
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
sys.path.insert(0, str(HERE))
import budget_guard as BG  # noqa: E402

REQUIRED = [
    "DIRECT_API_FINAL_REPORT.md", "REAL_LATENCY_REPORT.md", "REAL_TOKEN_USAGE.csv", "REAL_API_COST_REPORT.md",
    "CACHE_HIT_REPORT.md", "PROMPT_COMPARISON.md", "OUTPUT_FORMAT_REPORT.md", "SINGLE_DUO_COMPARISON.md",
    "SAMPLE_DIALOGUES.md", "MONTHLY_COST_SIMULATION.csv", "API_BUDGET_LEDGER.json", "FAILURE_CASES.json",
    "GPU_RESEARCH_HANDOFF.md", "ANDROID_INTEGRATION_HANDOFF.md", "REPRODUCE.md", "README.md",
    "data/scenarios_a8.jsonl", "data/raw_calls.jsonl", "data/pricing_20261223.json", "data/prechecks.json",
    "results/analysis.json", "results/smoke_summary.json", "results/prompt_comparison_run.json",
    "results/line_count_run.json", "results/format_run.json", "results/cache_run.json",
    "results/thinking_run.json", "results/realtime_sim_run.json",
    "scripts/budget_guard.py", "scripts/direct_api_a8.py", "scripts/parsers_a8.py", "scripts/prompts_a8.py",
    "tests/test_budget_guard.py", "tests/test_direct_api_a8.py",
]


def load_deepseek_key():
    try:
        import direct_api_a8 as D
        return D.load_deepseek_api_key()
    except Exception:
        return None


def main():
    missing = [f for f in REQUIRED if not (STAGE / f).exists()]
    empty = [f for f in REQUIRED if (STAGE / f).exists() and (STAGE / f).is_file() and (STAGE / f).stat().st_size == 0]
    ledger = json.loads((STAGE / "API_BUDGET_LEDGER.json").read_text(encoding="utf-8")) if (STAGE / "API_BUDGET_LEDGER.json").exists() else {}
    t = ledger.get("totals", {})
    raw_rows = 0
    rp = STAGE / "data" / "raw_calls.jsonl"
    if rp.exists():
        raw_rows = sum(1 for l in open(rp, encoding="utf-8") if l.strip())
    key = load_deepseek_key()
    leaks = []
    if key:
        for p in STAGE.rglob("*"):
            if p.is_file() and p.suffix in (".json", ".jsonl", ".md", ".csv", ".txt", ".py", ".tsv"):
                try:
                    if key in p.read_text(encoding="utf-8", errors="ignore"):
                        leaks.append(str(p.relative_to(STAGE)))
                except Exception:
                    pass
    keys_in_ledger = []
    if ledger:
        txt = json.dumps(ledger, ensure_ascii=False)
        keys_in_ledger = [x for x in ("Bearer ", "Authorization", "api_key") if x in txt]
    checks = {
        "missing": missing, "empty": empty,
        "raw_rows": raw_rows, "ledger_calls_reserved": t.get("calls_reserved"), "ledger_calls_settled": t.get("calls_settled"),
        "open_reserved_jpy_guard": t.get("open_reserved_jpy_guard"),
        "committed_jpy_guard": t.get("committed_jpy_guard"), "committed_jpy_accounting": t.get("committed_jpy_accounting"),
        "committed_usd": t.get("committed_usd"),
        "usable_cap_jpy": ledger.get("usable_cap_jpy"), "absolute_cap_jpy": ledger.get("cap_jpy_absolute"),
        "auto_stopped": ledger.get("auto_stopped"),
        "key_leak_files": leaks, "ledger_sensitive_tokens": keys_in_ledger,
        "scenarios_count": sum(1 for l in open(STAGE / "data" / "scenarios_a8.jsonl", encoding="utf-8") if l.strip()) if (STAGE / "data" / "scenarios_a8.jsonl").exists() else 0,
    }
    ok = (not missing and not empty and raw_rows > 0 and not leaks and not keys_in_ledger
          and (t.get("committed_jpy_guard") or 0) <= (ledger.get("cap_jpy_absolute") or 10.0) + 1e-9
          and (t.get("open_reserved_jpy_guard") or 0) <= 1e-9
          and (t.get("committed_jpy_guard") or 0) <= (ledger.get("usable_cap_jpy") or 8.5) + 1e-9
          and checks["scenarios_count"] == 26)
    checks["OK"] = bool(ok)
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Read-only audit of A4-G3-CPU-REAL-002 trace/results (no model load, no GPU/API)."""
from __future__ import annotations

import json
import math
import statistics
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
MCD = STAGE.parent
RESULTS_PATH = STAGE / "results/a4_g3_cpu_real_002_results.json"
TRACE_PATH = STAGE / "results/a4_g3_cpu_real_002_trace.jsonl"
PREREG_PATH = STAGE / "results/a4_g3_cpu_real_002_prereg.json"
OUT_PATH = STAGE / "results/a4_g3_cpu_real_002_audit.json"
CANONICAL_LEDGERS = [
    "research/multi-character-dialogue/EXPERIMENT_LEDGER.json",
    "research/multi-character-dialogue/GOAL_REGISTRY.json",
    "research/multi-character-dialogue/RESEARCH_STATE.json",
    "research/multi-character-dialogue/GPU_RESOURCE_LEDGER.json",
    "research/multi-character-dialogue/TOKEN_USAGE_LEDGER.json",
    "research/multi-character-dialogue/RESEARCH_HEARTBEAT.json",
]


def now_jst():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def pct(vals, p):
    if not vals:
        return None
    xs = sorted(float(v) for v in vals)
    rank = math.ceil((p / 100.0) * len(xs))
    return round(xs[min(max(rank - 1, 0), len(xs) - 1)], 2)


def median_round(vals):
    return round(statistics.median(vals), 2) if vals else None


def git(args):
    p = subprocess.run(["git"] + args, cwd=str(MCD.parent.parent), capture_output=True, text=True)
    return p.returncode, p.stdout.strip()


def main():
    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    prereg = json.loads(PREREG_PATH.read_text(encoding="utf-8"))
    rows = [json.loads(l) for l in TRACE_PATH.read_text(encoding="utf-8").splitlines() if l.strip()]
    checks = []
    mismatches = []

    def check(name, actual, expected, tol=0.01):
        ok = False
        if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
            ok = abs(float(actual) - float(expected)) <= tol
        else:
            ok = actual == expected
        checks.append({"name": name, "actual": actual, "expected": expected, "ok": ok})
        if not ok:
            mismatches.append({"name": name, "actual": actual, "expected": expected})

    for policy, summary in results["policies"].items():
        prow = [r for r in rows if r["policy"] == policy]
        displayed = [r for r in prow if r["type"] == "displayed"]
        user_ev = [r for r in prow if r["type"] == "user_event"]
        done = [r for r in prow if r["type"] == "job_done"]
        emitted = [r for r in prow if r["type"] == "event_emitted"]
        job_purpose = {}
        for e in emitted:
            job_purpose[e["job_id"]] = e.get("purpose")
        check(f"{policy}.displayed_count", len(displayed), summary["displayed_count"])
        check(f"{policy}.user_event_count", len(user_ev), len(summary["user_results"]))
        # Stale tags.
        su = sum(1 for d in displayed if d.get("stale_user"))
        ss = sum(1 for d in displayed if d.get("stale_screen"))
        check(f"{policy}.stale_user_displayed_count", su, summary["stale_user_displayed_count"])
        check(f"{policy}.stale_screen_displayed_count", ss, summary["stale_screen_displayed_count"])
        # Consecutive stale-user run.
        run = max_run = 0
        for d in displayed:
            if d.get("stale_user"):
                run += 1
                max_run = max(max_run, run)
            else:
                run = 0
        check(f"{policy}.max_consecutive_stale_user", max_run, summary["max_consecutive_stale_user"])
        # Display gaps recomputed from raw displayed timestamps.
        ts = [float(d["t"]) for d in displayed]
        gaps = [round((ts[i] - ts[i - 1]) * 1000.0, 2) for i in range(1, len(ts))]
        check(f"{policy}.display_gap_p50_ms", median_round(gaps), summary["display_gap_p50_ms"], tol=0.25)
        check(f"{policy}.display_gap_p95_ms", pct(gaps, 95), summary["display_gap_p95_ms"], tol=0.25)
        check(f"{policy}.display_gap_p99_ms", pct(gaps, 99), summary["display_gap_p99_ms"], tol=0.25)
        check(f"{policy}.display_gap_max_ms", max(gaps) if gaps else None,
              summary["display_gap_max_ms"], tol=0.25)
        check(f"{policy}.display_stalls_over_3200ms",
              sum(1 for g in gaps if g > 3200.0), summary["display_stalls_over_3200ms"])
        check(f"{policy}.display_gaps_under_250ms",
              sum(1 for g in gaps if g < 250.0), summary["display_gaps_under_250ms"])
        # Screen commentary displayed mapping via event_emitted purpose.
        sc_any = [d for d in displayed if job_purpose.get(d["job_id"]) == "screen_commentary"]
        sc_fresh = [d for d in sc_any if not d.get("stale_screen")]
        check(f"{policy}.screen_commentary_displayed_count", len(sc_any),
              summary["screen_commentary_displayed_count"])
        check(f"{policy}.screen_commentary_fresh_displayed_count", len(sc_fresh),
              summary["screen_commentary_fresh_displayed_count"])
        # User reply latencies from raw user_event / displayed job timestamps.
        latencies = []
        for i, ur in enumerate(summary["user_results"]):
            jid = ur.get("first_displayed_job_id")
            if jid is None:
                latencies.append(None)
                continue
            match_u = user_ev[i]
            match_d = next((d for d in displayed if d["job_id"] == jid), None)
            if match_d is None:
                latencies.append(None)
                continue
            check(f"{policy}.user_result[{i}].user_t_ms", round(float(match_u["t"]) * 1000.0, 2),
                  round(float(ur["user_t"]) * 1000.0, 2), tol=0.05)
            lat = round((float(match_d["t"]) - float(match_u["t"])) * 1000.0, 2)
            latencies.append(lat)
            check(f"{policy}.user_result[{i}].reply_latency_ms", lat,
                  ur["reply_latency_ms"], tol=0.05)
        lats = [x for x in latencies if x is not None]
        check(f"{policy}.replied_user_count", len(lats), summary["replied_user_count"])
        check(f"{policy}.user_reply_p50_ms", median_round(lats), summary["user_reply_p50_ms"], tol=0.25)
        check(f"{policy}.user_reply_p95_ms", pct(lats, 95), summary["user_reply_p95_ms"], tol=0.25)
        check(f"{policy}.user_reply_p99_ms", pct(lats, 99), summary["user_reply_p99_ms"], tol=0.25)
        # Parse failures and cancel acks from job_done raw rows.
        check(f"{policy}.parse_failures", sum(1 for d in done if d.get("parse_failed")),
              summary["parse_failures"])
        acks = [d["cancel_ack_ms"] for d in done if d.get("cancel_ack_ms") is not None]
        check(f"{policy}.cancel_ack_count", len(acks), summary["cancel_ack_count"])
        check(f"{policy}.cancel_ack_median_ms",
              round(statistics.median(acks), 2) if acks else None,
              summary["cancel_ack_median_ms"])
        check(f"{policy}.cancel_ack_max_ms", max(acks) if acks else None,
              summary["cancel_ack_max_ms"])
        check(f"{policy}.malformed_emitted_events", 0, summary["malformed_emitted_events"])
        check(f"{policy}.malformed_displayed_events", 0, summary["malformed_displayed_events"])
        check(f"{policy}.screen_commentary_pacing_evaluable",
              len(sc_fresh) > 0, summary["screen_commentary_pacing_evaluable"])

    check("scope.gpu_used", results["scope"]["gpu_used"], False)
    check("scope.paid_api_calls", results["scope"]["paid_api_calls"], 0)
    check("scope.paid_api_usd", results["scope"]["paid_api_usd"], 0)
    check("scope.model_used", results["scope"]["model_used"], True)
    check("achieved_claim", results["achieved_claim"], False)

    base_ref = "origin/research/multi-character-dialogue"
    rc, _ = git(["rev-parse", "--verify", base_ref])
    if rc != 0:
        base_ref = "origin/main"
    _, ledger_diff = git(["diff", "--name-only", base_ref, "--"] + CANONICAL_LEDGERS)
    _, ledger_status = git(["status", "--porcelain", "--"] + CANONICAL_LEDGERS)
    ledger_diff_lines = [x for x in ledger_diff.splitlines() if x.strip()]
    ledger_status_lines = [x for x in ledger_status.splitlines() if x.strip()]

    test_cmd = [sys.executable, "-m", "unittest", "discover", "-s", str(HERE),
                "-p", "test_*.py"]
    tp = subprocess.run(test_cmd, cwd=str(MCD.parent.parent), capture_output=True, text=True,
                        timeout=300)
    audit = {
        "schema": "engawa-a4-g3-cpu-real-002-audit-v1",
        "audited_jst": now_jst(),
        "experiment_id": results["experiment_id"],
        "audit_type": "read_only_trace_recomputation",
        "trace_rows": len(rows),
        "checks_total": len(checks),
        "checks_passed": sum(1 for c in checks if c["ok"]),
        "mismatches": mismatches,
        "all_metrics_recomputed_match": len(mismatches) == 0,
        "hygiene": {
            "gpu_used": results["scope"]["gpu_used"],
            "gpu_cu_spent": 0.0,
            "gpu_session": results["scope"]["gpu_session"],
            "paid_api_calls": results["scope"]["paid_api_calls"],
            "paid_api_usd": results["scope"]["paid_api_usd"],
            "hf_offline": results["scope"]["hf_offline"],
            "local_files_only": results["scope"]["local_files_only"],
            "fixed_seed": results["scope"]["fixed_seed"],
            "canonical_ledger_base_ref": base_ref,
            "canonical_ledger_diff": ledger_diff_lines,
            "canonical_ledger_dirty_status": ledger_status_lines,
            "canonical_ledgers_untouched": len(ledger_diff_lines) == 0 and len(ledger_status_lines) == 0,
            "unit_tests_passed": tp.returncode == 0,
            "unit_tests_summary_tail": "\n".join(tp.stderr.strip().splitlines()[-5:]),
        },
        "audit_passed": bool(
            len(mismatches) == 0 and tp.returncode == 0 and len(ledger_diff_lines) == 0
            and len(ledger_status_lines) == 0 and not results["scope"]["gpu_used"]
            and results["scope"]["paid_api_calls"] == 0
        ),
        "note": "Bounded CPU 0.5B validation audit; no naturalness/G3 achievement claim.",
    }
    OUT_PATH.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "audit_passed": audit["audit_passed"],
        "checks_passed": audit["checks_passed"], "checks_total": audit["checks_total"],
        "mismatch_count": len(mismatches), "unit_tests_passed": tp.returncode == 0,
        "canonical_ledgers_untouched": audit["hygiene"]["canonical_ledgers_untouched"],
    }, indent=2))
    if not audit["audit_passed"]:
        for m in mismatches[:20]:
            print("MISMATCH", m, file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()

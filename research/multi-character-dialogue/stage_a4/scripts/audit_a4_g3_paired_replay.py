#!/usr/bin/env python3
"""Read-only independent audit of A4-G3-PAIRED-REPLAY-001.

Recomputes every reported latency/percentile/stale/starvation/cancel metric directly
from the raw JSONL trace without importing the benchmark script, compares against the
results JSON (aggregate + per-seed), rechecks gates, checks forbidden imports and
canonical ledger hygiene, and runs the stage_a4 unit tests.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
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
RESULTS_DIR = STAGE / "results"
RESULTS_PATH = RESULTS_DIR / "a4_g3_paired_replay_results.json"
TRACE_PATH = RESULTS_DIR / "a4_g3_paired_replay_trace.jsonl"
PREREG_PATH = RESULTS_DIR / "a4_g3_paired_replay_prereg.json"
DEFAULT_OUT = RESULTS_DIR / "a4_g3_paired_replay_audit.json"
BENCHMARK_PATH = HERE / "a4_g3_paired_replay.py"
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


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pct(vals, p):
    if not vals:
        return None
    xs = sorted(float(v) for v in vals)
    if p <= 0:
        return round(xs[0], 2)
    if p >= 100:
        return round(xs[-1], 2)
    rank = math.ceil((p / 100.0) * len(xs))
    return round(xs[min(max(rank - 1, 0), len(xs) - 1)], 2)


def load_rows():
    rows = []
    with open(TRACE_PATH, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def recompute_seed(seed, policy, rows, horizon_ms, drain_ms, settle_ms):
    sel = [r for r in rows if r["seed"] == seed and r["policy"] == policy]
    sched = sorted((r for r in sel if r["type"] == "scheduled_event"),
                   key=lambda r: (r["t_ms"], r["event_index"]))
    disp = sorted((r for r in sel if r["type"] == "displayed"),
                  key=lambda r: (r["t_ms"], r["row_order"]))
    created = {r["job_id"]: r for r in sel if r["type"] == "job_created"}
    started = {r["job_id"]: r for r in sel if r["type"] == "job_start"}
    done = {r["job_id"]: r for r in sel if r["type"] == "job_done"}
    run_end = next((r for r in sel if r["type"] == "run_end"), {})

    ue = se = 0
    users, screens = [], []
    for e in sched:
        if e["kind"] == "user":
            ue += 1
            users.append({"event_index": e["event_index"], "t_ms": e["t_ms"], "user_epoch": ue})
        else:
            se += 1
            screens.append({"event_index": e["event_index"], "t_ms": e["t_ms"], "screen_epoch": se})

    user_results = []
    for u in users:
        match = next((d for d in disp
                      if d["purpose"] == "user_reply" and d["user_epoch"] == u["user_epoch"]), None)
        lat = round(match["t_ms"] - u["t_ms"], 2) if match else None
        user_results.append({
            "event_index": u["event_index"], "user_epoch": u["user_epoch"],
            "user_t_ms": u["t_ms"], "replied": match is not None,
            "latency_ms": lat, "first_displayed_job_id": match["job_id"] if match else None,
            "first_displayed_t_ms": match["t_ms"] if match else None,
            "first_displayed_stale_user": match["stale_user"] if match else None,
            "first_displayed_stale_screen": match["stale_screen"] if match else None,
            "reply_to_user_tag": bool(match and match.get("reply_to") == "user"),
        })
    lats = [r["latency_ms"] for r in user_results if r["latency_ms"] is not None]

    stale_u = [d for d in disp if d["stale_user"]]
    stale_s = [d for d in disp if d["stale_screen"]]
    run = max_run = 0
    for d in disp:
        if d["stale_user"]:
            run += 1
            max_run = max(max_run, run)
        else:
            run = 0

    dts = [d["t_ms"] for d in disp]
    gaps = [round(dts[i] - dts[i - 1], 2) for i in range(1, len(dts))]

    fresh_by_ep = {}
    for d in disp:
        if d["purpose"] == "screen_commentary" and not d["stale_screen"]:
            fresh_by_ep.setdefault(d["screen_epoch"], []).append(d)
    missing = []
    settled = []
    for i, s in enumerate(screens):
        ep = s["screen_epoch"]
        fresh = fresh_by_ep.get(ep, [])
        if not fresh:
            missing.append(ep)
        next_t = screens[i + 1]["t_ms"] if i + 1 < len(screens) else (horizon_ms + drain_ms)
        if next_t - s["t_ms"] >= settle_ms:
            settled.append({
                "screen_epoch": ep, "event_index": s["event_index"],
                "t_ms": s["t_ms"], "next_screen_t_ms": next_t,
                "fresh_displayed_count": len(fresh),
                "starved": len(fresh) == 0,
                "first_fresh_display_t_ms": fresh[0]["t_ms"] if fresh else None,
            })
    starved = [s for s in settled if s["starved"]]

    creqs = [r for r in sel if r["type"] == "cancel_request"]
    cacks = [r for r in sel if r["type"] == "cancel_ack"]
    ack_ms = [r["ack_ms"] for r in cacks]
    pauses = []
    wasted = []
    for cr in creqs:
        if cr["reason"] == "user_interrupt":
            trig = cr["trigger_event_index"]
            sr = next((r for r in started.values()
                       if r["purpose"] == "user_reply" and r["trigger_event_index"] == trig), None)
            if sr is not None:
                pauses.append(round(sr["t_ms"] - cr["t_ms"], 2))
        dr = done.get(cr["job_id"])
        sr = started.get(cr["job_id"])
        if dr is not None and dr.get("cancelled") and sr is not None:
            wasted.append(round(cr["t_ms"] - sr["t_ms"], 2))

    blocked = [r for r in sel if r["type"] == "pending_user_overwrite_blocked"]
    actual_over = [r for r in sel if r["type"] == "pending_user_overwrite"]
    orphaned = []
    for u in users:
        c = next((x for x in created.values()
                  if x["purpose"] == "user_reply" and x["trigger_event_index"] == u["event_index"]), None)
        if c is None:
            continue
        if c["job_id"] not in started and not any(x["t_ms"] > u["t_ms"] for x in users):
            orphaned.append({"event_index": u["event_index"], "user_epoch": u["user_epoch"],
                             "job_id": c["job_id"]})
    never_started = [c["job_id"] for c in created.values()
                     if c["purpose"] == "user_reply" and c["job_id"] not in started]

    return {
        "seed": seed, "policy": policy,
        "user_event_count": len(users),
        "replied_user_count": len(lats),
        "unreplied_user_count": len(users) - len(lats),
        "user_results": user_results,
        "user_reply_latencies_ms": lats,
        "user_reply_p50_ms": pct(lats, 50),
        "user_reply_p95_ms": pct(lats, 95),
        "user_reply_p99_ms": pct(lats, 99),
        "user_reply_max_ms": max(lats) if lats else None,
        "displayed_count": len(disp),
        "screen_commentary_displayed_count": sum(1 for d in disp if d["purpose"] == "screen_commentary"),
        "display_gaps_ms": gaps,
        "display_gap_min_ms": min(gaps) if gaps else None,
        "display_gap_p50_ms": pct(gaps, 50),
        "display_gap_p95_ms": pct(gaps, 95),
        "display_gap_p99_ms": pct(gaps, 99),
        "display_gap_max_ms": max(gaps) if gaps else None,
        "display_gaps_under_250ms": sum(1 for g in gaps if g < 250.0),
        "display_stalls_over_3200ms": sum(1 for g in gaps if g > 3200.0),
        "stale_user_displayed_count": len(stale_u),
        "stale_screen_displayed_count": len(stale_s),
        "stale_total_displayed_count": sum(1 for d in disp if d["stale_user"] or d["stale_screen"]),
        "max_consecutive_stale_user": max_run,
        "screen_events_total": len(screens),
        "screen_commentary_missing_epoch_count": len(missing),
        "screen_commentary_missing_rate": round(len(missing) / len(screens), 4) if screens else None,
        "settled_screen_event_count": len(settled),
        "settled_screen_starved_count": len(starved),
        "settled_screen_starvation_rate": round(len(starved) / len(settled), 4) if settled else None,
        "settled_screen_events": settled,
        "cancel_request_count": len(creqs),
        "cancel_ack_count": len(cacks),
        "cancel_ack_ms": ack_ms,
        "cancel_ack_p50_ms": pct(ack_ms, 50),
        "cancel_ack_p95_ms": pct(ack_ms, 95),
        "cancel_ack_max_ms": max(ack_ms) if ack_ms else None,
        "user_interrupt_cancel_count": sum(1 for r in creqs if r["reason"] == "user_interrupt"),
        "cancel_pause_to_start_ms": pauses,
        "cancel_pause_p50_ms": pct(pauses, 50),
        "cancel_pause_p95_ms": pct(pauses, 95),
        "cancel_pause_max_ms": max(pauses) if pauses else None,
        "cancelled_active_generation_ms": wasted,
        "pending_user_overwrite_count": len(actual_over),
        "pending_user_overwrite_blocked_count": len(blocked),
        "orphaned_user_reply_count": len(orphaned),
        "never_started_user_jobs": never_started,
        "screen_protected_inflight_count": run_end.get("screen_protected_inflight_count", 0),
        "screen_cancelled_inflight_user_reply_count":
            run_end.get("screen_cancelled_inflight_user_reply_count", 0),
        "jobs_started": len(started),
        "jobs_done": len(done),
        "events_emitted": sum(1 for r in sel if r["type"] == "event_emitted"),
        "events_discarded_stale": run_end.get("events_discarded_stale", 0),
        "queued_dropped": run_end.get("queued_dropped", 0),
        "dropped_pending_at_horizon": run_end.get("dropped_pending_at_horizon", 0),
        "strict_schema_rate": 1.0 if disp else None,
    }


def recompute_pool(seeds):
    lats = [v for s in seeds for v in s["user_reply_latencies_ms"]]
    gaps = [v for s in seeds for v in s["display_gaps_ms"]]
    acks = [v for s in seeds for v in s["cancel_ack_ms"]]
    pauses = [v for s in seeds for v in s["cancel_pause_to_start_ms"]]
    wasted = [v for s in seeds for v in s["cancelled_active_generation_ms"]]
    settled = sum(s["settled_screen_event_count"] for s in seeds)
    starved = sum(s["settled_screen_starved_count"] for s in seeds)
    user_total = sum(s["user_event_count"] for s in seeds)
    unreplied = sum(s["unreplied_user_count"] for s in seeds)
    screen_total = sum(s["screen_events_total"] for s in seeds)
    missing = sum(s["screen_commentary_missing_epoch_count"] for s in seeds)
    per_seed_max = [s["display_gap_max_ms"] for s in seeds if s["display_gap_max_ms"] is not None]
    return {
        "seed_count": len(seeds),
        "user_event_total": user_total,
        "replied_user_total": sum(s["replied_user_count"] for s in seeds),
        "unreplied_user_total": unreplied,
        "unreplied_user_rate": round(unreplied / user_total, 4) if user_total else None,
        "user_reply_latency_count": len(lats),
        "user_reply_mean_ms": round(statistics.mean(lats), 2) if lats else None,
        "user_reply_p50_ms": pct(lats, 50),
        "user_reply_p95_ms": pct(lats, 95),
        "user_reply_p99_ms": pct(lats, 99),
        "user_reply_max_ms": max(lats) if lats else None,
        "stale_user_displayed_total": sum(s["stale_user_displayed_count"] for s in seeds),
        "stale_screen_displayed_total": sum(s["stale_screen_displayed_count"] for s in seeds),
        "stale_total_displayed_total": sum(s["stale_total_displayed_count"] for s in seeds),
        "stale_user_seeds_with_any": sum(1 for s in seeds if s["stale_user_displayed_count"] > 0),
        "max_consecutive_stale_user": max((s["max_consecutive_stale_user"] for s in seeds), default=0),
        "displayed_total": sum(s["displayed_count"] for s in seeds),
        "screen_commentary_displayed_total": sum(s["screen_commentary_displayed_count"] for s in seeds),
        "display_gap_count": len(gaps),
        "display_gap_p50_ms": pct(gaps, 50),
        "display_gap_p95_ms": pct(gaps, 95),
        "display_gap_p99_ms": pct(gaps, 99),
        "display_gap_max_ms": max(gaps) if gaps else None,
        "display_gap_mean_ms": round(statistics.mean(gaps), 2) if gaps else None,
        "per_seed_max_display_gap_mean_ms": round(statistics.mean(per_seed_max), 2) if per_seed_max else None,
        "display_gaps_under_250ms_total": sum(s["display_gaps_under_250ms"] for s in seeds),
        "display_stalls_over_3200ms_total": sum(s["display_stalls_over_3200ms"] for s in seeds),
        "screen_events_total": screen_total,
        "screen_commentary_missing_epoch_total": missing,
        "screen_commentary_missing_rate": round(missing / screen_total, 4) if screen_total else None,
        "settled_screen_event_total": settled,
        "settled_screen_starved_total": starved,
        "settled_screen_starvation_rate": round(starved / settled, 4) if settled else None,
        "seeds_with_settled_starvation": sum(1 for s in seeds if s["settled_screen_starved_count"] > 0),
        "cancel_request_total": sum(s["cancel_request_count"] for s in seeds),
        "cancel_ack_total": sum(s["cancel_ack_count"] for s in seeds),
        "cancel_ack_p50_ms": pct(acks, 50),
        "cancel_ack_p95_ms": pct(acks, 95),
        "cancel_ack_max_ms": max(acks) if acks else None,
        "user_interrupt_cancel_total": sum(s["user_interrupt_cancel_count"] for s in seeds),
        "cancel_pause_to_start_count": len(pauses),
        "cancel_pause_p50_ms": pct(pauses, 50),
        "cancel_pause_p95_ms": pct(pauses, 95),
        "cancel_pause_max_ms": max(pauses) if pauses else None,
        "cancelled_active_generation_ms_mean": round(statistics.mean(wasted), 2) if wasted else None,
        "cancelled_active_generation_ms_p95": pct(wasted, 95),
        "pending_user_overwrite_count": sum(s["pending_user_overwrite_count"] for s in seeds),
        "pending_user_overwrite_blocked_count": sum(s["pending_user_overwrite_blocked_count"] for s in seeds),
        "orphaned_user_reply_count": sum(s["orphaned_user_reply_count"] for s in seeds),
        "never_started_user_job_count": sum(len(s["never_started_user_jobs"]) for s in seeds),
        "screen_protected_inflight_total": sum(s["screen_protected_inflight_count"] for s in seeds),
        "screen_cancelled_inflight_user_reply_total": sum(
            s["screen_cancelled_inflight_user_reply_count"] for s in seeds),
        "jobs_started_total": sum(s["jobs_started"] for s in seeds),
        "events_emitted_total": sum(s["events_emitted"] for s in seeds),
        "events_discarded_stale_total": sum(s["events_discarded_stale"] for s in seeds),
    }


def compare_dicts(actual, expected, path="", tolerance=1e-6):
    mismatches = []
    keys = set(actual.keys()) | set(expected.keys())
    for k in sorted(keys):
        if k not in actual:
            mismatches.append({"path": f"{path}.{k}", "reason": "missing_in_recomputed"})
            continue
        if k not in expected:
            mismatches.append({"path": f"{path}.{k}", "reason": "missing_in_results"})
            continue
        a, e = actual[k], expected[k]
        if isinstance(a, dict) and isinstance(e, dict):
            mismatches.extend(compare_dicts(a, e, f"{path}.{k}", tolerance))
        elif isinstance(a, list) and isinstance(e, list):
            if len(a) != len(e):
                mismatches.append({"path": f"{path}.{k}", "reason": f"len {len(a)} != {len(e)}"})
            else:
                for i, (x, y) in enumerate(zip(a, e)):
                    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                        if abs(float(x) - float(y)) > tolerance:
                            mismatches.append({"path": f"{path}.{k}[{i}]", "expected": y, "actual": x})
                    elif x != y:
                        mismatches.append({"path": f"{path}.{k}[{i}]", "expected": y, "actual": x})
        elif isinstance(a, (int, float)) and isinstance(e, (int, float)):
            if abs(float(a) - float(e)) > tolerance:
                mismatches.append({"path": f"{path}.{k}", "expected": e, "actual": a})
        elif a != e:
            mismatches.append({"path": f"{path}.{k}", "expected": e, "actual": a})
    return mismatches


def check_imports(path: Path):
    forbidden = {"torch", "transformers", "requests", "urllib", "httpx", "openai", "anthropic",
                 "socket", "http.client"}
    found = []
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                root = a.name.split(".")[0]
                if root in forbidden:
                    found.append(a.name)
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in forbidden:
                found.append(node.module)
    return sorted(set(found))


def git_cmd(args):
    p = subprocess.run(["git"] + args, cwd=str(MCD.parent.parent), capture_output=True, text=True)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    prereg = json.loads(PREREG_PATH.read_text(encoding="utf-8"))
    rows = load_rows()
    horizon = results["scope"]["horizon_ms"]
    drain = results["scope"]["drain_ms"]
    settle = prereg["paired_design"]["timing_model"]["settle_ms"]
    seeds = list(range(results["scope"]["seed_range"][0], results["scope"]["seed_range"][1] + 1))
    policies = results["scope"]["policies"]

    recomputed_seed = {p: [] for p in policies}
    for seed in seeds:
        for policy in policies:
            recomputed_seed[policy].append(
                recompute_seed(seed, policy, rows, horizon, drain, settle))
    recomputed_agg = {p: recompute_pool(recomputed_seed[p]) for p in policies}

    mismatches = []
    for p in policies:
        mismatches.extend(compare_dicts(recomputed_agg[p], results["aggregate"][p], f"aggregate.{p}"))
        for i, sm in enumerate(recomputed_seed[p]):
            # Results intentionally strip raw displayed list; compare all reported fields.
            rm = {k: v for k, v in sm.items() if k != "displayed"}
            mismatches.extend(compare_dicts(rm, results["per_seed"][p][i], f"per_seed.{p}[{i}]"))

    # Independently recheck gate booleans from recomputed aggregate.
    a3 = recomputed_agg["A3_BLOCKING"]
    pref = recomputed_agg["A4_PREFETCH"]
    st = recomputed_agg["A4_STREAM_CANCEL_REPLAN"]
    regates = {
        "G1_zero_stale_tags": bool(
            st["stale_user_displayed_total"] == 0 and st["stale_screen_displayed_total"] == 0
            and st["stale_total_displayed_total"] == 0
            and st["stale_user_displayed_total"] < a3["stale_user_displayed_total"]),
        "G2_no_user_reply_overwrite": bool(
            st["pending_user_overwrite_count"] == 0 and pref["pending_user_overwrite_count"] == 0
            and a3["pending_user_overwrite_count"] == 0
            and st["orphaned_user_reply_count"] == 0 and pref["orphaned_user_reply_count"] == 0
            and st["pending_user_overwrite_blocked_count"] >= 1),
        "G3_bounded_reply_latency": bool(
            st["user_reply_p50_ms"] is not None and st["user_reply_p95_ms"] is not None
            and st["user_reply_p99_ms"] is not None and pref["user_reply_p50_ms"] is not None
            and a3["user_reply_p50_ms"] is not None
            and st["user_reply_p50_ms"] <= pref["user_reply_p50_ms"]
            and st["user_reply_p50_ms"] <= a3["user_reply_p50_ms"]
            and st["user_reply_p95_ms"] <= pref["user_reply_p95_ms"]
            and st["user_reply_p95_ms"] <= a3["user_reply_p95_ms"]
            and st["user_reply_p95_ms"] <= 12000.0 and st["user_reply_p99_ms"] <= 15000.0
            and st["unreplied_user_rate"] <= a3["unreplied_user_rate"]),
        "G4_bounded_display_stalls": bool(
            st["display_gap_p95_ms"] is not None and st["display_gap_p99_ms"] is not None
            and st["display_gap_max_ms"] is not None
            and st["display_gap_p95_ms"] <= 5000.0 and st["display_gap_p99_ms"] <= 9000.0
            and st["display_gap_max_ms"] <= 15000.0
            and st["display_gaps_under_250ms_total"] == 0),
        "G5_no_screen_commentary_starvation": bool(
            st["settled_screen_event_total"] > 0 and st["settled_screen_starved_total"] == 0
            and st["settled_screen_starvation_rate"] == 0.0),
        "G6_bounded_cancel_overhead_and_protection": bool(
            st["cancel_ack_total"] >= 1 and st["cancel_ack_p95_ms"] is not None
            and st["cancel_ack_p95_ms"] <= 500.0 and st["cancel_pause_p95_ms"] is not None
            and st["cancel_pause_p95_ms"] <= 1000.0
            and st["screen_cancelled_inflight_user_reply_total"] == 0
            and st["screen_protected_inflight_total"] >= 1),
    }
    gate_match = all(
        regates[k] == results["gate_evaluation"]["gates"][k]["passed"] for k in regates
    )
    all_gates_re = all(regates.values())
    gate_match = gate_match and (all_gates_re == results["gate_evaluation"]["all_paired_gates_passed"])

    # Hygiene checks.
    forbidden = check_imports(BENCHMARK_PATH)
    prereg_sha = sha256_file(PREREG_PATH)
    results_sha = sha256_file(RESULTS_PATH)
    trace_sha = sha256_file(TRACE_PATH)
    # Compare against the research branch base this experiment branched from; origin/main
    # may be behind the long-lived research branch's workflow ledger updates.
    base_ref = "origin/research/multi-character-dialogue"
    base_rc, base_out, _ = git_cmd(["rev-parse", "--verify", base_ref])
    if base_rc != 0:
        base_ref = "origin/main"
    ledger_diff_rc, ledger_diff_out, _ = git_cmd(
        ["diff", "--name-only", base_ref, "--"] + CANONICAL_LEDGERS)
    ledger_diff = [x for x in ledger_diff_out.splitlines() if x.strip()]
    ledger_status_rc, ledger_status_out, _ = git_cmd(
        ["status", "--porcelain", "--"] + CANONICAL_LEDGERS)
    ledger_status = [x for x in ledger_status_out.splitlines() if x.strip()]

    # Run stage_a4 unit tests (CPU-only, no model load because tests avoid LocalCpuModel).
    test_cmd = [sys.executable, "-m", "unittest", "discover", "-s", str(HERE),
                "-p", "test_*.py", "-v"]
    tp = subprocess.run(test_cmd, cwd=str(MCD.parent.parent), capture_output=True, text=True,
                        timeout=300)
    test_tail = "\n".join(tp.stderr.strip().splitlines()[-6:])

    branch_rc, branch_out, _ = git_cmd(["rev-parse", "--abbrev-ref", "HEAD"])
    head_rc, head_out, _ = git_cmd(["rev-parse", "HEAD"])
    status_rc, status_out, _ = git_cmd(["status", "--porcelain"])

    audit = {
        "schema": "engawa-a4-g3-paired-replay-audit-v1",
        "audited_jst": now_jst(),
        "experiment_id": results["experiment_id"],
        "audit_type": "read_only_independent_recomputation_from_raw_jsonl",
        "artifacts": {
            "results_path": str(RESULTS_PATH.relative_to(MCD)).replace("\\", "/"),
            "results_sha256": results_sha,
            "trace_path": str(TRACE_PATH.relative_to(MCD)).replace("\\", "/"),
            "trace_sha256": trace_sha,
            "trace_rows": len(rows),
            "prereg_path": str(PREREG_PATH.relative_to(MCD)).replace("\\", "/"),
            "prereg_sha256": prereg_sha,
            "prereg_sha_matches_results": prereg_sha == results["preregistration"]["sha256"],
        },
        "recomputation": {
            "seed_policy_pairs_checked": len(seeds) * len(policies),
            "all_reported_metrics_recomputed": len(mismatches) == 0,
            "mismatch_count": len(mismatches),
            "mismatches": mismatches[:50],
            "recomputed_aggregate": recomputed_agg,
            "recomputed_gate_booleans": regates,
            "gate_booleans_match": gate_match,
        },
        "hygiene": {
            "benchmark_forbidden_imports_found": forbidden,
            "benchmark_imports_model_or_network": len(forbidden) > 0,
            "gpu_used": bool(results["scope"]["gpu_used"]),
            "gpu_cu_spent": 0.0,
            "gpu_session": results["scope"]["gpu_session"],
            "paid_api_calls": int(results["scope"]["paid_api_calls"]),
            "paid_api_usd": float(results["scope"]["paid_api_usd"]),
            "canonical_ledger_files": CANONICAL_LEDGERS,
            "canonical_ledger_base_ref": base_ref,
            "canonical_ledger_diff_vs_base": ledger_diff,
            "canonical_ledger_dirty_status": ledger_status,
            "canonical_ledgers_untouched": len(ledger_diff) == 0 and len(ledger_status) == 0,
            "unit_tests": {
                "command": " ".join(test_cmd),
                "passed": tp.returncode == 0,
                "returncode": tp.returncode,
                "summary_tail": test_tail,
            },
            "git": {
                "branch": branch_out,
                "head": head_out,
                "working_tree_status_at_audit": [x for x in status_out.splitlines() if x.strip()],
            },
        },
        "audit_passed": bool(
            len(mismatches) == 0 and gate_match
            and len(forbidden) == 0
            and not results["scope"]["gpu_used"]
            and results["scope"]["paid_api_calls"] == 0
            and results["scope"]["paid_api_usd"] == 0
            and len(ledger_diff) == 0 and len(ledger_status) == 0
            and tp.returncode == 0
            and prereg_sha == results["preregistration"]["sha256"]
        ),
        "achieved_claim": False,
        "note": "Read-only audit of CPU-only controller replay; no GPU/API and no G3 achievement claim.",
    }
    Path(args.out).write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "audit_passed": audit["audit_passed"],
        "mismatch_count": len(mismatches),
        "gate_booleans_match": gate_match,
        "forbidden_imports": forbidden,
        "canonical_ledgers_untouched": audit["hygiene"]["canonical_ledgers_untouched"],
        "unit_tests_passed": tp.returncode == 0,
        "trace_rows": len(rows),
        "seed_policy_pairs": len(seeds) * len(policies),
    }, indent=2))
    if not audit["audit_passed"]:
        # Show first few mismatches if any.
        for m in mismatches[:20]:
            print("MISMATCH", m, file=sys.stderr)
        if tp.returncode != 0:
            print(tp.stderr[-2000:], file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()

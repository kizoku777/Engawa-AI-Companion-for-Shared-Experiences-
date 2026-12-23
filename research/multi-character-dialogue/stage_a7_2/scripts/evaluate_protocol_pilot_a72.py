#!/usr/bin/env python3
"""Evaluate Stage A7.2 G19-ALT-002/003 minimal-protocol pilot (CPU-only).

Reads the frozen protocol manifest, frozen scenario file, measured OpenCode Go
generation rows (data/deepseek_protocol.jsonl), and frozen FMT_pipe /
FMT_json_full baseline rows on the same paired scenes. Applies the
preregistered fail-closed gate and writes machine-readable results plus a
markdown report. No network/API/model/GPU calls.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import protocol_eval_a72 as EV  # noqa: E402
import prompts_a72 as P  # noqa: E402

PROTOCOLS = ["P0_plain_lines", "P1_labeled_lines"]
EARLY_OUTCOMES = ("empty_output", "timeout", "contamination/meta_leak")
ALL_OUTCOMES = ["strict_success", "parse_failure", "timeout", "empty_output", "contamination/meta_leak", "hit_cap", "other"]


def load_jsonl(path: Path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def sha256_file(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pct(vals, p):
    import statistics
    vals = sorted(float(v) for v in vals if isinstance(v, (int, float)))
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * (p / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(vals) - 1)
    return round(vals[lo] + (vals[hi] - vals[lo]) * (k - lo), 2)


def outcome_counts(evals):
    c = Counter(e["attempt_outcome"] for e in evals)
    return {k: c.get(k, 0) for k in ALL_OUTCOMES}


def proxy_checks(agg, gate_cfg):
    checks = {
        "screen_grounding_refined_all_attempts_min": {
            "threshold": gate_cfg["screen_grounding_proxy_refined_all_attempts_min"],
            "value": agg["screen_grounding_proxy"]["refined_all_attempts"],
        },
        "user_reply_refined_all_attempts_min": {
            "threshold": gate_cfg["user_reply_proxy_refined_all_attempts_min"],
            "value": agg["user_reply_proxy"]["all_attempts"],
        },
        "banter_proxy_strict_conditional_min": {
            "threshold": gate_cfg["banter_proxy_given_strict_min"],
            "value": agg["banter_proxy_100_duo"]["strict_conditional"],
        },
        "single_proxy_strict_conditional_min": {
            "threshold": gate_cfg["single_proxy_given_strict_min"],
            "value": agg["single_proxy_100"]["strict_conditional"],
        },
        "output_tokens_per_valid_line_all_attempt_max": {
            "threshold": gate_cfg["output_tokens_per_valid_line_all_attempt_max"],
            "value": agg["output_tokens_per_valid_line"]["all_attempt_tokens_over_strict_valid_lines"],
        },
    }
    checks["screen_grounding_refined_all_attempts_min"]["pass"] = (
        checks["screen_grounding_refined_all_attempts_min"]["value"] is not None
        and checks["screen_grounding_refined_all_attempts_min"]["value"] >= checks["screen_grounding_refined_all_attempts_min"]["threshold"]
    )
    checks["user_reply_refined_all_attempts_min"]["pass"] = (
        checks["user_reply_refined_all_attempts_min"]["value"] is not None
        and checks["user_reply_refined_all_attempts_min"]["value"] >= checks["user_reply_refined_all_attempts_min"]["threshold"]
    )
    for k in ("banter_proxy_strict_conditional_min", "single_proxy_strict_conditional_min"):
        checks[k]["pass"] = (
            checks[k]["value"] is not None and checks[k]["value"] >= checks[k]["threshold"]
        )
    checks["output_tokens_per_valid_line_all_attempt_max"]["pass"] = (
        checks["output_tokens_per_valid_line_all_attempt_max"]["value"] is not None
        and checks["output_tokens_per_valid_line_all_attempt_max"]["value"] <= checks["output_tokens_per_valid_line_all_attempt_max"]["threshold"]
    )
    return checks, all(v["pass"] for v in checks.values())


def incremental_summary(evals):
    strict = [e for e in evals if e["strict_parse"]]
    return {
        "strict_rows": len(strict),
        "strict_rows_incremental_compatible": sum(1 for e in strict if e["incremental_compatible"]),
        "all_strict_compatible": bool(strict) and all(e["incremental_compatible"] for e in strict),
        "rows_with_after_newline_complete_line": sum(1 for e in strict if (e["incremental"].get("emitted_before_end") or 0) > 0),
        "mean_lines_emitted_before_end_given_strict": EV._mean([e["incremental"].get("emitted_before_end") for e in strict]),
        "partial_replay_pass": bool(strict) and all(e["incremental_compatible"] for e in strict)
            and any((e["incremental"].get("emitted_before_end") or 0) > 0 for e in strict),
        "note": "CPU complete-line parser replay on actual rows; not direct-API streaming latency/TTFT.",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=str(ROOT / "data" / "protocol_pilot_manifest.json"))
    ap.add_argument("--scenarios", default=str(ROOT / "data" / "scenarios_a72_protocol.jsonl"))
    ap.add_argument("--rows", default=str(ROOT / "data" / "deepseek_protocol.jsonl"))
    ap.add_argument("--run-meta", default=str(ROOT / "data" / "deepseek_protocol_meta.json"))
    ap.add_argument("--formats", default=str(ROOT / "data" / "deepseek_formats.jsonl"))
    ap.add_argument("--baseline", default=str(ROOT / "results" / "protocol_pilot_baseline.json"))
    ap.add_argument("--out", default=str(ROOT / "results" / "protocol_pilot_results.json"))
    ap.add_argument("--csv", default=str(ROOT / "results" / "protocol_pilot_rows.csv"))
    ap.add_argument("--report", default=str(ROOT / "PROTOCOL_PILOT_REPORT.md"))
    args = ap.parse_args()

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    scenarios = {r["id"]: r for r in load_jsonl(Path(args.scenarios))}
    sc_sha = sha256_file(Path(args.scenarios))
    raw = load_jsonl(Path(args.rows))
    run_meta = json.loads(Path(args.run_meta).read_text(encoding="utf-8")) if Path(args.run_meta).exists() else {}
    baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8")) if Path(args.baseline).exists() else {}
    paired_ids = list(manifest["paired_format_ids"])
    splits = manifest["splits"]

    # One attempt per (scenario, protocol); fail-closed if duplicates ever appear.
    seen = {}
    duplicates = 0
    for r in raw:
        key = (r.get("scenario_id"), r.get("method"))
        if key in seen:
            duplicates += 1
        seen[key] = r
    rows = list(seen.values())

    # Preserve frozen serial order when available, else file order.
    rows_sorted = sorted(rows, key=lambda r: (r.get("pilot_serial_order") if isinstance(r.get("pilot_serial_order"), int) else 10**6))
    evals = []
    for r in rows_sorted:
        sc = scenarios.get(r.get("scenario_id"))
        if not sc:
            continue
        e = EV.evaluate_row(r, sc, split=splits.get(sc["id"]))
        e["pilot_serial_order"] = r.get("pilot_serial_order")
        e["returncode"] = r.get("returncode")
        evals.append(e)

    # Early stop determination from first 8 serial attempts.
    first8 = [e for e in evals if isinstance(e.get("pilot_serial_order"), int) and e["pilot_serial_order"] <= 8]
    first8_fail = sum(1 for e in first8 if e["attempt_outcome"] in EARLY_OUTCOMES)
    first8_rate = round(first8_fail / len(first8), 4) if first8 else None
    early_stop_triggered = bool(first8_rate is not None and first8_rate >= 0.50)
    stopped_early = bool(run_meta.get("stopped_early", early_stop_triggered))
    complete = len(rows) == 48 and not stopped_early

    # Frozen baseline recomputation from actual FMT rows on paired scenes (all 8 and attempted 4).
    fmt_latest, fmt_raw_n = EV.load_rows(Path(args.formats))
    attempted_ids = {e["scenario_id"] for e in evals}
    attempted_paired_ids = [sid for sid in paired_ids if sid in attempted_ids]
    baseline_rows = {}
    for method in ("FMT_pipe", "FMT_json_full"):
        be = []
        for sid in paired_ids:
            row = fmt_latest.get((sid, method))
            if row is None:
                continue
            be.append(EV.evaluate_row(row, scenarios[sid], split="paired_format"))
        attempted_be = [e for e in be if e["scenario_id"] in attempted_paired_ids]
        baseline_rows[method] = {
            "full_paired_8": {"rows": be, "aggregate": EV.aggregate(be)},
            "attempted_paired_subset": {"scene_ids": attempted_paired_ids, "rows": attempted_be, "aggregate": EV.aggregate(attempted_be)},
        }

    gate_cfg = manifest["gate"]["continue_rule"]["no_proxy_regression_vs_frozen_pipe_on_paired_scenes"]
    by_protocol = {}
    for method in PROTOCOLS:
        me = [e for e in evals if e["method"] == method]
        me_paired = [e for e in me if e["split"] == "paired_format"]
        agg_all = EV.aggregate(me)
        agg_paired = EV.aggregate(me_paired)
        checks_paired, proxy_pass_paired = proxy_checks(agg_paired, gate_cfg)
        checks_all, proxy_pass_all = proxy_checks(agg_all, gate_cfg)
        strict_paired_count = sum(1 for e in me_paired if e["strict_parse"])
        paired_coverage = len(me_paired)
        strict_fail_closed_count = strict_paired_count  # missing paired rows fail closed
        strict_fail_closed_rate = round(strict_fail_closed_count / len(paired_ids), 4) if paired_ids else None
        incremental = incremental_summary(me)
        by_protocol[method] = {
            "n_attempted_all": len(me),
            "n_attempted_paired": paired_coverage,
            "paired_scenes_expected": len(paired_ids),
            "paired_scene_coverage_complete": paired_coverage == len(paired_ids),
            "paired_strict_success_count_attempted_only": strict_paired_count,
            "paired_strict_success_rate_attempted_only": round(strict_paired_count / paired_coverage, 4) if paired_coverage else None,
            "paired_strict_success_count_fail_closed_missing_as_failure": strict_fail_closed_count,
            "paired_strict_success_rate_fail_closed_over_8": strict_fail_closed_rate,
            "primary_gate_ge_7_of_8_fail_closed": strict_fail_closed_count >= 7,
            "aggregate_all_attempted": agg_all,
            "aggregate_paired_attempted": agg_paired,
            "proxy_checks_paired_attempted_subset": checks_paired,
            "proxy_checks_all_fail": not proxy_pass_paired,
            "proxy_checks_paired_pass": proxy_pass_paired,
            "proxy_checks_all_attempted_subset": checks_all,
            "incremental_replay": incremental,
        }

    # Overall failure guard across all pilot attempts.
    all_outcomes = outcome_counts(evals)
    total_attempts = len(evals)
    overall_fail_n = sum(all_outcomes[k] for k in EARLY_OUTCOMES)
    overall_fail_rate = round(overall_fail_n / total_attempts, 4) if total_attempts else None
    tokens_breakdown = {
        "input": sum(e["tokens_input"] for e in evals),
        "output": sum(e["tokens_output"] for e in evals),
        "reasoning": sum(e["tokens_reasoning"] for e in evals),
        "cache_read": sum(e["tokens_cache_read"] for e in evals),
        "cache_write": sum(e["tokens_cache_write"] for e in evals),
    }
    total_tokens = tokens_breakdown["input"] + tokens_breakdown["output"] + tokens_breakdown["reasoning"]
    wall_all = [e["wall_ms"] for e in evals if isinstance(e.get("wall_ms"), (int, float))]
    wall_strict = [e["wall_ms"] for e in evals if e["strict_parse"] and isinstance(e.get("wall_ms"), (int, float))]

    failed_conditions = []
    if stopped_early:
        failed_conditions.append("early_stop_rule_triggered_after_first_8 (4/8 = 0.50 >= 0.50; remaining 40 rows NOT run per preregistration)")
    if not complete:
        failed_conditions.append(f"incomplete_protocol_pilot ({total_attempts}/48 attempts recorded)")
    if overall_fail_rate is None or overall_fail_rate >= 0.50:
        failed_conditions.append(f"overall_failure_guard_not_met (empty+timeout+meta_leak={overall_fail_n}/{total_attempts}={overall_fail_rate}; required < 0.50)")
    if not any(v["primary_gate_ge_7_of_8_fail_closed"] for v in by_protocol.values()):
        failed_conditions.append(
            "primary_gate_failed (paired strict success fail-closed: P0={}/8, P1={}/8; required >=7/8 for at least one protocol; only 4/8 paired scenes attempted before early stop)".format(
                by_protocol["P0_plain_lines"]["paired_strict_success_count_fail_closed_missing_as_failure"],
                by_protocol["P1_labeled_lines"]["paired_strict_success_count_fail_closed_missing_as_failure"],
            )
        )
    for m in PROTOCOLS:
        if not by_protocol[m]["proxy_checks_paired_pass"]:
            failed = [k for k, v in by_protocol[m]["proxy_checks_paired_attempted_subset"].items() if not v["pass"]]
            failed_conditions.append(f"proxy_guard_failed_{m}: {failed} on attempted paired subset (values={ {k: by_protocol[m]['proxy_checks_paired_attempted_subset'][k]['value'] for k in failed} })")
        if not by_protocol[m]["incremental_replay"]["partial_replay_pass"]:
            failed_conditions.append(f"incremental_replay_failed_{m}")

    all_conditions_pass = len(failed_conditions) == 0
    gate_verdict = {
        "preregistered_gate_source": "PROTOCOL_PILOT_PREREGISTRATION.md / data/protocol_pilot_manifest.json",
        "scope": "G19-ALT-002 execution + G19-ALT-003 frozen gate",
        "attempts_expected": 48,
        "attempts_recorded": total_attempts,
        "complete_48_rows": complete,
        "stopped_early": stopped_early,
        "attempts_per_row": 1,
        "retries": 0,
        "early_stop_check": {
            "window": "first 8 serial attempts = first 4 paired scenes x (P0,P1)",
            "attempts_in_window": len(first8),
            "empty_timeout_meta_leak_failures": first8_fail,
            "failure_rate": first8_rate,
            "threshold_stop_if_at_least": 0.50,
            "rule_triggered": early_stop_triggered,
            "outcomes_in_window": outcome_counts(first8),
            "remaining_40_rows_run": False if early_stop_triggered else (total_attempts >= 48),
        },
        "primary_gate_any_protocol_ge_7_of_8_paired_strict": any(v["primary_gate_ge_7_of_8_fail_closed"] for v in by_protocol.values()),
        "overall_failure_guard": {
            "failures_empty_timeout_meta_leak": overall_fail_n,
            "attempts": total_attempts,
            "rate": overall_fail_rate,
            "required": "< 0.50",
            "pass": bool(overall_fail_rate is not None and overall_fail_rate < 0.50),
            "outcomes": all_outcomes,
        },
        "proxy_gate_by_protocol_on_attempted_paired_subset": {
            m: {
                "pass": by_protocol[m]["proxy_checks_paired_pass"],
                "checks": {k: {"value": v["value"], "threshold": v["threshold"], "pass": v["pass"]} for k, v in by_protocol[m]["proxy_checks_paired_attempted_subset"].items()},
            } for m in PROTOCOLS
        },
        "incremental_replay_by_protocol": {m: by_protocol[m]["incremental_replay"] for m in PROTOCOLS},
        "failed_conditions": failed_conditions,
        "all_preregistered_conditions_pass": all_conditions_pass,
        "decision": "STOP_PROMPT_ONLY_FORMAT_ITERATION_PRESERVE_NEGATIVE_RESULT" if not all_conditions_pass else "CONTINUE_SEPARATELY_GATED_WORK",
        "on_gate_failure_action": "Stop prompt-only format iteration; move only to separately gated work: human-evaluation package repair/ratings, independent non-DeepSeek judging, owner-approved direct-API latency/cost measurement, Android real-device E2E.",
        "claims": {
            "target_99_5_met": False,
            "target_98_user_reply_met": False,
            "note": "Early-stopped 8-row pilot cannot support 99.5%/98% claims; proxies are deterministic heuristics not human ratings.",
        },
    }

    results = {
        "schema": "engawa-a72-protocol-pilot-results-v1",
        "experiment_ids": ["G19-ALT-002", "G19-ALT-003"],
        "evaluated_jst": __import__("datetime").datetime.now(__import__("datetime").timezone(__import__("datetime").timedelta(hours=9))).isoformat(timespec="seconds"),
        "model": run_meta.get("model", "opencode-go/deepseek-v4.1-flash"),
        "execution_path": "OpenCode Go isolated CLI (existing subscription; clean temp workspace; tools denied; fresh session per call; serial workers=1; one attempt per row)",
        "frozen_scenario_sha256": sc_sha,
        "frozen_scenario_sha256_expected": manifest["scenario_file_sha256"],
        "frozen_scenario_sha256_match": sc_sha == manifest["scenario_file_sha256"],
        "raw_rows_in_file": len(raw),
        "unique_rows": len(rows),
        "duplicate_rows": duplicates,
        "attempts_recorded": total_attempts,
        "attempts_expected": 48,
        "complete_48_rows": complete,
        "stopped_early": stopped_early,
        "first8_early_stop_rate": first8_rate,
        "tokens_measured_all_attempts_including_failures": {
            "input": tokens_breakdown["input"],
            "output": tokens_breakdown["output"],
            "reasoning": tokens_breakdown["reasoning"],
            "total_input_output_reasoning": total_tokens,
            "cache_read": tokens_breakdown["cache_read"],
            "cache_write": tokens_breakdown["cache_write"],
            "note": "Includes all 8 attempts (empty outputs and meta leak); cache_read reported separately and not added to total; no token fabrication. Stream probe/diagnostic calls not part of pilot.",
        },
        "wall_time_T3_OpenCode_CLI_NOT_direct_API": {
            "all_attempts_n": len(wall_all),
            "all_attempts_p50_ms": pct(wall_all, 50),
            "all_attempts_p95_ms": pct(wall_all, 95),
            "all_attempts_min_ms": min(wall_all) if wall_all else None,
            "all_attempts_max_ms": max(wall_all) if wall_all else None,
            "strict_conditional_n": len(wall_strict),
            "strict_conditional_p50_ms": pct(wall_strict, 50),
            "strict_conditional_p95_ms": pct(wall_strict, 95),
            "label": "T3/OpenCode CLI wall including harness/agent/server overhead; NOT direct DeepSeek API TTFT/latency and NOT the 2-3s product target.",
        },
        "outcomes": all_outcomes,
        "outcome_rates_all_attempts": {k: (round(all_outcomes[k] / total_attempts, 4) if total_attempts else None) for k in ALL_OUTCOMES},
        "by_protocol": by_protocol,
        "baseline_frozen_same_scenes": {
            m: {
                "full_paired_8": {
                    "scene_ids": paired_ids,
                    "aggregate": baseline_rows[m]["full_paired_8"]["aggregate"],
                },
                "attempted_paired_subset": {
                    "scene_ids": attempted_paired_ids,
                    "aggregate": baseline_rows[m]["attempted_paired_subset"]["aggregate"],
                },
                "stored_baseline_aggregate_matches": (
                    baseline_rows[m]["full_paired_8"]["aggregate"]["strict_n"] == baseline.get("by_method", {}).get(m, {}).get("aggregate", {}).get("strict_n")
                ),
            } for m in ("FMT_pipe", "FMT_json_full")
        },
        "gate_verdict": gate_verdict,
        "rows": [{k: v for k, v in e.items() if k not in ("raw_text",)} | {"raw_text": e.get("raw_text", ""), "returncode": e.get("returncode")} for e in evals],
        "limitations": [
            "n=8 attempts (4 paired scenes x 2 protocols) only; remaining 40 rows intentionally not run because the preregistered early-stop rule triggered at 4/8 = 0.50.",
            "Only 4 of 8 paired format scenes were attempted per protocol -> primary 7/8 paired strict gate is fail-closed and cannot pass.",
            "Proxies are deterministic heuristics, not human ratings/independent judge; 0 human ratings / 0 independent judge calls.",
            "T3/OpenCode CLI wall includes harness overhead and is NOT direct DeepSeek API latency or TTFT; direct API remains 0 calls/$0 UNVERIFIED.",
            "GPU disabled/0 CU; paid direct API 0 calls/$0; no main merge; training-use held.",
        ],
        "next_allowed_work": [
            "Preserve negative result; stop prompt-only format iteration as preregistered.",
            "Human-evaluation package repair/ratings (currently 0 ratings).",
            "Independent non-DeepSeek judge (currently 0 ratings).",
            "Owner-approved direct-API cost/latency measurement (currently 0 paid calls/$0).",
            "Android real-device E2E (currently unverified).",
        ],
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # Row-level CSV (one row per measured attempt; includes failures/empty outputs).
    csv_fields = [
        "pilot_serial_order", "scenario_id", "mode", "split", "method", "returncode", "timed_out",
        "attempt_outcome", "attempt_suboutcome", "strict_parse", "line_count", "parse_error",
        "speaker_assignment", "tokens_input", "tokens_output", "tokens_reasoning", "tokens_total",
        "tokens_cache_read", "wall_ms", "incremental_compatible", "refined_screen_grounded",
        "user_reply_refined", "banter_proxy_100", "single_proxy_100", "raw_text",
    ]
    with open(args.csv, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=csv_fields, extrasaction="ignore")
        w.writeheader()
        for e in evals:
            row = {k: e.get(k) for k in csv_fields}
            row["raw_text"] = str(e.get("raw_text") or "").replace("\n", "\\n")
            w.writerow(row)

    # Markdown report.
    def fmt_val(v):
        return "None" if v is None else (f"{v:.4f}" if isinstance(v, float) else str(v))

    p0 = by_protocol["P0_plain_lines"]
    p1 = by_protocol["P1_labeled_lines"]
    fp = baseline_rows["FMT_pipe"]
    fj = baseline_rows["FMT_json_full"]
    lines = []
    lines.append("# PROTOCOL_PILOT_REPORT — Stage A7.2 G19-ALT-002 / G19-ALT-003\n")
    lines.append(f"- Evaluated (JST): {results['evaluated_jst']}")
    lines.append("- Preregistration: `PROTOCOL_PILOT_PREREGISTRATION.md` / `data/protocol_pilot_manifest.json` (frozen before execution; scenario SHA-256 match: **{}**).".format(results["frozen_scenario_sha256_match"]))
    lines.append("- Execution: **{} serial isolated OpenCode Go calls** (`opencode-go/deepseek-v4.1-flash`, clean temp workspace, tools denied, fresh session per call, one attempt per row, **0 retries**), out of 48 preregistered rows.".format(total_attempts))
    lines.append("- **Early stop triggered after attempt 8 (4 paired scenes x P0/P1): empty_output + timeout + contamination/meta_leak = 4/8 = 0.50 >= 0.50; remaining 40 rows were NOT run per preregistration.**")
    lines.append("- Pilot status: **STOPPED EARLY — NEGATIVE RESULT**. Gate verdict: **FAIL** (`{}`).".format(gate_verdict["decision"]))
    lines.append("- Paid direct API: **0 calls / $0**; GPU: **0 CU / disabled**; human ratings: **0**; independent non-DeepSeek judge: **0**; Android device E2E: **UNVERIFIED**.")
    lines.append("- Wall times below are **T3/OpenCode CLI wall including harness overhead — NOT direct API TTFT/latency or the 2–3s product target**.\n")

    lines.append("## Denominator-separated results (all-attempt vs strict-conditional)\n")
    lines.append("| protocol | attempts | strict all-attempt | strict-conditional denom | empty | timeout | meta leak | parse fail | strict valid lines | output tok/valid line (all-attempt tokens / strict valid lines) | total tokens incl. failures |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for m, blk in (("P0_plain_lines", p0), ("P1_labeled_lines", p1)):
        a = blk["aggregate_all_attempted"]
        oc = a["attempt_outcome_counts"]
        lines.append("| {} | {} | {}/{} = {} | n={} (strict only) | {} | {} | {} | {} | {} | {} | {} |".format(
            m, blk["n_attempted_all"], a["strict_n"], a["n_all_attempts"],
            a["contract_strict_success_all_attempts"]["rate"], a["strict_n"],
            oc["empty_output"], oc["timeout"], oc["contamination/meta_leak"], oc["parse_failure"],
            sum(e["line_count"] for e in evals if e["method"] == m and e["strict_parse"]),
            a["output_tokens_per_valid_line"]["all_attempt_tokens_over_strict_valid_lines"],
            a["total_tokens_sum"],
        ))
    lines.append("")
    lines.append("- Strict-conditional metrics (e.g. proxies, tokens/line) use only strict rows; all-attempt failure rates score failures as failures (0/false) over all attempts.")
    lines.append(f"- Total measured tokens across all {total_attempts} attempts **including failures and empty outputs**: input {tokens_breakdown['input']:,} + output {tokens_breakdown['output']:,} + reasoning {tokens_breakdown['reasoning']:,} = **{total_tokens:,}** (cache_read {tokens_breakdown['cache_read']:,} reported separately; not added).")
    lines.append(f"- Wall time (T3/OpenCode CLI, harness-inclusive, NOT direct API): all attempts n={len(wall_all)}, P50 {pct(wall_all,50)} ms, P95 {pct(wall_all,95)} ms; strict-only n={len(wall_strict)}, P50 {pct(wall_strict,50)} ms, P95 {pct(wall_strict,95)} ms.\n")

    lines.append("## Frozen gate evaluation (preregistered fail-closed)\n")
    lines.append("| condition | preregistered requirement | measured | pass |")
    lines.append("|---|---|---|---|")
    lines.append("| Early stop | after first 8: empty+timeout+meta_leak < 50% to continue | {}/8 = {} ({}) | {} |".format(
        first8_fail, first8_rate, outcome_counts(first8), not early_stop_triggered))
    lines.append("| Complete pilot | 48 rows if not early-stopped | {}/48; stopped_early={} | {} |".format(total_attempts, stopped_early, complete))
    lines.append("| Primary paired strict | >=7/8 paired strict for at least one protocol | P0 fail-closed {}/8 (attempted-only {}/4), P1 fail-closed {}/8 (attempted-only {}/4) | {} |".format(
        p0["paired_strict_success_count_fail_closed_missing_as_failure"], p0["paired_strict_success_count_attempted_only"],
        p1["paired_strict_success_count_fail_closed_missing_as_failure"], p1["paired_strict_success_count_attempted_only"],
        gate_verdict["primary_gate_any_protocol_ge_7_of_8_paired_strict"]))
    lines.append("| Failure guard | empty+timeout+meta_leak < 50% across all pilot attempts | {}/{} = {} | {} |".format(
        overall_fail_n, total_attempts, overall_fail_rate, gate_verdict["overall_failure_guard"]["pass"]))
    for m in PROTOCOLS:
        for k, v in by_protocol[m]["proxy_checks_paired_attempted_subset"].items():
            lines.append("| {} {} | {} {} | {} | {} |".format(m, k, ">=" if "min" in k else "<=", v["threshold"], fmt_val(v["value"]), v["pass"]))
    for m in PROTOCOLS:
        inc = by_protocol[m]["incremental_replay"]
        lines.append("| {} incremental replay | complete-line replay passes (CPU only) | strict compatible {}/{}; mean emitted-before-end {}; partial_pass={} | {} |".format(
            m, inc["strict_rows_incremental_compatible"], inc["strict_rows"], inc["mean_lines_emitted_before_end_given_strict"], inc["partial_replay_pass"], inc["partial_replay_pass"]))
    lines.append("")
    lines.append("**Failed conditions:**\n")
    for c in failed_conditions:
        lines.append(f"- {c}")
    lines.append("")
    lines.append("Gate decision: **{}**. Per preregistration on gate failure, stop prompt-only format iteration, preserve the negative result, and move only to separately gated work (human-evaluation package repair/ratings, independent non-DeepSeek judging, owner-approved direct-API latency/cost measurement, Android real-device E2E). No 99.5% / 98% claims from this pilot.\n".format(gate_verdict["decision"]))

    lines.append("## Paired-scene comparison to frozen baseline\n")
    lines.append("Frozen baseline on the same 8 paired format scenes (from `data/deepseek_formats.jsonl`, measured previously with the same isolated path):\n")
    lines.append("| method | attempts (full paired 8) | strict | outcomes |")
    lines.append("|---|---:|---:|---|")
    for m in ("FMT_pipe", "FMT_json_full"):
        a = baseline_rows[m]["full_paired_8"]["aggregate"]
        lines.append("| {} (frozen 8) | {} | {}/{} = {} | {} |".format(m, a["n_all_attempts"], a["strict_n"], a["n_all_attempts"], a["contract_strict_success_all_attempts"]["rate"], a["attempt_outcome_counts"]))
    for m in PROTOCOLS:
        a = by_protocol[m]["aggregate_paired_attempted"]
        lines.append("| {} (pilot, 4 attempted paired scenes) | {} | {}/{} = {} | {} |".format(m, a["n_all_attempts"], a["strict_n"], a["n_all_attempts"], a["contract_strict_success_all_attempts"]["rate"], a["attempt_outcome_counts"]))
    lines.append("")
    lines.append("Baseline restricted to the 4 paired scenes actually attempted before early stop (same-scene paired subset):\n")
    lines.append("| method | strict | outcomes |")
    lines.append("|---|---:|---|")
    for m in ("FMT_pipe", "FMT_json_full"):
        a = baseline_rows[m]["attempted_paired_subset"]["aggregate"]
        lines.append("| {} (frozen, 4 attempted scenes) | {}/{} = {} | {} |".format(m, a["strict_n"], a["n_all_attempts"], a["contract_strict_success_all_attempts"]["rate"], a["attempt_outcome_counts"]))
    lines.append("")

    lines.append("## Per-attempt measured rows (including failures/empty outputs)\n")
    lines.append("| order | scenario | mode | protocol | rc | outcome | strict | lines | out tok | total tok | reasoning | wall ms (CLI, NOT API) | raw / error |")
    lines.append("|---:|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---|")
    for e in evals:
        raw_preview = (e.get("raw_text") or "").replace("|", "\\|").replace("\n", "\\n")
        if len(raw_preview) > 110:
            raw_preview = raw_preview[:107] + "..."
        lines.append("| {} | {} | {} | {} | {} | {} ({}) | {} | {} | {} | {} | {} | {} | `{}` / `{}` |".format(
            e.get("pilot_serial_order"), e["scenario_id"], e["mode"], e["method"], e.get("returncode"),
            e["attempt_outcome"], e["attempt_suboutcome"], e["strict_parse"], e["line_count"],
            e["tokens_output"], e["tokens_total"], e["tokens_reasoning"], e["wall_ms"],
            raw_preview if raw_preview else "(empty)", e.get("parse_error")))
    lines.append("")

    lines.append("## Interpretation and limitations\n")
    lines.append("- The minimal plain-line protocols did not clear the preregistered early-stop guard: 4 of 8 attempts failed (`empty_output` 3, `contamination/meta_leak` 1; `timeout` 0, `parse_failure` 0). The model did not emit prohibited format on strict rows, but environment/empty-response failures and a developer-meta response remain binding.")
    lines.append("- The 4 strict successes (2 P0, 2 P1) were clean line-delimited dialogue and passed the CPU complete-line incremental parser replay; however n=4 per protocol and only 4/8 paired scenes were attempted, so the 7/8 paired gate and full proxy gate fail closed.")
    lines.append("- Empty outputs occurred with returncode 1 and OpenCode log message `Response remained empty after two continuations` (row 1, 5); row 8 empty output had 2,898 reasoning tokens and zero output tokens. Tokens are still counted from step_finish events.")
    lines.append("- Row 4 (P1 single) returned developer-meta prose (`やったこと：なし…`) instead of the protocol, classified `contamination/meta_leak` (deterministic heuristic; not human-adjudicated).")
    lines.append("- No human ratings, independent judge, or direct-API measurements were produced; all proxies are deterministic heuristics; T3/OpenCode wall is harness-inclusive CLI wall, not direct API latency/TTFT; paid direct API remains 0 calls/$0; GPU disabled/0 CU.")
    lines.append("- Artifacts: `data/deepseek_protocol.jsonl` (8 measured rows), `data/deepseek_protocol_meta.json`, `results/protocol_pilot_run_state.json`, `results/protocol_pilot_results.json`, `results/protocol_pilot_rows.csv`, this report.")
    lines.append("")
    Path(args.report).write_text("\n".join(lines), encoding="utf-8", newline="\n")

    print("PROTOCOL_EVAL_DONE", json.dumps({
        "attempts": total_attempts, "complete": complete, "stopped_early": stopped_early,
        "early_stop_rate": first8_rate, "outcomes": all_outcomes,
        "tokens_total": total_tokens, "p0_strict": p0["aggregate_all_attempted"]["strict_n"],
        "p1_strict": p1["aggregate_all_attempted"]["strict_n"],
        "gate_pass": all_conditions_pass, "decision": gate_verdict["decision"],
        "failed_conditions": failed_conditions,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

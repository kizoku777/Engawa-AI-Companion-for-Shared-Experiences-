#!/usr/bin/env python3
"""G18 staged fast+quality screen: pure planning, gating, early-stop, review logic.

No torch/transformers/model/API imports. All thresholds come from the frozen
preregistration JSON (`stage_a4/results/g18_staged_preregistration.json`).
This module is used by `run_a4_g18_staged.py` and unit tests; it never invents
model measurements. Metrics are computed only from recorded request rows.
"""
from __future__ import annotations
import hashlib
import json
import random
import re
from pathlib import Path
from statistics import mean
from typing import Any

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
DEFAULT_PREREG = STAGE_A4 / "results" / "g18_staged_preregistration_v2.json"
LEGACY_PREREG_V1 = STAGE_A4 / "results" / "g18_staged_preregistration.json"
EXPECTED_PREREG_V2_SHA256 = "7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c"

FORMAT_PREFERENCE = ["ndjson", "custom", "json_min"]
MODE_PREFERENCE = ["single", "duo"]
METHOD_PREFERENCE = ["G", "F", "E", "D", "C", "B", "A"]
THINK_RE = re.compile(r"</?think>", re.IGNORECASE)


def load_prereg(path: str | Path | None = None) -> dict[str, Any]:
    p = Path(path) if path else DEFAULT_PREREG
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def sha256_file(path: str | Path) -> str | None:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except Exception:
        return None


def verify_prereg_sha256(path: str | Path, expected: str | None = None) -> tuple[bool, str | None]:
    """Verify the frozen v2 preregistration hash before any GPU launch/upload."""
    p = Path(path)
    actual = sha256_file(p)
    exp = expected if expected is not None else EXPECTED_PREREG_V2_SHA256
    return bool(actual and actual == exp), actual


def scenarios_by_id() -> dict[str, dict[str, Any]]:
    import a4_latency_core as C
    return {s["id"]: s for s in C.SCENARIOS}


def model_tag(model: str) -> str:
    return model.split("/")[-1].replace(".", "").replace("-", "_")


def normalize_e2_method(value: Any) -> str:
    """Map runner row labels (e.g. 'E_stream_cancel') to prereg method ids A-G."""
    s = str(value or "?").strip()
    if s in tuple("ABCDEFG"):
        return s
    if len(s) >= 2 and s[0] in "ABCDEFG" and s[1] == "_":
        return s[0]
    return s or "?"


def make_request_key(model: str, scenario_id: str, mode: str, fmt: str, cap: int, seed: int) -> str:
    return f"{model}|{scenario_id}|{mode}|{fmt}|cap{cap}|seed{seed}"


# ---------------------------------------------------------------------------
# Planning
# ---------------------------------------------------------------------------
def build_smoke_plan(prereg: dict[str, Any], model: str) -> list[dict[str, Any]]:
    smoke = prereg["screen"]["smoke"]
    out = []
    for r in smoke["requests"]:
        out.append({
            "phase": "smoke",
            "request_key": "smoke|" + make_request_key(model, r["scenario_id"], r["mode"], r["format"], int(r["cap"]), int(r["seed"])),
            "model": model,
            "scenario_id": r["scenario_id"],
            "mode": r["mode"],
            "format": r["format"],
            "cap": int(r["cap"]),
            "seed": int(r["seed"]),
        })
    return out


def build_screen_plan(prereg: dict[str, Any], model: str, include_smoke: bool = True) -> list[dict[str, Any]]:
    cfg = prereg["screen"]
    rows: list[dict[str, Any]] = []
    if include_smoke:
        rows.extend(build_smoke_plan(prereg, model))
    # order = seed -> format -> mode -> scenario (so early stop at n=16 sees all configs)
    for seed in cfg["seeds"]:
        for fmt in cfg["formats"]:
            for mode in cfg["modes"]:
                for sid in cfg["scenario_ids"]:
                    rows.append({
                        "phase": "gate",
                        "request_key": make_request_key(model, sid, mode, fmt, int(cfg["cap"]), int(seed)),
                        "model": model,
                        "scenario_id": sid,
                        "mode": mode,
                        "format": fmt,
                        "cap": int(cfg["cap"]),
                        "seed": int(seed),
                    })
    return rows


def build_expand_plan(prereg: dict[str, Any], model: str) -> list[dict[str, Any]]:
    cfg = prereg["expand"]
    rows: list[dict[str, Any]] = []
    for cap in cfg["caps"]:
        for fmt in cfg["formats"]:
            for mode in cfg["modes"]:
                for sid in cfg["scenario_ids"]:
                    for seed in cfg["seeds"]:
                        rows.append({
                            "phase": "gate",
                            "request_key": make_request_key(model, sid, mode, fmt, int(cap), int(seed)),
                            "model": model,
                            "scenario_id": sid,
                            "mode": mode,
                            "format": fmt,
                            "cap": int(cap),
                            "seed": int(seed),
                        })
    return rows


def build_e2_plan(prereg: dict[str, Any], model: str, fmt: str) -> list[dict[str, Any]]:
    cfg = prereg["e2"]
    rows = []
    for method in cfg["methods"]:
        for mode in cfg["modes"]:
            for sid in cfg["scenario_ids"]:
                for seed in cfg["seeds"]:
                    rows.append({
                        "phase": "gate",
                        "e2_method": method,
                        "request_key": f"{method}|{sid}|{mode}|{seed}",
                        "model": model,
                        "scenario_id": sid,
                        "mode": mode,
                        "format": fmt,
                        "cap": int(cfg["cap"]),
                        "seed": int(seed),
                    })
    return rows


# ---------------------------------------------------------------------------
# Metric / gate helpers
# ---------------------------------------------------------------------------
def _percentile(values: list[float], p: float) -> float | None:
    vals = sorted(float(v) for v in values if v is not None)
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * (p / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


def _val(row: dict[str, Any], key: str):
    q = row.get("quality") if isinstance(row.get("quality"), dict) else {}
    if key in row and row.get(key) is not None:
        return row.get(key)
    return q.get(key)


def row_has_thinking_leak(row: dict[str, Any]) -> bool:
    if row.get("thinking_leak"):
        return True
    raw = str(row.get("raw") or "")
    return bool(THINK_RE.search(raw))


def row_single_mode_speaker_violation(row: dict[str, Any]) -> bool:
    """Single mode allows speaker A only; any other speaker invalidates the row."""
    if str(row.get("mode") or "").strip().lower() != "single":
        return False
    if row.get("disallowed_speakers"):
        return True
    for e in row.get("events") or []:
        if isinstance(e, dict):
            sp = str(e.get("speaker") or "").strip().upper()
            if sp and sp != "A":
                return True
    for pe in row.get("parse_errors") or []:
        if str(pe).startswith("disallowed_speaker"):
            return True
    q = row.get("quality") if isinstance(row.get("quality"), dict) else {}
    return bool(q.get("single_mode_speaker_violation"))


def _is_failure(row: dict[str, Any]) -> bool:
    return bool(row.get("failure")) or row_has_thinking_leak(row) or row_single_mode_speaker_violation(row)


def _is_strict_success(row: dict[str, Any]) -> bool:
    return bool(row.get("strict_success")) and not row_has_thinking_leak(row) and not row_single_mode_speaker_violation(row)


def iter_events(row: dict[str, Any]) -> list[dict[str, Any]]:
    evs = row.get("events") or []
    return [e for e in evs if isinstance(e, dict) and e.get("text")]


def compute_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [r for r in rows if isinstance(r, dict)]
    n = len(rows)
    first = [r.get("first_meaningful_ms") for r in rows if r.get("first_meaningful_ms") is not None]
    full = [r.get("full_generation_ms") for r in rows if r.get("full_generation_ms") is not None]
    full_disp = [
        r.get("full_display_start_ms") if r.get("full_display_start_ms") is not None else r.get("full_display_ms")
        for r in rows
    ]
    full_disp = [v for v in full_disp if v is not None]
    prefill = [r.get("prefill_ms") for r in rows if r.get("prefill_ms") is not None]
    decode = [r.get("decode_compute_ms") if r.get("decode_compute_ms") is not None else r.get("decode_ms") for r in rows]
    decode = [v for v in decode if v is not None]
    parse = [r.get("parse_ms") for r in rows if r.get("parse_ms") is not None]
    preprocess = [r.get("preprocess_ms") for r in rows if r.get("preprocess_ms") is not None]
    ttft = [r.get("ttft_ms") for r in rows if r.get("ttft_ms") is not None]
    tokens = [r.get("tokens_out") for r in rows if r.get("tokens_out") is not None]
    tps = [r.get("decode_tok_per_sec") for r in rows if r.get("decode_tok_per_sec") is not None]
    gap_rates = [r.get("gap_within_target_rate") for r in rows if r.get("gap_within_target_rate") is not None]
    gaps_pooled = [g for r in rows for g in (r.get("display_gaps_actual_ms") or []) if isinstance(g, (int, float))]
    failures = sum(1 for r in rows if _is_failure(r))
    strict_success = sum(1 for r in rows if _is_strict_success(r))
    single_mode_violations = sum(1 for r in rows if row_single_mode_speaker_violation(r))
    timeouts = sum(1 for r in rows if r.get("timeout"))
    truncated = sum(1 for r in rows if r.get("truncated"))
    thinking_leak = sum(1 for r in rows if row_has_thinking_leak(r))

    def _reason_present(r: dict[str, Any], *needles: str) -> bool:
        reasons = r.get("failure_reasons") or []
        return any(any(n in str(x) for n in needles) for x in reasons)

    filler_or_meaningless = sum(
        1 for r in rows
        if _reason_present(r, "meaningless_filler", "lt2_meaningful") or r.get("all_events_meaningful") is False
    )
    strict_parse_invalid = sum(
        1 for r in rows
        if _reason_present(r, "strict_parse_invalid", "strict_parse") or r.get("strict_parse_valid") is False
    )
    incomplete_last = sum(1 for r in rows if _reason_present(r, "last_utterance_incomplete"))
    # Forced JSON closure is never performed. A json_min row that would have
    # required forced closure (invalid/unclosed JSON or cap truncation) is
    # reported here and counted as failure/truncation by the parser.
    forced_closure_required = sum(
        1 for r in rows
        if str(r.get("format") or "") == "json_min"
        and (r.get("strict_parse_valid") is False or bool(r.get("truncated")) or _reason_present(r, "strict_parse_invalid"))
    )
    user_q_rows = [r for r in rows if r.get("user_question_present") or r.get("user_question")]
    user_reply_vals = [_val(r, "user_reply_heuristic") for r in user_q_rows]
    user_reply_vals = [v for v in user_reply_vals if v is not None]
    event_lengths = [len(str(e.get("text", ""))) for r in rows for e in iter_events(r)]
    mean_chars = round(mean([_val(r, "mean_chars") for r in rows if _val(r, "mean_chars") is not None] or [0]), 2) if rows else None
    if event_lengths:
        mean_chars_events = round(mean(event_lengths), 2)
    else:
        mean_chars_events = mean_chars
    def rate(num, den):
        return round(num / den, 4) if den else None
    return {
        "n": n,
        "failures": failures,
        "failure_rate": rate(failures, n) if n else None,
        "timeouts": timeouts,
        "timeout_rate": rate(timeouts, n) if n else None,
        "truncated": truncated,
        "truncated_rate": rate(truncated, n) if n else None,
        "filler_or_meaningless_count": filler_or_meaningless,
        "filler_or_meaningless_rate": rate(filler_or_meaningless, n) if n else None,
        "strict_parse_invalid_count": strict_parse_invalid,
        "strict_parse_invalid_rate": rate(strict_parse_invalid, n) if n else None,
        "incomplete_last_utterance_count": incomplete_last,
        "incomplete_last_utterance_rate": rate(incomplete_last, n) if n else None,
        "forced_json_closure_required_count": forced_closure_required,
        "forced_json_closure_required_rate": rate(forced_closure_required, n) if n else None,
        "thinking_leak_count": thinking_leak,
        "thinking_leak_rate": rate(thinking_leak, n) if n else None,
        "strict_success_count": strict_success,
        "strict_success_rate": rate(strict_success, n) if n else None,
        "single_mode_speaker_violation_count": single_mode_violations,
        "single_mode_speaker_violation_rate": rate(single_mode_violations, n) if n else None,
        "first_meaningful_ms": {
            "p50": _percentile(first, 50), "p95": _percentile(first, 95), "p99": _percentile(first, 99),
        },
        "full_generation_ms": {
            "p50": _percentile(full, 50), "p95": _percentile(full, 95), "p99": _percentile(full, 99),
        },
        "full_display_start_ms": {
            "p50": _percentile(full_disp, 50), "p95": _percentile(full_disp, 95),
        },
        "first_meaningful_p50_ms": _percentile(first, 50),
        "first_meaningful_p95_ms": _percentile(first, 95),
        "full_generation_p50_ms": _percentile(full, 50),
        "full_generation_p95_ms": _percentile(full, 95),
        "full_generation_p99_ms": _percentile(full, 99),
        "full_display_p95_ms": _percentile(full_disp, 95),
        "prefill_ms_p50": _percentile(prefill, 50),
        "decode_ms_p50": _percentile(decode, 50),
        "parse_ms_p50": _percentile(parse, 50),
        "preprocess_ms_p50": _percentile(preprocess, 50),
        "ttft_ms_p50": _percentile(ttft, 50),
        "tokens_out_p50": _percentile(tokens, 50),
        "decode_tok_per_sec_p50": _percentile(tps, 50),
        "display_gap_within_150_600_rate": round(mean(gap_rates), 4) if gap_rates else None,
        "display_gap_pooled_within_150_600_rate": rate(sum(1 for g in gaps_pooled if 150 <= g <= 600), len(gaps_pooled)) if gaps_pooled else None,
        "mean_display_gap_ms": round(mean(gaps_pooled), 2) if gaps_pooled else None,
        "repetition_flag_rate": rate(sum(1 for r in rows if _val(r, "repetition_flag")), n) if n else None,
        "screen_grounded_rate": rate(sum(1 for r in rows if _val(r, "screen_grounded_heuristic")), n) if n else None,
        "user_reply_heuristic_rate": rate(sum(1 for v in user_reply_vals if v), len(user_reply_vals)) if user_reply_vals else None,
        "user_question_rows": len(user_q_rows),
        "mean_chars": mean_chars_events,
        "mean_chars_row_average": mean_chars,
        "full_under_2000ms_rate": rate(sum(1 for v in full if v <= 2000), len(full)) if full else None,
        "full_under_3000ms_rate": rate(sum(1 for v in full if v <= 3000), len(full)) if full else None,
        "first_under_1000ms_rate": rate(sum(1 for v in first if v <= 1000), len(first)) if first else None,
    }


def _compare(actual, op: str, threshold) -> bool:
    if actual is None:
        return False
    if op == "<=":
        return float(actual) <= float(threshold)
    if op == "<":
        return float(actual) < float(threshold)
    if op == ">=":
        return float(actual) >= float(threshold)
    if op == ">":
        return float(actual) > float(threshold)
    if op == "==":
        return actual == threshold
    raise ValueError(f"unknown op {op}")


def evaluate_gates(metrics: dict[str, Any], gates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for g in gates:
        actual = metrics.get(g["metric"])
        passed = _compare(actual, g["op"], g["threshold"])
        row = {
            "metric": g["metric"], "op": g["op"], "threshold": g["threshold"],
            "actual": actual, "passed": bool(passed), "group": g.get("group"),
        }
        if "stretch" in g and actual is not None:
            row["stretch_threshold"] = g["stretch"]
            row["stretch_met"] = _compare(actual, g["op"], g["stretch"])
        out.append(row)
    return out


def _gate_pass_map(results: list[dict[str, Any]]) -> dict[str, bool]:
    return {r["metric"]: r["passed"] for r in results}


# ---------------------------------------------------------------------------
# Screen / fallback
# ---------------------------------------------------------------------------
def should_early_stop(rows: list[dict[str, Any]], prereg: dict[str, Any],
                      force_check: bool = False) -> dict[str, Any] | None:
    gate_rows = [r for r in rows if r.get("phase", "gate") != "smoke"]
    cfg = prereg["screen"]["early_stop"]
    n = len(gate_rows)
    if n < int(cfg["min_gate_requests"]):
        return None
    if not force_check and (n - int(cfg["min_gate_requests"])) % int(cfg["check_after_every_n"]) != 0 and n != int(cfg["min_gate_requests"]):
        return None
    m = compute_metrics(gate_rows)
    for rule in cfg["rules"]:
        if n < int(rule.get("min_requests", 0)):
            continue
        if _compare(m.get(rule["metric"]), rule["op"], rule["threshold"]):
            return {"stop": True, "at_n": n, "reason": rule["reason"], "metric": rule["metric"],
                    "actual": m.get(rule["metric"]), "op": rule["op"], "threshold": rule["threshold"]}
    return None


def evaluate_screen(rows: list[dict[str, Any]], prereg: dict[str, Any],
                    early_stop_info: dict[str, Any] | None = None,
                    stopped_by_budget: bool = False,
                    research_evidence: bool = True) -> dict[str, Any]:
    gate_rows = [r for r in rows if r.get("phase", "gate") != "smoke"]
    smoke_rows = [r for r in rows if r.get("phase") == "smoke"]
    cfg = prereg["screen"]
    m = compute_metrics(gate_rows)
    gates = evaluate_gates(m, cfg["gates"])
    speed_ok = all(g["passed"] for g in gates if g["group"] == "speed")
    quality_ok = all(g["passed"] for g in gates if g["group"] in ("quality_heuristic", "pacing"))
    non_speed_ok = all(g["passed"] for g in gates if g["group"] != "speed")
    all_ok = all(g["passed"] for g in gates)
    expected = int(cfg["expected_requests"])
    complete = len(gate_rows) >= expected
    nm = cfg["near_miss"]
    near_miss = bool(
        complete and non_speed_ok and not all_ok
        and m.get("full_generation_p95_ms") is not None
        and m["full_generation_p95_ms"] <= nm["full_generation_p95_ms_max"]
        and m.get("first_meaningful_p50_ms") is not None
        and m["first_meaningful_p50_ms"] <= nm["first_meaningful_p50_ms_max"]
        and _compare(m.get("failure_rate"), "<=", nm["failure_rate_max"])
        and _compare(m.get("strict_success_rate"), ">=", nm["strict_success_rate_min"])
    )
    if early_stop_info and early_stop_info.get("stop"):
        verdict = "FAIL_EARLY_STOP"
    elif stopped_by_budget and not complete:
        verdict = "FAIL_BUDGET_STOP"
    elif not complete:
        verdict = "INCOMPLETE"
    elif all_ok:
        verdict = "PASS"
    elif near_miss:
        verdict = "NEAR_MISS"
    else:
        verdict = "FAIL"
    smoke_errors = [r for r in smoke_rows if r.get("error") or r.get("failure")]
    return {
        "stage": "screen",
        "verdict": verdict,
        "complete": complete,
        "expected_requests": expected,
        "completed_requests": len(gate_rows),
        "smoke_requests": len(smoke_rows),
        "smoke_failures": len(smoke_errors),
        "metrics": m,
        "gates": gates,
        "speed_ok": speed_ok,
        "quality_ok": quality_ok,
        "non_speed_ok": non_speed_ok,
        "all_gates_pass": all_ok,
        "near_miss": near_miss,
        "early_stop": early_stop_info,
        "stopped_by_budget": stopped_by_budget,
        "research_evidence": bool(research_evidence),
        "by_config": _group_metrics(gate_rows, ("cap", "format", "mode")),
    }


def fallback_triggered(screen_eval: dict[str, Any], prereg: dict[str, Any]) -> bool:
    if screen_eval.get("verdict") in ("PASS", "NEAR_MISS"):
        return False
    m = screen_eval.get("metrics", {})
    p95 = m.get("full_generation_p95_ms")
    first50 = m.get("first_meaningful_p50_ms")
    fr = m.get("failure_rate")
    speed_miss = (not screen_eval.get("speed_ok", True)) or (p95 is not None and p95 > 3000) or (first50 is not None and first50 > 1000)
    paced_miss = screen_eval.get("gates") and any(
        (not g.get("passed")) and g.get("group") == "pacing" for g in screen_eval.get("gates", [])
    )
    timed_or_failed = speed_miss or bool(paced_miss) or (fr is not None and fr > 0.10)
    return bool(timed_or_failed or screen_eval.get("load_error"))


# ---------------------------------------------------------------------------
# Expand
# ---------------------------------------------------------------------------
def _group_metrics(rows: list[dict[str, Any]], keys: tuple[str, ...]) -> dict[str, Any]:
    groups: dict[tuple, list[dict[str, Any]]] = {}
    for r in rows:
        k = tuple(r.get(x) for x in keys)
        groups.setdefault(k, []).append(r)
    out = {}
    for k, rs in sorted(groups.items(), key=lambda kv: str(kv[0])):
        label = "|".join(f"{key}={val}" for key, val in zip(keys, k))
        m = compute_metrics(rs)
        out[label] = {
            "n": m["n"], "failure_rate": m["failure_rate"], "strict_success_rate": m["strict_success_rate"],
            "first_meaningful_p50_ms": m["first_meaningful_p50_ms"],
            "first_meaningful_p95_ms": m["first_meaningful_p95_ms"],
            "full_generation_p50_ms": m["full_generation_p50_ms"],
            "full_generation_p95_ms": m["full_generation_p95_ms"],
            "full_display_p95_ms": m["full_display_p95_ms"],
            "display_gap_within_150_600_rate": m["display_gap_within_150_600_rate"],
            "repetition_flag_rate": m["repetition_flag_rate"],
            "screen_grounded_rate": m["screen_grounded_rate"],
            "user_reply_heuristic_rate": m["user_reply_heuristic_rate"],
            "thinking_leak_rate": m["thinking_leak_rate"],
            "mean_chars": m["mean_chars"],
            "decode_tok_per_sec_p50": m["decode_tok_per_sec_p50"],
        }
    return out


def should_stop_higher_caps(rows: list[dict[str, Any]], prereg: dict[str, Any]) -> dict[str, Any] | None:
    cfg = prereg["expand"]["early_stop"]
    by_cap: dict[int, list[dict[str, Any]]] = {}
    for r in rows:
        by_cap.setdefault(int(r.get("cap")), []).append(r)
    cap = max(by_cap) if by_cap else None
    if cap is None:
        return None
    rs = by_cap[cap]
    if len(rs) < int(cfg["rows_per_cap"]):
        return None
    m = compute_metrics(rs)
    if m.get("full_generation_p95_ms") is not None and m["full_generation_p95_ms"] > 3000:
        return {
            "stop_higher_caps": True, "cap": cap, "at_n": len(rs),
            "full_generation_p95_ms": m["full_generation_p95_ms"], "threshold": 3000,
            "reason": "cap_p95_gt_3000ms",
        }
    return None


def evaluate_expand(rows: list[dict[str, Any]], prereg: dict[str, Any],
                    early_stop_info: dict[str, Any] | None = None,
                    stopped_by_budget: bool = False,
                    research_evidence: bool = True) -> dict[str, Any]:
    cfg = prereg["expand"]
    m = compute_metrics(rows)
    gates = evaluate_gates(m, cfg["gates"])
    rows_per_cfg = int(cfg["rows_per_config"])
    by_cfg = _group_metrics(rows, ("cap", "format", "mode"))
    per_cfg_rows: dict[tuple, list[dict[str, Any]]] = {}
    for r in rows:
        k = (int(r.get("cap")), r.get("format"), r.get("mode"))
        per_cfg_rows.setdefault(k, []).append(r)
    candidates = []
    for k, rs in per_cfg_rows.items():
        if len(rs) < rows_per_cfg:
            continue
        cm = compute_metrics(rs)
        cgates = evaluate_gates(cm, cfg["gates"])
        cpass = all(g["passed"] for g in cgates)
        candidates.append({
            "cap": k[0], "format": k[1], "mode": k[2], "n": len(rs),
            "pass_all_gates": cpass,
            "failure_rate": cm["failure_rate"],
            "full_generation_p95_ms": cm["full_generation_p95_ms"],
            "first_meaningful_p50_ms": cm["first_meaningful_p50_ms"],
            "metrics": cm,
            "gates": cgates,
        })
    def pref_key(c):
        fmt_i = FORMAT_PREFERENCE.index(c["format"]) if c["format"] in FORMAT_PREFERENCE else 99
        mode_i = MODE_PREFERENCE.index(c["mode"]) if c["mode"] in MODE_PREFERENCE else 99
        return (
            c["full_generation_p95_ms"] if c["full_generation_p95_ms"] is not None else 1e9,
            c["first_meaningful_p50_ms"] if c["first_meaningful_p50_ms"] is not None else 1e9,
            c["cap"], fmt_i, mode_i,
        )
    passing = [c for c in candidates if c["pass_all_gates"]]
    # Frozen prereg: when no config passes, pick the lowest full-P95 diagnostic
    # config only among configs satisfying failure_rate <= 0.10 (verdict FAIL).
    diagnostic_pool = [
        c for c in candidates
        if c.get("failure_rate") is not None and float(c["failure_rate"]) <= 0.10
    ]
    best = min(passing, key=pref_key) if passing else (min(diagnostic_pool, key=pref_key) if diagnostic_pool else None)
    complete = len(rows) >= int(cfg["expected_requests"]) or bool(early_stop_info and early_stop_info.get("stop_higher_caps"))
    verdict = "PASS" if (passing and complete) else ("FAIL" if complete else ("FAIL_BUDGET_STOP" if stopped_by_budget else "INCOMPLETE"))
    return {
        "stage": "expand",
        "verdict": verdict,
        "complete_or_early_stopped": complete,
        "completed_requests": len(rows),
        "expected_requests": int(cfg["expected_requests"]),
        "metrics": m,
        "gates": gates,
        "by_config": by_cfg,
        "best_config": {k: v for k, v in best.items() if k not in ("metrics", "gates")} if best else None,
        "passing_configs": len(passing),
        "early_stop": early_stop_info,
        "stopped_by_budget": stopped_by_budget,
        "research_evidence": bool(research_evidence),
    }


# ---------------------------------------------------------------------------
# E2
# ---------------------------------------------------------------------------
def summarize_e2_methods(rows: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(normalize_e2_method(r.get("e2_method") or r.get("method")), []).append(r)
    out = {}
    for method, rs in sorted(groups.items()):
        n = len(rs)
        interrupt = [r.get("interrupt_processing_ms") for r in rs if isinstance(r.get("interrupt_processing_ms"), (int, float))]
        resp = [r.get("user_response_from_interrupt_ms") for r in rs if isinstance(r.get("user_response_from_interrupt_ms"), (int, float))]
        stale = [r.get("stale_discard_rate") for r in rs if isinstance(r.get("stale_discard_rate"), (int, float))]
        full = [r.get("full_generation_ms") for r in rs if isinstance(r.get("full_generation_ms"), (int, float))]
        first = [r.get("first_meaningful_ms") for r in rs if isinstance(r.get("first_meaningful_ms"), (int, float))]
        gap = [r.get("gap_within_target_rate") for r in rs if isinstance(r.get("gap_within_target_rate"), (int, float))]
        usable_rows = [r for r in rs if not row_has_thinking_leak(r)]
        # quality heuristics from nested quality dict or top-level fields
        rep = sum(1 for r in rs if _val(r, "repetition_flag"))
        ground = sum(1 for r in rs if _val(r, "screen_grounded_heuristic"))
        uq = [r for r in rs if r.get("user_question_present") or r.get("priority_reply_ok") or r.get("user_reply_heuristic") is not None]
        urep = [_val(r, "user_reply_heuristic") for r in uq]
        urep = [v for v in urep if v is not None]
        success = sum(
            1 for r in rs
            if r.get("method_success", r.get("strict_success"))
            and not row_single_mode_speaker_violation(r)
            and not row_has_thinking_leak(r)
        )
        timeouts = sum(1 for r in rs if r.get("timeout"))
        out[method] = {
            "n": n,
            "method_success_count": success,
            "method_success_rate": round(success / n, 4) if n else None,
            "timeout_rate": round(timeouts / n, 4) if n else None,
            "calls_mean": round(mean([r.get("calls") or 1 for r in rs]), 2) if n else None,
            "tokens_total_mean": round(mean([r.get("tokens_total") or r.get("tokens_out") or 0 for r in rs]), 1) if n else None,
            "first_meaningful_p50_ms": _percentile(first, 50),
            "first_meaningful_p95_ms": _percentile(first, 95),
            "full_generation_p50_ms": _percentile(full, 50),
            "full_generation_p95_ms": _percentile(full, 95),
            "interrupt_processing_p50_ms": _percentile(interrupt, 50),
            "interrupt_processing_p95_ms": _percentile(interrupt, 95),
            "interrupt_processing_max_ms": max(interrupt) if interrupt else None,
            "interrupt_samples": len(interrupt),
            "event_not_triggered_count": sum(1 for r in rs if r.get("event_not_triggered")),
            "user_response_from_interrupt_p50_ms": _percentile(resp, 50),
            "user_response_from_interrupt_p95_ms": _percentile(resp, 95),
            "stale_discard_rate_mean": round(mean(stale), 4) if stale else None,
            "wasted_tokens_after_event_mean": round(mean([r.get("wasted_tokens_after_event") or 0 for r in rs]), 2) if n else None,
            "gap_within_150_600_rate": round(mean(gap), 4) if gap else None,
            "repetition_flag_rate": round(rep / n, 4) if n else None,
            "screen_grounded_rate": round(ground / n, 4) if n else None,
            "user_reply_heuristic_rate": round(sum(1 for v in urep if v) / len(urep), 4) if urep else None,
            "thinking_leak_rate": round((n - len(usable_rows)) / n, 4) if n else None,
        }
    return out


def evaluate_e2(rows: list[dict[str, Any]], prereg: dict[str, Any],
                provisional: bool = False, research_evidence: bool = True) -> dict[str, Any]:
    cfg = prereg["e2"]
    methods = summarize_e2_methods(rows)
    rows_per_method = int(cfg["rows_per_method"])
    event_methods = set(cfg["event_methods"])
    complete_all = all(methods.get(m, {}).get("n", 0) >= rows_per_method for m in cfg["methods"])
    method_evals = {}
    order_pref = {m: i for i, m in enumerate(METHOD_PREFERENCE)}
    eligible = []
    for method in cfg["methods"]:
        stats = methods.get(method)
        if not stats or stats["n"] < rows_per_method:
            method_evals[method] = {"eligible": False, "reason": "incomplete_rows", "stats": stats}
            continue
        gates = []
        for g in cfg["gates"]:
            if g.get("scope") == "event_method" and method not in event_methods:
                continue
            actual = stats.get(g["metric"])
            gates.append({"metric": g["metric"], "op": g["op"], "threshold": g["threshold"],
                          "actual": actual, "passed": _compare(actual, g["op"], g["threshold"]),
                          "group": g.get("group")})
        ok = all(g["passed"] for g in gates)
        # Frozen prereg e2.winner_selection: non-event methods may be eligible
        # (ranked with non-event interrupt=inf); event methods must pass the
        # interrupt gates, which also requires actual interrupt samples.
        has_interrupt = stats.get("interrupt_samples", 0) > 0
        eligible_winner = bool(ok and (method not in event_methods or has_interrupt))
        if method in event_methods and not has_interrupt:
            reason = "event_method_missing_interrupt_samples"
        elif not ok:
            reason = "gates_failed"
        else:
            reason = "eligible"
        method_evals[method] = {
            "eligible": eligible_winner, "reason": reason,
            "pass_gates_excluding_has_interrupt": ok,
            "has_interrupt_samples": has_interrupt, "gates": gates, "stats": stats,
        }
        if eligible_winner:
            eligible.append((method, stats))
    def rank_key(item):
        method, s = item
        irq = s["interrupt_processing_p95_ms"] if s["interrupt_processing_p95_ms"] is not None else 1e9
        resp = s["user_response_from_interrupt_p50_ms"] if s["user_response_from_interrupt_p50_ms"] is not None else 1e9
        fullp = s["full_generation_p95_ms"] if s["full_generation_p95_ms"] is not None else 1e9
        calls = s["calls_mean"] if s["calls_mean"] is not None else 1e9
        toks = s["tokens_total_mean"] if s["tokens_total_mean"] is not None else 1e9
        return (-(s["method_success_rate"] or 0), irq, resp, fullp, calls, toks, order_pref.get(method, 99))
    winner = min(eligible, key=rank_key)[0] if eligible else None
    if complete_all and winner:
        verdict = "PASS_PROVISIONAL" if provisional else "PASS"
    elif not complete_all:
        verdict = "INCOMPLETE"
    else:
        verdict = "FAIL"
    return {
        "stage": "e2",
        "verdict": verdict,
        "provisional": bool(provisional),
        "complete_all_methods": complete_all,
        "completed_requests": len(rows),
        "expected_requests": int(cfg["expected_requests"]),
        "by_method": methods,
        "method_evals": method_evals,
        "winner_method": winner,
        "eligible_methods": [m for m, _ in eligible],
        "event_methods": sorted(event_methods),
        "research_evidence": bool(research_evidence),
    }


# ---------------------------------------------------------------------------
# Blind human review
# ---------------------------------------------------------------------------
def _stable_shuffle(items: list[dict[str, Any]], salt: str, key_fields: tuple[str, ...]) -> list[dict[str, Any]]:
    def key(it):
        raw = "||".join(str(it.get(f, "")) for f in key_fields) + "||" + salt
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return sorted(items, key=key)


def build_blind_review(rows: list[dict[str, Any]], prereg: dict[str, Any],
                       include_fields: tuple[str, ...] = ("scenario_id", "screen", "history", "user_question")) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (blind_packet, key_mapping). Blind packet contains no model/format/cap/mode/seed/quality."""
    items = []
    key = {}
    for r in rows:
        if r.get("phase") == "smoke":
            continue
        if not r.get("events") and not r.get("raw"):
            continue
        utterances = []
        for e in r.get("events") or []:
            if isinstance(e, dict) and e.get("text"):
                utterances.append({"speaker": e.get("speaker"), "text": e.get("text")})
        if not utterances:
            utterances = [{"speaker": "?", "text": str(r.get("raw") or "")}]
        item = {
            "source_key": str(r.get("request_key") or r.get("blind_key") or len(items)),
            "scenario_id": r.get("scenario_id"),
            "screen": r.get("screen") or r.get("scenario_screen"),
            "history": r.get("history"),
            "user_question": r.get("user_question"),
            "utterances": utterances,
        }
        items.append(item)
    shuffled = _stable_shuffle(items, "g18-review-20261222", ("source_key", "scenario_id"))
    blind_items = []
    for i, it in enumerate(shuffled, start=1):
        blind_id = f"R{i:03d}"
        key[blind_id] = {"source_key": it["source_key"], "scenario_id": it["scenario_id"]}
        blind_items.append({
            "blind_id": blind_id,
            "scenario_id": it["scenario_id"],
            "screen": it["screen"],
            "history": it["history"],
            "user_question": it["user_question"],
            "utterances": it["utterances"],
        })
    packet = {
        "schema": "g18_blind_review_v1",
        "goal_id": "G18",
        "instructions": "各項目を1-5で採点。naturalness/interest/screen_fit、user_questionがあればuser_answer_correct(true/false)、major_issue(true/false)。コメント任意。",
        "rubric": prereg["human_review"]["rubric"],
        "items": blind_items,
    }
    return packet, {"schema": "g18_blind_review_key_v1", "key": key}


def evaluate_review(review_packet: dict[str, Any], ratings_doc: dict[str, Any],
                    prereg: dict[str, Any]) -> dict[str, Any]:
    cfg = prereg["human_review"]
    items = review_packet.get("items", [])
    item_ids = {str(it["blind_id"]) for it in items}
    item_has_question = {str(it["blind_id"]): bool(it.get("user_question")) for it in items}
    reviewers = {str(r.get("reviewer_id")): r for r in ratings_doc.get("reviewers", []) if isinstance(r, dict)}
    ratings = ratings_doc.get("ratings", [])
    forbidden = {str(x).lower() for x in cfg["reviewer_requirements"]["forbidden_reviewer_ids"]}
    valid_reviewers = {}
    for rid, r in reviewers.items():
        independent = bool(r.get("independent")) and not bool(r.get("conflict_of_interest"))
        if rid.lower() in forbidden or rid.lower().strip() in ("", "none", "unknown"):
            independent = False
        valid_reviewers[rid] = independent
    rated_by_item: dict[str, list[dict[str, Any]]] = {}
    invalid_ratings = []
    for rt in ratings:
        if not isinstance(rt, dict):
            invalid_ratings.append({"reason": "not_object"})
            continue
        bid = str(rt.get("blind_id"))
        rid = str(rt.get("reviewer_id"))
        if bid not in item_ids:
            invalid_ratings.append({"blind_id": bid, "reason": "unknown_blind_id"})
            continue
        if rid not in valid_reviewers or not valid_reviewers[rid]:
            invalid_ratings.append({"blind_id": bid, "reviewer_id": rid, "reason": "reviewer_not_independent_or_unknown"})
            continue
        vals = {}
        bad = False
        for fld in ("naturalness", "interest", "screen_fit"):
            v = rt.get(fld)
            if not isinstance(v, (int, float)) or not (1 <= v <= 5):
                bad = True
            else:
                vals[fld] = float(v)
        if "major_issue" not in rt or not isinstance(rt["major_issue"], bool):
            bad = True
        else:
            vals["major_issue"] = rt["major_issue"]
        has_q = item_has_question.get(bid, False)
        if rt.get("user_answer_correct") is None:
            if has_q:
                bad = True
            vals["user_answer_correct"] = None
        elif isinstance(rt["user_answer_correct"], bool):
            vals["user_answer_correct"] = rt["user_answer_correct"]
        else:
            bad = True
        if bad:
            invalid_ratings.append({"blind_id": bid, "reviewer_id": rid, "reason": "invalid_rating_values"})
            continue
        vals["reviewer_id"] = rid
        rated_by_item.setdefault(bid, []).append(vals)
    rated_ids = set(rated_by_item)
    missing = sorted(item_ids - rated_ids)
    coverage = round(len(rated_ids) / max(1, len(item_ids)), 4) if item_ids else 0.0
    # aggregate per item (mean across reviewers) then overall mean
    item_means = []
    for bid in sorted(rated_ids):
        rs = rated_by_item[bid]
        item_means.append({
            "blind_id": bid,
            "naturalness": mean([r["naturalness"] for r in rs]),
            "interest": mean([r["interest"] for r in rs]),
            "screen_fit": mean([r["screen_fit"] for r in rs]),
            "major_issue": any(r["major_issue"] for r in rs),
            "user_answer_correct": [r["user_answer_correct"] for r in rs if r["user_answer_correct"] is not None],
        })
    n_items = len(item_means)
    def avg(field):
        vals = [it[field] for it in item_means]
        return round(mean(vals), 3) if vals else None
    ua = [v for it in item_means for v in it["user_answer_correct"]]
    metrics = {
        "items_total": len(item_ids),
        "items_rated": len(rated_ids),
        "coverage": coverage,
        "ratings_valid": len(ratings) - len(invalid_ratings),
        "invalid_ratings": len(invalid_ratings),
        "valid_independent_reviewers": [k for k, v in valid_reviewers.items() if v],
        "naturalness_mean": avg("naturalness"),
        "interest_mean": avg("interest"),
        "screen_fit_mean": avg("screen_fit"),
        "major_issue_rate": round(sum(1 for it in item_means if it["major_issue"]) / n_items, 4) if n_items else None,
        "user_answer_correct_rate": round(sum(1 for v in ua if v) / len(ua), 4) if ua else None,
        "user_answer_items": len(ua),
        "double_rated_items": sum(1 for rs in rated_by_item.values() if len(rs) >= 2),
        "double_rated_fraction": round(sum(1 for rs in rated_by_item.values() if len(rs) >= 2) / max(1, len(rated_ids)), 4) if rated_ids else 0.0,
    }
    # exact agreement on naturalness among double-rated items
    agree = []
    for bid, rs in rated_by_item.items():
        if len(rs) >= 2:
            vals = [r["naturalness"] for r in rs]
            agree.append(max(vals) - min(vals) <= 1)
    metrics["double_rated_within_1_agreement"] = round(sum(1 for x in agree if x) / len(agree), 4) if agree else None
    gates = evaluate_gates(metrics, cfg["gates"])
    gates.append({"metric": "coverage", "op": ">=", "threshold": 0.90, "actual": coverage, "passed": coverage >= 0.90, "group": "completeness"})
    gates.append({"metric": "independent_reviewer_present", "op": "==", "threshold": True,
                  "actual": bool(metrics["valid_independent_reviewers"]), "passed": bool(metrics["valid_independent_reviewers"]), "group": "validity"})
    gates.append({"metric": "valid_rating_vs_invalid", "op": "==", "threshold": 0,
                  "actual": len(invalid_ratings), "passed": len(invalid_ratings) == 0, "group": "validity"})
    all_ok = all(g["passed"] for g in gates)
    if not item_ids:
        verdict = "NO_SAMPLE"
    elif all_ok:
        verdict = "PASS"
    elif coverage < 0.90 or not metrics["valid_independent_reviewers"]:
        verdict = "PENDING"
    else:
        verdict = "FAIL"
    return {
        "stage": "human_review",
        "verdict": verdict,
        "metrics": metrics,
        "gates": gates,
        "all_gates_pass": all_ok,
        "missing_ids": missing[:50],
    }


def e2_has_event_interrupt_evidence(e2_eval: dict[str, Any] | None) -> bool:
    """True only when an E2 event method (E/F/G) actually demonstrated the
    G18 interrupt target with a valid sample and passed all method gates.

    Frozen preregistration verdict_rule allows a non-event method (A-D) to win
    E2 when every event method fails its interrupt gates. That is a valid E2
    winner report, but it is NOT G18 interrupt evidence: a non-event winner
    must not by itself satisfy the achievement criteria. This guard is applied
    only to the final achievement claim; it does not change E2 PASS/FAIL.
    """
    if not isinstance(e2_eval, dict):
        return False
    event_methods = e2_eval.get("event_methods") or ["E", "F", "G"]
    method_evals = e2_eval.get("method_evals") or {}
    by_method = e2_eval.get("by_method") or {}
    for method in event_methods:
        ev = method_evals.get(method)
        if not isinstance(ev, dict) or not bool(ev.get("eligible")):
            continue
        stats = ev.get("stats") if isinstance(ev.get("stats"), dict) else None
        if stats is None:
            stats = by_method.get(method) or {}
        samples = stats.get("interrupt_samples")
        p95 = stats.get("interrupt_processing_p95_ms")
        max_ms = stats.get("interrupt_processing_max_ms")
        success = stats.get("method_success_rate")
        if not isinstance(samples, (int, float)) or samples <= 0:
            continue
        if not isinstance(p95, (int, float)) or p95 > 100.0:
            continue
        if not isinstance(max_ms, (int, float)) or max_ms > 250.0:
            continue
        if not isinstance(success, (int, float)) or success < 0.9:
            continue
        return True
    return False


def final_achieved(screen_eval: dict[str, Any] | None, expand_eval: dict[str, Any] | None,
                   e2_eval: dict[str, Any] | None, review_eval: dict[str, Any] | None,
                   research_evidence: bool) -> dict[str, Any]:
    reasons = []
    if not research_evidence:
        reasons.append("not_real_owned_gpu_research_evidence")
    base_ok = bool(
        (screen_eval and screen_eval.get("verdict") == "PASS")
        or (expand_eval and expand_eval.get("verdict") == "PASS" and (expand_eval.get("best_config") or {}).get("pass_all_gates"))
    )
    if not base_ok:
        reasons.append("no_speed_and_quality_passing_screen_or_expand_config")
    e2_ok = bool(e2_eval and e2_eval.get("verdict") == "PASS")
    if not e2_ok:
        reasons.append("e2_not_pass_on_winning_config")
    interrupt_ok = e2_has_event_interrupt_evidence(e2_eval)
    if not interrupt_ok:
        reasons.append("e2_interrupt_evidence_not_demonstrated")
    review_ok = bool(review_eval and review_eval.get("verdict") == "PASS")
    if not review_ok:
        reasons.append("human_blind_review_not_pass")
    return {
        "achieved": len(reasons) == 0,
        "achieved_claim": len(reasons) == 0,
        "reasons": reasons,
        "base_speed_quality_pass": base_ok,
        "e2_pass": e2_ok,
        "interrupt_evidence_ok": interrupt_ok,
        "human_review_pass": review_ok,
        "research_evidence": bool(research_evidence),
    }


if __name__ == "__main__":
    pr = load_prereg()
    print(json.dumps({
        "screen_primary_requests": len(build_screen_plan(pr, pr["models"]["primary"]["id"])),
        "expand_requests": len(build_expand_plan(pr, pr["models"]["primary"]["id"])),
        "e2_requests": len(build_e2_plan(pr, pr["models"]["primary"]["id"], "ndjson")),
    }, indent=2))

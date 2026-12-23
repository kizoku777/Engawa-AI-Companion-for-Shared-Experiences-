#!/usr/bin/env python3
"""Stage A7.2 G19-ALT-002/003 minimal-protocol pilot evaluator (CPU-only).

Evaluates P0 plain-line / P1 labeled-line pilot rows and frozen FMT_pipe /
FMT_json_full comparison rows on the same scenes. Reports all-attempt and
strict-conditional denominators side by side. All proxy metrics are
deterministic heuristics, not human ratings. Wall time is T3/OpenCode CLI wall
(includes harness overhead), NOT direct API latency/TTFT. No network/API/GPU.
"""
from __future__ import annotations
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESEARCH = ROOT.parent
A7 = RESEARCH / "stage_a7"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(A7 / "scripts"))
import a72_core as C  # noqa: E402
import prompts_a72 as P  # noqa: E402
import analyze_banter_single_a72 as B  # noqa: E402
import contract_eval_a7_2 as CE  # noqa: E402
import evaluate_a7 as E7  # noqa: E402

PROTOCOL_METHODS = ["P0_plain_lines", "P1_labeled_lines"]
COMPARISON_METHODS = ["P0_plain_lines", "P1_labeled_lines", "FMT_pipe", "FMT_json_full"]


def load_scenarios(path):
    return {r["id"]: r for r in C.load_jsonl(path)}


def load_rows(path):
    """Latest-wins unique (scenario_id, method) rows plus duplicate count."""
    latest = {}
    raw_n = 0
    for r in C.load_jsonl(path):
        raw_n += 1
        sid, m = r.get("scenario_id"), r.get("method")
        if sid and m:
            latest[(sid, m)] = r
    return latest, raw_n


def parse_for_method(raw, mode, method):
    fmt = P.FORMAT_PARSE.get(method, "json_full")
    return P.parse_output((raw or "").strip(), mode, fmt)


def classify_outcome(row, parsed):
    raw = str(row.get("assistant_text") or "")
    stripped = raw.strip()
    if row.get("timed_out"):
        return "timeout", ("timeout_empty" if not stripped else "timeout_nonempty")
    if bool(parsed.get("strict_parse")) and not row.get("timed_out"):
        return "strict_success", "strict_success"
    if not stripped:
        return "empty_output", "empty_output"
    if CE.SYSTEM_PROMPT_PATTERN.search(raw):
        return "contamination/meta_leak", "system_prompt_leak"
    if "DSML" in raw:
        return "contamination/meta_leak", "tool_dsml_leak"
    if CE.META_OR_DEV_PATTERN.search(raw):
        return "contamination/meta_leak", "meta_or_dev_prose"
    return "parse_failure", "parse_failure_or_protocol_violation"


def _canonical_row(row, parsed, strict):
    lines = parsed.get("lines", []) if strict else []
    # Feed parsed lines through the canonical A7 JSON path so refined/base
    # evaluators run on exactly the client-assigned / label-parsed utterances.
    canon_text = json.dumps({"lines": lines}, ensure_ascii=False) if strict else ""
    cr = dict(row)
    cr["assistant_text"] = canon_text
    cr["parsed_lines"] = lines
    cr["strict_parse"] = bool(strict)
    cr["parse_error"] = parsed.get("error")
    return cr, lines


def simulate_incremental(raw, method, mode):
    """Line-streaming simulation: emit only complete newline-delimited units.

    Returns dict(lines_emitted, matches_strict_parse, emitted_before_end,
    partial_tail_flushed_at_end). No wall-time claim (pure CPU parser replay).
    """
    fmt = P.FORMAT_PARSE.get(method, "json_full")
    if fmt not in ("proto_plain", "proto_labeled", "pipe", "ndjson"):
        return {"line_streamable": False, "simulated": False, "matches": False,
                "lines_emitted": 0, "emitted_before_end": 0, "partial_tail_flushed": False}
    text = str(raw or "")
    # simulate char-by-char accumulation, emitting complete lines on newline
    emitted_units = 0
    buf = []
    for ch in text:
        if ch == "\n":
            ln = "".join(buf).strip()
            buf = []
            if ln:
                emitted_units += 1
        else:
            buf.append(ch)
    final_flush = False
    tail = "".join(buf).strip()
    if tail:
        emitted_units += 1
        final_flush = True
    parsed = parse_for_method(text, mode, method)
    strict = bool(parsed.get("strict_parse"))
    got_texts = [x["text"] for x in parsed.get("lines", [])] if strict else []
    matches = bool(strict and emitted_units == len(got_texts))
    return {
        "line_streamable": True, "simulated": True, "matches": matches,
        "lines_emitted": emitted_units,
        "emitted_before_end": max(0, emitted_units - (1 if final_flush and emitted_units else 0)),
        "partial_tail_flushed": final_flush,
    }


def evaluate_row(row, sc, split=None):
    method = row.get("method") or ""
    raw = str(row.get("assistant_text") or "")
    parsed = parse_for_method(raw, sc["mode"], method)
    strict = bool(parsed.get("strict_parse")) and not bool(row.get("timed_out"))
    outcome, sub = classify_outcome(row, parsed)
    if outcome == "strict_success" and not strict:
        outcome, sub = "other", "inconsistent"
    canon_row, lines = _canonical_row(row, parsed, strict)
    base = E7.eval_row(canon_row, sc)
    refined = C.refined_quality(canon_row, sc)
    banter = B.line_metrics(canon_row, sc)
    user_text = sc.get("user_utterance")
    user_eval = C.assess_user_response(lines, user_text) if user_text else None
    toks = row.get("tokens") or {}
    inc = simulate_incremental(raw, method, sc["mode"])
    return {
        "scenario_id": row.get("scenario_id"), "method": method, "method_name": row.get("method_name", method),
        "split": split, "mode": sc["mode"], "genre": sc["genre"], "user_present": bool(user_text),
        "timed_out": bool(row.get("timed_out")), "strict_parse": strict,
        "attempt_outcome": outcome, "attempt_suboutcome": sub,
        "parse_error": parsed.get("error") or row.get("parse_error"),
        "speaker_assignment": parsed.get("speaker_assignment"),
        "line_count": len(lines), "lines": lines,
        "texts": [x["text"] for x in lines], "speakers": [x["speaker"] for x in lines],
        "raw_text": raw[:2000], "raw_chars": len(raw),
        "tokens_input": int(toks.get("input") or 0), "tokens_output": int(toks.get("output") or 0),
        "tokens_reasoning": int(toks.get("reasoning") or 0),
        "tokens_total": int(toks.get("total_accounted") or (int(toks.get("input") or 0) + int(toks.get("output") or 0) + int(toks.get("reasoning") or 0))),
        "tokens_cache_read": int(toks.get("cache_read") or 0), "tokens_cache_write": int(toks.get("cache_write") or 0),
        "wall_ms": row.get("wall_ms"), "tool_calls": row.get("tool_calls"),
        "base_screen_grounded": bool(base.get("screen_grounded")),
        "base_user_reply": base.get("user_reply"),
        "base_duo_both_speakers": base.get("duo_both_speakers"),
        "base_repeat_flag": bool(base.get("repeat_flag")),
        "base_rule_score_100": base.get("rule_score_100"),
        "refined_screen_grounded": bool(refined.get("screen_hit_refined")),
        "refined_meta_leak": bool(refined.get("meta_leak")),
        "refined_repeat_flag": bool(refined.get("repeat_flag")),
        "refined_all_sentence_end": bool(refined.get("all_sentence_end_natural")),
        "user_reply_refined": bool(user_eval.get("responded")) if user_eval else None,
        "user_type": user_eval.get("user_type") if user_eval else None,
        "banter_proxy_100": banter.get("banter_chemistry_proxy_100") if sc["mode"] == "duo" else None,
        "single_proxy_100": banter.get("single_companion_proxy_100") if sc["mode"] == "single" else None,
        "incremental_compatible": bool(strict and inc.get("matches")),
        "incremental": inc,
    }


def pct(vals, p):
    vals = sorted(float(v) for v in vals if isinstance(v, (int, float)))
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * (p / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(vals) - 1)
    return round(vals[lo] + (vals[hi] - vals[lo]) * (k - lo), 2)


def _mean(vals):
    vals = [v for v in vals if isinstance(v, (int, float))]
    return round(statistics.mean(vals), 3) if vals else None


def aggregate(evals):
    n = len(evals)
    if not n:
        return {"n_all_attempts": 0}
    strict = [e for e in evals if e["strict_parse"]]
    ns = len(strict)
    outcomes = Counter(e["attempt_outcome"] for e in evals)
    subs = Counter(e["attempt_suboutcome"] for e in evals)
    all_outcomes = ["strict_success", "parse_failure", "timeout", "empty_output", "contamination/meta_leak", "hit_cap", "other"]
    valid_lines_all = sum(e["line_count"] for e in strict)
    valid_lines_strict = sum(e["line_count"] for e in strict)
    out_tokens_all = sum(e["tokens_output"] for e in evals)
    out_tokens_strict = sum(e["tokens_output"] for e in strict)
    tot_tokens_all = sum(e["tokens_total"] for e in evals)
    tot_tokens_strict = sum(e["tokens_total"] for e in strict)
    user_all = [e for e in evals if e["user_present"]]
    user_strict = [e for e in strict if e["user_present"]]
    duo_strict = [e for e in strict if e["mode"] == "duo"]
    single_strict = [e for e in strict if e["mode"] == "single"]
    maybe_score = lambda e, k: e.get(k) if isinstance(e.get(k), (int, float)) else 0.0

    def rate(rows, key):
        return round(sum(1 for e in rows if e.get(key)) / len(rows), 4) if rows else None

    walls_all = [e["wall_ms"] for e in evals if isinstance(e.get("wall_ms"), (int, float))]
    walls_strict = [e["wall_ms"] for e in strict if isinstance(e.get("wall_ms"), (int, float))]
    return {
        "n_all_attempts": n,
        "strict_n": ns,
        "strict_conditional_denominator_note": "strict-conditional metrics use strict_success rows only (n=strict_n); all-attempt metrics use all rows with failures scored 0/false.",
        "contract_strict_success_all_attempts": {"count": ns, "rate": round(ns / n, 4)},
        "contract_strict_success_given_strict": 1.0 if ns else None,
        "attempt_outcome_counts": {k: outcomes.get(k, 0) for k in all_outcomes},
        "attempt_outcome_rates_all_attempts": {k: round(outcomes.get(k, 0) / n, 4) for k in all_outcomes},
        "attempt_suboutcome_counts": dict(subs),
        "empty_output_rate_all_attempts": round(outcomes.get("empty_output", 0) / n, 4),
        "empty_output_rate_given_strict": 0.0 if ns else None,
        "timeout_rate_all_attempts": round(outcomes.get("timeout", 0) / n, 4),
        "timeout_rate_given_strict": 0.0 if ns else None,
        "meta_leak_rate_all_attempts": round(outcomes.get("contamination/meta_leak", 0) / n, 4),
        "meta_leak_rate_given_strict": rate(strict, "refined_meta_leak"),
        "empty_timeout_leak_rate_all_attempts": round(
            (outcomes.get("empty_output", 0) + outcomes.get("timeout", 0) + outcomes.get("contamination/meta_leak", 0)) / n, 4
        ),
        "output_tokens_per_valid_line": {
            "all_attempt_tokens_over_strict_valid_lines": round(out_tokens_all / valid_lines_all, 2) if valid_lines_all else None,
            "strict_rows_tokens_over_strict_valid_lines": round(out_tokens_strict / valid_lines_strict, 2) if valid_lines_strict else None,
        },
        "total_accounted_tokens_per_valid_line": {
            "all_attempt_tokens_over_strict_valid_lines": round(tot_tokens_all / valid_lines_all, 2) if valid_lines_all else None,
            "strict_rows_tokens_over_strict_valid_lines": round(tot_tokens_strict / valid_lines_strict, 2) if valid_lines_strict else None,
        },
        "output_tokens_mean_all_attempts": _mean([e["tokens_output"] for e in evals]),
        "output_tokens_mean_given_strict": _mean([e["tokens_output"] for e in strict]),
        "total_tokens_sum": tot_tokens_all,
        "tokens_breakdown_sum": {
            "input": sum(e["tokens_input"] for e in evals), "output": sum(e["tokens_output"] for e in evals),
            "reasoning": sum(e["tokens_reasoning"] for e in evals), "cache_read": sum(e["tokens_cache_read"] for e in evals),
            "cache_write": sum(e["tokens_cache_write"] for e in evals),
        },
        "user_reply_proxy": {
            "all_attempts": rate(user_all, "user_reply_refined"),
            "strict_conditional": rate(user_strict, "user_reply_refined"),
            "legacy_all_attempts": rate(user_all, "base_user_reply"),
            "legacy_strict_conditional": rate(user_strict, "base_user_reply"),
            "rows_with_user_all": len(user_all), "rows_with_user_strict": len(user_strict),
        },
        "screen_grounding_proxy": {
            "refined_all_attempts": rate(evals, "refined_screen_grounded"),
            "refined_strict_conditional": rate(strict, "refined_screen_grounded"),
            "legacy_all_attempts": rate(evals, "base_screen_grounded"),
            "legacy_strict_conditional": rate(strict, "base_screen_grounded"),
        },
        "banter_proxy_100_duo": {
            "all_attempts_failures_zero": _mean([maybe_score(e, "banter_proxy_100") for e in evals if e["mode"] == "duo"]),
            "strict_conditional": _mean([e["banter_proxy_100"] for e in duo_strict if isinstance(e.get("banter_proxy_100"), (int, float))]),
            "n_all": sum(1 for e in evals if e["mode"] == "duo"), "n_strict": len(duo_strict),
        },
        "single_proxy_100": {
            "all_attempts_failures_zero": _mean([maybe_score(e, "single_proxy_100") for e in evals if e["mode"] == "single"]),
            "strict_conditional": _mean([e["single_proxy_100"] for e in single_strict if isinstance(e.get("single_proxy_100"), (int, float))]),
            "n_all": sum(1 for e in evals if e["mode"] == "single"), "n_strict": len(single_strict),
        },
        "duo_both_speakers_proxy": {
            "all_attempts": rate([e for e in evals if e["mode"] == "duo"], "base_duo_both_speakers"),
            "strict_conditional": rate(duo_strict, "base_duo_both_speakers"),
        },
        "rule_score_100": {
            "all_attempts_failures_zero": _mean([maybe_score(e, "base_rule_score_100") for e in evals]),
            "strict_conditional": _mean([e["base_rule_score_100"] for e in strict]),
        },
        "repetition_flag": {
            "refined_all_attempts": rate(evals, "refined_repeat_flag"),
            "refined_strict_conditional": rate(strict, "refined_repeat_flag"),
        },
        "sentence_end_natural": {
            "all_attempts": rate(evals, "refined_all_sentence_end"),
            "strict_conditional": rate(strict, "refined_all_sentence_end"),
        },
        "incremental_display_compatibility": {
            "line_streamable_protocol": "line_delimited" if all(e["method"] in PROTOCOL_METHODS for e in evals) else "mixed_see_per_method",
            "compatible_rate_all_attempts": rate(evals, "incremental_compatible"),
            "compatible_rate_given_strict": rate(strict, "incremental_compatible"),
            "lines_emitted_before_end_mean_given_strict": _mean([e["incremental"].get("emitted_before_end") for e in strict]),
            "note": "CPU parser replay of complete newline-delimited units; not direct-API streaming latency.",
        },
        "wall_ms_T3_OpenCode_CLI_NOT_direct_API": {
            "all_attempts_p50": pct(walls_all, 50), "all_attempts_p95": pct(walls_all, 95),
            "strict_conditional_p50": pct(walls_strict, 50), "strict_conditional_p95": pct(walls_strict, 95),
            "n_wall_all": len(walls_all), "n_wall_strict": len(walls_strict),
            "label": "T3/OpenCode CLI wall includes agent/server/harness overhead; NOT direct DeepSeek API latency or TTFT",
        },
    }

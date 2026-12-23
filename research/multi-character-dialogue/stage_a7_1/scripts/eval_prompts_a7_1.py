#!/usr/bin/env python3
"""Stage A7.1 prompt-method evaluation (A-L baseline + M-R full, optional pilot).

Deterministic rule evaluation over isolated OpenCode Go DeepSeek generations.
NOT human evaluation, NOT Antigravity independent evaluation, NOT direct API
latency or billing. Token usage is OpenCode Go step_finish accountancy.
"""
from __future__ import annotations
import argparse
import csv
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent
sys.path.insert(0, str(ROOT / "stage_a7" / "scripts"))
import evaluate_a7 as EV  # noqa: E402

# Official DeepSeek API price page (2026-12-23 JST snapshot recorded in stage_a7/API_OPTIMIZATION_REPORT.md).
# Off-peak: cache-hit input $0.003/M, cache-miss input $0.15/M, output $0.6/M
# Peak:     cache-hit input $0.006/M, cache-miss input $0.30/M, output $1.2/M
PRICE = {
    "offpeak": {"hit": 0.003, "miss": 0.15, "out": 0.6},
    "peak": {"hit": 0.006, "miss": 0.30, "out": 1.2},
}
RNG_SEED = 20261223


def pctile(vals, p):
    vals = sorted(float(v) for v in vals if isinstance(v, (int, float)))
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * (p / 100.0)
    lo = int(k); hi = min(lo + 1, len(vals) - 1)
    return round(vals[lo] + (vals[hi] - vals[lo]) * (k - lo), 2)


def pctile_raw(vals, p):
    vals = sorted(float(v) for v in vals if isinstance(v, (int, float)))
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * (p / 100.0)
    lo = int(k); hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


def load_jsonl(path: Path):
    out = []
    if not path.exists():
        return out
    for line in path.open(encoding="utf-8"):
        if line.strip():
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def load_latest(paths):
    latest, dups, attempt_rows = {}, 0, 0
    for p in paths:
        for r in load_jsonl(Path(p)):
            attempt_rows += 1
            k = (r.get("scenario_id"), r.get("method"))
            if k in latest:
                dups += 1
            latest[k] = r
    return latest, dups, attempt_rows


def eval_row(e, r, sc):
    lines = e.get("parsed_lines") or []
    texts = [str(x.get("text", "")).strip() for x in lines]
    tok = r.get("tokens") or {}
    inp = int(tok.get("input") or 0)
    out = int(tok.get("output") or 0)
    rea = int(tok.get("reasoning") or 0)
    crev = int(tok.get("cache_read") or 0)
    cwrite = int(tok.get("cache_write") or 0)
    total = int(tok.get("total_accounted") or (inp + out + rea))
    strict = bool(e.get("strict_parse"))
    e2 = dict(e)
    e2.update({
        "scenario_id": sc["id"], "method": r.get("method"), "method_name": r.get("method_name") or r.get("method"),
        "mode": sc["mode"], "genre": sc["genre"], "setting": sc.get("setting", ""),
        "model": r.get("model_requested"), "prompt_chars": r.get("prompt_chars"),
        "prompt_sha256": r.get("prompt_sha256"),
        "session_ids": r.get("session_ids"), "tool_calls": r.get("tool_calls"),
        "returncode": r.get("returncode"), "events_count": r.get("events_count"),
        "tokens": {"input": inp, "output": out, "reasoning": rea, "cache_read": crev,
                   "cache_write": cwrite, "total_accounted": total},
        "valid_lines_strict": len(lines) if strict else 0,
        "chars_total": sum(len(t) for t in texts),
        "first_line_chars": len(texts[0]) if texts else 0,
    })
    # Estimated direct-API cost under explicit assumptions (not actual billing; paid API 0/$0).
    e2["est_cost_low_usd"] = {
        "offpeak": round((inp * PRICE["offpeak"]["miss"] + out * PRICE["offpeak"]["out"]) / 1e6, 8),
        "peak": round((inp * PRICE["peak"]["miss"] + out * PRICE["peak"]["out"]) / 1e6, 8),
    }
    e2["est_cost_conservative_usd"] = {
        "offpeak": round((inp * PRICE["offpeak"]["miss"] + (out + rea) * PRICE["offpeak"]["out"]) / 1e6, 8),
        "peak": round((inp * PRICE["peak"]["miss"] + (out + rea) * PRICE["peak"]["out"]) / 1e6, 8),
    }
    return e2


def agg(rows):
    n = len(rows)
    if not n:
        return {"n": 0}
    strict_rows = [r for r in rows if r.get("strict_parse")]
    def rate(k):
        vals = [r.get(k) for r in rows if r.get(k) is not None]
        return round(sum(1 for v in vals if v) / len(vals), 4) if vals else None
    def smean(key, src=rows):
        vals = [r for r in src if isinstance(r.get(key), (int, float))]
        return round(statistics.mean(vals), 2) if vals else None
    walls = [r["wall_ms"] for r in rows if isinstance(r.get("wall_ms"), (int, float))]
    inp = [r["tokens"]["input"] for r in rows]
    out = [r["tokens"]["output"] for r in rows]
    rea = [r["tokens"]["reasoning"] for r in rows]
    cr = [r["tokens"]["cache_read"] for r in rows]
    tot = [r["tokens"]["total_accounted"] for r in rows]
    valid_lines = sum(int(r.get("valid_lines_strict") or 0) for r in rows)
    calls = n
    cost_off = sum(r["est_cost_conservative_usd"]["offpeak"] for r in rows)
    cost_pe = sum(r["est_cost_conservative_usd"]["peak"] for r in rows)
    cost_lo_off = sum(r["est_cost_low_usd"]["offpeak"] for r in rows)
    duo_rows = [r for r in rows if r.get("duo_both_speakers") is not None]
    user_rows = [r for r in rows if r.get("user_present")]
    empty_out = [r for r in rows if r.get("parse_error") == "empty_output" and not r.get("strict_parse")]
    non_empty_out = [r for r in rows if not (r.get("parse_error") == "empty_output" and not r.get("strict_parse"))]
    strict_non_empty = [r for r in non_empty_out if r.get("strict_parse")]
    return {
        "n": n,
        "strict_parse_rate": rate("strict_parse"),
        "empty_output_error_rate": round(len(empty_out) / n, 4) if n else None,
        "strict_parse_rate_excluding_empty_output": round(len(strict_non_empty) / len(non_empty_out), 4) if non_empty_out else None,
        "timeout_rate": rate("timeout"),
        "empty_silence_rate": rate("empty_silence"),
        "mean_lines": round(statistics.mean([r.get("line_count") or 0 for r in rows]), 2),
        "mean_lines_strict": round(statistics.mean([r.get("line_count") or 0 for r in strict_rows]), 2) if strict_rows else 0,
        "valid_lines_total": valid_lines,
        "calls_per_100_valid_lines": round(100.0 * calls / valid_lines, 2) if valid_lines else None,
        "mean_chars": round(statistics.mean([r.get("chars_total") or 0 for r in rows]), 1),
        "all_sentence_end_rate": rate("all_sentence_end"),
        "meta_leak_rate": rate("meta_leak"),
        "repeat_flag_rate": rate("repeat_flag"),
        "screen_grounded_rate": rate("screen_grounded"),
        "screen_grounded_rate_strict": round(sum(1 for r in strict_rows if r.get("screen_grounded")) / len(strict_rows), 4) if strict_rows else None,
        "duo_both_speakers_rate": round(sum(1 for r in duo_rows if r.get("duo_both_speakers")) / len(duo_rows), 4) if duo_rows else None,
        "user_reply_rate": round(sum(1 for r in user_rows if r.get("user_reply")) / len(user_rows), 4) if user_rows else None,
        "user_echo_rate": round(sum(1 for r in user_rows if r.get("user_echo")) / len(user_rows), 4) if user_rows else None,
        "memory_used_rate": rate("memory_used"),
        "mean_rule_score_100": round(statistics.mean([r.get("rule_score_100") or 0 for r in rows]), 2),
        "mean_rule_score_strict": round(statistics.mean([r.get("rule_score_100") or 0 for r in strict_rows]), 2) if strict_rows else None,
        "wall_p50_ms": pctile(walls, 50), "wall_p95_ms": pctile(walls, 95),
        "prompt_chars_mean": round(statistics.mean([r.get("prompt_chars") or 0 for r in rows]), 1),
        "tokens_total": int(sum(tot)), "tokens_mean": round(statistics.mean(tot), 1),
        "tokens_input_mean": round(statistics.mean(inp), 1),
        "tokens_input_median": round(statistics.median(inp), 1),
        "tokens_output_mean": round(statistics.mean(out), 1),
        "tokens_output_median": round(statistics.median(out), 1),
        "tokens_reasoning_mean": round(statistics.mean(rea), 1),
        "tokens_reasoning_median": round(statistics.median(rea), 1),
        "tokens_total_median": round(statistics.median(tot), 1),
        "tokens_output_plus_reasoning_mean": round(statistics.mean([o + x for o, x in zip(out, rea)]), 1),
        "cache_read_total": int(sum(cr)),
        "est_cost_conservative_offpeak_total_usd": round(cost_off, 6),
        "est_cost_conservative_peak_total_usd": round(cost_pe, 6),
        "est_cost_low_offpeak_total_usd": round(cost_lo_off, 6),
        "est_cost_conservative_offpeak_per_100_valid_lines_usd": round(100.0 * cost_off / valid_lines, 6) if valid_lines else None,
        "notes": "est_cost uses official price snapshot with all input as cache miss; conservative includes reasoning as output; low excludes reasoning; NOT actual billing (paid API 0 calls/$0).",
    }


def bootstrap_diff(a_vals, b_vals, n_boot=2000):
    """Paired bootstrap mean difference a-b with 95% percentile CI."""
    if not a_vals or len(a_vals) != len(b_vals):
        return None
    diffs = [float(a) - float(b) for a, b in zip(a_vals, b_vals)]
    n = len(diffs)
    mean = sum(diffs) / n
    rng = random.Random(RNG_SEED + n)
    boots = []
    for _ in range(n_boot):
        s = 0.0
        for _ in range(n):
            s += diffs[rng.randrange(n)]
        boots.append(s / n)
    boots.sort()
    lo = boots[int(0.025 * (n_boot - 1))]
    hi = boots[int(0.975 * (n_boot - 1))]
    return {"mean_diff": round(mean, 4), "ci95_low": round(lo, 4), "ci95_high": round(hi, 4),
            "n_pairs": n, "pairs_a_gt_b": sum(1 for d in diffs if d > 0), "pairs_a_lt_b": sum(1 for d in diffs if d < 0),
            "pairs_tie": sum(1 for d in diffs if d == 0)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", default=str(ROOT / "stage_a7" / "data" / "scenarios_a7.jsonl"))
    ap.add_argument("--raw", nargs="+", default=[
        str(ROOT / "stage_a7" / "data" / "deepseek_raw.jsonl"),
        str(ROOT / "stage_a7" / "data" / "deepseek_extension.jsonl"),
        str(STAGE / "data" / "deepseek_mr_full.jsonl"),
    ])
    ap.add_argument("--pilot", default=str(STAGE / "data" / "deepseek_mr_pilot_v2.jsonl"))
    ap.add_argument("--pilot-meta", default=str(STAGE / "data" / "deepseek_mr_pilot_v2_meta.json"))
    ap.add_argument("--out-dir", default=str(STAGE / "results"))
    ap.add_argument("--stage-dir", default=str(STAGE))
    args = ap.parse_args()
    out_dir = Path(args.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    stage_dir = Path(args.stage_dir)

    scs = EV.load_scenarios(Path(args.scenarios))
    latest, dups, attempts = load_latest(args.raw)
    evaluated = []
    failures = []
    for (sid, method), r in sorted(latest.items()):
        sc = scs.get(sid)
        if not sc:
            continue
        e = EV.eval_row(r, sc)
        e2 = eval_row(e, r, sc)
        evaluated.append(e2)
        reasons = []
        if not e2["strict_parse"]: reasons.append("strict_parse")
        if e2["timeout"]: reasons.append("timeout")
        if e2["repeat_flag"]: reasons.append("repetition")
        if e2["meta_leak"]: reasons.append("meta_leak")
        if e2["user_present"] and not e2["user_reply"]: reasons.append("user_reply_miss")
        if not e2["screen_grounded"]: reasons.append("screen_grounding_miss")
        if not e2["all_sentence_end"]: reasons.append("incomplete_sentence")
        if reasons:
            failures.append({
                "scenario_id": sid, "method": method, "mode": sc["mode"], "genre": sc["genre"],
                "reasons": reasons, "user_utterance": sc.get("user_utterance"),
                "observation": sc.get("screen", {}).get("observation"),
                "lines": e2["parsed_lines"], "raw_text": e2["assistant_text"][:1200],
                "parse_error": e2.get("parse_error"), "wall_ms": e2.get("wall_ms"),
                "strict_parse": e2["strict_parse"],
            })

    methods = sorted({e["method"] for e in evaluated})
    by_method = {m: agg([e for e in evaluated if e["method"] == m]) for m in methods}
    by_method_mode = {}
    for m in methods:
        for mode in ("single", "duo"):
            rs = [e for e in evaluated if e["method"] == m and e["mode"] == mode]
            if rs:
                by_method_mode[f"{m}|{mode}"] = agg(rs)
    for mode in ("single", "duo"):
        rs = [e for e in evaluated if e["mode"] == mode]
        if rs:
            by_method_mode[f"ALL|{mode}"] = agg(rs)

    # Paired comparisons on shared 100 scenes for M-R vs selected baselines.
    by_sm = {(e["scenario_id"], e["method"]): e for e in evaluated}
    pairs = {}
    baselines = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L"]
    new_methods = [m for m in ("M", "N", "O", "P", "Q", "R") if m in methods]
    target_methods = ["A", "H", "D", "G", "Q", "R", "I"] if any(m in methods for m in ("Q", "R")) else ["A", "H", "D", "G"]
    for new in new_methods:
        for base in [b for b in target_methods if b in methods and b != new]:
            sids = sorted({sid for (sid, m) in by_sm if m == new and (sid, base) in by_sm})
            if not sids:
                continue
            a_rows = [by_sm[(sid, new)] for sid in sids]
            b_rows = [by_sm[(sid, base)] for sid in sids]
            pairs[f"{new}_vs_{base}"] = {
                "n_scenes": len(sids),
                "strict_parse_diff": bootstrap_diff([1 if r["strict_parse"] else 0 for r in a_rows],
                                                    [1 if r["strict_parse"] else 0 for r in b_rows]),
                "rule_score_diff": bootstrap_diff([r["rule_score_100"] for r in a_rows],
                                                  [r["rule_score_100"] for r in b_rows]),
                "input_tokens_ratio_mean": round(statistics.mean([
                    (r["tokens"]["input"] / b["tokens"]["input"]) if b["tokens"]["input"] else 0.0
                    for r, b in zip(a_rows, b_rows)]), 4),
                "input_tokens_mean_a": round(statistics.mean([r["tokens"]["input"] for r in a_rows]), 1),
                "input_tokens_mean_b": round(statistics.mean([r["tokens"]["input"] for r in b_rows]), 1),
                "output_tokens_mean_a": round(statistics.mean([r["tokens"]["output"] for r in a_rows]), 1),
                "output_tokens_mean_b": round(statistics.mean([r["tokens"]["output"] for r in b_rows]), 1),
                "reasoning_tokens_mean_a": round(statistics.mean([r["tokens"]["reasoning"] for r in a_rows]), 1),
                "reasoning_tokens_mean_b": round(statistics.mean([r["tokens"]["reasoning"] for r in b_rows]), 1),
                "screen_grounded_diff": bootstrap_diff([1 if r["screen_grounded"] else 0 for r in a_rows],
                                                       [1 if r["screen_grounded"] else 0 for r in b_rows]),
            }

    # Prompt character/token stats by method (all rows + strict only), plus paired common scenes A-H subset.
    prompt_stats = {}
    for m in methods:
        rs = [e for e in evaluated if e["method"] == m]
        strict = [r for r in rs if r["strict_parse"]]
        prompt_stats[m] = {
            "n": len(rs),
            "prompt_chars_mean": round(statistics.mean([r["prompt_chars"] or 0 for r in rs]), 1),
            "prompt_chars_min": min([r["prompt_chars"] or 0 for r in rs], default=0),
            "prompt_chars_max": max([r["prompt_chars"] or 0 for r in rs], default=0),
            "tokens_input_mean_all": round(statistics.mean([r["tokens"]["input"] for r in rs]), 1),
            "tokens_input_mean_strict": round(statistics.mean([r["tokens"]["input"] for r in strict]), 1) if strict else None,
            "tokens_output_mean_strict": round(statistics.mean([r["tokens"]["output"] for r in strict]), 1) if strict else None,
            "tokens_reasoning_mean_strict": round(statistics.mean([r["tokens"]["reasoning"] for r in strict]), 1) if strict else None,
            "tokens_total_mean_strict": round(statistics.mean([r["tokens"]["total_accounted"] for r in strict]), 1) if strict else None,
            "strict_rate": round(len(strict) / len(rs), 4) if rs else None,
            "strict_rate_excluding_empty_output": round(sum(1 for r in rs if r["strict_parse"]) / max(1, sum(1 for r in rs if not (r.get("parse_error") == "empty_output" and not r["strict_parse"]))), 4) if rs else None,
            "empty_output_error_rate": round(sum(1 for r in rs if r.get("parse_error") == "empty_output" and not r["strict_parse"]) / len(rs), 4) if rs else None,
            "mean_rule_score_100": round(statistics.mean([r["rule_score_100"] for r in rs]), 2) if rs else None,
            "mean_rule_score_strict": round(statistics.mean([r["rule_score_100"] for r in strict]), 2) if strict else None,
        }
    # Common-scene 100-scene comparison for M-R vs baseline A-H aggregate.
    common = sorted(set([sid for (sid, m) in by_sm if m in ("A", "H")]))
    baseline_input = statistics.mean([by_sm[(sid, m)]["tokens"]["input"] for sid in common for m in ("A", "B", "C", "D", "E", "F", "G", "H") if (sid, m) in by_sm])
    input_reduction_vs_ah = {}
    for m in new_methods:
        rs = [by_sm[(sid, m)] for sid in common if (sid, m) in by_sm]
        if rs:
            v = statistics.mean([r["tokens"]["input"] for r in rs])
            input_reduction_vs_ah[m] = {"input_mean": round(v, 1), "ah_input_mean": round(baseline_input, 1),
                                        "reduction_pct": round(100.0 * (1 - v / baseline_input), 2)}
    # Per-mode strict / token metrics for new methods
    new_by_mode = {}
    for m in new_methods:
        for mode in ("single", "duo"):
            rs = [e for e in evaluated if e["method"] == m and e["mode"] == mode]
            if rs:
                a = agg(rs)
                new_by_mode[f"{m}|{mode}"] = {k: a[k] for k in ("n", "strict_parse_rate", "mean_rule_score_100", "tokens_input_mean", "tokens_output_mean", "tokens_reasoning_mean", "mean_lines", "screen_grounded_rate", "user_reply_rate", "repeat_flag_rate", "wall_p50_ms")}

    # Pilot section (first 8 scenes) including comparison to A-H same 8 scenes.
    pilot_rows = load_jsonl(Path(args.pilot))
    pilot_section = {"note": "8-scene pilot v2 (corrected prompts); superseded by full 100-scene M-R run for main comparisons; tokens still counted in ledger."}
    if pilot_rows:
        pilot_latest, _, _ = load_latest([args.pilot])
        pilot_sids = sorted({sid for (sid, m) in pilot_latest})
        for m in sorted({r.get("method") for r in pilot_rows}):
            rs = []
            for sid in pilot_sids:
                r = pilot_latest.get((sid, m))
                if not r or sid not in scs:
                    continue
                e2 = eval_row(EV.eval_row(r, scs[sid]), r, scs[sid])
                rs.append(e2)
            if rs:
                a = agg(rs)
                pilot_section[f"method_{m}"] = {k: a[k] for k in ("n", "strict_parse_rate", "mean_rule_score_100", "tokens_input_mean", "tokens_output_mean", "tokens_reasoning_mean", "mean_lines", "screen_grounded_rate", "user_reply_rate", "repeat_flag_rate", "wall_p50_ms")}
        pilot_section["scenes"] = pilot_sids
        pilot_section["tokens_total_in_pilot_file"] = sum(int((r.get("tokens") or {}).get("total_accounted") or 0) for r in pilot_rows)
        pilot_section["rows_in_pilot_file"] = len(pilot_rows)
        pm = Path(args.pilot_meta)
        if pm.exists():
            try:
                meta = json.loads(pm.read_text(encoding="utf-8"))
                pilot_section["meta_tokens_total"] = meta.get("tokens_total_this_file")
                pilot_section["meta_elapsed_s"] = meta.get("elapsed_seconds_this_run")
            except Exception:
                pass
    # Corrupted encoding pilot record (kept for honest negative-result accounting)
    corrupt_p = STAGE / "data" / "deepseek_mr_pilot_CORRUPTED_PROMPT_ENCODING.jsonl"
    corrupted = {"present": corrupt_p.exists()}
    if corrupt_p.exists():
        crows = load_jsonl(corrupt_p)
        corrupted.update({"rows": len(crows), "tokens_total": sum(int(((r.get("tokens") or {}).get("total_accounted") or 0)) for r in crows),
                          "note": "First M-R pilot attempt generated with mojibake prompt text due to a PowerShell encoding error on 2026-12-23; invalid as prompt comparison; preserved as negative result and counted honestly in token ledger."})

    metrics = {
        "schema": "engawa-a7-1-prompt-metrics-v1",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "note": "Deterministic rule heuristics over isolated OpenCode Go DeepSeek generations. NOT human evaluation, NOT independent evaluation, NOT direct DeepSeek API latency/billing. Direct paid API 0 calls/$0. T3/OpenCode wall time is not API latency.",
        "raw_files": args.raw,
        "attempt_rows_loaded": attempts,
        "duplicates_ignored": dups,
        "evaluated_rows": len(evaluated),
        "scenarios_total": len(scs),
        "methods": methods,
        "by_method": by_method,
        "by_method_mode": by_method_mode,
        "new_by_mode": new_by_mode,
        "prompt_stats": prompt_stats,
        "input_reduction_vs_AH_100scenes": input_reduction_vs_ah,
        "paired_bootstrap": pairs,
        "pilot": pilot_section,
        "corrupted_pilot": corrupted,
        "failure_counts": len(failures),
        "total_tokens_evaluated": int(sum(e["tokens"]["total_accounted"] for e in evaluated)),
        "pricing_snapshot": {
            "source": "https://api-docs.deepseek.com/quick_start/pricing (snapshot recorded in stage_a7/API_OPTIMIZATION_REPORT.md, 2026-12-23 JST)",
            "offpeak_usd_per_1m": PRICE["offpeak"], "peak_usd_per_1m": PRICE["peak"],
            "assumptions": "all input treated as cache miss; conservative cost adds reasoning tokens to output; low cost excludes reasoning; no actual paid API billing; model pricing may change.",
        },
        "evaluation_status": {
            "direct_api_ttft_full_usage_cost": "UNVERIFIED (0 calls/$0; separate approval required)",
            "human_blind_evaluation": "UNVALIDATED (not performed)",
            "antigravity_neon_independent_eval": "UNVALIDATED (not performed)",
            "rule_evaluation": "performed (heuristic proxy only)",
        },
    }
    (out_dir / "prompt_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    failure_payload = json.dumps(
        {"schema": "engawa-a7-1-failure-cases-v1", "count": len(failures), "note": "Rule-evaluator failure flags; not human labels.", "cases": failures},
        ensure_ascii=False, indent=2) + "\n"
    (out_dir / "FAILURE_CASES.json").write_text(failure_payload, encoding="utf-8")
    (stage_dir / "FAILURE_CASES.json").write_text(failure_payload, encoding="utf-8")
    # CSV: all methods x mode plus ALL
    cols = ["method", "mode", "n", "strict_parse_rate", "empty_output_error_rate", "strict_parse_rate_excluding_empty_output", "timeout_rate", "mean_lines", "mean_lines_strict", "valid_lines_total",
            "calls_per_100_valid_lines", "empty_silence_rate", "all_sentence_end_rate", "repeat_flag_rate",
            "screen_grounded_rate", "screen_grounded_rate_strict", "duo_both_speakers_rate", "user_reply_rate",
            "user_echo_rate", "meta_leak_rate", "mean_rule_score_100", "mean_rule_score_strict",
            "wall_p50_ms", "wall_p95_ms", "prompt_chars_mean", "tokens_mean", "tokens_input_mean",
            "tokens_output_mean", "tokens_reasoning_mean", "est_cost_conservative_offpeak_total_usd",
            "est_cost_conservative_peak_total_usd", "est_cost_conservative_offpeak_per_100_valid_lines_usd"]
    group_rows = []
    for m in methods:
        for mode in ("single", "duo"):
            rs = [e for e in evaluated if e["method"] == m and e["mode"] == mode]
            if rs:
                a = agg(rs); row = {"method": m, "mode": mode}
                for c in cols[2:]:
                    row[c] = a.get(c)
                group_rows.append(row)
        rs = [e for e in evaluated if e["method"] == m]
        a = agg(rs); row = {"method": m, "mode": "ALL"}
        for c in cols[2:]:
            row[c] = a.get(c)
        group_rows.append(row)
    with open(stage_dir / "MODEL_COMPARISON.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for row in group_rows:
            w.writerow(row)
    # prompt comparison CSV (method-level)
    pcols = ["method", "n", "strict_rate", "strict_rate_excluding_empty_output", "empty_output_error_rate",
             "mean_rule_score_100", "mean_rule_score_strict",
             "prompt_chars_mean", "tokens_input_mean_all", "tokens_input_mean_strict",
             "tokens_output_mean_strict", "tokens_reasoning_mean_strict", "tokens_total_mean_strict"]
    with open(out_dir / "prompt_comparison.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=pcols); w.writeheader()
        for m in methods:
            s = prompt_stats[m]
            row = {"method": m}
            for c in pcols[1:]:
                row[c] = s.get(c)
            w.writerow(row)
    # Per-row metrics CSV for audit/reuse
    rcols = ["scenario_id", "method", "mode", "genre", "strict_parse", "timeout", "line_count", "rule_score_100",
             "screen_grounded", "user_reply", "repeat_flag", "meta_leak", "tokens_input", "tokens_output",
             "tokens_reasoning", "tokens_cache_read", "tokens_total", "wall_ms", "prompt_chars", "parse_error"]
    with open(out_dir / "prompt_row_metrics.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rcols); w.writeheader()
        for e in evaluated:
            w.writerow({
                "scenario_id": e["scenario_id"], "method": e["method"], "mode": e["mode"], "genre": e["genre"],
                "strict_parse": e["strict_parse"], "timeout": e["timeout"], "line_count": e["line_count"],
                "rule_score_100": e["rule_score_100"], "screen_grounded": e["screen_grounded"],
                "user_reply": e["user_reply"], "repeat_flag": e["repeat_flag"], "meta_leak": e["meta_leak"],
                "tokens_input": e["tokens"]["input"], "tokens_output": e["tokens"]["output"],
                "tokens_reasoning": e["tokens"]["reasoning"], "tokens_cache_read": e["tokens"]["cache_read"],
                "tokens_total": e["tokens"]["total_accounted"], "wall_ms": e["wall_ms"],
                "prompt_chars": e["prompt_chars"], "parse_error": e.get("parse_error"),
            })
    summary = {m: {"n": by_method[m]["n"], "strict": by_method[m]["strict_parse_rate"],
                   "score": by_method[m]["mean_rule_score_100"], "in": by_method[m]["tokens_input_mean"],
                   "out": by_method[m]["tokens_output_mean"], "reason": by_method[m]["tokens_reasoning_mean"],
                   "cost_off": by_method[m]["est_cost_conservative_offpeak_total_usd"]} for m in methods}
    print("A71_PROMPT_EVAL_DONE", json.dumps({"rows": len(evaluated), "failures": len(failures),
                                               "methods": methods, "summary": summary,
                                               "input_reduction_vs_AH": input_reduction_vs_ah}, ensure_ascii=False))


if __name__ == "__main__":
    main()

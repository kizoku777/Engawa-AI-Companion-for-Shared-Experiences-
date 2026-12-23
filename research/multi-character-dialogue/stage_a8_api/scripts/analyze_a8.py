#!/usr/bin/env python3
"""Stage A8-API analysis: measured direct DeepSeek API latency/usage/format/cache/line-count tables.

All latency/token/cost numbers are from actual direct API calls in data/raw_calls.jsonl
and API_BUDGET_LEDGER.json. Monthly cost CSV extrapolates measured V per-call averages.
Rule quality proxies reuse stage_a7/scripts/evaluate_a7.py and are heuristic only.
"""
from __future__ import annotations
import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent
sys.path.insert(0, str((ROOT / "stage_a7" / "scripts").resolve()))
try:
    import evaluate_a7 as EV
except Exception:
    EV = None

RAW = STAGE / "data" / "raw_calls.jsonl"
LEDGER = STAGE / "API_BUDGET_LEDGER.json"
SCEN = STAGE / "data" / "scenarios_a8.jsonl"
OUT = STAGE / "results"
SHARED = [
    "a8_user_game_failure_single", "a8_user_question_single", "a8_quiet_viewing_single", "a8_boss_victory_single",
    "a8_action_enemy_approach_duo", "a8_user_interruption_duo", "a8_character_disagreement_duo", "a8_user_joke_duo",
]
DOC_TURNS_PER_MIN = 3.0
EVENT_DRIVEN_CALLS_PER_MIN = 2.0  # assumption from measured 100-scene mix (3 opp/min * ~66% user+important = ~1.98)
AUTO_PREFETCH_LOOKAHEAD_DISCARD_ASSUMPTION = 0.15


def pctile(vals, p):
    vals = sorted(float(v) for v in vals if isinstance(v, (int, float)))
    if not vals:
        return None
    if len(vals) == 1:
        return round(vals[0], 2)
    k = (len(vals) - 1) * p / 100.0
    lo = int(k); hi = min(lo + 1, len(vals) - 1)
    return round(vals[lo] + (vals[hi] - vals[lo]) * (k - lo), 2)


def load_rows():
    rows = []
    if RAW.exists():
        for l in open(RAW, encoding="utf-8"):
            if l.strip():
                try:
                    rows.append(json.loads(l))
                except Exception:
                    pass
    return rows


def completed(r):
    return r.get("status") in ("ok", "parse_error")


def summarize(rows):
    n = len(rows)
    if not n:
        return {"n": 0}
    comp = [r for r in rows if completed(r)]
    ok = [r for r in rows if r.get("status") == "ok"]
    u = lambda r, k: int((r.get("usage") or {}).get(k) or 0)
    inp = [u(r, "input_tokens") for r in rows]; hit = [u(r, "cache_hit_input_tokens") for r in rows]
    miss = [u(r, "cache_miss_input_tokens") for r in rows]; compl = [u(r, "completion_tokens") for r in rows]
    rea = [u(r, "reasoning_tokens") for r in rows]
    lines = [int((r.get("raw_parse") or {}).get("line_count") or 0) if r.get("raw_parse_success") else 0 for r in rows]
    valid_lines = [len((r.get("raw_parse") or {}).get("lines") or []) if r.get("raw_parse_success") else 0 for r in rows]
    ttft = [r.get("ttft_ms") for r in comp if r.get("ttft_ms") is not None]
    fu = [r.get("first_meaningful_utterance_ms") for r in comp if r.get("first_meaningful_utterance_ms") is not None]
    fd = [r.get("first_displayable_ms") for r in comp if r.get("first_displayable_ms") is not None]
    full = [r.get("full_ms") for r in comp if r.get("full_ms") is not None]
    tps = [r.get("tokens_per_sec") for r in comp if r.get("tokens_per_sec") is not None]
    cost_usd = [float(r.get("cost_usd") or 0) for r in rows]
    cost_jpy = [float(r.get("cost_jpy_accounting") or 0) for r in rows]
    cost_jpy_g = [float(r.get("cost_jpy_guard") or 0) for r in rows]
    def rate(pred):
        return round(sum(1 for r in rows if pred(r)) / n, 4) if n else None
    return {
        "n": n, "completed": len(comp), "ok": len(ok),
        "parse_error": sum(1 for r in rows if r.get("status") == "parse_error"),
        "timeout": sum(1 for r in rows if r.get("status") == "timeout"),
        "error": sum(1 for r in rows if r.get("status") == "error"),
        "budget_stopped": sum(1 for r in rows if r.get("status") == "budget_stopped"),
        "raw_parse_rate_all": rate(lambda r: bool(r.get("raw_parse_success"))),
        "normalized_parse_rate_all": rate(lambda r: bool(r.get("normalized_parse_success"))),
        "raw_parse_rate_completed": round(sum(1 for r in comp if r.get("raw_parse_success")) / len(comp), 4) if comp else None,
        "empty_output_rate": rate(lambda r: bool(r.get("empty_output"))),
        "mojibake_rate": rate(lambda r: bool((r.get("mojibake") or {}).get("mojibake_suspected"))),
        "mean_lines_parsed": round(statistics.mean(lines), 2) if lines else None,
        "mean_valid_lines": round(statistics.mean(valid_lines), 2) if valid_lines else None,
        "mean_input_tokens": round(statistics.mean(inp), 1) if inp else None,
        "mean_cache_hit_input_tokens": round(statistics.mean(hit), 1) if hit else None,
        "mean_cache_miss_input_tokens": round(statistics.mean(miss), 1) if miss else None,
        "aggregate_cache_hit_rate": round(sum(hit) / (sum(hit) + sum(miss)), 4) if (sum(hit) + sum(miss)) else None,
        "mean_completion_tokens": round(statistics.mean(compl), 1) if compl else None,
        "mean_reasoning_tokens": round(statistics.mean(rea), 1) if rea else None,
        "total_input_tokens": int(sum(inp)), "total_cache_hit_input_tokens": int(sum(hit)),
        "total_cache_miss_input_tokens": int(sum(miss)), "total_completion_tokens": int(sum(compl)),
        "total_reasoning_tokens": int(sum(rea)),
        "total_cost_usd": round(sum(cost_usd), 8), "mean_cost_usd": round(statistics.mean(cost_usd), 8) if cost_usd else None,
        "total_cost_jpy_accounting": round(sum(cost_jpy), 5), "mean_cost_jpy_accounting": round(statistics.mean(cost_jpy), 5) if cost_jpy else None,
        "total_cost_jpy_guard": round(sum(cost_jpy_g), 5),
        "ttft_p50_ms": pctile(ttft, 50), "ttft_p95_ms": pctile(ttft, 95), "ttft_max_ms": round(max(ttft), 2) if ttft else None,
        "ttft_mean_ms": round(statistics.mean(ttft), 2) if ttft else None,
        "first_utterance_p50_ms": pctile(fu, 50), "first_utterance_p95_ms": pctile(fu, 95),
        "first_utterance_max_ms": round(max(fu), 2) if fu else None,
        "first_utterance_mean_ms": round(statistics.mean(fu), 2) if fu else None,
        "first_displayable_p50_ms": pctile(fd, 50), "first_displayable_p95_ms": pctile(fd, 95),
        "full_p50_ms": pctile(full, 50), "full_p95_ms": pctile(full, 95), "full_p99_ms": pctile(full, 99),
        "full_max_ms": round(max(full), 2) if full else None, "full_mean_ms": round(statistics.mean(full), 2) if full else None,
        "tokens_per_sec_p50": pctile(tps, 50), "tokens_per_sec_p95": pctile(tps, 95),
        "first_utterance_le_1s_rate": round(sum(1 for x in fu if x <= 1000) / len(fu), 4) if fu else None,
        "full_le_2s_rate": round(sum(1 for x in full if x <= 2000) / len(full), 4) if full else None,
        "full_le_3s_rate": round(sum(1 for x in full if x <= 3000) / len(full), 4) if full else None,
        "n_ttft": len(ttft), "n_first_utterance": len(fu), "n_full": len(full),
        "note": "Measured direct API timings relative to T2 send start; small samples -> P95 reference only.",
    }


def rule_proxy(rows, scs):
    if EV is None:
        return {}
    evs = []
    for r in rows:
        if not completed(r):
            continue
        sc = scs.get(r.get("scenario_id"))
        if not sc:
            continue
        lines = (r.get("raw_parse") or {}).get("lines") or []
        fake = {"parsed_lines": lines, "strict_parse": bool(r.get("raw_parse_success")),
                "timed_out": False, "wall_ms": r.get("full_ms"), "tokens": r.get("usage")}
        e = EV.eval_row(fake, sc)
        evs.append(e)
    if not evs:
        return {"n": 0}
    user = [e for e in evs if e.get("user_present")]
    return {
        "n": len(evs),
        "rule_score_mean": round(statistics.mean([e["rule_score_100"] for e in evs]), 2),
        "rule_score_strict_mean": round(statistics.mean([e["rule_score_100"] for e in evs if e["strict_parse"]]), 2) if any(e["strict_parse"] for e in evs) else None,
        "screen_grounded_rate": round(sum(1 for e in evs if e["screen_grounded"]) / len(evs), 4),
        "user_reply_rate": round(sum(1 for e in user if e["user_reply"]) / len(user), 4) if user else None,
        "repeat_flag_rate": round(sum(1 for e in evs if e["repeat_flag"]) / len(evs), 4),
        "meta_leak_rate": round(sum(1 for e in evs if e["meta_leak"]) / len(evs), 4),
        "all_sentence_end_rate": round(sum(1 for e in evs if e["all_sentence_end"]) / len(evs), 4),
        "note": "stage_a7 evaluate_a7 deterministic rule proxy only; NOT human naturalness/fun evaluation.",
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = load_rows()
    scs = {r["id"]: r for r in (json.loads(l) for l in open(SCEN, encoding="utf-8") if l.strip())} if SCEN.exists() else {}
    ledger = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else {}

    # ---------- REAL_TOKEN_USAGE.csv (all attempts) ----------
    cols = ["request_id", "experiment", "method", "scenario_id", "mode", "output_format", "stream", "thinking_requested",
            "status", "peak", "prompt_chars", "input_tokens", "cache_hit_input_tokens", "cache_miss_input_tokens",
            "cache_hit_rate", "completion_tokens", "reasoning_tokens", "visible_output_tokens", "total_tokens",
            "cost_usd", "cost_jpy_accounting", "cost_jpy_guard", "charge_source",
            "ttft_ms", "first_meaningful_utterance_ms", "first_displayable_ms", "full_ms", "tokens_per_sec",
            "line_completion_offsets_ms", "line_count", "raw_parse_success", "normalized_parse_success",
            "empty_output", "mojibake_suspected", "finish_reason", "error"]
    with open(STAGE / "REAL_TOKEN_USAGE.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for r in rows:
            u = r.get("usage") or {}
            hit = int(u.get("cache_hit_input_tokens") or 0); miss = int(u.get("cache_miss_input_tokens") or 0)
            w.writerow({
                "request_id": r.get("request_id"), "experiment": r.get("experiment"), "method": r.get("method"),
                "scenario_id": r.get("scenario_id"), "mode": r.get("mode"), "output_format": r.get("output_format"),
                "stream": r.get("stream"), "thinking_requested": r.get("thinking_requested"), "status": r.get("status"),
                "peak": r.get("peak"), "prompt_chars": r.get("prompt_chars"),
                "input_tokens": int(u.get("input_tokens") or 0), "cache_hit_input_tokens": hit,
                "cache_miss_input_tokens": miss, "cache_hit_rate": round(hit / (hit + miss), 4) if hit + miss else None,
                "completion_tokens": int(u.get("completion_tokens") or 0),
                "reasoning_tokens": int(u.get("reasoning_tokens") or 0),
                "visible_output_tokens": int(u.get("visible_output_tokens") or 0),
                "total_tokens": int(u.get("total_tokens") or 0),
                "cost_usd": r.get("cost_usd"), "cost_jpy_accounting": r.get("cost_jpy_accounting"),
                "cost_jpy_guard": r.get("cost_jpy_guard"), "charge_source": r.get("charge_source"),
                "ttft_ms": r.get("ttft_ms"), "first_meaningful_utterance_ms": r.get("first_meaningful_utterance_ms"),
                "first_displayable_ms": r.get("first_displayable_ms"), "full_ms": r.get("full_ms"),
                "tokens_per_sec": r.get("tokens_per_sec"),
                "line_completion_offsets_ms": json.dumps(r.get("line_completion_offsets_ms") or [], ensure_ascii=False),
                "line_count": (r.get("raw_parse") or {}).get("line_count"),
                "raw_parse_success": r.get("raw_parse_success"), "normalized_parse_success": r.get("normalized_parse_success"),
                "empty_output": r.get("empty_output"), "mojibake_suspected": (r.get("mojibake") or {}).get("mojibake_suspected"),
                "finish_reason": r.get("finish_reason"), "error": r.get("error"),
            })

    # ---------- FAILURE_CASES.json ----------
    failures = []
    for r in rows:
        reasons = []
        if r.get("status") not in ("ok",):
            reasons.append(f"status:{r.get('status')}")
        if r.get("status") in ("ok", "parse_error") and not r.get("raw_parse_success"):
            reasons.append("raw_parse_fail")
        if r.get("normalized_parse_success") and not r.get("raw_parse_success"):
            reasons.append("normalized_only_pass")
        if r.get("empty_output"):
            reasons.append("empty_output")
        if (r.get("mojibake") or {}).get("mojibake_suspected"):
            reasons.append("mojibake_suspected")
        if r.get("finish_reason") not in (None, "stop"):
            reasons.append(f"finish_reason:{r.get('finish_reason')}")
        if reasons:
            failures.append({
                "request_id": r.get("request_id"), "experiment": r.get("experiment"), "method": r.get("method"),
                "scenario_id": r.get("scenario_id"), "mode": r.get("mode"), "output_format": r.get("output_format"),
                "reasons": reasons, "error": r.get("error"), "finish_reason": r.get("finish_reason"),
                "parse_error_raw": (r.get("raw_parse") or {}).get("error"),
                "parse_error_normalized": (r.get("normalized_parse") or {}).get("error"),
                "raw_text": (r.get("assistant_text") or "")[:1200],
                "usage": {k: (r.get("usage") or {}).get(k) for k in ("input_tokens", "completion_tokens", "reasoning_tokens", "cache_hit_input_tokens", "cache_miss_input_tokens")},
                "cost_usd": r.get("cost_usd"), "ttft_ms": r.get("ttft_ms"), "full_ms": r.get("full_ms"),
            })
    (STAGE / "FAILURE_CASES.json").write_text(json.dumps({
        "schema": "engawa-a8-failure-cases-v1", "count": len(failures),
        "note": "Measured direct DeepSeek API failures / raw-vs-normalized / empty / timeout / budget stops. Rule flags only.",
        "cases": failures}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---------- groups ----------
    smoke = [r for r in rows if r.get("experiment") == "smoke"]
    pc = [r for r in rows if r.get("experiment") == "prompt_comparison"]
    pc_shared = [r for r in pc if r.get("scenario_id") in SHARED]
    lc = [r for r in rows if r.get("experiment") == "line_count"]
    fmt = [r for r in rows if r.get("experiment") == "format"]
    cache = [r for r in rows if r.get("experiment") == "cache"]
    think = [r for r in rows if r.get("experiment") == "thinking_mode"]
    rt = [r for r in rows if r.get("experiment") == "realtime_sim"]
    rt_corrected = [r for r in rt if str(r.get("request_id") or "").startswith("rt2_")]

    prompt_by_method = {}
    for m in ["A", "D", "G", "U", "V", "W", "X", "Y", "Z"]:
        rs = [r for r in pc_shared if r.get("method") == m]
        s = summarize(rs); s.update(rule_proxy(rs, scs)); prompt_by_method[m] = s
    # V/Y all26
    vy_all = {}
    for m in ("V", "Y"):
        rs = [r for r in pc if r.get("method") == m]
        s = summarize(rs); s.update(rule_proxy(rs, scs)); vy_all[m] = s
        for mode in ("single", "duo"):
            rs_m = [r for r in rs if r.get("mode") == mode]
            sm = summarize(rs_m); sm.update(rule_proxy(rs_m, scs)); vy_all[f"{m}|{mode}"] = sm

    line_by_target = {}
    for target in ["1", "2", "3", "4", "6", "dynamic"]:
        rs = [r for r in lc if str((r.get("extra_meta") or {}).get("target_lines")) == target]
        s = summarize(rs)
        if target.isdigit():
            s["target_lines"] = int(target)
            s["adherence_exact_rate"] = round(sum(1 for r in rs if (r.get("raw_parse") or {}).get("line_count") == int(target)) / len(rs), 4) if rs else None
        else:
            s["target_lines"] = "dynamic"
        # cost per generated line
        tot_lines = sum((len((r.get("raw_parse") or {}).get("lines") or []) if r.get("raw_parse_success") else 0) for r in rs)
        s["total_valid_lines"] = tot_lines
        s["cost_jpy_per_valid_line"] = round(s.get("total_cost_jpy_accounting", 0) / tot_lines, 5) if tot_lines else None
        # per-line wait distributions
        waits = defaultdict(list)
        for r in rs:
            offs = r.get("line_completion_offsets_ms") or []
            for i, off in enumerate(offs):
                waits[i + 1].append(off)
        s["line_completion_p50_ms"] = {str(k): pctile(v, 50) for k, v in sorted(waits.items())}
        s["line_completion_p95_ms"] = {str(k): pctile(v, 95) for k, v in sorted(waits.items())}
        line_by_target[target] = s

    format_by_fmt = {}
    for fm in ("json_full", "json_compact", "ndjson", "pipe"):
        rs = [r for r in fmt if r.get("extra_meta", {}).get("format") == fm]
        s = summarize(rs); s.update(rule_proxy(rs, scs)); format_by_fmt[fm] = s
        errs = Counter((r.get("raw_parse") or {}).get("error") or r.get("status") for r in rs)
        s["raw_error_counts"] = dict(errs)
        s["normalized_only_pass"] = sum(1 for r in rs if r.get("normalized_parse_success") and not r.get("raw_parse_success"))

    cache_by_cond = {}
    for cond in ("stable", "changed"):
        rs = [r for r in cache if (r.get("extra_meta") or {}).get("condition") == cond]
        s = summarize(rs)
        s["turns"] = [{"turn_index": (r.get("extra_meta") or {}).get("turn_index"),
                       "input_tokens": (r.get("usage") or {}).get("input_tokens"),
                       "cache_hit_input_tokens": (r.get("usage") or {}).get("cache_hit_input_tokens"),
                       "cache_miss_input_tokens": (r.get("usage") or {}).get("cache_miss_input_tokens"),
                       "cache_hit_rate": round(((r.get("usage") or {}).get("cache_hit_input_tokens") or 0) /
                                               max(1, ((r.get("usage") or {}).get("input_tokens") or 0)), 4),
                       "ttft_ms": r.get("ttft_ms"), "cost_jpy": r.get("cost_jpy_accounting")}
                      for r in rs]
        cache_by_cond[cond] = s

    thinking_by = []
    for r in think:
        thinking_by.append({"request_id": r.get("request_id"), "thinking_requested": r.get("thinking_requested"),
                            "status": r.get("status"), "reasoning_tokens": (r.get("usage") or {}).get("reasoning_tokens"),
                            "completion_tokens": (r.get("usage") or {}).get("completion_tokens"),
                            "input_tokens": (r.get("usage") or {}).get("input_tokens"),
                            "ttft_ms": r.get("ttft_ms"), "first_utterance_ms": r.get("first_meaningful_utterance_ms"),
                            "full_ms": r.get("full_ms"), "raw_parse_success": r.get("raw_parse_success"),
                            "cost_usd": r.get("cost_usd"), "cost_jpy": r.get("cost_jpy_accounting")})

    # ---------- MONTHLY_COST_SIMULATION.csv ----------
    # Use measured V all26 per mode per-call stats as basis; frequencies/durations extrapolated linearly.
    sim_rows = []
    freqs = [("4_per_min", 4.0), ("6_per_min", 6.0), ("10_per_min", 10.0), ("15_per_min", 15.0),
             ("20_per_min", 20.0), ("30_per_min", 30.0),
             ("event_driven_assumed_2_per_min", EVENT_DRIVEN_CALLS_PER_MIN)]
    durations = [("10min", 10), ("30min", 30), ("1h", 60), ("3h", 180),
                 ("monthly_10h", 600), ("monthly_30h", 1800), ("monthly_60h", 3600), ("monthly_90h", 5400), ("monthly_150h", 9000)]
    for mode in ("single", "duo"):
        rs_mode = [r for r in pc if r.get("method") == "V" and r.get("mode") == mode and completed(r)]
        rs_all_mode = [r for r in pc if r.get("method") == "V" and r.get("mode") == mode]
        if not rs_mode:
            continue
        base = summarize(rs_all_mode)
        mean_input = base.get("mean_input_tokens") or 0
        mean_out = base.get("mean_completion_tokens") or 0
        mean_rea = base.get("mean_reasoning_tokens") or 0
        cache_rate = base.get("aggregate_cache_hit_rate") or 0.0
        mean_lines = base.get("mean_valid_lines") or 0
        mean_parse_ok = base.get("raw_parse_rate_all") or 0
        mean_cost_usd = base.get("mean_cost_usd") or 0
        mean_cost_jpy = base.get("mean_cost_jpy_accounting") or 0
        all_freqs = list(freqs)
        if mean_lines > 0:
            auto_rate = round(DOC_TURNS_PER_MIN / mean_lines, 2)
            all_freqs.append(("auto_prefetch_assumed", auto_rate))
        for fname, rate in all_freqs:
            for dname, minutes in durations:
                calls = int(round(rate * minutes))
                generated = int(round(calls * mean_lines))
                parse_valid = generated * mean_parse_ok
                la_discard = AUTO_PREFETCH_LOOKAHEAD_DISCARD_ASSUMPTION if fname.startswith("auto_prefetch") else 0.0
                valid = int(round(parse_valid * (1 - la_discard)))
                discard_rate = round(1 - valid / generated, 4) if generated else 0.0
                input_tokens = int(round(calls * mean_input))
                output_tokens = int(round(calls * mean_out))
                cache_hit_tokens = int(round(input_tokens * cache_rate))
                cache_miss_tokens = input_tokens - cache_hit_tokens
                cost_usd = calls * mean_cost_usd
                cost_jpy = calls * mean_cost_jpy
                sim_rows.append({
                    "mode": mode, "frequency_label": fname, "calls_per_min_assumption": rate, "duration": dname,
                    "minutes": minutes, "calls": calls, "generated_utterances": generated, "valid_utterances": valid,
                    "estimated_discard_rate": discard_rate,
                    "lookahead_discard_rate_assumption": la_discard,
                    "input_tokens": input_tokens, "cache_hit_input_tokens": cache_hit_tokens,
                    "cache_miss_input_tokens": cache_miss_tokens, "cache_hit_rate_measured_basis": cache_rate,
                    "output_tokens": output_tokens, "reasoning_tokens_included_in_output": int(round(calls * mean_rea)),
                    "cost_usd": round(cost_usd, 6), "cost_jpy": round(cost_jpy, 3),
                    "measured_per_call_input_tokens": mean_input, "measured_per_call_output_tokens": mean_out,
                    "measured_per_call_cost_usd": mean_cost_usd, "measured_per_call_cost_jpy": mean_cost_jpy,
                    "measured_per_call_valid_lines": mean_lines, "measured_parse_success_rate": mean_parse_ok,
                    "basis": "measured_per_call_extrapolated_linearly; fixed/event rates assumptions documented; not actual billing",
                })
    sim_cols = list(sim_rows[0].keys()) if sim_rows else []
    with open(STAGE / "MONTHLY_COST_SIMULATION.csv", "w", encoding="utf-8", newline="") as f:
        if sim_cols:
            w = csv.DictWriter(f, fieldnames=sim_cols); w.writeheader(); w.writerows(sim_rows)

    # ---------- results tables CSV ----------
    def write_csv(path, cols, data):
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
            for row in data:
                w.writerow({k: row.get(k) for k in cols})
    pcols = ["method", "n", "raw_parse_rate_all", "normalized_parse_rate_all", "mean_lines_parsed", "mean_cost_jpy_accounting",
             "mean_input_tokens", "mean_completion_tokens", "mean_reasoning_tokens", "aggregate_cache_hit_rate",
             "ttft_p50_ms", "ttft_p95_ms", "first_utterance_p50_ms", "first_utterance_p95_ms",
             "first_utterance_le_1s_rate", "full_p50_ms", "full_p95_ms", "full_le_2s_rate", "full_le_3s_rate",
             "tokens_per_sec_p50", "rule_score_mean", "screen_grounded_rate", "user_reply_rate", "repeat_flag_rate"]
    write_csv(OUT / "prompt_comparison_table.csv", pcols,
              [dict(v, method=m) for m, v in prompt_by_method.items()])
    lcols = ["target_lines", "n", "raw_parse_rate_all", "adherence_exact_rate", "mean_lines_parsed", "mean_cost_jpy_accounting",
             "cost_jpy_per_valid_line", "ttft_p50_ms", "first_utterance_p50_ms", "first_utterance_p95_ms",
             "full_p50_ms", "full_p95_ms", "tokens_per_sec_p50"]
    write_csv(OUT / "line_count_table.csv", lcols, [dict(v, target_lines=t) for t, v in line_by_target.items()])
    fcols = ["format", "n", "raw_parse_rate_all", "normalized_parse_rate_all", "normalized_only_pass", "mean_cost_jpy_accounting",
             "ttft_p50_ms", "first_utterance_p50_ms", "full_p50_ms", "full_p95_ms", "rule_score_mean"]
    write_csv(OUT / "format_table.csv", fcols, [dict(v, format=f) for f, v in format_by_fmt.items()])
    ccols = ["condition", "n", "aggregate_cache_hit_rate", "mean_input_tokens", "mean_cache_hit_input_tokens",
             "mean_cache_miss_input_tokens", "mean_cost_jpy_accounting", "ttft_p50_ms", "full_p50_ms"]
    write_csv(OUT / "cache_table.csv", ccols, [dict(v, condition=c) for c, v in cache_by_cond.items()])

    analysis = {
        "schema": "engawa-a8-analysis-v1",
        "generated_at_jst": __import__("datetime").datetime.now(__import__("datetime").timezone(__import__("datetime").timedelta(hours=9))).isoformat(timespec="seconds"),
        "note": "Measured direct DeepSeek API (deepseek-flash, non-thinking unless thinking_mode) timings/tokens/costs. Small samples; latency P95 is reference only. Monthly CSV is extrapolated. Rule quality proxies are heuristic, not human evaluation.",
        "total_calls_recorded": len(rows),
        "by_experiment": {e: sum(1 for r in rows if r.get("experiment") == e) for e in sorted({str(r.get("experiment")) for r in rows})},
        "smoke": summarize(smoke),
        "prompt_comparison_shared8": prompt_by_method,
        "prompt_comparison_vy_all26": vy_all,
        "line_count": line_by_target,
        "format": format_by_fmt,
        "cache": cache_by_cond,
        "thinking_mode": thinking_by,
        "realtime_rows": summarize(rt_corrected),
        "realtime_rows_all_attempts_including_first_scheduler_loop_bug_run": summarize(rt),
        "realtime_note": "First realtime simulation run (rt_* 6 calls) had a local display-loop bug (queued line left undisplayed / screen change not triggered); fixed scheduler loop and reran as rt2_* (6 calls) with zero violations. All 12 calls are retained and counted in ledger/REAL_TOKEN_USAGE.csv.",
        "ledger_snapshot": {"totals": ledger.get("totals"), "cap_jpy_absolute": ledger.get("cap_jpy_absolute"),
                            "usable_cap_jpy": ledger.get("usable_cap_jpy"), "fx_jpy_per_usd_guard": ledger.get("fx_jpy_per_usd_guard"),
                            "fx_jpy_per_usd_accounting": ledger.get("fx_jpy_per_usd_accounting"), "auto_stopped": ledger.get("auto_stopped")},
        "monthly_simulation_rows": len(sim_rows),
    }
    if EV is not None:
        analysis["prompt_comparison_shared8_rule_proxy_note"] = "Rule proxy from stage_a7 evaluate_a7.eval_row; not human judgment."
    (OUT / "analysis.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A8_ANALYZE_DONE", json.dumps({"calls": len(rows), "experiments": analysis["by_experiment"],
                                          "monthly_rows": len(sim_rows), "failures": len(failures)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

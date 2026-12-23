#!/usr/bin/env python3
"""Stage A7.2 realistic API-cost simulation (Phases 7) and accelerated long-session replay (Phase 8 support).

All outputs are SIMULATIONS grounded in measured A7 token/latency/parse distributions +
official DeepSeek price page fetched 2026-12-23. No paid API calls; direct API billing
and Android E2E remain UNVERIFIED.
"""
from __future__ import annotations
import csv
import json
import math
import random
import statistics
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
import a72_core as C
import a72_user_arbiter as U

OUT = ROOT / "results"
OUT.mkdir(exist_ok=True)
PRICING = json.loads((ROOT / "data" / "official_pricing_20261223.json").read_text(encoding="utf-8"))
JPY_PER_USD = 150.0  # explicit planning assumption, not an official quote
FIXED_PREFIX_SHARE = 0.491  # from A7 prompt structure estimate (H)
TURNS_PER_HOUR = 180         # 1 observation/response opportunity per 20s virtual cadence
ALL_GENRES = C.ALL_GENRES


def fit_line_model(rows):
    """Fit tokens_total/input/output/reasoning separately as a + b*lines over successful rows."""
    strict = []
    for r in rows:
        if not r.get("strict_parse") or r.get("timed_out"):
            continue
        lines = r.get("parsed_lines") or []
        lc = len(lines)
        if 1 <= lc <= 4:
            strict.append((lc, r.get("tokens") or {}))
    def fit(key):
        xs = []; ys = []
        for lc, t in strict:
            xs.append(lc); ys.append(int(t.get(key) or 0))
        if len(xs) < 4:
            return (statistics.mean(ys) if ys else 0.0, 0.0)
        mx = statistics.mean(xs); my = statistics.mean(ys)
        den = sum((x - mx) ** 2 for x in xs)
        b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0
        return (my - b * mx, b)
    fit_res = {k: fit(k) for k in ["input", "output", "reasoning", "total_accounted"]}
    return {"n_fit": len(strict), "params": {k: {"a": round(v[0], 2), "b": round(v[1], 2)} for k, v in fit_res.items()},
            "raw": fit_res}


def price_cost(input_tokens, output_tokens, cache_hit_rate=0.0, peak=False):
    p = PRICING["peak"] if peak else PRICING["off_peak"]
    cacheable = input_tokens * FIXED_PREFIX_SHARE
    hit = cacheable * cache_hit_rate
    uncached = input_tokens - hit
    return (hit * p["cache_hit_input"] + uncached * p["cache_miss_input"] + output_tokens * p["output"]) / 1e6


def simulate_strategy(rows, scs, mode, B, rng, p_success, fan, peak=False, cache_hit_rate=0.5,
                      turns=3000, max_retries=1, lookahead=False, gate=False, label=""):
    # distribution of target utterances from observed successful rows for this mode
    targets = []
    for r in rows:
        if r.get("method") not in [f"FMT_json_full"] and r.get("method") in list("ABCDEFGHIJKL"):
            pass
    # use all successful A7 rows excluding extension duplicates? rows passed already filtered by mode
    succ = [r for r in rows if r.get("strict_parse") and not r.get("timed_out") and (r.get("parsed_lines") or [])]
    tdist = [len(r["parsed_lines"]) for r in succ] or [2]
    sc_list = [scs[r["scenario_id"]] for r in succ if r.get("scenario_id") in scs]
    if lookahead:
        p_stable = sum(1 for sc in sc_list if U.UserTurnArbiter().decide(sc.get("user_utterance")).priority not in ("P0", "P1") and C.classify_screen_importance(sc) != "high") / max(1, len(sc_list))
        p_cancel = 1.0 - p_stable
    else:
        p_stable = p_cancel = 0.0
    if gate:
        p_gate_supp = sum(1 for sc in sc_list if (not sc.get("user_utterance")) and (sc.get("genre") == "quiet" or "変化なし" in str(sc.get("screen", {}).get("recent_change")))) / max(1, len(sc_list))
    else:
        p_gate_supp = 0.0
    a_in = fan["raw"]["input"][0]; b_in = fan["raw"]["input"][1]
    a_out = fan["raw"]["output"][0]; b_out = fan["raw"]["output"][1]
    a_re = fan["raw"]["reasoning"][0]; b_re = fan["raw"]["reasoning"][1]
    calls = 0; tokens_in = 0.0; tokens_out = 0.0; tokens_reas = 0.0; valid_lines = 0; failed_calls = 0
    prefetched = 0; cancelled = 0; suppressed = 0
    for t in range(turns):
        if gate and rng.random() < p_gate_supp:
            suppressed += 1
            continue
        target = rng.choice(tdist)
        remaining = target
        guard = 0
        while remaining > 0 and guard < 12:
            guard += 1
            req = min(B, remaining) if B > 0 else remaining
            # at most 2 attempts per chunk
            for attempt in range(max_retries + 1):
                calls += 1
                # context growth factor by virtual month horizon will be applied outside per-hour, keep base token model
                ti = max(1.0, a_in + b_in * req) * (1.0 + 0.0)
                to = max(1.0, a_out + b_out * req)
                tr = max(0.0, a_re + b_re * req)
                tokens_in += ti; tokens_out += to; tokens_reas += tr
                if rng.random() <= p_success:
                    valid_lines += req; remaining -= req
                    break
                failed_calls += 1
                if attempt == max_retries:
                    remaining -= req  # failed content not delivered; retry budget exhausted
        if lookahead:
            # issue prefetch for next turn with probability p_stable; cancel with p_cancel
            if rng.random() < p_stable:
                prefetched += 1
                req = rng.choice(tdist)
                calls += 1
                tokens_in += max(1.0, a_in + b_in * req); tokens_out += max(1.0, a_out + b_out * req); tokens_reas += max(0.0, a_re + b_re * req)
                if rng.random() < p_cancel:
                    cancelled += 1
    out_tokens = tokens_out + tokens_reas
    cost_off = price_cost(tokens_in, out_tokens, cache_hit_rate, peak=False)
    cost_peak = price_cost(tokens_in, out_tokens, cache_hit_rate, peak=True)
    return {
        "label": label, "mode": mode, "batch": B, "turns": turns, "calls": calls, "valid_lines": valid_lines,
        "failed_calls": failed_calls, "prefetch_calls": prefetched, "cancelled_prefetch_calls": cancelled,
        "gate_suppressed_turns": suppressed,
        "tokens_input": round(tokens_in, 1), "tokens_output": round(tokens_out, 1), "tokens_reasoning": round(tokens_reas, 1),
        "tokens_total": round(tokens_in + tokens_out + tokens_reas, 1),
        "tokens_per_valid_line": round((tokens_in + tokens_out + tokens_reas) / valid_lines, 1) if valid_lines else None,
        "calls_per_100_valid_lines": round(100 * calls / valid_lines, 2) if valid_lines else None,
        "cost_usd_off_peak": round(cost_off, 4), "cost_usd_peak": round(cost_peak, 4),
        "cost_jpy_off_peak": round(cost_off * JPY_PER_USD, 2),
        "assumptions": {"p_success": round(p_success, 4), "cache_hit_rate": cache_hit_rate, "fixed_prefix_share": FIXED_PREFIX_SHARE,
                        "max_retries": max_retries, "p_stable": round(p_stable, 3), "p_cancel": round(p_cancel, 3),
                        "p_gate_suppress": round(p_gate_supp, 4)},
    }


def compute_api_cost(rows, scs):
    rng = random.Random(20261223)
    # per-mode success rates and line models (use actual A7 raw+extension rows)
    stats = {}
    for mode in ("single", "duo"):
        mrows = [r for r in rows if r.get("mode") == mode]
        strict = [r for r in mrows if r.get("strict_parse") and not r.get("timed_out")]
        p_succ = len(strict) / max(1, len(mrows))
        stats[mode] = {"n": len(mrows), "strict_rate": round(p_succ, 4), "line_model": fit_line_model(mrows)}
    measured_calls = {}
    for mode in ("single", "duo"):
        for m in "ABCDEFGHIJKL":
            rs = [r for r in rows if r.get("mode") == mode and r.get("method") == m]
            if not rs: continue
            st = [r for r in rs if r.get("strict_parse") and not r.get("timed_out")]
            valid = sum(len(r.get("parsed_lines") or []) for r in st)
            toks = sum(int((r.get("tokens") or {}).get("total_accounted") or 0) for r in rs)
            inp = sum(int((r.get("tokens") or {}).get("input") or 0) for r in rs)
            outp = sum(int((r.get("tokens") or {}).get("output") or 0) for r in rs)
            reas = sum(int((r.get("tokens") or {}).get("reasoning") or 0) for r in rs)
            measured_calls[f"{mode}|{m}"] = {"n": len(rs), "valid_lines": valid, "calls_per_100_valid_lines": round(100 * len(rs) / valid, 2) if valid else None,
                                              "tokens_per_100_valid_lines": round(100 * toks / valid, 1) if valid else None,
                                              "tokens_per_call": round(toks / len(rs), 1), "strict_rate": round(len(st) / len(rs), 4),
                                              "cost_usd_off_peak_per_call": round(price_cost(inp / len(rs), (outp + reas) / len(rs), 0.0, False), 6)}
    strategies = [
        ("A_batch1", 1, dict(max_retries=1)),
        ("B_batch2", 2, dict(max_retries=1)),
        ("C_batch3", 3, dict(max_retries=1)),
        ("D_batch4", 4, dict(max_retries=1)),
        ("E_batch6", 6, dict(max_retries=1)),
        ("F_batch8", 8, dict(max_retries=1)),
        ("G_dynamic_observed", 4, dict(max_retries=1)),
        ("H_dynamic_lookahead", 4, dict(max_retries=1, lookahead=True)),
        ("I_dynamic_gate", 4, dict(max_retries=1, gate=True)),
        ("J_quality_first", 2, dict(max_retries=2)),
    ]
    sims = {}
    for mode in ("single", "duo"):
        sims[mode] = {}
        p = stats[mode]["strict_rate"]
        fan = stats[mode]["line_model"]
        for name, B, kw in strategies:
            s = simulate_strategy([r for r in rows if r.get("mode") == mode], scs, mode, B, random.Random(1000 + hash(name) % 9999), p, fan,
                                  peak=False, cache_hit_rate=0.5, turns=3000, label=name, **kw)
            sims[mode][name] = s
    # horizons table: apply context growth assumption and cache hit sensitivity
    horizons = [10, 30, 60, 90, 150]
    horizon_rows = []
    context_growth_per_hour = 0.0015  # +0.15%/hour history/summary context growth assumption (cap 1.6x)
    for mode in ("single", "duo"):
        for hours in horizons:
            for strategy in ["A_batch1", "D_batch4", "G_dynamic_observed", "H_dynamic_lookahead", "I_dynamic_gate", "J_quality_first"]:
                s = sims[mode][strategy]
                scale = hours * TURNS_PER_HOUR / s["turns"]
                ctx = 1.0 + min(0.6, context_growth_per_hour * hours)
                calls = s["calls"] * scale
                tin = s["tokens_input"] * scale * ctx
                tout = (s["tokens_output"] + s["tokens_reasoning"]) * scale
                for cache_rate in (0.0, 0.5, 0.85):
                    c_off = price_cost(tin, tout, cache_rate, False); c_peak = price_cost(tin, tout, cache_rate, True)
                    horizon_rows.append({"mode": mode, "monthly_hours": hours, "strategy": strategy, "cache_hit_rate": cache_rate,
                                         "context_growth_factor": round(ctx, 3), "turns": round(hours * TURNS_PER_HOUR, 0),
                                         "calls": round(calls, 0), "valid_lines": round(s["valid_lines"] * scale, 0),
                                         "tokens_input": round(tin, 0), "tokens_output_total": round(tout, 0),
                                         "cost_usd_off_peak": round(c_off, 2), "cost_usd_peak": round(c_peak, 2),
                                         "cost_jpy_off_peak": round(c_off * JPY_PER_USD, 0), "cost_jpy_peak": round(c_peak * JPY_PER_USD, 0)})
    # savings summary vs A_batch1 at cache 0.5, off-peak
    savings = {}
    for mode in ("single", "duo"):
        base = next(r for r in horizon_rows if r["mode"] == mode and r["monthly_hours"] == 30 and r["strategy"] == "A_batch1" and r["cache_hit_rate"] == 0.5)
        for strategy in ["B_batch2", "C_batch3", "D_batch4", "E_batch6", "F_batch8", "G_dynamic_observed", "H_dynamic_lookahead", "I_dynamic_gate", "J_quality_first"]:
            s = sims[mode].get(strategy)
            if not s: continue
            # compare 30h at cache 0.5 off-peak via rows if present else compute
            r = next((x for x in horizon_rows if x["mode"] == mode and x["monthly_hours"] == 30 and x["strategy"] == strategy and x["cache_hit_rate"] == 0.5), None)
            if not r: continue
            savings[f"{mode}|{strategy}"] = {
                "call_reduction_vs_A": round(1 - r["calls"] / max(1, base["calls"]), 4),
                "token_reduction_vs_A": round(1 - (r["tokens_input"] + r["tokens_output_total"]) / max(1, base["tokens_input"] + base["tokens_output_total"]), 4),
                "cost_reduction_vs_A_off_peak": round(1 - r["cost_usd_off_peak"] / max(1e-9, base["cost_usd_off_peak"]), 4),
            }
    result = {
        "schema": "engawa-a72-api-cost-realistic-v1",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "pricing_source": PRICING,
        "jpy_per_usd_assumption": JPY_PER_USD,
        "fixed_prefix_share_assumption": FIXED_PREFIX_SHARE,
        "context_growth_assumption": "+0.15%/hour history/summary context inflation, cap 1.6x; A7 measured scenario prompts are short (2 history lines) so this is an explicit assumption, not measured long-session API billing.",
        "turns_per_hour_assumption": TURNS_PER_HOUR,
        "included_cost_factors": ["unused/cancelled prefetched calls (H)", "failed calls + retries", "timeouts/parse failures reflected in measured success probability",
                                   "memory/system prompt included in measured A7 input tokens", "input cache on fixed prefix with 0/50/85% hit sensitivity",
                                   "reasoning tokens billed as output (assumption)", "history context growth assumption", "single/duo modes"],
        "excluded_or_unmeasured_factors": ["image input / OCR API tokens (A7 is text-only; unmeasured -> 0 in this simulation, not a claim for vision-enabled product)",
                                            "realtime TTS/ASR (Irodori TTS out of scope)", "direct API actual cache hit rate and billing (permission pending, 0 paid calls)",
                                            "Android device compute/battery"],
        "measured_a7_stats": stats, "measured_by_mode_method": measured_calls,
        "simulated_strategies": sims, "savings_30h_cache50_offpeak_vs_A": savings,
        "horizon_rows_count": len(horizon_rows),
        "note": "SIMULATION ONLY using actual A7 measured token distributions/parse success + official price list. Previous A7 claim of ~70% call/token reduction came from batch4 simulated with fixed success assumptions; here with retries, prefetch cancellation, cache sensitivity and 5 horizons the range is realistic/conditional and direct API cost remains UNVERIFIED.",
    }
    (OUT / "api_cost_simulation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with open(OUT / "api_cost_horizons.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(horizon_rows[0].keys())); w.writeheader(); w.writerows(horizon_rows)
    return result


def simulate_long_session(rows, scs):
    arb = U.UserTurnArbiter()
    # pool strict rows by genre/mode; choose best rule-score method per mode from A7 (D duo / G single)
    method_by_mode = {"single": "G", "duo": "D"}
    pool = defaultdict(list); all_pool = defaultdict(list)
    for r in rows:
        if r.get("strict_parse") and not r.get("timed_out") and (r.get("parsed_lines") or []):
            sc = scs.get(r.get("scenario_id"))
            if not sc: continue
            all_pool[(sc["genre"], sc["mode"])].append(r)
            if r.get("method") == method_by_mode[sc["mode"]]:
                pool[(sc["genre"], sc["mode"])].append(r)
    for k in list(all_pool):
        if not pool[k]:
            pool[k] = all_pool[k]
    durations = [10, 30, 60, 180]
    summary_rows = []
    traces = []
    for gi, genre in enumerate(ALL_GENRES):
        for mode in ("single", "duo"):
            prs = pool.get((genre, mode), [])
            if not prs:
                continue
            rng = random.Random(9200 + gi * 10 + (0 if mode == "single" else 1))
            scs_list = [scs[r["scenario_id"]] for r in prs]
            for dur in durations:
                turns = int(round(dur * 3.0))  # 3 virtual turns/min
                seq = [rng.randrange(len(prs)) for _ in range(turns)]
                user_turns = user_replies = spoken = empty = 0
                utterances = 0; unique_lines = set(); repeated = 0; screen_turns = grounded = 0
                calls = 0; tokens = 0; gate_supp = 0; preface_unused = 0; prefetch_calls = 0
                events_p0 = events_p1 = events_p2 = events_filtered = 0
                stale = 0; talk_streak = 0; max_talk = 0
                for ti in range(turns):
                    r = prs[seq[ti]]; sc = scs_list[seq[ti]]
                    dec = arb.decide(sc.get("user_utterance"))
                    if dec.priority == "P0": events_p0 += 1
                    elif dec.priority == "P1": events_p1 += 1
                    elif dec.priority == "P2": events_p2 += 1
                    elif dec.priority == "FILTERED": events_filtered += 1
                    # gate: suppress low-priority/no-user quiet turns only, never P0/P1
                    suppress = (dec.priority in ("FILTERED",)) or (not sc.get("user_utterance") and (sc.get("genre") == "quiet" or "変化なし" in str(sc.get("screen", {}).get("recent_change"))) and talk_streak >= 1)
                    if suppress:
                        gate_supp += 1
                        # if prefetched for this turn, it becomes unused (simulate prefetch overhead)
                        if rng.random() < 0.3:
                            preface_unused += int((r.get("tokens") or {}).get("total_accounted") or 0)
                        empty += 1; talk_streak = 0
                        continue
                    # API call (actual measured tokens of selected replay row)
                    calls += 1; tokens += int((r.get("tokens") or {}).get("total_accounted") or 0)
                    lines = r.get("parsed_lines") or []
                    if sc.get("user_utterance"):
                        user_turns += 1
                        ref = C.assess_user_response(lines, sc["user_utterance"])
                        if ref["responded"]: user_replies += 1
                    if lines:
                        spoken += 1; talk_streak += 1; max_talk = max(max_talk, talk_streak)
                        screen_turns += 1
                        if (C.refined_quality(r, sc)["screen_hit_refined"]): grounded += 1
                        for x in lines:
                            utterances += 1
                            if x["text"] in unique_lines: repeated += 1
                            unique_lines.add(x["text"])
                    else:
                        empty += 1; talk_streak = 0
                    # prefetch for next turn if current stable and no user
                    if not sc.get("user_utterance") and C.classify_screen_importance(sc) != "high" and rng.random() < 0.5:
                        prefetch_calls += 1
                        if ti + 1 < turns:
                            nxt_sc = scs_list[seq[ti + 1]]
                            if nxt_sc.get("user_utterance") or C.classify_screen_importance(nxt_sc) == "high" or arb.decide(nxt_sc.get("user_utterance")).priority == "FILTERED":
                                un = int((prs[seq[ti + 1]].get("tokens") or {}).get("total_accounted") or 0)
                                preface_unused += un
                row = {
                    "genre": genre, "mode": mode, "duration_min": dur, "virtual_turns": turns,
                    "spoken_turns": spoken, "empty_turns": empty, "utterances": utterances,
                    "unique_utterances": len(unique_lines), "utterance_reuse_rate": round(repeated / max(1, utterances), 4),
                    "user_turns": user_turns, "user_reply_rate": round(user_replies / user_turns, 4) if user_turns else None,
                    "screen_grounded_rate": round(grounded / max(1, screen_turns), 4),
                    "api_calls": calls, "tokens": tokens, "gate_suppressed_turns": gate_supp,
                    "prefetch_calls": prefetch_calls, "unused_prefetch_tokens": preface_unused,
                    "unused_prefetch_token_share": round(preface_unused / max(1, tokens), 4),
                    "max_talk_streak": max_talk, "events_p0": events_p0, "events_p1": events_p1, "events_p2": events_p2, "events_filtered": events_filtered,
                    "note": "accelerated virtual replay of finite measured A7 pool; not realtime/API/Android E2E; reuse rate is pool-size artifact",
                }
                summary_rows.append(row)
                if dur == 10 and len(traces) < 22:
                    traces.append({"genre": genre, "mode": mode, "duration_min": dur, "method_replayed": method_by_mode[mode], "summary": row})
    total_min = sum(r["duration_min"] for r in summary_rows)
    by_dur = {}
    for dur in durations:
        rs = [r for r in summary_rows if r["duration_min"] == dur]
        if not rs: continue
        def s(k): return sum((r.get(k) or 0) for r in rs)
        utt = s("utterances")
        by_dur[str(dur)] = {
            "sessions": len(rs), "virtual_turns": s("virtual_turns"), "spoken_turns": s("spoken_turns"), "empty_turns": s("empty_turns"),
            "utterances": utt, "mean_reuse_rate": round(statistics.mean([r["utterance_reuse_rate"] for r in rs]), 4),
            "user_reply_rate_mean": round(statistics.mean([r["user_reply_rate"] for r in rs if r["user_reply_rate"] is not None]), 4) if any(r["user_reply_rate"] is not None for r in rs) else None,
            "screen_grounded_rate_mean": round(statistics.mean([r["screen_grounded_rate"] for r in rs]), 4),
            "api_calls": s("api_calls"), "tokens": s("tokens"), "gate_suppressed_turns": s("gate_suppressed_turns"),
            "unused_prefetch_tokens": s("unused_prefetch_tokens"),
            "unused_prefetch_token_share": round(s("unused_prefetch_tokens") / max(1, s("tokens")), 4),
            "events_p0": s("events_p0"), "events_p1": s("events_p1"), "events_p2": s("events_p2"), "events_filtered": s("events_filtered"),
        }
    result = {
        "schema": "engawa-a72-long-session-v1",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "method_replayed_by_mode": method_by_mode,
        "simulated_virtual_hours": round(total_min / 60, 2),
        "sessions": len(summary_rows), "virtual_turns_total": sum(r["virtual_turns"] for r in summary_rows),
        "duration_summary": by_dur,
        "rows": summary_rows,
        "traces": traces,
        "note": "ACCELERATED VIRTUAL REPLAY of actual A7 DeepSeek outputs (finite pool); 3 turns/min; no real wait, no direct API, no Android device. Utterance reuse rate is dominated by finite pool cycling and is not a model repetition rate. User priority P0/P1 argide from UserTurnArbiter; P0/P1 not gate-suppressed. Prefetch unused tokens simulated, not actual API billing.",
    }
    (OUT / "long_session_a72.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with open(OUT / "long_session_summary.csv", "w", encoding="utf-8", newline="") as f:
        cols = [k for k in summary_rows[0].keys()] if summary_rows else []
        if cols:
            w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(summary_rows)
    with open(OUT / "LONG_SESSION_TRACES.jsonl", "w", encoding="utf-8") as f:
        for t in traces:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    return result


def main():
    scs = C.load_scenarios()
    a7_rows = list(C.load_a7_unique_rows().values())
    api = compute_api_cost(a7_rows, scs)
    ls = simulate_long_session(a7_rows, scs)
    print("A72_COST_LONG_DONE", json.dumps({
        "api_measured_modes": {m: {"n": api["measured_a7_stats"][m]["n"], "strict": api["measured_a7_stats"][m]["strict_rate"]} for m in ("single", "duo")},
        "savings_30h": {k: {"call": v["call_reduction_vs_A"], "token": v["token_reduction_vs_A"], "cost": v["cost_reduction_vs_A_off_peak"]} for k, v in api["savings_30h_cache50_offpeak_vs_A"].items()},
        "long_hours": ls["simulated_virtual_hours"], "long_turns": ls["virtual_turns_total"],
        "duration_summary": {k: {"calls": v["api_calls"], "tokens": v["tokens"], "user_reply": v["user_reply_rate_mean"], "unused_share": v["unused_prefetch_token_share"]} for k, v in ls["duration_summary"].items()},
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Stage A7 extra analysis: prompt/banter/single-duo metrics, API-saving and latency
simulations, and accelerated long-session replay.

Hard separation of evidence:
- measured: actual OpenCode Go DeepSeek generation rows (assistant_text, usage tokens,
  T3/OpenCode wall time) and deterministic rule readings.
- simulated: batching/cache/gating/latency/long-session replay derived from measured
  rows and scenarios. NOT direct DeepSeek API, NOT Android E2E, NOT human eval.
"""
from __future__ import annotations
import argparse
import csv
import json
import math
import random
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
import evaluate_a7 as EV
import prompts_a7 as P

GAME_GENRES = ["action", "management", "strategy", "survival", "exploration", "puzzle", "rpg", "sports", "horror"]
ALL_GENRES = GAME_GENRES + ["daily", "quiet"]
REACTION_MARKERS = ["いや", "でも", "それ", "そこ", "えっ", "え？", "うわ", "あれ", "ちょっと", "なんで", "だって", "まさか", "たしかに", "なるほど", "おい", "ねえ", "うん", "は？", "あっ"]
TSUKKOMI_MARKERS = ["いや", "なんで", "どうして", "ちょっと", "待って", "違う", "ない", "でしょ", "かよ", "すぎ", "それ"]
BOKE_MARKERS = ["まさか", "もしかして", "たぶん", "きっと", "絶対", "100%", "伝説", "神", "完璧", "天才", "最強", "w", "笑", "ゾンビ", "宇宙"]
FILLERS = {"あ", "うん", "へえ", "そう", "なるほど", "たしかに", "はい", "ええ", "おお", "ふむ"}
DURATIONS_MIN = [10, 30, 60, 180]
TURNS_PER_MIN = 3.0  # simulated virtual cadence: one observation/response opportunity per 20s


def _pctile(vals, p):
    vals = sorted(float(v) for v in vals if isinstance(v, (int, float)))
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * (p / 100.0)
    lo = int(k); hi = min(lo + 1, len(vals) - 1)
    return round(vals[lo] + (vals[hi] - vals[lo]) * (k - lo), 2)


def norm_text(s):
    return re.sub(r"[\s\u3000]+", "", str(s or ""))


def parse_error_category(err):
    if not err:
        return "none"
    e = str(err)
    if e == "empty_output":
        return "empty_output"
    if e.startswith("json_error"):
        return "json_error"
    if e.startswith("top_keys_mismatch"):
        return "top_keys_mismatch"
    if e.startswith("too_many_lines"):
        return "too_many_lines"
    if "keys_mismatch" in e:
        return "extra_or_missing_line_keys"
    if "invalid_speaker" in e:
        return "invalid_speaker"
    if "empty_text" in e:
        return "empty_text"
    if "too_long" in e:
        return "text_too_long"
    if "not_object" in e:
        return "not_object"
    if "lines_not_list" in e:
        return "lines_not_list"
    if e.startswith("harness_error"):
        return "harness_error"
    return e[:40]


def line_style(t):
    t = str(t)
    markers_reaction = any(mk in t for mk in REACTION_MARKERS)
    markers_tsukkomi = any(mk in t for mk in TSUKKOMI_MARKERS)
    markers_boke = any(mk in t for mk in BOKE_MARKERS)
    return markers_reaction, markers_tsukkomi, markers_boke


def load_rows(paths):
    latest, dups = EV.load_latest_rows(paths)
    return latest, dups


def evaluate_all(latest, scs):
    ev = []
    for (sid, method), r in sorted(latest.items()):
        sc = scs.get(sid)
        if not sc:
            continue
        e = EV.eval_row(r, sc)
        e.update({"scenario_id": sid, "method": method, "mode": sc["mode"], "genre": sc["genre"],
                  "raw": r, "tokens": r.get("tokens") or {}, "wall_ms": r.get("wall_ms"),
                  "timed_out": bool(r.get("timed_out")), "prompt_chars": r.get("prompt_chars"),
                  "session_ids": r.get("session_ids"), "assistant_text": r.get("assistant_text", "")})
        ev.append(e)
    return ev


def agg_basic(rows):
    n = len(rows)
    if not n:
        return {"n": 0}
    walls = [r["wall_ms"] for r in rows if isinstance(r.get("wall_ms"), (int, float))]
    toks = [int((r.get("tokens") or {}).get("total_accounted") or 0) for r in rows]
    lines = [int(r.get("line_count") or 0) if r.get("strict_parse") else 0 for r in rows]
    def rate(k):
        vals = [r.get(k) for r in rows if r.get(k) is not None]
        return round(sum(1 for v in vals if v) / len(vals), 4) if vals else None
    return {
        "n": n,
        "strict_parse_rate": rate("strict_parse"),
        "timeout_rate": rate("timeout"),
        "empty_silence_rate": rate("empty_silence"),
        "mean_lines_strict": round(statistics.mean(lines), 2) if lines else 0,
        "mean_lines_all": round(statistics.mean([int(r.get("line_count") or 0) for r in rows]), 2),
        "valid_lines_total": int(sum(lines)),
        "mean_rule_score_100": round(statistics.mean([r.get("rule_score_100") or 0 for r in rows]), 2),
        "wall_p50_ms": _pctile(walls, 50), "wall_p95_ms": _pctile(walls, 95), "wall_p99_ms": _pctile(walls, 99),
        "wall_mean_ms": round(statistics.mean(walls), 1) if walls else None,
        "tokens_total": int(sum(toks)), "tokens_mean": round(statistics.mean(toks), 1) if toks else 0,
    }


def build_failures_taxonomy(ev):
    by_reason = Counter(); by_method_reason = defaultdict(Counter)
    for e in ev:
        if e.get("strict_parse") and not e.get("timeout"):
            continue
        r = e.get("raw") or {}
        cat = "timeout" if r.get("timed_out") else parse_error_category(r.get("parse_error"))
        if r.get("strict_parse") and r.get("timed_out"):
            cat = "timeout_after_text"
        by_reason[cat] += 1
        by_method_reason[e["method"]][cat] += 1
    return {"overall": dict(by_reason.most_common()),
            "by_method": {m: dict(c.most_common()) for m, c in sorted(by_method_reason.items())}}


def natural_dialogue(ev):
    n = len(ev)
    line_lens = []; chars_total = 0; lines_total = 0
    incomplete = 0; filler_only = 0; meta_leak = 0; code_fence = 0; duplicate_within = 0
    multi_line_rows = 0; alt_rows = 0; alt_adjacent = 0; alt_possible = 0
    question_lines = 0; all_sentence_end_rows = 0; strict_rows = 0
    speaker_counts = Counter(); user_present = 0; user_reply = 0; user_echo = 0
    memory_total = 0; memory_used = 0; repeat_flag = 0; empty_silence = 0
    for e in ev:
        lines = e.get("parsed_lines") or []
        sps = [x.get("speaker") for x in lines]
        texts = [str(x.get("text") or "").strip() for x in lines]
        if e.get("strict_parse") and not e.get("timed_out"):
            strict_rows += 1
        for t in texts:
            line_lens.append(len(t)); chars_total += len(t); lines_total += 1
            if not t.endswith(("。", "！", "？", "!", "?", "…", "」", "』")):
                incomplete += 1
            if norm_text(t) in FILLERS:
                filler_only += 1
            if "?" in t or "？" in t:
                question_lines += 1
            for s in sps:
                speaker_counts[s] += 1
        if any(("JSON" in t or "speaker" in t or "出力" in t or t.startswith("{")) for t in texts):
            meta_leak += 1
        if "```" in e.get("assistant_text", ""):
            code_fence += 1
        if len(texts) != len(set(texts)):
            duplicate_within += 1
        if texts and all(t.endswith(("。", "！", "？", "!", "?", "…", "」", "』")) for t in texts):
            all_sentence_end_rows += 1
        if len(lines) >= 2:
            multi_line_rows += 1
            if len(set(sps)) >= 2:
                alt_rows += 1
            for i in range(1, len(sps)):
                alt_possible += 1
                if sps[i] != sps[i - 1]:
                    alt_adjacent += 1
        if e.get("user_present"):
            user_present += 1; user_reply += 1 if e.get("user_reply") else 0; user_echo += 1 if e.get("user_echo") else 0
        memory_total += 1; memory_used += 1 if e.get("memory_used") else 0
        repeat_flag += 1 if e.get("repeat_flag") else 0
        empty_silence += 1 if e.get("empty_silence") else 0
    return {
        "n_rows": n, "strict_rows": strict_rows,
        "all_sentence_end_rate_strict": round(all_sentence_end_rows / strict_rows, 4) if strict_rows else None,
        "line_count_total": lines_total,
        "sentence_end_missing_lines": incomplete,
        "mean_line_chars": round(statistics.mean(line_lens), 2) if line_lens else None,
        "short_line_lt4_chars_rate": round(sum(1 for x in line_lens if x < 4) / max(1, len(line_lens)), 4),
        "filler_only_line_rate": round(filler_only / max(1, lines_total), 4),
        "question_line_rate": round(question_lines / max(1, lines_total), 4),
        "meta_leak_row_rate": round(meta_leak / n, 4) if n else None,
        "code_fence_row_rate": round(code_fence / n, 4) if n else None,
        "duplicate_line_within_row_rate": round(duplicate_within / n, 4) if n else None,
        "repeat_flag_rate": round(repeat_flag / n, 4) if n else None,
        "empty_silence_rate": round(empty_silence / n, 4) if n else None,
        "multi_line_row_rate": round(multi_line_rows / max(1, strict_rows), 4) if strict_rows else None,
        "duo_both_speaker_rate_among_multi": round(alt_rows / max(1, multi_line_rows), 4) if multi_line_rows else None,
        "adjacent_speaker_change_rate": round(alt_adjacent / max(1, alt_possible), 4) if alt_possible else None,
        "speaker_line_share": {k: round(v / max(1, lines_total), 4) for k, v in sorted(speaker_counts.items())},
        "user_reply_rate": round(user_reply / user_present, 4) if user_present else None,
        "user_echo_rate": round(user_echo / user_present, 4) if user_present else None,
        "memory_used_rate": round(memory_used / max(1, memory_total), 4),
    }


def banter_metrics(ev):
    duo = [e for e in ev if e["mode"] == "duo"]
    strict_duo = [e for e in duo if e.get("strict_parse") and not e.get("timed_out")]
    scores = []
    marker_rows = 0; boke_rows = 0; tsukkomi_rows = 0; reaction_after_first_rows = 0
    both = 0; alt = 0; alt_possible = 0; user_rows = 0; user_reply = 0
    for e in strict_duo:
        lines = e.get("parsed_lines") or []
        texts = [x["text"] for x in lines]; sps = [x["speaker"] for x in lines]
        if len(set(sps)) >= 2:
            both += 1
        for i in range(1, len(sps)):
            alt_possible += 1
            if sps[i] != sps[i - 1]:
                alt += 1
        if texts:
            first = texts[0]; rest = " ".join(texts[1:])
            if any(mk in first for mk in REACTION_MARKERS):
                reaction_after_first_rows += 1
            if any(mk in rest for mk in REACTION_MARKERS):
                marker_rows += 1
            if any(mk in " ".join(texts) for mk in TSUKKOMI_MARKERS):
                tsukkomi_rows += 1
            if any(mk in " ".join(texts) for mk in BOKE_MARKERS):
                boke_rows += 1
        if e.get("user_present"):
            user_rows += 1; user_reply += 1 if e.get("user_reply") else 0
        sc = 0.0
        sc += 15 if e.get("strict_parse") and not e.get("timed_out") else 0
        sc += 20 if len(set(sps)) >= 2 else 0
        sc += 15 * (sum(1 for i in range(1, len(sps)) if sps[i] != sps[i - 1]) / max(1, len(sps) - 1)) if len(sps) > 1 else 0
        sc += 15 if lines and any(any(mk in x["text"] for mk in REACTION_MARKERS) for x in lines[1:] or lines) else 0
        sc += 10 if any(any(mk in x["text"] for mk in TSUKKOMI_MARKERS + BOKE_MARKERS) for x in lines) else 0
        sc += 10 if (not e.get("user_present") or e.get("user_reply")) else 0
        ml = statistics.mean([len(x["text"]) for x in lines]) if lines else 99
        sc += 10 if ml <= 25 else (5 if ml <= 35 else 0)
        sc += 5 if not e.get("repeat_flag") and len(texts) == len(set(texts)) else 0
        scores.append(sc)
    n_duo = len(duo)
    return {
        "n_duo_rows": n_duo, "n_duo_strict": len(strict_duo),
        "strict_rate": round(len(strict_duo) / max(1, n_duo), 4),
        "both_speaker_rate_strict": round(both / max(1, len(strict_duo)), 4),
        "adjacent_speaker_change_rate": round(alt / max(1, alt_possible), 4) if alt_possible else None,
        "user_reply_rate": round(user_reply / user_rows, 4) if user_rows else None,
        "reaction_marker_row_rate": round(marker_rows / max(1, len(strict_duo)), 4),
        "tsukkomi_marker_row_rate": round(tsukkomi_rows / max(1, len(strict_duo)), 4),
        "boke_marker_row_rate": round(boke_rows / max(1, len(strict_duo)), 4),
        "banter_proxy_score_100": round(statistics.mean(scores), 2) if scores else None,
        "note": "heuristic proxy over actual DeepSeek outputs (marker lexicon + speaker alternation + parse/brevity); NOT human humor rating and NOT independent judge.",
    }


def single_duo_engine(ev):
    out = {}
    for mode in ("single", "duo"):
        rows = [e for e in ev if e["mode"] == mode]
        methods = {}
        for m in sorted({e["method"] for e in ev}):
            rs = [e for e in rows if e["method"] == m]
            if not rs:
                continue
            st = [e for e in rs if e.get("strict_parse") and not e.get("timed_out")]
            a = agg_basic(rs)
            a.update({
                "multi_line_rate_strict": round(sum(1 for e in st if len(e.get("parsed_lines") or []) >= 2) / max(1, len(st)), 4),
                "both_speaker_rate_strict": round(sum(1 for e in st if len(set(x["speaker"] for x in e.get("parsed_lines") or [])) >= 2) / max(1, len(st)), 4) if mode == "duo" else None,
                "empty_silence_rate_strict": round(sum(1 for e in st if len(e.get("parsed_lines") or []) == 0) / max(1, len(st)), 4),
                "banter_proxy": banter_metrics(rs)["banter_proxy_score_100"] if mode == "duo" else None,
            })
            methods[m] = a
        out[mode] = {"overall": agg_basic(rows), "by_method": methods,
                     "schema_compatible_common_parser": True,
                     "note": "observational comparison from replay; common schema/parser supports both modes; Android runtime E2E UNVERIFIED."}
    return out


def api_optimization(ev, scs):
    rows_valid = [e for e in ev if e.get("strict_parse") and not e.get("timed_out")]
    overall_strict = len(rows_valid) / max(1, len(ev))
    # measured per-method efficiency
    measured = {}
    for m in sorted({e["method"] for e in ev}):
        rs = [e for e in ev if e["method"] == m]
        st = [e for e in rs if e.get("strict_parse") and not e.get("timed_out")]
        valid_lines = sum(len(e.get("parsed_lines") or []) for e in st)
        toks = sum(int((e.get("tokens") or {}).get("total_accounted") or 0) for e in rs)
        calls = len(rs)
        measured[m] = {
            "calls": calls, "valid_lines": valid_lines,
            "calls_per_100_valid_lines": round(100 * calls / valid_lines, 2) if valid_lines else None,
            "tokens_per_100_valid_lines": round(100 * toks / valid_lines, 1) if valid_lines else None,
            "tokens_per_valid_line": round(toks / valid_lines, 1) if valid_lines else None,
            "strict_rate": round(len(st) / calls, 4) if calls else None,
        }
    # tokens by successful line count (actual measured)
    by_lc = defaultdict(list)
    for e in rows_valid:
        lc = len(e.get("parsed_lines") or [])
        if lc > 0:
            by_lc[lc].append(int((e.get("tokens") or {}).get("total_accounted") or 0))
    lc_stats = {str(k): {"n": len(v), "mean_tokens": round(statistics.mean(v), 1)} for k, v in sorted(by_lc.items())}
    # linear fit tokens ~ a + b*lines over row level successful rows with 1..4 lines
    xs = []; ys = []
    for e in rows_valid:
        lc = len(e.get("parsed_lines") or [])
        if 1 <= lc <= 4:
            xs.append(lc); ys.append(int((e.get("tokens") or {}).get("total_accounted") or 0))
    if len(xs) >= 4:
        mx = statistics.mean(xs); my = statistics.mean(ys)
        den = sum((x - mx) ** 2 for x in xs)
        b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0
        a = my - b * mx
    else:
        a = statistics.mean(ys) if ys else 2000.0; b = 0.0
    token_model = {"a": round(a, 1), "b": round(b, 1), "n_fit": len(xs),
                   "note": "OLS tokens_accounted = a + b*line_count over successful actual calls; used for >4 balancing simulation."}
    target_dist = [len(e.get("parsed_lines") or []) for e in rows_valid if len(e.get("parsed_lines") or []) > 0]
    if not target_dist:
        target_dist = [2]
    rng = random.Random(20261223)
    p_succ = min(1.0, max(0.05, overall_strict))
    sim = {}
    N = 2000
    targets = [rng.choice(target_dist) for _ in range(N)]
    base_calls = 0; base_tokens = 0.0; base_valid = 0
    for B in (1, 2, 3, 4, 6, 8):
        calls = 0; tokens = 0.0; valid = 0; failed = 0; retries = 0
        for t in targets:
            remaining = t
            guard = 0
            while remaining > 0 and guard < 4:
                guard += 1
                req = min(B, remaining)
                for attempt in range(2):
                    calls += 1
                    tok = max(1.0, a + b * req)
                    tokens += tok
                    if rng.random() <= p_succ:
                        valid += req; remaining -= req
                        break
                    failed += 1
                    if attempt == 1:
                        # give up this call; move on without line (counts as failure)
                        remaining -= req
                    else:
                        retries += 1
        if B == 1:
            base_calls = calls; base_tokens = tokens; base_valid = valid
        sim[str(B)] = {
            "batch_target": B, "calls": calls, "valid_lines": valid, "failed_calls": failed, "retry_attempts": retries,
            "tokens": round(tokens, 1),
            "call_reduction_vs_batch1": round(1 - calls / max(1, base_calls), 4),
            "token_reduction_vs_batch1": round(1 - tokens / max(1.0, base_tokens), 4),
            "valid_line_change_vs_batch1": round(valid / max(1, base_valid) - 1, 4),
        }
    # cacheable prefix estimate from actual prompts
    fixed_chars_total = 0; prompt_chars_total = 0; mem_saved_chars = 0; mem_chars_total = 0
    for sid, sc in scs.items():
        prompt = P.build_prompt(sc, "H")
        input_block = P._input_block(sc)
        fixed = max(0, len(prompt) - len(input_block))
        fixed_chars_total += fixed; prompt_chars_total += len(prompt)
        mems = sc.get("memories") or []
        if len(mems) > 1:
            # rebuild input with only first memory to estimate compression
            sc1 = dict(sc, memories=mems[:1])
            mem_saved_chars += max(0, len(P._input_block(sc)) - len(P._input_block(sc1)))
        mem_chars_total += len(P._input_block(sc))
    cacheable_share = fixed_chars_total / max(1, prompt_chars_total)
    observed_cache_read = sum(int((e.get("tokens") or {}).get("cache_read") or 0) for e in ev)
    input_tokens_total = sum(int((e.get("tokens") or {}).get("input") or 0) for e in ev)
    # gate suppressible scenarios: quiet/no change + no user
    gating_suppressed = 0
    for sc in scs.values():
        ch = str(sc.get("screen", {}).get("recent_change") or "")
        if not sc.get("user_utterance") and (sc.get("genre") == "quiet" or "変化なし" in ch):
            gating_suppressed += 1
    gating_share = gating_suppressed / max(1, len(scs))
    return {
        "measured_by_method": measured,
        "tokens_by_line_count_measured": lc_stats,
        "batch_token_model": token_model,
        "simulated_batching": sim,
        "simulation_assumptions": {"N_turns": N, "strict_success_probability_used": round(p_succ, 4),
                                    "target_lines_distribution": dict(Counter(target_dist)),
                                    "max_retries_per_call": 1,
                                    "note": "SIMULATION using measured token~lines fit and observed strict-parse rate; not direct API billing."},
        "cache_estimate": {
            "fixed_prefix_chars_share_H": round(cacheable_share, 4),
            "estimated_cacheable_input_tokens_at_100pct_hit": round(input_tokens_total * cacheable_share, 1),
            "observed_input_tokens_total": input_tokens_total,
            "observed_cache_read_tokens_total": observed_cache_read,
            "observed_cache_read_share": round(observed_cache_read / max(1, input_tokens_total), 4),
            "note": "prefix-cache share is an upper-bound structural estimate; actual direct API cache hit/discount UNVERIFIED.",
        },
        "memory_compression_estimate": {
            "memory_input_chars_total_H": mem_chars_total,
            "chars_saved_if_top1_memory_only": mem_saved_chars,
            "share_saved": round(mem_saved_chars / max(1, mem_chars_total), 4),
            "note": "input block per scenario; prompt chars not tokens; direct API cache/usage unverified.",
        },
        "device_gating_estimate": {
            "scenario_suppressible_share": round(gating_share, 4),
            "suppressed_scenarios": gating_suppressed, "scenarios_total": len(scs),
            "rule": "no user utterance AND (genre==quiet OR recent_change=='画面の変化なし')",
            "note": "rule-based proxy; must protect user questions and important events (no reduce-frequency-only policy).",
        },
    }


def latency_analysis(ev):
    by_method = {}; by_mode_method = {}
    for m in sorted({e["method"] for e in ev}):
        rs = [e for e in ev if e["method"] == m]
        walls = [e["wall_ms"] for e in rs if isinstance(e.get("wall_ms"), (int, float))]
        valid = [e for e in rs if e.get("strict_parse") and not e.get("timed_out")]
        by_method[m] = {
            "n": len(rs), "valid_n": len(valid),
            "wall_p50_ms": _pctile(walls, 50), "wall_p95_ms": _pctile(walls, 95), "wall_p99_ms": _pctile(walls, 99),
            "wall_mean_ms": round(statistics.mean(walls), 1) if walls else None,
            "wall_min_ms": round(min(walls), 1) if walls else None, "wall_max_ms": round(max(walls), 1) if walls else None,
            "timeout_rate": round(sum(1 for e in rs if e.get("timed_out")) / max(1, len(rs)), 4),
        }
        for mode in ("single", "duo"):
            sub = [e for e in rs if e["mode"] == mode]
            if sub:
                isvalid = [e for e in sub if e.get("strict_parse") and not e.get("timed_out")]
                w = [e["wall_ms"] for e in isvalid if isinstance(e.get("wall_ms"), (int, float))]
                by_mode_method[f"{m}|{mode}"] = {"n": len(isvalid), "wall_p50_ms": _pctile(w, 50), "wall_p95_ms": _pctile(w, 95)}
    all_walls = [e["wall_ms"] for e in ev if isinstance(e.get("wall_ms"), (int, float))]
    # display schedule only (excludes LLM/API) for multi-line strict outputs
    display_end = []
    for e in ev:
        if not (e.get("strict_parse") and not e.get("timed_out")):
            continue
        lines = e.get("parsed_lines") or []
        if len(lines) >= 2:
            gaps = [min(600, max(150, 120 + 12 * len(x["text"]))) for x in lines[1:]]
            display_end.append(sum(gaps))
    # hypothetical only: if direct API generation time equaled measured T3/OpenCode wall (optimistic/unknown)
    hypothetical = {}
    for net in (0, 100, 250, 400):
        within = sum(1 for w in all_walls if w + net <= 3000)
        hypothetical[f"if_T3_wall_plus_{net}ms_overhead_under_3000ms"] = round(within / max(1, len(all_walls)), 4)
    return {
        "measured_T3_opencode_wall_by_method": by_method,
        "measured_valid_by_mode_method": by_mode_method,
        "overall_T3_wall_p50_ms": _pctile(all_walls, 50), "overall_T3_wall_p95_ms": _pctile(all_walls, 95),
        "display_schedule_only_ms_p50": _pctile(display_end, 50), "display_schedule_only_ms_p95": _pctile(display_end, 95),
        "display_schedule_note": "only cumulative inter-line gaps 150-600ms for local display; excludes model/API/parse time and is NOT end-to-end latency.",
        "hypothetical_direct_api_if_equal_T3": hypothetical,
        "direct_api_ttft_ms": None, "direct_api_full_ms": None, "android_e2e_ms": None,
        "status_direct_api": "UNVERIFIED/BLOCKED (0 paid API calls)",
        "status_android_e2e": "UNVERIFIED (no device/emulator run)",
        "note": "T3/OpenCode wall time includes CLI/agent startup/session overhead and is NOT direct DeepSeek API latency; direct API TTFT/full/cache/cost require separate approval.",
    }


def pick_method_by_mode(ev):
    out = {}
    for mode in ("single", "duo"):
        candidates = []
        for m in sorted({e["method"] for e in ev}):
            rs = [e for e in ev if e["mode"] == mode and e["method"] == m]
            if not rs:
                continue
            a = agg_basic(rs)
            score = (a.get("mean_rule_score_100") or 0) * (a.get("strict_parse_rate") or 0)
            candidates.append((score, m))
        candidates.sort(reverse=True)
        out[mode] = candidates[0][1] if candidates else "A"
    return out


def infer_event_strength(sc):
    ch = str(sc.get("screen", {}).get("recent_change") or "")
    u = sc.get("user_utterance")
    if u:
        return 2.0
    if any(k in ch for k in ["消えた", "出現", "崩落", "落下", "警告", "スピン", "伏兵", "急", "失敗", "攻撃", "倒れ", "爆発"]):
        return 1.5
    if "変化なし" in ch or sc.get("genre") == "quiet":
        return 0.3
    return 1.0


def long_session_simulation(ev, scs, out_dir):
    method_by_mode = pick_method_by_mode(ev)
    by_key = defaultdict(list)
    for e in ev:
        if e.get("strict_parse") and not e.get("timed_out"):
            by_key[(e["genre"], e["mode"], e["method"])].append(e)
    # fallback pool if a combo is missing
    fallback = defaultdict(list)
    for e in ev:
        if e.get("strict_parse") and not e.get("timed_out"):
            fallback[(e["genre"], e["mode"])].append(e)
    summary_path = out_dir / "LONG_SESSION_SUMMARY.csv"
    traces_path = out_dir / "LONG_SESSION_TRACES.jsonl"
    rows_out = []
    trace_emitted = 0
    for gi, genre in enumerate(ALL_GENRES):
        for mode in ("single", "duo"):
            method = method_by_mode[mode]
            pool = by_key.get((genre, mode, method)) or fallback.get((genre, mode)) or []
            if not pool:
                pool = [e for e in ev if e["mode"] == mode and e.get("strict_parse") and not e.get("timed_out")]
            if not pool:
                continue
            rng = random.Random(7000 + gi * 10 + (0 if mode == "single" else 1))
            for dur in DURATIONS_MIN:
                turns = int(round(dur * TURNS_PER_MIN))
                line_seen = Counter(); total_lines = 0; unique_lines = set()
                spoken_turns = 0; empty_turns = 0; user_turns = 0; user_reply_ok = 0
                calls_no_la = 0; tokens_no_la = 0; calls_la = 0; tokens_la = 0
                unused_la_tokens = 0; stale_displayed = 0; screen_resp = 0; screen_turns = 0
                gaps_ms = []; last_used = {}; repeat_hits = 0
                talk_streak = 0; max_talk_streak = 0; gate_suppressed = 0
                boundary_hits = 0; boundary_total = 0
                # sequence of scenario instances (replay pool, with replacement at virtual cadence)
                seq = []
                for t in range(turns + 1):
                    sc = rng.choice(pool)
                    seq.append(sc)
                prefetched = None  # (index, tokens, strength)
                for t in range(turns):
                    e = seq[t]
                    sc = next((s for s in scs.values() if s["id"] == e["scenario_id"]), None)
                    if sc is None:
                        continue
                    strength = infer_event_strength(sc)
                    is_user = bool(sc.get("user_utterance"))
                    if is_user:
                        user_turns += 1
                        if e.get("user_reply"):
                            user_reply_ok += 1
                    # device gate: suppress only quiet/no-change & no user when talk streak >=1
                    suppressible = (not is_user) and ("変化なし" in str(sc.get("screen", {}).get("recent_change")) or genre == "quiet") and talk_streak >= 1
                    lines = e.get("parsed_lines") or []
                    tok = int((e.get("tokens") or {}).get("total_accounted") or 0)
                    # no lookahead: call on every non-suppressed turn
                    displayed = []
                    if suppressible:
                        gate_suppressed += 1
                    else:
                        calls_no_la += 1; tokens_no_la += tok
                        displayed = lines
                    # lookahead: if prefetch exists and still valid (strength<=1 and not user and age<=2) use; else discard and call
                    used_prefetch = False
                    if prefetched is not None:
                        p_idx, p_tok, p_strength = prefetched
                        age = t - p_idx
                        if (not is_user) and (not suppressible) and strength <= 1.0 and p_strength <= 1.0 and age <= 2:
                            used_prefetch = True
                            displayed = lines
                        else:
                            unused_la_tokens += p_tok
                        prefetched = None
                    if not suppressible and not used_prefetch:
                        calls_la += 1; tokens_la += tok
                        displayed = lines
                    # prefetch next turn if stable current screen and no user, only if next is not user/strong
                    if prefetched is None and strength <= 1.0 and not is_user and t + 1 < turns:
                        nxt = seq[t + 1]
                        nsc = next((s for s in scs.values() if s["id"] == nxt["scenario_id"]), None)
                        if nsc is not None and not nsc.get("user_utterance") and infer_event_strength(nsc) <= 1.0:
                            ptok = int((nxt.get("tokens") or {}).get("total_accounted") or 0)
                            prefetched = (t, ptok, infer_event_strength(nsc))
                            calls_la += 1; tokens_la += ptok
                    if displayed:
                        spoken_turns += 1
                        talk_streak += 1
                        max_talk_streak = max(max_talk_streak, talk_streak)
                        screen_turns += 1
                        if e.get("screen_grounded"):
                            screen_resp += 1
                        plan_lines = displayed[:4]
                        for i, x in enumerate(plan_lines):
                            txt = x["text"]; total_lines += 1
                            if txt in unique_lines:
                                repeat_hits += 1
                            unique_lines.add(txt)
                            line_seen[txt] += 1
                            if i > 0:
                                gaps_ms.append(min(600, max(150, 120 + 12 * len(txt))))
                        boundary_total += 1
                    else:
                        empty_turns += 1; talk_streak = 0
                # style drift proxy between first and last 20% lines (lexicon share)
                seq_lines = []
                # recompute simple collected lines not stored; use pool sequence approximation via counts not available
                row = {
                    "genre": genre, "mode": mode, "duration_min": dur, "virtual_turns": turns,
                    "method_replayed": method,
                    "spoken_turns": spoken_turns, "empty_turns": empty_turns,
                    "utterances": total_lines, "unique_utterances": len(unique_lines),
                    "utterance_reuse_rate": round(repeat_hits / max(1, total_lines), 4),
                    "user_turns": user_turns, "user_reply_rate": round(user_reply_ok / max(1, user_turns), 4) if user_turns else None,
                    "screen_grounded_rate": round(screen_resp / max(1, screen_turns), 4),
                    "gate_suppressed_turns": gate_suppressed,
                    "api_calls_no_lookahead": calls_no_la, "tokens_no_lookahead": tokens_no_la,
                    "api_calls_lookahead": calls_la, "tokens_lookahead": tokens_la,
                    "unused_lookahead_tokens": unused_la_tokens,
                    "unused_lookahead_token_share": round(unused_la_tokens / max(1, tokens_la), 4),
                    "stale_displayed": stale_displayed, "max_talk_streak": max_talk_streak,
                    "display_gap_mean_ms": round(statistics.mean(gaps_ms), 1) if gaps_ms else None,
                    "note": "accelerated virtual replay of finite measured DeepSeek pool; NOT real-time live generation, NOT direct API, NOT Android E2E.",
                }
                rows_out.append(row)
                if trace_emitted < 22 and dur == 10:
                    traces_path.parent.mkdir(parents=True, exist_ok=True)
                    with open(traces_path, "a", encoding="utf-8") as tf:
                        tf.write(json.dumps({"genre": genre, "mode": mode, "duration_min": dur, "method": method,
                                             "turns": turns, "summary": row}, ensure_ascii=False) + "\n")
                    trace_emitted += 1
    # write CSV
    if rows_out:
        cols = list(rows_out[0].keys())
        with open(summary_path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows_out)
    total_min = sum(r["duration_min"] for r in rows_out)
    total_turns = sum(r["virtual_turns"] for r in rows_out)
    agg = {}
    for dur in DURATIONS_MIN:
        rs = [r for r in rows_out if r["duration_min"] == dur]
        def s(k): return sum((r.get(k) or 0) for r in rs)
        utt = s("utterances")
        agg[str(dur)] = {
            "sessions": len(rs), "virtual_turns": s("virtual_turns"), "spoken_turns": s("spoken_turns"), "empty_turns": s("empty_turns"),
            "utterances": utt, "utterance_reuse_rate": round(s("utterance_reuse_rate") * len(rs) / max(1, len(rs)), 4) if rs else None,
            "mean_reuse_rate": round(statistics.mean([r["utterance_reuse_rate"] for r in rs]), 4) if rs else None,
            "user_reply_rate": round(statistics.mean([r["user_reply_rate"] for r in rs if r["user_reply_rate"] is not None]), 4) if any(r["user_reply_rate"] is not None for r in rs) else None,
            "screen_grounded_rate_mean": round(statistics.mean([r["screen_grounded_rate"] for r in rs]), 4) if rs else None,
            "api_calls_no_lookahead": s("api_calls_no_lookahead"), "api_calls_lookahead": s("api_calls_lookahead"),
            "tokens_no_lookahead": s("tokens_no_lookahead"), "tokens_lookahead": s("tokens_lookahead"),
            "unused_lookahead_tokens": s("unused_lookahead_tokens"),
            "unused_lookahead_token_share": round(s("unused_lookahead_tokens") / max(1, s("tokens_lookahead")), 4),
            "gate_suppressed_turns": s("gate_suppressed_turns"),
            "max_talk_streak": max((r["max_talk_streak"] for r in rs), default=0),
        }
    return {
        "method_replayed_by_mode": method_by_mode,
        "simulated_virtual_hours_total": round(total_min / 60.0, 2),
        "simulated_virtual_turns_total": total_turns,
        "duration_summary": agg,
        "sessions": len(rows_out),
        "summary_csv": str(summary_path), "traces_jsonl": str(traces_path),
        "policy_note": "lookahead variant issues prefetch for stable next turn and counts discarded (unused) tokens when screen changes strongly or user interrupts; finite-pool replay means repetition/utterance reuse is a pool-size artifact and is reported as an upper bound, not a model defect estimate.",
        "note": "ACCELERATED SIMULATION ONLY. 10/30/60/180 min virtual time = 3 turns/min; no real-time waiting, no Android runtime, no direct DeepSeek API. 102.7 virtual hours across 11 genres x 2 modes x 4 durations.",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", nargs="+", default=[str(ROOT / "data" / "deepseek_raw.jsonl"), str(ROOT / "data" / "deepseek_extension.jsonl")])
    ap.add_argument("--scenarios", default=str(ROOT / "data" / "scenarios_a7.jsonl"))
    ap.add_argument("--out-dir", default=str(ROOT / "results"))
    args = ap.parse_args()
    out_dir = Path(args.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    scs = EV.load_scenarios(Path(args.scenarios))
    latest, dups = load_rows(args.raw)
    ev = evaluate_all(latest, scs)
    methods = sorted({e["method"] for e in ev})
    per_method = {}
    for m in methods:
        rs = [e for e in ev if e["method"] == m]
        a = agg_basic(rs)
        st = [e for e in rs if e.get("strict_parse") and not e.get("timed_out")]
        a["parse_failure_categories"] = build_failures_taxonomy(rs)["overall"]
        a["prompt_chars_mean"] = round(statistics.mean([e.get("prompt_chars") or 0 for e in rs]), 1)
        a["output_chars_mean"] = round(statistics.mean([len(e.get("assistant_text") or "") for e in rs]), 1)
        a["tokens_input_mean"] = round(statistics.mean([(e.get("tokens") or {}).get("input") or 0 for e in rs]), 1)
        a["tokens_output_mean"] = round(statistics.mean([(e.get("tokens") or {}).get("output") or 0 for e in rs]), 1)
        a["tokens_reasoning_mean"] = round(statistics.mean([(e.get("tokens") or {}).get("reasoning") or 0 for e in rs]), 1)
        a["cache_read_total"] = int(sum((e.get("tokens") or {}).get("cache_read") or 0 for e in rs))
        a["cache_write_total"] = int(sum((e.get("tokens") or {}).get("cache_write") or 0 for e in rs))
        a["natural"] = natural_dialogue(rs)
        valid_lines = sum(len(e.get("parsed_lines") or []) for e in st)
        toks = sum(int((e.get("tokens") or {}).get("total_accounted") or 0) for e in rs)
        a["valid_lines_total"] = valid_lines
        a["tokens_per_valid_line"] = round(toks / valid_lines, 1) if valid_lines else None
        a["calls_per_100_valid_lines"] = round(100 * len(rs) / valid_lines, 2) if valid_lines else None
        per_method[m] = a
    # pairwise wins/loss/ties on rule score across shared scenarios
    pairwise = {}
    for m1 in methods:
        for m2 in methods:
            if m1 == m2:
                continue
            w = l = t = 0
            d1 = {e["scenario_id"]: e for e in ev if e["method"] == m1}
            d2 = {e["scenario_id"]: e for e in ev if e["method"] == m2}
            for sid in set(d1) & set(d2):
                s1 = d1[sid].get("rule_score_100") or 0; s2 = d2[sid].get("rule_score_100") or 0
                if s1 > s2: w += 1
                elif s1 < s2: l += 1
                else: t += 1
            pairwise[f"{m1}_vs_{m2}"] = {"wins": w, "losses": l, "ties": t, "n": w + l + t}
    # by genre/mode aggregates
    by_genre = {}
    for g in ALL_GENRES:
        rs = [e for e in ev if e["genre"] == g]
        if rs:
            by_genre[g] = {"n": len(rs), **agg_basic(rs),
                           "by_method_score": {m: round(statistics.mean([e.get("rule_score_100") or 0 for e in rs if e["method"] == m]), 2) for m in sorted({e["method"] for e in rs})}}
    extra = {
        "schema": "engawa-a7-extra-analysis-v1",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "raw_files": args.raw, "duplicates_ignored": dups,
        "rows": len(ev), "scenarios_total": len(scs), "methods": methods,
        "note": "All generation metrics derive from actual OpenCode Go DeepSeek rows. Batching/cache/latency-hypothetical/long-session are SIMULATIONS or HYPOTHESES clearly labelled; NOT direct DeepSeek API, NOT human/independent evaluation, NOT Android E2E.",
        "per_method": per_method,
        "pairwise_rule_score": pairwise,
        "by_genre": by_genre,
        "failure_taxonomy": build_failures_taxonomy(ev),
        "natural_dialogue_overall": natural_dialogue(ev),
        "banter_overall": banter_metrics(ev),
        "banter_by_method": {m: banter_metrics([e for e in ev if e["method"] == m]) for m in methods},
        "single_duo_engine": single_duo_engine(ev),
        "api_optimization": api_optimization(ev, scs),
        "latency": latency_analysis(ev),
        "long_session": long_session_simulation(ev, scs, out_dir),
    }
    (out_dir / "a7_extra.json").write_text(json.dumps(extra, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A7_EXTRA_DONE", json.dumps({"rows": len(ev), "methods": methods,
        "best_method": max(per_method.items(), key=lambda kv: kv[1]["mean_rule_score_100"])[0] if per_method else None,
        "long_session_hours": extra["long_session"]["simulated_virtual_hours_total"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

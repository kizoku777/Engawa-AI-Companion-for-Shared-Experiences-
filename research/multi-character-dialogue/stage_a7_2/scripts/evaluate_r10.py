#!/usr/bin/env python3
"""Evaluate R10 (G19-R10-COMBINED-CONTRACT-001) measured generations.

Fail-closed: no repair, no tune; parse/contract failures count as failures in
both strict-contract and P1 user-addressing denominators. Reports first-attempt
and after-retry separately, plus separate format/response/banter/repetition/
persona-memory/token-latency metrics. Wall time is T3/OpenCode harness latency,
NOT direct-API latency.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import a72_core as C
import r10_prompts as RP

DATA = ROOT / "data"
OUT = ROOT / "results"


def now_jst():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def wilson(k: int, n: int, z: float = 1.959963984540054):
    if n <= 0:
        return {"k": k, "n": n, "rate": None, "ci95_low": None, "ci95_high": None}
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / denom
    return {"k": k, "n": n, "rate": round(p, 6), "ci95_low": round(max(0.0, center - half), 6),
            "ci95_high": round(min(1.0, center + half), 6)}


def load_jsonl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def parse_row_text(row, mode, condition):
    return RP.evaluate_output(row.get("assistant_text") or "", mode, condition, timed_out=bool(row.get("timed_out")))


def line_quality_metrics(lines, sc, raw_text, final_pass):
    """Separate banter/repetition/persona-memory/screen metrics from response."""
    texts = [x["text"] for x in lines]
    speakers = [x["speaker"] for x in lines]
    joined = " ".join(texts)
    if not final_pass:
        texts = []
        speakers = []
        joined = ""
    meta_markers = [m for m in C.META_MARKERS if m in (raw_text if final_pass else "") or m in joined]
    assistant_phrases = [p for p in C.ASSISTANT_PHRASES if p in joined]
    # repetition
    pair_rep = 0.0
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            pair_rep = max(pair_rep, C.overlap(texts[i], texts[j]))
    hist = sc.get("history") or []
    hist_rep = max([C.overlap(t, h) for t in texts for h in hist] or [0.0])
    repeat_flag = bool(texts) and (pair_rep >= 0.70 or hist_rep >= 0.80 or len(set(C.norm(t) for t in texts)) < len(texts))
    # screen grounding (refined proxy from core, line-based)
    evid_sources = [str(sc.get("screen", {}).get("observation") or ""),
                    str(sc.get("screen", {}).get("recent_change") or ""),
                    json.dumps(sc.get("screen", {}).get("hud") or {}, ensure_ascii=False),
                    " ".join(sc.get("history") or []),
                    " ".join(str(x) for x in (sc.get("evidence_keywords") or []))]
    evid_chars = set().union(*[C.content_chars(s) for s in evid_sources]) if evid_sources else set()
    line_chars = set().union(*[C.content_chars(t) for t in texts]) if texts else set()
    shared_screen = len(evid_chars & line_chars) >= 2 if texts else False
    screen_hit = bool(texts) and (any(k in joined for k in (sc.get("evidence_keywords") or [])) or
                                  C.overlap(joined, evid_sources[0]) >= 0.08 or shared_screen)
    # memory
    mem_texts = [str(m.get("text") or "") for m in (sc.get("memories") or [])]
    memory_used = bool(mem_texts and texts and any(C.overlap(t, m) >= 0.15 for t in texts for m in mem_texts))
    claim = bool(texts) and bool(re.search(r"前に|この前|さっき|覚えて|言ってた|話した|あの時|例の", joined))
    mem_claim_suspect = bool(claim and not any(C.overlap(joined, m) > 0.2 for m in mem_texts) and
                             not any(tok and tok in joined for m in mem_texts
                                     for tok in re.findall(r"[ぁ-んァ-ヶ一-龠]{3,}", m)[:3]))
    natural_end = bool(texts) and all(C.natural_sentence_end(t) for t in texts)
    question_end_rate = (sum(1 for t in texts if t.endswith(("？", "?"))) / len(texts)) if texts else 0.0
    duo_both = (len(set(speakers)) >= 2) if (sc["mode"] == "duo" and texts) else None
    # legacy banter component proxy (core.legacy_eval_row lines)
    meta_leak = bool(meta_markers or assistant_phrases)
    if sc["mode"] == "duo":
        banter_component = 25 if (texts and len(set(speakers)) >= 2 and not repeat_flag and not meta_leak) else (
            12 if (texts and len(set(speakers)) >= 1 and final_pass) else 0)
    else:
        banter_component = 25 if (natural_end and not repeat_flag and not meta_leak and final_pass) else (12 if final_pass else 0)
    return {
        "line_count": len(texts), "speakers_used": sorted(set(speakers)),
        "duo_both_speakers": duo_both, "pair_rep_max": round(pair_rep, 4),
        "hist_rep_max": round(hist_rep, 4), "repeat_flag": repeat_flag,
        "meta_leak": meta_leak, "meta_markers": meta_markers, "assistant_phrases": assistant_phrases,
        "natural_end_all": natural_end, "screen_hit": screen_hit,
        "memory_present": bool(mem_texts), "memory_used": memory_used,
        "memory_claim_suspect": mem_claim_suspect, "question_end_rate": round(question_end_rate, 4),
        "banter_component_proxy": banter_component,
    }


def summarize_condition(rows, scs, condition):
    """rows: list of per-scenario finalized dicts for one condition."""
    n = len(rows)
    if not n:
        return {"n": 0}
    a1_pass = sum(1 for x in rows if x["first_strict"] and not x["first_filler_only"])
    a1_strict = sum(1 for x in rows if x["first_strict"])
    final_strict = sum(1 for x in rows if x["final_strict"])
    final_pass = sum(1 for x in rows if x["final_pass"])
    retries = sum(1 for x in rows if x["retry_called"])
    retry_pass = sum(1 for x in rows if x["retry_called"] and x["final_pass"] and not x["first_pass"])
    # failure categories first-attempt and final
    first_cats = Counter(x["first_failure_category"] or "pass" for x in rows)
    final_cats = Counter(x["final_failure_category"] or "pass" for x in rows)
    # user response all rows
    user_rows = [x for x in rows if x.get("user_utterance")]
    p1_rows = [x for x in rows if x.get("user_priority") == "P1"]
    p0_rows = [x for x in rows if x.get("user_priority") == "P0"]
    p2_rows = [x for x in rows if x.get("user_priority") == "P2"]
    other_rows = [x for x in rows if x.get("user_priority") not in ("P0", "P1", "P2", None)]
    def user_summary(items):
        m = len(items)
        if not m:
            return {"n": 0, "responded": wilson(0, 0), "first_line": wilson(0, 0),
                    "responded_strict_only": wilson(0, 0), "echo_rate": None}
        strict_items = [x for x in items if x["final_pass"]]
        return {
            "n": m,
            "responded": wilson(sum(1 for x in items if x["user_responded"]), m),
            "first_line": wilson(sum(1 for x in items if x["user_first_line"]), m),
            "responded_strict_only": wilson(sum(1 for x in strict_items if x["user_responded"]), len(strict_items)),
            "first_line_strict_only": wilson(sum(1 for x in strict_items if x["user_first_line"]), len(strict_items)),
            "echo_rate": round(sum(1 for x in items if x["user_echo"]) / m, 4),
            "avg_strength": round(statistics.mean([x["user_strength"] for x in items]), 4),
        }
    # separate quality metrics over all rows (failed rows excluded by construction)
    duo_rows = [x for x in rows if x["mode"] == "duo"]
    duo_strict = [x for x in duo_rows if x["final_pass"]]
    mem_rows = [x for x in rows if x["quality"]["memory_present"]]
    tokens = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    for x in rows:
        for rw in x["call_rows"]:
            t = rw.get("tokens") or {}
            for k in tokens:
                tokens[k] += int(t.get(k) or 0)
    total_tokens = sum(tokens[k] for k in ("input", "output", "reasoning"))
    wall = [rw["wall_ms"] for x in rows for rw in x["call_rows"] if isinstance(rw.get("wall_ms"), (int, float))]
    wall_sorted = sorted(wall)
    def pct(vals, p):
        if not vals:
            return None
        return round(vals[min(len(vals) - 1, int(len(vals) * p))], 2)
    return {
        "n_scenes": n,
        "calls": sum(len(x["call_rows"]) for x in rows),
        "first_attempt_strict_parse": wilson(a1_strict, n),
        "first_attempt_contract_pass": wilson(a1_pass, n),
        "after_retry_strict_parse": wilson(final_strict, n),
        "after_retry_contract_pass": wilson(final_pass, n),
        "retry_called": retries,
        "retry_rate": round(retries / n, 4),
        "retry_success_count": retry_pass,
        "retry_success_given_retry": wilson(retry_pass, retries),
        "converted_failures_by_retry": retries - (n - final_pass) if final_pass <= n else None,
        "calls_per_scene": round(sum(len(x["call_rows"]) for x in rows) / n, 4),
        "first_attempt_failure_categories": dict(first_cats),
        "final_failure_categories": dict(final_cats),
        "format": {
            "mean_lines_final_pass": round(statistics.mean([x["quality"]["line_count"] for x in rows if x["final_pass"]] or [0]), 3),
            "code_fence_rate_any_attempt": round(sum(1 for x in rows if x["code_fence_any"]) / n, 4),
            "timeout_rate_any_attempt": round(sum(1 for x in rows if x["timeout_any"]) / n, 4),
        },
        "user_response": {
            "all_user_rows": user_summary(user_rows),
            "p1_all_rows": user_summary(p1_rows),
            "p0_all_rows": user_summary(p0_rows),
            "p2_all_rows": user_summary(p2_rows),
            "other_p5_p6_all_rows": user_summary(other_rows),
            "by_type": {t: user_summary([x for x in user_rows if x["user_type"] == t])
                        for t in sorted({x["user_type"] for x in user_rows})},
        },
        "banter_separate": {
            "duo_n": len(duo_rows), "duo_strict_n": len(duo_strict),
            "duo_both_speakers_rate_all_duo": round(sum(1 for x in duo_rows if x["quality"]["duo_both_speakers"]) / len(duo_rows), 4) if duo_rows else None,
            "duo_both_speakers_rate_strict": round(sum(1 for x in duo_strict if x["quality"]["duo_both_speakers"]) / len(duo_strict), 4) if duo_strict else None,
            "banter_component_proxy_mean_all": round(statistics.mean([x["quality"]["banter_component_proxy"] for x in rows]), 3),
        },
        "repetition_separate": {
            "repeat_flag_rate_all": round(sum(1 for x in rows if x["quality"]["repeat_flag"]) / n, 4),
            "pair_rep_mean": round(statistics.mean([x["quality"]["pair_rep_max"] for x in rows]), 4),
            "hist_rep_mean": round(statistics.mean([x["quality"]["hist_rep_max"] for x in rows]), 4),
            "question_end_rate_mean": round(statistics.mean([x["quality"]["question_end_rate"] for x in rows]), 4),
        },
        "persona_memory_separate": {
            "meta_leak_rate_all": round(sum(1 for x in rows if x["quality"]["meta_leak"]) / n, 4),
            "natural_end_all_rate": round(sum(1 for x in rows if x["quality"]["natural_end_all"]) / n, 4),
            "screen_hit_rate_all_strict": round(sum(1 for x in rows if x["final_pass"] and x["quality"]["screen_hit"]) / max(1, final_pass), 4),
            "memory_present_n": len(mem_rows),
            "memory_used_rate_when_present_strict": round(sum(1 for x in mem_rows if x["final_pass"] and x["quality"]["memory_used"]) / max(1, len(mem_rows)), 4) if mem_rows else None,
            "memory_claim_suspect_rate_all": round(sum(1 for x in rows if x["quality"]["memory_claim_suspect"]) / n, 4),
        },
        "tokens_and_harness_latency": {
            "total_tokens_accounted": total_tokens,
            "tokens_breakdown": tokens,
            "tokens_per_call": round(total_tokens / max(1, sum(len(x["call_rows"]) for x in rows)), 1),
            "tokens_per_scene": round(total_tokens / n, 1),
            "harness_wall_ms_p50": pct(wall_sorted, 0.50),
            "harness_wall_ms_p95": pct(wall_sorted, 0.95),
            "harness_wall_ms_mean": round(statistics.mean(wall), 2) if wall else None,
            "note": "OpenCode CLI wall time is harness latency, NOT direct-API TTFT/latency.",
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--holdout", default=str(DATA / "r10_holdout.jsonl"))
    ap.add_argument("--prompts", default=str(DATA / "r10_prompts_frozen.json"))
    ap.add_argument("--prereg", default=str(DATA / "r10_preregistration.json"))
    ap.add_argument("--generations", default=str(DATA / "r10_generations.jsonl"))
    ap.add_argument("--out", default=str(OUT / "r10_metrics.json"))
    args = ap.parse_args()

    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    if hashlib.sha256(Path(args.prompts).read_bytes()).hexdigest() != prereg["hashes"]["r10_prompts_frozen.json"]:
        raise SystemExit("FROZEN PROMPTS HASH MISMATCH")
    holdout = load_jsonl(args.holdout)
    scs = {r["id"]: r for r in holdout}
    frozen = json.loads(Path(args.prompts).read_text(encoding="utf-8"))
    gen_rows = load_jsonl(args.generations) if Path(args.generations).exists() else []
    latest = {r["call_id"]: r for r in gen_rows if r.get("call_id")}
    rows = list(latest.values())

    # integrity checks
    h_expected = prereg["holdout"]["sha256"]
    integrity = {
        "holdout_file_sha256": hashlib.sha256(Path(args.holdout).read_bytes()).hexdigest(),
        "holdout_hash_matches_prereg": hashlib.sha256(Path(args.holdout).read_bytes()).hexdigest() == h_expected,
        "total_calls": len(rows),
        "call_cap_300_ok": len(rows) <= 300,
        "prompt_hash_mismatches": 0, "unexpected_call_keys": 0,
        "retry_without_failed_first": 0, "retry_after_passing_first": 0,
        "multiple_retries": 0, "passing_first_with_retry": 0,
        "unknown_scenarios": 0, "recomputed_pass_mismatches": 0,
        "paid_api_calls": 0, "gpu_used": False,
    }
    by_cond_sid = defaultdict(lambda: defaultdict(dict))  # [condition][scenario_id][attempt] -> row
    for r in rows:
        cond, sid, att = r.get("condition"), r.get("scenario_id"), r.get("attempt")
        if sid not in scs or cond not in ("baseline", "combined") or att not in (1, 2):
            integrity["unexpected_call_keys"] += 1
            continue
        if att in by_cond_sid[cond][sid]:
            integrity["multiple_retries"] += 1
        by_cond_sid[cond][sid][att] = r
        # prompt hash check against frozen file
        key = "baseline" if (cond == "baseline" and att == 1) else ("combined" if att == 1 else "combined_retry")
        if r.get("prompt_sha256") != frozen["sha256"][sid][key]:
            integrity["prompt_hash_mismatches"] += 1
        ev = parse_row_text(r, scs[sid]["mode"], cond)
        if bool(ev["contract_pass"]) != bool(r.get("contract_pass")):
            integrity["recomputed_pass_mismatches"] += 1

    # retry policy checks
    combined_a1 = {sid: d[1] for sid, d in by_cond_sid["combined"].items() if 1 in d}
    combined_a2 = {sid: d[2] for sid, d in by_cond_sid["combined"].items() if 2 in d}
    for sid, a2 in combined_a2.items():
        a1 = combined_a1.get(sid)
        if a1 is None:
            integrity["retry_without_failed_first"] += 1
        else:
            ev1 = parse_row_text(a1, scs[sid]["mode"], "combined")
            if ev1["contract_pass"]:
                integrity["retry_after_passing_first"] += 1
    baseline_a1 = {sid: d[1] for sid, d in by_cond_sid["baseline"].items() if 1 in d}

    # Build per-scenario outcomes
    def build_outcome(sc, condition, a1, a2=None):
        sid = sc["id"]
        ev1 = parse_row_text(a1, sc["mode"], condition)
        first_pass = bool(ev1["contract_pass"])
        retry_called = a2 is not None
        if condition == "baseline":
            final_pass = first_pass
            final_ev = ev1
            final_row = a1
        else:
            if first_pass:
                final_pass = True
                final_ev = ev1
                final_row = a1
            elif a2 is not None:
                ev2 = parse_row_text(a2, sc["mode"], condition)
                final_pass = bool(ev2["contract_pass"])
                final_ev = ev2
                final_row = a2
            else:
                final_pass = False
                final_ev = ev1
                final_row = a1
        # Fail-closed: lines only count if final contract passes.
        lines = final_ev["lines"] if final_pass else []
        user_text = sc.get("user_utterance")
        if user_text:
            u = C.assess_user_response(lines, user_text)
            utype = C.classify_user_type(user_text)
            uprio = C.PRIORITY_BY_TYPE.get(utype, "P2")
        else:
            u = {"responded": False, "reply_first_line": False, "echo": False, "strength": 0.0}
            utype, uprio = None, None
        call_rows = [a1] + ([a2] if a2 is not None else [])
        q = line_quality_metrics(lines, sc, (final_row.get("assistant_text") or "") if final_pass else "", final_pass)
        return {
            "scenario_id": sid, "condition": condition, "mode": sc["mode"], "genre": sc["genre"],
            "r10_order": sc.get("r10_order"),
            "user_utterance": user_text, "user_type": utype, "user_priority": uprio,
            "first_strict": bool(ev1["strict_parse"]), "first_pass": first_pass,
            "first_filler_only": bool(ev1["filler_only"]),
            "first_failure_category": None if first_pass else (ev1["failure_category"] or "unknown"),
            "retry_called": retry_called,
            "retry_pass": bool(a2 is not None and final_pass and not first_pass),
            "retry_failure_category": (parse_row_text(a2, sc["mode"], condition)["failure_category"]
                                       if (a2 is not None and not final_pass) else None),
            "final_strict": bool(final_ev["strict_parse"]), "final_pass": final_pass,
            "final_failure_category": None if final_pass else (final_ev["failure_category"] or "unknown"),
            "final_texts": [x["text"] for x in lines], "final_speakers": [x["speaker"] for x in lines],
            "user_responded": bool(u["responded"]), "user_first_line": bool(u["reply_first_line"]),
            "user_echo": bool(u["echo"]), "user_strength": float(u["strength"]),
            "quality": q,
            "code_fence_any": any(bool(parse_row_text(r, sc["mode"], condition)["code_fence_present"]) for r in call_rows),
            "timeout_any": any(bool(r.get("timed_out")) for r in call_rows),
            "call_rows": call_rows,
        }

    outcomes = {"baseline": [], "combined": []}
    for sc in holdout:
        sid = sc["id"]
        if sid in baseline_a1:
            outcomes["baseline"].append(build_outcome(sc, "baseline", baseline_a1[sid]))
        if sid in combined_a1:
            outcomes["combined"].append(build_outcome(sc, "combined", combined_a1[sid], combined_a2.get(sid)))
    # sort by holdout order
    for cond in outcomes:
        outcomes[cond].sort(key=lambda x: x["r10_order"])

    combined_summary = summarize_condition(outcomes["combined"], scs, "combined")
    baseline_summary = summarize_condition(outcomes["baseline"], scs, "baseline")

    # Early stop gate on first 20 combined scenes
    first20 = [x for x in outcomes["combined"] if x["r10_order"] < 20]
    first20_p1 = [x for x in first20 if x["user_priority"] == "P1"]
    e_contract = wilson(sum(1 for x in first20 if x["final_pass"]), len(first20))
    e_p1 = wilson(sum(1 for x in first20_p1 if x["user_responded"]), len(first20_p1))
    early = {
        "schema": "engawa-a72-r10-early-stop-v1", "evaluated_at_jst": now_jst(),
        "scenes_evaluated": len(first20), "required_scenes": 20,
        "after_retry_contract_pass": e_contract, "p1_all_rows_addressed": e_p1,
        "thresholds": {"contract_below": 0.95, "p1_below": 0.90},
        "triggered": bool(len(first20) >= 20 and ((e_contract["rate"] is not None and e_contract["rate"] < 0.95)
                                                   or (e_p1["rate"] is not None and e_p1["rate"] < 0.90))),
        "decision": None,
    }
    if len(first20) < 20:
        early["decision"] = "in_progress_fewer_than_20"
    elif early["triggered"]:
        early["decision"] = "EARLY_STOP_NEGATIVE"
    else:
        early["decision"] = "CONTINUE_TO_FULL_HOLDOUT"

    # Full gate
    full_contract = combined_summary.get("after_retry_contract_pass", {})
    p1_gate = combined_summary.get("user_response", {}).get("p1_all_rows", {}).get("responded", {})
    n_comb = len(outcomes["combined"])
    gate = {
        "schema": "engawa-a72-r10-gate-v1", "evaluated_at_jst": now_jst(),
        "primary_experiment": "G19-R10-COMBINED-CONTRACT-001",
        "scenes_planned": 100, "scenes_evaluated": n_comb,
        "thresholds": {"after_retry_strict_contract_min": 0.995, "p1_user_addressing_all_rows_min": 0.98},
        "after_retry_strict_contract": full_contract,
        "p1_user_addressing_all_rows": p1_gate,
        "retry_rate": combined_summary.get("retry_rate"),
        "total_calls_all_conditions": len(rows),
        "combined_calls": combined_summary.get("calls"),
        "baseline_calls": baseline_summary.get("calls"),
        "early_stop": early,
        "criterion_contract_met": bool(full_contract.get("rate") is not None and full_contract["rate"] >= 0.995),
        "criterion_p1_met": bool(p1_gate.get("rate") is not None and p1_gate["rate"] >= 0.98),
        "gate_passed": False, "status": None,
    }
    if early["triggered"] and len(first20) >= 20 and n_comb < 100:
        gate["status"] = "NEGATIVE_EARLY_STOP_AFTER_20"
    elif n_comb < 100:
        gate["status"] = "INCOMPLETE_NOT_EVALUATED_FULL"
    else:
        gate["gate_passed"] = bool(gate["criterion_contract_met"] and gate["criterion_p1_met"])
        gate["status"] = "PASS_GATE_PROCEED_TO_VALIDATION_003" if gate["gate_passed"] else "NEGATIVE_GATE_NOT_MET"

    result = {
        "schema": "engawa-a72-r10-metrics-v1",
        "experiment_id": "G19-R10-COMBINED-CONTRACT-001",
        "evaluated_at_jst": now_jst(),
        "model": "opencode-go/deepseek-v4.1-flash",
        "policy": "OpenCode Go isolated research generation; paid direct API 0 calls/$0; GPU 0; no main merge; quality heuristic/unvalidated by humans",
        "integrity": integrity,
        "gate": gate,
        "early_stop": early,
        "conditions": {"baseline": baseline_summary, "combined": combined_summary},
        "comparison_same_scenes": {
            "n_baseline": len(outcomes["baseline"]), "n_combined": len(outcomes["combined"]),
            "baseline_after_retry_contract": baseline_summary.get("after_retry_contract_pass"),
            "combined_after_retry_contract": full_contract,
            "baseline_p1_all_rows": baseline_summary.get("user_response", {}).get("p1_all_rows", {}).get("responded"),
            "combined_p1_all_rows": p1_gate,
        },
        "notes": [
            "First-attempt and after-retry strict/contract rates are separate; retry is schema-only and occurs only after first-attempt contract failure.",
            "P1 user addressing denominator is all P1 user-utterance rows; parse/contract failures are counted as failures.",
            "Banter/repetition/persona-memory/format/response/token metrics are kept separate; all quality metrics are deterministic heuristics, not human ratings.",
            "Wall time is T3/OpenCode harness latency (includes CLI startup/agent), NOT direct DeepSeek API TTFT/latency.",
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "r10_gate.json").write_text(json.dumps(gate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "r10_early_stop.json").write_text(json.dumps(early, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "r10_cost_latency.json").write_text(json.dumps({
        "schema": "engawa-a72-r10-cost-latency-v1", "evaluated_at_jst": now_jst(),
        "paid_direct_api": {"calls": 0, "usd": 0.0, "note": "not called; separate owner approval required"},
        "gpu": {"used": False, "cu": 0.0},
        "baseline": baseline_summary.get("tokens_and_harness_latency"),
        "combined": combined_summary.get("tokens_and_harness_latency"),
        "note": "Token counts are from OpenCode step_finish events; wall time is harness latency, not direct API latency; no official direct-API billing was incurred.",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # per-row CSV
    cols = ["condition", "r10_order", "scenario_id", "mode", "genre", "user_type", "user_priority",
            "first_strict", "first_pass", "first_failure_category", "retry_called", "retry_pass",
            "final_strict", "final_pass", "final_failure_category", "line_count", "user_responded",
            "user_first_line", "user_echo", "user_strength", "repeat_flag", "duo_both_speakers",
            "meta_leak", "natural_end_all", "screen_hit", "memory_used", "memory_claim_suspect",
            "question_end_rate", "banter_component_proxy", "calls", "tokens_total",
            "wall_ms_sum", "final_texts"]
    with open(OUT / "r10_rows.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for cond in ("baseline", "combined"):
            for x in outcomes[cond]:
                calls = x["call_rows"]
                w.writerow({
                    "condition": cond, "r10_order": x["r10_order"], "scenario_id": x["scenario_id"],
                    "mode": x["mode"], "genre": x["genre"], "user_type": x["user_type"] or "",
                    "user_priority": x["user_priority"] or "", "first_strict": x["first_strict"],
                    "first_pass": x["first_pass"], "first_failure_category": x["first_failure_category"] or "",
                    "retry_called": x["retry_called"], "retry_pass": x["retry_pass"],
                    "final_strict": x["final_strict"], "final_pass": x["final_pass"],
                    "final_failure_category": x["final_failure_category"] or "",
                    "line_count": x["quality"]["line_count"], "user_responded": x["user_responded"],
                    "user_first_line": x["user_first_line"], "user_echo": x["user_echo"],
                    "user_strength": x["user_strength"], "repeat_flag": x["quality"]["repeat_flag"],
                    "duo_both_speakers": x["quality"]["duo_both_speakers"], "meta_leak": x["quality"]["meta_leak"],
                    "natural_end_all": x["quality"]["natural_end_all"], "screen_hit": x["quality"]["screen_hit"],
                    "memory_used": x["quality"]["memory_used"],
                    "memory_claim_suspect": x["quality"]["memory_claim_suspect"],
                    "question_end_rate": x["quality"]["question_end_rate"],
                    "banter_component_proxy": x["quality"]["banter_component_proxy"],
                    "calls": len(calls),
                    "tokens_total": sum(int((r.get("tokens") or {}).get("total_accounted") or 0) for r in calls),
                    "wall_ms_sum": round(sum(float(r.get("wall_ms") or 0) for r in calls), 2),
                    "final_texts": " / ".join(x["final_texts"]),
                })
    # examples: failures and P1 misses
    examples = {
        "combined_failures": [x for x in outcomes["combined"] if not x["final_pass"]][:20],
        "combined_retry_converted": [x for x in outcomes["combined"] if x["retry_called"] and x["final_pass"]][:20],
        "combined_p1_misses": [x for x in outcomes["combined"] if x["user_priority"] == "P1" and not x["user_responded"]][:20],
        "baseline_failures": [x for x in outcomes["baseline"] if not x["final_pass"]][:20],
    }
    slim = {}
    for k, arr in examples.items():
        slim[k] = [{kk: x[kk] for kk in ("scenario_id", "r10_order", "mode", "user_utterance", "user_type",
                                         "user_priority", "first_pass", "retry_called", "retry_pass",
                                         "final_pass", "final_failure_category", "final_texts")} for x in arr]
    (OUT / "r10_examples.json").write_text(json.dumps(slim, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("R10_EVAL_DONE", json.dumps({
        "integrity": {k: v for k, v in integrity.items() if k not in ("holdout_file_sha256",)},
        "early": {"n": early["scenes_evaluated"], "contract": e_contract, "p1": e_p1,
                  "triggered": early["triggered"], "decision": early["decision"]},
        "combined": {k: combined_summary.get(k) for k in ("n_scenes", "calls", "first_attempt_strict_parse",
                                                            "first_attempt_contract_pass", "after_retry_strict_parse",
                                                            "after_retry_contract_pass", "retry_called", "retry_rate")},
        "baseline": {k: baseline_summary.get(k) for k in ("n_scenes", "calls", "first_attempt_strict_parse",
                                                           "first_attempt_contract_pass", "after_retry_contract_pass")},
        "gate": {"status": gate["status"], "passed": gate["gate_passed"]},
    }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

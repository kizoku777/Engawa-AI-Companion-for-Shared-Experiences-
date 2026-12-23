#!/usr/bin/env python3
"""Stage A7.2 Phase 2: user-response measurement audit + new U-priority results."""
from __future__ import annotations
import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
import a72_core as C
import a72_user_arbiter as U

OUT = ROOT / "results"


def analyze_rows(rows, scs, source):
    out = []
    for r in rows:
        sid = r.get("scenario_id"); method = r.get("method")
        sc = scs.get(sid)
        if not sc or not sc.get("user_utterance"):
            continue
        pars = C.canonical_parse(r, sc["mode"])
        leg = C.legacy_eval_row(r, sc)
        ref = C.assess_user_response(pars["lines"], sc["user_utterance"])
        out.append({
            "scenario_id": sid, "method": method, "mode": sc["mode"], "genre": sc["genre"], "source": source,
            "user_utterance": sc["user_utterance"], "user_type": ref["user_type"], "priority": ref["priority"],
            "question_subtype": ref.get("question_subtype"),
            "strict_parse": pars["strict_parse"], "parse_error": pars.get("error"),
            "legacy_reply": bool(leg.get("user_reply")), "legacy_echo": bool(leg.get("user_echo")),
            "refined_reply": bool(ref["responded"]), "refined_first_line": bool(ref["reply_first_line"]),
            "refined_echo": bool(ref["echo"]), "line_count": pars["line_count"],
            "texts": [x["text"] for x in pars["lines"]],
            "tokens_total": int((r.get("tokens") or {}).get("total_accounted") or 0),
            "wall_ms": r.get("wall_ms"),
        })
    return out


def summarize(items):
    def rate(n, d): return round(n / d, 4) if d else None
    n = len(items)
    if not n:
        return {"n": 0}
    strict = [x for x in items if x["strict_parse"]]
    duo_strict = [x for x in strict if x["mode"] == "duo"]
    return {
        "n": n,
        "legacy_reply_rate": rate(sum(1 for x in items if x["legacy_reply"]), n),
        "refined_reply_rate": rate(sum(1 for x in items if x["refined_reply"]), n),
        "refined_first_line_rate": rate(sum(1 for x in items if x["refined_first_line"]), n),
        "strict_parse_rate": rate(sum(1 for x in items if x["strict_parse"]), n),
        "strict_and_refined_reply_rate": rate(sum(1 for x in items if x["strict_parse"] and x["refined_reply"]), n),
        "strict_and_legacy_reply_rate": rate(sum(1 for x in items if x["strict_parse"] and x["legacy_reply"]), n),
        "legacy_reply_rate_strict_only": rate(sum(1 for x in strict if x["legacy_reply"]), len(strict)),
        "refined_reply_rate_strict_only": rate(sum(1 for x in strict if x["refined_reply"]), len(strict)),
        "strict_n": len(strict),
        "duo_strict_n": len(duo_strict),
        "duo_strict_legacy_reply_rate": rate(sum(1 for x in duo_strict if x["legacy_reply"]), len(duo_strict)),
        "duo_strict_refined_reply_rate": rate(sum(1 for x in duo_strict if x["refined_reply"]), len(duo_strict)),
        "legacy_hit_refined_miss": sum(1 for x in items if x["legacy_reply"] and not x["refined_reply"]),
        "legacy_miss_refined_hit": sum(1 for x in items if (not x["legacy_reply"]) and x["refined_reply"]),
        "legacy_miss_refined_hit_rate": rate(sum(1 for x in items if (not x["legacy_reply"]) and x["refined_reply"]), n),
        "echo_rate": rate(sum(1 for x in items if x["refined_echo"]), n),
        "empty_or_parse_fail": sum(1 for x in items if not x["strict_parse"]),
    }


def main():
    scs = C.load_scenarios()
    scs_user = C.load_scenarios(str(ROOT / "data" / "scenarios_a72_user.jsonl")) if (ROOT / "data" / "scenarios_a72_user.jsonl").exists() else scs
    a7_rows = list(C.load_a7_unique_rows().values())
    a7_items = analyze_rows(a7_rows, scs, "A7_existing")
    # new U rows (latest per scenario)
    u_rows_map = {}
    for r in C.load_jsonl(ROOT / "data" / "deepseek_user_priority.jsonl"):
        if r.get("scenario_id") and r.get("method"):
            u_rows_map[(r["scenario_id"], r.get("method"))] = r
    u_rows = list(u_rows_map.values())
    u_items = analyze_rows(u_rows, scs_user, "A7.2_U")
    existing_ids = {r["id"] for r in scs_user.values() if r["id"] in scs}
    u_existing = [x for x in u_items if x["scenario_id"] in existing_ids]
    u_critical = [x for x in u_items if x["scenario_id"] not in existing_ids]

    # A7 baseline on same 52 existing user scenarios (all methods A-H)
    base_items = [x for x in a7_items if x["scenario_id"] in existing_ids]
    # best A7 methods by refined reply? provide by method
    by_type = {}
    for t in sorted({x["user_type"] for x in a7_items}):
        by_type[t] = summarize([x for x in a7_items if x["user_type"] == t])
    by_priority = {p: summarize([x for x in a7_items if x["priority"] == p]) for p in sorted({x["priority"] for x in a7_items})}
    by_mode = {m: summarize([x for x in a7_items if x["mode"] == m]) for m in ("single", "duo")}
    by_method = {}
    for m in sorted({x["method"] for x in a7_items}):
        by_method[m] = summarize([x for x in a7_items if x["method"] == m])
    # explicit P1 response (question/call/correction/topic)
    p1 = [x for x in a7_items if x["priority"] == "P1"]
    # arbiter decisions on actual A7 user types and controlled cases
    arb = U.UserTurnArbiter()
    case_results = []
    for c in C.load_user_priority_cases():
        d = arb.decide(c["user_utterance"])
        case_results.append({"case_id": c["case_id"], "utterance": c["user_utterance"], "expected_type": c["expected_type"],
                             "classified_type": d.user_type, "priority": d.priority, "action": d.action,
                             "respond_required": d.respond_required, "cancel_prefetch": d.cancel_prefetch,
                             "max_lines": d.max_lines, "suppress_api_call": d.suppress_api_call})
    # examples of old-miss -> refined-hit and misses
    examples_miss_old_hit_new = []
    for x in a7_items:
        if (not x["legacy_reply"]) and x["refined_reply"] and x["strict_parse"] and len(examples_miss_old_hit_new) < 12:
            examples_miss_old_hit_new.append({k: x[k] for k in ["scenario_id", "method", "mode", "user_utterance", "user_type", "priority", "texts", "legacy_reply", "refined_reply"]})
    examples_p1_misses = []
    for x in a7_items:
        if x["priority"] == "P1" and x["strict_parse"] and not x["refined_first_line"] and len(examples_p1_misses) < 12:
            examples_p1_misses.append({k: x[k] for k in ["scenario_id", "method", "mode", "user_utterance", "user_type", "question_subtype", "texts", "legacy_reply", "refined_reply"]})

    # U summary split
    u_sum = summarize(u_items)
    u_existing_sum = summarize(u_existing)
    u_critical_sum = summarize(u_critical)
    u_existing_p1 = summarize([x for x in u_existing if x["priority"] == "P1"])
    u_existing_p2 = summarize([x for x in u_existing if x["priority"] == "P2"])
    # per-type new U
    u_by_type = {}
    for t in sorted({x["user_type"] for x in u_items}):
        u_by_type[t] = summarize([x for x in u_items if x["user_type"] == t])
    # critical case details (P0 stop ack etc)
    crit_details = []
    for x in u_critical:
        crit_details.append({k: x[k] for k in ["scenario_id", "user_utterance", "user_type", "priority", "strict_parse", "line_count", "texts", "refined_reply", "refined_first_line"]})
    # stop request ack check
    stop_items = [x for x in u_critical if x["user_type"] == "stop_request"]
    stop_ack = 0
    for x in stop_items:
        joined = " ".join(x["texts"])
        if any(k in joined for k in ["わかった", "分かった", "了解", "やめる", "止ま", "ごめん", "静か", "休", "大丈夫", "はーい", "はい"]):
            stop_ack += 1
    ambient_items = [x for x in u_critical if x["user_type"] in ("others_conversation", "game_audio", "video_line")]
    result = {
        "schema": "engawa-a72-user-response-v1",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "measurement_audit": {
            "legacy_rule": "Stage A7 evaluate_a7 user_reply heuristic: first-line exact/0.15 2gram overlap OR compact 0.4 char overlap OR '？' in first line OR starts with 7 canned tokens; denominator = all rows with user_present (regardless of user utterance type).",
            "denominator_note": "A7 55.9% reported over all user rows mixes direct questions, impressions, short backchannels, ambient etc; it is not explicit-question accuracy.",
            "refined_rule": "Type-aware deterministic heuristic: classify 15 user types/priorities, check direct answer shape/first-line cue for P0/P1, reaction/continuation for P2, no forced answer for ambient/misrecognition. Still heuristic, NOT human/LLM truth.",
        },
        "a7_existing_all": summarize(a7_items),
        "a7_existing_by_type": by_type,
        "a7_existing_by_priority": by_priority,
        "a7_existing_by_mode": by_mode,
        "a7_existing_by_method": by_method,
        "a7_existing_p1_direct": summarize(p1),
        "a7_user_row_counts": {"total_user_rows": len(a7_items), "scenarios_with_user": len({x["scenario_id"] for x in a7_items}), "by_method": dict(Counter(x["method"] for x in a7_items))},
        "new_u_overall": u_sum,
        "new_u_existing52": u_existing_sum,
        "new_u_existing52_p1": u_existing_p1,
        "new_u_existing52_p2": u_existing_p2,
        "new_u_critical9": u_critical_sum,
        "new_u_by_type": u_by_type,
        "new_u_critical_details": crit_details,
        "new_u_stop_ack_count": stop_ack, "new_u_stop_n": len(stop_items),
        "new_u_ambient_n": len(ambient_items),
        "arbiter_controlled_cases": {"n": len(case_results), "all_classified_expected": all(c["classified_type"] == c["expected_type"] for c in case_results),
                                      "rows": case_results},
        "examples_legacy_miss_refined_hit": examples_miss_old_hit_new,
        "examples_p1_misses": examples_p1_misses,
        "notes": [
            "A7 existing rows are from actual DeepSeek generations (OpenCode Go, research-only); new U rows are stage_a7_2 actual DeepSeek generations with U_user_priority prompt.",
            "No human or independent LLM judge was run; response quality/attribution remains UNVALIDATED beyond these heuristics.",
            "A7 existing user scenarios contain no stop/cancel request and no ambient/other-person/video inputs; the 9 new critical cases cover those types for arbiter/generation testing.",
        ],
    }
    (OUT / "user_response_analysis.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # CSV by type
    with open(OUT / "user_response_by_type.csv", "w", encoding="utf-8", newline="") as f:
        cols = ["dataset", "user_type", "priority", "n", "legacy_reply_rate", "refined_reply_rate", "refined_first_line_rate", "strict_parse_rate", "strict_and_refined_reply_rate", "echo_rate", "legacy_miss_refined_hit"]
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for t, s in by_type.items():
            w.writerow({"dataset": "A7_existing_all", "user_type": t, "priority": C.PRIORITY_BY_TYPE.get(t, ""), **{k: s.get(k) for k in cols[3:]}})
        for t, s in u_by_type.items():
            w.writerow({"dataset": "A7.2_U_new", "user_type": t, "priority": C.PRIORITY_BY_TYPE.get(t, ""), **{k: s.get(k) for k in cols[3:]}})
    print("A72_USER_ANALYSIS_DONE", json.dumps({
        "a7_user_rows": len(a7_items), "a7_legacy_rate": result["a7_existing_all"]["legacy_reply_rate"],
        "a7_refined_rate": result["a7_existing_all"]["refined_reply_rate"],
        "a7_p1_legacy": result["a7_existing_p1_direct"]["legacy_reply_rate"],
        "a7_p1_refined": result["a7_existing_p1_direct"]["refined_reply_rate"],
        "new_u_rows": len(u_items), "new_u_strict": u_sum.get("strict_parse_rate"), "new_u_refined": u_sum.get("refined_reply_rate"),
        "new_u_p1_refined": u_existing_p1.get("refined_reply_rate"), "new_u_p2_refined": u_existing_p2.get("refined_reply_rate"),
        "new_u_critical_n": len(u_critical), "stop_ack": stop_ack, "stop_n": len(stop_items),
        "arbiter_all": result["arbiter_controlled_cases"]["all_classified_expected"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

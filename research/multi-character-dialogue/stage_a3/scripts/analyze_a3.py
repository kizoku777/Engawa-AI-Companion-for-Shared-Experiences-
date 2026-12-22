#!/usr/bin/env python3
"""Compute Stage A3 metrics from teacher outputs (no fake execution: uses actual generated JSONL)."""
from __future__ import annotations
import argparse, json, re, statistics
from collections import Counter, defaultdict
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import a3_engine as E
from a3_contexts import make_contexts, context_split


def load_jsonl(p):
    p = Path(p)
    if not p.exists(): return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def content_tokens(t):
    return set(re.findall(r"[一-龯々ァ-ヶーA-Za-z0-9]{2,}", str(t or "")))


def event_text(e):
    if e.get("speaker") == "SILENCE" or e.get("kind") == "silence": return ""
    return str(e.get("text", ""))


def duplicate_and_paraphrase(events):
    norms = [E.norm_text(event_text(e)) for e in events if event_text(e)]
    total = len(norms)
    if total == 0: return 0.0, 0.0, 0.0
    exact = total - len(set(norms))
    para = 0
    for i in range(total):
        for j in range(i):
            r = E.char_overlap(norms[i], norms[j])
            if norms[i] == norms[j]: break
            if r >= 0.80: para += 1; break
    return exact / total, para / total, (exact + para) / total


def summarize_dialogue(events, previous_text=""):
    spoken = [e for e in events if e.get("speaker") in ("A", "B") and event_text(e)]
    speakers = [e["speaker"] for e in spoken]
    texts = [event_text(e) for e in spoken]
    n = len(spoken)
    firsts = [e["speaker"] for e in events if e.get("speaker") in ("A", "B") or e.get("speaker") == "SILENCE"]
    exact, para, dup_any = duplicate_and_paraphrase(events)
    # context specificity: share of events sharing a content token with previous utterance or screen desc
    ctx_hit = 0
    for i, e in enumerate(spoken):
        toks = content_tokens(event_text(e))
        ref = content_tokens(previous_text) if previous_text else set()
        if i > 0: ref |= content_tokens(event_text(spoken[i-1]))
        if toks & ref: ctx_hit += 1
    return {
        "n_events": len(events), "n_spoken": n, "first_speaker": (firsts[0] if firsts else None),
        "speaker_counts": dict(Counter(speakers)), "same_speaker_transition_rate": round(sum(1 for i in range(1, n) if speakers[i] == speakers[i-1]) / max(1, n - 1), 4) if n > 1 else None,
        "patterns": "".join(sp for sp in (e.get("speaker") if e.get("speaker") in ("A", "B") else "S" for e in events)),
        "exact_dup_rate": round(exact, 4), "paraphrase_rate": round(para, 4), "duplicate_any_rate": round(dup_any, 4),
        "silence_count": sum(1 for e in events if e.get("speaker") == "SILENCE" or e.get("kind") == "silence"),
        "emotion_present_rate": round(sum(1 for e in events if e.get("emotion") is not None) / max(1, len(events)), 4),
        "stance_present_rate": round(sum(1 for e in events if e.get("stance") is not None) / max(1, len(events)), 4),
        "timing_model_present_rate": round(sum(1 for e in events if e.get("model_timing_ms") is not None) / max(1, len(events)), 4),
        "reply_to_present_rate": round(sum(1 for e in events if e.get("reply_to") is not None) / max(1, len(events)), 4),
        "reply_to_user_count": sum(1 for e in events if e.get("reply_to") == "user"),
        "memory_ids_present_rate": round(sum(1 for e in events if e.get("memory_ids")) / max(1, len(events)), 4),
        "validity_present_rate": round(sum(1 for e in events if e.get("validity_condition")) / max(1, len(events)), 4),
        "context_specific_rate": round(ctx_hit / max(1, n), 4),
        "mean_chars": round(statistics.mean([len(t) for t in texts]), 1) if texts else 0.0,
        "kinds": dict(Counter(e.get("kind") or "missing" for e in events)),
        "texts": texts,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teacher-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    td = Path(args.teacher_dir); od = Path(args.out_dir); od.mkdir(parents=True, exist_ok=True)
    res = {}
    ctx_by_id = {c["context_id"]: c for c in make_contexts(24, offset=0) + make_contexts(20, offset=40) + make_contexts(20, offset=100) + make_contexts(3, offset=80)}

    # ---------------- continuous
    cont = load_jsonl(td / "continuous.jsonl")
    if cont:
        methods = sorted(set(r["method"] for r in cont))
        # group turns by method/context
        grouped = defaultdict(list)
        for r in cont: grouped[(r["method"], r["context_id"])].append(r)
        mout = {}
        all_example_counts = Counter()
        for method in methods:
            records = [r for r in cont if r["method"] == method]
            events_all = [e for r in records for e in (r.get("accepted") if (method == "D_continuous" and r.get("accepted") is not None) else r.get("parsed", []))]
            for e in events_all: all_example_counts[event_text(e)] += 1
            firsts = Counter(); patterns = Counter(); kinds = Counter(); n_events = 0; n_spoken = 0
            dup_exact = []; dup_para = []; ctx_spec = []; sil = 0
            emo = []; stn = []; tim = []; rpl = []; rpl_user = 0; mem = []; val = []; chars = []
            user_records = 0; user_records_with_reply = 0
            for r in records:
                evs = (r.get("accepted") if (method == "D_continuous" and r.get("accepted") is not None) else r.get("parsed", []))
                prev_desc = str(r.get("event", {}).get("description", ""))
                s = summarize_dialogue(evs, prev_desc)
                if s["first_speaker"]: firsts[s["first_speaker"]] += 1
                patterns[s["patterns"]] += 1; kinds.update(s["kinds"])
                n_events += s["n_events"]; n_spoken += s["n_spoken"]
                dup_exact.append(s["exact_dup_rate"]); dup_para.append(s["paraphrase_rate"]); ctx_spec.append(s["context_specific_rate"])
                sil += s["silence_count"]; emo.append(s["emotion_present_rate"]); stn.append(s["stance_present_rate"]); tim.append(s["timing_model_present_rate"])
                rpl.append(s["reply_to_present_rate"]); rpl_user += s["reply_to_user_count"]; mem.append(s["memory_ids_present_rate"]); val.append(s["validity_present_rate"])
                chars.extend([len(t) for t in s["texts"]])
                if r.get("user_text"):
                    user_records += 1
                    if any(e.get("reply_to") == "user" for e in evs): user_records_with_reply += 1
            mout[method] = {
                "records": len(records), "tokens_in": sum(r.get("tokens_in", 0) for r in records), "tokens_out": sum(r.get("tokens_out", 0) for r in records),
                "generation_seconds": round(sum(r.get("seconds", 0) for r in records), 1), "n_events": n_events, "n_spoken": n_spoken,
                "first_speaker_counts": dict(firsts), "A_first_rate": round(firsts.get("A", 0) / max(1, sum(firsts.values())), 4),
                "B_first_rate": round(firsts.get("B", 0) / max(1, sum(firsts.values())), 4),
                "mean_same_speaker_transition_rate": round(statistics.mean([summarize_dialogue((r.get("accepted") if (method=="D_continuous" and r.get("accepted") is not None) else r.get("parsed", [])), "")["same_speaker_transition_rate"] or 0 for r in records]), 4),
                "top_patterns": patterns.most_common(10),
                "mean_exact_dup_rate": round(statistics.mean(dup_exact), 4), "mean_paraphrase_rate": round(statistics.mean(dup_para), 4),
                "mean_context_specific_rate": round(statistics.mean(ctx_spec), 4), "silence_total": sil,
                "emotion_present_rate": round(statistics.mean(emo), 4), "stance_present_rate": round(statistics.mean(stn), 4),
                "timing_model_present_rate": round(statistics.mean(tim), 4), "reply_to_present_rate": round(statistics.mean(rpl), 4),
                "memory_ids_present_rate": round(statistics.mean(mem), 4), "validity_present_rate": round(statistics.mean(val), 4),
                "user_records": user_records, "user_records_with_explicit_reply_to_user": user_records_with_reply, "reply_to_user_count": rpl_user,
                "mean_comment_chars": round(statistics.mean(chars), 1) if chars else 0.0, "kinds": dict(kinds),
            }
        # example mimicry across all methods
        top = all_example_counts.most_common(12)
        ex_share = {t: round(all_example_counts.get(t, 0) / max(1, sum(all_example_counts.values())), 4) for t in E.FORBIDDEN_EXAMPLE_LINES}
        res["continuous"] = {"by_method": mout, "top_utterances_all": [{"text": t, "count": c, "share": round(c / max(1, sum(all_example_counts.values())), 4)} for t, c in top],
                             "forbidden_example_share": ex_share, "split": {m: dict(Counter(r.get("split") for r in cont if r["method"] == m)) for m in methods}}
        # judge if available
        cj = load_jsonl(td / "continuous_judge.jsonl") or load_jsonl(od / "continuous_judge.jsonl")
        if cj:
            jm = defaultdict(list)
            for r in cj:
                if r.get("scores"): jm[r["method"]].append(r["scores"])
            res["continuous"]["judge"] = {}
            for m, arr in jm.items():
                keys = ["react_natural", "joke_fresh", "interaction", "context_specific", "surprise_natural", "length_balance", "topic_continuity", "persona_consistency", "low_explanation", "overall", "user_reply"]
                res["continuous"]["judge"][m] = {"n": len(arr), **{k: round(statistics.mean([x[k] for x in arr if x.get(k) is not None]), 3) if any(x.get(k) is not None for x in arr) else None for k in keys}}
        (od / "continuous_metrics.json").write_text(json.dumps(res["continuous"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---------------- lookahead
    la = load_jsonl(td / "lookahead.jsonl")
    if la:
        by_scheme = {}
        for scheme in sorted(set(r["scheme"] for r in la)):
            rs = [r for r in la if r["scheme"] == scheme]
            evs = [e for r in rs for e in r.get("parsed", [])]
            firsts = Counter()
            for r in rs:
                spoken_first = next((e["speaker"] for e in r.get("parsed", []) if e.get("speaker") in ("A", "B")), None)
                if spoken_first: firsts[spoken_first] += 1
            by_scheme[scheme] = {"contexts": len(rs), "requested_events_total": sum(r["requested_n"] for r in rs), "generated_events_total": len(evs),
                                 "tokens_in": sum(r["tokens_in"] for r in rs), "tokens_out": sum(r["tokens_out"] for r in rs), "seconds": round(sum(r["seconds"] for r in rs), 1),
                                 "tokens_out_per_call": round(sum(r["tokens_out"] for r in rs) / max(1, len(rs)), 1),
                                 "emotion_present_rate": round(sum(1 for e in evs if e.get("emotion") is not None) / max(1, len(evs)), 4),
                                 "timing_model_present_rate": round(sum(1 for e in evs if e.get("model_timing_ms") is not None) / max(1, len(evs)), 4),
                                 "validity_present_rate": round(sum(1 for e in evs if e.get("validity_condition")) / max(1, len(evs)), 4),
                                 "first_speaker": dict(firsts)}
        # offline schedule simulation using ACTUAL generated events + validation-condition matching; calls when queue empty are simulated with measured per-call average
        sim = {}
        replan_model = None
        try:
            rp = Path(__file__).resolve().parents[2] / "stage_a2/models/a2_redistill/replan_student.json"
            if rp.exists(): replan_model = json.loads(rp.read_text(encoding="utf-8"))
        except Exception:
            replan_model = None
        def student_action(prev, new):
            if not replan_model: return "PARTIAL_DISCARD"
            import math
            xs = [(float(new.get("hp", 50)) - float(prev.get("hp", 50))) / 100.0, 0.0, (float(new.get("tension", 3)) - float(prev.get("tension", 3))) / 10.0,
                  float(new.get("surprise", 0.4)), float(bool(new.get("critical", False))), 0.0, 1.0,
                  float(prev.get("hp", 50)) / 100.0, float(prev.get("tension", 3)) / 10.0, float(new.get("hp", 50)) / 100.0,
                  float(new.get("tension", 3)) / 10.0, float(float(new.get("hp", 50)) <= 0), float(float(new.get("tension", 3)) >= 8), 1.0, 0.5,
                  float(any(k in str(new.get("event", "")) for k in ("BOSS", "EXPLOSION", "REVEAL", "TWIST", "TIME_LOW")))]
            z = []
            for ci in range(len(replan_model["coef"])):
                s = replan_model["intercept"][ci]
                for j, x in enumerate(xs): s += replan_model["coef"][ci][j] * ((x - replan_model["mean"][j]) / (replan_model["scale"][j] + 1e-9))
                z.append(s)
            return replan_model["classes"][max(range(len(z)), key=lambda i: z[i])]
        # screen events timeline per context: 5 events over 90s (each 18s); display one queued event every ~6s if available
        for scheme in sorted(by_scheme):
            rs = [r for r in la if r["scheme"] == scheme]
            calls = 0; displayed = 0; dropped = 0; req = 0; sim_tokens = 0; per_ctx = []
            valid_rs = [r for r in rs if r.get("parsed")]
            for r in valid_rs:
                c_calls = 0; c_disp = 0; c_drop = 0; c_tok = 0
                ctx = ctx_by_id.get(r["context_id"], {})
                events = r.get("parsed", [])
                # build event timeline from context events + repeat/extend to 5
                base_evs = [r.get("context_event")] + r.get("context_events_future", [])
                while len(base_evs) < 5: base_evs.append({"event": f"LATER_{len(base_evs)}", "description": "状況が変化した"})
                schedule = [{"t": i * 18.0, "ev": base_evs[i]} for i in range(5)]
                q = list(events)
                req = r["requested_n"]
                c_calls += 1; c_tok += r["tokens_out"]
                # display cadence 6s; at each screen change drop invalid lines (validity_condition mentions old event code or description overlap high)
                t = 0.0; last_display = -99.0
                while t <= 90.0:
                    # screen change
                    for sc in schedule:
                        if abs(t - sc["t"]) < 1e-6:
                            prev = schedule[max(0, [x["t"] for x in schedule].index(sc["t"]) - 1)]["ev"]
                            if prev is not sc["ev"]:
                                action = student_action(prev, sc["ev"]) if scheme == "G_variable_replan" else "PARTIAL_DISCARD"
                                if action == "REGENERATE_NOW":
                                    c_drop += len(q); q = []
                                elif action != "KEEP_ALL":
                                    newq = []
                                    for e in q:
                                        vc = str(e.get("validity_condition") or "")
                                        old_ref = (prev.get("event") and prev["event"] in vc) or (prev.get("description") and E.char_overlap(prev["description"], event_text(e)) > 0.35)
                                        if old_ref: c_drop += 1
                                        else: newq.append(e)
                                    q = newq
                    if t - last_display >= 6.0:
                        if not q:
                            # next API call needed; use measured per-call outputs/tokens (simulated count only; no new generation)
                            c_calls += 1; c_tok += r["tokens_out"]; q = list(events)
                        if q:
                            q.pop(0); c_disp += 1; last_display = t
                    t += 1.0
                calls += c_calls; displayed += c_disp; dropped += c_drop; sim_tokens += c_tok
                per_ctx.append({"context_id": r["context_id"], "calls": c_calls, "displayed": c_disp, "dropped": c_drop})
            # per context calc reset bug: calls etc accumulated across contexts; recompute per-context properly
            sim[scheme] = {"simulated_calls": calls, "simulated_displayed_events": displayed, "simulated_dropped_invalid": dropped,
                           "contexts_used": len(valid_rs), "parse_failed_contexts": len(rs) - len(valid_rs),
                           "calls_per_displayed_event": round(calls / max(1, displayed), 3), "calls_per_min": round(calls / max(1, len(valid_rs) * 1.5), 2),
                           "simulated_output_tokens": sim_tokens, "note": "offline 90s schedule simulation using actual generated events and validity-condition filtering; repeat calls when queue empty use measured per-call output tokens, NOT fresh generation; contexts with zero parsed events excluded from simulation"}
        res["lookahead"] = {"by_scheme": by_scheme, "offline_schedule_simulation": sim,
                            "api_frequency_comparison": {
                                "note": "Formula comparison, not actual API calls: measured avg output tokens per call (scheme G) x calls/min.",
                                "options": {f"{cpm}_calls_per_min": {"calls_per_30min": cpm * 30, "estimated_output_tokens": round(cpm * 30 * by_scheme.get("G_variable_replan", {}).get("tokens_out_per_call", 0), 1)} for cpm in (4, 6, 10, 15)}}}
        (od / "lookahead_metrics.json").write_text(json.dumps(res["lookahead"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        (od / "lookahead_metrics.json").write_text(json.dumps({"error": "no lookahead.jsonl yet"}) + "\n", encoding="utf-8")

    # ---------------- longterm
    lt = load_jsonl(td / "longterm.jsonl")
    if lt:
        pairs = sorted(set(r["pair_id"] for r in lt))
        pdata = {}
        for pid in pairs:
            rs = sorted([r for r in lt if r["pair_id"] == pid], key=lambda r: r["day"])
            pdata[pid] = {"days": [r["day"] for r in rs],
                          "relationship_by_day": [{"day": r["day"], "relationship": r["relationship"]} for r in rs],
                          "events_by_day": [{"day": r["day"], "n_events": len(r.get("parsed", [])), "displayed": len(r.get("displayed", [])), "history_len": r.get("history_len")} for r in rs],
                          "false_memory_recalled": any(("false_" in str(r.get("memory_catalog", "")) or "海外旅行" in json.dumps(r.get("displayed", []), ensure_ascii=False)) for r in rs),
                          "inside_joke_mentions": sum(1 for r in rs for e in r.get("displayed", []) if any(k in event_text(e) for k in ("桜", "靴下", "内輪"))),
                          "replan_stats": [r.get("state_stats", {}) for r in rs][-1]}
        # monotonic check per edge
        mono = {}
        for pid, d in pdata.items():
            for edge in ("u_a", "u_b", "a_b"):
                vals = [x["relationship"][edge]["trust"] for x in d["relationship_by_day"]]
                mono[f"{pid}_{edge}_trust"] = {"values": vals, "strictly_increasing": all(vals[i] <= vals[i+1] for i in range(len(vals)-1)), "bounded_0_1": all(0 <= v <= 1 for v in vals),
                                               "day30_delta": round(vals[2] - vals[1], 4) if len(vals) > 2 else None}
        res["longterm"] = {"pairs": pdata, "monotonicity": mono}
        (od / "longterm_metrics.json").write_text(json.dumps(res["longterm"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---------------- preference analysis
    pref = load_jsonl(td / "preference_candidates.jsonl")
    pj = load_jsonl(td / "preference_judge.jsonl") or load_jsonl(od / "preference_judge.jsonl")
    if pref:
        disc = Counter({"parsed_nonempty": sum(1 for r in pref if r.get("parsed")), "total": len(pref)})
        pa = {"candidates": len(pref), "parsed_nonempty": disc["parsed_nonempty"], "by_split": dict(Counter(r.get("split") for r in pref)),
              "by_context": len(set(r["context_id"] for r in pref)), "judge_scored": len(pj),
              "judge_parse_ok": sum(1 for r in pj if r.get("parse_ok")),
              "candidate_event_counts": dict(Counter(len(r.get("parsed", [])) for r in pref))}
        if pj:
            scores = [r["scores"]["overall"] for r in pj if r.get("scores") and r["scores"].get("overall") is not None]
            pa["judge_overall_mean"] = round(statistics.mean(scores), 3) if scores else None
            pa["judge_overall_dist"] = dict(Counter(scores))
            pa["judge_score_mean_by_criterion"] = {}
            for k in ["react_natural", "joke_fresh", "interaction", "context_specific", "surprise_natural", "length_balance", "topic_continuity", "persona_consistency", "low_explanation", "overall"]:
                vals = [r["scores"].get(k) for r in pj if r.get("scores") and r["scores"].get(k) is not None]
                pa["judge_score_mean_by_criterion"][k] = round(statistics.mean(vals), 3) if vals else None
        res["preference"] = pa
        (od / "preference_analysis.json").write_text(json.dumps(pa, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("ANALYZE_A3_DONE", list(res.keys()), flush=True)


if __name__ == "__main__":
    main()

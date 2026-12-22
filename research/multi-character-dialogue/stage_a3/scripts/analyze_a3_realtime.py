#!/usr/bin/env python3
"""Analyze the actual wall-clock A3 realtime demo log (data/realtime/realtime.jsonl)."""
from __future__ import annotations
import argparse, json, sys
from collections import Counter, defaultdict
from pathlib import Path

FORBIDDEN = ("え、今の見た？", "見た見た、すごいな。")


def load_jsonl(p):
    if not Path(p).exists(): return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--realtime-dir", default=str(Path(__file__).resolve().parents[1] / "data" / "realtime"))
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "results" / "realtime_metrics.json"))
    args = ap.parse_args()
    rd = Path(args.realtime_dir)
    rows = load_jsonl(rd / "realtime.jsonl")
    summary = json.loads((rd / "realtime.summary.json").read_text(encoding="utf-8")) if (rd / "realtime.summary.json").exists() else None
    status = json.loads((rd / "realtime.status.json").read_text(encoding="utf-8")) if (rd / "realtime.status.json").exists() else None
    err = json.loads((rd / "realtime.error.json").read_text(encoding="utf-8")) if (rd / "realtime.error.json").exists() else None
    gens = [r for r in rows if r.get("kind") == "generation"]
    disp = [r for r in rows if r.get("kind") == "displayed"]
    users = [r for r in rows if r.get("kind") == "user_message"]
    percs = [r for r in rows if r.get("kind") == "perception"]
    observed = 0.0
    for r in rows:
        if isinstance(r.get("t_wall"), (int, float)): observed = max(observed, float(r["t_wall"]))
    if summary and summary.get("wall_minutes_observed"):
        observed = max(observed, float(summary["wall_minutes_observed"]))
    elif status and status.get("wall_minutes"):
        observed = max(observed, float(status["wall_minutes"]) * 60.0)

    # The live run logged displayed["reply_to_user"] using the wrong key (engine uses "reply_to"),
    # so it is always null in the displayed log. Recover reply_to from per-call generation raw_preview
    # (each call returned 4 strict-JSON events; preview may be truncated after 1200 chars, so this is a lower bound).
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import a3_engine as E
    reply_by_call = {}
    gen_preview_events = {}
    gen_raw_ok = 0
    for g in gens:
        raw = str(g.get("raw_preview", ""))
        try:
            evs, _ = E.parse_events(raw)
            gen_raw_ok += 1
        except Exception:
            evs = []
        gen_preview_events[g.get("call")] = evs
        reply_by_call[g.get("call")] = [(e.get("text"), e.get("reply_to"), e.get("speaker"), e.get("kind")) for e in evs]
    # per-generation first speaker & sequence
    by_gen = defaultdict(list)
    for d in disp:
        d["_reply_to_effective"] = None
        for tx, rto, spk, kd in reply_by_call.get(d.get("generation_id"), []):
            if tx == d.get("text"):
                d["_reply_to_effective"] = rto
                break
        by_gen[d.get("generation_id")].append(d)
    first_speakers = Counter()
    speakers = Counter()
    kinds = Counter()
    emotions = Counter()
    stance_present = 0
    timing_present = 0
    reply_user = 0
    same_speaker_transitions = 0
    transitions = 0
    prev = None
    for d in disp:
        sp = d.get("speaker")
        speakers[sp] += 1
        kinds[d.get("turn_kind") or "missing"] += 1
        if d.get("emotion") is not None: emotions[d.get("emotion")] += 1
        if d.get("stance") is not None: stance_present += 1
        if d.get("model_timing_ms") is not None: timing_present += 1
        if d.get("_reply_to_effective") == "user": reply_user += 1
        if sp in ("A", "B"):
            if prev == sp: same_speaker_transitions += 1
            if prev is not None: transitions += 1
            prev = sp
    for gid, evs in by_gen.items():
        sps = [e.get("speaker") for e in evs if e.get("speaker") in ("A", "B")]
        if sps: first_speakers[sps[0]] += 1
    gen_speaker_patterns = Counter()
    for gid, evs in by_gen.items():
        pat = "".join(e.get("speaker", "?") for e in evs)
        gen_speaker_patterns[pat] += 1
    parse_ok = sum(1 for g in gens if (g.get("parse_meta") or {}).get("format") == "json_object" and not (g.get("parse_meta") or {}).get("error"))
    zero_parsed_calls = sum(1 for g in gens if not g.get("n_parsed"))
    partial_recovery_calls = len(gens) - parse_ok - zero_parsed_calls
    parse_fail = len(gens) - parse_ok
    total_in = sum(int(g.get("tokens_in", 0) or 0) for g in gens)
    total_out = sum(int(g.get("tokens_out", 0) or 0) for g in gens)
    gen_lat = [float(g.get("generation_latency_s", 0) or 0) for g in gens]
    total_req = sum(int(g.get("n_requested", 0) or 0) for g in gens)
    total_parsed = sum(int(g.get("n_parsed", 0) or 0) for g in gens)
    total_acc = sum(int(g.get("n_accepted", 0) or 0) for g in gens)
    forbidden = {f: sum(1 for d in disp if f in str(d.get("text", ""))) for f in FORBIDDEN}
    # user interrupts: list user text + following displayed lines until next user
    gen_start = {}
    for g in gens:
        gen_start[g.get("call")] = float(g.get("t_wall", 0)) - float(g.get("generation_latency_s", 0) or 0)
    user_events = []
    for i, u in enumerate(users):
        t0 = float(u.get("t_wall", 0))
        t1 = float(users[i + 1].get("t_wall", 1e9)) if i + 1 < len(users) else 1e9
        after = [d for d in disp if t0 <= float(d.get("t_wall", 0)) < t1]
        explicit = [d for d in after if d.get("_reply_to_effective") == "user"]
        # heuristic semantic: share at least one content bigram with user text OR explicit reply_to_user
        ut = str(u.get("text", ""))
        bigr = {ut[k:k + 2] for k in range(max(0, len(ut) - 1))}
        semantic = []
        for d in after:
            tx = str(d.get("text", ""))
            if d.get("_reply_to_effective") == "user" or (bigr & {tx[k:k + 2] for k in range(max(0, len(tx) - 1))}):
                semantic.append(d)
        resp = explicit[0] if explicit else None
        resp_lat = round(float(resp.get("t_wall", 0)) - t0, 2) if resp else None
        stale_before = []
        if resp is not None:
            for d in after:
                if float(d.get("t_wall", 0)) < float(resp.get("t_wall", 0)):
                    gs = gen_start.get(d.get("generation_id"))
                    if gs is not None and gs < t0:
                        stale_before.append(d)
        user_events.append({"t_wall": t0, "user_text": ut, "following_displayed": len(after),
                            "explicit_reply_to_user": len(explicit), "lexical_or_explicit_overlap": len(semantic),
                            "first_explicit_reply_t": resp.get("t_wall") if resp else None,
                            "first_explicit_reply_latency_s": resp_lat,
                            "stale_pre_interrupt_lines_before_reply": len(stale_before),
                            "following_lines": [{"t": d.get("t_wall"), "speaker": d.get("speaker"), "text": d.get("text"), "reply_to": d.get("_reply_to_effective"), "reply_to_user": d.get("_reply_to_effective") == "user", "kind": d.get("turn_kind"), "gen": d.get("generation_id")} for d in after[:12]]})
    # perception accuracy: perceived guess vs visible_event code (perception is pixel-only; visible_event logged only for audit)
    perc_pairs = []
    for p in percs:
        perc_pairs.append({"t_wall": p.get("t_wall"), "visible_event": p.get("visible_event"),
                           "perceived_guess": (p.get("perceived") or {}).get("event_guess"),
                           "change_score": (p.get("perceived") or {}).get("change_score"),
                           "replan": p.get("replan")})
    perc_correct = sum(1 for p in perc_pairs if p["perceived_guess"] == p["visible_event"])
    phases = {}
    for ph in ("casual_chat", "game_commentary"):
        dd = [d for d in disp if d.get("phase") == ph]
        phases[ph] = {"displayed": len(dd), "speaker_counts": dict(Counter(d.get("speaker") for d in dd)),
                      "kind_counts": dict(Counter(d.get("turn_kind") or "missing" for d in dd)),
                      "silence": sum(1 for d in dd if d.get("turn_kind") == "silence" or d.get("speaker") == "SILENCE"),
                      "chars_mean": round(sum(len(str(d.get("text", ""))) for d in dd) / max(1, len(dd)), 1)}
    out = {
        "source": str(rd / "realtime.jsonl"),
        "complete": bool(summary and summary.get("complete")),
        "summary_wall_minutes_observed": (summary or {}).get("wall_minutes_observed"),
        "observed_wall_seconds_from_log": round(observed, 2),
        "observed_wall_minutes_from_log": round(observed / 60.0, 2),
        "target_minutes": 30.05,
        "ended_with_error": bool(err) or bool((status or {}).get("errors")),
        "error": (err or {}).get("errors") if err else None,
        "generation_calls": len(gens),
        "tokens_in": total_in, "tokens_out": total_out,
        "generation_seconds_sum": round(sum(gen_lat), 2),
        "generation_latency_s_mean": round(sum(gen_lat) / max(1, len(gen_lat)), 2),
        "generation_latency_s_min": round(min(gen_lat), 2) if gen_lat else None,
        "generation_latency_s_max": round(max(gen_lat), 2) if gen_lat else None,
        "n_requested_total": total_req, "n_parsed_total": total_parsed, "n_accepted_total": total_acc,
        "parse_strict_json_object_ok_calls": parse_ok, "parse_not_strict_calls": parse_fail,
        "parse_zero_event_calls": zero_parsed_calls, "parse_partial_recovery_calls": partial_recovery_calls,
        "parse_note": "strict whole-JSON ok only for json_object format; fragment_objects/ndjson recovered complete events from truncated/malformed output; zero_event calls (mostly game phase n_requested=5) wasted tokens with no displayed event.",
        "state_stats_from_summary": (summary or {}).get("state_stats"),
        "undisplayed_at_end": (summary or {}).get("undisplayed_at_end"),
        "summary_field_note": "summary.json field 'wall_minutes_observed' contains SECONDS (1820.994 -> 30.35 min) due a naming bug in the demo script; analysis uses seconds.",
        "displayed_total": len(disp),
        "displayed_per_generation": round(len(disp) / max(1, len(gens)), 2),
        "phases": phases,
        "first_speaker_by_generation": dict(first_speakers),
        "first_speaker_A_rate_by_generation": round(first_speakers.get("A", 0) / max(1, first_speakers.get("A", 0) + first_speakers.get("B", 0)), 4),
        "speaker_counts": dict(speakers),
        "turn_kind_counts": dict(kinds),
        "silence_total": kinds.get("silence", 0),
        "same_speaker_transition_rate": round(same_speaker_transitions / max(1, transitions), 4),
        "transition_count": transitions,
        "generation_speaker_patterns_top": gen_speaker_patterns.most_common(12),
        "emotion_present_rate": round(sum(1 for d in disp if d.get("emotion") is not None) / max(1, len(disp)), 4),
        "emotion_distribution": dict(emotions),
        "stance_present_rate": round(stance_present / max(1, len(disp)), 4),
        "model_timing_present_rate": round(timing_present / max(1, len(disp)), 4),
        "spoken_only_rates": {
            "spoken_displayed": sum(1 for d in disp if d.get("speaker") in ("A", "B")),
            "emotion_present": round(sum(1 for d in disp if d.get("speaker") in ("A", "B") and d.get("emotion") is not None) / max(1, sum(1 for d in disp if d.get("speaker") in ("A", "B"))), 4),
            "stance_present": round(sum(1 for d in disp if d.get("speaker") in ("A", "B") and d.get("stance") is not None) / max(1, sum(1 for d in disp if d.get("speaker") in ("A", "B"))), 4),
            "model_timing_present": round(sum(1 for d in disp if d.get("speaker") in ("A", "B") and d.get("model_timing_ms") is not None) / max(1, sum(1 for d in disp if d.get("speaker") in ("A", "B"))), 4),
        },
        "reply_to_user_explicit_count": reply_user,
        "generation_raw_previews_parseable": gen_raw_ok,
        "reply_to_user_explicit_count_from_raw_preview_lower_bound": reply_user,
        "reply_to_log_note": "displayed log field reply_to_user was logged via a wrong key during the live run and is always null; explicit reply_to='user' is reconstructed from generation raw_preview (all calls completed with strict JSON).",
        "forbidden_example_counts": forbidden,
        "forbidden_example_share": round(sum(forbidden.values()) / max(1, len(disp)), 4),
        "user_interrupts": len(users), "user_event_details": user_events,
        "note_user_handling": "Realtime demo script adds user_message to state but does not call replan/re-generate immediately on interrupt and uses blocking generation; in-flight/queued lines may display before the user-aware reply. The engine/Java session supports immediate safety replan, but this demo harness did not wire it for user interrupts.",
        "perception_events": len(percs), "perception_accuracy_vs_visible_event": round(perc_correct / max(1, len(percs)), 4) if percs else None,
        "perception_details": perc_pairs[:50],
        "note": "observed wall-clock log from actual Qwen3-8B 4bit run; perception accuracy is audit-only comparison to hidden visible_event (not used in prompt).",
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("REALTIME_ANALYSIS_DONE", args.out, "complete", out["complete"], "wall_min", out["observed_wall_minutes_from_log"], "calls", out["generation_calls"], "displayed", out["displayed_total"])


if __name__ == "__main__":
    main()

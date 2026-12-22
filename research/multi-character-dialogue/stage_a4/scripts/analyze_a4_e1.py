#!/usr/bin/env python3
"""Analyze A4-E1 teacher/judge outputs."""
from __future__ import annotations
import argparse, json, statistics
from collections import Counter, defaultdict
from pathlib import Path

FORBIDDEN = ("え、今の見た？", "見た見た、すごいな。")
KEYS = ["react_natural", "joke_fresh", "interaction", "context_specific", "surprise_natural", "length_balance", "topic_continuity", "persona_consistency", "low_explanation", "overall", "user_reply"]


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


def norm(s):
    import re
    return re.sub(r"[\s\u3000]+", "", str(s or ""))


def bigrams(s):
    s = norm(s)
    return {s[i:i + 2] for i in range(max(0, len(s) - 1))} or ({s} if s else set())


def overlap(a, b):
    ga, gb = bigrams(a), bigrams(b)
    return len(ga & gb) / max(1, len(ga | gb)) if ga and gb else 0.0


def visible_events(r):
    if r["method"] != "C_normal":
        evs = r.get("displayed_this_turn")
        if evs: return evs
        evs = r.get("accepted")
        if evs: return evs
    return r.get("parsed", []) or []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teacher", required=True)
    ap.add_argument("--judge", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    rows = load_jsonl(args.teacher); judges = load_jsonl(args.judge)
    methods = ["C_normal", "D_A3", "D_A4"]
    by_m = {}
    for m in methods:
        rs = [r for r in rows if r["method"] == m]
        evs = []
        for r in rs: evs.extend(visible_events(r))
        texts = [e.get("text", "") for e in evs if e.get("speaker") not in ("SILENCE",) and e.get("text")]
        speakers = [e.get("speaker") for e in evs if e.get("speaker") in ("A", "B")]
        trans = sum(1 for a, b in zip(speakers, speakers[1:]) if a == b) / max(1, len(speakers) - 1) if len(speakers) > 1 else None
        # first speaker per context
        first_by_ctx = {}
        for r in sorted(rs, key=lambda x: x["turn"]):
            cid = r["context_id"]
            if cid not in first_by_ctx:
                sp = next((e.get("speaker") for e in visible_events(r) if e.get("speaker") in ("A", "B")), None)
                if sp: first_by_ctx[cid] = sp
        user_turns = [r for r in rs if r.get("user_text")]
        explicit_user_turns = 0
        for r in user_turns:
            if any(e.get("reply_to") == "user" for e in visible_events(r)): explicit_user_turns += 1
        # repetition: consecutive within context visible text
        rep_pairs = 0; total_pairs = 0; high_sim = 0
        by_ctx = defaultdict(list)
        for r in sorted(rs, key=lambda x: x["turn"]):
            for e in visible_events(r):
                if e.get("speaker") in ("A", "B") and e.get("text"): by_ctx[r["context_id"]].append(e.get("text"))
        for cid, arr in by_ctx.items():
            for a, b in zip(arr, arr[1:]):
                total_pairs += 1
                if overlap(a, b) >= 0.50: high_sim += 1
        parsed_events = sum(len(r.get("parsed", []) or []) for r in rs)
        strict_ok = sum(1 for r in rs if (r.get("parse_meta") or {}).get("format") == "json_object" and not (r.get("parse_meta") or {}).get("error"))
        example_count = sum(1 for t in texts if t in FORBIDDEN)
        kinds = Counter(e.get("kind") or "missing" for e in evs)
        by_m[m] = {
            "records": len(rs), "turns": len(rs),
            "parsed_events": parsed_events, "visible_events": len(evs), "visible_spoken": len(texts),
            "strict_json_records": strict_ok, "strict_json_rate": round(strict_ok / max(1, len(rs)), 4),
            "tokens_in": sum(int(r.get("tokens_in", 0) or 0) for r in rs),
            "tokens_out": sum(int(r.get("tokens_out", 0) or 0) for r in rs),
            "example_mimicry_count": example_count,
            "example_mimicry_share": round(example_count / max(1, len(texts)), 4),
            "speaker_counts": dict(Counter(speakers + [e.get("speaker") for e in evs if e.get("speaker") == "SILENCE"])),
            "first_speaker_counts": dict(Counter(first_by_ctx.values())),
            "first_speaker_A_rate": round(sum(1 for v in first_by_ctx.values() if v == "A") / max(1, len(first_by_ctx)), 4),
            "same_speaker_transition_rate": round(trans, 4) if trans is not None else None,
            "silence_count": sum(1 for e in evs if e.get("speaker") == "SILENCE" or e.get("kind") == "silence"),
            "emotion_present_rate": round(sum(1 for e in evs if e.get("emotion") is not None) / max(1, len(evs)), 4),
            "reply_to_present_rate": round(sum(1 for e in evs if e.get("reply_to") is not None) / max(1, len(evs)), 4),
            "memory_ids_present_rate": round(sum(1 for e in evs if e.get("memory_ids")) / max(1, len(evs)), 4),
            "user_turns": len(user_turns), "user_turns_with_explicit_reply_to_user": explicit_user_turns,
            "user_explicit_reply_rate": round(explicit_user_turns / max(1, len(user_turns)), 4),
            "consecutive_high_overlap_pairs_ge_0.50": high_sim, "consecutive_total_pairs": total_pairs,
            "consecutive_high_overlap_rate": round(high_sim / max(1, total_pairs), 4),
            "mean_chars_per_spoken": round(sum(len(t) for t in texts) / max(1, len(texts)), 2),
            "kinds_top": dict(kinds.most_common(10)),
            "kinds": dict(kinds),
        }
    # judge metrics
    jm = {}
    by_cm = {}
    for j in judges:
        by_cm[(j["method"], j["context_id"])] = j
    for m in methods:
        js = [j for j in judges if j["method"] == m]
        ok = [j for j in js if j.get("parse_ok") and j.get("scores")]
        agg = {"n": len(js), "parse_ok": len(ok)}
        for k in KEYS:
            if k == "user_reply":
                vals = [j["scores"].get(k) for j in ok if j["scores"].get(k) is not None]
                agg["user_reply_nonnull"] = len(vals)
                agg["user_reply_mean"] = round(statistics.mean(vals), 3) if vals else None
            else:
                vals = [j["scores"].get(k) for j in ok if j["scores"].get(k) is not None]
                agg[k] = round(statistics.mean(vals), 3) if vals else None
        agg["reason_placeholder_count"] = sum(1 for j in ok if (j["scores"].get("reason") or "") in ("短い理由", ""))
        agg["judge_tokens_in"] = sum(int(j.get("tokens_in", 0) or 0) for j in js)
        agg["judge_tokens_out"] = sum(int(j.get("tokens_out", 0) or 0) for j in js)
        jm[m] = agg
    # paired differences on overall / joke_fresh / user_reply
    paired = {}
    for a, b in [("D_A4", "C_normal"), ("D_A4", "D_A3"), ("D_A3", "C_normal")]:
        diffs = {}; wins = {"overall": [0, 0, 0], "joke_fresh": [0, 0, 0], "interaction": [0, 0, 0]}
        for cid in sorted({j["context_id"] for j in judges}):
            ja = by_cm.get((a, cid)); jb = by_cm.get((b, cid))
            if not ja or not jb or not ja.get("scores") or not jb.get("scores"): continue
            for k in ("overall", "joke_fresh", "interaction", "react_natural", "context_specific", "persona_consistency"):
                va, vb = ja["scores"].get(k), jb["scores"].get(k)
                if va is None or vb is None: continue
                diffs.setdefault(k, []).append(va - vb)
                if k in wins:
                    if va > vb: wins[k][0] += 1
                    elif va < vb: wins[k][1] += 1
                    else: wins[k][2] += 1
        paired[f"{a}_minus_{b}"] = {"n_pairs": len({cid for cid in {j["context_id"] for j in judges}} & {cid for cid in {j["context_id"] for j in judges}}), "mean_diff": {k: round(statistics.mean(v), 3) for k, v in diffs.items() if v}, "win_loss_tie": wins}
    out = {"teacher": {"by_method": by_m}, "judge": {"by_method": jm, "paired": paired}, "files": {"teacher": args.teacher, "judge": args.judge}}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("ANALYZE_A4_E1_DONE", args.out)
    for m in methods:
        print(m, "strict", by_m[m]["strict_json_rate"], "visible", by_m[m]["visible_spoken"], "user_expl", by_m[m]["user_explicit_reply_rate"], "judge_overall", jm[m].get("overall"), "joke", jm[m].get("joke_fresh"), "interaction", jm[m].get("interaction"), "user_reply", jm[m].get("user_reply_mean"), "n", jm[m].get("user_reply_nonnull"))


if __name__ == "__main__":
    main()

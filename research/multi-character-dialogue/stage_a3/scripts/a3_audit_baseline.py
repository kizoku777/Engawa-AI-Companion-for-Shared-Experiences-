#!/usr/bin/env python3
"""A3 Phase 0 independent audit of Stage A2 raw logs/code (read-only on stage_a2)."""
from __future__ import annotations
import json, re, statistics
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # research/multi-character-dialogue
A2 = ROOT / "stage_a2"
A3 = ROOT / "stage_a3"

def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

def main():
    rows = load_jsonl(A2 / "results/commentary_realtime.jsonl")
    texts = [r["text"] for r in rows]
    events = defaultdict(list)
    for r in rows: events[r["t_release"]].append(r)
    top = Counter(texts).most_common(12)
    ex1 = Counter(texts).get("え、今の見た？", 0)
    ex2 = Counter(texts).get("見た見た、すごいな。", 0)
    first = Counter(v[0]["speaker"] for v in events.values())
    lat = sorted(v[0]["wall_latency_s"] for v in events.values())
    q = lambda p: lat[min(len(lat)-1, int(p*(len(lat)-1)))] if lat else None
    # prompt example strings are hardcoded in Stage A2 commentary_engine.py
    ce = (A2 / "scripts/commentary_engine.py").read_text(encoding="utf-8")
    prompt_has_example = "え、今の見た？" in ce or "見た見た、すごいな。" in ce
    # replay realtime prompt build from code: no history/memory args (single rec)
    outcome = {
        "target_file": "stage_a2/results/commentary_realtime.jsonl",
        "raw_records": len(rows),
        "unique_events_by_t_release": len(events),
        "expected_events": 225,
        "total_minutes_planned": 30.0,
        "top_utterances": [{"text": t, "count": c, "share": round(c / len(rows), 4)} for t, c in top],
        "example_1": {"text": "え、今の見た？", "count": ex1, "share": round(ex1 / len(rows), 4)},
        "example_2": {"text": "見た見た、すごいな。", "count": ex2, "share": round(ex2 / len(rows), 4)},
        "example_1_plus_2_share": round((ex1 + ex2) / len(rows), 4),
        "first_speaker_per_event": dict(first),
        "all_first_speaker_A": all(v[0]["speaker"] == "A" for v in events.values()),
        "emotion_counts": dict(Counter(str(r.get("emotion")) for r in rows)),
        "timing_ms_counts": dict(Counter(str(r.get("timing_ms")) for r in rows)),
        "reply_to_counts": dict(Counter(str(r.get("reply_to")) for r in rows)),
        "user_interrupt_events": len(set(r["t_release"] for r in rows if r.get("user_interrupt"))),
        "parse_ok_true": sum(1 for r in rows if r.get("parse_ok")),
        "parse_ok_false": sum(1 for r in rows if not r.get("parse_ok")),
        "comments_per_event": dict(Counter(len(v) for v in events.values())),
        "wall_latency_s": {"n": len(lat), "mean": round(statistics.mean(lat), 3) if lat else None, "p50": round(q(0.5), 3) if lat else None,
                            "p95": round(q(0.95), 3) if lat else None, "max": round(max(lat), 3) if lat else None},
        "observed_wall_seconds_max": max(r["t_wall"] for r in rows) if rows else None,
        "observed_wall_minutes_max": round(max(r["t_wall"] for r in rows) / 60.0, 2) if rows else None,
        "stage_a2_summary": json.loads((A2 / "results/commentary_realtime.summary.json").read_text(encoding="utf-8")) if (A2 / "results/commentary_realtime.summary.json").exists() else None,
        "code_level_findings": {
            "prompt_contains_example_dialogue_text": prompt_has_example,
            "realtime_prompt_has_conversation_history": "history" in ce.split("def run_realtime")[1].split("def main")[0].lower(),
            "realtime_prompt_has_shared_memory_injection": ("memory" in ce.split("def run_realtime")[1].split("def main")[0].lower()),
            "realtime_prompt_single_current_event_only": "build_lines_prompt(genre, [rec]" in ce,
            "weak_interrupt_ack_condition_present": "or len(c[\"text\"]) > 0" in ce,
            "parser_defaults": "parse_comments sets emotion='neutral', stance='neutral', timing_ms=250 when model omits/parse fallback; reply_to=None",
            "lookahead_uses_future_event_guess": "guess = rng.choice(vocab)" in ce,
            "lookahead_cache_hit_random_guess": "guess_match" in ce,
            "quality_labels_are_good_vs_bad_conditions": True,
            "quality_good_vs_good_preference_trained": False,
            "android_a2_only_quality_student_opt_in": True,
        },
        "confirmed_failures": [
            {"id": "F1_example_mimicry", "evidence": f"top two utterances = {ex1}+{ex2} / {len(rows)} = {(ex1+ex2)/len(rows):.4f}; prompt contains literal example lines"},
            {"id": "F2_no_history", "evidence": "run_realtime builds prompt from [rec] only; no prior displayed utterances in prompt"},
            {"id": "F3_no_memory_injection", "evidence": "run_realtime has no shared memory/inside joke retrieval or injection"},
            {"id": "F4_fixed_order", "evidence": f"first speaker per event = {dict(first)}; 222/222 events start with A"},
            {"id": "F5_weak_interrupt_ack", "evidence": "ack condition includes `or len(c['text']) > 0`; reply_to='user' count=0"},
            {"id": "F6_future_event_prediction_lookahead", "evidence": "scheme D/E guesses next game event via random vocab; not current-topic continuation"},
            {"id": "F7_no_substantial_API_reduction", "evidence": "lookahead schemes still 120 teacher calls/120 events; cache hit 17/120 and 3/120"},
            {"id": "F8_quality_bad_detection_only", "evidence": "labels are good condition vs intentionally bad; no good-vs-good preference pairs trained"},
            {"id": "F9_android_partial", "evidence": "A2 Android integration = opt-in quality student only; no continuous dialogue path on device"},
            {"id": "F10_defaults_confound", "evidence": "emotion=neutral 642/642, timing_ms=250 642/642, reply_to=None 642/642; parser defaults cannot be distinguished from model output"},
            {"id": "F11_realtime_not_full_30min", "evidence": f"observed wall max {round(max(r['t_wall'] for r in rows)/60.0,2)} min (summary.complete_30min=false)"},
        ],
    }
    (A3 / "A3_BASELINE_FAILURES.json").write_text(json.dumps(outcome, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: outcome[k] for k in ["raw_records","unique_events_by_t_release","example_1","example_2","example_1_plus_2_share","first_speaker_per_event","emotion_counts","timing_ms_counts","reply_to_counts","user_interrupt_events","observed_wall_minutes_max"]}, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()

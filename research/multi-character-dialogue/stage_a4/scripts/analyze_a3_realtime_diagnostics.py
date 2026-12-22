#!/usr/bin/env python3
"""CPU-only diagnostics of the Stage A3 realtime log: repetition, topic loops, screen grounding, response latency."""
from __future__ import annotations
import json, re, statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "stage_a3"
RT = ROOT / "data/realtime"
OUT = Path(__file__).resolve().parents[1] / "results/a3_realtime_diagnostics.json"
GAME_WORDS = ["ボス", "爆発", "光る", "パワーアップ", "敵", "攻撃", "HP", "スコア", "トラップ", "宝箱", "ジェム", "ジャンプ", "画面", "爆風", "アイテム", "演出"]


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


def norm(s):
    return re.sub(r"[\s\u3000]+", "", str(s or ""))


def bigrams(s):
    s = norm(s)
    return {s[i:i + 2] for i in range(max(0, len(s) - 1))} or ({s} if s else set())


def overlap(a, b):
    ga, gb = bigrams(a), bigrams(b)
    return len(ga & gb) / max(1, len(ga | gb)) if ga and gb else 0.0


def main():
    rows = load_jsonl(RT / "realtime.jsonl")
    disp = [r for r in rows if r.get("kind") == "displayed" and r.get("speaker") in ("A", "B") and r.get("text")]
    # consecutive repetition within phase
    pairs = []
    prev_by_phase = {}
    for d in disp:
        ph = d.get("phase")
        prev = prev_by_phase.get(ph)
        if prev:
            pairs.append({"phase": ph, "t": d.get("t_wall"), "overlap": round(overlap(prev, d["text"]), 3), "text": d["text"][:60]})
        prev_by_phase[ph] = d["text"]
    overlaps = [p["overlap"] for p in pairs]
    topic_words = ["靴下", "鍵", "宝庫", "ドア"]
    all_texts = [d["text"] for d in disp]
    game_texts = [d["text"] for d in disp if d.get("phase") == "game_commentary"]
    casual_texts = [d["text"] for d in disp if d.get("phase") == "casual_chat"]
    long_term_mentions = {w: sum(1 for t in all_texts if w in t) for w in topic_words}
    game_topic_ratio = sum(1 for t in game_texts if any(w in t for w in topic_words)) / max(1, len(game_texts))
    game_screen_ratio = sum(1 for t in game_texts if any(w in t for w in GAME_WORDS)) / max(1, len(game_texts))
    unique_norm = len({norm(t) for t in all_texts})
    # repeated exact/near lines
    exact_counts = Counter(norm(t) for t in all_texts)
    repeated_exact = [(k, v) for k, v in exact_counts.items() if v > 1]
    # user delays from metrics if available
    metrics = {}
    mp = ROOT / "results/realtime_metrics.json"
    if mp.exists():
        metrics = json.loads(mp.read_text(encoding="utf-8"))
    lats = [u.get("first_explicit_reply_latency_s") for u in metrics.get("user_event_details", []) if u.get("first_explicit_reply_latency_s") is not None]
    stale = [u.get("stale_pre_interrupt_lines_before_reply") for u in metrics.get("user_event_details", []) if u.get("stale_pre_interrupt_lines_before_reply") is not None]
    out = {
        "source": str(RT / "realtime.jsonl"),
        "spoken_displayed": len(disp),
        "consecutive_pairs": len(pairs),
        "consecutive_overlap_mean": round(statistics.mean(overlaps), 3) if overlaps else None,
        "consecutive_overlap_ge_0_50": sum(1 for x in overlaps if x >= 0.5),
        "consecutive_overlap_ge_0_70": sum(1 for x in overlaps if x >= 0.7),
        "consecutive_overlap_top": sorted(pairs, key=lambda x: -x["overlap"])[:8],
        "unique_norm_ratio": round(unique_norm / max(1, len(all_texts)), 4),
        "exact_repeated_lines": repeated_exact[:10],
        "topic_word_mentions_all": long_term_mentions,
        "game_lines": len(game_texts),
        "game_topic_loop_ratio": round(game_topic_ratio, 4),
        "game_screen_word_ratio": round(game_screen_ratio, 4),
        "casual_lines": len(casual_texts),
        "user_explicit_latency_s": {"n": len(lats), "mean": round(statistics.mean(lats), 2) if lats else None, "median": round(statistics.median(lats), 2) if lats else None, "max": max(lats) if lats else None},
        "stale_lines_before_reply": {"n": len(stale), "mean": round(statistics.mean(stale), 2) if stale else None, "max": max(stale) if stale else None},
        "contact_sheet_note": "Diagnostics are CPU-only over the actual A3 realtime log; no GPU/paid API."
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A4_DIAG_DONE", OUT)
    print(json.dumps({k: out[k] for k in ("spoken_displayed", "consecutive_overlap_mean", "consecutive_overlap_ge_0_50", "consecutive_overlap_ge_0_70", "game_topic_loop_ratio", "game_screen_word_ratio", "user_explicit_latency_s", "stale_lines_before_reply")}, ensure_ascii=False))


if __name__ == "__main__":
    main()

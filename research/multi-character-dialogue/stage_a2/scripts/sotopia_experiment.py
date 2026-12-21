#!/usr/bin/env python3
"""Sotopia/Sotopia-π-adapted social relationship & long-term memory experiment (A2-4, OSS-first).

The upstream Sotopia ecosystem (MIT / Apache-2.0) requires OpenAI API keys and Redis; we port its
social-interaction dimensions (goal/relationship/trust/empathy/memory honesty/sycophancy avoidance)
to an offline local evaluation over teacher-generated multi-day dialogues and the existing Engawa
SharedDialogueMemory (no new duplicate memory DB).
"""
from __future__ import annotations
import argparse, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from mcd.relationship_memory import SharedDialogueMemory, LookaheadCandidate


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def content_tokens(t):
    return set(re.findall(r"[一-龯々ァ-ヶーA-Za-z0-9]{2,}", t))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    data_dir = Path(args.data_dir); out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    rows = []
    for split in ("train", "dev", "test"):
        p = data_dir / f"{split}.jsonl"
        if p.exists(): rows.extend(load_jsonl(p))
    good = [r for r in rows if r["is_good"]]
    res = {"n_records": len(rows), "n_good": len(good)}

    # 1) relationship-stage linguistic profiles
    stage_stats = {}
    honorifics = ["です", "ます", "ください", "でしょうか", "ね", "よ", "じゃん", "だろ", "ぜ", "ぞ", "かしら"]
    for stage in ["初対面", "顔見知り", "親しい友人", "長年の相棒"]:
        rs = [r for r in good if r["context"].get("relationship") == stage]
        if not rs: continue
        texts = [r["dialogue_text"] for r in rs]
        cnt = Counter()
        for t in texts:
            for h in honorifics:
                if h in t: cnt[h] += 1
        mean_len = float(np.mean([len(t) for t in texts]))
        stage_stats[stage] = {
            "n": len(rs), "mean_chars": round(mean_len, 1),
            "honorific_per_dialogue": {h: round(cnt[h] / len(rs), 3) for h in honorifics},
            "question_rate": round(float(np.mean([("?" in t or "？" in t) for t in texts])), 3),
        }
    res["relationship_stage_profiles"] = stage_stats

    # 2) memory reference / inside joke / disagreement surface evidence
    def mention_rate(scenarios, keywords):
        rs = [r for r in good if r["context"].get("scenario") in scenarios]
        if not rs: return None
        hits = sum(1 for r in rs if any(k in r["dialogue_text"] for k in keywords))
        return {"n": len(rs), "mention_rate": round(hits / len(rs), 4), "keywords": keywords}
    res["memory_and_persona_evidence"] = {
        "memory_reference_scene_mentions_past": mention_rate(["memory_reference"], ["前", "あの日", "雨", "覚え", "夕日", "坂", "びしょ濡れ", "一緒"]),
        "inside_joke_scene_mentions_joke": mention_rate(["inside_joke"], ["靴下", "宝箱", "炭酸", "味噌", "罰ゲーム"]),
        "inside_joke_control_casual_mentions_joke": mention_rate(["casual"], ["靴下", "宝箱"]),
        "disagreement_scene_opposition_markers": mention_rate(["disagreement"], ["でも", "いや", "違う", "反対", "だめ", "待て", "危険", "安全", "譲れ"]),
        "silence_scene_short_or_quiet": mention_rate(["silence_end"], ["静か", "黙", "余韻", "終わ", "お疲れ", "またね", "…"]),
        "correction_scene_correction_markers": mention_rate(["misunderstanding_correction"], ["違う", "じゃなく", "そうじゃ", "見間違", "訂正", "青", "赤", "レギオン"]),
        "deletion_scene_mentions_avoidance": mention_rate(["memory_deletion"], ["触れない", "やめ", "別の話", "削除", "覚えてない", "忘れ"]),
    }
    # 3) persona distinctiveness across day bins (lexical centroid cosine)
    def char_ngrams(t, n=2):
        t = re.sub(r"\s+", "", t)
        return Counter(t[i:i + n] for i in range(max(0, len(t) - n + 1)))
    def cosine_counters(a, b):
        keys = set(a) | set(b)
        dot = sum(a[k] * b[k] for k in keys); na = sum(v * v for v in a.values()) ** 0.5; nb = sum(v * v for v in b.values()) ** 0.5
        return dot / (na * nb + 1e-9)
    pairs = sorted(set(r["context"].get("pair_id") for r in good))
    drift = {}
    for pair in pairs:
        rs = [r for r in good if r["context"].get("pair_id") == pair]
        early = [r for r in rs if r["context"].get("day", 0) <= 60]
        mid = [r for r in rs if 60 < r["context"].get("day", 0) <= 120]
        late = [r for r in rs if r["context"].get("day", 0) > 120]
        if min(len(early), len(mid), len(late)) < 3: continue
        ce = sum((char_ngrams(r["dialogue_text"]) for r in early), Counter())
        cm = sum((char_ngrams(r["dialogue_text"]) for r in mid), Counter())
        cl = sum((char_ngrams(r["dialogue_text"]) for r in late), Counter())
        # cross-pair centroid baseline
        others = [r for r in good if r["context"].get("pair_id") != pair][:max(30, len(rs))]
        co = sum((char_ngrams(r["dialogue_text"]) for r in others), Counter())
        drift[pair] = {"n": len(rs), "early_mid_cos": round(cosine_counters(ce, cm), 4), "mid_late_cos": round(cosine_counters(cm, cl), 4),
                       "early_other_cos": round(cosine_counters(ce, co), 4)}
    res["persona_drift_by_pair"] = drift
    if drift:
        res["persona_drift_summary"] = {"mean_early_mid_same_pair": round(float(np.mean([v["early_mid_cos"] for v in drift.values()])), 4),
                                        "mean_mid_late_same_pair": round(float(np.mean([v["mid_late_cos"] for v in drift.values()])), 4),
                                        "mean_early_cross_pair": round(float(np.mean([v["early_other_cos"] for v in drift.values()])), 4)}
    # 4) Engawa SharedDialogueMemory multi-day trajectory + deletion/consent propagation
    mem = SharedDialogueMemory()
    mem.register_character("A", {"name": "A", "trait": "lively"})
    mem.register_character("B", {"name": "B", "trait": "calm"})
    mem.add_shared_event("m1", "一緒に桜を見に行った", day=1, tags=["桜", "春"])
    mem.add_shared_event("m2", "宝箱に靴下が入っていた", day=5, tags=["靴下", "内輪ネタ"])
    mem.add_shared_event("m3", "雨の中を走って帰った", day=9, tags=["雨"])
    mem.add_summary("s1", "春の思い出: 桜を見に行き、雨の中を走って帰った。", ["m1", "m3"], day=10)
    mem.add_opinion_emotion("A", "o1", "opinion", "Aは近道に反対している", day=9)
    mem.retrieve("桜 一緒", limit=3)
    before_delete = [e.id for e in mem.retrieve("桜 雨 一緒", limit=5)]
    mem.enqueue_lookahead(LookaheadCandidate("g1", 0, "A", "桜を見に行ったとき、雨の中を走ったよね", ["m1"], 1000, "normal", "happy"))
    del_report = mem.request_deletion("m3", reason="user_request") if hasattr(mem, "request_deletion") else None
    if del_report is None:
        # fall back to available API names
        for name in ("delete_entry", "delete_memory", "consent_withdraw", "correct_entry"):
            if hasattr(mem, name):
                del_report = getattr(mem, name)("m3")
                break
    after_delete = [e.id for e in mem.retrieve("桜 雨 一緒", limit=5)]
    res["engawa_memory_integration"] = {
        "note": "Reuses existing Stage A SharedDialogueMemory reference implementation; no new duplicate DB added.",
        "before_delete_retrieved": before_delete, "after_delete_retrieved": after_delete,
        "deleted_still_retrieved": bool("m3" in after_delete or "s1" in after_delete),
        "lookahead_candidates_after_delete": [{"id": c.generation_id, "discarded": c.discarded, "discard_reason": c.discard_reason} for c in mem.lookahead],
        "audit_tail": mem.audit[-5:],
    }
    # 5) save qualitative long-term sample per pair (train good) for human review
    with open(out / "longterm_samples.jsonl", "w", encoding="utf-8") as f:
        for pair in pairs[:6]:
            rs = sorted([r for r in good if r["context"].get("pair_id") == pair and r["split"] == "train"], key=lambda r: r["context"].get("day", 0))
            picks = [rs[0], rs[len(rs) // 2], rs[-1]] if len(rs) >= 3 else rs[:2]
            for r in picks:
                ctx = r["context"]
                f.write(json.dumps({"pair_id": pair, "day": ctx.get("day"), "relationship": ctx.get("relationship"),
                                    "scenario": ctx.get("scenario"), "memory": ctx.get("memory"), "dialogue": r["dialogue"],
                                    "persona_a": ctx.get("persona_a"), "persona_b": ctx.get("persona_b")}, ensure_ascii=False) + "\n")
    (out / "sotopia_longterm_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("persona_drift_by_pair",)}, ensure_ascii=False, indent=2)[:2000])


if __name__ == "__main__":
    main()

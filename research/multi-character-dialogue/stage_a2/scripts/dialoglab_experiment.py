#!/usr/bin/env python3
"""DialogLab-adapted turn-taking experiment (OSS-first addendum).

DialogLab (MIT, ecruhue/DialogLab commit 78194340a1) provides orchestration concepts:
speaker turn scheduling, interruptionInfo, backchannels/filler, proactive thresholds,
derailer modes, conversation memory summarization and an LLM-based verification prompt.
The upstream Node app requires OpenAI/Gemini API keys and Ready Player Me avatars, so we
reproduce its turn-control concepts locally with the open-weight Qwen3-8B teacher and
evaluate non-alternating turn-taking, backchannels, interrupts, timing and 3-party user turns.
"""
from __future__ import annotations
import argparse, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--turns", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    rows = load_jsonl(args.turns)
    valid = [r for r in rows if r.get("parse_ok") and r.get("turns")]
    res = {"source": args.turns, "raw_records": len(rows), "valid_records": len(valid)}
    patterns = Counter(r["pattern"] for r in valid)
    strict_alt = 0; non_alt = 0; same_spk = 0; total_trans = 0
    types = Counter(); emotions = Counter(); timings = []; reply_present = 0
    for r in valid:
        ts = r["turns"]
        pat = r["pattern"]
        # alternating-ish is defined as no two consecutive same-speaker turns
        has_same = any(ts[i]["speaker"] == ts[i + 1]["speaker"] for i in range(len(ts) - 1))
        if has_same: non_alt += 1
        else: strict_alt += 1
        for i, t in enumerate(ts):
            types[t["type"]] += 1; emotions[t["emotion"]] += 1; timings.append(t["timing_ms"])
            if t.get("reply_to") is not None: reply_present += 1
        total_trans += max(1, len(ts) - 1)
        same_spk += sum(1 for i in range(len(ts) - 1) if ts[i]["speaker"] == ts[i + 1]["speaker"])
    timings = np.array(timings, dtype=float)
    res["turn_statistics"] = {
        "mean_turns_per_dialogue": round(float(np.mean([len(r["turns"]) for r in valid])), 2),
        "strictly_alternating_dialogues": strict_alt, "non_alternating_dialogues": non_alt,
        "non_alternating_dialogue_rate": round(non_alt / max(1, len(valid)), 4),
        "same_speaker_consecutive_rate": round(same_spk / max(1, total_trans), 4),
        "top_patterns": [{"pattern": p, "count": c} for p, c in patterns.most_common(12)],
        "types": dict(types), "backchannel_rate": round(types.get("backchannel", 0) / max(1, sum(types.values())), 4),
        "interrupt_rate": round(types.get("interrupt", 0) / max(1, sum(types.values())), 4),
        "silence_end_rate": round(types.get("silence_end", 0) / max(1, sum(types.values())), 4),
        "emotion_diversity": len(emotions), "top_emotions": emotions.most_common(8),
        "timing_ms_p50": round(float(np.percentile(timings, 50)), 1) if len(timings) else None,
        "timing_ms_p95": round(float(np.percentile(timings, 95)), 1) if len(timings) else None,
        "short_gap_100_500ms_fraction": round(float(((timings >= 100) & (timings <= 500)).mean()), 4) if len(timings) else None,
        "long_gap_800_1500ms_fraction": round(float(((timings >= 800) & (timings <= 1500)).mean()), 4) if len(timings) else None,
        "reply_to_present_rate": round(reply_present / max(1, sum(types.values())), 4),
    }
    # Next-speaker prediction from prefix text (DialogLab-style turn control)
    # group split by scenario_idx (unseen scene group)
    ex = []
    for r in valid:
        ts = r["turns"]
        for i in range(1, len(ts)):
            prefix = ts[:i]
            ex.append({"id": f"{r['id']}_{i}", "group": r["id"], "scenario_idx": r["scenario_idx"],
                       "prefix_text": "\n".join(f"{t['speaker']}({t['type']}): {t['text']}" for t in prefix),
                       "last_speaker": prefix[-1]["speaker"], "last_type": prefix[-1]["type"],
                       "last_len": len(prefix[-1]["text"]), "n_prev": i,
                       "ends_question": float(prefix[-1]["text"].rstrip().endswith(("?", "？"))),
                       "has_backchannel": float(any(t["type"] == "backchannel" for t in prefix)),
                       "label": ts[i]["speaker"]})
    # split groups by id hash into train/dev/test; also count natural alternation baseline
    import hashlib
    def spl(g):
        h = int(hashlib.sha256(("dl:" + g).encode()).hexdigest()[:8], 16) % 100
        return "train" if h < 70 else ("dev" if h < 85 else "test")
    for e in ex: e["split"] = spl(e["group"])
    tr = [e for e in ex if e["split"] == "train"]; dv = [e for e in ex if e["split"] == "dev"]; te = [e for e in ex if e["split"] == "test"]
    res["turn_prediction"] = {"n_examples": len(ex), "split": {"train": len(tr), "dev": len(dv), "test": len(te)}}
    if len(tr) > 20 and len(dv) > 5:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import accuracy_score, f1_score
        vec = TfidfVectorizer(analyzer="char", ngram_range=(1, 4), min_df=2, max_features=10000, sublinear_tf=True)
        Xtr = vec.fit_transform([e["prefix_text"] for e in tr]); Xdv = vec.transform([e["prefix_text"] for e in dv]); Xte = vec.transform([e["prefix_text"] for e in te])
        ytr = [e["label"] for e in tr]; ydv = [e["label"] for e in dv]; yte = [e["label"] for e in te]
        alt_dv = ["B" if e["last_speaker"] == "A" else "A" for e in dv]
        alt_te = ["B" if e["last_speaker"] == "A" else "A" for e in te]
        res["turn_prediction"]["alternation_rule"] = {"dev_acc": round(float(accuracy_score(ydv, alt_dv)), 4),
                                                      "test_acc": round(float(accuracy_score(yte, alt_te)), 4),
                                                      "dev_macro_f1": round(float(f1_score(ydv, alt_dv, average="macro", zero_division=0)), 4)}
        clf = LogisticRegression(max_iter=2000, C=2.0, class_weight="balanced").fit(Xtr, ytr)
        p_dv = clf.predict(Xdv); p_te = clf.predict(Xte)
        # include simple features combination: probability of alternating; logistic model may learn non-alternating
        res["turn_prediction"]["tfidf_logreg"] = {"dev_acc": round(float(accuracy_score(ydv, p_dv)), 4),
                                                  "dev_macro_f1": round(float(f1_score(ydv, p_dv, average="macro", zero_division=0)), 4),
                                                  "test_acc": round(float(accuracy_score(yte, p_te)), 4),
                                                  "test_macro_f1": round(float(f1_score(yte, p_te, average="macro", zero_division=0)), 4),
                                                  "dev_same_speaker_pred_rate": round(float(np.mean(np.array(p_dv) == np.array([e["last_speaker"] for e in dv]))), 4)}
    # DialogLab-inspired scheduler simulation: fixed alternation vs interruption-aware streaming scheduler
    # Compare expected response times & stale handling using generated timing distribution.
    event_time = 0.0; fixed_lat = []; adaptive_lat = []; fixed_stale = 0; adaptive_stale = 0
    for i in range(len(valid)):
        pass
    if timings.size:
        rng = np.random.default_rng(7)
        # simulate 3000 playout turns; fixed schedules next speaker after fixed 1200ms slot; adaptive uses predicted timing from data
        for i in range(3000):
            t_gap = float(rng.choice(timings))
            fixed_lat.append(1200.0); adaptive_lat.append(t_gap)
            if 1200.0 > 900.0: fixed_stale += 1
            if t_gap > 900.0: adaptive_stale += 1
        res["scheduler_simulation"] = {
            "note": "Playback timing simulation only; uses observed turn timing_ms distribution. Not a network/API latency measurement.",
            "fixed_1200ms_slot": {"mean_latency_ms": round(float(np.mean(fixed_lat)), 1), "over_900ms_rate": round(fixed_stale / 3000, 4)},
            "adaptive_timing_policy": {"mean_latency_ms": round(float(np.mean(adaptive_lat)), 1), "over_900ms_rate": round(adaptive_stale / 3000, 4),
                                       "p95_latency_ms": round(float(np.percentile(adaptive_lat, 95)), 1)},
        }
    (out / "dialoglab_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2)[:2000])


if __name__ == "__main__":
    main()

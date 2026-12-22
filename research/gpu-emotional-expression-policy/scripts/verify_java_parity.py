#!/usr/bin/env python3
"""Verifies Python<->Java parity for an exported EPM1 MLP artifact and measures host JVM latency."""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JAVA_SRC = ROOT / "android" / "src" / "dev" / "muse" / "research" / "emotionpolicy"
CLS = ROOT / "results" / "java_classes"
CLS.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mlp_runtime import MLPModel  # noqa: E402

TSV_COLS = ["id", "activity", "situation", "user_utterance", "character_utterance", "persona_exp", "familiarity",
            "shared_history_valence", "shared_history_note", "turn_index", "recent_turn_count", "mood_valence",
            "mood_arousal", "mood_energy", "mood_sleepiness", "occ_dominant", "occ_intensity",
            "occ_secondary_intensity", "continuity_afterglow", "confidence", "contested", "topic_changed",
            "user_distress", "humor_mode", "humor_serious", "prev_preset", "prev_repeat_count",
            "duplicate_evidence", "silence_ms"]

def row_to_tsv(r):
    rt = r.get("runtime", {}) or {}
    p = r.get("persona", {}) or {}
    rel = r.get("relationship", {}) or {}
    def clean(x):
        return str(x).replace("\t", " ").replace("\r", " ").replace("\n", " ")
    vals = [
        r["id"], r.get("activity", ""), r.get("situation", ""), r.get("user_utterance", ""), r.get("character_utterance", ""),
        p.get("expressiveness", 1.0), rel.get("familiarity", 0.5), rel.get("shared_history_valence", 0.0),
        rel.get("shared_history_note", "") or "", r.get("turn_index", 0), len(r.get("recent_turns", []) or []),
        rt.get("mood_valence", 0.0), rt.get("mood_arousal", 0.3), rt.get("mood_energy", 0.6), rt.get("mood_sleepiness", 0.2),
        rt.get("occ_dominant", "neutral"), rt.get("occ_intensity", 0.3), rt.get("occ_secondary_intensity", 0.0),
        rt.get("continuity_afterglow", 0.0), rt.get("confidence", 0.88), bool(rt.get("contested", False)),
        bool(rt.get("topic_changed", False)), bool(rt.get("user_distress", False)), rt.get("humor_mode", "none"),
        bool(rt.get("humor_serious", False)), rt.get("prev_preset", "normal_close"), int(rt.get("prev_repeat_count", 0)),
        bool(rt.get("duplicate_evidence", False)), int(rt.get("silence_ms", 0)),
    ]
    return "\t".join(clean(v) for v in vals)

def pctl(vals, q):
    s = sorted(vals)
    if not s:
        return None
    k = (len(s) - 1) * q / 100.0
    f = int(k); c = min(f + 1, len(s) - 1)
    return round(s[f] + (s[c] - s[f]) * (k - f), 3)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model_dir")
    ap.add_argument("--split", default="test_ood")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    model_dir = Path(args.model_dir)
    rows = [json.loads(l) for l in (ROOT / "data" / "scenarios_all.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = [r for r in rows if r["split"] == args.split]
    if args.limit:
        rows = rows[:args.limit]
    # compile
    java_files = [str(p) for p in JAVA_SRC.glob("*.java")]
    cp = subprocess.run(["javac", "-encoding", "UTF-8", "-d", str(CLS)] + java_files, capture_output=True, text=True)
    if cp.returncode != 0:
        print(cp.stdout); print(cp.stderr); raise SystemExit(1)
    tsv_in = ROOT / "results" / "_java_parity_input.tsv"
    tsv_out = ROOT / "results" / "_java_parity_output.tsv"
    tsv_in.write_text("\n".join(row_to_tsv(r) for r in rows) + "\n", encoding="utf-8")
    cp = subprocess.run(["java", "-cp", str(CLS), "dev.muse.research.emotionpolicy.EmotionPolicyCli", str(model_dir), str(tsv_in), str(tsv_out)], capture_output=True, text=True, encoding="utf-8")
    if cp.returncode != 0:
        print(cp.stdout); print(cp.stderr); raise SystemExit(1)
    out_lines = tsv_out.read_text(encoding="utf-8").splitlines()
    header = out_lines[0].split("\t")
    java = {}
    for line in out_lines[1:]:
        c = line.split("\t")
        java[c[0]] = dict(zip(header, c))
    py_model = MLPModel(model_dir)
    match = {k: 0 for k in ("preset", "gesture", "emotion", "target", "mode", "continuity")}
    conf_diffs = []; int_diffs = []; lats = []
    for r in rows:
        p = py_model.predict_one(r)
        j = java[r["id"]]
        for k in match:
            match[k] += int(str(j[k]) == str(p[k]))
        conf_diffs.append(abs(float(j["confidence"]) - float(p["confidence"])))
        int_diffs.append(abs(float(j["intensity"]) - float(p["emotion_intensity"])))
        lats.append(float(j["latency_us"]))
    n = len(rows)
    res = {
        "model_dir": str(model_dir), "split": args.split, "n": n,
        "argmax_match_rate": {k: round(100.0 * v / max(1, n), 2) for k, v in match.items()},
        "max_confidence_diff": round(max(conf_diffs), 6) if conf_diffs else None,
        "max_intensity_diff": round(max(int_diffs), 6) if int_diffs else None,
        "java_host_latency_us": {"p50": pctl(lats, 50), "p95": pctl(lats, 95), "p99": pctl(lats, 99), "mean": round(statistics.mean(lats), 3) if lats else None, "n": n},
        "note": "Host JVM (desktop JDK 17) measurement, NOT Android device latency. Model load time excluded.",
    }
    out = Path(args.out) if args.out else ROOT / "results" / f"java_parity_{model_dir.name}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()

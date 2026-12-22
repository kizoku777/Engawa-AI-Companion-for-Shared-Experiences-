#!/usr/bin/env python3
"""Compute Phase 8 simulated game commentary metrics (heuristic proxies, no paid API)."""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import a6_labels as L  # noqa: E402


def pct(vals, p):
    s = sorted(vals)
    return float(s[min(len(s) - 1, max(0, int(round((len(s) - 1) * p))))]) if s else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--out", default=str(ROOT / "results" / "sim_metrics.json"))
    args = ap.parse_args()
    d = Path(args.dir)
    res = {}
    for f in sorted(d.glob("*.jsonl")):
        cond = f.stem
        rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        if not rows:
            continue
        texts = [r.get("generated", "") for r in rows]
        cl = [L.compact(t) for t in texts]
        lens = [len(c) for c in cl]
        rep = []
        for c in cl:
            if len(c) < 5:
                rep.append(0.0)
            else:
                g = {c[i:i + 4] for i in range(len(c) - 3)}
                rep.append(1.0 - len(g) / max(1, len(c) - 3))
        len_ok = [x for x in lens if 0 < x <= 40]
        gr = []
        for r in rows:
            k, ratio, terms = L.term_overlap(r.get("generated", ""), (r.get("event", "") + " " + r.get("hud", "")))
            gr.append((k > 0, ratio))
        lat = [r["latency_s"] for r in rows if r.get("latency_s") is not None]
        toks = [r.get("output_tokens", 0) for r in rows]
        res[cond] = {
            "n": len(rows), "mean_char_len": round(statistics.mean(lens), 2) if lens else 0,
            "short_le_40_rate": round(sum(1 for x in lens if 0 < x <= 40) / len(rows), 4),
            "empty_rate": round(sum(1 for x in lens if x == 0) / len(rows), 4),
            "mean_4gram_repeat_rate": round(statistics.mean(rep), 4),
            "event_grounded_rate": round(statistics.mean(1.0 if g[0] else 0.0 for g in gr), 4),
            "event_grounding_mean_ratio": round(statistics.mean(g[1] for g in gr), 4),
            "future_leak_cue_rate": round(sum(1 for t in texts if L.future_leak_cues(t)) / len(rows), 4),
            "question_rate": round(sum(1 for t in texts if L.QUESTION_RE.search(t)) / len(rows), 4),
            "speaker_prefix_leak_rate": round(sum(1 for t in texts if t.lstrip().startswith(("G:", "P:", "G：", "P："))) / len(rows), 4),
            "latency_p50_s": round(pct(lat, 0.5), 3) if lat else None,
            "latency_p95_s": round(pct(lat, 0.95), 3) if lat else None,
            "decode_tok_per_s_mean": round(sum(toks) / max(1e-9, sum(lat)), 2) if lat else None,
        }
    Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Compute automated metrics for Stage A6 generated commentary (no paid API, no human claims)."""
from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import a6_labels as L  # noqa: E402


def shingles(text: str, n: int = 8) -> set[str]:
    c = L.compact(text)
    return {c[i:i + n] for i in range(max(0, len(c) - n + 1))}


def pct(vals, p):
    if not vals:
        return 0.0
    s = sorted(vals)
    k = min(len(s) - 1, max(0, int(round((len(s) - 1) * p))))
    return float(s[k])


def score_texts(rows: list[dict], train_shingles: list[set[str]]):
    n = len(rows)
    out = {"n": n}
    texts = [r.get("generated", "") for r in rows]
    if not n:
        return out
    cl = [L.compact(t) for t in texts]
    lens = [len(c) for c in cl]
    out["empty_rate"] = round(sum(1 for c in cl if not c) / n, 4)
    out["mean_char_len"] = round(statistics.mean(lens), 2)
    out["median_char_len"] = round(statistics.median(lens), 2)
    out["p50_char_len"] = round(pct(lens, 0.5), 2)
    out["p95_char_len"] = round(pct(lens, 0.95), 2)
    out["short_le_40_rate"] = round(sum(1 for x in lens if 0 < x <= 40) / n, 4)
    out["long_ge_80_rate"] = round(sum(1 for x in lens if x >= 80) / n, 4)
    # repetition
    rep = []
    distinct = []
    for c in cl:
        if len(c) < 5:
            distinct.append(1.0)
            rep.append(0.0)
            continue
        g = {c[i:i + 4] for i in range(len(c) - 3)}
        total = max(1, len(c) - 3)
        distinct.append(len(g) / total)
        rep.append(1.0 - len(g) / total)
    out["mean_4gram_repeat_rate"] = round(statistics.mean(rep), 4)
    out["mean_distinct_4gram_ratio"] = round(statistics.mean(distinct), 4)
    # style cues
    out["question_rate"] = round(sum(1 for t in texts if L.QUESTION_RE.search(t)) / n, 4)
    out["laugh_rate"] = round(sum(1 for t in texts if L.LAUGH_RE.search(t)) / n, 4)
    out["tsukkomi_cue_rate"] = round(sum(1 for t in texts if L.TSUKKOMI_RE.search(t)) / n, 4)
    out["boke_cue_rate"] = round(sum(1 for t in texts if L.BOKE_RE.search(t)) / n, 4)
    out["future_leak_cue_rate"] = round(sum(1 for t in texts if L.future_leak_cues(t)) / n, 4)
    out["duplicate_output_rate"] = round(1.0 - len(set(cl)) / max(1, len(cl)), 4)
    # grounding + context relevance proxies
    grounded, ratios, ref_sim, ctx_sim = [], [], [], []
    for r, t in zip(rows, texts):
        inp = r.get("input") or {}
        hud = ((inp.get("screen") or {}).get("hud_text") or "")
        k, ratio, _ = L.term_overlap(t, hud)
        grounded.append(1.0 if k > 0 else 0.0)
        ratios.append(ratio)
        ref = (r.get("reference") or {}).get("text") or ""
        ref_sim.append(L.char_overlap(t, ref))
        prev = " ".join(p.get("text", "") for p in (inp.get("prev") or [])[-3:])
        ctx = f"{inp.get('game_title', '')} {hud} {prev}"
        # char 2-gram containment with context
        ba = {L.compact(t)[i:i + 2] for i in range(max(0, len(L.compact(t)) - 1))}
        cb = {L.compact(ctx)[i:i + 2] for i in range(max(0, len(L.compact(ctx)) - 1))}
        ctx_sim.append(len(ba & cb) / max(1, len(ba)) if ba else 0.0)
    out["hud_grounded_rate"] = round(statistics.mean(grounded), 4)
    out["hud_grounding_mean_ratio"] = round(statistics.mean(ratios), 4)
    out["off_topic_proxy_rate"] = round(sum(1 for s in ctx_sim if s < 0.02) / n, 4)
    out["context_containment_mean"] = round(statistics.mean(ctx_sim), 4)
    out["reference_bigram_containment_mean"] = round(statistics.mean(ref_sim), 4)
    # memorization: any 8-char shingle identical to any train human utterance
    mem = 0
    for c in cl:
        if len(c) < 8:
            continue
        sh = shingles(c, 8)
        if any(sh & ts for ts in train_shingles):
            mem += 1
    out["train_8gram_memorization_rate"] = round(mem / n, 4)
    # latency
    lat = [r.get("latency_s") for r in rows if r.get("latency_s") is not None]
    if lat:
        out["latency_p50_s"] = round(pct(lat, 0.5), 4)
        out["latency_p95_s"] = round(pct(lat, 0.95), 4)
        out["latency_mean_s"] = round(statistics.mean(lat), 4)
        toks = [r.get("output_tokens", 0) for r in rows]
        out["mean_output_tokens"] = round(statistics.mean(toks), 2)
        out["decode_tok_per_s_mean"] = round(sum(toks) / max(1e-9, sum(lat)), 2)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gen-dir", required=True)
    ap.add_argument("--dataset-dir", required=True)
    ap.add_argument("--judge-file", default="")
    ap.add_argument("--out", default=str(ROOT / "results" / "generation_metrics.json"))
    ap.add_argument("--max-mem-corpus", type=int, default=3000)
    args = ap.parse_args()
    gd = Path(args.gen_dir)
    dd = Path(args.dataset_dir)
    train_rows = []
    p = dd / "next_utterance_train.jsonl"
    if p.exists():
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines()):
            if line.strip():
                train_rows.append(json.loads(line))
                if i >= args.max_mem_corpus:
                    break
    train_shingles = [shingles(r["target"]["text"], 8) for r in train_rows]
    results = {}
    ref_rows = None
    for f in sorted(gd.glob("generations_*.jsonl")):
        cond = f.stem.replace("generations_", "")
        rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        if not rows:
            continue
        results[cond] = score_texts(rows, train_shingles)
        if ref_rows is None:
            # human reference baseline on the same contexts
            ref_rows = []
            for r in rows:
                ref = r.get("reference") or {}
                ref_rows.append({"generated": ref.get("text", ""), "input": r.get("input"), "reference": ref})
            results["HUMAN_REFERENCE"] = score_texts(ref_rows, train_shingles)
    if args.judge_file and Path(args.judge_file).exists():
        jrows = [json.loads(x) for x in Path(args.judge_file).read_text(encoding="utf-8").splitlines() if x.strip()]
        by = {}
        for j in jrows:
            by.setdefault(j["condition"], []).append(j)
        judge = {}
        for cond, rows in by.items():
            ok = [r for r in rows if r.get("total") is not None]
            if not ok:
                continue
            entry = {"n_scored": len(ok), "n_total": len(rows),
                     "total_mean": round(statistics.mean(r["total"] for r in ok), 2)}
            for k in ("natural", "banter", "tempo", "humor", "grounding", "topic"):
                vals = [r["scores"].get(k) for r in ok if isinstance(r["scores"].get(k), (int, float))]
                if vals:
                    entry[k + "_mean_10"] = round(statistics.mean(vals), 2)
            judge[cond] = entry
        results["llm_judge"] = judge
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Stage A7.2 Phase 4/5: banter chemistry and single-character quality analysis.

Heuristic proxies only (not human fun/naturalness truth). Analyzes full A7 920 rows
plus new A7.2 actual generations S1/T1/T2 when present.
"""
from __future__ import annotations
import csv
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
import a72_core as C

OUT = ROOT / "results"
AGREE_MARKERS = ["たしかに", "そうだね", "そうだよ", "なるほど", "うん", "うんうん", "それな", "わかる", "同感", "その通り", "確かに", "いいね", "そうそう"]
HUMOR_MARKERS = ["笑", "あはは", "はは", "ふふ", "ウケる", "面白", "冗談", "まさか", "なわけ", "草", "w", "ツッコミ", "ボケ"]
TEASE_MARKERS = ["からか", "意地悪", "照れ", "顔赤", "弱虫", "へたっぴ", "下手", "ドジ", "心配性", "大げさ", "オーバー", "大袈裟"]
DISAGREE_MARKERS = ["いや", "でも", "違う", "そうじゃない", "ちょっと", "ないない", "それはない", "反対", "むしろ", "でもさ", "だけど"]
EXPLAIN_MARKERS = ["つまり", "要するに", "具体的には", "まず", "次に", "したがって", "ポイントは", "まとめると", "について"]
ASSISTANT_MARKERS = ["アシスタント", "お手伝い", "ご質問", "承知", "提案します", "以下に", "まとめます", "いかがでしょう"]
SINGLE_ADDRESS = ["ね", "よ", "？", "見て", "行こう", "一緒", "どう", "ない？", "大丈夫", "がんば", "休もう", "見える？", "思う"]


def split_lines(r, sc):
    p = C.canonical_parse(r, sc["mode"])
    return p, [x["text"] for x in p["lines"]], [x["speaker"] for x in p["lines"]], [x["speaker"] + ": " + x["text"] for x in p["lines"]]


def en_jp_len(t):
    return len(C.norm(t))


def pair_reaction(prev_t, cur_t):
    """Reaction proxy: reaction cue + content overlap/response pattern to previous line."""
    cues = ["でも", "いや", "それ", "そこ", "なんで", "どうして", "ちょっと", "まさか", "たしかに", "なるほど", "うん", "えっ", "うわ", "あれ", "そう", "じゃあ", "けど", "から", "でしょ", "かよ", "なの", "ない", "ある", "見て", "行く", "やる"]
    cue = any(c in cur_t for c in cues)
    ov = C.overlap(prev_t, cur_t)
    return bool(cue or ov >= 0.12), ov


def line_metrics(r, sc):
    p, texts, sps, tagged = split_lines(r, sc)
    strict = p["strict_parse"] and not bool(r.get("timed_out"))
    joined = " ".join(texts)
    out = {"strict": strict, "line_count": len(texts), "texts": texts, "speakers": sps, "mode": sc["mode"],
           "all_A": all(s == "A" for s in sps) if sps else False,
           "both_speakers": len(set(sps)) >= 2, "mean_chars": round(statistics.mean([len(t) for t in texts]), 1) if texts else None,
           "question_end_rate": round(sum(1 for t in texts if t.endswith(("？", "?"))) / len(texts), 4) if texts else None,
           "assistant_marker": any(m in joined for m in ASSISTANT_MARKERS) or any(m in joined for m in C.ASSISTANT_PHRASES),
           "explain_marker": any(m in joined for m in EXPLAIN_MARKERS),
           "humor_marker": any(m in joined for m in HUMOR_MARKERS),
           "tease_marker": any(m in joined for m in TEASE_MARKERS),
           "disagree_marker": any(m.lower() in joined.lower() for m in DISAGREE_MARKERS),
           "agreement_only": len(texts) > 0 and all((len(C.norm(t)) <= 8 and any(a in t for a in AGREE_MARKERS)) or any(a == C.norm(t) for a in AGREE_MARKERS) for t in texts),
           "address_markers": sum(1 for t in texts if any(a in t for a in SINGLE_ADDRESS)),
           "meta": bool(p["error"]), "parse_error": p["error"]}
    if sc["mode"] == "duo" and len(texts) >= 2:
        reactions = []; overlaps = []; para = 0; alt_ok = 0
        for i in range(1, len(texts)):
            rx, ov = pair_reaction(texts[i - 1], texts[i])
            reactions.append(rx); overlaps.append(ov)
            if sps[i] != sps[i - 1] or len(set(sps)) >= 2:
                alt_ok += 1
            if ov >= 0.55 or (any(a in texts[i] for a in AGREE_MARKERS) and len(C.norm(texts[i])) <= 12):
                para += 1
        out.update({
            "reaction_to_prev_rate": round(sum(reactions) / len(reactions), 4),
            "mean_prev_overlap": round(statistics.mean(overlaps), 4),
            "agreement_or_paraphrase_rate": round(para / (len(texts) - 1), 4),
            "adjacent_change_rate": round(alt_ok / (len(texts) - 1), 4),
        })
        # banter chemistry proxy 0-100
        score = 0.0
        score += 15 if len(set(sps)) >= 2 else 0
        score += 10 * out["adjacent_change_rate"] if "adjacent_change_rate" in out else 0
        score += 20 * out["reaction_to_prev_rate"]
        score += 20 * (1 - out["agreement_or_paraphrase_rate"])
        score += 10 if out["humor_marker"] else 0
        score += 5 if out["tease_marker"] else 0
        score += 5 if out["disagree_marker"] else 0
        score += 10 if (out["mean_chars"] is not None and out["mean_chars"] <= 28) else (5 if out["mean_chars"] and out["mean_chars"] <= 36 else 0)
        score += 5 if not out["assistant_marker"] and not out["explain_marker"] else 0
        out["banter_chemistry_proxy_100"] = round(score, 2)
    else:
        out["banter_chemistry_proxy_100"] = None
    if sc["mode"] == "single":
        # single companion proxy: natural A-only multi-line, user address, no fake 2nd speaker/assistant
        sc_score = 0.0
        sc_score += 25 if out["all_A"] and out["line_count"] > 0 else 0
        sc_score += 15 if out["line_count"] >= 2 else (8 if out["line_count"] == 1 else 0)
        sc_score += 15 if out["address_markers"] >= 1 else 0
        sc_score += 15 if not out["assistant_marker"] and not out["explain_marker"] else 0
        sc_score += 15 if (out["mean_chars"] is not None and out["mean_chars"] <= 28) else 5
        sc_score += 10 if (out["question_end_rate"] is not None and out["question_end_rate"] <= 0.5) else 5
        sc_score += 5 if not out["agreement_only"] else 0
        out["single_companion_proxy_100"] = round(sc_score, 2)
    else:
        out["single_companion_proxy_100"] = None
    return out


def summarize_metrics(rows, scs):
    ms = []
    for r in rows:
        sc = scs.get(r.get("scenario_id"))
        if not sc:
            continue
        ms.append(line_metrics(r, sc))
    n = len(ms)
    if not n:
        return {"n": 0}
    strict = [m for m in ms if m["strict"]]
    def mean(key, base=None):
        vals = [m.get(key) for m in (base or ms) if isinstance(m.get(key), (int, float))]
        return round(statistics.mean(vals), 2) if vals else None
    duo_strict = [m for m in strict if m["mode"] == "duo"]
    single_strict = [m for m in strict if m["mode"] == "single"]
    return {
        "n": n, "strict_rate": round(len(strict) / n, 4), "strict_n": len(strict),
        "barely_meaningful_lines": mean("line_count", strict),
        "multi_line_rate": round(sum(1 for m in strict if m["line_count"] >= 2) / len(strict), 4) if strict else None,
        "both_speaker_rate_duo": round(sum(1 for m in duo_strict if m["both_speakers"]) / len(duo_strict), 4) if duo_strict else None,
        "reaction_to_prev_rate": mean("reaction_to_prev_rate", duo_strict),
        "agreement_or_paraphrase_rate": mean("agreement_or_paraphrase_rate", duo_strict),
        "adjacent_change_rate": mean("adjacent_change_rate", duo_strict),
        "mean_prev_overlap": mean("mean_prev_overlap", duo_strict),
        "humor_marker_rate": round(sum(1 for m in strict if m["humor_marker"]) / len(strict), 4) if strict else None,
        "tease_marker_rate": round(sum(1 for m in strict if m["tease_marker"]) / len(strict), 4) if strict else None,
        "disagree_marker_rate": round(sum(1 for m in strict if m["disagree_marker"]) / len(strict), 4) if strict else None,
        "question_end_rate": mean("question_end_rate", strict),
        "assistant_or_explain_rate": round(sum(1 for m in strict if m["assistant_marker"] or m["explain_marker"]) / len(strict), 4) if strict else None,
        "all_A_rate_single": round(sum(1 for m in single_strict if m["all_A"]) / len(single_strict), 4) if single_strict else None,
        "mean_chars": mean("mean_chars", strict),
        "banter_chemistry_proxy_100": mean("banter_chemistry_proxy_100", duo_strict),
        "single_companion_proxy_100": mean("single_companion_proxy_100", single_strict),
    }


def load_new(path):
    rows = []
    for r in C.load_jsonl(path):
        if r.get("scenario_id") and r.get("method"):
            rows.append(r)
    # latest unique
    d = {}
    for r in rows:
        d[(r["scenario_id"], r["method"])] = r
    return list(d.values())


def main():
    scs = C.load_scenarios()
    a7_rows = list(C.load_a7_unique_rows().values())
    single_scs = C.load_scenarios(str(ROOT / "data" / "scenarios_a72_single.jsonl"))
    banter_scs = C.load_scenarios(str(ROOT / "data" / "scenarios_a72_banter.jsonl"))
    single_ids = set(single_scs)
    banter_ids = set(banter_scs)
    a7_by_method = {}
    for m in "ABCDEFGHIJKL":
        rs = [r for r in a7_rows if r.get("method") == m]
        if rs:
            a7_by_method[m] = summarize_metrics(rs, scs)
    a7_single_subset = {}
    for m in "ABCDEFGHIJKL":
        rs = [r for r in a7_rows if r.get("method") == m and r.get("scenario_id") in single_ids]
        if rs:
            a7_single_subset[m] = summarize_metrics(rs, scs)
    a7_banter_subset = {}
    for m in "ABCDEFGHIJKL":
        rs = [r for r in a7_rows if r.get("method") == m and r.get("scenario_id") in banter_ids]
        if rs:
            a7_banter_subset[m] = summarize_metrics(rs, scs)

    # new generations
    single_new = load_new(ROOT / "data" / "deepseek_single.jsonl")
    banter_new = load_new(ROOT / "data" / "deepseek_banter.jsonl")
    new_single = {}
    if single_new:
        new_single["S1_single_natural"] = summarize_metrics(single_new, single_scs)
    new_banter = {}
    for m in ["T1_banter_chemistry", "T2_long_session_variety"]:
        rs = [r for r in banter_new if r.get("method") == m]
        if rs:
            new_banter[m] = summarize_metrics(rs, banter_scs)
    # A7 baseline on same subsets (overall/top methods) for comparison
    base_single_all = summarize_metrics([r for r in a7_rows if r.get("scenario_id") in single_ids], scs) if single_ids else {"n": 0}
    base_banter_all = summarize_metrics([r for r in a7_rows if r.get("scenario_id") in banter_ids], scs) if banter_ids else {"n": 0}
    # qualitative examples: strict outputs from single/new and banter/new
    def examples(rows, scs_local, limit=8):
        out = []
        for r in rows:
            sc = scs_local.get(r.get("scenario_id"))
            if not sc: continue
            p = C.canonical_parse(r, sc["mode"])
            if p["strict_parse"] and p["lines"]:
                out.append({"scenario_id": r["scenario_id"], "method": r.get("method"), "mode": sc["mode"], "genre": sc["genre"],
                            "user_utterance": sc.get("user_utterance"),
                            "lines": [f"{x['speaker']}: {x['text']}" for x in p["lines"]]})
            if len(out) >= limit: break
        return out
    result = {
        "schema": "engawa-a72-banter-single-v1",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "heuristic_note": "Banter chemistry and single companion proxies are deterministic heuristics over actual DeepSeek outputs; NOT human fun/naturalness evaluation.",
        "a7_overall_by_method": a7_by_method,
        "a7_single_subset_by_method": a7_single_subset,
        "a7_single_subset_all_methods": base_single_all,
        "a7_banter_subset_by_method": a7_banter_subset,
        "a7_banter_subset_all_methods": base_banter_all,
        "new_single_S1": new_single,
        "new_banter_T1_T2": new_banter,
        "new_single_examples": examples(single_new, single_scs) if single_new else [],
        "new_banter_examples": examples(banter_new, banter_scs) if banter_new else [],
    }
    (OUT / "banter_single_analysis.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # CSV
    rows = []
    for m, s in a7_by_method.items():
        rows.append({"dataset": "A7_920_all", "name": m, **s})
    for m, s in new_single.items():
        rows.append({"dataset": "A7.2_single_12scenes", "name": m, **s})
    for m, s in new_banter.items():
        rows.append({"dataset": "A7.2_banter_12scenes", "name": m, **s})
    rows.append({"dataset": "A7_baseline_same_single12", "name": "A7_A-H", **base_single_all})
    rows.append({"dataset": "A7_baseline_same_banter12", "name": "A7_A-H", **base_banter_all})
    cols = ["dataset", "name", "n", "strict_rate", "multi_line_rate", "both_speaker_rate_duo", "reaction_to_prev_rate",
            "agreement_or_paraphrase_rate", "adjacent_change_rate", "humor_marker_rate", "tease_marker_rate", "disagree_marker_rate",
            "question_end_rate", "assistant_or_explain_rate", "all_A_rate_single", "mean_chars", "banter_chemistry_proxy_100", "single_companion_proxy_100"]
    with open(OUT / "banter_single_comparison.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    def pick(d, m): return d.get(m, {})
    print("A72_BANTER_SINGLE_DONE", json.dumps({
        "a7_best_banter_proxy": max(((m, s.get("banter_chemistry_proxy_100")) for m, s in a7_by_method.items() if s.get("banter_chemistry_proxy_100") is not None), key=lambda x: x[1], default=None),
        "a7_best_single_proxy": max(((m, s.get("single_companion_proxy_100")) for m, s in a7_by_method.items() if s.get("single_companion_proxy_100") is not None), key=lambda x: x[1], default=None),
        "new_single": {m: {"n": s["n"], "strict": s["strict_rate"], "proxy": s.get("single_companion_proxy_100"), "multi": s.get("multi_line_rate"), "assistant": s.get("assistant_or_explain_rate")} for m, s in new_single.items()},
        "new_banter": {m: {"n": s["n"], "strict": s["strict_rate"], "proxy": s.get("banter_chemistry_proxy_100"), "agree_para": s.get("agreement_or_paraphrase_rate"), "reaction": s.get("reaction_to_prev_rate")} for m, s in new_banter.items()},
        "base_single": {"n": base_single_all.get("n"), "proxy": base_single_all.get("single_companion_proxy_100")},
        "base_banter": {"n": base_banter_all.get("n"), "proxy": base_banter_all.get("banter_chemistry_proxy_100")},
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Stage A7.2 Phase 4/5: banter chemistry and single-character quality analysis.

Deterministic heuristic proxies only (NOT human fun/naturalness truth and NOT
semantic-reaction evidence). Analyzes the full A7 920-row latest-wins set plus
new A7.2 actual generations S1/T1/T2 when present.

Post-audit corrections (G19 scope-3 findings F1-F6):
- baseline rows labelled A7_A-H strictly filter methods A-H (all-12 included
  only under explicitly labelled keys/rows);
- every per-mode summary/table computes ALL columns on strict rows of that
  mode (single-only / duo-only) with its own denominator;
- the old semantic-sounding reaction metric is replaced by explicit lexical
  cue-only / overlap-only / both / neither transition components;
- adjacent_change_rate counts only true speaker changes (same-speaker adjacent
  turns are not changes);
- single_companion_proxy_100 is labelled a strict-conditional
  format/parse/address proxy; parser-guaranteed all_A is reported separately
  and a core-75 score excluding the 25 all_A points is also reported;
- all-attempt strict rates are stored beside every strict-conditional proxy;
- duo strict rows missing a banter proxy (e.g. one-line outputs) are counted
  explicitly instead of silently dropped.
"""
from __future__ import annotations
import csv
import hashlib
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MCD = ROOT.parent
import a72_core as C

OUT = ROOT / "results"
AGREE_MARKERS = ["たしかに", "そうだね", "そうだよ", "なるほど", "うん", "うんうん", "それな", "わかる", "同感", "その通り", "確かに", "いいね", "そうそう"]
HUMOR_MARKERS = ["笑", "あはは", "はは", "ふふ", "ウケる", "面白", "冗談", "まさか", "なわけ", "草", "w", "ツッコミ", "ボケ"]
TEASE_MARKERS = ["からか", "意地悪", "照れ", "顔赤", "弱虫", "へたっぴ", "下手", "ドジ", "心配性", "大げさ", "オーバー", "大袈裟"]
DISAGREE_MARKERS = ["いや", "でも", "違う", "そうじゃない", "ちょっと", "ないない", "それはない", "反対", "むしろ", "でもさ", "だけど"]
EXPLAIN_MARKERS = ["つまり", "要するに", "具体的には", "まず", "次に", "したがって", "ポイントは", "まとめると", "について"]
ASSISTANT_MARKERS = ["アシスタント", "お手伝い", "ご質問", "承知", "提案します", "以下に", "まとめます", "いかがでしょう"]
SINGLE_ADDRESS = ["ね", "よ", "？", "見て", "行こう", "一緒", "どう", "ない？", "大丈夫", "がんば", "休もう", "見える？", "思う"]
REACTION_CUES = ["でも", "いや", "それ", "そこ", "なんで", "どうして", "ちょっと", "まさか", "たしかに", "なるほど", "うん", "えっ", "うわ", "あれ", "そう", "じゃあ", "けど", "から", "でしょ", "かよ", "なの", "ない", "ある", "見て", "行く", "やる"]
OVERLAP_THRESHOLD = 0.12

# Actual read dependencies of the analyzer (relative to research/multi-character-dialogue/).
ANALYZER_READ_DEPENDENCIES = [
    "stage_a7_2/scripts/analyze_banter_single_a72.py",
    "stage_a7_2/scripts/a72_core.py",
    "stage_a7_2/scripts/a7_prompts_snapshot.py",
    "stage_a7_2/data/scenarios_a7.jsonl",
    "stage_a7_2/data/scenarios_a72_single.jsonl",
    "stage_a7_2/data/scenarios_a72_banter.jsonl",
    "stage_a7_2/data/deepseek_single.jsonl",
    "stage_a7_2/data/deepseek_banter.jsonl",
    "stage_a7/data/scenarios_a7.jsonl",
    "stage_a7/data/deepseek_raw.jsonl",
    "stage_a7/data/deepseek_extension.jsonl",
]
REPORT_GENERATOR_DEP = "stage_a7_2/scripts/build_reports_a72.py"

METRIC_DEFINITIONS = {
    "banter_chemistry_proxy_100": (
        "Deterministic lexical/structural heuristic on strict duo rows only (strict-conditional). "
        "Includes a 25-point fixed floor when both speakers are present (both-speaker floor); "
        "effective variable range is 0-75. NOT semantic reaction quality and NOT human fun/naturalness."
    ),
    "single_companion_proxy_100": (
        "Strict-conditional format/parse/address proxy on strict single rows only. "
        "Includes 25 points for all_A, which is guaranteed by the single-mode parser; "
        "all_A_rate_single is reported separately and single_companion_proxy_core_75 excludes those 25 points. "
        "Always read beside all-attempt strict_rate/strict_n. NOT naturalness."
    ),
    "lexical_cue_or_overlap_rate": (
        "Replacement for the old reaction metric. Fraction of adjacent duo transitions where the current line "
        "contains any substring cue in REACTION_CUES OR character-bigram overlap >= 0.12. "
        "Dominated by lexical substring cues; NOT semantic reaction evidence. "
        "Also decomposed into cue_only / overlap_only / both / neither transition categories."
    ),
    "adjacent_change_rate": (
        "True fraction of adjacent duo transitions whose speaker differs; same-speaker adjacent turns count as no change."
    ),
    "lexical_cue_involved_rate": "Transitions with a substring cue (cue_only + both).",
    "overlap_involved_rate": "Transitions with character-bigram overlap >= 0.12 (overlap_only + both).",
    "all_A_rate_single": "Fraction of strict single-mode rows whose parsed speakers are all A (parser-guaranteed in single mode).",
    "single_companion_proxy_core_75": "single_companion_proxy_100 minus the 25 parser-guaranteed all_A points (range 0-75).",
}


def split_lines(r, sc):
    p = C.canonical_parse(r, sc["mode"])
    return p, [x["text"] for x in p["lines"]], [x["speaker"] for x in p["lines"]], [x["speaker"] + ": " + x["text"] for x in p["lines"]]


def en_jp_len(t):
    return len(C.norm(t))


def classify_transition(prev_t, cur_t):
    """Lexical cue / character-overlap decomposition for one adjacent transition.

    This is the corrected replacement for the old `pair_reaction` helper. It is a
    surface lexical heuristic, not a semantic reaction judgement.
    """
    cue = any(c in cur_t for c in REACTION_CUES)
    ov = C.overlap(prev_t, cur_t)
    overlap_hit = ov >= OVERLAP_THRESHOLD
    if cue and overlap_hit:
        category = "both"
    elif cue:
        category = "cue_only"
    elif overlap_hit:
        category = "overlap_only"
    else:
        category = "neither"
    return {
        "cue": bool(cue),
        "overlap_hit": bool(overlap_hit),
        "overlap": ov,
        "cue_only": category == "cue_only",
        "overlap_only": category == "overlap_only",
        "both": category == "both",
        "neither": category == "neither",
        "cue_involved": bool(cue),
        "overlap_involved": bool(overlap_hit),
        "cue_or_overlap": bool(cue or overlap_hit),
        "category": category,
    }


def pair_reaction(prev_t, cur_t):
    """Backward-compatible numeric tuple: (lexical_cue_or_overlap, overlap)."""
    t = classify_transition(prev_t, cur_t)
    return bool(t["cue_or_overlap"]), t["overlap"]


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
        cats = Counter()
        overlaps = []
        para = 0
        speaker_changes = 0
        n_trans = len(texts) - 1
        for i in range(1, len(texts)):
            t = classify_transition(texts[i - 1], texts[i])
            cats[t["category"]] += 1
            overlaps.append(t["overlap"])
            if sps[i] != sps[i - 1]:
                speaker_changes += 1
            if t["overlap"] >= 0.55 or (any(a in texts[i] for a in AGREE_MARKERS) and len(C.norm(texts[i])) <= 12):
                para += 1
        cue_or_overlap_hits = cats["cue_only"] + cats["overlap_only"] + cats["both"]
        out.update({
            "transition_count": n_trans,
            "speaker_change_count": speaker_changes,
            "adjacent_change_rate": round(speaker_changes / n_trans, 4),
            "lexical_cue_or_overlap_rate": round(cue_or_overlap_hits / n_trans, 4),
            "cue_only_rate": round(cats["cue_only"] / n_trans, 4),
            "overlap_only_rate": round(cats["overlap_only"] / n_trans, 4),
            "both_rate": round(cats["both"] / n_trans, 4),
            "neither_rate": round(cats["neither"] / n_trans, 4),
            "lexical_cue_involved_rate": round((cats["cue_only"] + cats["both"]) / n_trans, 4),
            "overlap_involved_rate": round((cats["overlap_only"] + cats["both"]) / n_trans, 4),
            "transition_category_counts": dict(cats),
            "mean_prev_overlap": round(statistics.mean(overlaps), 4),
            "agreement_or_paraphrase_rate": round(para / n_trans, 4),
        })
        # Banter chemistry proxy 0-100. The both-speaker component is an explicit
        # 25-point floor (previously 15 + 10*adjacent_change_rate, where the buggy
        # adjacency term was 1.0 for every both-speaker row). The true adjacent
        # change rate is reported separately and is NOT used to silently miscount.
        sub = {}
        sub["both_speaker_floor"] = 25 if len(set(sps)) >= 2 else 0
        sub["lexical_cue_or_overlap"] = round(20 * out["lexical_cue_or_overlap_rate"], 2)
        sub["non_agreement_or_paraphrase"] = round(20 * (1 - out["agreement_or_paraphrase_rate"]), 2)
        sub["humor_marker"] = 10 if out["humor_marker"] else 0
        sub["tease_marker"] = 5 if out["tease_marker"] else 0
        sub["disagree_marker"] = 5 if out["disagree_marker"] else 0
        sub["brevity"] = 10 if (out["mean_chars"] is not None and out["mean_chars"] <= 28) else (5 if out["mean_chars"] and out["mean_chars"] <= 36 else 0)
        sub["no_assistant_or_explain"] = 5 if not out["assistant_marker"] and not out["explain_marker"] else 0
        score = sum(sub.values())
        out["banter_proxy_sub_scores"] = sub
        out["banter_proxy_fixed_floor"] = sub["both_speaker_floor"]
        out["banter_proxy_effective_max_variable"] = 100 - sub["both_speaker_floor"]
        out["banter_chemistry_proxy_100"] = round(score, 2)
    else:
        out["banter_chemistry_proxy_100"] = None
        out["banter_proxy_sub_scores"] = None
    if sc["mode"] == "single":
        # strict-conditional format/parse/address proxy (not naturalness)
        sub = {}
        sub["all_A_parser_guaranteed"] = 25 if out["all_A"] and out["line_count"] > 0 else 0
        sub["multi_line"] = 15 if out["line_count"] >= 2 else (8 if out["line_count"] == 1 else 0)
        sub["user_address"] = 15 if out["address_markers"] >= 1 else 0
        sub["no_assistant_or_explain"] = 15 if not out["assistant_marker"] and not out["explain_marker"] else 0
        sub["brevity"] = 15 if (out["mean_chars"] is not None and out["mean_chars"] <= 28) else 5
        sub["question_balance"] = 10 if (out["question_end_rate"] is not None and out["question_end_rate"] <= 0.5) else 5
        sub["not_agreement_only"] = 5 if not out["agreement_only"] else 0
        sc_score = sum(sub.values())
        out["single_proxy_sub_scores"] = sub
        out["single_companion_proxy_core_75"] = round(sc_score - sub["all_A_parser_guaranteed"], 2)
        out["single_companion_proxy_100"] = round(sc_score, 2)
        out["single_proxy_strict_conditional"] = True
        out["all_A_parser_guaranteed"] = bool(out["all_A"] and out["line_count"] > 0)
    else:
        out["single_companion_proxy_100"] = None
        out["single_companion_proxy_core_75"] = None
        out["single_proxy_sub_scores"] = None
    return out


def _mean(vals):
    vals = [v for v in vals if isinstance(v, (int, float))]
    return round(statistics.mean(vals), 2) if vals else None


def _rate(num, den):
    return round(num / den, 4) if den else None


def summarize_metrics(rows, scs, mode_filter=None):
    """Summarize rows. When mode_filter is 'single' or 'duo', every column is
    computed strictly on that mode's rows with its own denominator."""
    ms = []
    for r in rows:
        sc = scs.get(r.get("scenario_id"))
        if not sc:
            continue
        if mode_filter and sc.get("mode") != mode_filter:
            continue
        ms.append(line_metrics(r, sc))
    n = len(ms)
    if not n:
        return {"n": 0, "mode_filter": mode_filter or "mixed"}
    strict = [m for m in ms if m["strict"]]
    strict_duo = [m for m in strict if m["mode"] == "duo"]
    strict_single = [m for m in strict if m["mode"] == "single"]

    def mean(key, base):
        vals = [m.get(key) for m in base if isinstance(m.get(key), (int, float))]
        return round(statistics.mean(vals), 2) if vals else None

    # pooled transition decomposition over strict duo rows in this summary
    tc = Counter({"cue_only": 0, "overlap_only": 0, "both": 0, "neither": 0})
    trans_total = 0
    speaker_changes = 0
    for m in strict_duo:
        c = m.get("transition_category_counts") or {}
        for k in tc:
            tc[k] += int(c.get(k, 0))
        trans_total += int(m.get("transition_count") or 0)
        speaker_changes += int(m.get("speaker_change_count") or 0)

    duo_proxy_vals = [m["banter_chemistry_proxy_100"] for m in strict_duo if isinstance(m.get("banter_chemistry_proxy_100"), (int, float))]
    single_proxy_vals = [m["single_companion_proxy_100"] for m in strict_single if isinstance(m.get("single_companion_proxy_100"), (int, float))]
    single_core_vals = [m["single_companion_proxy_core_75"] for m in strict_single if isinstance(m.get("single_companion_proxy_core_75"), (int, float))]
    return {
        "mode_filter": mode_filter or "mixed",
        "n": n,
        "strict_n": len(strict),
        "strict_rate": round(len(strict) / n, 4),
        "strict_rate_all_attempts": round(len(strict) / n, 4),
        "strict_denominator": n,
        "barely_meaningful_lines": mean("line_count", strict),
        "multi_line_rate": _rate(sum(1 for m in strict if m["line_count"] >= 2), len(strict)),
        "both_speaker_rate_duo": _rate(sum(1 for m in strict_duo if m["both_speakers"]), len(strict_duo)),
        "both_speaker_count_duo": sum(1 for m in strict_duo if m["both_speakers"]),
        "duo_strict_n": len(strict_duo),
        "single_strict_n": len(strict_single),
        # lexical surface decomposition (NOT semantic reaction)
        "lexical_cue_or_overlap_rate": mean("lexical_cue_or_overlap_rate", strict_duo),
        "cue_only_rate": mean("cue_only_rate", strict_duo),
        "overlap_only_rate": mean("overlap_only_rate", strict_duo),
        "both_rate": mean("both_rate", strict_duo),
        "neither_rate": mean("neither_rate", strict_duo),
        "lexical_cue_involved_rate": mean("lexical_cue_involved_rate", strict_duo),
        "overlap_involved_rate": mean("overlap_involved_rate", strict_duo),
        "agreement_or_paraphrase_rate": mean("agreement_or_paraphrase_rate", strict_duo),
        "adjacent_change_rate": mean("adjacent_change_rate", strict_duo),
        "mean_prev_overlap": mean("mean_prev_overlap", strict_duo),
        "transition_counts": {
            "total": trans_total,
            "cue_only": tc["cue_only"],
            "overlap_only": tc["overlap_only"],
            "both": tc["both"],
            "neither": tc["neither"],
            "lexical_cue_involved": tc["cue_only"] + tc["both"],
            "overlap_involved": tc["overlap_only"] + tc["both"],
            "cue_or_overlap": tc["cue_only"] + tc["overlap_only"] + tc["both"],
            "speaker_changes": speaker_changes,
            "speaker_change_rate": _rate(speaker_changes, trans_total),
            "cue_only_rate_pooled": _rate(tc["cue_only"], trans_total),
            "overlap_only_rate_pooled": _rate(tc["overlap_only"], trans_total),
            "both_rate_pooled": _rate(tc["both"], trans_total),
            "neither_rate_pooled": _rate(tc["neither"], trans_total),
        },
        "humor_marker_rate": _rate(sum(1 for m in strict if m["humor_marker"]), len(strict)),
        "tease_marker_rate": _rate(sum(1 for m in strict if m["tease_marker"]), len(strict)),
        "disagree_marker_rate": _rate(sum(1 for m in strict if m["disagree_marker"]), len(strict)),
        "question_end_rate": mean("question_end_rate", strict),
        "assistant_or_explain_rate": _rate(sum(1 for m in strict if m["assistant_marker"] or m["explain_marker"]), len(strict)),
        "all_A_rate_single": _rate(sum(1 for m in strict_single if m["all_A"]), len(strict_single)),
        "all_A_count": sum(1 for m in strict_single if m["all_A"]),
        "mean_chars": mean("mean_chars", strict),
        "banter_chemistry_proxy_100": _mean(duo_proxy_vals),
        "banter_proxy_n": len(duo_proxy_vals),
        "banter_proxy_missing_n": len(strict_duo) - len(duo_proxy_vals),
        "banter_proxy_strict_conditional": True,
        "single_companion_proxy_100": _mean(single_proxy_vals),
        "single_companion_proxy_core_75": _mean(single_core_vals),
        "single_proxy_n": len(single_proxy_vals),
        "single_proxy_mean_100": _mean(single_proxy_vals),
        "single_proxy_median_100": round(statistics.median(single_proxy_vals), 2) if single_proxy_vals else None,
        "single_proxy_strict_conditional": True,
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


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_provenance_manifest():
    files = []
    for rel in ANALYZER_READ_DEPENDENCIES:
        p = MCD / rel
        raw = p.read_bytes()
        files.append({"path": rel, "bytes": len(raw), "sha256": _sha256_bytes(raw)})
    files_sorted = sorted(files, key=lambda x: x["path"])
    blob = json.dumps(files_sorted, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    rep = MCD / REPORT_GENERATOR_DEP
    rep_raw = rep.read_bytes()
    return {
        "schema": "engawa-a72-banter-single-provenance-v1",
        "note": "Actual read dependencies of analyze_banter_single_a72.py plus the report generator script; hashes are raw file bytes (LF).",
        "file_count": len(files_sorted),
        "files": files_sorted,
        "input_manifest_sha256": _sha256_bytes(blob),
        "report_generator": {"path": REPORT_GENERATOR_DEP, "bytes": len(rep_raw), "sha256": _sha256_bytes(rep_raw)},
    }


def build_analysis():
    scs = C.load_scenarios()
    a7_rows = list(C.load_a7_unique_rows().values())
    single_scs = C.load_scenarios(str(ROOT / "data" / "scenarios_a72_single.jsonl"))
    banter_scs = C.load_scenarios(str(ROOT / "data" / "scenarios_a72_banter.jsonl"))
    single_ids = set(single_scs)
    banter_ids = set(banter_scs)

    # Mode-filtered A7 summaries: every column uses this mode's own strict denominator.
    a7_single_by_method = {}
    a7_duo_by_method = {}
    a7_all_modes_mixed_by_method = {}
    a7_single_subset = {}
    a7_banter_subset = {}
    for m in "ABCDEFGHIJKL":
        rs = [r for r in a7_rows if r.get("method") == m]
        if rs:
            a7_single_by_method[m] = summarize_metrics(rs, scs, mode_filter="single")
            a7_duo_by_method[m] = summarize_metrics(rs, scs, mode_filter="duo")
            a7_all_modes_mixed_by_method[m] = summarize_metrics(rs, scs, mode_filter=None)
        rs_s = [r for r in a7_rows if r.get("method") == m and r.get("scenario_id") in single_ids]
        if rs_s:
            a7_single_subset[m] = summarize_metrics(rs_s, scs, mode_filter="single")
        rs_b = [r for r in a7_rows if r.get("method") == m and r.get("scenario_id") in banter_ids]
        if rs_b:
            a7_banter_subset[m] = summarize_metrics(rs_b, scs, mode_filter="duo")

    a7_single_overall = summarize_metrics(a7_rows, scs, mode_filter="single")
    a7_duo_overall = summarize_metrics(a7_rows, scs, mode_filter="duo")

    # Baselines: A7_A-H rows strictly filter methods A-H; all-12 kept only under explicit keys.
    base_single_A_H = summarize_metrics(
        [r for r in a7_rows if r.get("method") in "ABCDEFGH" and r.get("scenario_id") in single_ids],
        scs, mode_filter="single")
    base_banter_A_H = summarize_metrics(
        [r for r in a7_rows if r.get("method") in "ABCDEFGH" and r.get("scenario_id") in banter_ids],
        scs, mode_filter="duo")
    base_single_all12 = summarize_metrics(
        [r for r in a7_rows if r.get("scenario_id") in single_ids], scs, mode_filter="single")
    base_banter_all12 = summarize_metrics(
        [r for r in a7_rows if r.get("scenario_id") in banter_ids], scs, mode_filter="duo")

    # new generations
    single_new = load_new(ROOT / "data" / "deepseek_single.jsonl")
    banter_new = load_new(ROOT / "data" / "deepseek_banter.jsonl")
    new_single = {}
    if single_new:
        new_single["S1_single_natural"] = summarize_metrics(single_new, single_scs, mode_filter="single")
    new_banter = {}
    for m in ["T1_banter_chemistry", "T2_long_session_variety"]:
        rs = [r for r in banter_new if r.get("method") == m]
        if rs:
            new_banter[m] = summarize_metrics(rs, banter_scs, mode_filter="duo")

    def delta(new_s, base_s, key):
        nv, bv = new_s.get(key), base_s.get(key)
        if not isinstance(nv, (int, float)) or not isinstance(bv, (int, float)):
            return None
        return round(nv - bv, 2)

    baseline_deltas = {
        "baseline_method_filter": "A-H only",
        "S1_single_natural": {
            "proxy_key": "single_companion_proxy_100",
            "proxy_delta_vs_A_H": delta(new_single.get("S1_single_natural", {}), base_single_A_H, "single_companion_proxy_100"),
            "core_75_delta_vs_A_H": delta(new_single.get("S1_single_natural", {}), base_single_A_H, "single_companion_proxy_core_75"),
            "strict_rate_all_attempts": new_single.get("S1_single_natural", {}).get("strict_rate"),
            "strict_n": new_single.get("S1_single_natural", {}).get("strict_n"),
            "n": new_single.get("S1_single_natural", {}).get("n"),
            "baseline_proxy": base_single_A_H.get("single_companion_proxy_100"),
            "baseline_n": base_single_A_H.get("n"),
            "baseline_strict_n": base_single_A_H.get("strict_n"),
        },
        "T1_banter_chemistry": {
            "proxy_key": "banter_chemistry_proxy_100",
            "proxy_delta_vs_A_H": delta(new_banter.get("T1_banter_chemistry", {}), base_banter_A_H, "banter_chemistry_proxy_100"),
            "strict_rate_all_attempts": new_banter.get("T1_banter_chemistry", {}).get("strict_rate"),
            "strict_n": new_banter.get("T1_banter_chemistry", {}).get("strict_n"),
            "n": new_banter.get("T1_banter_chemistry", {}).get("n"),
            "baseline_proxy": base_banter_A_H.get("banter_chemistry_proxy_100"),
            "baseline_n": base_banter_A_H.get("n"),
            "baseline_strict_n": base_banter_A_H.get("strict_n"),
        },
        "T2_long_session_variety": {
            "proxy_key": "banter_chemistry_proxy_100",
            "proxy_delta_vs_A_H": delta(new_banter.get("T2_long_session_variety", {}), base_banter_A_H, "banter_chemistry_proxy_100"),
            "strict_rate_all_attempts": new_banter.get("T2_long_session_variety", {}).get("strict_rate"),
            "strict_n": new_banter.get("T2_long_session_variety", {}).get("strict_n"),
            "n": new_banter.get("T2_long_session_variety", {}).get("n"),
            "baseline_proxy": base_banter_A_H.get("banter_chemistry_proxy_100"),
            "baseline_n": base_banter_A_H.get("n"),
            "baseline_strict_n": base_banter_A_H.get("strict_n"),
        },
    }

    # qualitative examples: strict outputs from single/new and banter/new
    def examples(rows, scs_local, limit=8):
        out = []
        for r in rows:
            sc = scs_local.get(r.get("scenario_id"))
            if not sc:
                continue
            p = C.canonical_parse(r, sc["mode"])
            if p["strict_parse"] and p["lines"]:
                out.append({"scenario_id": r["scenario_id"], "method": r.get("method"), "mode": sc["mode"], "genre": sc["genre"],
                            "user_utterance": sc.get("user_utterance"),
                            "lines": [f"{x['speaker']}: {x['text']}" for x in p["lines"]]})
            if len(out) >= limit:
                break
        return out

    duo_tc = a7_duo_overall.get("transition_counts", {})
    reaction_decomposition = {
        "scope": "A7 duo-strict rows, methods A-L, all adjacent transitions",
        "duo_strict_rows": a7_duo_overall.get("strict_n"),
        "total_transitions": duo_tc.get("total"),
        "cue_only": duo_tc.get("cue_only"),
        "overlap_only": duo_tc.get("overlap_only"),
        "both": duo_tc.get("both"),
        "neither": duo_tc.get("neither"),
        "lexical_cue_involved": duo_tc.get("lexical_cue_involved"),
        "overlap_involved": duo_tc.get("overlap_involved"),
        "cue_or_overlap": duo_tc.get("cue_or_overlap"),
        "cue_only_rate": duo_tc.get("cue_only_rate_pooled"),
        "overlap_only_rate": duo_tc.get("overlap_only_rate_pooled"),
        "both_rate": duo_tc.get("both_rate_pooled"),
        "neither_rate": duo_tc.get("neither_rate_pooled"),
        "speaker_changes": duo_tc.get("speaker_changes"),
        "speaker_change_rate": duo_tc.get("speaker_change_rate"),
        "same_speaker_adjacent": (duo_tc.get("total") or 0) - (duo_tc.get("speaker_changes") or 0),
        "note": "Surface lexical/character-overlap counts only; NOT semantic reaction evidence.",
    }

    result = {
        "schema": "engawa-a72-banter-single-v2-corrected",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "heuristic_note": (
            "Banter chemistry and single companion proxies are deterministic surface heuristics over actual "
            "DeepSeek outputs; NOT human fun/naturalness evaluation and NOT semantic reaction evidence. "
            "All proxies are strict-conditional; read beside all-attempt strict_rate/strict_n. "
            "Baseline rows labelled A7_A-H include methods A-H only."
        ),
        "strict_conditional_policy": (
            "strict_rate/strict_n are all-attempt denominators. Banter and single proxies are averaged only over "
            "strict-mode rows; each mode-filtered summary computes all marker/question/assistant/mean_chars columns "
            "on strict rows of that same mode."
        ),
        "metric_definitions": METRIC_DEFINITIONS,
        "a7_single_overall_all_methods": a7_single_overall,
        "a7_duo_overall_all_methods": a7_duo_overall,
        "lexical_cue_and_speaker_decomposition_all_a7_duo_strict": reaction_decomposition,
        "a7_single_by_method": a7_single_by_method,
        "a7_duo_by_method": a7_duo_by_method,
        "a7_all_modes_mixed_by_method": a7_all_modes_mixed_by_method,
        "a7_single_subset_by_method": a7_single_subset,
        "a7_banter_subset_by_method": a7_banter_subset,
        "a7_single_subset_A_H_methods": base_single_A_H,
        "a7_banter_subset_A_H_methods": base_banter_A_H,
        "a7_single_subset_all12_methods_explicit": base_single_all12,
        "a7_banter_subset_all12_methods_explicit": base_banter_all12,
        "new_single_S1": new_single,
        "new_banter_T1_T2": new_banter,
        "new_vs_A_H_baseline": baseline_deltas,
        "new_single_examples": examples(single_new, single_scs) if single_new else [],
        "new_banter_examples": examples(banter_new, banter_scs) if banter_new else [],
    }
    return result, a7_single_by_method, a7_duo_by_method, a7_all_modes_mixed_by_method, new_single, new_banter, \
        base_single_A_H, base_banter_A_H, base_single_all12, base_banter_all12


CSV_COLUMNS = [
    "dataset", "name", "n", "strict_n", "strict_rate", "multi_line_rate", "both_speaker_rate_duo",
    "lexical_cue_or_overlap_rate", "cue_only_rate", "overlap_only_rate", "both_rate", "neither_rate",
    "lexical_cue_involved_rate", "overlap_involved_rate", "agreement_or_paraphrase_rate",
    "adjacent_change_rate", "humor_marker_rate", "tease_marker_rate", "disagree_marker_rate",
    "question_end_rate", "assistant_or_explain_rate", "all_A_rate_single", "all_A_count", "mean_chars",
    "banter_chemistry_proxy_100", "single_companion_proxy_100", "single_companion_proxy_core_75",
    "single_proxy_strict_conditional",
]


def write_outputs(result, a7_single_by_method, a7_duo_by_method, a7_all_modes_mixed_by_method, new_single, new_banter,
                  base_single_A_H, base_banter_A_H, base_single_all12, base_banter_all12):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "banter_single_analysis.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rows = []
    for m, s in a7_single_by_method.items():
        rows.append({"dataset": "A7_single_by_method", "name": m, **s})
    for m, s in a7_duo_by_method.items():
        rows.append({"dataset": "A7_duo_by_method", "name": m, **s})
    for m, s in a7_all_modes_mixed_by_method.items():
        rows.append({"dataset": "A7_all_modes_mixed_by_method", "name": m, **s})
    for m, s in new_single.items():
        rows.append({"dataset": "A7.2_single_12scenes", "name": m, **s})
    for m, s in new_banter.items():
        rows.append({"dataset": "A7.2_banter_12scenes", "name": m, **s})
    rows.append({"dataset": "A7_baseline_same_single12", "name": "A7_A-H", **base_single_A_H})
    rows.append({"dataset": "A7_baseline_same_banter12", "name": "A7_A-H", **base_banter_A_H})
    rows.append({"dataset": "A7_baseline_same_single12_all12_explicit", "name": "A7_all12_I-L_included", **base_single_all12})
    rows.append({"dataset": "A7_baseline_same_banter12_all12_explicit", "name": "A7_all12_I-L_included", **base_banter_all12})
    with open(OUT / "banter_single_comparison.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    manifest = build_provenance_manifest()
    (OUT / "banter_single_provenance_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rows


def main():
    result, a7s, a7d, a7m, new_single, new_banter, base_s, base_b, base_s12, base_b12 = build_analysis()
    write_outputs(result, a7s, a7d, a7m, new_single, new_banter, base_s, base_b, base_s12, base_b12)
    b_deltas = result["new_vs_A_H_baseline"]
    print("A72_BANTER_SINGLE_DONE", json.dumps({
        "a7_best_banter_proxy_duo": max(((m, s.get("banter_chemistry_proxy_100")) for m, s in a7d.items() if s.get("banter_chemistry_proxy_100") is not None), key=lambda x: x[1], default=None),
        "a7_best_single_proxy_single": max(((m, s.get("single_companion_proxy_100")) for m, s in a7s.items() if s.get("single_companion_proxy_100") is not None), key=lambda x: x[1], default=None),
        "new_single": {m: {"n": s["n"], "strict_rate_all_attempts": s["strict_rate"], "strict_n": s["strict_n"],
                           "proxy_strict_conditional": s.get("single_companion_proxy_100"),
                           "proxy_core_75": s.get("single_companion_proxy_core_75"),
                           "proxy_denominator_strict_n": s.get("single_proxy_n"),
                           "multi": s.get("multi_line_rate"), "assistant": s.get("assistant_or_explain_rate")} for m, s in new_single.items()},
        "new_banter": {m: {"n": s["n"], "strict_rate_all_attempts": s["strict_rate"], "strict_n": s["strict_n"],
                           "proxy_strict_conditional": s.get("banter_chemistry_proxy_100"),
                           "proxy_denominator_strict_n": s.get("banter_proxy_n"),
                           "agree_para": s.get("agreement_or_paraphrase_rate"),
                           "lexical_cue_or_overlap": s.get("lexical_cue_or_overlap_rate"),
                           "overlap_only": s.get("overlap_only_rate"),
                           "adjacent_change": s.get("adjacent_change_rate")} for m, s in new_banter.items()},
        "base_single_A_H": {"n": base_s.get("n"), "strict_n": base_s.get("strict_n"), "proxy": base_s.get("single_companion_proxy_100")},
        "base_banter_A_H": {"n": base_b.get("n"), "strict_n": base_b.get("strict_n"), "proxy": base_b.get("banter_chemistry_proxy_100")},
        "deltas_vs_A_H": {k: v.get("proxy_delta_vs_A_H") for k, v in b_deltas.items() if isinstance(v, dict)},
        "lexical_cue_and_speaker_decomposition": result["lexical_cue_and_speaker_decomposition_all_a7_duo_strict"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

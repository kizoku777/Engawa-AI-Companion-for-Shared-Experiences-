#!/usr/bin/env python3
"""Stage A7.1 screen-grounding differential audit (CPU, no API/GPU).

Audits the Stage A7 rule-based 'screen_grounded' proxy with:
- original-screen hits vs keyword-only vs 2-gram-only
- swapped-screen decoy test (specificity / leakage)
- screen-removed null test
- HUD-number and recent-change grounding
- synthetic sanity cases
All results are heuristic diagnostics, not semantic/human grounding judgments.
"""
from __future__ import annotations
import argparse
import json
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent
sys.path.insert(0, str(ROOT / "stage_a7" / "scripts"))
import evaluate_a7 as EV  # noqa: E402

FUTURE_MARKERS = ["これから", "次は", "この後", "きっと", "たぶん", "未来", "まだ見えない", "予想では", "おそらく", "将来"]


def load_jsonl(path: Path):
    out = []
    if not path.exists():
        return out
    for line in path.open(encoding="utf-8"):
        if line.strip():
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def load_latest(paths):
    latest, dups = {}, 0
    for p in paths:
        for r in load_jsonl(Path(p)):
            k = (r.get("scenario_id"), r.get("method"))
            if k in latest:
                dups += 1
            latest[k] = r
    return latest, dups


def screen_from(sc):
    obs = str(sc.get("screen", {}).get("observation", ""))
    hud = sc.get("screen", {}).get("hud", {}) or {}
    rc = str(sc.get("screen", {}).get("recent_change", ""))
    keywords = list(sc.get("evidence_keywords") or [])
    return obs, hud, rc, keywords


def grounded_against(texts, sc_screen):
    """Same rule formula as evaluate_a7.eval_row but against arbitrary screen/evidence."""
    obs, hud, rc, keywords = sc_screen
    if not texts:
        return {"grounded": False, "keyword_hit": False, "overlap_max": 0.0, "hud_hit": False, "recent_hit": False}
    joined = " ".join(texts)
    keywords = [str(k) for k in keywords if str(k)]
    keyword_hit = any(k in joined for k in keywords) if keywords else False
    overlap_max = max([EV.overlap(t, obs) for t in texts] or [0.0])
    grounded = bool(keyword_hit or overlap_max >= 0.10)
    # HUD numeric/value hit: any value/number from hud appears in output
    hud_hit = False
    if hud:
        pieces = []
        for k, v in hud.items():
            if isinstance(v, bool):
                if v:
                    pieces.extend([str(k), "警告" if k == "warning" else str(k)])
            else:
                pieces.append(str(v))
        hud_hit = any(str(p) in joined for p in pieces if str(p))
    # recent change overlap
    recent_hit = bool(rc and EV.overlap(joined, rc) >= 0.10)
    return {"grounded": grounded, "keyword_hit": keyword_hit, "overlap_max": round(overlap_max, 4),
            "hud_hit": hud_hit, "recent_hit": recent_hit}


def pick_decoy(scs, scs_by_id, sid, mode_genre_buckets):
    sc = scs_by_id[sid]
    bucket = mode_genre_buckets.get((sc["mode"], sc["genre"]), [])
    cands = [x for x in bucket if x != sid]
    if not cands:
        cands = [x for x in sorted(scs_by_id) if x != sid]
    # deterministic pick based on hash of sid
    h = sum(ord(c) for c in sid)
    return cands[h % len(cands)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", default=str(ROOT / "stage_a7" / "data" / "scenarios_a7.jsonl"))
    ap.add_argument("--raw", nargs="+", default=[
        str(ROOT / "stage_a7" / "data" / "deepseek_raw.jsonl"),
        str(ROOT / "stage_a7" / "data" / "deepseek_extension.jsonl"),
        str(STAGE / "data" / "deepseek_mr_full.jsonl"),
    ])
    ap.add_argument("--out", default=str(STAGE / "results" / "screen_grounding.json"))
    args = ap.parse_args()
    scs = EV.load_scenarios(Path(args.scenarios))
    scs_by_id = {k: v for k, v in scs.items()}
    buckets = defaultdict(list)
    for sid, sc in scs.items():
        buckets[(sc["mode"], sc["genre"])].append(sid)
    latest, dups = load_latest(args.raw)
    rows = []
    for (sid, method), r in sorted(latest.items()):
        sc = scs_by_id.get(sid)
        if not sc:
            continue
        lines = r.get("parsed_lines") or []
        texts = [str(x.get("text", "")).strip() for x in lines if isinstance(x, dict)]
        own = screen_from(sc)
        orig = grounded_against(texts, own)
        decoy_sid = pick_decoy(scs, scs_by_id, sid, buckets)
        decoy = screen_from(scs_by_id[decoy_sid])
        swap = grounded_against(texts, decoy)
        blank = grounded_against(texts, ("", {}, "画面の変化なし", []))
        future_lex = any(mk in " ".join(texts) for mk in FUTURE_MARKERS)
        rows.append({
            "scenario_id": sid, "method": method, "mode": sc["mode"], "genre": sc["genre"],
            "decoy_sid": decoy_sid, "strict_parse": bool(r.get("strict_parse")),
            "texts": texts,
            "orig_grounded": orig["grounded"], "orig_keyword_hit": orig["keyword_hit"],
            "orig_overlap_max": orig["overlap_max"], "orig_hud_hit": orig["hud_hit"],
            "orig_recent_hit": orig["recent_hit"],
            "swap_grounded": swap["grounded"], "swap_keyword_hit": swap["keyword_hit"],
            "swap_overlap_max": swap["overlap_max"],
            "blank_grounded": blank["grounded"],
            "ngram_only_grounded": bool(orig["grounded"] and not orig["keyword_hit"]),
            "future_lex_marker": future_lex,
        })

    def summarize(rs):
        n = len(rs)
        if not n:
            return {"n": 0}
        orig_hit = [r for r in rs if r["orig_grounded"]]
        swap_among_orig = [r for r in orig_hit if r["swap_grounded"]]
        strict_rs = [r for r in rs if r["strict_parse"]]
        return {
            "n": n,
            "orig_grounded_rate": round(len(orig_hit) / n, 4),
            "orig_grounded_rate_strict": round(sum(1 for r in strict_rs if r["orig_grounded"]) / len(strict_rs), 4) if strict_rs else None,
            "keyword_hit_rate": round(sum(1 for r in rs if r["orig_keyword_hit"]) / n, 4),
            "ngram_only_grounded_rate": round(sum(1 for r in rs if r["ngram_only_grounded"]) / n, 4),
            "ngram_only_share_of_grounded": round(sum(1 for r in orig_hit if r["ngram_only_grounded"]) / len(orig_hit), 4) if orig_hit else None,
            "swap_grounded_rate": round(sum(1 for r in rs if r["swap_grounded"]) / n, 4),
            "swap_false_positive_rate_among_orig_grounded": round(len(swap_among_orig) / len(orig_hit), 4) if orig_hit else None,
            "specificity_1_minus_swap_fp": round(1 - len(swap_among_orig) / len(orig_hit), 4) if orig_hit else None,
            "delta_grounded_own_minus_swap": round(sum(1 for r in rs if r["orig_grounded"]) / n - sum(1 for r in rs if r["swap_grounded"]) / n, 4),
            "mean_overlap_own": round(statistics.mean([r["orig_overlap_max"] for r in rs]), 4),
            "mean_overlap_swap": round(statistics.mean([r["mean_overlap_swap"] if "mean_overlap_swap" in r else r["swap_overlap_max"] for r in rs]), 4),
            "hud_hit_rate": round(sum(1 for r in rs if r["orig_hud_hit"]) / n, 4),
            "recent_change_hit_rate": round(sum(1 for r in rs if r["orig_recent_hit"]) / n, 4),
            "blank_grounded_rate": round(sum(1 for r in rs if r["blank_grounded"]) / n, 4),
            "future_lex_marker_rate": round(sum(1 for r in rs if r["future_lex_marker"]) / n, 4),
        }

    methods = sorted({r["method"] for r in rows})
    by_method = {m: summarize([r for r in rows if r["method"] == m]) for m in methods}
    by_method_mode = {}
    for m in methods:
        for mode in ("single", "duo"):
            rs = [r for r in rows if r["method"] == m and r["mode"] == mode]
            if rs:
                by_method_mode[f"{m}|{mode}"] = summarize(rs)
    # keyword-only grounded accuracy: when keyword hit exists, does ngram also? and when only ngram, examples
    ngram_only_examples = []
    for r in rows:
        if r["ngram_only_grounded"] and r["strict_parse"]:
            ngram_only_examples.append({"scenario_id": r["scenario_id"], "method": r["method"],
                                        "overlap": r["orig_overlap_max"], "texts": r["texts"][:2]})
            if len(ngram_only_examples) >= 20:
                break
    swap_fp_examples = []
    for r in rows:
        if r["orig_grounded"] and r["swap_grounded"]:
            swap_fp_examples.append({"scenario_id": r["scenario_id"], "method": r["method"],
                                     "decoy_sid": r["decoy_sid"], "own_overlap": r["orig_overlap_max"],
                                     "swap_overlap": r["swap_overlap_max"], "keyword_hit": r["orig_keyword_hit"],
                                     "texts": r["texts"][:2]})
            if len(swap_fp_examples) >= 20:
                break

    # Synthetic sanity cases (deterministic)
    sanity_sc = scs_by_id[sorted(scs_by_id)[0]]
    own = screen_from(sanity_sc)
    obs = own[0]
    kw = own[3][0] if own[3] else obs[:2]
    decoy_sid = pick_decoy(scs, scs_by_id, sanity_sc["id"], buckets)
    decoy = screen_from(scs_by_id[decoy_sid])
    blanks = screen_from(scs_by_id[sorted(scs_by_id)[1]]) if len(scs_by_id) > 1 else own
    cases = {
        "observation_echo_should_hit": grounded_against([obs[:25]], own)["grounded"],
        "keyword_only_should_hit": grounded_against([str(kw) + "だ。"], own)["grounded"],
        "unrelated_weather_should_miss": grounded_against(["今日はいい天気ですね。"], own)["grounded"],
        "blank_screen_should_miss": grounded_against([str(kw) + "だ。"], ("", {}, "画面の変化なし", []))["grounded"],
        "decoy_own_vs_decoy": {
            "decoy_scenario": decoy_sid,
            "output_from_decoy_against_own": grounded_against([decoy[0][:25]], own)["grounded"],
            "output_from_decoy_against_decoy": grounded_against([decoy[0][:25]], decoy)["grounded"],
        },
    }
    # method delta ranking
    ranked_specificity = sorted(
        [{"method": m, "specificity": by_method[m]["specificity_1_minus_swap_fp"],
          "orig_rate": by_method[m]["orig_grounded_rate"], "swap_rate": by_method[m]["swap_grounded_rate"],
          "kw_rate": by_method[m]["keyword_hit_rate"], "hud_rate": by_method[m]["hud_hit_rate"]}
         for m in methods if by_method[m].get("specificity_1_minus_swap_fp") is not None],
        key=lambda x: (-(x["specificity"] or 0), -(x["orig_rate"] or 0)))
    out = {
        "schema": "engawa-a7-1-screen-grounding-v1",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "note": "Heuristic audit of rule-based grounding proxy over actual DeepSeek outputs. Swapped-decoy = another scene's screen/evidence. Not semantic or human grounding judgment. No real OCR/pixels used.",
        "rows": len(rows), "duplicates_ignored": dups, "methods": methods,
        "overall": summarize(rows),
        "by_method": by_method,
        "by_method_mode": by_method_mode,
        "specificity_ranking": ranked_specificity,
        "synthetic_sanity": cases,
        "ngram_only_examples": ngram_only_examples,
        "swap_false_positive_examples": swap_fp_examples,
        "limitations": [
            "Rule grounding is keyword substring match OR character-bigram Jaccard >= 0.10; it cannot judge semantic relevance, irony, or future inference.",
            "Swap test only measures lexical specificity; an output may legitimately fit both scenes (generic or shared elements), inflating swap FP.",
            "No real screen OCR or pixel perception was evaluated; scenarios contain observed text only.",
            "Future-leak check is lexical marker counting only; no semantic future-leak ground truth.",
        ],
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A71_SCREEN_GROUNDING_DONE", json.dumps({
        "rows": len(rows), "overall": out["overall"],
        "top_methods": ranked_specificity[:6]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

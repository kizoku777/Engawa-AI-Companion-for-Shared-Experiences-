#!/usr/bin/env python3
"""Create blind human evaluation sheet (>=48 conversations, scores empty, method names hidden)."""
from __future__ import annotations
import argparse, csv, json, random
from collections import defaultdict
from pathlib import Path


def load_jsonl(p):
    if not Path(p).exists(): return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def dtext(events):
    out = []
    for e in events:
        if not isinstance(e, dict): continue
        if e.get("speaker") == "SILENCE" or e.get("kind") == "silence": out.append("（沈黙）")
        elif e.get("text"): out.append(f"{e.get('speaker')}: {e.get('text')}")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teacher-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--n-cands", type=int, default=24)
    args = ap.parse_args()
    td = Path(args.teacher_dir); od = Path(args.out_dir); od.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261222)
    items = []  # (source_type, context_id, dialogue_text, meta)
    # 1) good-vs-good candidate comparisons (top vs bottom judge overall per context)
    previews = defaultdict(list)
    for r in load_jsonl(td / "preference_candidates.jsonl"):
        previews[r["context_id"]].append(r)
    jp = td / "preference_judge.jsonl"
    if not jp.exists():
        jp = Path(__file__).resolve().parents[1] / "results/preference_judge.jsonl"
    judges = {r["candidate_id"]: r for r in load_jsonl(jp)}
    for cid, rs in previews.items():
        scored = [(judges.get(r["candidate_id"], {}).get("scores", {}) or {}).get("overall", None) for r in rs]
        if any(s is None for s in scored): continue
        order = sorted(range(len(rs)), key=lambda i: (scored[i], rs[i]["candidate_id"]))
        for idx in (order[0], order[-1]):
            r = rs[idx]
            ctx = r.get("context") or {}
            ctx_text = f"A:{ctx.get('persona_a','')} / B:{ctx.get('persona_b','')} / 場面:{json.dumps(ctx.get('scene',{}),ensure_ascii=False)} / 記憶:{json.dumps(ctx.get('memories',[]),ensure_ascii=False)}"
            items.append({"source_type": "good_vs_good_candidate", "context_id": cid, "dialogue": dtext(r.get("parsed", [])), "context_text": ctx_text,
                          "meta": {"candidate_id": r["candidate_id"], "candidate_index": r.get("candidate_index"), "judge_overall": scored[idx]}})
            if len(items) >= args.n_cands: break
        if len(items) >= args.n_cands: break
    # 2) continuous engine vs normal prompt dialogues grouped by context
    cont = load_jsonl(td / "continuous.jsonl")
    agg = defaultdict(list)
    for r in cont:
        evs = r.get("displayed_this_turn") if r["method"] == "D_continuous" and r.get("displayed_this_turn") else r.get("parsed", [])
        agg[(r["method"], r["context_id"])].extend(evs or [])
    cids = sorted(set(cid for _, cid in agg))[:12]
    for cid in cids:
        for method in ("C_normal", "D_continuous"):
            evs = agg.get((method, cid), [])
            if not evs: continue
            items.append({"source_type": "continuous_vs_normal", "context_id": cid, "dialogue": dtext(evs), "context_text": "(同一場面・同一人格・同一記憶条件)",
                          "meta": {"method_hidden": True, "_method": method}})
    rng.shuffle(items)
    sheet = od / "human_scoring_sheet.csv"
    with open(sheet, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sample_id", "source_block", "context_summary", "dialogue",
                    "react_natural_1to5", "joke_fresh_1to5", "interaction_1to5", "context_specific_1to5", "surprise_natural_1to5",
                    "length_balance_1to5", "topic_continuity_1to5", "persona_consistency_1to5", "low_explanation_1to5",
                    "naturalness_20", "banter_25", "tempo_20", "screen_fit_15", "persona_10", "relationship_memory_10", "comments"])
        key = []
        for i, it in enumerate(items):
            sid = f"H3_{i+1:03d}"
            w.writerow([sid, "会話比較", it["context_text"][:180], it["dialogue"], "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", ""])
            key.append({"sample_id": sid, "source_type": it["source_type"], "context_id": it["context_id"], **it["meta"]})
    (od / "human_scoring_key.json").write_text(json.dumps({"note": "Human evaluation NOT performed; CSV score columns are blank. Key must not be shown to raters.", "n": len(items), "samples": key}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("HUMAN_SHEET_A3", sheet, "n", len(items))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""TalkMatrix upstream reproduction / multi-turn extension (A2 OSS-first).

Imports the pinned upstream TalkMatrix objective functions
(CyberAgentAILab/TalkMatrix, MIT, commit f107b967c3) from a local clone and applies them to a
matrix of multi-turn two-speaker dialogue candidates (characters = persona pairs, situations = scenes).
Uses StyleDistance/mstyledistance (MIT) for style embeddings and ruri-v3-30m (Apache-2.0) for content.
Compares: random selection, single persona-conditioned candidate, upstream greedy TalkMatrix selection,
whole-conversation quality-augmented selection, and distilled lightweight student selection.
"""
from __future__ import annotations
import argparse, json, math, random, re, sys, time
from collections import defaultdict
from pathlib import Path
import numpy as np

TALKMATRIX_DEFAULT = r"C:\Users\junca\AppData\Local\Temp\opencode\ossrepos\TalkMatrix"


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def cosine(a, b):
    return float(np.dot(a, b) / ((np.linalg.norm(a) * np.linalg.norm(b)) + 1e-9))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--talkmatrix-dir", default=TALKMATRIX_DEFAULT)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-cells", type=int, default=16)
    args = ap.parse_args()
    sys.path.insert(0, args.talkmatrix_dir)
    from src.optimization import object_functions as upstream_of
    from types import SimpleNamespace
    data_dir = Path(args.data_dir); out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    rows = load_jsonl(data_dir / "train.jsonl")
    good = [r for r in rows if r["is_good"]]
    # group candidates per (pair_id, scenario)
    cells = defaultdict(list)
    for r in good:
        cells[(r["context"]["pair_id"], r["context"]["scenario"])].append(r)
    # prefer representative scenes (casual + 3 game genres) when they have enough candidates
    scen_counts = defaultdict(int)
    for r in good: scen_counts[r["context"]["scenario"]] += 1
    preferred = ["casual", "game_action", "game_exploration", "game_puzzle"]
    chosen_scenarios = [s for s in preferred if scen_counts.get(s, 0) > 0][:4]
    if len(chosen_scenarios) < 4:
        for s, _ in sorted(scen_counts.items(), key=lambda kv: -kv[1]):
            if s not in chosen_scenarios: chosen_scenarios.append(s)
            if len(chosen_scenarios) == 4: break
    pair_counts = defaultdict(int)
    for r in good:
        if r["context"]["scenario"] in chosen_scenarios: pair_counts[r["context"]["pair_id"]] += 1
    chosen_pairs = [p for p, _ in sorted(pair_counts.items(), key=lambda kv: -kv[1])[:4]]
    matrix_cells = [(p, s) for p in chosen_pairs for s in chosen_scenarios]
    matrix = {}
    for (p, s) in matrix_cells:
        cands = cells.get((p, s), [])
        # dedupe by dialogue text and keep up to 12 candidates
        seen = set(); uniq = []
        for c in cands:
            k = c["norm_sha256"] if "norm_sha256" in c else c["dialogue_text"]
            if k in seen: continue
            seen.add(k); uniq.append(c)
        if len(uniq) >= 2:
            matrix[(p, s)] = uniq[:12]
    # prune to complete cells
    present_pairs = sorted(set(p for (p, s) in matrix))
    present_scens = sorted(set(s for (p, s) in matrix))
    matrix = {(p, s): matrix[(p, s)] for p in present_pairs for s in present_scens if (p, s) in matrix}
    pairs = sorted(set(p for p, s in matrix)); scens = sorted(set(s for p, s in matrix))
    if len(pairs) < 2 or len(scens) < 2:
        print("INSUFFICIENT_MATRIX", len(matrix), pairs, scens, flush=True); return
    # Build embedding models
    from sentence_transformers import SentenceTransformer
    style_model = SentenceTransformer("StyleDistance/mstyledistance")
    t0 = time.time()
    all_texts = []
    for key in sorted(matrix):
        for c in matrix[key]: all_texts.append(c["dialogue_text"])
    style_emb = style_model.encode(all_texts, batch_size=16, show_progress_bar=False, convert_to_numpy=True)
    # semantic embedding via local ruri-v3-30m
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from quality_models import Embedder
    sem_model = Embedder("ruri", max_length=256)
    sem_emb = sem_model.encode(all_texts, batch_size=32)
    idx = 0; emb = {}
    for key in sorted(matrix):
        for ci in range(len(matrix[key])):
            emb[(key, ci)] = (style_emb[idx].astype(np.float32), sem_emb[idx].astype(np.float32)); idx += 1
    # reference embeddings: persona pair style/background; scenario content
    pair_ref_texts = {}
    scen_ref_texts = {}
    for (p, s), cands in matrix.items():
        ctx = cands[0]["context"]
        pair_ref_texts.setdefault(p, f"{ctx.get('persona_a','')} {ctx.get('persona_b','')} {ctx.get('pair_label','')} {ctx.get('pair_note','')}")
        scen_ref_texts.setdefault(s, f"{ctx.get('scenario_ja','')} {ctx.get('world','')} {ctx.get('event','')}")
    pair_style = {p: style_model.encode([t], convert_to_numpy=True)[0].astype(np.float32) for p, t in pair_ref_texts.items()}
    pair_bg = {p: sem_model.encode([t])[0] for p, t in pair_ref_texts.items()}
    scen_content = {s: sem_model.encode([t])[0] for s, t in scen_ref_texts.items()}
    # Upstream objective helpers using upstream TalkMatrix functions directly
    def objectives(sel):
        # sel: dict (p,s)->candidate index
        SD_parts = []
        for p in pairs:
            SD_parts.append(upstream_of.func_content_diversity([emb[((p, s), sel[(p, s)])][1] for s in scens]))
        SD = float(np.mean(SD_parts))
        SC_style = float(np.mean([upstream_of.func_style_consistency_ref([emb[((p, s), sel[(p, s)])][0] for s in scens], SimpleNamespace(name=p, style_ref_embedding=pair_style[p])) for p in pairs]))
        SC_content = float(np.mean([upstream_of.func_content_consistency_background([emb[((p, s), sel[(p, s)])][1] for s in scens], SimpleNamespace(name=p, background_embedding=pair_bg[p])) for p in pairs]))
        CD_content = float(np.mean([upstream_of.func_content_diversity([emb[((p, s), sel[(p, s)])][1] for p in pairs]) for s in scens]))
        CD_style = float(np.mean([upstream_of.func_style_diversity([emb[((p, s), sel[(p, s)])][0] for p in pairs]) for s in scens]))
        CC = float(np.mean([upstream_of.func_content_consistency_ref([emb[((p, s), sel[(p, s)])][1] for p in pairs], SimpleNamespace(name=s, content_embedding=scen_content[s])) for s in scens]))
        return {"SD": SD, "SC_style": SC_style, "SC_content": SC_content, "SC": SC_style + SC_content,
                "CD_content": CD_content, "CD_style": CD_style, "CD": CD_content + CD_style, "CC": CC,
                "sum": SD + SC_style + SC_content + CD_content + CD_style + CC}
    keys = sorted(matrix)
    rng = random.Random(42)
    # random baselines
    rand_objs = []
    for _ in range(20):
        sel = {k: rng.randrange(len(matrix[k])) for k in keys}
        rand_objs.append(objectives(sel))
    rand_mean = {k: round(float(np.mean([o[k] for o in rand_objs])), 4) for k in rand_objs[0]}
    # single candidate baseline
    sel_b = {k: 0 for k in keys}
    obj_b = objectives(sel_b)
    # greedy coordinate ascent on upstream objective sum
    def greedy(obj_fn, init=None, passes=3):
        sel = dict(init) if init else {k: 0 for k in keys}
        best = obj_fn(sel)
        for _ in range(passes):
            improved = False
            for k in keys:
                cur = sel[k]; local_best_idx = cur; local_best = best
                for ci in range(len(matrix[k])):
                    if ci == cur: continue
                    sel[k] = ci; v = obj_fn(sel)
                    if v > local_best: local_best = v; local_best_idx = ci
                sel[k] = local_best_idx
                if local_best > best: best = local_best; improved = True
            if not improved: break
        return sel, best
    sel_c, val_c = greedy(lambda s: objectives(s)["sum"])
    obj_c = objectives(sel_c)
    # quality scorer trained on quality labels using TF-IDF char ngram logistic (whole conversation quality)
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression, Ridge
    tr_rows = load_jsonl(data_dir / "train.jsonl")
    vec = TfidfVectorizer(analyzer="char", ngram_range=(1, 4), min_df=2, max_features=20000, sublinear_tf=True)
    X = vec.fit_transform([r["dialogue_text"] for r in tr_rows]); y = np.array([1 if r["is_good"] else 0 for r in tr_rows])
    qlr = LogisticRegression(max_iter=2000, class_weight="balanced").fit(X, y)
    qridge = Ridge(alpha=2.0).fit(X, y)
    qscore = {}
    for k in keys:
        texts = [c["dialogue_text"] for c in matrix[k]]
        qscore[k] = qlr.decision_function(vec.transform(texts)).astype(np.float32)
    # D: quality-augmented upstream objective (lambda=0.5 on z-scored quality sum)
    def obj_d(sel):
        o = objectives(sel)
        # average normalized quality within cell
        qs = []
        for k in keys:
            arr = qscore[k]; z = (arr - arr.mean()) / (arr.std() + 1e-6); qs.append(float(z[sel[k]]))
        return o["sum"] + 0.5 * float(np.mean(qs))
    sel_d, _ = greedy(obj_d)
    obj_d_vals = objectives(sel_d)
    # E: lightweight distilled student (rule text heuristic score + tfidf ridge; no upstream objectives)
    from quality_models import rule_score
    rscore = {k: np.array([rule_score({"dialogue": c["dialogue"], "context": c["context"]}) for c in matrix[k]], dtype=np.float32) for k in keys}
    tscore = {}
    for k in keys:
        texts = [c["dialogue_text"] for c in matrix[k]]
        tscore[k] = qridge.predict(vec.transform(texts)).astype(np.float32)
    sel_e = {}
    for k in keys:
        combined = 0.5 * (rscore[k] - rscore[k].mean()) / (rscore[k].std() + 1e-6) + 0.5 * (tscore[k] - tscore[k].mean()) / (tscore[k].std() + 1e-6)
        sel_e[k] = int(np.argmax(combined))
    obj_e = objectives(sel_e)
    def avg_q(sel):
        vals = [float(qridge.predict(vec.transform([matrix[k][sel[k]]["dialogue_text"]]))[0]) for k in keys]
        rvals = [rule_score({"dialogue": matrix[k][sel[k]]["dialogue"], "context": matrix[k][sel[k]]["context"]}) for k in keys]
        return {"tfidf_good_logit_mean": round(float(np.mean(vals)), 4), "rule_score_mean": round(float(np.mean(rvals)), 4)}
    def diversity_surface(sel):
        texts = [matrix[k][sel[k]]["dialogue_text"] for k in keys]
        toks = [set(re.findall(r"[一-龯ァ-ヶA-Za-z]{1,}", t)) for t in texts]
        sims = [len(a & b) / (len(a | b) or 1) for i in range(len(toks)) for j in range(i + 1, len(toks)) for a, b in [(toks[i], toks[j])]]
        return round(float(np.mean(sims)), 4)
    summary = {
        "upstream": {"repo": "CyberAgentAILab/TalkMatrix", "commit": "f107b967c3", "license": "MIT",
                     "functions_imported": ["func_content_diversity", "func_style_diversity", "func_style_consistency_ref", "func_content_consistency_background", "func_content_consistency_ref"]},
        "embeddings": {"style": "StyleDistance/mstyledistance (MIT)", "content": "cl-nagoya/ruri-v3-30m (Apache-2.0)"},
        "matrix": {"pairs": pairs, "scenarios": scens, "complete_cells": len(matrix), "candidates_per_cell": {f"{p}|{s}": len(matrix[(p, s)]) for p, s in keys},
                   "total_candidates": sum(len(v) for v in matrix.values())},
        "methods": {
            "random_mean_20": rand_mean,
            "single_candidate_persona_conditioned": {**{k: round(v, 4) for k, v in obj_b.items()}, **avg_q(sel_b), "surface_jaccard_mean": diversity_surface(sel_b)},
            "talkmatrix_greedy_upstream": {**{k: round(v, 4) for k, v in obj_c.items()}, **avg_q(sel_c), "surface_jaccard_mean": diversity_surface(sel_c)},
            "talkmatrix_plus_whole_conversation_quality": {**{k: round(v, 4) for k, v in obj_d_vals.items()}, **avg_q(sel_d), "surface_jaccard_mean": diversity_surface(sel_d)},
            "distilled_student_lightweight": {**{k: round(v, 4) for k, v in obj_e.items()}, **avg_q(sel_e), "surface_jaccard_mean": diversity_surface(sel_e)},
        },
        "limitations": ["No-persona plain LLM generation baseline (A) not generated in this matrix run unless separate extra set exists; all matrix candidates are persona-conditioned.",
                        "Scene references are approximated from generated context descriptions; upstream original single-character master data not used.",
                        "LLM/synthetic quality scoring is not human ground truth."],
        "seconds": round(time.time() - t0, 1),
    }
    for name, sel in (("single", sel_b), ("talkmatrix", sel_c), ("talkmatrix_quality", sel_d), ("distilled_student", sel_e)):
        with open(out / f"selection_{name}.jsonl", "w", encoding="utf-8") as f:
            for k in keys:
                r = matrix[k][sel[k]]
                f.write(json.dumps({"pair": k[0], "scenario": k[1], "id": r["id"], "dialogue": r["dialogue"], "context": r["context"]}, ensure_ascii=False) + "\n")
    (out / "talkmatrix_results.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: (v if k != "matrix" else {kk: vv for kk, vv in v.items() if kk != "candidates_per_cell"}) for k, v in summary.items()}, ensure_ascii=False, indent=2)[:2000])


if __name__ == "__main__":
    main()

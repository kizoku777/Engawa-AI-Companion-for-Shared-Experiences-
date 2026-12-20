"""Evaluate cross-encoder teacher (BGE reranker-v2-m3) top-1 on candidate pools vs B/C and dense-only."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from methods import Index, predict_item, load_json
from evaluate import eval_item

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"; RES = ROOT / "results"


def map_evidence(dom, doc_id):
    if dom == "web" and doc_id.startswith("page:"):
        return [doc_id.split(":", 1)[1]]
    return [doc_id]


def main():
    req = load_json(DATA / "rerank_requests.json")
    rr = load_json(RES / "rerank_scores.json")
    dense = load_json(RES / "dense_topk.json")["topk"]
    ix = Index()
    rows = []
    by = defaultdict(lambda: {"n": 0, "teacher_top1": 0, "teacher_evidence": 0, "B": 0, "C": 0, "dense": 0})
    for q in req["queries"]:
        dom = q["domain"]; qid = q["qid"]
        bench = {x["qid"]: x for x in load_json(DATA / f"benchmark_{dom}.json")["items"]}
        it = bench[qid]
        cand_text = {c["doc_id"]: c["text"] for c in q["candidates"]}
        # teacher top1
        t_scores = rr["topk"].get(dom, {}).get(qid, [])
        t_top = sorted(t_scores, key=lambda x: -x["score"])[0]["doc_id"] if t_scores else None
        t_pred = {"qid": qid, "domain": dom, "method": "teacher", "abstain": False, "answer": cand_text.get(t_top, ""),
                  "evidence_ids": map_evidence(dom, t_top) if t_top else [], "evidence_text": cand_text.get(t_top, ""), "confidence": 0.8}
        t_rec = eval_item(it, t_pred)
        # dense top1 within candidates
        d_order = [x["doc_id"] for x in dense.get(dom, {}).get(qid, []) if x["doc_id"] in cand_text]
        d_top = d_order[0] if d_order else None
        d_pred = {"qid": qid, "domain": dom, "method": "dense", "abstain": False, "answer": cand_text.get(d_top, ""),
                  "evidence_ids": map_evidence(dom, d_top) if d_top else [], "evidence_text": cand_text.get(d_top, ""), "confidence": 0.7}
        d_rec = eval_item(it, d_pred)
        # B and C on same item
        def runb(method):
            p = predict_item(ix, dom, it, method, window=300.0 if dom == "video" else 180.0)
            r = eval_item(it, p)
            return r
        rb = runb("B"); rc = runb("C")
        key = (q["split"], dom)
        by[key]["n"] += 1
        by[key]["teacher_top1"] += int(t_rec["answer_correct"])
        by[key]["teacher_evidence"] += int(t_rec["evidence_correct"])
        by[key]["B"] += int(rb["answer_correct"])
        by[key]["C"] += int(rc["answer_correct"])
        by[key]["dense"] += int(d_rec["answer_correct"])
        rows.append({"qid": qid, "split": q["split"], "domain": dom, "task": q["task"], "n_cands": len(q["candidates"]),
                     "teacher_top1": t_top, "teacher_correct": t_rec["answer_correct"], "dense_correct": d_rec["answer_correct"],
                     "B_correct": rb["answer_correct"], "C_correct": rc["answer_correct"]})
    summary = {}
    for key, v in sorted(by.items()):
        n = v["n"]
        summary[f"{key[0]}|{key[1]}"] = {"n": n, **{k: round(v[k] / n, 4) for k in ["teacher_top1", "teacher_evidence", "B", "C", "dense"]},
                                          "counts": {k: v[k] for k in ["teacher_top1", "teacher_evidence", "B", "C", "dense"]}}
    # pooled test
    for sp in ["train", "calib", "test"]:
        vs = [v for k, v in by.items() if k[0] == sp]
        n = sum(v["n"] for v in vs)
        summary[f"{sp}|all"] = {"n": n, **{k: round(sum(v[k] for v in vs) / max(1, n), 4) for k in ["teacher_top1", "teacher_evidence", "B", "C", "dense"]},
                               "counts": {k: sum(v[k] for v in vs) for k in ["teacher_top1", "teacher_evidence", "B", "C", "dense"]}}
    out = {"schema": "engawa_s15_rerank_teacher_eval_v1", "model": rr.get("model"), "n_queries": len(rows),
           "summary": summary, "rows": rows}
    (RES / "rerank_teacher_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in summary.items():
        print(k, v)


if __name__ == "__main__":
    main()

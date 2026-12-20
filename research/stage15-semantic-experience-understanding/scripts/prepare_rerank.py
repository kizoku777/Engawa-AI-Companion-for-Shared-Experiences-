"""Prepare candidate evidence pools for cross-encoder teacher reranking and tiny-student distillation."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from build_benchmark import tokens, content_tokens, norm, clean_sns_lines, web_units

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RES = ROOT / "results"
MAX_CANDS = 20


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def lex_overlap(query, text):
    qt = [t for t in tokens(query) if len(t) >= 2]
    dt = set(content_tokens(text))
    if not qt or not dt:
        return 0.0
    return sum(1 for t in set(qt) if t in dt) / len(set(qt))


def main():
    req = load(DATA / "retrieval_requests.json")
    dense = load(RES / "dense_topk.json")["topk"]
    docs = {x["doc_id"]: x for x in req["docs"]}
    doc_text = {k: x["text"] for k, x in docs.items()}
    # corpora scopes
    video = load(DATA / "video_corpus.json"); sns = load(DATA / "sns_corpus.json"); web = load(DATA / "web_corpus.json")
    vid_docs = defaultdict(list)
    for v in video["videos"]:
        for s in v["segments"]:
            vid_docs[v["video_id"]].append(s["seg_id"])
        for k in v["keyframes"]:
            vid_docs[v["video_id"]].append(k["kf_id"])
    web_units_by = {s["id"]: [f"{s['id']}:u{i}" for i in range(len(web_units(s)))] for s in web["screens"]}
    web_pages = [f"page:{s['id']}" for s in web["screens"]]
    sns_ids = [s["id"] for s in sns["screens"]]
    kind_by_doc = {d["doc_id"]: d for d in req["docs"]}
    docs_kfs = {v["video_id"]: v["keyframes"] for v in video["videos"]}
    video_key_by_id = {v["video_id"]: v["video_id"] for v in video["videos"]}

    TASK_DOMAINS = {
        "video": ["claim_evidence", "past_connection", "visual_frame"],
        "sns": ["cross_post_memory"],
        "web": ["cloze_entity", "claim_evidence", "cross_article_related"],
    }
    out_queries = []
    recall_stats = defaultdict(lambda: [0, 0, []])
    for dom, tasks in TASK_DOMAINS.items():
        b = load(DATA / f"benchmark_{dom}.json")
        for it in b["items"]:
            if it["task"] not in tasks:
                continue
            qid = it["qid"]; q = it["query"]
            dlist = dense.get(dom, {}).get(qid, [])
            if dom == "video":
                need_type = "keyframe" if it["task"] == "visual_frame" else "segment"
                scope = vid_docs[it["video_id"]]
                dense_c = [x["doc_id"] for x in dlist if kind_by_doc.get(x["doc_id"], {}).get("type") == need_type and x["doc_id"] in set(scope)]
                if need_type == "keyframe":
                    # nearest keyframes by timestamp are an obvious temporal retrieval feature
                    kfs = docs_kfs[video_key_by_id[it["video_id"]]]
                    near = sorted(kfs, key=lambda k: abs(k["t_approx"] - float(it.get("timestamp") or 0)))[:6]
                    dense_c = [k["kf_id"] for k in near] + dense_c
            elif dom == "sns":
                need_type = "screen"; scope = sns_ids
                dense_c = [x["doc_id"] for x in dlist if kind_by_doc.get(x["doc_id"], {}).get("type") == need_type]
            else:
                need_type = "page" if it["task"] == "cross_article_related" else "unit"
                scope = web_pages if need_type == "page" else web_units_by[it["screen_id"]]
                dense_c = [x["doc_id"] for x in dlist if kind_by_doc.get(x["doc_id"], {}).get("type") == need_type]
            # lexical ranking within scope
            scored = []
            for did in scope:
                if dom == "sns" and did == it.get("screen_id"):
                    continue
                if need_type == "page" and did == f"page:{it.get('screen_id')}":
                    continue
                scored.append((lex_overlap(q, doc_text.get(did, "")), did))
            scored.sort(reverse=True)
            topn = 28 if (dom == "web" and need_type == "unit") else 12
            lex_c = [d for _, d in scored[:topn]]
            # dense rank map + combined rank
            dr = {x["doc_id"]: i for i, x in enumerate(dlist)}
            lr = {d: i for i, d in enumerate(lex_c)}
            union = []
            for d in dense_c + lex_c:
                if d not in union:
                    union.append(d)
            union = sorted(union, key=lambda d: (dr.get(d, 99) * 0.5 + lr.get(d, 12)))[:MAX_CANDS]
            # gold recall diagnostic only (not used in candidate features)
            gold = set(it.get("gold_evidence_ids") or [])
            # for cross_article gold ids are screen ids, map to page: prefix
            if dom == "web" and it["task"] == "cross_article_related":
                gold = {f"page:{g}" for g in gold}
            rec = int(bool(set(union) & gold))
            recall_stats[(dom, it["task"])][0] += rec
            recall_stats[(dom, it["task"])][1] += 1
            if not rec:
                recall_stats[(dom, it["task"])][2].append(qid)
            out_queries.append({"qid": qid, "domain": dom, "split": it["split"], "task": it["task"],
                                "video_id": it.get("video_id"), "screen_id": it.get("screen_id"),
                                "timestamp": it.get("timestamp"), "query": q,
                                "candidates": [{"doc_id": d, "text": doc_text.get(d, "")[:1000]} for d in union]})
    out = {"schema": "engawa_s15_rerank_requests_v1", "note": "candidate pools = dense top20 + lexical top12 (scoped), capped 16; gold IDs were used only for recall diagnostics, never as input features.",
           "queries": out_queries}
    (DATA / "rerank_requests.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("queries", len(out_queries), "pairs", sum(len(q["candidates"]) for q in out_queries))
    for k, (hit, n, misses) in sorted(recall_stats.items()):
        print(k, f"candidate_recall={hit}/{n}={hit/n:.3f}", "miss_sample", misses[:2])
    print("size MB", round((DATA / "rerank_requests.json").stat().st_size / 1e6, 2))


if __name__ == "__main__":
    main()

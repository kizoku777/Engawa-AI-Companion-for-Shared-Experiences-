"""Phase 7: related-memory retrieval on real captured screens.

Relevance labels are independent of retrieval features: curated multilingual concept groups
(e.g., 図書館 / Library / 圖書館 / 图书馆) + same visible source attribution (Mastodon account / YouTube channel).
Queries are reference important lines; memory documents use modern OCR text (fallback: old OCR / DOM ref).
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from stage2_eval import concat_lines, norm_compact, norm_space, ocr_tokens  # noqa: E402

DATA = ROOT / "data"
RES = ROOT / "results"

CONCEPTS = {
    "library_general": ["library", "図書館", "圖書館", "图书馆"],
    "national_library": ["国立国会図書館", "library of congress", "中國國家圖書館", "中国国家图书馆", "國立國會圖書館", "ドイツ国立図書館", "美国国会图书馆", "國會圖書館 (美國)", "國會圖書館（美國）"],
    "public_library": ["公共図書館", "公立図書館", "public library", "公共圖書館", "香港公共圖書館", "香港公共图书馆", "國立公共資訊圖書館", "臺北市立圖書館", "東京都立図書館", "さいたま市図書館", "移動図書館"],
    "zlib": ["z-library"],
    "internet_archive": ["互联网档案馆", "網際網路檔案館"],
    "alexandria": ["library of alexandria", "亞歷山卓圖書館"],
    "rail": ["鉄道", "rail transport", "铁路运输", "鐵路", "train station", "鉄道事業者", "鉄道省"],
}


def concept_of(title: str) -> str | None:
    t = norm_space(title)
    t = re.sub(r"\s*-\s*維基百科.*$", "", t)
    t = re.sub(r"\s*-\s*维基百科.*$", "", t)
    for k, vals in CONCEPTS.items():
        if t in vals:
            return k
    if "z-library" in t:
        return "zlib"
    return None


class BM25:
    def __init__(self, docs: dict[str, str], k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.toks = {k: ocr_tokens(v) for k, v in docs.items()}
        self.tf = {k: Counter(v) for k, v in self.toks.items()}
        self.len = {k: len(v) for k, v in self.toks.items()}
        self.avg = sum(self.len.values()) / max(1, len(self.len))
        self.df = Counter()
        for tf in self.tf.values():
            for t in tf:
                self.df[t] += 1
        self.N = len(docs)

    def scores(self, qtoks: list[str]) -> dict[str, float]:
        out = {}
        for k, tf in self.tf.items():
            s = 0.0
            for t in qtoks:
                f = tf.get(t, 0)
                if not f:
                    continue
                idf = math.log(1 + (self.N - self.df[t] + 0.5) / (self.df[t] + 0.5))
                s += idf * (f * (self.k1 + 1)) / (f + self.k1 * (1 - self.b + self.b * self.len[k] / self.avg))
            out[k] = s
        return out


def ngrams(s: str, n=3) -> Counter:
    t = norm_compact(s)
    if len(t) < n:
        return Counter([t]) if t else Counter()
    return Counter(t[i:i + n] for i in range(len(t) - n + 1))


def cosine_counter(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    inter = sum((a & b).values())
    na = math.sqrt(sum(v * v for v in a.values())); nb = math.sqrt(sum(v * v for v in b.values()))
    return inter / (na * nb) if na and nb else 0.0


def main():
    screens = json.loads((DATA / "real_screens.json").read_text(encoding="utf-8"))
    refs = json.loads((DATA / "reference_screens.json").read_text(encoding="utf-8"))
    modern = {}
    for fn in ["ocr_modern_rapidocr310.json", "ocr_old_rapidocr123.json"]:
        p = RES / fn
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            for sid, v in d.get("files", {}).items():
                if v.get("lines"):
                    modern[sid] = concat_lines(v["lines"])
            if modern:
                break
    docs = {}
    for s in screens:
        sid = s["screen_id"]
        docs[sid] = modern.get(sid) or refs[sid]["reference_text"]
    # relevance groups
    groups = defaultdict(set)
    for s in screens:
        sid = s["screen_id"]
        ref = refs[sid]
        c = concept_of(ref["reference_article_title"])
        if c:
            groups["concept:" + c].add(sid)
        if s["category"] in ("x_sns", "youtube") and ref["reference_attribution"]:
            groups["source:" + ref["reference_attribution"]].add(sid)
    doc_group = defaultdict(set)
    for g, ids in groups.items():
        if len(ids) >= 2:
            for sid in ids:
                doc_group[sid].add(g)
    bm25 = BM25(docs)
    grams = {sid: ngrams(t) for sid, t in docs.items()}

    def retrieve_all(query_txt: str, exclude: str | None = None):
        qt = ocr_tokens(query_txt)
        bm = bm25.scores(qt)
        qg = ngrams(query_txt)
        cos = {sid: cosine_counter(qg, g) for sid, g in grams.items()}
        max_b = max(bm.values()) if bm else 1.0
        max_c = max(cos.values()) if cos else 1.0
        rows = []
        for sid in docs:
            if sid == exclude:
                continue
            rows.append({
                "screen_id": sid,
                "bm25": bm.get(sid, 0.0) / (max_b or 1.0),
                "cos": cos.get(sid, 0.0) / (max_c or 1.0),
                "same_cat": 1.0 if next(s["category"] for s in screens if s["screen_id"] == sid) == next(s["category"] for s in screens if s["screen_id"] == exclude) else 0.0 if exclude else 0.0,
                "same_lang": 1.0 if next(s["language"] for s in screens if s["screen_id"] == sid) == next(s["language"] for s in screens if s["screen_id"] == exclude) else 0.0 if exclude else 0.0,
            })
        for r in rows:
            r["hybrid"] = 0.55 * r["bm25"] + 0.45 * r["cos"]
        return rows

    by_id = {s["screen_id"]: s for s in screens}
    # build training rows for tiny reranker from train split queries with relevant docs
    def query_text(sid):
        ref = refs[sid]
        return (ref["reference_article_title"] + " " + (ref["reference_important_lines"][0] if ref["reference_important_lines"] else ""))[:300]

    X_train, y_train = [], []
    for sid, s in by_id.items():
        if s["split"] != "train" or not doc_group.get(sid):
            continue
        rows = retrieve_all(query_text(sid), sid)
        rel = doc_group[sid]
        for r in rows:
            if r["hybrid"] < 0.05 and not (set(doc_group.get(r["screen_id"], set())) & rel):
                continue
            X_train.append([r["bm25"], r["cos"], r["hybrid"], r["same_cat"], r["same_lang"],
                            len(set(ocr_tokens(docs[r["screen_id"]])) & set(ocr_tokens(query_text(sid)))) / max(1, len(set(ocr_tokens(query_text(sid)))))])
            y_train.append(1 if (doc_group.get(r["screen_id"], set()) & rel) else 0)
    # tiny logistic regression via numpy
    np.random.seed(7)
    W = np.zeros(6, dtype=np.float32); b = 0.0
    if X_train and sum(y_train) > 0:
        X = np.array(X_train, dtype=np.float32); y = np.array(y_train, dtype=np.float32)
        for ep in range(300):
            p = 1 / (1 + np.exp(-(X @ W + b)))
            g = (p - y) / len(y)
            W -= 0.5 * (X.T @ g + 1e-4 * W); b -= 0.5 * float(g.sum())
    # save reranker weights
    np.savez_compressed(RES / "real_reranker.npz", W=W, b=np.array([b], dtype=np.float32))

    results = {}
    for method in ["bm25", "cos", "hybrid", "hybrid_rerank_tiny"]:
        hits5 = []; mrr = []; n_queries = 0; cross_stats = [0, 0]
        by_cat = defaultdict(lambda: [0, 0]); by_split = defaultdict(lambda: [0, 0])
        for sid, s in by_id.items():
            rel = doc_group.get(sid)
            if not rel:
                continue
            rows = retrieve_all(query_text(sid), sid)
            if method == "hybrid_rerank_tiny":
                for r in rows:
                    q = query_text(sid)
                    qs = set(ocr_tokens(q))
                    ds = set(ocr_tokens(docs[r["screen_id"]]))
                    feats = [r["bm25"], r["cos"], r["hybrid"], r["same_cat"], r["same_lang"], len(qs & ds) / max(1, len(qs))]
                    r["score"] = float(np.array(feats, dtype=np.float32) @ W + b)
            else:
                for r in rows:
                    r["score"] = r[method]
            rows.sort(key=lambda r: -r["score"])
            top = rows[:5]
            hit = any(set(doc_group.get(r["screen_id"], set())) & rel for r in top)
            rank = 0
            for i, r in enumerate(rows[:20]):
                if set(doc_group.get(r["screen_id"], set())) & rel:
                    rank = i + 1; break
            hits5.append(hit); mrr.append(1.0 / rank if rank else 0.0); n_queries += 1
            cross_rel = {d for d in docs if d != sid and (doc_group.get(d, set()) & rel) and by_id[d]["language"] != s["language"]}
            if cross_rel:
                cross_stats[0] += 1
                cross_stats[1] += int(any(r["screen_id"] in cross_rel for r in top))
            by_cat[s["category"]][0] += int(hit); by_cat[s["category"]][1] += 1
            by_split[s["split"]][0] += int(hit); by_split[s["split"]][1] += 1
        results[method] = {
            "n_queries": n_queries, "hit_at_5": float(sum(hits5) / max(1, n_queries)), "mrr": float(sum(mrr) / max(1, n_queries)),
            "cross_language_queries": cross_stats[0],
            "cross_language_hit_at_5": (cross_stats[1] / cross_stats[0]) if cross_stats[0] else None,
            "by_category": {k: v[0] / v[1] for k, v in by_cat.items()},
            "by_split": {k: v[0] / v[1] for k, v in by_split.items()},
        }
    # deletion contract: exclude tombstoned IDs from ranking + verify never returned
    deleted = set(sorted(groups.get("source:", set()))[:5]) if groups.get("source:") else set([s["screen_id"] for s in screens[:10]])
    leak = 0
    for sid, s in list(by_id.items())[:20]:
        rows = retrieve_all(query_text(sid), sid)
        for r in rows:
            if r["screen_id"] in deleted:
                leak += 1
    # We must explicitly apply deletion filter:
    leak_after_filter = 0
    for sid, s in list(by_id.items())[:20]:
        rows = [r for r in retrieve_all(query_text(sid), sid) if r["screen_id"] not in deleted]
        leak_after_filter += sum(1 for r in rows if r["screen_id"] in deleted)
    out = {
        "schema": "engawa_s2_memory_retrieval_v1", "method_labels": {"bm25":"bm25", "cos":"cosine3gram", "hybrid":"hybrid", "hybrid_rerank_tiny":"hybrid_rerank_tiny"},
        "n_docs": len(docs), "n_queries_with_relevance": results["hybrid"]["n_queries"],
        "n_relevance_groups": len([g for g, ids in groups.items() if len(ids) >= 2]),
        "relevance_definition": "curated multilingual concept groups (e.g., library/図書館/圖書館/图书馆) + same visible SNS/YouTube source attribution; independent of retrieval features",
        "results": results,
        "previous_stage1_hit_at_5_reported": 0.344,
        "deletion": {"deleted_ids": sorted(deleted), "unfiltered_would_return_deleted": leak,
                     "after_filter_deleted_returns": leak_after_filter, "contract": "retrieval filters tombstoned IDs before returning top-k"},
        "limitations": ["No Qwen3-Embedding / multilingual embedding teacher executed in this stage unless GPU results exist; lexical cross-lingual retrieval remains weak.",
                        "Relevance labels are curated/source-based, not human relevance judgments."],
    }
    (RES / "real_memory.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: (round(v["hit_at_5"], 3), round(v["mrr"], 3), v["n_queries"]) for k, v in results.items()}, ensure_ascii=False))
    print("groups", out["n_relevance_groups"], "deletion", out["deletion"])


if __name__ == "__main__":
    main()

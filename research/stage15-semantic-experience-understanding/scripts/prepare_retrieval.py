"""Prepare retrieval documents/queries for Qwen3-Embedding-0.6B (GPU) and local candidate pools."""
from __future__ import annotations

import json
from pathlib import Path

from build_benchmark import clean_sns_lines, web_units

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def main():
    video = load(DATA / "video_corpus.json")
    sns = load(DATA / "sns_corpus.json")
    web = load(DATA / "web_corpus.json")
    docs = []
    # video docs
    for v in video["videos"]:
        for s in v["segments"]:
            docs.append({"doc_id": s["seg_id"], "domain": "video", "type": "segment", "text": s["text"][:800]})
        for k in v["keyframes"]:
            docs.append({"doc_id": k["kf_id"], "domain": "video", "type": "keyframe", "text": (k.get("caption") or "")[:800]})
    # sns docs: one doc per screen (cleaned visible text incl OCR/DOM lines)
    for s in sns["screens"]:
        lines = clean_sns_lines(s)
        txt = (s.get("attribution") or "") + " " + " ".join(lines[:12])
        docs.append({"doc_id": s["id"], "domain": "sns", "type": "screen", "text": txt[:1200]})
    # web docs: page doc + every unit doc
    for s in web["screens"]:
        units = web_units(s)
        title = s.get("article_title") or s.get("page_h1_title") or s.get("page_title") or s["id"]
        page_txt = title + " " + " ".join((s.get("lines") or [])[:14])
        docs.append({"doc_id": f"page:{s['id']}", "domain": "web", "type": "page", "text": page_txt[:1400]})
        for i, u in enumerate(units):
            docs.append({"doc_id": f"{s['id']}:u{i}", "domain": "web", "type": "unit", "text": u[:1000]})
    queries = []
    for dom in ["video", "sns", "web"]:
        b = load(DATA / f"benchmark_{dom}.json")
        for it in b["items"]:
            quotes = []
            q = it["query"]
            # use query as-is; for queries that embed candidate text, still query+context
            queries.append({"qid": it["qid"], "domain": dom, "split": it["split"], "task": it["task"], "query": q[:1400]})
    req = {"schema": "engawa_s15_retrieval_requests_v1",
           "note": "Qwen3-Embedding-0.6B dense retrieval docs/queries; all benchmark splits included only for teacher/student feature generation; test labels are never encoded in query text except visible on-screen content.",
           "docs": docs, "queries": queries}
    (DATA / "retrieval_requests.json").write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
    from collections import Counter
    print("docs", len(docs), Counter((d["domain"], d["type"]) for d in docs))
    print("queries", len(queries), Counter(q["domain"] for q in queries))
    print("size MB", round((DATA / "retrieval_requests.json").stat().st_size / 1e6, 2))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Phase 4: real public YouTube metadata + thumbnails + public caption tracks -> CPU baseline evaluation.

Tasks measured (no human GT; all intrinsic/self-supervised):
  1. Title <-> thumbnail OCR text consistency (token F1).
  2. Leave-one-out video retrieval from public transcript text (videos with public captions): BM25 vs set overlap vs
     multilingual dense embeddings (intfloat/multilingual-e5-small, MIT) over 34 video titles+authors.
  3. Leave-one-out retrieval from thumbnail OCR text only (all videos with OCR).
  4. OCR+transcript fusion retrieval (videos having both).
  5. Descriptive transcript structure (no topic-boundary GT): 30s-window lexical shift counts.
Limits: full video frames/audio were NOT downloaded (no login, no ToS bypass); VLM teacher comparison on frames is
NOT EXECUTED here (GPU unavailable) -> see TEACHER_COMPARISON.csv.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sweb_features as F  # noqa: E402


def rr_metrics(ranks, ks=(1, 3, 5)):
    out = {}
    for k in ks:
        out[f"recall@{k}"] = round(float(np.mean([1.0 if r < k else 0.0 for r in ranks])), 4) if ranks else None
    out["mrr"] = round(float(np.mean([1.0 / (r + 1) for r in ranks])), 4) if ranks else None
    out["n"] = len(ranks)
    return out


def main():
    man = json.loads((ROOT / "data" / "youtube_capture_manifest.json").read_text(encoding="utf-8"))
    vids = man["videos"]
    n = len(vids)
    ids = [v["id"] for v in vids]
    titles = [v.get("title") or "" for v in vids]
    authors = [v.get("author_name") or "" for v in vids]
    docs = [f"{t} {a}" for t, a in zip(titles, authors)]
    doc_tokens = [F.tokens(d) for d in docs]

    # --- load transcripts (ephemeral) ---
    tr_text, tr_info = {}, {}
    for v in vids:
        rec = v.get("transcript") or {}
        if rec.get("ok") and v.get("transcript_file_ephemeral") and Path(v["transcript_file_ephemeral"]).exists():
            try:
                t = json.loads(Path(v["transcript_file_ephemeral"]).read_text(encoding="utf-8"))
                segs = t.get("segments", [])
                txt = " ".join(s["text"] for s in segs).strip()
                if txt:
                    tr_text[v["id"]] = txt
                    tr_info[v["id"]] = {"language_code": t.get("language_code"), "n_segments": len(segs),
                                        "duration_s": round(max(s["start"] + s["duration"] for s in segs), 1),
                                        "chars": len(txt), "text_sha256": rec.get("text_sha256")}
            except Exception:
                pass

    # --- load thumbnail OCR ---
    ocr_text = {}
    for v in vids:
        rec = F.load_ocr("yt__" + v["id"])
        if rec and not rec.get("error"):
            ocr_text[v["id"]] = F.ocr_text(rec).strip()

    res = {"schema": "engawa-sweb-youtube-eval-v1", "n_videos": n,
           "n_with_transcript": len(tr_text), "n_with_thumbnail_ocr": len(ocr_text),
           "by_lang_videos": dict(Counter(v.get("search_hl") for v in vids)),
           "by_lang_transcripts": dict(Counter(tr_info[i]["language_code"] for i in tr_text)),
           "note": ("Transcripts were available for a subset (public captions only; some returned TranscriptsDisabled/IpBlocked). "
                    "No human GT; tasks are intrinsic retrieval/consistency measures.")}
    # 1. title <-> thumbnail OCR
    ov = []
    for v in vids:
        oc = ocr_text.get(v["id"], "")
        if oc:
            p, r, f = F.f1(F.tokens(oc), F.tokens(v.get("title") or ""))
            if F.tokens(oc):
                ov.append({"id": v["id"], "lang": v.get("search_hl"), "f1": round(f, 4), "recall_of_title_tokens": round(r, 4),
                           "ocr_chars": len(oc)})
    res["title_thumbnail_ocr_consistency"] = {
        "n": len(ov), "mean_f1": round(float(np.mean([x["f1"] for x in ov])), 4) if ov else None,
        "median_f1": round(float(np.median([x["f1"] for x in ov])), 4) if ov else None,
        "mean_title_token_recall": round(float(np.mean([x["recall_of_title_tokens"] for x in ov])), 4) if ov else None,
        "by_lang": {lg: round(float(np.mean([x["f1"] for x in ov if x["lang"] == lg])), 4) for lg in sorted(set(x["lang"] for x in ov))} if ov else {},
        "items": ov}

    # --- dense embeddings (multilingual-e5-small) ---
    dense_ok = False
    doc_emb = None
    try:
        if F.dense_available():
            doc_emb = F.embed_texts(["passage: " + d for d in docs])
            dense_ok = True
    except Exception as e:
        res["dense_error"] = repr(e)[:200]
    res["dense_model"] = {"name": "intfloat/multilingual-e5-small", "license": "MIT", "available": dense_ok, "dim": int(doc_emb.shape[1]) if dense_ok else None}

    def eval_retrieval(name, query_ids, qtext_fn):
        qids = [i for i in query_ids if qtext_fn(i)]
        if not qids:
            return None
        bm = F.BM25(doc_tokens)
        ranks = {"bm25": [], "set_overlap": [], "dense_e5_small": []}
        for qid in qids:
            q = qtext_fn(qid)
            qi = ids.index(qid)
            qt = F.tokens(q)
            r_bm = [i for _, i in bm.rank(qt)]
            ranks["bm25"].append(r_bm.index(qi))
            jac = [len(qt & dt) / max(1, len(qt | dt)) for dt in doc_tokens]
            ranks["set_overlap"].append(int(np.argsort([-x for x in jac]).tolist().index(qi)))
            if dense_ok:
                qe = F.embed_texts(["query: " + q[:1200]])[0]
                sims = doc_emb @ qe
                ranks["dense_e5_small"].append(int(np.argsort(-sims).tolist().index(qi)))
        out = {"n_queries": len(qids)}
        for m, rr in ranks.items():
            if rr:
                out[m] = rr_metrics(rr)
        # lexical vs dense / overlap vs dense paired stats
        if dense_ok and ranks["dense_e5_small"]:
            out["dense_minus_bm25_recall@1"] = round(out["dense_e5_small"]["recall@1"] - out["bm25"]["recall@1"], 4)
            out["dense_minus_overlap_recall@1"] = round(out["dense_e5_small"]["recall@1"] - out["set_overlap"]["recall@1"], 4)
        out["_ranks"] = {k: v for k, v in ranks.items() if v}
        return out

    tr_ids = list(tr_text.keys())
    res["retrieval_transcript_to_video"] = eval_retrieval("transcript_to_video", tr_ids, lambda i: tr_text.get(i, "")[:6000])
    ocr_ids = [i for i in ids if ocr_text.get(i)]
    res["retrieval_thumbnail_ocr_to_video"] = eval_retrieval("ocr_to_video", ocr_ids, lambda i: ocr_text.get(i, ""))
    both_ids = [i for i in ids if ocr_text.get(i) and tr_text.get(i)]
    res["retrieval_ocr_plus_transcript_to_video"] = eval_retrieval("ocr_plus_transcript", both_ids,
                                                                   lambda i: (tr_text.get(i, "")[:4000] + " " + ocr_text.get(i, "")))
    # 5. descriptive transcript structure
    struct = []
    for vid in tr_ids:
        t = json.loads(Path([v for v in vids if v["id"] == vid][0]["transcript_file_ephemeral"]).read_text(encoding="utf-8"))
        segs = t["segments"]
        dur = max(s["start"] + s["duration"] for s in segs)
        # 30s windows token sets
        win = {}
        for s in segs:
            b = int(s["start"] // 30)
            win.setdefault(b, set()).update(F.tokens(s["text"]))
        shifts = []
        for b in sorted(win):
            if b + 1 in win:
                j = F.jaccard(win[b], win[b + 1])
                shifts.append((b * 30 + 30, round(j, 3)))
        struct.append({"id": vid, "duration_s": round(dur, 1), "n_segments": len(segs), "chars": len(tr_text[vid]),
                       "chars_per_s": round(len(tr_text[vid]) / max(1.0, dur), 2), "n_30s_windows": len(win),
                       "n_windows": len(win), "n_low_similarity_boundaries_jaccard_lt_0.08": sum(1 for _, j in shifts if j < 0.08),
                       "boundaries": shifts[:12]})
    res["transcript_structure"] = {"n": len(struct), "items": struct}
    if struct:
        res["transcript_structure"]["mean_chars_per_s"] = round(float(np.mean([s["chars_per_s"] for s in struct])), 2)
        res["transcript_structure"]["mean_low_sim_boundaries"] = round(float(np.mean([s["n_low_similarity_boundaries_jaccard_lt_0.08"] for s in struct])), 2)
    # strip per-query ranks from stored JSON (keep compact)
    for k in ("retrieval_transcript_to_video", "retrieval_thumbnail_ocr_to_video", "retrieval_ocr_plus_transcript_to_video"):
        if res.get(k):
            res[k].pop("_ranks", None)
    F.save_json(ROOT / "results" / "youtube_eval.json", res)
    with (ROOT / "results" / "youtube_retrieval.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["task", "method", "n_queries", "recall@1", "recall@3", "recall@5", "mrr"])
        for k in ("retrieval_transcript_to_video", "retrieval_thumbnail_ocr_to_video", "retrieval_ocr_plus_transcript_to_video"):
            d = res.get(k) or {}
            for m in ("bm25", "set_overlap", "dense_e5_small"):
                if m in d:
                    w.writerow([k, m, d[m]["n"], d[m]["recall@1"], d[m]["recall@3"], d[m]["recall@5"], d[m]["mrr"]])
    print("YT", json.dumps({k: res[k] for k in ("n_videos", "n_with_transcript", "n_with_thumbnail_ocr", "title_thumbnail_ocr_consistency", "retrieval_transcript_to_video", "retrieval_thumbnail_ocr_to_video", "retrieval_ocr_plus_transcript_to_video", "dense_model") if k in res}, ensure_ascii=False)[:1800])


if __name__ == "__main__":
    main()

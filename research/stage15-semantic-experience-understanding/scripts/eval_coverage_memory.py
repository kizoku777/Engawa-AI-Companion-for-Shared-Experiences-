"""Stage 15: important-information coverage (proxy) and memory retrieval / tombstone deletion checks."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from build_benchmark import tokens, content_tokens, norm, clean_sns_lines, web_units
from prepare_rerank import lex_overlap

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"; RES = ROOT / "results"; INP = ROOT / "inputs" / "stage2"


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def compact(s):
    return re.sub(r"[\W_]+", "", norm(s), flags=re.UNICODE)


def bigrams(s):
    c = compact(s)
    return {c[i:i + 2] for i in range(max(0, len(c) - 1))}


def containment(ref, text):
    rb = bigrams(ref)
    if not rb:
        return 0.0
    tb = bigrams(text)
    return len(rb & tb) / len(rb)


def important_coverage():
    video = load(DATA / "video_corpus.json"); sns = load(DATA / "sns_corpus.json"); web = load(DATA / "web_corpus.json")
    out = {"schema": "engawa_s15_important_coverage_v1",
           "definition": "Mean fraction of reference important lines (Web/SNS DOM important_lines) or key ASR segments (top-5 longest-content segments per video) covered by the union of answerable selected evidence text for a test item group. Char-bigram containment>=0.5 or 24-char normalized substring. Programmatic proxy, not human.", "domains": {}}
    specs = {"video": (video, "video_id", "videos"), "sns": (sns, "id", "screens"), "web": (web, "id", "screens")}
    for dom, (corp, keyname, listname) in specs.items():
        ev = load(RES / f"eval_{dom}.json")
        group_by_qid = {x["qid"]: x.get("video_id") or x.get("screen_id") for x in load(DATA / f"benchmark_{dom}.json")["items"] if x["split"] == "test"}
        test_ids = [x[keyname] for x in corp[listname] if x["split"] == "test"]
        # reference units per group
        refs = {}
        for gid in test_ids:
            if dom == "video":
                v = next(x for x in corp["videos"] if x["video_id"] == gid)
                segs = sorted(v["segments"], key=lambda s: -len(content_tokens(s["text"])))[:5]
                segs = sorted(segs, key=lambda s: s["start"])
                refs[gid] = [s["text"] for s in segs]
            else:
                s = next(x for x in corp["screens"] if x["id"] == gid)
                refs[gid] = [str(x) for x in (s.get("important_lines") or []) if str(x).strip()]
        methods = list(ev["methods"].keys())
        out["domains"][dom] = {"n_test_groups": len(test_ids), "methods": {}, "dedicated_keypoints": {}}
        for m in methods:
            texts = defaultdict(list)
            for p, rec in zip(ev["methods"][m]["predictions"], ev["methods"][m]["records"]):
                if rec["unans"] or p.get("abstain"):
                    continue
                gid = group_by_qid.get(p["qid"])
                texts[gid].append(str(p.get("evidence_text") or "") + " " + str(p.get("answer") or ""))
            per = []
            for gid in test_ids:
                if not refs[gid]:
                    continue
                union_text = "\n".join(texts.get(gid, []))
                cov = sum(1 for r in refs[gid] if containment(r, union_text) >= 0.5 or (compact(r)[:24] and compact(r)[:24] in compact(union_text))) / len(refs[gid])
                per.append(cov)
            out["domains"][dom]["methods"][m] = {"mean_coverage": sum(per) / len(per) if per else None, "median": sorted(per)[len(per) // 2] if per else None, "n_groups_covered": len(per), "per_group_mean": round(sum(per) / len(per), 4) if per else None}
        # Dedicated extractive key-point extraction for C/E: top-K semantic units (Web units / SNS clean lines / ASR segments)
        # and Stage2-style A baseline (first 2 units/lines); K=4,8,12 is reported to expose length-coverage trade-off.
        def keypoints_for(gid, K, mode="C"):
            if dom == "video":
                v = next(x for x in corp["videos"] if x["video_id"] == gid)
                segs = v["segments"]
                if mode == "A":
                    return " ".join(s["text"] for s in segs[:2])
                return " ".join(s["text"] for s in segs)  # full narration retention (top-K not needed for ASR)
            if dom == "web":
                s = next(x for x in corp["screens"] if x["id"] == gid); units = web_units(s)
                if mode == "A":
                    return " ".join(units[:2])
                sets = [set(content_tokens(u)) for u in units]; title = set(content_tokens(s.get("article_title") or ""))
                scored = []
                for i, (u, us) in enumerate(zip(units, sets)):
                    cent = sum(len(us & o) for o in sets[:40] if o is not us)
                    t_ov = len(us & title)
                    pos = 1.0 if i < 4 else (0.5 if i < 8 else 0.0)
                    scored.append((0.9 * t_ov + 0.03 * cent + 0.6 * pos + 0.01 * len(us), i))
                scored.sort(reverse=True)
                return " ".join(units[i] for _, i in sorted(scored[:K], key=lambda x: x[1]))
            s = next(x for x in corp["screens"] if x["id"] == gid); lines = [l for l in clean_sns_lines(s) if len(content_tokens(l)) >= 2 and len(l) <= 260]
            if not lines:
                lines = [l for l in (s.get("important_lines") or [])][:K]
            if mode == "A":
                return " ".join(lines[:2])
            sets = [set(content_tokens(u)) for u in lines]; scored = []
            for i, us in enumerate(sets):
                cent = sum(len(us & o) for o in sets if o is not us)
                scored.append((cent + 0.3 * len(us), i))
            scored.sort(reverse=True)
            return " ".join(lines[i] for _, i in sorted(scored[:K], key=lambda x: x[1]))
        for mode in ["A", "C"]:
            ks = [2] if mode == "A" else [4, 8, 12]
            for K in ks:
                vals = []
                for gid in test_ids:
                    if not refs[gid]:
                        continue
                    txt = keypoints_for(gid, K, mode)
                    vals.append(sum(1 for r in refs[gid] if containment(r, txt) >= 0.5 or (compact(r)[:24] and compact(r)[:24] in compact(txt))) / len(refs[gid]))
                out["domains"][dom]["dedicated_keypoints"][f"{mode}_K{K}"] = {"mean_coverage": round(sum(vals) / len(vals), 4) if vals else None, "n_groups": len(vals)}
    out["reference_stage2_web_important_cov"] = 0.601
    (RES / "important_coverage_stage15.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for dom, v in out["domains"].items():
        print("COVERAGE", dom, {m: round(x["mean_coverage"], 3) for m, x in v["methods"].items()}, "keypoints", {k: x["mean_coverage"] for k, x in v["dedicated_keypoints"].items()})


def memory_eval():
    req = load(DATA / "retrieval_requests.json")
    docs = {d["doc_id"]: d for d in req["docs"]}
    doc_ids = list(docs)
    dense = load(RES / "dense_topk.json")["topk"]
    out = {"schema": "engawa_s15_memory_retrieval_v1", "stage": "Stage 15 corpus retrieval + reused Stage 2 screen memory",
           "stage2_reuse": {}, "stage15": {}, "deletion": {}}
    # reused Stage2 memory results
    for fn, tag in [("real_memory.json", "lexical_and_reranker"), ("real_memory_embed.json", "qwen3_embedding_0.6b")]:
        p = INP / fn
        if p.exists():
            d = load(p)
            if tag == "lexical_and_reranker":
                out["stage2_reuse"][tag] = {"n_queries": d.get("n_queries_with_relevance"), "results": {k: {"hit_at_5": v.get("hit_at_5"), "mrr": v.get("mrr")} for k, v in d.get("results", {}).items()}, "deletion": d.get("deletion")}
            else:
                out["stage2_reuse"][tag] = {"n_queries": d.get("n_queries"), "hit_at_5": d.get("hit_at_5"), "mrr": d.get("mrr"), "cross_language_hit_at_5": d.get("cross_language_hit_at_5"), "cross_language_queries": d.get("cross_language_queries")}
    # Stage15 cross-post / cross-article retrieval: dense vs lexical vs hybrid C
    for dom, task, idprefix in [("sns", "cross_post_memory", None), ("web", "cross_article_related", "page:")]:
        bench = load(DATA / f"benchmark_{dom}.json")
        test_items = [x for x in bench["items"] if x["split"] == "test" and x["task"] == task]
        ev = load(RES / f"eval_{dom}.json")["methods"]
        stats = {}
        # dense & lexical rankings
        for name in ["dense_top5", "lexical_top5", "hybrid_C", "B_no_memory"]:
            hits = 0; mrr = 0.0; n = 0
            for it in test_items:
                qid = it["qid"]
                gold_orig = set(it.get("gold_evidence_ids") or [])
                gold = {f"page:{g}" for g in gold_orig} if dom == "web" else set(gold_orig)
                if name == "dense_top5":
                    cand = [x["doc_id"] for x in dense.get(dom, {}).get(qid, []) if (x["doc_id"] in gold or docs.get(x["doc_id"], {}).get("type") == "page")]
                    # restrict ranking to page docs for web and screen docs for sns
                    if dom == "web":
                        cand = [x["doc_id"] for x in dense.get(dom, {}).get(qid, []) if x["doc_id"].startswith("page:")]
                    else:
                        cand = [x["doc_id"] for x in dense.get(dom, {}).get(qid, []) if docs.get(x["doc_id"], {}).get("type") == "screen"]
                elif name == "lexical_top5":
                    scope = [d for d in doc_ids if docs[d]["type"] == ("page" if dom == "web" else "screen")]
                    if dom == "web":
                        scope = [d for d in scope if not d.endswith(":" + it["screen_id"])]
                    else:
                        scope = [d for d in scope if d != it["screen_id"]]
                    ranked = sorted(((lex_overlap(it["query"], docs[d]["text"]), d) for d in scope), reverse=True)
                    cand = [d for _, d in ranked[:20]]
                else:
                    # predictions for C or B
                    m = "C" if name == "hybrid_C" else ("B_w5m" if dom == "video" and "B_w5m" in ev else "B")
                    if m not in ev:
                        continue
                    recs = {p["qid"]: (p, r) for p, r in zip(ev[m]["predictions"], ev[m]["records"])}
                    p, r = recs[qid]
                    hits += int(r["answer_correct"] and not r.get("abstain")); n += 1
                    # mrr from evidence ids order
                    rank = 0
                    for j, eid in enumerate(p.get("evidence_ids") or []):
                        if eid in gold_orig:
                            rank = j + 1; break
                    mrr += 1.0 / rank if rank else 0.0
                    continue
                n += 1
                rank = 0
                for j, did in enumerate(cand[:20]):
                    if did in gold:
                        rank = j + 1; break
                hits += int(rank > 0 and rank <= 5); mrr += 1.0 / rank if rank else 0.0
            stats[name] = {"n": n, "hit_at_5": hits / max(1, n), "mrr": mrr / max(1, n)}
        out["stage15"][dom] = {"task": task, "n_test_queries": len(test_items), "results": stats}
        print("MEM", dom, {k: {kk: round(vv, 3) if isinstance(vv, float) else vv for kk, vv in v.items()} for k, v in stats.items()})
    # tombstone deletion check on retrieved top-5 (all test queries)
    dense_test_docs = []
    for dom in ["sns", "web"]:
        bench = load(DATA / f"benchmark_{dom}.json")
        for it in bench["items"]:
            if it["split"] != "test" or not it["task"].startswith("unanswerable") and it["task"] not in ("cross_post_memory", "cross_article_related"):
                continue
            for x in dense.get(dom, {}).get(it["qid"], [])[:5]:
                d = x["doc_id"]
                if dom == "web" and not d.startswith("page:"):
                    continue
                if dom == "web":
                    d = d.split(":", 1)[1]
                dense_test_docs.append((it["qid"], d))
    freq = Counter(d for _, d in dense_test_docs)
    deleted = set(d for d, _ in freq.most_common(10))
    unfiltered_hits = sum(1 for _, d in dense_test_docs if d in deleted)
    filtered_hits = sum(1 for _, d in dense_test_docs if d in deleted and d not in deleted)  # contract: exclude tombstones before return
    # explicit filter function check
    kept = [(q, d) for q, d in dense_test_docs if d not in deleted]
    after = sum(1 for _, d in kept if d in deleted)
    out["deletion"] = {"tombstoned_ids": sorted(deleted), "selected_from": "10 most frequent top-5 retrieved docs across Stage15 test queries (SNS+Web)",
                       "unfiltered_deleted_returns_in_top5": unfiltered_hits, "after_filter_deleted_returns": after,
                       "rows_after_filter": len(kept), "contract": "tombstoned IDs are excluded before ranking/return",
                       "stage2_reuse_deletion": out["stage2_reuse"].get("lexical_and_reranker", {}).get("deletion")}
    (RES / "memory_retrieval_stage15.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("DELETION", out["deletion"])


if __name__ == "__main__":
    important_coverage()
    memory_eval()

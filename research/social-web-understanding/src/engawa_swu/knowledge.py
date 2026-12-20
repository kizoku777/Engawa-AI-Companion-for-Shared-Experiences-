"""Phase 8: shared knowledge store, cross-article linking, deletion/tombstone audit,
and lightweight adaptive-forgetting simulation.

Runs on the synthetic test items with method-C observations (real OCR merged when available).
SQLite is used as a local persistence fixture; Android handoff reuses existing Engawa Stage 3
search/storage (this is NOT a product implementation).
"""
from __future__ import annotations

import gzip
import json
import math
import re
import sqlite3
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from engawa_swu.evaluator import canon_attr, evaluate_item  # noqa: E402
from engawa_swu.parsing import observable_view  # noqa: E402
from engawa_swu.pipeline import SocialWebPipeline, load_models_from_dir, token_set_jaccard  # noqa: E402
from engawa_swu.textutil import char_bigram_dice, content_tokens, normalize_text, token_f1  # noqa: E402


def _tokens(text: str) -> list[str]:
    toks = content_tokens(text)
    nums = re.findall(r"\d+(?:\.\d+)?", text)
    return toks + ["#num:" + n for n in nums]


def _ngrams(text: str, n: int = 3) -> Counter:
    s = normalize_text(text).lower().replace(" ", "")
    if len(s) < n:
        return Counter([s]) if s else Counter()
    return Counter(s[i : i + n] for i in range(len(s) - n + 1))


def _cosine(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    inter = sum((a & b).values())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return inter / (na * nb) if na and nb else 0.0


class BM25Index:
    def __init__(self, docs: dict[str, str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = docs
        self.toks = {k: _tokens(v) for k, v in docs.items()}
        self.tf = {k: Counter(v) for k, v in self.toks.items()}
        self.len = {k: len(v) for k, v in self.toks.items()}
        self.avg = sum(self.len.values()) / max(1, len(self.len))
        self.df = Counter()
        for k, tf in self.tf.items():
            for t in tf:
                self.df[t] += 1
        self.N = len(docs)
        self.grams = {k: _ngrams(v) for k, v in docs.items()}

    def search(self, query: str, top_k: int = 5, exclude: set[str] | None = None) -> list[tuple[str, float]]:
        q_toks = _tokens(query)
        q_grams = _ngrams(query)
        bm = {}
        for k, tf in self.tf.items():
            if exclude and k in exclude:
                continue
            s = 0.0
            for t in q_toks:
                f = tf.get(t, 0)
                if not f:
                    continue
                idf = math.log(1 + (self.N - self.df[t] + 0.5) / (self.df[t] + 0.5))
                s += idf * (f * (self.k1 + 1)) / (f + self.k1 * (1 - self.b + self.b * self.len[k] / self.avg))
            bm[k] = s
        bm_max = max(bm.values()) if bm else 1.0
        cos = {k: _cosine(q_grams, g) for k, g in self.grams.items() if not (exclude and k in exclude)}
        cos_max = max(cos.values()) if cos else 1.0
        scores = {k: 0.55 * (bm[k] / bm_max if bm_max else 0) + 0.45 * (cos[k] / cos_max if cos_max else 0) for k in bm}
        return sorted(scores.items(), key=lambda kv: -kv[1])[:top_k]


def _doc_text(obs_list) -> str:
    return "\n".join(o.text for o in obs_list)


def run_knowledge_audit():
    ds_path = ROOT / "data" / "dataset_with_ocr.json.gz"
    if not ds_path.exists():
        ds_path = ROOT / "data" / "dataset.json.gz"
    recs = json.load(gzip.open(ds_path, "rt", encoding="utf-8"))
    test = [r for r in recs if r["split"] == "test"]
    manifest = json.loads((ROOT / "models" / "manifest.json").read_text(encoding="utf-8"))
    models, _ = load_models_from_dir(str(ROOT / "models"), manifest)
    pipe = SocialWebPipeline(method="C", models=models)
    results_by_item = {}
    obs_by_item = {}
    claims_by_item = {}
    for r in test:
        v = observable_view(r, "fusion" if r["domain"] in ("web", "tech") else "ax_ocr")
        res = pipe.run(v)
        results_by_item[r["item_id"]] = res
        obs_by_item[r["item_id"]] = res.observations
        claims_by_item[r["item_id"]] = [
            {"claim_ref": c.claim_ref, "claim_text": c.claim_text, "for": c.for_texts, "against": c.against_texts}
            for c in res.claims
        ]

    # ---------- build SQLite store ----------
    db_path = ROOT / "results" / "shared_knowledge.sqlite"
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA journal_mode=OFF")
    con.execute("CREATE TABLE records (id TEXT PRIMARY KEY, item_id TEXT, domain TEXT, lang TEXT, topic_id INT, role TEXT, attribution TEXT, important INT, text TEXT, tokens TEXT)")
    con.execute("CREATE VIRTUAL TABLE records_fts USING fts5(id UNINDEXED, text, attribution)")
    con.execute("CREATE TABLE tombstones (id TEXT PRIMARY KEY, item_id TEXT, topic_id INT, reason TEXT)")
    con.execute("CREATE TABLE knowledge_links (src_item TEXT, dst_item TEXT, score REAL)")
    n_records = 0
    for r in test:
        for o in obs_by_item[r["item_id"]]:
            rid = f"{r['item_id']}::{o.ref}"
            toks = " ".join(_tokens(o.text))
            imp = int(bool(o.important_bin))
            con.execute("INSERT INTO records VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (rid, r["item_id"], r["domain"], r["lang"], r["topic_id"], o.role, o.attribution, imp, o.text, toks))
            con.execute("INSERT INTO records_fts(id, text, attribution) VALUES (?,?,?)", (rid, o.text, o.attribution))
            n_records += 1
    con.commit()
    # legacy SQLite FTS sanity
    fts_count = con.execute("SELECT count(*) FROM records_fts").fetchone()[0]

    # ---------- cross-article linking (hybrid BM25 + char 3-gram cosine over item docs) ----------
    item_docs = {r["item_id"]: _doc_text(obs_by_item[r["item_id"]]) for r in test}
    idx = BM25Index(item_docs)
    top_links = {}
    link_rows = []
    for r in test:
        iid = r["item_id"]
        hits = idx.search(item_docs[iid], top_k=6, exclude={iid})
        top_links[iid] = hits
    precisions = []
    for r in test:
        iid = r["item_id"]
        hits = top_links[iid][:5]
        rel = sum(1 for j, _ in hits if next(x["topic_id"] for x in test if x["item_id"] == j) == r["topic_id"])
        precisions.append(rel / max(1, len(hits)))
        for j, score in hits:
            link_rows.append({"src_item": iid, "dst_item": j, "score": round(float(score), 4), "same_topic": int(rel > 0)})
    # fix same_topic per row & per language direction
    topic_of = {r["item_id"]: r["topic_id"] for r in test}
    lang_of = {r["item_id"]: r["lang"] for r in test}
    for row in link_rows:
        row["same_topic"] = int(topic_of[row["src_item"]] == topic_of[row["dst_item"]])
        row["cross_language"] = int(lang_of[row["src_item"]] != lang_of[row["dst_item"]])
    same_lang_prec, cross_lang_prec = [], []
    for r in test:
        iid = r["item_id"]
        for j, _ in top_links[iid][:5]:
            ok = int(topic_of[iid] == topic_of[j])
            (cross_lang_prec if lang_of[iid] != lang_of[j] else same_lang_prec).append(ok)
    link_summary = {
        "precision_at_5_topic": float(np.mean(precisions)),
        "same_language_link_precision_at_5": float(np.mean(same_lang_prec)) if same_lang_prec else None,
        "cross_language_link_precision_at_5": float(np.mean(cross_lang_prec)) if cross_lang_prec else None,
        "cross_language_link_share": float(np.mean([row["cross_language"] for row in link_rows])) if link_rows else 0.0,
        "n_links": len(link_rows),
    }
    # link table persist
    for row in link_rows:
        con.execute("INSERT INTO knowledge_links VALUES (?,?,?)", (row["src_item"], row["dst_item"], row["score"]))
    con.commit()

    # ---------- knowledge retrieval from GT important blocks (self-language vs cross-language) ----------
    gt_blocks = {r["item_id"]: [b for b in r["blocks_gt"] if b["must_attribute"]] for r in test}
    hit_self, hit_cross, mrr_self = [], [], []
    for r in test:
        imp = [b for b in r["blocks_gt"] if b["important"] and b["must_attribute"]]
        q = imp[0]["text"] if imp else (gt_blocks[r["item_id"]][0]["text"] if gt_blocks[r["item_id"]] else "")
        if not q:
            continue
        hits = idx.search(q, top_k=5)
        ids = [j for j, _ in hits]
        hit_self.append(int(r["item_id"] in ids))
        cross_hits = [1 if topic_of[j] == r["topic_id"] and lang_of[j] != r["lang"] else 0 for j, _ in hits]
        hit_cross.append(int(any(cross_hits)))
        rank = ids.index(r["item_id"]) + 1 if r["item_id"] in ids else 0
        mrr_self.append(1.0 / rank if rank else 0.0)

    # ---------- claims graph ----------
    n_claim_links = 0
    n_claims = 0
    example_claims = []
    for r in test:
        for c in claims_by_item[r["item_id"]]:
            n_claims += 1
            n_claim_links += len(c["for"]) + len(c["against"])
            if len(example_claims) < 3:
                example_claims.append({"item_id": r["item_id"], "claim": c["claim_text"][:70],
                                       "for_count": len(c["for"]), "against_count": len(c["against"])})

    # ---------- deletion audit ----------
    deleted_topics = {0, 1}
    deleted_items = [r for r in test if r["topic_id"] in deleted_topics]
    deleted_ids = {r["item_id"] for r in deleted_items}
    deleted_records = con.execute("SELECT id, item_id, text FROM records WHERE topic_id IN (0,1)").fetchall()
    deleted_texts = [row[2] for row in deleted_records]
    con.execute("DELETE FROM records WHERE topic_id IN (0,1)")
    con.execute("DELETE FROM records_fts WHERE id IN (SELECT id FROM records WHERE 0)")
    # FTS delete by ids collected before
    for rid, iid, _ in deleted_records:
        con.execute("DELETE FROM records_fts WHERE id = ?", (rid,))
    # insert tombstones for items and records
    for r in deleted_items:
        con.execute("INSERT OR REPLACE INTO tombstones VALUES (?,?,?,?)", (f"item::{r['item_id']}", r["item_id"], r["topic_id"], "user_delete"))
    for rid, iid, _ in deleted_records:
        con.execute("INSERT OR REPLACE INTO tombstones VALUES (?,?,?,?)", (rid, iid, next(r["topic_id"] for r in test if r["item_id"] == iid), "user_delete"))
    con.commit()
    con.close()

    # reopen persisted store, rebuild search over surviving records
    con2 = sqlite3.connect(db_path)
    remaining = con2.execute("SELECT id, item_id, text, tokens FROM records").fetchall()
    tomb_count = con2.execute("SELECT count(*) FROM tombstones").fetchone()[0]
    fts_remaining = con2.execute("SELECT count(*) FROM records_fts").fetchone()[0]
    surviving_docs = {}
    row_item = {}
    for rid, iid, text, toks in remaining:
        surviving_docs[rid] = text
        row_item[rid] = iid
    idx2 = BM25Index(surviving_docs)
    deleted_item_set = {row[1] for row in deleted_records}
    surviving_texts = {normalize_text(text) for text in surviving_docs.values()}
    # Separate truly deleted (topic-specific) texts from boilerplate/template phrases that also
    # exist verbatim in surviving records (e.g., section headings, shared template sentences).
    unique_deleted_texts = []
    shared_template_texts = []
    for dt in deleted_texts:
        ndt = normalize_text(dt)
        if ndt in surviving_texts:
            shared_template_texts.append(dt)
        else:
            unique_deleted_texts.append(dt)
    q_total = 0
    deleted_source_returns = 0
    verbatim_reuse = 0
    near_reuse = 0
    template_collisions = 0
    lexical_template_hits = 0
    for r in deleted_items:
        for b in r["blocks_gt"]:
            if not (b["must_attribute"] and b["important"]):
                continue
            q_total += 1
            hits = idx2.search(b["text"], top_k=5)
            for rid, score in hits:
                src = row_item[rid]
                if src in deleted_item_set:
                    deleted_source_returns += 1
                hit_text = surviving_docs[rid]
                for dt in unique_deleted_texts:
                    cd = char_bigram_dice(hit_text, dt)
                    if cd >= 0.88:
                        near_reuse += 1
                        if hit_text == dt:
                            verbatim_reuse += 1
                    tf = token_f1(hit_text, dt)
                    if tf >= 0.75 and cd < 0.88:
                        lexical_template_hits += 1
                for dt in shared_template_texts:
                    if token_f1(hit_text, dt) >= 0.75:
                        template_collisions += 1
                        break
    # also query raw deleted observation texts
    for dt in deleted_texts[:200]:
        hits = idx2.search(dt, top_k=3)
        for rid, _ in hits:
            if row_item[rid] in deleted_item_set:
                deleted_source_returns += 1
    deletion_summary = {
        "deleted_topics": sorted(deleted_topics),
        "deleted_items": len(deleted_items), "deleted_records": len(deleted_records),
        "deleted_texts_unique_topic_specific": len(unique_deleted_texts),
        "deleted_texts_shared_template_also_in_survivors": len(shared_template_texts),
        "remaining_records": len(remaining), "tombstones": tomb_count, "fts_remaining": fts_remaining,
        "queries_run": q_total + min(200, len(deleted_texts)),
        "deleted_source_returns": deleted_source_returns,
        "deleted_memory_reuse_count": deleted_source_returns,
        "verbatim_deleted_text_returns": verbatim_reuse,
        "near_duplicate_deleted_text_returns": near_reuse,
        "template_phrase_collisions_with_survivors": template_collisions,
        "sentences_with_same_template_different_topic_tokens": lexical_template_hits,
        "reuse_rate": deleted_source_returns / max(1, q_total + min(200, len(deleted_texts))),
        "explicit_delete_effective": deleted_source_returns == 0 and fts_remaining == len(remaining),
        "definition": "Reuse = any retrieved record sourced from a deleted item/tombstone, or any near-duplicate (character-bigram Dice >= .88) return of a deleted text that is not independently present verbatim in surviving records. Lexical template overlap in sentences with different topic/numbers is reported separately, not counted as reuse.",
    }
    con2.close()

    # ---------- forgetting simulation (180 days, synthetic) ----------
    # importance ~ C important score (from observations), recency decay; adaptive keeps important pinned
    rec_imp = []
    for r in test:
        for o in obs_by_item[r["item_id"]]:
            rec_imp.append((r["item_id"], o.text, float(o.important), r["topic_id"]))
    sim = {}
    for name, policy in [("adaptive_importance", "adaptive"), ("recency_only", "recency")]:
        kept_total = 0
        kept_imp = 0
        imp_total = 0
        low_kept = 0
        low_total = 0
        for day in [30, 90, 180]:
            kept_total = kept_imp = imp_total = low_kept = low_total = 0
            for iid, text, imp_prob, topic in rec_imp:
                is_imp = imp_prob >= 0.5
                if policy == "adaptive":
                    keep = is_imp or (math.exp(-day / 45.0) * 0.6 >= 0.05)
                else:
                    keep = math.exp(-day / 14.0) >= 0.05
                if is_imp:
                    imp_total += 1
                else:
                    low_total += 1
                if keep:
                    kept_total += 1
                    if is_imp:
                        kept_imp += 1
                    else:
                        low_kept += 1
            sim.setdefault(name, {})[f"day_{day}"] = {
                "kept_records": kept_total, "total_records": len(rec_imp),
                "important_kept_rate": kept_imp / imp_total if imp_total else None,
                "low_importance_kept_rate": low_kept / low_total if low_total else None,
            }
    summary = {
        "schema": "engawa_swu_shared_knowledge_v1",
        "source": "synthetic test items; method C observations; SQLite fixture",
        "store": {"records": n_records, "fts_rows": fts_count, "test_items": len(test)},
        "cross_article_linking": link_summary,
        "knowledge_retrieval": {
            "self_item_hit_at_5": float(np.mean(hit_self)),
            "cross_language_related_hit_at_5": float(np.mean(hit_cross)),
            "self_item_mrr": float(np.mean(mrr_self)),
            "queries": len(hit_self),
        },
        "claims": {"n_claims": n_claims, "n_evidence_links": n_claim_links, "examples": example_claims},
        "deletion": deletion_summary,
        "forgetting_simulation": sim,
        "notes": [
            "Deletion removes rows from records and FTS5, writes tombstones, and is verified after close/reopen.",
            "Linking/retrieval use an unsupervised hybrid BM25+char-3gram index; topic_id is used only for scoring, never indexing.",
            "All numbers are synthetic proxy results; real Android storage/search must reuse existing Stage 3 Java search.",
        ],
    }
    out = ROOT / "results" / "shared_knowledge.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (ROOT / "results" / "knowledge_links.csv").write_text(
        "src_item,dst_item,score,same_topic,cross_language\n" + "\n".join(
            f"{x['src_item']},{x['dst_item']},{x['score']},{x['same_topic']},{x['cross_language']}" for x in link_rows), encoding="utf-8")
    return summary


if __name__ == "__main__":
    s = run_knowledge_audit()
    print(json.dumps({k: s[k] for k in ["store", "cross_article_linking", "knowledge_retrieval", "claims", "deletion"]}, ensure_ascii=False, indent=1))
    print("forgetting", json.dumps(s["forgetting_simulation"], ensure_ascii=False))

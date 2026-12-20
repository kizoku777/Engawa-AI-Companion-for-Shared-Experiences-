"""Evaluate methods A-E on Stage 15 proxy benchmarks and export ablation tables."""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from build_benchmark import tokens, content_tokens, norm
from methods import Index, predict_item

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RES = ROOT / "results"

ENTITY_TASKS = {"attribution", "reply_or_quote_target", "hashtag_entity", "key_entity", "cloze_entity"}
LABEL_TASKS = {"fact_vs_opinion", "thread_relation"}
ATTR_TASKS = {"attribution", "reply_or_quote_target", "cross_article_related"}
CLASSIFICATION_TASKS = {"fact_vs_opinion", "thread_relation", "odd_one_out"}


def compact(s):
    return re.sub(r"[\W_]+", "", norm(s), flags=re.UNICODE)


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def eval_item(item, pred):
    task = item["task"]
    unans = bool(item.get("expected_abstain")) or task.startswith("unanswerable")
    out = {"qid": item["qid"], "task": task, "unans": unans, "abstain": bool(pred.get("abstain"))}
    ans = str(pred.get("answer") or "")
    ev_text = str(pred.get("evidence_text") or "")
    ev_ids = set(pred.get("evidence_ids") or [])
    gold_ids = set(item.get("gold_evidence_ids") or [])
    gtoks = item.get("gold_answer_tokens") or []
    if unans:
        out["abstain_correct"] = bool(pred.get("abstain"))
        out["hallucinated"] = (not pred.get("abstain")) and bool(ans.strip())
        out["unsupported_rate"] = 0.0
        return out
    if pred.get("abstain"):
        out.update({"answer_correct": False, "evidence_correct": False, "attr_correct": False,
                    "token_coverage": 0.0, "unsupported_rate": 0.0, "over_abstain": True})
        return out
    out["over_abstain"] = False
    # answer correctness
    if task in LABEL_TASKS and item.get("gold_label"):
        gold = item["gold_label"]
        na = norm(ans)
        if task == "fact_vs_opinion":
            pl = "opinion" if re.search(r"\bopinion\b", na) and not re.search(r"\bfact\b", na) else ("fact" if re.search(r"\bfact\b", na) and not re.search(r"\bopinion\b", na) else "")
        else:
            pl = "same_topic" if "same_topic" in na else ("new_topic" if "new_topic" in na else "")
        answer_ok = (pl == gold)
        cov = 1.0 if answer_ok else 0.0
    elif task in ENTITY_TASKS:
        gold_text = str(item.get("gold_answer_text") or "")
        cg = compact(gold_text)
        ca = compact(ans + " " + ev_text)
        answer_ok = bool(cg) and (cg in compact(ans) or cg in ca)
        if not answer_ok and gtoks:
            ps = set(content_tokens(ans + " " + ev_text))
            answer_ok = sum(1 for t in gtoks if compact(t) and compact(t) in compact(ans + " " + ev_text)) >= max(1, len(gtoks) // 2)
        ps = set(content_tokens(ans))
        cov = sum(1 for t in gtoks if t in ps) / max(1, len(gtoks)) if gtoks else (1.0 if answer_ok else 0.0)
    elif task in ("cross_article_related", "cross_post_memory"):
        # retrieval task: the answer is the selected related page(s)/post(s); correctness = evidence id in gold related set
        answer_ok = bool(ev_ids & gold_ids)
        ps = set(content_tokens(ans))
        cov = sum(1 for t in gtoks if t in ps) / max(1, len(gtoks)) if gtoks else (1.0 if answer_ok else 0.0)
    else:
        ps = set(content_tokens(ans))
        cov = sum(1 for t in gtoks if t in ps) / max(1, len(gtoks)) if gtoks else 0.0
        answer_ok = cov >= 0.5
        if task == "odd_one_out":
            answer_ok = bool(ev_ids & gold_ids)
    evidence_ok = bool(ev_ids & gold_ids) if gold_ids else True
    # attribution correctness: for attribution/cross-page tasks = answer correct & evidence; otherwise evidence mapping
    if task in ATTR_TASKS:
        attr_ok = bool(answer_ok and evidence_ok)
    else:
        attr_ok = evidence_ok
    # unsupported token rate vs selected evidence text for extractive answer tasks
    if task in CLASSIFICATION_TASKS:
        unsup = 0.0
    else:
        at = [t for t in content_tokens(ans) if t not in ("same_topic", "new_topic", "fact", "opinion")]
        if not at:
            unsup = 0.0
        else:
            et = set(content_tokens(ev_text + " " + ans))
            unsup = sum(1 for t in at if t not in et) / len(at)
    out.update({"answer_correct": bool(answer_ok), "evidence_correct": bool(evidence_ok), "attr_correct": bool(attr_ok),
                "token_coverage": float(cov), "unsupported_rate": float(unsup)})
    return out


def aggregate(records, items_by_qid):
    ans = [r for r in records if not r["unans"]]
    un = [r for r in records if r["unans"]]
    n_a, n_u = len(ans), len(un)
    by_task = defaultdict(list)
    for r in ans:
        by_task[r["task"]].append(r)
    attr_ans = [r for r in ans if r["task"] in ATTR_TASKS]
    return {
        "n_items": len(records), "n_answerable": n_a, "n_unanswerable": n_u,
        "answer_accuracy": sum(r["answer_correct"] for r in ans) / n_a if n_a else None,
        "evidence_accuracy": sum(r["evidence_correct"] for r in ans) / n_a if n_a else None,
        "attribution_accuracy": sum(r["attr_correct"] for r in attr_ans) / len(attr_ans) if attr_ans else None,
        "important_coverage": sum(r["token_coverage"] for r in ans) / n_a if n_a else None,
        "unsupported_token_rate": sum(r["unsupported_rate"] for r in ans) / n_a if n_a else None,
        "abstention_recall_unanswerable": sum(r["abstain_correct"] for r in un) / n_u if n_u else None,
        "hallucination_rate_unanswerable": sum(r["hallucinated"] for r in un) / n_u if n_u else None,
        "over_abstention_rate": sum(1 for r in ans if r["abstain"]) / n_a if n_a else None,
        "by_task_answer_acc": {t: sum(r["answer_correct"] for r in rs) / len(rs) for t, rs in sorted(by_task.items())},
        "by_task_n": {t: len(rs) for t, rs in sorted(by_task.items())},
    }


def main():
    ix = Index()
    all_eval = {"schema": "engawa_s15_eval_v1", "test": {"domains": {}}, "calib": {"domains": {}}}
    ablation_rows = []
    method_specs = {
        "video": [("A", "A", 300.0), ("B_w5s", "B", 5.0), ("B_w30s", "B", 30.0), ("B_w2m", "B", 120.0),
                  ("B_w5m", "B", 300.0), ("C", "C", 300.0), ("D", "D", 300.0), ("E", "E", 300.0)],
        "sns": [("A", "A", 300.0), ("B", "B", 180.0), ("C", "C", 180.0), ("D", "D", 180.0), ("E", "E", 180.0)],
        "web": [("A", "A", 300.0), ("B", "B", 300.0), ("C", "C", 300.0), ("D", "D", 300.0), ("E", "E", 300.0)],
    }
    for split in ["calib", "test"]:
        for dom in ["video", "sns", "web"]:
            bench = load(DATA / f"benchmark_{dom}.json")
            items_by_qid = {x["qid"]: x for x in bench["items"]}
            split_items = [x for x in bench["items"] if x["split"] == split]
            methods = method_specs[dom]
            dom_res = {"methods": {}}
            for label, base_method, window in methods:
                preds = [predict_item(ix, dom, it, base_method, window=window) for it in split_items]
                records = [eval_item(it, p) for it, p in zip(split_items, preds)]
                agg = aggregate(records, items_by_qid)
                agg["window_s"] = window
                agg["base_method"] = base_method
                dom_res["methods"][label] = agg
                row = {"split": split, "domain": dom, "method": label, "base_method": base_method, "window_s": window,
                       **{k: v for k, v in agg.items() if not isinstance(v, (dict,))}}
                ablation_rows.append(row)
                if split == "test":
                    print("TEST", dom, label, "n", agg["n_items"], "ansAcc", round(agg["answer_accuracy"], 3),
                          "evid", round(agg["evidence_accuracy"], 3),
                          "attr", round(agg["attribution_accuracy"], 3) if agg["attribution_accuracy"] is not None else None,
                          "impCov", round(agg["important_coverage"], 3), "ground", round(agg["abstention_recall_unanswerable"], 3),
                          "overAbst", round(agg["over_abstention_rate"], 3), "unsup", round(agg["unsupported_token_rate"], 3))
            all_eval[split]["domains"][dom] = dom_res
            if split == "test":
                b_label = "B_w5m" if dom == "video" else "B"
                detailed = {}
                for label, base_method, window in [("A", "A", 300.0), (b_label, "B", 300.0 if dom == "video" else (180.0 if dom == "sns" else 300.0)),
                                                   ("C", "C", 300.0 if dom != "sns" else 180.0),
                                                   ("D", "D", 300.0 if dom != "sns" else 180.0),
                                                   ("E", "E", 300.0 if dom != "sns" else 180.0)]:
                    preds = [predict_item(ix, dom, it, base_method, window=window) for it in split_items]
                    detailed[label] = {"predictions": preds, "records": [eval_item(it, p) for it, p in zip(split_items, preds)]}
                (RES / f"eval_{dom}.json").write_text(json.dumps({"schema": f"engawa_s15_eval_{dom}_v1", "split": "test", "n_test_items": len(split_items), "methods": detailed}, ensure_ascii=False, indent=1), encoding="utf-8")
    (RES / "eval_all.json").write_text(json.dumps(all_eval, ensure_ascii=False, indent=1), encoding="utf-8")
    cols = ["split", "domain", "method", "base_method", "window_s", "n_items", "n_answerable", "n_unanswerable", "answer_accuracy", "evidence_accuracy",
            "attribution_accuracy", "important_coverage", "unsupported_token_rate", "abstention_recall_unanswerable",
            "hallucination_rate_unanswerable", "over_abstention_rate"]
    with open(ROOT / "ABLATION_RESULTS.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in ablation_rows:
            w.writerow({c: r.get(c, "") for c in cols})
    print("wrote ABLATION_RESULTS.csv", len(ablation_rows), "rows")


if __name__ == "__main__":
    main()

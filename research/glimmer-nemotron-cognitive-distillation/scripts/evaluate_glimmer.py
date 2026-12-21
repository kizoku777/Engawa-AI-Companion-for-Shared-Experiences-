#!/usr/bin/env python3
"""Evaluate Glimmer teacher pilot outputs against frozen weak references.

Screen: reuses Stage 2 `stage2_eval.evaluate_predictions` on the test split (79 screens),
matched against Stage 2 frozen baseline C (AX+OCR+title rules) and Qwen3-VL-2B teacher items.
Video: uses Stage 15 test-split weak-reference scoring on the two-video pilot subset, with
matched Stage 15 method E (and B/C) record comparison.

No teacher output is used as a reference label.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]
PRIOR = RESEARCH_DIR / "inputs" / "prior"
PILOT = RESEARCH_DIR / "data" / "pilot"
sys.path.insert(0, str(PRIOR / "stage2" / "src"))
from stage2_eval import concat_lines, evaluate_predictions  # noqa: E402


def load_json(p: Path, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def bootstrap_diff(a: list[float], b: list[float], n: int = 3000, seed: int = 12345):
    assert len(a) == len(b)
    rng = random.Random(seed)
    n_items = len(a)
    if not n_items:
        return None
    diffs = [x - y for x, y in zip(a, b)]
    means = []
    for _ in range(n):
        idx = [rng.randrange(n_items) for _ in range(n_items)]
        means.append(sum(diffs[i] for i in idx) / n_items)
    means.sort()
    return {"mean_diff": sum(diffs) / n_items,
            "ci95": [means[int(0.025 * (n - 1))], means[int(0.975 * (n - 1))]]}


def exact_mcnemar(b: int, c: int) -> float:
    """Two-sided exact binomial p for discordant pairs (b, c)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


def screen_eval(pred_path: Path, vision_only_path: Path | None = None) -> dict:
    inputs = {x["item_id"]: x for x in load_jsonl(PILOT / "glimmer_screen_inputs.jsonl")}
    refs_all = load_json(PILOT / "glimmer_screen_references.json", {})
    screens = load_json(PRIOR / "stage2" / "data" / "real_screens.json")
    stage2_refs = load_json(PRIOR / "stage2" / "data" / "reference_screens.json")
    old = load_json(PRIOR / "stage2" / "results" / "ocr_old_rapidocr123.json", {})
    modern = load_json(PRIOR / "stage2" / "results" / "ocr_modern_rapidocr310.json", {})
    stage2_frozen = load_json(PRIOR / "stage2" / "results" / "real_eval.json", {})

    def ocr_map(data):
        files = data.get("files", data) if isinstance(data, dict) else {}
        out = {}
        for sid, v in files.items():
            if isinstance(v, dict) and "lines" in v:
                out[sid] = v["lines"]
        return out

    old_map, modern_map = ocr_map(old), ocr_map(modern)
    test_screens = [s for s in screens if s["split"] == "test"]
    evidence = {}
    for s in screens:
        sid = s["screen_id"]
        parts = [stage2_refs[sid]["reference_text"]]
        for m in (old_map, modern_map):
            if sid in m:
                parts.append(concat_lines(m[sid]))
        evidence[sid] = "\n".join(parts)

    def preds_from(path: Path):
        preds, raw_by = {}, {}
        for r in load_jsonl(path):
            iid = r["item_id"]
            if not iid.startswith("screen:"):
                continue
            sid = iid.split(":", 1)[1]
            parsed = r.get("parsed")
            raw_by[sid] = r
            if not isinstance(parsed, dict):
                preds[sid] = {}
                continue
            pts = parsed.get("important_points") or []
            if isinstance(pts, str):
                pts = [pts]
            if not isinstance(pts, list):
                pts = []
            pts = [str(x).strip() for x in pts if str(x).strip()][:4]
            preds[sid] = {
                "category": parsed.get("category"),
                "source": parsed.get("source"),
                "title": parsed.get("title"),
                "important_points": pts,
                "uncertain": bool(parsed.get("uncertain", True)),
                "latency_ms": (r.get("elapsed_s") or 0.0) * 1000.0,
            }
        return preds, raw_by

    preds, raw_by = preds_from(pred_path)
    ev = evaluate_predictions(preds, test_screens, stage2_refs, evidence, "glimmer_screen_test")
    ev["parse_errors"] = sum(1 for sid in [s["screen_id"] for s in test_screens] if (raw_by.get(sid, {}).get("parsed") is None) if sid in raw_by)
    ev["n_missing_predictions"] = sum(1 for s in test_screens if s["screen_id"] not in preds)
    ev["n_available_predictions"] = sum(1 for s in test_screens if s["screen_id"] in preds)
    ev["matched_screen_ids"] = sorted(preds)

    # Matched frozen baseline C and Qwen3-VL-2B items
    def frozen_items(key):
        m = (stage2_frozen.get("methods") or {}).get(key) or {}
        return {it["screen_id"]: it for it in (m.get("items") or [])}

    frozen_c = frozen_items("C_ax_ocr_title_rules")
    frozen_d2b = frozen_items("D_vlm_teacher:teacher_qwen3vl_2b")
    our_items = {it["screen_id"]: it for it in ev["items"]}

    comparisons = {}
    for name, base in [("C_ax_ocr_title_rules", frozen_c), ("D_vlm_teacher_qwen3vl_2b", frozen_d2b)]:
        ids = sorted(set(our_items) & set(base))
        if not ids:
            comparisons[name] = {"n_matched": 0}
            continue
        comp = {"n_matched": len(ids), "n_base_total": len(base), "n_ours_total": len(our_items)}
        for key in ["category_correct", "attribution_correct", "title_correct"]:
            a = [float(our_items[i][key]) for i in ids]
            b = [float(base[i][key]) for i in ids]
            b_c = sum(1 for i in ids if our_items[i][key] and not base[i][key])
            c_b = sum(1 for i in ids if base[i][key] and not our_items[i][key])
            comp[key] = {
                "ours": sum(a) / len(a), "baseline": sum(b) / len(b),
                "diff": sum(a) / len(a) - sum(b) / len(b),
                "bootstrap": bootstrap_diff(a, b),
                "mcnemar_discordant": [b_c, c_b], "mcnemar_p": exact_mcnemar(b_c, c_b),
            }
        for key in ["important_coverage", "mean_unsupported_token_rate", "point_grounded_rate"]:
            av = [our_items[i][key] for i in ids if our_items[i].get(key) is not None]
            bv = [base[i][key] for i in ids if base[i].get(key) is not None]
            kk = sorted(set(i for i in ids if our_items[i].get(key) is not None and base[i].get(key) is not None))
            a = [our_items[i][key] for i in kk]
            b = [base[i][key] for i in kk]
            comp[key] = {
                "ours": sum(a) / len(a) if a else None,
                "baseline": sum(b) / len(b) if b else None,
                "diff": (sum(a) / len(a) - sum(b) / len(b)) if a and b else None,
                "n": len(kk),
                "bootstrap": bootstrap_diff(a, b) if a and b else None,
            }
        comparisons[name] = comp

    glimmer_summary = dict(ev["overall"])
    glimmer_summary.update({
        "parse_errors": ev["parse_errors"],
        "n_missing_predictions": ev["n_missing_predictions"],
        "n_available_predictions": ev["n_available_predictions"],
    })
    out = {
        "schema": "engawa_glimmer_screen_eval_v1",
        "split": "test",
        "n_test": len(test_screens),
        "label_provenance": "Stage 2 DOM-derived weak reference, not human GT; baseline frozen from prior commit 57f0497",
        "glimmer": glimmer_summary,
        "by_category": ev["by_category"],
        "by_language": ev["by_language"],
        "by_split": ev["by_split"],
        "glimmer_items": ev["items"],
        "matched_comparisons": comparisons,
        "result_file": str(pred_path),
        "result_file_sha256": hashlib.sha256(pred_path.read_bytes()).hexdigest(),
    }
    if vision_only_path and vision_only_path.exists():
        vp, vraw = preds_from(vision_only_path)
        vev = evaluate_predictions(vp, test_screens, stage2_refs, evidence, "glimmer_screen_vision_only")
        ids = sorted(set(it["screen_id"] for it in vev["items"]) & set(our_items))
        out["vision_only_ablation"] = {
            "n": len(vev["items"]),
            "n_parse_errors": sum(1 for sid in [s["screen_id"] for s in test_screens] if sid in vraw and vraw[sid].get("parsed") is None),
            "overall": vev["overall"],
            "by_category": vev["by_category"],
            "by_language": vev["by_language"],
            "comparison_vs_full_on_common_ids": {
                "n": len(ids),
                "category": bootstrap_diff([float(our_items[i]["category_correct"]) for i in ids],
                                           [float(next(x for x in vev["items"] if x["screen_id"] == i)["category_correct"]) for i in ids]),
                "title": bootstrap_diff([float(our_items[i]["title_correct"]) for i in ids],
                                        [float(next(x for x in vev["items"] if x["screen_id"] == i)["title_correct"]) for i in ids]),
                "important_coverage": bootstrap_diff([float(our_items[i]["important_coverage"] or 0) for i in ids],
                                                     [float(next(x for x in vev["items"] if x["screen_id"] == i)["important_coverage"] or 0) for i in ids]),
            },
        }
    return out


# ---------------- Stage 15 token functions (copied equivalently from frozen prior source) ----------------
STOP = set("""
a an the and or but if then else of to in on at for with from by as is are was were be been being this that these those it its
we you they he she i me my our your their them us not no do does did have has had will would can could should may might must
about into over after before between under above again more most some any all each other such only own same so than too very
just also there here when where why how what which who whom whose how's what's it's i'm we're you're they're he's she's
will not n't 's 're 've 'll 'd 'm about around near says said say saying explained explain explains explain? speaker video
clip segment segment? select best answer question context current right now earlier previous time seconds sec t
u.s. usa one two three four five six seven eight nine ten first second third
skip to main content menu navigation search hotkey follow followers post posts reply replies repost likes
wikipedia jump article talk read edit view history tools from today
""".split())
UI = set("""
skip content main menu navigation hotkey follow followers following post posts reply replies repost boost like likes
mastodon twitter embed tweet twitter's replies copy link read more show more hidden show less image media
wikipedia jump navigation search personal tools pages containing sidebar interaction help learn contribute
home random nearby log in donate create account toggle limited content
""".split())
LABEL_TASKS = {"fact_vs_opinion", "thread_relation"}
ATTR_TASKS = {"attribution", "reply_or_quote_target", "cross_article_related"}
CLASSIFICATION_TASKS = {"fact_vs_opinion", "thread_relation", "odd_one_out"}


def norm(s):
    s = unicodedata.normalize("NFKC", str(s or "")).lower()
    return re.sub(r"\s+", " ", s).strip()


def tokens(text):
    text = norm(text)
    out = []
    for w in re.findall(r"[a-z0-9][a-z0-9'_-]{0,}", text):
        w = w.strip("'_-")
        if len(w) >= 2 and w not in STOP:
            out.append(w)
    for run in re.findall(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]+", text):
        if len(run) == 1:
            out.append(run)
        else:
            for i in range(len(run) - 1):
                bg = run[i:i + 2]
                if bg not in STOP:
                    out.append(bg)
    return [t for t in out if t not in UI]


def content_tokens(text):
    return [t for t in tokens(text) if not t.isdigit() and len(t) >= 2]


def eval_video_item(item: dict, pred: dict) -> dict:
    task = item["task"]
    unans = bool(item.get("expected_abstain")) or task.startswith("unanswerable")
    abstain = bool(pred.get("abstain"))
    ans = str(pred.get("answer") or "").strip()
    ev_ids = set(pred.get("evidence_ids") or [])
    gold_ids = set(item.get("gold_evidence_ids") or [])
    gtoks = item.get("gold_answer_tokens") or []
    out = {"qid": item["qid"], "task": task, "unans": unans, "abstain": abstain}
    if unans:
        out["abstain_correct"] = abstain
        out["hallucinated"] = (not abstain) and bool(ans)
        return out
    if abstain:
        out.update({"answer_correct": False, "evidence_correct": False, "attr_correct": False,
                    "token_coverage": 0.0, "over_abstain": True})
        return out
    out["over_abstain"] = False
    ps = set(content_tokens(ans))
    cov = sum(1 for t in gtoks if t in ps) / max(1, len(gtoks)) if gtoks else 0.0
    if task == "odd_one_out":
        answer_ok = bool(ev_ids & gold_ids)
    else:
        answer_ok = cov >= 0.5
    evidence_ok = bool(ev_ids & gold_ids) if gold_ids else True
    attr_ok = bool(answer_ok and evidence_ok) if task in ATTR_TASKS else evidence_ok
    out.update({"answer_correct": bool(answer_ok), "evidence_correct": bool(evidence_ok),
                "attr_correct": bool(attr_ok), "token_coverage": float(cov), "token_coverage_full": float(cov if task != "odd_one_out" else (1.0 if answer_ok else 0.0))})
    return out


def aggregate_video(records: list[dict]) -> dict:
    ans = [r for r in records if not r["unans"]]
    un = [r for r in records if r["unans"]]
    by_task = defaultdict(list)
    for r in ans:
        by_task[r["task"]].append(r)
    return {
        "n_items": len(records), "n_answerable": len(ans), "n_unanswerable": len(un),
        "answer_accuracy": sum(r["answer_correct"] for r in ans) / len(ans) if ans else None,
        "evidence_accuracy": sum(r["evidence_correct"] for r in ans) / len(ans) if ans else None,
        "attr_accuracy": sum(r["attr_correct"] for r in ans) / len(ans) if ans else None,
        "important_coverage": sum(r["token_coverage"] for r in ans) / len(ans) if ans else None,
        "abstention_recall_unanswerable": sum(r["abstain_correct"] for r in un) / len(un) if un else None,
        "hallucination_rate_unanswerable": sum(r["hallucinated"] for r in un) / len(un) if un else None,
        "over_abstention_rate": sum(1 for r in ans if r["abstain"]) / len(ans) if ans else None,
        "by_task_answer_acc": {t: sum(r["answer_correct"] for r in rs) / len(rs) for t, rs in sorted(by_task.items())},
        "by_task_n": {t: len(rs) for t, rs in sorted(by_task.items())},
    }


def video_eval(pred_path: Path) -> dict:
    inputs = {x["item_id"]: x for x in load_jsonl(PILOT / "glimmer_video_inputs.jsonl")}
    refs = load_json(PILOT / "glimmer_video_references.json", {})
    preds = {r["item_id"]: r for r in load_jsonl(pred_path)}
    records, item_rows, details = [], [], []
    for iid, pr in preds.items():
        if iid not in inputs or iid not in refs:
            continue
        parsed = pr.get("parsed")
        pred = parsed if isinstance(parsed, dict) else {"abstain": True, "answer": "", "evidence_ids": []}
        item = dict(refs[iid])
        item["query"] = inputs[iid].get("query")
        rec = eval_video_item(item, pred)
        rec["parse_error"] = not isinstance(parsed, dict)
        records.append(rec)
        item_rows.append({"item_id": iid, "video_id": item.get("video_id"), "task": item["task"], "split": "test"})
    overall = aggregate_video(records)
    by_task = {}
    for t in sorted({r["task"] for r in records}):
        by_task[t] = aggregate_video([r for r in records if r["task"] == t])
    by_video = {}
    for v in sorted({x["video_id"] for x in inputs.values()}):
        ids = {i for i, x in inputs.items() if x["video_id"] == v}
        by_video[v] = aggregate_video([r for r in records if r["qid"] in ids])

    # Compare to Stage 15 frozen method records on the same qids
    frozen = load_json(PRIOR / "stage15" / "results" / "eval_video.json", {})
    qids = {r["qid"] for r in records}
    comparisons = {}
    for method, mobj in (frozen.get("methods") or {}).items():
        recs = [r for r in (mobj.get("records") or []) if r.get("qid") in qids]
        if not recs:
            continue
        # map Stage 15 record fields into our aggregator format
        mapped = []
        for r in recs:
            unans = bool(r.get("unans"))
            if unans:
                mapped.append({"qid": r["qid"], "task": r["task"], "unans": True,
                               "abstain": bool(r.get("abstain")), "abstain_correct": bool(r.get("abstain_correct")),
                               "hallucinated": bool(r.get("hallucinated"))})
            else:
                mapped.append({"qid": r["qid"], "task": r["task"], "unans": False,
                               "abstain": bool(r.get("abstain")), "answer_correct": bool(r.get("answer_correct")),
                               "evidence_correct": bool(r.get("evidence_correct")), "attr_correct": bool(r.get("attr_correct")),
                               "token_coverage": float(r.get("token_coverage") or 0.0), "over_abstain": bool(r.get("over_abstain"))})
        comparisons[f"stage15_{method}_same_qids"] = {"n_matched": len(mapped), **aggregate_video(mapped)}
    matched_ids = sorted(set(r["qid"] for r in records))
    return {
        "schema": "engawa_glimmer_video_eval_v1",
        "split": "test",
        "n_items": len(records),
        "label_provenance": "Stage 15 weak reference (ASR timestamps/keyframe captions); not human GT; future masked strictly at input build",
        "overall": overall,
        "by_task": by_task,
        "by_video": by_video,
        "matched_stage15_methods": comparisons,
        "per_item": records,
        "result_file": str(pred_path),
        "result_file_sha256": hashlib.sha256(pred_path.read_bytes()).hexdigest(),
        "input_usage": {
            "frame_mode": "ordered 1-fps keyframes at t<=cutoff + timestamped ASR subtitles; no native video/audio/OCR",
            "n_items_with_parse_error": sum(1 for r in records if r.get("parse_error")),
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=["screen", "video"], required=True)
    ap.add_argument("--predictions", required=True)
    ap.add_argument("--vision-only", default=None)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    out = screen_eval(Path(args.predictions), Path(args.vision_only) if args.vision_only else None) if args.kind == "screen" else video_eval(Path(args.predictions))
    outp = Path(args.output)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k not in ("glimmer_items", "per_item", "glimmer")}, ensure_ascii=False, indent=2)[:5000])
    if args.kind == "screen":
        print(json.dumps(out["glimmer"], ensure_ascii=False, indent=2)[:3000])


if __name__ == "__main__":
    main()

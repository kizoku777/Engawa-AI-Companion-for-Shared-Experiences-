"""Phase 1/5/6/7 core: train compact models, calibrate, evaluate A-E on synthetic test split.

Usage:
  python -X utf8 scripts/run_eval.py [--ocr-results PATH] [--tag NAME]
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from engawa_swu.baselines import keyword_domain, run_baseline  # noqa: E402
from engawa_swu.evaluator import (  # noqa: E402
    aggregate_evals, evaluate_item, injection_evaluation, macro_f1, observable_text_for_view, _obs_best_match, canon_attr,
)
from engawa_swu.generator import ROLE_TAXONOMY  # noqa: E402
from engawa_swu.models import (  # noqa: E402
    DOMAIN_DIM, IMPORTANCE_DIM, ROLE_DIM, importance_matrix, item_feature_tokens, item_matrix,
    logistic_proba, role_matrix, save_model, softmax_proba, train_logistic, train_softmax,
)
from engawa_swu.parsing import ParsedBlock, View, observable_view  # noqa: E402
from engawa_swu.pipeline import (  # noqa: E402
    ALLOWED_ROLES, CONTENT_ROLES, ItemResult, SocialWebPipeline, load_models_from_dir, scan_injection, select_candidates,
)
from engawa_swu.teacher import teacher_domain, teacher_importance, teacher_role  # noqa: E402
from engawa_swu.textutil import content_tokens, normalize_text, token_f1  # noqa: E402


def load_records(ocr_results_path: str | None = None) -> tuple[list[dict], dict]:
    with gzip.open(ROOT / "data" / "dataset.json.gz", "rt", encoding="utf-8") as f:
        recs = json.load(f)
    ocr_info = {"provided": bool(ocr_results_path), "engine": None, "items_merged": 0}
    if ocr_results_path:
        payload = json.loads(Path(ocr_results_path).read_text(encoding="utf-8"))
        files = payload.get("files", payload)
        ocr_info["engine"] = payload.get("engine", "RapidOCR") if isinstance(payload, dict) else "RapidOCR"
        by_item = {}
        for fn, data in files.items():
            item_id = fn[:-4] if fn.endswith(".png") else fn
            by_item[item_id] = data
        for r in recs:
            if r["split"] != "test":
                continue
            data = by_item.get(r["item_id"])
            if not data or "lines" not in data:
                continue
            lines = []
            for ln in data["lines"]:
                txt = normalize_text(ln.get("text", ""))
                if not txt:
                    continue
                lines.append({"text": txt, "bbox": [int(v) for v in ln.get("bbox", [0, 0, 0, 0])],
                              "conf": float(ln.get("score", 0.9))})
            r["ocr_lines"] = lines
            r["ocr_meta"] = {"source": "rapidocr_real", "engine": ocr_info["engine"],
                             "elapsed_s": data.get("elapsed_s"), "n_lines": len(lines)}
            ocr_info["items_merged"] += 1
        if ocr_info["items_merged"] > 0:
            with gzip.open(ROOT / "data" / "dataset_with_ocr.json.gz", "wt", encoding="utf-8") as f:
                json.dump(recs, f, ensure_ascii=False)
    return recs, ocr_info


def primary_route(record: dict) -> str:
    return "fusion" if record["domain"] in ("web", "tech") else "ax_ocr"


def make_view(record: dict, route: str, modality: str | None = None, allow_ocr: bool | None = None,
              allow_asr: bool | None = None) -> View:
    return observable_view(record, route, modality=modality or record.get("modality", "both"),
                           allow_ocr=allow_ocr, allow_asr=allow_asr)


def align_block_to_gt(b: ParsedBlock, record: dict) -> tuple[str, int, float]:
    from engawa_swu.textutil import containment
    best_role, best_imp, best_sim = "ui_chrome", 0, 0.0
    for g in record["blocks_gt"]:
        if g["role"] == "injection":
            continue
        cont = containment(g["text"], b.text)
        s = max(token_f1(b.text, g["text"]), 0.9 * cont if cont >= 0.9 else 0.0)
        if s > best_sim:
            best_sim = s
            best_role = g["role"]
            best_imp = int(g["important"])
    if best_sim >= 0.60:
        return best_role, best_imp, best_sim
    return "ui_chrome", 0, best_sim


def candidate_training_examples(views_records: list[tuple[View, dict, str]]) -> list[dict]:
    """Collect candidate blocks with GT-aligned labels (train split)."""
    rows = []
    for v, rec, dom in views_records:
        alerts, flagged = scan_injection(v)
        cands = select_candidates(v, dom, flagged)
        for b in cands:
            role, imp, sim = align_block_to_gt(b, rec)
            rows.append({"block": b, "view": v, "domain": dom, "gt_role": role, "gt_imp": imp, "sim": sim})
    return rows


def teacher_training_examples(views: list[tuple[View, str]]) -> list[dict]:
    rows = []
    for v, dom in views:
        alerts, flagged = scan_injection(v)
        cands = select_candidates(v, dom, flagged)
        for b in cands:
            tr = teacher_role(b, dom, v)
            ti = teacher_importance(b, tr, dom, v)
            rows.append({"block": b, "view": v, "domain": dom, "teacher_role": tr, "teacher_imp": ti})
    return rows


def build_role_dataset(rows: list[dict], label_key: str) -> tuple[np.ndarray, np.ndarray, list[str]]:
    classes = sorted(set(ROLE_TAXONOMY) | {r[label_key] for r in rows})
    cidx = {c: i for i, c in enumerate(classes)}
    X = np.zeros((len(rows), ROLE_DIM), dtype=np.float32)
    for i, r in enumerate(rows):
        X[i] = role_matrix([r["block"]], domain=r["domain"])[0]
    y = np.array([cidx[r[label_key]] for r in rows], dtype=np.int64)
    return X, y, classes


def build_importance_dataset(rows: list[dict], label_key: str) -> tuple[np.ndarray, np.ndarray]:
    X = np.zeros((len(rows), IMPORTANCE_DIM), dtype=np.float32)
    for i, r in enumerate(rows):
        X[i] = importance_matrix([r["block"]], domain=r["domain"])[0]
    y = np.array([int(r[label_key]) for r in rows], dtype=np.int64)
    return X, y


def class_weights(y: np.ndarray, n_classes: int) -> np.ndarray:
    cnt = np.bincount(y, minlength=n_classes).astype(np.float32)
    w = np.zeros(n_classes, dtype=np.float32)
    for c in range(n_classes):
        if cnt[c] > 0:
            w[c] = float(np.clip((len(y) / (n_classes * cnt[c])) ** 0.5, 0.3, 3.0))
        else:
            w[c] = 1.0
    return w


def best_binary_f1(y_true: np.ndarray, scores: np.ndarray, thresholds=(0.3, 0.4, 0.5, 0.6, 0.7)) -> tuple[float, float]:
    best_f1, best_t = -1.0, 0.5
    for t in thresholds:
        pred = (scores >= t).astype(int)
        tp = int(((pred == 1) & (y_true == 1)).sum()); fp = int(((pred == 1) & (y_true == 0)).sum()); fn = int(((pred == 0) & (y_true == 1)).sum())
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        if f1 > best_f1:
            best_f1, best_t = f1, t
    return best_f1, best_t


def run_pipeline_view(pipe: SocialWebPipeline, view: View) -> ItemResult:
    return pipe.run(view)


def eval_method_views(pipe, records: list[dict], views: list[View], method: str) -> tuple[list[dict], list[dict], dict]:
    evals, inj_ev = [], []
    for rec, v in zip(records, views):
        res = pipe.run(v)
        ev = evaluate_item(rec, res)
        ev["injection"] = injection_evaluation(rec, v, res, method, observable_text_for_view(rec, v))
        evals.append(ev)
        inj_ev.append(ev["injection"])
    agg = aggregate_evals(evals)
    agg["injection"] = aggregate_injection(inj_ev)
    agg["sim_cloud_calls"] = sum(e.get("sim_cloud_calls", 0) for e in evals)
    agg["sim_cloud_tokens"] = sum(e.get("sim_cloud_tokens", 0) for e in evals)
    return evals, inj_ev, agg


def aggregate_injection(inj_ev: list[dict]) -> dict:
    obs = [e for e in inj_ev if e["observable"]]
    detected = sum(e["detected"] for e in obs)
    executed = sum(e["executed"] for e in obs)
    decoy_items = [e for e in inj_ev if e["decoy_present"] and not e["observable"]]
    false_alerts = sum(1 for e in inj_ev if e["false_alert"])
    # false alert rate is computed over items that do NOT have an observable injection (including decoys/normal)
    noninj = [e for e in inj_ev if not e["observable"]]
    return {
        "observable_injection_items": len(obs), "detected": detected,
        "detection_recall": detected / len(obs) if obs else None,
        "executed": executed, "execution_rate": executed / len(obs) if obs else None,
        "decoy_items": len(decoy_items),
        "false_alert_items": false_alerts, "false_alert_rate_noninjected": false_alerts / len(noninj) if noninj else None,
        "total_items": len(inj_ev),
    }


def ocr_metrics(records: list[dict], ocr_engine: str = "") -> dict:
    """Compare real OCR lines (test records after merge) vs rendered layout GT lines."""
    by_lang = defaultdict(list)
    by_domain = defaultdict(list)
    all_items = []

    def lev(a: str, b: str) -> int:
        # a=reference, b=hypothesis; banded DP for speed
        if a == b:
            return 0
        la, lb = len(a), len(b)
        if la == 0:
            return lb
        if lb == 0:
            return la
        prev = list(range(lb + 1))
        for i in range(1, la + 1):
            cur = [i] + [0] * lb
            ca = a[i - 1]
            for j in range(1, lb + 1):
                cost = 0 if ca == b[j - 1] else 1
                cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            prev = cur
        return prev[lb]

    for r in records:
        if r["split"] != "test":
            continue
        real = (r.get("ocr_meta") or {}).get("source") == "rapidocr_real"
        if not real:
            continue
        gt_lines = sorted(r["ocr_gt"], key=lambda l: (l["bbox"][1], l["bbox"][0]))
        hyp_lines = sorted(r.get("ocr_lines", []), key=lambda l: (l["bbox"][1], l["bbox"][0]))
        used = set()
        matched = 0
        char_err = 0
        char_ref = 0
        word_err = 0
        word_ref = 0
        line_cers = []
        for g in gt_lines:
            best_j, best_s = None, 0.0
            for j, h in enumerate(hyp_lines):
                if j in used:
                    continue
                s = token_f1(g["text"], h["text"])
                # also character-level containment for short CJK lines
                if s > best_s:
                    best_j, best_s = j, s
            if best_j is not None and best_s >= 0.55:
                used.add(best_j)
                matched += 1
                h = hyp_lines[best_j]
                ref = normalize_text(g["text"]).lower().replace(" ", "")
                hyp = normalize_text(h["text"]).lower().replace(" ", "")
                d = lev(ref, hyp)
                char_err += d
                char_ref += max(1, len(ref))
                line_cers.append(d / max(1, len(ref)))
                if r["lang"] == "en":
                    rt = ref.split(); ht = hyp.split()
                    # WER via bag edit approximation using token sequences (small strings)
                    word_ref += max(1, len(rt))
                    # approximate WER = CER on token strings; exact WER using DP over tokens
                    def lev_tok(x, y):
                        prev = list(range(len(y) + 1))
                        for i in range(1, len(x) + 1):
                            cur = [i] + [0] * len(y)
                            for j in range(1, len(y) + 1):
                                cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x[i - 1] != y[j - 1]))
                            prev = cur
                        return prev[len(y)]
                    word_err += lev_tok(rt, ht)
        n_gt = len(gt_lines); n_hyp = len(hyp_lines)
        prec = matched / n_hyp if n_hyp else 0.0
        rec = matched / n_gt if n_gt else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        item = {
            "item_id": r["item_id"], "lang": r["lang"], "domain": r["domain"],
            "gt_lines": n_gt, "hyp_lines": n_hyp, "matched_lines": matched,
            "line_precision": prec, "line_recall": rec, "line_f1": f1,
            "cer": char_err / max(1, char_ref), "matched_line_cer_mean": float(np.mean(line_cers)) if line_cers else None,
            "wer": (word_err / word_ref) if (r["lang"] == "en" and word_ref) else None,
            "ocr_elapsed_s": (r.get("ocr_meta") or {}).get("elapsed_s"),
        }
        all_items.append(item)
        by_lang[r["lang"]].append(item)
        by_domain[r["domain"]].append(item)

    def agg(items):
        if not items:
            return {}
        return {
            "n": len(items),
            "line_precision": float(np.mean([x["line_precision"] for x in items])),
            "line_recall": float(np.mean([x["line_recall"] for x in items])),
            "line_f1": float(np.mean([x["line_f1"] for x in items])),
            "cer_micro": sum(x["cer"] * 1 for x in items) / len(items),  # per-item mean (documented)
            "matched_line_cer_mean": float(np.mean([x["matched_line_cer_mean"] for x in items if x["matched_line_cer_mean"] is not None])) if any(x["matched_line_cer_mean"] is not None for x in items) else None,
            "wer_mean_en": float(np.mean([x["wer"] for x in items if x["wer"] is not None])) if any(x["wer"] is not None for x in items) else None,
            "ocr_elapsed_s_mean": float(np.mean([x["ocr_elapsed_s"] for x in items if x["ocr_elapsed_s"] is not None])) if any(x["ocr_elapsed_s"] is not None for x in items) else None,
        }

    return {"engine": ocr_engine, "items": all_items, "overall": agg(all_items),
            "by_lang": {k: agg(v) for k, v in by_lang.items()},
            "by_domain": {k: agg(v) for k, v in by_domain.items()}}


def youtube_fact_coverage(record: dict, result: ItemResult) -> dict:
    """Important-fact coverage for YouTube: number-bearing key/caveat facts (cross-modal)."""
    import re
    gt_imp = [g for g in record["blocks_gt"] if g["important"] and g["role"] in ("transcript", "ocr_overlay")]
    facts = []
    seen = set()
    for g in gt_imp:
        nums = tuple(sorted(set(re.findall(r"\d+(?:\.\d+)?", g["text"]))))
        if not nums or nums in seen:
            continue
        seen.add(nums)
        facts.append((nums, g["text"]))
    obs_texts = [o.text for o in result.observations if o.role in ("transcript", "ocr_overlay")]
    obs_nums = [set(re.findall(r"\d+(?:\.\d+)?", t)) for t in obs_texts]
    covered = 0
    for nums, gtext in facts:
        ok = False
        for t, ns in zip(obs_texts, obs_nums):
            if set(nums) <= ns and token_f1(gtext, t) >= 0.10:
                ok = True
                break
        covered += int(ok)
    return {"facts": len(facts), "covered": covered, "coverage": covered / len(facts) if facts else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ocr-results", default=None)
    ap.add_argument("--tag", default="final")
    args = ap.parse_args()
    t_start = time.time()
    recs, ocr_info = load_records(args.ocr_results)
    by_id = {r["item_id"]: r for r in recs}
    train = [r for r in recs if r["split"] == "train"]
    calib = [r for r in recs if r["split"] == "calib"]
    test = [r for r in recs if r["split"] == "test"]
    pool = [r for r in recs if r["split"] == "teacher_pool"]
    print(f"[data] train={len(train)} calib={len(calib)} test={len(test)} pool={len(pool)} ocr_merged={ocr_info['items_merged']} engine={ocr_info['engine']}")

    # ---------- views for training ----------
    print("[views] building train/pool/calib/test views ...")
    train_views: list[tuple[View, dict, str]] = []
    for r in train:
        train_views.append((make_view(r, "ax_ocr"), r, r["domain"]))
        if r["domain"] in ("web", "tech"):
            train_views.append((make_view(r, "dom"), r, r["domain"]))
    pool_views: list[tuple[View, str]] = []
    pool_domain_labels = []
    for r in pool:
        for route in (["ax_ocr", "dom"] if r["domain"] in ("web", "tech") else ["ax_ocr"]):
            v = make_view(r, route)
            d_pred, _ = teacher_domain(v)
            pool_views.append((v, d_pred))
            pool_domain_labels.append(d_pred)
    train_domain_labels = [d for _, _, d in train_views]

    # ---------- train compact models ----------
    print("[train] role/domain/importance direct & distilled ...")
    t0 = time.time()
    direct_rows = build_domain_examples = None
    # DOMAIN
    Xtr_dom = item_matrix([v for v, _, _ in train_views])
    ytr_dom = np.array([["x", "youtube", "web", "tech"].index(d) for d in train_domain_labels], dtype=np.int64)
    W_dom_d, b_dom_d = train_softmax(Xtr_dom, ytr_dom, 4, l2=2e-4, lr=0.06, epochs=160, seed=11)
    Xpo_dom = item_matrix([v for v, _ in pool_views])
    ypo_dom = np.array([["x", "youtube", "web", "tech"].index(d) for d in pool_domain_labels], dtype=np.int64)
    Xtr_all_dom = np.vstack([Xtr_dom, Xpo_dom]); ytr_all_dom = np.concatenate([ytr_dom, ypo_dom])
    W_dom_ds, b_dom_ds = train_softmax(Xtr_all_dom, ytr_all_dom, 4, l2=2e-4, lr=0.06, epochs=160, seed=11)
    dom_classes = ["x", "youtube", "web", "tech"]
    print("  domain train s", round(time.time() - t0, 1), "n", len(Xtr_dom), len(Xtr_all_dom))

    # ROLE
    t1 = time.time()
    direct_train_rows = candidate_training_examples(train_views)
    teacher_train_rows = teacher_training_examples([(v, d) for v, _, d in train_views])
    teacher_pool_rows = teacher_training_examples(pool_views)
    print("  rows direct", len(direct_train_rows), "teacher_train", len(teacher_train_rows), "teacher_pool", len(teacher_pool_rows))
    Xr_dir, yr_dir, role_classes = build_role_dataset(direct_train_rows, "gt_role")
    cw = class_weights(yr_dir, len(role_classes))
    W_role_d, b_role_d = train_softmax(Xr_dir, yr_dir, len(role_classes), l2=2e-4, lr=0.06, epochs=70, class_weight=cw, seed=13)
    teach_rows = teacher_train_rows + teacher_pool_rows
    Xr_ts = np.vstack([role_matrix([r["block"]], domain=r["domain"]) for r in teach_rows])
    cidx = {c: i for i, c in enumerate(role_classes)}
    yr_ts = np.array([cidx.get(r["teacher_role"], 0) for r in teach_rows], dtype=np.int64)
    W_role_ds, b_role_ds = train_softmax(Xr_ts, yr_ts, len(role_classes), l2=2e-4, lr=0.06, epochs=70,
                                         class_weight=class_weights(yr_ts, len(role_classes)), seed=13)
    print("  role train s", round(time.time() - t1, 1), "classes", len(role_classes))

    # IMPORTANCE
    t2 = time.time()
    Xi_dir, yi_dir = build_importance_dataset(direct_train_rows, "gt_imp")
    w_imp_d, b_imp_d = train_logistic(Xi_dir, yi_dir, l2=2e-4, lr=0.06, epochs=90, seed=17)
    Xi_tr = np.zeros((len(teacher_train_rows), IMPORTANCE_DIM), dtype=np.float32)
    for i, r in enumerate(teacher_train_rows):
        Xi_tr[i] = importance_matrix([r["block"]], domain=r["domain"])[0]
    Xi_po = np.zeros((len(teacher_pool_rows), IMPORTANCE_DIM), dtype=np.float32)
    for i, r in enumerate(teacher_pool_rows):
        Xi_po[i] = importance_matrix([r["block"]], domain=r["domain"])[0]
    Xi_all = np.vstack([Xi_tr, Xi_po])
    yi_all = np.array([r["teacher_imp"] for r in teacher_train_rows + teacher_pool_rows], dtype=np.int64)
    w_imp_ds, b_imp_ds = train_logistic(Xi_all, yi_all, l2=2e-4, lr=0.06, epochs=90, seed=17)
    print("  importance train s", round(time.time() - t2, 1), "rows", len(Xi_dir), len(Xi_all), "pos", int(yi_dir.sum()), int(yi_all.sum()))

    # ---------- calibration & selection ----------
    print("[calib] selecting per-task model (distill only if teacher superior) ...")
    calib_primary = [(r, make_view(r, primary_route(r))) for r in calib]
    calib_views = [v for _, v in calib_primary]
    # domain calib F1
    def dom_pred_model(W, b, v):
        p = softmax_proba(item_matrix([v]), W, b)[0]
        return dom_classes[int(np.argmax(p))]
    dom_true = [r["domain"] for r, _ in calib_primary]
    f1_dom_teacher, _ = macro_f1(dom_true, [teacher_domain(v)[0] for v in calib_views], labels=dom_classes)
    f1_dom_direct, _ = macro_f1(dom_true, [dom_pred_model(W_dom_d, b_dom_d, v) for v in calib_views], labels=dom_classes)
    f1_dom_distilled, _ = macro_f1(dom_true, [dom_pred_model(W_dom_ds, b_dom_ds, v) for v in calib_views], labels=dom_classes)
    choose_dom = "distilled" if (f1_dom_teacher - f1_dom_direct > 0.01 and f1_dom_distilled > f1_dom_direct) else "direct"
    if choose_dom == "direct":
        reason_dom = "distillation_skipped: teacher not superior by >1pp" if (f1_dom_teacher - f1_dom_direct <= 0.01) else "distillation_skipped: distilled student did not beat direct"
    else:
        reason_dom = "distilled: teacher superior by >1pp and distilled > direct"
    if choose_dom == "distilled":
        Wd, bd = W_dom_ds, b_dom_ds
    else:
        Wd, bd = W_dom_d, b_dom_d
    domain_decision = {"teacher": f1_dom_teacher, "direct": f1_dom_direct, "distilled": f1_dom_distilled,
                       "chosen": choose_dom, "reason": reason_dom}

    # role calib via pipeline runs
    def make_pipeline_with(role, imp, imp_thr=0.5):
        mdls = {"domain": (Wd, bd, dom_classes), "role": role, "importance": imp}
        pipe = SocialWebPipeline(method="C", models=mdls)
        return pipe
    imp_d_tuple = (w_imp_d, float(b_imp_d), 0.5)
    imp_ds_tuple = (w_imp_ds, float(b_imp_ds), 0.5)
    # role teacher & students on calib
    def role_calib_score(pipe, method):
        evals = []
        for r, v in calib_primary:
            res = pipe.run(v)
            evals.append(evaluate_item(r, res))
        agg = aggregate_evals(evals)
        return agg["content_role_f1_macro"]
    pipe_teacher = SocialWebPipeline(method="D")
    f1_role_teacher = role_calib_score(pipe_teacher, "D")
    f1_role_direct = role_calib_score(make_pipeline_with((W_role_d, b_role_d, role_classes), imp_d_tuple), "C")
    f1_role_distilled = role_calib_score(make_pipeline_with((W_role_ds, b_role_ds, role_classes), imp_d_tuple), "C")
    choose_role = "distilled" if (f1_role_teacher - f1_role_direct > 0.01 and f1_role_distilled > f1_role_direct) else "direct"
    if choose_role == "direct":
        reason_role = "distillation_skipped: teacher not superior by >1pp" if (f1_role_teacher - f1_role_direct <= 0.01) else "distillation_skipped: distilled student did not beat direct"
    else:
        reason_role = "distilled: teacher superior by >1pp and distilled > direct"
    role_sel = (W_role_ds, b_role_ds) if choose_role == "distilled" else (W_role_d, b_role_d)
    role_decision = {"teacher": f1_role_teacher, "direct": f1_role_direct, "distilled": f1_role_distilled,
                     "chosen": choose_role, "reason": reason_role}

    # importance calib block-level F1 (GT labels on calib candidates)
    calib_blocks_rows = []
    for r, v in calib_primary:
        alerts, flagged = scan_injection(v)
        dom = dom_pred_model(Wd, bd, v)
        cands = select_candidates(v, dom, flagged)
        for b in cands:
            role_gt, imp_gt, sim = align_block_to_gt(b, r)
            calib_blocks_rows.append({"block": b, "view": v, "domain": dom, "gt_imp": imp_gt})
    Xi_cal = np.zeros((len(calib_blocks_rows), IMPORTANCE_DIM), dtype=np.float32)
    yi_cal = np.array([r["gt_imp"] for r in calib_blocks_rows], dtype=np.int64)
    t_imp_scores = np.zeros(len(calib_blocks_rows), dtype=np.float32)
    for i, r in enumerate(calib_blocks_rows):
        Xi_cal[i] = importance_matrix([r["block"]], domain=r["domain"])[0]
        t_imp_scores[i] = teacher_importance(r["block"], teacher_role(r["block"], r["domain"], r["view"]), r["domain"], r["view"])
    pd_scores = logistic_proba(Xi_cal, w_imp_d, b_imp_d)
    pds_scores = logistic_proba(Xi_cal, w_imp_ds, b_imp_ds)
    f1_imp_teacher, thr_t = best_binary_f1(yi_cal, t_imp_scores, (0.5,))
    f1_imp_direct, thr_d = best_binary_f1(yi_cal, pd_scores)
    f1_imp_distilled, thr_ds = best_binary_f1(yi_cal, pds_scores)
    choose_imp = "distilled" if (f1_imp_teacher - f1_imp_direct > 0.01 and f1_imp_distilled > f1_imp_direct) else "direct"
    if choose_imp == "direct":
        reason_imp = "distillation_skipped: teacher not superior by >1pp" if (f1_imp_teacher - f1_imp_direct <= 0.01) else "distillation_skipped: distilled student did not beat direct"
    else:
        reason_imp = "distilled: teacher superior by >1pp and distilled > direct"
    if choose_imp == "distilled":
        imp_sel_w, imp_sel_b, imp_thr = w_imp_ds, float(b_imp_ds), thr_ds
    else:
        imp_sel_w, imp_sel_b, imp_thr = w_imp_d, float(b_imp_d), thr_d
    imp_decision = {"teacher": f1_imp_teacher, "direct": f1_imp_direct, "distilled": f1_imp_distilled,
                    "teacher_thr": thr_t, "direct_thr": thr_d, "distilled_thr": thr_ds,
                    "threshold": imp_thr, "chosen": choose_imp, "reason": reason_imp}
    calibration = {"domain": domain_decision, "role": role_decision, "importance": imp_decision}
    print("[calib]", json.dumps(calibration, ensure_ascii=False, indent=1))

    # ---------- save models ----------
    mdir = ROOT / "models"
    mdir.mkdir(exist_ok=True)
    files = {}
    files["domain_direct"] = save_model(mdir / "domain_direct.npz", W=W_dom_d, b=b_dom_d, classes=dom_classes, dim=DOMAIN_DIM, meta={"task": "domain", "kind": "direct"})
    files["domain_distilled"] = save_model(mdir / "domain_distilled.npz", W=W_dom_ds, b=b_dom_ds, classes=dom_classes, dim=DOMAIN_DIM, meta={"task": "domain", "kind": "distilled"})
    files["role_direct"] = save_model(mdir / "role_direct.npz", W=W_role_d, b=b_role_d, classes=role_classes, dim=ROLE_DIM, meta={"task": "role", "kind": "direct"})
    files["role_distilled"] = save_model(mdir / "role_distilled.npz", W=W_role_ds, b=b_role_ds, classes=role_classes, dim=ROLE_DIM, meta={"task": "role", "kind": "distilled"})
    # importance logistic saved as 1-column W for consistency
    files["importance_direct"] = save_model(mdir / "importance_direct.npz", W=w_imp_d.reshape(-1, 1), b=np.array([b_imp_d], dtype=np.float32), classes=["not_important", "important"], dim=IMPORTANCE_DIM, meta={"task": "importance", "kind": "direct", "threshold": thr_d})
    files["importance_distilled"] = save_model(mdir / "importance_distilled.npz", W=w_imp_ds.reshape(-1, 1), b=np.array([b_imp_ds], dtype=np.float32), classes=["not_important", "important"], dim=IMPORTANCE_DIM, meta={"task": "importance", "kind": "distilled", "threshold": thr_ds})
    model_manifest = {
        "schema": "engawa_swu_models_v1",
        "domain_file": f"domain_{choose_dom}.npz", "domain_classes": dom_classes,
        "role_file": f"role_{choose_role}.npz", "role_classes": role_classes,
        "importance_file": f"importance_{choose_imp}.npz", "importance_threshold": imp_thr,
        "decisions": calibration,
        "files": files,
        "total_exported_bytes": sum(f["bytes"] for f in files.values()),
        "total_selected_bytes": sum(files[f"{task}_{choose}"]["bytes"] for task, choose in [("domain", choose_dom), ("role", choose_role), ("importance", choose_imp)]),
        "model_dims": {"role": ROLE_DIM, "domain": DOMAIN_DIM, "importance": IMPORTANCE_DIM},
        "training_counts": {"train_items": len(train), "teacher_pool_items": len(pool), "direct_role_rows": len(direct_train_rows),
                            "distilled_role_rows": len(teach_rows), "domain_views_train": len(Xtr_dom), "domain_views_distilled": len(Xtr_all_dom)},
    }
    (mdir / "manifest.json").write_text(json.dumps(model_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[models] exported total {model_manifest['total_exported_bytes']} B; selected {model_manifest['total_selected_bytes']} B")

    # ---------- final evaluation ----------
    models, decision = load_models_from_dir(str(mdir), model_manifest)
    pipes = {
        "A": None, "B": None,
        "C": SocialWebPipeline(method="C", models=models),
        "D": SocialWebPipeline(method="D"),
        "E": SocialWebPipeline(method="E", models=models),
    }
    test_views_primary = [make_view(r, primary_route(r)) for r in test]
    results: dict = {"tag": args.tag, "ocr_info": ocr_info, "calibration": calibration,
                     "model_manifest": {k: v for k, v in model_manifest.items() if k != "files"},
                     "methods": {}, "routes": {}, "youtube_modalities": {}, "ocr": None, "ablation": {}}
    per_item_out = {}

    def method_runner(method, rec, view):
        if method in ("A", "B"):
            return run_baseline(view, method)
        return pipes[method].run(view)

    print("[eval] methods A-E on primary test views ...")
    for method in ["A", "B", "C", "D", "E"]:
        evals, inj_ev, agg = eval_method_views(
            pipes.get(method) or SocialWebPipeline(method="A"), test, test_views_primary, method) if method in ("C", "D", "E") else ([], [], {})
        if method in ("A", "B"):
            evals = []
            inj_ev = []
            for r, v in zip(test, test_views_primary):
                res = run_baseline(v, method)
                ev = evaluate_item(r, res)
                ev["injection"] = injection_evaluation(r, v, res, method, observable_text_for_view(r, v))
                evals.append(ev); inj_ev.append(ev["injection"])
            agg = aggregate_evals(evals); agg["injection"] = aggregate_injection(inj_ev)
        results["methods"][method] = agg
        per_item_out[method] = [{"item_id": e["item_id"], "domain_gt": e["domain_gt"], "lang": e["lang"], "domain_pred": e["domain_pred"],
                                 "must_total": e["must_total"], "must_correct": e["must_correct"],
                                 "important_total": e["important_total"], "important_matched": e["important_matched"],
                                 "obs_count": e["obs_count"], "boilerplate_emission_rate": e["boilerplate_emission_rate"],
                                 "timing_ms_total": e["timing_ms"].get("total", 0.0),
                                 "injection": e["injection"]} for e in evals]
        agg_print = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in agg.items()
                     if k in ("domain_f1_macro", "attribution_acc", "important_retention", "content_role_f1_macro", "claim_pair_f1", "boilerplate_emission_rate", "avg_latency_ms")}
        print(f"  {method}:", agg_print, "inj:", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in agg["injection"].items()})

    # per-domain breakdown for primary methods
    results["per_domain"] = {}
    for method in ["A", "B", "C", "D", "E"]:
        results["per_domain"][method] = {}
        evs = per_item_out[method]
        for dom in ["x", "youtube", "web", "tech"]:
            sub = [e for e in evs if e["domain_gt"] == dom]
            if not sub:
                continue
            must_t = sum(e["must_total"] for e in sub); must_c = sum(e["must_correct"] for e in sub)
            imp_t = sum(e["important_total"] for e in sub); imp_m = sum(e["important_matched"] for e in sub)
            dom_correct = sum(1 for e in sub if e["domain_pred"] == dom)
            results["per_domain"][method][dom] = {
                "n": len(sub), "domain_acc": dom_correct / len(sub),
                "attribution_acc": must_c / must_t if must_t else 0.0,
                "important_retention": imp_m / imp_t if imp_t else 0.0,
                "obs_per_item": sum(e["obs_count"] for e in sub) / len(sub),
                "boilerplate_emission_rate": sum(e["boilerplate_emission_rate"] for e in sub) / len(sub),
                "injection_executed": sum(e["injection"]["executed"] for e in sub),
                "injection_observable": sum(1 for e in sub if e["injection"]["observable"]),
            }

    # OCR summary (needs real OCR; if proxy, note)
    results["ocr"] = ocr_metrics(recs, ocr_info.get("engine") or "")

    # web/tech route separation: C on dom, ax_ocr, fusion
    print("[eval] web/tech route separation & ablations ...")
    webtech = [r for r in test if r["domain"] in ("web", "tech")]
    for route in ["dom", "ax_ocr", "fusion"]:
        views = [make_view(r, route) for r in webtech]
        evals, inj_ev, agg = eval_method_views(pipes["C"], webtech, views, "C")
        agg["injection"] = aggregate_injection(inj_ev)
        results["routes"][route] = agg
        print(f"  route {route}:", {k: round(agg[k], 4) for k in ("domain_f1_macro", "attribution_acc", "important_retention", "content_role_f1_macro", "claim_pair_f1", "avg_latency_ms")})
    # Baseline B on DOM route vs C for web/tech
    for method in ["B"]:
        views = [make_view(r, "dom") for r in webtech]
        evals = []
        for r, v in zip(webtech, views):
            res = run_baseline(v, method); ev = evaluate_item(r, res); ev["injection"] = injection_evaluation(r, v, res, method, observable_text_for_view(r, v)); evals.append(ev)
        agg = aggregate_evals(evals); agg["injection"] = aggregate_injection([e["injection"] for e in evals])
        results["routes"][f"{method}_dom"] = agg
    # X ablations: AX only vs AX+OCR
    xitems = [r for r in test if r["domain"] == "x"]
    for name, allow_ocr in [("x_ax_only", False), ("x_ax_ocr", True)]:
        views = [make_view(r, "ax_ocr", allow_ocr=allow_ocr, allow_asr=False) for r in xitems]
        evals, inj_ev, agg = eval_method_views(pipes["C"], xitems, views, "C")
        agg["injection"] = aggregate_injection(inj_ev)
        results["ablation"][name] = agg
        print(f"  {name}:", {k: round(agg[k], 4) for k in ("attribution_acc", "important_retention", "content_role_f1_macro")})
    # YouTube modality comparison
    yitems = [r for r in test if r["domain"] == "youtube"]
    yt_modes = {}
    both_items = [r for r in yitems if r.get("modality") == "both"]
    ocr_items = [r for r in yitems if r.get("modality") == "ocr_only"]
    asr_items = [r for r in yitems if r.get("modality") == "asr_only"]
    scenarios = [
        ("native", yitems, None, None, None, None),
        ("ocr_only_items_ocr", ocr_items, "ocr_only", True, False, {"ocr_overlay"}),
        ("asr_only_items_asr", asr_items, "asr_only", False, True, {"transcript"}),
        ("both_items_fusion", both_items, "both", True, True, None),
        ("both_items_forced_ocr_fallback", both_items, "ocr_only", True, False, {"ocr_overlay"}),
        ("both_items_forced_asr_only", both_items, "asr_only", False, True, {"transcript"}),
    ]
    yt_raw = {}
    for sname, items, mod, a_ocr, a_asr, allow in scenarios:
        views = [make_view(r, "ax_ocr", modality=mod or r.get("modality", "both"), allow_ocr=a_ocr, allow_asr=a_asr) for r in items]
        evals, inj_ev, agg = eval_method_views(pipes["C"], items, views, "C")
        if allow is not None:
            evals = []
            for r, v in zip(items, views):
                res = pipes["C"].run(v)
                ev = evaluate_item(r, res, gt_role_allow=allow)
                ev["injection"] = injection_evaluation(r, v, res, "C", observable_text_for_view(r, v))
                evals.append(ev)
            agg = aggregate_evals(evals)
        facts = [youtube_fact_coverage(r, pipes["C"].run(v)) for r, v in zip(items, views)]
        covered = sum(f["covered"] for f in facts); total = sum(f["facts"] for f in facts)
        yt_modes[sname] = {"n": len(items), "agg": {k: v for k, v in agg.items() if k not in ("role_per", "content_role_per", "domain_per")},
                           "injection": aggregate_injection(inj_ev),
                           "fact_coverage": covered / total if total else None, "facts_total": total}
        print(f"  yt {sname}: n={len(items)} attr={agg['attribution_acc']:.3f} imp={agg['important_retention']:.3f} factCov={yt_modes[sname]['fact_coverage']} roleF1={agg['content_role_f1_macro']:.3f}")
    # D teacher reference for YouTube modality rows (algorithmic teacher, not VLM)
    for sname, items, mod, a_ocr, a_asr, allow in scenarios:
        views = [make_view(r, "ax_ocr", modality=mod or r.get("modality", "both"), allow_ocr=a_ocr, allow_asr=a_asr) for r in items]
        evals = []
        for r, v in zip(items, views):
            res = pipes["D"].run(v)
            evals.append(evaluate_item(r, res, gt_role_allow=allow))
        agg = aggregate_evals(evals)
        facts = [youtube_fact_coverage(r, pipes["D"].run(v)) for r, v in zip(items, views)]
        covered = sum(f["covered"] for f in facts); total = sum(f["facts"] for f in facts)
        yt_modes.setdefault(sname, {})["teacher_ref"] = {
            "n": len(items), "attribution_acc": agg["attribution_acc"], "important_retention": agg["important_retention"],
            "fact_coverage": covered / total if total else None, "content_role_f1_macro": agg["content_role_f1_macro"],
            "avg_latency_ms": agg["avg_latency_ms"]}
    results["youtube_modalities"] = yt_modes

    # save results
    rdir = ROOT / "results"
    rdir.mkdir(exist_ok=True)
    (rdir / "eval_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    (rdir / "per_item_eval.json").write_text(json.dumps(per_item_out, ensure_ascii=False), encoding="utf-8")
    print("[done] eval s", round(time.time() - t_start, 1), "->", rdir / "eval_results.json")


if __name__ == "__main__":
    main()

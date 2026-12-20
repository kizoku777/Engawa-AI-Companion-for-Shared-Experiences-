"""Phase 8: selective knowledge distillation on real screens from public teacher labels.

Only distills tasks where the teacher measurably beats the existing rule method on the calibration split.
GPU teacher outputs are used as labels; ground truth (DOM-derived) is used only for evaluation.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OLD_SRC = ROOT.parent / "social-web-understanding" / "src"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(OLD_SRC))
from stage2_eval import CAT_MAP, concat_lines, norm_cat, norm_compact, norm_space, ocr_tokens, rule_category  # noqa: E402

DATA = ROOT / "data"
RES = ROOT / "results"
MODELS = ROOT / "models"


def featurize(screen: dict, ocr_lines: list[dict], ax_text: str, dim=512) -> np.ndarray:
    v = np.zeros(dim + 18, dtype=np.float32)
    text = concat_lines(ocr_lines) + "\n" + ax_text
    toks = ocr_tokens(text)[:400]
    compact = norm_compact(text)
    g3 = [compact[i:i + 3] for i in range(min(max(0, len(compact) - 2), 400))]
    for tok in toks + g3:
        h = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest(), "big")
        v[h % dim] += 1.0 if ((h >> 63) & 1) else -1.0
    n = np.linalg.norm(v[:dim])
    if n > 0:
        v[:dim] /= n
    low = norm_space(text)
    kana = sum(1 for c in text if "\u3040" <= c <= "\u30ff")
    han = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
    latin = sum(1 for c in text if c.isascii() and c.isalpha())
    ln = max(1, len(text))
    dense = [
        len(text) / 1500.0, len(ocr_lines) / 50.0, len(ax_text) / 2000.0,
        len([w for w in low.split() if len(w) > 2]) / 300.0,
        1.0 if "@" in text else 0.0,
        sum(1 for k in ["youtube", "channels", "subscribe", "チャンネル", "視聴", "訂閱", "订阅", "觀看", "观看"] if k in low) / 4.0,
        sum(1 for k in ["wikipedia", "ウィキペディア", "維基百科", "维基百科", "arxiv", "doi", "abstract"] if k in low) / 4.0,
        kana / ln, han / ln, latin / ln,
        sum(c.isdigit() for c in text) / 100.0,
        1.0 if len(text) < 80 else 0.0,
    ]
    v[dim:dim + len(dense)] = dense
    return v


def train_linear(X, y, n_classes, epochs=250, lr=0.15, l2=1e-3, seed=7):
    rng = np.random.default_rng(seed)
    W = np.zeros((X.shape[1], n_classes), dtype=np.float32); b = np.zeros(n_classes, dtype=np.float32)
    Y = np.zeros((len(y), n_classes), dtype=np.float32); Y[np.arange(len(y)), y] = 1.0
    for ep in range(epochs):
        idx = rng.permutation(len(y))
        for start in range(0, len(y), 32):
            ib = idx[start:start + 32]
            z = X[ib] @ W + b
            z -= z.max(axis=1, keepdims=True)
            p = np.exp(z); p /= p.sum(axis=1, keepdims=True)
            g = (p - Y[ib]) / len(ib)
            W -= lr * (X[ib].T @ g + l2 * W); b -= lr * g.sum(axis=0)
    return W.astype(np.float32), b.astype(np.float32)


def train_logistic(X, y, epochs=250, lr=0.15, l2=1e-3, seed=9):
    rng = np.random.default_rng(seed)
    w = np.zeros(X.shape[1], dtype=np.float32); b = 0.0
    yy = y.astype(np.float32)
    for ep in range(epochs):
        idx = rng.permutation(len(y))
        for start in range(0, len(y), 32):
            ib = idx[start:start + 32]
            p = 1.0 / (1.0 + np.exp(-np.clip(X[ib] @ w + b, -30, 30)))
            g = (p - yy[ib]) / len(ib)
            w -= lr * (X[ib].T @ g + l2 * w); b -= lr * float(g.sum())
    return w.astype(np.float32), float(b)


def predict_softmax(X, W, b):
    z = X @ W + b
    z -= z.max(axis=1, keepdims=True)
    p = np.exp(z); p /= p.sum(axis=1, keepdims=True)
    return p.argmax(axis=1)


def predict_logistic(X, w, b):
    return 1.0 / (1.0 + np.exp(-np.clip(X @ w + b, -30, 30)))


def best_threshold(y_true, scores, ths=(0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)):
    best = (-1, 0.5)
    for th in ths:
        pred = (scores >= th).astype(int)
        tp = int(((pred == 1) & (y_true == 1)).sum()); fp = int(((pred == 1) & (y_true == 0)).sum()); fn = int(((pred == 0) & (y_true == 1)).sum())
        pr = tp / (tp + fp) if tp + fp else 0.0; rc = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * pr * rc / (pr + rc) if pr + rc else 0.0
        if f1 > best[0]:
            best = (f1, th)
    return best


def main():
    screens = json.loads((DATA / "real_screens.json").read_text(encoding="utf-8"))
    refs = json.loads((DATA / "reference_screens.json").read_text(encoding="utf-8"))
    ocr = {}
    for fn in ["ocr_modern_rapidocr310.json", "ocr_old_rapidocr123.json"]:
        p = RES / fn
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            for sid, v in d.get("files", {}).items():
                if v.get("lines"):
                    ocr[sid] = v["lines"]
            if ocr:
                break
    teacher_files = sorted(RES.glob("teacher_*.json"))
    teacher = None
    tfile = None
    for p in teacher_files:
        d = json.loads(p.read_text(encoding="utf-8"))
        if "screens" in d and len(d.get("screens", {})) >= 50:
            teacher = d["screens"]; tfile = p.name
            break
    if teacher is None:
        (RES / "distillation_real.json").write_text(json.dumps({
            "schema": "engawa_s2_distillation_v1", "status": "not_run_insufficient_teacher_outputs",
            "note": "No teacher file with >=50 screens; cannot verify teacher superiority or distill. No synthetic substitute used."}, ensure_ascii=False, indent=2), encoding="utf-8")
        print("no sufficient teacher outputs")
        return
    MODELS.mkdir(exist_ok=True)
    recs = []
    for s in screens:
        sid = s["screen_id"]
        if sid not in teacher or sid not in ocr:
            continue
        t = teacher[sid]
        sp = t.get("screen_parsed") or {}
        if sp.get("_parse_error"):
            sp = {}
        ax_text = "\n".join(n.get("text", "") for n in (s.get("dom") or {}).get("ax_nodes", []))
        recs.append({"screen": s, "sid": sid, "ref": refs[sid], "ocr": ocr[sid], "ax_text": ax_text,
                     "feat": featurize(s, ocr[sid], ax_text),
                     "teacher": sp, "teacher_raw": t,
                     "teacher_cat": norm_cat(sp.get("category")),
                     "teacher_uncertain": bool(sp.get("uncertain", True)),
                     "teacher_has_source": bool(sp.get("source")) and str(sp.get("source")).lower() not in ("null", "none"),
                     "rule_cat": rule_category(concat_lines(ocr[sid]) + "\n" + ax_text)})
    classes = ["sns", "youtube", "web", "other"]
    cidx = {c: i for i, c in enumerate(classes)}
    splits = {sp: [r for r in recs if r["screen"]["split"] == sp] for sp in ["train", "calib", "test"]}
    out = {"schema": "engawa_s2_distillation_v1", "teacher_file": tfile, "teacher_model": teacher and None,
           "n_screens_with_teacher": len(recs), "split_counts": {k: len(v) for k, v in splits.items()}, "tasks": {}}

    # ---- Task 1: category classification ----
    Xtr = np.stack([r["feat"] for r in splits["train"]]); ytr = np.array([cidx[r["teacher_cat"]] for r in splits["train"]])
    if len(set(ytr)) >= 2:
        Wc, bc = train_linear(Xtr, ytr, 4)
        def eval_cat(rows, pred_fn, key):
            y_true = [CAT_MAP[r["screen"]["category"]] for r in rows]
            y_pred = [pred_fn(r) for r in rows]
            acc = sum(a == b for a, b in zip(y_true, y_pred)) / max(1, len(rows))
            return {"accuracy": acc, "n": len(rows), "pred_dist": dict(Counter(y_pred))}
        def teacher_pred(r): return r["teacher_cat"]
        def rule_pred(r): return r["rule_cat"]
        def student_pred(r):
            X = r["feat"][None, :]
            return classes[int(predict_softmax(X, Wc, bc)[0])]
        cal_teacher = eval_cat(splits["calib"], teacher_pred, "teacher")
        cal_rule = eval_cat(splits["calib"], rule_pred, "rule")
        cal_student = eval_cat(splits["calib"], student_pred, "student")
        teacher_superior = cal_teacher["accuracy"] - cal_rule["accuracy"] > 0.01
        adopt = bool(teacher_superior and cal_student["accuracy"] > cal_rule["accuracy"])
        if adopt:
            np.savez_compressed(MODELS / "distilled_category.npz", W=Wc, b=bc, classes=np.array(classes))
        out["tasks"]["category"] = {
            "calib": {"teacher": cal_teacher, "existing_rule": cal_rule, "distilled_student": cal_student},
            "test": {"teacher": eval_cat(splits["test"], teacher_pred, "teacher"),
                     "existing_rule": eval_cat(splits["test"], rule_pred, "rule"),
                     "distilled_student": eval_cat(splits["test"], student_pred, "student")},
            "teacher_superior_to_existing_on_calib": teacher_superior,
            "adopted": adopt,
            "reason": "teacher superior >1pp on calib and student > existing rule" if adopt else "teacher not superior >1pp on calib or distilled student did not beat existing rule; distillation skipped",
            "model_file": "models/distilled_category.npz" if adopt else None,
            "model_bytes": (MODELS / "distilled_category.npz").stat().st_size if adopt else 0,
        }

    # ---- Task 2: DeepSeek consultation need (behavior cloning of teacher uncertainty/no-source/other) ----
    def need_label(r):
        return int(r["teacher_uncertain"] or (not r["teacher_has_source"]) or r["teacher_cat"] == "other")
    def need_rule_label(r):
        return int(r["rule_cat"] == "other" or len(r["ocr"]) <= 2)
    ytr2 = np.array([need_label(r) for r in splits["train"]])
    if len(set(ytr2)) >= 2:
        wl, bl = train_logistic(Xtr, ytr2)
        cal_scores = predict_logistic(np.stack([r["feat"] for r in splits["calib"]]), wl, bl)
        ycal = np.array([need_label(r) for r in splits["calib"]])
        cal_f1, thr = best_threshold(ycal, cal_scores)
        def eval_need(rows):
            y = np.array([need_label(r) for r in rows]); scores = predict_logistic(np.stack([r["feat"] for r in rows]), wl, bl)
            pred = (scores >= thr).astype(int)
            tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
            pr = tp / (tp + fp) if tp + fp else 0.0; rc = tp / (tp + fn) if tp + fn else 0.0
            f1 = 2 * pr * rc / (pr + rc) if pr + rc else 0.0
            rule = np.array([need_rule_label(r) for r in rows])
            rtp = int(((rule == 1) & (y == 1)).sum()); rfp = int(((rule == 1) & (y == 0)).sum()); rfn = int(((rule == 0) & (y == 1)).sum())
            rpr = rtp / (rtp + rfp) if rtp + rfp else 0.0; rrc = rtp / (rtp + rfn) if rtp + rfn else 0.0
            rf1 = 2 * rpr * rrc / (rpr + rrc) if rpr + rrc else 0.0
            return {"n": len(rows), "positive_rate": float(y.mean()), "f1": f1, "precision": pr, "recall": rc,
                    "rule_f1": rf1, "rule_positive_rate": float(rule.mean())}
        cal_need = eval_need(splits["calib"]); test_need = eval_need(splits["test"])
        adopt_need = bool(cal_need["f1"] > cal_need["rule_f1"] + 0.01)
        if adopt_need:
            np.savez_compressed(MODELS / "distilled_consult.npz", W=wl.reshape(-1, 1), b=np.array([bl], dtype=np.float32), threshold=np.array([thr], dtype=np.float32))
        out["tasks"]["consultation_need"] = {
            "target_definition": "teacher uncertain OR teacher source missing/null OR teacher category=other (behavior-cloning target, not human correctness)",
            "threshold": thr, "calib": cal_need, "test": test_need, "adopted": adopt_need,
            "reason": "student beats existing rule F1 on calib" if adopt_need else "student did not beat existing rule on calib; distillation skipped",
            "model_file": "models/distilled_consult.npz" if adopt_need else None,
            "model_bytes": (MODELS / "distilled_consult.npz").stat().st_size if adopt_need else 0,
        }
    total_new = sum(t.get("model_bytes", 0) for t in out["tasks"].values())
    out["total_distilled_model_bytes"] = total_new
    (RES / "distillation_real.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("distillation tasks", {k: {"adopted": v["adopted"], "test": v.get("test")} for k, v in out["tasks"].items()}, "bytes", total_new)


if __name__ == "__main__":
    main()

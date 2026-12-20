#!/usr/bin/env python3
"""Phase 7 (CPU-only, non-teacher): tiny heading-role classifier for web/screen OCR lines.

Weak supervision: an OCR line is a positive heading if its token F1 with the DOM h1/title (weak label) >= 0.5.
Features are OCR geometry only (no DOM at inference): relative line height, y position, width, confidence, length.
Evaluation: leave-one-page-out CV on captured web pages; page-level top-1 heading hit vs DOM weak label;
compared against the rule heuristic C (font-size ranking). Model exported as pure JSON (<2 KB) + parity vectors.

NOTE: this is a weakly supervised tiny model, NOT teacher distillation (no VLM teacher outputs exist in this run).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sweb_features as F  # noqa: E402
from analyze_web import dom_labels  # noqa: E402

FEATS = ["rel_h", "y_frac", "x_frac", "w_frac", "conf01", "n_chars_log", "n_tok_log", "is_top20"]


def line_feats(l, lines, W, H):
    hs = sorted(x["h"] for x in lines)
    med = hs[len(hs) // 2] if hs else 1.0
    t = F.strip_cjk_spaces(l["text"]).strip()
    return [min(6.0, l["h"] / max(1.0, med)), l["y0"] / H, l["x0"] / W, min(1.0, l["w"] / W), l["conf"] / 100.0,
            np.log1p(len(t)), np.log1p(len(F.tokens(t))), 1.0 if l["y0"] < 0.2 * H else 0.0]


def main():
    man = json.loads((ROOT / "data" / "web_capture_manifest.json").read_text(encoding="utf-8"))
    raw_dir = F.DATA_TMP / "dom_raw"
    pages = []
    for p in man["pages"]:
        pid = p["id"]
        rec = F.load_ocr("web__" + pid)
        htmlp = raw_dir / f"{pid}.html"
        if not (rec and not rec.get("error")) or not htmlp.exists():
            continue
        dom = dom_labels(htmlp.read_text(encoding="utf-8", errors="ignore"))
        ref = F.tokens(dom.get("h1") or dom.get("title") or "")
        if not ref:
            continue
        lines = [l for l in F.ocr_lines(rec, 30.0) if len(F.strip_cjk_spaces(l["text"])) >= 2]
        if len(lines) < 3:
            continue
        W, H = F.img_dims(rec)
        X, y = [], []
        for l in lines:
            X.append(line_feats(l, lines, W, H))
            _, _, ff = F.f1(F.tokens(l["text"]), ref)
            y.append(1 if ff >= 0.5 else 0)
        kept, _ = F.extract_body_lines(lines, H)
        hc = F.pick_heading_C(kept, H, W)
        c_hit = False
        if hc:
            _, _, ff = F.f1(F.tokens(hc["text"]), ref)
            c_hit = ff >= 0.5
        b_lines = [l for l in lines if len(F.strip_cjk_spaces(l["text"])) >= 6]
        hb = F.pick_heading_B(lines)
        b_hit = False
        if hb:
            _, _, ff = F.f1(F.tokens(hb["text"]), ref)
            b_hit = ff >= 0.5
        if sum(y) == 0:
            continue
        pages.append({"id": pid, "X": np.array(X, np.float64), "y": np.array(y, int), "c_hit": c_hit, "b_hit": b_hit})
    print("pages with heading labels", len(pages), "lines", sum(len(p["y"]) for p in pages), "positives", sum(int(p["y"].sum()) for p in pages))
    # simple logistic regression (numpy, full-batch gradient descent) with leave-one-page-out CV
    def fit(X, y, steps=600, lr=0.35, l2=0.02):
        mu, sd = X.mean(0), X.std(0) + 1e-6
        Xs = (X - mu) / sd
        w = np.zeros(X.shape[1]); b = 0.0
        pos_w = (len(y) - y.sum()) / max(1, y.sum())
        sw = np.where(y == 1, pos_w, 1.0)
        for _ in range(steps):
            z = np.clip(Xs @ w + b, -30, 30); p = 1 / (1 + np.exp(-z))
            g = (p - y) * sw
            w -= lr * (Xs.T @ g / len(y) + l2 * w)
            b -= lr * g.mean()
        return {"w": w.tolist(), "b": float(b), "mu": mu.tolist(), "sd": sd.tolist()}

    def pred_one(model, x):
        z = sum(w * ((v - m) / s) for w, v, m, s in zip(model["w"], x, model["mu"], model["sd"])) + model["b"]
        return 1 / (1 + np.exp(-max(-30, min(30, z))))

    hits, c_hits, b_hits = 0, 0, 0
    for i, pg in enumerate(pages):
        Xtr = np.concatenate([p["X"] for j, p in enumerate(pages) if j != i], 0)
        ytr = np.concatenate([p["y"] for j, p in enumerate(pages) if j != i], 0)
        m = fit(Xtr, ytr)
        scores = [pred_one(m, x) for x in pg["X"]]
        hits += int(pg["y"][int(np.argmax(scores))] == 1)
        c_hits += int(pg["c_hit"]); b_hits += int(pg["b_hit"])
    n = len(pages)
    full = fit(np.concatenate([p["X"] for p in pages], 0), np.concatenate([p["y"] for p in pages], 0))
    res = {"schema": "engawa-sweb-tiny-layout-v1", "n_pages": n, "n_lines": int(sum(len(p["y"]) for p in pages)),
           "n_positive_lines": int(sum(int(p["y"].sum()) for p in pages)), "features": FEATS,
           "lopo_cv_page_top1_accuracy": {"tiny_logistic": round(hits / n, 4), "heuristic_C_font_rank": round(c_hits / n, 4),
                                          "heuristic_B_first_line": round(b_hits / n, 4)},
           "note": "weakly supervised from DOM h1/title weak labels (NOT human GT, NOT teacher distillation)"}
    # export model JSON + parity vectors (12 vectors)
    model_path = ROOT / "models" / "tiny_heading_logistic.json"
    model_path.parent.mkdir(exist_ok=True)
    model_path.write_text(json.dumps({"schema": "engawa-sweb-tiny-heading-v1", "features": FEATS, "model": full}, ensure_ascii=False) + "\n", encoding="utf-8")
    vec_rows = []
    for pg in pages[:6]:
        for k in range(min(2, len(pg["X"]))):
            x = [float(v) for v in pg["X"][k]]
            p = pred_one(full, x)
            # independent pure-float recompute (parity check, mirrors simple Java implementation)
            z = full["b"] + sum(full["w"][j] * ((x[j] - full["mu"][j]) / full["sd"][j]) for j in range(len(FEATS)))
            p2 = 1.0 / (1.0 + 2.718281828459045 ** (-z))
            vec_rows.append({"features": x, "prob_ref": p, "prob_parity": p2, "abs_diff": abs(p - p2)})
    res["model"] = {"path": "models/tiny_heading_logistic.json", "bytes": model_path.stat().st_size,
                    "n_params": len(FEATS) + 1,
                    "parity_vectors": len(vec_rows), "max_abs_diff": max(r["abs_diff"] for r in vec_rows) if vec_rows else None}
    res["parity_samples"] = vec_rows[:12]
    F.save_json(ROOT / "results" / "tiny_layout_model.json", res)
    print(json.dumps(res["lopo_cv_page_top1_accuracy"]), "model bytes", res["model"]["bytes"], "maxdiff", res["model"]["max_abs_diff"])


if __name__ == "__main__":
    main()

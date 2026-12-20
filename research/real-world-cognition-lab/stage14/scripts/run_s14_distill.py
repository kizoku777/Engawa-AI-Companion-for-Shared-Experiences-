#!/usr/bin/env python3
"""Stage 14 selective distillation (CPU):
  A) Headline selector: teacher-chosen headline line (from Qwen3-VL predictions) -> tiny linear/MLP selector over OCR line
     geometry+length features. Trained ONLY on train_wiki pages; evaluated on site-disjoint eval_web/eval_unknown pages.
     Adopted only if it beats the existing font-rank heuristic on EVAL pages for the same OCR engine.
  B) Subtitle->title attribution tiny scorer over lexical features trained on train_channel teacher labels; evaluated on
     eval_channel vs lexical rules. Adopted only if it beats the existing lexical rule.
Outputs: results/s14_distill_<tag>.json, models/headline_selector_<tag>.json / .npz, models/attr_scorer_<tag>.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s14_features as F  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.neural_network import MLPClassifier  # noqa: E402

DATA = json.loads((ROOT / "data" / "s14_dataset_manifest.json").read_text(encoding="utf-8"))
FEATS = ["rel_h", "y_frac", "x_frac", "w_frac", "conf01", "n_chars_log", "n_tok_log", "is_top20", "is_top50", "center_dist"]


def line_feats(l, lines, W, H):
    hs = sorted(x["h"] for x in lines); med = hs[len(hs) // 2] if hs else 1.0
    t = F.strip_cjk_spaces(l["text"]).strip()
    cx = (l["x0"] + l["x1"]) / 2.0
    return [min(6.0, l["h"] / max(1.0, med)), l["y0"] / max(1.0, H), l["x0"] / max(1.0, W), min(1.0, l["w"] / max(1.0, W)),
            l["conf"] / 100.0, math.log1p(len(t)), math.log1p(len(F.tokens(t))), 1.0 if l["y0"] < 0.2 * H else 0.0,
            1.0 if l["y0"] < 0.5 * H else 0.0, abs(cx - W / 2.0) / max(1.0, W)]


def load_ocr_for_web(pid, origin, ocr_engine):
    if ocr_engine == "rapidocr":
        p = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\s14_gpu_out\rapidocr.jsonl")
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    if r.get("id") == "web::" + pid:
                        return r, r.get("image_w") or 960.0, r.get("image_h") or 1800.0
        return None, None, None
    jid = ("web__" if origin == "prior_b38293d" else "s14web__") + pid
    rec = F.ocr_load(jid)
    if not rec or rec.get("error"):
        return None, None, None
    sz = rec.get("image_size") or {}
    return rec, float(sz.get("width") or 824.0), float(sz.get("height") or 1830.0)


def img_max_side(W, H, side=960.0):
    return (W, H) if max(W, H) <= side else (W * side / max(W, H), H * side / max(W, H))


def make_line_dataset(recs, ocr_engine):
    pages = DATA["web"]
    ds = []
    for p in pages:
        if not p.get("screenshot_ok"):
            continue
        pid = p["id"]
        rec_t = recs.get("web::" + pid)
        ocr, W, H = load_ocr_for_web(pid, p.get("origin"), ocr_engine)
        if not ocr or not rec_t or not rec_t.get("parsed"):
            continue
        if "lines" not in ocr and "text" not in ocr:
            continue
        lines = F.ocr_lines_norm(ocr)
        if len(lines) < 3:
            continue
        # normalize dims: tesseract OCR was on full screenshot (824x1830); rapidocr on resized max side.
        tpar = rec_t["parsed"]
        t_head = str(tpar.get("headline") or "").strip()
        X = np.array([line_feats(l, lines, W, H) for l in lines], np.float64)
        y = np.zeros(len(lines), int)
        best_i, best_f1 = -1, 0.0
        if t_head:
            for i, l in enumerate(lines):
                _, _, ff = F.f1(F.tokens(l["text"]), F.tokens(t_head))
                if ff > best_f1:
                    best_f1, best_i = ff, i
        teacher_available = bool(t_head) and best_f1 >= 0.45
        if teacher_available:
            y[best_i] = 1
        dom = F.dom_labels_for(pid)
        ref = F.tokens(dom.get("h1") or dom.get("title") or "")
        hc = F.heading_heuristic(lines, W, H)
        hc_f1 = F.f1(F.tokens(hc["text"]), ref)[2] if (hc and ref) else 0.0
        th_f1 = F.f1(F.tokens(t_head), ref)[2] if (t_head and ref) else 0.0
        ds.append({"id": pid, "split": p["split"], "lang": p.get("lang"), "X": X, "y": y, "lines": [l["text"] for l in lines],
                   "teacher_headline": t_head, "teacher_available": teacher_available, "teacher_best_line_f1": round(best_f1, 3),
                   "teacher_headline_f1_vs_dom": round(th_f1, 4), "heuristic_C_f1_vs_dom": round(hc_f1, 4),
                   "heuristic_C_line": hc["text"] if hc else "", "ref_tokens": ref})
    return ds


def pick_model_headline(X, model, kind):
    if len(X) == 0:
        return -1, 0.0
    if kind == "lr":
        z = ((X - np.array(model["mu"])) / np.array(model["sd"])) @ np.array(model["w"]) + model["b"]
        p = 1 / (1 + np.exp(-np.clip(z, -30, 30)))
        return int(np.argmax(p)), float(p.min())
    # mlp (relu, one hidden layer) pure numpy parity path
    h = np.maximum(0.0, ((X - np.array(model["mu"])) / np.array(model["sd"])) @ np.array(model["W1"]).T + np.array(model["b1"]))
    z = h @ np.array(model["w2"]) + float(model["b2"])
    p = 1 / (1 + np.exp(-np.clip(z, -30, 30)))
    return int(np.argmax(p)), float(p.min())


def export_lr(model, path_npz, path_json, feats):
    np.savez_compressed(path_npz, w=np.array(model["w"], np.float32), b=np.float32(model["b"]), mu=np.array(model["mu"], np.float32), sd=np.array(model["sd"], np.float32))
    path_json.write_text(json.dumps({"schema": "engawa-s14-headline-selector-lr-v1", "features": feats, "w": [round(float(x), 6) for x in model["w"]],
                                     "b": round(float(model["b"]), 6), "mu": [round(float(x), 6) for x in model["mu"]], "sd": [round(float(x), 6) for x in model["sd"]]}, indent=1), encoding="utf-8")


def export_mlp(clf, path_json, feats):
    d = {"schema": "engawa-s14-headline-selector-mlp-v1", "features": feats, "mu": [round(float(x), 6) for x in clf["mu"]], "sd": [round(float(x), 6) for x in clf["sd"]],
         "W1": [[round(float(v), 6) for v in row] for row in clf["W1"]], "b1": [round(float(v), 6) for v in clf["b1"]],
         "w2": [round(float(v), 6) for v in clf["w2"]], "b2": round(float(clf["b2"]), 6)}
    path_json.write_text(json.dumps(d, indent=1), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True, help="teacher predictions JSONL (with web_structure + optional yt_attribution)")
    ap.add_argument("--ocr", default="tesseract", choices=["tesseract", "rapidocr"])
    ap.add_argument("--tag", default="v1")
    a = ap.parse_args()
    recs = {}
    for line in Path(a.pred).read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                r = json.loads(line); recs[r["id"]] = r
            except Exception:
                pass
    ds = make_line_dataset(recs, a.ocr)
    tr = [d for d in ds if d["split"] == "train_wiki" and d["teacher_available"]]
    ev = [d for d in ds if d["split"] in ("eval_web", "eval_unknown")]
    tr_any = [d for d in ds if d["split"] == "train_wiki"]
    res = {"schema": "engawa-s14-distill-v1", "tag": a.tag, "ocr_engine": a.ocr, "n_pages": len(ds), "n_train_wiki_pages": len(tr_any),
           "n_train_wiki_with_teacher_headline_line_match": len(tr), "n_eval_pages": len(ev), "features": FEATS,
           "headline_selector": {}, "attribution_student": {}, "note": "teacher labels are pseudo-labels from VLM; DOM labels are weak labels (NOT human GT). Split is site/title disjoint."}
    if len(tr) >= 3:
        Xtr = np.concatenate([d["X"] for d in tr], 0); ytr = np.concatenate([d["y"] for d in tr], 0)
        mu = Xtr.mean(0); sd = Xtr.std(0) + 1e-6
        if len(set(ytr.tolist())) >= 2:
            lr = LogisticRegression(max_iter=2000, class_weight="balanced", C=1.0).fit((Xtr - mu) / sd, ytr)
            lr_model = {"w": lr.coef_[0].tolist(), "b": float(lr.intercept_[0]), "mu": mu.tolist(), "sd": sd.tolist()}
            mlp = MLPClassifier(hidden_layer_sizes=(8,), max_iter=1200, alpha=0.01, random_state=0).fit((Xtr - mu) / sd, ytr)
            mlp_model = {"mu": mu.tolist(), "sd": sd.tolist(), "W1": mlp.coefs_[0].T.tolist(), "b1": mlp.intercepts_[0].tolist(),
                         "w2": mlp.coefs_[1].reshape(-1).tolist(), "b2": float(mlp.intercepts_[1][0])}
            def eval_on(pages, kind, model):
                hits_dom, f1s_dom, hits_teacher, f1_scores = [], [], [], []
                per_page = {}
                for d in pages:
                    idx, _ = pick_model_headline(d["X"], model, kind)
                    if idx < 0:
                        per_page[d["id"]] = 0
                        continue
                    txt = d["lines"][idx]
                    _, _, ff_ref = F.f1(F.tokens(txt), d["ref_tokens"]) if d["ref_tokens"] else (0, 0, 0)
                    f1s_dom.append(ff_ref); hits_dom.append(ff_ref >= 0.5); per_page[d["id"]] = int(ff_ref >= 0.5)
                    if d["teacher_headline"]:
                        _, _, fft = F.f1(F.tokens(txt), F.tokens(d["teacher_headline"]))
                        f1_scores.append(fft); hits_teacher.append(fft >= 0.5)
                return {"n": len(pages), "headline_hit_vs_dom": round(float(np.mean(hits_dom)), 4) if hits_dom else None,
                        "headline_f1_vs_dom_mean": round(float(np.mean(f1s_dom)), 4) if f1s_dom else None,
                        "agreement_with_teacher_hit@0.5": round(float(np.mean(hits_teacher)), 4) if hits_teacher else None,
                        "agreement_f1_with_teacher_mean": round(float(np.mean(f1_scores)), 4) if f1_scores else None,
                        "per_page_hit_vs_dom": per_page}
            def eval_heuristic(pages):
                f1d = []; f1t = []; hd = []; ht = []; per_page = {}
                for d in pages:
                    _, _, ff_ref = F.f1(F.tokens(d["heuristic_C_line"]), d["ref_tokens"]) if (d["ref_tokens"] and d["heuristic_C_line"]) else (0, 0, 0)
                    f1d.append(ff_ref); hd.append(ff_ref >= 0.5); per_page[d["id"]] = int(ff_ref >= 0.5)
                    if d["teacher_headline"]:
                        _, _, fft = F.f1(F.tokens(d["heuristic_C_line"]), F.tokens(d["teacher_headline"])) if d["heuristic_C_line"] else (0, 0, 0)
                        f1t.append(fft); ht.append(fft >= 0.5)
                return {"n": len(pages), "headline_hit_vs_dom": round(float(np.mean(hd)), 4) if hd else None, "headline_f1_vs_dom_mean": round(float(np.mean(f1d)), 4) if f1d else None,
                        "agreement_with_teacher_hit@0.5": round(float(np.mean(ht)), 4) if ht else None, "agreement_f1_with_teacher_mean": round(float(np.mean(f1t)), 4) if f1t else None,
                        "per_page_hit_vs_dom": per_page}
            def mcnemar_exact(a, b):
                """Two-sided exact McNemar (binomial) from paired 0/1 dicts; returns (b, c, p)."""
                if not a or not b:
                    return {"n_discordant_student_only": None, "n_discordant_rule_only": None, "p_exact_two_sided": None}
                ks = [k for k in a if k in b]
                bb = sum(1 for k in ks if a[k] == 1 and b[k] == 0)
                cc = sum(1 for k in ks if a[k] == 0 and b[k] == 1)
                n = bb + cc
                if n == 0:
                    p = 1.0
                else:
                    tail = sum(math.comb(n, k) for k in range(0, min(bb, cc) + 1)) / (2 ** n)
                    p = min(1.0, 2.0 * tail)
                return {"n_discordant_student_only": bb, "n_discordant_rule_only": cc, "p_exact_two_sided": round(p, 4)}
            for name, kind, model in (("LR_teacher_distilled", "lr", lr_model), ("MLP8_teacher_distilled", "mlp", mlp_model)):
                res["headline_selector"][name] = {"eval": eval_on(ev, kind, model), "train_wiki_all_pages": eval_on(tr_any, kind, model)}
            res["headline_selector"]["heuristic_C_font_rank"] = {"eval": eval_heuristic(ev), "train_wiki_all_pages": eval_heuristic(tr_any)}
            for name in ("LR_teacher_distilled", "MLP8_teacher_distilled"):
                res["headline_selector"][name]["eval_vs_heuristic_C_mcnemar_exact"] = mcnemar_exact(
                    res["headline_selector"][name]["eval"]["per_page_hit_vs_dom"],
                    res["headline_selector"]["heuristic_C_font_rank"]["eval"]["per_page_hit_vs_dom"])
            # teacher-only reference on eval pages (headline vs DOM, using teacher output text)
            tf1 = [d["teacher_headline_f1_vs_dom"] for d in ev if d["teacher_headline"]]
            res["headline_selector"]["teacher_vlm_reference"] = {"n": len(tf1), "headline_hit_vs_dom": round(float(np.mean([x >= 0.5 for x in tf1])), 4) if tf1 else None,
                                                                 "headline_f1_vs_dom_mean": round(float(np.mean(tf1)), 4) if tf1 else None}
            # export LR + MLP models with parity check
            mdir = ROOT / "models"; mdir.mkdir(exist_ok=True)
            export_lr(lr_model, mdir / f"headline_selector_{a.tag}_lr.npz", mdir / f"headline_selector_{a.tag}_lr.json", FEATS)
            export_mlp(mlp_model, mdir / f"headline_selector_{a.tag}_mlp.json", FEATS)
            # parity: pure numpy MLP/LR vs sklearn predictions on 16 random eval lines
            par_lr, par_mlp = [], []
            for d in ev[:8]:
                idx, _ = pick_model_headline(d["X"], lr_model, "lr")
                par_lr.append((idx, int(np.argmax(lr.predict_proba((d["X"] - mu) / sd)[:, 1]))))
                idx2, _ = pick_model_headline(d["X"], mlp_model, "mlp")
                par_mlp.append((idx2, int(np.argmax(mlp.predict_proba((d["X"] - mu) / sd)[:, 1]))))
            res["headline_selector"]["parity"] = {"lr_agree": int(sum(1 for x, y in par_lr if x == y)), "lr_n": len(par_lr),
                                                   "mlp_agree": int(sum(1 for x, y in par_mlp if x == y)), "mlp_n": len(par_mlp),
                                                   "lr_json_bytes": (mdir / f"headline_selector_{a.tag}_lr.json").stat().st_size,
                                                   "lr_npz_bytes": (mdir / f"headline_selector_{a.tag}_lr.npz").stat().st_size,
                                                   "mlp_json_bytes": (mdir / f"headline_selector_{a.tag}_mlp.json").stat().st_size}
    # ---------- B) attribution student ----------
    labs = json.loads((ROOT / "data" / "s14_attribution_labels.json").read_text(encoding="utf-8"))["labels"]
    items_path = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\s14_gpu_stage\items.jsonl")
    attr_items = {}
    if items_path.exists():
        for l in items_path.read_text(encoding="utf-8").splitlines():
            if l.strip():
                it = json.loads(l)
                if it.get("task") == "yt_attribution":
                    attr_items[it["id"]] = it
    rows = []
    for l in labs:
        it = attr_items.get(l["id"])
        if not it:
            continue
        ex = F.tokens(it["transcript_excerpt"])
        cands = it["candidates"]; ctoks = [F.tokens(c["title"]) for c in cands]
        df = Counter()
        for ct in ctoks:
            for t in ct: df[t] += 1
        idf = lambda t: math.log(1 + (5 - df.get(t, 0) + 0.5) / (df.get(t, 0) + 0.5))
        ov = [len(ex & ct) for ct in ctoks]; idfo = [sum(idf(t) for t in (ex & ct)) for ct in ctoks]
        jac = [len(ex & ct) / max(1, len(ex | ct)) for ct in ctoks]
        tlen = [len(ct) for ct in ctoks]; clen = [len(c["title"]) for c in cands]
        contains = [len(ct & ex) / max(1, len(ct)) for ct in ctoks]
        order = sorted(range(len(cands)), key=lambda i: -ov[i])
        rank = [0.0] * 5
        for r, i in enumerate(order): rank[i] = r
        # teacher pseudo-label per item if available
        trec = recs.get(l["id"]); tchoice = str((trec or {}).get("parsed", {}).get("choice", "") or "").strip().upper()[:1] if trec and trec.get("valid") else ""
        rows.append({"item": l, "cands": cands, "X": np.array([[ov[i], idfo[i], jac[i], tlen[i], clen[i], contains[i], rank[i]] for i in range(5)], np.float64),
                     "teacher_choice": tchoice})
    AF = ["ov", "idf_ov", "jaccard", "title_tok", "title_chars", "title_in_excerpt_frac", "rank_ov"]
    tr_rows = [r for r in rows if r["item"]["split"] == "train_channel"]; ev_rows = [r for r in rows if r["item"]["split"] == "eval_channel"]
    def acc_rule(rws, col):
        return round(float(np.mean([r["cands"][int(np.argmax(r["X"][:, col]))]["letter"] == r["item"]["correct_letter"] for r in rws])), 4) if rws else None
    out_b = {"n_train": len(tr_rows), "n_eval": len(ev_rows), "lexical_rules_eval": {nm: acc_rule(ev_rows, i) for nm, i in (("token_overlap", 0), ("idf_overlap", 1), ("jaccard", 2), ("title_len_prior(longer)", 3))},
             "teacher_eval_accuracy": round(float(np.mean([r["teacher_choice"] == r["item"]["correct_letter"] for r in ev_rows])), 4) if any(r["teacher_choice"] for r in ev_rows) else None,
             "teacher_coverage_train": sum(1 for r in tr_rows if r["teacher_choice"])}
    if tr_rows and ev_rows:
        # train only where teacher label available else ground truth (clearly noted)
        Xtr = np.concatenate([r["X"] for r in tr_rows if r["teacher_choice"]], 0) if any(r["teacher_choice"] for r in tr_rows) else np.concatenate([r["X"] for r in tr_rows], 0)
        ytr = np.concatenate([(r["X"][:, 0] * 0 + (np.array([c["letter"] for c in r["cands"]]) == r["teacher_choice"]).astype(int)) for r in tr_rows if r["teacher_choice"]]) if any(r["teacher_choice"] for r in tr_rows) else np.concatenate([(np.array([c["letter"] for c in r["cands"]]) == r["item"]["correct_letter"]).astype(int) for r in tr_rows])
        mu = Xtr.mean(0); sd = Xtr.std(0) + 1e-6
        if len(set(ytr.tolist())) >= 2:
            clf = LogisticRegression(max_iter=2000, class_weight="balanced", C=0.5).fit((Xtr - mu) / sd, ytr)
            mu_l, sd_l, w_l, b_l = mu, sd, clf.coef_[0], float(clf.intercept_[0])
            def pred_acc(rws):
                cor = 0
                for r in rws:
                    z = ((r["X"] - mu_l) / sd_l) @ w_l + b_l
                    if r["cands"][int(np.argmax(z))]["letter"] == r["item"]["correct_letter"]: cor += 1
                return round(cor / max(1, len(rws)), 4)
            out_b["student_logistic"] = {"eval_accuracy": pred_acc(ev_rows), "train_accuracy": pred_acc(tr_rows), "features": AF,
                                         "weights": [round(float(x), 4) for x in w_l], "b": round(b_l, 4), "label_source": "teacher_choice" if any(r["teacher_choice"] for r in tr_rows) else "ground_truth (no teacher labels)"}
            mdir = ROOT / "models"; mdir.mkdir(exist_ok=True)
            (mdir / f"attr_scorer_{a.tag}.json").write_text(json.dumps({"schema": "engawa-s14-attr-scorer-v1", "features": AF, "mu": mu.tolist(), "sd": sd.tolist(), "w": w_l.tolist(), "b": b_l}, indent=1), encoding="utf-8")
    res["attribution_student"] = out_b
    (ROOT / "results" / f"s14_distill_{a.tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("features",)}, ensure_ascii=False)[:1800])


if __name__ == "__main__":
    main()

"""Post-hoc natural-proxy breakdown by fine-grained genre / coarse genre group + binary confusion matrices.

Recomputes the deterministic natural scores for A-H from the committed corpus/OCR cache/weights (no training except the
natural-domain H logistic regression on train-title labeled frames, same protocol as core_results.json) and writes
results/natural_genre_breakdown.json. Used for Phase 7 reporting (by game/genre, n, CIs, confusion matrices).
"""
from __future__ import annotations
import json, os, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(os.environ.get("S10_ROOT", Path(__file__).resolve().parent.parent))
SCRIPTS = ROOT / "scripts"; sys.path.insert(0, str(SCRIPTS))
import s10_common as C
import torch
from stage10_gpu_core import (load_real, frame_feature_row, S8FrameCNN, S9EventCNN, load_s9_cnn, s8_cnn_input_pair, s8_predict_pairs,
                              GameUINet, device, log)
from sklearn.linear_model import LogisticRegression


def main():
    t0 = time.time(); torch.set_num_threads(max(1, os.cpu_count() or 1))
    real_frames, y_real, real_keys, real_offsets, real_meta = load_real()
    cache = json.loads((ROOT / "results" / "real_ocr_text.json").read_text(encoding="utf-8")); real_texts = cache["texts"]
    labeled = y_real >= 0
    rows = []
    for ci in range(len(real_frames)):
        prev = real_frames[ci - 1] if ci > 0 else real_frames[ci]
        for k in real_keys:
            o, n = real_offsets[k]
            if ci == o: prev = real_frames[ci]; break
        rows.append(frame_feature_row(prev, real_frames[ci], real_texts[ci]))
    scores = {}
    scores["A_frame_diff"] = np.array([r["frame_diff"] for r in rows])
    scores["B_screen_change_analyzer"] = np.array([r["sc_conf"] if r["sc_important"] else r["sc_conf"] * 0.35 for r in rows])
    scores["F_hud_region_tracking"] = np.array([r["hud_border_minus_center"] * 4.0 + r["hud_edge_delta"] * 1.5 for r in rows])
    e_nat = np.zeros(len(real_frames), float); prev_nums = None; starts = {o for o, n in real_offsets.values()}
    for ci in range(len(real_frames)):
        if ci in starts: prev_nums = None
        nums = tuple(int(x) for x in C.ocr_text_tokens(real_texts[ci]) if x.isdigit())
        e_nat[ci] = (1.0 if (prev_nums is not None and nums != prev_nums) else 0.0) + 0.35 * C.ocr_rule_features(real_texts[ci])["cue_count"]
        prev_nums = nums
    scores["E_ocr_rules"] = e_nat
    s8 = S8FrameCNN(); ck = torch.load(ROOT / "inputs/reused_stage9/s8_vis_cnn.pt", map_location="cpu", weights_only=False); s8.load_state_dict(ck["state_dict"]); s8.to(device).eval()
    pairs = np.stack([s8_cnn_input_pair(real_frames[ci - 1] if ci > 0 else real_frames[ci], real_frames[ci]) for ci in range(len(real_frames))], 0)
    for k in real_keys:
        o, n = real_offsets[k]; pairs[o] = s8_cnn_input_pair(real_frames[o], real_frames[o])
    scores["C_s8_cnn"] = s8_predict_pairs(s8, pairs)
    s9 = load_s9_cnn(ROOT / "inputs/reused_stage9/s9_vis_cnn.pt")
    p_cur = torch.from_numpy(real_frames.astype(np.float32) / 255.0).permute(0, 3, 1, 2); p_prev = torch.roll(p_cur, 1, 0)
    for k in real_keys:
        o, n = real_offsets[k]; p_prev[o] = p_cur[o]
    s9n = []
    with torch.no_grad():
        for i in range(0, len(real_frames), 128):
            cur = p_cur[i:i + 128].to(device); prev = p_prev[i:i + 128].to(device); diff = (cur - prev).abs().mean(1, keepdim=True)
            s9n.append(torch.sigmoid(s9(torch.cat([cur, prev, diff], 1))).reshape(-1).cpu().numpy())
    scores["D_s9_cnn"] = np.concatenate(s9n)
    gck = torch.load(ROOT / "weights/gameui_net_fp32.pt", map_location="cpu", weights_only=False)
    g = GameUINet(int(gck.get("n_classes", len(C.EVENTS))), int(gck.get("base", 24))).to(device).eval(); g.load_state_dict(gck["state_dict"])
    x = np.empty((len(real_frames), 7, C.H, C.W), np.float32); prev = None
    for i in range(len(real_frames)):
        if i in starts or prev is None: prev = real_frames[i]
        cur = real_frames[i].astype(np.float32) / 255.0; pr = prev.astype(np.float32) / 255.0
        x[i, :3] = cur.transpose(2, 0, 1); x[i, 3:6] = pr.transpose(2, 0, 1); x[i, 6] = np.abs(cur - pr).mean(2); prev = real_frames[i]
    cls_l = []; imp_l = []
    with torch.no_grad():
        for i in range(0, len(x), 256):
            c, im, _ = g(torch.from_numpy(x[i:i + 256]).to(device)); cls_l.append(torch.softmax(c.float(), -1).cpu().numpy()); imp_l.append(torch.sigmoid(im.float()).cpu().numpy())
    cls_g = np.concatenate(cls_l, 0); imp_g = np.concatenate(imp_l, 0)
    scores["G_gameui_net"] = imp_g
    # H natural-domain fusion (same featurization / fit protocol as core)
    F = []
    for rr, cp, ip in zip(rows, cls_g, imp_g):
        ent = float(-(cp * np.log(np.clip(cp, 1e-6, 1.0))).sum())
        F.append([float(ip), float(cp.max()), ent, rr["frame_diff"], rr["sc_conf"], rr["sc_hud"], rr["hud_border_minus_center"], rr["hud_edge_delta"], rr["hud_global_mae"], rr.get("ocr_cue_count", 0) * 0.1, rr.get("ocr_n_numbers", 0) * 0.05])
    F = np.array(F, np.float32)
    meta_v = {v["key"]: v for v in real_meta["videos"]}
    key_to_title = {v["key"]: v.get("game", v["key"]) for v in real_meta["videos"]}
    frame_title = np.empty(len(y_real), dtype=object); frame_genre = np.empty(len(y_real), dtype=object)
    for k in real_keys:
        o, n = real_offsets[k]; frame_title[o:o + n] = key_to_title.get(k, k); frame_genre[o:o + n] = meta_v.get(k, {}).get("genre", "unknown")
    train_titles = ["Hedgewars", "Minetest/Luanti", "OpenArena", "SuperTux", "SuperTuxKart", "Xonotic"]
    test_titles = ["0 A.D.", "Tux Racer", "Red Eclipse", "Anarch", "Gigalomania"]
    train_m = np.array([str(t) in train_titles for t in frame_title]) & labeled
    test_m = np.array([str(t) in test_titles for t in frame_title]) & labeled
    rf = LogisticRegression(max_iter=800, class_weight="balanced", random_state=77).fit(F[train_m], (y_real[train_m] > 0).astype(int))
    scores["H_fusion"] = rf.predict_proba(F)[:, 1]
    # thresholds: synthetic-val tuned from core results for A-G; H natural threshold tuned on train-title frames
    core = json.loads((ROOT / "results" / "core_results.json").read_text(encoding="utf-8"))
    thresholds = {n: core["synthetic"]["methods"][n]["threshold_val_f1"] for n in scores if n != "H_fusion"}
    th_h, _, _ = C.best_threshold((y_real[train_m] > 0).astype(int).tolist() if False else (y_real[train_m] > 0).astype(int), scores["H_fusion"][train_m], "f1")
    thresholds["H_fusion"] = round(float(th_h), 4)
    coarse = real_meta.get("genre_groups", {})
    g2c = {}
    for cg, gl in coarse.items():
        for gg in gl: g2c[gg] = cg

    def genre_metrics(mask):
        out = {}
        for gname in sorted(set(frame_genre[mask])):
            gm = mask & (frame_genre == gname); y = (y_real[gm] > 0).astype(int)
            ent = {"n": int(gm.sum()), "pos": int(y.sum()), "coarse_group": g2c.get(gname, gname), "methods": {}}
            for mn, s in scores.items():
                ss = s[gm]; a = C.auroc(y, ss)
                ent["methods"][mn] = {"auroc": None if a is None else round(float(a), 4),
                                      "auroc_ci95": C.bootstrap_ci(y, ss, lambda a, b: C.auroc(a, b)) if len(set(y)) > 1 else None,
                                      "average_precision": None if C.average_precision(y, ss) is None else round(float(C.average_precision(y, ss)), 4)}
            out[gname] = ent
        return out

    out = {"schema": "engawa-stage10-natural-genre-breakdown-v1",
           "note": "natural proxy labels are OCR numeric-token-change (automatic, NOT human GT); per-genre AUROC pools frames of the listed labeled titles/genre; CIs are percentile bootstrap (1000 resamples) over frames; thresholds from synthetic val (A-G) or train-title natural frames (H_natural)",
           "n_labeled": int(labeled.sum()), "n_labeled_titles": 11,
           "all_labeled": genre_metrics(labeled), "test_titles_only": genre_metrics(test_m),
           "models": {}}
    for mn, s in scores.items():
        th = thresholds[mn]
        pred_all = (s >= th).astype(int)
        out["models"][mn] = {"threshold": th,
                             "confusion_all_labeled": C.binary_metrics((y_real[labeled] > 0).astype(int), pred_all[labeled]),
                             "confusion_heldout_titles": C.binary_metrics((y_real[test_m] > 0).astype(int), pred_all[test_m]),
                             "auroc_all_labeled": None if C.auroc(y_real[labeled] > 0, s[labeled]) is None else round(float(C.auroc(y_real[labeled] > 0, s[labeled])), 4),
                             "auroc_heldout_titles": None if C.auroc(y_real[test_m] > 0, s[test_m]) is None else round(float(C.auroc(y_real[test_m] > 0, s[test_m])), 4)}
        log(f"{mn}: thr={th} auroc_all={out['models'][mn]['auroc_all_labeled']} auroc_test={out['models'][mn]['auroc_heldout_titles']} conf_test={ {k: out['models'][mn]['confusion_heldout_titles'][k] for k in ('tp','fp','fn','tn')} }")
    out["elapsed_s"] = round(time.time() - t0, 1)
    (ROOT / "results" / "natural_genre_breakdown.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    log("natural breakdown saved")


if __name__ == "__main__":
    main()

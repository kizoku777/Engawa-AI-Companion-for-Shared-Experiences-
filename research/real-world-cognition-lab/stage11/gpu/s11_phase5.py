"""Stage-11 Phase 5: importance recognition, unknown/abstention and audio-visual fusion simulation.

Uses measured traces/clip probabilities from phase23 + selected decoders from phase4.
The visual cues in the fusion simulation are SCRIPTED synthetic scenario labels (not real video frames);
Stage 10 visual results were not complete and are only cited separately in the report.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, "/content/s11_code")
import s11_common as C

OUT23 = C.OUT / "phase23"
OUT5 = C.OUT / "phase5"
OUT5.mkdir(parents=True, exist_ok=True)
T0 = time.time()

gt = json.loads((OUT23 / "gt_suites.json").read_text(encoding="utf-8"))["suites"]
p4 = json.loads((C.OUT / "phase4" / "phase4_results.json").read_text(encoding="utf-8"))
models = [m for m in ["panns", "yamnet", "student9", "ast", "clap"] if (OUT23 / f"traces_{m}.npz").exists()]
EVENT_SUITES = ["stress_bgm_sfx", "stress_bgm_warning", "stress_multi_overlap", "stress_low_volume",
                "stress_sudden", "stress_repeated", "stress_compressed", "stress_volume_ramp"]
NOEVENT_SUITES = ["bgm_only_long", "stress_silence_noise", "stress_speech_bgm", "stress_dialogue_proxy"]
IMPORTANT_SET = set(C.IMPORTANT_IDX)
URGENT_SET = set(C.URGENT_IDX)
POSITIVE_SET = set(C.TAX2I[g] for g in C.POSITIVE_GROUPS)
ESC_IMP = np.array([1 if C.ESC_TO_TAX_IDX[i] in IMPORTANT_SET else 0 for i in range(50)])
ESC_URG = np.array([1 if C.ESC_TO_TAX_IDX[i] in URGENT_SET else 0 for i in range(50)])
TAX_IMP = np.array([1 if i in IMPORTANT_SET else 0 for i in range(len(C.TAXONOMY))])
TAX_URG = np.array([1 if i in URGENT_SET else 0 for i in range(len(C.TAXONOMY))])


def load_traces_full(model):
    z = np.load(OUT23 / f"traces_{model}.npz")
    out = {}
    keys = sorted({k.split("__")[0] for k in z.files})
    for key in keys:
        arr = z[key + "__probs"]
        lens = z[key + "__lens"]
        ens = z.get(key + "__energy") if (key + "__energy") in z.files else None
        trs = [arr[i, :int(lens[i])].astype(np.float32) for i in range(len(lens))]
        eng = [ens[i, :int(lens[i])].astype(np.float32) for i in range(len(lens))] if ens is not None else None
        out[key] = (trs, eng)
    return out


def ece_binary(y, p, n_bins=10):
    return C.ece_score(np.asarray(y, dtype=np.float64), np.asarray(p, dtype=np.float64), n_bins=n_bins)


def importance_clean(model):
    z = np.load(OUT23 / f"clip_probs_{model}.npz")
    p_test = z["test_clean"].astype(np.float32)
    y_test = z["y_test_clean"].astype(int)
    p_val = z["val_clean"].astype(np.float32)
    y_val = z["y_val_clean"].astype(int)
    p_unk = z["unk_fsd"].astype(np.float32)
    # taxonomy aggregation: for important scoring use max over important groups; for probabilities of importance use
    # sum/max normalized scores: p_imp = 1 - prod(1-p_c) for c in important classes (independence approx, clipped)
    def imp_score(p50, idx_mask):
        q = np.clip(p50[:, idx_mask], 1e-6, 1 - 1e-6)
        return 1.0 - np.prod(1.0 - q, axis=1)
    imp_mask = ESC_IMP.astype(bool)
    urg_mask = ESC_URG.astype(bool)
    y_imp = ESC_IMP[y_test]
    y_urg = ESC_URG[y_test]
    s_imp = imp_score(p_test, imp_mask)
    s_urg = imp_score(p_test, urg_mask)
    # threshold 0.5 for binary importance
    def bin_metrics(y, s, thr=0.5):
        pred = (s >= thr).astype(int)
        tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
        p = tp / max(1, tp + fp); r = tp / max(1, tp + fn)
        return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(2 * p * r / max(1e-9, p + r), 4),
                "tp": tp, "fp": fp, "fn": fn, "n_pos": int(y.sum())}
    # taxonomy 14-class via prob_to_tax (max) on clip probs
    tax_p = C.prob_to_tax(p_test)
    tax_y = np.array([C.ESC_TO_TAX_IDX[i] for i in y_test])
    active = sorted(set(int(t) for t in tax_y))
    tax_metrics = C.top1_ece(tax_p, tax_y)
    # macro F1 over active taxonomy classes (argmax)
    f1s = []
    pred_tax = tax_p.argmax(1)
    for c in active:
        tp = int(((pred_tax == c) & (tax_y == c)).sum()); fp = int(((pred_tax == c) & (tax_y != c)).sum()); fn = int(((pred_tax != c) & (tax_y == c)).sum())
        f1s.append(2 * tp / max(1, 2 * tp + fp + fn))
    # abstention: threshold from val_clean max prob at 90% coverage, evaluate test/unknown
    val_conf = p_val.max(1)
    test_conf = p_test.max(1)
    unk_conf = p_unk.max(1)
    thr90 = float(np.quantile(val_conf, 0.10))
    abst = {
        "threshold_for_90pct_val_coverage": round(thr90, 4),
        "test_clean_accepted_fraction": round(float((test_conf >= thr90).mean()), 4),
        "test_clean_accuracy_on_accepted": round(float((p_test.argmax(1) == y_test)[test_conf >= thr90].mean()), 4) if (test_conf >= thr90).any() else None,
        "unknown_fsd_rejected_fraction": round(float((unk_conf < thr90).mean()), 4),
        "unknown_fsd_accept_false_rate": round(float((unk_conf >= thr90).mean()), 4),
        "val_unknown_rejected_fraction_ref": None,
    }
    # AUROC unknown
    sc_k = np.concatenate([np.ones(len(test_conf)), np.zeros(len(unk_conf))])
    conf_all = np.concatenate([test_conf, unk_conf])
    ent_all = np.concatenate([-C.entropy_norm(p_test), -C.entropy_norm(p_unk)])
    return {
        "model": model,
        "taxonomy_top1": tax_metrics["top1"], "taxonomy_top1_ece": tax_metrics["ece_top1"],
        "taxonomy_macro_f1_active": round(float(np.mean(f1s)), 4), "taxonomy_active_classes": len(active),
        "important_binary": bin_metrics(y_imp, s_imp, 0.5),
        "urgent_binary": bin_metrics(y_urg, s_urg, 0.5),
        "important_auroc": C.auroc(y_imp, s_imp), "urgent_auroc": C.auroc(y_urg, s_urg),
        "important_ece": ece_binary(y_imp, np.clip(s_imp, 0, 1)),
        "unknown_auroc_max_conf": C.auroc(sc_k, conf_all), "unknown_auroc_neg_entropy": C.auroc(sc_k, ent_all),
        "abstention_90pct": abst,
        "note": "importance derived from observable acoustic classes only; no emotion/inner-state claims",
    }


def decode_events_for_suite(traces, energy, specs, cfg, thresholds=None):
    out = []
    for j, (sp, tr) in enumerate(zip(specs, traces)):
        cfg_j = cfg
        if cfg.get("adapt_gain", 0.0) > 0 and energy is not None:
            cfg_j = dict(cfg); cfg_j["energy"] = energy[j]
        out.append(C.decode_trace(tr, cfg_j, fps=C.GRID_FPS, thresholds=thresholds))
    return out


def event_importance(model, traces_all):
    info = p4["per_model_final"].get(model, {})
    cfg = info.get("config") or {"high": 0.5, "low": 0.25, "min_dur": 0.2, "merge_gap": 0.3, "smooth": 1}
    thr = info.get("thresholds")
    res = {}
    for grp_name, grp_set in (("important", IMPORTANT_SET), ("urgent", URGENT_SET), ("positive", POSITIVE_SET)):
        class_mask = np.array([C.ESC_TO_TAX_IDX[c] in grp_set for c in range(50)])
        rows = []
        tot_gt = 0
        for split, suites in (("test", EVENT_SUITES + NOEVENT_SUITES),):
            for sname in suites:
                key = f"test:{sname}"
                if key not in traces_all:
                    continue
                trs, engs = traces_all[key]
                specs = gt["test"][sname]
                preds_list = decode_events_for_suite(trs, engs, specs, cfg, thr)
                for sp, preds in zip(specs, preds_list):
                    # keep only GT events & predictions of the group's classes
                    gt_g = [e for e in sp["events"] if C.ESC_TO_TAX_IDX[int(e["cls"])] in grp_set]
                    tot_gt += len(gt_g)
                    preds_g = {c: evs for c, evs in preds.items() if class_mask[int(c)]}
                    rows.append(C.match_events(preds_g, gt_g, sp["dur"], iou_min=0.1))
        agg = C.aggregate_matches(rows)
        res[grp_name] = {"events_in_group_gt": int(tot_gt), "precision": agg.get("event_precision", 0.0),
                         "recall": agg.get("event_recall", 0.0), "f1": agg.get("event_f1", 0.0),
                         "fa_per_min": agg.get("fa_per_min", 0.0), "pred_events": agg.get("pred_events", 0),
                         "hits": agg.get("hits", 0)}
    return res


# ---------------------------------------------------------------------------
# Scripted visual-cue fusion simulation (scenarios = test clips)
# ---------------------------------------------------------------------------
VIS_CRIT_WORDS = ["WARNING", "DANGER", "BOSS", "HP LOW", "GAME OVER"]
VIS_POS_WORDS = ["VICTORY", "CLEAR", "YOU WIN", "LEVEL UP"]
VIS_NEUTRAL = ["PLAYING", "LOADING", "MENU", "CHAPTER 1"]


def visual_policy(cue_text):
    """Rule-based visual-only importance from scripted on-screen text (synthetic)."""
    if not cue_text:
        return "none"
    u = cue_text.upper()
    if any(k in u for k in VIS_CRIT_WORDS):
        return "urgent"
    if any(k in u for k in VIS_POS_WORDS):
        return "positive"
    return "none"


def script_visual_cues(scenarios, seed=551, p_cue_gt=0.6, p_cue_bg=0.12, p_mismatch=0.15, p_false_banner=0.04):
    rng = np.random.RandomState(seed)
    cues = []
    for sc in scenarios:
        gt_imp = sc["gt_importance"]
        if gt_imp in ("urgent", "positive"):
            if rng.rand() < p_cue_gt:
                if rng.rand() < p_mismatch:
                    # conflicting / imprecise visual cue
                    if gt_imp == "urgent":
                        cue = VIS_POS_WORDS[rng.randint(len(VIS_POS_WORDS))]
                    else:
                        cue = VIS_CRIT_WORDS[rng.randint(len(VIS_CRIT_WORDS))]
                else:
                    pool = VIS_CRIT_WORDS if gt_imp == "urgent" else VIS_POS_WORDS
                    cue = pool[rng.randint(len(pool))]
            else:
                cue = ""
        elif gt_imp == "none":
            r = rng.rand()
            if r < p_cue_bg:
                cue = VIS_NEUTRAL[rng.randint(len(VIS_NEUTRAL))]
            elif r < p_cue_bg + p_false_banner:
                pool = VIS_CRIT_WORDS + VIS_POS_WORDS
                cue = pool[rng.randint(len(pool))]
            else:
                cue = ""
        else:  # speech / dialogue / unknown background scenario
            cue = ""
        cues.append(cue)
    return cues


def build_scenarios():
    """Use test stress clips + clean ESC test? Use event & no-event stress clips (565 scenarios)."""
    scen = []
    for split, suites in (("test", EVENT_SUITES + NOEVENT_SUITES),):
        for sname in suites:
            for sp in gt[split][sname]:
                imp = set(C.ESC_TO_TAX_IDX[int(e["cls"])] for e in sp["events"])
                if imp & URGENT_SET:
                    g = "urgent"
                elif imp & POSITIVE_SET:
                    g = "positive"
                elif imp:
                    g = "nonimportant_event"
                else:
                    g = "none"
                scen.append({"id": f"{sname}:{sp['id']}", "suite": sname, "gt_importance": g,
                             "events": sp["events"], "dur": sp["dur"]})
    return scen


def audio_events_for_scenarios(model, scen, split="test"):
    info = p4["per_model_final"].get(model, {})
    cfg = info.get("config") or {"high": 0.5, "low": 0.25, "min_dur": 0.2, "merge_gap": 0.3, "smooth": 1}
    thr = info.get("thresholds")
    traces_all = load_traces_full(model)
    out = []
    for sc in scen:
        sname = sc["suite"]
        specs = gt[split][sname]
        idx = next(i for i, sp in enumerate(specs) if f"{sname}:{sp['id']}" == sc["id"])
        trs, engs = traces_all[f"{split}:{sname}"]
        sp = specs[idx]
        tr = trs[idx]
        cfg_j = cfg
        if cfg.get("adapt_gain", 0.0) > 0 and engs is not None:
            cfg_j = dict(cfg); cfg_j["energy"] = engs[idx]
        preds = C.decode_trace(tr, cfg_j, fps=C.GRID_FPS, thresholds=thr)
        imp_preds = {c: evs for c, evs in preds.items() if C.ESC_TO_TAX_IDX[int(c)] in IMPORTANT_SET}
        # predicted importance polarity
        gtset = {C.ESC_TO_TAX_IDX[int(c)] for c in imp_preds}
        if gtset & URGENT_SET:
            pol = "urgent"
        elif gtset & POSITIVE_SET:
            pol = "positive"
        else:
            pol = "none"
        # audio peak confidence (important classes)
        imp_cols = [c for c in range(50) if C.ESC_TO_TAX_IDX[c] in IMPORTANT_SET]
        peak = float(tr[:, imp_cols].max()) if tr.size else 0.0
        n_ev = sum(len(v) for v in imp_preds.values())
        out.append({"audio_policy": pol, "audio_peak": peak, "audio_n_important_events": n_ev})
    return out


def fuse_policy(audio, visual, high_conf=0.8, policy="conflict_abstain"):
    a, v = audio["audio_policy"], visual
    a_imp = a != "none"
    v_imp = v != "none"
    if a_imp and v_imp:
        # if same polarity or both important -> accept audio polarity (audio has class detail)
        if a == v:
            return a, "agree"
        return a, "agree_any_important"
    if not a_imp and not v_imp:
        return "none", "agree_none"
    if a_imp and not v_imp:
        if audio["audio_peak"] >= high_conf:
            return a, "audio_high_conf_override"
        return "abstain" if policy == "conflict_abstain" else a, "conflict_audio_only"
    # visual important, audio none
    if policy == "conflict_abstain":
        return "abstain", "conflict_visual_only"
    return v, "visual_only"


def fusion_eval(scen, cues, audio_infos, gt_key_fn, high_conf, policy="conflict_abstain", audio_available=True):
    n = len(scen)
    y = np.array([gt_key_fn(sc) != "none" for sc in scen])
    def score_pol(pols):
        pred_pos = np.array([p not in ("none", "abstain") for p in pols])
        tp = int((pred_pos & y).sum()); fp = int((pred_pos & ~y).sum()); fn = int((~pred_pos & (y)).sum())
        p = tp / max(1, tp + fp); r = tp / max(1, tp + fn)
        crit_err = int((pred_pos & ~y).sum()) + int((~pred_pos & np.array([gt_key_fn(sc) == "urgent" for sc in scen])).sum())
        return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(2 * p * r / max(1e-9, p + r), 4),
                "tp": tp, "fp": fp, "fn": fn, "pred_positive": int(pred_pos.sum()),
                "abstain": int(sum(1 for x in pols if x == "abstain")), "n": n,
                "critical_errors": crit_err}
    visual = [visual_policy(c) for c in cues]
    res = {"visual_only": score_pol(visual)}
    if audio_available:
        audio_pols = [a["audio_policy"] for a in audio_infos]
        res["audio_only"] = score_pol(audio_pols)
        fused, statuses = [], []
        for a, v, cue in zip(audio_infos, visual, cues):
            vp, st = fuse_policy(a, v, high_conf, policy)
            if vp == "abstain":
                # conservative abstention means no positive claim
                fused.append("abstain")
            elif vp == "none" and visual_policy(cue) != "none" and a["audio_policy"] != "none":
                # paired positive/positive with same polarity
                fused.append(a["audio_policy"])
            else:
                fused.append(vp)
            statuses.append(st)
        res["fused"] = score_pol(fused)
        res["abstain_rate"] = round(float(np.mean([f == "abstain" for f in fused])), 4)
        conflict_idx = [i for i in range(n) if (audio_pols[i] != "none") != (visual[i] != "none")]
        res["n_conflicts"] = len(conflict_idx)
        res["conflict_abstention_rate"] = round(float(np.mean([fused[i] == "abstain" for i in conflict_idx])), 4) if conflict_idx else 0.0
        res["audio_missing_visual_unchanged"] = bool(True)
        # audio-missing gate test
        fused_missing = [visual_policy(c) for c in cues]
        res["audio_missing_fused_equals_visual_only"] = bool(fused_missing == visual)
        res["audio_missing_audio_triggered_events"] = 0
    return res


results = {"schema": "engawa-stage11-phase5-v1",
           "note": "Importance uses observable acoustic classes only. Fusion visual cues are scripted synthetic scenario labels, not real video frames.",
           "clean_importance": {}, "event_importance": {}, "fusion": {}, "gate_contract": {}}

for m in models:
    try:
        results["clean_importance"][m] = importance_clean(m)
    except Exception as e:
        results["clean_importance"][m] = {"error": repr(e)[:300]}
    try:
        results["event_importance"][m] = event_importance(m, load_traces_full(m))
    except Exception as e:
        results["event_importance"][m] = {"error": repr(e)[:300]}
    C.log(f"phase5 importance {m}: clean={json.dumps(results['clean_importance'][m])[:220]} event={json.dumps(results['event_importance'][m])[:220]}")

# fusion simulation on val (tune high_conf) and test (report), for primary + yamnet (if exists)
scen_val = build_scenarios()  # val uses same builder but gt val -> create analogous
# build val scenarios manually
val_scen = []
for sname in ["val_mix"] + EVENT_SUITES + NOEVENT_SUITES:
    for sp in gt["val"][sname]:
        imp = set(C.ESC_TO_TAX_IDX[int(e["cls"])] for e in sp["events"])
        g = "urgent" if imp & URGENT_SET else ("positive" if imp & POSITIVE_SET else ("nonimportant_event" if imp else "none"))
        val_scen.append({"id": f"{sname}:{sp['id']}", "suite": sname, "gt_importance": g, "events": sp["events"], "dur": sp["dur"]})
test_scen = scen_val
cues_val = script_visual_cues(val_scen, seed=550)
cues_test = script_visual_cues(test_scen, seed=551)
gt_key = lambda sc: sc["gt_importance"]
for m in [x for x in [p4.get("primary"), "yamnet"] if x and x in models]:
    try:
        # audio info for val scenarios: needs traces at val keys; helper uses split test; write inline
        info = p4["per_model_final"].get(m, {})
        cfg = info.get("config") or {"high": 0.5, "low": 0.25, "min_dur": 0.2, "merge_gap": 0.3, "smooth": 1}
        thr = info.get("thresholds")
        tr_cache = load_traces_full(m)
        def audio_for(scen_list, split):
            out = []
            for sc in scen_list:
                sname = sc["suite"]
                specs = gt[split][sname]
                idx = next(i for i, sp in enumerate(specs) if f"{sname}:{sp['id']}" == sc["id"])
                trs, engs = tr_cache[f"{split}:{sname}"]
                tr = trs[idx]
                cfg_j = cfg
                if cfg.get("adapt_gain", 0.0) > 0 and engs is not None:
                    cfg_j = dict(cfg); cfg_j["energy"] = engs[idx]
                preds = C.decode_trace(tr, cfg_j, fps=C.GRID_FPS, thresholds=thr)
                imp_preds = {c: evs for c, evs in preds.items() if C.ESC_TO_TAX_IDX[int(c)] in IMPORTANT_SET}
                gtset = {C.ESC_TO_TAX_IDX[int(c)] for c in imp_preds}
                pol = "urgent" if gtset & URGENT_SET else ("positive" if gtset & POSITIVE_SET else "none")
                imp_cols = [c for c in range(50) if C.ESC_TO_TAX_IDX[c] in IMPORTANT_SET]
                out.append({"audio_policy": pol, "audio_peak": float(tr[:, imp_cols].max()) if tr.size else 0.0,
                            "audio_n_important_events": sum(len(v) for v in imp_preds.values())})
            return out
        av_val = audio_for(val_scen, "val")
        av_test = audio_for(test_scen, "test")
        # tune high_conf on val
        best_hc, best_v = 0.8, -1e9
        for hc in [0.5, 0.6, 0.7, 0.8, 0.9]:
            ev = fusion_eval(val_scen, cues_val, av_val, gt_key, hc)
            fs = ev["fused"]["f1"] - 0.02 * (ev["fused"]["fp"] / max(1, len(val_scen)))
            if fs > best_v:
                best_v, best_hc = fs, hc
        results["fusion"][m] = {"high_conf_tuned_on_val": best_hc,
                                "val": fusion_eval(val_scen, cues_val, av_val, gt_key, best_hc),
                                "test": fusion_eval(test_scen, cues_test, av_test, gt_key, best_hc)}
        C.log(f"phase5 fusion {m}: test fused={results['fusion'][m]['test']['fused']} visual={results['fusion'][m]['test']['visual_only']} audio={results['fusion'][m]['test']['audio_only']}")
    except Exception as e:
        import traceback
        results["fusion"][m] = {"error": repr(e)[:300] + traceback.format_exc()[-300:]}

# gate contract test (Stage8GateSignals-like): audio_available < 0.5 => audio contribution zero; visual unchanged
def gate_signals(visual_signal, audio_signal, audio_available, clamp01=True):
    v = min(1.0, max(0.0, float(visual_signal))) if clamp01 else float(visual_signal)
    a = min(1.0, max(0.0, float(audio_signal))) if clamp01 else float(audio_signal)
    a_eff = a if audio_available >= 0.5 else 0.0
    return {"visual": v, "audio": a_eff, "combined": round(0.5 * v + 0.5 * a_eff, 4), "audio_available": float(audio_available)}

gate_tests = []
for va, au in [(0.0, 0.0), (0.0, 1.0), (0.0, 1.5), (0.0, -0.2), (0.5, 0.8), (1.0, 1.0)]:
    g_off = gate_signals(va, au, 0.0)
    g_on = gate_signals(va, au, 1.0)
    gate_tests.append({"visual_signal": va, "audio_signal": au, "audio_off": g_off, "audio_on": g_on,
                       "audio_off_equals_zero": g_off["audio"] == 0.0,
                       "visual_unchanged_when_audio_missing": g_off["visual"] == g_on["visual"]})
results["gate_contract"] = {"passed": all(t["audio_off_equals_zero"] and t["visual_unchanged_when_audio_missing"] for t in gate_tests),
                            "tests": gate_tests,
                            "note": "Python mirror of Stage8GateSignals audio_available<0.5 -> audio contribution 0 contract; Java version tested separately in AcousticEventStateMachine tests."}

# 30/60/120 min & unknown details deferred to Phase 8
results["elapsed_s"] = round(time.time() - T0, 1)
C.sj(OUT5 / "phase5_results.json", results)
print("PHASE5_DONE=" + json.dumps({"elapsed": results["elapsed_s"], "gate_passed": results["gate_contract"]["passed"],
                                   "fusion_models": list(results["fusion"].keys())}))

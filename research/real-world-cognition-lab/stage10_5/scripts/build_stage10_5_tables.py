"""Build Stage 10.5 MODEL_COMPARISON.csv from measured result JSONs (no inference)."""
from __future__ import annotations
import csv, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
S10 = ROOT.parent / "stage10"
RES = ROOT / "results"; S10RES = S10 / "results"


def lj(p, d=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else (d or {})


def main():
    ph1 = lj(RES / "phase1_resolution_fps.json"); se = lj(RES / "semantic_eval.json"); roi = lj(RES / "roi_selector.json")
    gate = lj(RES / "consult_gate_probe.json"); tsc = lj(RES / "teacher_scored.json"); ds = lj(RES / "semantic_dataset_stats.json")
    s10_ort = lj(S10RES / "ort_bench.json"); s10_exp = lj(S10RES / "export_bench.json")
    rows = []
    def add(**kw): rows.append(kw)
    base_meta = {
        "A": ("A_frame_diff", "mean absolute RGB frame difference max over 4 s window", 0, 0),
        "B": ("B_screen_change_analyzer", "ScreenChangeAnalyzer port score max over 4 s window", 0, 0),
        "F": ("F_hud_region_tracking", "relative HUD-region border/edge score max over 4 s window", 0, 0),
        "C": ("C_s8_cnn", "frozen Stage 8 CNN prob max over 4 s window", None, (S10 / "inputs/reused_stage9/s8_vis_cnn.pt").stat().st_size if (S10 / "inputs/reused_stage9/s8_vis_cnn.pt").exists() else None),
        "D": ("D_s9_cnn", "frozen Stage 9 CNN prob max over 4 s window", None, (S10 / "inputs/reused_stage9/s9_vis_cnn.pt").stat().st_size if (S10 / "inputs/reused_stage9/s9_vis_cnn.pt").exists() else None),
        "G_imp": ("G_gameui_net_imp_head", "Stage 10 GameUI-Net important-head prob max over 4 s window", 484366, (S10 / "weights/gameui_net_fp32.pt").stat().st_size if (S10 / "weights/gameui_net_fp32.pt").exists() else None),
        "ocr_cue": ("E_ocr_cue_winocr", "Phase 1 winocr cue count max over window (phase1 960x540 texts)", 0, 0),
        "ocr_nchg": ("E_ocr_numeric_change", "Phase 1 winocr numeric-token change max over window", 0, 0),
    }
    if se:
        hb = se.get("baselines_heldout", {})
        for key, (name, desc, params, nbytes) in base_meta.items():
            v = hb.get(key)
            if not v: continue
            ci = v.get("auroc_heldout_ci95") or [None, None]; pc = v.get("precision_ci95") or [None, None]; rc = v.get("recall_ci95") or [None, None]
            per = v.get("per_split", {})
            add(section="semantic_window_baseline", model=name, eval_setting="semantic held-out titles windows (n=111: 80 events + 31 negatives; 2 fps 160x90 features)",
                n=se["heldout_windows"]["n"], n_pos=se["heldout_windows"]["pos"], auroc=v.get("auroc_heldout"), auroc_ci95_low=ci[0], auroc_ci95_high=ci[1],
                precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"), threshold=v.get("threshold_train_title"),
                precision_ci95_low=pc[0], precision_ci95_high=pc[1], recall_ci95_low=rc[0], recall_ci95_high=rc[1],
                params=params, model_bytes=nbytes, status="measured", source="results/semantic_eval.json",
                notes=desc + "; per_split_auroc=" + json.dumps({k: x.get("auroc") for k, x in per.items()}) + "; train-title threshold; labels are analyst/OCR-assisted annotations, NOT human GT")
        lr = se.get("student_probe", {}).get("LR_8feat_semantic_train_titles", {})
        if lr:
            ci = lr.get("auroc_heldout_ci95") or [None, None]; pc = lr.get("precision_ci95") or [None, None]; rc = lr.get("recall_ci95") or [None, None]
            add(section="semantic_window_baseline", model="student_LR_8feat_semantic_train_titles", eval_setting="semantic held-out titles windows (n=111: 80 events + 31 negatives)",
                n=se["heldout_windows"]["n"], n_pos=se["heldout_windows"]["pos"], auroc=lr.get("auroc_heldout"), auroc_ci95_low=ci[0], auroc_ci95_high=ci[1],
                precision=lr.get("precision"), recall=lr.get("recall"), f1=lr.get("f1"), threshold=lr.get("threshold_train_title"),
                precision_ci95_low=pc[0], precision_ci95_high=pc[1], recall_ci95_low=rc[0], recall_ci95_high=rc[1], params=9, model_bytes=None, status="measured",
                source="results/semantic_eval.json", notes="supervised LR probe on train-title semantic annotations (NOT teacher distillation); features=" + ",".join(lr.get("features", [])) + "; per_split=" + json.dumps({k: x.get("auroc") for k, x in lr.get("per_split", {}).items()}))
        # stream rows
        for key, st in (se.get("stream_heldout_zero_shot") or {}).items():
            p = st.get("pooled", {})
            add(section="semantic_continuous_stream", model=base_meta.get(key, (key,))[0] + "_stream", eval_setting="held-out titles continuous 2 fps stream (13.32 min; 80 annotated events; threshold from train-title windows; 2.5 s matching, 2 s cooldown)",
                n=80, n_pos=80, recall=p.get("recall"), precision=p.get("precision"), f1=round(2 * p.get("precision", 0) * p.get("recall", 0) / max(1e-9, p.get("precision", 0) + p.get("recall", 0)), 4),
                threshold=st.get("threshold"), fp_per_min=p.get("fp_per_min"), duplicate_rate=0.0, status="measured", source="results/semantic_eval.json",
                notes=f"tp={p.get('tp')} fp={p.get('fp')} fn={p.get('fn')} dup={p.get('dup')}; FP as unmatched detections (annotation may be incomplete); labels not human GT")
        sl = se.get("stream_heldout_student_LR", {})
        if sl and "pooled" in sl:
            p = sl["pooled"]
            add(section="semantic_continuous_stream", model="student_LR_8feat_stream", eval_setting="held-out titles continuous 2 fps stream (13.32 min; 80 events)", n=80, n_pos=80,
                recall=p.get("recall"), precision=p.get("precision"), f1=round(2 * p.get("precision", 0) * p.get("recall", 0) / max(1e-9, p.get("precision", 0) + p.get("recall", 0)), 4),
                threshold=sl.get("threshold"), fp_per_min=p.get("fp_per_min"), duplicate_rate=0.0, status="measured", source="results/semantic_eval.json",
                notes=f"tp={p.get('tp')} fp={p.get('fp')} fn={p.get('fn')} dup={p.get('dup')}")
        g = se.get("classifier_G", {}); lt = se.get("student_probe", {}).get("LR_event_type", {})
        add(section="semantic_event_type", model="G_gameui_net_event_type", eval_setting="held-out semantic events (80)", n=80, n_pos=80, f1=g.get("accuracy"), status="measured", source="results/semantic_eval.json",
            notes=f"event-type accuracy on held-out events (semantic-equivalent mapping); confusion matrix in JSON")
        if "accuracy" in lt:
            add(section="semantic_event_type", model="student_LR_event_type", eval_setting="held-out semantic events (80)", n=80, n_pos=80, f1=lt.get("accuracy"), status="measured", source="results/semantic_eval.json",
                notes=f"accuracy={lt.get('accuracy')} macro_f1={lt.get('macro_f1')} (train-title 66 events; 10 classes; tiny data, not adopted)")
    # resolution/FPS key rows
    if ph1:
        for name, w, h in [("160x90", 160, 90), ("320x180", 320, 180), ("640x360", 640, 360), ("960x540", 960, 540)]:
            for f in (1, 2, 5, 10):
                r = ph1.get("feature_rows", {}).get("A", {}).get(f"{name}|{f}")
                rb = ph1.get("feature_rows", {}).get("B", {}).get(f"{name}|{f}"); rf = ph1.get("feature_rows", {}).get("F", {}).get(f"{name}|{f}")
                if not r: continue
                lat = ph1.get("feature_latency", {}).get(name, {})
                add(section="resolution_fps_proxy_ablation", model=f"features_{name}_{f}fps", eval_setting="real game OCR-number-change proxy (13 labeled videos, 1,037 s-windows, automatic proxy labels NOT human GT)",
                    n=r.get("n"), n_pos=r.get("pos"), auroc=r.get("auroc_max"), status="measured", source="RESOLUTION_FPS_ABLATION.csv",
                    notes=f"frame_diff AUROC max/mean={r.get('auroc_max')}/{r.get('auroc_mean')}; screen_change={rb.get('auroc_max') if rb else None}/{rb.get('auroc_mean') if rb else None}; hud_region={rf.get('auroc_max') if rf else None}/{rf.get('auroc_mean') if rf else None}; feature_p50/p95_ms={lat.get('feature_ms_p50')}/{lat.get('feature_ms_p95')}; mean aggregation AUROC in CSV")
        for s in ("160x90", "320x180", "640x360", "960x540", "native_ROI"):
            o = ph1.get("ocr", {}).get(s)
            if not o: continue
            add(section="resolution_fps_ocr_ablation", model=f"winocr_{s}", eval_setting="real game frames (1,245 frames, 16 videos; winocr English only); numeric-change AUROC vs proxy on 1,037 windows",
                n=o.get("proxy_n"), n_pos=o.get("proxy_pos"), auroc=o.get("numeric_change_auroc"), threshold=None, status="measured", source="RESOLUTION_FPS_ABLATION.csv",
                notes=f"nonempty_rate={o.get('nonempty_rate')} digit_frame_rate={o.get('digit_frame_rate')} ocr_p50/p95_ms={o.get('ocr_ms_p50')}/{o.get('ocr_ms_p95')} fed={o.get('fed_size_example')} proxy_pos_detect_rate={o.get('numeric_change_detect_rate_on_proxy_pos')} proxy_neg_detect_rate={o.get('numeric_change_detect_rate_on_proxy_neg')} AP={o.get('numeric_change_ap')}; OCR_engine=winocr English-only (JP/ZH unverified)")
    # ROI selector rows
    if roi:
        for tname, tr in (roi.get("targets") or {}).items():
            for pol_name, pv in (tr.get("hgb_selective") or {}).items():
                add(section="roi_selector_probe", model=f"hgb_{tname}_{pol_name}", eval_setting="held-out title frames (Phase 1 winocr 960x540 digit/nonempty yield target, n=773 frames)",
                    auroc=tr.get("auroc_hgb_heldout"), recall=pv.get("positive_catch_rate"), precision=pv.get("precision_selected"), status="measured", source="results/roi_selector.json",
                    notes=f"call_fraction={pv.get('call_fraction')} relative_positive_yield_vs_always={pv.get('relative_positive_yield_vs_always')}; target is automatic OCR yield, not human GT")
    # gate probe
    if gate:
        for m, v in (gate.get("models") or {}).items():
            if isinstance(v, dict) and "auroc_high_stakes_vs_other" in v:
                add(section="consult_cloud_gate_proxy", model=m, eval_setting="held-out semantic windows high-stakes proxy (44 high-stakes vs 67 other)", n=v["n_high_stakes"] + v["n_other"], n_pos=v["n_high_stakes"],
                    auroc=v["auroc_high_stakes_vs_other"], status="measured_proxy", source="results/consult_gate_probe.json",
                    notes="proxy target = victory/defeat/comeback/retry/death events vs other heldout windows; NOT validated against actual DeepSeek benefit; no paid API")
    # device/runtime rows (Stage 10 measured details; device untested)
    if s10_ort:
        for name, v in (s10_ort.get("models") or {}).items():
            if isinstance(v, dict) and "p95_ms" in v:
                add(section="device_candidate_cpu_proxy", model=f"G_onnx_{name}", eval_setting="ORT 1.32 CPU 1-thread, WSL2 x86_64, 96 fixture windows (Stage 10 measured; copied for reference)",
                    params=484366, model_bytes=v.get("bytes"), cpu_ms=v.get("p95_ms"), status="measured_cpu_proxy_not_android", source="../stage10/results/ort_bench.json",
                    notes=f"p50={v.get('p50_ms')}ms; parity vs FP32: cls={v.get('parity_cls_max_abs')} imp_logit={v.get('parity_imp_max_abs')}; NOT Motorola edge 40")
    # teacher rows (never fabricated)
    measured_teacher = tsc.get("measured") if isinstance(tsc, dict) else None
    if measured_teacher:
        for tag, d in measured_teacher.items():
            for sname, sc in (d.get("subsets") or {}).items():
                add(section="teacher_vlm", model=f"{d.get('summary', {}).get('model', tag)}[{sname}]", eval_setting=f"teacher windows: {sname}", n=sc.get("n"), n_pos=sc.get("n_important"),
                    auroc=None, precision=sc.get("important_precision"), recall=sc.get("important_recall"), threshold=None, cpu_ms=(None if sc is None else None), status="measured_teacher_output_not_GT",
                    source="results/teacher_scored.json", notes=f"F1={sc and round(2*sc.get('important_precision',0)*sc.get('important_recall',0)/max(1e-9, sc.get('important_precision',0)+sc.get('important_recall',0)),4)}; detection_acc={sc.get('detection_accuracy')}; type_acc={sc.get('event_type_accuracy_on_important')}; unfounded_winloss={sc.get('unfounded_win_loss_claim_rate_on_non_terminal')}; teacher pseudo-labels never human GT")
    else:
        for mid in ["Qwen/Qwen3-VL-2B-Instruct", "Qwen/Qwen3-VL-4B-Instruct", "Qwen/Qwen3-VL-8B-Instruct", "facebook/dinov2-small"]:
            add(section="teacher_vlm", model=mid, eval_setting="teacher windows fixture (54 synthetic + semantic + negatives + natural proxy) built; NOT RUN", status="NOT_EXECUTED_GPU_BLOCKED",
                source="results/teacher_scored.json", notes="no GPU session could be created while concurrent engawa-s11-lead held an L4 (CU_USAGE.md); teacher rows left blank rather than fabricated")
    fields = ["section", "model", "eval_setting", "n", "n_pos", "auroc", "auroc_ci95_low", "auroc_ci95_high", "precision", "recall", "f1", "threshold",
              "precision_ci95_low", "precision_ci95_high", "recall_ci95_low", "recall_ci95_high", "fp_per_min", "duplicate_rate", "params", "model_bytes", "cpu_ms", "status", "source", "notes"]
    with (ROOT / "MODEL_COMPARISON.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); wr.writeheader()
        for r in rows: wr.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})
    print("wrote MODEL_COMPARISON.csv", len(rows), "rows")


if __name__ == "__main__":
    main()

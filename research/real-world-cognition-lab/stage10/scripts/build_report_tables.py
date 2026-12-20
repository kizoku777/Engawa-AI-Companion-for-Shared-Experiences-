"""Build MODEL_COMPARISON.csv, ABLATION_RESULTS.csv and TEACHER_COMPARISON.csv from measured Stage 10 JSON files.
No training or inference happens here; missing measurements are written as explicit NOT_EXECUTED rows / blank fields.
"""
from __future__ import annotations
import csv, json, os
from pathlib import Path
ROOT = Path(os.environ.get("S10_ROOT", Path(__file__).resolve().parent.parent))
RES = ROOT / "results"; W = ROOT / "weights"


def lj(p, default=None):
    p = Path(p)
    if not p.exists(): return default
    return json.loads(p.read_text(encoding="utf-8"))


def write_csv(path, rows, fields):
    path = Path(path)
    with path.open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        wr.writeheader()
        for r in rows: wr.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})
    print("wrote", path.name, len(rows), "rows")


def ci(v):
    return v if isinstance(v, (list, tuple)) and len(v) == 2 else [None, None]


def main():
    core = lj(RES / "core_results.json", {})
    temporal = lj(RES / "temporal_results.json", {})
    fusion_ab = lj(RES / "fusion_ablation.json", {})
    export_b = lj(RES / "export_bench.json", {})
    ort_b = lj(RES / "ort_bench.json", {})
    imp = lj(RES / "importance_results.json", {})
    async_r = lj(RES / "async_results.json", {})
    longr = lj(RES / "longrun_results.json", {})

    # ---------------- MODEL_COMPARISON.csv ----------------
    mc_fields = ["family", "model_id", "eval_dataset", "split", "precision", "recall", "f1", "macro_f1", "auroc",
                 "auroc_ci95_low", "auroc_ci95_high", "precision_ci95_low", "precision_ci95_high", "recall_ci95_low", "recall_ci95_high",
                 "n", "n_pos", "threshold", "params", "model_bytes", "cpu_p95_ms", "status", "notes", "source_file"]
    rows = []
    methods = (core.get("synthetic") or {}).get("methods", {})
    desc = {
        "A_frame_diff": ("A frame-diff", "mean abs frame difference (rule baseline)"),
        "B_screen_change_analyzer": ("B ScreenChangeAnalyzer port", "Java ScreenChangeAnalyzer logic ported to numpy; HUD/HUD-importance weighting"),
        "C_s8_cnn": ("C Stage8-CNN", "frozen s8_vis_cnn.pt (Stage 8 frame-pair CNN)"),
        "D_s9_cnn": ("D Stage9-CNN", "frozen s9_vis_cnn.pt (Stage 9 7-channel event CNN)"),
        "E_ocr_rules": ("E OCR+rules", "OCR numeric-token delta + keyword cues (rules)"),
        "F_hud_region_tracking": ("F HUD region tracking", "border/edge HUD-region difference heuristic (no fixed coordinates)"),
        "G_gameui_net": ("G GameUI-Net", "0.484M-param 7-ch CNN, trained on synthetic train templates only (held-out-template eval + zero-shot natural proxy)"),
        "H_fusion": ("H fusion", "G + A/B/F/E clip-level logistic regression (synthetic calibration; natural rows use train-title logistic regression)"),
    }
    meta_sizes = {"C_s8_cnn": ("reused S8 CNN", (ROOT / "inputs/reused_stage9/s8_vis_cnn.pt").stat().st_size if (ROOT / "inputs/reused_stage9/s8_vis_cnn.pt").exists() else None),
                  "D_s9_cnn": ("reused S9 CNN", (ROOT / "inputs/reused_stage9/s9_vis_cnn.pt").stat().st_size if (ROOT / "inputs/reused_stage9/s9_vis_cnn.pt").exists() else None),
                  "G_gameui_net": ("GameUI-Net", (W / "gameui_net_fp32.pt").stat().st_size if (W / "gameui_net_fp32.pt").exists() else None)}
    g_params = (core.get("model_g") or {}).get("params")
    feat_ms = core.get("feature_cpu_ms_per_frame")
    for n, m in methods.items():
        label, d = desc.get(n, (n, ""))
        # synthetic all / known / unknown
        for split_name, mm in [("synthetic_known+unknown", m)] + [(f"synthetic_{sp}", m.get("per_split", {}).get(sp, {})) for sp in ("known", "unknown")]:
            if not mm: continue
            pc, rc = ci(mm.get("precision_ci95")), ci(mm.get("recall_ci95"))
            rows.append({"family": "frame_event_method", "model_id": n, "eval_dataset": "synthetic_20f_clips (18 events, 2 fps, onset frame 8)", "split": split_name,
                         "precision": mm.get("precision"), "recall": mm.get("recall"), "f1": mm.get("f1"), "auroc": mm.get("auroc"),
                         "precision_ci95_low": pc[0], "precision_ci95_high": pc[1], "recall_ci95_low": rc[0], "recall_ci95_high": rc[1],
                         "n": (mm.get("tp", 0) + mm.get("fp", 0) + mm.get("fn", 0) + mm.get("tn", 0)) if mm.get("tp") is not None else None,
                         "n_pos": (mm.get("tp", 0) + mm.get("fn", 0)) if mm.get("tp") is not None else None,
                         "threshold": m.get("threshold_val_f1"), "params": g_params if n == "G_gameui_net" else (0 if n in ("A_frame_diff", "B_screen_change_analyzer", "E_ocr_rules", "F_hud_region_tracking") else None),
                         "model_bytes": meta_sizes.get(n, (None, None))[1] if n in meta_sizes else (0 if n in ("A_frame_diff", "B_screen_change_analyzer", "E_ocr_rules", "F_hud_region_tracking") else None),
                         "cpu_p95_ms": None,
                         "status": "measured_controlled_synthetic",
                         "notes": f"{label}: {d}; synthetic GT = exact injected event labels; synthetic result is NOT real-game generalization",
                         "source_file": "results/core_results.json"})
        # natural proxy
        for key, split_name in [("natural_proxy", "natural_proxy_all_labeled_frames"), ("natural_proxy_test_titles", "natural_proxy_heldout_game_titles")]:
            nm = m.get(key)
            if not nm: continue
            lo, hi = ci(nm.get("auroc_ci95"))
            rows.append({"family": "frame_event_method", "model_id": n, "eval_dataset": "real_open_source_games_1fps_160x90 (OCR numeric-token-change proxy, NOT human GT; 13 videos / 11 titles; held-out = 5 titles)",
                         "split": split_name, "auroc": nm.get("auroc"), "auroc_ci95_low": lo, "auroc_ci95_high": hi,
                         "n": nm.get("n"), "n_pos": nm.get("pos"), "threshold": None,
                         "params": g_params if n == "G_gameui_net" else (0 if n in ("A_frame_diff", "B_screen_change_analyzer", "E_ocr_rules", "F_hud_region_tracking") else None),
                         "model_bytes": meta_sizes.get(n, (None, None))[1] if n in meta_sizes else (0 if n in ("A_frame_diff", "B_screen_change_analyzer", "E_ocr_rules", "F_hud_region_tracking") else None),
                         "cpu_p95_ms": feat_ms if n in ("A_frame_diff", "B_screen_change_analyzer", "E_ocr_rules", "F_hud_region_tracking") else None,
                         "status": "measured_proxy_label",
                         "notes": f"{label}: {d}; natural metric = AUROC/AP against OCR numeric-token-change proxy; AP={nm.get('average_precision')}; not human event GT",
                         "source_file": "results/core_results.json"})
    # quantization / latency variants
    qmodels = {}
    for src_name, src in [("result/export_bench.json", export_b), ("results/ort_bench.json", ort_b)]:
        for k, v in (src.get("models") or {}).items():
            if isinstance(v, dict):
                key = {"onnx_fp32": "fp32", "onnx_fp16": "fp16", "torch_cpu_fp32": "torch_fp32"}.get(k, k)
                qmodels[key] = {**qmodels.get(key, {}), **v, "_src": src_name}
    for k, v in qmodels.items():
        rows.append({"family": "device_candidate_runtime", "model_id": f"G_{k}", "eval_dataset": "ort_bench_inputs (96 calibration/test windows from teacher fixture)",
                     "split": "cpu_proxy_latency_and_parity", "params": g_params, "model_bytes": v.get("bytes"),
                     "cpu_p95_ms": v.get("cpu_p95_ms", v.get("p95_ms")), "auroc": None,
                     "status": "measured_cpu_proxy_not_android" if "error" not in v and (v.get("cpu_p95_ms") or v.get("p95_ms")) else "failed",
                     "notes": ("ORT CPU 1-thread; parity_cls_max_abs=" + str(v.get("parity_cls_max_abs") if "parity_cls_max_abs" in v else v.get("parity_cls_max_abs_diff")) + "; parity_imp_max_abs=" + str(v.get("parity_imp_max_abs") if "parity_imp_max_abs" in v else v.get("parity_imp_max_abs_diff")) + (("; error=" + str(v.get("error"))[:160]) if v.get("error") else "")) if True else "",
                     "source_file": v.get("_src", "")})
    # temporal models
    tm = temporal.get("temporal_models", {}) if temporal else {}
    for name, v in tm.items():
        if not isinstance(v, dict): continue
        rows.append({"family": "temporal_model", "model_id": f"T_{name}", "eval_dataset": "synthetic_120f_sequences (60 s @2 fps; train/val scenarios; test known+unknown templates, 3 scenarios)",
                     "split": "synthetic_temporal_known+unknown", "macro_f1": v.get("macro_f1"), "f1": None,
                     "params": v.get("params", (v.get("states") and f"n_states={v.get('states')}") or None),
                     "status": "measured_controlled_synthetic",
                     "notes": f"10 frame-state labels; severe_false_assertion_rate={v.get('severe_false_assertion_rate')}; ood_uncertain_rate={v.get('ood_uncertain_rate')}; test_mean_binary_entropy={v.get('test_mean_binary_entropy')}; high_conf_coverage={v.get('high_confidence_coverage')}",
                     "source_file": "results/temporal_results.json"})
    for wname, v in (temporal.get("window_feature_classifier", {}) if temporal else {}).items():
        rows.append({"family": "temporal_window_classifier", "model_id": f"T_window_{wname}", "eval_dataset": "synthetic_120f_sequences (60 s @2 fps)",
                     "split": "synthetic_temporal_known+unknown", "macro_f1": v.get("macro_f1"),
                     "status": "measured_controlled_synthetic", "notes": "HistGradientBoosting on trailing window stats; see ABLATION_RESULTS.csv for per-label F1",
                     "source_file": "results/temporal_results.json"})
    write_csv(ROOT / "MODEL_COMPARISON.csv", rows, mc_fields)

    # ---------------- ABLATION_RESULTS.csv ----------------
    ab_fields = ["ablation_group", "variant", "changed_component", "n_features", "precision", "recall", "f1", "macro_f1", "auroc",
                 "known_f1", "unknown_f1", "severe_false_assertion_rate", "duplicate_rate", "non_important_false_trigger_per_min",
                 "status", "notes", "source_file"]
    ab = []
    for name, v in (fusion_ab.get("variants") or {}).items():
        ab.append({"ablation_group": "H_fusion_feature_subset", "variant": name, "changed_component": "feature set: " + ",".join(v.get("features", [])),
                   "n_features": v.get("n_features"), "precision": v.get("precision"), "recall": v.get("recall"), "f1": v.get("f1"),
                   "auroc": v.get("auroc"), "known_f1": v.get("known_f1"), "unknown_f1": v.get("unknown_f1"),
                   "status": "measured_controlled_synthetic", "notes": "clip-level LR trained on synthetic calib clips; threshold tuned on synthetic val; eval = synthetic test_known+unknown clips",
                   "source_file": "results/fusion_ablation.json"})
    for wname, v in (temporal.get("window_feature_classifier", {}) if temporal else {}).items():
        lab = v.get("labels", {})
        nf1 = {k: (lab.get(k, {}) or {}).get("f1") for k in ("danger", "healing", "win", "loss", "comeback", "repeated_failure", "sudden_change", "calm")}
        ab.append({"ablation_group": "temporal_window_length", "variant": f"window_{wname}", "changed_component": f"trailing window frames={v.get('window_frames')} ({v.get('window_s')})",
                   "n_features": None, "macro_f1": v.get("macro_f1"), "status": "measured_controlled_synthetic",
                   "notes": "per-label F1 " + json.dumps(nf1, ensure_ascii=False), "source_file": "results/temporal_results.json"})
    for name, v in tm.items():
        if not isinstance(v, dict): continue
        ab.append({"ablation_group": "temporal_model_family", "variant": name, "changed_component": "model family (TCN / GRU / HMM / rule state machine)",
                   "macro_f1": v.get("macro_f1"), "severe_false_assertion_rate": v.get("severe_false_assertion_rate"),
                   "status": "measured_controlled_synthetic", "notes": f"params={v.get('params')}; thresholds={v.get('thresholds')}", "source_file": "results/temporal_results.json"})
    for run in (longr.get("runs") or []):
        ab.append({"ablation_group": "virtual_longrun_duration", "variant": f"virtual_{run.get('minutes_virtual')}min", "changed_component": "virtual integration duration (synthetic stream, change/cooldown detector)",
                   "precision": run.get("precision"), "recall": run.get("recall"), "f1": run.get("f1"),
                   "duplicate_rate": run.get("duplicate_rate"), "non_important_false_trigger_per_min": run.get("non_important_false_trigger_per_min"),
                   "status": "measured_controlled_synthetic_virtual_time", "notes": f"wall_ms={run.get('wall_ms')} (includes rendering+CPU inference); coefficients reused across durations, only stream length differs",
                   "source_file": "results/longrun_results.json"})
    write_csv(ROOT / "ABLATION_RESULTS.csv", ab, ab_fields)

    # ---------------- TEACHER_COMPARISON.csv ----------------
    t_fields = ["model", "kind", "license", "stage10_status", "synthetic_n", "synthetic_detection_accuracy", "synthetic_important_recall",
                "synthetic_non_important_specificity", "synthetic_important_precision", "synthetic_event_type_accuracy_on_important",
                "synthetic_json_schema_valid_rate", "synthetic_unknown_prediction_rate", "synthetic_brier_detection",
                "natural_proxy_n", "natural_proxy_detection_accuracy", "natural_proxy_important_recall",
                "natural_proxy_non_important_specificity", "natural_proxy_brier_detection",
                "latency_mean_s", "vram_gb", "source", "notes"]
    trows = []
    teacher = core.get("teacher", {})
    tmodels = teacher.get("models", {})
    for key in ("G_gameui_net", "H_fusion"):
        v = tmodels.get(key)
        if not v: continue
        s = v.get("synthetic", {}) or {}; nn = v.get("natural_proxy", {}) or {}
        trows.append({"model": key, "kind": v.get("kind", "student"), "license": "own code/weights (research artifact)", "stage10_status": "measured_stage10_subset",
                      "synthetic_n": s.get("n"), "synthetic_detection_accuracy": s.get("detection_accuracy"), "synthetic_important_recall": s.get("important_recall"),
                      "synthetic_non_important_specificity": s.get("non_important_specificity"), "synthetic_important_precision": s.get("important_precision"),
                      "synthetic_event_type_accuracy_on_important": s.get("event_type_accuracy_on_important"), "synthetic_json_schema_valid_rate": s.get("json_schema_valid_rate"),
                      "synthetic_unknown_prediction_rate": s.get("unknown_prediction_rate"), "synthetic_brier_detection": s.get("brier_detection"),
                      "natural_proxy_n": nn.get("n"), "natural_proxy_detection_accuracy": nn.get("detection_accuracy"),
                      "natural_proxy_important_recall": nn.get("important_recall"), "natural_proxy_non_important_specificity": nn.get("non_important_specificity"),
                      "natural_proxy_brier_detection": nn.get("brier_detection"), "latency_mean_s": None, "vram_gb": None,
                      "source": "results/core_results.json", "notes": (v.get("note", "") + " | " + nn.get("note", "")).strip(" |")})
    # unexecuted teachers
    reason = "NOT_EXECUTED: no GPU allocation was possible (concurrent session engawa-s11-lead blocked new sessions; see CU_USAGE.md); local env also lacks transformers (core log: ModuleNotFoundError on Qwen3-VL ids). Teacher fixture (54 synthetic + natural windows) saved for rerun."
    for mid, lic, extra in [("Qwen/Qwen3-VL-4B-Instruct", "Apache-2.0", "Default Stage 10 teacher; would load via transformers on CUDA."),
                            ("Qwen/Qwen3-VL-2B-Instruct", "Apache-2.0", "Stage 9 observed specificity 0 on its teacher subset; needs re-check."),
                            ("Qwen/Qwen3-VL-8B-Instruct", "Apache-2.0", "Optional stronger teacher (selectable via S10_TEACHERS env); needs more VRAM."),
                            ("facebook/dinov2-small", "Apache-2.0", "Embedding-change teacher; S10_DINO=0 locally.")]:
        trows.append({"model": mid, "kind": "vlm_teacher" if "Qwen" in mid else "embedding_change_teacher", "license": lic,
                      "stage10_status": "NOT_EXECUTED_GPU_BLOCKED", "source": "none (unexecuted)", "notes": reason + " " + extra})
    # Stage 9 reference rows (clearly labelled, not Stage 10 measurements)
    trows.append({"model": "Qwen3-VL-4B-Instruct (Stage 9 reference)", "kind": "vlm_teacher", "license": "Apache-2.0", "stage10_status": "REFERENCE_ONLY_stage9_not_stage10_measurement",
                  "synthetic_detection_accuracy": 0.902, "synthetic_important_recall": 0.792, "synthetic_event_type_accuracy_on_important": 0.375,
                  "latency_mean_s": 2.744, "vram_gb": 9.01, "source": "research/stage9-integrated-perception @ 5f157e6 (Stage 9 teacher report)", "notes": "Stage 9 subset/protocol differ from Stage 10 fixture; cited only for context and NOT merged with Stage 10 measurements."})
    trows.append({"model": "Qwen3-VL-2B-Instruct (Stage 9 reference)", "kind": "vlm_teacher", "license": "Apache-2.0", "stage10_status": "REFERENCE_ONLY_stage9_not_stage10_measurement",
                  "synthetic_non_important_specificity": 0.0, "source": "research/stage9-integrated-perception @ 5f157e6 (Stage 9 teacher report)", "notes": "Stage 9 reported specificity 0; cited only for context."})
    trows.append({"model": "DINOv2-small / CLIP / SigLIP / VideoMAE (Stage 9 reference range)", "kind": "embedding_change_teacher", "license": "mixed (DINOv2 Apache-2.0; VideoMAE CC-BY-NC-4.0; CLIP/SigLIP as listed in Stage 9 audit)", "stage10_status": "REFERENCE_ONLY_stage9_not_stage10_measurement",
                  "source": "research/stage9-integrated-perception @ 5f157e6 (Stage 9 visual teacher report)", "notes": "Stage 9 frozen embedding change AUROC range .17-.41 across these teachers; no per-model Stage 10 rerun."})
    write_csv(ROOT / "TEACHER_COMPARISON.csv", trows, t_fields)
    print("table build done")


if __name__ == "__main__":
    main()

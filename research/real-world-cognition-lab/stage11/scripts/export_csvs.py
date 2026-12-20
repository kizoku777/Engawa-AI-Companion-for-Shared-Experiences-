"""Build comparison CSV tables from measured Phase-2..8 result JSON files (no hand-typed metrics)."""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def load(name, default=None):
    p = RES / name
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def writer(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})
    print("WROTE", path.name, len(rows), "rows")


def fmt(v, n=4):
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int,)):
        return str(v)
    try:
        return round(float(v), n)
    except Exception:
        return str(v)


r23 = load("phase23_results_models.json", {})
r4 = load("phase4_results.json", {})
r5 = load("phase5_results.json", {})
r6 = load("phase6_results.json", {})
r7 = load("phase7_results.json", {})
r8 = load("phase8_results.json", {})

META = {
    "yamnet": {"display": "YAMNet TFLite + 521->50 linear probe (frozen)", "family": "YAMNet reuse",
               "role": "on-device baseline", "license": "YAMNet: Apache-2.0; probe trained on ESC-50: research/non-commercial",
               "params": 26100, "size": "4.13MB (YAMNet TFLite) + 0.10MB (linear head fp32)",
               "android": "YAMNet already optional on-device; head is tiny + pure-Java state machine",
               "latency_note": "TFLite per 0.96s window (host CPU)"},
    "ast": {"display": "AST (MIT/ast-finetuned-audioset-10-10-0.4593) + linear probe", "family": "GPU teacher (clip/window)",
            "role": "teacher", "license": "BSD-3-Clause (model card)", "params": 86594063, "size": "~346MB fp32 + probe",
            "android": "not feasible on-device", "latency_note": "batch8 GPU per 5s window"},
    "clap": {"display": "CLAP (laion/larger_clap_general) + linear probe / zero-shot", "family": "GPU teacher (clip/window)",
             "role": "teacher", "license": "Apache-2.0 (model card); code CC0-1.0", "params": None, "size": "~600-790MB fp32 + probe",
             "android": "not feasible on-device", "latency_note": "batch8 GPU per 5s window"},
    "panns": {"display": "PANNs Cnn14 DecisionLevelMax + 527->50 linear probe", "family": "GPU framewise teacher",
              "role": "teacher", "license": "MIT (repo qiuqiangkong/audioset_tagging_cnn); AudioSet weights", "params": 81837071,
              "size": "~327MB checkpoint + probe", "android": "not feasible on-device (teacher/distill source)",
              "latency_note": "batch8 GPU per 5s clip (framewise 100Hz)"},
    "student9": {"display": "Stage-9 Conformer-lite student (existing, not retrained)", "family": "existing distilled student",
                 "role": "student baseline", "license": "research/non-commercial (ESC-50-derived); 597,706 params",
                 "params": 597706, "size": "2.37MB fp32", "android": "feasible (Stage-9 artifact); still research-only",
                 "latency_note": "batch GPU per 5s clip"},
}


def event_block(model):
    info = r4.get("per_model_final", {}).get(model)
    if info:
        t = info["test"]
        return t
    d = r23.get(model, {}).get("decode_std", {}).get("test", {}).get("event_suites", {})
    return d


teacher_rows = []
for m in ("yamnet", "ast", "clap", "panns", "student9"):
    if m not in r23:
        continue
    e = r23[m]
    meta = META[m]
    ev = event_block(m)
    lat = e.get("info", {}).get("latency_ms_per_window") or e.get("info", {}).get("latency_ms_per_5s_clip") or e.get("info", {}).get("latency_ms_per_clip_batch8") or e.get("info", {}).get("latency_ms_per_clip_batch32")
    if m == "yamnet":
        lat = e.get("info", {}).get("latency_ms_per_5s_clip")
    teacher_rows.append({
        "model": m, "display": meta["display"], "family": meta["family"], "role": meta["role"], "license": meta["license"],
        "params": meta["params"], "size_note": meta["size"],
        "clean_top1": fmt(e["clean"]["test"].get("top1")), "clean_top5": fmt(e["clean"]["test"].get("top5")),
        "clean_macro_f1_argmax": fmt(e["clean"]["test"].get("macro_f1_argmax")),
        "clean_multilabel_f1_default": fmt(e["clean"]["test"].get("multilabel_f1_default")),
        "clean_ece_top1": fmt(e["clean"]["test"].get("ece_top1")),
        "val_clean_top1": fmt(e.get("clean", {}).get("val", {}).get("top1")),
        "clap_zeroshot_top1": fmt((e.get("zero_shot_clean_test") or {}).get("top1")),
        "clap_zeroshot_macro_f1": fmt((e.get("zero_shot_clean_test") or {}).get("macro_f1_argmax")),
        "val_mix_clip_multilabel_f1": fmt(e.get("val_mix_clip", {}).get("macro_f1")),
        "val_mix_clip_precision": fmt(e.get("val_mix_clip", {}).get("macro_precision")),
        "val_mix_clip_recall": fmt(e.get("val_mix_clip", {}).get("macro_recall")),
        "unknown_auroc_max_conf": fmt(e["unknown"].get("auroc_max_conf")),
        "unknown_auroc_neg_entropy": fmt(e["unknown"].get("auroc_neg_entropy")),
        "test_event_precision": fmt(ev.get("event_precision")), "test_event_recall": fmt(ev.get("event_recall")),
        "test_event_f1": fmt(ev.get("event_f1")), "test_onset_mae_s": fmt(ev.get("onset_mae_s"), 3),
        "test_duplicate_rate": fmt(ev.get("duplicate_rate")), "test_fa_per_min": fmt(ev.get("fa_per_min"), 3),
        "test_noevent_fa_per_min": fmt(ev.get("noevent_fa_per_min"), 3),
        "test_background_only_fa_per_min": fmt(ev.get("background_only_fa_per_min"), 3),
        "test_speech_bgm_fa_per_min": fmt(ev.get("speech_bgm_fa_per_min"), 3),
        "latency_ms": fmt(lat, 2), "latency_note": meta["latency_note"],
        "decode_note": "best decoder selected on val in Phase 4" if r4.get("per_model_final") else "standard decode",
    })
fields = list(teacher_rows[0].keys()) if teacher_rows else []
writer(ROOT / "AUDIO_TEACHER_COMPARISON.csv", teacher_rows, fields)

# ---------------- MODEL_COMPARISON.csv ----------------
model_rows = []
for m in ("yamnet", "panns", "ast", "clap", "student9"):
    if m not in r23:
        continue
    meta = META[m]; ev = event_block(m); e = r23[m]
    lat = e.get("info", {}).get("latency_ms_per_window") or e.get("info", {}).get("latency_ms_per_clip_batch8") or e.get("info", {}).get("latency_ms_per_clip_batch32")
    lat = e.get("info", {}).get("latency_ms_per_window") if m == "yamnet" else lat
    model_rows.append({
        "model": ("yamnet_tflite_plus_linear_probe" if m == "yamnet" else m),
        "display": meta["display"], "role": meta["role"] if m != "yamnet" else "baseline/reuse candidate",
        "params": meta["params"],
        "fp32_size_note": meta["size"], "int8_target": "linear head ~26KB int8" if m == "yamnet" else "",
        "android_feasible": "yes (existing YAMNet TFLite + tiny head)" if m == "yamnet" else ("partial (2.37MB existing; research-only)" if m == "student9" else "no (GPU teacher)"),
        "license": meta["license"],
        "clean_top1": fmt(e["clean"]["test"].get("top1")), "clean_macro_f1_argmax": fmt(e["clean"]["test"].get("macro_f1_argmax")),
        "clean_ece_top1": fmt(e["clean"]["test"].get("ece_top1")),
        "unknown_auroc_max_conf": fmt(e["unknown"].get("auroc_max_conf")),
        "val_mix_clip_f1": fmt(e.get("val_mix_clip", {}).get("macro_f1")),
        "test_event_precision": fmt(ev.get("event_precision")), "test_event_recall": fmt(ev.get("event_recall")),
        "test_event_f1": fmt(ev.get("event_f1")), "test_onset_mae_s": fmt(ev.get("onset_mae_s"), 3),
        "test_duplicate_rate": fmt(ev.get("duplicate_rate")), "test_fa_per_min": fmt(ev.get("fa_per_min"), 3),
        "test_background_only_fa_per_min": fmt(ev.get("background_only_fa_per_min"), 3),
        "test_noevent_fa_per_min": fmt(ev.get("noevent_fa_per_min"), 3),
        "latency_ms": fmt(lat, 2), "latency_note": meta["latency_note"],
        "decision": "measured; see FINAL_REPORT",
    })
# Stage-9 existing heuristic reference (cited, not new measurement)
model_rows.append({
    "model": "yamnet_existing_android_heuristic_ref", "display": "Engawa YAMNet 12-group AcousticEvents heuristic (existing Android; cited prior research)",
    "role": "existing baseline (cited)", "params": None, "fp32_size_note": "4.13MB YAMNet TFLite (existing)",
    "int8_target": "", "android_feasible": "yes (already deployed optional)", "license": "Apache-2.0 (YAMNet); in-house rules",
    "clean_top1": "", "clean_macro_f1_argmax": "", "clean_ece_top1": "", "unknown_auroc_max_conf": "", "val_mix_clip_f1": "",
    "test_event_precision": "", "test_event_recall": "", "test_event_f1": "", "test_onset_mae_s": "", "test_duplicate_rate": "",
    "test_fa_per_min": "", "test_background_only_fa_per_min": "", "test_noevent_fa_per_min": "", "latency_ms": 10.0, "latency_note": "cited ~10ms/window host CPU",
    "decision": "cited prior measurements only: ESC-50 8-class Macro-F1 .906/.808 (Perception Lab); Stage 9 integration audio recall 0/.167/.125, window FA 23.5-23.7/min -> NOT sufficient for Stage 11 targets",
})
# Phase-7 KD student
if r7.get("student"):
    st = r7["student"]
    ex = st.get("export", {})
    t = st["test"]
    model_rows.append({
        "model": "tiny_tcn_student_kd", "display": "TinyTCNStudent (CNN+TCN, 5s log-mel -> 125x50 frames, KD from " + str(st.get("teacher_used")) + ")",
        "role": "new distilled student (Phase 7)", "params": st.get("params"),
        "fp32_size_note": f"{st.get('fp32_bytes_est')} B fp32 (est.)", "int8_target": f"{ex.get('int8_bytes', 'n/a')} B dynamic INT8 ONNX",
        "android_feasible": "exported ONNX INT8; on-device integration unverified; research/non-commercial (ESC-50 data)",
        "license": "research/non-commercial only (trained on ESC-50 CC-BY-NC-4.0 derived mixes)",
        "clean_top1": "", "clean_macro_f1_argmax": "", "clean_ece_top1": "", "unknown_auroc_max_conf": "", "val_mix_clip_f1": "",
        "test_event_precision": fmt(t.get("event_precision")), "test_event_recall": fmt(t.get("event_recall")),
        "test_event_f1": fmt(t.get("event_f1")), "test_onset_mae_s": fmt(t.get("onset_mae_s"), 3),
        "test_duplicate_rate": fmt(t.get("duplicate_rate")), "test_fa_per_min": fmt(t.get("fa_per_min"), 3),
        "test_background_only_fa_per_min": fmt(t.get("background_only_fa_per_min"), 3),
        "test_noevent_fa_per_min": fmt(t.get("noevent_fa_per_min"), 3),
        "latency_ms": fmt(ex.get("onnx_int8_cpu_ms_per_clip_batch1") or ex.get("onnx_int8_cpu_ms_per_clip"), 2),
        "latency_note": "ONNX Runtime CPU batch1 host; torch GPU " + str(ex.get("torch_gpu_ms_per_clip_batch16")) + "ms/clip(batch16)",
        "decision": "trained only because teacher advantage exceeded margin; compare against YAMNet reuse below",
    })
elif r7:
    model_rows.append({
        "model": "tiny_tcn_student_kd", "display": "No new KD student trained (decision: teacher advantage below margin)",
        "role": "not trained", "params": "", "fp32_size_note": "", "int8_target": "", "android_feasible": "", "license": "",
        "clean_top1": "", "clean_macro_f1_argmax": "", "clean_ece_top1": "", "unknown_auroc_max_conf": "", "val_mix_clip_f1": "",
        "test_event_precision": "", "test_event_recall": "", "test_event_f1": "", "test_onset_mae_s": "", "test_duplicate_rate": "",
        "test_fa_per_min": "", "test_background_only_fa_per_min": "", "test_noevent_fa_per_min": "",
        "latency_ms": "", "latency_note": "",
        "decision": f"no new model trained: best_teacher={r7.get('decision', {}).get('best_teacher')} advantage={r7.get('decision', {}).get('teacher_advantage')} < margin={r7.get('decision', {}).get('margin')}",
    })
model_rows.append({
    "model": "pure_java_event_state_machine", "display": "AcousticEventStateMachine.java (hysteresis/min-dur/merge/refractory) + audio gate",
    "role": "mobile post-processor (Phase 7)", "params": 0, "fp32_size_note": "0 bytes model (Java code only)", "int8_target": "n/a",
    "android_feasible": "yes (pure Java, no deps)", "license": "in-house (tests/test_state_machine_parity.py 2/2)",
    "clean_top1": "", "clean_macro_f1_argmax": "", "clean_ece_top1": "", "unknown_auroc_max_conf": "", "val_mix_clip_f1": "",
    "test_event_precision": "", "test_event_recall": "", "test_event_f1": "", "test_onset_mae_s": "", "test_duplicate_rate": "",
    "test_fa_per_min": "", "test_background_only_fa_per_min": "", "test_noevent_fa_per_min": "",
    "latency_ms": "<0.01", "latency_note": "pure-Java O(classes) per frame (host test)",
    "decision": "adopted for eventization; Java<->Python parity verified",
})
mfields = ["model", "display", "role", "params", "fp32_size_note", "int8_target", "android_feasible", "license",
           "clean_top1", "clean_macro_f1_argmax", "clean_ece_top1", "unknown_auroc_max_conf", "val_mix_clip_f1",
           "test_event_precision", "test_event_recall", "test_event_f1", "test_onset_mae_s", "test_duplicate_rate",
           "test_fa_per_min", "test_background_only_fa_per_min", "test_noevent_fa_per_min", "latency_ms", "latency_note", "decision"]
writer(ROOT / "MODEL_COMPARISON.csv", model_rows, mfields)

# ---------------- ABLATION_RESULTS.csv ----------------
abl_rows = []
for name, row in r4.get("methods", {}).items():
    if row is None:
        continue
    v, t = row["val"], row["test"]
    abl_rows.append({
        "method": name, "base_model": r4.get("primary"), "config": json.dumps(row.get("config", {}), ensure_ascii=False),
        "val_event_f1": fmt(v.get("event_f1")), "val_event_precision": fmt(v.get("event_precision")),
        "val_event_recall": fmt(v.get("event_recall")), "val_onset_mae_s": fmt(v.get("onset_mae_s"), 3),
        "val_duplicate_rate": fmt(v.get("duplicate_rate")), "val_fa_per_min": fmt(v.get("fa_per_min"), 3),
        "val_noevent_fa_per_min": fmt(v.get("noevent_fa_per_min"), 3), "val_selection_score": fmt(v.get("selection_score")),
        "test_event_f1": fmt(t.get("event_f1")), "test_event_precision": fmt(t.get("event_precision")),
        "test_event_recall": fmt(t.get("event_recall")), "test_onset_mae_s": fmt(t.get("onset_mae_s"), 3),
        "test_duplicate_rate": fmt(t.get("duplicate_rate")), "test_fa_per_min": fmt(t.get("fa_per_min"), 3),
        "test_noevent_fa_per_min": fmt(t.get("noevent_fa_per_min"), 3),
        "test_background_only_fa_per_min": fmt(t.get("background_only_fa_per_min"), 3),
        "test_speech_bgm_fa_per_min": fmt(t.get("speech_bgm_fa_per_min"), 3),
        "test_silence_noise_fa_per_min": fmt(t.get("silence_noise_fa_per_min"), 3),
        "test_pred_per_min": fmt(t.get("pred_per_min"), 3),
        "test_pred_classes": t.get("n_pred_classes"), "test_gt_classes": t.get("n_gt_classes"),
        "gt_events": t.get("gt_events"), "hits": t.get("hits"), "duplicates": t.get("duplicates"), "false_alarms": t.get("false_alarms"),
        "note": (row.get("extra") or {}).get("note", ""),
    })
afields = ["method", "base_model", "config", "val_event_f1", "val_event_precision", "val_event_recall", "val_onset_mae_s",
           "val_duplicate_rate", "val_fa_per_min", "val_noevent_fa_per_min", "val_selection_score",
           "test_event_f1", "test_event_precision", "test_event_recall", "test_onset_mae_s", "test_duplicate_rate",
           "test_fa_per_min", "test_noevent_fa_per_min", "test_background_only_fa_per_min", "test_speech_bgm_fa_per_min",
           "test_silence_noise_fa_per_min", "test_pred_per_min", "test_pred_classes", "test_gt_classes", "gt_events",
           "hits", "duplicates", "false_alarms", "note"]
if abl_rows:
    writer(ROOT / "ABLATION_RESULTS.csv", abl_rows, afields)

print("EXPORT_DONE")

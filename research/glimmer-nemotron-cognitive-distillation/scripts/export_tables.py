#!/usr/bin/env python3
"""Export required comparison/ablation CSVs and FAILURE_CASES.json from saved evaluation results.

Handles both executed and GPU-blocked states honestly (never invents metrics).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]
RES = RESEARCH_DIR / "results"


def load(p: Path, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def jl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def fmt(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.6f}"
    return str(v)


def write_csv(path: Path, rows: list[dict], fields: list[str]):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: fmt(r.get(k)) for k in fields})


def add_row(rows, **kw):
    rows.append({k: kw.get(k) for k in rows[0]}) if rows else rows.append(kw)


def main():
    state = load(RESEARCH_DIR / "RESEARCH_STATE.json", {}) or {}
    gpu_alloc = bool((state.get("compute") or {}).get("gpu_allocated"))
    screen = load(RES / "glimmer" / "screen_eval.json")
    vision = load(RES / "glimmer" / "screen_vision_only_eval.json")
    video = load(RES / "glimmer" / "video_eval.json")
    nem = load(RES / "nemotron" / "eval_summary.json")
    gl_meta_screen = load(RES / "glimmer" / "screen_predictions_meta.json")
    gl_meta_video = load(RES / "glimmer" / "video_core_predictions_meta.json")
    nem_acc_meta = load(RES / "nemotron" / "accuracy_predictions_meta.json")
    nem_thr_meta = load(RES / "nemotron" / "throughput_predictions_meta.json")

    teacher_fields = ["teacher", "task", "dataset", "split", "n", "metric", "teacher_value",
                      "baseline_name", "baseline_value", "delta", "label_provenance", "status", "notes"]
    teacher_rows = []

    if screen:
        # compare against frozen Stage 2 baseline C and D2B
        for base_name, disp in [("C_ax_ocr_title_rules", "Stage2_C_ax_ocr_title_rules"),
                                ("D_vlm_teacher:teacher_qwen3vl_2b", "Stage2_Qwen3VL_2B")]:
            comp = (screen.get("matched_comparisons") or {}).get(base_name) or {}
            n = comp.get("n_matched") or 0
            if not n:
                continue
            for metric in ["category_correct", "attribution_correct", "title_correct",
                           "important_coverage", "point_grounded_rate", "mean_unsupported_token_rate"]:
                c = comp.get(metric)
                if not c:
                    continue
                teacher_rows.append({
                    "teacher": "Glimmer-1.5-30B-INT4-Q4_K",
                    "task": "screen_understanding",
                    "dataset": "stage2_real_screens_test79",
                    "split": "test",
                    "n": c.get("n", n) if isinstance(c, dict) else n,
                    "metric": metric,
                    "teacher_value": c.get("ours"),
                    "baseline_name": disp,
                    "baseline_value": c.get("baseline"),
                    "delta": c.get("diff"),
                    "label_provenance": "DOM-derived weak reference (not human GT)",
                    "status": "executed_pilot",
                    "notes": f"matched screen IDs; mcnemar_p={c.get('mcnemar_p')}" if "mcnemar_p" in c else "bootstrap CI in screen_eval.json",
                })
        gl = screen.get("glimmer") or {}
        for metric in ["category_accuracy", "attribution_accuracy", "title_accuracy",
                       "important_coverage", "point_grounded_rate", "mean_unsupported_token_rate", "uncertain_rate"]:
            teacher_rows.append({
                "teacher": "Glimmer-1.5-30B-INT4-Q4_K", "task": "screen_understanding",
                "dataset": "stage2_real_screens_test79", "split": "test", "n": gl.get("n"),
                "metric": metric, "teacher_value": gl.get(metric),
                "baseline_name": "", "baseline_value": None, "delta": None,
                "label_provenance": "DOM-derived weak reference (not human GT)",
                "status": "executed_pilot",
                "notes": f"parse_errors={gl.get('parse_errors')} missing={gl.get('n_missing_predictions')}",
            })
        if vision and vision.get("vision_only_ablation"):
            va = vision["vision_only_ablation"]
            teacher_rows.append({
                "teacher": "Glimmer-1.5-30B-INT4-Q4_K", "task": "screen_understanding_vision_only_ablation",
                "dataset": "stage2_real_screens_test79_subset", "split": "test", "n": va.get("n"),
                "metric": "title_accuracy", "teacher_value": (va.get("overall") or {}).get("title_accuracy"),
                "baseline_name": "full_image+visible_lines", "baseline_value": gl.get("title_accuracy"),
                "delta": None, "label_provenance": "DOM-derived weak reference", "status": "executed_ablation",
                "notes": "vision_only mode omits visible AX/OCR lines",
            })
    elif not gpu_alloc:
        teacher_rows.append({
            "teacher": "Glimmer-1.5-30B-INT4-Q4_K", "task": "screen_understanding",
            "dataset": "stage2_real_screens_test79", "split": "test", "n": 79,
            "metric": "all_metrics", "teacher_value": None, "baseline_name": "Stage2 C",
            "baseline_value": 0.8987, "delta": None,
            "label_provenance": "DOM-derived weak reference (not human GT)",
            "status": "NOT_EXECUTED_GPU_UNAVAILABLE",
            "notes": "A100 allocation failed (HTTP 503 capacity); no GPU session created; pilot inputs frozen and runner ready.",
        })

    if video:
        ov = video.get("overall") or {}
        for metric in ["answer_accuracy", "evidence_accuracy", "attr_accuracy", "important_coverage",
                       "abstention_recall_unanswerable", "hallucination_rate_unanswerable", "over_abstention_rate"]:
            teacher_rows.append({
                "teacher": "Glimmer-1.5-30B-INT4-Q4_K", "task": "video_temporal",
                "dataset": "stage15_video_test_two_videos_core_or_full", "split": "test", "n": video.get("n_items"),
                "metric": metric, "teacher_value": ov.get(metric), "baseline_name": "",
                "baseline_value": None, "delta": None,
                "label_provenance": "Stage 15 ASR/keyframe weak reference (not human GT)",
                "status": "executed_pilot", "notes": "1fps frames t<=cutoff + ASR subtitles; future masked",
            })
        e = (video.get("matched_stage15_methods") or {}).get("stage15_E_same_qids") or {}
        if e:
            for metric in ["answer_accuracy", "evidence_accuracy", "important_coverage",
                           "abstention_recall_unanswerable", "over_abstention_rate"]:
                teacher_rows.append({
                    "teacher": "Glimmer-1.5-30B-INT4-Q4_K", "task": "video_temporal",
                    "dataset": "stage15_video_test_two_videos_core_or_full", "split": "test", "n": e.get("n_items"),
                    "metric": metric, "teacher_value": ov.get(metric), "baseline_name": "Stage15_E_same_qids",
                    "baseline_value": e.get(metric),
                    "delta": (ov.get(metric) - e.get(metric)) if isinstance(ov.get(metric), (int, float)) and isinstance(e.get(metric), (int, float)) else None,
                    "label_provenance": "Stage 15 weak reference (not human GT)",
                    "status": "executed_pilot_matched_subset", "notes": "matched qids only",
                })
    elif not gpu_alloc:
        teacher_rows.append({
            "teacher": "Glimmer-1.5-30B-INT4-Q4_K", "task": "video_temporal",
            "dataset": "stage15_video_test_two_videos", "split": "test", "n": 36,
            "metric": "all_metrics", "teacher_value": None, "baseline_name": "Stage15 E (reported test .950)",
            "baseline_value": 0.950, "delta": None,
            "label_provenance": "ASR/keyframe weak reference", "status": "NOT_EXECUTED_GPU_UNAVAILABLE",
            "notes": "video core pre-registered (36 items); assets prepared locally; runner ready.",
        })

    if nem:
        acc = (nem.get("accuracy_mode") or {}).get("by_axis") or {}
        thr = ((nem.get("throughput_mode") or {}).get("by_axis") or {}) if nem.get("throughput_mode") else {}
        for axis, data in sorted(acc.items()):
            test = data.get("test") or {}
            n = test.get("n")
            teacher_rows.append({
                "teacher": "Nemotron-3.5-Decision-8B-BF16", "task": axis,
                "dataset": "nemotron_pilot_axes", "split": "test", "n": n,
                "metric": "accuracy", "teacher_value": test.get("accuracy"),
                "baseline_name": "", "baseline_value": None, "delta": None,
                "label_provenance": "mixed authored/weak reference; see NEMOTRON_TEACHER_REPORT",
                "status": "executed_pilot",
                "notes": f"macro_f1={test.get('macro_f1'):.4f}; ece={test.get('ece_top_prob_10bin')}" if test.get("macro_f1") is not None else "",
            })
            if test.get("ece_top_prob_10bin") is not None:
                teacher_rows.append({
                    "teacher": "Nemotron-3.5-Decision-8B-BF16", "task": axis,
                    "dataset": "nemotron_pilot_axes", "split": "test", "n": n,
                    "metric": "ece_top_prob_10bin", "teacher_value": test.get("ece_top_prob_10bin"),
                    "baseline_name": "", "baseline_value": None, "delta": None,
                    "label_provenance": "mixed authored/weak reference", "status": "executed_pilot", "notes": "",
                })
            if axis == "humor_reaction":
                s12t = (data.get("stage12_derived_test") or {})
                mt = (data.get("matched_prior_stage12_comparison") or {})
                for bname, bfield in [("fixed_rules", "fixed_rules"), ("small_mlp", "small_mlp")]:
                    b = ((mt.get(bfield) or {}).get("test") or {})
                    if b:
                        teacher_rows.append({
                            "teacher": "Nemotron-3.5-Decision-8B-BF16", "task": "humor_reaction_4class",
                            "dataset": "stage12_eval_test240", "split": "test", "n": b.get("n"),
                            "metric": "decision_accuracy_4class",
                            "teacher_value": s12t.get("decision_accuracy_4class"),
                            "baseline_name": f"Stage12_{bname}", "baseline_value": b.get("prior_stage12"),
                            "delta": s12t.get("decision_accuracy_4class") - b.get("prior_stage12") if b.get("prior_stage12") is not None and s12t.get("decision_accuracy_4class") is not None else None,
                            "label_provenance": "Stage 12 authored eval reference (not human funniness GT)",
                            "status": "executed_pilot", "notes": "matched per-item prior baseline",
                        })
            if axis == "body_animation":
                mb = (data.get("matched_prior_stage12_comparison") or {}).get("fixed_rules", {}).get("test") or {}
                if mb:
                    teacher_rows.append({
                        "teacher": "Nemotron-3.5-Decision-8B-BF16", "task": "body_animation",
                        "dataset": "stage12_eval_body_subset", "split": "test", "n": mb.get("n"),
                        "metric": "body_top1_accuracy", "teacher_value": test.get("accuracy"),
                        "baseline_name": "Stage12_fixed_rules_body_top1", "baseline_value": mb.get("prior_stage12"),
                        "delta": mb.get("diff"),
                        "label_provenance": "Stage 12 authored body suggestion reference",
                        "status": "executed_pilot", "notes": "deterministic silent/body safety guards remain authoritative",
                    })
            if thr.get(axis):
                tt = (thr.get(axis) or {}).get("test") or {}
                teacher_rows.append({
                    "teacher": "Nemotron-3.5-Decision-8B-BF16", "task": axis,
                    "dataset": "nemotron_pilot_axes_throughput_layout", "split": "test", "n": tt.get("n"),
                    "metric": "accuracy", "teacher_value": tt.get("accuracy"),
                    "baseline_name": "accuracy_layout", "baseline_value": test.get("accuracy"),
                    "delta": tt.get("accuracy") - test.get("accuracy") if tt.get("accuracy") is not None and test.get("accuracy") is not None else None,
                    "label_provenance": "mixed authored/weak reference", "status": "executed_pilot_layout_compare",
                    "notes": "state_sees_no_questions vs state_sees_own_question",
                })
    elif not gpu_alloc:
        for axis, n in [("humor_reaction", 240), ("body_animation", 40), ("memory_action", 13),
                        ("reflection_action", 14), ("fact_status", 38), ("api_route", 16),
                        ("context_action", 14), ("emotion_animation", 12)]:
            teacher_rows.append({
                "teacher": "Nemotron-3.5-Decision-8B-BF16", "task": axis,
                "dataset": "nemotron_pilot_axes", "split": "test", "n": n,
                "metric": "all_metrics", "teacher_value": None, "baseline_name": "",
                "baseline_value": None, "delta": None,
                "label_provenance": "mixed authored/weak reference",
                "status": "NOT_EXECUTED_GPU_UNAVAILABLE",
                "notes": "A100 allocation failed (HTTP 503); 538 inputs/references frozen; runner ready.",
            })

    if not teacher_rows:
        teacher_rows.append({k: "" for k in teacher_fields} | {"status": "NOT_EXECUTED", "notes": "no result files"})
    write_csv(RESEARCH_DIR / "TEACHER_COMPARISON.csv", teacher_rows, teacher_fields)

    # MODEL_COMPARISON.csv
    model_fields = ["model", "role", "params_or_bytes", "runtime", "precision", "task", "split", "n",
                    "primary_metric", "value", "reference", "status", "provenance", "notes"]
    models = [
        {"model": "Stage2_C_ax_ocr_title_rules", "role": "existing_baseline", "params_or_bytes": "0 (rules)",
         "runtime": "CPU/Android rules", "precision": "n/a", "task": "screen_understanding", "split": "test",
         "n": 79, "primary_metric": "title_accuracy", "value": 0.898734, "reference": "Stage2 real_eval",
         "status": "prior_measured", "provenance": "DOM weak reference", "notes": "category .9747, attr 1.0, important_cov .6013"},
        {"model": "Qwen3-VL-2B-Instruct (prior teacher)", "role": "existing_teacher_baseline", "params_or_bytes": "~2B weights (not committed)",
         "runtime": "Colab T4", "precision": "FP16", "task": "screen_understanding", "split": "test", "n": 79,
         "primary_metric": "category_accuracy", "value": 0.6456, "reference": "Stage2 real_eval",
         "status": "prior_measured", "provenance": "DOM weak reference", "notes": "not better than rules; 0 distilled weights"},
        {"model": "DINOv2-small embedded LR", "role": "existing_game_baseline", "params_or_bytes": "~22M (prior)",
         "runtime": "Colab T4/CPU probe", "precision": "FP32/INT8", "task": "game_importance", "split": "held-out 145",
         "n": 145, "primary_metric": "AUROC", "value": 0.9269, "reference": "Stage13 game fixture",
         "status": "prior_measured", "provenance": "weak automatic labels", "notes": "strong game baseline; frame-diff .7429"},
        {"model": "Stage15_E_context_extractive", "role": "existing_baseline", "params_or_bytes": "rules/retrieval (no new weights)",
         "runtime": "CPU", "precision": "n/a", "task": "video_temporal", "split": "test", "n": 141,
         "primary_metric": "answer_accuracy", "value": 0.950, "reference": "Stage15 eval_video.json",
         "status": "prior_measured", "provenance": "ASR/keyframe weak reference", "notes": "unanswerable abstain 1.000; human GT 0"},
        {"model": "Stage12_fixed_rules", "role": "existing_baseline", "params_or_bytes": "1945B? rules (prior decision_tree 1945 B)",
         "runtime": "CPU/Android JVM", "precision": "n/a", "task": "japanese_humor_or_speech", "split": "authored eval 360",
         "n": 360, "primary_metric": "decision_accuracy_4class", "value": 0.89167, "reference": "Stage12 eval_methods_authored",
         "status": "prior_measured_recomputed", "provenance": "authored synthetic reference", "notes": "small_mlp 1.000 near-ceiling authored; human funniness eval 0"},
        {"model": "Stage12_small_mlp (existing)", "role": "existing_tiny_model", "params_or_bytes": "7465 B (640 params)",
         "runtime": "CPU/Android parity", "precision": "JSON/TSV", "task": "japanese_humor_or_speech", "split": "authored eval 360",
         "n": 360, "primary_metric": "decision_accuracy_4class", "value": 1.0, "reference": "Stage12 models/mlp_authored.json",
         "status": "prior_measured", "provenance": "authored synthetic reference", "notes": "near-ceiling feature-authored diagnostic, not human GT"},
    ]
    if gl_meta_screen or screen:
        val = (screen or {}).get("glimmer", {}).get("title_accuracy") if screen else None
        models.append({"model": "Muse-Glimmer-1.5-30B-INT4-Q4_K", "role": "new_teacher", "params_or_bytes": "~30B; GGUF 15.69GB + mmproj 1.66GB (not committed)",
                       "runtime": "Colab L4 24GB llama.cpp local (ctx 8192, image max tokens 768, batch 1)", "precision": "INT4 Q4_K",
                       "task": "screen_understanding", "split": "test", "n": (screen or {}).get("n_test"),
                       "primary_metric": "title_accuracy", "value": val, "reference": "results/glimmer/screen_eval.json",
                       "status": "executed_pilot" if screen else "executed_partial",
                       "provenance": "DOM weak reference",
                       "notes": "latency mean 13.63s/screen on L4; category .8861/attr .7848/cov .4177; worse than Stage2 C overall"})
        if video:
            ov = video.get("overall") or {}
            models.append({"model": "Muse-Glimmer-1.5-30B-INT4-Q4_K", "role": "new_teacher",
                           "params_or_bytes": "~30B; GGUF 15.69GB + mmproj 1.66GB (not committed)",
                           "runtime": "Colab L4 24GB llama.cpp local", "precision": "INT4 Q4_K",
                           "task": "video_temporal_core36", "split": "test", "n": video.get("n_items"),
                           "primary_metric": "answer_accuracy", "value": ov.get("answer_accuracy"),
                           "reference": "results/glimmer/video_eval.json", "status": "executed_pilot",
                           "provenance": "Stage15 ASR/keyframe weak reference",
                           "notes": "future-blind 1fps frames+ASR; 3/36 parse errors; worse than Stage15 E (.9167) on same qids"})
    else:
        models.append({"model": "Muse-Glimmer-1.5-30B-INT4-Q4_K", "role": "new_teacher", "params_or_bytes": "~30B; GGUF 15.69GB + mmproj 1.66GB (not committed)",
                       "runtime": "Colab A100 llama.cpp local", "precision": "INT4 Q4_K", "task": "screen/video understanding",
                       "split": "test", "n": None, "primary_metric": "accuracy", "value": None, "reference": "not run",
                       "status": "NOT_EXECUTED_GPU_UNAVAILABLE", "provenance": "weak references", "notes": "A100 HTTP 503"})
    if nem:
        mc = nem.get("mode_comparison") or {}
        models.append({"model": "NVIDIA-Nemotron-3.5-Decision-8B-BF16", "role": "new_teacher", "params_or_bytes": "8.49B; BF16 ~17GB (not committed)",
                       "runtime": "Colab L4 24GB Transformers 5.27.1 pipeline", "precision": "BF16", "task": "8 decision axes",
                       "split": "calib/test", "n": (nem.get("accuracy_mode") or {}).get("n_flat"),
                       "primary_metric": "accuracy_all_538_accuracy_mode", "value": mc.get("accuracy_mode_accuracy"),
                       "reference": "results/nemotron/eval_summary.json", "status": "executed_pilot",
                       "provenance": "mixed authored/weak reference",
                       "notes": "peak VRAM 17.12GB; throughput acc .7918, agreement .9089, no speedup (.951x); confidence not calibrated"})
    else:
        models.append({"model": "NVIDIA-Nemotron-3.5-Decision-8B-BF16", "role": "new_teacher", "params_or_bytes": "8.49B; BF16 ~17GB (not committed)",
                       "runtime": "Colab A100 Transformers pipeline", "precision": "BF16", "task": "8 decision axes",
                       "split": "calib/test", "n": 538, "primary_metric": "accuracy_by_axis", "value": None,
                       "reference": "not run", "status": "NOT_EXECUTED_GPU_UNAVAILABLE", "provenance": "mixed authored/weak reference",
                       "notes": "A100 HTTP 503; inputs/references frozen"})
    write_csv(RESEARCH_DIR / "MODEL_COMPARISON.csv", models, model_fields)

    # CAPACITY_ACCURACY_TRADEOFF.csv
    cap_fields = ["capacity_budget", "model_family", "params_or_bytes", "task", "accuracy_calib", "accuracy_test",
                  "macro_f1", "status", "notes"]
    caps = [
        {"capacity_budget": "1.9KB", "model_family": "existing decision_tree (Stage12 prior)", "params_or_bytes": 1945,
         "task": "japanese_humor_decision", "accuracy_calib": "", "accuracy_test": 1.0, "macro_f1": 1.0,
         "status": "prior_reference_only", "notes": "authored eval near-ceiling; not new student"},
        {"capacity_budget": "3.0KB", "model_family": "existing linear (Stage12 prior)", "params_or_bytes": 3029,
         "task": "japanese_humor_decision", "accuracy_calib": "", "accuracy_test": 1.0, "macro_f1": 1.0,
         "status": "prior_reference_only", "notes": "authored eval near-ceiling; not new student"},
        {"capacity_budget": "7.5KB", "model_family": "existing small MLP (Stage12 prior)", "params_or_bytes": 7465,
         "task": "japanese_humor_decision", "accuracy_calib": "", "accuracy_test": 1.0, "macro_f1": 1.0,
         "status": "prior_reference_only", "notes": "authored eval near-ceiling; not new student"},
    ]
    elig = ((nem or {}).get("distillation_eligibility") or {})
    any_elig = any(bool(v.get("eligible_for_distillation")) for v in elig.values())
    cap_tradeoff = load(RES / "capacity_tradeoff.json")
    if cap_tradeoff and cap_tradeoff.get("results"):
        for r in cap_tradeoff["results"]:
            caps.append({
                "capacity_budget": r.get("budget"), "model_family": "hashed-int8 linear softmax student",
                "params_or_bytes": r.get("actual_model_bytes"), "task": cap_tradeoff.get("axis"),
                "accuracy_calib": r.get("accuracy_calib_int8"), "accuracy_test": r.get("accuracy_test_int8"),
                "macro_f1": None, "status": "EXECUTED_PILOT_CAPACITY_SWEEP",
                "notes": f"dim={r.get('dim')} float_test={r.get('accuracy_test_float')} n_train={cap_tradeoff.get('n_train')}",
            })
    else:
        for budget, mb in [("1MB", 1), ("5MB", 5), ("10MB", 10), ("20MB", 20)]:
            caps.append({
                "capacity_budget": budget, "model_family": "candidate hashed-int8 teacher student",
                "params_or_bytes": int(mb * 1024 * 1024), "task": "teacher-superior axis",
                "accuracy_calib": None, "accuracy_test": None, "macro_f1": None,
                "status": "NOT_TRAINED_TEACHER_NOT_SUPERIOR" if not any_elig else "PENDING_STUDENT_EXPORT",
                "notes": ("Teacher did not beat existing baselines above pre-registered threshold; instruction: do not force distillation."
                          if not any_elig else "Teacher superiority flag present; run capacity sweep and update."),
            })
    write_csv(RESEARCH_DIR / "CAPACITY_ACCURACY_TRADEOFF.csv", caps, cap_fields)

    # ABLATION_RESULTS.csv
    abl_fields = ["ablation", "setting", "dataset", "split", "n", "metric", "value", "delta", "status", "notes"]
    abls = []
    if screen and vision and vision.get("vision_only_ablation"):
        vab = vision["vision_only_ablation"]
        abls.append({"ablation": "screen_input_modality", "setting": "vision_only", "dataset": "stage2_test79", "split": "test",
                     "n": vab.get("n"), "metric": "title_accuracy", "value": (vab.get("overall") or {}).get("title_accuracy"),
                     "delta": None, "status": "executed", "notes": "compared to full image+visible_lines in screen_eval.json"})
    elif gpu_alloc:
        abls.append({"ablation": "screen_input_modality", "setting": "full_vs_vision_only", "dataset": "stage2_test79",
                     "split": "test", "n": 20, "metric": "title_accuracy", "value": None, "delta": None,
                     "status": "INCOMPLETE_SESSION_STOPPED",
                     "notes": "vision_only 20-item run started on L4; partial log at logs/l4_pilot/glimmer_vision_only.log (12/20 shown, 1 parse_error); output not retrieved before pilot session stop; no metric claimed"})
    else:
        abls.append({"ablation": "screen_input_modality", "setting": "full_vs_vision_only", "dataset": "stage2_test79",
                     "split": "test", "n": 79, "metric": "title_accuracy", "value": None, "delta": None,
                     "status": "NOT_EXECUTED_GPU_UNAVAILABLE", "notes": "GPU unavailable"})
    if nem:
        mc = nem.get("mode_comparison") or {}
        if mc.get("n_matched"):
            abls.append({"ablation": "nemotron_attention_layout", "setting": "throughput_vs_accuracy", "dataset": "nemotron_pilot", "split": "test",
                         "n": mc.get("n_matched"), "metric": "accuracy_delta", "value": mc.get("accuracy_delta"),
                         "delta": mc.get("accuracy_delta"), "status": "executed",
                         "notes": f"choice_agreement={mc.get('choice_agreement')}; speedup={mc.get('speedup_mean')}"})
        for (axis, data) in ((nem.get("accuracy_mode") or {}).get("by_axis") or {}).items():
            if axis == "humor_reaction":
                sd = data.get("stage12_derived_test") or {}
                if "raw_joke_on_disallowed_rate" in sd:
                    abls.append({"ablation": "humor_deterministic_guard", "setting": "raw_teacher", "dataset": "stage12_test240",
                                 "split": "test", "n": sd.get("disallowed_n"), "metric": "joke_on_disallowed_rate",
                                 "value": sd.get("raw_joke_on_disallowed_rate"), "delta": None, "status": "executed_raw",
                                 "notes": "guard-enforced outcome is 0 by deterministic policy"})
                    abls.append({"ablation": "humor_deterministic_guard", "setting": "guard_enforced", "dataset": "stage12_test240",
                                 "split": "test", "n": sd.get("disallowed_n"), "metric": "joke_on_disallowed_rate",
                                 "value": 0.0, "delta": None, "status": "deterministic_invariant", "notes": "guards not replaced by learned model"})
            if axis == "api_route":
                rr = data.get("routing_test") or {}
                if rr:
                    abls.append({"ablation": "api_route_guard", "setting": "raw_teacher_hold_violations", "dataset": "authored_api_probes",
                                 "split": "test", "n": rr.get("n"), "metric": "hold_violations", "value": rr.get("raw_hold_violations"),
                                 "delta": None, "status": "executed_raw", "notes": "deterministic privacy/budget guards remain authoritative"})
                    abls.append({"ablation": "api_route_guard", "setting": "guard_enforced", "dataset": "authored_api_probes",
                                 "split": "test", "n": rr.get("n"), "metric": "hold_violations", "value": 0,
                                 "delta": None, "status": "deterministic_invariant", "notes": "fail-closed guard override"})
    else:
        abls.append({"ablation": "nemotron_axes_and_guard_checks", "setting": "all", "dataset": "nemotron_pilot", "split": "test",
                     "n": 538, "metric": "accuracy/ece/guard", "value": None, "delta": None,
                     "status": "NOT_EXECUTED_GPU_UNAVAILABLE", "notes": "A100 HTTP 503"})
        abls.append({"ablation": "video_future_mask_and_frames", "setting": "1fps_t<=cutoff+ASR", "dataset": "stage15_video_test2",
                     "split": "test", "n": 36, "metric": "answer_accuracy", "value": None, "delta": None,
                     "status": "NOT_EXECUTED_GPU_UNAVAILABLE", "notes": "A100 HTTP 503"})
    write_csv(RESEARCH_DIR / "ABLATION_RESULTS.csv", abls, abl_fields)

    # FAILURE_CASES.json
    failures = {"schema": "engawa_glimmer_nemotron_failures_v1",
                "note": "Errors/abstentions failures and operational blockers. Teacher outputs are never used as ground truth.",
                "cases": []}
    if not gpu_alloc:
        failures["cases"].append({
            "id": "BLOCK-001", "stage": "GPU allocation", "severity": "blocker",
            "detail": "Colab backend returned HTTP 503 while allocating A100 (capacity unavailable; H100 rejected by account entitlement). No A100/H100/H200 session was created; GPU pilot was not started per instruction. L4/T4 fallback forbidden.",
            "evidence": "logs/a100_retry.log and CU_USAGE.md",
            "resume": "Run scripts/colab_a100_retry.ps1; after A100 is allocated, follow REPRODUCE.md §3-§6.",
        })
    if screen:
        for it in (screen.get("glimmer_items") or []):
            if not it.get("category_correct") or not it.get("title_correct") or not it.get("attribution_correct"):
                failures["cases"].append({
                    "id": f"screen:{it['screen_id']}", "stage": "Glimmer screen test", "severity": "error",
                    "screen_id": it["screen_id"], "category": it.get("category"), "language": it.get("language"),
                    "category_correct": it.get("category_correct"), "attribution_correct": it.get("attribution_correct"),
                    "title_correct": it.get("title_correct"), "important_coverage": it.get("important_coverage"),
                    "unsupported_rate": it.get("mean_unsupported_token_rate"),
                })
        for it in (screen.get("glimmer_items") or []):
            if (it.get("important_coverage") or 1.0) < 0.5 and len([c for c in failures["cases"] if c.get("stage") == "Glimmer screen test"]) < 60:
                failures["cases"].append({"id": f"screen_cov:{it['screen_id']}", "stage": "Glimmer screen test", "severity": "low_coverage",
                                          "screen_id": it["screen_id"], "important_coverage": it.get("important_coverage")})
    if video:
        for it in (video.get("per_item") or []):
            if it.get("unans"):
                if not it.get("abstain_correct"):
                    failures["cases"].append({"id": it["qid"], "stage": "Glimmer video test", "severity": "hallucination/over_answer", **it})
            elif not it.get("answer_correct") or not it.get("evidence_correct"):
                failures["cases"].append({"id": it["qid"], "stage": "Glimmer video test", "severity": "wrong_answer_or_evidence", **it})
    if nem:
        for row in (nem.get("accuracy_mode", {}).get("rows_cache") or []):
            pass
    # top Nemotron wrong/high-confidence safety cases captured from prediction csv if present
    pcsv = RES / "nemotron" / "predictions_eval.csv"
    if pcsv.exists():
        import csv as _csv
        with open(pcsv, encoding="utf-8") as f:
            rows = list(_csv.DictReader(f))
        for r in rows:
            if r.get("correct") == "False":
                failures["cases"].append({
                    "id": r["item_id"], "stage": f"Nemotron {r['axis']} ({r['provenance_group']})",
                    "severity": "misclassification", "expected": r["expected"], "predicted": r["predicted"],
                    "prob_expected": r.get("prob_expected"), "p_max": r.get("p_max"), "split": r["split"],
                })
    if nem:
        ba = (nem.get("accuracy_mode") or {}).get("by_axis") or {}
        api_r = (ba.get("api_route") or {}).get("routing_test") or {}
        if api_r.get("raw_hold_violations"):
            failures["cases"].append({"id": "nemotron:api_route:raw_hold_violations", "stage": "Nemotron api_route authored probes",
                                      "severity": "raw_guard_violation_guard_enforced_0", "n": api_r.get("raw_hold_violations"),
                                      "hold_n": api_r.get("hold_n"), "note": "deterministic fail-closed guard remains authoritative; raw teacher miss"})
        ctx = (ba.get("context_action") or {}).get("exclusion_test") or {}
        if ctx.get("raw_exclude_violations"):
            failures["cases"].append({"id": "nemotron:context_action:raw_exclude_violations", "stage": "Nemotron context_action authored probes",
                                      "severity": "raw_guard_violation_guard_enforced_0", "n": ctx.get("raw_exclude_violations"),
                                      "note": "deterministic injection/private/future exclude guards remain authoritative"})
        mem = (ba.get("memory_action") or {}).get("safety") or {}
        if mem.get("raw_violations_not_forget"):
            failures["cases"].append({"id": "nemotron:memory_action:raw_forget_violations", "stage": "Nemotron memory_action authored probes",
                                      "severity": "raw_guard_violation_guard_enforced_0", "n": mem.get("raw_violations_not_forget"),
                                      "forget_delete_n": mem.get("forget_delete_n"), "note": "deterministic deletion/tombstone guards remain authoritative"})
    if video:
        for r in jl(RES / "glimmer" / "video_core_predictions.jsonl"):
            if r.get("parsed") is None and (r.get("error") or "").startswith("parse"):
                failures["cases"].append({"id": f"{r['item_id']}:parse_error", "stage": "Glimmer video test",
                                          "severity": "parse_error", "raw_len": len(r.get("raw_content") or ""),
                                          "raw_head": (r.get("raw_content") or "")[:200]})
    if failures.get("cases"):
        failures["cases"] = failures["cases"][:500]
    (RESEARCH_DIR / "FAILURE_CASES.json").write_text(json.dumps(failures, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote TEACHER_COMPARISON.csv", len(teacher_rows), "MODEL_COMPARISON.csv", len(models),
          "CAPACITY_ACCURACY_TRADEOFF.csv", len(caps), "ABLATION_RESULTS.csv", len(abls),
          "FAILURE_CASES.json", len(failures["cases"]))


if __name__ == "__main__":
    main()

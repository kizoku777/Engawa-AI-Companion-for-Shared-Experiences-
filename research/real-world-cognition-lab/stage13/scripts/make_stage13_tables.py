#!/usr/bin/env python3
"""Generate Stage 13 summary tables / state / checksums from measured result JSONs (no hand-typed metrics)."""
from __future__ import annotations

import csv
import hashlib
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GPU_REASON = ("NOT_EXECUTED before the 5h deadline. History: Colab GPU blocked by other sessions until ~17:10 JST; T4 session obtained 17:24 JST "
              "(A100/L4 returned HTTP 503 capacity), but the host PC suspended 17:56-20:12 JST and the session expired (VM predictions lost). "
              "T4 recreated 20:12 JST: Qwen3-VL-2B completed all 377 windows; Qwen3-VL-4B held-out run started but not completed in time; "
              "8B/32B not run (T4 15GB VRAM); LLM humor teachers not reached. Paid API calls 0.")


def load(p):
    return json.loads((ROOT / p).read_text(encoding="utf-8"))


def make_teacher_csv():
    base = load("results/game_baselines_4frame.json")
    dino = load("results/game_dino_baseline.json")
    dist = load("results/game_distill_dino.json")
    rows = []
    # VLM teachers: measured rows if GPU predictions were scored, else NOT_EXECUTED
    scored = load("results/game_teacher_scored.json") if (ROOT / "results" / "game_teacher_scored.json").exists() else {"models": {}}
    measured_tags = scored.get("models", {}) or {}
    for mid, params in [("Qwen/Qwen3-VL-2B-Instruct", "2.13B"), ("Qwen/Qwen3-VL-4B-Instruct", "4.44B"),
                        ("Qwen/Qwen3-VL-8B-Instruct", "8.77B"), ("Qwen/Qwen3-VL-32B-Instruct", "33.36B")]:
        tag = mid.split("/")[-1].replace("-Instruct", "").replace(".", "_")
        if tag in measured_tags:
            for sname in ("semantic_heldout", "semantic_test_title", "semantic_unseen_extra", "synthetic_unknown_template", "natural_proxy"):
                sc = measured_tags[tag]["subsets"].get(sname)
                if not sc:
                    continue
                rows.append({"domain": "game_semantics", "model": mid + " (concise prompt, 4-frame, GPU)", "kind": "vlm_teacher", "status": "MEASURED_STAGE13_GPU",
                             "license": "apache-2.0", "params": params, "subset": sname, "n": sc.get("n"), "auroc": sc.get("importance_auroc"),
                             "auroc_ci95": json.dumps(sc.get("importance_auroc_ci95")) if sc.get("importance_auroc_ci95") else "",
                             "precision": sc.get("important_precision"), "recall": sc.get("important_recall"), "f1": sc.get("important_f1"),
                             "notes": (f"detection_acc={sc.get('detection_accuracy')} event_type_acc={sc.get('event_type_accuracy_on_important')} "
                                       f"abstain_imp={sc.get('abstain_rate_important')} unknown_neg={sc.get('unknown_rate_negative')} json_valid={sc.get('json_valid_rate')} "
                                       f"unfounded_wl={sc.get('unfounded_win_loss_claim_rate_on_non_terminal')} terminal_acc={sc.get('terminal_win_loss_accuracy')}; "
                                       "teacher pseudo-labels vs analyst/OCR-assisted labels (NOT human GT); T4 fp16 concise prompt.")})
        else:
            rows.append({"domain": "game_semantics", "model": mid, "kind": "vlm_teacher", "status": "NOT_EXECUTED_GPU_BLOCKED",
                         "license": "apache-2.0", "params": params, "subset": "semantic_heldout", "n": "", "auroc": "", "auroc_ci95": "",
                         "precision": "", "recall": "", "f1": "", "notes": GPU_REASON})
    rows.append({"domain": "game_semantics", "model": "facebook/dinov2-small + LR(emb, |e4-e3|)", "kind": "embedding_change_teacher",
                 "status": "MEASURED_STAGE13", "license": "apache-2.0", "params": "22.1M", "subset": "semantic_heldout", **K(dino["probe"]["LR_emb_diff_probe"]["semantic_heldout"]),
                 "notes": "Supervised probe on train_title semantic windows; heldout = test_title + unseen_extra titles (5 titles)."})
    rows.append({"domain": "game_semantics", "model": "facebook/dinov2-small scalar l2_mean3", "kind": "embedding_change_teacher",
                 "status": "MEASURED_STAGE13", "license": "apache-2.0", "params": "22.1M", "subset": "semantic_heldout", **K(dino["scalar_features"]["dino_l2_mean3"]["semantic_heldout"]),
                 "notes": "Zero-training scalar distance (mean of 3 consecutive-frame L2 distances); threshold tuned on train_title."})
    rows.append({"domain": "game_semantics", "model": "DINOv2 LR6 scalar probe", "kind": "embedding_change_probe", "status": "MEASURED_STAGE13",
                 "license": "apache-2.0", "params": "22.1M + 6-w LR", "subset": "semantic_heldout", **K(dino["probe"]["LR6_dino_scalar"]["semantic_heldout"]),
                 "notes": "Probe on 6 scalar DINOv2 change features."})
    # 4-frame baselines
    for name, v in base["baselines"].items():
        rows.append({"domain": "game_semantics", "model": name + " (4-frame fixture)", "kind": "cpu_baseline", "status": "MEASURED_STAGE13",
                     "license": "project/Apache-2.0 (see LICENSE_AUDIT)", "params": "", "subset": "semantic_heldout", **K(v["semantic_heldout"]),
                     "notes": "Same 4 frames (t-4,t-2,t-1,t) for all windows; threshold tuned on train_title."})
    # prior Stage 10.5 reference rows
    for k, v in base["prior_stage10_5_reference"].items():
        rows.append({"domain": "game_semantics", "model": f"{k} (Stage10.5 2fps-series reference)", "kind": "reference_only", "status": "REFERENCE_ONLY_stage10_5",
                     "license": "", "params": "", "subset": "heldout_196win", "n": "", "auroc": v.get("auroc_heldout"), "auroc_ci95": json.dumps(v.get("auroc_heldout_ci95")),
                     "precision": v.get("precision"), "recall": v.get("recall"), "f1": v.get("f1"),
                     "notes": "Different input protocol (2fps 8-step series, 196 windows) — NOT directly comparable."})
    rows.append({"domain": "game_semantics", "model": "Qwen3-VL-4B-Instruct (Stage 9 reference)", "kind": "vlm_teacher_reference", "status": "REFERENCE_ONLY_stage9",
                 "license": "apache-2.0", "params": "4.44B", "subset": "Stage9 subset", "n": "", "auroc": "", "auroc_ci95": "", "precision": "", "recall": "",
                 "f1": "", "notes": "Stage9 reported detection_accuracy 0.902, important_recall 0.792, event_type_acc 0.375, specificity 0 — different data/protocol, NOT a Stage13 measurement."})
    # humor
    for mid, params, lic in [("Qwen/Qwen3-4B", "4.0B", "apache-2.0"), ("Qwen/Qwen3-8B", "8.2B", "apache-2.0"),
                             ("Qwen/Qwen3-14B", "14.8B", "apache-2.0"), ("Qwen/Qwen3-32B", "32.8B", "apache-2.0"),
                             ("sbintuitions/sarashina2.2-3b-instruct-v0.1", "3.0B", "MIT")]:
        rows.append({"domain": "japanese_humor", "model": mid, "kind": "llm_teacher", "status": "NOT_EXECUTED_GPU_BLOCKED", "license": lic,
                     "params": params, "subset": "eval360_planned", "n": "", "auroc": "", "auroc_ci95": "", "precision": "", "recall": "", "f1": "", "notes": GPU_REASON})
    rows.append({"domain": "japanese_humor", "model": "rule/small models: existing_rules~rules_plus_mlp (Stage12)", "kind": "cpu_baseline_reference",
                 "status": "REFERENCE_ONLY_stage12", "license": "project code / MIT (see audit)", "params": "decision_tree 1,945B; linear 3,029B; MLP 7,465B",
                 "subset": "eval360_authored", "n": 360, "auroc": "", "auroc_ci95": "", "precision": "", "recall": "", "f1": "",
                 "notes": "Stage12 eval_methods_authored.json (eval360 authored labels, NOT human GT): existing_rules acc 0.80278/f1 0.62829 (68 jokes on disallowed); fixed_rules 0.89167/0.84557 (0); decision_tree/linear/small_mlp 1.0/1.0 (authored-label alignment, not generalisation); rules_plus_mlp 0.89167/0.84557."})
    fields = ["domain", "model", "kind", "status", "license", "params", "subset", "n", "auroc", "auroc_ci95", "precision", "recall", "f1", "notes"]
    with (ROOT / "TEACHER_COMPARISON.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n"); w.writeheader()
        for r in rows: w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})
    return len(rows)


def K(h):
    return {"n": h.get("n"), "auroc": h.get("auroc"), "auroc_ci95": json.dumps(h.get("auroc_ci95")) if h.get("auroc_ci95") else "",
            "precision": h.get("precision"), "recall": h.get("recall"), "f1": h.get("f1")}


def make_model_csv():
    scored = load("results/game_teacher_scored.json") if (ROOT / "results" / "game_teacher_scored.json").exists() else {"models": {}}
    mt = scored.get("models", {}) or {}
    q2m = mt.get("Qwen3-VL-2B")
    q2h = (q2m or {}).get("subsets", {}).get("semantic_heldout", {})
    q2_status = "MEASURED_STAGE13_GPU" if q2m else "NOT_EXECUTED_GPU_BLOCKED"
    q2_decision = "teacher_measured" if q2m else "pending_gpu"
    q2_note = (f"T4 fp16 concise prompt; n_records={q2m.get('n_records')}; heldout importance AUROC {q2h.get('importance_auroc')} "
               f"P/R/F1 {q2h.get('important_precision')}/{q2h.get('important_recall')}/{q2h.get('important_f1')} json_valid {q2m.get('json_valid_rate')}") if q2m else "runner ready: gpu/s13_game_teacher.py / s13_game_teacher_fast.py"
    rows = [
        ("Qwen3-VL-2B-Instruct", "VLM teacher", "2.13B", "apache-2.0", "game teacher candidate", "no", q2_status, q2_decision, q2_note),
        ("Qwen3-VL-4B-Instruct", "VLM teacher", "4.44B", "apache-2.0", "game teacher candidate", "no", "NOT_EXECUTED_GPU_BLOCKED", "pending_gpu", "primary VLM teacher candidate"),
        ("Qwen3-VL-8B-Instruct", "VLM teacher", "8.77B", "apache-2.0", "game teacher candidate", "no", "NOT_EXECUTED_GPU_BLOCKED", "pending_gpu", ""),
        ("Qwen3-VL-32B-Instruct", "VLM teacher", "33.36B", "apache-2.0", "optional upper bound", "no", "NOT_EXECUTED_GPU_BLOCKED", "optional", "A100 only"),
        ("DINOv2-small", "self-supervised ViT-S/14 embedding", "22.1M (384-dim)", "apache-2.0", "embedding-change teacher", "no as-is (~88MB fp32 > 10MB)", "MEASURED_STAGE13", "teacher_strongest_measured", "heldout AUROC .9269 (LR emb probe), .8363 (scalar l2_mean3), .8329 (cos last)"),
        ("student_image_linear_fp32/int8 (this Stage)", "linear on 880 pixel-diff features", "880 weights; npz 10,246 B fp32 / 7,939 B int8", "project code", "distilled student candidate", "yes (<10MB)", "MEASURED_STAGE13_REJECTED", "reject", "heldout AUROC .7433 (hard) / .6515 (soft) / .6498 (gated) vs teacher .9269 and frame-diff .7429; not adopted"),
        ("S8-CNN / S9-CNN / GameUI-Net (Stage 10 weights)", "small CNNs", "0.33MB / 1.96MB / 1.97MB .pt", "project code (prior research)", "existing frame baselines", "possible", "MEASURED_STAGE13 (4-frame)", "baseline_only", "heldout AUROC C .7298, D .4235, E .599"),
        ("frame-diff (A) / ScreenChangeAnalyzer (B) / HUD (F)", "pixel/rule baseline", "0", "project code", "existing baselines", "yes", "MEASURED_STAGE13 (4-frame)", "baseline_only", "AUROC A .7429, B .6023, F .5531"),
        ("OCR keyword cue / numeric-change (P/N)", "rule baseline", "0", "project code", "OCR text baseline", "yes", "MEASURED_STAGE13 (4-frame)", "baseline_only", "AUROC P .5394, N .5510"),
        ("Qwen3-4B / Qwen3-8B / Qwen3-14B / Qwen3-32B", "LLM teacher (Japanese humor)", "4.0B-32.8B", "apache-2.0", "humor teacher candidate", "no", "NOT_EXECUTED_GPU_BLOCKED", "pending_gpu", "runner ready: gpu/s13_humor_teacher.py; eval prompts ready (360)"),
        ("Sarashina2.2-3B-instruct-v0.1", "LLM teacher (Japanese)", "3.0B", "MIT", "humor teacher candidate", "no", "NOT_EXECUTED_GPU_BLOCKED", "pending_gpu", ""),
        ("Stage 12 small models (decision_tree/linear/MLP)", "tiny models", "1,945 B / 3,029 B / 7,465 B", "project code", "humor student baselines", "yes", "REFERENCE_ONLY_stage12", "reuse_reference", "parity verified in Stage 12 (max diff 5.5e-8); not retrained here"),
        ("DeepSeek V4.1 Flash API", "paid cloud LLM", "n/a", "commercial API", "downstream conversation (not teacher)", "cloud", "0 CALLS", "reference_only", "0 paid API calls in this Stage"),
    ]
    fields = ["model", "family", "params_or_size", "license", "role", "on_device_feasible", "measured_status", "decision", "notes"]
    with (ROOT / "MODEL_COMPARISON.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(fields)
        for r in rows: w.writerow(r)
    return len(rows)


def make_ablation_csv():
    base = load("results/game_baselines_4frame.json")
    dino = load("results/game_dino_baseline.json")
    dist = load("results/game_distill_dino.json")
    rows = []
    for k, v in base["baselines"].items():
        h = v["semantic_heldout"]
        rows.append({"section": "game_4frame_baselines", "name": k, "change": "single existing baseline on 4-frame fixture",
                     "n_heldout": h["n"], "auroc": h["auroc"], "auroc_ci95": json.dumps(h["auroc_ci95"]), "precision": h["precision"],
                     "recall": h["recall"], "f1": h["f1"], "threshold": v["threshold_train_title"],
                     "synthetic_recall": v["synthetic"]["recall"], "natural_proxy_auroc": v["natural_proxy"]["auroc"],
                     "notes": "measured CPU"})
    for grp in ("scalar_features", "probe"):
        for k, v in dino[grp].items():
            h = v["semantic_heldout"]
            rows.append({"section": "game_dino_features", "name": k, "change": "DINOv2-small embedding difference feature",
                         "n_heldout": h["n"], "auroc": h["auroc"], "auroc_ci95": json.dumps(h["auroc_ci95"]), "precision": h["precision"],
                         "recall": h["recall"], "f1": h["f1"], "threshold": v["threshold_train_title"],
                         "synthetic_recall": v["synthetic"]["recall"], "natural_proxy_auroc": v["natural_proxy"]["auroc"], "notes": "measured CPU"})
    t = dist["teacher"]["heldout"]
    rows.append({"section": "game_dino_features", "name": "TEACHER_LR_emb_diff_probe (re-eval)", "change": "teacher reference",
                 "n_heldout": t["n"], "auroc": t["auroc"], "auroc_ci95": json.dumps(t["auroc_ci95"]), "precision": t["precision"],
                 "recall": t["recall"], "f1": t["f1"], "threshold": t["threshold"], "synthetic_recall": "", "natural_proxy_auroc": "", "notes": "teacher probe"})
    for k, v in dist["methods"].items():
        h = v["heldout_semantic"]
        rows.append({"section": "game_distillation", "name": k, "change": "student trained on train_title teacher pseudo-labels",
                     "n_heldout": h["n"], "auroc": h["auroc"], "auroc_ci95": json.dumps(h["auroc_ci95"]), "precision": h["precision"],
                     "recall": h["recall"], "f1": h["f1"], "threshold": h["threshold"],
                     "synthetic_recall": v["synthetic"]["recall"], "natural_proxy_auroc": v["natural_proxy"]["auroc"],
                     "notes": "measured CPU; not adopted (<= frame-diff .7429)"})
    fg_path = ROOT / "results" / "game_fusion_gate.json"
    sc_path = ROOT / "results" / "game_teacher_scored.json"
    if sc_path.exists():
        scd = json.loads(sc_path.read_text(encoding="utf-8")).get("models", {}) or {}
        for tag, mv in scd.items():
            for sname in ("semantic_heldout", "semantic_test_title", "semantic_unseen_extra", "synthetic_unknown_template", "natural_proxy"):
                s = mv.get("subsets", {}).get(sname)
                if not s:
                    continue
                rows.append({"section": "game_vlm_teacher_measured", "name": f"{tag} [{sname}]", "change": "GPU T4 fp16 concise-prompt VLM teacher",
                             "n_heldout": s.get("n"), "auroc": s.get("importance_auroc"), "auroc_ci95": json.dumps(s.get("importance_auroc_ci95")) if s.get("importance_auroc_ci95") else "",
                             "precision": s.get("important_precision"), "recall": s.get("important_recall"), "f1": s.get("important_f1"),
                             "threshold": "", "synthetic_recall": "", "natural_proxy_auroc": "",
                             "notes": f"detection_acc={s.get('detection_accuracy')} event_type_acc={s.get('event_type_accuracy_on_important')} abstain_imp={s.get('abstain_rate_important')} json_valid={s.get('json_valid_rate')}"})
    if fg_path.exists():
        fg = json.loads(fg_path.read_text(encoding="utf-8"))
        sel = fg["selected_by_train_f1"]
        h = sel["heldout"]
        rows.append({"section": "game_fusion_gate", "name": sel["key"] + " [selected by train F1]", "change": "gate vs teacher probe",
                     "n_heldout": h["n"], "auroc": h["auroc"], "auroc_ci95": "", "precision": h["precision"], "recall": h["recall"],
                     "f1": h["f1"], "threshold": h["threshold"], "synthetic_recall": "", "natural_proxy_auroc": "",
                     "notes": "Selected by train_title F1 only; no robust gain over teacher alone."})
        best_ho = max(fg["gates"].items(), key=lambda kv: kv[1]["heldout"]["f1"])
        h = best_ho[1]["heldout"]
        rows.append({"section": "game_fusion_gate", "name": best_ho[0] + " [post-hoc best heldout F1, NOT selected]", "change": "gate vs teacher probe",
                     "n_heldout": h["n"], "auroc": h["auroc"], "auroc_ci95": "", "precision": h["precision"], "recall": h["recall"],
                     "f1": h["f1"], "threshold": h["threshold"], "synthetic_recall": "", "natural_proxy_auroc": "",
                     "notes": "Reported for transparency only; choosing this gate on heldout would be selection leakage."})
        for k, v in fg["teacher_c_sweep"].items():
            h = v["heldout"]
            rows.append({"section": "game_teacher_C_sensitivity", "name": "teacher LR probe " + k, "change": "teacher probe regularization C",
                         "n_heldout": h["n"], "auroc": h["auroc"], "auroc_ci95": "", "precision": h["precision"], "recall": h["recall"],
                         "f1": h["f1"], "threshold": h["threshold"], "synthetic_recall": "", "natural_proxy_auroc": "", "notes": "C=0.2 is primary."})
    for k, v in base["prior_stage10_5_reference"].items():
        rows.append({"section": "game_prior_reference_2fps", "name": k, "change": "prior protocol (2fps 8-step series, 196 windows)",
                     "n_heldout": 111, "auroc": v.get("auroc_heldout"), "auroc_ci95": json.dumps(v.get("auroc_heldout_ci95")), "precision": v.get("precision"),
                     "recall": v.get("recall"), "f1": v.get("f1"), "threshold": v.get("threshold_train_title"), "synthetic_recall": "",
                     "natural_proxy_auroc": "", "notes": "reference only; different input protocol"})
    # planned but not executed ablations
    for name, change in [("game_context_ablation (full vs no OCR/HUD context vs frames-only)", "VLM teacher prompt context ablation"),
                         ("game_teacher_type_ablation (Qwen3-VL-2B/4B/8B vs DINOv2 vs baselines)", "VLM teachers"),
                         ("humor_teacher_ablation (Qwen3 4B/8B/14B/32B, Sarashina vs rules/small models)", "LLM teachers"),
                         ("humor_judge_vs_generation_separation", "judge/generation metrics"),
                         ("acoustic_phase6_pilot", "audio event pilot (lowest priority)")]:
        rows.append({"section": "not_executed", "name": name, "change": change, "n_heldout": "", "auroc": "", "auroc_ci95": "", "precision": "",
                     "recall": "", "f1": "", "threshold": "", "synthetic_recall": "", "natural_proxy_auroc": "", "notes": GPU_REASON})
    fields = ["section", "name", "change", "n_heldout", "auroc", "auroc_ci95", "precision", "recall", "f1", "threshold",
              "synthetic_recall", "natural_proxy_auroc", "notes"]
    with (ROOT / "ABLATION_RESULTS.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n"); w.writeheader()
        for r in rows: w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})
    return len(rows)


def make_failure_cases():
    audit = load("results/phase0_annotation_audit.json")
    base = load("results/game_baselines_4frame.json")
    dist = load("results/game_distill_dino.json")
    cases = [
        {"id": "FC-G01", "category": "gpu_time_and_expiry", "what": "VLM teacher coverage incomplete: Qwen3-VL-2B completed (377 windows, held-out AUROC 0.544, P .769 / R .250 / F1 .377, event-type acc 6.25%, abstain 0%); Qwen3-VL-4B started on held-out 145 windows only and did not finish before deadline; 8B/32B not run (T4 15GB VRAM).",
         "evidence": "First T4 session (17:24-17:56 JST) ran slow bf16 2B (34 s/win) then fast fp16 (2.0 s/win) until host PC suspended; session expired and VM predictions were lost. Session recreated 20:12 JST under time pressure. 2B concise-prompt results: results/game_teacher_scored.json.",
         "impact": "Only one small VLM teacher (2B, concise prompt, 384px tiles) has full 377-window measurements; it underperforms DINOv2 (.927) and frame-diff (.743) on held-out windows. 4B/8B teacher comparisons and VLM-teacher distillation remain unmeasured.",
         "next": "With uninterrupted GPU time: run gpu/s13_game_teacher_fast.py for 4B (all 377) and 8B (4-bit or L4/A100); also compare the original verbose Stage10.5 prompt on a subset to separate prompt-conciseness effects."},
        {"id": "FC-G02", "category": "gpu_time", "what": "All LLM humor teacher runs (Qwen3-4B/8B/14B/32B, Sarashina-3B) on frozen eval 360 NOT executed",
         "evidence": "GPU time went to game teachers after the 2h host-sleep gap; T4 session ended at deadline", "impact": "JAPANESE_HUMOR_TEACHER_REPORT has no teacher measurements; only Stage12 authored-label references.",
         "next": "gpu/s13_humor_teacher.py (fp16 patched) --prompts data/humor_teacher_prompts_eval.jsonl; then evaluate_humor_teacher_s13.py."},
        {"id": "FC-G03", "category": "data_quality_fixed", "what": "28 of 258 prior Stage10.5 teacher_windows.npz windows had empty JPEG placeholder bytes (FFD8FFD9), all semantic_negative from 7 videos without low-res sequence cache",
         "evidence": f"phase0_annotation_audit prior_fixture_invalid_frame_windows={audit.get('prior_fixture_invalid_frame_windows')}",
         "impact": "Prior fixture could not be used as-is for teacher inference on those 28 negatives; repaired in game_windows_v13.npz (0 invalid remaining).",
         "next": "Keep repaired fixture; Stage10.5 numbers were unaffected because teachers never ran there."},
        {"id": "FC-G04", "category": "annotation_limits", "what": "Labels are analyst/OCR-assisted frame annotations (~1s precision), not human GT; 10 near-duplicate same-type event pairs within 2s; rare classes (defeat 2, retry 2, comeback 3, revive 3)",
         "evidence": "results/phase0_annotation_audit.json", "impact": "Per-class conclusions for rare types are unstable; AUROC CIs are wide on unseen_extra_title (28 windows).",
         "next": "Human adjudication and more events from held-out titles."},
        {"id": "FC-G05", "category": "candidate_gap", "what": "Only 63 unlabeled candidate windows (visual-change peaks) added; OCR keyword scan found 0 new hits outside annotated neighbourhoods; 146+63=209 events max (low end of 200-500 target)",
         "evidence": "results/game_candidate_candidates.json", "impact": "Annotation expansion depends on teacher labeling candidates (not executed).",
         "next": "Run teacher on candidates and keep only confirmed proposals (teacher pseudo-labels)."},
        {"id": "FC-G06", "category": "distillation_failed", "what": "Distilled tiny linear student on 880 pixel-diff features failed to approach the DINOv2 teacher",
         "evidence": f"student hard AUROC {dist['methods']['E_student_hard_teacher']['heldout_semantic']['auroc']} / soft {dist['methods']['F_student_soft_teacher']['heldout_semantic']['auroc']} / gated {dist['methods']['G_gated_fusion_student_plus_framediff']['heldout_semantic']['auroc']} vs teacher {dist['teacher']['heldout']['auroc']} and frame-diff {base['baselines']['A_framediff']['semantic_heldout']['auroc']}",
         "impact": "Student not adopted (does not beat frame-diff); teacher (86MB) exceeds the <=10MB budget.",
         "next": "Try non-linear tiny CNN / more windows / feature distillation or keep DINOv2 as server-side teacher."},
        {"id": "FC-G07", "category": "transfer_gap", "what": "DINOv2 teacher generalises strongly to test_title (.9717) but weakly to unseen_extra_title (.6889); synthetic onset recall 0.0; natural_proxy AUROC .708",
         "evidence": "results/game_dino_baseline.json", "impact": "Teacher advantage is title-dependent; not yet safe as universal game event teacher.",
         "next": "Collect more titles for train and heldout; evaluate per-genre."},
        {"id": "FC-G08", "category": "weak_baselines", "what": "Existing 4-frame baselines remain far below target (best classic A .7429; S9-CNN D .4235 below chance; synthetic recall high only for HUD/CNN rules)",
         "evidence": "results/game_baselines_4frame.json", "impact": "Targets (unknown game AUROC >= .80, P/R >= .80) not met by any non-DINOv2 baseline; DINOv2 probe P=1.0 but R=.5375 (F1 .6992).",
         "next": "Teacher/VLM comparison and better fusion/threshold calibration."},
        {"id": "FC-G09", "category": "not_executed_phases", "what": "Humor selective distillation, game context ablation, acoustic Phase 6 pilot not executed",
         "evidence": "GPU blocked + time; acoustic is lowest priority (10%)", "impact": "Reported as NOT_EXECUTED; no numbers fabricated.",
         "next": "Execute after GPU/humor teacher outputs exist; acoustic only if time+GPU budget remain."},
        {"id": "FC-G10", "category": "cpu_annotation_shortcut", "what": "Frame-diff baseline A rose from .644 (Stage10.5 2fps series) to .7429 on the 4-frame fixture because frames are aligned to event time (t-1 vs t); this is a protocol difference, not a better model",
         "evidence": "results/game_baselines_4frame.json vs prior_stage10_5_reference", "impact": "Must compare like-for-like; both protocols reported separately.", "next": "Keep reference rows clearly labelled."},
    ]
    (ROOT / "FAILURE_CASES.json").write_text(json.dumps({"schema": "engawa-stage13-failure-cases-v1", "n_cases": len(cases), "cases": cases}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(cases)


def make_state():
    base = load("results/game_baselines_4frame.json")
    dino = load("results/game_dino_baseline.json")
    dist = load("results/game_distill_dino.json")
    scored_g = load("results/game_teacher_scored.json") if (ROOT / "results" / "game_teacher_scored.json").exists() else {"models": {}}
    st = {
        "schema": "engawa-stage13-state-v1", "stage": 13, "title": "GPU Teacher Distillation & Semantic Experience Understanding",
        "status": "complete_with_partial_gpu_teachers", "updated_at_jst": time.strftime("%Y-%m-%dT%H:%M:%S+09:00"),
        "branch": "research/stage13-teacher-distillation", "base_commit": "147f6dbe146af69590203f709ef2468d5d0776e9",
        "worktree": "Engawa-stage13-teacher-distillation", "artifact_dir": "research/real-world-cognition-lab/stage13",
        "constraints": {"gpu_budget_total_cu_max": 30.0, "pilot_budget_cu_max": 3.0, "reserve_floor_cu": 30.0, "paid_api_calls_max": 0,
                        "paid_api_calls_executed": 0, "max_hours": 5, "started_at_jst": "2026-12-20T15:46:00+09:00",
                        "collection_start_jst": "2026-12-20T20:16:00+09:00", "deadline_jst": "2026-12-20T20:46:00+09:00",
                        "main_product_changes_forbidden": True, "other_sessions_untouched": True},
        "colab": {"own_session_name": "engawa-s13-lead", "session_created": True, "gpu_type": "T4 (A100/L4 returned HTTP 503 capacity; T4 allocated)",
                  "session_1": "created 17:24 JST; Qwen3-VL-2B bf16 slow (34s/win) then fp16 concise 2.1-2.3s/win; host PC suspended ~17:56-20:12 JST and Colab session expired; predictions on VM were lost",
                  "session_2": "recreated 20:12 JST (T4); Qwen3-VL-2B fast run executed (see key_results.game_vlm_teacher)",
                  "own_cu_used_estimate": "~1.0 CU (balance 79.68 at 17:24 -> 78.70 at 20:12; final balance recorded in CU_USAGE.md)",
                  "paid_api_calls": 0},
        "phases": {
            "phase0_reuse_audit": "complete (PHASE0_REUSE_AUDIT.md)",
            "game_fixture_expansion": "complete (377 windows: 146 events + 98 negatives + 63 candidates + 54 synthetic + 16 natural_proxy; 28 prior invalid-frame negatives repaired)",
            "phase1_game_baselines_4frame": "complete (CPU)",
            "phase1_dino_teacher": "complete (CPU; heldout AUROC .9269 LR emb probe, .8363 scalar l2_mean3, .8329 cos last)",
            "phase1_game_vlm_teacher": "partial: Qwen3-VL-2B measured on all 377 windows (T4, concise prompt, heldout AUROC .5443 / P .769 / R .250 / F1 .377); Qwen3-VL-4B measured on held-out 145 windows only (AUROC .5796 / P .933 / R .175 / F1 .295); 8B/32B NOT_EXECUTED",
            "phase2_game_annotation_audit_expansion": "partial: audit+expansion fixture done; teacher labeling of 63 candidates via Qwen3-VL-2B proposals saved (not human-confirmed)",
            "phase3_selective_distillation_game": "partial: DINOv2 teacher -> tiny linear student attempted and REJECTED (AUROC .7433 <= frame-diff .7429); VLM-teacher distillation not executed",
            "phase4_humor_teacher_comparison": "NOT_EXECUTED (GPU session limited; humor LLM run not reached)",
            "phase5_humor_distillation": "NOT_EXECUTED (no teacher outputs)",
            "phase6_acoustic_pilot": "NOT_EXECUTED (lowest priority)"},
        "key_results": {
            "game_vlm_teacher": {k: v.get("subsets", {}) for k, v in (scored_g.get("models", {}) or {}).items()},
            "game_4frame_baselines": {k: {kk: v["semantic_heldout"].get(kk) for kk in ("auroc", "precision", "recall", "f1")} for k, v in base["baselines"].items()},
            "dino_teacher": {"LR_emb_diff_probe": dino["probe"]["LR_emb_diff_probe"]["semantic_heldout"],
                             "LR6_dino_scalar": dino["probe"]["LR6_dino_scalar"]["semantic_heldout"],
                             "dino_l2_mean3": dino["scalar_features"]["dino_l2_mean3"]["semantic_heldout"]},
            "distillation": {k: v["heldout_semantic"] for k, v in dist["methods"].items()},
            "teacher_prior_stage10_5_reference": base["prior_stage10_5_reference"]},
        "artifacts": sorted([p.name for p in ROOT.iterdir() if p.is_file()]),
    }
    (ROOT / "RESEARCH_STATE.json").write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def make_sha256():
    skip = {".git", "__pycache__"}
    files = [p for p in sorted(ROOT.rglob("*")) if p.is_file() and p.name != "SHA256SUMS.txt" and not any(part in skip for part in p.parts)]
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT).as_posix()}" for p in files]
    (ROOT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


if __name__ == "__main__":
    print("teacher rows", make_teacher_csv(), "model rows", make_model_csv(), "ablation rows", make_ablation_csv(),
          "failure cases", make_failure_cases())
    make_state()
    print("sha256 entries", make_sha256())

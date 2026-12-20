"""Generate RESEARCH_STATE.json and SHA256SUMS.txt for Stage 10.5."""
from __future__ import annotations
import hashlib, json, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; RES = ROOT / "results"


def lj(p, d=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else (d or {})


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""): h.update(chunk)
    return h.hexdigest()


def main():
    ph1 = lj(RES / "phase1_resolution_fps.json"); ds = lj(RES / "semantic_dataset_stats.json"); se = lj(RES / "semantic_eval.json")
    roi = lj(RES / "roi_selector.json"); gate = lj(RES / "consult_gate_probe.json"); tsc = lj(RES / "teacher_scored.json")
    deliverables = ["FINAL_REPORT.md", "REAL_GAME_DATASET_REPORT.md", "RESOLUTION_FPS_ABLATION.csv", "TEACHER_COMPARISON.csv", "DISTILLATION_REPORT.md",
                    "MODEL_COMPARISON.csv", "FAILURE_ANALYSIS.md", "ANDROID_INTEGRATION_HANDOFF.md", "CU_USAGE.md", "REPRODUCE.md"]
    state = {
        "schema": "engawa-stage10_5-research-state-v1", "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "branch": "research/stage10.5-game-teacher-distillation", "base_branch": "research/stage10-game-understanding",
        "base_commit": "49ce508fc8160b7fcc71752c81117032ec36a24e", "worktree": r"C:\Users\junca\AppData\Local\Temp\opencode\stage10.5-game-teacher-distillation",
        "outputs_root": "research/real-world-cognition-lab/stage10_5", "scope": "real-game grounding + teacher distillation; observe/react only; no product changes",
        "gpu": {"acquired": False, "own_sessions_created": 0, "own_cu_used": 0.0, "gpu_budget_cu": 24, "reserve_cu": 20, "preferred_gpu": "A100",
                "attempt": "colab --auth adc new -s engawa-s10.5-lead --gpu A100 -> Allocation refused (precondition failed) at 14:45 2026-12-20",
                "active_other_session": "engawa-s11-lead (L4, not touched)", "balances_cu_observed": {"14:00": 88.13, "14:36": 86.54, "14:39": 86.31, "14:45": 86.08},
                "paid_api_calls": 0, "local_cpu_only": True},
        "deliverables": {d: (ROOT / d).exists() for d in deliverables},
        "deliverables_extra": {"RESEARCH_STATE.json": True, "SHA256SUMS.txt": True, "inputs/semantic_events.json": (ROOT / "inputs/semantic_events.json").exists(),
                               "fixtures/semantic_evidence.npz": (ROOT / "fixtures/semantic_evidence.npz").exists(), "fixtures/teacher_windows.npz": (ROOT / "fixtures/teacher_windows.npz").exists()},
        "tests": {"command": "python -B -X utf8 -m unittest discover -s tests -p \"test_stage10_5.py\" -v", "count": 4, "passed": 4},
        "phase1_resolution_fps": {
            "n_videos": ph1.get("protocol", {}).get("videos"), "n_labeled_videos": 13, "n_seconds": 1037, "proxy_pos": 687,
            "feature_latency_ms": ph1.get("feature_latency"),
            "feature_auroc_160x90": {"fps1": {m: ph1.get("feature_rows", {}).get(m, {}).get("160x90|1") for m in ("A", "B", "F")},
                                      "fps10": {m: ph1.get("feature_rows", {}).get(m, {}).get("160x90|10") for m in ("A", "B", "F")}},
            "feature_auroc_960x540": {"fps1": {m: ph1.get("feature_rows", {}).get(m, {}).get("960x540|1") for m in ("A", "B", "F")},
                                       "fps10": {m: ph1.get("feature_rows", {}).get(m, {}).get("960x540|10") for m in ("A", "B", "F")}},
            "ocr": {k: {kk: v.get(kk) for kk in ("nonempty_rate", "digit_frame_rate", "numeric_change_auroc", "numeric_change_ap", "numeric_change_detect_rate_on_proxy_pos", "numeric_change_detect_rate_on_proxy_neg", "ocr_ms_p50", "ocr_ms_p95", "fed_size_example")} for k, v in (ph1.get("ocr") or {}).items()}
        },
        "semantic_dataset": {k: ds.get(k) for k in ("n_events", "n_negative_windows", "n_videos_with_events", "by_event_type", "by_split", "by_game", "by_subject", "confidence_counts", "n_events_excluding_feed") if k in ds} | {"annotation_type": ds.get("annotation_type")},
        "semantic_eval": {
            "heldout_windows": se.get("heldout_windows"), "train_windows": se.get("train_windows"),
            "heldout_baselines": {k: {"auroc": v.get("auroc_heldout"), "ci95": v.get("auroc_heldout_ci95"), "precision": v.get("precision"), "recall": v.get("recall"), "f1": v.get("f1"), "per_split_auroc": {s: x.get("auroc") for s, x in (v.get("per_split") or {}).items()}} for k, v in (se.get("baselines_heldout") or {}).items()},
            "student_LR": {k: se.get("student_probe", {}).get("LR_8feat_semantic_train_titles", {}).get(k) for k in ("auroc_heldout", "auroc_heldout_ci95", "precision", "recall", "f1", "threshold_train_title")},
            "event_type_accuracy": {"G_gameui_net": se.get("classifier_G", {}).get("accuracy"), "student_LR_10class": se.get("student_probe", {}).get("LR_event_type", {}).get("accuracy")},
            "stream_heldout": {k: v.get("pooled") for k, v in (se.get("stream_heldout_zero_shot") or {}).items()},
            "stream_heldout_student_LR": se.get("stream_heldout_student_LR", {}).get("pooled"),
            "adopted_models": []
        },
        "teacher": {"status": "NOT_EXECUTED_GPU_BLOCKED", "models_not_executed": ["Qwen/Qwen3-VL-2B-Instruct", "Qwen/Qwen3-VL-4B-Instruct", "Qwen/Qwen3-VL-8B-Instruct", "facebook/dinov2-small"],
                    "measured_models": list((tsc.get("measured") or {}).keys()), "window_counts": (tsc.get("window_counts") or {"note": "teacher_windows.npz built: 258 windows (54 synthetic_onset + 120 semantic_event + 68 semantic_negative + 16 natural_proxy)"}),
                    "fixture": "fixtures/teacher_windows.npz (258 windows x 4 JPEG frames)", "distillation_performed": False},
        "probes": {"roi_selector": {"digit960_hgb_auroc": roi.get("targets", {}).get("digit960", {}).get("auroc_hgb_heldout"),
                                    "digit960_top10pct": roi.get("targets", {}).get("digit960", {}).get("hgb_selective", {}).get("top_10pct"),
                                    "cue_or_digit_hgb_auroc": roi.get("targets", {}).get("cue_or_digit960", {}).get("auroc_hgb_heldout")},
                   "consult_gate_proxy": {k: v.get("auroc_high_stakes_vs_other") for k, v in (gate.get("models") or {}).items() if isinstance(v, dict)}},
        "targets": {
            "unknown_game_auroc_ge_0.80": {"met": False, "best_heldout_semantic_window": 0.6621, "method": "F_hud_region"},
            "important_recall_precision_ge_0.85": {"met": False, "best_window_precision": 0.7549, "best_stream_recall": 0.175},
            "false_triggers_le_0.5_per_min": {"met": False, "note": "best FP/min 0.375 only with recall 0.013 (G); others 0.68-3.75/min"},
            "duplicate_rate_lt_5pct": {"met": "by_cooldown_only", "value": 0.0, "note": "near-zero recall"},
            "android_model_budget_le_10mb": {"met": True, "existing_candidate_combined_mb": 0.68, "new_model_adopted": False},
            "teacher_comparison": {"executed": False, "reason": "GPU allocation refused; concurrent engawa-s11-lead"},
            "gpu_acquired": False, "gpu_cu_used": 0.0
        },
        "blockers": ["GPU allocation refused (concurrent engawa-s11-lead L4 session active all window; A100 request refused at 14:45)", "no human-adjudicated semantic GT; dataset 146 events (analyst/OCR-assisted, not human GT), below 200-500 goal", "no game-state telemetry for public recordings", "WinOCR English-only; JP/ZH OCR unverified; Tesseract unavailable", "no Android/TFLite/device measurement"],
        "next_steps": ["Acquire A100/L4 GPU; run Qwen3-VL-2B/4B/8B on fixtures/teacher_windows.npz with native-resolution frames for non-FPS windows; score teacher errors", "Distill only tasks where teacher beats A/F/C/HUD rules on held-out semantic titles", "Human-adjudicate and expand semantic dataset to 200-500+ events across more titles; add game-state telemetry or multi-script OCR for non-FPS titles", "Test single ML Kit/Apache-2.0 OCR on native HUD ROI and device latency on Motorola edge 40"],
        "artifact_counts": {"scripts": len(list((ROOT / "scripts").glob("*.py"))), "tests": len(list((ROOT / "tests").glob("test_*.py"))), "results_json": len(list(RES.glob("*.json"))), "inputs_rapid_ocr": len(list((ROOT / "inputs" / "rapid_ocr").glob("*.json")))}
    }
    (ROOT / "RESEARCH_STATE.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file(): continue
        rel = p.relative_to(ROOT).as_posix()
        if "__pycache__" in rel or rel.endswith(".pyc") or rel in ("SHA256SUMS.txt",): continue
        lines.append(f"{sha256(p)}  {rel}")
    (ROOT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote RESEARCH_STATE.json and SHA256SUMS.txt", len(lines), "files")


if __name__ == "__main__":
    main()

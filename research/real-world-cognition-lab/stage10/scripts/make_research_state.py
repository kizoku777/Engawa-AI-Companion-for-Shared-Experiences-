"""Build RESEARCH_STATE.json from recorded Stage 10 results (no inference)."""
from __future__ import annotations
import json, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; RES = ROOT / "results"; W = ROOT / "weights"


def lj(p, d=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else (d or {})


def main():
    core = lj(RES / "core_results.json"); temporal = lj(RES / "temporal_results.json"); imp = lj(RES / "importance_results.json")
    async_r = lj(RES / "async_results.json"); longr = lj(RES / "longrun_results.json"); nat = lj(RES / "natural_genre_breakdown.json")
    fab = lj(RES / "fusion_ablation.json"); ort = lj(RES / "ort_bench.json"); expb = lj(RES / "export_bench.json")
    methods = {}
    for n, m in (core.get("synthetic", {}).get("methods", {}) or {}).items():
        methods[n] = {"synthetic_all": {"precision": m.get("precision"), "recall": m.get("recall"), "f1": m.get("f1"), "auroc": m.get("auroc")},
                      "synthetic_known_f1": m.get("per_split", {}).get("known", {}).get("f1"), "synthetic_unknown_f1": m.get("per_split", {}).get("unknown", {}).get("f1"),
                      "natural_proxy_all_auroc": (m.get("natural_proxy") or {}).get("auroc"), "natural_proxy_all_ci95": (m.get("natural_proxy") or {}).get("auroc_ci95"),
                      "natural_proxy_heldout_auroc": (m.get("natural_proxy_test_titles") or {}).get("auroc"), "natural_proxy_heldout_ci95": (m.get("natural_proxy_test_titles") or {}).get("auroc_ci95")}
    deliverables = ["FINAL_REPORT.md", "OSS_TECHNOLOGY_SURVEY.md", "DATASET_MANIFEST.json", "GAME_UNDERSTANDING_REPORT.md", "HUD_RECOGNITION_REPORT.md",
                    "TEMPORAL_REASONING_REPORT.md", "TEACHER_COMPARISON.csv", "MODEL_COMPARISON.csv", "ABLATION_RESULTS.csv", "FAILURE_ANALYSIS.md",
                    "ANDROID_INTEGRATION_HANDOFF.md", "PHASE14_FEATURE_MAPPING.md", "LICENSE_AUDIT.md", "CU_USAGE.md", "REPRODUCE.md", "PROGRESS.md", "SHA256SUMS.txt"]
    state = {
        "schema": "engawa-stage10-research-state-v1", "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "branch": "research/stage10-game-understanding", "base_commit": "a30a2b817def9eb6842e1ba6017395c5aeff7b8b", "base_branch": "fix/phase14-privacy-persistence",
        "worktree": r"C:\Users\junca\AppData\Local\Temp\opencode\stage10-game-understanding", "outputs_root": "research/real-world-cognition-lab/stage10",
        "scope": "observe/react only; no game control; no product changes",
        "compute": {"own_gpu_sessions_created": 0, "own_cu_used": 0.0, "gpu_budget_cu": 24, "reserve_cu": 20, "active_other_session": "engawa-s11-lead (L4, not touched)",
                    "shared_balance_final_cu": 88.82, "usage_rate_cu_per_hr": 2.73, "paid_api_calls": 0, "allocation_refusals": ["A100", "L4", "T4"], "local_cpu_only": True},
        "tests": {"command": "python -X utf8 -m unittest discover -s tests -p \"test_stage10_*.py\" -v", "count": 11, "passed": 11, "elapsed_s": 3.527},
        "deliverables": {d: (ROOT / d).exists() for d in deliverables},
        "metrics": {
            "real_corpus": core.get("real_corpus"), "frame_methods": methods,
            "model_g": core.get("model_g"), "synthetic_severe_state": (core.get("synthetic") or {}).get("severe_state"),
            "synthetic_event_type_G": {k: {kk: vv for kk, vv in ((core.get("synthetic") or {}).get("event_type", {}).get("G_gameui_net", {}).get(k, {}) or {}).items() if kk not in ("confusion_matrix", "labels")} for k in ("all", "known", "unknown")},
            "teacher_models_status": {k: ("NOT_EXECUTED_GPU_BLOCKED" if "Qwen" in k or k == "dinov2_small" else "measured_stage10_subset") for k, v in (core.get("teacher") or {}).get("models", {}).items()},
            "export_bench": expb, "ort_bench": ort,
            "temporal": {"best_window": temporal.get("best_window_feature_classifier"), "window_macro_f1": {k: v.get("macro_f1") for k, v in (temporal.get("window_feature_classifier") or {}).items()},
                         "model_macro_f1": {k: v.get("macro_f1") for k, v in (temporal.get("temporal_models") or {}).items()},
                         "TCN_severe_false_assertion_rate": (temporal.get("temporal_models") or {}).get("TCN", {}).get("severe_false_assertion_rate"),
                         "GRU_severe_false_assertion_rate": (temporal.get("temporal_models") or {}).get("GRU", {}).get("severe_false_assertion_rate"),
                         "TCN_ood_uncertain_rate": (temporal.get("temporal_models") or {}).get("TCN", {}).get("ood_uncertain_rate"),
                         "GRU_ood_uncertain_rate": (temporal.get("temporal_models") or {}).get("GRU", {}).get("ood_uncertain_rate"),
                         "recommended": temporal.get("recommended"), "longrun": longr.get("runs")},
            "async_policies_static_int8": async_r.get("policies_per_60s_static_int8"), "async_policies_fp32": async_r.get("policies_per_60s_fp32"),
            "importance": {"context_spearman": imp.get("context_spearman"), "fixed_prior_spearman": imp.get("fixed_prior_spearman"),
                           "adapter_gate_dim_ok": (imp.get("phase14_adapter_checks") or {}).get("gate_dim_ok"),
                           "adapter_all_in_0_1": (imp.get("phase14_adapter_checks") or {}).get("all_in_0_1"),
                           "unknown_hint": (imp.get("phase14_adapter_checks") or {}).get("unknown_hint")},
            "natural_genre_breakdown": {"models": nat.get("models")},
            "fusion_ablation": {k: {"f1": v.get("f1"), "auroc": v.get("auroc")} for k, v in (fab.get("variants") or {}).items()}
        },
        "targets": {
            "unknown_game_auroc_ge_0.80": {"met": False, "best_heldout": 0.6846, "method": "A_frame_diff", "H_fusion_heldout": 0.6390},
            "important_recall_precision_ge_0.85": {"met": False, "synthetic_met": True, "natural_heldout_A": {"precision": 0.7319, "recall": 0.8533, "f1": 0.788}, "natural_heldout_H": {"precision": 0.7139, "recall": 0.6984, "f1": 0.706}},
            "duplicate_rate_lt_5pct": {"met": "virtual_synthetic_only", "value": 0.0},
            "non_important_false_trigger_lt_0.5_per_min": {"met": "virtual_synthetic_only", "range": [0.2, 0.2667]},
            "device_cpu_proxy_p95_le_10ms": {"met": "cpu_proxy_only", "ort_static_int8_p95_ms": 2.891, "ort_fp32_p95_ms": 3.284, "android_measured": False},
            "severe_state_false_assertions": {"synthetic_G_terminal_missed": 0.0, "synthetic_G_opposite_flip": 0.0, "temporal_TCN_severe_false_assertion_rate": 0.5552, "natural_unvalidated": True},
            "longrun_15_30_60_virtual_min": {"done_virtual": True, "real_time_android": False, "recall_range": [0.65, 0.6531], "precision_range": [0.9392, 0.9538]}
        },
        "blockers": ["GPU allocation refused while concurrent session engawa-s11-lead active (teacher/DINOv2/8B not executed)", "Tesseract binary unavailable locally (admin install failed); winocr English-only -> JP/ZH OCR unverified", "no Android device/emulator; TFLite/LiteRT/NNAPI/pure-Java not benchmarked", "no human-labelled real game events; real labels are OCR numeric-change proxies; 3 extra videos unlabeled"],
        "next_steps": ["Run Qwen3-VL-4B/2B(+8B) + DINOv2 on saved teacher fixture when GPU available; measure schema/accuracy/latency/VRAM; distill only if teacher beats A/C/H", "Collect human event/severity labels on held-out titles across >=6 genres including 3 unlabeled extra genres", "Integrate one multi-script OCR engine (existing ML Kit adapter or Apache-2.0 RapidOCR/PaddleOCR) with native-resolution HUD crops and per-title calibration", "Add temporal abstention/calibration; evaluate state machine vs TCN on real sequences", "Benchmark ONNX/TFLite on Motorola edge 40 (p95, thermal, battery) and wire opt-in Phase 14 adapter with evidence/unknown gating"],
        "artifact_counts": {"scripts": len(list((ROOT / "scripts").glob("*.py"))), "tests": len(list((ROOT / "tests").glob("test_*.py"))), "result_json": len(list(RES.glob("*.json"))), "weights": len(list(W.glob("*")))}
    }
    (ROOT / "RESEARCH_STATE.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote RESEARCH_STATE.json", len(json.dumps(state)), "bytes")


if __name__ == "__main__":
    main()

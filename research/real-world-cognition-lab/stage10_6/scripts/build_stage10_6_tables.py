"""Build Stage 10.6 TEACHER_COMPARISON.csv, MODEL_COMPARISON.csv, ABLATION_RESULTS.csv from measured JSONs (no inference)."""
from __future__ import annotations
import csv, glob, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
S10 = ROOT.parent / "stage10"; S10_5 = ROOT.parent / "stage10_5"; RES = ROOT / "results"


def lj(p, d=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else (d or {})


PENDING_VLM = [("Qwen/Qwen3-VL-2B-Instruct", "qwen3-vl", "Apache-2.0"), ("Qwen/Qwen3-VL-4B-Instruct", "qwen3-vl", "Apache-2.0"), ("Qwen/Qwen3-VL-8B-Instruct", "qwen3-vl", "Apache-2.0"),
               ("OpenGVLab/InternVL3-2B", "internvl", "Apache-2.0 (HF card; repo MIT)"), ("OpenGVLab/InternVL3-8B", "internvl", "Apache-2.0 (HF card; repo MIT)"),
               ("OpenGVLab/InternVL3_5-4B", "internvl", "Apache-2.0"), ("OpenGVLab/InternVL3_5-8B", "internvl", "Apache-2.0")]


def tag_of(mid):
    return re.sub(r"[^A-Za-z0-9_]+", "_", mid.split("/")[-1])


def main():
    v2 = lj(RES / "v2_window_eval.json"); ft = lj(RES / "feature_teacher_eval.json"); tsc = lj(RES / "teacher_v2_scored.json")
    tex = lj(RES / "student_arch_extra.json"); cas = lj(RES / "cascade_eval.json"); lr = lj(RES / "longrun_cascade_results.json"); ocr = lj(RES / "ocr_multilingual.json")
    ds = lj(RES / "dataset_v2_stats.json"); tw = lj(RES / "teacher_windows_v2_stats.json"); tan = lj(RES / "teacher_v2_analysis.json")
    an = (tan.get("runs") or {}) if tan else {}
    measured = (tsc or {}).get("measured") or {}
    measured_tags = {k.split("_")[0] + "_" + k.split("_")[1] + "_" + k.split("_")[2] if False else k.rsplit("_", 1)[0] for k in measured}
    errs = {}
    for ef in glob.glob(str(RES / "teacher_v2_*_error.json")):
        d = lj(ef); errs[tag_of(d.get("model", ""))] = d
    # ---------------- TEACHER_COMPARISON.csv ----------------
    tf = ["model", "family", "license", "execution_status", "device", "mode", "subset", "n", "n_total_in_subset", "coverage", "n_pos", "auroc", "auroc_ci95_low", "auroc_ci95_high",
          "precision", "recall", "f1", "strict_important_precision", "strict_important_recall", "threshold", "json_valid_rate", "event_type_accuracy_on_important", "n_type_evaluated",
          "abstain_rate_important", "abstain_rate_negative", "unknown_rate_important", "unknown_rate_negative", "unfounded_win_loss_claim_rate_on_non_terminal", "unfounded_win_loss_claims",
          "terminal_win_loss_accuracy", "causal_candidates_present_rate", "observed_facts_present_rate", "importance_mean", "latency_ms_per_image", "vram_peak_alloc_gb", "params", "checkpoint", "source", "notes"]
    trows = []
    lic = {"dinov2-small": "Apache-2.0", "siglip2-base-patch16-224": "Apache-2.0"}
    for tag, m in (ft.get("models") or {}).items():
        if "error" in m: continue
        for score, subs in (m.get("metrics") or {}).items():
            for sub, v in subs.items():
                if not isinstance(v, dict) or "auroc" not in v: continue
                ci = v.get("auroc_ci95") or [None, None]
                trows.append({"model": tag, "family": "vision_feature_teacher", "license": lic.get(tag, "check"), "execution_status": "measured_cpu_proxy", "device": "cpu",
                              "mode": f"4-frame {score}", "subset": sub, "n": v.get("n"), "n_total_in_subset": None, "coverage": None, "n_pos": v.get("pos"), "auroc": v.get("auroc"),
                              "auroc_ci95_low": ci[0], "auroc_ci95_high": ci[1], "precision": v.get("precision"), "recall": v.get("recall"), "f1": v.get("f1"), "threshold": v.get("threshold"),
                              "latency_ms_per_image": m.get("latency_ms_per_image_cpu"), "params": m.get("params"), "source": "results/feature_teacher_eval.json",
                              "notes": "pretrained feature extractor cosine-distance change score; NO event type/abstention/causal reasoning; CPU proxy, no GPU VRAM; weights not committed"})
    for key, d in measured.items():
        sm = d.get("summary", {}); tagm = sm.get("tag", "")
        anrun = an.get(key, {})
        for sub, sc in (d.get("subsets") or {}).items():
            trows.append({"model": sm.get("model"), "family": "vlm_teacher", "license": "Apache-2.0", "execution_status": "measured_gpu_teacher_pseudolabel", "device": sm.get("device"),
                          "mode": sm.get("mode"), "subset": sub, "n": sc.get("n"), "n_total_in_subset": sc.get("n_total_in_split", sc.get("n_total_in_subset")), "coverage": sc.get("coverage"),
                          "n_pos": sc.get("n_important"), "auroc": None, "auroc_ci95_low": None, "auroc_ci95_high": None,
                          "precision": sc.get("important_precision"), "recall": sc.get("important_recall"), "f1": sc.get("important_f1"),
                          "strict_important_precision": sc.get("strict_important_precision"), "strict_important_recall": sc.get("strict_important_recall"), "threshold": None,
                          "json_valid_rate": sc.get("json_valid_rate"), "event_type_accuracy_on_important": sc.get("event_type_accuracy_on_important"), "n_type_evaluated": sc.get("n_type_evaluated"),
                          "abstain_rate_important": sc.get("abstain_rate_important"), "abstain_rate_negative": sc.get("abstain_rate_negative"),
                          "unknown_rate_important": sc.get("unknown_rate_important"), "unknown_rate_negative": sc.get("unknown_rate_negative"),
                          "unfounded_win_loss_claim_rate_on_non_terminal": sc.get("unfounded_win_loss_claim_rate_on_non_terminal"), "unfounded_win_loss_claims": sc.get("unfounded_win_loss_claims"),
                          "terminal_win_loss_accuracy": sc.get("terminal_win_loss_accuracy"), "causal_candidates_present_rate": sc.get("causal_candidates_present_rate"),
                          "observed_facts_present_rate": sc.get("observed_facts_present_rate"), "importance_mean": sc.get("importance_mean"),
                          "latency_ms_per_image": None if sm.get("latency_mean_s") is None else round(1000 * sm["latency_mean_s"], 1), "vram_peak_alloc_gb": sm.get("vram_peak_alloc_gb"),
                          "checkpoint": "Colab session /content/s106/ckpt (JSONL); consolidated record in results/teacher_v2_*.json", "source": "results/teacher_v2_scored.json",
                          "notes": f"teacher pseudo-labels NOT human GT; mode={sm.get('mode')}; p95_latency_s={sm.get('latency_p95_s')}; strict=excludes normal_play/none types from positive; self-contradiction rate={anrun.get('output_stats', {}).get('self_contradiction_normal_play_but_important_rate')}"})
    # failed / pending VLM models
    for mid, fam, l in PENDING_VLM:
        tg = tag_of(mid)
        # measured key tags: <tag>_<mode>
        is_measured = any(k == f"{tg}_{m}" or k.startswith(f"{tg}_") for k in measured.keys())
        if is_measured:
            continue
        if tg in errs:
            trows.append({"model": mid, "family": fam, "license": l, "execution_status": "FAILED_LOAD_OR_RUNTIME", "device": "cuda_attempted", "mode": "see error", "subset": "n/a",
                          "checkpoint": "results/teacher_v2_*_error.json", "source": "results/teacher_v2_*_error.json", "notes": str(errs[tg].get("error"))[:300]})
        else:
            trows.append({"model": mid, "family": fam, "license": l, "execution_status": "PENDING_GPU_ALLOCATION_NOT_EXECUTED", "device": "none", "mode": "A-G",
                          "subset": "fixtures/teacher_windows_v2.npz (294 windows) ready", "params": None, "checkpoint": "results/teacher_ckpt/ (created on run); runner scripts/teacher_vlm_run_v2.py --resume",
                          "source": "results/teacher_v2_scored.json", "notes": "Not executed in Stage 10.6 (see CU_USAGE.md and FINAL_REPORT.md for scope); other VLM rows in this CSV were executed on bounded subsets only."})
    trows.append({"model": "Qwen3-VL-4B-Instruct (Stage 9 reference)", "family": "vlm_teacher_reference", "license": "Apache-2.0", "execution_status": "REFERENCE_ONLY_stage9_not_10.6", "device": "GPU (Stage9)", "mode": "4-frame composite",
                  "subset": "Stage9 synthetic teacher subset", "precision": None, "recall": 0.792, "f1": None, "event_type_accuracy_on_important": 0.375, "latency_ms_per_image": 2744.0, "source": "stage9 integrated perception @5f157e6",
                  "notes": "Stage 9 detection accuracy .902, VRAM ~9.0GB; different subset/protocol; NOT a Stage 10.6 measurement"})
    trows.append({"model": "Qwen3-VL-2B-Instruct (Stage 9 reference)", "family": "vlm_teacher_reference", "license": "Apache-2.0", "execution_status": "REFERENCE_ONLY_stage9_not_10.6", "device": "GPU (Stage9)", "mode": "4-frame composite",
                  "subset": "Stage9 synthetic teacher subset", "precision": None, "recall": None, "f1": None, "source": "stage9 integrated perception @5f157e6", "notes": "Stage 9 reported non-important specificity 0; NOT a Stage 10.6 measurement"})
    with (ROOT / "TEACHER_COMPARISON.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=tf, extrasaction="ignore"); wr.writeheader()
        for r in trows: wr.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in tf})
    print("wrote TEACHER_COMPARISON.csv", len(trows), "rows")

    # ---------------- MODEL_COMPARISON.csv ----------------
    mf = ["section", "model", "eval_setting", "n", "n_pos", "auroc", "auroc_ci95_low", "auroc_ci95_high", "precision", "recall", "f1", "threshold",
          "params", "model_bytes", "cpu_ms", "status", "source", "notes"]
    mrows = []
    def add(**kw): mrows.append(kw)
    base_params = {"A_max": (0, 0), "A_last": (0, 0), "B_max": (0, 0), "F_max": (0, 0), "C_max": (None, (S10 / "inputs/reused_stage9/s8_vis_cnn.pt").stat().st_size if (S10 / "inputs/reused_stage9/s8_vis_cnn.pt").exists() else None),
                   "D_max": (None, (S10 / "inputs/reused_stage9/s9_vis_cnn.pt").stat().st_size if (S10 / "inputs/reused_stage9/s9_vis_cnn.pt").exists() else None),
                   "G_imp_max": (484366, (S10 / "weights/gameui_net_fp32.pt").stat().st_size if (S10 / "weights/gameui_net_fp32.pt").exists() else None),
                   "G_imp_last": (484366, (S10 / "weights/gameui_net_fp32.pt").stat().st_size if (S10 / "weights/gameui_net_fp32.pt").exists() else None),
                   "ocr_cue": (0, 0), "ocr_nnum": (0, 0)}
    for fname, subs in (v2.get("baselines") or {}).items():
        for sname, v in subs.items():
            if not isinstance(v, dict) or "auroc" not in v: continue
            ci = v.get("auroc_ci95") or [None, None]; pr, mb = base_params.get(fname, (None, None))
            add(section="v2_window_baseline", model=fname, eval_setting=f"teacher_windows_v2 {sname} (features from 4 JPEG frames resized 160x90)", n=v.get("n"), n_pos=v.get("pos"), auroc=v.get("auroc"),
                auroc_ci95_low=ci[0], auroc_ci95_high=ci[1], precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"), threshold=v.get("threshold"), params=pr, model_bytes=mb,
                status="measured", source="results/v2_window_eval.json", notes="threshold tuned on val split (all); final_test report-only; labels analyst/OCR-proxy NOT human GT")
    for cname, subs in (v2.get("candidates") or {}).items():
        if not isinstance(subs, dict): continue
        for sname, v in subs.items():
            if not isinstance(v, dict) or "auroc" not in v: continue
            ci = v.get("auroc_ci95") or [None, None]
            add(section="v2_window_candidate", model=cname, eval_setting=f"teacher_windows_v2 {sname}", n=v.get("n"), n_pos=v.get("pos"), auroc=v.get("auroc"), auroc_ci95_low=ci[0], auroc_ci95_high=ci[1],
                precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"), threshold=v.get("threshold"), params=subs.get("params_estimate"), model_bytes=None, status="measured_rejected_or_unadopted",
                source="results/v2_window_eval.json", notes="trained on train split (73 windows, 68 pos/5 neg), threshold on val; tiny data; no new model adopted unless it beats A/OCR baselines on val and final test")
    for mname, mm in ((tex.get("models") or {}).items() if tex else []):
        for sname, v in (mm.get("subsets") or {}).items():
            if not isinstance(v, dict) or "auroc" not in v: continue
            ci = v.get("auroc_ci95") or [None, None]
            add(section="v2_window_student_tiny_torch", model=mname, eval_setting=f"teacher_windows_v2 {sname} (64x36 frames; val-all-tuned threshold)", n=v.get("n"), n_pos=v.get("pos"), auroc=v.get("auroc"),
                auroc_ci95_low=ci[0], auroc_ci95_high=ci[1], precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"), threshold=v.get("threshold"),
                params=mm.get("params"), model_bytes=mm.get("bytes_fp32_est"), status="measured_rejected_low_generalization", source="results/student_arch_extra.json",
                notes=f"train 68pos/5neg; val_analyst_per_game={mm.get('val_analyst_per_game')}; val_all_auroc={mm.get('val_all_metrics', {}).get('auroc')}; threshold tuned on val_all collapses")
        alt = mm.get("alt_threshold_tuned_on_val_analyst") or {}
        for sname in ("val_analyst", "final_test_all", "final_test_analyst"):
            v = alt.get(sname)
            if isinstance(v, dict) and "auroc" in v:
                add(section="v2_window_student_tiny_torch_alt_thr", model=f"{mname} [threshold tuned on val_analyst]", eval_setting=f"teacher_windows_v2 {sname} at threshold {alt.get('threshold_val_analyst')}",
                    n=v.get("n"), n_pos=v.get("pos"), auroc=v.get("auroc"), precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"), threshold=v.get("threshold"),
                    params=mm.get("params"), model_bytes=mm.get("bytes_fp32_est"), status="measured_posthoc_threshold_not_adopted", source="results/student_arch_extra.json",
                    notes="threshold tuned post hoc on 25-window val_analyst subset; high precision but low final_test recall; not deployable")
    for tag, m in (ft.get("models") or {}).items():
        if "error" in m: continue
        for score, subs in (m.get("metrics") or {}).items():
            for sname, v in subs.items():
                if not isinstance(v, dict) or "auroc" not in v: continue
                ci = v.get("auroc_ci95") or [None, None]
                add(section="feature_teacher_cpu", model=f"{tag}:{score}", eval_setting=f"teacher_windows_v2 {sname}", n=v.get("n"), n_pos=v.get("pos"), auroc=v.get("auroc"), auroc_ci95_low=ci[0], auroc_ci95_high=ci[1],
                    precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"), threshold=v.get("threshold"), params=m.get("params"), model_bytes=None, cpu_ms=m.get("latency_ms_per_image_cpu"),
                    status="measured_cpu_proxy", source="results/feature_teacher_eval.json", notes="CPU feature extraction; weights not committed; no event type/abstention")
    if cas:
        l4 = cas.get("layer4_state_machine", {})
        for sname in ("final_test_all", "final_test_analyst"):
            v = l4.get(sname) or {}
            if v:
                add(section="cascade_layer4_state_machine", model="rule_max(A,F,G_imp)_norm", eval_setting=f"teacher_windows_v2 {sname}", n=v.get("n"), n_pos=v.get("pos"), auroc=v.get("auroc"), precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"),
                    threshold=v.get("threshold"), status="measured_rejected_low_recall", source="results/cascade_eval.json", notes="L4 on v2 windows; threshold tuned on val; abstention calibration did not find val precision>=.8 threshold")
        for bname, v in (cas.get("layer2_trigger") or {}).items():
            add(section="cascade_layer2_trigger", model=bname, eval_setting="teacher_windows_v2 final_test_all", n=93, n_pos=78, recall=v.get("final_test_positive_capture"), precision=None, f1=None,
                threshold=v.get("threshold"), status="measured", source="results/cascade_eval.json", notes=f"call_fraction={v.get('final_test_call_fraction')} analyst_positive_capture={v.get('final_test_analyst_positive_capture')} negative_leak={v.get('final_test_negative_leak')}")
        l5 = cas.get("layer5_mock_consultation", {})
        add(section="cascade_layer5_mock", model="rule_high_score_consultation", eval_setting="teacher_windows_v2 final_test_all", n=l5.get("final_test_windows"), n_pos=None, precision=None, recall=None, f1=None,
            status="measured_mock_0_api_calls", source="results/cascade_eval.json", notes=f"proposed={l5.get('proposed_windows')} unnecessary={l5.get('unnecessary_proposals_on_negatives')} token_reduction_est={l5.get('token_reduction_ratio_est')}x tokens_per={l5.get('mock_tokens_per_proposal')}")
    # VLM measured rows (teacher pseudo-labels)
    if measured:
        for key, d in measured.items():
            sm = d.get("summary", {})
            for sname, sc in (d.get("subsets") or {}).items():
                add(section="vlm_teacher_measured_pseudolabel", model=f"{sm.get('model')} [mode {sm.get('mode')}]", eval_setting=f"teacher_windows_v2 {sname} (n={sc.get('n')}/{sc.get('n_total_in_split', sc.get('n_total_in_subset'))})",
                    n=sc.get("n"), n_pos=sc.get("n_important"), auroc=None, precision=sc.get("important_precision"), recall=sc.get("important_recall"), f1=sc.get("important_f1"), threshold=None,
                    status="measured_gpu_teacher_pseudolabel_NOT_HUMAN_GT", source="results/teacher_v2_scored.json",
                    notes=f"json_valid_rate={sc.get('json_valid_rate')} strict_P/R={sc.get('strict_important_precision')}/{sc.get('strict_important_recall')} type_acc={sc.get('event_type_accuracy_on_important')} abstain_imp/neg={sc.get('abstain_rate_important')}/{sc.get('abstain_rate_negative')} unfounded_wl={sc.get('unfounded_win_loss_claim_rate_on_non_terminal')} causal_present={sc.get('causal_candidates_present_rate')} latency_ms={None if sm.get('latency_mean_s') is None else round(1000 * sm['latency_mean_s'])} vram_gb={sm.get('vram_peak_alloc_gb')}")
    for run in (lr.get("runs") or []):
        for label, key in (("stage10_baseline", "stage10_baseline_same_streams"), ("stage10_6_cascade", "stage10_6_cascade_virtual")):
            v = run.get(key, {})
            add(section="longrun_virtual_synthetic", model=label, eval_setting=f"{run.get('minutes')} min virtual synthetic stream (2 fps sequences, CPU virtual time)", n=v.get("truth_important_events"), n_pos=v.get("truth_important_events"),
                precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"), threshold=None, status="measured_virtual_synthetic_not_realtime",
                source="results/longrun_cascade_results.json", notes=f"fp_per_min={v.get('fp_per_min')} duplicate_rate={v.get('duplicate_rate')}" + (f" speak_worthy_detections={v.get('speak_worthy_detections')} missed_speak_worthy_truth={v.get('missed_speak_worthy_truth')} severe_claims={v.get('severe_claims')} unfounded_severe={v.get('unfounded_severe_claims')} cloud_proposals={v.get('cloud_proposals')} token_reduction_est={v.get('token_reduction_vs_2fps_vlm')}x memory_retrieval_acc={v.get('latest_event_retrieval_accuracy')}" if key.endswith("virtual") else ""))
    for lang, v in ((ocr.get("by_lang") or {}).items()):
        add(section="multilingual_ocr", model="WinOCR(English pack)", eval_setting=f"synthetic OCR benchmark {lang} (180 frames total; upscaled 4x)", n=v.get("n"), n_pos=v.get("n"), precision=None,
            recall=v.get("winocr_gt_contains_rate"), f1=v.get("winocr_exact_rate"), status="measured_synthetic_not_real_GT", source="results/ocr_multilingual.json",
            notes=f"nonempty={v.get('winocr_nonempty_rate')} contains_rate=recall_field exact_rate=f1_field; platform=Windows OCR English only")
        add(section="multilingual_ocr", model="RapidOCR(ch+en)", eval_setting=f"synthetic OCR benchmark {lang} (180 frames total; upscaled 4x)", n=v.get("n"), n_pos=v.get("n"), precision=None,
            recall=v.get("rapidocr_gt_contains_rate"), f1=v.get("rapidocr_exact_rate"), cpu_ms=v.get("rapidocr_ms_p50"), status="measured_synthetic_not_real_GT", source="results/ocr_multilingual.json",
            notes=f"nonempty={v.get('rapidocr_nonempty_rate')} contains_rate=recall_field exact_rate=f1_field; JA model NOT installed (17.8% shared-kanji only); latency p50 ms CPU")
    for mid, fam, l in PENDING_VLM:
        tg = tag_of(mid)
        if any(k.startswith(f"{tg}_") for k in measured.keys()) or tg in errs:
            continue
        add(section="vlm_teacher_pending", model=mid, eval_setting="teacher_windows_v2 fixture ready (not executed)", status="PENDING_GPU_ALLOCATION_NOT_EXECUTED",
            source="results/teacher_v2_scored.json", notes="not executed in Stage 10.6 (scope limited to selected models/modes/subsets; see FINAL_REPORT.md)")
    s10_ort = lj(S10 / "results" / "ort_bench.json")
    if s10_ort:
        for name, v in (s10_ort.get("models") or {}).items():
            if isinstance(v, dict) and "p95_ms" in v:
                add(section="android_candidate_host_proxy", model=f"GameUI-Net ONNX {name}", eval_setting="ORT 1.32 CPU 1-thread WSL2 x86_64 96 fixture windows (Stage 10 reference)", params=484366, model_bytes=v.get("bytes"), cpu_ms=v.get("p95_ms"),
                    status="existing_candidate_cpu_proxy_not_android_not_adopted_for_claims", source="../stage10/results/ort_bench.json", notes="Stage 10 size/latency reference; semantic accuracy below targets; no new model adopted in 10.6")
    with (ROOT / "MODEL_COMPARISON.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=mf, extrasaction="ignore"); wr.writeheader()
        for r in mrows: wr.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in mf})
    print("wrote MODEL_COMPARISON.csv", len(mrows), "rows")

    # ---------------- ABLATION_RESULTS.csv ----------------
    af = ["ablation_group", "variant", "subset", "n", "n_pos", "auroc", "precision", "recall", "f1", "threshold", "extra", "status", "source", "notes"]
    arows = []
    def aa(**kw): arows.append(kw)
    modes_desc = {"A": "single current image", "B": "high-res current image", "C": "2x2 composite of 4 time frames", "D": "2x2 composite HUD ROI crops (top 25% + bottom 38%)",
                  "E": "C + OCR text", "F": "E + past automatic OCR event list", "G": "F + genre + HUD-change context"}
    # teacher input-mode ablation (2B on mode42 subsets) and model comparison (all runs restricted to model30 subsets) from analysis JSON
    seen_2b_modes = set()
    for key, r in an.items():
        sm = r.get("summary", {}); tagm = sm.get("tag", ""); mode = sm.get("mode"); ost = r.get("output_stats", {})
        if tagm == "Qwen3_VL_2B_Instruct" and mode in modes_desc:
            seen_2b_modes.add(mode)
            for sname in ("mode42", "mode42_val_analyst", "mode42_final_test_analyst", "synthetic", "semantic_event"):
                sc = (r.get("subset_metrics") or {}).get(sname)
                if not sc: continue
                aa(ablation_group="teacher_input_mode", variant=f"mode_{mode}", subset=sname, n=sc.get("n"), n_pos=sc.get("n_important"), auroc=None, precision=sc.get("important_precision"), recall=sc.get("important_recall"), f1=sc.get("important_f1"),
                   threshold=None, extra=f"n_total={sc.get('n_total_in_subset')} json_valid={sc.get('json_valid_rate')} strict_P={sc.get('strict_important_precision')} strict_R={sc.get('strict_important_recall')} type_acc={sc.get('event_type_accuracy_on_important')} abstain_I/N={sc.get('abstain_rate_important')}/{sc.get('abstain_rate_negative')} unfounded_wl={sc.get('unfounded_win_loss_claim_rate_on_non_terminal')} causal={sc.get('causal_candidates_present_rate')} lat_s={sm.get('latency_mean_s')} vram_gb={sm.get('vram_peak_alloc_gb')} self_contradiction={ost.get('self_contradiction_normal_play_but_important_rate')}",
                   status="measured_gpu_teacher_pseudolabel", source="results/teacher_v2_analysis.json", notes=modes_desc.get(mode, ""))
        for sname in ("model30", "model30_val_analyst", "model30_final_test_analyst", "synthetic"):
            sc = (r.get("subset_metrics") or {}).get(sname)
            if not sc: continue
            aa(ablation_group="vlm_model_compare", variant=f"{tagm}_mode_{mode}", subset=sname, n=sc.get("n"), n_pos=sc.get("n_important"), auroc=None, precision=sc.get("important_precision"), recall=sc.get("important_recall"), f1=sc.get("important_f1"),
               threshold=None, extra=f"n_total={sc.get('n_total_in_subset')} json_valid={sc.get('json_valid_rate')} strict_P={sc.get('strict_important_precision')} strict_R={sc.get('strict_important_recall')} type_acc={sc.get('event_type_accuracy_on_important')} abstain_I/N={sc.get('abstain_rate_important')}/{sc.get('abstain_rate_negative')} unfounded_wl={sc.get('unfounded_win_loss_claim_rate_on_non_terminal')} causal={sc.get('causal_candidates_present_rate')} facts={sc.get('observed_facts_present_rate')} consult={ost.get('consult_cloud_rate')} lat_s={sm.get('latency_mean_s')} vram_gb={sm.get('vram_peak_alloc_gb')} self_contradiction={ost.get('self_contradiction_normal_play_but_important_rate')}",
               status="measured_gpu_teacher_pseudolabel", source="results/teacher_v2_analysis.json", notes=f"model comparison ({sm.get('model')}) restricted to model30 subset")
    for mname in modes_desc:
        if mname not in seen_2b_modes:
            aa(ablation_group="teacher_input_mode", variant=f"mode_{mname}", subset="mode42", status="PENDING_GPU_ALLOCATION_NOT_EXECUTED", source="results/teacher_v2_scored.json", notes=modes_desc[mname] + "; not executed")
    for mname, mm in ((tex.get("models") or {}).items() if tex else []):
        for sname in ("val_analyst", "val_all", "final_test_all", "final_test_analyst", "final_test_proxy", "synthetic"):
            v = (mm.get("subsets") or {}).get(sname)
            if isinstance(v, dict) and "auroc" in v:
                aa(ablation_group="v2_window_student_tiny_torch", variant=mname, subset=sname, n=v.get("n"), n_pos=v.get("pos"), auroc=v.get("auroc"), precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"),
                   threshold=v.get("threshold"), extra=f"params={mm.get('params')} val_analyst_per_game={mm.get('val_analyst_per_game')}", status="measured_rejected_low_generalization", source="results/student_arch_extra.json", notes="val-all-tuned threshold; tiny torch model trained on 73 windows (68 pos/5 neg)")
    for tag, m in (ft.get("models") or {}).items():
        if "error" in m: continue
        for score, subs in (m.get("metrics") or {}).items():
            for sname, v in subs.items():
                if isinstance(v, dict) and "auroc" in v:
                    aa(ablation_group="feature_teacher_score", variant=f"{tag}:{score}", subset=sname, n=v.get("n"), n_pos=v.get("pos"), auroc=v.get("auroc"), precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"),
                       threshold=v.get("threshold"), status="measured_cpu_proxy", source="results/feature_teacher_eval.json", notes="cosine-distance score variants: dist_last/max/41/dispersion")
    for fname, subs in (v2.get("baselines") or {}).items():
        for sname, v in subs.items():
            if isinstance(v, dict) and "auroc" in v:
                aa(ablation_group="v2_window_feature", variant=fname, subset=sname, n=v.get("n"), n_pos=v.get("pos"), auroc=v.get("auroc"), precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"), threshold=v.get("threshold"),
                   status="measured", source="results/v2_window_eval.json", notes="cheap feature/baseline ablation on 294 v2 windows")
    for cname, subs in (v2.get("candidates") or {}).items():
        if not isinstance(subs, dict): continue
        for sname, v in subs.items():
            if isinstance(v, dict) and "auroc" in v:
                aa(ablation_group="v2_window_student_model", variant=cname, subset=sname, n=v.get("n"), n_pos=v.get("pos"), auroc=v.get("auroc"), precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"), threshold=v.get("threshold"),
                   status="measured_not_adopted", source="results/v2_window_eval.json", notes="supervised on train split; no VLM teacher; rejected if not beating A/OCR baselines on val/final")
    for bname, v in (cas.get("layer2_trigger") or {}).items():
        aa(ablation_group="cascade_trigger_budget", variant=bname, subset="final_test_all", n=93, n_pos=78, recall=v.get("final_test_positive_capture"), threshold=v.get("threshold"),
           extra=f"call_fraction={v.get('final_test_call_fraction')} analyst_positive_capture={v.get('final_test_analyst_positive_capture')} negative_leak={v.get('final_test_negative_leak')}", status="measured_rejected_low_capture", source="results/cascade_eval.json", notes="trigger budget from val; low recall at low call rates")
    for run in (lr.get("runs") or []):
        for label, key in (("stage10_baseline", "stage10_baseline_same_streams"), ("stage10_6_cascade", "stage10_6_cascade_virtual")):
            v = run.get(key, {})
            aa(ablation_group="longrun_duration", variant=f"{run.get('minutes')}min_{label}", subset="virtual_synthetic", n=v.get("truth_important_events"), n_pos=v.get("truth_important_events"), precision=v.get("precision"), recall=v.get("recall"), f1=v.get("f1"),
               extra=f"fp_per_min={v.get('fp_per_min')} duplicate_rate={v.get('duplicate_rate')}" + (f" missed={v.get('missed_speak_worthy_truth')} props={v.get('cloud_proposals')} tokens_red={v.get('token_reduction_vs_2fps_vlm')}x" if key.endswith("virtual") else ""),
               status="measured_virtual_synthetic_not_realtime", source="results/longrun_cascade_results.json", notes="2 fps synthetic streams; virtual time")
    for lang, v in ((ocr.get("by_lang") or {}).items()):
        aa(ablation_group="multilingual_ocr_engine", variant="WinOCR(English)", subset=lang, n=v.get("n"), recall=v.get("winocr_gt_contains_rate"), f1=v.get("winocr_exact_rate"),
           extra=f"nonempty={v.get('winocr_nonempty_rate')}", status="measured_synthetic", source="results/ocr_multilingual.json", notes="GT contains->recall; exact->f1")
        aa(ablation_group="multilingual_ocr_engine", variant="RapidOCR(ch+en)", subset=lang, n=v.get("n"), recall=v.get("rapidocr_gt_contains_rate"), f1=v.get("rapidocr_exact_rate"),
           extra=f"nonempty={v.get('rapidocr_nonempty_rate')} p50_ms={v.get('rapidocr_ms_p50')}", status="measured_synthetic", source="results/ocr_multilingual.json", notes="GT contains->recall; exact->f1")
    with (ROOT / "ABLATION_RESULTS.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=af, extrasaction="ignore"); wr.writeheader()
        for r in arows: wr.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in af})
    print("wrote ABLATION_RESULTS.csv", len(arows), "rows")


if __name__ == "__main__":
    main()

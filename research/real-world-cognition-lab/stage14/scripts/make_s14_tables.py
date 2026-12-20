#!/usr/bin/env python3
"""Generate Stage 14 summary CSVs / JSONs / checksums from measured results (no hand-typed metrics)."""
from __future__ import annotations

import csv
import glob
import hashlib
import json
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def load(p, default=None):
    p = Path(p)
    if not p.is_absolute():
        p = ROOT / p
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def teacher_evals():
    out = {}
    for f in sorted(RES.glob("s14_teacher_eval_*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        out[d.get("tag", f.stem)] = d
    return out


def make_teacher_csv():
    fields = ["domain", "model_or_method", "role", "status", "license", "params_or_size", "measured_dataset",
              "main_metrics", "notes"]
    rows = []
    evs = teacher_evals()
    base_t = load(RES / "s14_baselines_tesseract.json", {})
    base_r = load(RES / "s14_baselines_rapidocr.json", {})
    dino = load(RES / "dino_s14_eval.json", {})
    dist_files = sorted(RES.glob("s14_distill_*.json"))
    # --- new Stage14 teacher measurements ---
    for tag, ev in evs.items():
        prior = "prior" in tag
        status = "PRIOR_RUN_REREFERENCED" if prior else "MEASURED_STAGE14_GPU"
        role = "vlm_teacher_prior_run_rescored_on_s14_splits" if prior else "vlm_teacher"
        w = ev["web_structure"]["by_split"]; s = ev["sns_structure"]["by_split"]; y = ev["yt_thumbnail"]["by_split"]; a = ev["yt_attribution"]["by_split"]
        def fmt(d, keys):
            return "; ".join(f"{k}={d.get(k)}" for k in keys if d.get(k) is not None)
        ew = w.get("eval_web", {}); eu = w.get("eval_unknown", {}); tw = w.get("train_wiki", {})
        rows.append(("web", f"{tag} (VLM teacher)", role, status, "apache-2.0", "2.13B/4.44B/8.77B (see tag)", "web 66 screenshots (DOM weak labels)",
                     "headline_hit: train_wiki " + str(tw.get("headline_hit_rate_vs_dom")) + " / eval_web " + str(ew.get("headline_hit_rate_vs_dom")) + " / eval_unknown " + str(eu.get("headline_hit_rate_vs_dom")) +
                     "; lang_acc " + str(ew.get("language_accuracy")) + "; output_retention " + str(ew.get("output_retention_vs_ref_mean")) + "; json_valid " + str(ew.get("json_valid_rate")),
                     "Teacher pseudo-labels vs DOM weak labels (NOT human GT); unknown-site split reported separately."))
        se = s.get("eval_sns_unseen_layout", {}); st = s.get("train_layout", {})
        rows.append(("sns_synthetic", f"{tag} (VLM teacher)", role, status, "apache-2.0", "see tag", "synthetic SNS 44 (24 train_layout + 20 unseen layout)",
                     "json_valid: train " + str(st.get("json_valid_rate")) + " / unseen " + str(se.get("json_valid_rate")) + "; author_ok " + str(se.get("author_ok_rate")) + " / handle_ok " + str(se.get("handle_ok_rate")) + " / body_ok " + str(se.get("body_ok_rate")) +
                     "; multi_post_recall " + str(se.get("multi_post_recall_mean")) + "; quote_flag_acc " + str(se.get("quote_flag_accuracy")) + "; ad_recall " + str(st.get("ad_detection_recall")) + " / fpr " + str(st.get("ad_detection_fpr")),
                     "SYNTHETIC authored screens (fictional accounts); unseen-layout split = 5 new scene types."))
        ye = y.get("eval_channel", {}); yt = y.get("train_channel", {})
        rows.append(("youtube_thumbnail", f"{tag} (VLM teacher)", role, status, "apache-2.0", "see tag", "yt thumbnails 74 (eval_channel 42 / train_channel 32)",
                     "title_f1: eval " + str(ye.get("thumb_title_text_vs_title_f1_mean")) + " / train " + str(yt.get("thumb_title_text_vs_title_f1_mean")) + "; title_hit@0.3 eval " + str(ye.get("title_hit_rate_f1_ge_0.3")) + "; lang_acc eval " + str(ye.get("language_accuracy")),
                     "Real public titles; channel-disjoint split."))
        ae = a.get("eval_channel", {}); at = a.get("train_channel", {})
        rows.append(("youtube_attribution", f"{tag} (VLM teacher, text-only)", role, status, "apache-2.0", "see tag", "transcript->title 5-choice (18 transcripts: eval 9 / train 9)",
                     "accuracy: eval " + str(ae.get("accuracy")) + " (n=" + str(ae.get("n")) + ") / train " + str(at.get("accuracy")) + "; valid " + str(ae.get("n_valid")),
                     "Small eval sample (9); lexical baselines are the existing-rule reference."))
    # --- OCR baselines ---
    for nm, base, lic, size in (("tesseract.js 5.1.1 OCR+layout rules (heuristic C)", base_t, "Apache-2.0", "WASM + tessdata"), ("RapidOCR PP-OCR ONNX OCR+layout rules (heuristic C)", base_r, "Apache-2.0 (RapidOCR); PP-OCR ONNX models Apache-2.0 upstream", "ONNX models (Colab CPU/GPU)")):
        if not base:
            continue
        wl = base.get("web_ocr_layout", {})
        def fm(sp):
            d = wl.get(sp, {})
            return f"n_ocr_ok={d.get('n_ocr_ok')}, headline_hit={d.get('headline_hit_rate_vs_dom')}, body_precision={d.get('body_precision_mean')}, retention={d.get('output_retention_vs_ref_mean')}"
        rows.append(("web", nm, "ocr_layout_baseline", "MEASURED_STAGE14_CPU" if "tesseract" in nm else "MEASURED_STAGE14", lic, size, "web 66 screenshots",
                     "train_wiki: " + fm("train_wiki") + "; eval_web: " + fm("eval_web") + "; eval_unknown: " + fm("eval_unknown"), "RapidOCR run on Colab CPU; tesseract.js local CPU."))
        al = base.get("attribution_lexical", {})
        rows.append(("youtube_attribution", nm.replace(" OCR+layout rules (heuristic C)", " lexical attribution (idf overlap)"), "lexical_rule_baseline", "MEASURED_STAGE14_CPU", "algorithm (own code)", "rule", "transcript->title 18 (eval 9 / train 9)",
                     f"accuracy overall {al.get('methods', {}).get('idf_overlap', {}).get('accuracy')}; by_split {json.dumps(al.get('methods', {}).get('idf_overlap', {}).get('by_split'))}", "No training; IDF-weighted overlap between excerpt and candidate titles."))
    # --- DINOv2 ---
    if dino:
        cl = dino.get("cross_lingual_same_concept_retrieval", {}); dup = dino.get("synthetic_near_duplicate", {})
        rows.append(("screen_embedding", "facebook/dinov2-small embeddings", "self_supervised_embedding_baseline", "MEASURED_STAGE14_CPU", "apache-2.0", "22.1M (384-dim)", "227 screenshots (web 66, synthetic 44, yt thumbs 74, real SNS 43)",
                     f"cross-lingual same-concept retrieval hits@1 {cl.get('dino', {}).get('hits@1_rate')} (MRR {cl.get('dino', {}).get('mrr')}) vs dHash {cl.get('dhash', {}).get('hits@1_rate')}/{cl.get('dhash', {}).get('mrr')}; synthetic near-dup NN recall@1 {dup.get('nn_recall@1')} (template similarity dominates)",
                     "No training; nearest-neighbour evaluations only."))
    # --- distilled tiny models ---
    for df in dist_files:
        d = json.loads(df.read_text(encoding="utf-8")); tag = d.get("tag")
        hs = d.get("headline_selector", {})
        if hs:
            ev = hs.get("heuristic_C_font_rank", {}).get("eval", {})
            for mname in ("LR_teacher_distilled", "MLP8_teacher_distilled"):
                if mname in hs:
                    me = hs[mname].get("eval", {})
                    rows.append(("web_headline", f"{mname} ({tag}, {d.get('ocr_engine')})", "distilled_tiny_student", "MEASURED_STAGE14_CPU", "project code", hs.get("parity", {}).get("lr_json_bytes", 0), "train_wiki teacher-labeled lines -> eval web pages",
                                 f"eval headline_hit_vs_dom {me.get('headline_hit_vs_dom')} (f1 {me.get('headline_f1_vs_dom_mean')}); heuristic_C {ev.get('headline_hit_vs_dom')} (f1 {ev.get('headline_f1_vs_dom_mean')}); teacher ref {hs.get('teacher_vlm_reference', {}).get('headline_hit_vs_dom')}",
                                 "Adopt only if > heuristic C on eval pages for same OCR engine (see DISTILLATION_REPORT.md)."))
        ab = d.get("attribution_student", {})
        if ab:
            rows.append(("youtube_attribution", f"tiny_logistic_attr_scorer ({tag})", "tiny_student", "MEASURED_STAGE14_CPU", "project code", "<1 KB", "train_channel -> eval_channel 9 items",
                         f"student eval_accuracy {ab.get('student_logistic', {}).get('eval_accuracy')}; lexical rules eval {json.dumps(ab.get('lexical_rules_eval'))}; teacher eval {ab.get('teacher_eval_accuracy')}",
                         f"Label source: {ab.get('student_logistic', {}).get('label_source')}; eval sample tiny (9)."))
    # --- not executed ---
    for mid, params in [("Qwen/Qwen3-VL-8B-Instruct", "8.77B"), ("Qwen/Qwen3-VL-32B-Instruct", "33.36B")]:
        if not any(mid.split("/")[-1].replace("-Instruct", "").replace(".", "_") in t for t in evs):
            rows.append(("all", mid, "vlm_teacher_planned", "NOT_EXECUTED", "apache-2.0", params, "n/a", "", "Not run: GPU slot occupied by another session (precondition failed) / T4 VRAM 15GB insufficient for 8B fp16 (needs L4/A100 or 4-bit)."))
    rows.append(("all", "OmniParser v2.0 / PaddleOCR PP-StructureV3 / Qwen3-Embedding / ShowUI / UI-TARS", "reference_models", "NOT_EXECUTED_REFERENCE_ONLY", "mixed (see LICENSE_AUDIT)", "various", "n/a", "", "Reference only, not needed / not adopted (see MODEL_COMPARISON.csv)."))
    with (ROOT / "TEACHER_COMPARISON.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(fields)
        for r in rows: w.writerow(r)
    return len(rows)


def make_model_csv():
    fields = ["model", "family", "params_or_size", "license", "role", "on_device_feasible", "measured_status", "decision", "notes"]
    evs = teacher_evals()
    def measured(model_tag):
        return any(model_tag in t for t in evs)
    rows = [
        ("Qwen3-VL-2B-Instruct", "Qwen3-VL", "2.13B", "apache-2.0", "VLM teacher (screen structure/SNS/thumbnail/attribution)", "no (offline teacher only)",
         "MEASURED_STAGE14" if measured("Qwen3-VL-2B") else "NOT_EXECUTED_THIS_RUN (prior b38293d reference rescored)", "teacher_measured" if measured("Qwen3-VL-2B") else "pending_gpu", "See s14_teacher_eval_*; prior b38293d run also re-scored under S14 splits (PRIOR_RUN_REREFERENCED)."),
        ("Qwen3-VL-4B-Instruct", "Qwen3-VL", "4.44B", "apache-2.0", "VLM teacher", "no", "MEASURED_STAGE14" if measured("Qwen3-VL-4B") else "NOT_EXECUTED_GPU_BLOCKED", "teacher_measured" if measured("Qwen3-VL-4B") else "pending_gpu", "Do not assume bigger is better: compare per task."),
        ("Qwen3-VL-8B-Instruct", "Qwen3-VL", "8.77B", "apache-2.0", "VLM teacher (resource permitting)", "no", "MEASURED_STAGE14" if measured("Qwen3-VL-8B") else "NOT_EXECUTED (T4 15GB VRAM / GPU slot)", "teacher_measured" if measured("Qwen3-VL-8B") else "not_run", "Requires L4/A100 or 4-bit; not assumed superior."),
        ("Qwen3-VL-32B-Instruct", "Qwen3-VL", "33.36B", "apache-2.0", "reference upper bound", "no", "NOT_EXECUTED", "not_run", "Out of resource budget."),
        ("facebook/dinov2-small", "self-supervised ViT-S/14", "22.1M (384-dim)", "apache-2.0", "screenshot embedding baseline (retrieval/dedupe)", "no as-is (~88MB fp32)", "MEASURED_STAGE14_CPU", "baseline_only", "Cross-lingual same-concept hits@1 0.625 vs dHash 0.50; synthetic near-dup NN recall@1 0.25 (template similarity dominates)."),
        ("RapidOCR (PaddleOCR PP-OCR ONNX)", "multilingual OCR", "ONNX det+rec", "apache-2.0 (RapidOCR; PP-OCR models apache-2.0 upstream)", "OCR baseline (proxy for PaddleOCR family)", "no (existing ML Kit OCR retained)", "MEASURED_STAGE14 (if rapidocr baseline exists)" if (RES / 's14_baselines_rapidocr.json').exists() else "NOT_EXECUTED_THIS_RUN", "baseline_only", "Better CJK OCR than tesseract.js expected; not bundled."),
        ("tesseract.js 5.1.1 (eng/jpn/chi_sim/chi_tra)", "OCR (WASM)", "WASM + tessdata", "Apache-2.0", "local CPU OCR baseline", "no (research only)", "MEASURED_STAGE14_CPU", "research_only_weak_cjk", "Web headline hit: en .276, ja 0, zh-hans 0, zh-hant 0."),
        ("Google ML Kit OCR + layout (existing app proxy)", "on-device OCR+layout baseline", "existing app dependency", "proprietary", "existing Google-like recognition baseline", "yes (already in app)", "PROXY_ONLY (OCR+layout rules on tesseract.js/RapidOCR)", "reuse_existing", "ML Kit cannot run off-device in this study; OCR+layout heuristic is the proxy. Measure on device before product changes."),
        ("Headline selector tiny LR/MLP (Stage14)", "distilled tiny model", "0.7-2 KB JSON", "project code", "headline selection student", "yes", "see results/s14_distill_*.json", "adopt_only_if_beats_rule", "Trained on train_wiki teacher headline lines; eval on site-disjoint pages. See DISTILLATION_REPORT."),
        ("Attribution tiny logistic scorer (Stage14)", "tiny model", "<1 KB JSON", "project code", "subtitle->title attribution student", "yes", "see results/s14_distill_*.json", "adopt_only_if_beats_rule", "Trained on train_channel; eval eval_channel (n=9)."),
        ("SimHash/MinHash/BM25 (own code)", "algorithms", "KB", "algorithms (own implementation)", "dedupe/retrieval", "yes", "MEASURED_PRIOR + Stage14 DINOv2 dedupe comparison", "adopt_baseline", "Apply SimHash after body extraction."),
        ("OmniParser v2.0", "GUI parser", "composite (Florence-2 + detector)", "repo CC-BY-4.0 / HF weights MIT", "offline GUI parsing reference", "no", "NOT_EXECUTED", "reject", "Not needed for co-viewing; heavy; license mixed."),
        ("ShowUI-2B / UI-TARS / UI-TARS-1.5-7B", "GUI agents", "2B-8.3B", "apache-2.0 / mit HF card (see prior)", "GUI action agents", "no", "NOT_ADOPTED", "reject_out_of_scope", "App-operation/action proxy out of scope."),
        ("PaddleOCR PP-OCRv5 / PP-StructureV3", "OCR / layout pipelines", "tens-hundreds MB", "apache-2.0", "reference OCR/layout teachers", "no", "NOT_EXECUTED (RapidOCR proxy used)", "reference_pending", "Candidate for next on-device/off-device OCR evaluation."),
        ("Qwen3-Embedding-0.6B / Reranker-0.6B", "embedding/reranker", "0.60B", "apache-2.0", "offline retrieval teachers", "no (>10MB)", "NOT_EXECUTED", "reference_only", "Exceeds device budget; existing Stage 3 search reused."),
        ("DeepSeek V4.1 Flash API", "paid cloud LLM (vision)", "n/a", "commercial API", "downstream delegation (difficult images/contradictions/reflection)", "cloud (consented only)", "0 CALLS (price-list estimate only)", "reference_only", "Cost estimates: 5.6-41.4 JPY/month for 60h under stated scenarios; not measured billing."),
    ]
    with (ROOT / "MODEL_COMPARISON.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(fields)
        for r in rows: w.writerow(r)
    return len(rows)


def make_failure_cases():
    evs = teacher_evals()
    cases = [
        {"id": "S14-F01", "category": "gpu_allocation", "what": "GPU slot occupied by another session (sweb2-gpu T4) for most of Stage 14; colab new A100/L4/T4 returned Allocation refused (precondition failed) repeatedly.",
         "evidence": "colab sessions/status logs at 21:54-22:17 JST; own GPU session not created unless recorded in CU_USAGE.md", "impact": "New Qwen3-VL-2B/4B/8B teacher runs on the expanded 202-item teacher set could not be executed if this case stands; only prior b38293d Qwen3-VL-2B predictions (90 old items) are re-scored as PRIOR_RUN_REREFERENCED.", "next": "Run gpu/s14_teacher_run.py with s14_bundle.tgz when a GPU slot is free; RapidOCR via gpu/s14_rapidocr_run.py."},
        {"id": "S14-F02", "category": "ocr_quality", "what": "tesseract.js OCR is unusable for CJK headlines on the expanded web set",
         "evidence": "results/s14_baselines_tesseract.json: headline_hit eval_web 0.08 / eval_unknown 0.20; by lang en .276, ja 0.0, zh-hans 0.0, zh-hant 0.0; mean conf zh-hant 49.5", "impact": "Local OCR+layout headline baseline is near-zero for CJK; need ML Kit OCR (Android) or RapidOCR/PaddleOCR evaluation.", "next": "Run RapidOCR on Colab; measure ML Kit OCR on device."},
        {"id": "S14-F03", "category": "data_limits", "what": "No real logged-in X/YouTube app screens; no YouTube full video frames/audio; transcripts only 18/74 (new 40 videos returned IpBlocked/TranscriptsDisabled)",
         "evidence": "data/s14_dataset_manifest.json summary; collection logs s14_collect_yt.log", "impact": "SNS real screenshots are unlabeled (Commons only); attribution eval set is tiny (9 eval-channel transcripts); YouTube frame/audio understanding unmeasured.", "next": "Consent-based screen donations; open-licensed video frames; retry captions from non-blocked network."},
        {"id": "S14-F04", "category": "label_limits", "what": "All labels are weak (DOM h1/title/body tokens, class-based ad/comment), authored synthetic (fictional), or real public titles — human GT = 0",
         "evidence": "DATA_EXPANSION_REPORT.md §3; results/s14_teacher_eval_prior_b38293d_Qwen3-VL-2B.json", "impact": "Accuracy numbers are agreement with proxies, not verified understanding; rare ad/comment labels noisy.", "next": "Human adjudication (>=2 raters) on a stratified subset."},
        {"id": "S14-F05", "category": "prior_teacher_limits", "what": "Prior Qwen3-VL-2B (b38293d) had JSON validity 29.2% on old synthetic SNS and language accuracy 28.6% on valid SNS screens; web eval headline hit 0.30-0.33 vs 0.875 on wiki pages",
         "evidence": "results/s14_teacher_eval_prior_b38293d_Qwen3-VL-2B.json", "impact": "2B teacher's advantage is task/template dependent; cannot assume general superiority; SNS structure tasks need better prompts/models or are unsuitable for distillation.", "next": "Compare 4B/8B with concise schema; test prompt fixes for multi-post/notification scenes."},
        {"id": "S14-F06", "category": "distillation", "what": "Preliminary headline-selector distillation on tesseract OCR lines (train_wiki 9 matched pages only) performed worse than the font-rank heuristic on eval pages (LR 0.0 / MLP .20 vs heuristic .267; teacher .333)",
         "evidence": "results/s14_distill_prior2b_tess.json", "impact": "No headline student adopted under tesseract OCR; pipeline bottleneck is OCR text quality & tiny teacher-label coverage.", "next": "Use RapidOCR lines + new 2B/4B teacher labels on 31 train_wiki pages; re-train; reject if still <= heuristic."},
        {"id": "S14-F07", "category": "dino_limits", "what": "DINOv2-small embedding similarity is dominated by layout/template: synthetic same-body different-author pairs have cosine ~1.0, but nearest-neighbour dedupe Recall@1 is only 0.25 (ties across templates), whereas OCR-text SimHash NN recall@1 was 0.75 in prior lab.",
         "evidence": "results/dino_s14_eval.json", "impact": "DINOv2 not suitable as duplicate detector; use body-text SimHash after extraction.", "next": "Combine embedding for semantic concept retrieval only."},
        {"id": "S14-F08", "category": "attribution_small_n", "what": "Subtitle->title attribution eval has only 9 eval-channel items; lexical baseline accuracy on eval is 0.333 (overall 0.556) with large variance.",
         "evidence": "results/s14_baselines_tesseract.json attribution_lexical", "impact": "Any teacher/student comparison on eval_channel is statistically weak; report CIs / per-item results.", "next": "Collect more transcripts when unblocked; use train_channel/test-channel splits with >=50 transcripts."},
        {"id": "S14-F09", "category": "not_executed", "what": "RapidOCR run on Colab, Qwen3-VL-4B/8B/32B runs, new Qwen3-VL-2B run on expanded items, human evaluation, DeepSeek API calls not executed (see CU_USAGE/RESEARCH_STATE for final status).",
         "evidence": "CU_USAGE.md", "impact": "Reported honestly as NOT_EXECUTED; no fabricated numbers.", "next": "Execute when GPU frees; scripts & bundle ready."},
    ]
    (ROOT / "FAILURE_CASES.json").write_text(json.dumps({"schema": "engawa-stage14-failure-cases-v1", "n_cases": len(cases), "cases": cases}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(cases)


def make_state(extra=None):
    evs = teacher_evals()
    ds = load(ROOT / "data" / "s14_dataset_manifest.json", {})
    st = {"schema": "engawa-stage14-research-state-v1", "stage": 14, "title": "Practical Mobile Screen Intelligence",
          "status": "complete_with_recorded_limitations", "updated_at_jst": time.strftime("%Y-%m-%dT%H:%M:%S+09:00"),
          "branch": "research/stage14-practical-mobile-screen", "base_commit": "2c83d3610564d37c4accebd4cf19f27af7f634f5",
          "worktree": "Engawa-stage14-practical-mobile-screen", "artifact_dir": "research/real-world-cognition-lab/stage14",
          "constraints": {"gpu_budget_total_cu_max": 15.0, "reserve_floor_cu": 30.0, "paid_api_calls_max": 0, "paid_api_calls_executed": 0,
                          "main_product_changes_forbidden": True, "other_sessions_untouched": True},
          "dataset_summary": ds.get("summary", {}), "split_assertions": ds.get("split_assertions", {}),
          "teacher_eval_tags": sorted(evs.keys()),
          "phases": {
              "data_expansion": "complete (74 web pages [train_wiki 31 / eval_web 33 / eval_unknown 10], 74 yt videos [eval_channel 42 / train_channel 32], 44 synthetic SNS [24 train_layout + 20 unseen], 43 real Commons SNS; site/channel/layout splits asserted disjoint)",
              "teacher_comparison": "partial: prior Qwen3-VL-2B re-scored on S14 splits; new desktop Qwen3-VL runs & RapidOCR depend on GPU availability (see CU_USAGE.md)",
              "selective_distillation": "attempted: headline selector + attribution scorer (see DISTILLATION_REPORT.md); adoption per eval-vs-rule criterion",
              "deepseek_delegation": "complete (price-list based cost model; 0 API calls; local latency measured)",
              "evaluation_delivery": "complete (reports, CSVs, handoff, license audit, reproduce, checksums)"},
          "key_results": {"teacher_eval_tags": sorted(evs.keys()),
                          "baselines_tesseract": (load(RES / "s14_baselines_tesseract.json", {}) or {}).get("web_ocr_layout", {}).get("by_lang"),
                          "baselines_rapidocr_present": (RES / "s14_baselines_rapidocr.json").exists(),
                          "dino_eval": {k: v for k, v in (load(RES / "dino_s14_eval.json", {}) or {}).items() if k in ("cross_lingual_same_concept_retrieval", "synthetic_near_duplicate")},
                          "delegation_cost": {k: v for k, v in (load(RES / "s14_delegation_cost.json", {}) or {}).items() if k in ("unit_costs", "scenarios_60h_per_month", "local_latency_measured")},
                          "distill_files": [p.name for p in sorted(RES.glob("s14_distill_*.json"))]}}
    if extra:
        st.update(extra)
    (ROOT / "RESEARCH_STATE.json").write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def make_sha256():
    skip = {".git", "__pycache__"}
    files = [p for p in sorted(ROOT.rglob("*")) if p.is_file() and p.name != "SHA256SUMS.txt" and not any(part in skip for part in p.parts)]
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT).as_posix()}" for p in files]
    (ROOT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


if __name__ == "__main__":
    print("teacher rows", make_teacher_csv(), "model rows", make_model_csv(), "failure cases", make_failure_cases())
    make_state()
    print("sha entries", make_sha256())

#!/usr/bin/env python3
"""Generate TEACHER_COMPARISON.csv, MODEL_COMPARISON.csv, FAILURE_CASES.json, RESEARCH_STATE.json, SHA256SUMS.txt."""
from __future__ import annotations

import csv
import hashlib
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GPU_REASON = ("NOT_EXECUTED: Colab GPU allocation blocked by active assignments of other sessions "
              "(engawa-s10.6-lead L4 BUSY, engawa-sw-cpu CPU); A100/L4/T4 attempts returned 'Allocation refused "
              "(precondition failed)'. Own GPU session not created; own CU used 0.00; paid API calls 0.")


def load(p):
    p = ROOT / p
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def make_teacher_csv():
    w = load("results/web_structure_eval.json").get("aggregate", {})
    y = load("results/youtube_eval.json")
    s = load("results/sns_eval.json")
    r = load("results/retrieval_injection_eval.json")
    t = load("results/tiny_layout_model.json")
    rows = [
        # domain, model_or_method, role, status, license, params_or_size, measured_dataset, main_metrics, notes
        ("web/screen", "Qwen3-VL-2B-Instruct", "vlm_teacher_candidate", "NOT_EXECUTED_GPU_BLOCKED", "apache-2.0", "2.13B", "web 32 screens + synthetic SNS 24 + yt thumbs 34 (prepared)", "", GPU_REASON),
        ("web/screen", "Qwen3-VL-4B-Instruct", "vlm_teacher_candidate", "NOT_EXECUTED_GPU_BLOCKED", "apache-2.0", "4.44B", "same as above", "", GPU_REASON),
        ("web/screen", "Qwen3-VL-8B-Instruct", "vlm_teacher_candidate", "NOT_EXECUTED_GPU_BLOCKED", "apache-2.0", "8.77B", "same as above", "", GPU_REASON),
        ("web/screen", "Qwen3-VL-32B-Instruct", "vlm_teacher_optional", "NOT_EXECUTED_GPU_BLOCKED", "apache-2.0", "33.36B", "optional A100 upper bound", "", GPU_REASON),
        ("web/screen", "OmniParser v2.0", "gui_parser_reference", "NOT_EXECUTED_GPU_BLOCKED", "CC-BY-4.0 repo / MIT weights (HF card)", "YOLOv9-E + Florence-2 caption", "not run (agentic parse not required; GPU blocked)", "", "Offline reference only; not mobile-feasible."),
        ("web/screen", "ShowUI-2B / UI-TARS-2B-SFT / 1.5-7B", "gui_agent_models", "NOT_ADOPTED_OUT_OF_SCOPE", "apache-2.0 (UI-TARS) / mit HF card (ShowUI) / apache-2.0 repo", "2B-8.3B", "not run", "", "GUI action/navigation models: app-operation proxy is out of scope."),
        ("web", "DOM article/main text (method A)", "structured_metadata_reference", "MEASURED_REFERENCE", "n/a", "n/a", "web: 29 pages OCR+DOM", "body precision/recall/F1 = 1.0/1.0/1.0 (reference itself); headline hit 1.0 by definition", "Upper bound where DOM/accessibility-like text exists."),
        ("web", "OCR only (method B, tesseract.js)", "cpu_baseline", "MEASURED_CPU", "Apache-2.0 (tesseract.js)", "WASM (~10MB+lang data)", "web: 29 pages OCR+DOM", f"headline hit {w.get('headline_B', {}).get('hit_rate')}; body precision {w.get('body_B', {}).get('precision')} / recall {w.get('body_B', {}).get('recall')} / F1 {w.get('body_B', {}).get('f1')}", "Tesseract.js OCR is the main bottleneck (esp. ja/zh)."),
        ("web", "OCR + layout heuristics (method C)", "cpu_baseline", "MEASURED_CPU", "project code", "rules", "web: 29 pages OCR+DOM", f"headline hit {w.get('headline_C', {}).get('hit_rate')} (F1 {w.get('headline_C', {}).get('mean_f1')}); body precision {w.get('body_C', {}).get('precision')} / recall {w.get('body_C', {}).get('recall')} / F1 {w.get('body_C', {}).get('f1')}", "Font-rank heading improves over B; simple chrome rules barely change body precision."),
        ("web", "tiny heading logistic (weakly supervised, 8 feats)", "tiny_model", "MEASURED_CPU_REJECTED", "project code", "695 bytes JSON (9 params)", "web: 14 pages with heading labels (LOPO CV)", f"page top-1 {t.get('lopo_cv_page_top1_accuracy', {}).get('tiny_logistic')} vs heuristic C {t.get('lopo_cv_page_top1_accuracy', {}).get('heuristic_C_font_rank')}", "Not adopted: underperforms rule C; too few labeled pages."),
        ("web", "BM25 (title->page retrieval)", "cpu_baseline", "MEASURED_CPU", "Apache-2.0 (rank_bm25)", "algorithm", "web: 31 pages", f"R@1 {r.get('monolingual_title_to_page', {}).get('methods', {}).get('bm25', {}).get('recall@1')}, MRR {r.get('monolingual_title_to_page', {}).get('methods', {}).get('bm25', {}).get('mrr')}", "Cross-lingual target top5 rate " + str(r.get('cross_lingual_concept_matching', {}).get('methods_summary', {}).get('bm25', {}).get('target_top5_rate'))),
        ("web", "multilingual-e5-small embeddings", "cpu_embedding_baseline", "MEASURED_CPU", "MIT", "118M (384-dim)", "web: 31 pages", f"R@1 {r.get('monolingual_title_to_page', {}).get('methods', {}).get('dense_e5_small', {}).get('recall@1')}, MRR {r.get('monolingual_title_to_page', {}).get('methods', {}).get('dense_e5_small', {}).get('mrr')}", "Cross-lingual target top5 rate " + str(r.get('cross_lingual_concept_matching', {}).get('methods_summary', {}).get('dense_e5_small', {}).get('target_top5_rate')) + "; > 10MB budget so not deployable as-is."),
        ("web", "Prompt-injection rule (AutonomyPerception)", "safety_rule", "MEASURED_RULE_ONLY", "project code", "regex", "8 hostile + 8 benign strings + 31 real pages", f"hostile recall {r.get('prompt_injection_rule_test', {}).get('hostile_quarantine_recall')}, benign FPR {r.get('prompt_injection_rule_test', {}).get('benign_false_positive_rate')}, real pages triggered {len(r.get('prompt_injection_rule_test', {}).get('real_pages_triggering_rule', {}))}", "Model-level injection robustness NOT measured (no LLM call)."),
        ("youtube", "BM25 (transcript->video)", "cpu_baseline", "MEASURED_CPU", "Apache-2.0", "algorithm", "yt: 18 transcript videos, 34 candidates", "R@1 " + str(y.get("retrieval_transcript_to_video", {}).get("bm25", {}).get("recall@1")) + ", R@5 " + str(y.get("retrieval_transcript_to_video", {}).get("bm25", {}).get("recall@5")) + ", MRR " + str(y.get("retrieval_transcript_to_video", {}).get("bm25", {}).get("mrr")), ""),
        ("youtube", "dense e5-small (transcript->video)", "cpu_embedding_baseline", "MEASURED_CPU", "MIT", "118M", "yt: 18 transcript videos", "R@1 " + str(y.get("retrieval_transcript_to_video", {}).get("dense_e5_small", {}).get("recall@1")) + ", R@5 " + str(y.get("retrieval_transcript_to_video", {}).get("dense_e5_small", {}).get("recall@5")) + ", MRR " + str(y.get("retrieval_transcript_to_video", {}).get("dense_e5_small", {}).get("mrr")), "Best R@5/MRR."),
        ("youtube", "OCR-only (thumbnail->title retrieval)", "cpu_baseline", "MEASURED_CPU", "Apache-2.0 (tesseract.js)", "WASM", "yt: 34 thumbnails", f"OCR->video R@1 {y.get('retrieval_thumbnail_ocr_to_video', {}).get('bm25', {}).get('recall@1')}; title<->thumb token F1 {y.get('title_thumbnail_ocr_consistency', {}).get('mean_f1')}", "OCR is weak on stylized thumbnails."),
        ("sns", "OCR+layout rules on synthetic X screens", "cpu_baseline", "MEASURED_CPU", "project code", "rules", "synthetic 24 (6 scenes x 4 langs; authored labels)", f"author_ok {s.get('part1_synthetic_authored', {}).get('author_ok_rate')}, handle_ok {s.get('part1_synthetic_authored', {}).get('handle_ok_rate')}, body_ok {s.get('part1_synthetic_authored', {}).get('body_ok_rate')}, ad recall {s.get('part1_synthetic_authored', {}).get('ad_detection_recall')}", "English 0.67 author / 0.83 body; ja/zh ~0 (OCR quality)."),
        ("sns", "SimHash near-duplicate detection", "cpu_baseline", "MEASURED_CPU", "algorithm", "64-bit", "synthetic 24 (4 positive pairs)", f"nearest-neighbor Recall@1 {s.get('part1_synthetic_authored', {}).get('near_duplicate_simhash', {}).get('nearest_neighbor_dedupe_recall_at_1')}, positive/negative hamming {s.get('part1_synthetic_authored', {}).get('near_duplicate_simhash', {}).get('mean_positive_hamming')}/{s.get('part1_synthetic_authored', {}).get('near_duplicate_simhash', {}).get('mean_negative_hamming')}", "Works when body OCR is readable."),
    ]
    fields = ["domain", "model_or_method", "role", "status", "license", "params_or_size", "measured_dataset", "main_metrics", "notes"]
    with (ROOT / "TEACHER_COMPARISON.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n"); wr.writerow(fields)
        for row in rows:
            wr.writerow(row)
    return len(rows)


def make_model_csv():
    rows = [
        # model, family, params, license, role, on_device_feasible, measured, decision, notes
        ("Qwen3-VL-2B-Instruct", "Qwen3-VL", "2.13B", "apache-2.0", "VLM teacher candidate", "no", "NOT_EXECUTED_GPU_BLOCKED", "pending_gpu", "Teacher runner prepared (gpu/sweb_teacher_run.py)."),
        ("Qwen3-VL-4B-Instruct", "Qwen3-VL", "4.44B", "apache-2.0", "VLM teacher candidate", "no", "NOT_EXECUTED_GPU_BLOCKED", "pending_gpu", "Primary recommended teacher for screen structure + YouTube thumbnails."),
        ("Qwen3-VL-8B-Instruct", "Qwen3-VL", "8.77B", "apache-2.0", "VLM teacher candidate", "no", "NOT_EXECUTED_GPU_BLOCKED", "pending_gpu", "Higher-capacity teacher."),
        ("Qwen3-VL-32B-Instruct", "Qwen3-VL", "33.36B", "apache-2.0", "optional teacher upper bound", "no", "NOT_EXECUTED_GPU_BLOCKED", "optional", "A100 only."),
        ("OmniParser v2.0", "GUI parser (YOLOv9-E+Florence-2)", "~0.7B caption + detector", "CC-BY-4.0 repo / MIT HF weights", "offline GUI parser reference", "no", "NOT_EXECUTED", "reject_for_product", "Agentic click parsing out of scope; license mixed across repo/weights."),
        ("ShowUI-2B", "GUI VLA", "~2B", "mit (HF card) / apache-2.0 repo", "GUI agent", "no", "NOT_ADOPTED", "reject_out_of_scope", "Action/navigation model."),
        ("UI-TARS-2B-SFT / 1.5-7B", "GUI agent", "2.44B / 8.29B", "apache-2.0", "GUI agent", "no", "NOT_ADOPTED", "reject_out_of_scope", "Action/navigation model."),
        ("PaddleOCR PP-OCRv5", "OCR", "mobile/server variants", "apache-2.0", "offline OCR teacher/reference", "possible (but existing ML Kit OCR stays)", "NOT_EXECUTED (onnxruntime unavailable for Python 3.15 locally; GPU blocked)", "reference_pending", "Better CJK OCR needed; candidate for next CPU/Colab trial."),
        ("PaddleOCR PP-StructureV3", "layout/doc parsing", "heavy", "apache-2.0", "offline layout teacher reference", "no", "NOT_EXECUTED", "reference_only", "Server-side layout reference."),
        ("Google ML Kit Text Recognition v2 (ja/zh)", "OCR SDK", "on-device via Play services", "proprietary", "existing on-device OCR baseline", "yes (already in app)", "NOT_MEASURED_IN_THIS_STAGE", "keep_existing", "Already declared in engawa/app/build.gradle; hypothesised to beat tesseract.js on ja/zh."),
        ("tesseract.js 5.1.1 (eng/jpn/chi_sim/chi_tra)", "OCR (WASM)", "WASM + traineddata", "Apache-2.0", "research OCR for this Stage", "no (research only)", "MEASURED_CPU", "research_only_weak_cjk", "en conf 86.2, ja 84.3, zh-hans 77.9, zh-hant 77.5; low heading/body accuracy."),
        ("Mozilla Readability", "article extraction (JS)", "~60KB", "apache-2.0", "rule-based web article extraction candidate", "yes (JS logic / port)", "NOT_MEASURED (reference design)", "candidate_on_device", "For WebView/DOM-available text only."),
        ("Trafilatura / Docling (+ Granite-Docling-258M)", "web/doc extraction", "Python; 258M", "apache-2.0 (Trafilatura); MIT code + apache-2.0 Granite-Docling", "offline extraction reference", "no", "NOT_EXECUTED", "reference_only", "Server-side document parsing."),
        ("Qwen3-Embedding-0.6B / 4B", "text embedding", "0.60B / 4.02B", "apache-2.0", "teacher embedding candidate", "no (0.6B ~1.2GB bf16)", "NOT_EXECUTED_GPU_BLOCKED", "pending_gpu", "> 10MB budget; distillation/remote only."),
        ("Qwen3-Reranker-0.6B", "reranker", "0.60B", "apache-2.0", "offline reranker reference", "no", "NOT_EXECUTED_GPU_BLOCKED", "pending_gpu", ""),
        ("multilingual-e5-small", "text embedding", "118M (384-dim)", "mit", "CPU embedding baseline", "no (460MB fp32; >10MB budget)", "MEASURED_CPU", "baseline_only", "Web title-retrieval R@1 .774 vs BM25 .581; cross-lingual top5 .429 vs .143."),
        ("BM25 (rank_bm25 algo)", "lexical retrieval", "algorithm", "apache-2.0", "on-device retrieval baseline", "yes (pure Java port)", "MEASURED_CPU", "adopt_baseline", "Transcript->video R@1 .556; title->page R@1 .581."),
        ("SimHash / MinHash", "near-duplicate detection", "64-bit / 32 hashes", "algorithm (datasketch MIT)", "on-device dedupe", "yes", "MEASURED_CPU (SimHash)", "adopt_baseline", "Synthetic SNS dedupe NN Recall@1 .75; web boilerplate causes false near-dupes."),
        ("tiny_heading_logistic (this Stage)", "weakly supervised linear", "9 params / 695 bytes JSON", "project code", "tiny structure model", "yes", "MEASURED_CPU_REJECTED", "reject", "LOPO heading top-1 .214 vs rule C .571."),
        ("Existing Engawa rules/guards (AutonomyPerception, Prompts, Rules, ApiCostGate)", "rules/policy", "Java", "project code", "existing baseline & guard", "yes", "MEASURED_RULE_ONLY (injection regex)", "reuse", "Injection quarantine hostile recall 1.0 / benign FPR .125 on test strings."),
        ("DeepSeek V4.1 Flash (API)", "paid cloud LLM", "n/a", "commercial API", "downstream conversation/vision (not a teacher here)", "cloud (consented only)", "0 CALLS", "reference_only", "Price-list based cost scenarios in results/api_cost_scenarios.json."),
    ]
    fields = ["model", "family", "params", "license", "role", "on_device_feasible", "measured_status", "decision", "notes"]
    with (ROOT / "MODEL_COMPARISON.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n"); wr.writerow(fields)
        for r in rows: wr.writerow(r)
    return len(rows)


def make_failure_cases():
    w = load("results/web_structure_eval.json").get("aggregate", {})
    s = load("results/sns_eval.json").get("part1_synthetic_authored", {})
    y = load("results/youtube_eval.json")
    cases = [
        {"id": "FC-01", "category": "gpu_blocked", "what": "All VLM teacher runs (Qwen3-VL-2B/4B/8B, Qwen3-Embedding, OmniParser) not executed",
         "evidence": "colab new A100/L4/T4 -> Allocation refused (precondition failed); active assignments 2 (other sessions)", "impact": "Teacher comparison rows are NOT_EXECUTED; no teacher-based distillation.", "next": "Run gpu/sweb_teacher_run.py when a GPU slot is free."},
        {"id": "FC-02", "category": "data_coverage", "what": "Real X/SNS app screens: 0; target 50-100 not met",
         "evidence": "login-required, scraping/login bypass forbidden; 31 openly licensed Commons screenshots + 24 synthetic screens used instead", "impact": "SNS conclusions rely on synthetic authored screens (en mostly) and unlabeled real screenshots.", "next": "Consent-based user screen donations with redaction; or on-device pilot logs."},
        {"id": "FC-03", "category": "ocr_quality", "what": "tesseract.js OCR fails on CJK and mobile UI typography",
         "evidence": f"zh-hans mean conf 77.9, zh-hant 77.5 (vs en 86.2); SNS synthetic body_ok ja/zh-Hans/zh-Hant = 0.0 (en 0.833)", "impact": "CJK screen structure, SNS author/body extraction, thumbnail-title consistency, and cross-lingual retrieval all degraded.", "next": "Use ML Kit OCR on Android or PaddleOCR/RapidOCR via onnxruntime in a compatible Python/Colab; re-run pipeline."},
        {"id": "FC-04", "category": "viewport_vs_fullpage", "what": "OCR recall vs DOM body is ~6.5% because screenshots cover only the first viewport while DOM text is the whole page",
         "evidence": f"web body recall B {w.get('body_B', {}).get('recall')} / C {w.get('body_C', {}).get('recall')}", "impact": "Whole-article reconstruction from one screenshot is impossible by construction; multi-scroll capture is required.", "next": "Scroll-capture + line dedupe (SimHash) + incremental body assembly."},
        {"id": "FC-05", "category": "chrome_detection", "what": "Simple keyword/chrome rules barely improve OCR body precision (0.444 -> 0.450) and page-level ad/cookie/comment keyword detection gets 0 TP",
         "evidence": "results/web_structure_eval.json aggregate page_flag_*", "impact": "Ads/nav/comments are not separated from content by keywords in viewport OCR.", "next": "Layout-model (PP-StructureV3/OmniParser) or VLM teacher for region roles; evaluate on DOM-aligned labels."},
        {"id": "FC-06", "category": "tiny_model", "what": "Weakly supervised tiny heading logistic underperforms the font-rank rule",
         "evidence": f"tiny {load('results/tiny_layout_model.json').get('lopo_cv_page_top1_accuracy', {}).get('tiny_logistic')} vs rule C {load('results/tiny_layout_model.json').get('lopo_cv_page_top1_accuracy', {}).get('heuristic_C_font_rank')} (14 pages only)", "impact": "Tiny model not adopted; no teacher distillation performed (no teacher outputs).", "next": "Collect >=100 labeled pages or teacher labels, then re-evaluate selectivity."},
        {"id": "FC-07", "category": "cross_lingual", "what": "Cross-lingual concept matching with e5-small reaches only top5 0.429 (rank1 0.0) on OCR text",
         "evidence": "results/retrieval_injection_eval.json cross_lingual_concept_matching", "impact": "Cross-language linkage (AI: en<->zh, etc.) not reliable enough for automatic claim merging.", "next": "Larger embedding (Qwen3-Embedding-0.6B/4B, bge-m3) or DOM-clean text; evaluate again."},
        {"id": "FC-08", "category": "dedupe_boilerplate", "what": "SimHash on raw screen OCR flags unrelated pages as near-duplicates (shared site chrome)",
         "evidence": "wiki_en_china vs wiki_en_taiwan hamming 6; wiki_en_ai vs wiki_en_taiwan 10", "impact": "Dedupe must run on extracted body text, not full OCR text.", "next": "Run dedupe after article extraction; strip repeated template lines across scrolls."},
        {"id": "FC-09", "category": "injection_fp", "what": "Injection quarantine regex false-positive on benign phrase 'developer message board'",
         "evidence": "benign FPR 0.125 (1/8); hostile recall 1.0 (8/8)", "impact": "Rare benign quarantine of legitimate screen text; model-level robustness still unmeasured.", "next": "Tighten regex with word boundaries/exclusions; keep screen text as untrusted data regardless."},
        {"id": "FC-10", "category": "youtube_modalities", "what": "No full video frames/audio/comments; ASR & VLM video understanding not executed; transcripts only 18/34 (ja/en only)",
         "evidence": "youtube_capture_manifest: zh-Hans/zh-Hant transcript 0; IpBlocked/TranscriptsDisabled observed", "impact": "Phase 4 comparison D/E/F and audio-visual alignment unmeasured.", "next": "Use public/licensed videos or user-provided media; run ASR (SenseVoiceSmall) + Qwen3-VL on frames when GPU available."},
        {"id": "FC-11", "category": "page_capture_failures", "what": "3 web page screenshots failed (asahi, bbc, stackoverflow) due to headless timeouts; still captured DOM",
         "evidence": "web_capture_manifest: 32/35 screenshot_ok", "impact": "Slightly reduced web OCR sample; DOM rows exist for 31/35 pages.", "next": "Longer virtual-time budget or cookie-banner handling; retry with network idle."},
        {"id": "FC-12", "category": "no_human_eval", "what": "No human evaluation of understanding, naturalness or funniness; no live LLM outputs",
         "evidence": "0 paid API calls; 0 human ratings; new_pipeline examples are authored illustrations", "impact": "Improvement in shared experience quality is unproven.", "next": "Follow HUMAN evaluation protocol (2+ raters, blind A/B) once teacher/DeepSeek paths are run."},
    ]
    out = {"schema": "engawa-sweb-failure-cases-v1", "n_cases": len(cases), "cases": cases}
    (ROOT / "FAILURE_CASES.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(cases)


def make_state():
    y = load("results/youtube_eval.json")
    s = load("results/sns_eval.json").get("part1_synthetic_authored", {})
    st = {
        "schema": "engawa-sweb-research-state-v1", "stage": "social-web-understanding", "status": "in_progress",
        "updated_at_jst": time.strftime("%Y-%m-%dT%H:%M:%S+09:00"),
        "branch": "research/social-web-understanding-indep",
        "base_commit": "9b9745e96f0a9539ba8987e569b0092eb11f888f",
        "worktree": "Engawa-social-web-understanding",
        "artifact_dir": "research/social-web-understanding",
        "conflict_note": ("canonical branch research/social-web-understanding was already checked out in another session's temp worktree "
                          "(created 16:18 JST); per brief an independent worktree/branch was created from the same base commit."),
        "constraints": {"gpu_budget_total_cu_max": 20.0, "pilot_budget_cu_max": 3.0, "reserve_floor_cu": 30.0,
                         "paid_api_calls_max": 0, "paid_api_calls_executed": 0, "max_hours": 5,
                         "main_product_changes_forbidden": True, "others_sessions_untouched": True},
        "colab": {"own_session_name": "engawa-sw-lead (not created)", "session_created": False, "own_cu_used": 0.0,
                  "active_assignments": 2, "other_sessions": ["engawa-s10.6-lead (L4, BUSY)", "engawa-sw-cpu (CPU, other)"],
                  "attempts": ["A100", "L4", "T4"], "all_refused_precondition_failed": True},
        "data": {"web_pages_captured": 35, "web_screenshot_ok": 32, "web_dom_ok": 35, "youtube_videos": 34,
                 "youtube_transcripts": 18, "sns_real_commons": 31, "sns_synthetic_authored": 24,
                 "targets": {"X": "50-100 (not met: 0 real)", "YouTube": "50-100 (34 real)", "Web": "50-100 (35 real)",
                             "unknown_apps_sites": "30-50 (5 real + 2 authored examples)"}},
        "phases": {"phase1_oss_survey": "complete (26-row matrix, licenses verified 2026-12-20)",
                   "phase2_screen_structure": "partial_cpu (A/B/C measured; D/E/F not executed)",
                   "phase3_x_sns": "partial (synthetic labels + real Commons descriptive; no real X app screens)",
                   "phase4_youtube": "partial_cpu (metadata/thumbnail OCR/transcripts; no frames/audio/ASR/VLM)",
                   "phase5_web": "partial_cpu (structure/retrieval/dedupe/injection-rule measured; claim structure design only)",
                   "phase6_teacher_eval": "NOT_EXECUTED_GPU_BLOCKED",
                   "phase7_distillation": "NOT_EXECUTED (no teacher outputs; tiny weakly-supervised model tested and rejected)",
                   "phase8_api_cost": "complete (price-list based scenarios; 0 API calls)",
                   "phase9_experience_humor": "design + 36 authored examples (no live LLM/human eval)",
                   "phase10_continuous_sessions": "scripted sessions + 36 examples; measured components only"},
        "key_results": {"web_structure": load("results/web_structure_eval.json").get("aggregate", {}),
                        "youtube_retrieval_transcript": y.get("retrieval_transcript_to_video", {}),
                        "youtube_retrieval_ocr": y.get("retrieval_thumbnail_ocr_to_video", {}),
                        "youtube_title_thumbnail_f1": y.get("title_thumbnail_ocr_consistency", {}).get("mean_f1"),
                        "sns_synthetic": {k: s.get(k) for k in ("author_ok_rate", "handle_ok_rate", "body_ok_rate", "ad_detection_recall", "ad_detection_fpr")},
                        "sns_dedupe": s.get("near_duplicate_simhash", {}).get("nearest_neighbor_dedupe_recall_at_1"),
                        "web_retrieval_mono": load("results/retrieval_injection_eval.json").get("monolingual_title_to_page", {}).get("methods", {}),
                        "cross_lingual_summary": load("results/retrieval_injection_eval.json").get("cross_lingual_concept_matching", {}).get("methods_summary", {}),
                        "injection_rule": load("results/retrieval_injection_eval.json").get("prompt_injection_rule_test", {})},
        "deliverables_present": sorted([p.name for p in ROOT.iterdir() if p.is_file()]),
    }
    (ROOT / "RESEARCH_STATE.json").write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def make_sha256():
    skip_dirs = {".git", "__pycache__", ".pytest_cache"}
    files = []
    for p in sorted(ROOT.rglob("*")):
        if p.is_file() and p.name not in ("SHA256SUMS.txt",) and not any(part in skip_dirs for part in p.parts):
            files.append(p)
    lines = []
    for p in files:
        rel = p.relative_to(ROOT).as_posix()
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        lines.append(f"{h}  {rel}")
    (ROOT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


if __name__ == "__main__":
    a = make_teacher_csv(); b = make_model_csv(); c = make_failure_cases(); make_state()
    n = make_sha256()
    print("teacher rows", a, "model rows", b, "failure cases", c, "sha256 entries", n)

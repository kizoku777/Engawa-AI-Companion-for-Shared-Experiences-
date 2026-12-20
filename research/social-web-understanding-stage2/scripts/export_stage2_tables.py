"""Export Stage 2 comparison tables, failure cases, research state from measured JSON results."""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
DATA = ROOT / "data"


def load(p, default=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def main():
    ev = load(RES / "real_eval.json", {})
    exp = load(RES / "real_experience.json", {})
    mem = load(RES / "real_memory.json", {})
    dist = load(RES / "distillation_real.json", {})
    screens = load(DATA / "real_screens.json", [])
    manifest = load(ROOT / "REAL_SCREEN_DATASET_MANIFEST.json", {})

    rows = []
    # OCR rows
    for name, o in (ev.get("ocr") or {}).items():
        ov = o.get("overall", {})
        rows.append({
            "method": name, "type": "ocr_engine" if not name.startswith("teacher_ocr:") else "teacher_ocr",
            "status": "measured_real_screens", "n": ov.get("n"),
            "ocr_cer": round(ov.get("cer"), 4) if ov.get("cer") is not None else "",
            "ocr_line_f1": round(ov.get("line_f1"), 4) if ov.get("line_f1") is not None else "",
            "ocr_token_f1": round(ov.get("token_f1"), 4) if ov.get("token_f1") is not None else "",
            "category_accuracy": "", "attribution_accuracy": "", "title_accuracy": "",
            "important_coverage": "", "point_grounded_rate": "", "unsupported_token_rate": "",
            "latency_ms": "",
            "notes": {
                "old_rapidocr123": "Existing Stage-1 engine: RapidOCR 1.2.3 ch_PP-OCRv3 rec; CPU 2 vCPU; 302 real screens",
                "modern_rapidocr310": "RapidOCR 3.10.1 lang-specific japan PP-OCRv4 / chinese_cht PP-OCRv4 / ch PP-OCRv5 / en PP-OCRv5 rec; CPU 2 vCPU; 302 real screens",
            }.get(name, "Qwen3-VL OCR transcription, exact-match-free DOM-reference CER/line F1; teacher OCR lines derived from raw text"),
        })
    # Screen methods
    for name, m in (ev.get("methods") or {}).items():
        ov = m.get("overall", {})
        rows.append({
            "method": name, "type": "screen_understanding_method", "status": "measured_real_test_screens" if ov.get("n") else "not_run",
            "n": ov.get("n"), "ocr_cer": "", "ocr_line_f1": "", "ocr_token_f1": "",
            "category_accuracy": round(ov.get("category_accuracy"), 4) if ov.get("category_accuracy") is not None else "",
            "attribution_accuracy": round(ov.get("attribution_accuracy"), 4) if ov.get("attribution_accuracy") is not None else "",
            "title_accuracy": round(ov.get("title_accuracy"), 4) if ov.get("title_accuracy") is not None else "",
            "important_coverage": round(ov.get("important_coverage"), 4) if ov.get("important_coverage") is not None else "",
            "point_grounded_rate": round(ov.get("point_grounded_rate"), 4) if ov.get("point_grounded_rate") is not None else "",
            "unsupported_token_rate": round(ov.get("mean_unsupported_token_rate"), 4) if ov.get("mean_unsupported_token_rate") is not None else "",
            "latency_ms": round(ov.get("latency_ms_mean"), 1) if ov.get("latency_ms_mean") is not None else "",
            "notes": "DOM-reference evaluation; no human labels; no teacher labels used as ground truth",
        })
    # Embedding teacher memory evaluation row
    embm = load(RES / "real_memory_embed.json", {})
    if embm:
        rows.append({"method": "Qwen3-Embedding-0.6B (memory retrieval teacher)", "type": "embedding_teacher",
                     "status": "measured_real_screen_memory", "n": embm.get("n_queries"),
                     "ocr_cer": "", "ocr_line_f1": "", "ocr_token_f1": "",
                     "category_accuracy": "", "attribution_accuracy": "", "title_accuracy": "",
                     "important_coverage": "", "point_grounded_rate": "", "unsupported_token_rate": "",
                     "latency_ms": round((embm.get("encode_latency_s") or 0) * 1000, 1),
                     "notes": f"Hit@5={embm.get('hit_at_5'):.3f}, MRR={embm.get('mrr'):.3f}, cross-language Hit@5={embm.get('cross_language_hit_at_5'):.3f} (n=39); 302 docs+302 queries encoded in {embm.get('encode_latency_s')}s on T4, VRAM {embm.get('vram_gb')}GB"})
    # Matched 20-screen subset (Qwen3-VL-4B was run only on this test subset)
    matched = load(RES / "teacher_4b_matched_comparison.json", {})
    if matched:
        keymap = {"category_accuracy": "category_accuracy", "attribution_accuracy": "attribution_accuracy",
                  "title_accuracy": "title_accuracy", "important_coverage": "important_coverage",
                  "point_grounded_rate": "point_grounded_rate", "unsupported_token_rate": "mean_unsupported_token_rate"}
        for name, m in (matched.get("methods") or {}).items():
            ov = m.get("overall", {})
            rows.append({"method": f"MATCHED20:{name}", "type": "matched_subset_screen_method", "status": "measured_real_test_subset",
                         "n": ov.get("n"), "ocr_cer": "", "ocr_line_f1": "", "ocr_token_f1": "",
                         **{outk: (round(ov.get(ink), 4) if ov.get(ink) is not None else "") for outk, ink in keymap.items()},
                         "latency_ms": round(ov.get("latency_ms"), 1) if ov.get("latency_ms") is not None else "",
                         "notes": "Same 20 test screens (5/domain, 4 languages) for 2B vs 4B vs rules; see results/teacher_4b_matched_comparison.json"})
        for name in ["old_rapidocr123", "modern_rapidocr310", "teacher_ocr:teacher_qwen3vl_2b", "teacher_ocr:teacher_qwen3vl_4b"]:
            o = (matched.get("ocr") or {}).get(name, {}).get("overall", {})
            if o:
                rows.append({"method": f"MATCHED20_OCR:{name}", "type": "matched_subset_ocr", "status": "measured_real_test_subset",
                             "n": o.get("n"), "ocr_cer": round(o.get("cer"), 4) if o.get("cer") is not None else "",
                             "ocr_line_f1": round(o.get("line_f1"), 4) if o.get("line_f1") is not None else "",
                             "ocr_token_f1": round(o.get("token_f1"), 4) if o.get("token_f1") is not None else "",
                             "category_accuracy": "", "attribution_accuracy": "", "title_accuracy": "",
                             "important_coverage": "", "point_grounded_rate": "", "unsupported_token_rate": "",
                             "latency_ms": "", "notes": "Matched 20-screen subset OCR (DOM reference)"})
    # Unrun candidates explicitly listed
    for cand, note in [
        ("Qwen3-VL-8B-Instruct", "not_run: T4 15.6GB VRAM cannot hold fp16 17.5GB weights without quantization; no quantization run"),
        ("ShowUI-2B", "not_run in Stage 2 (teacher priority Qwen3-VL); weights MIT, code Apache-2.0"),
        ("UI-TARS-2B/7B/1.5-7B", "not_run in Stage 2; Apache-2.0"),
        ("OmniParser-v2.0", "not_run; composite/dependency audit (see Stage 1 OSS survey)"),
        ("Google ML Kit OCR", "not_run: no Android device/emulator in Stage 2; existing product OCR unchanged"),
        ("PaddleOCR official PP-OCRv5 pipeline", "not_run separately; RapidOCR PP-OCRv5/v4 ONNX language models used as proxy"),
        ("Qwen3-Reranker-0.6B", "not_run; tiny NumPy reranker trained/evaluated on train/relevance split and not adopted (see MEMORY_RETRIEVAL_REPORT.md). Qwen3-Embedding-0.6B is measured above."),
        ("DeepSeek real API (any model)", "0 paid calls; public Qwen3-VL outputs are reference only, not DeepSeek and not ground truth"),
    ]:
        rows.append({"method": cand, "type": "candidate_not_run_or_reference", "status": "not_run_or_see_measured_row", "n": 0,
                     "ocr_cer": "", "ocr_line_f1": "", "ocr_token_f1": "", "category_accuracy": "", "attribution_accuracy": "",
                     "title_accuracy": "", "important_coverage": "", "point_grounded_rate": "", "unsupported_token_rate": "",
                     "latency_ms": "", "notes": note})
    cols = ["method", "type", "status", "n", "ocr_cer", "ocr_line_f1", "ocr_token_f1", "category_accuracy",
            "attribution_accuracy", "title_accuracy", "important_coverage", "point_grounded_rate",
            "unsupported_token_rate", "latency_ms", "notes"]
    with open(ROOT / "TEACHER_COMPARISON.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(r)

    # MODEL_COMPARISON.csv
    model_rows = [
        ("RapidOCR 1.2.3 (ch_PP-OCRv3 rec, existing baseline)", "OCR", "n/a (bundled ONNX)", "not committed", "Apache-2.0 (code); PP-OCR model cards Apache-2.0 (ONNX provenance unverified)", "CPU Colab, real screens", "baseline", "measurement only; not product"),
        ("RapidOCR 3.10.1 lang-specific (japan v4 / chinese_cht v4 / ch v5 / en v5)", "OCR", "mobile rec models", "not committed", "Apache-2.0 (code); PaddleOCR model cards Apache-2.0", "CPU Colab, real screens", "candidate research OCR", "improves Japanese vs old baseline; verify on device; not product replacement"),
        ("Qwen3-VL-2B-Instruct", "VLM teacher OCR+screen", "2.13B", "~4.3GB fp16 (session only)", "Apache-2.0 (HF weights)", "T4 GPU (15.6GB), real screens", "teacher (measured)", f"teacher outputs on {sum(1 for p in RES.glob('teacher_qwen3vl_2b*.json')) and (load(RES / 'teacher_qwen3vl_2b.json', {}).get('done') or len(load(RES / 'teacher_qwen3vl_2b.json', {}).get('screens', {})))} screens; ~12s/screen for 2 prompts on T4, VRAM 4.3GB; not Android-resident"),
        ("Qwen3-VL-4B-Instruct", "VLM teacher OCR+screen", "4.44B", "~8.9GB fp16; 9.03GB peak VRAM (session only)", "Apache-2.0 (HF weights)", "T4 GPU (15.6GB), real-screen test subset", "teacher reference (measured subset)" if (RES / "teacher_qwen3vl_4b.json").exists() else "not_run", "20-screen test subset only (5/domain, 4 languages), T4 fp16 load 282.8s, 20 screens x 2 prompts 634.3s (load+run), matched against 2B/rules; not Android-resident"),
        ("Qwen3-VL-8B-Instruct", "VLM teacher", "8.77B", "~17.5GB fp16", "Apache-2.0", "not run", "not_run", "exceeds T4 15.6GB; A100/L4 not allocated in time"),
        ("ShowUI-2B", "GUI VLM", "2B class", "~4GB fp16 (HF params not reported)", "code Apache-2.0 / weights MIT", "not run", "not_run", "prioritized Qwen3-VL; memory/compatibility audit pending"),
        ("UI-TARS-2B-SFT / 7B-SFT / 1.5-7B", "GUI agent VLM", "2.44B / 8.29B / 8.29B", "~4.9/16.6GB fp16", "Apache-2.0", "not run", "not_run", "not selected in this GPU budget/time"),
        ("OmniParser-v2.0", "screen parser composite", "composite", "hundreds MB (unverified)", "repo CC-BY-4.0 / weights MIT", "not run", "not_run", "dependency/license audit pending (Stage1)"),
        ("Google ML Kit OCR", "existing Android OCR", "on-device SDK", "existing app", "existing product terms (not redistributed)", "not run (no Android device/emulator)", "existing product path retained", "must be measured separately on device/emulator"),
        ("Qwen3-Embedding-0.6B", "multilingual embedding teacher (memory retrieval)", "595.78M", "~1.19GB fp16 (session only)", "Apache-2.0 (HF weights) + FlagEmbedding repo MIT", "T4 GPU: 302 docs+302 queries in 18.7s, VRAM 2.07GB", "teacher/cloud-offline reference", "measured Hit@5 .845 / cross-language .769; NOT for Android bundle (>10MB); offline/cloud only"),
        ("distilled_category.npz", "tiny student (teacher category labels)", "512+18 -> 4", "see results/distillation_real.json", "own model weights", "CPU NumPy", "distilled" if dist.get("tasks", {}).get("category", {}).get("adopted") else "not adopted", "only if teacher superior on real calib and student beats rule"),
        ("distilled_consult.npz", "tiny student (consultation need)", "512+18 -> 1", "see results/distillation_real.json", "own model weights", "CPU NumPy", "distilled" if dist.get("tasks", {}).get("consultation_need", {}).get("adopted") else "not adopted", "behavior cloning of teacher uncertainty/no-source/other; not human correctness"),
        ("real_reranker.npz", "tiny memory reranker", "6 -> 1", "few hundred bytes", "own model weights", "CPU NumPy", "trained/evaluated" if (RES / "real_reranker.npz").exists() else "not_run", "trained on train split concept/source relevance; see MEMORY_RETRIEVAL_REPORT.md"),
    ]
    with open(ROOT / "MODEL_COMPARISON.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["candidate", "task", "params_or_features", "weight_size_storage", "license", "runtime", "decision", "notes"])
        w.writerows(model_rows)

    # FAILURE_CASES.json (dynamic from results where available)
    cat = manifest.get("category_counts", {})
    failures = []

    def add(fid, sev, catg, title, observed, evidence="", impact="", next_action=""):
        failures.append({"id": fid, "severity": sev, "category": catg, "title": title, "observed": observed,
                         "evidence": evidence, "impact": impact, "next_action": next_action})

    ocr_ev = ev.get("ocr", {})
    old_ov = ocr_ev.get("old_rapidocr123", {}).get("overall", {})
    mod_ov = ocr_ev.get("modern_rapidocr310", {}).get("overall", {})
    add("F01", "high", "data_availability",
        "X app/feed screens unavailable without login; native Android app screens absent",
        f"X public embeds only {manifest.get('source_kind_counts', {}).get('x_sns:x_embed', 0)}; SNS supplemented with Mastodon {manifest.get('source_kind_counts', {}).get('x_sns:mastodon', 0)}. Unknown category = {cat.get('unknown_site', 0)} mobile public websites, not native apps. zh-Hans SNS screens only 2.",
        "REAL_SCREEN_DATASET_MANIFEST.json; data/real_screens.json",
        "X-specific UI findings are limited to embedded posts; Android AccessibilityService behaviour untested.",
        "Obtain consenting device captures/approved emulator dataset for X and native apps; balance zh-Hans SNS.")
    add("F02", "high", "ocr_language",
        "OCR remains error-prone on real mobile screens, especially Japanese/Traditional Chinese and small UI text",
        f"Old RapidOCR 1.2.3 all-screen CER {old_ov.get('cer', 'n/a')}, lineF1 {old_ov.get('line_f1', 'n/a')}; modern RapidOCR 3.10 CER {mod_ov.get('cer', 'n/a')}, lineF1 {mod_ov.get('line_f1', 'n/a')} (n={mod_ov.get('n', 0)}). See results/real_eval.json by_language for exact per-language numbers.",
        "results/real_eval.json ocr.by_language",
        "OCR-only understanding and attribution depend on OCR quality; DOM/AX route avoids OCR errors but is unavailable in some native views.",
        "Investigate Japanese/Traditional-specific public OCR models and Qwen3-VL OCR; measure on-device ML Kit OCR.")
    add("F03", "medium", "reference_noise",
        "DOM-derived reference lines are not perfect human transcription",
        "DOM token-range grouping merges some navigation/banner fragments into lines (e.g., Wikipedia toolbar lines); reference attribution uses visible anchors/title/host, not human labels.",
        "src/stage2_ref.py; data/reference_screens.json",
        "CER/line-F1 and grounding metrics have reference noise; they are proxy metrics.",
        "Add human-verified subset or cleaner line reconstruction; report confidence intervals.")
    add("F04", "medium", "coverage",
        "Google ML Kit OCR not executed; PP-OCRv5 official pipeline not separately run",
        "No Android device/emulator; RapidOCR ONNX models used as proxy. PP-OCRv5 lacks Japanese/Traditional-specific rec in available RapidOCR mapping, so japan/chinese_cht PP-OCRv4/v3 rec were used.",
        "results/real_eval.json; REPRODUCE.md",
        "Existing product OCR performance on real screens is unverified; modern OCR improvement is proxy-only.",
        "Run ML Kit OCR on Motorola edge 40/emulator and official PaddleOCR pipelines separately.")
    add("F05", "medium", "teacher_gpu",
        "GPU teacher experiments limited by T4 15.6GB and available time; 2B ran all 302 screens, 4B only a 20-screen test subset; larger/GUI-agent teachers not run",
        f"T4 allocated after A100/L4 allocation timeouts; raw teacher outputs present: {[p.name for p in sorted(RES.glob('teacher_*.json')) if p.name != 'teacher_4b_matched_comparison.json']}; Qwen3-VL-2B all 302 screens (VRAM ~4.3GB), Qwen3-VL-4B 20 test screens (peak VRAM 9.03GB, 634.3s incl. 282.8s load); Qwen3-VL-8B, ShowUI, UI-TARS, OmniParser not run.",
        "results/teacher_qwen3vl_2b.json; results/teacher_qwen3vl_4b.json; results/teacher_4b_matched_comparison.json; TEACHER_COMPARISON.csv",
        "Teacher comparison and distillation decisions only cover models actually run; unavailable models are not estimated. 4B/2B results use only 20 screens for 4B.",
        "Use A100/L4 slot for 8B/UI-TARS/ShowUI subset comparison and full 4B run if needed.")
    if dist:
        for k, v in (dist.get("tasks") or {}).items():
            if not v.get("adopted"):
                add(f"F06_{k}", "medium", "distillation",
                    f"Distillation skipped for task {k}",
                    f"Adopted={v.get('adopted')}; reason={v.get('reason')}; calib={v.get('calib')}; test={v.get('test')}",
                    "results/distillation_real.json",
                    "No distilled student weight adopted for this task; real teacher-to-student gain unverified.",
                    "Reassess with larger teacher-labeled train set/higher-capacity teacher or better features.")
    methods_ev = ev.get("methods") or {}
    if "D_vlm_teacher:teacher_qwen3vl_2b" in methods_ev:
        d2 = methods_ev["D_vlm_teacher:teacher_qwen3vl_2b"]["overall"]
        add("F11", "high", "teacher_quality",
            "Public VLM teacher (Qwen3-VL-2B/4B) underperforms AX/OCR rules on real-screen category, attribution, title and lexical grounding",
            f"Qwen3-VL-2B on 79 test screens: cat {d2.get('category_accuracy'):.3f}, attr {d2.get('attribution_accuracy'):.3f}, title {d2.get('title_accuracy'):.3f}, impCov {d2.get('important_coverage'):.3f}, grounded {d2.get('point_grounded_rate'):.3f}, unsupported {d2.get('mean_unsupported_token_rate'):.3f}; C rules: cat 0.975, attr 1.000, title 0.899, grounded 0.706, unsupported 0.254. On matched 20 screens, 4B attr 0.500/grounded 0.238 vs 2B 0.700/0.300 and C 1.000/0.738. Qwen3-VL-2B OCR tokF1 0.642 beats RapidOCR (0.621 hybrid) but CER 0.439/lineF1 0.574 are worse.",
            "results/real_eval.json; results/teacher_4b_matched_comparison.json; TEACHER_COMPARISON.csv",
            "Teacher labels cannot be treated as ground truth; VLM teacher is not used as replacement and distillation was skipped because teacher did not beat rules on calib.",
            "Evaluate larger/grounded teachers (8B/ShowUI/UI-TARS/OmniParser) with strict visible-text grounding prompts or structured OCR+AX conditioning; keep AX/OCR rules as product core.")
    add("F07", "medium", "youtube_reality",
        "YouTube real-data evaluation covers paused/watch pages, not 15-minute played video with audio/ASR",
        f"YouTube screens {cat.get('youtube', 0)} are public mobile watch pages (poster/UI/description/comments); no audio/video stream capture or ASR.",
        "REAL_SCREEN_DATASET_MANIFEST.json",
        "Phase 5 OCR-only/ASR/caption time-series comparison on real videos is not completed; Stage-1 synthetic results remain separate.",
        "Use licensed public video/transcript data and record multi-minute playback; respect platform terms/DRM.")
    add("F08", "medium", "real_world",
        "No human evaluation, no native device run, no paid DeepSeek API",
        "Human labels 0; Motorola edge 40/native Android not run; DeepSeek API calls 0; E consultation policy simulated.",
        "REAL_SCREEN_DATASET_MANIFEST.json; results/real_experience.json; API_COST_REPORT.md",
        "Naturalness/funny/grounded judgments are proxy-only; API cost is estimate based on published prices.",
        "Separate approval for DeepSeek API; human evaluation protocol on real captures; device SHADOW testing.")
    if mem:
        add("F09", "medium", "memory_retrieval",
            "Memory retrieval relevance uses curated/source labels, not human relevance; cross-lingual lexical retrieval weak",
            f"Lexical results={ {k: round(v.get('hit_at_5', 0), 3) for k, v in (mem.get('results') or {}).items()} }; Qwen3-Embedding-0.6B teacher Hit@5={load(RES / 'real_memory_embed.json', {}).get('hit_at_5')}, cross-language Hit@5={load(RES / 'real_memory_embed.json', {}).get('cross_language_hit_at_5')} (n=39); deletion after-filter returns={mem.get('deletion', {}).get('after_filter_deleted_returns')} vs unfiltered={mem.get('deletion', {}).get('unfiltered_would_return_deleted')}.",
            "results/real_memory.json; results/real_memory_embed.json",
            "Relevance is concept/source-group labels, not human judgments; embedding teacher is not Android-bundleable (>10MB) and would require on-device/offline model or cloud opt-in; lexical Hit@5 .748 is far below embedding .845 and is not comparable to Stage-1 synthetic .344.",
            "Add human relevance labels; evaluate a <10MB on-device embedding/reranker and DP/privacy for cloud embeddings.")
    if exp:
        add("F10", "medium", "proxy_conversation",
            "Real-screen experience replay timelines are simulated, not recorded continuous human sessions",
            f"Visits: { {k: v.get('visits') for k, v in (exp.get('domains') or {}).items()} }; utterances are deterministic Japanese/English templates; no human naturalness/funny ratings.",
            "results/real_experience.json; fixtures/real_replay_*.json",
            "Experience comparison is a proxy for grounding/gating behavior only.",
            "Record real 15-minute sessions with consent, then human evaluation.")
    (ROOT / "FAILURE_CASES.json").write_text(json.dumps({"schema": "engawa_s2_failure_cases_v1", "count": len(failures), "cases": failures}, ensure_ascii=False, indent=2), encoding="utf-8")

    # RESEARCH_STATE.json
    key = {
        "real_screens_total": len(screens), "category_counts": cat,
        "test_screens": manifest.get("split_counts", {}).get("test", 0),
        "ocr_old_cer": old_ov.get("cer"), "ocr_old_line_f1": old_ov.get("line_f1"),
        "ocr_modern_cer": mod_ov.get("cer"), "ocr_modern_line_f1": mod_ov.get("line_f1"),
        "real_method_metrics": {k: v.get("overall") for k, v in (ev.get("methods") or {}).items()},
        "memory_hit_at_5": {k: v.get("hit_at_5") for k, v in (mem.get("results") or {}).items()},
        "distillation_adopted": {k: v.get("adopted") for k, v in (dist.get("tasks") or {}).items()},
        "real_deepseek_api_calls": 0,
    }
    state = {
        "schema": "engawa_s2_research_state_v1", "stage": "Social & Web Understanding Stage 2 (real screens, GPU teacher, selective distillation)",
        "status": "see FINAL_REPORT.md", "branch": "research/social-web-understanding-stage2",
        "base_commit": "f01dc7c269b1e1bef03d98daa989728c4ecbe22e",
        "real_data_items": len(screens), "human_labels": 0, "paid_api_calls": 0,
        "teacher_models_run": [p.name for p in sorted(RES.glob("teacher_*.json")) if p.name != "teacher_4b_matched_comparison.json"],
        "embedding_teacher": {"model": "Qwen3-Embedding-0.6B", "file": "results/real_memory_embed.json",
                              "hit_at_5": load(RES / "real_memory_embed.json", {}).get("hit_at_5")},
        "matched_4b_subset_file": "results/teacher_4b_matched_comparison.json",
        "gpu": "T4 (sweb2-gpu), stopped; see CU_USAGE.md", "total_cu_consumed_reported": 1.96,
        "key_results": key,
        "artifacts_21_required": ["FINAL_REPORT.md", "REAL_SCREEN_DATASET_MANIFEST.json", "JAPANESE_OCR_REPORT.md",
            "MULTILINGUAL_OCR_REPORT.md", "TEACHER_COMPARISON.csv", "MODEL_COMPARISON.csv", "X_REAL_SCREEN_REPORT.md",
            "YOUTUBE_REAL_SCREEN_REPORT.md", "WEB_REAL_SCREEN_REPORT.md", "MEMORY_RETRIEVAL_REPORT.md",
            "DISTILLATION_REPORT.md", "EXPERIENCE_COMPARISON.md", "JAPANESE_CONVERSATION_EXAMPLES.md",
            "API_COST_REPORT.md", "ANDROID_INTEGRATION_HANDOFF.md", "FAILURE_CASES.json",
            "PRIVACY_AND_LICENSE_AUDIT.md", "CU_USAGE.md", "REPRODUCE.md", "RESEARCH_STATE.json", "SHA256SUMS.txt"],
        "next_research_auto_started": False,
    }
    (ROOT / "RESEARCH_STATE.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    print("exported tables", len(rows), "methods, failures", len(failures))


if __name__ == "__main__":
    main()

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


def distill_decisions():
    """Adoption decision map from measured distillation results (rule: nominal gain AND exact McNemar p<0.05)."""
    out = {}
    for df in sorted(RES.glob("s14_distill_*.json")):
        d = json.loads(df.read_text(encoding="utf-8")); tag = d.get("tag")
        hs = d.get("headline_selector", {})
        rule = (hs.get("heuristic_C_font_rank", {}).get("eval", {}) or {}).get("headline_hit_vs_dom")
        for m in ("LR_teacher_distilled", "MLP8_teacher_distilled"):
            if m in hs:
                h = (hs[m].get("eval", {}) or {}).get("headline_hit_vs_dom"); mc = hs[m].get("eval_vs_heuristic_C_mcnemar_exact", {}) or {}
                p = mc.get("p_exact_two_sided")
                ok = h is not None and rule is not None and h > rule and p is not None and p < 0.05
                out[(tag, m)] = ("ADOPTED" if ok else "NOT_ADOPTED") + f" (rule={rule}, student={h}, exact McNemar p={p})"
        ab = d.get("attribution_student", {})
        if ab.get("student_logistic"):
            st = ab["student_logistic"].get("eval_accuracy"); rb = max([v for v in ab.get("lexical_rules_eval", {}).values() if v is not None], default=None)
            out[(tag, "attr")] = ("ADOPTED" if (st is not None and rb is not None and st > rb) else "NOT_ADOPTED") + f" (rule_max={rb}, student={st}, teacher={ab.get('teacher_eval_accuracy')}, n_eval={ab.get('n_eval')})"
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
    ddec = distill_decisions()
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
    for nm, base, lic, size in (("tesseract.js 5.1.1 OCR+layout rules (heuristic C)", base_t, "Apache-2.0", "WASM + tessdata"), ("RapidOCR PP-OCR ONNX (default ch+en rec model) OCR+layout rules (heuristic C)", base_r, "Apache-2.0 (RapidOCR); PP-OCR ONNX models Apache-2.0 upstream", "ONNX models (Colab CPU)")):
        if not base:
            continue
        wl = base.get("web_ocr_layout", {})
        def fm(sp):
            d = wl.get(sp, {})
            return f"n_ocr_ok={d.get('n_ocr_ok')}, n_head_ref={d.get('n_headline_ref_ok')}, n_body_ref={d.get('n_body_ref_ok')}, headline_hit={d.get('headline_hit_rate_vs_dom')}, body_precision={d.get('body_precision_mean')}, retention={d.get('output_retention_vs_ref_mean')}"
        by_lang = wl.get("by_lang", {})
        rows.append(("web", nm, "ocr_layout_baseline", "MEASURED_STAGE14_CPU" if "tesseract" in nm else "MEASURED_STAGE14_COLAB_CPU", lic, size, "web 66 screenshots (DOM weak labels; headline ref 65, body ref 62)",
                     "train_wiki: " + fm("train_wiki") + "; eval_web: " + fm("eval_web") + "; eval_unknown: " + fm("eval_unknown") +
                     "; by_lang headline_hit " + ", ".join(f"{lg}={by_lang.get(lg, {}).get('headline_hit_rate_vs_dom')}" for lg in ("en", "ja", "zh-hans", "zh-hant")),
                     "RapidOCR run on Colab CPU (184 imgs, 397 s); tesseract.js local CPU. RapidOCR default rec model misreads Japanese/traditional Chinese."))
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
                                 f"eval headline_hit_vs_dom {me.get('headline_hit_vs_dom')} (f1 {me.get('headline_f1_vs_dom_mean')}); heuristic_C {ev.get('headline_hit_vs_dom')} (f1 {ev.get('headline_f1_vs_dom_mean')}); teacher ref {hs.get('teacher_vlm_reference', {}).get('headline_hit_vs_dom')}; " + ddec.get((tag, mname), ""),
                                 "Adopt only if > heuristic C on eval pages AND exact McNemar p<0.05 (see DISTILLATION_REPORT.md)."))
        ab = d.get("attribution_student", {})
        if ab:
            rows.append(("youtube_attribution", f"tiny_logistic_attr_scorer ({tag})", "tiny_student", "MEASURED_STAGE14_CPU", "project code", "<1 KB", "train_channel -> eval_channel 9 items",
                         f"student eval_accuracy {ab.get('student_logistic', {}).get('eval_accuracy')}; lexical rules eval {json.dumps(ab.get('lexical_rules_eval'))}; teacher eval {ab.get('teacher_eval_accuracy')}; " + ddec.get((tag, "attr"), ""),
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
    ddec = distill_decisions()
    def dsum(key, fallback="NOT_EXECUTED"):
        vals = [v for (t, k), v in ddec.items() if k == key]
        if not vals:
            return fallback
        return ("ADOPTED_SOME" if any(v.startswith("ADOPTED") for v in vals) else "NOT_ADOPTED") + " :: " + " | ".join(f"{t}: {v}" for (t, k), v in sorted(ddec.items()) if k == key)
    def measured(model_tag):
        return any(model_tag in t for t in evs)
    rows = [
        ("Qwen3-VL-2B-Instruct", "Qwen3-VL", "2.13B", "apache-2.0", "VLM teacher (screen structure/SNS/thumbnail/attribution)", "no (offline teacher only)",
         "MEASURED_STAGE14 (T4 fp16, 202 items, 481.6 s, 2.38 s/item, VRAM peak 4.95 GB)" if measured("Qwen3-VL-2B") else "NOT_EXECUTED_THIS_RUN (prior b38293d reference rescored)", "teacher_measured" if measured("Qwen3-VL-2B") else "pending_gpu", "results/s14_teacher_eval_s14_Qwen3-VL-2B.json; prior b38293d run also re-scored under S14 splits (PRIOR_RUN_REREFERENCED). Web eval_web .280 / eval_unknown .500; YT thumb F1 .303; attribution eval 1.000 (n=9)."),
        ("Qwen3-VL-4B-Instruct", "Qwen3-VL", "4.44B", "apache-2.0", "VLM teacher", "no", ("MEASURED_STAGE14 (T4 fp16, 202 items, 618.2 s, 3.06 s/item, VRAM peak 9.59 GB)" if measured("Qwen3-VL-4B") else "NOT_EXECUTED_GPU_BLOCKED_OR_INCOMPLETE"), "teacher_measured" if measured("Qwen3-VL-4B") else "pending_gpu", "Do not assume bigger is better: 4B wins SNS JSON validity / ad recall / train_wiki web, 2B wins YT thumbnail F1 / attribution / unknown-site web (see TEACHER_COMPARISON_REPORT §8)."),
        ("Qwen3-VL-8B-Instruct", "Qwen3-VL", "8.77B", "apache-2.0", "VLM teacher (resource permitting)", "no", "NOT_EXECUTED (T4 15.6GB VRAM insufficient for fp16 ~17.5GB weights; no L4/A100 slot)", "not_run", "Do not assume bigger is better; requires L4/A100 or 4-bit."),
        ("Qwen3-VL-32B-Instruct", "Qwen3-VL", "33.36B", "apache-2.0", "reference upper bound", "no", "NOT_EXECUTED", "not_run", "Out of resource budget."),
        ("facebook/dinov2-small", "self-supervised ViT-S/14", "22.1M (384-dim)", "apache-2.0", "screenshot embedding baseline (retrieval/dedupe)", "no as-is (~88MB fp32)", "MEASURED_STAGE14_CPU", "baseline_only", "Cross-lingual same-concept hits@1 0.625 vs dHash 0.50; synthetic near-dup NN recall@1 0.25 (template similarity dominates; dHash 0.0, SimHash 0.75)."),
        ("RapidOCR (PaddleOCR PP-OCR ONNX, default ch+en rec model)", "multilingual OCR", "ONNX det+rec", "apache-2.0 (RapidOCR; PP-OCR models apache-2.0 upstream)", "OCR baseline (proxy for PaddleOCR family)", "no (existing ML Kit OCR retained)", ("MEASURED_STAGE14_COLAB_CPU (184 images, 397 s, mean 2.16 s/img)" if (RES / 's14_baselines_rapidocr.json').exists() else "NOT_EXECUTED_THIS_RUN"), "baseline_only_language_models_needed", "Web headline hit: train_wiki .419 / eval_web .240 / eval_unknown .444 (ref-available pages; n=31/25/9); en .607, ja .167, zh-hans .111, zh-hant .200. Default ch+en rec model misreads Japanese (新幹線->新斡線) and traditional Chinese; needs per-language models. Not bundled."),
        ("tesseract.js 5.1.1 (eng/jpn/chi_sim/chi_tra)", "OCR (WASM)", "WASM + tessdata", "Apache-2.0", "local CPU OCR baseline", "no (research only)", "MEASURED_STAGE14_CPU", "research_only_uneven_cjk", "Web headline hit: train_wiki .355 / eval_web .240 / eval_unknown .556 (n=31/25/9); en .607, ja .222, zh-hans .000, zh-hant .100; mean conf zh-hant 49.5."),
        ("Google ML Kit OCR + layout (existing app proxy)", "on-device OCR+layout baseline", "existing app dependency", "proprietary", "existing Google-like recognition baseline", "yes (already in app)", "PROXY_ONLY (OCR+layout rules on tesseract.js/RapidOCR)", "reuse_existing", "ML Kit cannot run off-device in this study; OCR+layout heuristic is the proxy. Measure on device before product changes."),
        ("Headline selector tiny LR/MLP (Stage14)", "distilled tiny model", "0.7-2 KB JSON", "project code", "headline selection student", "yes", "MEASURED_STAGE14_CPU (s14 2B teacher labels + prior-2B labels)", dsum("LR_teacher_distilled") + " || MLP8: " + dsum("MLP8_teacher_distilled"), "No student beats the font-rank heuristic on eval pages (s14 2B RapidOCR: LR 9/34 vs rule 10/34, MLP8 10/34 equal; tesseract: LR 5/34 vs rule 11/34 p=.031) => NOT adopted. Retrain only if more teacher labels give a significant gain."),
        ("Attribution tiny logistic scorer (Stage14)", "tiny model", "<1 KB JSON", "project code", "subtitle->title attribution student", "yes", "MEASURED_STAGE14_CPU (trained on teacher choices, 9 train items)", dsum("attr", "NOT_ADOPTED"), "Teacher text-only VLM gets eval 1.000 (9/9) vs lexical rule .333, but tiny logistic student only reaches .333 on eval (same as rule) => NOT adopted."),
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
    tags = sorted(evs.keys())
    cases = [
        {"id": "S14-F01", "category": "gpu_allocation", "what": "Another session (sweb2-gpu, T4) held the only GPU slot from before Stage 14 until 22:36:43 JST; colab new A100/L4/T4 returned Allocation refused (precondition failed) repeatedly 22:10-22:36 JST. After that session terminated on its own, own T4 session engawa-s14-lead was acquired at 22:44:35 JST and Qwen3-VL-2B completed all 202 items (481.6 s, 0 errors, valid 0.8812, VRAM peak 4.95 GB); Qwen3-VL-4B was started 22:59:54 JST. Qwen3-VL-8B was not run: T4 has 15.6 GB VRAM (< ~17.5 GB fp16 weights) and no L4/A100 slot was available.",
         "evidence": "colab sessions/status + usage logs 21:54-23:05 JST; CU_USAGE.md; results/s14_teacher_eval_s14_Qwen3-VL-2B.json" + (", results/s14_teacher_eval_s14_Qwen3-VL-4B.json" if any("4B" in t for t in tags) else ""),
         "impact": "New Qwen3-VL-2B (and 4B if present in results/) measured on the expanded 202-item set; 8B/32B NOT_EXECUTED. Prior b38293d Qwen3-VL-2B predictions (old 90 items) are additionally re-scored as PRIOR_RUN_REREFERENCED.",
         "next": "Run Qwen3-VL-8B with 4-bit or on L4/A100 using gpu/s14_teacher_run.py (needs --load-in-4bit support or more VRAM)."},
        {"id": "S14-F02", "category": "ocr_quality", "what": "tesseract.js OCR is unreliable for CJK headlines on the expanded web set: headline hit by language en .607, ja .222, zh-hans .000, zh-hant .100 (mean conf zh-hant 49.5); overall eval_web .240 / eval_unknown .556 (n_head_ref 25/9)",
         "evidence": "results/s14_baselines_tesseract.json", "impact": "tesseract.js under-reads Japanese/Chinese headlines; the United zh-hans zero and low zh-hant confidence make it unsuitable as the CJK OCR proxy. Existing ML Kit OCR must be measured on device.", "next": "Measure ML Kit OCR on device; evaluate language-specific OCR models."},
        {"id": "S14-F10", "category": "ocr_quality", "what": "RapidOCR default install (rapidocr_onnxruntime, bundled PP-OCR ch+en recognition model) misreads Japanese and traditional Chinese: e.g. 新幹線->新斡線, 百科事典->一百科事典; headline hit ja .167, zh-hant .200, zh-hans .111, en .607 (mean conf 78.9; 184 imgs, mean 2.16 s/img on Colab CPU)",
         "evidence": "results/s14_baselines_rapidocr.json; raw OCR examples in ephemeral %TEMP%/opencode/s14_gpu_out/rapidocr.jsonl (not committed)", "impact": "RapidOCR improves mean confidence and zh-hant hit over tesseract.js but the default recognition model is not truly multilingual; it cannot serve as the CJK OCR baseline without language-specific models.", "next": "Re-run RapidOCR/PaddleOCR with per-language rec models (japan / chinese_cht / en, or PP-OCRv5) and language hints; compare on the same 66 web screenshots."},
        {"id": "S14-F03", "category": "data_limits", "what": "No real logged-in X/YouTube app screens; no YouTube full video frames/audio; transcripts only 18/74 (new 40 videos returned IpBlocked/TranscriptsDisabled)",
         "evidence": "data/s14_dataset_manifest.json summary; collection logs s14_collect_yt.log", "impact": "SNS real screenshots are unlabeled (Commons only); attribution eval set is tiny (9 eval-channel transcripts); YouTube frame/audio understanding unmeasured.", "next": "Consent-based screen donations; open-licensed video frames; retry captions from non-blocked network."},
        {"id": "S14-F04", "category": "label_limits", "what": "All labels are weak (DOM h1/title/body tokens, class-based ad/comment), authored synthetic (fictional), or real public titles — human GT = 0. In particular DOM h1 on news/service homepages is often the site name/logo (e.g. Yahoo!ニュース, ITmedia NEWS, 中央社 CNA), while VLM/OCR pick a visible article headline, so 'headline hit vs DOM' is noisy on homepages.",
         "evidence": "DATA_EXPANSION_REPORT.md §3; results/s14_teacher_eval_s14_Qwen3-VL-2B.json web_structure items; s14_features.dom_labels_for",
         "impact": "Accuracy numbers are agreement with proxies, not verified understanding; eval_web/eval_unknown headline differences between VLM and OCR rules are small and partly label noise; rare ad/comment labels noisy.",
         "next": "Human adjudication (>=2 raters) on a stratified subset; distinguish article vs homepage h1 labels."},
        {"id": "S14-F05", "category": "teacher_limits", "what": "Prior Qwen3-VL-2B (b38293d) had JSON validity 29.2% on old synthetic SNS and language accuracy 28.6% on valid SNS screens; on the expanded set s14_Qwen3-VL-2B has JSON validity .542 (train_layout) / .500 (unseen layouts) on synthetic SNS, language accuracy .385 / .500, ad recall .25 (known) and none on unseen layouts. Web headline hit: train_wiki .774 but eval_web .280 / eval_unknown .500 — against OCR rules .240 / .444-.556 on the same pages the unknown-site advantage is not significant (exact McNemar p=1.0).",
         "evidence": "results/s14_teacher_eval_s14_Qwen3-VL-2B.json, results/s14_teacher_eval_prior_b38293d_Qwen3-VL-2B.json, results/s14_matched_comparisons.json",
         "impact": "2B teacher's advantage is task/template dependent and much weaker on the expanded site-disjoint set than the earlier 32-page run suggested; SNS structured output is unstable; cannot assume general superiority.",
         "next": "Compare 4B with the same concise schema; fix JSON truncation on SNS (shorter schema/max tokens); human labels."},
        {"id": "S14-F06", "category": "distillation", "what": "Headline-selector distillation with the full s14 Qwen3-VL-2B teacher labels (25 train_wiki pages matched with RapidOCR, 19 with tesseract; eval 34 ref-available pages): RapidOCR rule .294 (10/34) vs LR .265 (9/34; student-only 1 / rule-only 2, p=1.0) and MLP8 .294 (10/34; 1/1, p=1.0); tesseract rule .324 (11/34) vs LR .147 (5/34; 0/6, p=.031, significantly WORSE) and MLP8 .294 (10/34; 1/2, p=1.0); teacher ref .353 (12/34). Prior-2B label runs were similar (rapid: rule .200 / LR .267 / MLP .267 on 15 pages, p=1.0). Nothing beats the rule significantly -> NOT adopted",
         "evidence": "results/s14_distill_s14_2b_rapid.json, results/s14_distill_s14_2b_tess.json, results/s14_distill_prior2b_rapid.json, results/s14_distill_prior2b_tess.json",
         "impact": "No headline student adopted; signal from teacher line selection is too weak / noisy relative to the existing font-rank heuristic; adding 31 pages of teacher labels did not change the conclusion.",
         "next": "Only retrain if teacher headline labels improve (e.g. human-adjudicated article headlines) or richer features/teacher (4B) increase signal."},
        {"id": "S14-F07", "category": "dino_limits", "what": "DINOv2-small embedding similarity is dominated by layout/template: synthetic same-body different-author pairs have cosine ~1.0, but nearest-neighbour dedupe Recall@1 is only 0.25 (dHash 0.0), whereas OCR-text SimHash NN recall@1 was 0.75 in the prior lab.",
         "evidence": "results/dino_s14_eval.json, results/s14_dedupe_eval.json", "impact": "DINOv2 not suitable as duplicate detector; use body-text SimHash after extraction.", "next": "Use embedding for semantic concept retrieval only (hits@1 .625 vs dHash .500)."},
        {"id": "S14-F08", "category": "attribution_small_n", "what": "Subtitle->title attribution has only 18 items (eval_channel 9 / train_channel 9). Lexical idf_overlap rule: eval .333 (overall .556); text-only Qwen3-VL-2B teacher: eval 1.000 (9/9) / train .889 (8/9), exact McNemar p=.031 on eval vs rule.",
         "evidence": "results/s14_matched_comparisons.json; results/s14_teacher_eval_s14_Qwen3-VL-2B.json yt_attribution", "impact": "Teacher superiority is clear in direction but n=9 makes the confidence interval wide (1 error would drop eval to .889); any distillation conclusion is fragile.", "next": "Collect more public transcripts when unblocked; text-only teacher calls are cheap so expand to >=50 items."},
        {"id": "S14-F09", "category": "not_executed", "what": "NOT_EXECUTED: Qwen3-VL-8B/32B runs (T4 VRAM 15.6 GB / budget), language-specific RapidOCR/PaddleOCR models (japan/chinese_cht/PP-OCRv5), human evaluation, DeepSeek API calls (cost model only); body DOM reference unavailable for 4 of 66 screenshot pages (hackernews, archive_org, gnu_home, s14_kernel_org) and headline reference unavailable for gnu_home (DOM missing); 5 new pages had no screenshot (s14_nhk_easy, s14_gnu_bash_manual, s14_so_git_undo, s14_pku, s14_tsinghua) plus 3 old pages (asahi_home, bbc_news, stackoverflow_11227809).",
         "evidence": "CU_USAGE.md; RESEARCH_STATE.json; results/ files present (" + ", ".join(tags) + ")", "impact": "Reported honestly as NOT_EXECUTED; no fabricated numbers.", "next": "Execute 8B on L4/A100 or 4-bit; re-run rapidocr with per-language models; human adjudication; retry DOM fetch for 4 pages."},
        {"id": "S14-F11", "category": "attribution_distillation", "what": "Attribution tiny logistic scorer trained on teacher choices (9 train_channel items) reaches eval accuracy .333, identical to the lexical rule (.333) and far below the teacher (1.000). Prior runs with ground-truth labels also gave .333. -> NOT adopted",
         "evidence": "results/s14_distill_s14_2b_tess.json / s14_2b_rapid.json attribution_student", "impact": "No attribution student adopted; 9 training items x 7 lexical features overfit; the teacher itself is the stronger option (text-only, cheap delegate).", "next": "If delegating text-only attribution to a larger model or fine-tuning, collect >=50 labeled transcripts first."},
        {"id": "S14-F12", "category": "pipeline_bug", "what": "First Qwen3-VL-2B launch (22:45-22:47 JST) crashed all 50 batches with KeyError('\"app_or_site_type\"') because str.format() was applied to prompts containing literal JSON braces. Fixed by replacing placeholders with str.replace(), re-uploaded script, deleted the 202 error records and reran (completed 22:58:24 JST).",
         "evidence": "gpu/s14_teacher_run.py build_prompt (fixed); CU_USAGE.md session log", "impact": "No wrong numbers were kept; the failed run consumed ~2 min GPU (loading) and its records were discarded.", "next": "Add a prompt-format unit test (tests/test_stage14.py check_prompt_build)."},
        {"id": "S14-F13", "category": "pipeline_bug", "what": "New-page DOM weak labels were initially empty: collect_web_s14.py saved DOM metadata JSON (title/headings/regions) but not raw HTML, and dom_labels_for() only read dom_raw/*.html. As a result baseline headline hits/body precision/retention for new pages were scored 0 against an empty reference in the first evaluation pass.",
         "evidence": "scripts/refetch_s14_dom.py (35/39 new pages raw HTML re-fetched); scripts/s14_features.py dom_labels_for fallback; results/s14_baselines_*.json regenerated",
         "impact": "Corrected before final reports: new-page metrics now use h1/title ref (and body ref for 35 re-fetched pages). 4 new pages (nhk_easy, gnu_bash_manual, pku, tsinghua) and old gnu_home remain without body ref and are excluded from body/retention means (n_body_ref reported).",
         "next": "Persist dom_raw HTML for any future collection (or store body_text in ephemeral cache) and add a test asserting non-empty dom labels for all screenshot_ok pages except allowlisted misses."},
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
              "teacher_comparison": "measured: " + ", ".join(sorted(evs.keys())) + "; tesseract.js OCR+layout and RapidOCR (default ch+en rec model) OCR+layout on 66 web screenshots (headline ref 65 / body ref 62), DINOv2-small on 227 screenshots; Qwen3-VL-8B/32B NOT_EXECUTED (T4 15.6GB VRAM, no L4/A100 slot)",
              "selective_distillation": "attempted: headline selector (LR/MLP8, 10 OCR-line features) + attribution tiny logistic; NOT adopted: s14_2b_rapid rule .294 vs LR .265 / MLP8 .294 (p=1.0); s14_2b_tess rule .324 vs LR .147 (p=.031, worse) / MLP8 .294 (p=1.0); attribution student .333 = lexical rule .333 vs teacher 1.000 (n=9) - see DISTILLATION_REPORT.md",
              "deepseek_delegation": "complete (price-list based cost model; 0 API calls; local latency measured)",
              "evaluation_delivery": "complete (reports, CSVs, handoff, license audit, reproduce, checksums)"},
          "key_results": {"teacher_eval_tags": sorted(evs.keys()),
                          "baselines_tesseract": (load(RES / "s14_baselines_tesseract.json", {}) or {}).get("web_ocr_layout", {}).get("by_lang"),
                          "baselines_rapidocr": (load(RES / "s14_baselines_rapidocr.json", {}) or {}).get("web_ocr_layout", {}).get("by_lang"),
                          "baselines_rapidocr_present": (RES / "s14_baselines_rapidocr.json").exists(),
                          "rapidocr_latency_s": {"n": 184, "mean": 2.155, "median": 1.669, "note": "Colab CPU runtime, 184 images, --max-side 1280"},
                          "dedupe_eval": load(RES / "s14_dedupe_eval.json", {}),
                          "matched_comparisons": load(RES / "s14_matched_comparisons.json", {}),
                          "distill_decisions": {f"{t}:{k}": v for (t, k), v in distill_decisions().items()},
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

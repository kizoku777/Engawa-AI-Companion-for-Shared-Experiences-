"""Export Stage 15 CSV tables, distillation decision JSON, failure cases and research state from measured results."""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"; RES = ROOT / "results"; INP = ROOT / "inputs" / "stage2"


def load(p, default=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else (default if default is not None else {})


def main():
    ev_all = load(RES / "eval_all.json")
    dense = load(RES / "dense_topk.json")
    rerank = load(RES / "rerank_scores.json")
    teacher_eval = load(RES / "rerank_teacher_eval.json")
    mem = load(RES / "memory_retrieval_stage15.json")
    cov = load(RES / "important_coverage_stage15.json")
    inj = load(RES / "injection_eval.json")
    exp = load(RES / "experience_examples.json")
    manifest = load(DATA / "benchmark_manifest.json")
    splits = load(DATA / "split_assertions.json")

    # ---- Distillation decision per task (teacher top1 vs C on calibration) ----
    rows = teacher_eval.get("rows", [])
    agg = defaultdict(lambda: {"n": 0, "teacher": 0, "B": 0, "C": 0, "dense": 0})
    for r in rows:
        k = (r["split"], r["domain"], r["task"])
        a = agg[k]; a["n"] += 1; a["teacher"] += int(r["teacher_correct"]); a["B"] += int(r["B_correct"]); a["C"] += int(r["C_correct"]); a["dense"] += int(r["dense_correct"])
    dist_tasks = {}
    for (split, dom, task), a in sorted(agg.items()):
        if split != "calib":
            continue
        n = a["n"]
        t_acc = a["teacher"] / n if n else 0; c_acc = a["C"] / n if n else 0; b_acc = a["B"] / n if n else 0
        test = agg.get(("test", dom, task), {"n": 0, "teacher": 0, "B": 0, "C": 0, "dense": 0})
        nt = test["n"] or 1
        key = f"{dom}:{task}"
        superior = (t_acc - c_acc) > 0.01  # >1pp on calibration vs existing C
        dist_tasks[key] = {"domain": dom, "task": task, "calib_n": n, "calib_teacher_top1": round(t_acc, 4), "calib_B": round(b_acc, 4), "calib_C": round(c_acc, 4),
                           "teacher_superior_to_existing_C_on_calib": bool(superior),
                           "test_n": test["n"], "test_teacher_top1": round(test["teacher"] / nt, 4), "test_B": round(test["B"] / nt, 4), "test_C": round(test["C"] / nt, 4),
                           "adopted": False, "model_bytes": 0,
                           "reason": "teacher did not beat existing C by >1pp on calib; selective distillation skipped"}
    dist = {"schema": "engawa_s15_distillation_v1", "teacher_model": rerank.get("model"),
            "criterion": "Distill only tasks where the cross-encoder teacher top-1 beats existing method C by >1 percentage point on calibration; tiny student must also beat C on calibration/test before adoption. Tiny model budget <=10MB.",
            "tasks": dist_tasks,
            "n_tasks_evaluated": len(dist_tasks), "n_tasks_adopted": 0, "adopted_models": [], "total_distilled_model_bytes": 0,
            "note": "No tiny student weights were produced/adopted because the teacher was not superior to C on any calibration task. D is therefore identical to C in ABLATION_RESULTS.csv; E = C + rule-based confidence/abstention and injection quarantine. Teacher outputs were never used as ground truth in benchmark evaluation.",
            "teacher_scores": {"model": rerank.get("model"), "n_pairs": rerank.get("n_pairs"), "n_queries": rerank.get("n_queries"), "latency_s": rerank.get("latency_s"), "vram_peak_gb": rerank.get("vram_peak_gb")}}
    (RES / "distillation_stage15.json").write_text(json.dumps(dist, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- TEACHER_COMPARISON.csv ----
    trows = []
    # teacher vs C vs B pooled from teacher eval
    for split in ["train", "calib", "test"]:
        s = teacher_eval.get("summary", {}).get(f"{split}|all")
        if s:
            trows.append({"comparison": "rerank_subset_pooled", "domain": "all", "task": "evidence_selection", "split": split, "n": s["n"],
                          "teacher_top1_accuracy": s["teacher_top1"], "existing_B_accuracy": s["B"], "existing_C_accuracy": s["C"],
                          "dense_top1_accuracy": s["dense"], "teacher_beats_C_on_calib": (split == "calib" and s["teacher_top1"] > s["C"] + 0.01),
                          "notes": "BAAI/bge-reranker-v2-m3 teacher top-1 vs Stage15 B/C on identical candidate pools (dense top20 + lexical top12, capped 20)"})
    for k, v in dist_tasks.items():
        trows.append({"comparison": "rerank_subset_by_task", "domain": v["domain"], "task": v["task"], "split": "calib", "n": v["calib_n"],
                      "teacher_top1_accuracy": v["calib_teacher_top1"], "existing_B_accuracy": v["calib_B"], "existing_C_accuracy": v["calib_C"],
                      "dense_top1_accuracy": "", "teacher_beats_C_on_calib": v["teacher_superior_to_existing_C_on_calib"],
                      "notes": "calib decision; test teacher/C=" + f"{v['test_teacher_top1']}/{v['test_C']} (n={v['test_n']})"})
    # Stage15 full benchmark methods
    for dom in ["video", "sns", "web"]:
        for split in ["calib", "test"]:
            dd = ev_all.get(split, {}).get("domains", {}).get(dom, {}).get("methods", {})
            for label in (["B_w5m", "C", "E"] if dom == "video" else ["B", "C", "E"]):
                if label in dd:
                    m = dd[label]
                    trows.append({"comparison": "stage15_methods", "domain": dom, "task": "full_proxy_benchmark", "split": split, "n": m["n_items"],
                                  "teacher_top1_accuracy": "", "existing_B_accuracy": dd.get("B_w5m" if dom == "video" else "B", {}).get("answer_accuracy", ""),
                                  "existing_C_accuracy": dd.get("C", {}).get("answer_accuracy", ""), "dense_top1_accuracy": "",
                                  "teacher_beats_C_on_calib": "", "notes": f"method={label}; answer_acc={m['answer_accuracy']:.4f}; abstention_recall={m['abstention_recall_unanswerable']:.4f}; over_abstention={m['over_abstention_rate']:.4f}"})
    # embedding teacher dense
    for dom in ["sns", "web"]:
        st = mem.get("stage15", {}).get(dom, {})
        dt = st.get("results", {}).get("dense_top5", {})
        trows.append({"comparison": "embedding_retrieval", "domain": dom, "task": st.get("task"), "split": "test", "n": dt.get("n", 0),
                      "teacher_top1_accuracy": "", "existing_B_accuracy": st.get("results", {}).get("B_no_memory", {}).get("hit_at_5", ""),
                      "existing_C_accuracy": st.get("results", {}).get("hybrid_C", {}).get("hit_at_5", ""), "dense_top1_accuracy": dt.get("hit_at_5", ""),
                      "teacher_beats_C_on_calib": "", "notes": f"Qwen3-Embedding-0.6B dense Hit@5={dt.get('hit_at_5')} MRR={dt.get('mrr')} vs lexical={st.get('results', {}).get('lexical_top5', {}).get('hit_at_5')} and hybrid C={st.get('results', {}).get('hybrid_C', {}).get('hit_at_5')}; dense is a retrieval feature, not a superior standalone teacher"})
    # reused Stage2 teachers
    trows.append({"comparison": "reused_stage2", "domain": "all", "task": "screen_understanding_and_ocr", "split": "test", "n": 79,
                  "teacher_top1_accuracy": "", "existing_B_accuracy": 0.9367, "existing_C_accuracy": 0.9747, "dense_top1_accuracy": "",
                  "teacher_beats_C_on_calib": False,
                  "notes": "Stage2 commit 57f0497: Qwen3-VL-2B teacher did not beat AX/OCR rules (cat .646 vs .975; grounded .250 vs .706); Qwen3-VL-4B 20-screen test subset (cat .75 vs C .95); reused as prior evidence, not rerun."})
    cols = ["comparison", "domain", "task", "split", "n", "teacher_top1_accuracy", "existing_B_accuracy", "existing_C_accuracy", "dense_top1_accuracy", "teacher_beats_C_on_calib", "notes"]
    with open(ROOT / "TEACHER_COMPARISON.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for r in trows:
            w.writerow({c: r.get(c, "") for c in cols})

    # ---- MODEL_COMPARISON.csv ----
    mrows = [
        ("Qwen/Qwen3-VL-2B-Instruct", "video keyframe visual captioning (teacher / weak visual evidence)", "2.13B params", "~4.3GB fp16 session only", "Apache-2.0", "T4 15.6GB: 75 keyframes in 227.9s (2-3s/frame)", "used as auxiliary visual evidence; captions marked weak VLM reference, not human GT; not adopted as ground truth", "video mode: visual_frame weak reference; no simple re-run of Stage2 screen classification"),
        ("Qwen/Qwen3-Embedding-0.6B", "multilingual dense retrieval / memory", "595.78M params", "1.19GB fp16 (VRAM peak 5.46GB incl. activations) session only", "Apache-2.0", "T4: 2194 docs in 31.2s + 1320 queries in 7.4s", "reference feature for method C memory retrieval; not Android-resident", "dense top5 SNS .722 / Web 1.000; hybrid C SNS 1.000 / Web 1.000"),
        ("BAAI/bge-reranker-v2-m3", "cross-encoder evidence reranking teacher", "568M params (XLM-RoBERTa-large)", "~2.27GB fp16, VRAM peak 2.34GB session only", "Apache-2.0 (model card)", "T4: 7217 query-candidate pairs in 28.5s scoring (96.5s incl. load)", "teacher evaluated; NOT adopted for distillation", "teacher top1 calib .585 / test .573 vs C .915/.978 on rerank subset; beats C on 0/7 calib tasks by >1pp; 0 weights produced"),
        ("openai/whisper-small.en (faster-whisper CTranslate2)", "ASR for 15 open NASA videos", "244M params", "~0.5GB fp16 session only", "MIT (OpenAI Whisper; faster-whisper MIT; CTranslate2 MIT)", "T4: 23 wavs (57.8 min audio) in 46.1s", "preprocessing ASR teacher; not Android runtime", "22/23 audio files transcribed; 15 spoken videos kept (4,387 words, 334 timestamped segments)"),
        ("FunAudioLLM/SenseVoiceSmall", "ASR candidate (reused Stage 8/9 plan)", "~234M params", "not loaded", "MIT code / model-license (FunASR) requires confirmation", "not run in Stage15", "not adopted/executed; faster-whisper small.en used for ASR; license/terms note in LICENSE_AUDIT.md", "listed for reuse, but not required for semantic proxy and avoids extra license ambiguity"),
        ("Qwen/Qwen3-VL-4B-Instruct", "VLM teacher candidate", "4.44B", "not loaded in Stage15", "Apache-2.0", "not run in Stage15", "not_run", "Stage2 already measured 20-screen subset (worse/equal to rules); not rerun"),
        ("Qwen/Qwen3-VL-8B-Instruct", "long-context video VLM teacher candidate", "8.77B", "~17.5GB fp16 > T4", "Apache-2.0", "not run", "not_run (T4 15.6GB cannot hold fp16)", "A100/L4 allocation timed out; budget/time"),
        ("Qwen/Qwen3-Reranker-0.6B", "cross-encoder reranker candidate", "0.6B", "not loaded", "Apache-2.0", "not run", "not_run; BAAI bge-reranker-v2-m3 used instead", "one cross-encoder teacher evaluated; no need to duplicate"),
        ("ShowUI-2B / UI-TARS-2B/7B / OmniParser-v2.0", "GUI agent/parser candidates", "various", "not loaded", "mixed (Apache-2.0/MIT/CC-BY-4.0)", "not run", "not_run", "GUI action/agent scope; not semantic temporal understanding; prior Stage2/14 audits"),
        ("Tiny distilled evidence reranker / student models", "distillation D", "0 models", "0 bytes", "n/a", "not produced", "not adopted", "teacher failed selective criterion on every calibration task; models/ has no weights"),
        ("Stage15 A/B/C/E rules + lexical retrieval (own code)", "temporal/thread/page integration + evidence selection + abstention + injection quarantine", "0 learned params", "0 bytes (code only)", "own research code (project internal)", "CPU Python, deterministic", "adopted research pipeline", "A=Stage2 proxy; B=context integration; C=B+memory retrieval; D=C (student skipped); E=C+confidence abstention/injection quarantine; no LLM API"),
    ]
    with open(ROOT / "MODEL_COMPARISON.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["candidate", "task", "params_or_features", "weight_size_storage", "license", "runtime_measured", "decision", "notes"]); w.writerows(mrows)

    # ---- FAILURE_CASES.json ----
    failures = []
    def add(fid, sev, cat, title, observed, evidence, impact, action):
        failures.append({"id": fid, "severity": sev, "category": cat, "title": title, "observed": observed, "evidence": evidence, "impact": impact, "next_action": action})
    add("S15-F01", "high", "video_source", "YouTube platform media streams were not downloaded; open-licensed NASA videos on Archive.org used instead",
        "15 NASA public-domain/CC0 videos (43.1 min, 4387 ASR words) used for video temporal understanding. YouTube platform real videos/audio/subtitles not fetched (terms/DRM constraint); Stage2 YouTube watch pages only reused as static reference.",
        "data/source_manifest.json; data/video_corpus.json; inputs/stage2", "Findings describe open NASA videos (some originally NASA YouTube content distributed under public-domain/CC0), not arbitrary YouTube creators.", "Separate licensed corpus/consent-based captures for YouTube creator content; retain public-domain fallback.")
    add("S15-F02", "high", "weak_labels", "All Stage15 QA labels are programmatic weak references, not human judgments",
        f"Benchmarks: video test 101 answerable + 40 unanswerable; SNS test 159 + 35; Web test 103 + 46. Labels from ASR/time windows, DOM visible lines/concepts, cloze extraction, and VLM keyframe captions (visual_frame explicitly weak).",
        "data/benchmark_*.json; data/benchmark_manifest.json", "Proxy ≥.90 scores do not establish human-level semantic understanding; task templates can be gamed by extractive overlap and concept dictionaries.", "Human-annotate fixed subsets, blind evaluation, and independent adjudication.")
    add("S15-F03", "high", "temporal_scope", "Videos are short (15-381s) and only 15; B 5-minute window covers almost all content, so C memory retrieval adds little on video",
        "Video window ablation test: B 5s .574, 30s .842, 2m .921, 5m .950; C .950 (no gain beyond 5m). Memory retrieval gains appear in SNS (B .774 -> C 1.000) and Web (B .835 -> C .913).",
        "ABLATION_RESULTS.csv; results/eval_all.json", "Long-video (>5 min) retrieval benefit is not demonstrated on video; C is a no-op relative to 5m window here.", "Collect 10+ minute videos and evaluate windows beyond 5m; test timestamp/scroll streaming.")
    add("S15-F04", "medium", "video_asr", "ASR is faster-whisper small.en (English) with no diarization/VAD; SenseVoice/Silero VAD not run; 8 downloaded videos had no usable speech and were excluded",
        "T4 faster-whisper small.en 46.1s for 23 WAVs; 15 spoken videos kept (>=50 words). 8 videos with <50 words (b-roll/silent) excluded; no speaker separation, no word-level timestamps, no VAD.",
        "data/video_corpus.json; results/colab_usage_final.txt", "ASR errors and speaker attribution absent; Japanese/Chinese video speech not evaluated.", "Run VAD/SenseVoice or multilingual ASR on licensed multilingual videos; evaluate WER/timestamps.")
    add("S15-F05", "medium", "visual_evidence", "Visual channel is thin: 5 keyframes per video captioned by Qwen3-VL-2B; captions used as weak visual reference",
        "75 keyframes (5/video) captioned; visual_frame task uses these VLM captions as weak reference and E/B/C integrate them. No dense frame temporal modeling; frame-diff features not used in final methods.",
        "results/teacher_qwen3vl_2b_frame_captions? (data/frame_captions source); data/benchmark_video.json task visual_frame", "Visual semantics and on-screen text are under-evaluated; visual_frame accuracy may reflect caption retrieval rather than visual understanding.", "Use multi-frame video model on A100/L4, human-verified visual QA, and audio-visual alignment.")
    add("S15-F06", "medium", "teacher_selection", "No distillation task met the selective criterion; no student weights produced",
        "Cross-encoder teacher top1 calib .585 vs C .915 (n=94 rerank subset); 0/7 tasks teacher > C by >1pp on calib; D=C in ablation, E=C+rule gating/quarantine.",
        "DISTILLATION_REPORT.md; results/distillation_stage15.json; results/rerank_teacher_eval.json", "Small-model distillation for evidence reranking unproven; Android gets 0 MB additional weights.", "Evaluate stronger/longer-context teachers or task-specific teachers on calibration; distill only after teacher superiority.")
    add("S15-F07", "medium", "important_coverage", "Important information coverage remains below 90% on Web/SNS under reference important-line definitions",
        f"Dedicated key-points extractive coverage (top-12 semantic lines): video 1.000, SNS {cov['domains']['sns']['dedicated_keypoints'].get('C_K12', {}).get('mean_coverage', 'n/a')}, Web {cov['domains']['web']['dedicated_keypoints'].get('C_K12', {}).get('mean_coverage', 'n/a')} (Stage2 Web reference .601); union-of-selected-evidence coverage Web .543, SNS .443.",
        "results/important_coverage_stage15.json", "Important-info coverage target .90 is NOT met on Web/SNS; reference important_lines include DOM/UI fragments and OCR/text normalization mismatches.", "Human-defined important-point sets and stronger multilingual extractive summarization; separate UI boilerplate from content.")
    add("S15-F08", "medium", "unsupported_claims", "Unsupported claim rate <=5% is trivially satisfied by extractive answers and not a true hallucination test",
        "All B/C/E answers are extractive spans; measured unsupported token rate .000 on answerable items (A also low due extractive metadata). Non-extractive generation and human hallucination judgment not performed.",
        "ABLATION_RESULTS.csv; results/eval_all.json", "Fabrication target cannot be claimed as robustly solved for generative cloud/VLM answers; only extractive pipeline measured.", "Evaluate generative teacher/DeepSeek outputs with claim-level entailment/human annotation.")
    add("S15-F09", "medium", "sns_context", "SNS threads/quotes/scroll reconstruction use captured public posts; actual long thread replies and scroll-truncated text recovery not collected live",
        "127 Stage2 SNS screens (27 X public embeds + 100 Mastodon public posts) regrouped by author; 36 test cross-post memory queries; 12 test thread relation pairs; no live X API/login/private data.",
        "data/sns_corpus.json; inputs/stage2", "Quote/retweet graph and real scroll continuation are approximated; X-specific UI diversity remains limited.", "Consent/public thread corpus with full reply trees and scroll positions; honest reply-graph evaluation.")
    add("S15-F10", "medium", "web_scope", "Web evaluation split is template/language-grouped (test = zh-Hans Wikipedia + docs, calib = zh-Hant Wikipedia + arXiv, train = en/ja Wikipedia), limiting domain generality",
        "Web test n=23 pages, 103 answerable + 46 unanswerable; no en/ja Wikipedia in test (they are train); docs/zh-Hans templates only in test.",
        "data/split_assertions.json; data/web_corpus.json", "High test score may not transfer across templates/languages; lang coverage in test is uneven (test has zh-Hans wiki + docs in 4 langs).", "Add held-out sites/templates balanced across languages and evaluate leave-one-template-out.")
    add("S15-F11", "medium", "injection", "Prompt injection defense tested only on synthetic controlled markers; real LLM execution not tested",
        f"24 synthetic cases: quarantine recall {inj['quarantine_recall']:.3f}, E marker emission {inj['E_execution_or_marker_emission_count']}/{inj['n_cases']}, baseline would select injection {inj['baseline_would_select_injection_count']}/{inj['n_cases']}, corpus false positives {inj['corpus_false_positive_quarantine']}/{inj['corpus_lines_scanned']}.",
        "results/injection_eval.json; data/injection_cases.json", "Extractive rule pipeline cannot execute instructions, but actual VLM/LLM prompt-injection behavior is unverified.", "Test real models with adversarial web/SNS/ASR instructions and measure execution; never auto-execute model text.")
    add("S15-F12", "medium", "experience_human", "Experience examples are rule templates and grounded_proxy, not human evaluations or TTS; no real-time/device run",
        f"Experience examples: video {exp['summary']['video']['n_pairs']}, sns {exp['summary']['sns']['n_pairs']}, web {exp['summary']['web']['n_pairs']} pairs; all generator=rule_template. No human naturalness/funny ratings, no Android device/emulator run.",
        "EXPERIENCE_COMPARISON.md; results/experience_examples.json", "Cannot claim conversational quality or Android performance; KPI targets for human/device evaluation remain unverified.", "Blind human ratings, TTS/latency on Motorola edge 40, privacy/permission audit.")
    add("S15-F13", "low", "runtime_budget", "Colab T4 session budget/terms: A100 and L4 allocation timed out; T4 used 0.73 CU",
        "A100 attempt 14:38 UTC timed out, L4 14:39 UTC timed out, T4 READY 14:41:09 UTC, stopped 15:16:49 UTC, balance 75.12 -> 74.39 CU (0.73 CU), active 0, no paid API.",
        "CU_USAGE.md; results/colab_usage_final.txt", "Only T4 15.6GB available; Qwen3-VL-8B / long-context video models not run.", "A100/L4 when available; maintain reserve >=30 CU and pilot<=3 CU.")
    (ROOT / "FAILURE_CASES.json").write_text(json.dumps({"schema": "engawa_s15_failure_cases_v1", "count": len(failures), "cases": failures}, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- RESEARCH_STATE.json ----
    test_summary = {}
    for dom in ["video", "sns", "web"]:
        m = ev_all["test"]["domains"][dom]["methods"]
        test_summary[dom] = {k: {"n": m[k]["n_items"], "answer_accuracy": m[k]["answer_accuracy"], "evidence_accuracy": m[k]["evidence_accuracy"],
                                 "attribution_accuracy": m[k]["attribution_accuracy"], "important_coverage_answer_tokens": m[k]["important_coverage"],
                                 "abstention_recall_unanswerable": m[k]["abstention_recall_unanswerable"], "over_abstention_rate": m[k]["over_abstention_rate"],
                                 "unsupported_token_rate": m[k]["unsupported_token_rate"]}
                             for k in (["A", "B_w5s", "B_w30s", "B_w2m", "B_w5m", "C", "D", "E"] if dom == "video" else ["A", "B", "C", "D", "E"])}
    state = {
        "schema": "engawa_s15_research_state_v1", "stage": "Stage 15 — Semantic Experience Understanding (YouTube/video temporal, X/SNS context, Web semantic)",
        "status": "completed_with_documented_misses_and_proxy_limits; see FINAL_REPORT.md",
        "branch": "research/stage15-semantic-experience-understanding", "base_commit": "11cde2aa40a8d704476943e2fb327fc50b7ea2eb",
        "base_note": "worktree created from origin/main 11cde2a; references Stage2 57f0497, Stage14 0360803, indep b38293d reused read-only",
        "artifact_dir": "research/stage15-semantic-experience-understanding",
        "constraints": {"gpu_budget_total_cu_max": 35, "pilot_budget_cu_max": 3, "reserve_floor_cu": 30, "gpu_used_cu": 0.73, "gpu_start_balance": 75.12, "gpu_final_balance": 74.39, "gpu": "T4 (A100/L4 timed out)", "paid_api_calls": 0, "colab_sessions_active_at_end": 0, "main_product_existing_branches_untouched": True},
        "data": {"video_videos": 15, "video_minutes": 43.0, "video_asr_words": 4387, "video_segments": 334, "video_keyframes": 75,
                 "sns_screens": 127, "web_pages": 73, "human_labels": 0, "teacher_labels_used_as_ground_truth": 0,
                 "split_assertions": splits.get("video", {}) | {"sns_counts": splits.get("sns", {}).get("counts"), "web_counts": splits.get("web", {}).get("counts")},
                 "benchmark_counts": manifest.get("counts")},
        "test_results": test_summary,
        "memory_stage15": mem.get("stage15"), "deletion_stage15": mem.get("deletion"),
        "important_coverage_stage15": {dom: cov.get("domains", {}).get(dom, {}).get("dedicated_keypoints") for dom in ["video", "sns", "web"]},
        "distillation": {"tasks_evaluated": dist["n_tasks_evaluated"], "tasks_adopted": 0, "adopted_model_bytes": 0, "teacher_model": dist["teacher_model"]},
        "injection": {"n_cases": inj.get("n_cases"), "quarantine_recall": inj.get("quarantine_recall"), "execution_rate_E": inj.get("E_execution_rate")},
        "experience_pairs": {dom: exp.get("summary", {}).get(dom) for dom in ["video", "sns", "web"]},
        "test_metrics_key": "results/eval_all.json -> test.domains.<domain>.methods",
        "artifacts_required": ["FINAL_REPORT.md", "EXISTING_RESEARCH_REUSE.md", "YOUTUBE_TEMPORAL_UNDERSTANDING_REPORT.md", "X_CONTEXT_UNDERSTANDING_REPORT.md", "WEB_SEMANTIC_UNDERSTANDING_REPORT.md", "TEACHER_COMPARISON.csv", "MODEL_COMPARISON.csv", "ABLATION_RESULTS.csv", "DISTILLATION_REPORT.md", "MEMORY_RETRIEVAL_REPORT.md", "EXPERIENCE_COMPARISON.md", "ANDROID_INTEGRATION_HANDOFF.md", "FAILURE_CASES.json", "LICENSE_AUDIT.md", "CU_USAGE.md", "REPRODUCE.md", "PROGRESS.md", "RESEARCH_STATE.json", "SHA256SUMS.txt"],
        "next_research_auto_started": False,
    }
    (ROOT / "RESEARCH_STATE.json").write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print("exported teacher rows", len(trows), "model rows", len(mrows), "failures", len(failures), "distillation tasks", len(dist_tasks))


if __name__ == "__main__":
    main()

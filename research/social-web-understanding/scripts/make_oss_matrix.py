#!/usr/bin/env python3
"""Phase 1: build OSS_ADOPTION_MATRIX.csv (existing/open tools & models surveyed for social/web screen understanding).

License fields were verified on 2026-12-20 JST via Hugging Face model API (cardData.license), GitHub REST API
(repo license.spdx_id) and project docs (as noted). Licenses can change; re-verify before distribution.
"""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLS = ["item", "kind", "source_or_repo", "license_code", "license_weights", "params_or_size",
        "on_device_feasible", "teacher_role", "distill_candidate", "engawa_overlap", "stage13_decision",
        "verified_on", "notes"]

ROWS = [
    # GUI understanding
    ("Qwen3-VL-2B-Instruct", "VLM (GUI+web+video)", "Qwen/Qwen3-VL-2B-Instruct (HF)", "apache-2.0", "apache-2.0",
     "2.13B params (~4.1GB bf16 / ~1.2GB 4bit)", "no (server/teacher only)", "primary teacher candidate",
     "yes (selective)", "none (new)", "ADOPT_CANDIDATE_TEACHER", "2026-12-20",
     "HF cardData & safetensors total verified. Main open-weight VLM teacher for screen structure & YouTube frames."),
    ("Qwen3-VL-4B-Instruct", "VLM (GUI+web+video)", "Qwen/Qwen3-VL-4B-Instruct (HF)", "apache-2.0", "apache-2.0",
     "4.44B params", "no", "primary teacher candidate", "yes (selective)", "none", "ADOPT_CANDIDATE_TEACHER", "2026-12-20",
     "HF verified. Stage 9 used Qwen3-VL-4B on game screens (reference only)."),
    ("Qwen3-VL-8B-Instruct", "VLM (GUI+web+video)", "Qwen/Qwen3-VL-8B-Instruct (HF)", "apache-2.0", "apache-2.0",
     "8.77B params", "no", "teacher candidate (higher capacity)", "yes (selective)", "none", "ADOPT_CANDIDATE_TEACHER",
     "2026-12-20", "HF verified. Feasible on L4 bf16 (~17.5GB weights)."),
    ("Qwen3-VL-32B-Instruct", "VLM", "Qwen/Qwen3-VL-32B-Instruct (HF)", "apache-2.0", "apache-2.0", "33.36B params",
     "no", "optional upper-bound teacher (A100 only)", "no", "none", "OPTIONAL_IF_A100", "2026-12-20", "HF verified."),
    ("OmniParser v2.0 (icon detect+caption)", "GUI parser (detector+Florence-2)", "microsoft/OmniParser-v2.0 (HF); microsoft/OmniParser (GitHub)",
     "CC-BY-4.0 (GitHub repo per API)", "mit (HF model card; README states icon detect & caption weights MIT as of 2026/7)",
     "YOLOv9-E detector + Florence-2 caption model (~0.7B)", "no (GPU/offline)", "offline GUI parsing reference only",
     "no (parsing model, not a decision task)", "partial: icon/region boxes vs existing OCR layout", "REFERENCE_ONLY_REJECT_PRODUCT",
     "2026-12-20", "Agentic click-target parsing is not needed for passive co-viewing; license mixed across repo/weights; not mobile."),
    ("ShowUI-2B", "GUI vision-language-action model", "showlab/ShowUI-2B (HF); showlab/ShowUI (GitHub)", "apache-2.0 (GitHub)",
     "mit (HF cardData)", "~2B", "no", "not needed for passive understanding", "no", "none (action/navigation oriented)",
     "REJECT_OUT_OF_SCOPE", "2026-12-20", "UI navigation/action model; app-operation proxy is explicitly out of scope."),
    ("UI-TARS-2B-SFT / 1.5-7B", "GUI agent model", "ByteDance-Seed/UI-TARS-* (HF); bytedance/UI-TARS (GitHub)", "apache-2.0",
     "apache-2.0", "2.44B / 8.29B", "no", "not needed", "no", "none (action oriented)", "REJECT_OUT_OF_SCOPE", "2026-12-20",
     "HF verified; GitHub repo archived. UI-TARS-desktop Apache-2.0. Agentic use excluded by safety constraints."),
    # OCR / document
    ("PaddleOCR PP-OCRv5", "OCR (det+rec)", "PaddlePaddle/PaddleOCR (GitHub)", "apache-2.0", "apache-2.0",
     "mobile det/rec ~few MB to tens of MB; server larger", "yes (but adds runtime; app already ships ML Kit OCR)",
     "offline OCR teacher/reference (ja/en/zh)", "layout/line-role heads, not OCR engine replacement", "overlaps ML Kit OCR",
     "REFERENCE_COMPARE_ONLY", "2026-12-20", "GitHub license verified. Supersedes RapidOCR (PP-OCRv4) used in prior stages."),
    ("PaddleOCR PP-StructureV3", "document/web layout parsing", "PaddlePaddle/PaddleX (GitHub)", "apache-2.0", "apache-2.0",
     "layout + table + formula models (heavy)", "no (server/offline)", "offline layout & reading-order teacher reference", "no",
     "partial: web/article region roles", "REFERENCE_ONLY", "2026-12-20", "GitHub verified. Offline reference for web/doc structure."),
    ("Google ML Kit Text Recognition v2 (ja/zh)", "on-device OCR SDK", "com.google.mlkit:text-recognition-japanese/chinese:16.0.1",
     "proprietary (Google Play services SDK)", "proprietary (not redistributable)", "bundled via Play services",
     "yes (already in app: ScreenAccess.java)", "none", "no", "existing Engawa OCR (ScreenAccess)", "REUSE_EXISTING",
     "2026-12-20", "Verified in engawa/app build.gradle. Keep as the on-device OCR baseline."),
    ("Mozilla Readability", "web article extraction (JS)", "mozilla/readability (GitHub)", "apache-2.0", "n/a",
     "~60KB JS", "yes (JS logic, WebView/JVM port or reference)", "none (rule-based)", "no", "new (no existing Readability port found)",
     "ADOPT_CANDIDATE_ON_DEVICE_RULE", "2026-12-20", "GitHub verified. Candidate for article body extraction if DOM/WebView text is available."),
    ("Trafilatura", "web text/metadata extraction", "adbar/trafilatura (GitHub)", "apache-2.0", "n/a", "Python package",
     "no (server/offline)", "offline web extraction reference", "no", "new", "REFERENCE_ONLY", "2026-12-20", "GitHub verified."),
    ("Docling (+ Granite-Docling-258M)", "document parsing VLM pipeline", "docling-project/docling (GitHub); ibm-granite/granite-docling-258M (HF)",
     "mit", "apache-2.0 (Granite-Docling-258M); other docling models have individual licenses", "258M (Granite-Docling) + layout models",
     "no (server/offline)", "PDF/learning-material parsing reference", "no", "new", "REFERENCE_ONLY", "2026-12-20", "GitHub/HF verified."),
    # Retrieval / embeddings / dedupe
    ("Qwen3-Embedding-0.6B / 4B", "text embedding", "Qwen/Qwen3-Embedding-0.6B / 4B (HF)", "apache-2.0", "apache-2.0",
     "0.60B (1.2GB bf16) / 4.02B", "no as resident model (>10MB budget)", "offline embedding/retrieval teacher reference", "yes (selective)",
     "new (existing MemoryRank is lexical/embedding?)", "REFERENCE_COMPARE_ONLY", "2026-12-20", "HF verified."),
    ("Qwen3-Reranker-0.6B", "cross-encoder reranker", "Qwen/Qwen3-Reranker-0.6B (HF)", "apache-2.0", "apache-2.0", "0.60B",
     "no", "offline reranking reference", "no", "new", "REFERENCE_ONLY", "2026-12-20", "HF verified."),
    ("Sentence Transformers (+ MiniLM multilingual / e5-small / bge-m3)", "embedding models / library", "UKPLab/sentence-transformers (GitHub); HF models",
     "apache-2.0 (library)", "paraphrase-multilingual-MiniLM-L12-v2 apache-2.0 (118M); intfloat/multilingual-e5-small mit (118M); BAAI/bge-m3 mit; all-MiniLM-L6-v2 apache-2.0 (23M)",
     "22.7M–568M", "no as-is (all-MiniLM 23M int8 ~23MB > 10MB total budget)", "offline embedding reference", "yes (distill if teacher advantage)",
     "new", "REFERENCE_COMPARE_ONLY", "2026-12-20", "Library & model licenses verified via GitHub/HF API."),
    ("BM25 (rank_bm25)", "lexical retrieval", "dorianbrown/rank_bm25 (GitHub)", "apache-2.0", "n/a", "tiny algorithm",
     "yes (pure Java port feasible)", "none (rule baseline)", "no", "partial: existing keyword search / MemoryRank", "ADOPT_BASELINE",
     "2026-12-20", "GitHub verified. Main on-device lexical retrieval baseline."),
    ("SimHash / MinHash (datasketch)", "near-duplicate detection", "ekzhu/datasketch (GitHub)", "mit", "n/a", "tiny algorithm",
     "yes (pure Java port feasible)", "none", "no", "partial: existing frame hash dedupe; text dedupe new", "ADOPT_BASELINE", "2026-12-20",
     "GitHub verified."),
    ("Existing Engawa ScreenAccess + Rules + PerceptionRules", "existing app capabilities", "engawa/app/src/main/java/dev/muse/plus/",
     "project code", "n/a", "AccessibilityService + ML Kit OCR + ScreenChangeAnalyzer + rules", "yes", "none (baseline)",
     "no", "existing system baseline (A: Accessibility; B: OCR)", "REUSE_BASELINE", "2026-12-20",
     "ScreenAccess.java extends AccessibilityService and uses ML Kit Japanese/Chinese OCR."),
    ("Existing Engawa TruthMaintenanceLayer / KnowledgeGateway / MemoryRank", "existing cognition/memory", "engawa/app/src/main/java/dev/muse/plus/",
     "project code", "n/a", "n/a", "yes", "none", "no", "existing knowledge/claim/grounding layer", "REUSE", "2026-12-20",
     "Reused conceptually for claim/evidence/uncertainty handling in social/web reports."),
    # Audio/ASR/video
    ("SenseVoiceSmall (via sherpa-onnx)", "ASR (multilingual + emotion tags)", "FunAudioLLM/SenseVoiceSmall (HF); k2-fsa/sherpa-onnx (GitHub)",
     "apache-2.0 (sherpa-onnx)", "other (FunAudioLLM custom model license)", "~234M int8", "yes (already bundled in Engawa)",
     "none", "no", "existing Engawa ASR / Stage 11", "REUSE_EXISTING", "2026-12-20", "HF cardData license=other; existing bundle unchanged; see THIRD_PARTY_NOTICES."),
    ("Silero VAD v5", "voice activity detection", "snakers4/silero-vad (GitHub)", "mit", "mit", "~2.2MB ONNX", "yes (already bundled)", "none", "no",
     "existing Engawa / perception-lab", "REUSE_EXISTING", "2026-12-20", "GitHub verified."),
    ("YAMNet", "audio event classification", "TensorFlow Hub / MediaPipe yamnet.tflite", "apache-2.0 (model/code)",
     "apache-2.0 (AudioSet ontology CC-BY 4.0)", "~4MB tflite", "yes (already bundled)", "none", "no", "existing Engawa YamNet.java", "REUSE_EXISTING",
     "2026-12-20", "Reuse; not re-researched here."),
    ("Qwen3-VL (video: multi-frame input)", "video scene understanding", "Qwen/Qwen3-VL-* (HF)", "apache-2.0", "apache-2.0", "2.1B–33.4B",
     "no", "teacher for YouTube frame+subtitle scenes", "yes (selective)", "none", "ADOPT_CANDIDATE_TEACHER", "2026-12-20",
     "Same family as image teacher; temporal input tested only if GPU is available."),
    ("Existing subtitle tracker / VAD gating (Stage 11 & app)", "speech timing / subtitle association", "engawa app + Stage 11 artifacts",
     "project code", "n/a", "n/a", "yes", "none", "no", "existing", "REUSE_BASELINE", "2026-12-20", "Keep; no reimplementation."),
    # Web LLM reference (paid API, not called)
    ("DeepSeek V4.1 Flash (API)", "cloud LLM (paid API, 0 calls in this research)", "https://api-docs.deepseek.com/quick_start/pricing",
     "commercial API terms", "n/a", "1M context; vision supported; json output", "n/a (cloud, user-consented only)", "not used for teacher labels",
     "no", "existing DeepSeek route in Engawa", "REFERENCE_ONLY_ZERO_CALLS", "2026-12-20",
     "Pricing verified: cache-hit input $0.003/$0.006, cache-miss $0.15/$0.30, output $0.60/$1.20 per 1M tokens (off-peak/peak). 0 API calls executed."),
]

def main():
    out = ROOT / "OSS_ADOPTION_MATRIX.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLS)
        for r in ROWS:
            assert len(r) == len(COLS), (len(r), r[0])
            w.writerow(r)
    print("wrote", out, len(ROWS), "rows")

if __name__ == "__main__":
    main()

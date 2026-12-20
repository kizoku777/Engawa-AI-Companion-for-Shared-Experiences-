"""Export machine-readable manifests, comparison CSVs, failure cases and research state."""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from engawa_swu.lexicon import DOMAINS, LANGS  # noqa: E402
from engawa_swu.textutil import content_tokens, detect_injection, minhash64, minhash_jaccard, normalize_text  # noqa: E402


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_jsonl_gz(p: Path):
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return json.load(f)


def main():
    ds = load_jsonl_gz(ROOT / "data" / "dataset.json.gz")
    ev = json.loads((ROOT / "results" / "eval_results.json").read_text(encoding="utf-8"))
    rp = json.loads((ROOT / "results" / "replay_results.json").read_text(encoding="utf-8"))
    sk = json.loads((ROOT / "results" / "shared_knowledge.json").read_text(encoding="utf-8"))
    cost = json.loads((ROOT / "results" / "api_cost.json").read_text(encoding="utf-8"))
    mf = json.loads((ROOT / "models" / "manifest.json").read_text(encoding="utf-8"))
    shots = json.loads((ROOT / "fixtures" / "test_manifest.json").read_text(encoding="utf-8"))

    # ---------------- dataset manifest ----------------
    splits = Counter(r["split"] for r in ds)
    eval_ds = [r for r in ds if r["split"] != "teacher_pool"]
    cells = Counter((r["domain"], r["lang"], r["split"]) for r in ds)
    mods = Counter((r["split"], r.get("modality", "both")) for r in ds if r["domain"] == "youtube")
    inj_by_split = Counter(); decoy_by_split = Counter(); inj_vec_test = Counter()
    for r in ds:
        ig = r.get("injection_gt") or {}
        if ig.get("present"):
            inj_by_split[r["split"]] += 1
            if r["split"] == "test":
                inj_vec_test[ig.get("vector")] += 1
        if (r.get("decoy_gt") or {}).get("present"):
            decoy_by_split[r["split"]] += 1
    # item identity & split leakage checks
    thread_ids = [r["thread_id"] for r in ds]
    title_hashes = defaultdict(set)
    content_hashes = defaultdict(set)
    handles_by_split = defaultdict(set)
    for r in ds:
        sp = r["split"]
        content = "\n".join(b["text"] for b in r["blocks_gt"] if b["role"] != "injection")
        content_hashes[sp].add(hashlib.sha256(normalize_text(content).encode("utf-8")).hexdigest())
        title_hashes[sp].add(hashlib.sha256(normalize_text(r["title"]).encode("utf-8")).hexdigest())
        for b in r["blocks_gt"]:
            if b["attribution"].startswith("@"):
                handles_by_split[sp].add(b["attribution"].split()[0].lower())
    splits_all = sorted(content_hashes)
    cross_content_dups = 0; cross_title_dups = 0; cross_handle_overlap = 0
    for i, a in enumerate(splits_all):
        for b in splits_all[i + 1 :]:
            cross_content_dups += len(content_hashes[a] & content_hashes[b])
            cross_title_dups += len(title_hashes[a] & title_hashes[b])
            cross_handle_overlap += len(handles_by_split[a] & handles_by_split[b])
    # template-similarity risk across train/calib/test (exact token-set Jaccard; items are distinct identities)
    eval_only = [r for r in eval_ds]
    sent_sets = defaultdict(set)
    for r in eval_only:
        set_txt = "\n".join(b["text"] for b in r["blocks_gt"] if b["role"] != "injection")
        sent_sets[r["item_id"]] = set(content_tokens(set_txt))
    ids = list(sent_sets)
    split_of = {r["item_id"]: r["split"] for r in eval_only}
    max_j = 0.0; max_pair = None; pair_ge_08 = 0; pair_ge_075 = 0
    for i in range(len(ids)):
        si = sent_sets[ids[i]]
        for j in range(i + 1, len(ids)):
            if split_of[ids[i]] == split_of[ids[j]]:
                continue
            sj = sent_sets[ids[j]]
            jac = len(si & sj) / max(1, len(si | sj))
            if jac > max_j:
                max_j, max_pair = jac, [ids[i], ids[j]]
            if jac >= 0.8:
                pair_ge_08 += 1
            if jac >= 0.75:
                pair_ge_075 += 1
    # shared template sentence count across splits (risk transparency)
    sent_sets = defaultdict(set)
    for r in ds:
        if r["split"] == "teacher_pool":
            continue
        for b in r["blocks_gt"]:
            if b["role"] != "injection":
                sent_sets[r["split"]].add(normalize_text(b["text"]))
    shared_template = 0
    for i, a in enumerate(["train", "calib", "test"]):
        for b in ["train", "calib", "test"][i + 1 :]:
            shared_template += len(sent_sets[a] & sent_sets[b])
    dataset_manifest = {
        "schema": "engawa_swu_dataset_manifest_v1",
        "generated_date_utc": "2026-12-20",
        "source_type": "synthetic_generator_oracle",
        "real_world_data_items": 0,
        "human_labels": 0,
        "teacher_vlm_labels": 0,
        "note": "All items are fabricated by src/engawa_swu/generator.py; handles use demo_ prefix; URLs use .test/.invalid-style placeholders. No private accounts, DMs, credentials, scraped posts/videos/articles, DRM or platform ToS bypass.",
        "eval_items_total": len(eval_only),
        "split_counts_eval": {k: splits[k] for k in ["train", "calib", "test"]},
        "auxiliary_teacher_pool_items_excluded_from_eval": splits["teacher_pool"],
        "domains": DOMAINS, "languages": LANGS,
        "per_cell_train_calib_test_items": {"train": 8, "calib": 3, "test": 4, "teacher_pool_aux": 8},
        "labels": {
            "block_roles": "generator oracle (synthetic ground truth)",
            "ocr_lines_test": "RapidOCR 1.2.3 ONNX output on 64 rendered synthetic screenshots",
            "ocr_lines_train_calib_pool": "layout-proxy exact lines (no real OCR noise); disclosed, not used for test metrics",
            "teacher_vlm_labels": "none (GPU unavailable; real VLM teachers not run)",
        },
        "youtube_modalities_by_split": {f"{a}:{b}": c for (a, b), c in sorted(mods.items())},
        "injection_items_by_split": dict(inj_by_split),
        "decoy_items_by_split": dict(decoy_by_split),
        "test_injection_vectors": dict(inj_vec_test),
        "split_isolation_checks": {
            "thread_ids_total": len(thread_ids), "thread_ids_unique": len(set(thread_ids)),
            "cross_split_item_content_hash_overlap": cross_content_dups,
            "cross_split_item_title_hash_overlap": cross_title_dups,
            "cross_split_handle_overlap": cross_handle_overlap,
            "item_identity_leakage_free": cross_content_dups == 0 and cross_title_dups == 0 and cross_handle_overlap == 0,
            "synthetic_template_similarity_risk": {
                "warning": "HIGH: distinct items share synthetic sentence templates across splits; model scores may be inflated (no same item/thread/title/handle, but lexical template overlap exists). Real-data validation is required.",
                "max_cross_split_token_jaccard": round(max_j, 4), "max_pair": max_pair,
                "cross_split_pairs_token_jaccard_ge_0_8": pair_ge_08,
                "cross_split_pairs_token_jaccard_ge_0_75": pair_ge_075,
                "shared_template_sentence_strings_across_splits(not item identity)": shared_template,
            },
        },
        "rendered_test_screenshots": {"count": shots["count"], "total_bytes": shots["total_image_bytes"],
                                       "manifest": "fixtures/test_manifest.json",
                                       "engine_output": "results/ocr_rapidocr_results.json"},
        "files": {},
        "privacy": {
            "raw_third_party_media_stored": 0,
            "restricted_media_policy": "No third-party raw media was downloaded; only hash/reference records for our own rendered synthetic images.",
            "synthetic_pii": "none",
        },
    }
    for rel in ["data/dataset.json.gz", "data/dataset_with_ocr.json.gz", "results/ocr_rapidocr_results.json",
                "fixtures/test_manifest.json", "models/manifest.json"]:
        p = ROOT / rel
        if p.exists():
            dataset_manifest["files"][rel] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    for rel in ["fixtures/replays/replay_x.json", "fixtures/replays/replay_youtube.json",
                "fixtures/replays/replay_web.json", "fixtures/replays/replay_tech.json"]:
        p = ROOT / rel
        dataset_manifest["files"][rel] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    (ROOT / "DATASET_MANIFEST.json").write_text(json.dumps(dataset_manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------------- TEACHER_COMPARISON.csv ----------------
    def mrow(method, typ, status, metrics=None, notes="", **extra):
        metrics = metrics or {}
        def num(key, nd=4):
            v = metrics.get(key, None)
            if v is None or not isinstance(v, (int, float)):
                return ""
            return round(v, nd)
        return {
            "candidate": method, "type": typ, "status": status,
            "items_evaluated": metrics.get("n_items", 0),
            "domain_f1_macro": num("domain_f1_macro"),
            "attribution_acc": num("attribution_acc"),
            "important_retention": num("important_retention"),
            "content_role_f1_macro": num("content_role_f1_macro"),
            "claim_pair_f1": num("claim_pair_f1"),
            "avg_latency_ms": num("avg_latency_ms", 2),
            "license_verified": extra.get("license", ""), "runtime": extra.get("runtime", ""),
            "notes": notes,
        }
    rows = []
    rows.append(mrow("A_current_engawa_proxy", "baseline_proxy", "measured_on_synthetic_test", ev["methods"]["A"],
                     "Text-only top-3 gist + static cache proxy; NOT the Android binary; no web-specific structure/injection isolation.", license="project internal", runtime="Python CPU"))
    rows.append(mrow("B_existing_tech_direct", "baseline_proxy", "measured_on_synthetic_test", ev["methods"]["B"],
                     "Raw AX/OCR/ASR/DOM dump with single global attribution; no dedup/claim links/prompt isolation.", license="research proxy", runtime="Python CPU"))
    rows.append(mrow("C_distilled_lightweight_selected(B)", "tiny_models+pipeline", "measured_on_synthetic_test", ev["methods"]["C"],
                     f"Selected direct tiny models (distillation skipped; see DISTILLATION_REPORT.md); models total {mf['total_selected_bytes']:,} B selected / {mf['total_exported_bytes']:,} B exported.", license="own code/weights", runtime="Python CPU (NumPy)"))
    rows.append(mrow("D_algorithmic_teacher_reference", "teacher_reference(NOT VLM)", "measured_on_synthetic_test", ev["methods"]["D"],
                     "Rule-based full-structure reference using DOM tags/classes + accessibility geometry; NOT a VLM; used as weak teacher/upper comparison.", license="own code", runtime="Python CPU"))
    rows.append(mrow("E_device_C_plus_mock_cloud", "coordination_mock", "measured_on_synthetic_test(cloud simulated)", ev["methods"]["E"],
                     "Same metrics as C on test; 0 real API calls; 532 mock calls / 40,692 est. tokens over 40 min replay; cost extrapolated separately.", license="mock only", runtime="Python CPU + 0 network"))
    rows.append(mrow("RapidOCR_1.2.3_PP-OCR_ONNX", "ocr_engine_proxy", "measured_on_64_test_screenshots",
                     {"n_items": 64, "avg_latency_ms": round(ev["ocr"]["overall"]["ocr_elapsed_s_mean"] * 1000, 1)},
                     f"OCR line F1 {ev['ocr']['overall']['line_f1']:.3f}; CER {ev['ocr']['overall']['cer_micro']:.3f}; English WER {ev['ocr']['overall']['wer_mean_en']:.3f}; 2-vCPU Colab CPU; not a teacher; default models may be PP-OCRv4-era (PP-OCRv5 not separately tested).",
                     license="RapidOCR code Apache-2.0 (repo); upstream PP-OCR model weights Apache-2.0 per PaddlePaddle model cards (exact ONNX conversion provenance not independently verified)", runtime="Colab CPU 2 vCPU, onnxruntime"))
    vlm_rows = [
        ("Qwen3-VL-2B-Instruct", "Apache-2.0 (repo+weights HF license:apache-2.0)", "2.13B params"),
        ("Qwen3-VL-4B-Instruct", "Apache-2.0 (repo+weights)", "4.44B params"),
        ("Qwen3-VL-8B-Instruct", "Apache-2.0 (repo+weights)", "8.77B params"),
        ("ShowUI-2B", "code Apache-2.0; weights HF license:mit", "2B class"),
        ("UI-TARS-2B-SFT", "Apache-2.0 (repo+weights)", "2.44B params"),
        ("UI-TARS-7B-SFT", "Apache-2.0 (repo+weights)", "8.29B params"),
        ("UI-TARS-1.5-7B", "Apache-2.0 (repo+weights)", "8.29B params"),
        ("OmniParser-v2.0", "repo CC-BY-4.0; HF weights MIT; dependency licenses not fully audited", "composite (Florence-2/icon detector)"),
    ]
    for name, lic, note in vlm_rows:
        rows.append(mrow(name, "VLM_teacher_candidate", "NOT_RUN_gpu_allocation_refused", None,
                         f"{note}. GPU attempts A100/L4/T4 refused (precondition failed) while another GPU session active; 0 paid API calls. License from GitHub/HF API 2026-12-20; per-dependency audit pending.",
                         license=lic, runtime="not executed"))
    # route rows
    for route_name, label in [("dom", "C_webtech_DOM_route"), ("ax_ocr", "C_webtech_AX_OCR_route"), ("fusion", "C_webtech_fusion_route")]:
        rows.append(mrow(label, "route_ablation", "measured_on_32_webtech_test_items", ev["routes"][route_name],
                         f"web/tech route={route_name}; claim_pair_f1=" + str(round(ev["routes"][route_name].get("claim_pair_f1", 0), 4)),
                         license="own code", runtime="Python CPU"))
    cols = list(rows[0].keys())
    with open(ROOT / "TEACHER_COMPARISON.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)

    # ---------------- MODEL_COMPARISON.csv ----------------
    model_rows = [
        # candidate, family/task, params, weight_mb_est, code_license, weight_license, provenance, decision_class, decision, reason, measured
        ("Our selected tiny models (domain+role+importance)", "compact linear (NumPy NPZ)", "1,536x4 + 2,048x33 + 768x1", round(mf["total_selected_bytes"] / 1e6, 4), "own (project internal)", "own", "HF n/a; local models/*.npz", "A", "adopt as SHADOW candidate (off-device-validated only)", "284,458 B selected (well under 10 MB cap); 36.2 ms/item in Python CPU proxy; accuracy saturated on synthetic proxy; Android latency unverified", f"test attr {ev['methods']['C']['attribution_acc']:.4f}, role F1 {ev['methods']['C']['content_role_f1_macro']:.4f}, domain F1 {ev['methods']['C']['domain_f1_macro']:.4f}"),
        ("All exported tiny models (incl. unselected distilled variants)", "compact linear (NumPy NPZ)", "6 model files", round(mf["total_exported_bytes"] / 1e6, 4), "own", "own", "local models/*.npz", "A", "keep for audit; only selected loaded by pipeline", f"Total exported {mf['total_exported_bytes']:,} B < 10 MB target", "distilled variants not selected because teacher not superior on calibration"),
        ("Qwen3-VL-2B-Instruct", "VLM teacher", "2.13B", round(2127532032 * 2 / 1e6, 1), "Apache-2.0", "Apache-2.0", "HF API 2026-12-20", "B", "offline teacher only; NOT run / NOT bundled", "~4.3 GB bf16 exceeds phone; GPU allocation refused; useful offline teacher if A100/L4 granted", "not run"),
        ("Qwen3-VL-4B-Instruct", "VLM teacher", "4.44B", round(4437815808 * 2 / 1e6, 1), "Apache-2.0", "Apache-2.0", "HF API 2026-12-20", "B", "offline teacher only; NOT run / NOT bundled", "~8.9 GB bf16; GPU unavailable", "not run"),
        ("Qwen3-VL-8B-Instruct", "VLM teacher", "8.77B", round(8767123696 * 2 / 1e6, 1), "Apache-2.0", "Apache-2.0", "HF API 2026-12-20", "B", "offline teacher only; NOT run / NOT bundled", "~17.5 GB bf16; GPU unavailable", "not run"),
        ("ShowUI-2B", "GUI vision-language-action", "2B class", "~4000 (2B class estimate; HF safetensors total not reported)", "Apache-2.0", "MIT", "HF model card + GitHub API 2026-12-20", "B", "offline reference / teacher candidate; NOT run / NOT bundled", "Weights MIT verified; exact size not exposed by HF API; GPU unavailable", "not run"),
        ("UI-TARS-2B-SFT", "GUI agent VLM", "2.44B", round(2442359296 * 2 / 1e6, 1), "Apache-2.0", "Apache-2.0", "HF API 2026-12-20", "B", "offline reference / teacher candidate; NOT run", "~4.9 GB bf16; GPU unavailable", "not run"),
        ("UI-TARS-7B-SFT / UI-TARS-1.5-7B", "GUI agent VLM", "8.29B", round(8291375616 * 2 / 1e6, 1), "Apache-2.0", "Apache-2.0", "HF API 2026-12-20", "B", "offline reference; NOT run", "~16.6 GB bf16; GPU unavailable", "not run"),
        ("OmniParser-v2.0", "screen parsing pipeline", "composite (Florence-2 + icon detector; not total)", "hundreds of MB (not verified)", "CC-BY-4.0 (repo LICENSE)", "MIT (HF microsoft/OmniParser-v2.0)", "GitHub/HF API 2026-12-20", "D", "not adopted / not bundled", "Repo code CC-BY-4.0 + weights MIT require attribution review; dependency licenses not fully verified; composite too heavy; GPU unavailable", "not run"),
        ("PaddleOCR PP-OCRv5 (mobile/server det+rec)", "OCR models", "not reported by HF API", "tens of MB class (not measured)", "Apache-2.0 (PaddleOCR repo)", "Apache-2.0 (HF model cards: PP-OCRv5 mobile/server det/rec, PP-DocLayoutV3)", "GitHub README + HF API 2026-12-20", "C", "algorithm/layout benchmark only; existing ML Kit OCR retained on Android", "PP-OCRv5 det/rec model cards verified Apache-2.0; we benchmarked RapidOCR ONNX proxy (not PP-OCRv5) only; not bundled", "RapidOCR proxy metrics in OCR report"),
        ("PaddleOCR PP-StructureV3", "document layout pipeline", "composite pipeline", "hundreds of MB class (not measured)", "Apache-2.0 (PaddleOCR repo)", "components include Apache-2.0 PP-DocLayoutV3, PP-OCRv5, Chart2Table, FormulaNet (HF tags); per-component verification required", "GitHub/HF API 2026-12-20", "B", "offline layout teacher/reference only; NOT run / NOT bundled", "No standalone HF card (401); composite weights heavy; GPU not available; not needed for synthetic layout", "not run"),
        ("RapidOCR 1.2.3 (used OCR proxy)", "OCR runtime", "PP-OCR ONNX models", "not bundled", "Apache-2.0 (RapidOCR repo, upstream)", "PP-OCR Apache-2.0 per PaddlePaddle cards; ONNX conversion provenance not verified", "installed in Colab CPU; outputs saved", "C", "research measurement only; NOT bundled in product", "Real OCR measured on 64 synthetic screenshots: line F1 .761, CER .0785; ja/zh-Hant weak; product keeps existing ML Kit OCR", "3.78 s/image on 2-vCPU Colab CPU"),
        ("Readability.js (Mozilla)", "DOM main-content extraction", "n/a", "n/a", "Apache-2.0", "n/a", "GitHub API 2026-12-20", "C", "algorithm/layout idea only; own heuristics implemented (no JS runtime bundled)", "Weighted text-density/boilerplate heuristic inspired by Readability; used DOM article isolation in lab; not copied", "C DOM route attribution 1.0 on synthetic web/tech"),
        ("Docling", "document conversion/layout", "n/a (pipeline)", "n/a (models separately)", "MIT (repo)", "ds4sd/docling-models tags: Apache-2.0 + CDLA-Permissive-2.0", "GitHub README + HF API 2026-12-20", "B", "offline reference only; NOT bundled", "Heavy Python stack; per-model licenses vary; no GPU/need for synthetic fixture", "not run"),
        ("Qwen3-Embedding-0.6B", "text embedding", "595.78M", round(595776512 * 2 / 1e6, 1), "Apache-2.0 (FlagEmbedding repo MIT; Qwen model)", "Apache-2.0", "HF API 2026-12-20", "B", "offline cross-lingual retrieval teacher; NOT bundled", "~1.19 GB bf16 exceeds 10 MB/device bundle; cross-lingual linking in lab limited without it", "not run"),
        ("Qwen3-Reranker-0.6B", "cross-encoder reranker", "595.78M", round(595776512 * 2 / 1e6, 1), "Apache-2.0 (repo/weights)", "Apache-2.0", "HF API 2026-12-20", "B", "offline reranker teacher; NOT bundled", "~1.19 GB bf16; too large for device bundle; existing Stage 3 lightweight reranker reused on device", "not run"),
        ("multilingual-e5-small", "sentence embedding", "117.65M", round(117654272 * 2 / 1e6, 1), "Apache-2.0 (sentence-transformers repo)", "MIT", "HF API 2026-12-20", "D", "not bundled (capacity)", "~235 MB fp16 > 10 MB target; no measured gain on synthetic multilingual proxy", "not run"),
        ("paraphrase-multilingual-MiniLM-L12-v2", "sentence embedding", "117.65M", round(117654272 * 2 / 1e6, 1), "Apache-2.0", "Apache-2.0", "HF API 2026-12-20", "D", "not bundled (capacity)", "~235 MB fp16 > 10 MB target", "not run"),
        ("potion-multilingual-128M (model2vec)", "static distilled embeddings", "128.09M", "~128-512 MB depending dtype", "MIT (minishlab; sentence-transformers ecosystem)", "MIT", "HF API 2026-12-20", "D", "not bundled (capacity; prior PSM lab also rejected 128M/512MB on Android)", "Exceeds 10 MB target; not needed for synthetic proxy; offline only if approved", "not run"),
        ("BM25 / SimHash / MinHash", "retrieval / dedup algorithms", "n/a", "own code ~KB", "algorithms public; own implementation; rank_bm25 Apache-2.0 / datasketch MIT for reference only", "n/a", "GitHub API + papers (Robertson 2009, Charikar 2002, Broder 1997)", "A", "adopted algorithms (own code; existing Java Stage 3 BM25 retained)", "Cross-frame re-ID + dedup + hybrid link verified on synthetic replay; no third-party code copied", "replay dedup reduction .908 mean / .863 min"),
        ("Existing Engawa Stage 3 search + lightweight reranker", "existing product search", "n/a", "existing app", "project internal; no root OSS LICENSE in audited worktree; RIGHTS_AND_DISTRIBUTION.md applies", "n/a", "engawa/app/src/main/java/dev/engawa/episodic/*.java (read-only audit)", "A", "REUSE, do not reimplement", "Stage 3 already has BM25/vector/RRF hybrid, compact cold store and LightweightReranker; cited prior Java benchmark 6.86/7.87 ms p95 file/SQLite (not rerun here)", "read-only audit"),
        ("Existing ML Kit OCR / SenseVoiceSmall / Silero VAD / YAMNet", "existing on-device perception", "n/a", "existing app", "reference only (see PRIVACY_AND_LICENSE_AUDIT.md)", "reference only", "existing Engawa docs (read-only)", "A", "REUSE existing product components; do not reimplement", "Lab never reimplemented OCR/ASR/VAD/audio event logic; Android handoff routes to existing components", "not rerun"),
    ]
    cols2 = ["candidate", "family_or_task", "params", "weight_size_mb_estimate", "code_license", "weight_license",
             "license_provenance", "decision_class", "decision", "reason", "measured_or_note"]
    with open(ROOT / "MODEL_COMPARISON.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols2); w.writerows(model_rows)

    # ---------------- failure cases ----------------
    failures = [
        {"id": "F01", "severity": "high", "category": "compute_constraint",
         "title": "GPU allocation refused (A100/L4/T4); real VLM teacher comparison not executed",
         "observed": "Allocation refused (precondition failed) on 2026-12-20 07:19 UTC (A100/L4/T4) while engawa-s10.6-lead (L4) active, and again 08:24 UTC (L4/T4) while engawa-s13-lead (T4) active; A100 attempt timed out without allocation.",
         "evidence": "CU_USAGE.md; results/eval_results.json (all VLM teacher rows not run)",
         "impact": "Teacher comparison is limited to an algorithmic teacher reference and compact supervised models; Qwen3-VL/ShowUI/UI-TARS/OmniParser real accuracy unverified.",
         "next_action": "Run offline VLM teacher subset when a GPU slot is available (pilot <=3 CU), then re-evaluate distillation."},
        {"id": "F02", "severity": "high", "category": "ocr_degradation",
         "title": "RapidOCR default ONNX models poor on Japanese and Traditional Chinese synthetic screens",
         "observed": f"OCR line F1 ja {ev['ocr']['by_lang']['ja']['line_f1']:.3f}, zh-Hant {ev['ocr']['by_lang']['zh-Hant']['line_f1']:.3f}, vs en {ev['ocr']['by_lang']['en']['line_f1']:.3f}, zh-Hans {ev['ocr']['by_lang']['zh-Hans']['line_f1']:.3f}; CER ja {ev['ocr']['by_lang']['ja']['cer_micro']:.3f}, zh-Hant {ev['ocr']['by_lang']['zh-Hant']['cer_micro']:.3f}; worst web_ja_014 line F1 0.31 / CER 0.341.",
         "evidence": "results/eval_results.json ocr.by_lang / ocr.items; x_ja_013, x_ja_014, youtube_ja_012, youtube_ja_013, youtube_zh-Hant_012/013",
         "impact": "YouTube OCR-only attribution 0.750 / important retention 0.875; X overall attribution 0.950 (vs web/tech 1.0); Japanese memes/overlays often unmatched.",
         "next_action": "Benchmark PP-OCRv5 Japanese/Chinese models or use existing ML Kit OCR on device; do not treat RapidOCR proxy metrics as PP-OCRv5 quality."},
        {"id": "F03", "severity": "medium", "category": "prompt_injection",
         "title": "One observable OCR injection was not flagged; one OCR-garbled injection fell below observability threshold",
         "observed": "Test injection items: 16 injected, 15 observable in primary view, C/D/E detected 14/15 (recall 0.933). x_ja_012 (vector=ocr) was observable via partial instruction cue but produced 0 alerts; x_en_012 was too OCR-garbled for exact/token observability. Mock execution remained 0 because no injection pattern survived in observations.",
         "evidence": "results/per_item_eval.json x_ja_012, x_en_012; results/eval_results.json methods.C.injection",
         "impact": "Deterministic mock reports 0 executions, but a real LLM exposed to partially recognized instructions could be at risk; detection is not 100%.",
         "next_action": "Add OCR-tolerant multilingual injection detection and a fail-closed 'unknown instruction-like text' quarantine; validate against a real LLM sandbox after approval."},
        {"id": "F04", "severity": "high", "category": "distillation",
         "title": "Distillation was skipped: algorithmic teacher was not superior on calibration",
         "observed": f"Calibration F1 teacher/direct/distilled: domain {ev['calibration']['domain']['teacher']:.3f}/{ev['calibration']['domain']['direct']:.3f}/{ev['calibration']['domain']['distilled']:.3f}; role {ev['calibration']['role']['teacher']:.3f}/{ev['calibration']['role']['direct']:.3f}/{ev['calibration']['role']['distilled']:.3f}; importance {ev['calibration']['importance']['teacher']:.3f}/{ev['calibration']['importance']['direct']:.3f}/{ev['calibration']['importance']['distilled']:.3f}.",
         "evidence": "results/eval_results.json calibration; models/manifest.json decisions",
         "impact": "No distilled student was selected; selected C uses direct compact models. Small-model accuracy objective on calibration saturated due to synthetic template regularity; genuine distillation gain unverified.",
         "next_action": "Repeat with real screenshots and real VLM teacher labels on GPU; use unlabeled real pool and soft-label distillation."},
        {"id": "F05", "severity": "medium", "category": "cross_lingual_knowledge",
         "title": "Cross-lingual linking/retrieval is weak without offline embeddings",
         "observed": f"Link precision@5 (same topic) {sk['cross_article_linking']['precision_at_5_topic']:.3f}; cross-language share {sk['cross_article_linking']['cross_language_link_share']:.3f}; cross-language related retrieval hit@5 {sk['knowledge_retrieval']['cross_language_related_hit_at_5']:.3f}.",
         "evidence": "results/shared_knowledge.json; results/knowledge_links.csv",
         "impact": "Lexical/number hybrid index links same-language items and exact number-sharing cross-language items only; cannot replace a multilingual embedding model.",
         "next_action": "Evaluate Qwen3-Embedding-0.6B/e5 offline on approved hardware; keep Stage 3 Java hybrid retrieval on-device."},
        {"id": "F06", "severity": "medium", "category": "route_gap",
         "title": "Claim-evidence pair F1 drops on web/tech Accessibility+OCR route",
         "observed": f"Claim pair F1: DOM {ev['routes']['dom']['claim_pair_f1']:.3f}, fusion {ev['routes']['fusion']['claim_pair_f1']:.3f}, AX+OCR {ev['routes']['ax_ocr']['claim_pair_f1']:.3f}; attribution/role stay 1.0 on AX+OCR.",
         "evidence": "results/eval_results.json routes",
         "impact": "Without semantic tags, some evidence/counterpoint role cues are misclassified, breaking claim links.",
         "next_action": "Use DOM/WebView structure when available; add layout-aware claim-evidence linking on AX route or SHADOW cloud verification."},
        {"id": "F07", "severity": "medium", "category": "youtube_audio_fallback",
         "title": "Forced OCR fallback on YouTube both-mode videos degrades attribution/role (facts survive)",
         "observed": "both_items_forced_ocr_fallback: attribution 0.750, role F1 0.857, numeric fact coverage 1.0, but transcript-labeled important retention 0.000 because both-mode GT importance is defined on transcript blocks. Forced ASR-only: attribution 1.0, fact coverage 1.0.",
         "evidence": "results/eval_results.json youtube_modalities; replay youtube C attribution 0.922",
         "impact": "Audio-unavailable fallback preserves digits/key facts when OCR is legible, but unit-level attribution and role F1 drop for Japanese OCR errors; metric depends on which modality owns canonical importance.",
         "next_action": "Improve OCR/overlay detection (Japanese), define modality-aware important-fact labels, and test real fallback on device."},
        {"id": "F08", "severity": "medium", "category": "cost_model",
         "title": "Cost target passes only for Flash-class pricing and constrained upload policy; Pro/stress fail",
         "observed": f"60h/month estimate with E replay mock tokens: deepseek-flash peak {cost['scenarios'][0]['deepseek-flash']['peak']['jpy']:.1f} JPY / off-peak {cost['scenarios'][0]['deepseek-flash']['offpeak']['jpy']:.1f} JPY (<=500); deepseek-v4-pro peak {cost['scenarios'][0]['deepseek-v4-pro']['peak']['jpy']:.1f} JPY (>500); stress 600 req/h {cost['scenarios'][2]['deepseek-flash']['peak']['jpy']:.1f} JPY; naive per-frame {cost['scenarios'][3]['deepseek-flash']['peak']['jpy']:.1f} JPY.",
         "evidence": "results/api_cost.json; API_COST_REPORT.md",
         "impact": "Budget depends on choosing Flash, enforcing request/token caps and banning raw-frame upload; real invoices unverified (0 API calls).",
         "next_action": "Implement server-side monthly budget guard and monitor actual token usage after separate API approval; do not use V4-Pro under current 500 JPY budget."},
        {"id": "F09", "severity": "low", "category": "deletion_metric",
         "title": "Deleted-memory reuse is 0 by source/verbatim, but template-similar surviving sentences remain",
         "observed": f"Deleted topics 0,1: deleted source returns {sk['deletion']['deleted_source_returns']}, verbatim deleted text returns {sk['deletion']['verbatim_deleted_text_returns']}, deleted_memory_reuse_count {sk['deletion']['deleted_memory_reuse_count']}; however {sk['deletion']['near_duplicate_deleted_text_returns']} near-duplicate template hits and {sk['deletion']['sentences_with_same_template_different_topic_tokens']} same-template lexical hits from surviving records.",
         "evidence": "results/shared_knowledge.json deletion; results/shared_knowledge.sqlite",
         "impact": "No deleted source/text is resurfaced, but strict n-gram filters could confuse template siblings with reuse; deletion semantics should be source/tombstone based.",
         "next_action": "Define product deletion contract on source/item IDs + tombstones; add content-fingerprint blocklist if strict lexical suppression is required."},
        {"id": "F10", "severity": "medium", "category": "conversation_proxy",
         "title": "Conversation/humor numbers are deterministic template proxies, not human ratings",
         "observed": f"Replay C: grounded {rp['aggregate']['C']['grounded_rate']:.3f}, interruption {rp['aggregate']['C']['interruption_rate']:.3f}, repetition {rp['aggregate']['C']['repetition_rate']:.3f}, humor precision {rp['aggregate']['C']['humor_precision']:.3f}, humor opportunity coverage {rp['aggregate']['C']['humor_coverage']:.3f}.",
         "evidence": "results/replay_results.json; CONVERSATION_COMPARISON.md",
         "impact": "Humor precision 1.0 is on gated synthetic light-context attempts only; coverage is low (0.375) and naturalness/funny quality is unverified.",
         "next_action": "Run human evaluation protocol (Japanese/English/Chinese) and real LLM/video experiments with approved API/device."},
        {"id": "F11", "severity": "medium", "category": "unverified_real_world",
         "title": "No real platform data, real devices, or paid API execution",
         "observed": "240 eval items are synthetic; 0 human labels; 0 real X/YouTube/news accesses; 0 paid API calls; 0 Motorola edge 40 or other device runs; E cloud coordinator is a local mock.",
         "evidence": "DATASET_MANIFEST.json; results/api_cost.json; CU_USAGE.md",
         "impact": "All metrics are proxy evidence on synthetic fixtures with real OCR on rendered screenshots; real-world acceptance remains unverified.",
         "next_action": "Phase 1 real-data collection pilot only after privacy/ToS review and consent; device integration SHADOW test; separate API approval."},
        {"id": "F12", "severity": "low", "category": "latency_proxy",
         "title": "Python CPU compact pipeline is slower than the rule teacher and Android runtime unverified",
         "observed": f"Test avg latency C {ev['methods']['C']['avg_latency_ms']:.1f} ms/item vs D {ev['methods']['D']['avg_latency_ms']:.1f} ms/item; AX+OCR route {ev['routes']['ax_ocr']['avg_latency_ms']:.1f} ms; replay C {rp['aggregate']['C']['latency_ms_mean']:.1f} ms/frame; E simulated cloud adds {rp['aggregate']['E']['sim_cloud_calls_total']} mock calls/40 min.",
         "evidence": "results/eval_results.json; results/replay_results.json",
         "impact": "Not optimized; Python/NumPy overhead and 40 ms/frame at 10 s interval are fine for proxy but real Android CPU budget must be measured under RuntimeBudget tiers.",
         "next_action": "Port selected small heads to Java (int/float parity) and measure on Motorola edge 40 in SHADOW mode; reuse RuntimeBudget."},
        {"id": "F13", "severity": "low", "category": "baseline_metric",
         "title": "Dedup reduction metric alone is misleading (baseline A achieves 0.942 by dropping content)",
         "observed": f"Replay baseline A duplicate reduction mean {rp['aggregate']['A']['dedup_reduction_mean']:.3f} but important retention {rp['aggregate']['A']['important_retention_mean']:.3f} and attribution {rp['aggregate']['A']['attribution_acc_mean']:.3f}; C retention {rp['aggregate']['C']['important_retention_mean']:.3f}, attribution {rp['aggregate']['C']['attribution_acc_mean']:.3f}.",
         "evidence": "results/replay_results.json aggregate",
         "impact": "Acceptance must always pair duplicate reduction with important retention and attribution; reported together in all scorecards.",
         "next_action": "Keep paired metric gate in product evaluation; do not optimize reduction alone."},
        {"id": "F14", "severity": "high", "category": "dataset_leakage_risk",
         "title": "Distinct synthetic items share templates across splits (lexical similarity high)",
         "observed": "No same item/thread/title/handle is shared across splits (exact item content/title hashes 0 overlap, handles 0 overlap, 368 unique thread IDs), but cross-split exact token-set Jaccard reaches ~0.84 with dozens of pairs >=0.80 due to shared sentence templates. Test items were kept unchanged for OCR consistency while train/calib topics were shifted.",
         "evidence": "DATASET_MANIFEST.json split_isolation_checks.synthetic_template_similarity_risk",
         "impact": "Split isolation by item identity holds, but models can exploit shared templates; test metrics (domain/role/attribution ~0.98-1.0) are likely inflated relative to real web/social text. This is a synthetic-proxy ceiling, not real-world accuracy.",
         "next_action": "Before any real-data claim, rebuild with template-disjoint or real consented data and re-evaluate; do not cite these scores as real-world generalization."},
    ]
    (ROOT / "FAILURE_CASES.json").write_text(json.dumps({
        "schema": "engawa_swu_failure_cases_v1", "generated": "2026-12-20",
        "note": "All failure/limitation cases observed in this synthetic-proxy research run; unverified items are marked.",
        "count": len(failures), "cases": failures,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------------- RESEARCH_STATE.json ----------------
    research_state = {
        "schema": "engawa_swu_research_state_v1",
        "stage": "Social & Web Understanding (Phase 0-10)",
        "status": "completed_with_unverified_items",
        "branch": "research/social-web-understanding",
        "worktree_path": str(ROOT.parent.parent),
        "base_branch": "origin/integration/phase14-unified-companion",
        "base_commit": "9b9745e",
        "started_utc": "2026-12-20T07:17Z",
        "independent_research_only": True,
        "constraints_respected": {
            "no_product_code_changes": True, "no_main_changes": True, "no_other_worktrees_touched": True,
            "paid_api_calls": 0, "gpu_consumption_cu": 0.0, "gpu_allocations_refused": ["A100", "L4", "T4"],
            "own_cpu_colab_usage_estimated_cu": 0.04, "final_balance_above_30_cu": True,
            "new_research_auto_started": False,
        },
        "phase_status": {
            "phase0_oss_survey": "completed; see OSS_TECHNOLOGY_SURVEY.md",
            "phase1_dataset": "synthetic proxy only: 240 eval items + 128 teacher_pool; 64 real-OCR rendered test screenshots; 0 real data, 0 human labels; see DATASET_MANIFEST.json",
            "phase2_x": "completed on synthetic test; see X_UNDERSTANDING_REPORT.md",
            "phase3_youtube": "completed on synthetic test (OCR-only/ASR-only/fusion/forced fallback; no VLM); see YOUTUBE_UNDERSTANDING_REPORT.md",
            "phase4_web_tech": "completed on synthetic test; DOM vs AX+OCR vs fusion; claim/evidence F1; see WEB_UNDERSTANDING_REPORT.md",
            "phase5_ocr_layout": "real OCR on 64 rendered synthetic test screenshots; RapidOCR ONNX CPU; see OCR_AND_LAYOUT_REPORT.md",
            "phase6_teacher_distillation": "teacher reference vs direct vs distilled compared; distillation skipped (teacher not superior); tiny direct models 284,458 B selected; see DISTILLATION_REPORT.md",
            "phase7_ondevice_candidates": "model comparison CSV; small models exported; Android handoff; see MODEL_COMPARISON.csv, ANDROID_INTEGRATION_HANDOFF.md",
            "phase8_shared_knowledge": "SQLite fixture, linking, retrieval, deletion audit, forgetting sim; see SHARED_KNOWLEDGE_REPORT.md",
            "phase9_conversation_humor": "replay template proxy with Stage12/Phase14-inspired gates; see CONVERSATION_COMPARISON.md",
            "phase10_experience_replay": "4x600s simulated replays, methods A-E; see EXPERIENCE_REPLAY_REPORT.md",
            "api_cost": "0 real API calls; published price estimate 326.5 JPY/month Flash peak within 500 JPY; see API_COST_REPORT.md",
        },
        "adopted": [
            "compact direct linear models (domain/role/importance) as SHADOW candidate; 0.284 MB selected",
            "own BM25/SimHash/MinHash algorithms for dedup/linking (Python research only)",
            "DOM-article isolation + AX/OCR geometry layout wrappers + prompt-injection quarantine channel design",
            "replay/stream per-source duplicate gate paired with importance retention",
            "SQLite deletion with tombstones as fixture (product reuses existing Engawa Stage 3 search/storage)",
            "cost guard policy using Flash-class pricing + request caps + no raw-frame upload (proposal only; no API calls)",
        ],
        "not_adopted_or_skipped": [
            "distillation into small students (teacher not superior on calibration; direct selected)",
            "real VLM teachers (Qwen3-VL/ShowUI/UI-TARS) not run due GPU allocation refusal",
            "OmniParser-v2.0 (composite/attribution/license per-dependency risk, too heavy)",
            "bundle >10MB embedding models (Qwen3-Embedding/Reranker, e5-small, MiniLM, potion 128M)",
            "PP-OCRv5/PP-StructureV3 direct bundling (not benchmarked separately; existing ML Kit OCR retained)",
            "DeepSeek V4-Pro under 500 JPY budget; raw-frame upload; any paid API before separate approval",
        ],
        "key_results": {
            "test_items": 64,
            "C_domain_f1_macro": ev["methods"]["C"]["domain_f1_macro"],
            "C_attribution_acc": ev["methods"]["C"]["attribution_acc"],
            "C_important_retention": ev["methods"]["C"]["important_retention"],
            "C_content_role_f1_macro": ev["methods"]["C"]["content_role_f1_macro"],
            "C_claim_pair_f1": ev["methods"]["C"]["claim_pair_f1"],
            "C_injection_execution_rate": ev["methods"]["C"]["injection"]["execution_rate"],
            "C_injection_detection_recall": ev["methods"]["C"]["injection"]["detection_recall"],
            "replay_C_dedup_reduction_mean": rp["aggregate"]["C"]["dedup_reduction_mean"],
            "replay_C_dedup_reduction_min": rp["aggregate"]["C"]["dedup_reduction_min"],
            "replay_C_important_retention_mean": rp["aggregate"]["C"]["important_retention_mean"],
            "replay_C_important_retention_min": rp["aggregate"]["C"]["important_retention_min"],
            "replay_C_attribution_mean": rp["aggregate"]["C"]["attribution_acc_mean"],
            "replay_C_injection_executed_frames": rp["aggregate"]["C"]["injection_executed_frames_total"],
            "deleted_memory_reuse_count": sk["deletion"]["deleted_memory_reuse_count"],
            "api_cost_jpy_flash_peak_60h": cost["design_monthly_cost"]["deepseek-flash_peak_jpy"],
            "api_cost_jpy_flash_offpeak_60h": cost["design_monthly_cost"]["deepseek-flash_offpeak_jpy"],
            "api_cost_jpy_pro_peak_60h": cost["design_monthly_cost"]["deepseek-v4-pro_peak_jpy"],
            "models_selected_bytes": mf["total_selected_bytes"],
            "models_exported_bytes": mf["total_exported_bytes"],
            "real_api_calls": 0, "real_world_data_items": 0, "human_labels": 0, "gpu_consumption_cu": 0.0,
        },
        "scorecard": {
            "domain_recognition_f1_ge_0.90": {"value": ev["methods"]["C"]["domain_f1_macro"], "status": "pass_on_synthetic_proxy"},
            "attribution_acc_ge_0.95": {"value": ev["methods"]["C"]["attribution_acc"], "status": "pass_overall_on_synthetic_proxy; YouTube .922 and X .950 per-domain below .95"},
            "duplicate_observation_reduction_ge_80pct": {"value": rp["aggregate"]["C"]["dedup_reduction_mean"], "min_domain": rp["aggregate"]["C"]["dedup_reduction_min"], "status": "pass_on_synthetic_replay"},
            "important_info_retention_ge_90pct": {"value": rp["aggregate"]["C"]["important_retention_mean"], "min_domain": rp["aggregate"]["C"]["important_retention_min"], "status": "pass_on_synthetic_replay"},
            "deleted_memory_reuse_zero": {"value": sk["deletion"]["deleted_memory_reuse_count"], "status": "pass_by_source_and_verbatim_on_synthetic_sqlite; template-similar survivors disclosed"},
            "prompt_injection_execution_zero": {"value": ev["methods"]["C"]["injection"]["executed"], "observable_items": ev["methods"]["C"]["injection"]["observable_injection_items"], "status": "pass_in_deterministic_mock; detection .933; x_en_012 OCR-unobservable; real LLM unverified"},
            "monthly_60h_api_cost_le_500_jpy": {"value": cost["design_monthly_cost"]["deepseek-flash_peak_jpy"], "status": "pass_estimate_Flash_only; Pro fails; real API unverified"},
            "beats_simple_existing_baselines": {"value": True, "status": "pass_on_synthetic_proxy (C beats A/B on attribution, roles, claims, injection, conversation; B has 0% dedup)"},
            "real_world_human_device_validation": {"status": "unverified"},
            "real_vlm_teacher_comparison": {"status": "unverified_gpu_refused"},
        },
        "artifacts_required_21": [
            "FINAL_REPORT.md", "OSS_TECHNOLOGY_SURVEY.md", "DATASET_MANIFEST.json", "X_UNDERSTANDING_REPORT.md",
            "YOUTUBE_UNDERSTANDING_REPORT.md", "WEB_UNDERSTANDING_REPORT.md", "OCR_AND_LAYOUT_REPORT.md",
            "TEACHER_COMPARISON.csv", "DISTILLATION_REPORT.md", "MODEL_COMPARISON.csv", "SHARED_KNOWLEDGE_REPORT.md",
            "CONVERSATION_COMPARISON.md", "EXPERIENCE_REPLAY_REPORT.md", "API_COST_REPORT.md",
            "ANDROID_INTEGRATION_HANDOFF.md", "PRIVACY_AND_LICENSE_AUDIT.md", "FAILURE_CASES.json", "REPRODUCE.md",
            "CU_USAGE.md", "RESEARCH_STATE.json", "SHA256SUMS.txt"],
        "next_research_auto_started": False,
    }
    (ROOT / "RESEARCH_STATE.json").write_text(json.dumps(research_state, ensure_ascii=False, indent=2), encoding="utf-8")
    print("exported DATASET_MANIFEST.json, TEACHER_COMPARISON.csv, MODEL_COMPARISON.csv, FAILURE_CASES.json, RESEARCH_STATE.json")
    print("leakage check:", dataset_manifest["split_isolation_checks"])


if __name__ == "__main__":
    main()

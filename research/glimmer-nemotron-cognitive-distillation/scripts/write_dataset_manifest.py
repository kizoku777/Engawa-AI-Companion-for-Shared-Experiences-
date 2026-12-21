#!/usr/bin/env python3
"""Generate DATASET_MANIFEST.json with hashes, splits, provenance, and leakage controls."""
from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]
PRIOR = RESEARCH_DIR / "inputs" / "prior"
PILOT = RESEARCH_DIR / "data" / "pilot"
OUT = RESEARCH_DIR / "DATASET_MANIFEST.json"


def j(p: Path, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def jl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def sha(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    prior = j(PRIOR / "PRIOR_MANIFEST.json", {})
    gman = j(PILOT / "PILOT_MANIFEST.json", {})
    nman = j(PILOT / "NEMOTRON_PILOT_MANIFEST.json", {})
    scratch = Path(os.environ.get("TEMP", "")) / "opencode" / "gl_assets"
    asset_manifest = j(scratch / "ASSET_MANIFEST.json", {})
    screen_inputs = jl(PILOT / "glimmer_screen_inputs.jsonl")
    video_inputs = jl(PILOT / "glimmer_video_inputs.jsonl")
    nem_inputs = jl(PILOT / "nemotron_inputs.jsonl")
    nem_refs = j(PILOT / "nemotron_references.json", {})

    # Verify ephemeral Stage2 image hashes when available (not committed)
    screens_meta = j(PRIOR / "stage2" / "data" / "real_screens.json", [])
    temp_shots = Path(os.environ.get("TEMP", "")) / "opencode" / "sweb2_shots"
    hash_checked = hash_ok = 0
    if temp_shots.exists():
        for s in screens_meta:
            p = temp_shots / f"{s['screen_id']}.jpg"
            if p.exists() and s.get("screenshot_sha256"):
                hash_checked += 1
                if sha(p) == s["screenshot_sha256"]:
                    hash_ok += 1

    axes = Counter((x["axis"], x["split"]) for x in nem_inputs)
    manifest = {
        "schema": "engawa_glimmer_nemotron_dataset_manifest_v1",
        "created": "2026-12-21",
        "research_branch": "research/glimmer-nemotron-cognitive-distillation",
        "base_main_commit": "3a5ba662379c3416055045b61f1ace25aedaa0bc",
        "prior_inputs_manifest": "inputs/prior/PRIOR_MANIFEST.json",
        "prior_source_commits": (prior.get("sources") if prior else {}),
        "n_prior_frozen_files": len(prior.get("files", [])) if prior else 0,
        "teachers": {
            "glimmer": {
                "model_id": "meta-models/Muse-Glimmer-1.5-30B",
                "revision": "4bc2b4050e6e7ea0d989131dbe55d7eb5b1a72aa",
                "runtime_variant": "meta-models/Muse-Glimmer-1.5-30B-GGUF (INT4 Q4_K + mmproj, revision 916bf4e6737f6e99751310a7d4c569f21da516aa) for A100 40GB",
                "license": "Apache-2.0 + Muse Glimmer Usage Policy",
                "weights_committed": False,
            },
            "nemotron": {
                "model_id": "nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16",
                "revision": "cb83b363e8cbef0b2345a5f656eee0c5fc820146",
                "precision": "BF16",
                "license": "OpenMDW-1.1",
                "weights_committed": False,
            },
        },
        "datasets": {
            "stage2_real_screens_test79": {
                "source": "Stage 2 commit 57f0497 (real_screens.json + reference_screens.json + real_eval.json)",
                "n_screens_total": 302,
                "n_test": 79,
                "test_categories": dict(Counter(x["category"] for x in screen_inputs if x["split"] == "test")),
                "test_languages": dict(Counter(x["language"] for x in screen_inputs if x["split"] == "test")),
                "splits": dict(Counter(x["split"] for x in screen_inputs)),
                "label_provenance": "DOM/AX-derived weak reference (human GT=0)",
                "images": {
                    "committed_allowed_wikipedia_57": "inputs/prior/stage2/fixtures/real_screens_allowed/ (CC BY-SA 4.0 with ATTRIBUTION.md)",
                    "ephemeral_local_302": "not committed; reused only from prior research temp fixture during evaluation. Hashes verified when available.",
                    "ephemeral_hash_checked": hash_checked,
                    "ephemeral_hash_ok": hash_ok,
                },
                "pilot_input_file": "data/pilot/glimmer_screen_inputs.jsonl",
                "pilot_input_sha256": sha(PILOT / "glimmer_screen_inputs.jsonl"),
                "pilot_reference_file": "data/pilot/glimmer_screen_references.json",
                "pilot_reference_sha256": sha(PILOT / "glimmer_screen_references.json"),
            },
            "stage15_video_test_two_videos": {
                "source": "Stage 15 commit 11d09f2; test-split videos 4-H_and_NASA (63.3s) and SpaceToGround (97.1s)",
                "n_items": len(video_inputs),
                "counts_by_task": dict(Counter(x["subtask"] for x in video_inputs)),
                "pilot_core_n": gman.get("video", {}).get("pilot_core_n"),
                "label_provenance": "ASR timestamp + keyframe-caption programmatic weak reference (human GT=0)",
                "raw_media": {
                    "committed": False,
                    "license": "Public Domain Mark / CC0 (NASA via Archive.org)",
                    "local_asset_manifest": asset_manifest if asset_manifest else "not present in this environment (re-download via scripts/prepare_pilot_assets.py)",
                },
                "pilot_input_file": "data/pilot/glimmer_video_inputs.jsonl",
                "pilot_input_sha256": sha(PILOT / "glimmer_video_inputs.jsonl"),
                "pilot_reference_file": "data/pilot/glimmer_video_references.json",
                "pilot_reference_sha256": sha(PILOT / "glimmer_video_references.json"),
                "future_blind_assertion": "all frame_seconds and transcript segment starts <= cutoff; no future media/keyframe captions/gold in inputs",
            },
            "stage15_sns_web_corpora": {
                "source": "Stage 15 commit 11d09f2; frozen inputs/prior/stage15/data/{sns,web}_corpus.json + benchmarks",
                "n_sns_screens": 127,
                "n_web_screens": 73,
                "label_provenance": "DOM-derived weak references; human GT=0",
                "use": "Stage 15 fact/abstain pilot subset (32 items: 8 answerable + 8 unanswerable sampled per SNS/Web domain; pre-registered hash ordering)",
            },
            "stage12_humor": {
                "source": "Stage 12 commit 481528d; authored authored eval 360 / train 1200",
                "n_eval": 360,
                "n_train": 1200,
                "label_provenance": "authored synthetic scenario labels (not human funniness GT); eval never used for fitting teacher/student",
                "pilot_input_file": "data/pilot/nemotron_inputs.jsonl (humor_reaction & body_animation subsets)",
                "pilot_split": {"humor_reaction": {"calib": 120, "test": 240}, "body_animation": {"calib": 20, "test": 40}},
                "matched_prior_baselines": "data/baselines/stage12_eval_per_item.json (recomputed CPU from frozen Stage 12 code; no new teacher)",
            },
            "authored_decision_probes": {
                "description": "Deterministic synthetic protocol probes for memory_action/reflection_action/fact_status/api_route/context_action/emotion_animation; authored references, not human/natural data",
                "counts_by_axis_split": {f"{a}:{s}": c for (a, s), c in sorted(axes.items())},
                "nemotron_input_sha256": sha(PILOT / "nemotron_inputs.jsonl"),
                "nemotron_reference_sha256": sha(PILOT / "nemotron_references.json"),
                "references_have_expected": len(nem_refs),
                "optional_body_train_supervision_pool": {
                    "n": len(jl(PILOT / "nemotron_body_train_inputs.jsonl")) if (PILOT / "nemotron_body_train_inputs.jsonl").exists() else 0,
                    "note": "Stage 12 train 1200 body-animation teacher-supervision pool; not executed unless pre-registered body eligibility threshold is met.",
                },
            },
        },
        "leakage_controls": [
            "Separate *_inputs.jsonl (teacher-visible) and *_references.json (evaluator-only).",
            "Teacher prompts never include reference_text/important_lines/gold tokens/labels or labels from prior eval.",
            "Video context strictly future-blind: frames t<=cutoff and subtitles start<=cutoff; no future captions.",
            "Screen teacher never fitted on any split; existing Stage 2 train/calib/test split preserved (test=79).",
            "Nemotron calib/test split fixed by pre-registered hash before inference; teacher zero-shot.",
            "Teacher outputs are distillation targets/diagnostics, never ground-truth labels for final evaluation; all evaluation references are prior weak/authored references (human GT=0).",
            "Personal screens, DRM/paid content, and new login-gated captures are excluded; all media/data is prior public/CC or authored synthetic.",
        ],
        "pilot_execution": {
            "status": "completed_on_L4_24GB_2026-12-21",
            "compute": {"gpu": "NVIDIA L4 23.66GB", "cu_consumed": 2.93, "balance_after": 71.46, "paid_api_calls": 0},
            "nemotron": {"n_items": 538, "accuracy": "results/nemotron/accuracy_predictions.jsonl", "throughput": "results/nemotron/throughput_predictions.jsonl", "eval": "results/nemotron/eval_summary.json", "errors": 0},
            "glimmer_screen": {"n_items": 79, "predictions": "results/glimmer/screen_predictions.jsonl", "eval": "results/glimmer/screen_eval.json", "parsed": 79, "parse_errors": 0},
            "glimmer_video": {"n_items_core": 36, "predictions": "results/glimmer/video_core_predictions.jsonl", "eval": "results/glimmer/video_eval.json", "parsed": 33, "parse_errors": 3},
            "glimmer_vision_only_ablation": "incomplete_output_not_retrieved (partial log logs/l4_pilot/glimmer_vision_only.log)",
            "adopted_students": 0,
            "notes": "Inputs/references remain frozen as built in P0; teacher outputs are stored separately and never used as ground-truth labels.",
        },
        "outputs_location": {
            "teacher_outputs": "results/",
            "evaluation_vectors": "results/ and results/nemotron/predictions_eval.csv",
            "candidate_students": "models/ (none: pre-registered teacher superiority precondition not met; 0 bytes)",
            "raw_teacher_weights": "not stored in repo",
        },
    }
    OUT.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT, "hash_checked", hash_checked, "hash_ok", hash_ok)


if __name__ == "__main__":
    main()

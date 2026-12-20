"""Build DATASET_MANIFEST.json for Stage 10.6 from measured stats and hashes of data/eval artifacts."""
from __future__ import annotations
import hashlib, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def lj(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def describe(rel: str) -> str:
    d = {
        "inputs/semantic_events_v2.json": "Tier 1 analyst_semantic (147) + Tier 2 ocr_proxy (718) events + 164 negatives with title-level splits and evidence references; no raw frames",
        "fixtures/teacher_windows_v2.npz": "294 teacher/eval windows: meta_json, frames_jpeg[294,4], frame_now_hi_jpeg[294]; no labels in prompts; research-only (underlying public video licenses)",
        "fixtures/teacher_subsets_v2.json": "Deterministic stratified GPU budget subsets: mode42 (42 windows, 2B modes A-G), model30 (30 windows, nested, 4B/8B/InternVL)",
        "results/dataset_v2_stats.json": "Dataset v2 counts, splits, label tiers, leakage controls",
        "results/teacher_windows_v2_stats.json": "Teacher window counts by source/split/tier/importance and selection policy",
        "results/v2_window_rows.json": "Per-window cheap features (A/B/F, C/D/G frozen, OCR cues) for 294 windows; no images",
        "results/v2_window_eval.json": "Same-window baselines and supervised CPU student candidates (train fit, val threshold, final_test report-only)",
        "results/feature_teacher_eval.json": "CPU feature-teacher evaluation (DINOv2-small, SigLIP2-base) on 294 windows; weights not committed",
        "results/ocr_multilingual.json": "Synthetic multilingual OCR benchmark (180 frames EN/JA/ZH; WinOCR EN-only + RapidOCR ch+en)",
        "results/ocr_multilingual_winocr.json": "Raw WinOCR per-frame results for the synthetic multilingual benchmark",
        "results/cascade_eval.json": "Five-layer cascade CPU evaluation: L2 trigger budgets, L4 state machine, L5 mock cloud proposals (0 API calls)",
        "results/longrun_cascade_results.json": "15/30/60/120-min virtual synthetic stream evaluation (Stage 10 baseline vs 10.6 cascade; mock OCR/cloud/memory)",
        "results/teacher_v2_scored.json": "VLM teacher scoring summary; status measured or PENDING_GPU_ALLOCATION with reason",
    }
    return d.get(rel.replace("\\", "/"), "")


def main():
    ds = lj(ROOT / "results" / "dataset_v2_stats.json")
    tw = lj(ROOT / "results" / "teacher_windows_v2_stats.json")
    subs = lj(ROOT / "fixtures" / "teacher_subsets_v2.json")
    scored = lj(ROOT / "results" / "teacher_v2_scored.json")
    files = []
    for sub in ("inputs", "fixtures", "results", "scripts", "tests"):
        d = ROOT / sub
        if not d.exists():
            continue
        for p in sorted(d.rglob("*")):
            if not p.is_file() or "__pycache__" in p.parts or p.suffix in (".pyc", ".log", ".jsonl"):
                continue
            rel = p.relative_to(ROOT).as_posix()
            files.append({"path": rel, "kind": sub, "bytes": p.stat().st_size, "sha256": sha(p), "description": describe(rel)})
    manifest = {
        "schema": "engawa-stage10.6-dataset-manifest-v1",
        "created": "2026-12-20",
        "branch": "research/stage10.6-semantic-game-distillation",
        "base_commit": "cef05dd1ad78044e6cbfd86e3f44c5fe0549f2c1",
        "repo": "https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-",
        "paid_api_calls": 0,
        "dataset_v2": {
            "n_events_total": ds["n_events_total"], "n_semantic_events": ds["n_semantic_events"], "n_ocr_proxy_events": ds["n_ocr_proxy_events"],
            "n_negatives": ds["n_negatives"], "semantic_by_type": ds["semantic_by_type"], "semantic_by_split": ds["semantic_by_split"],
            "proxy_by_split": ds["proxy_by_split"], "events_total_by_split": ds["events_total_by_split"], "negatives_by_split": ds["negatives_by_split"],
            "title_splits": ds["title_splits"], "label_tiers": ds["label_tiers"], "leakage_controls": ds["leakage_controls"],
            "label_provenance": {
                "analyst_semantic": "Stage 10.5 146 analyst/OCR-assisted evidence-grounded events + 1 new low-time warning (Red Eclipse t=64); NOT human crowd/expert GT; NOT teacher labels",
                "ocr_proxy": "automatic OCR numeric-token-change proxy events; NOT human or teacher GT",
                "synthetic_exact": "Stage 10 simulator overlays (teacher fixture only; never counted as real-game GT)",
                "stage10_natural_proxy": "Stage 10 natural-proxy fixture windows (teacher fixture only)",
                "vlm_teacher_outputs": "if present in results/teacher_v2_*: generated pseudo-labels, NOT human GT; metadata only in repo (JSON), raw frames not committed"
            },
            "genre_coverage_note": "FPS/action-platformer/racing/RTS/strategy-artillery/puzzle/sandbox/rhythm covered; no real RPG/grand-strategy/simulation event titles added in Stage 10.6",
            "human_gt": False
        },
        "teacher_windows_v2": {**{k: tw[k] for k in ("n_windows", "by_source", "by_split", "by_important", "by_tier", "selection", "prompt_no_leakage")}, "bytes": (ROOT / "fixtures" / "teacher_windows_v2.npz").stat().st_size},
        "teacher_subsets_v2": {k: {"n": v["n"], "description": v["description"]} for k, v in subs.items() if isinstance(v, dict) and "window_ids" in v},
        "teacher_scoring_status": {"status": scored.get("status"), "n_measured_runs": scored.get("n_measured_runs"), "pending_reason": scored.get("pending_reason")},
        "files": files,
        "n_files": len(files),
        "weights_committed": [],
        "raw_videos_committed": [],
        "notes": "All heavy weights/teacher outputs remain in local caches or Colab session only; no raw gameplay video committed; derived compact fixture/rows carry underlying public video licenses (see LICENSE_AUDIT.md). SHA256SUMS.txt covers all committed Stage 10.6 files including docs and this manifest."
    }
    S.sj(ROOT / "DATASET_MANIFEST.json", manifest)
    print("wrote DATASET_MANIFEST.json files", len(files), "status", scored.get("status"))


if __name__ == "__main__":
    main()

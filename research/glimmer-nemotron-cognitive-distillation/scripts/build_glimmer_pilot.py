#!/usr/bin/env python3
"""Build leakage-separated Glimmer pilot inputs and hidden reference files.

Outputs (data/pilot/):
  glimmer_screen_inputs.jsonl      inputs only (no reference labels); all 302 Stage 2 screens
  glimmer_screen_references.json   DOM-derived weak references keyed by item_id
  glimmer_video_inputs.jsonl       inputs only; Stage 15 test items of the two shortest NASA test videos
  glimmer_video_references.json    weak references keyed by item_id
  PILOT_MANIFEST.json              provenance, counts, split assertions, pre-registration notes

No teacher outputs are read here.  Reference labels are frozen prior weak labels (DOM-derived
or ASR/keyframe-derived) and are never passed into teacher prompts.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]
PRIOR = RESEARCH_DIR / "inputs" / "prior"
OUT = RESEARCH_DIR / "data" / "pilot"
VIDEO_IDS = ["4-H_and_NASA", "SpaceToGround"]


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def order_dom_lines(dom: dict, cap: int = 120) -> list[str]:
    lines = (dom or {}).get("lines") or []
    rows = []
    for i, l in enumerate(lines):
        if not isinstance(l, dict):
            continue
        t = str(l.get("text") or "").strip()
        if not t:
            continue
        bb = l.get("bbox") or [0, 0, 0, 0]
        try:
            y, x = float(bb[1]), float(bb[0])
        except Exception:
            y, x = 0.0, 0.0
        rows.append((y, x, i, t))
    rows.sort()
    out = [t for _, _, _, t in rows[:cap]]
    return out


def build_screen() -> tuple[list[dict], dict, dict]:
    screens = load(PRIOR / "stage2" / "data" / "real_screens.json")
    refs = load(PRIOR / "stage2" / "data" / "reference_screens.json")
    inputs, references = [], {}
    for s in screens:
        sid = s["screen_id"]
        ref = refs[sid]
        ax_lines = order_dom_lines(s.get("dom") or {}, cap=120)
        # Input-visible text: DOM/AX proxy lines captured with the screen (no gold fields).
        visible_text = "\n".join(ax_lines)
        item_id = f"screen:{sid}"
        inputs.append({
            "item_id": item_id,
            "task": "screen_understanding",
            "split": s["split"],
            "category": s["category"],
            "language": s["language"],
            "source_kind": s["source_kind"],
            "screen_id": sid,
            "image_key": f"{sid}.jpg",
            "image_hint": s.get("screenshot_temp"),
            "image_sha256": s.get("screenshot_sha256"),
            "image_bytes": s.get("screenshot_bytes"),
            "visible_lines": ax_lines,
            "n_visible_lines": len(ax_lines),
            "visible_text_chars": len(visible_text),
            "url_host_hint": None,  # do not leak host/URL into teacher prompt; image + visible lines only
        })
        references[item_id] = {
            "screen_id": sid,
            "split": s["split"],
            "category": s["category"],
            "language": s["language"],
            "label_provenance": "DOM-derived weak reference from Stage 2 (not human GT)",
            "reference_category": {"x_sns": "sns", "youtube": "youtube", "web": "web", "unknown_site": "other"}[s["category"]],
            "reference_attribution": ref.get("reference_attribution"),
            "reference_attribution_type": ref.get("reference_attribution_type"),
            "reference_article_title": ref.get("reference_article_title"),
            "reference_page_title": ref.get("reference_page_title"),
            "reference_host": ref.get("reference_host"),
            "reference_important_lines": ref.get("reference_important_lines") or [],
            "reference_text": ref.get("reference_text") or "",
        }
    meta = {"n_inputs": len(inputs), "n_references": len(references)}
    return inputs, references, meta


def pick_frame_seconds(task: str, timestamp: float, cutoff: float, max_frame: int) -> list[int]:
    """Deterministic ordered frame timestamps, strictly <= cutoff (future blind)."""
    hi = max(0, min(max_frame, int(math.floor(cutoff + 1e-9))))
    if task == "visual_frame":
        t = max(0, min(hi, int(math.floor(timestamp + 1e-9))))
        return [t]
    if hi <= 0:
        return [0]
    if hi < 4:
        return list(range(hi + 1))
    # up to 4 evenly spaced frames ending at the last observable second
    pts = sorted({int(round(hi * k / 3.0)) for k in range(4)})
    return sorted(set(pts))


def build_video() -> tuple[list[dict], dict, dict]:
    corpus = load(PRIOR / "stage15" / "data" / "video_corpus.json")
    videos = {v["video_id"]: v for v in corpus["videos"]}
    bench = load(PRIOR / "stage15" / "data" / "benchmark_video.json")["items"]
    inputs, references = [], {}
    for item in bench:
        if item["split"] != "test" or item["video_id"] not in VIDEO_IDS:
            continue
        v = videos[item["video_id"]]
        cutoff = float(item["cutoff"])
        # Frames are extracted at 1 fps; last valid index <= floor(duration-1)
        max_frame = max(0, int(math.floor(float(v["duration_s"]) - 1e-3)))
        frame_secs = pick_frame_seconds(item["task"], float(item["timestamp"]), cutoff, max_frame)
        # Future-blind transcript: only segments that start before/at cutoff.
        segs = [
            {"seg_id": s["seg_id"], "start": s["start"], "end": s["end"], "text": s["text"]}
            for s in v["segments"]
            if float(s["start"]) <= cutoff + 1e-6
        ]
        options = item.get("options")
        if options is not None:
            # options are provided as part of the question in Stage 15; strip source_video field
            options = [{"id": o.get("id"), "text": o.get("text")} for o in options]
        item_id = item["qid"]
        inputs.append({
            "item_id": item_id,
            "task": "video_temporal",
            "subtask": item["task"],
            "split": "test",
            "video_id": item["video_id"],
            "video_title": v["title"],
            "language": "en",
            "query": item["query"],
            "timestamp": float(item["timestamp"]),
            "cutoff": cutoff,
            "frame_seconds": frame_secs,
            "frame_keys": [f"{item['video_id']}/t{s:04d}.jpg" for s in frame_secs],
            "transcript_segments": segs,
            "options": options,
            "uses_future_media": False,
        })
        references[item_id] = {
            "qid": item_id,
            "video_id": item["video_id"],
            "task": item["task"],
            "split": "test",
            "label_provenance": item.get("label_provenance", "Stage 15 programmatic weak reference"),
            "expected_abstain": bool(item.get("expected_abstain")) or item["task"].startswith("unanswerable"),
            "gold_evidence_ids": item.get("gold_evidence_ids") or [],
            "gold_answer_tokens": item.get("gold_answer_tokens") or [],
            "gold_answer_text": item.get("gold_answer_text") or "",
            "gold_label": item.get("gold_label"),
            "query_keywords": item.get("query_keywords"),
            "anchor_t": item.get("anchor_t"),
            "gold_relation_term": item.get("gold_relation_term"),
        }
    meta = {"n_inputs": len(inputs), "n_references": len(references)}
    return inputs, references, meta


def pilot_core_ids() -> list[str]:
    """Pre-registered pilot core subset of the 65 video items (<=3 per task/video, all visual_frame up to 3)."""
    inputs = [json.loads(l) for l in (OUT / "glimmer_video_inputs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    groups: dict[tuple[str, str], list[str]] = {}
    for x in inputs:
        groups.setdefault((x["video_id"], x["subtask"]), []).append(x["item_id"])
    selected = []
    for key in sorted(groups):
        ids = sorted(groups[key])
        selected.extend(ids[:3])
    return selected


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    screen_in, screen_ref, screen_meta = build_screen()
    video_in, video_ref, video_meta = build_video()

    def write_jsonl(path: Path, rows: list[dict]) -> None:
        path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")

    write_jsonl(OUT / "glimmer_screen_inputs.jsonl", screen_in)
    (OUT / "glimmer_screen_references.json").write_text(json.dumps(screen_ref, ensure_ascii=False, indent=2), encoding="utf-8")
    write_jsonl(OUT / "glimmer_video_inputs.jsonl", video_in)
    (OUT / "glimmer_video_references.json").write_text(json.dumps(video_ref, ensure_ascii=False, indent=2), encoding="utf-8")

    core_ids = pilot_core_ids()
    manifest = {
        "schema": "engawa_glimmer_pilot_manifest_v1",
        "created_by": "scripts/build_glimmer_pilot.py",
        "teacher_target": "meta-models/Muse-Glimmer-1.5-30B (revision 4bc2b4050e6e7ea0d989131dbe55d7eb5b1a72aa)",
        "leakage_controls": [
            "Inputs jsonl files contain no reference labels or gold fields.",
            "References json files are loaded only by the evaluator after teacher inference.",
            "Teacher prompts never include reference_text/reference_important_lines/gold_answer* fields or video_corpus keyframe captions.",
            "Video contexts mask all transcript segments after cutoff and only attach 1-fps frames at t <= cutoff.",
            "Screen train/calib/test split follows the frozen Stage 2 split (test=79); teacher is zero-shot and never fitted on any screen split.",
            "Video pilot uses only two test-split videos; no train/calib videos are evaluated or fitted.",
        ],
        "screen": {
            **screen_meta,
            "split_counts": dict(Counter(x["split"] for x in screen_in)),
            "test_counts_by_category": dict(Counter(x["category"] for x in screen_in if x["split"] == "test")),
            "test_counts_by_language": dict(Counter(x["language"] for x in screen_in if x["split"] == "test")),
            "label_provenance": "DOM-derived weak reference from Stage 2 (human GT=0)",
            "input_sha256": sha256_text((OUT / "glimmer_screen_inputs.jsonl").read_text(encoding="utf-8")),
            "reference_sha256": sha256_text((OUT / "glimmer_screen_references.json").read_text(encoding="utf-8")),
        },
        "video": {
            **video_meta,
            "videos": VIDEO_IDS,
            "counts_by_task": dict(Counter(x["subtask"] for x in video_in)),
            "label_provenance": "Stage 15 programmatic weak reference from ASR timestamps/keyframe captions (human GT=0)",
            "fallback_input": "ordered 1-fps keyframes at t<=cutoff + timestamped ASR subtitles (no native video/audio/OCR)",
            "pilot_core_n": len(core_ids),
            "pilot_core_ids": core_ids,
            "input_sha256": sha256_text((OUT / "glimmer_video_inputs.jsonl").read_text(encoding="utf-8")),
            "reference_sha256": sha256_text((OUT / "glimmer_video_references.json").read_text(encoding="utf-8")),
        },
    }
    (OUT / "PILOT_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ["screen", "video"]}, ensure_ascii=False, indent=2)[:2500])


if __name__ == "__main__":
    main()

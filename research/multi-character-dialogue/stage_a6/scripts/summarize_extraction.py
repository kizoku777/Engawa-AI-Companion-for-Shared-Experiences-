#!/usr/bin/env python3
"""Aggregate Phase 2 extraction metrics and extrapolate to larger video sets."""
from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXTRACT_FULL = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\extract_full")
MEDIA = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\media")
RESULTS = ROOT / "results"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--extract-dir", default=str(EXTRACT_FULL))
    args = ap.parse_args()
    ex = Path(args.extract_dir)
    manifest = json.loads((ROOT / "data" / "pilot_manifest.json").read_text(encoding="utf-8"))
    durations = {v["id"]: v["duration_sec"] for v in manifest["videos"]}
    rows = []
    total_video_s = total_det = total_ocr = total_sec = 0.0
    total_calls = total_utt = 0
    for s in sorted(ex.glob("*.summary.json")):
        j = json.loads(s.read_text(encoding="utf-8"))
        vid = j["id"]
        if vid not in durations:
            continue
        dur = durations[vid]
        jsonl = ex / f"{vid}.jsonl"
        utt = j.get("utterances", 0)
        # skip failed/old zero-attempt summaries if a newer summary exists? include latest by mtime
        st = j.get("subtitle_style")
        if not st:
            st = "modern" if (j.get("green_lines", 0) > 0 and j.get("pink_lines", 0) > 0) else "unknown"
        row = {
            "id": vid, "video_seconds": dur, "video_minutes": round(dur / 60.0, 2),
            "style": st,
            "detection_seconds": j.get("detection_seconds", 0.0),
            "ocr_seconds": j.get("ocr_seconds", 0.0),
            "total_seconds_single_core": j.get("total_seconds", 0.0),
            "processing_x_realtime": round(dur / max(0.1, j.get("total_seconds", 1.0)), 2),
            "ocr_calls": j.get("ocr_calls", 0),
            "utterances": utt,
            "lines_per_min": round(utt / max(1e-6, dur / 60.0), 2),
            "green_lines": j.get("green_lines", 0), "pink_lines": j.get("pink_lines", 0),
            "white_lines": j.get("white_lines", 0),
            "mean_ocr_conf": j.get("mean_ocr_conf", 0.0),
            "jsonl_bytes": jsonl.stat().st_size if jsonl.exists() else 0,
        }
        # media storage
        mb = [p.stat().st_size for p in MEDIA.glob(f"{vid}*.mp4")] + [p.stat().st_size for p in MEDIA.glob(f"{vid}*.m4a")] + [p.stat().st_size for p in MEDIA.glob(f"{vid}*.webm")]
        row["media_mb"] = round(sum(mb) / 1e6, 2)
        rows.append(row)
        total_video_s += dur
        total_det += row["detection_seconds"]
        total_ocr += row["ocr_seconds"]
        total_sec += row["total_seconds_single_core"]
        total_calls += row["ocr_calls"]
        total_utt += utt
    ok_rows = [r for r in rows if r["utterances"] > 0]
    total_video_s_ok = sum(r["video_seconds"] for r in ok_rows)
    per_min = [r["total_seconds_single_core"] / max(1e-6, r["video_minutes"]) for r in ok_rows]
    summary = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "pilot_videos": len(rows), "pilot_successful_videos": len(ok_rows),
        "pilot_video_hours": round(total_video_s / 3600.0, 2),
        "pilot_processed_hours": round(total_video_s_ok / 3600.0, 2),
        "total_detection_seconds": round(total_det, 1),
        "total_ocr_seconds": round(total_ocr, 1),
        "total_processing_seconds_sum": round(total_sec, 1),
        "total_ocr_calls": total_calls,
        "total_utterances": total_utt,
        "seconds_per_video_minute_single_worker": round(statistics.mean(per_min), 2) if per_min else 0,
        "observed_realtime_factor_single_worker": round(60.0 / statistics.mean(per_min), 2) if per_min else 0,
        "storage": {
            "media_mb_total": round(sum(r["media_mb"] for r in rows), 1),
            "jsonl_kb_total": round(sum(r["jsonl_bytes"] for r in rows) / 1000.0, 1),
            "mean_media_mb_per_video": round(statistics.mean([r["media_mb"] for r in rows]), 2) if rows else 0,
        },
        "hardware": {"extraction": "local CPU (12 threads, 14.8 GB RAM); PaddleOCR Japanese CPU; ffmpeg decode",
                     "gpu_used_extraction": 0, "cu_used_extraction": 0.0, "vram_mb": 0},
        "per_video": rows,
    }
    # linear estimates for larger sets (using successful public videos' avg duration & throughput)
    avg_min = statistics.mean([r["video_minutes"] for r in ok_rows]) if ok_rows else 0
    mean_sec_per_min = statistics.mean(per_min) if per_min else 0
    est = {}
    for name, n in [("pilot20", 20), ("small100", 100), ("medium500", 500), ("large1000", 1000), ("public856", 856)]:
        hours = avg_min * n / 60.0
        single_h = mean_sec_per_min * avg_min * n / 3600.0
        est[name] = {
            "videos": n, "video_hours": round(hours, 1),
            "single_worker_hours": round(single_h, 1),
            "six_worker_wall_hours": round(single_h / 6.0, 1),
            "media_storage_gb": round(statistics.mean([r["media_mb"] for r in rows]) * n / 1000.0, 1) if rows else 0,
            "cu_estimate": 0.0,
        }
    summary["scale_estimates_linear"] = est
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "pilot_processing_metrics.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in summary if k not in ("per_video", "scale_estimates_linear")}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

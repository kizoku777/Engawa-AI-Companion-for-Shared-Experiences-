#!/usr/bin/env python3
"""Analyze real Android 15 demo video logs (scenario_*.jsonl) and MP4 metadata.

Strictly separates evidence levels:
- gpu_seconds comes ONLY from A4-E1 Qwen/Qwen3-8B T4 replay metadata (e1_teacher.jsonl).
- lagMs / fps / dropped / heapMb come from real Android 15 execution logs.
"""

from __future__ import annotations

import csv
import json
import os
import re
import statistics
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

LOG_DIR = Path(r"C:\Users\junca\.gemini\antigravity\scratch\engawa-android-demo-videos\logs")
RAW_DIR = Path(r"C:\Users\junca\.gemini\antigravity\scratch\engawa-android-demo-videos\raw")
EDITED_DIR = Path(r"C:\Users\junca\.gemini\antigravity\scratch\engawa-android-demo-videos\edited")
OUT_DIR = Path(__file__).resolve().parent.parent / "metrics"

SCENARIO_META = {
    "A": ("Solo game commentary (3m)", "scripted_android_real_psd", 180, ["A_solo_game_commentary_3min.mp4"]),
    "B": ("Duo game commentary + GPU replay (5m)", "gpu_replay_qwen3_8b_t4_plus_scripted_android", 300, ["B_part1_duo_game_commentary.mp4", "B_part2_duo_game_commentary.mp4"]),
    "C": ("User participation & interruption (3m)", "scripted_android_real_lookahead_discard", 180, ["C_user_interruption_3min.mp4"]),
    "D": ("Sudden game twists & rapid reaction (2m)", "scripted_android_real_psd", 120, ["D_sudden_twists_2min.mp4"]),
    "E": ("Daily cozy chat (3m)", "scripted_android_real_psd", 180, ["E_daily_chat_3min.mp4"]),
    "F": ("Old(A) vs New(E) live split (2m)", "live_comparison_same_input_android", 120, ["F_old_vs_new_comparison_2min.mp4"]),
    "G": ("Animation solo idle & transitions (60s)", "android_real_render_anim_audit", 60, ["G_anim_solo_idle_60s.mp4"]),
    "H": ("Animation duo opposite emotions (60s)", "android_real_render_anim_audit", 60, ["H_anim_duo_independent_60s.mp4"]),
    "I": ("Animation duo banter & sync (120s)", "android_real_render_anim_audit", 120, ["I_anim_duo_banter_sync_120s.mp4"]),
}

CONTRADICTION_RULES = [
    ("joy_on_distress", lambda occ, text, preset: preset in {"big_smile", "sparkle_excited", "blush_happy"} and any(w in text for w in ("悲しい", "辛い", "つらい", "ごめん", "ショック", "負けた", "やられた", "嬉しくない"))),
    ("smile_on_negated_joy", lambda occ, text, preset: preset in {"big_smile", "sparkle_excited", "small_smile"} and any(w in text for w in ("嬉しくない", "楽しくない", "笑えない"))),
    ("anger_on_calm", lambda occ, text, preset: preset == "angry_shout" and occ in {"neutral", "sadness", "joy"}),
]


def percentile(vals: list[float], p: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    k = (len(s) - 1) * p
    f = int(k)
    c = min(f + 1, len(s) - 1)
    if f == c:
        return round(s[f], 3)
    return round(s[f] + (s[c] - s[f]) * (k - f), 3)


def probe_mp4(path: Path, ffmpeg_exe: str) -> dict[str, Any]:
    if not path.is_file():
        return {"exists": False, "path": str(path)}
    proc = subprocess.run([ffmpeg_exe, "-i", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    stderr = proc.stderr
    dur_m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
    dur_s = round(int(dur_m.group(1)) * 3600 + int(dur_m.group(2)) * 60 + float(dur_m.group(3)), 2) if dur_m else None
    vid_m = re.search(r"Video:.*?(\d{3,4})x(\d{3,4}).*?(\d+(?:\.\d+)?)\s*fps", stderr)
    if not vid_m:
        vid_m = re.search(r"Video:.*?(\d{3,4})x(\d{3,4})", stderr)
        fps = None
    else:
        fps = float(vid_m.group(3))
    size_mb = round(path.stat().st_size / (1024 * 1024), 2)
    return {
        "exists": True,
        "file": path.name,
        "size_mb": size_mb,
        "width": int(vid_m.group(1)) if vid_m else None,
        "height": int(vid_m.group(2)) if vid_m else None,
        "fps": fps,
        "duration_sec": dur_s,
    }


def load_events(sid: str) -> list[dict[str, Any]]:
    files = [LOG_DIR / f"scenario_{sid}.jsonl"]
    if sid == "B":
        files.append(LOG_DIR / "scenario_B_p2.jsonl")
    events: list[dict[str, Any]] = []
    for f in files:
        if not f.is_file():
            continue
        with f.open("r", encoding="utf-8-sig") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return events


def analyze_scenario(sid: str, ffmpeg_exe: str) -> dict[str, Any]:
    title, evidence, target_sec, raw_files = SCENARIO_META[sid]
    events = load_events(sid)
    turns = [e for e in events if e.get("type") == "turn"]
    ai_turns = [t for t in turns if t.get("speaker") not in {"USER", "SILENCE", "EVENT"}]
    user_turns = [t for t in turns if t.get("speaker") == "USER"]
    perfs = [e for e in events if e.get("type") == "perf"]
    interrupts = [e for e in events if e.get("type") == "interrupt"]

    # Speech intervals
    at_secs = sorted(int(t["atSec"]) for t in ai_turns if "atSec" in t)
    intervals = [b - a for a, b in zip(at_secs, at_secs[1:]) if b > a]

    # GPU replay latency (ONLY non-zero gpuSeconds)
    gpu_secs = [float(t["gpuSeconds"]) for t in ai_turns if float(t.get("gpuSeconds") or 0) > 0]
    lag_ms = [float(t["lagMs"]) for t in ai_turns if "lagMs" in t]

    # Reaction lag after game events
    event_lags = [float(t["lagMs"]) for t in ai_turns if t.get("gameEvent") and "lagMs" in t]

    # Repetition rate (exact duplicate text across AI turns)
    texts = [t.get("text", "").strip() for t in ai_turns if t.get("text", "").strip()]
    dup_count = sum(c - 1 for c in Counter(texts).values() if c > 1)
    rep_rate = round(dup_count / max(1, len(texts)), 4) if texts else 0.0

    # Simple contradiction heuristic audit on chosen preset vs text/occ
    contradictions: list[dict[str, Any]] = []
    for t in ai_turns:
        txt = t.get("text", "")
        occ = t.get("occ", "neutral")
        preset = t.get("preset", "")
        for cname, fn in CONTRADICTION_RULES:
            if fn(occ, txt, preset):
                contradictions.append({"atSec": t.get("atSec"), "speaker": t.get("speaker"), "rule": cname, "preset": preset, "text": txt})

    # Performance telemetry
    fps_vals = [float(p["fps"]) for p in perfs if float(p.get("fps") or 0) > 0]
    java_heaps = [float(p["javaHeapMb"]) for p in perfs if "javaHeapMb" in p]
    native_heaps = [float(p["nativeHeapMb"]) for p in perfs if "nativeHeapMb" in p]
    max_dropped = max((int(p.get("dropped", 0)) for p in perfs), default=0)
    max_frames = max((int(p.get("frames", 0)) for p in perfs), default=0)
    total_discarded = sum(int(i.get("discarded", 0)) for i in interrupts)

    mp4s = [probe_mp4(RAW_DIR / fn, ffmpeg_exe) for fn in raw_files]
    edited_b = probe_mp4(EDITED_DIR / "B_duo_game_commentary_5min.mp4", ffmpeg_exe) if sid == "B" else None

    return {
        "scenario": sid,
        "title": title,
        "evidence_level": evidence,
        "target_duration_sec": target_sec,
        "log_events": len(events),
        "ai_turns": len(ai_turns),
        "user_turns": len(user_turns),
        "interrupt_events": len(interrupts),
        "lookahead_discarded": total_discarded,
        "gpu_replay_turns": len(gpu_secs),
        "gpu_gen_sec_p50": percentile(gpu_secs, 0.50),
        "gpu_gen_sec_p95": percentile(gpu_secs, 0.95),
        "adapter_lag_ms_p50": percentile(lag_ms, 0.50),
        "adapter_lag_ms_p95": percentile(lag_ms, 0.95),
        "event_reaction_lag_ms_p50": percentile(event_lags, 0.50),
        "speech_interval_sec_p50": percentile([float(x) for x in intervals], 0.50),
        "speech_interval_sec_p95": percentile([float(x) for x in intervals], 0.95),
        "repetition_rate": rep_rate,
        "contradiction_count": len(contradictions),
        "contradictions": contradictions,
        "avg_fps": round(statistics.mean(fps_vals), 2) if fps_vals else None,
        "min_fps": round(min(fps_vals), 2) if fps_vals else None,
        "total_frames_last": max_frames,
        "dropped_frames_last": max_dropped,
        "java_heap_mb_avg": round(statistics.mean(java_heaps), 2) if java_heaps else None,
        "java_heap_mb_max": round(max(java_heaps), 2) if java_heaps else None,
        "native_heap_mb_avg": round(statistics.mean(native_heaps), 2) if native_heaps else None,
        "native_heap_mb_max": round(max(native_heaps), 2) if native_heaps else None,
        "raw_mp4s": mp4s,
        "edited_concat_mp4": edited_b,
        "unique_presets_used": sorted({t.get("preset", "") for t in ai_turns if t.get("preset")}),
    }


def main() -> int:
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        ffmpeg_exe = "ffmpeg"

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = [analyze_scenario(sid, ffmpeg_exe) for sid in SCENARIO_META]
    summary = {
        "device": "Android 15 (API 35) x86_64 Emulator EngawaP17 (1080x2400, swiftshader_indirect)",
        "scenarios": rows,
        "totals": {
            "ai_turns": sum(r["ai_turns"] for r in rows),
            "user_turns": sum(r["user_turns"] for r in rows),
            "lookahead_discarded": sum(r["lookahead_discarded"] for r in rows),
            "contradictions": sum(r["contradiction_count"] for r in rows),
            "gpu_replay_turns": sum(r["gpu_replay_turns"] for r in rows),
            "raw_mp4_size_mb": round(sum(m.get("size_mb", 0) for r in rows for m in r["raw_mp4s"] if m.get("exists")), 2),
        },
    }
    json_path = OUT_DIR / "demo_metrics_summary.json"
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    csv_path = OUT_DIR / "demo_metrics_summary.csv"
    fields = [
        "scenario", "evidence_level", "target_duration_sec", "ai_turns", "user_turns",
        "lookahead_discarded", "gpu_replay_turns", "gpu_gen_sec_p50", "gpu_gen_sec_p95",
        "adapter_lag_ms_p50", "adapter_lag_ms_p95", "speech_interval_sec_p50",
        "speech_interval_sec_p95", "repetition_rate", "contradiction_count",
        "avg_fps", "dropped_frames_last", "java_heap_mb_max", "native_heap_mb_max",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in fields})

    print(f"WROTE {json_path}")
    print(f"WROTE {csv_path}")
    for r in rows:
        sizes = [f"{m.get('file')}={m.get('size_mb')}MB({m.get('duration_sec')}s)" for m in r["raw_mp4s"] if m.get("exists")]
        print(f"{r['scenario']}: turns={r['ai_turns']} fps={r['avg_fps']} drop={r['dropped_frames_last']} contra={r['contradiction_count']} disc={r['lookahead_discarded']} mp4={', '.join(sizes)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

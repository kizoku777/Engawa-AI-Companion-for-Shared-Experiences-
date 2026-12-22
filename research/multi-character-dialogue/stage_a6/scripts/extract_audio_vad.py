#!/usr/bin/env python3
"""Supplemental speech-interval detection (energy VAD) from the downloaded audio.

The primary timing is on-screen subtitle display time. This optional pass
measures actual audible speech intervals so display time and speech time can
be distinguished and timing error reported. No ASR model or paid API is used.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MEDIA = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\media")
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
OUT_DIR = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\extract_full\audio")


def find_audio(vid: str) -> Path | None:
    for pat in (f"{vid}*.m4a", f"{vid}*.audio.webm", f"{vid}*.webm"):
        hits = sorted(MEDIA.glob(pat))
        if hits:
            return hits[0]
    return None


def decode_energy(path: Path, sr: int = 16000, hop_ms: int = 20):
    cmd = [FFMPEG, "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "s16le", "pipe:1"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    hop = int(sr * hop_ms / 1000)
    vals = []
    buf = b""
    while True:
        chunk = p.stdout.read(hop * 2 * 50)
        if not chunk:
            break
        buf += chunk
        while len(buf) >= hop * 2:
            a = np.frombuffer(buf[: hop * 2], dtype=np.int16).astype(np.float32) / 32768.0
            buf = buf[hop * 2:]
            vals.append(float(np.sqrt(np.mean(a * a)) + 1e-9))
    p.wait()
    return np.array(vals, dtype=np.float32), hop_ms


def vad_segments(energy: np.ndarray, hop_ms: int):
    if len(energy) < 5:
        return []
    db = 20.0 * np.log10(energy + 1e-9)
    noise = float(np.percentile(db, 20))
    peak = float(np.percentile(db, 95))
    if peak - noise < 6.0:
        return []
    hi = noise + max(6.0, 0.35 * (peak - noise))
    lo = noise + max(3.0, 0.18 * (peak - noise))
    active = False
    start = 0
    segs = []
    quiet_run = 0
    for i, v in enumerate(db):
        if not active:
            if v >= hi:
                # require 2 of following 3 frames above lo
                active = True
                start = i
                quiet_run = 0
        else:
            if v < lo:
                quiet_run += 1
                if quiet_run >= 4:
                    end = i - quiet_run + 1
                    if end > start:
                        segs.append([start * hop_ms, end * hop_ms])
                    active = False
                    quiet_run = 0
            else:
                quiet_run = 0
    if active:
        segs.append([start * hop_ms, len(db) * hop_ms])
    # drop < 120 ms and merge only very short gaps (<=120 ms)
    segs = [s for s in segs if s[1] - s[0] >= 120]
    merged = []
    for s in segs:
        if merged and s[0] - merged[-1][1] <= 120:
            merged[-1][1] = s[1]
        else:
            merged.append(s)
    return merged


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="")
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "data" / "pilot_manifest.json").read_text(encoding="utf-8"))
    ids = [x.strip() for x in args.ids.split(",") if x.strip()] or [v["id"] for v in manifest["videos"]]
    for vid in ids:
        audio = find_audio(vid)
        if not audio:
            print(json.dumps({"id": vid, "status": "no_audio"}, ensure_ascii=False))
            continue
        energy, hop = decode_energy(audio)
        segs = vad_segments(energy, hop)
        res = {
            "id": vid, "audio": audio.name, "duration_ms": int(len(energy) * hop),
            "speech_segments_ms": segs, "speech_total_ms": int(sum(e - s for s, e in segs)),
            "speech_ratio": round(sum(e - s for s, e in segs) / max(1, len(energy) * hop), 4),
            "method": "energy VAD (20ms RMS, hysteresis; BGM not separated)",
        }
        (out / f"{vid}.vad.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({k: res[k] for k in ("id", "duration_ms", "speech_ratio")} | {"segments": len(segs)}, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

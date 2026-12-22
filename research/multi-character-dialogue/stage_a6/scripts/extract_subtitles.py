#!/usr/bin/env python3
"""Stage A6 Phase 2: fast on-screen subtitle extraction with speaker color ID.

Pipeline (per video, raw media never written to the repo):
  1) ffmpeg decodes only the bottom subtitle band at 4 fps (no full-frame VLM).
  2) color-palette mask + white-halo test detects subtitle presence and speaker
     color (green vs pink/magenta), filtering game HUD/bars/background shapes.
  3) signature change detection (no OCR on unchanged frames) builds stable runs.
  4) PaddleOCR Japanese (CPU, mkldnn disabled) reads only the representative
     frame of each stable run; consecutive identical OCR runs are merged.
  5) output JSONL keeps display start/end times, speaker color, text, OCR score.

Raw transcripts/audio stay in the external media cache; only code/statistics
and derived reports are committed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

os.environ.setdefault("FLAGS_use_mkldnn", "0")

import cv2
import imageio_ffmpeg
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MEDIA = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\media")
OUT_DIR = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\extract")
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
FPS = 4.0
DW, DH = 480, 64  # detection band resolution
X_BAND = 0.82     # exclude the character avatar overlay on the right from detection
Y0, Y1 = 0.80, 0.985
K3 = np.ones((3, 3), np.uint8)
K5 = np.ones((5, 5), np.uint8)
JAPANESE_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")
OCR_DROP_RE = re.compile(r"^[\d\s:：/.,%+\-]+$")


def find_video(vid: str) -> Path:
    vids = sorted(MEDIA.glob(f"{vid}*.mp4"))
    if not vids:
        raise FileNotFoundError(vid)
    return vids[0]


def frame_boxes(text: str) -> list[tuple[int, int, int, int]]:
    return []


# ---------------------------------------------------------------- detection
def white_subtitle_mask(frame: np.ndarray):
    """Older 2021-era videos use white fill + black outline subtitles (no color speaker code)."""
    b = frame[:, :, 0].astype(np.int16)
    g = frame[:, :, 1].astype(np.int16)
    r = frame[:, :, 2].astype(np.int16)
    bh, bw = frame.shape[:2]
    white = ((r > 225) & (g > 225) & (b > 225)).astype(np.uint8)
    white = cv2.morphologyEx(white, cv2.MORPH_OPEN, K3)
    n, lab, stats, cent = cv2.connectedComponentsWithStats(white, 8)
    keep = np.zeros_like(white)
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area >= 10 and 0.16 * bh <= h <= 0.75 * bh and w <= 0.45 * bw and y >= 0.18 * bh:
            keep[lab == i] = 1
    base = int(keep.sum())
    if base < 45:
        return "none", None, 0
    dark = ((r < 80) & (g < 80) & (b < 80)).astype(np.uint8)
    near = cv2.dilate(keep, K5)
    dark_ratio = float((dark & near & (1 - keep)).sum()) / max(1, base)
    if dark_ratio < 0.18:
        return "none", None, 0
    sig = cv2.resize(keep.astype(np.float32), (96, 12), interpolation=cv2.INTER_AREA) > 0.10
    return "W", sig.reshape(-1), base


def subtitle_mask(frame: np.ndarray, style: str = "modern"):
    if style == "white":
        return white_subtitle_mask(frame)
    b = frame[:, :, 0].astype(np.int16)
    g = frame[:, :, 1].astype(np.int16)
    r = frame[:, :, 2].astype(np.int16)
    pink = ((r > 140) & (b > 110) & ((r - g) > 40) & ((b - g) > 30) & (g < 190)).astype(np.uint8)
    green = ((g > 110) & ((g - r) > 40) & ((g - b) > 40) & (r < 160) & (b < 160)).astype(np.uint8)
    pink = cv2.morphologyEx(pink, cv2.MORPH_OPEN, K3)
    green = cv2.morphologyEx(green, cv2.MORPH_OPEN, K3)
    cp, cg = int(pink.sum()), int(green.sum())
    if max(cp, cg) < 55:
        return "none", None, 0
    color = "P" if cp >= cg else "G"
    m = pink if color == "P" else green
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    keep = np.zeros_like(m)
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area >= 8 and h >= 4:
            keep[lab == i] = 1
    base = int(keep.sum())
    if base < 55:
        return "none", None, 0
    # Subtitle glyphs have a pure-white outline adjacent to the colored fill.
    # Game HUD bars/panels and title-card background shapes fail this halo test.
    b2 = frame[:, :, 0]
    g2 = frame[:, :, 1]
    r2 = frame[:, :, 2]
    white = ((r2 > 225) & (g2 > 225) & (b2 > 225)).astype(np.uint8)
    near = cv2.dilate(keep, K5)
    halo = int((white & near & (1 - keep)).sum())
    if halo / max(1, base) < 0.10:
        return "none", None, 0
    sig = cv2.resize(keep.astype(np.float32), (96, 12), interpolation=cv2.INTER_AREA) > 0.10
    return color, sig.reshape(-1), base


def tight_subtitle_crop(frame: np.ndarray, color: str) -> np.ndarray:
    """Crop the OCR image to the detected subtitle glyph row, excluding HUD/avatar junk."""
    if frame is None or frame.size == 0:
        return frame
    bh, bw = frame.shape[:2]
    b = frame[:, :, 0].astype(np.int16)
    g = frame[:, :, 1].astype(np.int16)
    r = frame[:, :, 2].astype(np.int16)
    if color == "W":
        m = ((r > 225) & (g > 225) & (b > 225)).astype(np.uint8)
    elif color == "P":
        m = ((r > 140) & (b > 110) & ((r - g) > 40) & ((b - g) > 30) & (g < 190)).astype(np.uint8)
    else:
        m = ((g > 110) & ((g - r) > 40) & ((g - b) > 40) & (r < 160) & (b < 160)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, K3)
    # glyph-sized components only; avatar body/background shapes are excluded
    n, lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
    good = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area >= 8 and 0.018 * bh <= h <= 0.70 * bh and w <= 0.45 * bw:
            good.append((i, x, y, w, h, area, float(cent[i][1])))
    if not good:
        return frame
    # choose the dominant horizontal row (subtitle line) by total mask area
    bins = {}
    for item in good:
        key = int(item[6] // max(4.0, 0.06 * bh))
        bins[key] = bins.get(key, 0) + item[5]
    best = max(bins.items(), key=lambda kv: kv[1])[0]
    seed = [it for it in good if int(it[6] // max(4.0, 0.06 * bh)) == best]
    centers = sorted(it[6] for it in seed)
    row_center = centers[len(centers) // 2]
    # small kana/punctuation can sit a few pixels above/below the median glyph center
    row = [it for it in good if abs(it[6] - row_center) <= max(10.0, 0.17 * bh)]
    x0 = max(0, min(it[1] for it in row) - 16)
    x1 = min(bw, max(it[1] + it[3] for it in row) + 16)
    y0 = max(0, min(it[2] for it in row) - 10)
    y1 = min(bh, max(it[2] + it[4] for it in row) + 10)
    if x1 - x0 < 12 or y1 - y0 < 10:
        return frame
    return frame[y0:y1, x0:x1].copy()


def sig_diff(a, b) -> float:
    if a is None or b is None:
        return 1.0
    union = int(np.logical_or(a, b).sum())
    if union == 0:
        return 0.0
    return float(np.logical_xor(a, b).sum() / union)


def detect_runs(vpath: Path, max_sec: float | None, style: str = "modern"):
    cap = cv2.VideoCapture(str(vpath))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.release()
    bw = w - (w % 2)
    bh = max(2, int(h * (Y1 - Y0)) // 2 * 2)
    by = int(h * Y0) // 2 * 2
    # Central detection ROI avoids character avatars on either side (left or right depending on era).
    ix0, ix1 = int(bw * 0.18), int(bw * 0.82)
    # Keep the full-resolution subtitle band in the pipe so the representative
    # frame of each detected run can be OCR'd without imprecise seeking.
    vf = f"fps={FPS},crop={bw}:{bh}:0:{by}"
    cmd = [FFMPEG, "-v", "error", "-i", str(vpath)]
    if max_sec:
        cmd += ["-t", str(max_sec)]
    cmd += ["-vf", vf, "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    nbytes = bw * bh * 3
    runs = []
    cur = None
    idx = 0
    samples = 0

    def close(run):
        if run is None:
            return
        run["end"] = round(run["last_t"] + 1.0 / FPS, 3)
        run["n"] = run["count"]
        run["sig"] = run.pop("ref")
        runs.append(run)

    while True:
        buf = proc.stdout.read(nbytes)
        if len(buf) < nbytes:
            break
        full = np.frombuffer(buf, np.uint8).reshape(bh, bw, 3)
        color, sig, area = subtitle_mask(full[:, ix0:ix1], style)
        t = idx / FPS
        samples += 1
        if color == "none":
            close(cur)
            cur = None
        else:
            if cur is not None and color == cur["color"] and sig_diff(cur["ref"], sig) < 0.32:
                cur["last_t"] = t
                cur["count"] += 1
                if cur["count"] == 2:
                    cur["frame"] = full.copy()
            else:
                close(cur)
                cur = {"start": round(t, 3), "last_t": t, "color": color, "ref": sig.copy(),
                       "count": 1, "area": area, "t_ms": int(round(t * 1000)), "frame": full.copy()}
        idx += 1
    close(cur)
    proc.wait()
    # keep runs with at least two 4-fps samples; merge tiny gaps of same color/shape
    kept = [r for r in runs if r["count"] >= 2 and r["end"] - r["start"] >= 0.4]
    merged = []
    for r in kept:
        if merged:
            p = merged[-1]
            gap = r["start"] - p["end"]
            if p["color"] == r["color"] and gap <= 0.30 and sig_diff(p["sig"], r["sig"]) < 0.22:
                p["end"] = r["end"]
                p["last_t"] = r["last_t"]
                p["count"] += r["count"]
                p["t_ms"] = int(((p["start"] + p["end"]) / 2) * 1000)
                if p.get("frame") is None:
                    p["frame"] = r.get("frame")
                continue
        merged.append(dict(r))
    return merged, {"width": w, "height": h, "fps": round(fps, 3), "duration_sec": round(h * 0 + max_sec, 3) if max_sec else None,
                    "samples": samples, "raw_runs": len(runs), "merged_runs": len(merged), "style": style}


# ---------------------------------------------------------------- OCR
class Ocr:
    def __init__(self):
        from paddleocr import PaddleOCR  # lazy import
        self.engine = PaddleOCR(lang="japan", use_doc_orientation_classify=False, use_doc_unwarping=False,
                                use_textline_orientation=False, device="cpu", enable_mkldnn=False)

    def read(self, crop: np.ndarray) -> tuple[str, float]:
        try:
            res = list(self.engine.predict(crop))
        except Exception:
            return "", 0.0
        texts, scores = [], []
        for r in res:
            for t, s in zip(r.get("rec_texts", []), r.get("rec_scores", [])):
                if t:
                    texts.append(str(t))
                    scores.append(float(s))
        if not texts:
            return "", 0.0
        text = "".join(texts)
        return text, sum(scores) / len(scores)


def repair_ocr(text: str) -> str:
    """Conservative OCR repair for frequent Paddle Japanese confusions."""
    s = unicodedata.normalize("NFKC", text or "").strip()
    s = re.sub(r"\s+", " ", s)
    # Typographic over-normalization: restore common Japanese punctuation width.
    s = s.replace("!", "！").replace("?", "？")
    return s


def valid_text(text: str, conf: float) -> bool:
    if not text or conf < 0.55:
        return False
    jp = len(JAPANESE_RE.findall(text))
    if jp < 2:
        return False
    if OCR_DROP_RE.match(text):
        return False
    return True


def extract_video(vid: str, max_sec: float | None = None, no_ocr: bool = False,
                  ocr: Ocr | None = None) -> tuple[list[dict], dict]:
    t0 = time.time()
    vpath = find_video(vid)
    # Auto-detect the subtitle style from a short probe: most videos are color-coded
    # (green/pink fill + white outline); 2021-era videos are white fill + black outline.
    probe_sec = 45.0 if max_sec is None else min(45.0, max_sec)
    probe_runs, _ = detect_runs(vpath, probe_sec, "modern")
    style = "modern" if len(probe_runs) >= 2 else "white"
    runs, det_stats = detect_runs(vpath, max_sec, style)
    if style == "white" and len(runs) == 0 and probe_runs:
        style = "modern"
        runs, det_stats = detect_runs(vpath, max_sec, style)
    det_seconds = time.time() - t0
    utterances = []
    ocr_calls = 0
    ocr_cache: dict[bytes, tuple[str, float]] = {}
    t_ocr = time.time()
    if not no_ocr and ocr is None:
        ocr = Ocr()
    if not no_ocr:
        for run in runs:
            sig_bytes = np.packbits(run["sig"]).tobytes()
            cached = ocr_cache.get(sig_bytes)
            if cached is None:
                im = run.get("frame")
                if im is None:
                    continue
                raw_text, conf = ocr.read(tight_subtitle_crop(im, run["color"]))
                cached = (repair_ocr(raw_text), conf)
                ocr_cache[sig_bytes] = cached
                ocr_calls += 1
            text, conf = cached
            if not valid_text(text, conf):
                continue
            # merge consecutive identical OCR text even if a jitter gap split runs
            if utterances and utterances[-1]["text"] == text and utterances[-1]["speaker_color"] == run["color"] \
                    and run["start"] - utterances[-1]["end_s"] <= 0.75:
                utterances[-1]["end_s"] = round(run["end"], 3)
                utterances[-1]["end_ms"] = int(round(run["end"] * 1000))
                utterances[-1]["display_duration_ms"] = int(round((utterances[-1]["end_s"] - utterances[-1]["start_s"]) * 1000))
                continue
            utterances.append({
                "id": f"{vid}:u{len(utterances) + 1:04d}",
                "start_s": run["start"], "end_s": run["end"],
                "start_ms": int(round(run["start"] * 1000)), "end_ms": int(round(run["end"] * 1000)),
                "display_duration_ms": int(round((run["end"] - run["start"]) * 1000)),
                "speaker_color": run["color"],
                "text": text, "ocr_conf": round(float(conf), 4),
            })
    else:
        for i, run in enumerate(runs):
            utterances.append({
                "id": f"{vid}:r{i + 1:04d}", "start_s": run["start"], "end_s": run["end"],
                "start_ms": int(round(run["start"] * 1000)), "end_ms": int(round(run["end"] * 1000)),
                "display_duration_ms": int(round((run["end"] - run["start"]) * 1000)),
                "speaker_color": run["color"], "text": "", "ocr_conf": 0.0,
            })
    summary = {
        "id": vid, "video": vpath.name, "detection": det_stats,
        "detection_seconds": round(det_seconds, 2),
        "ocr_seconds": round(time.time() - t_ocr, 2),
        "ocr_calls": ocr_calls,
        "utterances": len(utterances),
        "green_lines": sum(1 for u in utterances if u["speaker_color"] == "G"),
        "pink_lines": sum(1 for u in utterances if u["speaker_color"] == "P"),
        "white_lines": sum(1 for u in utterances if u["speaker_color"] == "W"),
        "subtitle_style": style,
        "mean_ocr_conf": round(sum(u["ocr_conf"] for u in utterances) / max(1, len(utterances)), 4),
        "total_seconds": round(time.time() - t0, 2),
    }
    return utterances, summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="", help="comma separated video IDs; default all in pilot manifest")
    ap.add_argument("--max-sec", type=float, default=None)
    ap.add_argument("--no-ocr", action="store_true")
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "data" / "pilot_manifest.json").read_text(encoding="utf-8"))
    ids = [x.strip() for x in args.ids.split(",") if x.strip()] or [v["id"] for v in manifest["videos"]]
    ocr = None if args.no_ocr else Ocr()
    for vid in ids:
        vp = find_video(vid)
        if not vp:
            print("MISSING", vid, flush=True)
            continue
        t0 = time.time()
        utts, summary = extract_video(vid, args.max_sec, args.no_ocr, ocr)
        suffix = f"_head{int(args.max_sec)}" if args.max_sec else ""
        if args.no_ocr:
            suffix += "_detonly"
        (out_dir / f"{vid}{suffix}.jsonl").write_text(
            "\n".join(json.dumps(u, ensure_ascii=False) for u in utts) + ("\n" if utts else ""), encoding="utf-8")
        (out_dir / f"{vid}{suffix}.summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

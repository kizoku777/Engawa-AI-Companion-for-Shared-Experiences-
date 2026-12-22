#!/usr/bin/env python3
"""OCR low-frequency game-screen keyframes (HUD/game text) with PaddleOCR Japanese."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("FLAGS_use_mkldnn", "0")
import cv2

ROOT = Path(__file__).resolve().parent.parent
SCREEN = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\screen_events")


class Ocr:
    def __init__(self):
        from paddleocr import PaddleOCR
        self.engine = PaddleOCR(lang="japan", use_doc_orientation_classify=False, use_doc_unwarping=False,
                                use_textline_orientation=False, device="cpu", enable_mkldnn=False)

    def read(self, img):
        try:
            res = list(self.engine.predict(img))
        except Exception:
            return []
        out = []
        for r in res:
            for t, s in zip(r.get("rec_texts", []), r.get("rec_scores", [])):
                if t and float(s) >= 0.5:
                    out.append(str(t))
        return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="")
    ap.add_argument("--out-dir", default=str(SCREEN / "ocr"))
    ap.add_argument("--stride", type=int, default=8, help="OCR every Nth 15s keyframe (8 = every 2 minutes)")
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "data" / "pilot_manifest.json").read_text(encoding="utf-8"))
    ids = [x.strip() for x in args.ids.split(",") if x.strip()] or [v["id"] for v in manifest["videos"]]
    ocr = Ocr()
    for vid in ids:
        sfile = SCREEN / f"{vid}.screen.json"
        if not sfile.exists():
            print("missing screen json", vid, flush=True)
            continue
        data = json.loads(sfile.read_text(encoding="utf-8"))
        t0 = time.time()
        entries = []
        frames = SCREEN / "frames" / vid
        for k in data["keyframes"]:
            if k["index"] % max(1, args.stride) != 0 and k["index"] != data["keyframes"][-1]["index"]:
                continue
            p = frames / k["file"]
            if not p.exists():
                continue
            im = cv2.imread(str(p))
            if im is None:
                continue
            # Exclude the bottom subtitle band (y >= 80%) so the target/past subtitles
            # never leak into the game-screen HUD feature.
            im = im[: int(im.shape[0] * 0.80), :]
            texts = ocr.read(im)
            entries.append({"index": k["index"], "t_s": k["t_s"], "texts": texts})
        res = {"id": vid, "frames": len(entries), "seconds": round(time.time() - t0, 1), "entries": entries}
        (out / f"{vid}.ocr.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({"id": vid, "frames": len(entries), "seconds": round(time.time() - t0, 1)}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

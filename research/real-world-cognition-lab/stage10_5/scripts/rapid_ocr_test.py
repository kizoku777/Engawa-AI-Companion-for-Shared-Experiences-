"""Test RapidOCR on a few frames (run inside WSL venv with onnxruntime + rapidocr_onnxruntime)."""
import sys, time, json
from pathlib import Path
import cv2
from rapidocr_onnxruntime import RapidOCR

frames_dir = Path(sys.argv[1]); keys = sys.argv[2:] if len(sys.argv) > 2 else ["f_0025.jpg"]
ocr = RapidOCR()
for fn in keys:
    p = frames_dir / fn
    img = cv2.imread(str(p))
    t0 = time.perf_counter(); res, elapse = ocr(img); dt = time.perf_counter() - t0
    print("FILE", fn, "shape", img.shape, "time", round(dt, 3), "elapse", elapse)
    if res:
        for box, txt, score in res[:12]:
            print("   ", repr(txt), round(float(score), 3), [int(box[0][0]), int(box[0][1]), int(box[2][0]), int(box[2][1])])
    else:
        print("   (no text)")

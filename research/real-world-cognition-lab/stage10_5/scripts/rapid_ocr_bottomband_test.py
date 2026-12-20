import sys, time, cv2
from pathlib import Path
from rapidocr_onnxruntime import RapidOCR
d = Path(sys.argv[1]); n = int(sys.argv[2]) if len(sys.argv) > 2 else 8; ocr = RapidOCR()
for i in range(1, n + 1):
    p = d / f"f_{i:04d}.jpg"
    img = cv2.imread(str(p))
    if img is None: continue
    h, w = img.shape[:2]
    crop = img[int(h * 0.76):, :]
    t0 = time.perf_counter(); res, _ = ocr(crop); dt = time.perf_counter() - t0
    items = [(x[1], [int(x[0][0][0]), int(x[0][0][1]), int(x[0][2][0]), int(x[0][2][1])], round(float(x[2]), 2)) for x in (res or [])]
    print(i - 1, round(dt, 2), items)

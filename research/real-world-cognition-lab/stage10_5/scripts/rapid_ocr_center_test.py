import sys, cv2, time
from pathlib import Path
from rapidocr_onnxruntime import RapidOCR
d = Path(sys.argv[1]); n0 = int(sys.argv[2]); n1 = int(sys.argv[3]); ocr = RapidOCR()
for i in range(n0, n1):
    img = cv2.imread(str(d / f"f_{i+1:04d}.jpg"))
    if img is None: continue
    h, w = img.shape[:2]
    crop = img[int(h*0.10):int(h*0.55), int(w*0.20):int(w*0.82)]
    crop = cv2.resize(crop, None, fx=1.8, fy=1.8, interpolation=cv2.INTER_CUBIC)
    t0 = time.perf_counter(); res, _ = ocr(crop); dt = time.perf_counter() - t0
    print(i, round(dt, 2), [(x[1], round(float(x[2]), 2)) for x in (res or [])][:10])

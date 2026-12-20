import sys, time, cv2
from pathlib import Path
from rapidocr_onnxruntime import RapidOCR
d = Path(sys.argv[1]); n = int(sys.argv[2]) if len(sys.argv) > 2 else 24; ocr = RapidOCR()
y0, y1, x0, x1 = [float(v) for v in sys.argv[3:7]] if len(sys.argv) >= 7 else (0.80, 0.99, 0.36, 0.46)
for i in range(1, n + 1):
    img = cv2.imread(str(d / f"f_{i:04d}.jpg"))
    if img is None: break
    h, w = img.shape[:2]
    crop = img[int(h * y0):int(h * y1), int(w * x0):int(w * x1)]
    crop = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    try:
        res, _ = ocr(crop, use_det=False, use_cls=False, use_rec=True)
    except Exception as e:
        res = None
    print(i - 1, res)

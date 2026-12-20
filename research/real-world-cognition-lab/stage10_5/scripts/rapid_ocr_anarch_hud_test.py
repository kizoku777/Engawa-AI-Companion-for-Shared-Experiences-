import sys, cv2, time
from pathlib import Path
from rapidocr_onnxruntime import RapidOCR
d = Path(sys.argv[1]); n = int(sys.argv[2]) if len(sys.argv) > 2 else 12; ocr = RapidOCR()
for i in range(1, n + 1):
    img = cv2.imread(str(d / f"f_{i:04d}.jpg"))
    if img is None: break
    h, w = img.shape[:2]
    L = cv2.resize(img[int(h * 0.93):int(h * 0.99), :int(w * 0.16)], None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
    R = cv2.resize(img[int(h * 0.93):int(h * 0.99), int(w * 0.84):], None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
    rl = ocr(L, use_det=False, use_cls=False, use_rec=True)[0]
    rr = ocr(R, use_det=False, use_cls=False, use_rec=True)[0]
    print(i - 1, [x[1] for x in (rl or [])], [x[1] for x in (rr or [])])

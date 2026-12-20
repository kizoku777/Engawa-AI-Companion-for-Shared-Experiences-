import sys, cv2, time
from pathlib import Path
from rapidocr_onnxruntime import RapidOCR
d = Path(sys.argv[1]); ocr = RapidOCR()
for i in [int(x) for x in sys.argv[2:]]:
    img = cv2.imread(str(d / f"f_{i+1:04d}.jpg"))
    h, w = img.shape[:2]
    print('t', i, 'shape', img.shape)
    for name, (x0, x1, y0, y1, fx) in {"bl": (0.0, 0.10, 0.80, 0.98, 3), "bl2": (0.0, 0.14, 0.80, 1.0, 3), "br": (0.86, 1.0, 0.80, 1.0, 2)}.items():
        crop = img[int(h*y0):int(h*y1), int(w*x0):int(w*x1)]
        crop = cv2.resize(crop, None, fx=fx, fy=fx, interpolation=cv2.INTER_CUBIC)
        res, _ = ocr(crop, use_det=False, use_cls=False, use_rec=True)
        print(' ', name, [(x[1], round(float(x[2]),2)) for x in (res or [])], '| det:', [(x[1]) for x in (ocr(crop)[0] or [])])

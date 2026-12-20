import sys, time, cv2
from pathlib import Path
from rapidocr_onnxruntime import RapidOCR
img = cv2.imread(sys.argv[1]); ocr = RapidOCR()
h, w = img.shape[:2]
variants = {
    "full": img,
    "bottom": img[int(h*0.72):, :],
    "bottom2x": cv2.resize(img[int(h*0.72):, :], None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC),
    "top": img[:int(h*0.30), :],
    "top2x": cv2.resize(img[:int(h*0.30), :], None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC),
    "topbot": cv2.vconcat([img[:int(h*0.30), :], img[int(h*0.72):, :]]),
    "topbot2x": cv2.resize(cv2.vconcat([img[:int(h*0.30), :], img[int(h*0.72):, :]]), None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC),
}
for name, im in variants.items():
    t0 = time.perf_counter(); res, _ = ocr(im); dt = time.perf_counter() - t0
    txts = [(x[1], round(float(x[2]), 2)) for x in (res or [])]
    print(name, im.shape[:2], round(dt, 2), txts)

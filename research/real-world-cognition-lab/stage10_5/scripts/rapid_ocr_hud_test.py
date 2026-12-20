import sys, time, cv2, numpy as np
from rapidocr_onnxruntime import RapidOCR
img = cv2.imread(sys.argv[1]); h, w = img.shape[:2]; ocr = RapidOCR()
crops = {
  "bl": img[int(h*0.80):, :int(w*0.25)],
  "bl4x": cv2.resize(img[int(h*0.80):, :int(w*0.25)], None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC),
  "bl6x_sharp": cv2.filter2D(cv2.resize(img[int(h*0.80):, :int(w*0.25)], None, fx=6, fy=6, interpolation=cv2.INTER_CUBIC), -1, np.array([[0,-1,0],[-1,5,-1],[0,-1,0]])),
  "full": img,
  "bot": img[int(h*0.75):, :],
}
for name, im in crops.items():
    t0 = time.perf_counter(); res, _ = ocr(im); dt = time.perf_counter()-t0
    print(name, im.shape[:2], round(dt,2), [(x[1], round(float(x[2]),2)) for x in (res or [])])

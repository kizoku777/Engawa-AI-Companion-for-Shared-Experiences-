"""Recognition-only RapidOCR on Red Eclipse bottom-left health HUD for all 1fps frames -> JSON timeline."""
import json, sys, time, cv2
from pathlib import Path
from rapidocr_onnxruntime import RapidOCR
d = Path(sys.argv[1]); out = Path(sys.argv[2]); ocr = RapidOCR(); rows = []
files = sorted(d.glob("f_*.jpg")); t0 = time.time()
for i, p in enumerate(files):
    img = cv2.imread(str(p)); h, w = img.shape[:2]
    crop = img[int(h*0.775):int(h*0.955), 0:int(w*0.125)]
    crop = cv2.resize(crop, None, fx=2.5, fy=2.5, interpolation=cv2.INTER_CUBIC)
    res, _ = ocr(crop, use_det=True, use_cls=False, use_rec=True)
    items = []
    if res:
        for box, txt, sc in res:
            items.append({"t": str(txt), "score": round(float(sc), 3), "x0": int(box[0][0]), "y0": int(box[0][1])})
    rows.append({"t": i, "items": items})
    if (i + 1) % 20 == 0: print(i + 1, round(time.time() - t0, 1), flush=True)
out.write_text(json.dumps({"key": "redeclipse_health_hud", "frames": rows}, ensure_ascii=False), encoding="utf-8")
print("DONE", len(rows), round(time.time() - t0, 1))

"""Run RapidOCR (PP-OCR ONNX models) on the synthetic test screenshots in Colab CPU."""
import json
import os
import time
import zipfile

from rapidocr_onnxruntime import RapidOCR

ZIP = "/content/swu_test_screenshots.zip"
OUT = "/content/swu_ocr_results.json"
DIR = "/content/swu_shots"

os.makedirs(DIR, exist_ok=True)
with zipfile.ZipFile(ZIP) as z:
    z.extractall(DIR)

engine = RapidOCR()
files = sorted(f for f in os.listdir(DIR) if f.endswith(".png"))
results = {}
t_all = time.time()
for i, fn in enumerate(files):
    p = os.path.join(DIR, fn)
    t0 = time.time()
    try:
        res, elapse = engine(p)
    except Exception as e:
        res, elapse = None, None
        results[fn] = {"error": repr(e), "lines": [], "elapsed_s": time.time() - t0}
        continue
    lines = []
    if res:
        for item in res:
            box, text, score = item[0], item[1], item[2]
            xs = [float(pt[0]) for pt in box]
            ys = [float(pt[1]) for pt in box]
            lines.append({"text": str(text), "bbox": [int(min(xs)), int(min(ys)), int(max(xs) - min(xs)), int(max(ys) - min(ys))],
                          "score": float(score)})
    lines.sort(key=lambda l: (l["bbox"][1], l["bbox"][0]))
    results[fn] = {"lines": lines, "elapsed_s": time.time() - t0,
                   "elapse_detail": [float(v) for v in elapse] if elapse is not None else None}
    print("progress", i + 1, "/", len(files), fn, "lines", len(lines), "s", round(results[fn]["elapsed_s"], 2), flush=True)
    if (i + 1) % 4 == 0:
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump({"engine": "RapidOCR 1.2.3 (PP-OCR ONNX)", "files": results, "done": i + 1, "total": len(files)}, f, ensure_ascii=False)

with open(OUT, "w", encoding="utf-8") as f:
    json.dump({"engine": "RapidOCR 1.2.3 (PP-OCR ONNX)", "files": results, "done": len(files), "total": len(files),
               "total_elapsed_s": time.time() - t_all}, f, ensure_ascii=False)
print("DONE", len(files), "images in", round(time.time() - t_all, 1), "s", flush=True)

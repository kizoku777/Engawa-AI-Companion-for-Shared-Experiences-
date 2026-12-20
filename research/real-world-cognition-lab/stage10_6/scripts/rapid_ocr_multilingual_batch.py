"""WSL helper: run RapidOCR (default PP-OCRv3 Chinese+English model) over temp OCR eval PNG frames."""
import json, sys, time
from pathlib import Path
import cv2
from rapidocr_onnxruntime import RapidOCR


def main():
    d = Path(sys.argv[1]); out = Path(sys.argv[2]); gt = json.loads((d / "gt.json").read_text(encoding="utf-8"))
    ocr = RapidOCR(); rows = []; t0 = time.time()
    for i, g in enumerate(gt):
        img = cv2.imread(str(d / g["file"]))
        t1 = time.perf_counter()
        try: res, _ = ocr(img)
        except Exception: res = None
        dt = time.perf_counter() - t1
        txt = " ".join(str(x[1]) for x in (res or []))
        r = dict(g); r["rapidocr_text"] = txt.strip(); r["latency_s"] = round(dt, 3); rows.append(r)
        if (i + 1) % 25 == 0: print(i + 1, len(gt), round(time.time() - t0, 1), flush=True)
    out.write_text(json.dumps({"n": len(rows), "rows": rows}, ensure_ascii=False), encoding="utf-8")
    print("DONE", len(rows), round(time.time() - t0, 1))


if __name__ == "__main__":
    main()

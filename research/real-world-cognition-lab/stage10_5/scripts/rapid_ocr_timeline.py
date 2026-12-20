"""Run RapidOCR on 1 fps extracted frames for a video (WSL native env with rapidocr_onnxruntime).

Usage: python rapid_ocr_timeline.py <frames_dir> <out_json> [max_frames]
Writes per-frame list: {"t": i/fps, "texts": [...], "boxes": [[x0,y0,x1,y1],...], "scores": [...], "latency_s":...}
"""
import json, sys, time
from pathlib import Path
import cv2
from rapidocr_onnxruntime import RapidOCR

def main():
    frames_dir = Path(sys.argv[1]); out = Path(sys.argv[2]); maxf = int(sys.argv[3]) if len(sys.argv) > 3 else 10**9
    files = sorted(frames_dir.glob("f_*.jpg"))[:maxf]
    ocr = RapidOCR(); rows = []; t_all = time.time()
    for i, p in enumerate(files):
        img = cv2.imread(str(p))
        if img is None: continue
        t0 = time.perf_counter()
        try:
            res, _ = ocr(img)
        except Exception as e:
            res = None
        dt = time.perf_counter() - t0
        texts = []; boxes = []; scores = []
        if res:
            for box, txt, sc in res:
                xs = [float(pt[0]) for pt in box]; ys = [float(pt[1]) for pt in box]
                texts.append(str(txt)); boxes.append([round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))]); scores.append(round(float(sc), 3))
        rows.append({"t": i, "texts": texts, "boxes": boxes, "scores": scores, "latency_s": round(dt, 3)})
        if (i + 1) % 10 == 0: print(f"{frames_dir.name} {i+1}/{len(files)} elapsed={time.time()-t_all:.0f}s last={dt:.2f}s", flush=True)
    out.write_text(json.dumps({"key": frames_dir.name, "fps": 1.0, "n": len(rows), "frames": rows}, ensure_ascii=False), encoding="utf-8")
    print("DONE", frames_dir.name, len(rows), "sec", round(time.time() - t_all, 1), flush=True)

if __name__ == "__main__":
    main()

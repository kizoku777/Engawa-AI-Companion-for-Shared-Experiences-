#!/usr/bin/env python3
"""Stage 14: RapidOCR (PaddleOCR PP-OCR ONNX models; Apache-2.0) multilingual OCR baseline on Colab (CPU or GPU colab).

Run on Colab (after pip install rapidocr_onnxruntime):
  python /content/s14/s14_rapidocr_run.py --items /content/s14/items.jsonl --out /content/s14/out/rapidocr.jsonl [--limit N] [--max-seconds S]
Output JSONL: {"id","task","split","lang_hint","lines":[{"text","score","box":[[x,y],...]}],"n_lines","mean_score","latency_s","engine"}
Resumable by id. Raw OCR text stays in ephemeral output; repo stores derived metrics only (plus this script).
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default="/content/s14/items.jsonl")
    ap.add_argument("--out", default="/content/s14/out/rapidocr.jsonl")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-seconds", type=float, default=0.0)
    ap.add_argument("--max-side", type=int, default=1280)
    a = ap.parse_args()
    from rapidocr_onnxruntime import RapidOCR
    import cv2
    engine = RapidOCR()
    items = [json.loads(l) for l in Path(a.items).read_text(encoding="utf-8").splitlines() if l.strip()]
    items = [it for it in items if not it.get("text_only")]
    if a.limit:
        items = items[:a.limit]
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            try:
                done.add(json.loads(line)["id"])
            except Exception:
                pass
    todo = [it for it in items if it["id"] not in done]
    print(f"[rapidocr] items={len(items)} done={len(done)} todo={len(todo)}", flush=True)
    t_all = time.time(); n = 0
    for it in todo:
        t0 = time.perf_counter()
        img_path = it["image_path"]
        try:
            im = cv2.imread(img_path)
            if im is None:
                raise RuntimeError("cv2.imread returned None")
            h, w = im.shape[:2]
            if max(h, w) > a.max_side:
                sc = a.max_side / max(h, w)
                im = cv2.resize(im, (int(w * sc), int(h * sc)), interpolation=cv2.INTER_AREA)
                tmp = "/tmp/_rapidocr_tmp.png"; cv2.imwrite(tmp, im); img_path = tmp
            res, elapse = engine(img_path)
            lines = []
            for row in (res or []):
                box, text, score = row[0], row[1], float(row[2])
                xs = [float(p[0]) for p in box]; ys = [float(p[1]) for p in box]
                lines.append({"text": str(text), "score": round(score, 4), "box": [[round(float(p[0]), 1), round(float(p[1]), 1)] for p in box],
                              "bbox": [min(xs), min(ys), max(xs), max(ys)]})
            rec = {"id": it["id"], "task": it.get("task"), "split": it.get("split"), "lang_hint": it.get("lang_hint"), "lines": lines,
                   "n_lines": len(lines), "mean_score": round(sum(x["score"] for x in lines) / max(1, len(lines)), 4),
                   "image_w": int(w), "image_h": int(h), "latency_s": round(time.perf_counter() - t0, 3), "engine": "rapidocr_onnxruntime (PaddleOCR PP-OCR ONNX)"}
        except Exception as e:
            rec = {"id": it["id"], "task": it.get("task"), "split": it.get("split"), "lang_hint": it.get("lang_hint"), "lines": [], "n_lines": 0,
                   "error": repr(e)[:200], "latency_s": round(time.perf_counter() - t0, 3)}
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        n += 1
        if n % 10 == 0:
            print(f"[rapidocr] {n}/{len(todo)} elapsed={time.time()-t_all:.0f}s last_lat={rec.get('latency_s')}s", flush=True)
        if a.max_seconds and (time.time() - t_all) > a.max_seconds:
            print("[rapidocr] max-seconds reached; stop", flush=True); break
    print(f"[rapidocr] ALL_DONE {n} elapsed={time.time()-t_all:.0f}s", flush=True)


if __name__ == "__main__":
    main()

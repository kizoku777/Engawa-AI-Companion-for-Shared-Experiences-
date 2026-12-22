#!/usr/bin/env python3
"""Measure ONNX Runtime CPU latency for exported Stage A6 lightweight heads."""
import json, statistics, time
from pathlib import Path
import numpy as np
import onnxruntime as ort

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
OUT = ROOT / "results" / "onnx_latency.json"

def main():
    res = {}
    for p in sorted(MODELS.glob("a6_*.onnx")):
        sess = ort.InferenceSession(str(p), providers=["CPUExecutionProvider"])
        inp = sess.get_inputs()[0]
        dim = inp.shape[1]
        x = np.random.randn(1, int(dim)).astype(np.float32)
        for _ in range(5):
            sess.run(None, {inp.name: x})
        times = []
        for _ in range(100):
            t0 = time.perf_counter()
            sess.run(None, {inp.name: x})
            times.append((time.perf_counter() - t0) * 1000.0)
        res[p.name] = {"input_dim": int(dim), "p50_ms": round(statistics.median(times), 3),
                       "p95_ms": round(sorted(times)[94], 3), "mean_ms": round(statistics.mean(times), 3),
                       "size_kb": round(p.stat().st_size / 1024.0, 1)}
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()

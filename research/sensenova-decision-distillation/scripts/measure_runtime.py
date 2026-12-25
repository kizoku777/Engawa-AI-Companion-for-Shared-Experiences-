#!/usr/bin/env python3
"""Measure CPU inference latency and peak process RAM for one exported ONNX/TFLite student."""
from __future__ import annotations
import argparse, json, resource, time
from pathlib import Path
import numpy as np


def rss_mb():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 2)


def vmhwm_mb():
    try:
        for l in Path("/proc/self/status").read_text().splitlines():
            if l.startswith("VmHWM:"):
                return round(float(l.split()[1]) / 1024.0, 2)
    except Exception:
        pass
    return None


def pct(xs, p):
    xs = sorted(xs)
    if not xs: return None
    k = min(len(xs) - 1, max(0, int(round((p / 100.0) * (len(xs) - 1)))))
    return xs[k]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["onnx", "tflite"], required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--numeric", default="")
    ap.add_argument("--runs", type=int, default=30)
    ap.add_argument("--warmup", type=int, default=5)
    ap.add_argument("--threads", type=int, default=2)
    args = ap.parse_args()
    img = np.load(args.image).astype(np.float32)
    nums = np.load(args.numeric).astype(np.float32) if args.numeric else None
    model_size = Path(args.model).stat().st_size
    base = {"backend": args.backend, "model": Path(args.model).name, "model_MB": round(model_size / 1e6, 3),
            "runs": args.runs, "warmup": args.warmup, "threads": args.threads,
            "rss_before_load_MB": rss_mb()}
    tload = time.time()
    if args.backend == "onnx":
        import onnxruntime as ort
        so = ort.SessionOptions(); so.intra_op_num_threads = args.threads; so.inter_op_num_threads = 1
        sess = ort.InferenceSession(args.model, sess_options=so, providers=["CPUExecutionProvider"])
        load_s = time.time() - tload
        feeds = {"image": img}
        if nums is not None: feeds["numeric"] = nums
        def call(): return sess.run(None, feeds)
    else:
        from ai_edge_litert.interpreter import Interpreter
        it = Interpreter(model_path=args.model, num_threads=args.threads)
        load_s = time.time() - tload
        it.allocate_tensors()
        ins = it.get_input_details(); outs = it.get_output_details()
        arrs = [img, nums] if nums is not None else [img]
        for d, a in zip(ins, arrs): it.set_tensor(d["index"], a.astype(d["dtype"]))
        def call():
            it.invoke(); return [it.get_tensor(o["index"]) for o in outs]
    for _ in range(args.warmup): call()
    lat = []
    for _ in range(args.runs):
        t = time.perf_counter(); out = call(); lat.append((time.perf_counter() - t) * 1000.0)
    res = dict(base)
    res.update({"load_s": round(load_s, 3), "rss_after_MB": rss_mb(), "vmhwm_after_MB": vmhwm_mb(),
                "latency_ms_mean": round(float(np.mean(lat)), 3), "latency_ms_p50": round(pct(lat, 50), 3),
                "latency_ms_p95": round(pct(lat, 95), 3), "latency_ms_p99": round(pct(lat, 99), 3),
                "latency_ms_min": round(min(lat), 3), "latency_ms_max": round(max(lat), 3),
                "output_shapes": [list(np.asarray(o).shape) for o in out],
                "output_summary": [round(float(np.asarray(o).sum()), 5) for o in out]})
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()

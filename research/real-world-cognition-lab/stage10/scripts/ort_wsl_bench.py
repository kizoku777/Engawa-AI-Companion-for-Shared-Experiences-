"""WSL-side ONNX Runtime quantization + CPU benchmark for GameUI-Net (G).

Usage (WSL python with onnxruntime + numpy):
  /tmp/ortenv/bin/python scripts/ort_wsl_bench.py --root /mnt/c/.../stage10
"""
from __future__ import annotations
import argparse, json, time
from pathlib import Path
import numpy as np
import onnxruntime as ort
from onnxruntime.quantization import quantize_dynamic, quantize_static, QuantFormat, QuantType, CalibrationDataReader


class Reader(CalibrationDataReader):
    def __init__(self, samples):
        self.it = iter([{"input": np.ascontiguousarray(s[None])} for s in samples])
        self.samples = samples
    def get_next(self):
        try: return next(self.it)
        except StopIteration: return None
    def rewind(self):
        self.it = iter([{"input": np.ascontiguousarray(s[None])} for s in self.samples])


def bench(path, X, thr=1):
    so = ort.SessionOptions(); so.intra_op_num_threads = thr; so.inter_op_num_threads = 1
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    sess = ort.InferenceSession(str(path), sess_options=so, providers=["CPUExecutionProvider"])
    for _ in range(20): sess.run(None, {"input": np.ascontiguousarray(X[0][None])})
    lat = []
    for i in range(300):
        xb = np.ascontiguousarray(X[i % len(X)][None]); t0 = time.perf_counter()
        sess.run(None, {"input": xb}); lat.append((time.perf_counter() - t0) * 1000.0)
    lat = np.array(lat)
    cls = []; imp = []; aux = []
    for i in range(len(X)):
        c, m, a = sess.run(None, {"input": np.ascontiguousarray(X[i][None])})
        cls.append(c); imp.append(m); aux.append(a)
    return {"p50_ms": round(float(np.percentile(lat, 50)), 3), "p95_ms": round(float(np.percentile(lat, 95)), 3),
            "mean_ms": round(float(lat.mean()), 3), "threads": thr}, np.concatenate(cls, 0), np.concatenate(imp, 0), np.concatenate(aux, 0)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--root", required=True); ap.add_argument("--threads", type=int, default=1)
    a = ap.parse_args(); root = Path(a.root); W = root / "weights"; R = root / "results"
    z = np.load(W / "ort_bench_inputs.npz"); calib = z["calib"]; test = z["test"]
    ref = np.load(W / "ort_bench_ref.npz"); rc, ri, ra = ref["cls"], ref["imp"], ref["aux"]
    fp32 = W / "gameui_net_fp32.onnx"; fp16 = W / "gameui_net_fp16.onnx"
    dyn = W / "gameui_net_dyn_int8.onnx"; stat = W / "gameui_net_static_int8.onnx"
    out = {"schema": "engawa-stage10-ort-bench-v1", "ort_version": ort.__version__, "threads": a.threads,
           "runtime": "onnxruntime CPUExecutionProvider, Linux x86_64 (WSL2), 1 intra-op thread; CPU proxy, NOT Android device", "models": {}}
    res = {}
    # quantize
    try:
        quantize_dynamic(str(fp32), str(dyn), weight_type=QuantType.QUInt8)
        res["dynamic_int8"] = {"path": str(dyn), "bytes": int(dyn.stat().st_size)}
    except Exception as e:
        res["dynamic_int8"] = {"error": repr(e)[:300]}
    try:
        quantize_static(str(fp32), str(stat), Reader(calib), quant_format=QuantFormat.QDQ,
                        activation_type=QuantType.QUInt8, weight_type=QuantType.QUInt8, per_channel=True)
        res["static_int8"] = {"path": str(stat), "bytes": int(stat.stat().st_size)}
    except Exception as e:
        res["static_int8"] = {"error": repr(e)[:300]}
    for name, path in [("fp32", fp32), ("fp16", fp16), ("dynamic_int8", dyn), ("static_int8", stat)]:
        if not Path(path).exists(): continue
        if name in res and "error" in res.get(name, {}): continue
        try:
            bm, c, i_, a_ = bench(path, test, a.threads)
            entry = dict(res.get(name, {})); entry.update(bm)
            entry["parity_cls_max_abs"] = round(float(np.abs(c - rc).max()), 5)
            entry["parity_imp_max_abs"] = round(float(np.abs(i_.reshape(ri.shape) - ri).max()), 5)
            entry["parity_aux_max_abs"] = round(float(np.abs(a_ - ra).max()), 5)
            if "bytes" not in entry: entry["bytes"] = int(Path(path).stat().st_size)
            out["models"][name] = entry
            print(name, entry)
        except Exception as e:
            out["models"][name] = {"error": repr(e)[:300]}; print(name, "ERR", e)
    # also measure best model latency with 4 threads for context
    (R / "ort_bench.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

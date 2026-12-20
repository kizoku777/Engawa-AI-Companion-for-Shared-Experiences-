"""Export GameUI-Net (G) to ONNX (FP32/FP16), measure torch-CPU latency, and prepare ORT benchmark inputs.

Run on Windows/local Python (has torch + onnx + onnxconverter_common, no onnxruntime):
  python -X utf8 scripts/export_ort_bench.py
Then run scripts/ort_wsl_bench.py inside WSL Python that has onnxruntime:
  /tmp/ortenv/bin/python scripts/ort_wsl_bench.py --root <stage10 root in WSL path>
"""
from __future__ import annotations
import json, os, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(os.environ.get("S10_ROOT", Path(__file__).resolve().parent.parent))
SCRIPTS = ROOT / "scripts"; sys.path.insert(0, str(SCRIPTS))
WEIGHTS = ROOT / "weights"; RES = ROOT / "results"; FIX = ROOT / "fixtures"
import torch
import s10_common as C
from stage10_gpu_core import GameUINet


def build_inputs():
    z = np.load(FIX / "stage10_teacher_subset_frames.npz", allow_pickle=True)
    fr = np.asarray(z["syn_frames"], dtype=np.uint8)  # [N,4,H,W,3]
    xs = []
    for i in range(len(fr)):
        for t in range(1, 4):
            cur = fr[i, t].astype(np.float32) / 255.0; prev = fr[i, t - 1].astype(np.float32) / 255.0
            x = np.empty((7, cur.shape[0], cur.shape[1]), np.float32)
            x[:3] = cur.transpose(2, 0, 1); x[3:6] = prev.transpose(2, 0, 1); x[6] = np.abs(cur - prev).mean(2)
            xs.append(x)
    return np.stack(xs, 0)  # [162,7,90,160]


def main():
    ck = torch.load(WEIGHTS / "gameui_net_fp32.pt", map_location="cpu", weights_only=False)
    model = GameUINet(int(ck.get("n_classes", len(C.EVENTS))), int(ck.get("base", 24))).eval()
    model.load_state_dict(ck["state_dict"])
    X = build_inputs()
    rng = np.random.RandomState(2020)
    calib_idx = rng.choice(len(X), 48, replace=False)
    test_idx = rng.choice(len(X), 96, replace=False)
    np.savez_compressed(WEIGHTS / "ort_bench_inputs.npz", calib=X[calib_idx], test=X[test_idx], all_n=int(len(X)))
    out = {"schema": "engawa-stage10-export-bench-v1", "n_params": int(sum(p.numel() for p in model.parameters())), "models": {}}

    # torch CPU single-thread latency
    torch.set_num_threads(1)
    x1 = torch.from_numpy(X[:1])
    with torch.no_grad():
        for _ in range(20): model(x1)
        lat = []
        for i in range(300):
            t0 = time.perf_counter(); model(x1); lat.append((time.perf_counter() - t0) * 1000.0)
    lat = np.array(lat)
    out["models"]["torch_cpu_fp32"] = {"p50_ms": round(float(np.percentile(lat, 50)), 3), "p95_ms": round(float(np.percentile(lat, 95)), 3),
                                       "mean_ms": round(float(lat.mean()), 3), "threads": 1}
    with torch.no_grad():
        tc, ti, ta = model(torch.from_numpy(X[test_idx]))
    np.savez_compressed(WEIGHTS / "ort_bench_ref.npz", cls=tc.numpy(), imp=ti.numpy(), aux=ta.numpy(), test=X[test_idx])

    # ONNX export FP32
    fp32 = WEIGHTS / "gameui_net_fp32.onnx"
    dummy = torch.randn(1, 7, C.H, C.W)
    torch.onnx.export(model, (dummy,), str(fp32), input_names=["input"], output_names=["logits_cls", "logit_imp", "logits_aux"],
                      opset_version=17, do_constant_folding=True, dynamo=False)
    out["models"]["onnx_fp32"] = {"bytes": int(fp32.stat().st_size)}
    # FP16 conversion
    fp16 = WEIGHTS / "gameui_net_fp16.onnx"
    try:
        import onnx
        from onnxconverter_common import float16
        m16 = onnx.load(str(fp32)); m16 = float16.convert_float_to_float16(m16, keep_io_types=True, disable_shape_infer=True)
        onnx.save(m16, str(fp16))
        out["models"]["onnx_fp16"] = {"bytes": int(fp16.stat().st_size)}
    except Exception as e:
        out["models"]["onnx_fp16"] = {"error": repr(e)[:300]}
    # quick onnx checker
    try:
        import onnx
        onnx.checker.check_model(onnx.load(str(fp32)))
        out["onnx_check_fp32"] = "ok"
    except Exception as e:
        out["onnx_check_fp32"] = f"error: {e!r}"[:200]
    P = RES / "export_bench.json"
    P.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=1)[:1200])


if __name__ == "__main__":
    main()

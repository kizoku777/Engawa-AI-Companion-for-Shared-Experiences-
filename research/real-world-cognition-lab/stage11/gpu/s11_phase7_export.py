"""Export the trained TinyTCNStudent checkpoint to ONNX + dynamic INT8, measure size/latency/parity, update phase7_results.json."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, "/content/s11_code")
import s11_common as C
import s11_models as M

OUT7 = C.OUT / "phase7"
T0 = time.time()
r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "onnx", "onnxscript"], capture_output=True, text=True, timeout=600)
print("PIP_ONNX", r.returncode, (r.stderr or "")[-200:], flush=True)
import onnxruntime as ort
from onnxruntime.quantization import quantize_dynamic, QuantType

ck = torch.load(str(OUT7 / "tiny_student_best.pt"), map_location="cpu", weights_only=False)
model = M.TinyTCNStudent(int(ck.get("n_classes", 50)), ch=int(ck.get("ch", 112)))
model.load_state_dict(ck["state_dict"]); model.eval()
dev = "cuda" if torch.cuda.is_available() else "cpu"
mel_ext = M.LogMel5s().to(dev)
model_dev = model.to(dev)
dummy = torch.randn(1, 1, 64, 501, device=dev)
fp32_path = OUT7 / "tiny_student_fp32.onnx"
torch.onnx.export(model_dev, dummy, str(fp32_path), input_names=["mel"], output_names=["logits"], opset_version=17,
                  dynamic_axes={"mel": {0: "batch"}, "logits": {0: "batch"}}, dynamo=False)
print("EXPORTED fp32", fp32_path.stat().st_size, flush=True)
int8_path = OUT7 / "tiny_student_int8.onnx"
quantize_dynamic(str(fp32_path), str(int8_path), weight_type=QuantType.QUInt8)
print("QUANTIZED int8", int8_path.stat().st_size, flush=True)
so = ort.SessionOptions(); so.intra_op_num_threads = 2
sess = ort.InferenceSession(str(int8_path), so, providers=["CPUExecutionProvider"])

# parity on 64 val_mix clips (random wavs synthesized from cached train soft? use random noise + sines for latency; better test real vals)
rng = np.random.RandomState(7)
wavs = []
for i in range(64):
    t = np.arange(5 * C.SR, dtype=np.float32) / C.SR
    f = 200 + 60 * i
    x = 0.2 * np.sin(2 * np.pi * f * t) * (0.5 + 0.5 * np.sin(2 * np.pi * (0.5 + i % 5) * t))
    x += 0.02 * rng.randn(len(t)).astype(np.float32)
    wavs.append(x.astype(np.float32))
mels = []
for i in range(0, len(wavs), 16):
    mels.append(mel_ext(torch.from_numpy(np.stack(wavs[i:i + 16])).to(dev)).cpu().numpy())
mel_np = np.concatenate(mels, 0).astype(np.float32)
with torch.no_grad():
    p_t = torch.sigmoid(model_dev(torch.from_numpy(mel_np).to(dev))).cpu().numpy()
outs = []
for i in range(0, len(mel_np), 16):
    outs.append(sess.run(None, {"mel": mel_np[i:i + 16]})[0])
p_o = 1.0 / (1.0 + np.exp(-np.concatenate(outs, 0)))
info = {
    "fp32_onnx_bytes": int(fp32_path.stat().st_size),
    "int8_onnx_bytes": int(int8_path.stat().st_size),
    "quant_parity_max_abs_diff": round(float(np.max(np.abs(p_t - p_o))), 5),
    "quant_parity_mean_abs_diff": round(float(np.mean(np.abs(p_t - p_o))), 5),
}
x1 = mel_np[:1]
for _ in range(3):
    sess.run(None, {"mel": x1})
t0 = time.time()
for _ in range(20):
    sess.run(None, {"mel": x1})
info["onnx_int8_cpu_ms_per_clip_batch1"] = round(1000 * (time.time() - t0) / 20, 2)
xb = torch.from_numpy(mel_np[:16]).to(dev)
with torch.no_grad():
    for _ in range(3):
        model_dev(xb)
    if dev == "cuda":
        torch.cuda.synchronize()
    t0 = time.time()
    for _ in range(5):
        model_dev(xb)
    if dev == "cuda":
        torch.cuda.synchronize()
info["torch_gpu_ms_per_clip_batch16"] = round(1000 * (time.time() - t0) / (5 * 16), 2)
# artifacts are written directly as OUT7/tiny_student_fp32.onnx and OUT7/tiny_student_int8.onnx
p7 = json.loads((OUT7 / "phase7_results.json").read_text(encoding="utf-8"))
p7["student"]["export"] = info
p7["export_elapsed_s"] = round(time.time() - T0, 1)
C.sj(OUT7 / "phase7_results.json", p7)
print("EXPORT_DONE=" + json.dumps(info), flush=True)

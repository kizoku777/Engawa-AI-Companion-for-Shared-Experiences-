"""Phase 0 GPU/environment probe for Stage 12. No model weights are downloaded."""
import json
import os
import platform
import shutil
import subprocess
import sys
import time

info = {
    "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "python": sys.version.split()[0],
    "platform": platform.platform(),
    "cpu_count": os.cpu_count(),
}
try:
    import torch
    info["torch"] = torch.__version__
    info["cuda_available"] = torch.cuda.is_available()
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        info.update({
            "gpu_name": p.name,
            "vram_gb": round(p.total_memory / 1024**3, 2),
            "capability": f"{p.major}.{p.minor}",
            "cuda": torch.version.cuda,
        })
        a = torch.randn(4096, 4096, device="cuda", dtype=torch.float16)
        b = torch.randn(4096, 4096, device="cuda", dtype=torch.float16)
        torch.cuda.synchronize()
        t0 = time.perf_counter()
        for _ in range(10):
            c = a @ b
        torch.cuda.synchronize()
        dt = time.perf_counter() - t0
        info["matmul_4096_fp16_ms"] = round(dt / 10 * 1000, 2)
except Exception as e:  # pragma: no cover
    info["torch_error"] = repr(e)

for mod in ("transformers", "accelerate", "bitsandbytes", "huggingface_hub", "datasets", "sentencepiece", "vllm", "peft"):
    try:
        m = __import__(mod)
        info[mod] = getattr(m, "__version__", "unknown")
    except Exception as e:
        info[mod] = "missing:" + type(e).__name__

try:
    du = shutil.disk_usage("/content")
    info["disk_free_gb"] = round(du.free / 1024**3, 1)
except Exception as e:
    info["disk_error"] = repr(e)

for cmd in (["nvidia-smi", "--query-gpu=name,memory.total,memory.used,utilization.gpu,power.draw", "--format=csv,noheader"], ["free", "-g"]):
    try:
        info[" ".join(cmd[:1])] = subprocess.check_output(cmd, text=True).strip()
    except Exception as e:
        info[cmd[0] + "_err"] = repr(e)

try:
    import urllib.request
    req = urllib.request.Request("https://huggingface.co/api/models/Qwen/Qwen3-32B", headers={"User-Agent": "stage12-probe"})
    with urllib.request.urlopen(req, timeout=15) as r:
        d = json.loads(r.read().decode("utf-8"))
    info["hf_reachable"] = True
    info["qwen3_32b_gated"] = d.get("gated")
    info["qwen3_32b_sha"] = d.get("sha", "")[:12]
except Exception as e:
    info["hf_error"] = repr(e)

print("PROBE_JSON=" + json.dumps(info, ensure_ascii=False))

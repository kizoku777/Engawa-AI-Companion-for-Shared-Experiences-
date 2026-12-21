#!/usr/bin/env python3
"""Probe Colab VM hardware/software state before model work."""
import json
import os
import platform
import shutil
import subprocess
import sys
import time

info = {"schema": "engawa_itako_gpu_probe_v1", "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
info["python"] = sys.version.split()[0]
info["platform"] = platform.platform()
info["cpu_count"] = os.cpu_count()
try:
    import torch
    info["torch"] = torch.__version__
    info["cuda_available"] = torch.cuda.is_available()
    info["device_count"] = torch.cuda.device_count()
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        info["gpu_name"] = p.name
        info["vram_gb"] = round(p.total_memory / 1024**3, 2)
        info["capability"] = f"{p.major}.{p.minor}"
except Exception as e:
    info["torch_error"] = f"{type(e).__name__}: {e}"
for mod in ["diffusers", "transformers", "accelerate", "safetensors", "bitsandbytes", "peft", "PIL", "numpy", "cv2", "imageio", "huggingface_hub", "gguf", "torchvision", "sam2"]:
    try:
        m = __import__(mod)
        info[f"mod_{mod}"] = getattr(m, "__version__", "ok")
    except Exception as e:
        info[f"mod_{mod}"] = None
for path in ["/content", "/tmp", "/"]:
    try:
        st = os.statvfs(path)
        info[f"disk_free_gb_{path.strip('/') or 'root'}"] = round(st.f_bavail * st.f_frsize / 1e9, 2)
    except Exception as e:
        info[f"disk_err_{path}"] = str(e)
try:
    with open("/proc/meminfo") as f:
        lines = f.read().splitlines()
    mem = {}
    for line in lines:
        k, v = line.split(":", 1)
        if k in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            mem[k] = round(int(v.strip().split()[0]) / 1024 / 1024, 2)
    info["mem_gb"] = mem
except Exception as e:
    info["mem_err"] = str(e)
info["ffmpeg"] = shutil.which("ffmpeg")
try:
    out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,driver_version", "--format=csv,noheader"], capture_output=True, text=True, timeout=20)
    info["nvidia_smi"] = out.stdout.strip()
except Exception as e:
    info["nvidia_smi_err"] = str(e)
try:
    r = subprocess.run(["df", "-h", "/content"], capture_output=True, text=True, timeout=10)
    info["df_content"] = r.stdout.strip()
except Exception:
    pass
print(json.dumps(info, ensure_ascii=False, indent=2))

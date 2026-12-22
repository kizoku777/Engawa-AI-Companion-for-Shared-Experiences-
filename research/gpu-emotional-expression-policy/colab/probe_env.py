import json, platform, subprocess, sys, time
import torch
print("python", sys.version.split()[0], "torch", torch.__version__, "cuda", torch.version.cuda)
print("gpu", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "NONE")
print("vram_total_gb", round(torch.cuda.get_device_properties(0).total_memory / 1e9, 2) if torch.cuda.is_available() else 0)
for pkg in ["transformers", "accelerate", "bitsandbytes", "sentencepiece", "protobuf", "datasets", "sklearn", "onnx", "onnxruntime", "huggingface_hub"]:
    try:
        m = __import__(pkg)
        print(pkg, getattr(m, "__version__", "ok"))
    except Exception as e:
        print(pkg, "MISSING", type(e).__name__, str(e)[:100])
try:
    print(subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,utilization.gpu", "--format=csv,noheader"], text=True).strip())
except Exception as e:
    print("nvidia-smi err", e)
print("done", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

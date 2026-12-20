"""Stage 14 Colab setup probe (run with colab exec -f)."""
import json, platform, subprocess, sys, time
print("SETUP_START", time.strftime("%H:%M:%S"), "python", sys.version.split()[0], platform.platform(), flush=True)
try:
    import torch
    info = {"torch": torch.__version__, "cuda_available": torch.cuda.is_available(), "cuda": torch.version.cuda}
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        info.update({"gpu": p.name, "vram_gb": round(p.total_memory / 1024 ** 3, 2), "cap": f"{p.major}.{p.minor}"})
    print("ENV", json.dumps(info), flush=True)
except Exception as e:
    print("TORCH_ERR", repr(e), flush=True)
for mod in ("transformers", "accelerate", "rapidocr_onnxruntime"):
    try:
        m = __import__(mod)
        print("HAVE", mod, getattr(m, "__version__", "?"), flush=True)
    except Exception as e:
        print("MISSING", mod, repr(e)[:120], flush=True)
try:
    print(subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,utilization.gpu", "--format=csv,noheader"], text=True).strip(), flush=True)
    print(subprocess.check_output(["nproc"], text=True).strip(), "cpus", flush=True)
except Exception as e:
    print("SYS_ERR", repr(e), flush=True)
print("SETUP_DONE", time.strftime("%H:%M:%S"), flush=True)

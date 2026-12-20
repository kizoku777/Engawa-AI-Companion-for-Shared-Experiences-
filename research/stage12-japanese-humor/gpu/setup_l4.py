"""Colab L4 setup probe: check torch/transformers/bitsandbytes/accelerate; install missing bitsandbytes/accelerate."""
import importlib
import json
import platform
import subprocess
import sys
import time

print("SETUP_START", time.strftime("%H:%M:%S"), "python", sys.version.split()[0], platform.platform(), flush=True)
try:
    import torch
    info = {"torch": torch.__version__, "cuda_available": torch.cuda.is_available(), "cuda": torch.version.cuda}
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        info.update({"gpu": p.name, "vram_gb": round(p.total_memory / 1024**3, 2), "cap": f"{p.major}.{p.minor}"})
    print("ENV", json.dumps(info), flush=True)
except Exception as e:
    print("TORCH_ERR", repr(e), flush=True)

for mod in ("transformers", "accelerate", "bitsandbytes", "sentencepiece"):
    try:
        m = importlib.import_module(mod)
        print("HAVE", mod, getattr(m, "__version__", "?"), flush=True)
    except Exception as e:
        print("MISSING", mod, repr(e), flush=True)

missing = []
for mod in ("transformers", "accelerate", "bitsandbytes", "sentencepiece"):
    try:
        importlib.import_module(mod)
    except Exception:
        missing.append(mod)
if missing:
    print("INSTALLING", missing, flush=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--upgrade"] + missing, check=False)
    for mod in missing:
        try:
            m = importlib.import_module(mod)
            print("AFTER_INSTALL", mod, getattr(m, "__version__", "?"), flush=True)
        except Exception as e:
            print("INSTALL_FAIL", mod, repr(e), flush=True)
try:
    import subprocess
    print(subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,utilization.gpu,power.draw", "--format=csv,noheader"], text=True).strip(), flush=True)
    print(subprocess.check_output(["free", "-g"], text=True).strip(), flush=True)
    print(subprocess.check_output(["df", "-h", "/content"], text=True).strip(), flush=True)
except Exception as e:
    print("SYS_ERR", repr(e), flush=True)
print("SETUP_DONE", time.strftime("%H:%M:%S"), flush=True)

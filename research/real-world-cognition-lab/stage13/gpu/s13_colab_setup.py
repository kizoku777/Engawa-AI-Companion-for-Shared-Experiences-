"""Stage 13 Colab setup probe (run with: colab exec -s engawa-s13-lead -f this_file). Prints env; upgrades transformers if needed."""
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
for mod in ("transformers", "accelerate", "PIL", "numpy"):
    try:
        m = __import__(mod)
        print("HAVE", mod, getattr(m, "__version__", "?"), flush=True)
    except Exception as e:
        print("MISSING", mod, repr(e), flush=True)
try:
    import transformers
    has_qwen3vl = hasattr(transformers, "Qwen3VLForConditionalGeneration")
    print("Qwen3VL_class", has_qwen3vl, flush=True)
    if not has_qwen3vl:
        print("UPGRADING transformers ...", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "transformers", "accelerate"], check=False)
        import importlib
        transformers = importlib.import_module("transformers")
        print("AFTER transformers", transformers.__version__, "Qwen3VL_class", hasattr(transformers, "Qwen3VLForConditionalGeneration"), flush=True)
except Exception as e:
    print("TRANSFORMERS_ERR", repr(e), flush=True)
try:
    print(subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,utilization.gpu", "--format=csv,noheader"], text=True).strip(), flush=True)
    print(subprocess.check_output(["df", "-h", "/content"], text=True).strip(), flush=True)
except Exception as e:
    print("SYS_ERR", repr(e), flush=True)
print("SETUP_DONE", time.strftime("%H:%M:%S"), flush=True)

#!/usr/bin/env python3
"""Colab VM job: prepare Python deps for NVIDIA Nemotron 3.5 Decision 8B BF16 (Transformers >=5.23)."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

LOGS = Path("/content/gl/logs")


def main() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    status = {"schema": "engawa_nem_setup_v1", "started_unix": time.time(), "ok": False}
    try:
        import torch
        if not torch.cuda.is_available():
            raise RuntimeError("NO CUDA")
        name = torch.cuda.get_device_name(0)
        cap = torch.cuda.get_device_capability()
        status.update({"gpu": name, "torch": torch.__version__, "cuda": torch.version.cuda, "cap": list(cap)})
        vram_gb = torch.cuda.get_device_properties(0).total_memory / 1e9
        if not any(x in name for x in ("A100", "H100", "H200", "L4")) or cap[0] < 8:
            raise RuntimeError(f"GPU not allowed (T4 forbidden): {name} cap={cap}")
        if "L4" in name and vram_gb < 22.0:
            raise RuntimeError(f"L4 VRAM below 22GB: {vram_gb:.1f}")
        status["vram_gb"] = vram_gb
        # Install Transformers 5.23+ (pipeline 'decision'); do not reinstall torch.
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "transformers>=5.23.0",
                           "accelerate", "safetensors", "rapidfuzz"],
                           text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=900)
        status["pip_rc"] = r.returncode
        status["pip_tail"] = r.stdout[-2000:]
        print(r.stdout[-2000:], flush=True)
        if r.returncode != 0:
            raise RuntimeError("pip failed")
        import importlib.metadata as im
        status["transformers"] = im.version("transformers")
        status["accelerate"] = im.version("accelerate")
        print("transformers", status["transformers"], "torch", status["torch"], "cuda", status["cuda"], flush=True)
        if tuple(int(x) for x in status["transformers"].split(".")[:2]) < (5, 23):
            raise RuntimeError(f"transformers too old: {status['transformers']}")
        status["ok"] = True
    except Exception as exc:
        status["error"] = f"{type(exc).__name__}: {exc}"
        print("ERROR", status["error"], flush=True)
    status["elapsed_s"] = time.time() - t0
    status["finished_unix"] = time.time()
    p = LOGS / "setup_nemotron.done.json"
    p.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", p, flush=True)
    if not status.get("ok"):
        sys.exit(1)


if __name__ == "__main__":
    main()

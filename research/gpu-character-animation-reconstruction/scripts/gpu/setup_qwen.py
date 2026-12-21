#!/usr/bin/env python3
"""Colab VM setup for Qwen-Image-Edit-2511 (GGUF Q4_K_M transformer + base text encoder/VAE).

Installs only open-source packages (no paid APIs), downloads Apache-2.0 model files,
records repo revisions, and verifies files exist. Does not run generation.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("/content/itako")
MODELS = ROOT / "models"
LOGS = ROOT / "logs"
LOGS.mkdir(parents=True, exist_ok=True)


def run(cmd, timeout=None):
    print("+", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    tail = (r.stdout or "")[-1500:]
    if r.stderr:
        tail += "\nSTDERR: " + r.stderr[-1500:]
    print(tail, flush=True)
    if r.returncode != 0:
        raise RuntimeError(f"command failed rc={r.returncode}: {' '.join(cmd)}")


def main():
    status = {"step": "start", "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    print("=== pip install ===", flush=True)
    run([sys.executable, "-m", "pip", "install", "-q", "--upgrade",
         "pip", "setuptools", "wheel"], timeout=600)
    run([sys.executable, "-m", "pip", "install", "-q", "--upgrade",
         "git+https://github.com/huggingface/diffusers",
         "transformers", "accelerate", "safetensors", "gguf", "bitsandbytes", "peft",
         "sentencepiece", "ftfy", "imageio-ffmpeg", "opencv-python-headless",
         "huggingface_hub"], timeout=1800)
    status["step"] = "pip_done"
    print(json.dumps(status), flush=True)

    import importlib
    for mod in ["torch", "diffusers", "transformers", "accelerate", "gguf", "bitsandbytes", "peft", "cv2"]:
        try:
            m = importlib.import_module(mod)
            print("VERSION", mod, getattr(m, "__version__", "ok"), flush=True)
        except Exception as e:
            print("VERSION_ERR", mod, type(e).__name__, e, flush=True)

    from huggingface_hub import HfApi, snapshot_download
    api = HfApi()
    revs = {}
    for repo in ["Qwen/Qwen-Image-Edit-2511", "unsloth/Qwen-Image-Edit-2511-GGUF"]:
        info = api.model_info(repo)
        revs[repo] = info.sha
        print("REV", repo, info.sha, flush=True)
    status["revisions"] = revs
    (LOGS / "qwen_revisions.json").write_text(json.dumps(revs, indent=2), encoding="utf-8")

    base_dir = MODELS / "qwen_edit_2511_base"
    print("=== snapshot base repo (no transformer weights) ===", flush=True)
    t0 = time.time()
    snapshot_download(
        "Qwen/Qwen-Image-Edit-2511",
        local_dir=str(base_dir),
        allow_patterns=["model_index.json", "scheduler/*", "tokenizer/*", "processor/*",
                        "text_encoder/*", "vae/*", "transformer/config.json"],
    )
    print("base snapshot done", round(time.time() - t0, 1), "s", flush=True)

    gguf_dir = MODELS / "gguf"
    gguf_dir.mkdir(parents=True, exist_ok=True)
    gguf_file = gguf_dir / "qwen-image-edit-2511-Q4_K_M.gguf"
    print("=== download GGUF Q4_K_M ===", flush=True)
    t0 = time.time()
    from huggingface_hub import hf_hub_download
    p = hf_hub_download(
        "unsloth/Qwen-Image-Edit-2511-GGUF",
        filename="qwen-image-edit-2511-Q4_K_M.gguf",
        local_dir=str(gguf_dir),
    )
    print("gguf done", p, round(time.time() - t0, 1), "s size_gb", round(os.path.getsize(p) / 1e9, 2), flush=True)

    total = 0
    for dirpath, _, filenames in os.walk(MODELS):
        for fn in filenames:
            total += os.path.getsize(os.path.join(dirpath, fn))
    status["models_dir_gb"] = round(total / 1e9, 2)
    st = os.statvfs("/content")
    status["content_free_gb"] = round(st.f_bavail * st.f_frsize / 1e9, 2)
    status["step"] = "done"
    print("SETUP_STATUS " + json.dumps(status), flush=True)


if __name__ == "__main__":
    main()

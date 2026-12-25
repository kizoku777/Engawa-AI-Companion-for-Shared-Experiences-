#!/usr/bin/env python3
"""Download pinned official SenseNova-Decision-4B weights and clone official code on Colab.
Weights stay only in the ephemeral Colab disk; nothing is committed to Git."""
import hashlib, json, os, subprocess, sys, time
from pathlib import Path

REPO = Path("/content/SenseNova-Decision")
MODEL_REPO = "sensenova/SenseNova-Decision-4B"
MODEL_SHA = "b90dab0b176188260a3fba91e0b3af99b8fb0503"
MODEL_DIR = Path("/content/models/SenseNova-Decision-4B")
REPO_SHA = "757d60d89cd1759679ca64eee1ab281520644e58"

def run(cmd, timeout=1800):
    print("+", cmd, flush=True)
    r = subprocess.run(cmd, shell=True, text=True, timeout=timeout)
    print("rc", r.returncode, flush=True)
    if r.returncode != 0:
        raise SystemExit(r.returncode)

if not (REPO / ".git").exists():
    run(f"git clone --depth 1 https://github.com/OpenSenseNova/SenseNova-Decision.git {REPO}")
    run(f"git -C {REPO} fetch --depth 1 origin {REPO_SHA} && git -C {REPO} checkout {REPO_SHA}")
print("official_repo_commit", subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip(), flush=True)

# Install the Python inference dependencies that are not already present (do not downgrade torch).
for mod, pkg in [("av", "av"), ("onnx", "onnx"), ("onnxruntime", "onnxruntime"), ("bitsandbytes", "bitsandbytes")]:
    try:
        __import__(mod)
        print("present", mod, flush=True)
    except Exception as e:
        print("install", pkg, type(e).__name__, flush=True)
        run(f"{sys.executable} -m pip -q install {pkg}")

MODEL_DIR.mkdir(parents=True, exist_ok=True)
# Use huggingface_hub directly for pinned revision and include patterns.
from huggingface_hub import snapshot_download
t0 = time.time()
snapshot_download(
    repo_id=MODEL_REPO,
    revision=MODEL_SHA,
    local_dir=str(MODEL_DIR),
    allow_patterns=["model.safetensors", "model.safetensors.sha256", "native/*", "LICENSE", "NOTICE", "SHA256SUMS"],
    max_workers=8,
)
print("download_s", round(time.time() - t0, 1), flush=True)

def sha256(path, chunk=16 * 1024 * 1024):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()

weight = MODEL_DIR / "model.safetensors"
print("weight_bytes", weight.stat().st_size, flush=True)
calc = sha256(weight)
expected = None
for name in ["model.safetensors.sha256", "SHA256SUMS"]:
    p = MODEL_DIR / name
    if p.exists():
        txt = p.read_text(encoding="utf-8", errors="replace")
        print("checksum_file", name, txt[:300], flush=True)
        for line in txt.splitlines():
            if "model.safetensors" in line and len(line) >= 64:
                tok = line.replace("*", " ").split()[0]
                if len(tok) == 64 and all(c in "0123456789abcdefABCDEF" for c in tok):
                    expected = tok.lower()
                    break
        if expected:
            break
print("sha256_calc", calc, "expected", expected, "match", (expected == calc) if expected else None, flush=True)
print("files", json.dumps({p.name: p.stat().st_size for p in MODEL_DIR.iterdir() if p.is_file()}, ensure_ascii=False), flush=True)
print("native_files", [p.name for p in (MODEL_DIR / "native").glob("*")] if (MODEL_DIR / "native").exists() else [], flush=True)

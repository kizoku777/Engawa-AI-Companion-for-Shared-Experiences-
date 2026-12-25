#!/usr/bin/env python3
"""Download official SenseNova-Decision-4B GGUF Q4_K_M + F16 mmproj and build official CLI for T4 (sm75).

Note: one harness-only patch lets --worker accept `MODEL MMPROJ --worker` (official --worker binary
currently accepts only one path and therefore cannot pass mmproj). Model weights and inference math are unchanged.
"""
from __future__ import annotations
import hashlib, json, os, subprocess, sys, time
from pathlib import Path
from huggingface_hub import snapshot_download

REPO = Path("/content/SenseNova-Decision")
GGUF_DIR = REPO / "model_gguf"
REV = "017e641316c3999ecac2ffcd88f678a0280994ce"
REPO_ID = "sensenova/SenseNova-Decision-4B-GGUF-Q4"

def run(cmd, timeout=3600):
    print("+", cmd, flush=True)
    r = subprocess.run(cmd, shell=True, text=True, timeout=timeout)
    print("rc", r.returncode, flush=True)
    if r.returncode != 0: raise SystemExit(r.returncode)

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(16 << 20), b""): h.update(b)
    return h.hexdigest()

print("DOWNLOAD_GGUF_Q4", flush=True)
GGUF_DIR.mkdir(parents=True, exist_ok=True)
t0 = time.time()
snapshot_download(repo_id=REPO_ID, revision=REV, local_dir=str(GGUF_DIR),
                  allow_patterns=["SenseNova-Decision-4B-Q4_K_M.gguf", "mmproj-SenseNova-Decision-4B-F16.gguf", "SHA256SUMS", "LICENSE", "NOTICE"],
                  max_workers=8)
print("download_s", round(time.time() - t0, 1), flush=True)
for p in sorted(GGUF_DIR.iterdir()):
    if p.is_file(): print("FILE", p.name, p.stat().st_size, flush=True)
model_file = GGUF_DIR / "SenseNova-Decision-4B-Q4_K_M.gguf"
mmproj = GGUF_DIR / "mmproj-SenseNova-Decision-4B-F16.gguf"
link = GGUF_DIR / "model.gguf"
if not link.exists():
    try: link.symlink_to(model_file.name)
    except Exception: link.write_bytes(model_file.read_bytes())
sums = (GGUF_DIR / "SHA256SUMS").read_text(encoding="utf-8", errors="replace")
expected = {}
for line in sums.splitlines():
    parts = line.replace("*", " ").split()
    if len(parts) >= 2 and len(parts[0]) == 64:
        expected[parts[-1].split("/")[-1]] = parts[0].lower()
for p in [model_file, mmproj]:
    h = sha256(p)
    exp = expected.get(p.name)
    print("SHA", p.name, h, "expected", exp, "match", (h == exp) if exp else None, flush=True)

# Harness-only worker mmproj patch
src = REPO / "src/llama.cpp/tools/server/sensenova-decision-infer.cpp"
s = src.read_text(encoding="utf-8")
if "SENSENOVA_DECISION_MMPROJ" not in s:
    old = '''    if (argc != 2 && argc != 3) {
        print_usage(std::cerr);
        return 2;
    }
    const bool worker = argc == 3 && std::string(argv[2]) == "--worker";
    const char * vision_path = argc == 3 && !worker ? argv[2] : argv[1];
'''
    new = '''    if (argc < 2 || argc > 4) {
        print_usage(std::cerr);
        return 2;
    }
    const bool worker = argc >= 3 && std::string(argv[argc - 1]) == "--worker";
    const char * vision_path = nullptr;
    if (worker) {
        if (argc == 4) vision_path = argv[2];
        else if (const char * env = std::getenv("SENSENOVA_DECISION_MMPROJ")) vision_path = env;
        else vision_path = argv[1];
    } else {
        vision_path = argc == 3 ? argv[2] : argv[1];
    }
'''
    if old not in s:
        raise SystemExit("worker patch anchor not found")
    src.write_text(s.replace(old, new), encoding="utf-8")
    print("PATCHED_WORKER_MMPROJ", flush=True)

build = REPO / "build/cuda"
binary = build / "bin/sensenova-decision-infer"
if not binary.exists():
    t1 = time.time()
    run(f"cmake -S {REPO} -B {build} -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=75")
    run(f"cmake --build {build} --target sensenova-decision-infer --parallel 2")
    print("build_s", round(time.time() - t1, 1), flush=True)
print("BINARY", binary, binary.stat().st_size, flush=True)
run(f"{binary} --help")

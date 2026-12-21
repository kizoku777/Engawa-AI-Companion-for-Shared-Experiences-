#!/usr/bin/env python3
"""Colab VM job: build llama.cpp (CUDA, merged Glimmer 1.5 vision PR) and fetch official INT4 GGUF.

Runs inside the allocated A100/H100 Colab VM.  No paid API.  Writes progress/status to
/content/gl/logs/setup_glimmer.log and setup_glimmer.done.json.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path("/content/gl")
LOGS = ROOT / "logs"
MODELS = ROOT / "models"
LLAMA = ROOT / "llama.cpp"
GGUF = MODELS / "Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf"
MMPROJ = MODELS / "mmproj-Muse-Glimmer-1.5-30B-INT4.gguf"
BASE = "https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF/resolve/main/"
FILES = [
    ("Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf", GGUF, 15686273440, "ded20b3bb3e98b9872a53e6e4c59b4b2e4c77d793c9559ac5c534d415addeb91"),
    ("mmproj-Muse-Glimmer-1.5-30B-INT4.gguf", MMPROJ, 1664293760, "7b7ccaf0d05732d42c6c41add16616086cffdf426c7c55b9460db82429da2827"),
]


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def run(cmd, timeout=None, env=None) -> subprocess.CompletedProcess:
    log("$ " + " ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd], timeout=timeout, env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def sha256(path: Path, buf=8 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(buf)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def download_one(url: str, dst: Path, expected_size: int, expected_sha: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and dst.stat().st_size == expected_size:
        log(f"verify existing {dst.name} sha256 ...")
        if sha256(dst) == expected_sha:
            log(f"existing OK {dst.name}")
            return
        dst.unlink()
    # resume partial if size smaller
    for attempt in range(1, 6):
        cmd = ["curl", "-L", "--fail", "--retry", "3", "-C", "-", "-o", str(dst), url]
        log(f"download {dst.name} attempt {attempt}")
        r = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if r.returncode != 0:
            log(f"curl rc={r.returncode} out={r.stdout[-500:]}")
            time.sleep(3)
            continue
        if dst.exists() and dst.stat().st_size == expected_size:
            if sha256(dst) == expected_sha:
                log(f"download verified {dst.name}")
                return
            log(f"sha mismatch for {dst.name}; may resume corrupt, re-download from scratch")
            dst.unlink()
        else:
            log(f"size mismatch for {dst.name}: {dst.stat().st_size if dst.exists() else None} vs {expected_size}")
            time.sleep(3)
    raise RuntimeError(f"failed to download {dst.name}")


def main() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    MODELS.mkdir(parents=True, exist_ok=True)
    done_path = LOGS / "setup_glimmer.done.json"
    status = {"schema": "engawa_gl_setup_v1", "started_unix": time.time(), "ok": False}
    t0 = time.time()
    try:
        import torch
        if not torch.cuda.is_available():
            raise RuntimeError("NO CUDA")
        name = torch.cuda.get_device_name(0)
        vram_gb = torch.cuda.get_device_properties(0).total_memory / 1e9
        cap = torch.cuda.get_device_capability()
        status.update({"gpu": name, "vram_gb": vram_gb, "cap": list(cap), "torch": torch.__version__})
        log(f"GPU {name} VRAM={vram_gb:.1f}GB cap={cap} torch={torch.__version__}")
        if not any(x in name for x in ("A100", "H100", "H200", "L4")):
            raise RuntimeError(f"GPU is not A100/H100/H200/L4 (T4 forbidden): {name}")
        if cap[0] < 8:
            raise RuntimeError(f"GPU capability < 8.0: {cap}")
        if "L4" in name and vram_gb < 22.0:
            raise RuntimeError(f"L4 VRAM below 22GB: {vram_gb:.1f}")

        # Disk / RAM probe
        du = shutil.disk_usage("/content")
        status["disk_free_gb"] = du.free / 1e9
        status["ram_gb"] = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9
        log(f"disk_free={status['disk_free_gb']:.1f}GB ram={status['ram_gb']:.1f}GB")
        if du.free < 45e9:
            raise RuntimeError("insufficient free disk (<45GB) for GGUF model + build")

        # Start model downloads in background while compiling llama.cpp
        dl_errors = []
        threads = []
        for fname, dst, size, sha in FILES:
            def worker(n=fname, d=dst, s=size, h=sha):
                try:
                    download_one(BASE + n, d, s, h)
                except Exception as exc:
                    dl_errors.append(f"{n}: {exc}")
                    log(f"download error {n}: {exc}")
            th = threading.Thread(target=worker, daemon=True)
            th.start()
            threads.append(th)

        # Ensure cmake/git
        if not shutil.which("git"):
            raise RuntimeError("git missing on VM")
        env = dict(os.environ)
        env["PATH"] = "/usr/local/cuda/bin:" + env.get("PATH", "")
        if not shutil.which("cmake") or not shutil.which("ninja"):
            log("installing cmake/ninja via pip ...")
            r = run([sys.executable, "-m", "pip", "install", "-q", "cmake", "ninja"], timeout=300, env=env)
            status["pip_cmake_rc"] = r.returncode
            log(r.stdout[-1000:])
        nvcc = shutil.which("nvcc", path=env["PATH"])
        if not nvcc:
            # fallback: locate CUDA toolkit in common Colab locations or pip nvidia package
            for cand in [Path("/usr/local/cuda/bin/nvcc"), Path("/usr/local/cuda-12.8/bin/nvcc"), Path("/usr/local/cuda-12.4/bin/nvcc")]:
                if cand.exists():
                    nvcc = str(cand)
                    env["PATH"] = str(cand.parent) + ":" + env["PATH"]
                    break
        if not nvcc:
            log("nvcc missing; trying pip nvidia-cuda-nvcc-cu12")
            r = run([sys.executable, "-m", "pip", "install", "-q", "nvidia-cuda-nvcc-cu12", "nvidia-cuda-runtime-cu12"], timeout=600, env=env)
            log(r.stdout[-1500:])
            import site
            for sp in site.getsitepackages():
                for cand in Path(sp, "nvidia", "cuda_nvcc", "bin").glob("nvcc*"):
                    if cand.is_file() and not cand.suffix:
                        nvcc = str(cand)
                        env["PATH"] = str(cand.parent) + ":" + env["PATH"]
                        env["CUDACXX"] = nvcc
                        break
                if nvcc:
                    break
        status["nvcc"] = nvcc
        if nvcc:
            r = run([nvcc, "--version"], timeout=30, env=env)
            log(r.stdout.strip())
        else:
            log("WARNING: nvcc not found; CUDA build may fail")

        if not (LLAMA / ".git").exists():
            r = run(["git", "clone", "--depth", "1", "https://github.com/ggml-org/llama.cpp.git", str(LLAMA)], timeout=300)
            log(r.stdout[-1500:])
            if r.returncode != 0:
                raise RuntimeError("git clone llama.cpp failed")
        else:
            log("llama.cpp directory exists; reusing")

        r = run(["git", "-C", str(LLAMA), "log", "-1", "--format=%H %ci %s"], timeout=30)
        status["llama_commit"] = r.stdout.strip()
        log("llama.cpp " + status["llama_commit"])
        # Verify merged PR 35153 support symbol exists in mtmd/llama source
        r = run(["git", "-C", str(LLAMA), "grep", "-n", "-i", "glimmer", "--", "examples", "src", "common", "tools", "convert_hf_to_gguf.py"], timeout=60)
        status["glimmer_support_grep_lines"] = len([l for l in r.stdout.splitlines() if l.strip()])
        log("glimmer support grep lines=" + str(status["glimmer_support_grep_lines"]))
        if status["glimmer_support_grep_lines"] == 0:
            raise RuntimeError("llama.cpp checkout lacks Glimmer support (PR #35153)")

        arch = f"{cap[0]}{cap[1]}"
        build_dir = LLAMA / "build"
        server = build_dir / "bin" / "llama-server"
        if not server.exists():
            cmake = shutil.which("cmake") or str(Path(sys.executable).parent / "cmake")
            ninja = shutil.which("ninja") or str(Path(sys.executable).parent / "ninja")
            cfg = [cmake, "-S", str(LLAMA), "-B", str(build_dir),
                   f"-DCMAKE_CUDA_ARCHITECTURES={arch}", "-DGGML_CUDA=ON",
                   "-DLLAMA_CURL=OFF", "-DGGML_NATIVE=OFF", "-DCMAKE_BUILD_TYPE=Release"]
            if shutil.which("ninja") or (ninja and Path(ninja).exists()):
                cfg += ["-G", "Ninja"]
            r = run(cfg, timeout=600, env=env)
            log(r.stdout[-3000:])
            if r.returncode != 0:
                raise RuntimeError("cmake configure failed")
            jobs = max(2, min(12, (os.cpu_count() or 4)))
            r = run([cmake, "--build", str(build_dir), "--target", "llama-server", "-j", str(jobs)], timeout=2400, env=env)
            log(r.stdout[-4000:])
            if r.returncode != 0:
                # retry traditional Makefiles once if Ninja generator issue
                raise RuntimeError("llama-server build failed")
        else:
            log("llama-server binary already exists; skipping build")
        if not server.exists():
            cand = list(build_dir.rglob("llama-server*"))
            cand = [p for p in cand if p.is_file() and os.access(p, os.X_OK)]
            if cand:
                server = cand[0]
        status["llama_server"] = str(server)
        status["llama_server_exists"] = server.exists()
        log(f"llama-server exists={server.exists()} path={server}")

        for th in threads:
            th.join()
        if dl_errors:
            raise RuntimeError("download errors: " + "; ".join(dl_errors))
        for fname, dst, size, sha in FILES:
            if not dst.exists() or dst.stat().st_size != size:
                raise RuntimeError(f"missing/wrong size {dst}")
            log(f"file OK {dst.name} {size}")
        status["model_files"] = [{"path": str(d), "bytes": d.stat().st_size, "sha256_expected": s} for _, d, _, s in FILES]
        status["ok"] = server.exists() and all(d.exists() for _, d, _, _ in FILES)
        status["elapsed_s"] = time.time() - t0
    except Exception as exc:
        status["error"] = f"{type(exc).__name__}: {exc}"
        status["elapsed_s"] = time.time() - t0
        log("ERROR " + status["error"])
    status["finished_unix"] = time.time()
    done_path.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    log("wrote " + str(done_path))
    if not status.get("ok"):
        sys.exit(1)


if __name__ == "__main__":
    main()

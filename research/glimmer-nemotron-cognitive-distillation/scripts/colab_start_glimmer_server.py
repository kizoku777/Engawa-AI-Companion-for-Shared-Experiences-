#!/usr/bin/env python3
"""Start llama-server with official Muse Glimmer 1.5 30B INT4 GGUF on Colab VM and wait for health."""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

import requests

ROOT = Path("/content/gl")
LOGS = ROOT / "logs"
MODELS = ROOT / "models"
BIN = ROOT / "llama.cpp" / "build" / "bin" / "llama-server"
MODEL = MODELS / "Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf"
MMPROJ = MODELS / "mmproj-Muse-Glimmer-1.5-30B-INT4.gguf"
PIDFILE = LOGS / "llama_server.pid"
PORT = 8080


def log(msg): print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def healthy():
    try:
        r = requests.get(f"http://127.0.0.1:{PORT}/health", timeout=3)
        return r.status_code == 200
    except Exception:
        return False


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    ready_path = LOGS / "llama_server_ready.json"
    if healthy():
        log("llama-server already healthy")
        info = {"schema": "engawa_gl_server_v1", "ok": True, "already_running": True, "port": PORT}
        ready_path.write_text(json.dumps(info, indent=2), encoding="utf-8")
        return
    # clean old pid only if ours and dead
    if PIDFILE.exists():
        try:
            old = int(PIDFILE.read_text().strip())
            subprocess.run(["kill", "-0", str(old)], check=True)
            log(f"existing pid {old} alive but health failed; waiting briefly")
            for _ in range(10):
                if healthy():
                    break
                time.sleep(2)
            if healthy():
                return
            # kill our stale server
            subprocess.run(["kill", str(old)], check=False)
        except Exception:
            pass
    if not BIN.exists():
        raise SystemExit(f"llama-server missing: {BIN}")
    if not MODEL.exists() or not MMPROJ.exists():
        raise SystemExit("GGUF model missing")
    cmd = [str(BIN), "-m", str(MODEL), "--mmproj", str(MMPROJ),
           "--host", "127.0.0.1", "--port", str(PORT),
           "-ngl", "999", "-fa", "on", "-c", "8192", "--parallel", "1",
           "--image-max-tokens", "1024", "--jinja"]
    log("launching " + " ".join(cmd))
    lf = open(LOGS / "llama_server.log", "w", encoding="utf-8")
    p = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
    PIDFILE.write_text(str(p.pid), encoding="utf-8")
    t0 = time.time()
    while time.time() - t0 < 420:
        rc = p.poll()
        if rc is not None:
            tail = (LOGS / "llama_server.log").read_text(encoding="utf-8", errors="replace")[-4000:]
            raise SystemExit(f"llama-server exited rc={rc}\n{tail}")
        if healthy():
            info = {"schema": "engawa_gl_server_v1", "ok": True, "pid": p.pid, "port": PORT,
                    "elapsed_s": time.time() - t0, "cmd": cmd,
                    "model_sha256_expected": "ded20b3bb3e98b9872a53e6e4c59b4b2e4c77d793c9559ac5c534d415addeb91"}
            try:
                r = requests.get(f"http://127.0.0.1:{PORT}/props", timeout=5)
                if r.ok:
                    info["props"] = r.json()
            except Exception:
                pass
            ready_path.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
            log(f"healthy in {info['elapsed_s']:.1f}s pid={p.pid}")
            return
        time.sleep(2)
    tail = (LOGS / "llama_server.log").read_text(encoding="utf-8", errors="replace")[-4000:]
    raise SystemExit(f"health timeout\n{tail}")


if __name__ == "__main__":
    main()

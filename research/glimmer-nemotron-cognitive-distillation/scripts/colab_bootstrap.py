#!/usr/bin/env python3
"""Colab VM: verify GPU and unpack uploaded research/assets zips into /content/gl*."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path("/content/gl")
LOGS = ROOT / "logs"
ASSETS = Path("/content/gl_assets")


def main() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    status = {"schema": "engawa_gl_bootstrap_v1", "started_unix": time.time()}
    try:
        import torch
        status["cuda"] = torch.cuda.is_available()
        if torch.cuda.is_available():
            status["gpu"] = torch.cuda.get_device_name(0)
            status["vram_gb"] = torch.cuda.get_device_properties(0).total_memory / 1e9
            status["cap"] = list(torch.cuda.get_device_capability())
        for src, dst in [
            ("/content/gl_research_bundle.zip", "/content"),
            ("/content/gl_assets.zip", "/content"),
            ("/content/sweb2_shots.zip", "/content/gl_assets"),
        ]:
            p = Path(src)
            if p.exists():
                with zipfile.ZipFile(p) as z:
                    z.extractall(dst)
                print(f"unzipped {src} -> {dst} entries={len(z.namelist())}", flush=True)
            else:
                print(f"missing optional zip {src}", flush=True)
        status["research_dir_exists"] = (ROOT / "research" / "glimmer-nemotron-cognitive-distillation").exists()
        status["frames_dir_exists"] = (ASSETS / "frames_1fps" / "4-H_and_NASA").exists()
        status["sweb2_shots_exists"] = (ASSETS / "sweb2_shots" / "s0001_youtube_ja.jpg").exists()
        status["disk_free_gb"] = os.statvfs("/content").f_bavail * os.statvfs("/content").f_frsize / 1e9
        status["cpu_count"] = os.cpu_count()
        status["ok"] = bool(status["cuda"]) and status["research_dir_exists"]
    except Exception as exc:
        status["error"] = f"{type(exc).__name__}: {exc}"
        print("ERROR", status["error"], flush=True)
    status["finished_unix"] = time.time()
    (LOGS / "bootstrap.done.json").write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(status, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

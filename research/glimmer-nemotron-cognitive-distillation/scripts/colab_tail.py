#!/usr/bin/env python3
"""Executed via `colab exec --file`: print remote job status/log tail and process alive check."""
import os
import subprocess
from pathlib import Path


def main():
    log = Path(os.environ.get("GL_LOG", "/content/gl/logs/job.log"))
    pidf = Path(str(log) + ".pid")
    pid = pidf.read_text().strip() if pidf.exists() else None
    alive = False
    if pid:
        alive = subprocess.run(["kill", "-0", pid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    print(f"LOG={log} EXISTS={log.exists()} PID={pid} ALIVE={alive}")
    if log.exists():
        txt = log.read_text(encoding="utf-8", errors="replace")
        print("----- tail -----")
        print(txt[-5000:])
    done = log.with_name(log.stem + ".done.json")
    if done.exists():
        print("----- done.json -----")
        print(done.read_text(encoding="utf-8", errors="replace")[:5000])


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Executed via `colab exec --file`: print job log rc/status/tail for GL_LOG."""
import os
from pathlib import Path


def main():
    log = Path(os.environ.get("GL_LOG", "/content/gl/logs/job.log"))
    rc = Path(str(log) + ".rc")
    pidf = Path(str(log) + ".pid")
    pid = pidf.read_text().strip() if pidf.exists() else None
    print("RC", rc.read_text().strip() if rc.exists() else "RUNNING_OR_UNKNOWN")
    print("PID", pid or "")
    if log.exists():
        txt = log.read_text(encoding="utf-8", errors="replace")
        print("LOGLEN", len(txt))
        print("-----TAIL-----")
        print(txt[-3500:])


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Executed via `colab exec --file`: print job log rc/status/tail for ITK_LOG."""
import os
from pathlib import Path


def main():
    log = Path(os.environ.get("ITK_LOG", "/content/itako/logs/job.log"))
    rc = Path(str(log) + ".rc")
    pidf = Path(str(log) + ".pid")
    print("RC", rc.read_text().strip() if rc.exists() else "RUNNING_OR_UNKNOWN")
    print("PID", pidf.read_text().strip() if pidf.exists() else "")
    if log.exists():
        txt = log.read_text(encoding="utf-8", errors="replace")
        print("LOGLEN", len(txt))
        print("-----TAIL-----")
        print(txt[-4000:])


if __name__ == "__main__":
    main()

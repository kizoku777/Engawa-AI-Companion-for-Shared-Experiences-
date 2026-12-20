#!/usr/bin/env python3
"""Executed via `colab exec --file` in the Colab kernel: launch a detached VM subprocess.

Env:
  GL_CMD_JSON : JSON list command to run on the Colab VM
  GL_LOG      : log path (default /content/gl/logs/job.log)
"""
import base64
import json
import os
import subprocess
from pathlib import Path


def main():
    if os.environ.get("GL_CMD_B64"):
        cmd = json.loads(base64.b64decode(os.environ["GL_CMD_B64"]).decode("utf-8"))
    else:
        cmd = json.loads(os.environ["GL_CMD_JSON"])
    log = Path(os.environ.get("GL_LOG", "/content/gl/logs/job.log"))
    rc = Path(str(log) + ".rc")
    log.parent.mkdir(parents=True, exist_ok=True)
    if rc.exists():
        rc.unlink()
    # wrap to record exit code after command completes
    script = " ".join(__import__("shlex").quote(str(c)) for c in cmd) + f" ; echo $? > {rc}"
    f = open(log, "w", encoding="utf-8")
    p = subprocess.Popen(["/bin/bash", "-lc", script], stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
    Path(str(log) + ".pid").write_text(str(p.pid), encoding="utf-8")
    print("LAUNCHED", p.pid, str(log), json.dumps(cmd))


if __name__ == "__main__":
    main()

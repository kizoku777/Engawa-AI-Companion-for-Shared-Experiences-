#!/usr/bin/env python3
"""Executed via `colab exec --file`: launch a detached VM subprocess with log/rc markers."""
import base64
import json
import os
import shlex
import subprocess
from pathlib import Path


def main():
    cmd = json.loads(base64.b64decode(os.environ["ITK_CMD_B64"]).decode("utf-8"))
    log = Path(os.environ.get("ITK_LOG", "/content/itako/logs/job.log"))
    rc = Path(str(log) + ".rc")
    log.parent.mkdir(parents=True, exist_ok=True)
    if rc.exists():
        rc.unlink()
    script = " ".join(shlex.quote(str(c)) for c in cmd) + f" ; echo $? > {rc}"
    f = open(log, "w", encoding="utf-8")
    p = subprocess.Popen(["/bin/bash", "-lc", script], stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
    Path(str(log) + ".pid").write_text(str(p.pid), encoding="utf-8")
    print("LAUNCHED", p.pid, str(log), json.dumps(cmd))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Remote poll helper: print last lines of train.log and artifact status."""
import json
from pathlib import Path

LOG = Path("/content/a6/train.log")
OUT = Path("/content/a6/out")
if LOG.exists():
    txt = LOG.read_text(encoding="utf-8", errors="ignore")
    lines = txt.splitlines()
    print("LOG_LINES", len(lines))
    print("\n".join(lines[-12:]))
else:
    print("NO_LOG")
if OUT.exists():
    files = sorted(OUT.rglob("*"))
    print("OUT_FILES", [(str(p.relative_to(OUT)), p.stat().st_size) for p in files if p.is_file()][:40])
    print("DONE", (OUT / "train_summary.json").exists())
else:
    print("NO_OUT")

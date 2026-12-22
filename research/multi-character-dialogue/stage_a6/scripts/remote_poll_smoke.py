#!/usr/bin/env python3
"""Remote smoke poll."""
import json
from pathlib import Path
LOG = Path("/content/a6_smoke/train.log")
OUT = Path("/content/a6_smoke/out")
if LOG.exists():
    lines = LOG.read_text(encoding="utf-8", errors="ignore").splitlines()
    print("LOG_LINES", len(lines))
    print("\n".join(lines[-15:]))
else:
    print("NO_LOG")
if OUT.exists():
    print("OUT", sorted([p.name for p in OUT.rglob("*") if p.is_file()]))
    print("DONE", (OUT / "train_summary.json").exists())

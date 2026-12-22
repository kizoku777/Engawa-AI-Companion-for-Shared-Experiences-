#!/usr/bin/env python3
import json
from pathlib import Path
LOG = Path("/content/a6_full/train.log"); OUT = Path("/content/a6_full/out")
if LOG.exists():
    lines = LOG.read_text(encoding="utf-8", errors="ignore").splitlines()
    print("LOG_LINES", len(lines)); print("\n".join(lines[-12:]))
else:
    print("NO_LOG")
if OUT.exists():
    print("DONE", (OUT / "train_summary.json").exists())
else:
    print("NO_OUT")

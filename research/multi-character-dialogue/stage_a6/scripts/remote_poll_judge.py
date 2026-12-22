#!/usr/bin/env python3
import json
from pathlib import Path
LOG = Path("/content/a6_full/judge.log"); OUT = Path("/content/a6_full/judge_scores.jsonl")
if LOG.exists():
    lines = LOG.read_text(encoding="utf-8", errors="ignore").splitlines()
    print("JUDGE_LOG_LINES", len(lines)); print("\n".join(lines[-8:]))
else:
    print("NO_JUDGE_LOG")
print("JUDGE_DONE", OUT.exists())

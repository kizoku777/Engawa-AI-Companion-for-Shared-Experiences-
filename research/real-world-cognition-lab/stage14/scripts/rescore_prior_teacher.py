#!/usr/bin/env python3
"""Map prior indep (b38293d) Qwen3-VL-2B predictions onto Stage 14 dataset ids (web::/syn::/yt::) and re-score under S14 splits.
Clearly labeled PRIOR_RUN_REFERENCE (not a new Stage 14 measurement): covers only the 90 old items.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = ROOT / "inputs" / "prior" / "indep" / "results" / "sweb_teacher_pred_Qwen3-VL-2B.jsonl"
dst = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\s14_prior_teacher_mapped.jsonl")
out = []
for line in src.read_text(encoding="utf-8").splitlines():
    if not line.strip():
        continue
    r = json.loads(line)
    k, rest = r["id"].split("__", 1)
    nid = {"web": "web::", "syn": "syn::", "yt": "yt::"}[k] + rest
    task = {"web": "web_structure", "syn": "sns_structure", "yt": "yt_thumbnail"}[k]
    out.append({"id": nid, "task": task, "model": r.get("model"), "raw": r.get("raw", ""), "parsed": r.get("parsed"),
                "valid": r.get("parsed") is not None, "latency_s": r.get("latency_s"), "prior_run": "b38293d"})
dst.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
print("mapped", len(out), "->", dst)

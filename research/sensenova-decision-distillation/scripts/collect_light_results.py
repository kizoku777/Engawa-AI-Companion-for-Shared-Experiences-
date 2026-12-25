#!/usr/bin/env python3
"""Collect lightweight predictions/metrics/export metadata on Colab into one zip for Git review."""
import json, zipfile
from pathlib import Path

OUT = Path("/content/sensenova_out")
DST = Path("/content/sensenova_light_results.zip")
items = []
for rel in ["teacher_predictions.jsonl", "q4_predictions.jsonl", "runtime_measurements.json", "teacher_test3_fp16.jsonl"]:
    p = OUT / rel
    if p.exists(): items.append((p, rel))
for pat in ["students/*_val_predictions.jsonl", "students/*_test_predictions.jsonl", "students/*_history.csv", "exports/*_export_meta.json"]:
    for p in sorted(OUT.glob(pat)):
        items.append((p, str(p.relative_to(OUT))))
with zipfile.ZipFile(DST, "w", zipfile.ZIP_DEFLATED) as z:
    for p, rel in items:
        z.write(p, rel)
print(json.dumps({"zip": str(DST), "bytes": DST.stat().st_size, "files": [rel for _, rel in items]}, ensure_ascii=False))

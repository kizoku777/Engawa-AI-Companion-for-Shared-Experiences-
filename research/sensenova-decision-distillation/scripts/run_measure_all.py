#!/usr/bin/env python3
"""Measure all exported student files in separate processes and write runtime_measurements.json."""
import json, subprocess, sys
from pathlib import Path
OUT = Path("/content/sensenova_out"); EXP = OUT / "exports"; SCRIPT = Path("/content/scripts/measure_runtime.py")
rows = []
for name in ["s_img", "s_hybrid", "m_1gb"]:
    img = EXP / f"{name}_sample_image.npy"
    num = EXP / f"{name}_sample_numeric.npy"
    if not img.exists(): continue
    numeric = num.exists()
    for backend, suffixes in [("onnx", ["int8.onnx", "fp16.onnx", "fp32.onnx"]), ("tflite", ["int8.tflite", "fp32.tflite"])]:
        for suffix in suffixes:
            model = EXP / f"{name}_{suffix}"
            if not model.exists():
                continue
            cmd = [sys.executable, str(SCRIPT), "--backend", backend, "--model", str(model), "--image", str(img),
                   "--runs", "30", "--warmup", "5", "--threads", "2"]
            if numeric: cmd += ["--numeric", str(num)]
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode != 0:
                rows.append({"backend": backend, "model": model.name, "error": (r.stderr or r.stdout)[-800:]})
                print("FAIL", name, suffix, (r.stderr or r.stdout)[-500:], flush=True)
            else:
                row = json.loads(r.stdout.strip().splitlines()[-1]); row["student"] = name; rows.append(row)
                print("MEASURED", name, suffix, row.get("model_MB"), "MB p50", row.get("latency_ms_p50"), "rss", row.get("rss_after_MB"), flush=True)
(OUT / "runtime_measurements.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("RUNTIME_DONE", len(rows), flush=True)

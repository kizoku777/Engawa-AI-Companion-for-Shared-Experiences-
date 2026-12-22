#!/usr/bin/env python3
"""Runs the local evaluation/ablation/manifest pipeline after Colab artifacts are placed in models/ and results/."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"

def run(args):
    print("RUN", " ".join(str(x) for x in args), flush=True)
    p = subprocess.run([sys.executable, "-u"] + [str(x) for x in args])
    if p.returncode != 0:
        raise SystemExit(p.returncode)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--g-teacher", default="qwen2.5-7b-instruct")
    ap.add_argument("--ablation-models", nargs="*", default=[])
    args = ap.parse_args()
    run([SCRIPTS / "build_teacher_labels.py"])
    run([SCRIPTS / "evaluate_all.py", "--g-teacher", args.g_teacher])
    run([SCRIPTS / "run_analysis.py"])
    models = args.ablation_models
    if not models:
        # default: ablation of all MLP 100kb/1mb/5mb/10mb dirs found under models/
        models = [str(p.parent) for p in sorted((ROOT / "models").rglob("model.bin")) if "mlp_" in p.parent.name]
    if models:
        cmd = [SCRIPTS / "ablation_runtime.py"]
        for m in models:
            cmd += ["--model-dir", m]
        run(cmd)
    run([SCRIPTS / "summarize_metrics.py"])
    run([SCRIPTS / "verify_data_hygiene.py"])
    run([SCRIPTS / "build_manifest.py"])
    print("LOCAL_EVAL_PIPELINE_DONE")

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Reproducible end-to-end runner for the Engawa PSD Emotion Integration research (V1 + V2 + Ablation + 3x10-min)."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

def check_no_artwork():
    bad_ext = (".psd", ".png", ".webp", ".zip", ".jpg", ".jpeg")
    research_dir = os.path.abspath(os.path.join(HERE, ".."))
    for root, _, files in os.walk(research_dir):
        for fn in files:
            low = fn.lower()
            if low.endswith(bad_ext):
                raise SystemExit(f"FORBIDDEN ARTWORK FILE IN RESEARCH DIR: {os.path.join(root, fn)}")
            if low.endswith((".html", ".json", ".jsonl", ".md", ".py")):
                p = os.path.join(root, fn)
                with open(p, "r", encoding="utf-8", errors="ignore") as f:
                    txt = f.read()
                if ("data:" + "image/") in txt:
                    raise SystemExit(f"FORBIDDEN BASE64 IMAGE IN: {p}")
    print("Artwork / base64 scan: CLEAN (0 embedded images)")

def main():
    for script in [
        "build_dataset.py",
        "evaluate_methods.py",
        "build_independent_eval_v2.py",
        "evaluate_independent_and_ablation.py",
        "build_long_scenarios.py",
    ]:
        subprocess.check_call([sys.executable, os.path.join(HERE, script)])
    check_no_artwork()
    print("ALL RESEARCH SCRIPTS SUCCEEDED")

if __name__ == "__main__":
    main()

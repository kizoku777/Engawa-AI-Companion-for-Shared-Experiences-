#!/usr/bin/env python3
"""Package A6 scripts + derived training data for transient Colab upload (not committed)."""
from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATASET = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\dataset")
OUT = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\a6_bundle.zip")


def main() -> None:
    files = []
    for name in ["a6_gpu_job.py", "a6_judge.py", "a6_sim_run.py", "simulate_game.py"]:
        files.append((ROOT / "scripts" / name, f"scripts/{name}"))
    for name in ["next_utterance_train.jsonl", "next_utterance_val.jsonl", "next_utterance_test.jsonl",
                 "synthetic_train.jsonl", "quality_pairs_train.jsonl", "quality_pairs_val.jsonl", "quality_pairs_test.jsonl"]:
        p = DATASET / name
        if p.exists():
            files.append((p, f"dataset/{name}"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for src, arc in files:
            z.write(src, arc)
            print(arc, src.stat().st_size)
    print("bundle", OUT, OUT.stat().st_size)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Write TEACHER_COMPARISON.csv when GPU allocation was blocked (honest not-run rows)."""
from __future__ import annotations

import csv
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
ROWS = [
    ("qwen3_1.7b", "Qwen3", 1.7, "Apache-2.0", "Qwen/Qwen3-1.7B", "unsloth/Qwen3-1.7B-bnb-4bit (planned bnb4)", "Colab GPU (L4/A100)"),
    ("qwen3_4b", "Qwen3", 4.0, "Apache-2.0", "Qwen/Qwen3-4B", "unsloth/Qwen3-4B-bnb-4bit (planned bnb4)", "Colab GPU (L4/A100)"),
    ("qwen3_8b", "Qwen3", 8.2, "Apache-2.0", "Qwen/Qwen3-8B", "unsloth/Qwen3-8B-bnb-4bit (planned bnb4)", "Colab GPU (L4/A100)"),
    ("qwen3_14b", "Qwen3", 14.8, "Apache-2.0", "Qwen/Qwen3-14B", "unsloth/Qwen3-14B-bnb-4bit (planned bnb4)", "Colab GPU (L4/A100)"),
    ("qwen3_32b", "Qwen3", 32.8, "Apache-2.0", "Qwen/Qwen3-32B", "unsloth/Qwen3-32B-bnb-4bit (planned bnb4)", "Colab GPU (L4/A100)"),
    ("sarashina_3b", "Sarashina2.2", 3.0, "MIT", "sbintuitions/sarashina2.2-3b-instruct-v0.1", "bf16 (planned)", "Colab GPU (L4/A100)"),
    ("google/gemma-3-27b-it", "Gemma3", 27.0, "Gemma Terms of Use (gated)", "google/gemma-3-27b-it", "not used", "gated license not accepted"),
]
FIELDS = ["model", "family", "params_b", "license", "repo", "dtype", "gpu", "status", "n_prompts", "notes"]


def main() -> int:
    path = ROOT / "TEACHER_COMPARISON.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for model, fam, pb, lic, repo, dtype, gpu in ROWS:
            if model.startswith("google/"):
                w.writerow({"model": model, "family": fam, "params_b": pb, "license": lic, "repo": repo,
                            "dtype": dtype, "gpu": gpu, "status": "not_run_gated_license", "n_prompts": 0,
                            "notes": "Gated model; no license acceptance/token. Not needed for Apache/MIT substitutes."})
            else:
                w.writerow({"model": model, "family": fam, "params_b": pb, "license": lic, "repo": repo,
                            "dtype": dtype, "gpu": gpu, "status": "not_run_gpu_allocation_blocked", "n_prompts": 0,
                            "notes": "Colab A100 HTTP 503; L4/T4 precondition failed because another active assignment (engawa-s11-lead) occupied the only GPU slot. No paid API; no fabricated metrics. Planned compare set 60 prompts."})
    print("wrote", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

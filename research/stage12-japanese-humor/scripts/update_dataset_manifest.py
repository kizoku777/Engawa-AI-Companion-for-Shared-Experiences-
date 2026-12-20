#!/usr/bin/env python3
"""Refresh data/DATASET_MANIFEST.json with prompts, teacher outputs and model/results inventory."""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from s12humor.schema import sha256_file


def main() -> int:
    mf_path = ROOT / "data" / "DATASET_MANIFEST.json"
    m = json.loads(mf_path.read_text(encoding="utf-8"))
    # prompts
    prompts = {}
    for name in ("teacher_prompts_compare.jsonl", "teacher_prompts_variants.jsonl", "teacher_prompts_pilot.jsonl",
                 "teacher_prompts_manifest.json"):
        p = ROOT / "data" / name
        if p.exists():
            prompts[name] = {"sha256": sha256_file(p), "bytes": p.stat().st_size}
    m["prompt_files"] = prompts
    # external reference
    ext = ROOT / "external" / "astra_304"
    if ext.exists():
        m["astra_public_304_reference"] = {
            p.name: {"sha256": sha256_file(p), "bytes": p.stat().st_size} for p in sorted(ext.iterdir()) if p.is_file()
        }
    # teacher outputs inventory
    for tag, dirname in (("compare", "teacher_compare"), ("pilot", "teacher_pilot"), ("variants", "teacher_variants")):
        d = ROOT / "results" / dirname
        if d.exists():
            files = {p.name: {"sha256": sha256_file(p), "bytes": p.stat().st_size} for p in sorted(d.glob("*")) if p.is_file()}
            m[f"teacher_{tag}_outputs"] = {"directory": f"results/{dirname}", "files": files}
    # models inventory
    models = ROOT / "models"
    if models.exists():
        m["model_files"] = {p.name: {"sha256": sha256_file(p), "bytes": p.stat().st_size} for p in sorted(models.glob("*")) if p.is_file()}
    text = json.dumps(m, ensure_ascii=False, indent=2) + "\n"
    mf_path.write_text(text, encoding="utf-8")
    (ROOT / "DATASET_MANIFEST.json").write_text(text, encoding="utf-8")
    print("updated", mf_path, "and root DATASET_MANIFEST.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

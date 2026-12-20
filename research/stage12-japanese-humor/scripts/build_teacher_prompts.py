#!/usr/bin/env python3
"""Build teacher prompt JSONL files from frozen train split only (never eval)."""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s12humor.schema import read_jsonl, sha256_file
from s12humor.prompt import (
    SYSTEM_TEACHER, render_teacher_messages, render_variant_messages, build_compare_subset, build_variant_subset,
)


def write_prompts(path: pathlib.Path, rows: list[dict], kind: str) -> None:
    assert all(r["split"] == "train" for r in rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            msgs = render_teacher_messages(r["input"]) if kind == "main" else render_variant_messages(r["input"])
            rec = {"id": r["id"], "category": r["category"], "kind": kind, "messages": msgs}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main() -> int:
    train = read_jsonl(ROOT / "data" / "train_scenarios.jsonl")
    compare = build_compare_subset(train, per_category=3)
    variants = build_variant_subset(train, per_category=6)
    # pilot main = all train rows (1,200). Keep order deterministic from frozen train file.
    write_prompts(ROOT / "data" / "teacher_prompts_compare.jsonl", compare, "main")
    write_prompts(ROOT / "data" / "teacher_prompts_variants.jsonl", variants, "variants")
    write_prompts(ROOT / "data" / "teacher_prompts_pilot.jsonl", train, "main")
    meta = {
        "schema": "engawa-stage12-teacher-prompts-v1",
        "train_sha256": sha256_file(ROOT / "data" / "train_scenarios.jsonl"),
        "eval_used": False,
        "compare_rows": len(compare),
        "variant_rows": len(variants),
        "pilot_rows": len(train),
        "files": {
            name: {"sha256": sha256_file(ROOT / "data" / name), "bytes": (ROOT / "data" / name).stat().st_size}
            for name in ("teacher_prompts_compare.jsonl", "teacher_prompts_variants.jsonl", "teacher_prompts_pilot.jsonl")
        },
        "note": "Prompts contain only model input fields; labels are never included. Compare/variant subsets come from train only.",
    }
    (ROOT / "data" / "teacher_prompts_manifest.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

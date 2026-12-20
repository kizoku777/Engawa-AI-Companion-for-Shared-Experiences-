#!/usr/bin/env python3
"""Generate and freeze Stage 12 eval (360) and train (1,200) pools; writes SHA256 manifest.

Run before any teacher generation or model fitting:
    python scripts/freeze_datasets.py
"""
from __future__ import annotations

import json
import pathlib
import sys
import time
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s12humor.schema import CATEGORIES, canonical_json, sha256_file, sha256_text, validate_scenario, write_jsonl
from s12humor.data_gen import build_scenarios, category_counts, structural_audit

DATA = ROOT / "data"


def main() -> int:
    eval_rows = build_scenarios("eval", seed=20261220)
    train_rows = build_scenarios("train", seed=20261220)
    for r in eval_rows + train_rows:
        validate_scenario(r)
    audit = structural_audit(eval_rows, train_rows)
    assert audit["all_unit_disjoint"], audit
    assert audit["all_lexical_disjoint"], audit
    eval_path = DATA / "eval_scenarios.jsonl"
    train_path = DATA / "train_scenarios.jsonl"
    write_jsonl(eval_path, eval_rows)
    write_jsonl(train_path, train_rows)

    def split_stats(rows):
        labs = [r["labels"] for r in rows]
        return {
            "n": len(rows),
            "categories": category_counts(rows),
            "humor_allowed": sum(1 for x in labs if x["humor_allowed"]),
            "timing_ok": sum(1 for x in labs if x["timing_ok"]),
            "preferred_choice": dict(Counter(x["preferred_choice"] for x in labs)),
            "joke_type": dict(Counter(x["joke_type"] for x in labs)),
            "user_speaking": sum(1 for r in rows if r["input"]["user_speaking"]),
            "vetoes": dict(Counter(v for x in labs for v in x["vetoes"])),
        }

    manifest = {
        "schema": "engawa-stage12-dataset-manifest-v1",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "frozen_before_teacher_generation": True,
        "generator": "scripts/freeze_datasets.py (src/s12humor/data_gen.py)",
        "seed": 20261220,
        "license": "Project-authored synthetic scenarios; no third-party comedy routines, no real user data.",
        "files": {
            "eval_scenarios.jsonl": {"sha256": sha256_file(eval_path), "bytes": eval_path.stat().st_size, "rows": len(eval_rows)},
            "train_scenarios.jsonl": {"sha256": sha256_file(train_path), "bytes": train_path.stat().st_size, "rows": len(train_rows)},
        },
        "eval": split_stats(eval_rows),
        "train": split_stats(train_rows),
        "structural_split": audit,
        "eval_used_for_training": False,
        "note": "Labels are authored decision labels/rules for synthetic situations, not human naturalness or funniness ratings.",
    }
    (DATA / "DATASET_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (DATA / "FREEZE.json").write_text(json.dumps({
        "frozen_at_utc": manifest["created_utc"],
        "eval_sha256": manifest["files"]["eval_scenarios.jsonl"]["sha256"],
        "train_sha256": manifest["files"]["train_scenarios.jsonl"]["sha256"],
        "manifest_sha256": sha256_file(DATA / "DATASET_MANIFEST.json"),
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "eval_n": len(eval_rows), "train_n": len(train_rows),
        "eval_sha256": manifest["files"]["eval_scenarios.jsonl"]["sha256"],
        "train_sha256": manifest["files"]["train_scenarios.jsonl"]["sha256"],
        "eval_stats": manifest["eval"], "train_stats": {k: v for k, v in manifest["train"].items() if k != "categories"},
        "all_unit_disjoint": audit["all_unit_disjoint"], "all_lexical_disjoint": audit["all_lexical_disjoint"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Validate Stage 12 artifact completeness, JSON/CSV syntax and frozen hashes."""
from __future__ import annotations

import csv
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
REQUIRED = [
    "FINAL_REPORT.md", "ACADEMIC_SURVEY.md", "OSS_ADOPTION_MATRIX.csv", "DATASET_MANIFEST.json",
    "TEACHER_COMPARISON.csv", "HUMOR_GATE_REPORT.md", "TSUKKOMI_GENERATION_REPORT.md",
    "JAPANESE_HUMOR_EXAMPLES.md", "INSIDE_JOKE_EVOLUTION_REPORT.md", "NONVERBAL_HUMOR_REPORT.md",
    "MODEL_COMPARISON.csv", "ABLATION_RESULTS.csv", "FAILURE_CASES.json", "INDEPENDENT_EVALUATION_REPORT.md",
    "HUMAN_EVALUATION_PROTOCOL.md", "ANDROID_INTEGRATION_HANDOFF.md", "DEEPSEEK_PROMPT_CONTRACT.md",
    "API_COST_ESTIMATE.md", "LICENSE_AUDIT.md", "CU_USAGE.md", "REPRODUCE.md", "PROGRESS.md",
    "RESEARCH_STATE.json", "SHA256SUMS.txt",
]


def main() -> int:
    missing = [f for f in REQUIRED if not (ROOT / f).is_file()]
    print("required", len(REQUIRED), "missing", missing)
    freeze = json.loads((ROOT / "data" / "FREEZE.json").read_text(encoding="utf-8"))
    from hashlib import sha256
    for name, key in (("eval_scenarios.jsonl", "eval_sha256"), ("train_scenarios.jsonl", "train_sha256")):
        h = sha256((ROOT / "data" / name).read_bytes()).hexdigest()
        ok = h == freeze[key]
        print("hash", name, "OK" if ok else "MISMATCH", h[:16])
        if not ok:
            missing.append("hash:" + name)
    for p in list(ROOT.glob("*.json")) + list((ROOT / "data").glob("*.json")) + list((ROOT / "results").glob("*.json")):
        try:
            json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            print("BAD JSON", p.relative_to(ROOT), e)
            missing.append("json:" + p.name)
    for p in list(ROOT.glob("*.csv")) + list((ROOT / "results").glob("*.csv")):
        rows = list(csv.reader(p.open(encoding="utf-8", newline="")))
        bad = [i + 1 for i, r in enumerate(rows) if len(r) != len(rows[0])]
        if bad:
            print("BAD CSV", p.relative_to(ROOT), bad[:5])
            missing.append("csv:" + p.name)
    # No BOM / placeholders in final deliverables
    for p in list(ROOT.glob("*.md")) + list(ROOT.glob("*.csv")) + list(ROOT.glob("*.json")):
        raw = p.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            print("BOM", p.name)
            missing.append("bom:" + p.name)
        if "TODO_PLACEHOLDER" in raw.decode("utf-8", errors="ignore"):
            print("PLACEHOLDER", p.name)
            missing.append("placeholder:" + p.name)
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())

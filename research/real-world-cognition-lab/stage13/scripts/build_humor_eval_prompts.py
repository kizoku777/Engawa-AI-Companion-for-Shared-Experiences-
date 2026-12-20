#!/usr/bin/env python3
"""Stage 13 Phase 4: build teacher prompt JSONL from the frozen Stage 12 eval split (360 rows).

The prompts use the unchanged Stage 12 prompt builder (s12humor.prompt.render_teacher_messages) and contain only
model input fields (no labels). They are for independent teacher comparison on the authored eval scenarios; the
authored labels themselves are NOT human ground truth (see Stage 12 HUMAN_EVALUATION_PROTOCOL.md).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIOR = ROOT / "inputs" / "prior" / "stage12"
sys.path.insert(0, str(PRIOR / "src"))

from s12humor.prompt import render_teacher_messages  # noqa: E402


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    eval_path = PRIOR / "data" / "eval_scenarios.jsonl"
    rows = [json.loads(l) for l in eval_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    out_dir = ROOT / "data"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / "humor_teacher_prompts_eval.jsonl"
    with out_path.open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            msgs = render_teacher_messages(r["input"])
            rec = {"id": r["id"], "category": r["category"], "kind": "main", "messages": msgs}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    man = {
        "schema": "engawa-stage13-humor-teacher-prompts-v1",
        "source_eval": "inputs/prior/stage12/data/eval_scenarios.jsonl",
        "source_eval_sha256": sha256(eval_path),
        "n_prompts": len(rows),
        "file": "data/humor_teacher_prompts_eval.jsonl",
        "sha256": sha256(out_path),
        "bytes": out_path.stat().st_size,
        "note": ("Prompts are built from the frozen Stage 12 eval split with the unchanged Stage 12 prompt builder; "
                 "labels are never included. Eval-authored labels are researcher-authored, not human ground truth."),
    }
    (out_dir / "humor_teacher_prompts_eval_manifest.json").write_text(
        json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(man, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

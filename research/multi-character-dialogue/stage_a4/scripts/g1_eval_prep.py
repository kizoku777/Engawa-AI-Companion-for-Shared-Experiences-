#!/usr/bin/env python3
"""G1-EVAL-PREP: prepare the fixed G1 judge rubric artifacts and blind human rating sheet.

No GPU, no model calls, no network. The human sheet is generated from the 16
explicitly authored, non-cycling held-out scenarios in g1_authored_contexts.py
with deterministic Fisher-Yates randomization and method labels hidden. If
--teacher is not supplied (the current BLOCKED_GPU case), the sheet contains the
48 blinded slots with blank dialogue and blank score cells; the script can
deterministically populate the same slots once G1-A4-E1 single-event outputs exist.

G10 SchemaFsm / constrained decoding / one-shot multi-event outputs are excluded.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
STAGE_A3 = RESEARCH_DIR / "stage_a3"
for _p in (HERE, STAGE_A3 / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from g1_authored_contexts import (  # noqa: E402
    assert_no_overlap_with_legacy_contexts,
    context_split,
    make_g1_contexts,
    validate_g1_contexts,
)
from g1_visibility import visible_events_for_row  # noqa: E402

METHODS = ("C_normal", "D_A3", "D_A4")
DEFAULT_N_CTX = 16
DEFAULT_SEED = 20261222

PREREG_PATH = STAGE_A4 / "results" / "g1_preregistration.json"
RUBRIC_PATH = STAGE_A4 / "results" / "g1_judge_rubric.json"
TAXONOMY_PATH = STAGE_A4 / "results" / "g1_rejection_taxonomy.json"

SHEET_COLUMNS = [
    "sample_id",
    "context_summary",
    "dialogue",
    "naturalness_jp_1to5",
    "coherence_1to5",
    "repetition_1to5",
    "example_mimicry_0_1",
    "user_reply_quality_1to5",
    "overall_g1_1to5",
    "rater_id",
    "rater_notes",
]
SCORE_COLUMNS = [
    "naturalness_jp_1to5",
    "coherence_1to5",
    "repetition_1to5",
    "example_mimicry_0_1",
    "user_reply_quality_1to5",
    "overall_g1_1to5",
]


def write_text_lf(path: Path, text: str):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def context_summary(ctx: dict) -> str:
    """Rater-visible context, with no context id and no condition/method label."""
    mems = " / ".join(str(m.get("text", "")) for m in ctx.get("memories", []) if m.get("text"))
    return "\n".join(
        [
            f"A: {ctx.get('persona_a', '')}",
            f"B: {ctx.get('persona_b', '')}",
            f"関係: {ctx.get('relationship_stage', '')}",
            f"場面: {ctx.get('scene', {}).get('world', '')}",
            f"記憶: {mems}",
        ]
    )


def context_has_user_turn(context_index: int) -> bool:
    """Preregistered user-turn schedule: turns 1/2 for every third context."""
    return int(context_index) % 3 == 0


def context_user_turns(context_index: int) -> list[int]:
    return [1, 2] if context_has_user_turn(context_index) else []


def render_utterance(speaker, text: str) -> str:
    return f"{speaker}: {text}"


def render_conversation(rows: list[dict]) -> str:
    lines: list[str] = []
    for row in sorted(rows, key=lambda r: int(r.get("turn", 0))):
        user_text = row.get("user_text")
        if user_text:
            lines.append(f"ユーザー: {user_text}")
        for ev in visible_events_for_row(row):
            if not isinstance(ev, dict):
                continue
            if ev.get("speaker") == "SILENCE" or ev.get("kind") == "silence":
                lines.append("（沈黙）")
            elif ev.get("text"):
                lines.append(render_utterance(ev.get("speaker", "?"), str(ev.get("text"))))
    return "\n".join(lines)


def build_blind_items(n_ctx: int, seed: int, teacher_path: Path | None = None):
    contexts = make_g1_contexts()
    if n_ctx != len(contexts):
        raise ValueError(f"G1 authored context table has {len(contexts)} rows; requested n_ctx={n_ctx}")
    validate_g1_contexts(contexts)
    assert_no_overlap_with_legacy_contexts(offsets=(0, 200, 400), n=16)
    by_ctx = {c["context_id"]: c for c in contexts}
    teacher: dict[tuple[str, str], list[dict]] = {}
    status = "BLOCKED_GPU_NO_G1_SINGLE_EVENT_OUTPUTS"
    missing: list[str] = []
    if teacher_path is not None:
        if not teacher_path.exists():
            raise FileNotFoundError(teacher_path)
        for row in load_jsonl(teacher_path):
            key = (row.get("context_id"), row.get("method"))
            teacher.setdefault(key, []).append(row)
        expected = {(cid, m) for cid in by_ctx for m in METHODS}
        for cid, m in sorted(expected):
            got = teacher.get((cid, m), [])
            if not got:
                missing.append(f"{cid}:{m}")
            elif len(got) < 3:
                missing.append(f"{cid}:{m}:turns={len(got)}/3")
        status = "INCOMPLETE_TEACHER_OUTPUTS" if missing else "POPULATED_FROM_G1_SINGLE_EVENT_OUTPUTS"

    items = []
    for idx, ctx in enumerate(contexts):
        cid = ctx["context_id"]
        user_turns = context_user_turns(idx)
        for method in METHODS:
            rows = teacher.get((cid, method), []) if teacher_path is not None else []
            dialogue = render_conversation(rows) if rows else ""
            items.append(
                {
                    "context_id": cid,
                    "context_split": context_split(cid),
                    "method": method,
                    "context_summary": context_summary(ctx),
                    "dialogue": dialogue,
                    "turns_present": len(rows),
                    "has_user_turn": bool(user_turns),
                    "user_turns": list(user_turns),
                }
            )

    rng = random.Random(seed)
    rng.shuffle(items)
    samples = []
    for idx, item in enumerate(items, start=1):
        sample_id = f"G1H_{idx:03d}"
        samples.append({"sample_id": sample_id, **item})
    return samples, contexts, status, missing


def write_outputs(samples, contexts, status, missing, out_dir: Path, seed: int, n_ctx: int):
    out_dir.mkdir(parents=True, exist_ok=True)
    sheet_path = out_dir / "g1_human_rating_sheet.csv"
    key_path = out_dir / "g1_human_scoring_key.json"

    with open(sheet_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(SHEET_COLUMNS)
        for s in samples:
            writer.writerow(
                [
                    s["sample_id"],
                    s["context_summary"],
                    s["dialogue"],
                    "",  # naturalness_jp_1to5
                    "",  # coherence_1to5
                    "",  # repetition_1to5
                    "",  # example_mimicry_0_1
                    "",  # user_reply_quality_1to5
                    "",  # overall_g1_1to5
                    "",  # rater_id
                    "",  # rater_notes
                ]
            )

    sheet_bytes = sheet_path.read_bytes()
    sheet_text = sheet_bytes.decode("utf-8-sig")
    method_leaks = [m for m in METHODS if m in sheet_text]
    context_id_leaks = [c["context_id"] for c in contexts if c["context_id"] in sheet_text]
    parsed_rows = list(csv.DictReader(sheet_text.splitlines()))
    score_blanks_ok = len(parsed_rows) == len(samples) and all(
        row[k] == "" for row in parsed_rows for k in SCORE_COLUMNS
    )
    if method_leaks or context_id_leaks or not score_blanks_ok:
        raise AssertionError(
            f"blinding/blank check failed: methods={method_leaks} contexts={context_id_leaks} blanks={score_blanks_ok}"
        )

    key = {
        "schema": "engawa-g1-human-scoring-key-v1",
        "goal_id": "G1",
        "note": "Human evaluation NOT performed; CSV score columns are blank. Key must not be shown to raters until ratings are frozen.",
        "status": status,
        "achieved_claim": False,
        "passed": False,
        "g1_a4_e1_status": "BLOCKED_GPU" if status == "BLOCKED_GPU_NO_G1_SINGLE_EVENT_OUTPUTS" else status,
        "randomization": {
            "seed": seed,
            "method": "Fisher-Yates shuffle over 16 contexts x 3 conditions using Python random.Random(seed)",
            "item_order": "shuffled",
            "condition_labels_visible_to_raters": False,
            "context_ids_visible_to_raters": False,
        },
        "n": len(samples),
        "condition_counts": dict(Counter(s["method"] for s in samples)),
        "context_counts": dict(Counter(s["context_id"] for s in samples)),
        "fresh_contexts": {
            "generator": "stage_a4/scripts/g1_authored_contexts.py:make_g1_contexts",
            "n_contexts": n_ctx,
            "context_ids": [c["context_id"] for c in contexts],
            "pairwise_distinct": len({context_summary(c) for c in contexts}) == n_ctx,
            "zero_overlap_with_legacy_offsets_0_200_400": True,
            "note": "Explicit 16-row authored table; no modulo indexing over legacy PERSONA_PAIRS/SCENES/rel_stage.",
        },
        "teacher_dialogue_status": status,
        "missing_teacher_items": missing,
        "sheet_sha256": sha256_bytes(sheet_bytes),
        "rubric_sha256": sha256_file(RUBRIC_PATH) if RUBRIC_PATH.exists() else None,
        "preregistration_sha256": sha256_file(PREREG_PATH) if PREREG_PATH.exists() else None,
        "taxonomy_sha256": sha256_file(TAXONOMY_PATH) if TAXONOMY_PATH.exists() else None,
        "blinding_check": {
            "method_names_in_sheet": method_leaks,
            "context_ids_in_sheet": context_id_leaks,
            "all_score_cells_blank": score_blanks_ok,
        },
        "samples": [
            {
                "sample_id": s["sample_id"],
                "context_id": s["context_id"],
                "context_split": s["context_split"],
                "method_hidden": True,
                "_method": s["method"],
                "turns_present": s["turns_present"],
                "has_user_turn": bool(s.get("has_user_turn")),
                "user_turns": list(s.get("user_turns") or []),
            }
            for s in samples
        ],
    }
    # LF line endings so the stored hashes match fresh checkouts
    write_text_lf(key_path, json.dumps(key, ensure_ascii=False, indent=2) + "\n")
    return sheet_path, key_path, key


def validate_prep_artifacts():
    """Validate that the fixed rubric/prereg/taxonomy exist and cover required G1 fields."""
    prereg = load_json(PREREG_PATH)
    rubric = load_json(RUBRIC_PATH)
    taxonomy = load_json(TAXONOMY_PATH)
    dim_keys = [d["key"] for d in rubric["dimensions"]]
    required_dims = {"naturalness_jp", "coherence", "repetition", "example_mimicry", "user_reply_quality"}
    assert required_dims.issubset(dim_keys), required_dims - set(dim_keys)
    assert rubric["blind_to_condition"] is True
    assert prereg["goal_id"] == "G1"
    assert prereg["goal_status"] == "RESEARCHING"
    assert prereg["passed"] is False and prereg["achieved"] is False and prereg["achieved_claim"] is False
    assert prereg["resource_gate"]["status"] == "BLOCKED_GPU"
    assert prereg["resource_gate"]["gpu_used_this_turn"] is False
    assert prereg["resource_gate"]["paid_api_calls"] == 0
    assert prereg["decision_gate"]["current_gate_status"]["judge_gate_passed"] is False
    assert prereg["decision_gate"]["current_gate_status"]["human_gate_passed"] is False
    assert taxonomy["achievement_claim_allowed"] is False
    assert set(taxonomy["categories"]) == {
        "example_mimicry",
        "semantic_repetition",
        "user_echo",
        "mid_utterance_truncation",
        "prompt_meta_leakage",
    }
    return {"prereg": prereg, "rubric": rubric, "taxonomy": taxonomy}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(STAGE_A4 / "human_eval"))
    ap.add_argument("--teacher", default=None, help="Optional future G1-A4-E1 single-event teacher JSONL")
    ap.add_argument("--n-ctx", type=int, default=DEFAULT_N_CTX)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = ap.parse_args()

    validate_prep_artifacts()
    samples, contexts, status, missing = build_blind_items(
        args.n_ctx, args.seed, Path(args.teacher) if args.teacher else None
    )
    sheet_path, key_path, key = write_outputs(
        samples, contexts, status, missing, Path(args.out_dir), args.seed, args.n_ctx
    )
    print(
        "G1_EVAL_PREP_DONE",
        json.dumps(
            {
                "sheet": str(sheet_path),
                "key": str(key_path),
                "status": status,
                "n": key["n"],
                "condition_counts": key["condition_counts"],
                "sheet_sha256": key["sheet_sha256"],
            },
            ensure_ascii=False,
        ),
    )


if __name__ == "__main__":
    main()

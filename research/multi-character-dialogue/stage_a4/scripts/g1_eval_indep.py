#!/usr/bin/env python3
"""G1-EVAL-INDEP-003 independent evaluation aggregation (CPU-only).

Scores the 48 blinded condition-context dialogues (16 fresh authored contexts x
3 conditions) with a different-family, non-Qwen judge using
g1_judge_rubric.json v1.0.0 at temperature 0, paired bootstrap B=10000 seed
20261222, primary endpoint naturalness_jp. It enforces the F4 fix: every item
with a user utterance must have a non-null user_reply_quality score; a null on a
user-present item is a hard judge-format error (not silently dropped).

Human gate aggregation reads the frozen 48-item blind sheet + hidden key only
after ratings are frozen, requires >=2 raters and >=90% coverage, and applies
the preregistered J1-J5 / H1-H3 gates. No model calls, GPU, or human scores are
fabricated here: absent inputs yield an honest blocked/not-achieved status.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
REPO_ROOT = RESEARCH_DIR.parents[1]

PREREG_PATH = STAGE_A4 / "results" / "g1_preregistration.json"
RUBRIC_PATH = STAGE_A4 / "results" / "g1_judge_rubric.json"
SHEET_PATH = STAGE_A4 / "human_eval" / "g1_human_rating_sheet.csv"
KEY_PATH = STAGE_A4 / "human_eval" / "g1_human_scoring_key.json"
DEFAULT_OUT = STAGE_A4 / "results" / "g1_eval_indep_status.json"

METHODS = ("C_normal", "D_A3", "D_A4")
REQUIRED_INT_DIMS = ("naturalness_jp", "coherence", "repetition", "overall_g1")
REQUIRED_BOOL_DIMS = ("example_mimicry", "incoherence_flag", "meta_leakage_flag")
PLACEHOLDER_REASONS = {"", "短い理由", "理由"}
BOOTSTRAP_RESAMPLES = 10000
BOOTSTRAP_SEED = 20261222


def _rel(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix() if path.is_relative_to(REPO_ROOT) else str(path)


def assert_non_qwen_judge(model_id: str) -> str:
    name = str(model_id or "").strip()
    if not name:
        raise ValueError("judge_model is required")
    if "qwen" in name.lower():
        raise ValueError(f"G1-EVAL-INDEP-003 requires a different-family non-Qwen judge; got {name!r}")
    return name


def validate_judge_item(item: dict) -> dict:
    """Validate one judge item; hard-fail when user_reply_quality is null on user-present items."""
    user_present = bool(item.get("user_texts")) or bool(item.get("user_present"))
    if item.get("parse_ok") is False:
        raise ValueError("judge parse_ok is false")
    scores = item.get("scores")
    if not isinstance(scores, dict):
        raise ValueError("missing judge scores object")
    out = {"user_present": user_present}
    for key in REQUIRED_INT_DIMS:
        v = scores.get(key)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"missing/invalid integer score: {key}")
        iv = int(v)
        if not (1 <= iv <= 5):
            raise ValueError(f"score out of range 1..5: {key}={v}")
        out[key] = iv
    urq = scores.get("user_reply_quality", scores.get("user_reply"))
    if user_present:
        if urq is None:
            raise ValueError("USER_REPLY_NULL_ON_USER_PRESENT")
        if isinstance(urq, bool) or not isinstance(urq, (int, float)) or not (1 <= int(urq) <= 5):
            raise ValueError(f"invalid user_reply_quality on user-present item: {urq!r}")
        out["user_reply_quality"] = int(urq)
    else:
        if urq is not None:
            raise ValueError("user_reply_quality must be null when no user utterance is present")
        out["user_reply_quality"] = None
    for key in REQUIRED_BOOL_DIMS:
        v = scores.get(key)
        if not isinstance(v, bool):
            raise ValueError(f"missing/invalid boolean flag: {key}")
        out[key] = v
    reason = str(scores.get("reason", "") or "").strip()
    if reason in PLACEHOLDER_REASONS or len(reason) > 80:
        raise ValueError("placeholder or overly long judge reason")
    out["reason"] = reason
    out["context_id"] = item.get("context_id")
    out["method"] = item.get("method")
    out["judge_model"] = assert_non_qwen_judge(item.get("judge_model"))
    return out


def paired_bootstrap(diffs: list[float], n_resamples: int = BOOTSTRAP_RESAMPLES, seed: int = BOOTSTRAP_SEED) -> dict | None:
    if not diffs:
        return None
    rng = random.Random(seed)
    n = len(diffs)
    means = []
    for _ in range(n_resamples):
        total = 0.0
        for _ in range(n):
            total += diffs[rng.randrange(n)]
        means.append(total / n)
    means.sort()
    lo = means[int(0.025 * (len(means) - 1))]
    hi = means[int(0.975 * (len(means) - 1))]
    return {
        "mean": round(statistics.mean(diffs), 4),
        "ci95_low": round(lo, 4),
        "ci95_high": round(hi, 4),
        "n": n,
        "resamples": n_resamples,
        "seed": seed,
    }


def apply_judge_gates(items: list[dict], screening_flags: dict | None = None) -> dict:
    """Apply preregistered J1-J5 gates. items must contain all 48 validated judge items."""
    validated = [validate_judge_item(it) for it in items]
    if len(validated) != 48:
        raise ValueError(f"expected 48 judged condition-context items; got {len(validated)}")
    by_cm = {(it["context_id"], it["method"]): it for it in validated}
    contexts = sorted({it["context_id"] for it in validated})
    if len(contexts) != 16:
        raise ValueError(f"expected 16 paired contexts; got {len(contexts)}")

    def paired(key: str, a: str = "D_A4", b: str = "C_normal"):
        diffs, va, vb = [], [], []
        for cid in contexts:
            ia, ib = by_cm.get((cid, a)), by_cm.get((cid, b))
            if not ia or not ib:
                raise ValueError(f"missing paired item for {cid}: {a}/{b}")
            va.append(float(ia[key]))
            vb.append(float(ib[key]))
            diffs.append(float(ia[key]) - float(ib[key]))
        return {"mean_a": statistics.mean(va), "mean_b": statistics.mean(vb), "bootstrap": paired_bootstrap(diffs)}

    nat = paired("naturalness_jp")
    ov = paired("overall_g1")
    j1 = nat["mean_a"] >= nat["mean_b"] and nat["bootstrap"]["ci95_low"] >= -0.25
    j2 = ov["mean_a"] >= ov["mean_b"] and ov["bootstrap"]["ci95_low"] >= -0.25

    def rate(method: str, key: str) -> float:
        vals = [1.0 if by_cm[(cid, method)][key] else 0.0 for cid in contexts]
        return statistics.mean(vals)

    mimic_a, mimic_b = rate("D_A4", "example_mimicry"), rate("C_normal", "example_mimicry")
    j3 = mimic_a <= 0.02 and mimic_a - mimic_b <= 0.02
    j4 = (
        rate("D_A4", "incoherence_flag") <= 0.05
        and rate("D_A4", "meta_leakage_flag") <= 0.02
        and rate("D_A4", "incoherence_flag") - rate("C_normal", "incoherence_flag") <= 0.05
        and rate("D_A4", "meta_leakage_flag") - rate("C_normal", "meta_leakage_flag") <= 0.05
    )
    user_present_items = [it for it in validated if it["user_present"]]
    j5 = len(validated) == 48 and all(
        it["user_reply_quality"] is not None for it in user_present_items
    )
    passed = bool(j1 and j2 and j3 and j4 and j5)
    return {
        "judge_gate_passed": passed,
        "gates": {
            "J1_non_inferior_naturalness": bool(j1),
            "J2_non_inferior_overall": bool(j2),
            "J3_no_example_mimicry": bool(j3),
            "J4_quality_flags": bool(j4),
            "J5_judge_complete": bool(j5),
        },
        "naturalness_jp": nat,
        "overall_g1": ov,
        "mimicry_rate": {"D_A4": mimic_a, "C_normal": mimic_b},
        "user_present_items": len(user_present_items),
        "user_reply_nonnull_items": sum(1 for it in user_present_items if it["user_reply_quality"] is not None),
        "judge_models": sorted({it["judge_model"] for it in validated}),
    }


def apply_human_gates(ratings: dict, frozen_before_unblind: bool) -> dict:
    """ratings: {sample_id: [rater dicts]} for 48 blind samples with hidden key mapping."""
    key = json.loads(KEY_PATH.read_text(encoding="utf-8"))
    sample_meta = {s["sample_id"]: s for s in key["samples"]}
    if not frozen_before_unblind:
        raise ValueError("human ratings must be frozen before unblinding")
    raters = sorted({r for rs in ratings.values() for r in rs for r in [r.get("rater_id")] if r})
    total_cells = 48 * max(1, len(raters))
    completed = sum(
        1
        for sid in sample_meta
        for r in ratings.get(sid, [])
        if r.get("naturalness_jp_1to5") not in (None, "") and r.get("rater_id")
    )
    coverage = completed / total_cells if total_cells else 0.0
    enough_raters = len(raters) >= 2
    coverage_ok = coverage >= 0.90

    def cond_mean(cond: str, field: str):
        by_ctx = {}
        for sid, meta in sample_meta.items():
            if meta["_method"] != cond:
                continue
            vals = [float(r[field]) for r in ratings.get(sid, []) if r.get(field) not in (None, "")]
            if vals:
                by_ctx[meta["context_id"]] = statistics.mean(vals)
        return by_ctx

    a_nat, b_nat = cond_mean("D_A4", "naturalness_jp_1to5"), cond_mean("C_normal", "naturalness_jp_1to5")
    common = sorted(set(a_nat) & set(b_nat))
    diffs = [a_nat[cid] - b_nat[cid] for cid in common]
    bs = paired_bootstrap(diffs)
    h1 = (
        len(common) == 16
        and statistics.mean(a_nat[c] for c in common) >= statistics.mean(b_nat[c] for c in common)
        and bs is not None
        and bs["ci95_low"] >= -0.25
    )
    h2 = True
    for cond in ("D_A4", "C_normal"):
        bad = 0
        for sid, meta in sample_meta.items():
            if meta["_method"] != cond:
                continue
            rs = ratings.get(sid, [])
            if not rs:
                continue
            nouns = sum(1 for r in rs if str(r.get("naturalness_jp_1to5", "")) in ("1", "2"))
            mimic_votes = sum(1 for r in rs if str(r.get("example_mimicry_0_1", "")) == "1")
            if nouns > len(rs) / 2 or mimic_votes > len(rs) / 2:
                bad += 1
        if bad / 16 > 0.10:
            h2 = False
    h3 = coverage_ok and enough_raters and all(len(ratings.get(sid, [])) >= 2 for sid in sample_meta)
    passed = bool(enough_raters and coverage_ok and h1 and h2 and h3)
    return {
        "human_gate_passed": passed,
        "gates": {
            "H1_non_inferior_naturalness": bool(h1),
            "H2_no_majority_rejection": bool(h2),
            "H3_no_placeholder_or_missing_scores": bool(h3),
        },
        "n_raters": len(raters),
        "coverage": round(coverage, 4),
        "required_min_raters": 2,
        "required_min_coverage": 0.90,
        "naturalness_diff_bootstrap": bs,
        "frozen_before_unblind": bool(frozen_before_unblind),
    }


def build_status(judge_items: list[dict] | None = None, human_ratings: dict | None = None, human_frozen: bool = False) -> dict:
    prereg = json.loads(PREREG_PATH.read_text(encoding="utf-8"))
    rubric = json.loads(RUBRIC_PATH.read_text(encoding="utf-8"))
    if not judge_items and not human_ratings:
        status = {
            "schema": "engawa-g1-eval-indep-status-v1",
            "experiment_id": "G1-EVAL-INDEP-003",
            "status": "BLOCKED_NO_INDEPENDENT_JUDGE_OR_HUMAN_RATINGS",
            "goal_status": "RESEARCHING",
            "passed": False,
            "achieved": False,
            "achieved_claim": False,
            "g1_evidence": False,
            "gpu_used": False,
            "paid_api_calls": 0,
            "judge_gate_passed": False,
            "human_gate_passed": False,
            "independent_judge_ratings": 0,
            "blind_human_ratings": 0,
            "rubric_version": rubric["version"],
            "rubric_sha256": hashlib.sha256(RUBRIC_PATH.read_bytes()).hexdigest(),
            "primary_endpoint": "naturalness_jp",
            "paired_bootstrap_resamples": BOOTSTRAP_RESAMPLES,
            "paired_bootstrap_seed": BOOTSTRAP_SEED,
            "f4_user_reply_null_fix": "user_reply_quality must be non-null on every user-present item; null raises USER_REPLY_NULL_ON_USER_PRESENT",
            "prereg_goal_status": prereg.get("goal_status"),
            "limitations": [
                "No different-family non-Qwen judge outputs exist yet.",
                "Zero blind human ratings exist yet (sheet remains blank).",
                "This is a CPU-only readiness/contract verification, not a G1 evaluation result.",
            ],
        }
        return status
    judge_block = apply_judge_gates(judge_items) if judge_items else {"judge_gate_passed": False}
    human_block = apply_human_gates(human_ratings or {}, human_frozen) if human_ratings else {"human_gate_passed": False}
    both = bool(judge_block.get("judge_gate_passed") and human_block.get("human_gate_passed"))
    return {
        "schema": "engawa-g1-eval-indep-status-v1",
        "experiment_id": "G1-EVAL-INDEP-003",
        "status": "GATES_PASSED" if both else "GATES_NOT_PASSED",
        "goal_status": "ACHIEVED" if both else "RESEARCHING",
        "passed": both,
        "achieved": both,
        "achieved_claim": both,
        "g1_evidence": both,
        "gpu_used": False,
        "paid_api_calls": 0,
        "judge_gate_passed": bool(judge_block.get("judge_gate_passed")),
        "human_gate_passed": bool(human_block.get("human_gate_passed")),
        "judge": judge_block,
        "human": human_block,
        "independent_judge_ratings": len(judge_items or []),
        "blind_human_ratings": 0 if not human_ratings else sum(len(v) for v in human_ratings.values()),
        "rubric_version": rubric["version"],
        "primary_endpoint": "naturalness_jp",
        "paired_bootstrap_resamples": BOOTSTRAP_RESAMPLES,
        "paired_bootstrap_seed": BOOTSTRAP_SEED,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge", default=None, help="Optional independent non-Qwen judge JSONL")
    ap.add_argument("--human-ratings", default=None, help="Optional frozen human ratings JSON")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    judge_items = None
    if args.judge:
        judge_items = [json.loads(l) for l in Path(args.judge).read_text(encoding="utf-8").splitlines() if l.strip()]
    human = json.loads(Path(args.human_ratings).read_text(encoding="utf-8")) if args.human_ratings else None
    result = build_status(judge_items, human, human_frozen=bool(human))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("G1_EVAL_INDEP_STATUS_WRITTEN", out, result["status"])


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""G1-EVAL-INDEP-003 independent evaluation aggregation (CPU-only, fail-closed).

Scores the 48 blinded condition-context dialogues (16 fresh authored contexts x
3 conditions) with a different-family, non-Qwen judge using
g1_judge_rubric.json v1.0.0 at temperature 0, paired bootstrap B=10000 seed
20261222, primary endpoint naturalness_jp. It enforces the F4 fix: every item
with a user utterance must have a non-null user_reply_quality score; a null on a
user-present item is a hard judge-format error (not silently dropped).

Conformance patch:
- J4 consumes an explicit screening_flags payload with semantic_repetition,
  mid_utterance_truncation and user_echo rates for D_A4 and C_normal; omitted
  or malformed payloads fail closed (ValueError).
- Judge items must cover exactly g1_c001..g1_c016 x {C_normal,D_A3,D_A4} with
  no duplicate (context_id, method) item.
- H2 parses int/float/str numeric human ratings robustly and tests only
  D_A4 <= 0.10 and (D_A4 - C_normal) <= 0.10 (not penalizing D_A4 when
  C_normal is poor).
- H3 requires >=2 raters, >=90% coverage, and all six required rating columns
  present and non-blank for every rater row.
- CLI requires an explicit --human-frozen flag or --human-frozen-sha256 when
  --human-ratings is supplied.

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
import math
import random
import statistics
import unicodedata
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
EXPECTED_CONTEXT_IDS = tuple(f"g1_c{i:03d}" for i in range(1, 17))
REQUIRED_INT_DIMS = ("naturalness_jp", "coherence", "repetition", "overall_g1")
REQUIRED_BOOL_DIMS = ("example_mimicry", "incoherence_flag", "meta_leakage_flag")
PLACEHOLDER_REASONS = {"", "短い理由", "理由"}
BOOTSTRAP_RESAMPLES = 10000
BOOTSTRAP_SEED = 20261222

SCREENING_KEYS = ("semantic_repetition", "mid_utterance_truncation", "user_echo")
SCREENING_ABSOLUTE_CAPS = {
    "semantic_repetition": 0.05,
    "mid_utterance_truncation": 0.02,
    "user_echo": 0.05,
}
SCREENING_RELATIVE_CAP = 0.05
JUDGE_ABSOLUTE_CAPS = {"incoherence_flag": 0.05, "meta_leakage_flag": 0.02}
QUALITY_RELATIVE_CAP = 0.05
H2_MAX_REJECTION_RATE = 0.10
H2_MAX_RELATIVE_GAP = 0.10

HUMAN_REQUIRED_COLUMNS = (
    "naturalness_jp_1to5",
    "coherence_1to5",
    "repetition_1to5",
    "example_mimicry_0_1",
    "user_reply_quality_1to5",
    "overall_g1_1to5",
)
HUMAN_FIVE_POINT_COLUMNS = (
    "naturalness_jp_1to5",
    "coherence_1to5",
    "repetition_1to5",
    "user_reply_quality_1to5",
    "overall_g1_1to5",
)
NA_MARKERS = {"", "n/a", "na", "n.a.", "-", "—", "‐", "なし", "該当なし"}
EPS = 1e-12


def _rel(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix() if path.is_relative_to(REPO_ROOT) else str(path)


def assert_non_qwen_judge(model_id: str) -> str:
    name = str(model_id or "").strip()
    if not name:
        raise ValueError("judge_model is required")
    if "qwen" in name.lower():
        raise ValueError(f"G1-EVAL-INDEP-003 requires a different-family non-Qwen judge; got {name!r}")
    return name


def _judge_int(value, key: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"missing/invalid integer score: {key}")
    fv = float(value)
    if not math.isfinite(fv) or not fv.is_integer():
        raise ValueError(f"score must be an integer: {key}={value!r}")
    iv = int(fv)
    if not (1 <= iv <= 5):
        raise ValueError(f"score out of range 1..5: {key}={value}")
    return iv


def validate_judge_item(item: dict) -> dict:
    """Validate one judge item; hard-fail when user_reply_quality is null on user-present items."""
    if not isinstance(item, dict):
        raise ValueError("judge item must be an object")
    user_present = bool(item.get("user_texts")) or bool(item.get("user_present"))
    if item.get("parse_ok") is False:
        raise ValueError("judge parse_ok is false")
    scores = item.get("scores")
    if not isinstance(scores, dict):
        raise ValueError("missing judge scores object")
    out = {"user_present": user_present}
    for key in REQUIRED_INT_DIMS:
        out[key] = _judge_int(scores.get(key), key)
    urq = scores.get("user_reply_quality", scores.get("user_reply"))
    if user_present:
        if urq is None:
            raise ValueError("USER_REPLY_NULL_ON_USER_PRESENT")
        out["user_reply_quality"] = _judge_int(urq, "user_reply_quality")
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


def validate_exact_context_coverage(samples: list[dict], *, label: str, require_48: bool = True) -> None:
    """Require exact g1_c001..g1_c016 x 3 conditions coverage with zero duplicates/omissions."""
    if not isinstance(samples, list):
        raise ValueError(f"{label} samples must be a list")
    if require_48 and len(samples) != 48:
        raise ValueError(f"{label} must contain exactly 48 items; got {len(samples)}")
    pairs: list[tuple[str, str]] = []
    for it in samples:
        if not isinstance(it, dict):
            raise ValueError(f"{label} item must be an object")
        cid = it.get("context_id")
        method = it.get("method")
        if cid not in EXPECTED_CONTEXT_IDS:
            raise ValueError(f"{label} has unexpected context_id: {cid!r}")
        if method not in METHODS:
            raise ValueError(f"{label} has unexpected method: {method!r}")
        pairs.append((cid, method))
    if len(set(pairs)) != len(pairs):
        raise ValueError(f"{label} contains duplicate (context_id, method) items")
    expected = {(cid, m) for cid in EXPECTED_CONTEXT_IDS for m in METHODS}
    missing = sorted(expected - set(pairs))
    extra = sorted(set(pairs) - expected)
    if missing or extra:
        raise ValueError(f"{label} must cover exact g1_c001..g1_c016 x 3 conditions; missing={missing[:5]} extra={extra[:5]}")


def validate_screening_flags(screening_flags: dict | None) -> dict:
    """Fail-closed validation of J4 screening rates for D_A4 and C_normal."""
    if screening_flags is None:
        raise ValueError("screening_flags is required for J4; omitted payload fails closed")
    if not isinstance(screening_flags, dict):
        raise ValueError("screening_flags must be an object mapping method -> screening rates")
    out: dict[str, dict[str, float]] = {}
    for method in ("C_normal", "D_A4"):
        block = screening_flags.get(method)
        if not isinstance(block, dict):
            raise ValueError(f"screening_flags[{method!r}] is required and must be an object")
        out[method] = {}
        for key in SCREENING_KEYS:
            if key not in block:
                raise ValueError(f"screening_flags[{method!r}] missing required key {key!r}")
            v = block[key]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
                raise ValueError(f"screening_flags[{method!r}][{key!r}] must be numeric; got {v!r}")
            fv = float(v)
            if not (0.0 <= fv <= 1.0):
                raise ValueError(f"screening_flags[{method!r}][{key!r}] must be in [0,1]; got {fv}")
            out[method][key] = fv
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
    sf = validate_screening_flags(screening_flags)
    validated = [validate_judge_item(it) for it in items]
    validate_exact_context_coverage(validated, label="judge items")
    by_cm = {(it["context_id"], it["method"]): it for it in validated}
    contexts = list(EXPECTED_CONTEXT_IDS)

    def paired(key: str, a: str = "D_A4", b: str = "C_normal"):
        diffs, va, vb = [], [], []
        for cid in contexts:
            ia, ib = by_cm[(cid, a)], by_cm[(cid, b)]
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
    j3 = mimic_a <= 0.02 + EPS and mimic_a - mimic_b <= 0.02 + EPS

    quality_rates = {}
    j4 = True
    for key, cap in JUDGE_ABSOLUTE_CAPS.items():
        da4 = rate("D_A4", key)
        cnorm = rate("C_normal", key)
        quality_rates[key] = {"D_A4": da4, "C_normal": cnorm, "diff": da4 - cnorm, "cap": cap}
        if da4 > cap + EPS or da4 - cnorm > QUALITY_RELATIVE_CAP + EPS:
            j4 = False
    for key in SCREENING_KEYS:
        da4 = sf["D_A4"][key]
        cnorm = sf["C_normal"][key]
        cap = SCREENING_ABSOLUTE_CAPS[key]
        quality_rates[key] = {"D_A4": da4, "C_normal": cnorm, "diff": da4 - cnorm, "cap": cap}
        if da4 > cap + EPS or da4 - cnorm > SCREENING_RELATIVE_CAP + EPS:
            j4 = False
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
        "quality_rates": quality_rates,
        "screening_flags": sf,
        "user_present_items": len(user_present_items),
        "user_reply_nonnull_items": sum(1 for it in user_present_items if it["user_reply_quality"] is not None),
        "judge_models": sorted({it["judge_model"] for it in validated}),
    }


def parse_human_number(value, field: str = "value") -> float:
    """Robustly parse int/float/str numeric human ratings; reject bool/blank/non-finite."""
    if value is None or isinstance(value, bool):
        raise ValueError(f"human rating {field} is blank or boolean: {value!r}")
    if isinstance(value, (int, float)):
        fv = float(value)
    elif isinstance(value, str):
        s = unicodedata.normalize("NFKC", value).strip()
        if not s:
            raise ValueError(f"human rating {field} is blank")
        try:
            fv = float(s)
        except ValueError as exc:
            raise ValueError(f"human rating {field} is not numeric: {value!r}") from exc
    else:
        raise ValueError(f"human rating {field} has unsupported type: {type(value).__name__}")
    if not math.isfinite(fv):
        raise ValueError(f"human rating {field} is not finite: {value!r}")
    return fv


def _is_na_marker(value) -> bool:
    if not isinstance(value, str):
        return False
    return unicodedata.normalize("NFKC", value).strip().lower() in NA_MARKERS


def _is_blank_or_na(value) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return _is_na_marker(value)
    return False


def _sample_has_user_turn(meta: dict) -> bool:
    """Resolve user-turn metadata; unknown/undeclared metadata fails closed (requires urq)."""
    if not isinstance(meta, dict):
        return True
    if "has_user_turn" in meta:
        v = meta["has_user_turn"]
        return v if isinstance(v, bool) else True
    if "user_present" in meta:
        v = meta["user_present"]
        return v if isinstance(v, bool) else True
    if "user_turns" in meta:
        v = meta["user_turns"]
        if isinstance(v, bool):
            return v
        if isinstance(v, (list, tuple, set, dict)):
            return bool(v)
        if isinstance(v, (int, float)):
            return v > 0
        return True
    if "user_texts" in meta:
        v = meta["user_texts"]
        return bool(v) if isinstance(v, (list, tuple)) else True
    if "user_text" in meta:
        return bool(meta["user_text"])
    return True


def _validate_human_key(key: dict) -> dict:
    if not isinstance(key, dict) or not isinstance(key.get("samples"), list):
        raise ValueError("human scoring key missing samples list")
    samples = key["samples"]
    if len(samples) != 48:
        raise ValueError(f"human scoring key must contain 48 samples; got {len(samples)}")
    sample_meta = {}
    for s in samples:
        if not isinstance(s, dict):
            raise ValueError("human scoring key sample must be an object")
        sid = s.get("sample_id")
        if not sid or sid in sample_meta:
            raise ValueError(f"human scoring key sample_id missing or duplicate: {sid!r}")
        sample_meta[sid] = s
    validate_exact_context_coverage(
        [
            {"context_id": s.get("context_id"), "method": s.get("_method")}
            for s in samples
        ],
        label="human scoring key",
    )
    return sample_meta


def apply_human_gates(ratings: dict, frozen_before_unblind: bool) -> dict:
    """Validate frozen human ratings and apply preregistered H1-H3 gates fail-closed."""
    if not frozen_before_unblind:
        raise ValueError("human ratings must be frozen before unblinding")
    if not isinstance(ratings, dict):
        raise ValueError("human ratings must be an object mapping sample_id -> rater rows")
    key = json.loads(KEY_PATH.read_text(encoding="utf-8"))
    sample_meta = _validate_human_key(key)

    row_errors: list[dict] = []
    unknown_samples = sorted(set(ratings) - set(sample_meta))
    if unknown_samples:
        row_errors.append({"type": "unknown_sample_id", "sample_ids": unknown_samples})
    rater_ids: set[str] = set()
    parsed_rows: dict[str, list[dict]] = {}
    for sid in sorted(sample_meta):
        rows = ratings.get(sid, [])
        has_user_turn = _sample_has_user_turn(sample_meta[sid])
        if not isinstance(rows, list):
            row_errors.append({"type": "rows_not_list", "sample_id": sid})
            rows = []
        seen_for_sample: set[str] = set()
        valid_for_sample: list[dict] = []
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                row_errors.append({"type": "row_not_object", "sample_id": sid, "row_index": idx})
                continue
            rid_raw = row.get("rater_id")
            rid = str(rid_raw).strip() if rid_raw is not None else ""
            if not rid:
                row_errors.append({"type": "missing_rater_id", "sample_id": sid, "row_index": idx})
                continue
            rater_ids.add(rid)
            if rid in seen_for_sample:
                row_errors.append({"type": "duplicate_rater_row", "sample_id": sid, "rater_id": rid})
                continue
            seen_for_sample.add(rid)
            parsed_row = {"rater_id": rid}
            row_ok = True
            for col in HUMAN_REQUIRED_COLUMNS:
                is_user_reply_col = col == "user_reply_quality_1to5"
                required_col = (not is_user_reply_col) or has_user_turn
                if col not in row:
                    if required_col:
                        row_errors.append({"type": "missing_column", "sample_id": sid, "rater_id": rid, "column": col})
                        row_ok = False
                    else:
                        parsed_row[col] = None
                    continue
                raw_val = row.get(col)
                if is_user_reply_col and not has_user_turn and _is_blank_or_na(raw_val):
                    parsed_row[col] = None
                    continue
                if raw_val is None or (isinstance(raw_val, str) and not raw_val.strip()):
                    row_errors.append({"type": "blank_value", "sample_id": sid, "rater_id": rid, "column": col})
                    row_ok = False
                    continue
                if is_user_reply_col and has_user_turn and _is_na_marker(raw_val):
                    row_errors.append({"type": "na_on_user_item", "sample_id": sid, "rater_id": rid, "column": col})
                    row_ok = False
                    continue
                try:
                    num = parse_human_number(raw_val, f"{sid}/{rid}/{col}")
                except ValueError as exc:
                    row_errors.append(
                        {"type": "non_numeric", "sample_id": sid, "rater_id": rid, "column": col, "detail": str(exc)}
                    )
                    row_ok = False
                    continue
                if col in HUMAN_FIVE_POINT_COLUMNS and not (1.0 <= num <= 5.0):
                    row_errors.append(
                        {"type": "out_of_range", "sample_id": sid, "rater_id": rid, "column": col, "value": num}
                    )
                    row_ok = False
                if col == "example_mimicry_0_1" and num not in (0.0, 1.0):
                    row_errors.append(
                        {"type": "non_binary_value", "sample_id": sid, "rater_id": rid, "column": col, "value": num}
                    )
                    row_ok = False
                parsed_row[col] = num
            if row_ok:
                valid_for_sample.append(parsed_row)
        parsed_rows[sid] = valid_for_sample

    n_raters = len(rater_ids)
    total_units = len(sample_meta) * n_raters if n_raters else 0
    completed_units = sum(len(v) for v in parsed_rows.values())
    coverage = completed_units / total_units if total_units else 0.0
    enough_raters = n_raters >= 2
    coverage_ok = coverage >= 0.90 - EPS
    all_rows_complete = (
        not row_errors
        and enough_raters
        and all(
            len(parsed_rows[sid]) == n_raters
            and {r["rater_id"] for r in parsed_rows[sid]} == rater_ids
            for sid in sample_meta
        )
    )

    def cond_mean(cond: str, field: str) -> dict[str, float]:
        by_ctx: dict[str, float] = {}
        for sid, meta in sample_meta.items():
            if meta.get("_method") != cond:
                continue
            vals = [float(r[field]) for r in parsed_rows.get(sid, []) if field in r]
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

    h2_rates: dict[str, float] = {}
    h2_bad_counts: dict[str, int] = {}
    for cond in ("D_A4", "C_normal"):
        bad = 0
        seen_ctx: set[str] = set()
        for sid, meta in sample_meta.items():
            if meta.get("_method") != cond:
                continue
            cid = meta["context_id"]
            if cid in seen_ctx:
                raise ValueError(f"duplicate human scoring key entry for {cid}/{cond}")
            seen_ctx.add(cid)
            rs = parsed_rows.get(sid, [])
            if not rs:
                continue
            n_rows = len(rs)
            rejecting = sum(
                1
                for r in rs
                if r["naturalness_jp_1to5"] <= 2.0 or r["example_mimicry_0_1"] >= 1.0
            )
            if rejecting > n_rows / 2:
                bad += 1
        h2_bad_counts[cond] = bad
        h2_rates[cond] = bad / 16.0
    h2 = (
        h2_rates["D_A4"] <= H2_MAX_REJECTION_RATE + EPS
        and (h2_rates["D_A4"] - h2_rates["C_normal"]) <= H2_MAX_RELATIVE_GAP + EPS
    )
    h3 = bool(coverage_ok and enough_raters and all_rows_complete)
    passed = bool(enough_raters and coverage_ok and h1 and h2 and h3)
    return {
        "human_gate_passed": passed,
        "gates": {
            "H1_non_inferior_naturalness": bool(h1),
            "H2_no_majority_rejection": bool(h2),
            "H3_no_placeholder_or_missing_scores": bool(h3),
        },
        "n_raters": n_raters,
        "coverage": round(coverage, 4),
        "required_min_raters": 2,
        "required_min_coverage": 0.90,
        "required_columns": list(HUMAN_REQUIRED_COLUMNS),
        "h2_bad_counts": h2_bad_counts,
        "h2_rates": {k: round(v, 6) for k, v in h2_rates.items()},
        "h3_row_error_count": len(row_errors),
        "h3_row_errors": row_errors[:20],
        "naturalness_diff_bootstrap": bs,
        "frozen_before_unblind": bool(frozen_before_unblind),
    }


def build_status(
    judge_items: list[dict] | None = None,
    human_ratings: dict | None = None,
    human_frozen: bool = False,
    screening_flags: dict | None = None,
) -> dict:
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
            "h2_rejection_rule": "combined per-rater: naturalness_jp_1to5 <= 2.0 or example_mimicry_0_1 >= 1.0",
            "h3_user_reply_rule": "user_reply_quality_1to5 required only on metadata has_user_turn items; blank/N/A allowed on non-user items; unknown metadata fails closed",
            "example_mimicry_scale": [0, 1],
            "j4_screening_contract": {
                "required_methods": ["C_normal", "D_A4"],
                "required_keys": list(SCREENING_KEYS),
                "absolute_caps": SCREENING_ABSOLUTE_CAPS,
                "relative_cap_vs_C_normal": SCREENING_RELATIVE_CAP,
                "omitted_fails_closed": True,
            },
            "prereg_goal_status": prereg.get("goal_status"),
            "limitations": [
                "No different-family non-Qwen judge outputs exist yet.",
                "Zero blind human ratings exist yet (sheet remains blank).",
                "This is a CPU-only readiness/contract verification, not a G1 evaluation result.",
            ],
        }
        return status
    judge_block = apply_judge_gates(judge_items, screening_flags) if judge_items else {"judge_gate_passed": False}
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
    ap.add_argument("--human-frozen", action="store_true", help="Explicitly assert human ratings were frozen before unblinding")
    ap.add_argument("--human-frozen-sha256", default=None, help="Explicit expected SHA-256 of the frozen human ratings file")
    ap.add_argument("--screening-flags", default=None, help="Required JSON screening rates for J4 when --judge is supplied")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    judge_items = None
    if args.judge:
        judge_items = [json.loads(l) for l in Path(args.judge).read_text(encoding="utf-8").splitlines() if l.strip()]
    screening_flags = None
    if args.screening_flags:
        screening_flags = json.loads(Path(args.screening_flags).read_text(encoding="utf-8"))
    human = json.loads(Path(args.human_ratings).read_text(encoding="utf-8")) if args.human_ratings else None
    human_frozen = False
    if args.human_ratings:
        if not args.human_frozen and not args.human_frozen_sha256:
            ap.error("--human-ratings requires explicit --human-frozen flag or --human-frozen-sha256")
        if args.human_frozen_sha256:
            actual = hashlib.sha256(Path(args.human_ratings).read_bytes()).hexdigest()
            if actual != args.human_frozen_sha256.strip().lower():
                ap.error(f"--human-frozen-sha256 mismatch: expected {args.human_frozen_sha256} got {actual}")
        human_frozen = True
    result = build_status(judge_items, human, human_frozen=human_frozen, screening_flags=screening_flags)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print("G1_EVAL_INDEP_STATUS_WRITTEN", out, result["status"])


if __name__ == "__main__":
    main()

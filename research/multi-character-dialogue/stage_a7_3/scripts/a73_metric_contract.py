#!/usr/bin/env python3
"""Stage A7.3 deterministic metric-contract helpers (Python stdlib only).

These helpers implement a fail-closed attempt-outcome contract that keeps
parse failures separate from explicitly intended silence, plus transparent
one-retry / multi-retry projections used for CPU-only feasibility analysis.
No network, model, GPU, or subprocess access is used here.
"""
from __future__ import annotations

import json
from typing import Any, Callable, Iterator

# Heuristic markers for agent/tool/meta preamble in raw assistant text.
# These are diagnostics, not human-adjudicated quality labels.
RAW_META_MARKERS = [
    "やったこと",
    "残っていること",
    "次にやること",
    "作った出力",
    "ツールを実行",
    "実行でき",
    "承知しました",
    "アシスタント",
    "DSML",
    "tool_use",
    "function_call",
    "<|",
    "```",
    "ご質問",
    "お手伝い",
]

ATTEMPT_OUTCOMES = [
    "timeout",
    "empty_output",
    "strict_empty_intended_silence",
    "strict_nonempty",
    "parse_failed_nonempty",
]

STRICT_OUTCOMES = ["strict_nonempty", "strict_empty_intended_silence"]


def is_raw_meta_heuristic(text: Any) -> tuple[bool, list[str]]:
    raw = str(text or "")
    hits = [m for m in RAW_META_MARKERS if m in raw]
    return bool(hits), hits


def classify_attempt(
    raw_text: Any,
    timed_out: bool,
    strict_parse: bool,
    line_count: int,
) -> str:
    """Classify one generation attempt into mutually exclusive outcomes.

    A valid strict parse with zero lines is explicit intended silence.
    A parse failure with non-empty text is never counted as silence.
    """
    raw = str(raw_text or "")
    if timed_out:
        return "timeout"
    if not raw.strip():
        return "empty_output"
    if strict_parse:
        if int(line_count) == 0:
            return "strict_empty_intended_silence"
        return "strict_nonempty"
    return "parse_failed_nonempty"


def parse_error_shape(raw_text: Any, parse_error: Any, timed_out: bool = False) -> str:
    """Coarse deterministic failure shape for parse-failure diagnosis."""
    raw = str(raw_text or "")
    err = str(parse_error or "")
    if timed_out:
        return "timeout"
    if not raw.strip():
        return "empty_output"
    if "JSONDecodeError" in err:
        if "```" in raw:
            return "json_error_code_fence"
        if raw.lstrip().startswith("{"):
            return "json_error_object_start"
        return "json_error_non_object_preamble"
    if "line_format" in err or "missing_END_marker" in err:
        return "format_strict_violation"
    if err:
        return "schema_or_other_violation"
    return "unknown"


def iter_embedded_json_objects(text: Any) -> Iterator[dict[str, Any]]:
    """Yield decoded JSON objects embedded anywhere in raw text.

    Deterministic non-destructive scan; does not repair or modify payloads.
    The caller must validate each candidate object against the strict schema.
    """
    s = str(text or "")
    dec = json.JSONDecoder()
    i = 0
    while i < len(s):
        k = s.find("{", i)
        if k < 0:
            break
        try:
            obj, end = dec.raw_decode(s[k:])
        except Exception:
            i = k + 1
            continue
        if isinstance(obj, dict):
            yield obj
        i = k + max(1, int(end))


def find_embedded_exact_schema(
    text: Any,
    strict_check_obj: Callable[[dict[str, Any]], bool],
) -> tuple[bool, int, dict[str, Any] | None]:
    """Return (recoverable, candidate_objects_scanned, first_matching_object)."""
    scanned = 0
    for obj in iter_embedded_json_objects(text):
        scanned += 1
        if strict_check_obj(obj):
            return True, scanned, obj
    return False, scanned, None


def validate_rate(value: float, name: str) -> float:
    v = float(value)
    if not (0.0 <= v <= 1.0):
        raise ValueError(f"{name} must be in [0,1], got {value!r}")
    return v


def project_parse_success(base_rate: float, retry_success_rate: float, retries: int = 1) -> float:
    """Projected success with a base attempt plus `retries` independent retries.

    Hypothesis: each retry independently recovers a failed attempt with
    `retry_success_rate`. This is arithmetic projection, not new measurement.
    """
    p = validate_rate(base_rate, "base_rate")
    q = validate_rate(retry_success_rate, "retry_success_rate")
    n = int(retries)
    if n < 0:
        raise ValueError("retries must be >= 0")
    return 1.0 - (1.0 - p) * ((1.0 - q) ** n)


def project_quality(
    base_rate: float,
    retry_success_rate: float,
    conditional_quality: float,
    retries: int = 1,
) -> float:
    """Projected all-attempt quality if successful attempts keep `conditional_quality`."""
    qc = validate_rate(conditional_quality, "conditional_quality")
    return project_parse_success(base_rate, retry_success_rate, retries) * qc


def required_base_rate_for_target(
    target_rate: float,
    retry_success_rate: float,
    retries: int = 1,
) -> float:
    """Minimum base strict rate needed to hit `target_rate` under the retry model."""
    target = validate_rate(target_rate, "target_rate")
    q = validate_rate(retry_success_rate, "retry_success_rate")
    n = int(retries)
    if n < 0:
        raise ValueError("retries must be >= 0")
    if target <= 0.0:
        return 0.0
    if target >= 1.0:
        return 1.0
    denom = (1.0 - q) ** n
    if denom <= 0.0:
        return 0.0
    needed = 1.0 - (1.0 - target) / denom
    return max(0.0, min(1.0, needed))


def min_retries_for_target(
    base_rate: float,
    retry_success_rate: float,
    target_rate: float,
    max_retries: int = 100,
) -> int | None:
    """Smallest n retries after the base attempt whose projected success >= target."""
    p = validate_rate(base_rate, "base_rate")
    q = validate_rate(retry_success_rate, "retry_success_rate")
    target = validate_rate(target_rate, "target_rate")
    if p >= target:
        return 0
    if q <= 0.0:
        return None
    n = 1
    while n <= int(max_retries):
        if project_parse_success(p, q, n) >= target:
            return n
        n += 1
    return None


def required_conditional_quality_for_target(target_rate: float, eventual_parse_rate: float) -> float | None:
    """Minimum conditional quality if parse success eventually reaches `eventual_parse_rate`."""
    target = validate_rate(target_rate, "target_rate")
    parse = validate_rate(eventual_parse_rate, "eventual_parse_rate")
    if parse <= 0.0:
        return None
    return target / parse


def round6(x: float) -> float:
    return round(float(x), 6)

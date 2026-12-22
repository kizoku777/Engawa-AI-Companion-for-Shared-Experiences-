#!/usr/bin/env python3
"""G18 alternative tiny non-quantized FP16 batch-1 owned-GPU micro-screen.

This module contains the pure planning, pin verification and evaluation
wrappers for experiment A4-LAT-GPU-SCREEN-FP16-MICRO-001.  It is a separate
alternative to the frozen v2 primary screen: it never edits the v2
preregistration and its results are research evidence only when produced by a
real owned-GPU run recorded by the worker/runner (CPU/mock runs are pipeline
validation only).

No torch/transformers/model/API imports happen here.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
import g18_staged as G

DEFAULT_PREREG = STAGE_A4 / "results" / "g18_fp16_micro_preregistration.json"
EXPECTED_PREREG_SHA256 = "8b13a75a35c65f7d2ec1e49af6a7ab1ed8325f2074759240e7dc545c9b034b8a"
EXPERIMENT_ID = "A4-LAT-GPU-SCREEN-FP16-MICRO-001"
PRIMARY_MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
FALLBACK_MODEL = "Qwen/Qwen2.5-0.5B-Instruct"
EXPECTED_PLAN_COUNTS = {"smoke": 2, "gate": 24, "total": 26}

# Thresholds copied unchanged from the frozen v2 screen (documented here so
# the alternative cannot silently drift from the strict gates).
EXPECTED_GATES: dict[str, tuple[str, float]] = {
    "first_meaningful_p50_ms": ("<=", 1000.0),
    "full_generation_p95_ms": ("<=", 3000.0),
    "display_gap_within_150_600_rate": (">=", 0.90),
    "failure_rate": ("<=", 0.10),
    "strict_success_rate": (">=", 0.90),
    "thinking_leak_rate": ("<=", 0.0),
    "repetition_flag_rate": ("<=", 0.10),
    "screen_grounded_rate": (">=", 0.80),
    "user_reply_heuristic_rate": (">=", 0.80),
    "mean_chars": ("<=", 25.0),
}


def sha256_file(path: str | Path | None = None) -> str | None:
    """Hash the canonical LF-byte form of a UTF-8 JSON artifact.

    Committed JSON blobs are LF-only (.gitattributes eol=lf), but Windows
    editors/checkouts can transiently produce CRLF.  Canonicalizing CRLF to
    LF before hashing keeps the frozen LF pin 8b13a75a... stable on both LF
    and Windows/CRLF copies while still rejecting any real content change.
    """
    try:
        data = Path(path or DEFAULT_PREREG).read_bytes()
        return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()
    except Exception:
        return None


def verify_prereg_sha256(path: str | Path | None = None,
                         expected: str | None = None) -> tuple[bool, str | None]:
    actual = sha256_file(path or DEFAULT_PREREG)
    exp = expected if expected is not None else EXPECTED_PREREG_SHA256
    return bool(actual and actual == exp), actual


def load_prereg(path: str | Path | None = None) -> dict[str, Any]:
    p = Path(path) if path else DEFAULT_PREREG
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def validate_prereg_design(prereg: dict[str, Any]) -> list[str]:
    """Return invariant violations for the frozen FP16 micro design."""
    errors: list[str] = []
    if prereg.get("schema") != "g18_fp16_micro_preregistration_v1":
        errors.append("schema_mismatch")
    if prereg.get("experiment_id") != EXPERIMENT_ID:
        errors.append("experiment_id_mismatch")
    if prereg.get("status") != "FROZEN_BEFORE_OWNED_GPU_RUN":
        errors.append("status_mismatch")
    models = prereg.get("models") or {}
    primary = models.get("primary") or {}
    if primary.get("id") != PRIMARY_MODEL:
        errors.append("primary_model_mismatch")
    if primary.get("load_4bit") is not False or primary.get("quantization") != "none":
        errors.append("primary_must_be_non_quantized")
    if primary.get("dtype") != "float16" or primary.get("batch_size") != 1:
        errors.append("primary_must_be_fp16_batch1")
    if primary.get("non_thinking") is not True:
        errors.append("primary_must_be_non_thinking")
    fallback = models.get("fallback") or []
    if not fallback or fallback[0].get("id") != FALLBACK_MODEL:
        errors.append("fallback_model_mismatch")
    for m in fallback:
        if m.get("load_4bit") is not False or m.get("quantization") != "none" or m.get("dtype") != "float16" or m.get("batch_size") != 1:
            errors.append(f"fallback_must_be_fp16_batch1:{m.get('id')}")

    screen = prereg.get("screen") or {}
    if screen.get("experiment_id") != EXPERIMENT_ID:
        errors.append("screen_experiment_id_mismatch")
    if screen.get("expected_requests") != 24:
        errors.append("expected_requests_mismatch")
    if list(screen.get("caps") or []) != [24, 48]:
        errors.append("caps_mismatch")
    if list(screen.get("formats") or []) != ["ndjson", "custom"]:
        errors.append("formats_mismatch")
    if sorted(screen.get("modes") or []) != ["duo", "single"]:
        errors.append("modes_mismatch")
    if len(screen.get("scenario_ids") or []) != 3:
        errors.append("scenario_ids_mismatch")
    hard = screen.get("hard_caps") or {}
    if float(hard.get("max_wall_seconds", 9999)) > 420.0:
        errors.append("wall_cap_gt_420")
    if float(hard.get("max_stage_cu", 9999)) > 1.0:
        errors.append("stage_cu_cap_gt_1")

    actual_gates = {g.get("metric"): (g.get("op"), float(g.get("threshold"))) for g in (screen.get("gates") or [])}
    if len(screen.get("gates") or []) != len(EXPECTED_GATES):
        errors.append("gate_count_mismatch")
    for metric, (op, threshold) in EXPECTED_GATES.items():
        if actual_gates.get(metric) != (op, threshold):
            errors.append(f"gate_mismatch:{metric}")
    p95 = next((g for g in screen.get("gates") or [] if g.get("metric") == "full_generation_p95_ms"), {})
    if p95.get("stretch") != 2000:
        errors.append("missing_or_wrong_p95_stretch_2000")

    rules = prereg.get("evidence_rules") or {}
    if rules.get("real_oss_gpu_required_for_achieved") is not True:
        errors.append("must_require_real_oss_gpu")
    if rules.get("paid_api_allowed") is not False:
        errors.append("paid_api_must_be_disallowed")
    if rules.get("cpu_runs_are_pipeline_validation_only") is not True:
        errors.append("cpu_must_be_validation_only")
    if rules.get("mock_runs_are_not_research_evidence") is not True:
        errors.append("mock_must_not_be_evidence")
    if (prereg.get("budget") or {}).get("paid_api_usd") != 0.0:
        errors.append("paid_api_usd_must_be_zero")
    return errors


def build_fp16_plan(prereg: dict[str, Any], model: str, include_smoke: bool = True) -> list[dict[str, Any]]:
    """Build the 2-request smoke + 24-request gate plan.

    Gate order is scenario -> seed -> cap -> format -> mode, so each early-stop
    checkpoint at n=8/16/24 covers every cap x format x mode combination.
    """
    cfg = prereg["screen"]
    rows: list[dict[str, Any]] = []
    if include_smoke:
        for r in cfg["smoke"]["requests"]:
            rows.append({
                "phase": "smoke",
                "request_key": "smoke|" + G.make_request_key(
                    model, r["scenario_id"], r["mode"], r["format"], int(r["cap"]), int(r["seed"])),
                "model": model,
                "scenario_id": r["scenario_id"],
                "mode": r["mode"],
                "format": r["format"],
                "cap": int(r["cap"]),
                "seed": int(r["seed"]),
            })
    for sid in cfg["scenario_ids"]:
        for seed in cfg["seeds"]:
            for cap in cfg["caps"]:
                for fmt in cfg["formats"]:
                    for mode in cfg["modes"]:
                        rows.append({
                            "phase": "gate",
                            "request_key": G.make_request_key(
                                model, sid, mode, fmt, int(cap), int(seed)),
                            "model": model,
                            "scenario_id": sid,
                            "mode": mode,
                            "format": fmt,
                            "cap": int(cap),
                            "seed": int(seed),
                        })
    return rows


def plan_counts(prereg: dict[str, Any], model: str) -> dict[str, int]:
    plan = build_fp16_plan(prereg, model)
    smoke = sum(1 for p in plan if p["phase"] == "smoke")
    gate = sum(1 for p in plan if p["phase"] == "gate")
    return {"smoke": smoke, "gate": gate, "total": len(plan)}


def evaluate_screen(rows: list[dict[str, Any]], prereg: dict[str, Any],
                    early_stop_info: dict[str, Any] | None = None,
                    stopped_by_budget: bool = False,
                    research_evidence: bool = True) -> dict[str, Any]:
    out = G.evaluate_screen(
        rows, prereg, early_stop_info=early_stop_info,
        stopped_by_budget=stopped_by_budget, research_evidence=research_evidence,
    )
    out["experiment_id"] = EXPERIMENT_ID
    out["stage"] = "screen_fp16_micro"
    return out


def fallback_triggered(screen_eval: dict[str, Any], prereg: dict[str, Any]) -> bool:
    return G.fallback_triggered(screen_eval, prereg)


if __name__ == "__main__":
    pr = load_prereg()
    errs = validate_prereg_design(pr)
    model = pr["models"]["primary"]["id"]
    ok, actual = verify_prereg_sha256()
    print(json.dumps({
        "experiment_id": EXPERIMENT_ID,
        "preregistration_sha256": actual,
        "pin_ok": ok,
        "design_errors": errs,
        "plan_counts": plan_counts(pr, model),
        "caps": pr["screen"]["caps"],
        "formats": pr["screen"]["formats"],
        "modes": pr["screen"]["modes"],
        "scenarios": pr["screen"]["scenario_ids"],
        "primary_model": model,
        "fallback_models": [m["id"] for m in pr["models"]["fallback"]],
        "note": "plan only; no model loaded, no GPU used; not research evidence",
    }, ensure_ascii=False, indent=2))

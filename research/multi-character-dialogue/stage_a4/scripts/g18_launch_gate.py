#!/usr/bin/env python3
"""Offline G18 owned-GPU launch gate (CPU-only; never calls Colab).

This gate converts the pre-registered launch preconditions into one
machine-readable status without loading a model, starting a GPU session, or
producing latency/quality evidence.  Every precondition fails closed:

  - frozen v2 preregistration SHA-256 pin matches the frozen hash;
  - plan builder reproduces screen 34 (2 smoke + 32 gate), expand 150, e2 56;
  - owned cumulative spend is independently recomputed from the stage A2/A3
    ledgers and the stage-A4 balance chain (not trusted from a summary field),
    stays below the 80 CU cap, and leaves at least the 30 CU reserve;
  - account-side CU balance (if reported) stays above the 30 CU reserve;
  - GPU_ACQUISITION.json records a fresh AVAILABLE owned scout session
    (session id + gpu type, acquisition timestamp <= 20 min old, matching the
    scout's own 20 min hold limit).

When no owned slot exists (e.g. WAITING_SESSION_SLOT) it records
BLOCKED_NO_OWNED_GPU_SLOT and keeps launch_allowed=false.  A stale AVAILABLE
acquisition records BLOCKED_STALE_ACQUISITION.  It never stops or competes
with unowned sessions, and it never treats CPU/mock runs as G18 research
evidence.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_ROOT = STAGE_A4.parent
sys.path.insert(0, str(HERE))
import g18_staged as G
import g18_fp16_micro as M

DEFAULT_ACQUISITION = STAGE_A4 / "GPU_ACQUISITION.json"
DEFAULT_LEDGER = RESEARCH_ROOT / "GPU_RESOURCE_LEDGER.json"
GPU_CAP_CU = 80.0
RESERVE_MIN_CU = 30.0
ACQUISITION_MAX_AGE_S = 20 * 60.0  # matches gpu_scout.HOLD_LIMIT_MIN = 20
FUTURE_SKEW_TOLERANCE_S = 300.0
REQUIRED_PLAN_COUNTS = {
    "screen_primary": 34,
    "screen_smoke": 2,
    "screen_gate": 32,
    "expand": 150,
    "e2": 56,
}
SCREEN_VARIANTS = ("primary", "fp16_micro")
REQUIRED_FP16_MICRO_PLAN_COUNTS = {"smoke": 2, "gate": 24, "total": 26}
OWNED_SESSION_PREFIX = "engawa-"
JST = datetime.timezone(datetime.timedelta(hours=9))


def now_dt() -> datetime.datetime:
    return datetime.datetime.now(JST)


def now_iso() -> str:
    return now_dt().isoformat(timespec="seconds")


def read_json(path: Path) -> tuple[dict, str | None]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return (data if isinstance(data, dict) else {}), None
    except Exception as e:
        return {}, f"{type(e).__name__}:{e}"


def display_path(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(RESEARCH_ROOT.resolve())).replace("\\", "/")
    except Exception:
        return str(path)


def parse_iso_dt(value) -> datetime.datetime | None:
    if not value:
        return None
    try:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=JST)
        return dt
    except Exception:
        return None


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _round2(v: float) -> float:
    return round(float(v) + 1e-9, 2)


def recompute_owned_spend(ledger_path: Path, ledger: dict) -> dict:
    """Independently recompute owned cumulative CU spend (read-only).

    Sources are the stage A2/A3 ledgers (balance deltas / stage totals) and the
    stage A4 balance chain (attempt sessions + e1 balance delta + the residual
    between stage A3 end / A4-E1 start, which is the logged workflow G3 spend).
    `usage.total_used_cu` is reported for comparison only and is never trusted
    as the owned total.
    """
    root = Path(ledger_path).resolve().parent
    a2_path = root / "stage_a2" / "GPU_RESOURCE_LEDGER.json"
    a3_path = root / "stage_a3" / "GPU_RESOURCE_LEDGER.json"
    errors: list[str] = []
    components: list[dict] = []
    usage = ledger.get("usage") if isinstance(ledger.get("usage"), dict) else {}

    a2, a2_err = read_json(a2_path) if a2_path.exists() else ({}, "missing")
    a3, a3_err = read_json(a3_path) if a3_path.exists() else ({}, "missing")

    a2_used = a2.get("cu_used_total")
    if not _is_number(a2_used):
        a2_used = usage.get("stage_a2_cu")
    if not _is_number(a2_used):
        errors.append(f"stage_a2_spend_unavailable:{a2_err or 'field_missing'}")
    else:
        a2_used = float(a2_used)
        components.append({
            "component": "stage_a2_gpu",
            "cu": _round2(a2_used),
            "source": "stage_a2/GPU_RESOURCE_LEDGER.json:cu_used_total",
        })

    a3_used = a3.get("a3_additional_cu")
    if not _is_number(a3_used):
        a3_used = usage.get("stage_a3_cu")
    if not _is_number(a3_used):
        errors.append(f"stage_a3_spend_unavailable:{a3_err or 'field_missing'}")
    else:
        a3_used = float(a3_used)
        components.append({
            "component": "stage_a3_gpu",
            "cu": _round2(a3_used),
            "source": "stage_a3/GPU_RESOURCE_LEDGER.json:a3_additional_cu",
        })

    # Stage A4-E1 attempt: prefer the session deltas; fall back to named usage
    # field only when sessions are absent.  Aliases are checked for agreement.
    a4_section = ledger.get("stage_a4") if isinstance(ledger.get("stage_a4"), dict) else {}
    sessions = a4_section.get("sessions") if isinstance(a4_section.get("sessions"), list) else []
    attempt_from_sessions = None
    if sessions:
        try:
            attempt_from_sessions = _round2(sum(float(s.get("cu_delta", 0.0) or 0.0) for s in sessions))
        except Exception:
            attempt_from_sessions = None
    attempt_named = usage.get("stage_a4_attempted_cu")
    if not _is_number(attempt_named):
        attempt_named = usage.get("stage_a4_cu_attempted")
    if not _is_number(attempt_named):
        attempt_named = a4_section.get("cu_used")
    if attempt_from_sessions is None and _is_number(attempt_named):
        attempt_from_sessions = _round2(float(attempt_named))
    if attempt_from_sessions is None:
        errors.append("stage_a4_attempt_spend_unavailable")
        a4_attempt = 0.0
    else:
        a4_attempt = attempt_from_sessions
        basis = "stage_a4.sessions sum(cu_delta)"
        if _is_number(attempt_named):
            basis += f"; named={float(attempt_named):.2f}"
        components.append({
            "component": "stage_a4_e1_attempt",
            "cu": _round2(a4_attempt),
            "source": "GPU_RESOURCE_LEDGER.json:" + basis,
        })

    # Stage A4 E1 GPU: balance delta is primary.
    a4_gpu = ledger.get("stage_a4_gpu") if isinstance(ledger.get("stage_a4_gpu"), dict) else {}
    e1_before = a4_gpu.get("balance_before")
    e1_after = a4_gpu.get("balance_after")
    e1_named = usage.get("stage_a4_e1_gpu_cu")
    if not _is_number(e1_named):
        e1_named = a4_gpu.get("cu_used")
    e1_delta = None
    if _is_number(e1_before) and _is_number(e1_after):
        e1_delta = _round2(float(e1_before) - float(e1_after))
    if e1_delta is None and _is_number(e1_named):
        e1_delta = _round2(float(e1_named))
    if e1_delta is None:
        errors.append("stage_a4_e1_spend_unavailable")
        a4_e1 = 0.0
    else:
        a4_e1 = e1_delta
        components.append({
            "component": "stage_a4_e1_gpu",
            "cu": _round2(a4_e1),
            "source": "GPU_RESOURCE_LEDGER.json:stage_a4_gpu balance_before-balance_after",
        })

    # Residual owned A4 spend between the attempt end and the E1 start (the
    # logged workflow-v2 cycle-1 G3 spend).  Derived from primary balances.
    a3_end = a3.get("final_balance_cu")
    residual = None
    residual_basis = "unavailable"
    if _is_number(a3_end) and _is_number(e1_before):
        residual = _round2(float(a3_end) - a4_attempt - float(e1_before))
        residual_basis = (
            f"stage_a3.final_balance_cu({float(a3_end):.2f}) - attempt({a4_attempt:.2f}) "
            f"- stage_a4_gpu.balance_before({float(e1_before):.2f})"
        )
        if residual < -0.02:
            errors.append(f"negative_a4_owned_residual:{residual:.2f}")
        elif residual > 0.02:
            # Cross-check the stage-A4 CU log contains a record at the E1
            # start balance (the logged cycle-1 G3 spend).
            log_path = root / "stage_a4" / "logs" / "cu_usage_log.jsonl"
            log_match = False
            if log_path.exists():
                try:
                    for line in log_path.read_text(encoding="utf-8").splitlines():
                        if not line.strip():
                            continue
                        row = json.loads(line)
                        if _is_number(row.get("balance_cu")) and abs(float(row["balance_cu"]) - float(e1_before)) <= 0.011:
                            log_match = True
                            break
                except Exception:
                    log_match = False
            residual_basis += f"; cu_usage_log_match={log_match}"
        else:
            residual = 0.0
        if residual > 0.02:
            components.append({
                "component": "stage_a4_other_owned_gap",
                "cu": _round2(residual),
                "source": "stage_a3 final balance -> stage_a4_gpu.balance_before gap",
            })
    if residual is None:
        residual = 0.0

    # Balance-chain cross-check from A2 start to A4-E1 end.
    a2_start = a2.get("cu_start")
    chain = None
    chain_consistent = None
    if _is_number(a2_start) and _is_number(e1_after):
        chain = _round2(float(a2_start) - float(e1_after))
        chain_consistent = abs(chain - _round2(sum(c["cu"] for c in components))) <= 0.02
        if not chain_consistent:
            errors.append("owned_component_chain_mismatch")

    owned = _round2(sum(c["cu"] for c in components)) if not errors else None
    return {
        "ok": not errors,
        "recomputed_owned_cu": owned,
        "components": components,
        "balance_chain_cu": chain,
        "balance_chain_consistent": chain_consistent,
        "errors": errors,
    }


def _resolve_now(now_jst) -> datetime.datetime:
    if isinstance(now_jst, datetime.datetime):
        dt = now_jst
        return dt if dt.tzinfo else dt.replace(tzinfo=JST)
    if now_jst:
        dt = parse_iso_dt(now_jst)
        if dt is not None:
            return dt
    return now_dt()


def evaluate_launch_gate(prereg_path: str | Path | None = None,
                         acquisition_path: str | Path | None = None,
                         ledger_path: str | Path | None = None,
                         now_jst=None,
                         max_acquisition_age_s: float = ACQUISITION_MAX_AGE_S,
                         screen_variant: str = "primary") -> dict:
    if screen_variant not in SCREEN_VARIANTS:
        raise ValueError(f"unknown screen_variant: {screen_variant!r}")
    variant = screen_variant
    if variant == "fp16_micro":
        expected_sha = M.EXPECTED_PREREG_SHA256
        default_prereg = M.DEFAULT_PREREG
        experiment_id = M.EXPERIMENT_ID
        schema = "g18_launch_gate_fp16_micro_v1"
    else:
        expected_sha = G.EXPECTED_PREREG_V2_SHA256
        default_prereg = G.DEFAULT_PREREG
        experiment_id = "A4-LAT-GPU-SCREEN-001"
        schema = "g18_launch_gate_v2"
    prereg_p = Path(prereg_path) if prereg_path else default_prereg
    acq_p = Path(acquisition_path) if acquisition_path else DEFAULT_ACQUISITION
    ledger_p = Path(ledger_path) if ledger_path else DEFAULT_LEDGER
    now = _resolve_now(now_jst)

    if variant == "fp16_micro":
        pin_sha_ok, actual_sha = M.verify_prereg_sha256(prereg_p, expected_sha)
    else:
        pin_sha_ok, actual_sha = G.verify_prereg_sha256(prereg_p, expected_sha)
    prereg, prereg_error = read_json(prereg_p)
    design_errors: list[str] = []
    frozen_v2_unchanged: bool | None = None
    frozen_v2_actual = None
    if variant == "fp16_micro":
        if prereg and not prereg_error:
            try:
                design_errors = M.validate_prereg_design(prereg)
            except Exception as e:
                design_errors = [f"design_validation_error:{type(e).__name__}:{e}"]
            rel = prereg.get("relationship_to_frozen_v2") or {}
            frozen_v2_unchanged, frozen_v2_actual = G.verify_prereg_sha256(
                G.DEFAULT_PREREG, G.EXPECTED_PREREG_V2_SHA256
            )
            if rel.get("frozen_v2_sha256") != G.EXPECTED_PREREG_V2_SHA256:
                design_errors.append("frozen_v2_sha256_reference_mismatch")
        else:
            design_errors = [f"prereg_unreadable:{prereg_error}"]
        pin_ok = bool(pin_sha_ok and not design_errors and frozen_v2_unchanged is True)
    else:
        pin_ok = bool(pin_sha_ok)
    plan_counts: dict[str, int] = {}
    plan_error = None
    if prereg and not prereg_error:
        try:
            model = prereg["models"]["primary"]["id"]
            if variant == "fp16_micro":
                plan_counts = M.plan_counts(prereg, model)
            else:
                plan_counts = {
                    "screen_primary": len(G.build_screen_plan(prereg, model)),
                    "screen_smoke": len(G.build_smoke_plan(prereg, model)),
                    "screen_gate": len(G.build_screen_plan(prereg, model, include_smoke=False)),
                    "expand": len(G.build_expand_plan(prereg, model)),
                    "e2": len(G.build_e2_plan(prereg, model, "ndjson")),
                }
        except Exception as e:
            plan_error = f"{type(e).__name__}:{e}"
    required_plans = REQUIRED_FP16_MICRO_PLAN_COUNTS if variant == "fp16_micro" else REQUIRED_PLAN_COUNTS
    plan_counts_ok = bool(plan_counts) and not plan_error and plan_counts == required_plans
    if variant == "fp16_micro" and design_errors:
        plan_error = ";".join(design_errors)

    acq, acq_error = read_json(acq_p)
    acq_status = acq.get("status")
    acq_session = acq.get("session")
    acq_gpu = acq.get("gpu")
    acq_usage = acq.get("usage") if isinstance(acq.get("usage"), dict) else {}
    session_ok = isinstance(acq_session, str) and acq_session.strip().startswith(OWNED_SESSION_PREFIX)
    gpu_ok = isinstance(acq_gpu, str) and bool(acq_gpu.strip())
    owned_flag_ok = acq.get("owned", True) is not False and acq.get("unowned", False) is not True
    slot_present = bool(acq_status == "AVAILABLE" and session_ok and gpu_ok and owned_flag_ok)

    # Freshness is required for an AVAILABLE slot.  Prefer acquired_at_jst,
    # then checked_at_jst; missing/unparseable timestamps fail closed.
    acq_ts_raw = acq.get("acquired_at_jst") or acq.get("checked_at_jst")
    acq_ts_source = "acquired_at_jst" if acq.get("acquired_at_jst") else ("checked_at_jst" if acq.get("checked_at_jst") else None)
    acq_ts = parse_iso_dt(acq_ts_raw)
    acq_age_s = round((now - acq_ts).total_seconds(), 1) if acq_ts is not None else None
    freshness_ok = bool(
        acq_ts is not None
        and acq_age_s is not None
        and -FUTURE_SKEW_TOLERANCE_S <= acq_age_s <= float(max_acquisition_age_s)
    )

    ledger, ledger_error = read_json(ledger_p)
    usage = ledger.get("usage") if isinstance(ledger.get("usage"), dict) else {}
    reported_used = usage.get("total_used_cu")
    reported_remaining = usage.get("remaining_cu")
    spend = recompute_owned_spend(ledger_p, ledger) if ledger and not ledger_error else {
        "ok": False, "recomputed_owned_cu": None, "components": [],
        "balance_chain_cu": None, "balance_chain_consistent": None,
        "errors": [f"ledger_unreadable:{ledger_error}"],
    }
    recomputed_used = spend.get("recomputed_owned_cu")
    room_cu = _round2(GPU_CAP_CU - float(recomputed_used)) if spend.get("ok") and recomputed_used is not None else None

    ledger_balance = (ledger.get("current_balance") or {}).get("balance_cu") if isinstance(ledger.get("current_balance"), dict) else None
    acquisition_balance = acq_usage.get("balance_cu")
    balances = [float(v) for v in (ledger_balance, acquisition_balance) if _is_number(v)]
    min_balance = min(balances) if balances else None

    cap_ok = bool(
        spend.get("ok")
        and recomputed_used is not None
        and float(recomputed_used) < GPU_CAP_CU
        and not (_is_number(reported_used) and float(reported_used) >= GPU_CAP_CU)
    )
    reserve_room_ok = bool(room_cu is not None and room_cu >= RESERVE_MIN_CU)
    reserve_balance_ok = bool(min_balance is not None and min_balance >= RESERVE_MIN_CU)
    reserve_ok = reserve_room_ok and reserve_balance_ok
    reported_remaining_ok = bool(
        not _is_number(reported_remaining) or float(reported_remaining) >= RESERVE_MIN_CU
    )
    budget_unverifiable = not spend.get("ok") or min_balance is None
    reported_budget_blocked = bool(
        (_is_number(reported_used) and float(reported_used) >= GPU_CAP_CU)
        or (_is_number(reported_remaining) and float(reported_remaining) < RESERVE_MIN_CU)
    )
    budget_blocked = bool(
        reported_budget_blocked
        or (not budget_unverifiable and (not cap_ok or not reserve_ok))
    )

    if not pin_ok:
        status = "BLOCKED_PREREG_HASH_MISMATCH"
    elif not plan_counts_ok:
        status = "BLOCKED_PLAN_COUNT_MISMATCH"
    elif budget_blocked:
        status = "BLOCKED_BUDGET"
    elif budget_unverifiable:
        status = "BLOCKED_BUDGET_UNVERIFIABLE"
    elif acq_status == "CLAIMED" and acq_session:
        status = "BLOCKED_OWNED_SLOT_ALREADY_CLAIMED"
    elif slot_present and not freshness_ok:
        status = "BLOCKED_STALE_ACQUISITION"
    elif not slot_present:
        status = "BLOCKED_NO_OWNED_GPU_SLOT"
    elif not freshness_ok:
        status = "BLOCKED_STALE_ACQUISITION"
    else:
        status = "READY_FOR_OWNED_GPU_LAUNCH"

    blocking_reasons: list[str] = []
    if not pin_ok:
        if not pin_sha_ok:
            blocking_reasons.append("prereg_sha256_mismatch")
        if design_errors:
            blocking_reasons.extend(design_errors)
        if frozen_v2_unchanged is False:
            blocking_reasons.append("frozen_v2_sha256_changed")
        if not blocking_reasons:
            blocking_reasons.append("prereg_sha256_mismatch")
    if not plan_counts_ok:
        blocking_reasons.append("plan_counts_mismatch_or_error")
    if budget_blocked:
        if _is_number(reported_used) and float(reported_used) >= GPU_CAP_CU:
            blocking_reasons.append("reported_total_at_or_above_gpu_cap_80")
        if not cap_ok:
            blocking_reasons.append("gpu_cap_80_exceeded")
        if not reserve_room_ok:
            blocking_reasons.append("owned_room_below_30_reserve")
        if not reserve_balance_ok:
            blocking_reasons.append("account_balance_below_30_reserve")
        if not reported_remaining_ok:
            blocking_reasons.append("ledger_remaining_below_30_reserve")
    elif budget_unverifiable:
        blocking_reasons.extend(spend.get("errors") or ["budget_unverifiable"])
        if min_balance is None:
            blocking_reasons.append("account_balance_unavailable")
    if status == "BLOCKED_OWNED_SLOT_ALREADY_CLAIMED":
        blocking_reasons.append("owned_slot_already_claimed")
    if status == "BLOCKED_STALE_ACQUISITION":
        blocking_reasons.append("acquisition_stale_or_future_or_missing_timestamp")
    if status == "BLOCKED_NO_OWNED_GPU_SLOT":
        if acq_status == "WAITING_SESSION_SLOT":
            blocking_reasons.append("waiting_session_slot")
        else:
            blocking_reasons.append("no_owned_available_gpu_slot")

    checks = {
        "pin_ok": bool(pin_ok),
        "plan_counts_ok": bool(plan_counts_ok),
        "spend_recompute_ok": bool(spend.get("ok")),
        "budget_cap_ok": bool(cap_ok),
        "budget_reserve_ok": bool(reserve_ok),
        "acquisition_fresh": bool(freshness_ok),
        "owned_slot_present": bool(slot_present),
    }

    prereg_info = {
        "path": display_path(prereg_p),
        "expected_sha256": expected_sha,
        "actual_sha256": actual_sha,
        "pin_ok": bool(pin_ok),
        "error": prereg_error,
    }
    if variant == "fp16_micro":
        prereg_info.update({
            "design_ok": not design_errors,
            "design_errors": design_errors,
            "frozen_v2_sha256_expected": G.EXPECTED_PREREG_V2_SHA256,
            "frozen_v2_sha256_actual": frozen_v2_actual,
            "frozen_v2_unchanged": frozen_v2_unchanged,
        })
    return {
        "schema": schema,
        "goal_id": "G18",
        "experiment_id": experiment_id,
        "screen_variant": variant,
        "generated_jst": now.isoformat(timespec="seconds"),
        "status": status,
        "launch_allowed": status == "READY_FOR_OWNED_GPU_LAUNCH",
        "gpu_used": False,
        "gpu_session": None,
        "research_evidence": False,
        "evidence_kind": "cpu_only_launch_precondition_check_not_research_evidence",
        "checks": checks,
        "blocking_reasons": blocking_reasons,
        "preregistration": prereg_info,
        "plans": plan_counts,
        "required_plans": required_plans,
        "plan_counts_ok": bool(plan_counts_ok),
        "plan_error": plan_error,
        "acquisition": {
            "path": display_path(acq_p),
            "status": acq_status,
            "session": acq_session,
            "gpu": acq_gpu,
            "owned_slot_present": slot_present,
            "session_prefix_ok": bool(session_ok),
            "gpu_present": bool(gpu_ok),
            "owned_flag_ok": bool(owned_flag_ok),
            "checked_at_jst": acq.get("checked_at_jst"),
            "acquired_at_jst": acq.get("acquired_at_jst"),
            "freshness_timestamp_source": acq_ts_source,
            "acquired_age_seconds": acq_age_s,
            "max_acquisition_age_seconds": float(max_acquisition_age_s),
            "fresh": bool(freshness_ok),
            "active_sessions_readonly": acq.get("active_sessions_readonly") or [],
            "error": acq_error,
            "note": acq.get("note"),
        },
        "budget": {
            "path": display_path(ledger_p),
            "gpu_cap_cu": GPU_CAP_CU,
            "reserve_min_cu": RESERVE_MIN_CU,
            "reported_total_used_cu": reported_used,
            "reported_remaining_cu": reported_remaining,
            "recomputed_owned_cu": recomputed_used,
            "reported_minus_recomputed_cu": (
                _round2(float(reported_used) - float(recomputed_used))
                if _is_number(reported_used) and recomputed_used is not None else None
            ),
            "owned_room_cu": room_cu,
            "owned_spend_components": spend.get("components") or [],
            "balance_chain_cu": spend.get("balance_chain_cu"),
            "balance_chain_consistent": spend.get("balance_chain_consistent"),
            "spend_recompute_ok": bool(spend.get("ok")),
            "spend_recompute_errors": spend.get("errors") or [],
            "ledger_balance_cu": ledger_balance if _is_number(ledger_balance) else None,
            "acquisition_balance_cu": acquisition_balance if _is_number(acquisition_balance) else None,
            "min_account_balance_cu": min_balance,
            "cap_ok": bool(cap_ok),
            "reserve_room_ok": bool(reserve_room_ok),
            "reserve_balance_ok": bool(reserve_balance_ok),
            "reserve_ok": bool(reserve_ok),
            "reported_remaining_ok": bool(reported_remaining_ok),
            "budget_blocked": bool(budget_blocked or budget_unverifiable),
            "budget_unverifiable": bool(budget_unverifiable),
            "error": ledger_error,
        },
        "next_action": (
            (
                "Run frozen A4-LAT-GPU-SCREEN-001 only (worker claims owned slot, verifies pin at launch), "
                "wall<=420s, stage CU<=1.0; Expand/E2 only after screen PASS/NEAR_MISS."
                if variant == "primary" else
                "Run pre-registered alternative A4-LAT-GPU-SCREEN-FP16-MICRO-001 only "
                "(Qwen2.5-1.5B-Instruct FP16 batch 1, 2 smoke + 24 gate, cap 24/48, wall<=420s, "
                "stage CU<=1.0; 0.5B fallback only on pre-registered trigger); Expand/E2 only after PASS/NEAR_MISS."
            )
            if status == "READY_FOR_OWNED_GPU_LAUNCH"
            else "Do not launch GPU/model work; wait for a fresh owned AVAILABLE GPU slot and a GPU-enabled cycle."
        ),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Offline G18 owned-GPU launch gate (no Colab call).")
    ap.add_argument("--prereg", default="")
    ap.add_argument("--screen-variant", default="primary", choices=list(SCREEN_VARIANTS))
    ap.add_argument("--acquisition", default=str(DEFAULT_ACQUISITION))
    ap.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    ap.add_argument("--now-jst", default="", help="Override current time for deterministic offline checks.")
    ap.add_argument("--max-acquisition-age-s", type=float, default=ACQUISITION_MAX_AGE_S)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    prereg_arg = args.prereg or (str(M.DEFAULT_PREREG) if args.screen_variant == "fp16_micro" else str(G.DEFAULT_PREREG))
    out = evaluate_launch_gate(
        prereg_arg, args.acquisition, args.ledger,
        now_jst=args.now_jst or None,
        max_acquisition_age_s=args.max_acquisition_age_s,
        screen_variant=args.screen_variant,
    )
    if args.out:
        p = Path(args.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, p)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

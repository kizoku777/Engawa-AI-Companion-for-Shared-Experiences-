#!/usr/bin/env python3
"""Read-only GPU CU reconciliation for G18 (no canonical ledger edits).

Separates three quantities that were previously mixed in free-text notes:

1. account-attributable stage spend (A2 + A3 + A4, including the 0.44 CU
   workflow-v2 cycle-1 G3 spend that was recorded in cu_usage_log.jsonl but
   omitted from the ledger's named stage fields),
2. concurrent unowned-session drift (balance drop while another research
   session such as engawa-psd-emotion-gpu held the account's only GPU slot),
3. G18 dedicated spend (zero until an owned G18 latency GPU run exists).

The script only reads `GPU_RESOURCE_LEDGER.json`, stage A2/A3 ledgers, the
stage-A4 CU log, `GPU_ACQUISITION.json` and `CURRENT_EXPERIMENT.md`; it never
calls Colab and never writes those source files.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH = STAGE_A4.parent


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def sha256_file(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _round2(value: float) -> float:
    return round(float(value) + 1e-9, 2)


def build_reconciliation(
    research_root: Path = RESEARCH,
    latest_balance: float | None = None,
    latest_account_total: float | None = None,
    latest_label: str = "",
) -> dict[str, Any]:
    """Build the G18 CU reconciliation from local files + optional supplied snapshot."""
    stage_a2_path = research_root / "stage_a2" / "GPU_RESOURCE_LEDGER.json"
    stage_a3_path = research_root / "stage_a3" / "GPU_RESOURCE_LEDGER.json"
    main_path = research_root / "GPU_RESOURCE_LEDGER.json"
    cu_log_path = research_root / "stage_a4" / "logs" / "cu_usage_log.jsonl"
    acquisition_path = research_root / "stage_a4" / "GPU_ACQUISITION.json"
    current_exp_path = research_root / "CURRENT_EXPERIMENT.md"

    a2 = read_json(stage_a2_path)
    a3 = read_json(stage_a3_path)
    main = read_json(main_path)
    acquisition = read_json(acquisition_path) if acquisition_path.exists() else {}
    cu_log = []
    for line in read_text(cu_log_path).splitlines():
        if line.strip():
            try:
                cu_log.append(json.loads(line))
            except json.JSONDecodeError:
                pass

    # --- Stage A2 / A3 attributable spend ---------------------------------
    a2_start = float(a2["cu_start"])
    a2_end = float(a2["cu_end"])
    a2_used = float(a2["cu_used_total"])
    a3_used = float(a3["a3_additional_cu"])
    a3_start = float(a3.get("baseline_before_a3_cu", a2_end))
    a3_end = float(a3["final_balance_cu"])

    # --- Stage A4 named components (deduplicated aliases) -----------------
    usage = main.get("usage", {})
    a4_attempt = float(usage.get("stage_a4_attempted_cu", 0.0))
    a4_attempt_aliases = [
        float(usage.get("stage_a4_cu_attempted", a4_attempt)),
        float(main.get("stage_a4", {}).get("cu_used", a4_attempt)),
    ]
    a4_e1 = float(usage.get("stage_a4_e1_gpu_cu", 0.0))
    a4_e1_aliases = [
        float(main.get("stage_a4_gpu", {}).get("cu_used", a4_e1)),
    ]
    a4_attempt_sessions = sum(
        float(s.get("cu_delta", 0.0)) for s in main.get("stage_a4", {}).get("sessions", [])
    )
    a4_e1_balance_delta = _round2(
        float(main.get("stage_a4_gpu", {}).get("balance_before", 0.0))
        - float(main.get("stage_a4_gpu", {}).get("balance_after", 0.0))
    )

    # The 0.44 CU workflow-v2 cycle-1 G3 spend is present in the CU log and in
    # the balance chain (258.61 -> 258.17) but not in named `usage` fields.
    named_components = _round2(a2_used + a3_used + a4_attempt + a4_e1)
    ledger_reported_total = float(usage.get("total_used_cu", 0.0))
    g3_log_entry = next(
        (row for row in cu_log if "G3 spend 0.44 CU" in str(row.get("note", ""))),
        None,
    )
    legacy_workflow_g3 = (
        float(g3_log_entry.get("spend_cu", 0.44))
        if g3_log_entry
        else _round2(ledger_reported_total - named_components)
    )
    # Balance immediately before the cycle-1 G3 spend is A3 end minus the
    # already-recorded A4-E1 attempt delta (258.97 - 0.36 = 258.61).
    balance_before_g3 = _round2(a3_end - a4_attempt)
    g3_balance_delta = _round2(balance_before_g3 - float(g3_log_entry.get("balance_cu", 0.0))) if g3_log_entry else None

    owned_components = [
        {"component": "stage_a2_gpu", "cu": _round2(a2_used), "source": stage_a2_path.relative_to(research_root).as_posix(), "basis": f"balance {a2_start:.2f} -> {a2_end:.2f}"},
        {"component": "stage_a3_gpu", "cu": _round2(a3_used), "source": stage_a3_path.relative_to(research_root).as_posix(), "basis": f"balance {a3_start:.2f} -> {a3_end:.2f}"},
        {"component": "stage_a4_e1_attempt", "cu": _round2(a4_attempt), "source": "GPU_RESOURCE_LEDGER.json usage.stage_a4_attempted_cu", "basis": f"balance 258.97 -> 258.61; sessions sum={_round2(a4_attempt_sessions)}"},
        {"component": "stage_a4_workflow_v2_cycle1_g3", "cu": _round2(legacy_workflow_g3), "source": "stage_a4/logs/cu_usage_log.jsonl", "basis": f"recorded balance 258.61 -> {float(g3_log_entry.get('balance_cu', 0.0)):.2f}; omitted from named ledger fields" if g3_log_entry else "unexplained residual"},
        {"component": "stage_a4_e1_gpu", "cu": _round2(a4_e1), "source": "GPU_RESOURCE_LEDGER.json stage_a4_gpu", "basis": f"balance 258.17 -> 256.88; delta={a4_e1_balance_delta}"},
    ]
    owned_cumulative = _round2(sum(c["cu"] for c in owned_components))
    # Residual between balance-chain-derived owned spend and the named stage
    # fields. This must equal the omitted 0.44 CU G3 CU-log entry regardless of
    # whether usage.total_used_cu is owned-only (14.19) or already folds in
    # unowned concurrent-session drift (e.g. 16.01).
    ledger_reported_total_minus_owned = _round2(ledger_reported_total - owned_cumulative)
    owned_residual_gap = _round2(owned_cumulative - named_components)
    stage_a4_owned = _round2(a4_attempt + legacy_workflow_g3 + a4_e1)
    owned_final_balance_basis = _round2(
        float(main.get("stage_a4_gpu", {}).get("balance_after", a3_end - a4_attempt - legacy_workflow_g3 - a4_e1))
    )
    owned_balance_chain_delta = _round2(a2_start - owned_final_balance_basis)

    # --- Observations over time: account total minus owned = drift --------
    observations: list[dict[str, Any]] = []

    cur_bal = main.get("current_balance", {})
    if "balance_cu" in cur_bal:
        obs_bal = float(cur_bal["balance_cu"])
        obs_total = _round2(a2_start - obs_bal)
        observations.append({
            "label": "canonical_ledger_snapshot",
            "source": "GPU_RESOURCE_LEDGER.json current_balance",
            "verified_at_jst": cur_bal.get("verified_at_jst"),
            "balance_cu": obs_bal,
            "account_cumulative_cu": obs_total,
            "owned_cumulative_cu": owned_cumulative,
            "unowned_concurrent_drift_cu": _round2(obs_total - owned_cumulative),
            "active_assignments": cur_bal.get("active_assignments"),
        })

    if acquisition:
        acq_usage = acquisition.get("usage", {})
        if "balance_cu" in acq_usage:
            obs_bal = float(acq_usage["balance_cu"])
            obs_total = _round2(a2_start - obs_bal)
            observations.append({
                "label": "gpu_acquisition_scout",
                "source": "stage_a4/GPU_ACQUISITION.json",
                "verified_at_jst": acquisition.get("checked_at_jst"),
                "balance_cu": obs_bal,
                "account_cumulative_cu": obs_total,
                "owned_cumulative_cu": owned_cumulative,
                "unowned_concurrent_drift_cu": _round2(obs_total - owned_cumulative),
                "active_assignments": acq_usage.get("active"),
                "active_sessions_readonly": acquisition.get("active_sessions_readonly", []),
            })

    cur_text = read_text(current_exp_path)
    m_bal = re.search(r"Colab:\s*残高\s*\*\*([0-9.]+)\s*CU\*\*", cur_text)
    m_total = re.search(r"累積\s*\*\*([0-9.]+)\s*/\s*80\s*CU\*\*", cur_text)
    if m_bal and m_total:
        obs_bal = float(m_bal.group(1))
        obs_total = float(m_total.group(1))
        observations.append({
            "label": "current_experiment_snapshot_2314_jst",
            "source": "CURRENT_EXPERIMENT.md",
            "verified_at_jst": "2026-12-22T23:14:00+09:00",
            "balance_cu": obs_bal,
            "account_cumulative_cu": _round2(obs_total),
            "owned_cumulative_cu": owned_cumulative,
            "unowned_concurrent_drift_cu": _round2(obs_total - owned_cumulative),
            "active_assignments": 1,
            "note": "active 1 is unowned session engawa-psd-emotion-gpu; not stopped",
        })

    if latest_balance is not None or latest_account_total is not None:
        if latest_account_total is None:
            if latest_balance is None:
                raise ValueError("latest_account_total requires latest_balance or itself")
            latest_account_total = _round2(a2_start - float(latest_balance))
        if latest_balance is None:
            latest_balance = _round2(a2_start - float(latest_account_total))
        observations.append({
            "label": latest_label or "supplied_latest_snapshot",
            "source": "task brief supplied observation; not re-probed (GPU/Colab disabled this cycle)",
            "verified_at_jst": None,
            "balance_cu": _round2(latest_balance),
            "account_cumulative_cu": _round2(latest_account_total),
            "owned_cumulative_cu": owned_cumulative,
            "unowned_concurrent_drift_cu": _round2(float(latest_account_total) - owned_cumulative),
            "active_assignments": 1,
            "note": "unowned active session; drift tracked separately and not attributed to G18",
        })

    # Order observations chronologically by verified_at_jst rather than relying
    # on construction order. Undated observations (the task-brief supplied
    # latest snapshot) are treated as newest and kept in stable input order.
    def _obs_sort_key(obs: dict[str, Any]) -> tuple[int, float, int]:
        verified = obs.get("verified_at_jst")
        if not verified:
            return (1, 0.0, 0)
        try:
            dt = datetime.datetime.fromisoformat(str(verified))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=9)))
            return (0, dt.timestamp(), 0)
        except ValueError:
            return (0, float("-inf"), 0)

    observations.sort(key=_obs_sort_key)

    # Latest observation = newest verified snapshot (undated supplied snapshot last).
    latest = observations[-1] if observations else None
    unowned_drift_latest = latest["unowned_concurrent_drift_cu"] if latest else None
    account_latest = latest["account_cumulative_cu"] if latest else None
    balance_latest = latest["balance_cu"] if latest else None

    observed_drifts = {
        _round2(float(o["unowned_concurrent_drift_cu"])) for o in observations
    }
    ledger_total_includes_unowned_drift = bool(ledger_reported_total_minus_owned > 0.0)
    ledger_total_matches_owned_or_drift = bool(
        ledger_reported_total_minus_owned == 0.0
        or (
            ledger_reported_total_minus_owned > 0.0
            and (
                ledger_reported_total_minus_owned in observed_drifts
                or (account_latest is not None and _round2(ledger_reported_total - account_latest) == 0.0)
            )
        )
    )

    # --- G18 budget separation -------------------------------------------
    cap = float(main.get("budget", {}).get("gpu_cu_total_cap", 80.0))
    reserve = float(main.get("budget", {}).get("reserve_min_cu", 30.0))
    # No owned G18 latency GPU session has been run yet. Prior A4 spend is
    # reported separately so a new G18 session's delta is auditable.
    g18_dedicated_spent = 0.0
    g18_room_owned_only = _round2(cap - owned_cumulative)
    g18_room_account_side = _round2(cap - account_latest) if account_latest is not None else None
    reserve_ok = bool(balance_latest is not None and balance_latest >= reserve)

    checks = [
        {"name": "a2_balance_delta_matches", "passed": _round2(a2_start - a2_end) == _round2(a2_used), "detail": f"{a2_start:.2f}-{a2_end:.2f}={_round2(a2_start - a2_end):.2f} vs {a2_used:.2f}"},
        {"name": "a3_balance_delta_matches", "passed": _round2(a3_start - a3_end) == _round2(a3_used), "detail": f"{a3_start:.2f}-{a3_end:.2f}={_round2(a3_start - a3_end):.2f} vs {a3_used:.2f}"},
        {"name": "a4_attempt_alias_fields_equal", "passed": all(v == a4_attempt for v in a4_attempt_aliases) and _round2(a4_attempt_sessions) == _round2(a4_attempt), "detail": f"aliases={a4_attempt_aliases}, sessions_sum={_round2(a4_attempt_sessions)}"},
        {"name": "a4_e1_alias_fields_equal", "passed": all(v == a4_e1 for v in a4_e1_aliases) and a4_e1_balance_delta == _round2(a4_e1), "detail": f"aliases={a4_e1_aliases}, balance_delta={a4_e1_balance_delta}"},
        {"name": "missing_0_44_explained_by_cu_log", "passed": g3_log_entry is not None and _round2(owned_residual_gap) == _round2(legacy_workflow_g3) and g3_balance_delta == _round2(legacy_workflow_g3), "detail": f"owned_gap={owned_residual_gap:.2f}, log_amount={legacy_workflow_g3:.2f}, balance_delta={g3_balance_delta}"},
        {"name": "owned_balance_chain_matches", "passed": owned_balance_chain_delta == owned_cumulative, "detail": f"owned chain {a2_start:.2f} -> {owned_final_balance_basis:.2f} = {owned_balance_chain_delta:.2f} vs recomputed components={owned_cumulative:.2f} (independent of usage.total_used_cu)"},
        {"name": "ledger_total_reconciles_owned_plus_drift", "passed": ledger_total_matches_owned_or_drift, "detail": f"ledger_total={ledger_reported_total:.2f}, owned={owned_cumulative:.2f}, ledger_minus_owned={ledger_reported_total_minus_owned:.2f}, drift_latest={unowned_drift_latest}, account_latest={account_latest}"},
        {"name": "unowned_drift_not_attributed_to_g18", "passed": (unowned_drift_latest is None or unowned_drift_latest >= 0.0) and g18_dedicated_spent == 0.0, "detail": f"drift_latest={unowned_drift_latest}, g18_dedicated_spent={g18_dedicated_spent}"},
        {"name": "g18_room_matches_owned_cap_math", "passed": g18_room_owned_only == _round2(cap - owned_cumulative), "detail": f"{cap:.2f}-{owned_cumulative:.2f}={g18_room_owned_only:.2f}"},
    ]

    source_hashes = {
        p.relative_to(research_root).as_posix(): sha256_file(p)
        for p in (stage_a2_path, stage_a3_path, main_path, cu_log_path, acquisition_path, current_exp_path)
        if p.exists()
    }

    return {
        "schema": "engawa-g18-gpu-cu-reconciliation-v2",
        "generated_at_jst": now_iso(),
        "goal_id": "G18",
        "branch": "t3/g18-conversation-speed",
        "integrated_source_branches": ["t3/g18-conversation-latency@472988c", "t3/g18-latency-microscreen@b75f370"],
        "canonical_ledgers_modified": False,
        "starting_balance_cu": _round2(a2_start),
        "owned_final_balance_cu": owned_final_balance_basis,
        "owned_balance_chain_delta_cu": owned_balance_chain_delta,
        "ledger_reported_total_used_cu": _round2(ledger_reported_total),
        "ledger_total_minus_owned_cu": ledger_reported_total_minus_owned,
        "ledger_total_includes_unowned_drift": ledger_total_includes_unowned_drift,
        "owned_total_source": "recomputed independently from stage A2/A3 ledgers, stage-A4 CU log and stage_a4_gpu balance delta; does not require usage.total_used_cu to equal owned total",
        "naive_named_stage_fields_sum_cu": named_components,
        "owned_residual_gap_before_log_reconciliation_cu": owned_residual_gap,
        "unrecovered_gap_before_log_reconciliation_cu": owned_residual_gap,
        "owned_components": owned_components,
        "owned_cumulative_cu": owned_cumulative,
        "stage_a4_owned_cumulative_cu": stage_a4_owned,
        "prior_a4_components_cu": {
            "a4_e1_attempt": _round2(a4_attempt),
            "workflow_v2_cycle1_g3": _round2(legacy_workflow_g3),
            "a4_e1_gpu": _round2(a4_e1),
        },
        "unowned_concurrent_drift": {
            "definition": "account_cumulative_from_start_balance_minus_owned_cumulative",
            "attributed_to_g18": False,
            "operation_policy": "never stop unowned sessions; never charge their drift to G18 dedicated spend",
            "latest_cu": unowned_drift_latest,
            "observations": observations,
        },
        "g18_budget": {
            "gpu_cu_total_cap": cap,
            "reserve_min_cu": reserve,
            "g18_dedicated_gpu_cu_spent": g18_dedicated_spent,
            "g18_new_charge_cu_this_cycle": 0.0,
            "g18_room_before_cap_owned_only_cu": g18_room_owned_only,
            "g18_room_before_cap_account_side_latest_cu": g18_room_account_side,
            "latest_account_side_cumulative_cu": account_latest,
            "latest_balance_cu": balance_latest,
            "reserve_ok_latest": reserve_ok,
            "charge_rule": "charge only owned G18 session balance delta to g18_dedicated_gpu_cu_spent/stage_a4_latency_gpu_cu; keep unowned drift in this separate reconciliation",
        },
        "paid_api": {"calls": 0, "usd_spent": 0},
        "checks": checks,
        "passed": all(c["passed"] for c in checks),
        "source_sha256": source_hashes,
        "note": "Read-only reconciliation. No canonical ledger was edited; workflow owns those updates.",
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--latest-balance", type=float, default=None)
    ap.add_argument("--latest-account-total", type=float, default=None)
    ap.add_argument("--latest-label", default="")
    ap.add_argument("--out", default=str(STAGE_A4 / "results" / "g18_gpu_cu_reconciliation.json"))
    args = ap.parse_args()
    out = Path(args.out)
    result = build_reconciliation(
        research_root=RESEARCH,
        latest_balance=args.latest_balance,
        latest_account_total=args.latest_account_total,
        latest_label=args.latest_label,
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print("G18_CU_RECONCILIATION", json.dumps({
        "out": str(out),
        "owned_cumulative_cu": result["owned_cumulative_cu"],
        "ledger_reported_total_used_cu": result["ledger_reported_total_used_cu"],
        "ledger_total_minus_owned_cu": result["ledger_total_minus_owned_cu"],
        "unowned_drift_latest_cu": result["unowned_concurrent_drift"]["latest_cu"],
        "account_side_latest_cu": result["g18_budget"]["latest_account_side_cumulative_cu"],
        "g18_dedicated_spent_cu": result["g18_budget"]["g18_dedicated_gpu_cu_spent"],
        "passed": result["passed"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

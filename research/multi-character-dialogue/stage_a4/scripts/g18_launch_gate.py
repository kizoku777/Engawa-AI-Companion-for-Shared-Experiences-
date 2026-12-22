#!/usr/bin/env python3
"""Offline G18 owned-GPU launch gate (CPU-only; never calls Colab).

This gate converts the pre-registered launch preconditions into one
machine-readable status without loading a model, starting a GPU session, or
producing latency/quality evidence:

  - frozen v2 preregistration SHA-256 pin matches;
  - GPU budget ledger is within the 80 CU cap;
  - GPU_ACQUISITION.json records an AVAILABLE owned scout session with both
    session id and GPU type.

When no owned slot exists it records BLOCKED_NO_OWNED_GPU_SLOT and keeps
launch_allowed=false. It never stops or competes with unowned sessions, and it
never treats CPU/mock runs as G18 research evidence.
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

DEFAULT_ACQUISITION = STAGE_A4 / "GPU_ACQUISITION.json"
DEFAULT_LEDGER = RESEARCH_ROOT / "GPU_RESOURCE_LEDGER.json"
GPU_CAP_CU = 80.0


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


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


def evaluate_launch_gate(prereg_path: str | Path | None = None,
                         acquisition_path: str | Path | None = None,
                         ledger_path: str | Path | None = None) -> dict:
    prereg_p = Path(prereg_path) if prereg_path else G.DEFAULT_PREREG
    acq_p = Path(acquisition_path) if acquisition_path else DEFAULT_ACQUISITION
    ledger_p = Path(ledger_path) if ledger_path else DEFAULT_LEDGER

    pin_ok, actual_sha = G.verify_prereg_sha256(prereg_p)
    prereg, prereg_error = read_json(prereg_p)
    plan_counts = {}
    plan_error = None
    if prereg and not prereg_error:
        try:
            model = prereg["models"]["primary"]["id"]
            plan_counts = {
                "screen_primary": len(G.build_screen_plan(prereg, model)),
                "screen_smoke": len(G.build_smoke_plan(prereg, model)),
                "screen_gate": len(G.build_screen_plan(prereg, model, include_smoke=False)),
                "expand": len(G.build_expand_plan(prereg, model)),
                "e2": len(G.build_e2_plan(prereg, model, "ndjson")),
            }
        except Exception as e:
            plan_error = f"{type(e).__name__}:{e}"

    acq, acq_error = read_json(acq_p)
    acq_status = acq.get("status")
    acq_session = acq.get("session")
    acq_gpu = acq.get("gpu")
    owned_slot = bool(acq_status == "AVAILABLE" and acq_session and acq_gpu)

    ledger, ledger_error = read_json(ledger_p)
    usage = ledger.get("usage") if isinstance(ledger.get("usage"), dict) else {}
    used_cu = usage.get("total_used_cu")
    remaining_cu = usage.get("remaining_cu")
    budget_blocked = False
    if isinstance(used_cu, (int, float)) and float(used_cu) >= GPU_CAP_CU:
        budget_blocked = True
    if isinstance(remaining_cu, (int, float)) and float(remaining_cu) <= 0.0:
        budget_blocked = True

    if not pin_ok:
        status = "BLOCKED_PREREG_HASH_MISMATCH"
    elif budget_blocked:
        status = "BLOCKED_BUDGET"
    elif acq_status == "CLAIMED" and acq_session:
        status = "BLOCKED_OWNED_SLOT_ALREADY_CLAIMED"
    elif not owned_slot:
        status = "BLOCKED_NO_OWNED_GPU_SLOT"
    else:
        status = "READY_FOR_OWNED_GPU_LAUNCH"

    return {
        "schema": "g18_launch_gate_v1",
        "goal_id": "G18",
        "generated_jst": now_iso(),
        "status": status,
        "launch_allowed": status == "READY_FOR_OWNED_GPU_LAUNCH",
        "gpu_used": False,
        "gpu_session": None,
        "research_evidence": False,
        "evidence_kind": "cpu_only_launch_precondition_check_not_research_evidence",
        "preregistration": {
            "path": display_path(prereg_p),
            "expected_sha256": G.EXPECTED_PREREG_V2_SHA256,
            "actual_sha256": actual_sha,
            "pin_ok": bool(pin_ok),
            "error": prereg_error,
        },
        "plans": plan_counts,
        "plan_error": plan_error,
        "acquisition": {
            "path": display_path(acq_p),
            "status": acq_status,
            "session": acq_session,
            "gpu": acq_gpu,
            "owned_slot_present": owned_slot,
            "checked_at_jst": acq.get("checked_at_jst"),
            "active_sessions_readonly": acq.get("active_sessions_readonly") or [],
            "error": acq_error,
            "note": acq.get("note"),
        },
        "budget": {
            "path": display_path(ledger_p),
            "gpu_cap_cu": GPU_CAP_CU,
            "total_used_cu": used_cu,
            "remaining_cu": remaining_cu,
            "budget_blocked": budget_blocked,
            "error": ledger_error,
        },
        "next_action": (
            "Run frozen A4-LAT-GPU-SCREEN-001 only (worker claims owned slot, verifies pin at launch), "
            "wall<=420s, stage CU<=1.0; Expand/E2 only after screen PASS/NEAR_MISS."
            if status == "READY_FOR_OWNED_GPU_LAUNCH"
            else "Do not launch GPU/model work; wait for an owned AVAILABLE GPU slot and a GPU-enabled cycle."
        ),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Offline G18 owned-GPU launch gate (no Colab call).")
    ap.add_argument("--prereg", default=str(G.DEFAULT_PREREG))
    ap.add_argument("--acquisition", default=str(DEFAULT_ACQUISITION))
    ap.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    out = evaluate_launch_gate(args.prereg, args.acquisition, args.ledger)
    if args.out:
        p = Path(args.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, p)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

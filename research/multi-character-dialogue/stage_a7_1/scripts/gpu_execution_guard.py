#!/usr/bin/env python3
"""GPU execution guard helpers shared by scout/worker (Stage A7.1 Priority 0)."""
from __future__ import annotations
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import experiment_registry as ER

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "EXPERIMENT_REGISTRY.json"


def repo_code_revision(repo_dir: str | Path | None = None) -> str:
    cwd = str(repo_dir or ROOT.parents[1])
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=cwd, capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except Exception:
        pass
    return "unknown"


def normalize_plan_for_id(plan: dict) -> dict:
    """Remove run-specific fields (run_id/session/timestamps/outdirs) while keeping
    experiment semantics, commands, args and models."""
    cmds = []
    for c in plan.get("commands", []):
        args = []
        for a in c.get("args", []):
            s = str(a)
            if s.startswith("/content/a4_latency/") or s.startswith("{RUN_DIR}"):
                s = "{RUN_DIR}"
            elif s.startswith("/content/a4_latency_scripts") or s.startswith("{OUT_DIR}"):
                s = "{OUT_DIR}"
            args.append(s)
        cmds.append({"name": c.get("name"), "script": c.get("script"), "out_dir": c.get("out_dir"), "args": args})
    return {
        "schema": plan.get("schema"),
        "plan_version": plan.get("plan_version"),
        "models": plan.get("models"),
        "commands": cmds,
    }


def spec_from_plan(plan: dict, gpu: str = "", repo_dir: str | Path | None = None, purpose: str | None = None,
                   code_revision: str | None = None, dataset_sha256: str | None = None,
                   max_attempts: int = 2, seed: Any = None) -> dict:
    sig = normalize_plan_for_id(plan)
    sig_sha = ER.sha256_text(ER.canonical_json(sig))
    models = plan.get("models") or []
    model = "+".join(str(m) for m in models) if models else "unknown"
    rev = code_revision or repo_code_revision(repo_dir)
    return ER.spec_from_args(
        experiment_name=f"stage_a4_gpu_worker:{plan.get('plan_version') or plan.get('schema') or 'plan'}:{model}",
        model=model,
        dataset_path="",
        hyperparameters=sig,
        seed=seed,
        evaluation_conditions={"gpu_class": str(gpu or "").upper(), "worker_plan_sha256": sig_sha, "pipeline": "stage_a4_gpu_worker"},
        purpose=purpose or "owned GPU worker plan execution (automatic duplicate guard; reproduction needs new purpose)",
        code_revision=rev,
        model_revision="hf_or_local_configured_in_plan",
        max_attempts=max_attempts,
    ) | {"dataset_sha256": dataset_sha256 or sig_sha}


def registry_has_runnable(registry_path: str | Path = REGISTRY_PATH) -> bool:
    try:
        reg = ER.ExperimentRegistry(registry_path)
        for r in reg.list().values():
            st = r.get("state")
            if st == "PENDING":
                return True
            if st == "FAILED" and int(r.get("attempts", 0)) < int(r.get("max_attempts", 3)):
                return True
    except Exception:
        return False
    return False


def register_pending(spec: dict, registry_path: str | Path = REGISTRY_PATH) -> dict:
    reg = ER.ExperimentRegistry(registry_path)
    return reg.register(spec)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default=str(REGISTRY_PATH))
    ap.add_argument("--has-runnable", action="store_true")
    args = ap.parse_args()
    if args.has_runnable:
        print(json.dumps({"has_runnable": registry_has_runnable(args.registry)}))
    else:
        print(json.dumps({"registry": args.registry, "has_runnable": registry_has_runnable(args.registry)}))

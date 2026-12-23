#!/usr/bin/env python3
"""Engawa Stage A7.1 durable experiment registry and GPU duplicate-execution guard.

Goals:
- Deterministic unique experiment_id from experiment purpose + model/revision +
  dataset SHA256 + code revision + hyperparameters + seed + evaluation conditions.
- State machine: PENDING, CLAIMED, RUNNING, CHECKPOINTED, COMPLETED, FAILED,
  BLOCKED, CANCELLED.
- COMPLETED experiments can never be automatically claimed/rerun. A deliberate
  reproduction must use a new purpose/suffix -> new experiment_id.
- Exclusive cross-process claim via lock file + atomic JSON replace.
- Lease/TTL for crashed workers; retry cap prevents infinite failure loops.
- Atomic result/checkpoint persistence and SHA256 verification for corrupt
  completion files.

No GPU / network / paid API dependencies; CPU-testable.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import socket
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, Optional

STATES = ["PENDING", "CLAIMED", "RUNNING", "CHECKPOINTED", "COMPLETED", "FAILED", "BLOCKED", "CANCELLED"]
ACTIVE_STATES = {"CLAIMED", "RUNNING", "CHECKPOINTED"}
TERMINAL_STATES = {"COMPLETED", "CANCELLED", "BLOCKED"}

DEFAULT_REGISTRY = Path(__file__).resolve().parents[1] / "EXPERIMENT_REGISTRY.json"


def now_iso(ts: Optional[float] = None) -> str:
    dt = datetime.datetime.fromtimestamp(time.time() if ts is None else ts, datetime.timezone(datetime.timedelta(hours=9)))
    return dt.isoformat(timespec="seconds")


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_experiment_id(
    experiment_name: str,
    model: str,
    model_revision: str,
    dataset_sha256: str,
    code_revision: str,
    hyperparameters: dict,
    seed: Any,
    evaluation_conditions: Any,
    purpose: str,
) -> str:
    payload = {
        "experiment_name": str(experiment_name),
        "model": str(model),
        "model_revision": str(model_revision),
        "dataset_sha256": str(dataset_sha256),
        "code_revision": str(code_revision),
        "hyperparameters": hyperparameters,
        "seed": seed,
        "evaluation_conditions": evaluation_conditions,
        "purpose": str(purpose),
    }
    return "exp_" + sha256_text(canonical_json(payload))[:16]


class RegistryError(RuntimeError):
    pass


class ExperimentAlreadyCompleted(RegistryError):
    pass


class ExperimentClaimConflict(RegistryError):
    pass


class ExperimentStateError(RegistryError):
    pass


class RetryLimitExceeded(RegistryError):
    pass


class ResultIntegrityError(RegistryError):
    pass


class FileLock:
    """Small cross-platform exclusive lock file with stale lock recovery."""

    def __init__(self, path: str | Path, timeout: float = 15.0, stale_seconds: float = 60.0):
        self.path = Path(path)
        self.timeout = timeout
        self.stale_seconds = stale_seconds
        self.fd = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        while True:
            try:
                self.fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self.fd, f"{os.getpid()} {socket.gethostname()} {time.time()}\n".encode())
                return self
            except FileExistsError:
                # Recover stale lock only if very old and owning PID is dead locally.
                try:
                    age = time.time() - self.path.stat().st_mtime
                    if age > self.stale_seconds:
                        txt = self.path.read_text(encoding="utf-8", errors="ignore").split()
                        pid = int(txt[0]) if txt and txt[0].isdigit() else -1
                        alive = False
                        if pid > 0:
                            try:
                                os.kill(pid, 0)
                                alive = True
                            except Exception:
                                alive = False
                        if not alive:
                            self.path.unlink()
                            continue
                except Exception:
                    pass
                if time.time() - t0 > self.timeout:
                    raise TimeoutError(f"could not acquire lock {self.path}")
                time.sleep(0.02)

    def __exit__(self, exc_type, exc, tb):
        try:
            if self.fd is not None:
                os.close(self.fd)
        finally:
            self.fd = None
            try:
                if self.path.exists():
                    self.path.unlink()
            except Exception:
                pass


class ExperimentRegistry:
    def __init__(self, path: str | Path = DEFAULT_REGISTRY, clock: Optional[Callable[[], float]] = None,
                 lock_timeout: float = 15.0):
        self.path = Path(path)
        self.lock_path = self.path.with_suffix(self.path.suffix + ".lock")
        self.clock = clock or time.time
        self.lock_timeout = lock_timeout

    def _now(self) -> float:
        return float(self.clock())

    def _read_unlocked(self) -> dict:
        if not self.path.exists():
            return {"schema": "engawa-experiment-registry-v1", "updated": now_iso(self._now()), "experiments": {}}
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception as e:
            raise ExperimentStateError(f"registry corrupt: {e}")
        if not isinstance(d, dict) or not isinstance(d.get("experiments"), dict):
            raise ExperimentStateError("registry schema invalid")
        return d

    def _write_unlocked(self, data: dict):
        data["updated"] = now_iso(self._now())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=self.path.name + ".", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        finally:
            try:
                if os.path.exists(tmp):
                    os.unlink(tmp)
            except Exception:
                pass

    def register(self, spec: dict) -> dict:
        exp_id = spec.get("experiment_id") or compute_experiment_id(
            spec["experiment_name"], spec["model"], spec.get("model_revision", "unknown"),
            spec.get("dataset_sha256", "unknown"), spec.get("code_revision", "unknown"),
            spec.get("hyperparameters", {}), spec.get("seed", None),
            spec.get("evaluation_conditions", {}), spec.get("purpose", ""),
        )
        with FileLock(self.lock_path, timeout=self.lock_timeout):
            d = self._read_unlocked()
            if exp_id in d["experiments"]:
                return d["experiments"][exp_id]
            rec = {
                "experiment_id": exp_id,
                "experiment_name": spec["experiment_name"],
                "model": spec["model"],
                "model_revision": spec.get("model_revision", "unknown"),
                "dataset_sha256": spec.get("dataset_sha256", "unknown"),
                "code_revision": spec.get("code_revision", "unknown"),
                "hyperparameters": spec.get("hyperparameters", {}),
                "seed": spec.get("seed", None),
                "evaluation_conditions": spec.get("evaluation_conditions", {}),
                "purpose": spec.get("purpose", ""),
                "state": "PENDING",
                "owner": None,
                "claim_token": None,
                "lease_expires_at": None,
                "attempts": 0,
                "max_attempts": int(spec.get("max_attempts", 3)),
                "checkpoint": None,
                "result_path": None,
                "result_sha256": None,
                "error": None,
                "history": [{"at": now_iso(self._now()), "state": "PENDING", "note": "registered"}],
                "created_at": now_iso(self._now()),
                "updated_at": now_iso(self._now()),
            }
            d["experiments"][exp_id] = rec
            self._write_unlocked(d)
            return rec

    def get(self, exp_id: str) -> Optional[dict]:
        d = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {"experiments": {}}
        return d.get("experiments", {}).get(exp_id)

    def list(self) -> dict:
        if not self.path.exists():
            return {}
        return self._read_unlocked().get("experiments", {})

    def _append_history(self, rec: dict, state: str, note: str = ""):
        rec.setdefault("history", []).append({"at": now_iso(self._now()), "state": state, "owner": rec.get("owner"), "note": note})
        if len(rec["history"]) > 200:
            rec["history"] = rec["history"][-200:]

    def claim(self, spec: dict, owner: str, lease_seconds: float = 3600.0) -> dict:
        self.register(spec)
        exp_id = compute_experiment_id(
            spec["experiment_name"], spec["model"], spec.get("model_revision", "unknown"),
            spec.get("dataset_sha256", "unknown"), spec.get("code_revision", "unknown"),
            spec.get("hyperparameters", {}), spec.get("seed", None),
            spec.get("evaluation_conditions", {}), spec.get("purpose", ""),
        ) if not spec.get("experiment_id") else spec["experiment_id"]
        with FileLock(self.lock_path, timeout=self.lock_timeout):
            d = self._read_unlocked()
            rec = d["experiments"].get(exp_id)
            if rec is None:
                raise ExperimentStateError(f"experiment not registered: {exp_id}")
            state = rec.get("state")
            now = self._now()
            if state == "COMPLETED":
                raise ExperimentAlreadyCompleted(f"{exp_id} is COMPLETED; automatic re-run forbidden (create a new purpose/reproduction id if intentional)")
            if state in ("BLOCKED", "CANCELLED"):
                raise ExperimentStateError(f"{exp_id} is {state}; cannot claim")
            if state in ACTIVE_STATES:
                exp = rec.get("lease_expires_at")
                lease_ok = isinstance(exp, (int, float)) and exp > now
                if lease_ok and rec.get("owner") != owner:
                    raise ExperimentClaimConflict(f"{exp_id} is {state} by {rec.get('owner')} until {exp}")
                if lease_ok and rec.get("owner") == owner:
                    # Same owner re-claim while active: return existing token (idempotent worker restart)
                    raise ExperimentClaimConflict(f"{exp_id} already active for owner {owner}; use resume_claim")
                # stale claim -> recoverable failure
                rec["error"] = f"stale claim recovered (owner={rec.get('owner')})"
                self._append_history(rec, "FAILED", "stale lease recovered")
                rec["state"] = "FAILED"
            if rec.get("state") == "FAILED":
                if rec.get("attempts", 0) >= rec.get("max_attempts", 3):
                    raise RetryLimitExceeded(f"{exp_id} reached max_attempts={rec.get('max_attempts')}")
            if rec.get("state") not in ("PENDING", "FAILED"):
                raise ExperimentStateError(f"{exp_id} state {rec.get('state')} cannot be claimed")
            token = uuid.uuid4().hex
            rec["state"] = "CLAIMED"
            rec["owner"] = owner
            rec["claim_token"] = token
            rec["attempts"] = int(rec.get("attempts", 0)) + 1
            rec["lease_expires_at"] = now + float(lease_seconds)
            rec["error"] = None
            rec["claimed_at"] = now_iso(now)
            rec["updated_at"] = now_iso(now)
            self._append_history(rec, "CLAIMED", f"owner={owner} attempt={rec['attempts']}")
            self._write_unlocked(d)
            return rec

    def resume_claim(self, exp_id: str, owner: str, lease_seconds: float = 3600.0) -> dict:
        with FileLock(self.lock_path, timeout=self.lock_timeout):
            d = self._read_unlocked(); rec = d["experiments"].get(exp_id)
            if rec is None:
                raise ExperimentStateError(f"unknown experiment {exp_id}")
            if rec.get("state") not in ACTIVE_STATES:
                raise ExperimentStateError(f"{exp_id} not active (state={rec.get('state')})")
            if rec.get("owner") != owner:
                raise ExperimentClaimConflict(f"{exp_id} owned by {rec.get('owner')}, not {owner}")
            if rec.get("lease_expires_at", 0) <= self._now():
                raise ExperimentClaimConflict(f"{exp_id} lease expired")
            return rec

    def _require_token(self, rec: dict, token: str):
        if not token or rec.get("claim_token") != token:
            raise ExperimentStateError("invalid claim token")
        if rec.get("lease_expires_at") is not None and float(rec["lease_expires_at"]) <= self._now() and rec.get("state") not in ("COMPLETED", "FAILED"):
            raise ExperimentStateError("lease expired")

    def mark_running(self, exp_id: str, token: str, lease_seconds: Optional[float] = None) -> dict:
        return self._transition(exp_id, token, "RUNNING", "started", lease_seconds)

    def checkpoint(self, exp_id: str, token: str, checkpoint_path: str, metadata: Optional[dict] = None) -> dict:
        with FileLock(self.lock_path, timeout=self.lock_timeout):
            d = self._read_unlocked(); rec = d["experiments"].get(exp_id)
            if rec is None: raise ExperimentStateError("unknown experiment")
            self._require_token(rec, token)
            if rec.get("state") in ("COMPLETED", "FAILED", "BLOCKED", "CANCELLED"):
                raise ExperimentStateError(f"cannot checkpoint state={rec.get('state')}")
            sha = sha256_file(checkpoint_path) if Path(checkpoint_path).exists() else None
            rec["checkpoint"] = {"path": str(checkpoint_path), "sha256": sha, "metadata": metadata or {}, "at": now_iso(self._now())}
            rec["state"] = "CHECKPOINTED"
            rec["updated_at"] = now_iso(self._now())
            self._append_history(rec, "CHECKPOINTED", str(checkpoint_path))
            self._write_unlocked(d); return rec

    def complete(self, exp_id: str, token: str, result_path: Optional[str] = None, result_meta: Optional[dict] = None) -> dict:
        with FileLock(self.lock_path, timeout=self.lock_timeout):
            d = self._read_unlocked(); rec = d["experiments"].get(exp_id)
            if rec is None: raise ExperimentStateError("unknown experiment")
            self._require_token(rec, token)
            if rec.get("state") == "COMPLETED":
                raise ExperimentStateError("already completed")
            if rec.get("state") in ("BLOCKED", "CANCELLED"):
                raise ExperimentStateError(f"cannot complete state={rec.get('state')}")
            rp = Path(result_path) if result_path else None
            sha = sha256_file(rp) if rp and rp.exists() else None
            rec["state"] = "COMPLETED"
            rec["completed_at"] = now_iso(self._now())
            rec["updated_at"] = now_iso(self._now())
            rec["result_path"] = str(rp) if rp else None
            rec["result_sha256"] = sha
            rec["result_meta"] = result_meta or {}
            rec["error"] = None
            rec["lease_expires_at"] = None
            self._append_history(rec, "COMPLETED", f"result={rp}")
            self._write_unlocked(d); return rec

    def fail(self, exp_id: str, token: str, error: str, retryable: bool = True, lease_seconds: Optional[float] = None) -> dict:
        with FileLock(self.lock_path, timeout=self.lock_timeout):
            d = self._read_unlocked(); rec = d["experiments"].get(exp_id)
            if rec is None: raise ExperimentStateError("unknown experiment")
            self._require_token(rec, token)
            if rec.get("state") == "COMPLETED":
                raise ExperimentStateError("cannot fail completed experiment")
            rec["state"] = "FAILED" if retryable else "BLOCKED"
            rec["error"] = str(error)[:1000]
            rec["updated_at"] = now_iso(self._now())
            rec["lease_expires_at"] = None
            self._append_history(rec, rec["state"], str(error)[:200])
            self._write_unlocked(d); return rec

    def cancel(self, exp_id: str, reason: str = "") -> dict:
        with FileLock(self.lock_path, timeout=self.lock_timeout):
            d = self._read_unlocked(); rec = d["experiments"].get(exp_id)
            if rec is None: raise ExperimentStateError("unknown experiment")
            if rec.get("state") == "COMPLETED":
                raise ExperimentStateError("cannot cancel completed experiment")
            rec["state"] = "CANCELLED"; rec["error"] = reason; rec["lease_expires_at"] = None
            rec["updated_at"] = now_iso(self._now())
            self._append_history(rec, "CANCELLED", reason)
            self._write_unlocked(d); return rec

    def _transition(self, exp_id: str, token: str, state: str, note: str, lease_seconds=None) -> dict:
        with FileLock(self.lock_path, timeout=self.lock_timeout):
            d = self._read_unlocked(); rec = d["experiments"].get(exp_id)
            if rec is None: raise ExperimentStateError("unknown experiment")
            self._require_token(rec, token)
            if rec.get("state") == "COMPLETED":
                raise ExperimentStateError("completed experiment cannot transition")
            rec["state"] = state
            if lease_seconds is not None:
                rec["lease_expires_at"] = self._now() + float(lease_seconds)
            rec["updated_at"] = now_iso(self._now())
            self._append_history(rec, state, note)
            self._write_unlocked(d); return rec

    def verify_completed_result(self, exp_id: str) -> dict:
        rec = self.get(exp_id)
        if not rec or rec.get("state") != "COMPLETED":
            raise ExperimentStateError(f"{exp_id} not COMPLETED")
        rp = rec.get("result_path"); expected = rec.get("result_sha256")
        if not rp or not Path(rp).exists():
            raise ResultIntegrityError(f"result missing for {exp_id}: {rp}")
        actual = sha256_file(rp)
        if expected and actual != expected:
            raise ResultIntegrityError(f"result sha mismatch {exp_id}: expected {expected} actual {actual}")
        return {"ok": True, "path": rp, "sha256": actual}


def spec_from_args(experiment_name, model, dataset_path="", hyperparameters=None, seed=None, evaluation_conditions=None,
                   purpose="", code_revision="unknown", model_revision="unknown", max_attempts=3) -> dict:
    dataset_sha = sha256_file(dataset_path) if dataset_path and Path(dataset_path).exists() else "unknown"
    return {
        "experiment_name": experiment_name, "model": model, "model_revision": model_revision,
        "dataset_sha256": dataset_sha, "code_revision": code_revision,
        "hyperparameters": hyperparameters or {}, "seed": seed,
        "evaluation_conditions": evaluation_conditions or {}, "purpose": purpose,
        "max_attempts": max_attempts,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--get", default="")
    ap.add_argument("--verify", default="")
    args = ap.parse_args()
    reg = ExperimentRegistry(args.registry)
    if args.verify:
        print(json.dumps(reg.verify_completed_result(args.verify), ensure_ascii=False))
    elif args.get:
        print(json.dumps(reg.get(args.get), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(reg.list(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

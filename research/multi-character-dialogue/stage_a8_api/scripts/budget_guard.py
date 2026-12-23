#!/usr/bin/env python3
"""Stage A8-API hard budget guard for direct DeepSeek API calls.

Absolute owner-approved cap: 10 JPY TOTAL for Stage A8-API.
Safety design:
- usable cap 8.5 JPY (1.5 JPY safety margin against FX/model/error)
- FX guard rate 170 JPY/USD (observed market ~161.6 on 2026-12-23)
- worst-case reservation BEFORE every request:
  * ALWAYS peak price
  * ALWAYS cache-miss input price
  * input token upper bound = max(2.0 * chars, 0.8 * utf8_bytes) + 512
  * output tokens = max_tokens (includes reasoning; charged at output price)
- next request allowed only if committed + open reservations + new reservation <= usable cap
- file-locked reserve/settle (thread/process safe) + atomic JSON write
- persistent ledger (restart-safe; never reset)
- timeout/error/no-usage charges the full reserved worst-case amount
- retries are separate requests and are charged separately
- kill switch file `EMERGENCY_STOP` checked before every reservation
- no API key or auth data is stored in this ledger

This module does NOT make network calls. It is tested with mocks before paid use.
"""
from __future__ import annotations
import datetime
import json
import math
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent

CAP_JPY_ABSOLUTE = 10.0
USABLE_CAP_JPY = 8.5
FX_GUARD_JPY_PER_USD = 170.0
FX_ACCOUNTING_JPY_PER_USD = 161.6
MAX_PROMPT_CHARS = 6000
MAX_TOKENS_HARD_CAP = 500
INPUT_TOKEN_MULTIPLIER = 2.0
INPUT_TOKEN_FIXED_OVERHEAD = 512
INPUT_BYTE_MULTIPLIER = 0.8


class BudgetStop(RuntimeError):
    pass


class EmergencyStop(BudgetStop):
    pass


class BudgetLimitExceeded(BudgetStop):
    pass


class InputLimitError(ValueError):
    pass


def now_utc() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def now_jst() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))


def iso_jst() -> str:
    return now_jst().isoformat(timespec="seconds")


def is_peak_utc(dt: datetime.datetime | None = None) -> bool:
    dt = dt or now_utc()
    if dt.weekday() >= 5:
        return False
    h = dt.hour + dt.minute / 60.0
    return (1.0 <= h < 4.0) or (6.0 <= h < 10.0)


def load_pricing(path: Path | None = None) -> dict:
    p = Path(path) if path else (STAGE / "data" / "pricing_20261223.json")
    return json.loads(p.read_text(encoding="utf-8"))


def estimate_input_tokens_upper(prompt_chars: int, prompt_bytes: int | None = None) -> int:
    if prompt_bytes is None:
        # conservative fallback: Japanese 3 bytes/char
        prompt_bytes = prompt_chars * 3
    return int(math.ceil(max(INPUT_TOKEN_MULTIPLIER * prompt_chars, INPUT_BYTE_MULTIPLIER * prompt_bytes))) + INPUT_TOKEN_FIXED_OVERHEAD


def worst_case_cost_usd(prompt_chars: int, max_tokens: int, pricing: dict, prompt_bytes: int | None = None) -> dict:
    """Worst-case cost at ALWAYS peak + ALWAYS cache-miss; reasoning included in max_tokens."""
    p = pricing["peak"]
    in_upper = estimate_input_tokens_upper(prompt_chars, prompt_bytes)
    out_upper = int(max_tokens)
    usd = (in_upper * p["cache_miss_input"] + out_upper * p["output"]) / 1_000_000.0
    return {"input_tokens_upper": in_upper, "max_tokens": out_upper, "cost_usd": usd,
            "cost_jpy_guard": usd * FX_GUARD_JPY_PER_USD,
            "assumptions": "peak prices, cache-miss input, output incl. reasoning <= max_tokens"}


def actual_cost_usd(normalized_usage: dict, pricing: dict, peak: bool | None = None) -> dict:
    """Cost from actual API usage. Does not double count reasoning if completion_tokens includes it."""
    peak = True if peak is None else bool(peak)
    p = pricing["peak"] if peak else pricing["off_peak"]
    hit = int(normalized_usage.get("cache_hit_input_tokens") or 0)
    miss = int(normalized_usage.get("cache_miss_input_tokens") or 0)
    prompt = int(normalized_usage.get("input_tokens") or 0)
    if hit + miss == 0 and prompt:
        miss = prompt
    if prompt == 0:
        prompt = hit + miss
    completion = int(normalized_usage.get("completion_tokens") or normalized_usage.get("output_tokens") or 0)
    reasoning = int(normalized_usage.get("reasoning_tokens") or 0)
    visible = normalized_usage.get("visible_output_tokens")
    # completion_tokens includes reasoning per API schema. Be conservative if fields look inconsistent.
    charged_out = max(completion, reasoning)
    if visible is not None:
        charged_out = max(charged_out, int(visible) + reasoning)
    usd = (hit * p["cache_hit_input"] + miss * p["cache_miss_input"] + charged_out * p["output"]) / 1_000_000.0
    return {"input_tokens": prompt, "cache_hit_input_tokens": hit, "cache_miss_input_tokens": miss,
            "completion_tokens": completion, "reasoning_tokens": reasoning,
            "charged_output_tokens": charged_out, "peak": peak,
            "cost_usd": usd, "cost_jpy_guard": usd * FX_GUARD_JPY_PER_USD,
            "cost_jpy_accounting": usd * FX_ACCOUNTING_JPY_PER_USD}


class _FileLock:
    """Cross-platform exclusive lock using lock-file create semantics + stale timeout."""

    def __init__(self, path: Path, timeout_s: float = 30.0):
        self.path = Path(path)
        self.timeout_s = timeout_s
        self._fd = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.time() + self.timeout_s
        while True:
            try:
                fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()}\n".encode())
                os.close(fd)
                self._fd = True
                return self
            except FileExistsError:
                try:
                    age = time.time() - self.path.stat().st_mtime
                    if age > max(60.0, self.timeout_s * 2):
                        try:
                            self.path.unlink()
                        except OSError:
                            pass
                        continue
                except OSError:
                    pass
                if time.time() > deadline:
                    raise TimeoutError(f"ledger_lock_timeout:{self.path}")
                time.sleep(0.02)

    def __exit__(self, exc_type, exc, tb):
        if self._fd:
            try:
                self.path.unlink()
            except OSError:
                pass
            self._fd = None
        return False


class BudgetGuard:
    def __init__(self, ledger_path: str | Path | None = None, *, cap_jpy: float = CAP_JPY_ABSOLUTE,
                 usable_jpy: float = USABLE_CAP_JPY, fx_guard: float = FX_GUARD_JPY_PER_USD,
                 fx_accounting: float = FX_ACCOUNTING_JPY_PER_USD, pricing: dict | None = None,
                 emergency_stop_path: str | Path | None = None, pricing_path: str | Path | None = None):
        self.ledger_path = Path(ledger_path) if ledger_path else (STAGE / "API_BUDGET_LEDGER.json")
        self.emergency_stop_path = Path(emergency_stop_path) if emergency_stop_path else (STAGE / "EMERGENCY_STOP")
        self.lock_path = self.ledger_path.with_suffix(self.ledger_path.suffix + ".lock")
        self.pricing = pricing if pricing is not None else load_pricing(Path(pricing_path) if pricing_path else None)
        if usable_jpy > cap_jpy:
            raise ValueError("usable_jpy cannot exceed absolute cap")
        self.cap_jpy = float(cap_jpy)
        self.usable_jpy = float(usable_jpy)
        self.fx_guard = float(fx_guard)
        self.fx_accounting = float(fx_accounting)
        self._thread_lock = threading.RLock()

    def _new_ledger(self) -> dict:
        return {
            "schema": "engawa-a8-api-budget-ledger-v1",
            "stage": "stage_a8_api",
            "owner_approval": "direct DeepSeek API allowed ONLY for Stage A8-API, total absolute cap 10 JPY",
            "cap_jpy_absolute": self.cap_jpy,
            "usable_cap_jpy": self.usable_jpy,
            "safety_margin_jpy": round(self.cap_jpy - self.usable_jpy, 4),
            "fx_jpy_per_usd_guard": self.fx_guard,
            "fx_jpy_per_usd_accounting": self.fx_accounting,
            "pricing_snapshot": self.pricing,
            "created_at_jst": iso_jst(),
            "updated_at_jst": iso_jst(),
            "auto_stopped": False,
            "auto_stop_reason": None,
            "reservations": {},
            "requests": [],
            "totals": {
                "calls_reserved": 0, "calls_settled": 0, "calls_failed": 0,
                "committed_usd": 0.0, "committed_jpy_guard": 0.0, "committed_jpy_accounting": 0.0,
                "open_reserved_usd": 0.0, "open_reserved_jpy_guard": 0.0,
                "input_tokens": 0, "completion_tokens": 0, "reasoning_tokens": 0,
                "cache_hit_input_tokens": 0, "cache_miss_input_tokens": 0,
            },
        }

    def _load(self) -> dict:
        if not self.ledger_path.exists():
            return self._new_ledger()
        d = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        d.setdefault("reservations", {})
        d.setdefault("requests", [])
        d.setdefault("totals", self._new_ledger()["totals"])
        return d

    def _save(self, d: dict):
        d["updated_at_jst"] = iso_jst()
        tmp = self.ledger_path.with_suffix(self.ledger_path.suffix + f".tmp{os.getpid()}_{threading.get_ident()}")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.ledger_path)

    def _recompute_open(self, d: dict):
        open_usd = 0.0; open_jpy = 0.0
        for r in d["reservations"].values():
            if r.get("status") == "reserved":
                open_usd += float(r.get("reserved_usd") or 0)
                open_jpy += float(r.get("reserved_jpy_guard") or 0)
        d["totals"]["open_reserved_usd"] = round(open_usd, 10)
        d["totals"]["open_reserved_jpy_guard"] = round(open_jpy, 8)

    def snapshot(self) -> dict:
        with self._thread_lock, _FileLock(self.lock_path):
            d = self._load(); self._recompute_open(d)
            t = d["totals"]
            remaining_usable = self.usable_jpy - t["committed_jpy_guard"] - t["open_reserved_jpy_guard"]
            return {
                "cap_jpy_absolute": d["cap_jpy_absolute"], "usable_cap_jpy": d["usable_cap_jpy"],
                "safety_margin_jpy": d["safety_margin_jpy"],
                "committed_usd": round(t["committed_usd"], 10),
                "committed_jpy_guard": round(t["committed_jpy_guard"], 6),
                "committed_jpy_accounting": round(t["committed_jpy_accounting"], 6),
                "open_reserved_usd": round(t["open_reserved_usd"], 10),
                "open_reserved_jpy_guard": round(t["open_reserved_jpy_guard"], 6),
                "remaining_usable_jpy": round(remaining_usable, 6),
                "remaining_to_absolute_cap_jpy": round(self.cap_jpy - t["committed_jpy_guard"] - t["open_reserved_jpy_guard"], 6),
                "calls_reserved": t["calls_reserved"], "calls_settled": t["calls_settled"], "calls_failed": t["calls_failed"],
                "auto_stopped": bool(d.get("auto_stopped")), "auto_stop_reason": d.get("auto_stop_reason"),
                "fx_jpy_per_usd_guard": d["fx_jpy_per_usd_guard"],
            }

    def _check_emergency(self):
        if self.emergency_stop_path.exists():
            raise EmergencyStop(f"emergency_stop_file_present:{self.emergency_stop_path.name}")
        if os.environ.get("A8_EMERGENCY_STOP", "").strip() not in ("", "0", "false", "False"):
            raise EmergencyStop("A8_EMERGENCY_STOP_env_set")

    def reserve(self, request_id: str, prompt_chars: int, prompt_bytes: int | None = None,
                max_tokens: int = 220, model: str = "deepseek-flash", purpose: str = "") -> dict:
        if not request_id or not isinstance(request_id, str):
            raise ValueError("request_id_required")
        if prompt_chars <= 0 or prompt_chars > MAX_PROMPT_CHARS:
            raise InputLimitError(f"prompt_chars_out_of_bounds:{prompt_chars}/{MAX_PROMPT_CHARS}")
        if max_tokens <= 0 or max_tokens > MAX_TOKENS_HARD_CAP:
            raise InputLimitError(f"max_tokens_out_of_bounds:{max_tokens}/{MAX_TOKENS_HARD_CAP}")
        if model not in ("deepseek-flash",):
            raise InputLimitError(f"model_not_allowed:{model}")
        wc = worst_case_cost_usd(prompt_chars, max_tokens, self.pricing, prompt_bytes)
        with self._thread_lock, _FileLock(self.lock_path):
            self._check_emergency()
            d = self._load()
            if d.get("auto_stopped"):
                raise BudgetLimitExceeded(f"auto_stopped:{d.get('auto_stop_reason')}")
            if request_id in d["reservations"]:
                raise ValueError("duplicate_request_id")
            self._recompute_open(d)
            t = d["totals"]
            projected_guard = t["committed_jpy_guard"] + t["open_reserved_jpy_guard"] + wc["cost_jpy_guard"]
            if projected_guard > self.usable_jpy + 1e-12:
                reason = f"next_call_max_cost_would_exceed_usable_cap:projected_jpy={projected_guard:.6f}>usable={self.usable_jpy:.6f}"
                d["auto_stopped"] = True; d["auto_stop_reason"] = reason
                self._save(d)
                raise BudgetLimitExceeded(reason)
            if projected_guard > self.cap_jpy + 1e-12:
                raise BudgetLimitExceeded("absolute_cap_violation_blocked")
            rec = {
                "request_id": request_id, "purpose": purpose, "model": model,
                "reserved_at_jst": iso_jst(), "prompt_chars": int(prompt_chars),
                "prompt_bytes": int(prompt_bytes) if prompt_bytes is not None else int(prompt_chars * 3),
                "max_tokens": int(max_tokens), "input_tokens_upper": wc["input_tokens_upper"],
                "reserved_usd": wc["cost_usd"], "reserved_jpy_guard": wc["cost_jpy_guard"],
                "status": "reserved",
            }
            d["reservations"][request_id] = rec
            t["calls_reserved"] += 1
            self._recompute_open(d)
            self._save(d)
            return dict(rec, snapshot_after_reserve={
                "committed_jpy_guard": round(t["committed_jpy_guard"], 6),
                "open_reserved_jpy_guard": round(t["open_reserved_jpy_guard"], 6),
                "remaining_usable_jpy": round(self.usable_jpy - t["committed_jpy_guard"] - t["open_reserved_jpy_guard"], 6),
            })

    def settle(self, request_id: str, *, normalized_usage: dict | None = None, peak: bool | None = None,
               timed_out: bool = False, error: str | None = None, status: str = "ok",
               meta: dict | None = None) -> dict:
        with self._thread_lock, _FileLock(self.lock_path):
            d = self._load()
            res = d["reservations"].get(request_id)
            if res is None:
                raise KeyError(f"unknown_request_id:{request_id}")
            if res.get("status") != "reserved":
                raise ValueError(f"reservation_already_settled:{request_id}")
            t = d["totals"]
            used_usage = bool(normalized_usage) and (int(normalized_usage.get("input_tokens") or 0) > 0 or
                                                     int(normalized_usage.get("cache_hit_input_tokens") or 0) > 0 or
                                                     int(normalized_usage.get("cache_miss_input_tokens") or 0) > 0)
            if used_usage and not timed_out and not error:
                cost = actual_cost_usd(normalized_usage, self.pricing, peak)
                charge_usd = cost["cost_usd"]
                charge_source = "actual_usage"
            else:
                # Conservative fallback for timeout / error / missing usage: charge full worst-case reservation.
                cost = {"input_tokens": 0, "cache_hit_input_tokens": 0, "cache_miss_input_tokens": 0,
                        "completion_tokens": 0, "reasoning_tokens": 0, "charged_output_tokens": 0,
                        "peak": True, "cost_usd": res["reserved_usd"],
                        "cost_jpy_guard": res["reserved_jpy_guard"],
                        "cost_jpy_accounting": res["reserved_usd"] * self.fx_accounting}
                charge_usd = res["reserved_usd"]
                charge_source = "reserved_worst_case_conservative"
            res["status"] = "settled"
            res["settled_at_jst"] = iso_jst()
            t["calls_settled"] += 1
            if timed_out or error or status not in ("ok", "parse_error"):
                t["calls_failed"] += 1
            t["committed_usd"] += charge_usd
            t["committed_jpy_guard"] += charge_usd * self.fx_guard
            t["committed_jpy_accounting"] += charge_usd * self.fx_accounting
            if used_usage and not timed_out and not error:
                t["input_tokens"] += int(cost["input_tokens"])
                t["completion_tokens"] += int(cost["completion_tokens"])
                t["reasoning_tokens"] += int(cost["reasoning_tokens"])
                t["cache_hit_input_tokens"] += int(cost["cache_hit_input_tokens"])
                t["cache_miss_input_tokens"] += int(cost["cache_miss_input_tokens"])
            self._recompute_open(d)
            pending = dict(res)
            entry = {
                "request_id": request_id, "purpose": res.get("purpose"), "model": res.get("model"),
                "status": status, "timed_out": bool(timed_out), "error": error,
                "reserved_usd": res["reserved_usd"], "reserved_jpy_guard": res["reserved_jpy_guard"],
                "charged_usd": charge_usd, "charged_jpy_guard": charge_usd * self.fx_guard,
                "charged_jpy_accounting": charge_usd * self.fx_accounting,
                "charge_source": charge_source, "peak": cost["peak"],
                "usage": {k: int(cost.get(k) or 0) for k in ("input_tokens", "cache_hit_input_tokens", "cache_miss_input_tokens",
                                                             "completion_tokens", "reasoning_tokens", "charged_output_tokens")},
                "settled_at_jst": iso_jst(),
            }
            if meta:
                entry["meta"] = meta
            d["requests"].append(entry)
            # auto-stop when remaining usable is too small for even a tiny next call (~0.01 JPY)
            remaining = self.usable_jpy - t["committed_jpy_guard"] - t["open_reserved_jpy_guard"]
            if remaining <= 0.01:
                d["auto_stopped"] = True; d["auto_stop_reason"] = f"remaining_usable_jpy_low:{remaining:.6f}"
            d["reservations"][request_id]["settlement"] = entry
            self._save(d)
            return entry

    def cancel_reservation(self, request_id: str, reason: str = "cancelled_before_send"):
        """Only for a request that was never sent (no API call happened)."""
        with self._thread_lock, _FileLock(self.lock_path):
            d = self._load(); res = d["reservations"].get(request_id)
            if res is None or res.get("status") != "reserved":
                raise ValueError("not_open_reservation")
            res["status"] = "cancelled"; res["cancelled_reason"] = reason
            self._recompute_open(d); self._save(d)

#!/usr/bin/env python3
"""GPU acquisition scout: checks A100/G4/L4 availability without idling on a GPU.

Intended to run every ~30 minutes (T3 automation/workflow). It never stops
sessions it does not own. If any other/unknown active session occupies the
account's slot, it records WAITING_SESSION_SLOT and exits without allocating.
Budget guards: Colab balance must stay >=30 CU and cumulative ledger usage <80 CU.
On success it records the owned session in GPU_ACQUISITION.json for migration;
if an owned AVAILABLE scout session is never claimed within HOLD_LIMIT_MIN it is
stopped to avoid idle GPU holding.
"""
from __future__ import annotations
import datetime
import json
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESEARCH_ROOT = ROOT.parent
OUT = ROOT / "GPU_ACQUISITION.json"
LEDGER = RESEARCH_ROOT / "GPU_RESOURCE_LEDGER.json"
EXP_REGISTRY = RESEARCH_ROOT / "stage_a7_1" / "EXPERIMENT_REGISTRY.json"
COLAB = "/home/sou/.local/bin/colab"
CANDIDATES = ["G4", "A100", "L4"]
HOLD_LIMIT_MIN = 20


def wsl(cmd, timeout=120):
    try:
        r = subprocess.run(["wsl", "-d", "Ubuntu", "--", "bash", "-lc", cmd], capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "") + "\n" + (r.stderr or ""), r.returncode
    except Exception as e:
        return str(e), 1


def parse_usage(text: str) -> dict:
    balance = rate = active = None
    m = re.search(r"Current balance:\s*([0-9.]+)", text)
    if m:
        try: balance = float(m.group(1))
        except Exception: pass
    m = re.search(r"Usage rate:\s*([0-9.]+)", text)
    if m:
        try: rate = float(m.group(1))
        except Exception: pass
    m = re.search(r"Active assignments:\s*([0-9]+)", text)
    if m:
        try: active = int(m.group(1))
        except Exception: pass
    return {"balance_cu": balance, "rate_cu_per_hr": rate, "active": active, "raw": text.strip()[:400]}


def usage():
    text, _ = wsl(f"timeout 20 {COLAB} --auth adc usage 2>&1", 30)
    return parse_usage(text)


def active_sessions():
    text, _ = wsl(f"timeout 20 {COLAB} --auth adc sessions 2>&1", 30)
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("Error")]


def has_runnable_experiment() -> bool:
    try:
        d = json.loads(EXP_REGISTRY.read_text(encoding="utf-8"))
        for r in d.get("experiments", {}).values():
            st = r.get("state")
            if st == "PENDING":
                return True
            if st == "FAILED" and int(r.get("attempts", 0)) < int(r.get("max_attempts", 3)):
                return True
    except Exception:
        return False
    return False


def ledger_used_cu():
    try:
        d = json.loads(LEDGER.read_text(encoding="utf-8"))
        return float(d.get("usage", {}).get("total_used_cu", 0) or 0), float(d.get("usage", {}).get("remaining_cu", 80) or 80)
    except Exception:
        return None, None


def now_iso():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def stop_owned(session: str):
    return wsl(f"timeout 20 {COLAB} --auth adc stop -s {session} 2>&1", 30)


def main():
    now = now_iso()
    prev = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    # Do not overwrite an owned worker-run session while the experiment is active.
    if prev.get("status") == "CLAIMED" and prev.get("session"):
        print("SCOUT_OWNED_RUN_ACTIVE", prev.get("session"), prev.get("run_id"))
        return
    # Preserve an available owned scout session, but stop it if unclaimed too long.
    if prev.get("status") == "AVAILABLE" and prev.get("session"):
        acquired = prev.get("acquired_at_jst")
        age_min = None
        try:
            acquired_dt = datetime.datetime.fromisoformat(str(acquired))
            age_min = (datetime.datetime.now(acquired_dt.tzinfo) - acquired_dt).total_seconds() / 60.0
        except Exception:
            pass
        if age_min is not None and age_min > HOLD_LIMIT_MIN:
            out, _ = stop_owned(prev["session"])
            res = dict(prev)
            res.update({"checked_at_jst": now, "status": "EXPIRED_AND_STOPPED", "session": None, "gpu": None,
                        "expired_session": prev.get("session"), "expire_age_min": round(age_min, 1),
                        "stop_tail": out.strip()[-200:], "note": "Owned scout session unclaimed beyond hold limit; stopped to avoid idle GPU holding."})
            OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("SCOUT_EXPIRED_STOPPED", prev.get("session"))
            return
        print("SCOUT_EXISTING_AVAILABLE", prev.get("session"), prev.get("gpu"))
        return

    u = usage()
    used_cu, remaining_cu = ledger_used_cu()
    res = {"checked_at_jst": now, "usage": u, "ledger_used_cu": used_cu, "ledger_remaining_cu": remaining_cu,
           "candidates_tried": [], "status": "UNAVAILABLE", "session": None, "gpu": None,
           "note": "No idle GPU held; retry in ~30 minutes. Budget guard: balance>=30 CU, cumulative<=80 CU."}
    if u.get("balance_cu") is not None and u["balance_cu"] < 30:
        res["status"] = "BLOCKED_RESERVE"
        res["note"] = f"Colab balance {u['balance_cu']} < 30 CU reserve; no allocation attempted."
        OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("SCOUT_BLOCKED_RESERVE", u)
        return
    if u.get("balance_cu") is None or u.get("active") is None:
        res["status"] = "USAGE_PARSE_FAILED"
        OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("SCOUT_USAGE_PARSE_FAILED")
        return
    if used_cu is not None and (used_cu >= 80.0 or (remaining_cu is not None and remaining_cu <= 0.5)):
        res["status"] = "BLOCKED_CUMULATIVE_CAP"
        res["note"] = f"GPU ledger used {used_cu}/80 CU; no allocation attempted."
        OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("SCOUT_BLOCKED_CUMULATIVE_CAP", used_cu)
        return
    # Stage A7.1 Priority 0: do not acquire a GPU when no unique runnable experiment exists.
    if not has_runnable_experiment():
        res["status"] = "NO_PENDING_EXPERIMENTS"
        res["note"] = "No PENDING or retryable FAILED experiment in stage_a7_1/EXPERIMENT_REGISTRY.json; no GPU allocated. Register a unique pending experiment first."
        OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("SCOUT_NO_PENDING_EXPERIMENTS", EXP_REGISTRY)
        return
    # Never stop or compete with an unowned active session; wait for the slot.
    if (u.get("active") or 0) >= 1:
        sessions = active_sessions()
        res["status"] = "WAITING_SESSION_SLOT"
        res["active_sessions_readonly"] = sessions[:5]
        res["note"] = ("An active session already occupies the account slot; scout does not stop unowned sessions "
                       "and does not allocate duplicates. Wait for it to end, then retry in ~30 min.")
        OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("SCOUT_WAITING_SESSION_SLOT", sessions[:2])
        return
    stamp = time.strftime("%H%M%S")
    for gpu in CANDIDATES:
        name = f"engawa-scout-{gpu.lower()}-{stamp}"
        text, rc = wsl(f"timeout 75 {COLAB} --auth adc new -s {name} --gpu {gpu} 2>&1", 95)
        res["candidates_tried"].append({"gpu": gpu, "session": name, "rc": rc, "tail": text.strip()[-220:]})
        if "Session READY" in text:
            res.update({"status": "AVAILABLE", "session": name, "gpu": gpu, "acquired_at_jst": now,
                        "migration_note": "Owned scout session; verify CU budget and migrate with saved e1 IDs/seeds/ledgers; stop old GPU only after new GPU verified. Unclaimed sessions expire after 20 min."})
            OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("SCOUT_AVAILABLE", gpu, name)
            return
        # Ensure a partially-created session is not left owned/idle.
        if rc == 0:
            stop_owned(name)
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("SCOUT_UNAVAILABLE", CANDIDATES)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""GPU acquisition scout: checks A100/G4/L4 availability without idling on a GPU.

Intended to be run every ~30 minutes (T3 automation/workflow). If no high-end GPU is
available it leaves no session held. On success it records the owned session in
GPU_ACQUISITION.json for a controlled migration; it never stops other users' sessions.
Budget: refuses to attempt if latest Colab balance is below 30 CU or remaining CU <= 0.
"""
from __future__ import annotations
import json, subprocess, time, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "GPU_ACQUISITION.json"
COLAB = "/home/sou/.local/bin/colab"
CANDIDATES = ["G4", "A100", "L4"]


def wsl(cmd, timeout=120):
    try:
        r = subprocess.run(["wsl", "-d", "Ubuntu", "--", "bash", "-lc", cmd], capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "") + "\n" + (r.stderr or ""), r.returncode
    except Exception as e:
        return str(e), 1


def usage():
    text, _ = wsl(f"timeout 20 {COLAB} --auth adc usage 2>&1", 30)
    balance = rate = active = None
    for line in text.splitlines():
        if "Current balance" in line:
            try: balance = float(line.split(":")[1])
            except Exception: pass
        if "Usage rate" in line:
            try: rate = float(line.split(":")[1])
            except Exception: pass
        if "Active assignments" in line:
            try: active = int(line.split(":")[1])
            except Exception: pass
    return {"balance_cu": balance, "rate_cu_per_hr": rate, "active": active, "raw": text.strip()[:300]}


def main():
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")
    prev = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    # If a previously scouted high-end session is still recorded available, do not create duplicates.
    if prev.get("status") == "AVAILABLE" and prev.get("session"):
        print("SCOUT_EXISTING_AVAILABLE", prev.get("session"), prev.get("gpu"))
        return
    u = usage()
    res = {"checked_at_jst": now, "usage": u, "candidates_tried": [], "status": "UNAVAILABLE", "session": None, "gpu": None,
           "note": "No idle GPU held; retry in ~30 minutes. Budget guard: balance>=30 CU."}
    if u["balance_cu"] is not None and u["balance_cu"] < 30:
        res["status"] = "BLOCKED_RESERVE"; OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"); return
    stamp = time.strftime("%H%M%S")
    for gpu in CANDIDATES:
        name = f"engawa-scout-{gpu.lower()}-{stamp}"
        text, rc = wsl(f"timeout 75 {COLAB} --auth adc new -s {name} --gpu {gpu} 2>&1", 95)
        res["candidates_tried"].append({"gpu": gpu, "session": name, "rc": rc, "tail": text.strip()[-220:]})
        if "Session READY" in text:
            res.update({"status": "AVAILABLE", "session": name, "gpu": gpu, "acquired_at_jst": now,
                        "migration_note": "Owned scout session; migrate using saved e1_teacher IDs/seeds/checkpoints/budget; stop old T4 only after new GPU verified."})
            OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("SCOUT_AVAILABLE", gpu, name)
            return
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("SCOUT_UNAVAILABLE", CANDIDATES)


if __name__ == "__main__":
    main()

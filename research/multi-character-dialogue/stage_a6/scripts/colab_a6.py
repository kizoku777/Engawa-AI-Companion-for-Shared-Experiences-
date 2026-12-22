#!/usr/bin/env python3
"""Stage A6 Colab GPU control helper (only manages the owned 'engawa-a6-gpu' session).

Never stops or competes with other sessions. Tries G4/A100/L4 first, then T4.
All commands go through the existing WSL colab CLI used by earlier Engawa research.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COLAB = "/home/sou/.local/bin/colab"
SESSION = "engawa-a6-gpu"
OWNED_STATE = ROOT / "GPU_ACQUISITION.json"


def wsl_quote(p: Path) -> str:
    s = str(p.resolve())
    if len(s) >= 2 and s[1] == ":":
        s = "/mnt/" + s[0].lower() + s[2:].replace("\\", "/")
    return s


def wsl(args: list[str], timeout: float = 120.0) -> tuple[str, int]:
    cmd = ["wsl", "-d", "Ubuntu", "--", COLAB, "--auth", "adc"] + args
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=timeout)
        return (r.stdout or "") + (r.stderr or ""), r.returncode
    except subprocess.TimeoutExpired as e:
        return (e.stdout or "") + (e.stderr or ""), 124


def usage() -> dict:
    out, _ = wsl(["usage"], timeout=30)
    bal = re.search(r"Current balance:\s*([0-9.]+)", out)
    rate = re.search(r"Usage rate:\s*([0-9.]+)", out)
    active = re.search(r"Active assignments:\s*(\d+)", out)
    return {"balance_cu": float(bal.group(1)) if bal else None,
            "rate_cu_per_hr": float(rate.group(1)) if rate else None,
            "active": int(active.group(1)) if active else None, "raw": out.strip()[:300]}


def sessions() -> list[str]:
    out, _ = wsl(["sessions"], timeout=30)
    lines = [l.strip() for l in out.splitlines() if l.strip() and not l.startswith("[?]")]
    return [l for l in lines if "No active sessions" not in l and not l.startswith("[colab] No active")]


def owned_active() -> bool:
    return any(SESSION in l for l in sessions())


def save_state(obj):
    OWNED_STATE.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_status(args=None):
    print(json.dumps({"usage": usage(), "sessions": sessions(), "owned_active": owned_active()}, ensure_ascii=False, indent=2))


def cmd_allocate(args):
    st = {"usage_before": usage(), "sessions_before": sessions()}
    if any(SESSION not in l for l in st["sessions_before"]):
        print(json.dumps({"status": "WAITING_OTHER_SESSION", **st}, ensure_ascii=False))
        return 2
    if owned_active():
        print(json.dumps({"status": "ALREADY_OWNED", **st}, ensure_ascii=False))
        return 0
    gpupref = [g.strip() for g in args.gpus.split(",") if g.strip()]
    for gpu in gpupref:
        out, rc = wsl(["new", "-s", SESSION, "--gpu", gpu], timeout=args.alloc_timeout)
        ok = "Session READY" in out or rc == 0 and "error" not in out.lower()
        if ok:
            state = {"session": SESSION, "gpu": gpu, "status": "AVAILABLE", "acquired_epoch": time.time(),
                     "usage_at_alloc": usage(), "alloc_tail": out.strip()[-300:], "tried": gpupref[: gpupref.index(gpu) + 1]}
            save_state(state)
            print(json.dumps({"status": "ALLOCATED", "gpu": gpu, "tail": out.strip()[-300:]}, ensure_ascii=False))
            return 0
        print("ALLOC_FAIL", gpu, out.strip()[-160:], flush=True)
    print(json.dumps({"status": "ALLOCATION_FAILED", "sessions_after": sessions()}, ensure_ascii=False))
    return 1


def cmd_upload(args):
    out, rc = wsl(["upload", "-s", SESSION, wsl_quote(Path(args.local)), args.remote], timeout=args.timeout)
    print(json.dumps({"rc": rc, "out": out.strip()[-200:]}, ensure_ascii=False))
    return rc


def cmd_download(args):
    out, rc = wsl(["download", "-s", SESSION, args.remote, wsl_quote(Path(args.local))], timeout=args.timeout)
    print(json.dumps({"rc": rc, "out": out.strip()[-200:]}, ensure_ascii=False))
    return rc


def cmd_exec(args):
    script = Path(args.script)
    out, rc = wsl(["exec", "-s", SESSION, "-f", wsl_quote(script), "--timeout", str(args.timeout)], timeout=args.timeout + 20)
    if args.log:
        Path(args.log).write_text(out, encoding="utf-8")
    print(json.dumps({"rc": rc, "tail": out.strip()[-1500:]}, ensure_ascii=False))
    return rc


def cmd_stop(args):
    if not owned_active():
        print(json.dumps({"status": "NO_OWNED_SESSION"}, ensure_ascii=False))
        return 0
    out, rc = wsl(["stop", "-s", SESSION], timeout=45)
    print(json.dumps({"rc": rc, "out": out.strip()[-300:], "sessions_after": sessions(), "usage_after": usage()}, ensure_ascii=False))
    if OWNED_STATE.exists():
        st = json.loads(OWNED_STATE.read_text(encoding="utf-8"))
        st.update({"status": "STOPPED", "stopped_epoch": time.time(), "stop_tail": out.strip()[-300:]})
        save_state(st)
    return rc


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    a = sub.add_parser("allocate")
    a.add_argument("--gpus", default="G4,A100,L4,T4")
    a.add_argument("--alloc-timeout", type=float, default=85)
    u = sub.add_parser("upload"); u.add_argument("local"); u.add_argument("remote"); u.add_argument("--timeout", type=float, default=180)
    d = sub.add_parser("download"); d.add_argument("remote"); d.add_argument("local"); d.add_argument("--timeout", type=float, default=180)
    e = sub.add_parser("exec"); e.add_argument("script"); e.add_argument("--timeout", type=int, default=120); e.add_argument("--log", default="")
    sub.add_parser("stop")
    args = ap.parse_args()
    fn = {"status": cmd_status, "allocate": cmd_allocate, "upload": cmd_upload, "download": cmd_download, "exec": cmd_exec, "stop": cmd_stop}[args.cmd]
    return fn(args) or 0


if __name__ == "__main__":
    sys.exit(main())

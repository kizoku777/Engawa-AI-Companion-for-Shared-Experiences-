#!/usr/bin/env python3
"""Local helper for the official Colab CLI via WSL (Windows host) for Engawa itako GPU stage.

Subcommands: upload, exec, launch, check, wait, download, usage, sessions.
Targets one explicit session name (default engawa-itako-gpu).
"""
from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import time
from pathlib import Path

STAGE = Path(__file__).resolve().parent
WSL = "Ubuntu"
CLI = "/home/sou/.local/bin/colab"
DEFAULT_SESSION = "engawa-itako-gpu"
SESSION = DEFAULT_SESSION


def wsl_path(p: Path) -> str:
    s = str(p.resolve())
    if len(s) >= 2 and s[1] == ":":
        s = "/mnt/" + s[0].lower() + s[2:].replace("\\", "/")
    return s


def colab(args: list[str], timeout: int = 300, input_text: str | None = None) -> subprocess.CompletedProcess:
    cmd = ["wsl", "-d", WSL, "--", CLI, "--auth", "adc", *args]
    return subprocess.run(
        cmd, text=True, input=input_text, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        encoding="utf-8", errors="replace", timeout=timeout,
    )


def exec_remote(file_path: Path, env: dict | None = None, timeout: int = 180) -> subprocess.CompletedProcess:
    args = ["exec", "--session", SESSION, "--file", wsl_path(file_path), "--timeout", str(timeout)]
    for k, v in (env or {}).items():
        args += ["--env", f"{k}={v}"]
    return colab(args, timeout=timeout + 90)


def main() -> None:
    global SESSION
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default=DEFAULT_SESSION)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("upload")
    p.add_argument("local")
    p.add_argument("remote")

    p = sub.add_parser("download")
    p.add_argument("remote")
    p.add_argument("local")

    p = sub.add_parser("exec")
    p.add_argument("--file", required=True)
    p.add_argument("--env", action="append", default=[])
    p.add_argument("--timeout", type=int, default=120)

    p = sub.add_parser("launch")
    p.add_argument("--cmd-json", default=None)
    p.add_argument("--cmd-b64", default=None)
    p.add_argument("--log", default="/content/itako/logs/job.log")
    p.add_argument("--wait", action="store_true")
    p.add_argument("--timeout", type=int, default=3600)
    p.add_argument("--poll", type=int, default=15)

    p = sub.add_parser("check")
    p.add_argument("--log", default="/content/itako/logs/job.log")

    p = sub.add_parser("wait")
    p.add_argument("--log", default="/content/itako/logs/job.log")
    p.add_argument("--timeout", type=int, default=3600)
    p.add_argument("--poll", type=int, default=15)

    sub.add_parser("usage")
    sub.add_parser("sessions")

    args = ap.parse_args()
    SESSION = args.session

    if args.cmd == "usage":
        print(colab(["usage"], timeout=90).stdout)
    elif args.cmd == "sessions":
        print(colab(["sessions"], timeout=90).stdout)
    elif args.cmd == "upload":
        lp = Path(args.local)
        r = colab(["upload", "--session", SESSION, wsl_path(lp), args.remote], timeout=900)
        print(f"upload {lp.name} ({lp.stat().st_size} B) rc={r.returncode} :: {r.stdout[-400:]}")
        if r.returncode != 0:
            sys.exit(1)
    elif args.cmd == "download":
        r = colab(["download", "--session", SESSION, args.remote, wsl_path(Path(args.local))], timeout=900)
        print(f"download {args.remote} rc={r.returncode} :: {r.stdout[-400:]}")
        if r.returncode != 0:
            sys.exit(1)
    elif args.cmd == "exec":
        env = {}
        for kv in args.env:
            if "=" in kv:
                k, v = kv.split("=", 1)
                env[k] = v
        r = exec_remote(Path(args.file), env=env, timeout=args.timeout)
        print(r.stdout)
        if r.returncode != 0:
            sys.exit(r.returncode)
    elif args.cmd == "launch":
        if args.cmd_b64:
            cmd = json.loads(base64.b64decode(args.cmd_b64).decode("utf-8"))
        else:
            cmd = json.loads(args.cmd_json)
        b64 = base64.b64encode(json.dumps(cmd).encode("utf-8")).decode("ascii")
        r = exec_remote(STAGE / "colab_launch.py", env={"ITK_CMD_B64": b64, "ITK_LOG": args.log}, timeout=60)
        print(r.stdout)
        if r.returncode != 0:
            sys.exit(1)
        if args.wait:
            args.cmd = "wait"
    if args.cmd in ("wait", "check"):
        t0 = time.time()
        while True:
            r = exec_remote(STAGE / "colab_jobcheck.py", env={"ITK_LOG": args.log}, timeout=60)
            out = r.stdout or ""
            rc_line = next((l for l in out.splitlines() if l.startswith("RC ")), "RC UNKNOWN")
            print(f"[{time.time()-t0:7.1f}s] {rc_line}", flush=True)
            tail = out.split("-----TAIL-----", 1)[-1].strip().splitlines()[-12:]
            for l in tail:
                print("   ", l[:300], flush=True)
            if args.cmd == "check":
                break
            if rc_line == "RC 0":
                sys.exit(0)
            if rc_line.startswith("RC ") and rc_line.split()[1] not in ("RUNNING_OR_UNKNOWN", "UNKNOWN", ""):
                print(out[-5000:])
                sys.exit(1)
            if time.time() - t0 > args.timeout:
                print("TIMEOUT waiting for remote job")
                sys.exit(2)
            time.sleep(args.poll)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Local helper for the official Colab CLI via WSL (Windows host). No paid API.

Subcommands:
  upload         upload research/assets zips
  bootstrap      run colab_bootstrap.py on VM
  launch         launch detached VM command with log/rc marker
  check          print remote job rc/tail
  wait           wait for remote job rc
  pack-download  zip results/logs on VM, download to local results/_remote_outputs.zip
  exec           run a local python script (path) on VM and print stdout
  usage          colab usage + sessions

All commands target one explicit session name (default engawa-glimmer-pilot).
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]
SCRIPTS = RESEARCH_DIR / "scripts"
DEFAULT_SESSION = "engawa-glimmer-pilot"
WSL = "Ubuntu"
CLI = "/home/sou/.local/bin/colab"


def wsl_path(p: Path) -> str:
    s = str(p.resolve())
    if len(s) >= 2 and s[1] == ":":
        s = "/mnt/" + s[0].lower() + s[2:].replace("\\", "/")
    return s


def colab(args: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    cmd = ["wsl", "-d", WSL, "--", CLI, "--auth", "adc", *args]
    return subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding="utf-8", errors="replace", timeout=timeout)


def exec_remote(file_path: Path, env: dict | None = None, timeout: int = 180) -> subprocess.CompletedProcess:
    args = ["exec", "--session", SESSION, "--file", wsl_path(file_path), "--timeout", str(timeout)]
    for k, v in (env or {}).items():
        args += ["--env", f"{k}={v}"]
    return colab(args, timeout=timeout + 60)


SESSION = DEFAULT_SESSION


def main() -> None:
    global SESSION
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default=DEFAULT_SESSION)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("upload")
    p.add_argument("--bundle-dir", default=str(Path(os.environ.get("TEMP", "")) / "opencode" / "gl_bundle"))
    p.add_argument("--with-s14", action="store_true")

    sub.add_parser("usage")
    sub.add_parser("bootstrap")

    p = sub.add_parser("exec")
    p.add_argument("--file", required=True)
    p.add_argument("--env", action="append", default=[])
    p.add_argument("--timeout", type=int, default=120)

    p = sub.add_parser("launch")
    p.add_argument("--cmd-json", default=None)
    p.add_argument("--cmd-b64", default=None)
    p.add_argument("--log", default="/content/gl/logs/job.log")
    p.add_argument("--wait", action="store_true")
    p.add_argument("--timeout", type=int, default=1800)
    p.add_argument("--poll", type=int, default=20)

    p = sub.add_parser("check")
    p.add_argument("--log", default="/content/gl/logs/job.log")

    p = sub.add_parser("wait")
    p.add_argument("--log", default="/content/gl/logs/job.log")
    p.add_argument("--timeout", type=int, default=1800)
    p.add_argument("--poll", type=int, default=20)

    sub.add_parser("pack-download")

    args = ap.parse_args()
    SESSION = args.session

    if args.cmd == "usage":
        for a in ["usage", "sessions"]:
            r = colab([a], timeout=60)
            print(r.stdout)

    elif args.cmd == "upload":
        bd = Path(args.bundle_dir)
        files = [("gl_research_bundle.zip", "/content/gl_research_bundle.zip"),
                 ("gl_assets.zip", "/content/gl_assets.zip"),
                 ("sweb2_shots.zip", "/content/sweb2_shots.zip")]
        if args.with_s14:
            files.append(("s14-data.zip", "/content/s14-data.zip"))
        # fresh research bundle must be built before upload manually or by caller
        for local_name, remote in files:
            lp = bd / local_name
            if not lp.exists():
                print("MISSING", lp)
                continue
            t0 = time.time()
            r = colab(["upload", "--session", SESSION, wsl_path(lp), remote], timeout=600)
            print(f"upload {local_name} ({lp.stat().st_size} B) rc={r.returncode} {time.time()-t0:.1f}s :: {r.stdout[-300:]}")
            if r.returncode != 0:
                sys.exit(1)

    elif args.cmd == "bootstrap":
        r = exec_remote(SCRIPTS / "colab_bootstrap.py", timeout=180)
        print(r.stdout)

    elif args.cmd == "exec":
        env = {}
        for kv in args.env:
            if "=" in kv:
                k, v = kv.split("=", 1)
                env[k] = v
        r = exec_remote(Path(args.file), env=env, timeout=args.timeout)
        print(r.stdout)

    elif args.cmd == "launch":
        if args.cmd_b64:
            cmd = json.loads(base64.b64decode(args.cmd_b64).decode("utf-8"))
        else:
            cmd = json.loads(args.cmd_json)
        b64 = base64.b64encode(json.dumps(cmd).encode("utf-8")).decode("ascii")
        r = exec_remote(SCRIPTS / "colab_launch.py", env={"GL_CMD_B64": b64, "GL_LOG": args.log}, timeout=60)
        print(r.stdout)
        if r.returncode != 0:
            sys.exit(1)
        if args.wait:
            args.cmd = "wait"

    if args.cmd in ("wait", "check"):
        t0 = time.time()
        while True:
            r = exec_remote(SCRIPTS / "colab_jobcheck.py", env={"GL_LOG": args.log}, timeout=60)
            out = r.stdout or ""
            rc_line = next((l for l in out.splitlines() if l.startswith("RC ")), "RC UNKNOWN")
            print(f"[{time.time()-t0:7.1f}s] {rc_line}")
            tail = out.split("-----TAIL-----", 1)[-1].strip().splitlines()[-8:]
            for l in tail:
                print("   ", l[:300])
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

    elif args.cmd == "pack-download":
        r = exec_remote(SCRIPTS / "colab_pack_outputs.py", timeout=180)
        print(r.stdout)
        out = RESEARCH_DIR / "results" / "_remote_outputs.zip"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.parent.mkdir(parents=True, exist_ok=True)
        r2 = colab(["download", "--session", SESSION, "/content/gl_outputs.zip", wsl_path(out)], timeout=600)
        print("download rc=", r2.returncode, r2.stdout[-1000:])
        if r2.returncode != 0:
            sys.exit(1)
        print("saved", out)


if __name__ == "__main__":
    main()

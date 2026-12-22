#!/usr/bin/env python3
"""Remote (Colab) driver for A4 latency/E2 GPU benchmark pipeline.

Reads plan.json with commands, ensures transformers/Qwen3/bitsandbytes deps,
runs each command sequentially with per-command logs and hard timeouts, writes
DONE.json. Started asynchronously by a4_gpu_worker.py; no paid API.
"""
from __future__ import annotations
import argparse
import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def now_iso():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


SETUP_CODE = r'''
import sys, subprocess, json
try:
    import torch
    print("TORCH", torch.__version__, "CUDA", torch.cuda.is_available(), (torch.cuda.get_device_name(0) if torch.cuda.is_available() else "none"), flush=True)
except Exception as e:
    print("TORCH_ERROR", repr(e), flush=True)
    sys.exit(2)
need_install = False
try:
    import transformers
    print("TRANSFORMERS", transformers.__version__, flush=True)
    from packaging.version import Version
    v = Version(transformers.__version__.split("+")[0])
    if v < Version("4.51.0"):
        print("TRANSFORMERS_TOO_OLD", flush=True); need_install = True
except Exception as e:
    print("TRANSFORMERS_ERROR", repr(e), flush=True); need_install = True
if need_install:
    print("INSTALLING_TRANSFORMERS", flush=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "transformers>=4.51,<5"], check=False)
try:
    import accelerate, bitsandbytes
    print("ACCEL_OK", accelerate.__version__, bitsandbytes.__version__, flush=True)
except Exception as e:
    print("ACCEL_ERROR", repr(e), flush=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "accelerate", "bitsandbytes"], check=False)
import torch, transformers
import accelerate, bitsandbytes
print("SETUP_VERSIONS", json.dumps({"torch": torch.__version__, "transformers": transformers.__version__, "accelerate": accelerate.__version__, "bitsandbytes": bitsandbytes.__version__, "cuda": torch.cuda.is_available(), "gpu": (torch.cuda.get_device_name(0) if torch.cuda.is_available() else "none")}), flush=True)
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--plan", required=True)
    args = ap.parse_args()
    run_dir = Path(args.run_dir)
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    scripts_dir = Path(plan.get("scripts_dir", str(Path(__file__).resolve().parent)))
    print(f"A4_REMOTE_DRIVER_START {now_iso()} run_dir={run_dir}", flush=True)

    # Dependency setup (skip if importing works; log versions for reproducibility)
    print("A4_REMOTE_SETUP_START", flush=True)
    try:
        setup = subprocess.run([sys.executable, "-c", SETUP_CODE], capture_output=True, text=True, timeout=900)
        (run_dir / "setup.log").write_text((setup.stdout or "") + "\n---STDERR---\n" + (setup.stderr or ""), encoding="utf-8")
        print("A4_REMOTE_SETUP_DONE rc=", setup.returncode, "tail=", (setup.stdout or "")[-500:], (setup.stderr or "")[-500:], flush=True)
        setup_ok = setup.returncode == 0
    except Exception as e:
        setup_ok = False
        print("A4_REMOTE_SETUP_ERROR", repr(e), flush=True)

    results = []
    status = "DONE"
    if not setup_ok:
        status = "SETUP_ERROR"
    else:
        for cmd in plan.get("commands", []):
            name = cmd["name"]
            out_dir = run_dir / cmd.get("out_dir", name)
            out_dir.mkdir(parents=True, exist_ok=True)
            script = scripts_dir / cmd["script"]
            argv = [sys.executable, "-u", str(script)] + [str(a).replace("{OUT_DIR}", str(out_dir)).replace("{RUN_DIR}", str(run_dir)) for a in cmd.get("args", [])]
            hard_timeout = float(cmd.get("hard_timeout_s", 1200))
            t0 = time.perf_counter()
            print(f"A4_REMOTE_CMD_START name={name} timeout={hard_timeout} cmd={' '.join(argv)}", flush=True)
            rc = None
            out = ""
            err = ""
            timed_out = False
            try:
                p = subprocess.run(argv, capture_output=True, text=True, timeout=hard_timeout, cwd=str(scripts_dir))
                rc = p.returncode
                out = p.stdout or ""
                err = p.stderr or ""
            except subprocess.TimeoutExpired as e:
                timed_out = True
                rc = -999
                out = (e.stdout or "") if isinstance(e.stdout, str) else ((e.stdout or b"").decode("utf-8", "replace") if e.stdout else "")
                err = ((e.stderr or "") if isinstance(e.stderr, str) else ((e.stderr or b"").decode("utf-8", "replace") if e.stderr else "")) + "\nHARD_TIMEOUT"
            except Exception as e:
                rc = -998
                err = f"command_exception:{type(e).__name__}:{e}"
            elapsed = round(time.perf_counter() - t0, 2)
            log_path = out_dir / "cmd.log"
            log_path.write_text(out + "\n---STDERR---\n" + err, encoding="utf-8")
            rec = {
                "name": name, "out_dir": str(out_dir), "returncode": rc, "timed_out": timed_out,
                "elapsed_s": elapsed, "summary_exists": (out_dir / "summary.json").exists(),
                "results_exists": (out_dir / "results.jsonl").exists(),
                "out_tail": out[-600:], "err_tail": err[-600:],
            }
            results.append(rec)
            print(f"A4_REMOTE_CMD_DONE name={name} rc={rc} timed_out={timed_out} elapsed_s={elapsed} summary={rec['summary_exists']} out_tail={out[-400:]!r} err_tail={err[-400:]!r}", flush=True)
            if timed_out:
                status = "PARTIAL_TIMEOUT"
    done = {
        "schema": "engawa-a4-remote-driver-v1",
        "status": status,
        "finished_jst": now_iso(),
        "run_dir": str(run_dir),
        "plan": plan,
        "commands": results,
    }
    (run_dir / "DONE.json").write_text(json.dumps(done, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A4_REMOTE_DONE " + json.dumps({"status": status, "commands": [{"name": r["name"], "returncode": r["returncode"], "elapsed_s": r["elapsed_s"], "summary_exists": r["summary_exists"]} for r in results]}), flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Local watcher: when pilot outputs reach 840 (Qwen 420 + Swallow 420), download
pilot outputs/meta and launch the detached expansion run on the Colab session."""
import json, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
BASE_WSL = "/mnt/c/Users/junca/.t3/worktrees/engawa-dev/engawa-gpu-emotional-expression-policy/research/gpu-emotional-expression-policy"
WSL = ["wsl", "-d", "Ubuntu", "--", "/home/sou/.local/bin/colab", "--auth", "adc"]
SESSION = "engawa-psd-emotion-gpu"

def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)

def read_count():
    p = RES / "keepalive.log"
    if not p.exists():
        return 0
    lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
    for line in reversed(lines[-10:]):
        m = re.search(r"teacher_outputs_pilot\.jsonl': (\d+)", line)
        if m:
            return int(m.group(1))
    return 0

def main():
    deadline = time.time() + 3600
    while time.time() < deadline:
        c = read_count()
        if c >= 840:
            log(f"detected pilot outputs={c}; waiting 20s for final flush")
            time.sleep(20)
            break
        time.sleep(20)
    else:
        log("timeout waiting for pilot outputs")
        sys.exit(1)
    wres = "/mnt/c/Users/junca/.t3/worktrees/engawa-dev/engawa-gpu-emotional-expression-policy/research/gpu-emotional-expression-policy/results"
    for remote, local in [("/content/teacher_outputs_pilot.jsonl", "teacher_outputs_pilot.jsonl"),
                          ("/content/teacher_run_meta_pilot.jsonl", "teacher_run_meta_pilot.jsonl"),
                          ("/content/pilot.log", "pilot_colab.log")]:
        cmd = WSL + ["download", "-s", SESSION, remote, f"{wres}/{local}"]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
        log(f"download {local}: rc={r.returncode} {r.stdout.strip()[-160:]}")
    # launch expansion; retry if keepalive exec collides
    for attempt in range(8):
        cmd = WSL + ["exec", "-s", SESSION, "--timeout", "60", "-f", f"{BASE_WSL}/colab/start_expansion.py"]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
        log(f"start_expansion attempt {attempt+1}: rc={r.returncode} out={r.stdout.strip()[-300:]} err={r.stderr.strip()[-300:]}")
        if "EXPANSION_STARTED_PID" in (r.stdout or ""):
            log("EXPANSION_STARTED")
            return
        time.sleep(10)
    log("FAILED to start expansion")
    sys.exit(1)

if __name__ == "__main__":
    main()

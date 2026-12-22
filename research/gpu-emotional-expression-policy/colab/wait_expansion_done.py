#!/usr/bin/env python3
"""Local watcher: waits for expansion outputs (gold 400, expanded 300, sarashina 80),
downloads them and the run meta/log. Reports ALL_EXPANSION_DONE to the caller."""
import re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
WRES = "/mnt/c/Users/junca/.t3/worktrees/engawa-dev/engawa-gpu-emotional-expression-policy/research/gpu-emotional-expression-policy/results"
WSL = ["wsl", "-d", "Ubuntu", "--", "/home/sou/.local/bin/colab", "--auth", "adc"]
SESSION = "engawa-psd-emotion-gpu"

def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)

def counts_from_keepalive():
    p = RES / "keepalive.log"
    if not p.exists():
        return {}
    for line in reversed(p.read_text(encoding="utf-8", errors="ignore").splitlines()[-10:]):
        if "expansion (" in line:
            m = re.search(r"expansion \('[^']*', \{(.*?)\}\)", line)
            if not m:
                continue
            out = {}
            for k, v in re.findall(r"'([^']+)': (\d+)", m.group(1)):
                out[k] = int(v)
            return out
    return {}

def download(remote, local):
    r = subprocess.run(WSL + ["download", "-s", SESSION, remote, f"{WRES}/{local}"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    return r.returncode

def main():
    deadline = time.time() + 4 * 3600
    last_log_check = 0
    done = False
    while time.time() < deadline:
        c = counts_from_keepalive()
        if c.get("teacher_outputs_gold.jsonl", 0) >= 400 and c.get("teacher_outputs_expanded.jsonl", 0) >= 300 and c.get("teacher_outputs_sarashina80.jsonl", 0) >= 80:
            log(f"counts complete: {c}")
            done = True
            break
        if time.time() - last_log_check > 60:
            last_log_check = time.time()
            rc = download("/content/expansion.log", "expansion_colab.log")
            if rc == 0:
                txt = (RES / "expansion_colab.log").read_text(encoding="utf-8", errors="ignore")
                if "ALL EXPANSION DONE" in txt:
                    log(f"expansion.log says ALL EXPANSION DONE; counts={c}")
                    done = True
                    break
        time.sleep(30)
    if not done:
        log("timeout waiting for expansion")
        sys.exit(1)
    time.sleep(15)
    for remote, local in [
        ("/content/teacher_outputs_gold.jsonl", "teacher_outputs_gold.jsonl"),
        ("/content/teacher_run_meta_gold.jsonl", "teacher_run_meta_gold.jsonl"),
        ("/content/teacher_outputs_expanded.jsonl", "teacher_outputs_expanded.jsonl"),
        ("/content/teacher_run_meta_expanded.jsonl", "teacher_run_meta_expanded.jsonl"),
        ("/content/teacher_outputs_sarashina80.jsonl", "teacher_outputs_sarashina80.jsonl"),
        ("/content/teacher_run_meta_sarashina80.jsonl", "teacher_run_meta_sarashina80.jsonl"),
        ("/content/expansion.log", "expansion_colab.log"),
    ]:
        rc = download(remote, local)
        log(f"download {local}: rc={rc}")
    log("ALL_EXPANSION_DONE")

if __name__ == "__main__":
    main()

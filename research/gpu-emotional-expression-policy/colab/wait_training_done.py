#!/usr/bin/env python3
"""Local watcher: waits for ALL TRAINING DONE in expansion log, packages models_out in the
Colab kernel, downloads archive. Logs progress periodically."""
import subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
BASE_WSL = "/mnt/c/Users/junca/.t3/worktrees/engawa-dev/engawa-gpu-emotional-expression-policy/research/gpu-emotional-expression-policy"
BASE_WRES = "/mnt/c/Users/junca/.t3/worktrees/engawa-dev/engawa-gpu-emotional-expression-policy/research/gpu-emotional-expression-policy/results"
WSL = ["wsl", "-d", "Ubuntu", "--", "/home/sou/.local/bin/colab", "--auth", "adc"]
SESSION = "engawa-psd-emotion-gpu"

def log(m): print(time.strftime("%H:%M:%S"), m, flush=True)

def main():
    deadline = time.time() + 5 * 3600
    last_dl = 0
    done = False
    while time.time() < deadline:
        if time.time() - last_dl > 60:
            last_dl = time.time()
            r = subprocess.run(WSL + ["download", "-s", SESSION, "/content/training.log", f"{BASE_WRES}/training_colab.log"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
        p = RES / "training_colab.log"
        if p.exists():
            txt = p.read_text(encoding="utf-8", errors="ignore")
            if "ALL TRAINING DONE" in txt:
                log("ALL TRAINING DONE detected")
                done = True
                break
        time.sleep(30)
    if not done:
        log("timeout waiting for training"); sys.exit(1)
    time.sleep(15)
    # package inside kernel via colab exec (kernel idle now)
    r = subprocess.run(WSL + ["exec", "-s", SESSION, "--timeout", "300", "-f", f"{BASE_WSL}/colab/package_models.py"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    log(f"package rc={r.returncode} out={r.stdout.strip()[-300:]} err={r.stderr.strip()[-300:]}")
    if "ARCHIVE" not in (r.stdout or ""):
        # retry once / alternate: run tar through exec wrapper
        r = subprocess.run(WSL + ["exec", "-s", SESSION, "--timeout", "300", "-f", f"{BASE_WSL}/colab/package_models.py"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
        log(f"package retry rc={r.returncode} out={r.stdout.strip()[-300:]}")
    r = subprocess.run(WSL + ["download", "-s", SESSION, "/content/models_out_archive.tar.gz", f"{BASE_WRES}/models_out_archive.tar.gz"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    log(f"download archive rc={r.returncode} {r.stdout.strip()[-200:]}")
    # Also download training.log final
    subprocess.run(WSL + ["download", "-s", SESSION, "/content/training.log", f"{BASE_WRES}/training_colab.log"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    log("TRAINING_ARTIFACTS_DOWNLOADED")

if __name__ == "__main__":
    main()

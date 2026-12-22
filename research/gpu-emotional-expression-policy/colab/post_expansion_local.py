#!/usr/bin/env python3
"""After expansion outputs are downloaded: merge Sarashina subset into pilot outputs, build
teacher quality/consensus, upload consensus, and start detached training on the T4 session."""
import json, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
SCRIPTS = ROOT / "scripts"
WSL = ["wsl", "-d", "Ubuntu", "--", "/home/sou/.local/bin/colab", "--auth", "adc"]
WSL_BASE = "/mnt/c/Users/junca/.t3/worktrees/engawa-dev/engawa-gpu-emotional-expression-policy/research/gpu-emotional-expression-policy"
SESSION = "engawa-psd-emotion-gpu"

def log(m): print(time.strftime("%H:%M:%S"), m, flush=True)

def load(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]

def main():
    pilot = load(RES / "teacher_outputs_pilot.jsonl")
    sara_path = RES / "teacher_outputs_sarashina80.jsonl"
    merged = list(pilot)
    sara_n = 0
    if sara_path.exists():
        sara = load(sara_path)
        sara_n = len(sara)
        merged += sara
    merged_path = RES / "teacher_outputs_pilot_all.jsonl"
    with merged_path.open("w", encoding="utf-8") as f:
        for o in merged:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    log(f"merged pilot outputs: {len(pilot)} + sarashina {sara_n} = {len(merged)}")
    metas = ",".join(str(RES / m) for m in ["teacher_run_meta_pilot.jsonl", "teacher_run_meta_gold.jsonl", "teacher_run_meta_expanded.jsonl", "teacher_run_meta_sarashina80.jsonl"])
    cmd = [sys.executable, str(SCRIPTS / "build_teacher_labels.py"),
           "--pilot-outputs", str(merged_path),
           "--gold-outputs", str(RES / "teacher_outputs_gold.jsonl"),
           "--extra-outputs", str(RES / "teacher_outputs_expanded.jsonl"),
           "--meta-files", metas]
    log("running build_teacher_labels")
    r = subprocess.run(cmd)
    if r.returncode != 0:
        log("build_teacher_labels FAILED"); sys.exit(1)
    q = json.loads((RES / "teacher_quality_summary.json").read_text(encoding="utf-8"))
    log("consensus teachers: " + str(q.get("consensus_teachers")))
    for a, v in q["teachers"].items():
        gm = (q.get("teacher_gold_metrics_vs_author_labels") or {}).get(a, {})
        log(f"teacher {a}: pilot={v.get('n_pilot')} valid={v.get('json_valid_rate')} fit_weak={(v.get('pilot_vs_weak_labels') or {}).get('preset_fit_rate')} gold_n={v.get('n_gold')} gold_fit={gm.get('preset_fit_rate')} gold_contra={gm.get('contradiction_rate')}")
    # upload consensus + metas
    for local, remote in [(ROOT / "data" / "teacher_consensus.jsonl", "/content/teacher_consensus.jsonl")]:
        r = subprocess.run(WSL + ["upload", "-s", SESSION, f"{WSL_BASE}/data/teacher_consensus.jsonl", remote], capture_output=True, text=True, encoding="utf-8", errors="ignore")
        log(f"upload {remote}: rc={r.returncode} {r.stdout.strip()[-160:]}")
        if r.returncode != 0:
            # colab upload local path must be WSL-visible; use /mnt path
            pass
    # start detached all-training
    for attempt in range(8):
        r = subprocess.run(WSL + ["exec", "-s", SESSION, "--timeout", "60", "-f", f"{WSL_BASE}/colab/start_all_training.py"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
        log(f"start_all_training attempt {attempt+1}: rc={r.returncode} out={r.stdout.strip()[-240:]} err={r.stderr.strip()[-200:]}")
        if "ALL_TRAINING_STARTED_PID" in (r.stdout or ""):
            log("TRAINING_STARTED")
            return
        time.sleep(10)
    log("FAILED to start training"); sys.exit(1)

if __name__ == "__main__":
    main()

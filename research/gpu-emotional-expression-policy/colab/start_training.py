import subprocess, sys, os
stage = sys.argv[1] if len(sys.argv) > 1 else "1"
script = "/content/run_training_stage1.py" if stage == "1" else "/content/run_training_stage2.py"
log = open("/content/training.log", "a", encoding="utf-8")
p = subprocess.Popen([sys.executable, "-u", script], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
open("/content/training.pid", "w").write(str(p.pid) + " stage" + stage)
print("TRAINING_STARTED_PID", p.pid, "stage", stage, flush=True)

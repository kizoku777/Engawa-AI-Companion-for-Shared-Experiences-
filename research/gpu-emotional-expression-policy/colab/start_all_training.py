import subprocess, sys
log = open("/content/training.log", "a", encoding="utf-8")
p = subprocess.Popen([sys.executable, "-u", "/content/run_training_all.py"], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
open("/content/training.pid", "w").write(str(p.pid))
print("ALL_TRAINING_STARTED_PID", p.pid, flush=True)

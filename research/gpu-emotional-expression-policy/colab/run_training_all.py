import subprocess, sys, time
for script in ("/content/run_training_stage1.py", "/content/run_training_stage2.py"):
    print(f"=== ALL_TRAINING PHASE {script} START {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}", flush=True)
    t = time.time()
    p = subprocess.run([sys.executable, "-u", script])
    print(f"=== ALL_TRAINING PHASE {script} END rc={p.returncode} seconds={round(time.time()-t,1)}", flush=True)
print("ALL TRAINING DONE", flush=True)

import subprocess, sys, time
py = sys.executable
def run(name, args):
    print(f"=== {name} START {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}", flush=True)
    t = time.time()
    p = subprocess.run([py, "-u"] + args)
    print(f"=== {name} END rc={p.returncode} seconds={round(time.time()-t,1)} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}", flush=True)
run("mlp_gbdt", [
    "/content/train_mlp_gbdt_colab.py",
    "--data", "/content/scenarios_all.jsonl",
    "--teacher-labels", "/content/teacher_consensus.jsonl",
    "--out-root", "/content/models_out",
    "--regimes", "teacher_mix,weak_all",
    "--mlp-configs", "100kb,1mb,5mb,10mb",
    "--gbdt-configs", "100kb,1mb",
    "--epochs", "10", "--batch-size", "128",
    "--teacher-weight", "3.0", "--weak-weight", "0.5",
])
print("STAGE1 DONE", flush=True)

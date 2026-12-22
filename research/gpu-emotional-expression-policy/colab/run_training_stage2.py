import subprocess, sys, time
py = sys.executable
def run(name, args):
    print(f"=== {name} START {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}", flush=True)
    t = time.time()
    p = subprocess.run([py, "-u"] + args)
    print(f"=== {name} END rc={p.returncode} seconds={round(time.time()-t,1)} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}", flush=True)
run("gru", [
    "/content/train_gru_colab.py",
    "--data", "/content/scenarios_all.jsonl",
    "--teacher-labels", "/content/teacher_consensus.jsonl",
    "--out-root", "/content/models_out",
    "--regimes", "teacher_mix",
    "--configs", "100kb,1mb,5mb,10mb",
    "--epochs", "6", "--batch-size", "64",
])
run("bert", [
    "/content/train_bert_colab.py",
    "--data", "/content/scenarios_all.jsonl",
    "--teacher-labels", "/content/teacher_consensus.jsonl",
    "--out-dir", "/content/models_out/teacher_mix/bert_tiny_ja",
    "--regime", "teacher_mix", "--epochs", "8", "--lr", "0.0001",
])
print("STAGE2 DONE", flush=True)

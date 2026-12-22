import subprocess, sys, time
base = [sys.executable, "-u", "/content/run_teachers_colab.py", "--max-new-tokens", "300"]
runs = [
    ("gold", base + ["--input", "/content/teacher_inputs_gold.jsonl", "--output", "/content/teacher_outputs_gold.jsonl",
                     "--meta", "/content/teacher_run_meta_gold.jsonl", "--models", "qwen2.5-7b-instruct,swallow-8b", "--batch-size", "8"]),
    ("expanded300_qwen", base + ["--input", "/content/teacher_inputs_expanded300.jsonl", "--output", "/content/teacher_outputs_expanded.jsonl",
                                 "--meta", "/content/teacher_run_meta_expanded.jsonl", "--models", "qwen2.5-7b-instruct", "--batch-size", "8"]),
    ("sarashina80", base + ["--input", "/content/teacher_inputs_sarashina80.jsonl", "--output", "/content/teacher_outputs_sarashina80.jsonl",
                            "--meta", "/content/teacher_run_meta_sarashina80.jsonl", "--models", "sarashina-3b", "--batch-size", "4"]),
]
for name, cmd in runs:
    print(f"=== PHASE {name} START {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}", flush=True)
    p = subprocess.run(cmd)
    print(f"=== PHASE {name} END rc={p.returncode} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}", flush=True)
print("ALL EXPANSION DONE", flush=True)

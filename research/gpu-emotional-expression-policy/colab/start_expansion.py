import subprocess, sys, time
base = [sys.executable, "-u", "/content/run_teachers_colab.py", "--batch-size", "8", "--max-new-tokens", "300"]
runs = [
    base + ["--input", "/content/teacher_inputs_gold.jsonl", "--output", "/content/teacher_outputs_gold.jsonl",
            "--meta", "/content/teacher_run_meta_gold.jsonl", "--models", "qwen2.5-7b-instruct,swallow-8b"],
    base + ["--input", "/content/teacher_inputs_expanded.jsonl", "--output", "/content/teacher_outputs_expanded.jsonl",
            "--meta", "/content/teacher_run_meta_expanded.jsonl", "--models", "qwen2.5-7b-instruct,swallow-8b"],
    [sys.executable, "-u", "/content/run_teachers_colab.py", "--batch-size", "4", "--max-new-tokens", "300",
     "--input", "/content/teacher_inputs_sarashina80.jsonl", "--output", "/content/teacher_outputs_sarashina80.jsonl",
     "--meta", "/content/teacher_run_meta_sarashina80.jsonl", "--models", "sarashina-3b"],
]
def launch():
    log = open("/content/expansion.log", "a", encoding="utf-8")
    p = subprocess.Popen([sys.executable, "-u", "/content/run_expansion.py"], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    open("/content/expansion.pid", "w").write(str(p.pid))
    print("EXPANSION_STARTED_PID", p.pid, flush=True)
launch()

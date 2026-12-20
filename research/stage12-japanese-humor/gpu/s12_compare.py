"""Wrapper: run teacher comparison on compare prompts (60)."""
import subprocess, sys, time
print("S12_COMPARE_START", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), flush=True)
MODELS = ",".join([
    "qwen3_1.7b:unsloth/Qwen3-1.7B-bnb-4bit:bnb4",
    "qwen3_4b:unsloth/Qwen3-4B-bnb-4bit:bnb4",
    "qwen3_8b:unsloth/Qwen3-8B-bnb-4bit:bnb4",
    "qwen3_14b:unsloth/Qwen3-14B-bnb-4bit:bnb4",
    "qwen3_32b:unsloth/Qwen3-32B-bnb-4bit:bnb4",
    "sarashina_3b:sbintuitions/sarashina2.2-3b-instruct-v0.1:bf16",
])
cmd = [sys.executable, "/content/s12/run_teacher.py",
       "--prompts", "/content/s12/data/teacher_prompts_compare.jsonl",
       "--out", "/content/s12/out/compare", "--models", MODELS,
       "--max-new-tokens", "150", "--batch-size", "8"]
raise SystemExit(subprocess.call(cmd))

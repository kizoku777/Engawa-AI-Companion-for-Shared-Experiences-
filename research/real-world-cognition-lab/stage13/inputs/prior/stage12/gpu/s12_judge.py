"""Wrapper: run blind judge prompts with Sarashina (and optionally Qwen3-14B)."""
import os, subprocess, sys, time
MODEL_MAP = {
    "qwen3_1.7b": "unsloth/Qwen3-1.7B-bnb-4bit:bnb4",
    "qwen3_4b": "unsloth/Qwen3-4B-bnb-4bit:bnb4",
    "qwen3_8b": "unsloth/Qwen3-8B-bnb-4bit:bnb4",
    "qwen3_14b": "unsloth/Qwen3-14B-bnb-4bit:bnb4",
    "qwen3_32b": "unsloth/Qwen3-32B-bnb-4bit:bnb4",
    "sarashina_3b": "sbintuitions/sarashina2.2-3b-instruct-v0.1:bf16",
}
names = os.environ.get("S12_JUDGE_MODELS", "sarashina_3b").split(",")
models = ",".join(f"{n}:{MODEL_MAP[n]}" for n in names)
limit = os.environ.get("S12_LIMIT", "0")
offset = os.environ.get("S12_OFFSET", "0")
print("S12_JUDGE_START", names, "limit", limit, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), flush=True)
cmd = [sys.executable, "/content/s12/run_teacher.py", "--prompts", "/content/s12/data/judge_prompts.jsonl",
       "--out", "/content/s12/out/judge", "--models", models, "--max-new-tokens", "70", "--batch-size", "8",
       "--limit", limit, "--offset", offset]
raise SystemExit(subprocess.call(cmd))

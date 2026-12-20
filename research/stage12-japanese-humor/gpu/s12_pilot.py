"""Wrapper: run pilot main (1200) or variants (120) with selected model via env vars.

Env: S12_MODEL (default qwen3_14b), S12_VARIANT (0=main, 1=variants), S12_LIMIT (0=all), S12_OFFSET (0)
"""
import os, subprocess, sys, time
MODEL_MAP = {
    "qwen3_1.7b": "unsloth/Qwen3-1.7B-bnb-4bit:bnb4",
    "qwen3_4b": "unsloth/Qwen3-4B-bnb-4bit:bnb4",
    "qwen3_8b": "unsloth/Qwen3-8B-bnb-4bit:bnb4",
    "qwen3_14b": "unsloth/Qwen3-14B-bnb-4bit:bnb4",
    "qwen3_32b": "unsloth/Qwen3-32B-bnb-4bit:bnb4",
    "sarashina_3b": "sbintuitions/sarashina2.2-3b-instruct-v0.1:bf16",
}
name = os.environ.get("S12_MODEL", "qwen3_14b")
variant = os.environ.get("S12_VARIANT", "0") == "1"
limit = os.environ.get("S12_LIMIT", "0")
offset = os.environ.get("S12_OFFSET", "0")
prompts = "/content/s12/data/teacher_prompts_variants.jsonl" if variant else "/content/s12/data/teacher_prompts_pilot.jsonl"
out = "/content/s12/out/variants" if variant else "/content/s12/out/pilot"
maxnew = "240" if variant else "150"
batch = "4" if variant else "8"
model_spec = f"{name}:{MODEL_MAP[name]}"
print("S12_PILOT_START", name, "variant", variant, "limit", limit, "offset", offset, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), flush=True)
cmd = [sys.executable, "/content/s12/run_teacher.py", "--prompts", prompts, "--out", out,
       "--models", model_spec, "--max-new-tokens", maxnew, "--batch-size", batch,
       "--limit", limit, "--offset", offset]
raise SystemExit(subprocess.call(cmd))

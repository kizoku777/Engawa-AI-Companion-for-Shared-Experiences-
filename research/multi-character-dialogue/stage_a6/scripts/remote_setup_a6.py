#!/usr/bin/env python3
"""Remote env/model prep for Stage A6 on the owned Colab T4 session."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

print("SETUP_START", flush=True)
import torch
print("TORCH", torch.__version__, "CUDA", torch.cuda.is_available(), flush=True)
if torch.cuda.is_available():
    p = torch.cuda.get_device_properties(0)
    print("GPU", torch.cuda.get_device_name(0), "VRAM_GB", round(p.total_memory / 1e9, 2), flush=True)
try:
    import transformers, peft, accelerate
    print("LIBS", transformers.__version__, peft.__version__, accelerate.__version__, flush=True)
except Exception as e:
    print("LIBS_MISSING", repr(e), flush=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "transformers>=4.51,<5", "peft", "accelerate"], check=False)
    import transformers, peft, accelerate
    print("LIBS_AFTER", transformers.__version__, peft.__version__, accelerate.__version__, flush=True)

if True:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    t0 = time.time()
    name = "Qwen/Qwen3-1.7B"
    tok = AutoTokenizer.from_pretrained(name, trust_remote_code=True)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    dtype = torch.float16
    model = AutoModelForCausalLM.from_pretrained(name, torch_dtype=dtype, trust_remote_code=True).to("cuda")
    model.eval()
    print("MODEL_LOADED", name, "seconds", round(time.time() - t0, 1), "vram_gb", round(torch.cuda.memory_allocated() / 1e9, 2), flush=True)
    msgs = [{"role": "user", "content": "ゲーム実況の短い一言をください。"}]
    try:
        prompt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    except TypeError:
        prompt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    enc = tok(prompt, return_tensors="pt", add_special_tokens=False).to("cuda")
    t1 = time.time()
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=32, do_sample=False, pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id)
    txt = tok.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True)
    print("SMOKE_OUT", repr(txt), "seconds", round(time.time() - t1, 2), flush=True)
    torch.cuda.empty_cache()
print("SETUP_DONE", flush=True)

#!/usr/bin/env python3
"""A8 GPU environment/model accessibility probe (short; uses existing owned T4 session)."""
import json, os, sys, time, traceback
from pathlib import Path
import torch
print("GPU_PROBE_START", flush=True)
info = {"torch": torch.__version__, "cuda_available": torch.cuda.is_available()}
if torch.cuda.is_available():
    p = torch.cuda.get_device_properties(0)
    info.update({"gpu": torch.cuda.get_device_name(0), "vram_gb": round(p.total_memory / 1024**3, 2), "capability": f"{p.major}.{p.minor}"})
try:
    import transformers
    info["transformers"] = transformers.__version__
    for mod, key in [("peft", "peft"), ("bitsandbytes", "bitsandbytes"), ("accelerate", "accelerate"), ("datasets", "datasets"), ("sentencepiece", "sentencepiece"), ("optimum", "optimum"), ("onnx", "onnx"), ("onnxruntime", "onnxruntime"), ("huggingface_hub", "huggingface_hub")]:
        try:
            m = __import__(mod); info[key] = getattr(m, "__version__", "installed")
        except Exception as e:
            info[key] = None
except Exception:
    info["transformers_error"] = traceback.format_exc()[-500:]
print("ENV", json.dumps(info, ensure_ascii=False), flush=True)
from transformers import AutoConfig, AutoTokenizer, AutoModelForCausalLM, AutoModelForSeq2SeqLM
for mid in ["unsloth/gemma-3-270m-it", "unsloth/gemma-3-270m", "Qwen/Qwen3.5-0.8B", "ku-nlp/deberta-v2-tiny-japanese"]:
    t0 = time.time()
    try:
        cfg = AutoConfig.from_pretrained(mid)
        print("CONFIG_OK", mid, "type=", getattr(cfg, "model_type", None), "arch=", getattr(cfg, "architectures", None), "vocab=", getattr(cfg, "vocab_size", None), "sec=", round(time.time()-t0, 2), flush=True)
    except Exception as e:
        print("CONFIG_ERR", mid, type(e).__name__, str(e)[:220], flush=True)

# Test actual Gemma IT load + one Japanese generation on GPU
t0 = time.time()
try:
    from transformers import AutoTokenizer, AutoModelForCausalLM
    mid = "unsloth/gemma-3-270m-it"
    tok = AutoTokenizer.from_pretrained(mid)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(mid, torch_dtype=torch.float16, device_map="auto")
    model.eval()
    print("GEMMA_LOAD_OK", round(time.time()-t0, 2), "params_M", round(sum(p.numel() for p in model.parameters())/1e6, 2), "mem_MB", round(torch.cuda.memory_allocated()/1024**2, 1), flush=True)
    prompt = "あなたはゲーム実況を一緒に見る友人です。画面: ボスが攻撃準備モーションに入った。ユーザー: 「今どうすればいい？」。短く日本語で答えてください。"
    msgs = [{"role": "user", "content": prompt}]
    text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    inp = tok(text, return_tensors="pt").to(model.device)
    t1 = time.time()
    with torch.no_grad():
        out = model.generate(**inp, max_new_tokens=40, do_sample=False, pad_token_id=tok.eos_token_id)
    dt = round(time.time() - t1, 3)
    gen = tok.decode(out[0][inp["input_ids"].shape[1]:], skip_special_tokens=True)
    print("GEMMA_GEN_OK", "gen_s=", dt, "out_tokens=", out.shape[1]-inp["input_ids"].shape[1], "text=", gen[:160].replace("\n", " "), flush=True)
    print("GEMMA_MEM_PEAK_MB", round(torch.cuda.max_memory_allocated()/1024**2, 1), flush=True)
    del model, inp, out
    torch.cuda.empty_cache()
except Exception as e:
    print("GEMMA_TEST_ERR", type(e).__name__, str(e)[:500], flush=True)

# Test Qwen3.5 config/model class compatibility without full generation yet (download config/tokenizer only)
try:
    from transformers import AutoTokenizer, AutoConfig
    mid = "Qwen/Qwen3.5-0.8B"
    tokq = AutoTokenizer.from_pretrained(mid)
    cfgq = AutoConfig.from_pretrained(mid)
    print("QWEN_TOKENIZER_OK", type(tokq).__name__, "vocab", getattr(cfgq, "vocab_size", None), "model_type", getattr(cfgq, "model_type", None), "arch", getattr(cfgq, "architectures", None), flush=True)
except Exception as e:
    print("QWEN_TEST_ERR", type(e).__name__, str(e)[:500], flush=True)
print("GPU_PROBE_DONE", flush=True)

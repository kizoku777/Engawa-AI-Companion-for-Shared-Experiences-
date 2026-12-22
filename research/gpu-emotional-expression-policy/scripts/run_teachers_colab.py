#!/usr/bin/env python3
"""Colab teacher inference: open-weight 4-bit teachers output structured PSD-expression judgments.

Run on a Colab GPU session (T4/L4/A100). Data uploaded to /content must contain only
unlabelled teacher inputs. Outputs are appended incrementally so interrupted runs resume.
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, "/content")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from teacher_prompt import build_messages, parse_teacher_output  # noqa: E402

MODEL_IDS = {
    "qwen2.5-7b-instruct": "Qwen/Qwen2.5-7B-Instruct",
    "swallow-8b": "tokyotech-llm/Llama-3.1-Swallow-8B-Instruct-v0.3",
    "sarashina-3b": "sbintuitions/sarashina2.2-3b-instruct-v0.1",
    "qwen2.5-3b-instruct": "Qwen/Qwen2.5-3B-Instruct",
    "llm-jp-3.8b-instruct": "llm-jp/llm-jp-3-3.8b-instruct",
    "qwen3-8b": "Qwen/Qwen3-8B",
    "qwen2.5-14b-instruct": "Qwen/Qwen2.5-14B-Instruct",
    "mistral-nemo-12b": "mistralai/Mistral-Nemo-Instruct-2407",
}

def load_existing(path: Path):
    done = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
                done.add((r["model_alias"], r["scenario_id"]))
            except Exception:
                continue
    return done

def log_meta(meta_path: Path, obj: dict):
    with meta_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/content/teacher_inputs_pilot.jsonl")
    ap.add_argument("--output", default="/content/teacher_outputs.jsonl")
    ap.add_argument("--models", default="qwen2.5-7b-instruct,swallow-8b,sarashina-3b")
    ap.add_argument("--batch-size", type=int, default=2)
    ap.add_argument("--max-new-tokens", type=int, default=300)
    ap.add_argument("--max-input-tokens", type=int, default=2176)
    ap.add_argument("--limit", type=int, default=0, help="only first N inputs (0=all), for smoke test")
    ap.add_argument("--prompt-version", default="psd-emotion-teacher-v1")
    ap.add_argument("--meta", default="/content/teacher_run_meta.jsonl")
    args = ap.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    rows = [json.loads(l) for l in Path(args.input).read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.limit > 0:
        rows = rows[: args.limit]
    print(f"loaded {len(rows)} teacher inputs from {args.input}", flush=True)
    out_path = Path(args.output)
    done = load_existing(out_path)
    meta_path = Path(args.meta)
    print(f"existing output keys: {len(done)}", flush=True)
    print("gpu:", torch.cuda.get_device_name(0), "vram_gb:",
          round(torch.cuda.get_device_properties(0).total_memory / 1e9, 2), flush=True)

    for alias in args.models.split(","):
        alias = alias.strip()
        if not alias:
            continue
        if alias not in MODEL_IDS:
            print("unknown model alias", alias, flush=True)
            continue
        model_id = MODEL_IDS[alias]
        pending = [r for r in rows if (alias, r["scenario_id"]) not in done]
        print(f"\n=== model {alias} ({model_id}) pending={len(pending)}/{len(rows)} ===", flush=True)
        if not pending:
            continue
        t_load = time.time()
        tokenizer = AutoTokenizer.from_pretrained(model_id, use_fast=True)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
        tokenizer.padding_side = "left"
        bnb = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True,
        )
        model = AutoModelForCausalLM.from_pretrained(
            model_id,
            quantization_config=bnb,
            device_map="auto",
            torch_dtype=torch.float16,
        )
        model.eval()
        load_s = time.time() - t_load
        peak_mb = torch.cuda.max_memory_allocated() / 1e6
        meta = {
            "model_alias": alias, "model_id": model_id, "quantization": "bnb-nf4-4bit-fp16compute",
            "gpu": torch.cuda.get_device_name(0), "vram_total_gb": round(torch.cuda.get_device_properties(0).total_memory / 1e9, 2),
            "load_seconds": round(load_s, 2), "peak_mb_after_load": round(peak_mb, 1),
            "batch_size": args.batch_size, "max_new_tokens": args.max_new_tokens,
            "prompt_version": args.prompt_version, "started_utc": datetime.now(timezone.utc).isoformat(),
            "transformers": __import__("transformers").__version__, "torch": torch.__version__,
        }
        log_meta(meta_path, meta)
        print(f"loaded in {load_s:.1f}s, peak_mem={peak_mb:.0f}MB", flush=True)

        batch_size = args.batch_size
        pos = 0
        t_start = time.time()
        wrote = 0
        while pos < len(pending):
            batch = pending[pos:pos + batch_size]
            prompts = []
            for r in batch:
                msgs = build_messages(r)
                try:
                    text = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
                except Exception:
                    text = msgs[0]["content"] + "\n\n" + msgs[1]["content"] + "\n\nJSON:"
                prompts.append(text)
            t0 = time.time()
            try:
                enc = tokenizer(prompts, return_tensors="pt", padding=True, truncation=True,
                                max_length=args.max_input_tokens).to(model.device)
                with torch.inference_mode():
                    out = model.generate(
                        **enc,
                        max_new_tokens=args.max_new_tokens,
                        do_sample=False,
                        pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id,
                        eos_token_id=tokenizer.eos_token_id,
                    )
                gen = out[:, enc["input_ids"].shape[1]:]
                texts = tokenizer.batch_decode(gen, skip_special_tokens=True)
                lat = time.time() - t0
                with out_path.open("a", encoding="utf-8") as f:
                    for r, text, gen_ids in zip(batch, texts, gen):
                        parsed = parse_teacher_output(text, prev_preset=r.get("runtime", {}).get("prev_preset", "normal_close"))
                        rec = {
                            "model_alias": alias,
                            "model_id": model_id,
                            "scenario_id": r["scenario_id"],
                            "split": r.get("split", ""),
                            "category": r.get("category", ""),
                            "prompt_version": args.prompt_version,
                            "quantization": "bnb-nf4-4bit",
                            "raw_output": text,
                            "parsed": parsed,
                            "input_tokens": int(enc["input_ids"].shape[1]),
                            "output_tokens": int((gen_ids != (tokenizer.pad_token_id or tokenizer.eos_token_id)).sum().item()),
                            "latency_s": round(lat / max(1, len(batch)), 3),
                            "gpu_peak_mb": round(torch.cuda.max_memory_allocated() / 1e6, 1),
                            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                        }
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                wrote += len(batch)
                pos += len(batch)
                elapsed = time.time() - t_start
                rate = wrote / max(elapsed, 1e-6)
                print(f"[{alias}] {pos}/{len(pending)} batch={len(batch)} lat/item={lat/len(batch):.2f}s "
                      f"avg={rate:.2f} item/s elapsed={elapsed:.0f}s peak={torch.cuda.max_memory_allocated()/1e6:.0f}MB", flush=True)
            except RuntimeError as e:
                msg = str(e)
                print(f"[{alias}] runtime error at pos {pos}: {msg[:300]}", flush=True)
                torch.cuda.empty_cache()
                if "out of memory" in msg.lower() and batch_size > 1:
                    batch_size = max(1, batch_size // 2)
                    print(f"[{alias}] reducing batch_size to {batch_size}", flush=True)
                    continue
                if "out of memory" in msg.lower() and batch_size == 1:
                    # truncate harder and retry once
                    args.max_input_tokens = max(1024, args.max_input_tokens - 512)
                    args.max_new_tokens = max(160, args.max_new_tokens - 32)
                    print(f"[{alias}] OOM at bs=1; lowering max_input_tokens={args.max_input_tokens}, max_new_tokens={args.max_new_tokens}", flush=True)
                    # avoid infinite loop: break after one adjustment by advancing? simpler: raise
                    raise
                raise
        meta_end = dict(meta)
        meta_end.update({"wrote": wrote, "seconds": round(time.time() - t_start, 1),
                         "peak_mb": round(torch.cuda.max_memory_allocated() / 1e6, 1),
                         "ended_utc": datetime.now(timezone.utc).isoformat()})
        log_meta(meta_path, meta_end)
        print(f"=== finished {alias}: wrote {wrote} in {time.time()-t_start:.0f}s ===", flush=True)
        del model, tokenizer
        gc.collect()
        torch.cuda.empty_cache()
    print("ALL DONE", flush=True)

if __name__ == "__main__":
    main()

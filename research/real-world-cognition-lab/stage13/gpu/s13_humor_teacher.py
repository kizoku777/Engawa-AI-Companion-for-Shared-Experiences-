#!/usr/bin/env python3
"""Generic teacher runner for Colab (L4/A100). No paid API. Sequential model loading.

Example:
  python run_teacher.py --prompts /content/s12/data/teacher_prompts_compare.jsonl \
    --out /content/s12/out/compare --models \
    "qwen3_1.7b:Qwen/Qwen3-1.7B:bf16,qwen3_4b:Qwen/Qwen3-4B:bf16" \
    --max-new-tokens 180 --batch-size 8
Resumes by skipping ids already present in out/{model}.jsonl.
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import sys
import time
from pathlib import Path


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def parse_models(spec: str):
    out = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        name, repo, dtype = part.split(":")
        out.append((name, repo, dtype))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompts", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--models", required=True)
    ap.add_argument("--max-new-tokens", type=int, default=180)
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--max-input-tokens", type=int, default=1536)
    ap.add_argument("--attn-implementation", default="eager")
    args = ap.parse_args()

    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    prompts = [json.loads(l) for l in Path(args.prompts).read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.limit:
        prompts = prompts[args.offset: args.offset + args.limit]
    log(f"env python={sys.version.split()[0]} torch={torch.__version__} cuda={torch.cuda.is_available()} prompts={len(prompts)}")
    gpu_name = ""
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        gpu_name = f"{p.name} vram={round(p.total_memory / 1024**3, 1)}GB"
        log("GPU " + gpu_name)
    env_meta = {
        "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "python": sys.version.split()[0], "torch": torch.__version__, "cuda": torch.version.cuda,
        "gpu": gpu_name, "transformers": __import__("transformers").__version__,
        "cuda_available": torch.cuda.is_available(), "platform": platform.platform(),
    }
    (out_dir / "env.json").write_text(json.dumps(env_meta, indent=2), encoding="utf-8")

    for name, repo, dtype in parse_models(args.models):
        out_path = out_dir / f"{name}.jsonl"
        done_ids = set()
        if out_path.exists():
            for line in out_path.read_text(encoding="utf-8").splitlines():
                try:
                    done_ids.add(json.loads(line)["id"])
                except Exception:
                    pass
        todo = [p for p in prompts if p["id"] not in done_ids]
        log(f"MODEL {name} repo={repo} dtype={dtype} todo={len(todo)} done={len(done_ids)}")
        if not todo:
            continue
        t_load = time.time()
        try:
            tok = AutoTokenizer.from_pretrained(repo, trust_remote_code=False)
            _DT = {"bf16": torch.bfloat16, "fp16": torch.float16, "bnb4": torch.bfloat16}
            kwargs = {"torch_dtype": _DT.get(dtype, torch.float32),
                      "low_cpu_mem_usage": True}
            if torch.cuda.is_available():
                kwargs["device_map"] = "auto"
            if args.attn_implementation:
                kwargs["attn_implementation"] = args.attn_implementation
            model = AutoModelForCausalLM.from_pretrained(repo, **kwargs)
            model.eval()
        except Exception as e:
            log(f"LOAD_FAIL {name}: {repr(e)[:400]}")
            (out_dir / f"{name}.meta.json").write_text(json.dumps({
                "model": name, "repo": repo, "dtype": dtype, "status": "load_failed", "error": repr(e)[:500],
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            continue
        load_s = time.time() - t_load
        if tok.pad_token_id is None:
            tok.pad_token = tok.eos_token
        tok.padding_side = "left"
        log(f"loaded {name} in {load_s:.1f}s")

        def render(messages):
            try:
                return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
            except TypeError:
                return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            except Exception:
                # fallback plain template if chat template lacking
                txt = ""
                for m in messages:
                    txt += f"{m['role']}: {m['content']}\n"
                return txt + "assistant:"

        t_all = time.time()
        n_done = 0
        total_new_tokens = 0
        status = "done"
        peak_gb = 0.0
        try:
            for start in range(0, len(todo), args.batch_size):
                batch = todo[start:start + args.batch_size]
                texts = [render(p["messages"]) for p in batch]
                enc = tok(texts, return_tensors="pt", padding=True, truncation=True, max_length=args.max_input_tokens)
                if torch.cuda.is_available():
                    enc = {k: v.to(model.device) for k, v in enc.items()}
                t0 = time.time()
                with torch.no_grad():
                    gen = model.generate(
                        **enc, max_new_tokens=args.max_new_tokens, do_sample=False,
                        temperature=None, top_p=None, pad_token_id=tok.pad_token_id,
                    )
                dt = time.time() - t0
                in_len = enc["input_ids"].shape[1]
                new_tokens_batch = []
                for i, p in enumerate(batch):
                    out_ids = gen[i][in_len:]
                    text = tok.decode(out_ids, skip_special_tokens=True).strip()
                    pad_id = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
                    n_new = int((out_ids != pad_id).sum().item())
                    new_tokens_batch.append(n_new)
                    rec = {
                        "id": p["id"], "category": p.get("category"), "kind": p.get("kind", "main"),
                        "model": name, "repo": repo, "dtype": dtype, "response": text,
                        "new_tokens": n_new, "latency_s": round(dt, 3),
                    }
                    with open(out_path, "a", encoding="utf-8") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                total_new_tokens += sum(new_tokens_batch)
                n_done += len(batch)
                if torch.cuda.is_available():
                    peak_gb = max(peak_gb, torch.cuda.max_memory_allocated() / 1024**3)
                log(f"{name} batch {n_done}/{len(todo)} newtok={sum(new_tokens_batch)} tok/s={sum(new_tokens_batch)/max(1e-6,dt):.1f} dt={dt:.1f}s")
        except Exception as e:
            status = "error:" + repr(e)[:200]
            log(f"GEN_ERROR {name}: {status}")
        total_s = time.time() - t_all
        meta = {
            "model": name, "repo": repo, "dtype": dtype, "status": status, "gpu": gpu_name,
            "load_s": round(load_s, 2), "total_s": round(total_s, 2), "n_done": n_done,
            "len_todo": len(todo), "new_tokens": total_new_tokens,
            "tok_per_s": round(total_new_tokens / max(1e-6, total_s), 2),
            "peak_cuda_gb": round(peak_gb, 3),
        }
        (out_dir / f"{name}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        log(f"MODEL_DONE {name} status={status} total_s={total_s:.1f} tok/s={meta['tok_per_s']} peak_gb={peak_gb:.2f}")
        del model
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    log("ALL_DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Stage A8-GPU Part 3: Gemma 3 270M IT INT8/INT4 quantization benchmark.
Tries bitsandbytes 8bit/4bit on T4; falls back to CPU dynamic int8 if unavailable.
"""
from __future__ import annotations
import copy, json, os, subprocess, sys, time, traceback
from pathlib import Path
import numpy as np
import torch
sys.path.insert(0, "/content")
import a8_data as D

OUT = Path("/content/engawa_a8_out"); (OUT / "models").mkdir(parents=True, exist_ok=True)


def log(msg, **kw): print(json.dumps({"msg": msg, **kw}, ensure_ascii=False), flush=True)


def eval_samples_from_states(states):
    out = []
    for st in states:
        for t in D.TASK_NAMES:
            out.append({"state_id": st["state_id"], "task": t, "task_index": D.TASK_INDEX[t],
                        "input_text": D.task_input(st, t), "label": st["labels"][t], "label_index": D.LABELS_BY_TASK[t].index(st["labels"][t]),
                        "label_space": D.LABELS_BY_TASK[t], "split": st["split"], "genre": st["genre"], "features": st["features"]})
    return out


def prompt_for(s):
    instr = s["input_text"]
    if "【出力】" in instr: instr = instr.rsplit("【出力】", 1)[0]
    return f"{instr}【選択肢】{' / '.join(s['label_space'])}\n【回答】"


def score_subset(model, tok, samples, chunk=2, max_len=280):
    model.eval(); device = next(model.parameters()).device
    prompts = [prompt_for(s) for s in samples]
    seqs = []; meta = []
    for si, (s, pr) in enumerate(zip(samples, prompts)):
        p_ids = tok(pr, add_special_tokens=False, truncation=True, max_length=max_len - 16)["input_ids"]
        for li, lab in enumerate(s["label_space"]):
            l_ids = tok(" " + lab, add_special_tokens=False)["input_ids"] or [tok.eos_token_id]
            seqs.append((p_ids, l_ids, p_ids + l_ids)); meta.append((si, li))
    scores = [[None] * len(s["label_space"]) for s in samples]
    t0 = time.time(); pad_id = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    for c0 in range(0, len(seqs), chunk):
        sub = seqs[c0:c0 + chunk]; ms = meta[c0:c0 + chunk]
        maxlen = max(len(x[2]) for x in sub)
        ids = torch.full((len(sub), maxlen), pad_id, dtype=torch.long); attn = torch.zeros_like(ids)
        for r, (p_ids, l_ids, full) in enumerate(sub):
            ids[r, :len(full)] = torch.tensor(full, dtype=torch.long); attn[r, :len(full)] = 1
        ids = ids.to(device); attn = attn.to(device)
        try:
            with torch.no_grad():
                logits = model(input_ids=ids, attention_mask=attn).logits
                for r, (p_ids, l_ids, full) in enumerate(sub):
                    plen = len(p_ids); llen = len(l_ids); sc = 0.0
                    for j in range(llen):
                        pos = plen - 1 + j
                        if pos < logits.shape[1]:
                            vec = logits[r, pos].float()
                            sc += float((vec[l_ids[j]] - torch.logsumexp(vec, dim=-1)).item())
                    si, li = ms[r]; scores[si][li] = sc / max(1, llen)
                del logits
        except Exception as e:
            raise e
        del ids, attn
        if c0 % 40 == 0 and device.type == "cuda": torch.cuda.empty_cache()
    ok = 0; errors = []
    for si, s in enumerate(samples):
        sc = scores[si]; bi = max(range(len(sc)), key=lambda j: sc[j] if sc[j] is not None else -1e9)
        c = s["label_space"][bi] == s["label"]
        ok += int(c)
        if not c and len(errors) < 6:
            errors.append({"task": s["task"], "split": s["split"], "label": s["label"], "pred": s["label_space"][bi]})
    ms = round((time.time() - t0) * 1000 / max(1, len(samples)), 1)
    def sp(x): return round(sum(1 for s in samples if s["split"] == x and s["label_space"][max(range(len(scores[samples.index(s)])), key=lambda j: scores[samples.index(s)][j] if scores[samples.index(s)][j] is not None else -1e9)] == s["label"]) / max(1, sum(1 for s in samples if s["split"] == x)), 4)
    # simpler split accuracy recompute via loop to avoid O(n^2) bugs
    ok_i = []; ok_o = []
    for si, s in enumerate(samples):
        sc = scores[si]; bi = max(range(len(sc)), key=lambda j: sc[j] if sc[j] is not None else -1e9)
        (ok_i if s["split"] == "iid" else ok_o).append(s["label_space"][bi] == s["label"])
    return {"n": len(samples), "accuracy": round(ok / max(1, len(samples)), 4),
            "iid_accuracy": round(sum(ok_i) / max(1, len(ok_i)), 4), "ood_accuracy": round(sum(ok_o) / max(1, len(ok_o)), 4),
            "latency_ms_per_sample": ms, "errors": errors}


def main():
    import random
    random.seed(20261223); np.random.seed(20261223); torch.manual_seed(20261223)
    res = {"schema": "engawa-a8-quant-v1", "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"}
    mid = "unsloth/gemma-3-270m-it"
    from transformers import AutoTokenizer, AutoModelForCausalLM
    tok = AutoTokenizer.from_pretrained(mid)
    if tok.pad_token is None: tok.pad_token = tok.eos_token
    eval_s = eval_samples_from_states(D.gen_states(3, 88002, "iid") + D.gen_states(3, 88003, "ood"))  # 120 samples
    log("QUANT_START", n=len(eval_s), gpu=res["gpu"])
    # bnb availability (try install once if missing)
    bnb_ok = False
    try:
        import bitsandbytes as bnb
        bnb_ok = True
        res["bitsandbytes_version"] = getattr(bnb, "__version__", "installed")
    except Exception as e:
        res["bitsandbytes_initial_error"] = f"{type(e).__name__}:{str(e)[:120]}"
        try:
            r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "bitsandbytes"], capture_output=True, text=True, timeout=90)
            res["pip_rc"] = r.returncode; res["pip_tail"] = (r.stdout + r.stderr)[-250:]
            import bitsandbytes as bnb
            bnb_ok = True; res["bitsandbytes_version"] = getattr(bnb, "__version__", "installed")
        except Exception as e2:
            res["bitsandbytes_install_error"] = f"{type(e2).__name__}:{str(e2)[:200]}"
    if bnb_ok and torch.cuda.is_available():
        from transformers import BitsAndBytesConfig
        for tag, cfg in [
            ("int8_bnb", BitsAndBytesConfig(load_in_8bit=True)),
            ("int4_nf4_bnb", BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16, bnb_4bit_use_double_quant=True)),
        ]:
            try:
                t0 = time.time(); torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats()
                model = AutoModelForCausalLM.from_pretrained(mid, quantization_config=cfg, device_map="auto")
                load_s = round(time.time() - t0, 2)
                sc = score_subset(model, tok, eval_s, chunk=2)
                mem = round(torch.cuda.memory_allocated() / 1024**2, 1); peak = round(torch.cuda.max_memory_allocated() / 1024**2, 1)
                res[tag] = {"accuracy": sc["accuracy"], "iid_accuracy": sc["iid_accuracy"], "ood_accuracy": sc["ood_accuracy"],
                            "latency_ms_per_sample": sc["latency_ms_per_sample"], "load_s": load_s,
                            "vram_alloc_MB": mem, "vram_peak_MB": peak, "n": sc["n"], "errors": sc["errors"]}
                log("QUANT_OK", tag=tag, iid=sc["iid_accuracy"], ood=sc["ood_accuracy"], peak_MB=peak, ms=sc["latency_ms_per_sample"])
                del model; torch.cuda.empty_cache()
            except Exception as e:
                res[tag] = {"error": f"{type(e).__name__}:{str(e)[:400]}", "traceback": traceback.format_exc()[-500:]}
                log("QUANT_ERR", tag=tag, error=res[tag]["error"])
    # fp16 reference on same 120 sample subset (for fair delta)
    try:
        model = AutoModelForCausalLM.from_pretrained(mid, dtype=torch.float16, device_map="auto")
        sc = score_subset(model, tok, eval_s, chunk=2)
        res["fp16_reference"] = {"accuracy": sc["accuracy"], "iid_accuracy": sc["iid_accuracy"], "ood_accuracy": sc["ood_accuracy"],
                                 "latency_ms_per_sample": sc["latency_ms_per_sample"], "vram_peak_MB": round(torch.cuda.max_memory_allocated() / 1024**2, 1), "n": sc["n"]}
        log("FP16_REF", iid=sc["iid_accuracy"], ood=sc["ood_accuracy"], ms=sc["latency_ms_per_sample"])
        del model; torch.cuda.empty_cache()
    except Exception as e:
        res["fp16_reference"] = {"error": str(e)[:300]}
    # CPU dynamic int8 fallback only when bitsandbytes int8 was unavailable
    if "int8_bnb" not in res or "error" in res.get("int8_bnb", {}):
        try:
            t0 = time.time()
            cpu_model = AutoModelForCausalLM.from_pretrained(mid, dtype=torch.float32, device_map="cpu")
            cpu_model.eval()
            qmodel = torch.ao.quantization.quantize_dynamic(cpu_model, {torch.nn.Linear}, dtype=torch.qint8)
            path = OUT / "models" / "gemma_it_dynamic_int8_cpu.pt"
            torch.save(qmodel.state_dict(), path)
            size_b = path.stat().st_size
            sub = eval_s[:10]
            sc = score_subset(qmodel, tok, sub, chunk=1)
            res["cpu_dynamic_int8"] = {"n": len(sub), "accuracy": sc["accuracy"], "iid_accuracy": sc["iid_accuracy"], "ood_accuracy": sc["ood_accuracy"],
                                       "state_dict_disk_MB": round(size_b / 1024**2, 1), "latency_ms_per_sample_cpu_host": sc["latency_ms_per_sample"],
                                       "note": "torch.ao quantization dynamic int8 Linear weight-only on Colab CPU host; embeddings/activations fp32; not Android device."}
            log("CPU_INT8_DONE", acc=sc["accuracy"], disk_MB=res["cpu_dynamic_int8"]["state_dict_disk_MB"], ms=sc["latency_ms_per_sample"])
            try: path.unlink()
            except Exception: pass
            del qmodel, cpu_model
        except Exception as e:
            res["cpu_dynamic_int8"] = {"error": f"{type(e).__name__}:{str(e)[:300]}"}
            log("CPU_INT8_ERR", error=res["cpu_dynamic_int8"]["error"])
    else:
        res["cpu_dynamic_int8"] = {"not_run": "bitsandbytes int8 succeeded; CPU dynamic int8 skipped to save GPU session time"}
    (OUT / "part3_quant_metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log("PART3_DONE")


if __name__ == "__main__":
    main()

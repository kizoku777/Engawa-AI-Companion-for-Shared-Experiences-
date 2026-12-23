#!/usr/bin/env python3
"""Stage A8-GPU Part 1c: Qwen3.5-0.8B comparison (zero-shot constrained scoring + free gen)."""
from __future__ import annotations
import json, sys, time, traceback
from pathlib import Path
import numpy as np
import torch
sys.path.insert(0, "/content")
import a8_data as D
import transformers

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
    if "【出力】" in instr:
        instr = instr.rsplit("【出力】", 1)[0]
    return f"{instr}【選択肢】{' / '.join(s['label_space'])}\n【回答】"


def load_qwen(mid):
    errors = []
    for cls_name in ["AutoModelForCausalLM", "AutoModelForImageTextToText", "Qwen3_5ForConditionalGeneration"]:
        try:
            cls = getattr(transformers, cls_name, None)
            if cls is None: continue
            model = cls.from_pretrained(mid, dtype=torch.float16, device_map="auto")
            return model, None
        except Exception as e:
            errors.append(f"{cls_name}:{type(e).__name__}:{str(e)[:160]}")
    return None, " | ".join(errors)


def score_labels(model, tok, samples, max_len=340):
    model.eval(); device = next(model.parameters()).device
    prompts = [prompt_for(s) for s in samples]
    seqs = []; meta = []
    for si, (s, pr) in enumerate(zip(samples, prompts)):
        p_ids = tok(pr, add_special_tokens=False, truncation=True, max_length=max_len - 16)["input_ids"]
        for li, lab in enumerate(s["label_space"]):
            l_ids = tok(" " + lab, add_special_tokens=False)["input_ids"] or [tok.eos_token_id]
            seqs.append((p_ids, l_ids, p_ids + l_ids)); meta.append((si, li))
    scores = [[None] * len(s["label_space"]) for s in samples]
    pad_id = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    t0 = time.time(); chunk = 4
    for c0 in range(0, len(seqs), chunk):
        sub = seqs[c0:c0 + chunk]; ms = meta[c0:c0 + chunk]
        maxlen = max(len(x[2]) for x in sub)
        ids = torch.full((len(sub), maxlen), pad_id, dtype=torch.long); attn = torch.zeros_like(ids)
        for r, (p_ids, l_ids, full) in enumerate(sub):
            ids[r, :len(full)] = torch.tensor(full, dtype=torch.long); attn[r, :len(full)] = 1
        ids = ids.to(device); attn = attn.to(device)
        with torch.no_grad():
            out = model(input_ids=ids, attention_mask=attn)
            logits = out.logits
            for r, (p_ids, l_ids, full) in enumerate(sub):
                plen = len(p_ids); llen = len(l_ids); sc = 0.0
                for j in range(llen):
                    pos = plen - 1 + j
                    if pos < logits.shape[1]:
                        vec = logits[r, pos].float()
                        sc += float((vec[l_ids[j]] - torch.logsumexp(vec, dim=-1)).item())
                si, li = ms[r]; scores[si][li] = sc / max(1, llen)
            del out, logits
        del ids, attn
        if c0 % 64 == 0 and device == "cuda": torch.cuda.empty_cache()
    preds = []
    for si, s in enumerate(samples):
        sc = scores[si]; bi = max(range(len(sc)), key=lambda j: sc[j] if sc[j] is not None else -1e9)
        preds.append({"sample_id": f"{s['state_id']}|{s['task']}", "state_id": s["state_id"], "task": s["task"], "split": s["split"],
                      "genre": s["genre"], "label": s["label"], "pred": s["label_space"][bi], "correct": s["label_space"][bi] == s["label"]})
    return preds, round((time.time() - t0) * 1000, 1)


def summarize(preds):
    per = {}
    for p in preds:
        t = per.setdefault(p["task"], {"n": 0, "c": 0, "iid_n": 0, "iid_c": 0, "ood_n": 0, "ood_c": 0})
        t["n"] += 1; t["c"] += int(p["correct"])
        if p["split"] == "iid": t["iid_n"] += 1; t["iid_c"] += int(p["correct"])
        else: t["ood_n"] += 1; t["ood_c"] += int(p["correct"])
    out = {t: {"n": v["n"], "accuracy": round(v["c"] / max(1, v["n"]), 4), "iid_accuracy": round(v["iid_c"] / max(1, v["iid_n"]), 4), "ood_accuracy": round(v["ood_c"] / max(1, v["ood_n"]), 4)} for t, v in sorted(per.items())}
    return {"n": len(preds), "accuracy": round(sum(1 for p in preds if p["correct"]) / max(1, len(preds)), 4),
            "iid_accuracy": round(sum(1 for p in preds if p["split"] == "iid" and p["correct"]) / max(1, sum(1 for p in preds if p["split"] == "iid")), 4),
            "ood_accuracy": round(sum(1 for p in preds if p["split"] == "ood" and p["correct"]) / max(1, sum(1 for p in preds if p["split"] == "ood")), 4),
            "macro_task_accuracy": round(float(np.mean([v["accuracy"] for v in out.values()])), 4),
            "macro_ood_task_accuracy": round(float(np.mean([v["ood_accuracy"] for v in out.values()])), 4),
            "per_task": out, "errors": [{"sample_id": p["sample_id"], "task": p["task"], "split": p["split"], "label": p["label"], "pred": p["pred"]} for p in preds if not p["correct"]][:10]}


def free_generation(model, tok, samples, batch_size=4, max_new_tokens=5):
    model.eval(); device = next(model.parameters()).device
    tok.padding_side = "left"
    if tok.pad_token is None: tok.pad_token = tok.eos_token
    outs = []; lat = []
    for i in range(0, len(samples), batch_size):
        bs = samples[i:i + batch_size]
        prompts = [prompt_for(s) for s in bs]
        inputs = tok(prompts, return_tensors="pt", padding=True, truncation=True, max_length=300).to(device)
        t0 = time.time()
        with torch.no_grad():
            gen = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=tok.pad_token_id)
        lat.append((time.time() - t0) * 1000 / len(bs))
        new_ids = gen[:, inputs["input_ids"].shape[1]:]
        for s, ids in zip(bs, new_ids):
            txt = tok.decode(ids, skip_special_tokens=True).strip()
            first = txt.splitlines()[0].strip() if txt else ""
            pred = next((lab for lab in s["label_space"] if first.lower().startswith(lab.lower())), None)
            outs.append({"task": s["task"], "split": s["split"], "label": s["label"], "raw_output": txt[:120], "pred": pred, "correct": pred == s["label"], "valid_token_format": pred is not None})
    tok.padding_side = "right"
    return {"n": len(outs), "valid_token_format_rate": round(sum(1 for o in outs if o["valid_token_format"]) / max(1, len(outs)), 4),
            "accuracy_free_gen": round(sum(1 for o in outs if o["correct"]) / max(1, len(outs)), 4),
            "latency_ms_per_sample_mean": round(float(np.mean(lat)), 1) if lat else None, "examples": outs[:40]}


def main():
    import random
    random.seed(20261223); np.random.seed(20261223); torch.manual_seed(20261223)
    device = "cuda" if torch.cuda.is_available() else "cpu"; log("QWEN_START", device=device)
    res = {"schema": "engawa-a8-part1c-qwen-v1", "gpu": torch.cuda.get_device_name(0) if device == "cuda" else "cpu"}
    mid = "Qwen/Qwen3.5-0.8B"
    try:
        tok = transformers.AutoTokenizer.from_pretrained(mid)
        if tok.pad_token is None: tok.pad_token = tok.eos_token
        model, err = load_qwen(mid)
        if model is None:
            res["error"] = err; log("QWEN_LOAD_FAIL", error=err)
        else:
            res.update({"model_id": mid, "load_class": type(model).__name__, "load_error": err})
            npar = sum(p.numel() for p in model.parameters())
            res["params_M"] = round(npar / 1e6, 2); res["size_fp16_MB"] = round(npar * 2 / 1024**2, 1)
            res["vram_alloc_MB"] = round(torch.cuda.memory_allocated() / 1024**2, 1) if device == "cuda" else None
            ev = eval_samples_from_states(D.gen_states(5, 88002, "iid") + D.gen_states(5, 88003, "ood"))
            t0 = time.time()
            preds, wall = score_labels(model, tok, ev)
            zs = summarize(preds); zs["wall_ms"] = wall; zs["ms_per_sample"] = round(wall / max(1, len(ev)), 1)
            res["zero_shot_scoring"] = zs
            log("QWEN_SCORE", iid=zs["iid_accuracy"], ood=zs["ood_accuracy"], ms=zs["ms_per_sample"])
            fg = free_generation(model, tok, eval_samples_from_states(D.gen_states(1, 88002, "iid") + D.gen_states(1, 88003, "ood")), batch_size=4, max_new_tokens=5)
            res["free_gen"] = fg
            log("QWEN_FREEGEN", valid=fg["valid_token_format_rate"], acc=fg["accuracy_free_gen"])
            del model
            torch.cuda.empty_cache()
    except Exception as e:
        res["error"] = f"{type(e).__name__}:{str(e)[:500]}"
        res["traceback"] = traceback.format_exc()[-800:]
        log("QWEN_ERROR", error=res["error"])
    res["peak_gpu_allocated_mb"] = round(torch.cuda.max_memory_allocated() / 1024**2, 1) if device == "cuda" else None
    (OUT / "part1c_metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log("PART1C_DONE")


if __name__ == "__main__":
    main()

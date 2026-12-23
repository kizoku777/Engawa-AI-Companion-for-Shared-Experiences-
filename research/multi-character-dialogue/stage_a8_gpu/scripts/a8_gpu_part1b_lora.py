#!/usr/bin/env python3
"""Stage A8-GPU Part 1b: Gemma 3 270M IT LoRA (2k/10k) + short full-FT comparison.
Time-capped training on owned T4; saves adapters, curve, metrics, failures.
"""
from __future__ import annotations
import json, os, sys, time, copy, math
from pathlib import Path
import numpy as np
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import LoraConfig, get_peft_model

sys.path.insert(0, "/content")
import a8_data as D

OUT = Path("/content/engawa_a8_out"); (OUT / "models").mkdir(parents=True, exist_ok=True)


def log(msg, **kw):
    print(json.dumps({"msg": msg, **kw}, ensure_ascii=False), flush=True)


def set_seed(s=20261223):
    import random
    random.seed(s); np.random.seed(s); torch.manual_seed(s)


def eval_samples_from_states(states):
    out = []
    for st in states:
        for t in D.TASK_NAMES:
            out.append({"state_id": st["state_id"], "task": t, "task_index": D.TASK_INDEX[t],
                        "input_text": D.task_input(st, t), "label": st["labels"][t], "label_index": D.LABELS_BY_TASK[t].index(st["labels"][t]),
                        "label_space": D.LABELS_BY_TASK[t], "split": st["split"], "genre": st["genre"], "features": st["features"]})
    return out


def prompt_for(sample):
    instr = sample["input_text"]
    if "【出力】" in instr:
        instr = instr.rsplit("【出力】", 1)[0]
    return f"{instr}【選択肢】{' / '.join(sample['label_space'])}\n【回答】"


def make_example(tok, s, max_len=300):
    prompt = prompt_for(s)
    p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
    a_ids = tok(" " + s["label"], add_special_tokens=False)["input_ids"] + [tok.eos_token_id]
    if len(p_ids) + len(a_ids) > max_len:
        p_ids = p_ids[:max(32, max_len - len(a_ids))]
    ids = p_ids + a_ids
    labels = [-100] * len(p_ids) + a_ids
    return ids, labels


def collate(batch, pad_id):
    maxlen = max(len(x[0]) for x in batch)
    ids = torch.full((len(batch), maxlen), pad_id, dtype=torch.long)
    lab = torch.full((len(batch), maxlen), -100, dtype=torch.long)
    attn = torch.zeros((len(batch), maxlen), dtype=torch.long)
    for i, (x, y) in enumerate(batch):
        ids[i, :len(x)] = torch.tensor(x); lab[i, :len(y)] = torch.tensor(y); attn[i, :len(x)] = 1
    return ids, lab, attn


def train_time_capped(model, tok, samples, device, budget_s=60, batch_size=8, lr=2e-4, tag=""):
    model.train(); opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=lr, weight_decay=0.01)
    rng = np.random.default_rng(12345)
    order = rng.permutation(len(samples)); ptr = 0
    t0 = time.time(); step = 0; examples = 0; curve = []; losses = []
    while time.time() - t0 < budget_s:
        batch_idx = []
        while len(batch_idx) < batch_size:
            if ptr >= len(order): order = rng.permutation(len(samples)); ptr = 0
            batch_idx.append(int(order[ptr])); ptr += 1
        batch = [make_example(tok, samples[i]) for i in batch_idx]
        ids, lab, attn = collate(batch, tok.pad_token_id or tok.eos_token_id)
        ids = ids.to(device); lab = lab.to(device); attn = attn.to(device)
        opt.zero_grad()
        out = model(input_ids=ids, attention_mask=attn, labels=lab)
        loss = out.loss; loss.backward()
        torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.0)
        opt.step(); step += 1; examples += len(batch); losses.append(float(loss.item()))
        if step % 10 == 0 or step == 1:
            curve.append({"step": step, "examples_seen": examples, "elapsed_s": round(time.time() - t0, 2), "loss": round(float(np.mean(losses[-10:])), 4)})
    model.eval()
    return {"tag": tag, "steps": step, "examples_seen": examples, "epochs_equiv": round(examples / max(1, len(samples)), 3),
            "wall_s": round(time.time() - t0, 2), "final_loss_avg10": round(float(np.mean(losses[-10:])) if losses else None, 4),
            "curve": curve, "time_budget_s": budget_s, "batch_size": batch_size, "lr": lr}


def score_labels(model, tok, samples, batch_size=16, max_len=340):
    model.eval(); device = next(model.parameters()).device
    prompts = [prompt_for(s) for s in samples]
    t0 = time.time()
    seqs = []; meta = []
    for si, (s, pr) in enumerate(zip(samples, prompts)):
        p_ids = tok(pr, add_special_tokens=False, truncation=True, max_length=max_len - 16)["input_ids"]
        for li, lab in enumerate(s["label_space"]):
            l_ids = tok(" " + lab, add_special_tokens=False)["input_ids"] or [tok.eos_token_id]
            seqs.append((p_ids, l_ids, p_ids + l_ids)); meta.append((si, li))
    scores = [[None] * len(s["label_space"]) for s in samples]
    pad_id = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    chunk = 4
    for c0 in range(0, len(seqs), chunk):
        sub = seqs[c0:c0 + chunk]; ms = meta[c0:c0 + chunk]
        maxlen = max(len(x[2]) for x in sub)
        ids = torch.full((len(sub), maxlen), pad_id, dtype=torch.long)
        attn = torch.zeros_like(ids)
        for r, (p_ids, l_ids, full) in enumerate(sub):
            ids[r, :len(full)] = torch.tensor(full, dtype=torch.long); attn[r, :len(full)] = 1
        ids = ids.to(device); attn = attn.to(device)
        with torch.no_grad():
            logits = model(input_ids=ids, attention_mask=attn).logits
            for r, (p_ids, l_ids, full) in enumerate(sub):
                plen = len(p_ids); llen = len(l_ids); sc = 0.0
                for j in range(llen):
                    pos = plen - 1 + j
                    if pos < logits.shape[1]:
                        vec = logits[r, pos].float()
                        sc += float((vec[l_ids[j]] - torch.logsumexp(vec, dim=-1)).item())
                si, li = ms[r]
                scores[si][li] = sc / max(1, llen)
            del logits
        del ids, attn
        if c0 % 64 == 0 and device == "cuda":
            torch.cuda.empty_cache()
    preds = []
    for si, s in enumerate(samples):
        sc = scores[si]; bi = max(range(len(sc)), key=lambda j: sc[j] if sc[j] is not None else -1e9)
        sorted_sc = sorted([x for x in sc if x is not None], reverse=True)
        margin = (sorted_sc[0] - sorted_sc[1]) if len(sorted_sc) > 1 else 0.0
        preds.append({"sample_id": f"{s['state_id']}|{s['task']}", "state_id": s["state_id"], "task": s["task"], "split": s["split"],
                      "genre": s["genre"], "label": s["label"], "pred": s["label_space"][bi], "correct": s["label_space"][bi] == s["label"],
                      "margin": round(margin, 4)})
    return preds, round((time.time() - t0) * 1000, 1)


def label_id_at(s, li, j, tok, seq, plen, llen):
    return seq[plen + j]


def summarize_preds(preds):
    per_task = {}
    for p in preds:
        t = per_task.setdefault(p["task"], {"n": 0, "correct": 0, "iid_n": 0, "iid_c": 0, "ood_n": 0, "ood_c": 0})
        t["n"] += 1; t["correct"] += int(p["correct"])
        if p["split"] == "iid": t["iid_n"] += 1; t["iid_c"] += int(p["correct"])
        else: t["ood_n"] += 1; t["ood_c"] += int(p["correct"])
    out = {t: {"n": v["n"], "accuracy": round(v["correct"] / max(1, v["n"]), 4), "iid_accuracy": round(v["iid_c"] / max(1, v["iid_n"]), 4), "ood_accuracy": round(v["ood_c"] / max(1, v["ood_n"]), 4)} for t, v in sorted(per_task.items())}
    def split_acc(sp): return round(sum(1 for p in preds if p["split"] == sp and p["correct"]) / max(1, sum(1 for p in preds if p["split"] == sp)), 4)
    return {"n": len(preds), "accuracy": round(sum(1 for p in preds if p["correct"]) / max(1, len(preds)), 4),
            "iid_accuracy": split_acc("iid"), "ood_accuracy": split_acc("ood"),
            "macro_task_accuracy": round(float(np.mean([v["accuracy"] for v in out.values()])), 4),
            "macro_ood_task_accuracy": round(float(np.mean([v["ood_accuracy"] for v in out.values()])), 4),
            "per_task": out,
            "errors": [{"sample_id": p["sample_id"], "task": p["task"], "split": p["split"], "genre": p["genre"], "label": p["label"], "pred": p["pred"]} for p in preds if not p["correct"]][:12]}


def free_generate(model, tok, samples, batch_size=8, max_new_tokens=5):
    model.eval(); device = next(model.parameters()).device
    tok.padding_side = "left"
    if tok.pad_token is None: tok.pad_token = tok.eos_token
    outs = []; lat = []
    for i in range(0, len(samples), batch_size):
        bs = samples[i:i + batch_size]
        prompts = [prompt_for(s) for s in bs]
        inputs = tok(prompts, return_tensors="pt", padding=True, truncation=True, max_length=400).to(device)
        t0 = time.time()
        with torch.no_grad():
            gen = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=tok.pad_token_id)
        lat.append((time.time() - t0) * 1000 / len(bs))
        new_ids = gen[:, inputs["input_ids"].shape[1]:]
        for s, ids in zip(bs, new_ids):
            txt = tok.decode(ids, skip_special_tokens=True).strip()
            first = txt.splitlines()[0].strip() if txt else ""
            pred = next((lab for lab in s["label_space"] if first.lower().startswith(lab.lower())), None)
            outs.append({"sample_id": f"{s['state_id']}|{s['task']}", "task": s["task"], "split": s["split"], "label": s["label"],
                         "raw_output": txt[:100], "valid_token_format": pred is not None, "pred": pred, "correct": pred == s["label"]})
    tok.padding_side = "right"
    return {"n": len(outs), "valid_token_format_rate": round(sum(1 for o in outs if o["valid_token_format"]) / max(1, len(outs)), 4),
            "accuracy_free_gen": round(sum(1 for o in outs if o["correct"]) / max(1, len(outs)), 4),
            "latency_ms_per_sample_mean": round(float(np.mean(lat)), 1) if lat else None, "examples": outs[:40]}


def main():
    set_seed(); device = "cuda" if torch.cuda.is_available() else "cpu"
    log("START_P1B", device=device, gpu=torch.cuda.get_device_name(0) if device == "cuda" else None)
    t_all = time.time()
    eval_samples = eval_samples_from_states(D.gen_states(10, 88002, "iid") + D.gen_states(10, 88003, "ood"))
    gen_samples = eval_samples_from_states(D.gen_states(2, 88002, "iid") + D.gen_states(2, 88003, "ood"))
    # Training pools
    tr2k = eval_samples_from_states(D.gen_states(100, 88001, "train"))
    tr10k = eval_samples_from_states(D.gen_states(500, 88001, "train"))
    mid = "unsloth/gemma-3-270m-it"
    tok = AutoTokenizer.from_pretrained(mid)
    if tok.pad_token is None: tok.pad_token = tok.eos_token
    results = {"schema": "engawa-a8-part1b-v1", "gpu": torch.cuda.get_device_name(0) if device == "cuda" else "cpu",
               "model": mid, "failures": []}
    # --- LoRA helpers ---
    def load_base():
        return AutoModelForCausalLM.from_pretrained(mid, dtype=torch.float16, device_map="auto")
    # inspect module names for lora targets
    m0 = load_base()
    names = [n for n, _ in m0.named_modules()]
    targets = [t for t in ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"] if any(n.endswith(t) for n in names)]
    results["lora_target_modules"] = targets
    del m0; torch.cuda.empty_cache()
    for tag, ds, budget in [("lora_2k", tr2k, 55), ("lora_10k", tr10k, 70)]:
        set_seed();
        model = load_base()
        lcfg = LoraConfig(r=8, lora_alpha=16, lora_dropout=0.05, target_modules=targets, task_type="CAUSAL_LM")
        model = get_peft_model(model, lcfg)
        trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
        total = sum(p.numel() for p in model.parameters())
        t0 = time.time()
        train_meta = train_time_capped(model, tok, ds, device, budget_s=budget, batch_size=8, lr=3e-4, tag=tag)
        # evaluate constrained scoring on 400 samples (if time; else subset)
        preds, wall = score_labels(model, tok, eval_samples, batch_size=16)
        zs = summarize_preds(preds); zs["wall_ms"] = wall; zs["ms_per_sample"] = round(wall / max(1, len(eval_samples)), 1)
        fg = free_generate(model, tok, gen_samples, batch_size=8, max_new_tokens=5)
        save_dir = OUT / "models" / f"gemma_it_{tag}"
        model.save_pretrained(save_dir)
        adapter_bytes = sum(p.stat().st_size for p in save_dir.rglob("*") if p.is_file())
        results[tag] = {"train": train_meta, "trainable_params": trainable, "total_params": total,
                        "trainable_pct": round(100 * trainable / total, 3), "adapter_bytes": adapter_bytes,
                        "eval_scoring": zs, "free_gen": fg}
        results["failures"].extend([{"model": f"gemma_it_{tag}", "eval": "scoring", **e} for e in zs["errors"][:8]])
        log("LORA_DONE", tag=tag, steps=train_meta["steps"], examples=train_meta["examples_seen"], wall_s=train_meta["wall_s"],
            iid=zs["iid_accuracy"], ood=zs["ood_accuracy"], free_valid=fg["valid_token_format_rate"], adapter_bytes=adapter_bytes)
        del model; torch.cuda.empty_cache()
    # --- short full fine-tune comparison (time-capped) ---
    set_seed();
    model = load_base()
    total = sum(p.numel() for p in model.parameters())
    train_full = train_time_capped(model, tok, tr2k, device, budget_s=35, batch_size=4, lr=5e-5, tag="full_ft_2k")
    preds, wall = score_labels(model, tok, eval_samples[:200], batch_size=16)  # 10-state subset for time
    zs = summarize_preds(preds); zs["wall_ms"] = wall; zs["ms_per_sample"] = round(wall / max(1, len(preds)), 1)
    results["full_ft_2k"] = {"train": train_full, "total_params": total, "eval_scoring_subset200": zs,
                             "note": "short full-FT comparison only (time-capped); no full checkpoint saved due size"}
    results["failures"].extend([{"model": "gemma_it_full_ft_2k", **e} for e in zs["errors"][:6]])
    log("FULLFT_DONE", steps=train_full["steps"], examples=train_full["examples_seen"], wall_s=train_full["wall_s"], iid=zs["iid_accuracy"], ood=zs["ood_accuracy"])
    del model; torch.cuda.empty_cache()
    results["total_wall_s"] = round(time.time() - t_all, 2)
    results["peak_gpu_allocated_mb"] = round(torch.cuda.max_memory_allocated() / 1024**2, 1) if device == "cuda" else None
    (OUT / "part1b_metrics.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log("PART1B_DONE", total_wall_s=results["total_wall_s"], peak_mb=results["peak_gpu_allocated_mb"])


if __name__ == "__main__":
    main()

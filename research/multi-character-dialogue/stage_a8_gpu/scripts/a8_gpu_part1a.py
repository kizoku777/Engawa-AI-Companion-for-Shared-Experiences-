#!/usr/bin/env python3
"""Stage A8-GPU Part 1a: Gemma 3 270M Base/IT zero-shot/few-shot scoring,
hidden-state linear probes, MLP baseline, free-generation format check, failures.
Runs on owned T4; writes /content/engawa_a8_out/part1a_*.json + models.
"""
from __future__ import annotations
import json, math, os, sys, time, traceback
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
from transformers import AutoTokenizer, AutoModelForCausalLM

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
                        "label_space": D.LABELS_BY_TASK[t], "split": st["split"], "genre": st["genre"], "features": st["features"], "state": st})
    return out


def prompt_for(sample, style="it", fewshot_examples=None):
    instr = sample["input_text"]
    # replace trailing output line with explicit choices and answer cue
    if "【出力】" in instr:
        instr = instr.rsplit("【出力】", 1)[0]
    choices = " / ".join(sample["label_space"])
    body = f"{instr}【選択肢】{choices}\n【回答】"
    if fewshot_examples:
        exs = []
        for ex in fewshot_examples:
            e_instr = ex["input_text"].rsplit("【出力】", 1)[0] if "【出力】" in ex["input_text"] else ex["input_text"]
            exs.append(f"【例】{e_instr}【選択肢】{' / '.join(ex['label_space'])}\n【回答】{ex['label']}")
        body = "\n\n".join(exs) + "\n\n【今回】" + body
    if style == "it_chat":
        # scoring uses raw prompt with answer cue; IT follows it directly without chat wrapper in likelihood mode
        return body
    return body


def make_candidate_sequences(tok, samples, style, fewshots_map=None, include_label=True):
    prompts = [prompt_for(s, style, fewshots_map.get(s["task"]) if fewshots_map else None) for s in samples]
    return prompts


def score_labels(model, tok, samples, style="it", fewshots_map=None, batch_size=16, max_len=360):
    """Mean log-prob scoring over allowed control labels (constrained choice).
    Memory-safe: forward in tiny sequence chunks and compute target-position
    logsumexp only (never materialize full float32 vocab log-softmax)."""
    model.eval(); device = next(model.parameters()).device
    prompts = make_candidate_sequences(tok, samples, style, fewshots_map)
    all_seqs = []; all_meta = []
    for si, (s, pr) in enumerate(zip(samples, prompts)):
        p_ids = tok(pr, add_special_tokens=False, truncation=True, max_length=max_len - 16)["input_ids"]
        for li, lab in enumerate(s["label_space"]):
            l_ids = tok(" " + lab, add_special_tokens=False)["input_ids"]
            if not l_ids:
                l_ids = [tok.eos_token_id]
            all_seqs.append((p_ids, l_ids, p_ids + l_ids)); all_meta.append((si, li))
    scores = [[None] * len(s["label_space"]) for s in samples]
    t0 = time.time(); pad_id = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    chunk = 4
    for c0 in range(0, len(all_seqs), chunk):
        sub = all_seqs[c0:c0 + chunk]; metas = all_meta[c0:c0 + chunk]
        maxlen = max(len(x[2]) for x in sub)
        ids = torch.full((len(sub), maxlen), pad_id, dtype=torch.long)
        attn = torch.zeros_like(ids)
        for r, (p_ids, l_ids, full) in enumerate(sub):
            ids[r, :len(full)] = torch.tensor(full, dtype=torch.long); attn[r, :len(full)] = 1
        ids = ids.to(device); attn = attn.to(device)
        with torch.no_grad():
            logits = model(input_ids=ids, attention_mask=attn).logits  # fp16 [chunk, len, vocab]
            for r, (p_ids, l_ids, full) in enumerate(sub):
                plen = len(p_ids); llen = len(l_ids); sc = 0.0
                for j in range(llen):
                    pos = plen - 1 + j
                    if pos < logits.shape[1]:
                        vec = logits[r, pos].float()
                        sc += float((vec[l_ids[j]] - torch.logsumexp(vec, dim=-1)).item())
                si, li = metas[r]
                scores[si][li] = sc / max(1, llen)
            del logits
        del ids, attn
        if c0 % 64 == 0 and device == "cuda":
            torch.cuda.empty_cache()
    preds = []
    for si, s in enumerate(samples):
        sc = scores[si]
        best_i = max(range(len(sc)), key=lambda j: sc[j] if sc[j] is not None else -1e9)
        sorted_sc = sorted([x for x in sc if x is not None], reverse=True)
        margin = (sorted_sc[0] - sorted_sc[1]) if len(sorted_sc) > 1 else 0.0
        preds.append({"sample_id": f"{s['state_id']}|{s['task']}", "state_id": s["state_id"], "task": s["task"],
                      "split": s["split"], "genre": s["genre"], "label": s["label"], "pred": s["label_space"][best_i],
                      "correct": s["label_space"][best_i] == s["label"], "margin": round(margin, 4),
                      "scores": {s["label_space"][j]: (round(sc[j], 4) if sc[j] is not None else None) for j in range(len(sc))}})
    wall_ms = round((time.time() - t0) * 1000, 1)
    return preds, wall_ms


def summarize_preds(preds):
    by_task = {}; errors = []
    for p in preds:
        t = by_task.setdefault(p["task"], {"n": 0, "correct": 0, "by_split": {}})
        t["n"] += 1; t["correct"] += 1 if p["correct"] else 0
        bs = t["by_split"].setdefault(p["split"], {"n": 0, "correct": 0})
        bs["n"] += 1; bs["correct"] += 1 if p["correct"] else 0
        if not p["correct"] and len(errors) < 12:
            errors.append({k: p[k] for k in ["sample_id", "task", "split", "genre", "label", "pred", "margin"]})
    per_task = {}
    for t, v in sorted(by_task.items()):
        per_task[t] = {"n": v["n"], "accuracy": round(v["correct"] / max(1, v["n"]), 4),
                       "iid_accuracy": round(v["by_split"].get("iid", {}).get("correct", 0) / max(1, v["by_split"].get("iid", {}).get("n", 0)), 4) if v["by_split"].get("iid", {}).get("n") else None,
                       "ood_accuracy": round(v["by_split"].get("ood", {}).get("correct", 0) / max(1, v["by_split"].get("ood", {}).get("n", 0)), 4) if v["by_split"].get("ood", {}).get("n") else None}
    def split_acc(split):
        sub = [p for p in preds if p["split"] == split]
        return round(sum(1 for p in sub if p["correct"]) / max(1, len(sub)), 4) if sub else None
    return {"n": len(preds), "accuracy": round(sum(1 for p in preds if p["correct"]) / max(1, len(preds)), 4),
            "iid_accuracy": split_acc("iid"), "ood_accuracy": split_acc("ood"),
            "macro_task_accuracy": round(float(np.mean([v["accuracy"] for v in per_task.values()])), 4) if per_task else None,
            "macro_ood_task_accuracy": round(float(np.mean([v["ood_accuracy"] for v in per_task.values() if v["ood_accuracy"] is not None])), 4) if per_task else None,
            "per_task": per_task, "errors": errors}


def free_generation(model, tok, samples, batch_size=8, max_new_tokens=6):
    model.eval(); device = next(model.parameters()).device
    tok.padding_side = "left"
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    outs = []; lat = []
    for i in range(0, len(samples), batch_size):
        bs = samples[i:i + batch_size]
        prompts = [prompt_for(s, "it") for s in bs]
        inputs = tok(prompts, return_tensors="pt", padding=True, truncation=True, max_length=400).to(device)
        t0 = time.time()
        with torch.no_grad():
            gen = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=tok.pad_token_id)
        dt = round((time.time() - t0) * 1000, 1)
        lat.append(dt / len(bs))
        new_ids = gen[:, inputs["input_ids"].shape[1]:]
        for s, ids in zip(bs, new_ids):
            txt = tok.decode(ids, skip_special_tokens=True).strip()
            first = txt.splitlines()[0].strip() if txt else ""
            ok = any(first.lower().startswith(lab.lower()) for lab in s["label_space"])
            pred_lab = next((lab for lab in s["label_space"] if first.lower().startswith(lab.lower())), None)
            outs.append({"sample_id": f"{s['state_id']}|{s['task']}", "task": s["task"], "split": s["split"], "label": s["label"],
                         "raw_output": txt[:120], "valid_token_format": ok, "pred": pred_lab, "correct": pred_lab == s["label"]})
    tok.padding_side = "right"
    valid = sum(1 for o in outs if o["valid_token_format"]) / max(1, len(outs))
    correct = sum(1 for o in outs if o["correct"]) / max(1, len(outs))
    return {"n": len(outs), "valid_token_format_rate": round(valid, 4), "accuracy_free_gen": round(correct, 4),
            "latency_ms_per_sample_mean": round(float(np.mean(lat)), 1) if lat else None, "examples": outs[:60]}


def extract_hidden(model, tok, samples, batch_size=8, max_len=256):
    model.eval(); device = next(model.parameters()).device
    backbone = getattr(model, "model", model)
    feats = []; t0 = time.time()
    for i in range(0, len(samples), batch_size):
        bs = samples[i:i + batch_size]
        prompts = [prompt_for(s, "it") for s in bs]
        enc = tok(prompts, return_tensors="pt", padding=True, truncation=True, max_length=max_len).to(device)
        with torch.no_grad():
            out = backbone(**enc, output_hidden_states=True)
        h = out.hidden_states[-1]  # [B,L,H]
        mask = enc["attention_mask"].unsqueeze(-1).float()
        pooled = (h * mask).sum(1) / mask.sum(1).clamp(min=1)
        feats.append(pooled.float().cpu().numpy())
    return np.concatenate(feats, axis=0), round((time.time() - t0) * 1000, 1)


def train_linear_probe(tr_x, tr_y, tr_task, ev_x, ev_task, n_tasks=20):
    # train one multinomial logistic head per task
    out = []  # predictions on eval samples (each eval sample has a task)
    heads = {}
    for ti, task in enumerate(D.TASK_NAMES):
        idx = np.where(tr_task == ti)[0]; eidx = np.where(ev_task == ti)[0]
        if len(idx) == 0 or len(eidx) == 0:
            continue
        X = torch.tensor(tr_x[idx], dtype=torch.float32); y = torch.tensor(tr_y[idx], dtype=torch.long)
        model = nn.Linear(tr_x.shape[1], len(D.LABELS_BY_TASK[task]))
        opt = torch.optim.AdamW(model.parameters(), lr=0.05, weight_decay=0.01)
        for ep in range(120):
            opt.zero_grad(); loss = nn.functional.cross_entropy(model(X), y); loss.backward(); opt.step()
        with torch.no_grad():
            pred = model(torch.tensor(ev_x[eidx], dtype=torch.float32)).argmax(1).numpy()
        heads[task] = (model.weight.detach().clone().numpy(), model.bias.detach().clone().numpy())
        out.append((eidx, pred))
    return heads, out


class MultiHeadMLP(nn.Module):
    def __init__(self, in_dim, hidden=64):
        super().__init__()
        self.trunk = nn.Sequential(nn.Linear(in_dim, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU())
        self.heads = nn.ModuleList([nn.Linear(hidden, len(D.LABELS_BY_TASK[t])) for t in D.TASK_NAMES])
    def forward(self, x):
        z = self.trunk(x); return [h(z) for h in self.heads]


def train_mlp_baseline(train_states, eval_states, device, epochs=30):
    Xtr = torch.tensor(np.array([s["features"] for s in train_states], dtype=np.float32), dtype=torch.float32)
    Ytr = [torch.tensor([D.LABELS_BY_TASK[t].index(s["labels"][t]) for s in train_states], dtype=torch.long) for t in D.TASK_NAMES]
    Xev = torch.tensor(np.array([s["features"] for s in eval_states], dtype=np.float32), dtype=torch.float32)
    m = MultiHeadMLP(Xtr.shape[1]).to(device); opt = torch.optim.AdamW(m.parameters(), lr=2e-3, weight_decay=1e-4)
    Xtr = Xtr.to(device); Ytr = [y.to(device) for y in Ytr]
    hist = []
    for ep in range(epochs):
        m.train(); opt.zero_grad(); outs = m(Xtr); loss = sum(nn.functional.cross_entropy(outs[i], Ytr[i]) for i in range(20)) / 20
        loss.backward(); opt.step()
        if ep % 5 == 4 or ep == epochs - 1:
            with torch.no_grad():
                evouts = m(Xev.to(device))
                evloss = sum(float(nn.functional.cross_entropy(evouts[i], torch.tensor([D.LABELS_BY_TASK[t].index(s["labels"][t]) for s in eval_states], dtype=torch.long, device=device))) for i, t in enumerate(D.TASK_NAMES)) / 20
            hist.append({"epoch": ep + 1, "train_loss": round(float(loss.item()), 4), "eval_loss": round(evloss, 4)})
    m.eval(); preds = {}
    with torch.no_grad():
        outs = [o.detach().cpu() for o in m(Xev.to(device))]
    for ti, t in enumerate(D.TASK_NAMES):
        pr = outs[ti].argmax(1).numpy(); preds[t] = pr
    per_task = {}; all_ok = []; all_err = []
    for t in D.TASK_NAMES:
        labs = D.LABELS_BY_TASK[t]; pr = preds[t]; truths = [D.LABELS_BY_TASK[t].index(s["labels"][t]) for s in eval_states]
        n_iid = sum(1 for s in eval_states if s["split"] == "iid"); n_ood = len(eval_states) - n_iid
        iid_idx = [i for i, s in enumerate(eval_states) if s["split"] == "iid"]; ood_idx = [i for i, s in enumerate(eval_states) if s["split"] == "ood"]
        acc = float(np.mean([pr[i] == truths[i] for i in range(len(truths))]))
        iacc = float(np.mean([pr[i] == truths[i] for i in iid_idx])) if iid_idx else None
        oacc = float(np.mean([pr[i] == truths[i] for i in ood_idx])) if ood_idx else None
        per_task[t] = {"n": len(truths), "accuracy": round(acc, 4), "iid_accuracy": round(iacc, 4) if iacc is not None else None, "ood_accuracy": round(oacc, 4) if oacc is not None else None}
        for i, s in enumerate(eval_states):
            ok = bool(pr[i] == truths[i]); all_ok.append(ok)
            if not ok and len(all_err) < 20:
                all_err.append({"sample_id": f"{s['state_id']}|{t}", "task": t, "split": s["split"], "genre": s["genre"], "label": s["labels"][t], "pred": labs[pr[i]]})
    # latency batch1 on CPU and GPU
    import copy
    xb = Xev[:1].to(device)
    m.eval(); times = []
    with torch.no_grad():
        for _ in range(10): m(xb)
        for _ in range(100):
            if device == "cuda": torch.cuda.synchronize()
            t0 = time.perf_counter(); m(xb)
            if device == "cuda": torch.cuda.synchronize()
            times.append((time.perf_counter() - t0) * 1000)
    m_cpu = copy.deepcopy(m).cpu(); xbc = Xev[:1].cpu(); ctimes = []
    with torch.no_grad():
        for _ in range(5): m_cpu(xbc)
        for _ in range(100):
            t0 = time.perf_counter(); m_cpu(xbc); ctimes.append((time.perf_counter() - t0) * 1000)
    params = sum(p.numel() for p in m.parameters())
    return {"params": params, "size_fp32_kb": round(params * 4 / 1024, 2), "train_states": len(train_states), "epochs": epochs,
            "history": hist, "per_task": per_task,
            "mean_task_accuracy": round(float(np.mean([v["accuracy"] for v in per_task.values()])), 4),
            "iid_mean_task_accuracy": round(float(np.mean([v["iid_accuracy"] for v in per_task.values()])), 4),
            "ood_mean_task_accuracy": round(float(np.mean([v["ood_accuracy"] for v in per_task.values()])), 4),
            "gpu_batch1_p50_ms": round(float(np.percentile(times, 50)), 3), "gpu_batch1_p95_ms": round(float(np.percentile(times, 95)), 3),
            "cpu_host_batch1_p50_ms": round(float(np.percentile(ctimes, 50)), 3),
            "errors": all_err}, m


def main():
    set_seed(); device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cuda": torch.cuda.empty_cache()
    log("START", device=device, gpu=torch.cuda.get_device_name(0) if device == "cuda" else None, torch=torch.__version__)
    t_all = time.time()
    # Data subsets (all deterministic)
    eval_states_iid = D.gen_states(10, 88002, "iid")
    eval_states_ood = D.gen_states(10, 88003, "ood")
    eval_states = eval_states_iid + eval_states_ood
    eval_samples = eval_samples_from_states(eval_states)
    probe_train_states = D.gen_states(50, 88001, "train")
    probe_train_samples = eval_samples_from_states(probe_train_states)
    # fewshot examples (2 per task from train states, distinct from probe/eval)
    fs_states = D.gen_states(2, 88999, "train")
    fs_samples = eval_samples_from_states(fs_states)
    fewshots = {t: [s for s in fs_samples if s["task"] == t][:2] for t in D.TASK_NAMES}
    log("DATA_READY", eval_samples=len(eval_samples), probe_train=len(probe_train_samples))
    results = {"schema": "engawa-a8-part1a-v1", "gpu": torch.cuda.get_device_name(0) if device == "cuda" else "cpu",
               "vram_gb": round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 2) if device == "cuda" else None,
               "torch": torch.__version__, "transformers": __import__("transformers").__version__,
               "eval": {"iid_states": 10, "ood_states": 10, "samples_total": len(eval_samples), "tasks": 20,
                        "note": "constrained-choice scoring over allowed control tokens; free generation separately measures format validity"},
               "failures": []}
    # MLP baseline first (fast)
    all_train_states = D.gen_states(5000, 88001, "train")
    mlp_res, mlp_model = train_mlp_baseline(all_train_states, eval_states, device, epochs=30)
    results["mlp_baseline"] = mlp_res
    torch.save({"state_dict": mlp_model.state_dict(), "features_dim": 24, "tasks": D.TASK_NAMES}, OUT / "models" / "mlp_h64_a8.pt")
    results["failures"].extend([{"model": "mlp_h64_a8", **e} for e in mlp_res["errors"][:10]])
    log("MLP_DONE", iid=mlp_res["iid_mean_task_accuracy"], ood=mlp_res["ood_mean_task_accuracy"], params=mlp_res["params"])
    # Gemma models
    for tag, mid in [("it", "unsloth/gemma-3-270m-it"), ("base", "unsloth/gemma-3-270m")]:
        log("LOAD_GEMMA", tag=tag, mid=mid)
        t0 = time.time()
        tok = AutoTokenizer.from_pretrained(mid)
        if tok.pad_token is None:
            tok.pad_token = tok.eos_token
        model = AutoModelForCausalLM.from_pretrained(mid, dtype=torch.float16, device_map="auto")
        model.eval()
        load_s = round(time.time() - t0, 2)
        nparams = sum(p.numel() for p in model.parameters())
        base_info = {"model_id": mid, "tag": tag, "load_s": load_s, "params_M": round(nparams / 1e6, 2),
                     "size_fp16_MB": round(nparams * 2 / 1024**2, 1), "vram_alloc_MB": round(torch.cuda.memory_allocated() / 1024**2, 1) if device == "cuda" else None}
        # zero-shot scoring
        preds, wall = score_labels(model, tok, eval_samples, style="it" if tag == "it" else "base", batch_size=16)
        zs = summarize_preds(preds); zs["wall_ms"] = wall; zs["ms_per_sample"] = round(wall / max(1, len(eval_samples)), 1)
        results[f"gemma_{tag}_zero_shot"] = {**base_info, **zs}
        results["failures"].extend([{"model": f"gemma_{tag}_zero_shot", **e} for e in zs["errors"][:8]])
        log("GEMMA_ZERO", tag=tag, iid=zs["iid_accuracy"], ood=zs["ood_accuracy"], ms=zs["ms_per_sample"])
        if tag == "it":
            # free generation check on 2 iid +2 ood states =80 samples
            gen_samples = eval_samples_from_states(D.gen_states(2, 88002, "iid") + D.gen_states(2, 88003, "ood"))
            fg = free_generation(model, tok, gen_samples, batch_size=4, max_new_tokens=5)
            results["gemma_it_free_gen"] = fg
            log("GEMMA_FREEGEN", valid=fg["valid_token_format_rate"], acc=fg["accuracy_free_gen"], ms=fg["latency_ms_per_sample_mean"])
            # fewshot scoring on 5 iid + 5 ood states =200 samples
            fs_eval = eval_samples_from_states(D.gen_states(5, 88002, "iid") + D.gen_states(5, 88003, "ood"))
            fspreds, fswall = score_labels(model, tok, fs_eval, style="it", fewshots_map=fewshots, batch_size=8, max_len=520)
            fss = summarize_preds(fspreds); fss["wall_ms"] = fswall; fss["ms_per_sample"] = round(fswall / max(1, len(fs_eval)), 1)
            results["gemma_it_few_shot_2shot"] = {**base_info, **fss, "note": "2 examples/task, n=200 subset"}
            log("GEMMA_FEWSHOT", iid=fss["iid_accuracy"], ood=fss["ood_accuracy"], ms=fss["ms_per_sample"])
        # hidden-state linear probe
        hid_tr, hms_tr = extract_hidden(model, tok, probe_train_samples, batch_size=16, max_len=256)
        hid_ev, hms_ev = extract_hidden(model, tok, eval_samples, batch_size=16, max_len=256)
        tr_y = np.array([s["label_index"] for s in probe_train_samples]); tr_task = np.array([s["task_index"] for s in probe_train_samples])
        ev_y = np.array([s["label_index"] for s in eval_samples]); ev_task = np.array([s["task_index"] for s in eval_samples])
        heads, pred_out = train_linear_probe(hid_tr, tr_y, tr_task, hid_ev, ev_task)
        pred_map = {}
        for eidx, pred in pred_out:
            for idx_i, pv in zip(eidx, pred): pred_map[int(idx_i)] = int(pv)
        per_task = {}; ok = []
        for i, s in enumerate(eval_samples):
            p = pred_map.get(i, -1); correct = p == s["label_index"]; ok.append(correct)
            t = per_task.setdefault(s["task"], {"n": 0, "correct": 0, "iid_n": 0, "iid_correct": 0, "ood_n": 0, "ood_correct": 0})
            t["n"] += 1; t["correct"] += int(correct)
            if s["split"] == "iid": t["iid_n"] += 1; t["iid_correct"] += int(correct)
            else: t["ood_n"] += 1; t["ood_correct"] += int(correct)
        per_task_out = {t: {"n": v["n"], "accuracy": round(v["correct"] / max(1, v["n"]), 4),
                            "iid_accuracy": round(v["iid_correct"] / max(1, v["iid_n"]), 4), "ood_accuracy": round(v["ood_correct"] / max(1, v["ood_n"]), 4)}
                        for t, v in sorted(per_task.items())}
        probe_res = {"model_id": mid, "tag": tag, "hidden_size": int(hid_tr.shape[1]),
                     "probe_params": int(sum(h[0].size + h[1].size for h in heads.values())),
                     "extract_ms_train": hms_tr, "extract_ms_eval": hms_ev,
                     "accuracy": round(float(np.mean(ok)), 4),
                     "iid_accuracy": round(float(np.mean([ok[i] for i, s in enumerate(eval_samples) if s["split"] == "iid"])), 4),
                     "ood_accuracy": round(float(np.mean([ok[i] for i, s in enumerate(eval_samples) if s["split"] == "ood"])), 4),
                     "macro_task_accuracy": round(float(np.mean([v["accuracy"] for v in per_task_out.values()])), 4),
                     "macro_ood_task_accuracy": round(float(np.mean([v["ood_accuracy"] for v in per_task_out.values()])), 4),
                     "per_task": per_task_out,
                     "errors": [{"sample_id": f"{s['state_id']}|{s['task']}", "task": s["task"], "split": s["split"], "genre": s["genre"],
                                 "label": s["label"], "pred": s["label_space"][pred_map.get(i, 0)] if 0 <= pred_map.get(i, -1) < len(s["label_space"]) else "?"}
                                for i, s in enumerate(eval_samples) if not ok[i]][:12]}
        results[f"gemma_{tag}_linear_probe"] = probe_res
        results["failures"].extend([{"model": f"gemma_{tag}_linear_probe", **e} for e in probe_res["errors"][:8]])
        log("GEMMA_PROBE", tag=tag, iid=probe_res["iid_accuracy"], ood=probe_res["ood_accuracy"], hidden=probe_res["hidden_size"])
        # save probe weights compactly
        np.savez_compressed(OUT / "models" / f"gemma_{tag}_probe_weights.npz", **{f"{t}_{k}": v for t, (w, b) in heads.items() for k, v in [("w", w), ("b", b)]})
        del model, tok
        if device == "cuda": torch.cuda.empty_cache()
    results["total_wall_s"] = round(time.time() - t_all, 2)
    results["peak_gpu_allocated_mb"] = round(torch.cuda.max_memory_allocated() / 1024**2, 1) if device == "cuda" else None
    (OUT / "part1a_metrics.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log("PART1A_DONE", total_wall_s=results["total_wall_s"], peak_mb=results["peak_gpu_allocated_mb"])


if __name__ == "__main__":
    main()

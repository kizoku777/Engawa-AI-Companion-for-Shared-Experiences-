#!/usr/bin/env python3
"""Stage A8-GPU Part 2: Japanese tiny encoder multi-task, screen grounding,
banter reward cross-encoder on hard negatives, and CPU INT8 dynamic quantization.
Runs on owned T4 session (writes /content/engawa_a8_out/part2_*.json).
"""
from __future__ import annotations
import copy, json, math, os, random, sys, time, traceback
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
from transformers import AutoTokenizer, AutoModel

sys.path.insert(0, "/content")
import a8_data as D

OUT = Path("/content/engawa_a8_out"); (OUT / "models").mkdir(parents=True, exist_ok=True)


def log(msg, **kw): print(json.dumps({"msg": msg, **kw}, ensure_ascii=False), flush=True)


def set_seed(s=20261223):
    random.seed(s); np.random.seed(s); torch.manual_seed(s)


def eval_samples_from_states(states):
    out = []
    for st in states:
        for t in D.TASK_NAMES:
            out.append({"state_id": st["state_id"], "task": t, "task_index": D.TASK_INDEX[t],
                        "input_text": D.task_input(st, t), "label": st["labels"][t],
                        "label_index": D.LABELS_BY_TASK[t].index(st["labels"][t]), "label_space": D.LABELS_BY_TASK[t],
                        "split": st["split"], "genre": st["genre"], "features": st["features"]})
    return out


class EncoderMultiTask(nn.Module):
    def __init__(self, backbone, hidden, n_tasks=20):
        super().__init__()
        self.backbone = backbone
        self.drop = nn.Dropout(0.1)
        self.heads = nn.ModuleList([nn.Linear(hidden, len(D.LABELS_BY_TASK[t])) for t in D.TASK_NAMES])
    def encode(self, ids, attn):
        out = self.backbone(input_ids=ids, attention_mask=attn)
        h = out.last_hidden_state
        mask = attn.unsqueeze(-1).float()
        return self.drop((h * mask).sum(1) / mask.sum(1).clamp(min=1))
    def forward(self, ids, attn, task_idx):
        z = self.encode(ids, attn)
        return [self.heads[i](z) for i in range(len(self.heads))], z


class CrossEncoderReward(nn.Module):
    def __init__(self, backbone, hidden):
        super().__init__(); self.backbone = backbone; self.head = nn.Linear(hidden, 1); self.drop = nn.Dropout(0.1)
    def forward(self, ids, attn):
        o = self.backbone(input_ids=ids, attention_mask=attn)
        h = o.last_hidden_state; mask = attn.unsqueeze(-1).float()
        z = self.drop((h * mask).sum(1) / mask.sum(1).clamp(min=1))
        return self.head(z).squeeze(-1)


def eval_encoder(model, tok, samples, device, batch_size=32, max_len=160):
    model.eval(); preds = []; t0 = time.time()
    with torch.no_grad():
        for i in range(0, len(samples), batch_size):
            bs = samples[i:i + batch_size]
            enc = tok([s["input_text"] for s in bs], padding=True, truncation=True, max_length=max_len, return_tensors="pt").to(device)
            task_idx = torch.tensor([s["task_index"] for s in bs], dtype=torch.long)
            outs, _ = model(enc["input_ids"], enc["attention_mask"], task_idx.to(device))
            for j, s in enumerate(bs):
                logits = outs[s["task_index"]][j]
                probs = torch.softmax(logits.float(), dim=-1)
                p = int(logits.argmax().item())
                preds.append({"sample_id": f"{s['state_id']}|{s['task']}", "state_id": s["state_id"], "task": s["task"], "split": s["split"],
                              "genre": s["genre"], "label": s["label"], "pred": s["label_space"][p], "correct": s["label_space"][p] == s["label"],
                              "confidence": round(float(probs.max().item()), 4)})
    wall = round((time.time() - t0) * 1000, 1)
    per = {}
    for p in preds:
        t = per.setdefault(p["task"], {"n": 0, "c": 0, "iid_n": 0, "iid_c": 0, "ood_n": 0, "ood_c": 0})
        t["n"] += 1; t["c"] += int(p["correct"])
        if p["split"] == "iid": t["iid_n"] += 1; t["iid_c"] += int(p["correct"])
        else: t["ood_n"] += 1; t["ood_c"] += int(p["correct"])
    per_out = {t: {"n": v["n"], "accuracy": round(v["c"] / max(1, v["n"]), 4), "iid_accuracy": round(v["iid_c"] / max(1, v["iid_n"]), 4), "ood_accuracy": round(v["ood_c"] / max(1, v["ood_n"]), 4)} for t, v in sorted(per.items())}
    def sp(s): return round(sum(1 for p in preds if p["split"] == s and p["correct"]) / max(1, sum(1 for p in preds if p["split"] == s)), 4)
    return {"n": len(samples), "wall_ms": wall, "ms_per_sample": round(wall / max(1, len(samples)), 1),
            "accuracy": round(sum(1 for p in preds if p["correct"]) / max(1, len(preds)), 4),
            "iid_accuracy": sp("iid"), "ood_accuracy": sp("ood"),
            "macro_task_accuracy": round(float(np.mean([v["accuracy"] for v in per_out.values()])), 4),
            "macro_ood_task_accuracy": round(float(np.mean([v["ood_accuracy"] for v in per_out.values()])), 4),
            "per_task": per_out, "errors": [p for p in preds if not p["correct"]][:20]}, preds


def heuristic_banter_score(pair, cand):
    # simple surface baseline (no learning)
    txt = pair["context"] + " " + cand
    score = 0.0
    if any(k in cand for k in ["AI", "承知", "以下", "具体的には", "たしかにそう", "説明", "因数分解", "江戸", "天気", "宇宙", "エベレスト"]):
        score -= 2.0
    if len(cand) <= 28: score += 0.3
    if cand.count("。") >= 3: score -= 0.5
    if any(k in cand for k in ["！", "？", "笑", "まさか", "だね", "じゃん", "よ。"]): score += 0.4
    return score


def main():
    set_seed(); device = "cuda" if torch.cuda.is_available() else "cpu"
    log("PART2_START", device=device, gpu=torch.cuda.get_device_name(0) if device == "cuda" else None)
    t_all = time.time()
    res = {"schema": "engawa-a8-part2-v1", "gpu": torch.cuda.get_device_name(0) if device == "cuda" else "cpu"}
    # ---------------- Encoder multi-task ----------------
    mid = "ku-nlp/deberta-v2-tiny-japanese"
    tok = AutoTokenizer.from_pretrained(mid)
    backbone = AutoModel.from_pretrained(mid)
    hidden = backbone.config.hidden_size
    model = EncoderMultiTask(backbone, hidden).to(device)
    n_backbone = sum(p.numel() for p in backbone.parameters()); n_total = sum(p.numel() for p in model.parameters())
    log("ENCODER_LOADED", hidden=hidden, params_M=round(n_total / 1e6, 2))
    train_states = D.gen_states(2500, 88001, "train")
    train_samples = eval_samples_from_states(train_states)  # 50k task samples
    eval_samples = eval_samples_from_states(D.gen_states(25, 88002, "iid") + D.gen_states(25, 88003, "ood"))
    opt = torch.optim.AdamW(model.parameters(), lr=3e-4, weight_decay=0.01)
    rng = np.random.default_rng(4242); order = rng.permutation(len(train_samples)); ptr = 0
    batch_size = 32; t0 = time.time(); budget = 95; step = 0; seen = 0; losses = []; curve = []
    model.train()
    while time.time() - t0 < budget:
        idx = []
        while len(idx) < batch_size:
            if ptr >= len(order): order = rng.permutation(len(train_samples)); ptr = 0
            idx.append(int(order[ptr])); ptr += 1
        bs = [train_samples[i] for i in idx]
        enc = tok([s["input_text"] for s in bs], padding=True, truncation=True, max_length=160, return_tensors="pt").to(device)
        labels = torch.tensor([s["label_index"] for s in bs], dtype=torch.long, device=device)
        task_idx = torch.tensor([s["task_index"] for s in bs], dtype=torch.long, device=device)
        opt.zero_grad()
        outs, _ = model(enc["input_ids"], enc["attention_mask"], task_idx)
        loss = 0.0
        for ti in torch.unique(task_idx).tolist():
            m = task_idx == ti
            loss = loss + nn.functional.cross_entropy(outs[ti][m], labels[m])
        loss = loss / max(1, len(torch.unique(task_idx)))
        loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step()
        step += 1; seen += len(bs); losses.append(float(loss.item()))
        if step % 25 == 0:
            curve.append({"step": step, "samples_seen": seen, "elapsed_s": round(time.time() - t0, 2), "loss": round(float(np.mean(losses[-25:])), 4)})
    em, preds = eval_encoder(model, tok, eval_samples, device)
    em.update({"model_id": mid, "params_M": round(n_total / 1e6, 2), "backbone_params_M": round(n_backbone / 1e6, 2),
               "hidden_size": hidden, "size_fp32_MB": round(n_total * 4 / 1024**2, 1), "size_fp16_MB": round(n_total * 2 / 1024**2, 1),
               "train": {"steps": step, "samples_seen": seen, "wall_s": round(time.time() - t0, 2), "time_budget_s": budget,
                         "curve": curve, "final_loss_avg25": round(float(np.mean(losses[-25:])), 4), "train_pool_samples": len(train_samples),
                         "epochs_equiv": round(seen / max(1, len(train_samples)), 3)}})
    # latency batch1 GPU + CPU host
    sample = eval_samples[0]; enc1 = tok([sample["input_text"]], padding=True, truncation=True, max_length=160, return_tensors="pt").to(device)
    model.eval(); ts = []
    with torch.no_grad():
        for _ in range(5): model(enc1["input_ids"], enc1["attention_mask"], torch.tensor([sample["task_index"]], device=device))
        for _ in range(50):
            if device == "cuda": torch.cuda.synchronize()
            tt = time.perf_counter(); model(enc1["input_ids"], enc1["attention_mask"], torch.tensor([sample["task_index"]], device=device))
            if device == "cuda": torch.cuda.synchronize()
            ts.append((time.perf_counter() - tt) * 1000)
    m_cpu = copy.deepcopy(model).cpu().eval(); enc1c = {k: v.cpu() for k, v in enc1.items()}; ct = []
    with torch.no_grad():
        for _ in range(3): m_cpu(enc1c["input_ids"], enc1c["attention_mask"], torch.tensor([sample["task_index"]]))
        for _ in range(15):
            tt = time.perf_counter(); m_cpu(enc1c["input_ids"], enc1c["attention_mask"], torch.tensor([sample["task_index"]]))
            ct.append((time.perf_counter() - tt) * 1000)
    em["gpu_batch1_p50_ms"] = round(float(np.percentile(ts, 50)), 3); em["gpu_batch1_p95_ms"] = round(float(np.percentile(ts, 95)), 3)
    em["cpu_host_batch1_p50_ms"] = round(float(np.percentile(ct, 50)), 3)
    res["encoder"] = em
    del m_cpu
    torch.save({"state_dict": model.state_dict(), "backbone_id": mid, "hidden": hidden, "tasks": D.TASK_NAMES}, OUT / "models" / "deberta_tiny_multitask.pt")
    log("ENCODER_DONE", iid=em["iid_accuracy"], ood=em["ood_accuracy"], macro_ood=em["macro_ood_task_accuracy"], steps=step, seen=seen, wall_s=em["train"]["wall_s"])

    # ---------------- Screen grounding hard analysis ----------------
    # T08 task subset on eval: matched vs decoy false-hit rate; keyword baseline
    e08 = [s for s in eval_samples if s["task"] == "T08_utterance_grounded"]
    p08 = [p for p in preds if p["task"] == "T08_utterance_grounded"]
    def metric_screen(ps):
        pos = [p for p in ps if p["label"] == "YES"]; neg = [p for p in ps if p["label"] == "NO"]
        return {"n": len(ps), "accuracy": round(sum(1 for p in ps if p["correct"]) / max(1, len(ps)), 4),
                "matched_accuracy": round(sum(1 for p in pos if p["pred"] == "YES") / max(1, len(pos)), 4) if pos else None,
                "decoy_false_hit_rate": round(sum(1 for p in neg if p["pred"] == "YES") / max(1, len(neg)), 4) if neg else None,
                "matched_n": len(pos), "decoy_n": len(neg)}
    # keyword baseline using screen_fit_proxy from features index 10
    kw_preds = []
    for s, p in zip(e08, p08):
        pred = "YES" if s["features"][10] >= 0.5 else "NO"
        kw_preds.append({**p, "pred": pred, "correct": pred == p["label"]})
    sg = {"t08_encoder": metric_screen(p08), "t08_keyword_baseline": metric_screen(kw_preds),
          "prior_reference": "Given directive: old screen grounding evaluation had 36.1% false hits on decoy screens; A8 task T08 is synthetic OCR/HUD/candidate grounding; benchmark incomparable, report both.",
          "examples_errors": em["errors"]}
    res["screen_grounding"] = sg
    log("SCREEN_DONE", enc=metric_screen(p08), kw=metric_screen(kw_preds))

    # ---------------- Banter reward cross-encoder ----------------
    rtok = AutoTokenizer.from_pretrained(mid); rback = AutoModel.from_pretrained(mid)
    rmodel = CrossEncoderReward(rback, rback.config.hidden_size).to(device)
    rparams = sum(p.numel() for p in rmodel.parameters())
    train_pairs = D.gen_preference_pairs(6000, 88101, "train")
    ev_iid = D.gen_preference_pairs(500, 88102, "test_iid")
    ev_ood = D.gen_preference_pairs(500, 88103, "ood_hard")
    ropt = torch.optim.AdamW(rmodel.parameters(), lr=3e-4, weight_decay=0.01)
    rng = np.random.default_rng(777); order = rng.permutation(len(train_pairs)); ptr = 0
    t0 = time.time(); budget = 70; step = 0; seen = 0; losses = []; rcurve = []; pbatch = 8
    def pair_texts(pair):
        good_c = pair["good"]; bad_c = pair["bad"]
        return [pair["context"] + " 候補:" + good_c, pair["context"] + " 候補:" + bad_c]
    rmodel.train()
    while time.time() - t0 < budget:
        idx = []
        while len(idx) < pbatch:
            if ptr >= len(order): order = rng.permutation(len(train_pairs)); ptr = 0
            idx.append(int(order[ptr])); ptr += 1
        seqs = []; 
        for i in idx: seqs.extend(pair_texts(train_pairs[i]))
        enc = rtok(seqs, padding=True, truncation=True, max_length=192, return_tensors="pt").to(device)
        scores = rmodel(enc["input_ids"], enc["attention_mask"])
        sg_s = scores[0::2]; sb_s = scores[1::2]
        # margin ranking loss: good should exceed bad by margin 0.2
        loss = nn.functional.relu(0.2 - (sg_s - sb_s)).mean()
        ropt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(rmodel.parameters(), 1.0); ropt.step()
        step += 1; seen += len(idx); losses.append(float(loss.item()))
        if step % 10 == 0:
            rcurve.append({"step": step, "pairs_seen": seen, "elapsed_s": round(time.time() - t0, 2), "loss": round(float(np.mean(losses[-10:])), 4)})
    def eval_reward(pairs):
        rmodel.eval(); good_scores = []; bad_scores = []; correct = 0; per_type = {}; lat = []
        with torch.no_grad():
            for i in range(0, len(pairs), 16):
                bs = pairs[i:i + 16]; seqs = []
                for p in bs: seqs.extend(pair_texts(p))
                enc = rtok(seqs, padding=True, truncation=True, max_length=192, return_tensors="pt").to(device)
                t1 = time.time(); s = rmodel(enc["input_ids"], enc["attention_mask"]).cpu().numpy(); lat.append((time.time() - t1) * 1000 / max(1, len(bs)))
                for j, p in enumerate(bs):
                    gs = float(s[2 * j]); bs_ = float(s[2 * j + 1])
                    ok = gs > bs_; correct += int(ok)
                    per_type.setdefault(p["negative_type"], []).append(ok)
        return {"n": len(pairs), "accuracy": round(correct / max(1, len(pairs)), 4),
                "per_negative_type_accuracy": {k: round(sum(v) / len(v), 4) for k, v in sorted(per_type.items())},
                "ms_per_pair_ms": round(float(np.mean(lat)), 3)}
    reward = {"params": rparams, "size_fp32_MB": round(rparams * 4 / 1024**2, 1),
              "train": {"steps": step, "pairs_seen": seen, "wall_s": round(time.time() - t0, 2), "time_budget_s": budget,
                        "curve": rcurve, "final_loss_avg10": round(float(np.mean(losses[-10:])), 4)},
              "eval_iid": eval_reward(ev_iid), "eval_hard_ood": eval_reward(ev_ood)}
    # heuristic baseline on same evals
    def eval_heur(pairs):
        ok = 0; per = {}
        for p in pairs:
            gs = heuristic_banter_score(p, p["good"]); bs = heuristic_banter_score(p, p["bad"])
            good = gs > bs; ok += int(good); per.setdefault(p["negative_type"], []).append(good)
        return {"n": len(pairs), "accuracy": round(ok / max(1, len(pairs)), 4),
                "per_negative_type_accuracy": {k: round(sum(v) / len(v), 4) for k, v in sorted(per.items())}}
    reward["heuristic_baseline_iid"] = eval_heur(ev_iid)
    reward["heuristic_baseline_hard_ood"] = eval_heur(ev_ood)
    res["reward_model"] = reward
    torch.save({"state_dict": rmodel.state_dict(), "backbone_id": mid, "hidden": rback.config.hidden_size}, OUT / "models" / "reward_cross_encoder.pt")
    log("REWARD_DONE", iid=reward["eval_iid"]["accuracy"], ood=reward["eval_hard_ood"]["accuracy"],
        heur_iid=reward["heuristic_baseline_iid"]["accuracy"], heur_ood=reward["heuristic_baseline_hard_ood"]["accuracy"], steps=step)
    del model, rmodel, backbone, rback
    torch.cuda.empty_cache()

    # save encoder predictions compactly for API policy / continuous cognition local analysis
    (OUT / "encoder_predictions.json").write_text(json.dumps(preds, ensure_ascii=False) + "\n", encoding="utf-8")

    # ---------------- CPU INT8 dynamic quantization of encoder ----------------
    # Reload encoder for quantization on 60-sample subset (model was freed earlier).
    try:
        qback = AutoModel.from_pretrained(mid)
        qmodel = EncoderMultiTask(qback, hidden)
        ck = torch.load(OUT / "models" / "deberta_tiny_multitask.pt", map_location="cpu", weights_only=False)
        qmodel.load_state_dict(ck["state_dict"]); qmodel.eval()
        fp_path = OUT / "models" / "deberta_tiny_multitask.pt"
        fp_bytes = fp_path.stat().st_size
        qmodel_int8 = torch.ao.quantization.quantize_dynamic(qmodel, {nn.Linear}, dtype=torch.qint8)
        tq_path = OUT / "models" / "deberta_tiny_multitask_int8_dynamic.pt"
        torch.save({"state_dict": qmodel_int8.state_dict(), "backbone_id": mid, "hidden": hidden, "tasks": D.TASK_NAMES, "quantization": "torch dynamic int8 Linear"}, tq_path)
        int8_bytes = tq_path.stat().st_size
        sub = eval_samples[:60]
        def eval_cpu_csv(m):
            preds_q = []
            with torch.no_grad():
                for i in range(0, len(sub), 8):
                    bs = sub[i:i + 8]; enc = rtok([s["input_text"] for s in bs], padding=True, truncation=True, max_length=160, return_tensors="pt")
                    labels = torch.tensor([s["label_index"] for s in bs]); tidx = torch.tensor([s["task_index"] for s in bs])
                    outs, _ = m(enc["input_ids"], enc["attention_mask"], tidx)
                    for j, s in enumerate(bs):
                        p = int(outs[s["task_index"]][j].argmax().item()); preds_q.append(p == s["label_index"])
            return round(sum(preds_q) / max(1, len(preds_q)), 4)
        t0 = time.time(); acc_fp = eval_cpu_csv(qmodel); lat_fp = (time.time() - t0) * 1000 / len(sub)
        t0 = time.time(); acc_q = eval_cpu_csv(qmodel_int8); lat_q = (time.time() - t0) * 1000 / len(sub)
        res["quantization"] = {"encoder_fp32_state_bytes": fp_bytes, "encoder_int8_dynamic_state_bytes": int8_bytes,
                               "size_ratio": round(int8_bytes / max(1, fp_bytes), 3),
                               "subset_n": len(sub), "fp32_accuracy": acc_fp, "int8_accuracy": acc_q,
                               "fp32_cpu_ms_per_sample": round(lat_fp, 2), "int8_cpu_ms_per_sample": round(lat_q, 2),
                               "note": "PyTorch dynamic INT8 Linear on CPU (Colab host), not Android device; activations/embedding remain fp32."}
        log("QUANT_ENCODER_DONE", fp=acc_fp, q=acc_q, ratio=res["quantization"]["size_ratio"], latency_q=round(lat_q, 2))
        del qmodel, qmodel_int8, qback
    except Exception as e:
        res["quantization_error"] = f"{type(e).__name__}:{str(e)[:300]}"
        log("QUANT_ENCODER_ERR", error=res["quantization_error"])
    res["total_wall_s"] = round(time.time() - t_all, 2)
    res["peak_gpu_allocated_mb"] = round(torch.cuda.max_memory_allocated() / 1024**2, 1) if device == "cuda" else None
    (OUT / "part2_metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log("PART2_DONE", total_wall_s=res["total_wall_s"], peak_mb=res["peak_gpu_allocated_mb"])


if __name__ == "__main__":
    main()

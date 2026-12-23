#!/usr/bin/env python3
"""Stage A8-GPU Part2b: fix for T08 screen-grounding failure (encoder predicted YES
for all decoys due class imbalance / multitask dilution). Trains a dedicated
class-balanced DeBERTa-tiny binary screen-grounding model and evaluates matched/
decoy accuracy vs keyword baseline on held-out IID/OOD states. Time-capped T4.
"""
from __future__ import annotations
import json, sys, time, random, copy
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
from transformers import AutoTokenizer, AutoModel
sys.path.insert(0, "/content")
import a8_data as D

OUT = Path("/content/engawa_a8_out"); (OUT / "models").mkdir(parents=True, exist_ok=True)


def log(msg, **kw): print(json.dumps({"msg": msg, **kw}, ensure_ascii=False), flush=True)


def sample(st):
    txt = D.task_input(st, "T08_utterance_grounded")
    return {"input_text": txt, "label": st["labels"]["T08_utterance_grounded"], "state_id": st["state_id"], "split": st["split"],
            "genre": st["genre"], "template_family": st["template_family"], "features": st["features"]}


class ScreenModel(nn.Module):
    def __init__(self, backbone, hidden):
        super().__init__(); self.backbone = backbone; self.head = nn.Linear(hidden, 2); self.drop = nn.Dropout(0.1)
    def forward(self, ids, attn):
        o = self.backbone(input_ids=ids, attention_mask=attn); h = o.last_hidden_state; m = attn.unsqueeze(-1).float()
        z = self.drop((h * m).sum(1) / m.sum(1).clamp(min=1)); return self.head(z), z


def eval_model(model, tok, items, device, batch=24):
    model.eval(); preds = []
    with torch.no_grad():
        for i in range(0, len(items), batch):
            bs = items[i:i + batch]
            enc = tok([s["input_text"] for s in bs], padding=True, truncation=True, max_length=160, return_tensors="pt").to(device)
            logits, _ = model(enc["input_ids"], enc["attention_mask"])
            pr = logits.float().softmax(-1).argmax(1).cpu().numpy()
            for s, p in zip(bs, pr):
                preds.append({"state_id": s["state_id"], "genre": s["genre"], "split": s["split"], "label": s["label"], "pred": ["NO", "YES"][int(p)]})
    def m(ps):
        pos = [p for p in ps if p["label"] == "YES"]; neg = [p for p in ps if p["label"] == "NO"]
        return {"n": len(ps), "accuracy": round(sum(1 for p in ps if p["label"] == p["pred"]) / max(1, len(ps)), 4),
                "matched_accuracy": round(sum(1 for p in pos if p["pred"] == "YES") / max(1, len(pos)), 4),
                "matched_n": len(pos), "decoy_n": len(neg),
                "decoy_false_hit_rate": round(sum(1 for p in neg if p["pred"] == "YES") / max(1, len(neg)), 4),
                "per_split": {sp: {"n": len([p for p in ps if p["split"] == sp]), "accuracy": round(sum(1 for p in ps if p["split"] == sp and p["label"] == p["pred"]) / max(1, len([p for p in ps if p["split"] == sp])), 4)} for sp in ("iid", "ood")}}
    out = m(preds)
    # keyword baseline: feature screen_fit_proxy >= .5 -> YES
    kw = []
    for it, p in zip(items, preds):
        kp = "YES" if it["features"][10] >= 0.5 else "NO"
        kw.append({**p, "pred": kp})
    out["keyword_baseline"] = m(kw)
    out["errors"] = [p for p in preds if p["label"] != p["pred"]][:25]
    return out


def main():
    random.seed(20261223); np.random.seed(20261223); torch.manual_seed(20261223)
    device = "cuda" if torch.cuda.is_available() else "cpu"; log("START_SCREEN_FIX", device=device, gpu=torch.cuda.get_device_name(0) if device == "cuda" else None)
    t0all = time.time(); mid = "ku-nlp/deberta-v2-tiny-japanese"
    tok = AutoTokenizer.from_pretrained(mid); backbone = AutoModel.from_pretrained(mid); hidden = backbone.config.hidden_size
    model = ScreenModel(backbone, hidden).to(device)
    # train states 5000; balanced oversampling
    tr_states = D.gen_states(5000, 88001, "train"); tr = [sample(s) for s in tr_states]
    yes = [s for s in tr if s["label"] == "YES"]; no = [s for s in tr if s["label"] == "NO"]
    log("TRAIN_COUNTS", yes=len(yes), no=len(no))
    eval_states = D.gen_states(100, 88002, "iid") + D.gen_states(100, 88003, "ood")
    ev = [sample(s) for s in eval_states]
    ev = [s for s in (tr[:0] + ev)]  # all T08 eval
    # eval split count: each state one T08 sample (200 total)
    opt = torch.optim.AdamW(model.parameters(), lr=5e-5, weight_decay=0.01)
    rng = np.random.default_rng(8080); t0 = time.time(); budget = 85.0; step = 0; seen = 0; losses = []; curve = []; batch = 16
    model.train()
    while time.time() - t0 < budget:
        # balanced batch: half YES, half NO with random sampling with replacement
        bs = [yes[rng.integers(len(yes))] for _ in range(batch // 2)] + [no[rng.integers(len(no))] for _ in range(batch // 2)]
        enc = tok([s["input_text"] for s in bs], padding=True, truncation=True, max_length=160, return_tensors="pt").to(device)
        y = torch.tensor([1 if s["label"] == "YES" else 0 for s in bs], dtype=torch.long, device=device)
        logits, _ = model(enc["input_ids"], enc["attention_mask"])
        loss = nn.functional.cross_entropy(logits, y)
        opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step()
        step += 1; seen += batch; losses.append(float(loss.item()))
        if step % 25 == 0:
            curve.append({"step": step, "samples_seen": seen, "elapsed_s": round(time.time() - t0, 2), "loss": round(float(np.mean(losses[-25:])), 4)})
    res = eval_model(model, tok, ev, device)
    res.update({"schema": "engawa-a8-screen-grounding-fix-v1", "model_id": mid, "train": {"steps": step, "samples_seen": seen, "wall_s": round(time.time() - t0, 2), "curve": curve,
                "final_loss_avg25": round(float(np.mean(losses[-25:])), 4), "balanced_batch": batch, "train_states": 5000, "eval_states": len(ev)},
                "note": "Dedicated balanced T08 model after multitask encoder predicted YES for 100% decoys. Synthetic OCR/HUD still, not real device/OCR; keyword baseline uses screen_fit_proxy feature."})
    torch.save({"state_dict": model.state_dict(), "backbone_id": mid, "hidden": hidden, "purpose": "screen_grounding_binary_T08"}, OUT / "models" / "screen_grounding_binary.pt")
    res["wall_total_s"] = round(time.time() - t0all, 2)
    (OUT / "part2b_screen_fix_metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log("SCREEN_FIX_DONE", enc={"acc": res["accuracy"], "matched": res["matched_accuracy"], "decoy_fpr": res["decoy_false_hit_rate"]},
        kw={"acc": res["keyword_baseline"]["accuracy"], "matched": res["keyword_baseline"]["matched_accuracy"], "decoy_fpr": res["keyword_baseline"]["decoy_false_hit_rate"]},
        steps=step, seen=seen, wall=res["train"]["wall_s"])


if __name__ == "__main__":
    main()

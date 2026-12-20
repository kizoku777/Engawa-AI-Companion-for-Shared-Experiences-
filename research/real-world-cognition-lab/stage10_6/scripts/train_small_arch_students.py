"""Stage 10.6 Phase 4 supplement: train tiny CNN / TCN / GRU students on the 294-window fixture (CPU, 0 CU).

Completes the architecture comparison list (small CNN, TCN, GRU) under the same protocol as eval_v2_windows.py:
train on train split (73 windows; 68 pos / 5 neg -> severe imbalance), tune threshold on val (F1), report final_test untouched.
Frames resized 64x36 from stored JPEGs. These are exploratory CPU students, not distilled from VLM teachers.
Outputs results/student_arch_extra.json
"""
from __future__ import annotations
import io, json, os, sys, time
from pathlib import Path
import numpy as np
from PIL import Image
import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S
import s10_common as C

torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))


class FrameEncoder(nn.Module):
    def __init__(self, out=16):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(3, 12, 3, stride=2, padding=1), nn.ReLU(),
            nn.Conv2d(12, 20, 3, stride=2, padding=1), nn.ReLU(),
            nn.Conv2d(20, 24, 3, stride=2, padding=1), nn.ReLU(),
            nn.AdaptiveAvgPool2d(2))
        self.fc = nn.Linear(24 * 4, out)

    def forward(self, x):  # x [B,T,3,H,W]
        b, t = x.shape[:2]
        z = self.net(x.reshape(b * t, *x.shape[2:])).reshape(b * t, -1)
        return self.fc(z).reshape(b, t, -1)


class SmallCNN(nn.Module):
    """4 frames stacked as 12 channels -> 3 conv layers -> FC."""
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(12, 16, 3, stride=2, padding=1), nn.ReLU(),
            nn.Conv2d(16, 24, 3, stride=2, padding=1), nn.ReLU(),
            nn.Conv2d(24, 32, 3, stride=2, padding=1), nn.ReLU(),
            nn.AdaptiveAvgPool2d(2))
        self.head = nn.Linear(32 * 4, 1)

    def forward(self, x):  # x [B,4,3,H,W]
        b = x.shape[0]
        z = self.net(x.reshape(b, 12, x.shape[3], x.shape[4]))
        return self.head(z.reshape(b, -1)).squeeze(-1)


class TCNNet(nn.Module):
    def __init__(self, d=16):
        super().__init__()
        self.enc = FrameEncoder(d)
        self.c1 = nn.Conv1d(d, d, kernel_size=2, dilation=1, padding=0)
        self.c2 = nn.Conv1d(d, d, kernel_size=2, dilation=2, padding=2)
        self.head = nn.Linear(d, 1)

    def forward(self, x):
        h = self.enc(x)                  # [B,T,d]
        h = F.relu(self.c1(F.pad(h.transpose(1, 2), (1, 0))))  # causal-ish
        h = F.relu(self.c2(h))[:, :, :x.shape[1]]
        return self.head(h[:, :, -1]).squeeze(-1)


class GRUNet(nn.Module):
    def __init__(self, d=16):
        super().__init__()
        self.enc = FrameEncoder(d)
        self.gru = nn.GRU(d, d, batch_first=True)
        self.head = nn.Linear(d, 1)

    def forward(self, x):
        h, _ = self.gru(self.enc(x))
        return self.head(h[:, -1]).squeeze(-1)


def auroc_metrics(y, s, th):
    a = C.auroc(y, s); bm = C.binary_metrics(y, (s >= th).astype(int))
    return {"n": int(len(y)), "pos": int(y.sum()), "auroc": None if a is None else round(float(a), 4),
            "auroc_ci95": C.bootstrap_ci(y, s, lambda a_, b_: C.auroc(a_, b_), n_boot=200) if a is not None else [None, None],
            "precision": bm["precision"], "recall": bm["recall"], "f1": bm["f1"], "tp": bm["tp"], "fp": bm["fp"], "fn": bm["fn"], "tn": bm["tn"], "threshold": round(float(th), 4)}


def main():
    t0 = time.time()
    z = np.load(S.FIX / "teacher_windows_v2.npz", allow_pickle=True); metas = json.loads(str(z["meta_json"])); frames = z["frames_jpeg"]
    X = np.zeros((len(metas), 4, 3, 36, 64), dtype=np.float32); y = np.zeros(len(metas), dtype=np.int64)
    split = np.array([m.get("split") for m in metas], dtype=object); src = np.array([m.get("source") for m in metas], dtype=object)
    for i, m in enumerate(metas):
        for t in range(4):
            im = Image.open(io.BytesIO(bytes(frames[i, t]))).convert("RGB").resize((64, 36), Image.BICUBIC)
            X[i, t] = np.asarray(im, dtype=np.float32).transpose(2, 0, 1) / 255.0
        y[i] = int(m.get("label_important", 0))
    Xt = torch.from_numpy(X); yt = torch.from_numpy(y.astype(np.float32))
    tr = split == "train"; va = split == "val"; te = split == "final_test"
    print("train", tr.sum(), "pos", y[tr].sum(), "| val", va.sum(), "| final", te.sum(), "| synth", (split == "synthetic_unknown_template").sum(), flush=True)
    subsets = {
        "final_test_all": te,
        "final_test_analyst": te & np.isin(src, ["semantic_event", "semantic_negative"]),
        "final_test_proxy": te & np.isin(src, ["proxy_event", "semantic_negative"]),
        "val_analyst": va & np.isin(src, ["semantic_event", "semantic_negative"]),
        "val_all": va,
        "synthetic": split == "synthetic_unknown_template",
    }
    yv = y[va]; neg = int((y[tr] == 0).sum()); pos = int((y[tr] == 1).sum()); pw = torch.tensor(neg / max(1, pos), dtype=torch.float32)
    out = {"schema": "engawa-stage10.6-student-arch-extra-v1", "protocol": "tiny CNN/TCN/GRU trained on train split (73 windows, 68 pos/5 neg), 64x36 frames, BCEWithLogits pos_weight=neg/pos, fixed 40 epochs full-batch Adam lr=1e-3, threshold on val F1, final_test report-only; exploratory, not VLM-distilled",
           "train_counts": {"n": int(tr.sum()), "pos": pos, "neg": neg}, "models": {}}
    for name, ctor in [("small_cnn_64x36", SmallCNN), ("tcn_16_64x36", TCNNet), ("gru_16_64x36", GRUNet)]:
        torch.manual_seed(7); model = ctor(); npar = sum(p.numel() for p in model.parameters())
        opt = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-4)
        Xtr, ytr = Xt[tr], yt[tr]
        model.train()
        for ep in range(40):
            opt.zero_grad(); logits = model(Xtr); loss = F.binary_cross_entropy_with_logits(logits, ytr, pos_weight=pw)
            loss.backward(); opt.step()
        model.eval()
        with torch.no_grad():
            logits_all = torch.cat([model(Xt[i:i + 32]) for i in range(0, len(Xt), 32)]).numpy() if name.startswith("tcn") or name.startswith("gru") else None
            if logits_all is None:
                logits_all = torch.cat([model(Xt[i:i + 32]) for i in range(0, len(Xt), 32)]).numpy()
            probs = 1.0 / (1.0 + np.exp(-logits_all))
        th, _, _ = C.best_threshold(yv, probs[va], "f1")
        res_val_all = auroc_metrics(yv, probs[va], th)
        m_van = va & np.isin(src, ["semantic_event", "semantic_negative"])
        th_an, _, _ = C.best_threshold(y[m_van], probs[m_van], "f1")
        alt_thr = {"threshold_val_analyst": round(float(th_an), 4), "val_analyst": auroc_metrics(y[m_van], probs[m_van], th_an),
                   "final_test_all": auroc_metrics(y[te], probs[te], th_an),
                   "final_test_analyst": auroc_metrics(y[te & np.isin(src, ["semantic_event", "semantic_negative"])], probs[te & np.isin(src, ["semantic_event", "semantic_negative"])], th_an)}
        res = {"params": int(npar), "bytes_fp32_est": int(npar * 4), "final_loss": round(float(loss.item()), 4), "threshold_val": round(float(th), 4), "val_all_metrics": res_val_all, "alt_threshold_tuned_on_val_analyst": alt_thr, "subsets": {}}
        for sname, mask in subsets.items():
            if mask.sum() == 0 or len(set(y[mask].tolist())) < 2:
                res["subsets"][sname] = {"n": int(mask.sum()), "pos": int(y[mask].sum())}; continue
            res["subsets"][sname] = auroc_metrics(y[mask], probs[mask], th)
        # per-sample probs + per-game breakdown (diagnose title/domain shortcuts)
        res["per_window_prob"] = {metas[i]["window_id"]: round(float(probs[i]), 5) for i in range(len(metas))}
        pg = {}
        for g in sorted({r.get("game") or "unknown" for r in metas}):
            m = np.array([((metas[i].get("game") or "unknown") == g) and (split[i] == "val") and (src[i] in ("semantic_event", "semantic_negative")) for i in range(len(metas))])
            if m.sum() >= 2 and len(set(y[m].tolist())) >= 2:
                a = C.auroc(y[m], probs[m]); pg[g] = {"n": int(m.sum()), "pos": int(y[m].sum()), "auroc": None if a is None else round(float(a), 4), "acc_at_thr": round(float(((probs[m] >= th) == y[m]).mean()), 4)}
        res["val_analyst_per_game"] = pg
        out["models"][name] = res
        print(name, "params", npar, "val AUROC", res["subsets"]["val_analyst"]["auroc"], "final_all", res["subsets"]["final_test_all"]["auroc"], "final_analyst", res["subsets"]["final_test_analyst"]["auroc"], "synthetic", res["subsets"]["synthetic"]["auroc"], "th", res["threshold_val"], "val_per_game", {g: v["auroc"] for g, v in pg.items()}, flush=True)
    out["elapsed_s"] = round(time.time() - t0, 1); S.sj(S.RES / "student_arch_extra.json", out)
    print("STUDENT_ARCH_EXTRA_DONE", out["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()

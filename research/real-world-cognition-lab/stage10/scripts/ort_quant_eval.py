"""WSL-side evaluation of quantized GameUI-Net ONNX models on the 54 synthetic teacher-fixture windows.

Uses frame t=6 (pre-onset, before event) and t=8 (onset, event active) from fixtures/stage10_teacher_subset_frames.npz,
whose consecutive stored frames [t=6, t=7, t=8, t=10] let us build the true 7-ch (cur, prev, absdiff) input for t=7 and t=8.
Outputs results/ort_quant_eval.json. Run with the WSL venv python (onnxruntime + numpy).
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np
import onnxruntime as ort

EVENTS = ['normal_play', 'benign_change', 'menu', 'loading', 'hp_low', 'heal', 'warning', 'attack', 'enemy_spawn', 'boss_spawn', 'death', 'revive', 'victory', 'defeat', 'comeback', 'reward', 'mission_progress', 'repeated_failure']
IMPORTANT = {'hp_low', 'heal', 'warning', 'attack', 'enemy_spawn', 'boss_spawn', 'death', 'revive', 'victory', 'defeat', 'comeback', 'reward', 'mission_progress', 'repeated_failure'}


def build_x(frames):
    # frames [N,4,H,W,3] at t=[6,7,8,10]; use index 1 (t=7, prev index 0) and index 2 (t=8, prev index 1)
    out = {}
    for idx in (1, 2):
        cur = frames[:, idx].astype(np.float32) / 255.0; prev = frames[:, idx - 1].astype(np.float32) / 255.0
        x = np.empty((len(frames), 7, frames.shape[2], frames.shape[3]), np.float32)
        x[:, :3] = cur.transpose(0, 3, 1, 2); x[:, 3:6] = prev.transpose(0, 3, 1, 2); x[:, 6] = np.abs(cur - prev).mean(-1)
        out[idx] = x
    return out


def sigmoid(z): return 1.0 / (1.0 + np.exp(-z))


def macro_f1(y_true, y_pred, n=18):
    f1s = []
    for c in range(n):
        tp = int(((y_true == c) & (y_pred == c)).sum()); fp = int(((y_true != c) & (y_pred == c)).sum()); fn = int(((y_true == c) & (y_pred != c)).sum())
        f1s.append(2 * tp / max(1, 2 * tp + fp + fn))
    return float(np.mean(f1s))


def auroc(y, s):
    y = np.asarray(y, int); s = np.asarray(s, float)
    if y.min() == y.max(): return None
    order = np.argsort(s); ranks = np.empty(len(s)); ranks[order] = np.arange(1, len(s) + 1)
    # tie correction
    for v in np.unique(s):
        m = s == v
        if m.sum() > 1: ranks[m] = ranks[m].mean()
    pos = y == 1; n1 = pos.sum(); n0 = len(y) - n1
    return float((ranks[pos].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def metrics(out_cls, out_imp, y_ev, y_imp, thr_imp=0.5):
    pred = out_cls.argmax(1); p_imp_head = sigmoid(out_imp.reshape(-1))
    pred_imp_arg = np.array([EVENTS[i] in IMPORTANT for i in pred])
    tp = int((pred_imp_arg & y_imp).sum()); fp = int((pred_imp_arg & ~y_imp).sum()); fn = int((~pred_imp_arg & y_imp).sum())
    phead = (p_imp_head >= thr_imp).astype(int)
    tp2 = int((phead & y_imp).sum()); fp2 = int(((phead == 1) & ~y_imp).sum()); fn2 = int(((phead == 0) & y_imp).sum())
    return {"event_accuracy": round(float(np.mean(pred == y_ev)), 4), "event_macro_f1": round(macro_f1(y_ev, pred), 4),
            "important_from_argmax_precision": round(tp / max(1, tp + fp), 4), "important_from_argmax_recall": round(tp / max(1, tp + fn), 4),
            "imp_head_accuracy_thr0.5": round(float(np.mean(phead == y_imp)), 4),
            "imp_head_precision": round(tp2 / max(1, tp2 + fp2), 4), "imp_head_recall": round(tp2 / max(1, tp2 + fn2), 4),
            "imp_head_auroc": None if auroc(y_imp, p_imp_head) is None else round(auroc(y_imp, p_imp_head), 4)}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--root", required=True); a = ap.parse_args(); root = Path(a.root); W = root / "weights"; R = root / "results"
    z = np.load(root / "fixtures" / "stage10_teacher_subset_frames.npz", allow_pickle=True)
    fr = np.asarray(z["syn_frames"], dtype=np.uint8); meta = json.loads(str(z["syn_meta"]))
    evs = [m["event"] for m in meta]; y_ev = np.array([EVENTS.index(e) for e in evs], int); y_imp = np.array([e in IMPORTANT for e in evs], bool)
    X = build_x(fr)
    out = {"schema": "engawa-stage10-ort-quant-eval-v1", "ort_version": ort.__version__, "n_windows": len(fr),
           "protocol": "synthetic unknown-template teacher fixture; frames t=7 (pre) and t=8 (event onset); exact frame-pair input; imp_head logit threshold 0.5; t=10 skipped (frame t=9 not stored)",
           "models": {}}
    so = ort.SessionOptions(); so.intra_op_num_threads = 1; so.inter_op_num_threads = 1
    probs = {}
    for name, fn in [("fp32", "gameui_net_fp32.onnx"), ("fp16", "gameui_net_fp16.onnx"), ("dynamic_int8", "gameui_net_dyn_int8.onnx"), ("static_int8", "gameui_net_static_int8.onnx")]:
        p = W / fn
        if not p.exists(): out["models"][name] = {"error": "missing"}; continue
        try:
            sess = ort.InferenceSession(str(p), sess_options=so, providers=["CPUExecutionProvider"])
            res = {"bytes": int(p.stat().st_size)}
            allp = {}
            for idx, tag in [(1, "pre_t7"), (2, "post_t8")]:
                cls = []; imp = []
                for xb in X[idx]:
                    c, i_, _ = sess.run(None, {"input": xb[None]}); cls.append(c[0]); imp.append(i_[0])
                cls = np.stack(cls, 0); imp = np.stack(imp, 0); allp[tag] = (cls, imp)
                res[tag] = metrics(cls, imp, y_ev, y_imp)
            cpost = allp["post_t8"][0]; ppost = sigmoid(allp["post_t8"][1].reshape(-1))
            res["pre_imp_head_positive_rate"] = round(float(np.mean(sigmoid(allp["pre_t7"][1].reshape(-1)) >= 0.5)), 4)
            res["pre_argmax_important_rate"] = round(float(np.mean([EVENTS[i] in IMPORTANT for i in allp["pre_t7"][0].argmax(1)])), 4)
            probs[name] = (cpost, ppost)
            out["models"][name] = res
        except Exception as e:
            out["models"][name] = {"error": repr(e)[:300]}
    if "fp32" in probs:
        c0, p0 = probs["fp32"]
        for name, (c, p) in probs.items():
            mm = out["models"][name]
            mm["vs_fp32_argmax_agreement_post"] = round(float(np.mean(c.argmax(1) == c0.argmax(1))), 4)
            mm["vs_fp32_prob_mean_abs_post"] = round(float(np.abs(sigmoid(c) - sigmoid(c0)).mean()), 5)
            mm["vs_fp32_prob_max_abs_post"] = round(float(np.abs(sigmoid(c) - sigmoid(c0)).max()), 5)
            mm["vs_fp32_imp_prob_mean_abs_post"] = round(float(np.abs(p - p0).mean()), 5)
            mm["vs_fp32_imp_prob_max_abs_post"] = round(float(np.abs(p - p0).max()), 5)
    (R / "ort_quant_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=1)[:2600])


if __name__ == "__main__":
    main()

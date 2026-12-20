"""Baseline metrics restricted to the GPU teacher subsets (mode42 / model30) for fair same-window teacher-vs-baseline comparison.
Reads results/v2_window_rows.json, fixtures/teacher_subsets_v2.json, fixtures/teacher_windows_v2.npz, results/v2_window_eval.json.
Outputs results/baseline_subset_metrics.json
"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S
import s10_common as C

rows = {r["window_id"]: r for r in json.loads((ROOT / "results" / "v2_window_rows.json").read_text(encoding="utf-8"))}
subs = json.loads((ROOT / "fixtures/teacher_subsets_v2.json").read_text(encoding="utf-8"))
z = np.load(ROOT / "fixtures/teacher_windows_v2.npz", allow_pickle=True)
metas = {m["window_id"]: m for m in json.loads(str(z["meta_json"]))}
v2 = json.loads((ROOT / "results/v2_window_eval.json").read_text(encoding="utf-8"))


def sel(ids, split=None, src=None):
    out = []
    for w in ids:
        m = metas[w]
        if split and m["split"] != split: continue
        if src and m["source"] not in src: continue
        out.append(w)
    return out


subsets = {
    "mode42_all": subs["mode42"]["window_ids"],
    "mode42_val_analyst": sel(subs["mode42"]["window_ids"], "val", ("semantic_event", "semantic_negative")),
    "mode42_final_test_analyst": sel(subs["mode42"]["window_ids"], "final_test", ("semantic_event", "semantic_negative")),
    "mode42_synthetic": sel(subs["mode42"]["window_ids"], "synthetic_unknown_template", ("synthetic_onset",)),
    "model30_all": subs["model30"]["window_ids"],
    "model30_val_analyst": sel(subs["model30"]["window_ids"], "val", ("semantic_event", "semantic_negative")),
    "model30_final_test_analyst": sel(subs["model30"]["window_ids"], "final_test", ("semantic_event", "semantic_negative")),
}
out = {"schema": "engawa-stage10.6-baseline-subset-metrics-v1", "note": "Baselines from v2_window_rows.json restricted to teacher GPU subsets; thresholds from results/v2_window_eval.json (tuned on full val split); AUROC threshold-free. Small n (5-42 windows): CIs wide.", "subsets": {}}
for name, ids in subsets.items():
    y = np.array([rows[w]["label"] for w in ids])
    d = {"n": len(ids), "pos": int(y.sum()), "neg": int((y == 0).sum()), "baselines": {}}
    for f in ["A_max", "A_last", "B_max", "F_max", "C_max", "D_max", "G_imp_max", "ocr_cue", "ocr_nnum"]:
        s = np.array([rows[w][f] for w in ids], float)
        a = C.auroc(y, s)
        th = v2["baselines"][f]["final_test_all"].get("threshold", 0.5)
        bm = C.binary_metrics(y, (s >= th).astype(int))
        d["baselines"][f] = {"auroc": None if a is None else round(float(a), 4), "threshold_val_full": th,
                             "precision": bm["precision"], "recall": bm["recall"], "f1": bm["f1"], "tp": bm["tp"], "fp": bm["fp"], "fn": bm["fn"], "tn": bm["tn"]}
    out["subsets"][name] = d
    print(name, "n", len(ids), "pos", int(y.sum()), "neg", int((y == 0).sum()), {f: v["auroc"] for f, v in d["baselines"].items()})
S.sj(S.RES / "baseline_subset_metrics.json", out)

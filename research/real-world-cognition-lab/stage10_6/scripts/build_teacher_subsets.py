"""Deterministically build stratified teacher evaluation subsets for GPU budget control.

Outputs fixtures/teacher_subsets_v2.json with:
- mode42: 42 windows stratified across final_test/val analyst/proxy, synthetic, natural proxy
          (used for Qwen3-VL-2B modes A-G input-mode ablation).
- model30: 30 windows nested subset of mode42 (used for heavier model comparison: 4B/8B/InternVL).
Selection is deterministic, round-robins event types, and never uses labels for tuning (only for stratification/coverage).
"""
from __future__ import annotations
import json, sys
from collections import defaultdict, OrderedDict
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
z = np.load(ROOT / "fixtures" / "teacher_windows_v2.npz", allow_pickle=True)
metas = json.loads(str(z["meta_json"]))
by_id = {m["window_id"]: m for m in metas}


def pick(split, source, k, prefer=None, exclude=None):
    ex = set(exclude or [])
    pool = [m for m in metas if m.get("split") == split and m.get("source") == source and m["window_id"] not in ex]
    out = []
    if prefer:
        for pid in prefer:
            m = by_id.get(pid)
            if m and m.get("split") == split and m.get("source") == source and pid not in ex:
                out.append(pid)
    groups = defaultdict(list)
    for m in pool:
        if m["window_id"] in out:
            continue
        groups[str(m.get("label_event", "none"))].append(m["window_id"])
    keys = sorted(groups.keys())
    # round-robin across event types, preserving fixture order within type
    while len(out) < k and any(groups[x] for x in keys):
        for x in keys:
            if groups[x] and len(out) < k:
                out.append(groups[x].pop(0))
    return out[:k]


mode = []
# final_test semantic events: include the 4 pilot windows already in 2B mode-C checkpoint + varied types
ft_sema = pick("final_test", "semantic_event", 9, prefer=["s106_sema_0000_anarch_023", "s106_sema_0001_anarch_029", "s106_sema_0002_anarch_037", "s106_sema_0003_anarch_052"])
mode += ft_sema
ft_neg = pick("final_test", "semantic_negative", 4)
mode += ft_neg
val_sema = pick("val", "semantic_event", 8)
mode += val_sema
val_neg = pick("val", "semantic_negative", 4)
mode += val_neg
ft_proxy = pick("final_test", "proxy_event", 5)
mode += ft_proxy
val_proxy = pick("val", "proxy_event", 4)
mode += val_proxy
syn = pick("synthetic_unknown_template", "synthetic_onset", 5)
mode += syn
nat = pick("natural_proxy", "natural_proxy", 3)
mode += nat
assert len(mode) == 42 and len(set(mode)) == 42, (len(mode), len(set(mode)))

model = ft_sema[:7] + ft_neg[:3] + val_sema[:6] + val_neg[:3] + ft_proxy[:4] + val_proxy[:3] + syn[:4]
assert len(model) == 30 and len(set(model)) == 30, (len(model), len(set(model)))
assert set(model) <= set(mode)

out = OrderedDict()
out["mode42"] = {"description": "42-window stratified subset for Qwen3-VL-2B modes A-G; includes 4 pilot windows of final_test semantic_event", "n": 42, "window_ids": mode}
out["model30"] = {"description": "30-window nested subset of mode42 for heavier VLM models (4B/8B/InternVL)", "n": 30, "window_ids": model}
out["selection_counts"] = {
    "mode42": {"ft_sema": len(ft_sema), "ft_neg": len(ft_neg), "val_sema": len(val_sema), "val_neg": len(val_neg),
               "ft_proxy": len(ft_proxy), "val_proxy": len(val_proxy), "synthetic": len(syn), "natural_proxy": len(nat)},
    "mode42_events": {e: sum(1 for wid in mode if str(by_id[wid].get("label_event")) == e) for e in sorted({str(by_id[w].get("label_event")) for w in mode})},
}
(ROOT / "fixtures" / "teacher_subsets_v2.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
print("wrote subsets", out["selection_counts"])

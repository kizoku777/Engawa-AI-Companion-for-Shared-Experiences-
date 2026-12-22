#!/usr/bin/env python3
"""Selects 600 additional train scenarios (30/category, pilot excluded, sequence-safe)
for two-teacher expansion labelling. Writes label-free teacher inputs."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from scenario_schema import teacher_input_view

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

def load(name):
    return [json.loads(l) for l in (DATA / name).read_text(encoding="utf-8").splitlines() if l.strip()]

def main():
    rows = load("scenarios_all.jsonl")
    pilot = load("pilot_420.jsonl")
    pilot_ids = {r["id"] for r in pilot}
    train = [r for r in rows if r["split"] == "train" and r["id"] not in pilot_ids]
    cats = sorted({r["category"] for r in train})
    profiles = ["standard", "calm_persona", "lively_persona", "warm_history", "stranger", "strained", "tired"]
    selected = []
    for ci, cat in enumerate(cats):
        pool = [r for r in train if r["category"] == cat]
        if cat == "temporal_sequences":
            seqs = defaultdict(list)
            for r in pool:
                seqs[r["sequence_id"]].append(r)
            by_prof = defaultdict(list)
            for sk, rs in sorted(seqs.items()):
                by_prof[rs[0]["profile"]].append(sk)
            chosen = []
            # 10 complete sequences = 30 rows, stratified profiles
            for i in range(10):
                prof = profiles[(i + ci) % len(profiles)]
                cand = by_prof.get(prof, [])
                if cand:
                    sk = cand[(i // len(profiles) + ci) % len(cand)]
                    if sk not in chosen:
                        chosen.append(sk)
            for sk in sorted(seqs):
                if len(chosen) >= 10:
                    break
                if sk not in chosen:
                    chosen.append(sk)
            for sk in chosen[:10]:
                selected.extend(sorted(seqs[sk], key=lambda x: x["turn_index"]))
        else:
            by_prof = defaultdict(list)
            for r in pool:
                by_prof[r["profile"]].append(r)
            used_ids = set()
            used_fam_ctx = Counter()
            # 30 rows: iterate profiles round-robin, prefer unseen (family, phrasing_context)
            for k in range(30):
                prof = profiles[(k + ci) % len(profiles)]
                cand = sorted(by_prof.get(prof, []), key=lambda x: x["id"])
                best = None; best_score = None
                for j, r in enumerate(cand):
                    if r["id"] in used_ids:
                        continue
                    key = (r["family_id"], r["phrasing_context"])
                    score = (-used_fam_ctx[key] * 10, (j + k * 7 + ci * 3) % len(cand) * 0.001)
                    if best_score is None or score > best_score:
                        best_score = score; best = r
                if best is None:
                    continue
                used_ids.add(best["id"]); used_fam_ctx[(best["family_id"], best["phrasing_context"])] += 1
                selected.append(best)
    print("selected", len(selected), Counter(r["category"] for r in selected))
    print("splits", Counter(r["split"] for r in selected), "profiles", Counter(r["profile"] for r in selected))
    print("unique ids", len({r["id"] for r in selected}), "overlap pilot", len({r["id"] for r in selected} & pilot_ids))
    seq_splits = Counter()
    for r in selected:
        if r.get("sequence_id"):
            seq_splits[r["sequence_id"]] += 1
    print("temporal sequences", len(seq_splits), "turn counts", Counter(seq_splits.values()))
    with (DATA / "expanded_600_rows.jsonl").open("w", encoding="utf-8") as f:
        for r in selected:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with (DATA / "teacher_inputs_expanded.jsonl").open("w", encoding="utf-8") as f:
        for r in selected:
            v = teacher_input_view(r)
            v["split"] = r["split"]; v["category"] = r["category"]
            f.write(json.dumps(v, ensure_ascii=False) + "\n")
    (DATA / "expanded_selection_manifest.json").write_text(json.dumps({
        "selected_rows": len(selected), "categories": dict(Counter(r["category"] for r in selected)),
        "profile_counts": dict(Counter(r["profile"] for r in selected)),
        "reason": "additional teacher-consensus labels for compact-model distillation; stratified, pilot excluded, sequence-safe",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()

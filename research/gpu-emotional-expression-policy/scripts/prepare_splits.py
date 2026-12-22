#!/usr/bin/env python3
"""Merge generated + gold splits, select the 420-scenario teacher pilot, and write
leak-free teacher input files (labels stripped)."""
from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from scenario_schema import teacher_input_view

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

def load(path):
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]

def main():
    gen = load(DATA / "scenarios_generated.jsonl")
    gold = load(DATA / "gold_eval_ood.jsonl")
    all_rows = gen + gold
    with (DATA / "scenarios_all.jsonl").open("w", encoding="utf-8") as f:
        for r in all_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # ---- pilot selection: 21 rows per category = 15 train / 3 dev / 3 test_id ----
    pilot = []
    cats = sorted({r["category"] for r in gen})
    for cat in cats:
        for split, target in [("train", 15), ("dev", 3), ("test_id", 3)]:
            pool = [r for r in gen if r["category"] == cat and r["split"] == split]
            if cat == "temporal_sequences":
                # pick complete 3-turn sequences so temporal context is intact,
                # stratified across relationship/persona/fatigue profiles.
                seqs = defaultdict(list)
                for r in pool:
                    seqs[r["sequence_id"]].append(r)
                by_profile = defaultdict(list)
                for sk, rs in sorted(seqs.items()):
                    by_profile[rs[0]["profile"]].append(sk)
                profiles = ["standard", "calm_persona", "lively_persona", "warm_history",
                            "stranger", "strained", "tired"]
                n_seq = target // 3
                offset = cats.index(cat) + {"train": 0, "dev": 2, "test_id": 4}[split]
                chosen = []
                for i in range(n_seq):
                    prof = profiles[(i + offset) % len(profiles)]
                    cand = by_profile.get(prof, [])
                    # spread over families/templates within the profile
                    if cand:
                        sk = cand[(i // len(profiles) + cats.index(cat)) % len(cand)]
                        if sk not in chosen:
                            chosen.append(sk)
                # fill any missing slots deterministically
                for sk in sorted(seqs.keys()):
                    if len(chosen) >= n_seq:
                        break
                    if sk not in chosen:
                        chosen.append(sk)
                for sk in chosen[:n_seq]:
                    pilot.extend(sorted(seqs[sk], key=lambda x: x["turn_index"]))
            else:
                # deterministic stratification by profile, mode, and family.
                by_profile = defaultdict(list)
                for r in pool:
                    by_profile[r["profile"]].append(r)
                profiles = ["standard", "calm_persona", "lively_persona", "warm_history",
                            "stranger", "strained", "tired"]
                cidx = cats.index(cat)
                offset = cidx * 3 + {"train": 0, "dev": 1, "test_id": 2}[split]
                selected = []
                ids = set()
                used_fam = Counter()
                used_mode = Counter()
                for k in range(target):
                    prof = profiles[(k + offset) % len(profiles)]
                    cand = sorted(by_profile.get(prof, []), key=lambda x: x["id"])
                    if not cand:
                        cand = sorted(pool, key=lambda x: x["id"])
                    # prefer rows from unused families and under-represented modes
                    best = None
                    best_score = None
                    for j, r in enumerate(cand):
                        if r["id"] in ids:
                            continue
                        mode = r["labels"]["expected_mode"]
                        score = (
                            -used_fam[r["family_id"]] * 10,
                            -used_mode[mode] * 3,
                            (j + k * 5 + cidx) % len(cand) * 0.001,
                        )
                        if best_score is None or score > best_score:
                            best_score = score
                            best = r
                    if best is None:
                        continue
                    selected.append(best)
                    ids.add(best["id"])
                    used_fam[best["family_id"]] += 1
                    used_mode[best["labels"]["expected_mode"]] += 1
                # fill if collisions reduced count
                for r in sorted(pool, key=lambda x: x["id"]):
                    if len(selected) >= target:
                        break
                    if r["id"] not in ids:
                        selected.append(r); ids.add(r["id"])
                pilot.extend(selected[:target])
    print("pilot rows:", len(pilot), Counter((r["split"], r["category"]) for r in pilot).most_common(5))
    print("pilot splits:", Counter(r["split"] for r in pilot))
    print("pilot modes:", Counter(r["labels"]["expected_mode"] for r in pilot))
    print("pilot profiles:", Counter(r["profile"] for r in pilot))
    print("pilot unique ids:", len({r["id"] for r in pilot}))
    assert len(pilot) == 420
    # ensure no sequence is split in pilot train/dev/test
    seq_splits = defaultdict(set)
    for r in pilot:
        if r["sequence_id"]:
            seq_splits[r["sequence_id"]].add(r["split"])
    assert all(len(v) == 1 for v in seq_splits.values())

    with (DATA / "pilot_420.jsonl").open("w", encoding="utf-8") as f:
        for r in pilot:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # teacher inputs only: labels are never uploaded
    def inputs(rows):
        out = []
        for r in rows:
            v = teacher_input_view(r)
            v["split"] = r["split"]
            v["category"] = r["category"]
            out.append(v)
        return out

    with (DATA / "teacher_inputs_pilot.jsonl").open("w", encoding="utf-8") as f:
        for v in inputs(pilot):
            f.write(json.dumps(v, ensure_ascii=False) + "\n")
    with (DATA / "teacher_inputs_gold.jsonl").open("w", encoding="utf-8") as f:
        for v in inputs(gold):
            f.write(json.dumps(v, ensure_ascii=False) + "\n")

    stats = {
        "total": len(all_rows),
        "split_counts": dict(Counter(r["split"] for r in all_rows)),
        "category_counts": dict(Counter(r["category"] for r in all_rows)),
        "split_category_counts": {f"{s}|{c}": n for (s, c), n in sorted(Counter((r["split"], r["category"]) for r in all_rows).items())},
        "family_cross_split": len({r["family_id"] for r in all_rows}) - len({(r["family_id"], r["split"]) for r in all_rows}),
        "sequence_cross_split": len({r["sequence_id"] for r in all_rows if r["sequence_id"]}) - len({(r["sequence_id"], r["split"]) for r in all_rows if r["sequence_id"]}),
        "pilot": {
            "total": len(pilot),
            "split": dict(Counter(r["split"] for r in pilot)),
            "category": dict(Counter(r["category"] for r in pilot)),
            "mode": dict(Counter(r["labels"]["expected_mode"] for r in pilot)),
            "profile": dict(Counter(r["profile"] for r in pilot)),
        },
        "labels_source_counts": dict(Counter(r["labels_source"] for r in all_rows)),
    }
    (DATA / "split_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote scenarios_all, pilot_420, teacher_inputs_pilot, teacher_inputs_gold, split_stats")
    print("split_counts", stats["split_counts"])
    print("families_cross", stats["family_cross_split"], "seq_cross", stats["sequence_cross_split"])

if __name__ == "__main__":
    main()

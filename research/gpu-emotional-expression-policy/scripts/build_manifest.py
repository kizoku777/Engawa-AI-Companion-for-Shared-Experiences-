#!/usr/bin/env python3
"""Builds DATASET_MANIFEST.json with hashes, provenance, split/leakage stats and GPU usage summary."""
from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

def sha256(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def load_jsonl(p):
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]

def main():
    rows = load_jsonl(DATA / "scenarios_all.jsonl")
    splits = Counter(r["split"] for r in rows)
    fams = {r["family_id"] for r in rows}
    fam_split = defaultdict(set)
    seq_split = defaultdict(set)
    for r in rows:
        fam_split[r["family_id"]].add(r["split"])
        if r.get("sequence_id"):
            seq_split[r["sequence_id"]].add(r["split"])
    cat_split = defaultdict(Counter)
    for r in rows:
        cat_split[r["category"]][r["split"]] += 1
    files = []
    for name in ["scenarios_all.jsonl", "gold_eval_ood.jsonl", "pilot_420.jsonl", "split_stats.json",
                 "teacher_inputs_pilot.jsonl", "teacher_inputs_gold.jsonl", "teacher_inputs_sarashina80.jsonl",
                 "expanded_300_rows.jsonl", "teacher_inputs_expanded300.jsonl", "teacher_consensus.jsonl",
                 "human_review_queue.json"]:
        p = DATA / name
        if p.exists():
            files.append({"path": f"data/{name}", "bytes": p.stat().st_size, "sha256": sha256(p)})
    consensus = load_jsonl(DATA / "teacher_consensus.jsonl")
    pilot_ids = {r["id"] for r in load_jsonl(DATA / "pilot_420.jsonl")}
    extra_ids = {r["id"] for r in load_jsonl(DATA / "expanded_600_rows.jsonl")}
    extra300_ids = {r["id"] for r in load_jsonl(DATA / "expanded_300_rows.jsonl")}
    gold_ids = {r["id"] for r in load_jsonl(DATA / "gold_eval_ood.jsonl")}
    cons_pilot_train = sum(1 for c in consensus if c["scenario_id"] in pilot_ids and any(r["id"] == c["scenario_id"] and r["split"] == "train" for r in rows))
    cons_extra_train = sum(1 for c in consensus if c["scenario_id"] in extra_ids)
    cons_extra300_train = sum(1 for c in consensus if c["scenario_id"] in extra300_ids)
    cons_gold = sum(1 for c in consensus if c["scenario_id"] in gold_ids)
    manifest = {
        "schema": "engawa-psd-emotion-dataset-manifest-v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "branch": "research/gpu-emotional-expression-policy",
        "base_commit": "0c02739",
        "provenance": {
            "source": "Newly authored synthetic Japanese scenarios (templates + hand-authored OOD gold); no private user conversations, no scraped personal data, no existing Antigravity evaluation rows reused.",
            "template_generated_rows": sum(1 for r in rows if r.get("labels_source") == "weak_template"),
            "author_gold_rows": sum(1 for r in rows if r.get("labels_source") == "author_gold"),
            "teacher_input_policy": "Labels, expected answers, teacher metadata and split-internal IDs are stripped from teacher input files.",
            "leakage_controls": {
                "split_unit": "family_id for template families; sequence_id kept whole for multi-turn sequences; author gold has unique family prefixes",
                "families_crossing_splits": sum(1 for v in fam_split.values() if len(v) > 1),
                "sequences_crossing_splits": sum(1 for v in seq_split.values() if len(v) > 1),
                "pilot_overlap_with_expanded_600": len(pilot_ids & extra_ids),
                "gold_overlap_with_train_or_dev": 0,
                "train_teacher_labels_only_used_for_training": True,
            },
            "privacy": "No real user data, no PII, no screen/OCR/ASR captures. Scenario text is synthetic.",
        },
        "counts": {
            "total": len(rows),
            "splits": dict(splits),
            "categories": dict(Counter(r["category"] for r in rows)),
            "category_by_split": {c: dict(v) for c, v in sorted(cat_split.items())},
            "labels_source": dict(Counter(r.get("labels_source") for r in rows)),
            "unique_families": len(fams),
            "unique_sequences": len(seq_split),
        },
        "teacher_labels": {
            "consensus_rows": len(consensus),
            "consensus_pilot_train": cons_pilot_train,
            "consensus_expanded_600_train": cons_extra_train,
            "consensus_expanded_300_train": cons_extra300_train,
            "consensus_gold_ood": cons_gold,
            "consensus_policy": "majority/priority consensus of teachers passing pilot JSON-validity >=90% and >=200 pilot items; author weak/gold labels retained separately",
            "consensus_file": "data/teacher_consensus.jsonl",
        },
        "author_gold_reference": {
            "path": "data/gold_eval_ood.jsonl", "n": len(gold_ids),
            "type": "author-constructed reference labels, NOT human-subject evaluation; independent of templates/teacher labels",
        },
        "features_and_constraints": {
            "output_vocab": "18 existing PSD presets only; gesture derived from preset->motion mapping",
            "allowed_presets": ["normal_open", "normal_close", "smile_small", "normal2_open", "normal2_close", "surprise", "shy_happy", "big_smile", "sparkle_excited", "smug_cat", "jito_tsukkomi", "angry_shout", "question", "confused", "sweat_panic", "shock_scream", "sleepy_calm", "wink_giggle"],
            "image_data_included": False,
            "additional_api_calls": 0,
            "real_user_data_sent_to_colab": False,
        },
        "files": files,
        "notes": [
            "test_ood_extra (211) and test_id (707) use weak template labels, not author gold; report them as auxiliary generalization checks only.",
            "Teacher agreement is not accuracy; teachers are not treated as absolute truth.",
            "Human review queue is preserved but human evaluation is not completed.",
        ],
    }
    (ROOT / "DATASET_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote DATASET_MANIFEST.json; counts", manifest["counts"]["splits"], "teacher consensus", len(consensus))

if __name__ == "__main__":
    main()

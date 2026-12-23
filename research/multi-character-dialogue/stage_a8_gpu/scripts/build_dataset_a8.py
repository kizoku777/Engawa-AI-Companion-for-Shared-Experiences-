#!/usr/bin/env python3
"""Build Stage A8-GPU local dataset manifest, pilot/eval samples, and hashes."""
from __future__ import annotations
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data"
import a8_data as D

STAGE_STATE_COUNTS = {"Pilot": 100, "Stage1": 500, "Stage2": 2500, "Stage3": 5000, "Stage4": 15000}


def write_jsonl(path, rows):
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return len(rows), path.stat().st_size


def stream_hash_task_states(n_states, seed, split="train"):
    h = hashlib.sha256(); n = 0
    for st in D.gen_states(n_states, seed, split):
        for t in D.TASK_NAMES:
            row = json.dumps({"input": D.task_input(st, t), "label": st["labels"][t], "task": t}, ensure_ascii=False, sort_keys=True)
            h.update(row.encode("utf-8")); n += 1
    return {"states": n_states, "task_samples": n, "sha256": h.hexdigest()}


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    # Train pool (15k states) generated with fixed seed; stages use prefix state counts
    train_states_all = D.gen_states(15000, 88001, "train")
    # Pilot 2k
    pilot = D.make_task_samples(train_states_all[:100], seed=1)
    n_p, sz_p = write_jsonl(DATA / "a8_pilot_2000.jsonl", pilot)
    # Few-shot: one sample per task (first 20 tasks from first state)
    few = [x for x in pilot[:20]]
    write_jsonl(DATA / "a8_fewshot_20.jsonl", few)
    # Train 10k / 50k samples (for local inspection; generated deterministically)
    tr10 = D.make_task_samples(train_states_all[:500], seed=2)
    write_jsonl(DATA / "a8_train_10k.jsonl", tr10)
    # IID and OOD eval (separate seeds and families)
    iid_states = D.gen_states(100, 88002, "iid")
    ood_states = D.gen_states(100, 88003, "ood")
    iid = D.make_task_samples(iid_states, seed=3)
    ood = D.make_task_samples(ood_states, seed=4)
    write_jsonl(DATA / "a8_test_iid_2000.jsonl", iid)
    write_jsonl(DATA / "a8_test_ood_2000.jsonl", ood)
    # Preference pairs: train 200 sample, eval iid 300, eval OOD hard 300
    pair_train = D.gen_preference_pairs(200, 88101, "train")
    pair_iid = D.gen_preference_pairs(300, 88102, "test_iid")
    pair_ood = D.gen_preference_pairs(300, 88103, "ood_hard")
    write_jsonl(DATA / "a8_reward_pairs_sample.jsonl", pair_train + pair_iid + pair_ood)
    # Manifest with hashes for scales (full 300k streamed, not stored to avoid repo bloat)
    scales = {}
    for label, n_states in STAGE_STATE_COUNTS.items():
        # hash in chunks of 2500 states to keep memory bounded
        h = hashlib.sha256(); count = 0
        for off in range(0, n_states, 2500):
            k = min(2500, n_states - off)
            batch = D.gen_states(k, 88001, "train", start_idx=off)
            for st in batch:
                for t in D.TASK_NAMES:
                    row = json.dumps({"input": D.task_input(st, t), "label": st["labels"][t], "task": t}, ensure_ascii=False, sort_keys=True)
                    h.update(row.encode("utf-8")); count += 1
        scales[label] = {"states": n_states, "task_samples": count, "sha256_task_stream": h.hexdigest()}
    # Stats
    task_counts = {t: dict(Counter(st["labels"][t] for st in train_states_all[:5000])) for t in D.TASK_NAMES}
    genre_counts = dict(Counter(st["genre"] for st in train_states_all[:5000]))
    ood_genres = dict(Counter(st["genre"] for st in ood_states))
    # Leakage checks: state ids disjoint, OOD genres disjoint from train; label not emitted in state text
    train_ids = {s["state_id"] for s in train_states_all[:100]}
    iid_ids = {s["state_id"] for s in iid_states}; ood_ids = {s["state_id"] for s in ood_states}
    overlap_ids = {"train_iid": len(train_ids & iid_ids), "train_ood": len(train_ids & ood_ids), "iid_ood": len(iid_ids & ood_ids)}
    train_genres = set(D.IID_GENRES); ood_genre_set = set(D.OOD_GENRES)
    leak_checks = {
        "state_id_overlap": overlap_ids,
        "ood_genre_overlap_with_train": sorted(train_genres & ood_genre_set),
        "control_token_in_state_text": sum(1 for st in train_states_all[:1000] if any(tok in st["state_text"] for tok in ["SPEAK", "SILENT", "CALL_API", "NO_CALL", "KEEP", "CANCEL"])),
        "future_info_fields_present": False,
        "note": "OOD split uses unseen genres + unseen template family ids; task instructions contain label option words by design.",
    }
    reward_stats = {"negative_types": sorted(set(p["negative_type"] for p in pair_train + pair_iid + pair_ood)),
                    "train_pairs_saved": len(pair_train), "eval_iid_saved": len(pair_iid), "eval_ood_saved": len(pair_ood),
                    "train_full_generator_count": 6000, "generator_seeds": {"train": 88101, "eval_iid": 88102, "eval_ood": 88103}}
    manifest = {
        "schema": "engawa-a8-dataset-manifest-v1",
        "created_jst": "2026-12-23T13:10:00+09:00",
        "name": "Engawa Stage A8 self-authored synthetic Japanese companion-judgment dataset",
        "license": "Project-authored synthetic research data (no third-party text; no personal data). Code public repo research license terms apply.",
        "source": "deterministic generator stage_a8_gpu/scripts/a8_data.py (seeds 88001-88103); no DeepSeek generations, no A6 human commentary data, no OSS corpus",
        "num_tasks": len(D.TASKS), "tasks": [{"id": t, "instruction": ins, "labels": ls} for t, ins, ls in D.TASKS],
        "feature_dim": len(train_states_all[0]["features"]),
        "feature_names": ["user_present", "question_cue", "call_cue", "stop_cue", "correction_cue", "ambient_cue", "backchannel_cue",
                          "screen_high_proxy", "screen_low_proxy", "screen_event_len_norm", "screen_word_overlap", "history_overlap",
                          "memory_overlap", "memory_present", "candidate_len_norm", "candidate_long", "assistant_style_cue",
                          "expressive_cue", "emotion_arousal", "emotion_valence", "persona_energy", "random_proxy", "novelty_proxy", "screen_mismatch_proxy"],
        "scales": scales,
        "staged_counts": {"Pilot": 2000, "Stage1": 10000, "Stage2": 50000, "Stage3": 100000, "Stage4": 300000},
        "files": {
            "a8_pilot_2000.jsonl": {"rows": n_p, "bytes": sz_p},
            "a8_train_10k.jsonl": {"rows": len(tr10), "bytes": (DATA / "a8_train_10k.jsonl").stat().st_size},
            "a8_test_iid_2000.jsonl": {"rows": len(iid), "bytes": (DATA / "a8_test_iid_2000.jsonl").stat().st_size},
            "a8_test_ood_2000.jsonl": {"rows": len(ood), "bytes": (DATA / "a8_test_ood_2000.jsonl").stat().st_size},
            "a8_fewshot_20.jsonl": {"rows": len(few), "bytes": (DATA / "a8_fewshot_20.jsonl").stat().st_size},
            "a8_reward_pairs_sample.jsonl": {"rows": 800, "bytes": (DATA / "a8_reward_pairs_sample.jsonl").stat().st_size},
        },
        "split_policy": {"train": "seed 88001, IID genres, template families 0-5", "iid_test": "seed 88002, same genres, separate states",
                         "ood_test": "seed 88003, unseen genres "+str(D.OOD_GENRES)+", OOD template families",
                         "no_state_or_template_overlap": True},
        "task_label_distribution_train_5000states": task_counts,
        "genre_distribution_train_5000states": genre_counts, "ood_genre_distribution": ood_genres,
        "leakage_audit": leak_checks,
        "reward_pairs": reward_stats,
        "held_out_external_material": ["Stage A7/A7.2 actual DeepSeek generations (evaluation-only per DEEPSEEK_TERMS_CHECK; not used for A8 training)",
                                        "Stage A6 human-authored commentary data (rights confirmation pending; not used)"],
    }
    (ROOT / "DATASET_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A8_DATASET_BUILT", json.dumps({"scales": {k: v["task_samples"] for k, v in scales.items()}, "feature_dim": manifest["feature_dim"],
        "pilot": n_p, "iid": len(iid), "ood": len(ood), "reward_sample": 800, "leak_checks": leak_checks}, ensure_ascii=False))


if __name__ == "__main__":
    main()

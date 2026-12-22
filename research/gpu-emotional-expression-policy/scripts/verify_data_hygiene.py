#!/usr/bin/env python3
"""Data hygiene checks: label stripping in teacher inputs, split leakage, PII-like patterns."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from scenario_schema import PRESETS

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RES = ROOT / "results"

def load(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]

def main():
    rows = load(DATA / "scenarios_all.jsonl")
    out = {}
    fam = defaultdict(set); seq = defaultdict(set)
    for r in rows:
        fam[r["family_id"]].add(r["split"])
        if r.get("sequence_id"):
            seq[r["sequence_id"]].add(r["split"])
    out["rows"] = len(rows)
    out["families_crossing_splits"] = sum(1 for v in fam.values() if len(v) > 1)
    out["sequences_crossing_splits"] = sum(1 for v in seq.values() if len(v) > 1)
    # Teacher input label stripping
    forbidden_keys = {"acceptable_presets", "ideal_presets", "ideal_nuance_presets", "forbidden_presets", "expected_emotion", "expected_target", "expected_mode", "expected_continuity", "labels", "notes", "abstain_expected", "expected_abstain", "expected_intensity"}
    teacher_files = ["teacher_inputs_pilot.jsonl", "teacher_inputs_gold.jsonl", "teacher_inputs_expanded.jsonl", "teacher_inputs_expanded300.jsonl", "teacher_inputs_sarashina80.jsonl"]
    stripped = {}
    for fn in teacher_files:
        p = DATA / fn
        if not p.exists():
            continue
        leak = 0; n = 0; allowed_top = {"scenario_id", "activity", "situation", "user_utterance", "character_utterance", "recent_turns", "persona", "relationship", "runtime", "split", "category"}
        extra_keys = set()
        def walk(o):
            nonlocal leak
            if isinstance(o, dict):
                for k, v in o.items():
                    if k in forbidden_keys:
                        leak += 1
                    walk(v)
            elif isinstance(o, list):
                for x in o: walk(x)
        for r in load(p):
            n += 1
            extra_keys |= set(r.keys()) - allowed_top
            walk(r)
        stripped[fn] = {"rows": n, "label_key_leaks": leak, "extra_top_level_keys": sorted(extra_keys)}
    out["teacher_inputs"] = stripped
    # PII-like patterns in our synthetic data
    text = "\n".join((r.get("situation", "") + " " + r.get("user_utterance", "") + " " + r.get("character_utterance", "")) for r in rows)
    patterns = {
        "email": r"[\w.+-]+@[\w-]+\.[\w.-]+",
        "phone_like": r"(?<!\d)0\d{1,4}-\d{1,4}-\d{3,4}(?!\d)",
        "url": r"https?://\S+",
        "long_digits": r"(?<!\d)\d{10,}(?!\d)",
    }
    out["pii_pattern_hits"] = {k: len(re.findall(v, text)) for k, v in patterns.items()}
    out["preset_vocab_check"] = {
        "all_acceptable_in_18": all(p in PRESETS for r in rows for p in r["labels"]["acceptable_presets"]),
        "all_ideal_in_18": all(p in PRESETS for r in rows for p in r["labels"]["ideal_presets"]),
        "all_forbidden_in_18": all(p in PRESETS for r in rows for p in r["labels"]["forbidden_presets"]),
        "ideal_forbidden_overlap": sum(1 for r in rows if set(r["labels"]["ideal_presets"]) & set(r["labels"]["forbidden_presets"])),
    }
    # unique texts
    out["unique_text_triples"] = len({(r["user_utterance"], r["character_utterance"], r["situation"]) for r in rows})
    out["note"] = "All scenarios are synthetic; PII pattern hits are expected to be zero. Teacher inputs are label-free."
    (RES / "data_hygiene.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()

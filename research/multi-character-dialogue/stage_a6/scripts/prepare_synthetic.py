#!/usr/bin/env python3
"""Convert existing synthetic Stage A2 dialogue data into A6 next-utterance format (condition B)."""
from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESEARCH = ROOT.parent
A2_TRAIN = RESEARCH / "stage_a2" / "data" / "a2_dataset" / "train.jsonl"
A2_DEV = RESEARCH / "stage_a2" / "data" / "a2_dataset" / "dev.jsonl"
OUT = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\dataset")


def convert(path: Path, split: str):
    out = []
    if not path.exists():
        return out
    for ln, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        dialogue = d.get("dialogue") or []
        ctx = d.get("context") or {}
        if len(dialogue) < 3:
            continue
        game = ctx.get("scenario_ja") or ctx.get("scenario") or "日常雑談"
        genre = ctx.get("genre") or "casual"
        for i in range(2, len(dialogue)):
            prev = [{"speaker": ("G" if s == "A" else "P"), "text": t, "gap_ms": None, "role": "不明"}
                    for s, t in dialogue[max(0, i - 6):i]]
            sp, target = dialogue[i]
            out.append({
                "id": f"syn:{split}:{d.get('id', ln)}:{i}",
                "source": "stage_a2_a2_dataset",
                "split": "train" if split == "train" else "val",
                "video_id": f"syn_{split}_{d.get('context_id', ln)}",
                "game_title": str(game), "genre": str(genre), "group_key": f"syn:{game}",
                "input": {
                    "game_title": str(game), "genre": str(genre), "prev": prev,
                    "screen": {"hud_text": "", "scene_cut_near": False, "motion_1s": None, "brightness": None},
                    "next_speaker_hint": ("G" if sp == "A" else "P"),
                },
                "target": {"speaker": ("G" if sp == "A" else "P"), "text": target, "gap_before_ms": None,
                           "display_duration_ms": None, "role": "不明", "emotion": "unknown"},
                "labels": {"role": "不明", "emotion": "unknown", "topic_shift": False, "laugh": False,
                           "future_leak_risk": False, "hud_grounded": False, "ocr_conf": 1.0},
            })
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261223)
    train = convert(A2_TRAIN, "train")
    val = convert(A2_DEV, "val")
    rng.shuffle(train)
    rng.shuffle(val)
    for name, rows in [("synthetic_train.jsonl", train), ("synthetic_val.jsonl", val)]:
        with (OUT / name).open("w", encoding="utf-8") as f:
            for r in rows[:12000]:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps({"train": len(train), "val": len(val), "written_train": min(12000, len(train))}))


if __name__ == "__main__":
    main()

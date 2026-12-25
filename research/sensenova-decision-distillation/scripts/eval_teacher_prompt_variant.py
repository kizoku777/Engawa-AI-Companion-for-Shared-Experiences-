#!/usr/bin/env python3
"""Small val-only prompt-design check: explicit Engawa positive/negative criteria for speak_worthiness."""
from __future__ import annotations
import argparse, base64, json, os, resource, sys, time
from pathlib import Path
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
sys.path.insert(0, "/content/SenseNova-Decision")
try:
    import fla
    if not hasattr(fla, "__version__"): fla.__version__ = "0.6.2"
except Exception:
    pass
import torch
from sensenova_decision import load_model
sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_teacher import SPEAK_CRITERIA, SCENE_CRITERIA, FOCUS_INSTRUCTION, SYSTEM_STATE, parse_result
import eval_metrics as M

VARIANT_INSTRUCTION = (
    "This is a screen observed by a companion app. Judge whether proactive spoken commentary is worthy right now. "
    "Speak-worthy scenes: active game combat/action, game menu or RPG dialogue with quest text, video/anime with dialogue "
    "subtitles, SNS post with text/image, web article with readable content. Abstain/silent scenes: static idle screen, "
    "monotonous pan or scrolling with no new event, blinking/flashing UI loop, DRM/black screen, blurry/unreadable screen. "
    "Score 0 (definitely silent) to 9 (clearly speak-worthy)."
)


def make_payload(jpeg_bytes):
    return {"state": SYSTEM_STATE,
            "images": ["data:image/jpeg;base64," + base64.b64encode(jpeg_bytes).decode("ascii")],
            "questions": {
                "speak": {"type": "score", "instructions": VARIANT_INSTRUCTION, "criteria": SPEAK_CRITERIA},
                "scene": {"type": "choice", "instructions": "Which scene type best describes the current screen?", "criteria": SCENE_CRITERIA},
                "focus": {"type": "bbox", "image": 0, "instructions": FOCUS_INSTRUCTION}}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/content/sensenova_data")
    ap.add_argument("--out", default="/content/sensenova_out/teacher_prompt_variant_val.jsonl")
    ap.add_argument("--per-cat", type=int, default=3)
    args = ap.parse_args()
    recs = [json.loads(l) for l in (Path(args.data) / "dataset_manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    # val only; take first N sources (frames) per category deterministically
    todo = []
    for cat in sorted({r["category"] for r in recs}):
        # one first frame per val source session (3 val sources per category)
        todo += [r for r in recs if r["split"] == "val" and r["category"] == cat and r["frame_idx"] == 0][: args.per_cat]
    print("VARIANT_TODO", len(todo), flush=True)
    model = load_model("/content/models/SenseNova-Decision-4B", device="cuda")
    if torch.cuda.get_device_capability(0)[0] < 8:
        model.model.to(dtype=torch.float16)
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        t0 = time.time()
        for i, r in enumerate(todo):
            jpeg = (Path(args.data) / r["image_rel"]).read_bytes()
            ts = time.time(); res = model.predict(make_payload(jpeg)); dt = time.time() - ts
            p = parse_result(res)
            row = {"id": r["id"], "split": "val", "category": r["category"], "latency_s": round(dt, 4), **p}
            f.write(json.dumps(row, ensure_ascii=False) + "\n"); f.flush()
            if i == 0 or (i + 1) % 10 == 0:
                print("PROGRESS", i + 1, "/", len(todo), r["id"], round(p["speak"], 3), p["scene"], round(dt, 2), flush=True)
    print("VARIANT_DONE", round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()

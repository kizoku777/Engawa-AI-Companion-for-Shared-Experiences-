#!/usr/bin/env python3
"""Phase 8: run base/adapted Qwen commentary over simulated unseen-game events."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a6_gpu_job as J  # noqa: E402


def load_model(base, adapter=None, load_4bit=False):
    lm = J.LoadedModel(base, load_4bit=load_4bit)
    if adapter:
        from peft import PeftModel
        lm.model = PeftModel.from_pretrained(lm.model, adapter)
        lm.model.eval()
        J.log("adapter_loaded", adapter=adapter)
    return lm


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--events", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Qwen/Qwen3-1.7B")
    ap.add_argument("--adapter", default="")
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--max-events", type=int, default=0)
    ap.add_argument("--max-new-tokens", type=int, default=36)
    args = ap.parse_args()
    events = [json.loads(x) for x in Path(args.events).read_text(encoding="utf-8").splitlines() if x.strip()]
    if args.max_events:
        events = events[: args.max_events]
    lm = load_model(args.model, args.adapter or None, args.load_4bit)
    pb = J.PromptBuilder(lm.tok)
    history = []
    rows = []
    t0 = time.time()
    for ev in events:
        rec = {
            "input": {
                "game_title": "灯台島の開拓（自作未学習シミュレータ）", "genre": "management_simulation",
                "prev": history[-5:],
                "screen": {"hud_text": ev["hud"], "scene_cut_near": ev["kind"] in ("threat", "weather")},
                "next_speaker_hint": ev["speaker_hint"],
            },
            "target": {"text": ""},
        }
        prompt = (
            f"現在のゲームイベント: {ev['event']}\n"
            "このイベントに対する短い実況/掛け合いを1発言だけ出力:"
        )
        # Use a compact custom user message plus shared system prompt
        messages = [{"role": "system", "content": J.PROMPT_SYSTEM},
                    {"role": "user", "content": J.build_user(rec) + "\n" + prompt}]
        try:
            text_prompt = lm.tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        except TypeError:
            text_prompt = lm.tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        enc = lm.tok(text_prompt, return_tensors="pt", add_special_tokens=False)
        enc = {k: v.to(next(lm.model.parameters()).device) for k, v in enc.items()}
        ts = time.time()
        with torch.no_grad(), torch.amp.autocast("cuda", dtype=lm.dtype, enabled=torch.cuda.is_available()):
            gen = lm.model.generate(**enc, max_new_tokens=args.max_new_tokens, do_sample=False,
                                    pad_token_id=lm.tok.pad_token_id, eos_token_id=lm.tok.eos_token_id)
        dt = time.time() - ts
        new_ids = gen[0][enc["input_ids"].shape[1]:]
        text = lm.tok.decode(new_ids, skip_special_tokens=True).strip()
        row = {"index": ev["index"], "t_ms": ev["t_ms"], "event": ev["event"], "hud": ev["hud"],
               "speaker_hint": ev["speaker_hint"], "generated": text, "latency_s": round(dt, 4),
               "output_tokens": int(len(new_ids))}
        rows.append(row)
        history.append({"speaker": ev["speaker_hint"], "text": text, "gap_ms": int(ev["t_ms"] - (events[ev["index"] - 1]["t_ms"] if ev["index"] > 0 else 0)), "role": "生成"})
        if len(rows) % 10 == 0:
            J.log("sim_progress", done=len(rows), total=len(events), elapsed=round(time.time() - t0, 1))
    out = {"model": args.model, "adapter": args.adapter, "events": len(rows),
           "seconds": round(time.time() - t0, 1), "rows": rows}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(json.dumps({"written": len(rows), "seconds": round(time.time() - t0, 1)}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Independent-style LLM judge for Stage A6 generations (NOT human evaluation)."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import torch

RUBRIC = [
    ("natural", 15, "自然な日本語表現"),
    ("banter", 25, "掛け合い（ボケ・ツッコミ・反応の噛み合い）"),
    ("tempo", 20, "会話のテンポ（短さ・間・読みやすさ）"),
    ("humor", 20, "ユーモアと意外性"),
    ("grounding", 15, "ゲーム画面・文脈との整合（画面にない断定をしない）"),
    ("topic", 5, "話題展開（自然な雑談/実況への復帰）"),
]
SYS = ("あなたは独立したゲーム実況の品質評価者である。与えられた文脈と候補発言だけを見て、"
       "6観点をそれぞれ0〜10点で厳しく採点する。人間の評価ではなく代理評価であり、甘くしない。"
       "必ずJSONのみを出力: {\"natural\":n,\"banter\":n,\"tempo\":n,\"humor\":n,\"grounding\":n,\"topic\":n}。各nは0..10の整数。")


def build_user(rec: dict) -> str:
    inp = rec.get("input") or {}
    prev = inp.get("prev") or []
    lines = [f"{p.get('speaker', '?')}: {p.get('text', '')}" for p in prev[-6:]]
    hud = ((inp.get("screen") or {}).get("hud_text") or "").strip()
    return (
        f"[ゲーム] {inp.get('game_title', '')} ({inp.get('genre', '')})\n"
        f"[画面の手がかり] {hud[:300] if hud else '（なし）'}\n"
        f"[直前の発話]\n" + ("\n".join(lines) if lines else "（なし）") + "\n"
        f"[次に話す話者] {inp.get('next_speaker_hint', '')}\n"
        f"[候補発言] {rec.get('generated', '')}\n"
        "上記を6観点で0-10点採点し、JSONのみ出力せよ。"
    )


def parse_scores(text: str):
    if not text:
        return None
    m = re.search(r"\{[^{}]*\}", text)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except Exception:
        return None
    out = {}
    for k, _, _ in RUBRIC:
        v = d.get(k)
        if isinstance(v, (int, float)) and 0 <= v <= 10:
            out[k] = float(v)
        elif isinstance(v, str) and v.isdigit() and 0 <= int(v) <= 10:
            out[k] = float(int(v))
        else:
            return None
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gen-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Qwen/Qwen2.5-3B-Instruct")
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--limit-per-cond", type=int, default=32)
    ap.add_argument("--max-new-tokens", type=int, default=70)
    args = ap.parse_args()
    from transformers import AutoModelForCausalLM, AutoTokenizer
    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    kwargs = {"torch_dtype": torch.bfloat16 if (torch.cuda.is_available() and torch.cuda.get_device_capability(0)[0] >= 8) else torch.float16,
              "trust_remote_code": True}
    if args.load_4bit:
        from transformers import BitsAndBytesConfig
        kwargs["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                                           bnb_4bit_compute_dtype=torch.float16,
                                                           bnb_4bit_use_double_quant=True)
        kwargs["device_map"] = "auto"
    model = AutoModelForCausalLM.from_pretrained(args.model, **kwargs)
    if not args.load_4bit:
        model.to("cuda")
    model.eval()
    device = next(model.parameters()).device
    print(json.dumps({"judge_model": args.model, "cuda": torch.cuda.is_available(),
                      "device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu",
                      "load_s": round(time.time() - t0, 1)}), flush=True)
    out = []
    for f in sorted(Path(args.gen_dir).glob("generations_*.jsonl")):
        cond = f.stem.replace("generations_", "")
        rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()][: args.limit_per_cond]
        for i, rec in enumerate(rows):
            messages = [{"role": "system", "content": SYS}, {"role": "user", "content": build_user(rec)}]
            try:
                prompt = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                                 enable_thinking=False)
            except TypeError:
                prompt = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            enc = tok(prompt, return_tensors="pt", add_special_tokens=False)
            enc = {k: v.to(device) for k, v in enc.items()}
            with torch.no_grad(), torch.amp.autocast("cuda", dtype=torch.float16 if not args.load_4bit and torch.cuda.get_device_capability(0)[0] < 8 else (torch.bfloat16 if torch.cuda.is_available() and torch.cuda.get_device_capability(0)[0] >= 8 else torch.float16), enabled=torch.cuda.is_available()):
                gen = model.generate(**enc, max_new_tokens=args.max_new_tokens, do_sample=False,
                                     pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id)
            raw = tok.decode(gen[0][enc["input_ids"].shape[1]:], skip_special_tokens=True).strip()
            scores = parse_scores(raw)
            total = None
            if scores:
                total = round(sum(scores[k] / 10.0 * w for k, w, _ in RUBRIC), 2)
                # scale to 100 points (already weighted sum of 0..10 * weight -> 0..100)
            out.append({"condition": cond, "id": rec.get("id"), "scores": scores, "total": total, "raw": raw[:500]})
            if (i + 1) % 10 == 0:
                print(json.dumps({"cond": cond, "done": i + 1, "n": len(rows)}), flush=True)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
    print(json.dumps({"written": len(out), "seconds": round(time.time() - t0, 1)}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

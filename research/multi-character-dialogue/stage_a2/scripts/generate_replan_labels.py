#!/usr/bin/env python3
"""Generate teacher-labelled lookahead replanning decisions on rendered mock game transitions.
Qwen3-8B (same open-weight teacher) receives previous state, new event/state, change features,
user interrupt flag and a previous lookahead draft; outputs JSON replan action. Used to
re-distill the A2 replanning student for commentary scheme E."""
from __future__ import annotations
import argparse, json, random, re, sys, time
from pathlib import Path
from game_env import make_episode, render_frame, perceive_frame, parse_hud

GENRES = ["action", "strategy", "exploration", "puzzle", "narrative", "unpredictable"]
ACTIONS = ["KEEP_ALL", "PARTIAL_DISCARD", "REGENERATE_NOW", "WAIT"]
SYSTEM = "あなたは日本語ゲーム実況の先読み再計画を担当する制御モデルです。指定JSONのみ出力します。"
PROMPT = """実況の先読み発話を保持するか再生成するかを判断してください。
前の画面状態: event={prev_event} hp={prev_hp} score={prev_score} tension={prev_tension} desc={prev_desc}
新しい出来事: event={event} hp={hp} score={score} tension={tension} desc={desc}
変化: hp_delta={hp_delta} score_delta={score_delta} tension_delta={tension_delta} surprise={surprise} critical={critical} user_interrupt={user_interrupt} screen_change={screen_change}
先読み中の発言案: 「{draft}」
判断基準: 画面の意味が大きく変わった/割り込み/重要な失敗や勝利→REGENERATE_NOW。話題の一部だけ古くなった→PARTIAL_DISCARD。大きな変化がなく余韻を続けるべき→KEEP_ALL。静かでまだ話すべきでない→WAIT。
出力は次のJSONのみ: {{"action":"KEEP_ALL|PARTIAL_DISCARD|REGENERATE_NOW|WAIT","reason":"短い理由"}}"""


def parse_action(text: str):
    t = text.strip()
    i, j = t.find("{"), t.rfind("}")
    frag = t[i:j + 1] if i >= 0 and j > i else t
    for cand in (frag, re.sub(r"([\{,])\s*([A-Za-z_]+)\s*:", r'\1"\2":', frag).replace("'", '"')):
        try:
            obj = json.loads(cand)
            a = str(obj.get("action", "")).upper()
            for act in ACTIONS:
                if act in a: return act, str(obj.get("reason", ""))[:160]
        except Exception:
            pass
    for act in ACTIONS:
        if act in t.upper(): return act, ""
    return None, None


def build_records(seeds_per_genre=8):
    records = []
    for genre in GENRES:
        for seed in range(1, seeds_per_genre + 1):
            ep = make_episode(genre, seed=seed * 13 + len(genre), duration=180.0, n_events=13)
            rng = random.Random(seed * 73 + len(genre))
            prev_perceived = None
            for i in range(1, len(ep.events)):
                a, b = ep.events[i - 1], ep.events[i]
                user_interrupt = (i % 5 == 0)
                hp_delta = b.state["hp"] - a.state["hp"]; score_delta = b.state["score"] - a.state["score"]
                tension_delta = b.tension - a.tension
                draft = f"{a.description_ja} 次はどうなるかな！"
                # rendered-screen perception condition features
                paused = False
                prompt = PROMPT.format(prev_event=a.event, prev_hp=a.state["hp"], prev_score=a.state["score"], prev_tension=a.state["tension"],
                                       prev_desc=a.description_ja, event=b.event, hp=b.state["hp"], score=b.state["score"],
                                       tension=b.tension, desc=b.description_ja, hp_delta=hp_delta, score_delta=score_delta,
                                       tension_delta=tension_delta, surprise=b.surprise, critical=str(b.critical).lower(),
                                       user_interrupt=str(user_interrupt).lower(), screen_change=str(b.critical or b.surprise > 0.7 or user_interrupt).lower(),
                                       draft=draft)
                records.append({"id": f"rp_{genre}_{seed}_{i}", "group_key": f"{genre}_{seed}", "genre": genre, "seed": seed, "step": i,
                                "prev": {"event": a.event, "hp": a.state["hp"], "score": a.state["score"], "tension": a.state["tension"], "desc": a.description_ja},
                                "new": {"event": b.event, "hp": b.state["hp"], "score": b.state["score"], "tension": b.state["tension"], "desc": b.description_ja,
                                        "surprise": b.surprise, "critical": bool(b.critical)},
                                "features": {"hp_delta": hp_delta, "score_delta": score_delta, "tension_delta": tension_delta, "surprise": b.surprise,
                                             "critical": float(b.critical), "user_interrupt": float(user_interrupt), "screen_change": float(b.critical or b.surprise > 0.7 or user_interrupt),
                                             "prev_hp": a.state["hp"], "prev_tension": a.state["tension"], "new_hp": b.state["hp"], "new_tension": b.tension},
                                "draft": draft, "prompt": prompt})
    return records


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Qwen/Qwen3-8B")
    ap.add_argument("--batch-size", type=int, default=24)
    ap.add_argument("--max-new-tokens", type=int, default=70)
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--seeds-per-genre", type=int, default=8)
    args = ap.parse_args()
    from transformers import AutoModelForCausalLM, AutoTokenizer
    import torch
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    recs = build_records(args.seeds_per_genre)
    done = set()
    if out.exists():
        for l in open(out, encoding="utf-8"):
            if l.strip():
                try: done.add(json.loads(l)["id"])
                except Exception: pass
    todo = [r for r in recs if r["id"] not in done]
    print("replan records total", len(recs), "todo", len(todo), flush=True)
    if not todo: return
    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tok.pad_token is None: tok.pad_token = tok.eos_token
    tok.padding_side = "left"
    kw = {"device_map": "auto", "trust_remote_code": True}
    if args.load_4bit:
        from transformers import BitsAndBytesConfig
        kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_quant_type="nf4")
    else:
        kw["torch_dtype"] = torch.bfloat16
    model = AutoModelForCausalLM.from_pretrained(args.model, **kw); model.eval()
    t0 = time.time(); ok = 0; tin = 0; tout = 0
    with open(out, "a", encoding="utf-8") as fout:
        for bi in range(0, len(todo), args.batch_size):
            batch = todo[bi:bi + args.batch_size]
            prompts = []
            for r in batch:
                msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": r["prompt"]}]
                try: prompts.append(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False))
                except TypeError: prompts.append(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True))
            inp = tok(prompts, return_tensors="pt", padding=True, truncation=True, max_length=900).to(model.device)
            with torch.no_grad():
                gen = model.generate(**inp, max_new_tokens=args.max_new_tokens, do_sample=False, pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id)
            new = gen[:, inp["input_ids"].shape[1]:]
            tin += int((inp["input_ids"] != tok.pad_token_id).sum().item()); tout += int((new != tok.pad_token_id).sum().item())
            texts = tok.batch_decode(new, skip_special_tokens=True)
            for r, raw in zip(batch, texts):
                act, reason = parse_action(raw)
                if act: ok += 1
                out_r = {k: v for k, v in r.items() if k != "prompt"}
                out_r.update({"teacher_model": args.model, "action": act, "reason": reason, "parse_ok": act is not None, "raw": raw[:300]})
                fout.write(json.dumps(out_r, ensure_ascii=False) + "\n")
            fout.flush()
            print("replan batch", bi // args.batch_size, "ok", ok, "elapsed", round(time.time() - t0, 1), flush=True)
    print("REPLAN_DONE", json.dumps({"n": len(todo), "parse_ok": ok, "tokens_in": tin, "tokens_out": tout, "seconds": round(time.time() - t0, 2)}), flush=True)


if __name__ == "__main__":
    main()

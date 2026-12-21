#!/usr/bin/env python3
"""Generate small auxiliary teacher datasets on GPU using the same open-weight teacher:
 - unseen heldout-persona/game dialogues (for A2-6 generalization check)
 - DialogLab-style turn-taking dialogues with non-alternating turns, backchannels, interrupts, timing_ms
 - plain no-persona baseline dialogues for TalkMatrix comparison A
Resumable JSONL."""
from __future__ import annotations
import argparse, json, random, re, time
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from generate_dialogues import parse_dialogue, SYSTEM, build_task

TURN_SCENES = [
    ("action", "横スクロールアクションのボス戦。ボスが天井から降りてきた。", "前回は同じボスに三連敗した。"),
    ("casual", "縁側でお茶を飲んでいる。", "先週一緒に桜を見に行った。"),
    ("exploration", "遺跡の奥で光る宝箱を見つけた。", "宝箱には靴下が入っているという内輪ネタがある。"),
    ("puzzle", "制限時間30秒のレーザーパズル。", "前に似た暗号を解いたことがある。"),
    ("narrative", "物語ゲームで仲間がスパイだと判明した。", "序盤の村で親切にしてくれた人物だった。"),
    ("strategy", "戦術ゲームで敵の奇襲を受けた。", "前回の奇襲は見事に成功した。"),
]
TURN_SYSTEM = "あなたは日本語の自然会話を生成する脚本家です。発話権の移動・相づち・割り込み・沈黙を自然に表現し、指定JSONのみを出力します。"
TURN_PROMPT = """場面: {world}
出来事: {event}
共有の記憶: {memory}
キャラクターA: 明るく好奇心旺盛、ツッコミもボケもできる。一人称は「俺」。
キャラクターB: 落ち着いて分析的、時々毒舌。一人称は「私」。
次のような発話権の動きを意図的に含む4〜7発話の掛け合いを生成してください:
- 同じ話者が続けて話す（A→B→B→A など）
- 短い相づちだけの行（type=backchannel）を少し混ぜる
- 必要なら割り込み（type=interrupt）を1回入れる
- ところどころに短い「間」(timing_ms: 100〜400msの短い掛け合い、または感情的な場面では800〜1500ms)
- 最後は自然に会話を終える行（type=silence_end）でもよい
出力は必ず次のJSONのみ:
{{"turns":[{{"speaker":"A","text":"...","type":"main","reply_to":null,"timing_ms":250,"emotion":"excited"}}, ...]}}
speakerは"A"か"B"のみ。1行40文字以内。説明やメタ発言は禁止。"""
NOPERSONA_SCENES = [
    ("casual", "休日の昼下がり、縁側でお茶を飲みながら二人が雑談している。", "特に大きな出来事はない。"),
    ("game_action", "アクションゲームで、ボスが天井から飛び降りてきた。", "HPは残り3割。"),
    ("game_puzzle", "制限時間30秒のパズルを解いている。", "最後の鏡を回した。"),
    ("game_exploration", "探索ゲームで光る宝箱を見つけた。", "宝箱がゆっくり開いた。"),
]
NOPERSONA_PROMPT = """次の場面で、二人のキャラクターAとBの短い日本語の掛け合いを生成してください。人格や関係性の指定はありません。条件: 4〜5行、1行40文字以内、自然な会話。出力は必ず次のJSONのみ: {{"lines":[["A","..."],["B","..."],...]}}
場面: {world}
出来事: {event}"""


def parse_turns(text: str):
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t); t = re.sub(r"\s*```$", "", t)
    i, j = t.find("{"), t.rfind("}")
    frag = t[i:j + 1] if i >= 0 and j > i else t
    for cand in (frag, re.sub(r",\s*([}\]])", r"\1", frag)):
        try:
            obj = json.loads(cand)
            turns = obj.get("turns")
            if not isinstance(turns, list) or not (2 <= len(turns) <= 10): continue
            out = []
            for idx, x in enumerate(turns):
                if not isinstance(x, dict): continue
                sp = x.get("speaker"); tx = str(x.get("text", "")).strip()
                if sp not in ("A", "B") or not tx: continue
                rt = x.get("reply_to")
                try: rt = int(rt) if rt is not None else None
                except Exception: rt = None
                try: tm = int(x.get("timing_ms", 250))
                except Exception: tm = 250
                tm = max(100, min(2000, tm))
                out.append({"speaker": sp, "text": tx[:120], "type": str(x.get("type", "main"))[:20], "reply_to": rt, "timing_ms": tm,
                            "emotion": str(x.get("emotion", "neutral"))[:20]})
            if len(out) >= 2: return out
        except Exception:
            pass
    return None


def batch_gen(tok, model, prompts, max_new_tokens, temp=0.85):
    chats = []
    for sys_p, user_p in prompts:
        msgs = [{"role": "system", "content": sys_p}, {"role": "user", "content": user_p}]
        try: chats.append(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False))
        except TypeError: chats.append(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True))
    inp = tok(chats, return_tensors="pt", padding=True, truncation=True, max_length=1300).to(model.device)
    with torch.no_grad():
        gen = model.generate(**inp, max_new_tokens=max_new_tokens, do_sample=True, temperature=temp, top_p=0.95, repetition_penalty=1.03,
                             pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id)
    new = gen[:, inp["input_ids"].shape[1]:]
    tin = int((inp["input_ids"] != tok.pad_token_id).sum().item()); tout = int((new != tok.pad_token_id).sum().item())
    return tok.batch_decode(new, skip_special_tokens=True), tin, tout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-8B")
    ap.add_argument("--out-dir", default="/content")
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--unseen-n", type=int, default=360)
    ap.add_argument("--turns-n", type=int, default=90)
    ap.add_argument("--nopersona-n", type=int, default=32)
    ap.add_argument("--batch-size", type=int, default=24)
    ap.add_argument("--skip-unseen", action="store_true")
    args = ap.parse_args()
    out_dir = Path(args.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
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
    t0 = time.time()
    metrics = {"model": args.model, "load_4bit": args.load_4bit, "sections": {}}
    # 1) unseen heldout persona/game dialogues
    if not args.skip_unseen:
        out = out_dir / "gen_unseen.jsonl"; done = set()
        if out.exists():
            for l in open(out, encoding="utf-8"):
                if l.strip():
                    try: done.add(json.loads(l)["id"])
                    except Exception: pass
        todo = [i for i in range(args.unseen_n) if f"unseen_t{i:08d}" not in done]
        u_tin = 0; u_tout = 0
        with open(out, "a", encoding="utf-8") as fout:
            for bi in range(0, len(todo), args.batch_size):
                idxs = todo[bi:bi + args.batch_size]
                tasks = [build_task(i, heldout=True) for i in idxs]
                prompts = []
                for t in tasks:
                    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": t["prompt"]}]
                    try: prompts.append(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False))
                    except TypeError: prompts.append(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True))
                inp = tok(prompts, return_tensors="pt", padding=True, truncation=True, max_length=1200).to(model.device)
                with torch.no_grad():
                    gen = model.generate(**inp, max_new_tokens=190, do_sample=True, temperature=0.85, top_p=0.95, repetition_penalty=1.03,
                                         pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id)
                new = gen[:, inp["input_ids"].shape[1]:]; texts = tok.batch_decode(new, skip_special_tokens=True)
                for k, (task, raw) in enumerate(zip(tasks, texts)):
                    try:
                        parsed = parse_dialogue(raw); ok = True; err = None
                    except Exception as e:
                        parsed = None; ok = False; err = str(e)[:150]
                    ti = int((inp["input_ids"][k] != tok.pad_token_id).sum()); to = int((new[k] != tok.pad_token_id).sum())
                    u_tin += ti; u_tout += to
                    rec = {"id": task["id"], "task_idx": task["task_idx"], "variant": task["variant"], "condition": task["condition"],
                           "bad_style": task["bad_style"], "heldout": True, "model": args.model, "context": task["context"],
                           "raw": raw, "parsed": parsed, "parse_ok": ok, "error": err,
                           "tokens_in": ti, "tokens_out": to}
                    fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fout.flush()
        metrics["sections"]["unseen"] = {"tokens_in": u_tin, "tokens_out": u_tout, "n_requested": args.unseen_n}
        print("UNSEEN_DONE", out, flush=True)
    # 2) DialogLab-style turn-taking dataset
    out = out_dir / "gen_turntaking.jsonl"; done = set()
    if out.exists():
        for l in open(out, encoding="utf-8"):
            if l.strip():
                try: done.add(json.loads(l)["id"])
                except Exception: pass
    todo = [i for i in range(args.turns_n) if f"tt{i:05d}" not in done]
    t_tin = 0; t_tout = 0
    with open(out, "a", encoding="utf-8") as fout:
        for bi in range(0, len(todo), args.batch_size):
            idxs = todo[bi:bi + args.batch_size]
            prompts = []
            for i in idxs:
                rng = random.Random(1000 + i)
                world, event, memory = TURN_SCENES[i % len(TURN_SCENES)]
                user = TURN_PROMPT.format(world=world, event=event, memory=memory)
                if i % 5 == 4:
                    user += "\n追加条件: 会話の途中でユーザーが「今のキャラ誰？」と話しかけてくる想定で、どちらかが自然に短く答える行を1行入れてください（speakerはAかBのまま、type=main）。"
                prompts.append((TURN_SYSTEM, user))
            texts, tin, tout = batch_gen(tok, model, prompts, 420)
            t_tin += tin; t_tout += tout
            for i, raw in zip(idxs, texts):
                turns = parse_turns(raw)
                rng = random.Random(1000 + i)
                world, event, memory = TURN_SCENES[i % len(TURN_SCENES)]
                rec = {"id": f"tt{i:05d}", "genre": TURN_SCENES[i % len(TURN_SCENES)][0], "scenario_idx": i % len(TURN_SCENES),
                       "world": world, "event": event, "memory": memory, "model": args.model, "raw": raw,
                       "turns": turns, "parse_ok": turns is not None,
                       "pattern": "".join(t["speaker"] for t in turns) if turns else None}
                fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fout.flush()
    metrics["sections"]["turntaking"] = {"tokens_in": t_tin, "tokens_out": t_tout, "n_requested": args.turns_n}
    print("TURNS_DONE", out, flush=True)
    # 3) no-persona baseline dialogues
    out = out_dir / "gen_nopersona.jsonl"; done = set()
    if out.exists():
        for l in open(out, encoding="utf-8"):
            if l.strip():
                try: done.add(json.loads(l)["id"])
                except Exception: pass
    todo = [i for i in range(args.nopersona_n) if f"np{i:04d}" not in done]
    n_tin = 0; n_tout = 0
    with open(out, "a", encoding="utf-8") as fout:
        for bi in range(0, len(todo), args.batch_size):
            idxs = todo[bi:bi + args.batch_size]
            prompts = []
            for i in idxs:
                scene, world, event = NOPERSONA_SCENES[i % len(NOPERSONA_SCENES)]
                prompts.append((SYSTEM, NOPERSONA_PROMPT.format(world=world, event=event)))
            texts, tin, tout = batch_gen(tok, model, prompts, 150)
            n_tin += tin; n_tout += tout
            for i, raw in zip(idxs, texts):
                try: parsed = parse_dialogue(raw); ok = True
                except Exception: parsed = None; ok = False
                scene, world, event = NOPERSONA_SCENES[i % len(NOPERSONA_SCENES)]
                fout.write(json.dumps({"id": f"np{i:04d}", "scenario": scene, "world": world, "event": event, "model": args.model,
                                       "parsed": parsed, "parse_ok": ok, "raw": raw}, ensure_ascii=False) + "\n")
            fout.flush()
    metrics["sections"]["nopersona"] = {"tokens_in": n_tin, "tokens_out": n_tout, "n_requested": args.nopersona_n}
    metrics["elapsed_seconds"] = round(time.time() - t0, 1)
    (out_dir / "gen_extras_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("NOPERSONA_DONE", out, "elapsed", round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()

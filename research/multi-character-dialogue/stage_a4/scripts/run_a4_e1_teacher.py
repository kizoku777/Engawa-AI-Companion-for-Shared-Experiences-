#!/usr/bin/env python3
"""A4-E1: fresh-context dialogue quality experiment (C_normal vs D_A3 vs D_A4).
Teacher: Qwen/Qwen3-8B 4-bit on Colab L4. No paid API.
"""
from __future__ import annotations
import argparse, json, os, sys, time
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, "/content")
try:
    stage_a3 = (HERE.parents[1] if len(HERE.parents) > 1 else HERE) / "stage_a3" / "scripts"
except Exception:
    stage_a3 = Path("/content")
if stage_a3.exists(): sys.path.insert(0, str(stage_a3))
import a3_engine as E
from a3_contexts import make_contexts, context_split
import a4_engine as A4


class Teacher:
    def __init__(self, model="Qwen/Qwen3-8B", load_4bit=True):
        self.tok = AutoTokenizer.from_pretrained(model, trust_remote_code=True)
        if self.tok.pad_token is None: self.tok.pad_token = self.tok.eos_token
        self.tok.padding_side = "left"
        kw = {"device_map": "auto", "trust_remote_code": True}
        if load_4bit:
            from transformers import BitsAndBytesConfig
            kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=(torch.bfloat16 if torch.cuda.get_device_capability()[0] >= 8 else torch.float16), bnb_4bit_quant_type="nf4")
        self.model = AutoModelForCausalLM.from_pretrained(model, **kw); self.model.eval()

    def generate(self, prompts, max_new_tokens=460, temperature=0.85, top_p=0.95, batch_size=4):
        out = []
        for bi in range(0, len(prompts), batch_size):
            batch = prompts[bi:bi + batch_size]
            chats = []
            for p in batch:
                msgs = [{"role": "system", "content": E.SYSTEM_PROMPT}, {"role": "user", "content": p}]
                try: chats.append(self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False))
                except TypeError: chats.append(self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True))
            inp = self.tok(chats, return_tensors="pt", padding=True, truncation=True, max_length=1500).to(self.model.device)
            t0 = time.time()
            with torch.no_grad():
                gen = self.model.generate(**inp, max_new_tokens=max_new_tokens, do_sample=True, temperature=temperature, top_p=top_p,
                                          repetition_penalty=1.07, pad_token_id=self.tok.pad_token_id, eos_token_id=self.tok.eos_token_id)
            dt = time.time() - t0
            new = gen[:, inp["input_ids"].shape[1]:]
            texts = self.tok.batch_decode(new, skip_special_tokens=True)
            for k, raw in enumerate(texts):
                tin = int((inp["input_ids"][k] != self.tok.pad_token_id).sum().item())
                tout = int((new[k] != self.tok.pad_token_id).sum().item())
                out.append({"raw": raw, "tokens_in": tin, "tokens_out": tout, "seconds": round(dt / len(batch), 3)})
        return out


def state_from_ctx(ctx, cls):
    st = cls(ctx["context_id"], ctx["persona_a"], ctx["persona_b"], ctx["scene"],
             relationship_init=ctx["relationship_init"], memories=ctx["memories"])
    st.screen_state = {**st.screen_state, **ctx["events"][0], "summary": ctx["scene"]["world"], "event_desc": ctx["events"][0]["description"], "topic": ctx["scene"].get("topic", ctx["scenario"])}
    st.recent_screen_changes.append({"event": ctx["events"][0]["event"], "desc": ctx["events"][0]["description"], "time_ms": 0})
    st.current_topic = ctx["scene"].get("topic", ctx["scenario"])
    return st


def build_normal_prompt(ctx, ev, n_events=4, user_text=None):
    return "\n".join([
        f"キャラクターA: {ctx['persona_a']}", f"キャラクターB: {ctx['persona_b']}",
        f"場面: {ctx['scene']['world']}", f"現在の画面: {json.dumps(ev, ensure_ascii=False)}",
        (f"ユーザーの最新発言: {user_text}" if user_text else "ユーザーの最新発言: なし"),
        f"この場面でキャラクターAとBの短い掛け合いを最大{n_events}発言生成してください。未来の出来事は捏造しない。説明やメタ発言は禁止。",
        "出力は次の構造のJSONオブジェクトのみ（例文なし）: {\"events\":[{\"speaker\":\"<AまたはB>\",\"kind\":\"<kind>\",\"text\":\"<日本語の発言>\",\"emotion\":\"<emotion>\",\"stance\":\"<stance>\",\"reply_to\":<整数|\"user\"|null>,\"timing_ms\":<整数|null>,\"memory_ids\":[],\"validity_condition\":\"<条件>\"}]}",
    ])


def append_record(path: Path, rec):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush(); os.fsync(f.fileno())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Qwen/Qwen3-8B")
    ap.add_argument("--n-ctx", type=int, default=12)
    ap.add_argument("--offset", type=int, default=200)
    ap.add_argument("--max-new-tokens", type=int, default=480)
    ap.add_argument("--load-4bit", action="store_true")
    args = ap.parse_args()
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists(): out.unlink()
    t0 = time.time()
    teacher = Teacher(args.model, args.load_4bit)
    load_s = round(time.time() - t0, 1)
    print("A4_E1_MODEL_READY", load_s, flush=True)
    ctxs = make_contexts(args.n_ctx, offset=args.offset)
    methods = ["C_normal", "D_A3", "D_A4"]
    user_texts_cycle = ["それ、今どういうこと？", "今のキャラ誰？", "次はどうするの？"]
    summary = {"load_seconds": load_s, "methods": {}}
    for method in methods:
        if method == "D_A3":
            states = {c["context_id"]: state_from_ctx(c, E.A3DialogueState) for c in ctxs}
        elif method == "D_A4":
            states = {c["context_id"]: state_from_ctx(c, A4.A4DialogueState) for c in ctxs}
        else:
            states = {}
        mstats = {"records": 0, "tokens_in": 0, "tokens_out": 0, "seconds": 0.0}
        for turn in range(3):
            prompts = []; meta = []
            for i, ctx in enumerate(ctxs):
                cid = ctx["context_id"]; ev = ctx["events"][turn]
                user_text = None
                if turn > 0:
                    if method in ("D_A3", "D_A4"):
                        st = states[cid]
                        delta = st.ingest_screen_event(ev, time_ms=turn * 10000)
                        if i % 3 == 0:
                            user_text = user_texts_cycle[turn % 3]
                            st.add_user_message(user_text)
                            delta["user_interrupt"] = True
                        st.replan_after_screen_change(delta, replan_model=None, reason="event_change")
                        prompt = st.build_prompt(4)
                    else:
                        if i % 3 == 0: user_text = user_texts_cycle[turn % 3]
                        prompt = build_normal_prompt(ctx, ev, 4, user_text)
                else:
                    if method == "C_normal":
                        prompt = build_normal_prompt(ctx, ev, 4, None)
                    else:
                        prompt = states[cid].build_prompt(4)
                prompts.append(prompt); meta.append((cid, user_text, ev))
            gen = teacher.generate(prompts, max_new_tokens=args.max_new_tokens, temperature=0.85, batch_size=min(4, len(prompts)))
            for (cid, user_text, ev), g in zip(meta, gen):
                events, pmeta = E.parse_events(g["raw"])
                rec = {"context_id": cid, "method": method, "turn": turn, "user_text": user_text,
                       "event": ev, "raw": g["raw"][:5000], "parsed": events, "parse_meta": pmeta,
                       "tokens_in": g["tokens_in"], "tokens_out": g["tokens_out"], "seconds": g["seconds"],
                       "split": context_split(cid)}
                if method in ("D_A3", "D_A4"):
                    st = states[cid]
                    acc = st.apply_generated(events, gen_id=turn + 1)
                    displayed = []
                    tnow = turn * 10000
                    for _ in range(2):
                        d = st.display_next(tnow + 300)
                        if d is None: break
                        displayed.append(d); tnow += 600
                    rec["accepted"] = acc; rec["displayed_this_turn"] = displayed
                    rec["undisplayed_after"] = st.undisplayed[:]
                    rec["state_stats"] = dict(st.stats)
                append_record(out, rec)
                mstats["records"] += 1; mstats["tokens_in"] += g["tokens_in"]; mstats["tokens_out"] += g["tokens_out"]; mstats["seconds"] += g["seconds"]
            print("A4_E1", method, "turn", turn, "done", round(mstats["seconds"], 1), flush=True)
        summary["methods"][method] = mstats
    summary["total_seconds"] = round(time.time() - t0, 1)
    Path(str(out).replace(".jsonl", ".summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A4_E1_TEACHER_DONE", json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

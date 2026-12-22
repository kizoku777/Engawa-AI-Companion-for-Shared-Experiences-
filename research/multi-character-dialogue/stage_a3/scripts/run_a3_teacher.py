#!/usr/bin/env python3
"""Stage A3 teacher jobs on Colab L4 (Qwen3-8B 4bit, Apache-2.0).
Tasks: continuous (A3 engine vs normal baseline), lookahead schemes A-G, long-term 180-day pairs,
good-vs-good preference candidate generation. Resumable JSONL files under --out-dir.
No paid API calls. All prompts contain no concrete example dialogue lines.
"""
from __future__ import annotations
import argparse, json, os, sys, time
from pathlib import Path
import numpy as np
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a3_engine as E
from a3_contexts import make_contexts, context_split


def load_jsonl(p):
    if not Path(p).exists(): return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


class Teacher:
    def __init__(self, model="Qwen/Qwen3-8B", load_4bit=True):
        self.name = model
        self.tok = AutoTokenizer.from_pretrained(model, trust_remote_code=True)
        if self.tok.pad_token is None: self.tok.pad_token = self.tok.eos_token
        self.tok.padding_side = "left"
        kw = {"device_map": "auto", "trust_remote_code": True}
        if load_4bit:
            from transformers import BitsAndBytesConfig
            kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_quant_type="nf4")
        else:
            kw["torch_dtype"] = torch.bfloat16
        self.model = AutoModelForCausalLM.from_pretrained(model, **kw)
        self.model.eval()

    def generate(self, prompts, max_new_tokens=320, temperature=0.85, top_p=0.95, batch_size=20):
        out = []
        for bi in range(0, len(prompts), batch_size):
            batch = prompts[bi:bi + batch_size]
            chats = []
            for p in batch:
                msgs = [{"role": "system", "content": E.SYSTEM_PROMPT}, {"role": "user", "content": p}]
                try: chats.append(self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False))
                except TypeError: chats.append(self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True))
            inp = self.tok(chats, return_tensors="pt", padding=True, truncation=True, max_length=1800).to(self.model.device)
            t0 = time.time()
            with torch.no_grad():
                gen = self.model.generate(**inp, max_new_tokens=max_new_tokens, do_sample=True, temperature=temperature, top_p=top_p,
                                          repetition_penalty=1.05, pad_token_id=self.tok.pad_token_id, eos_token_id=self.tok.eos_token_id)
            dt = time.time() - t0
            new = gen[:, inp["input_ids"].shape[1]:]
            texts = self.tok.batch_decode(new, skip_special_tokens=True)
            for k, raw in enumerate(texts):
                in_tok = int((inp["input_ids"][k] != self.tok.pad_token_id).sum().item())
                out_tok = int((new[k] != self.tok.pad_token_id).sum().item()) + (1 if new[k][-1].item() == self.tok.eos_token_id else 0)
                out.append({"raw": raw, "tokens_in": in_tok, "tokens_out": out_tok, "batch_seconds": round(dt / len(batch), 3)})
        return out


def state_from_ctx(ctx):
    st = E.A3DialogueState(ctx["context_id"], ctx["persona_a"], ctx["persona_b"], ctx["scene"],
                           relationship_init=ctx["relationship_init"], memories=ctx["memories"])
    # initial screen scene without recording a duplicate memory
    st.screen_state = {**st.screen_state, **ctx["events"][0], "summary": ctx["scene"]["world"], "event_desc": ctx["events"][0]["description"], "topic": ctx["scene"].get("topic", ctx["scenario"])}
    st.recent_screen_changes.append({"event": ctx["events"][0]["event"], "desc": ctx["events"][0]["description"], "time_ms": 0})
    st.current_topic = ctx["scene"].get("topic", ctx["scenario"])
    return st


def build_normal_prompt(ctx, ev, n_events=4, user_text=None):
    """C baseline: ordinary multi-character prompt without history/memory/undisplayed state."""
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


def task_continuous(teacher, out_dir: Path, n_ctx=16):
    out = out_dir / "continuous.jsonl"
    done_file = out_dir / "continuous.done"
    if done_file.exists():
        print("CONTINUOUS_SKIP_DONE", flush=True); return
    ctxs = make_contexts(n_ctx, offset=0)
    for method in ("C_normal", "D_continuous"):
        states = {c["context_id"]: state_from_ctx(c) for c in ctxs}
        hist = {c["context_id"]: {"events": [], "turns": []} for c in ctxs}
        for turn in range(3):
            prompts = []; meta = []
            for i, ctx in enumerate(ctxs):
                cid = ctx["context_id"]; st = states[cid]
                ev = ctx["events"][turn]
                user_text = None
                if turn > 0:
                    if method == "D_continuous":
                        delta = st.ingest_screen_event(ev, time_ms=turn * 10000)
                        if i % 3 == 0:
                            user_text = ["それ、今どういうこと？", "今のキャラ誰？", "次はどうするの？"][turn % 3]
                            st.add_user_message(user_text)
                            delta["user_interrupt"] = True
                        st.replan_after_screen_change(delta, replan_model=None, reason="event_change")
                        prompt = st.build_prompt(4)
                    else:
                        if i % 3 == 0: user_text = ["それ、今どういうこと？", "今のキャラ誰？", "次はどうするの？"][turn % 3]
                        prompt = build_normal_prompt(ctx, ev, 4, user_text)
                else:
                    prompt = st.build_prompt(4) if method == "D_continuous" else build_normal_prompt(ctx, ev, 4, None)
                prompts.append(prompt); meta.append((cid, user_text, ev))
            gen = teacher.generate(prompts, max_new_tokens=360, temperature=0.85, batch_size=min(16, len(prompts)))
            for (cid, user_text, ev), g in zip(meta, gen):
                events, pmeta = E.parse_events(g["raw"])
                rec = {"context_id": cid, "method": method, "turn": turn, "user_text": user_text,
                       "event": ev, "raw": g["raw"][:4000], "parsed": events, "parse_meta": pmeta,
                       "tokens_in": g["tokens_in"], "tokens_out": g["tokens_out"], "seconds": g["batch_seconds"]}
                if method == "D_continuous":
                    st = states[cid]
                    acc = st.apply_generated(events, gen_id=turn + 1)
                    displayed = []
                    tnow = turn * 10000
                    for _ in range(2):
                        d = st.display_next(tnow + 300); 
                        if d is None: break
                        displayed.append(d); tnow += 600
                    rec["accepted"] = acc; rec["displayed_this_turn"] = displayed
                    rec["undisplayed_after"] = st.undisplayed[:]
                    rec["state_stats"] = dict(st.stats); rec["relationship"] = st.relationship_dict()
                    hist[cid]["turns"].append({"turn": turn, "accepted": acc, "displayed": displayed})
                else:
                    hist[cid]["turns"].append({"turn": turn, "events": events})
                append_record(out, {**rec, "split": context_split(cid)})
            print("CONTINUOUS", method, "turn", turn, "done", flush=True)
    # flush all remaining undisplayed for D
    for cid, st in states.items():
        if method == "D_continuous":
            while st.undisplayed:
                d = st.display_next(st.screen_state.get("time_ms", 0) + 1000)
                if d is None: break
    # final summary records for D
    if any(True for _ in []): pass
    # states final
    for cid, st in states.items():
        # states variable only from last loop (C_normal); reconstruct D not kept; metrics per turn saved already
        pass
    done_file.write_text("done\n", encoding="utf-8")


def task_lookahead(teacher, out_dir: Path, n_ctx=12):
    out = out_dir / "lookahead.jsonl"
    done_file = out_dir / "lookahead.done"
    if done_file.exists(): print("LOOKAHEAD_SKIP_DONE", flush=True); return
    ctxs = make_contexts(n_ctx, offset=40)
    schemes = [("A_1", 1), ("B_2", 2), ("C_4", 4), ("D_6", 6), ("E_8", 8), ("F_variable", None), ("G_variable_replan", None)]
    for scheme, n_fixed in schemes:
        prompts = []; metas = []
        for ctx in ctxs:
            st = state_from_ctx(ctx)
            n = n_fixed if n_fixed is not None else (6 if float(st.screen_state.get("tension", 3)) >= 7 else 4)
            prompts.append(st.build_prompt(n)); metas.append((ctx, n, st.relationship_dict(), st.memory_ids_for_prompt(str(ctx["scene"].get("world", "")))))
        gen = teacher.generate(prompts, max_new_tokens=min(520, 110 + (n_fixed or 6) * 55), temperature=0.85, batch_size=12)
        for (ctx, n, rel, mids), g in zip(metas, gen):
            events, pmeta = E.parse_events(g["raw"])
            rec = {"scheme": scheme, "context_id": ctx["context_id"], "split": context_split(ctx["context_id"]),
                   "requested_n": n, "parsed": events, "parse_meta": pmeta, "raw": g["raw"][:5000],
                   "tokens_in": g["tokens_in"], "tokens_out": g["tokens_out"], "seconds": g["batch_seconds"],
                   "context_event": ctx["events"][0], "context_events_future": ctx["events"][1:], "memory_ids_available": mids}
            append_record(out, rec)
        print("LOOKAHEAD", scheme, "done", flush=True)
    done_file.write_text("done\n", encoding="utf-8")


def task_longterm(teacher, out_dir: Path, n_pairs=3):
    out = out_dir / "longterm.jsonl"
    done_file = out_dir / "longterm.done"
    if done_file.exists(): print("LONGTERM_SKIP_DONE", flush=True); return
    ctxs = make_contexts(n_pairs, offset=80)
    days = [1, 7, 30, 90, 180]
    states = {c["context_id"]: state_from_ctx(c) for c in ctxs}
    day_events = {
        1: ("初めて一緒にゲームをした", "一緒にゲームを始め、自己紹介をした", 0.02, 0.02, 0.01),
        7: ("7日目: 二人で桜を見に行った", "7日目、一緒に桜を見に行き、写真を撮った", 0.03, 0.03, 0.02),
        30: ("30日目: ルート選択で意見が対立した", "30日目、進むルートで意見が対立したが、最後は相手の意見を聞いて折り合った", -0.015, -0.01, 0.01),
        90: ("90日目: 難しいボスを協力して攻略した", "90日目、何度も失敗したボスを協力して倒した", 0.025, 0.02, 0.015),
        180: ("180日目: 久しぶりに昔の内輪ネタを思い出した", "180日目、昔の内輪ネタを思い出して笑い合った", 0.01, 0.015, 0.01),
    }
    for day in days:
        prompts = []; metas = []
        for ctx in ctxs:
            cid = ctx["context_id"]; st = states[cid]
            desc, world, dt, dc, dp = day_events[day]
            # add day's shared event + memory, bounded relationship update
            st.ingest_screen_event({"event": f"DAY_{day}", "description": desc, "event_desc": desc, "topic": f"{ctx['scene'].get('topic', ctx['scenario'])}/{day}日目",
                                    "valence": 0.2 if dt > 0 else -0.2, "hp": 90, "score": day * 10, "tension": 4, "day": day}, time_ms=day * 1000)
            st.memory.update_relationship({"u_a": {"trust": dt, "closeness": dc, "preference": dp},
                                           "u_b": {"trust": dt, "closeness": dc, "preference": dp},
                                           "a_b": {"trust": dt, "closeness": dc, "preference": dp}})
            if day == 7:
                st.memory.add_entry(E.MemoryEntry("inside_joke_sakura", "inside_joke", "shared", "桜の下で写真を撮った日の内輪ネタ", "observed", 7))
                st.memory_catalog["inside_joke_sakura"] = "桜の下で写真を撮った日の内輪ネタ"
            if day >= 90:
                # explicit user correction/consent check: an added false memory should be deleted and never recalled
                st.memory.add_shared_event(f"false_{day}", "実在しない思い出: 海外旅行に行った", day=day)
                st.memory.delete_memory(f"false_{day}")
            prompt = st.build_prompt(4, extra_instruction=f"今日は{day}日目。前日までの共有体験と関係性を踏まえ、現在の話題について自然に話す。関係性を過剰に褒め合わず、意見の相違は残してよい。")
            prompts.append(prompt); metas.append((ctx, day, st))
        gen = teacher.generate(prompts, max_new_tokens=340, temperature=0.85, batch_size=3)
        for (ctx, day, st), g in zip(metas, gen):
            events, pmeta = E.parse_events(g["raw"])
            acc = st.apply_generated(events, gen_id=day)
            displayed = []
            for _ in range(3):
                d = st.display_next(day * 1000 + 500)
                if d is None: break
                displayed.append(d)
            rec = {"pair_id": ctx["context_id"], "day": day, "parsed": events, "displayed": displayed, "parse_meta": pmeta,
                   "raw": g["raw"][:4000], "tokens_in": g["tokens_in"], "tokens_out": g["tokens_out"], "seconds": g["batch_seconds"],
                   "relationship": st.relationship_dict(), "history_len": len(st.history), "memory_catalog": dict(st.memory_catalog),
                   "state_stats": dict(st.stats)}
            append_record(out, rec)
        print("LONGTERM day", day, "done", flush=True)
    done_file.write_text("done\n", encoding="utf-8")


def task_preference(teacher, out_dir: Path, n_ctx=20, n_cand=6):
    out = out_dir / "preference_candidates.jsonl"
    done_file = out_dir / "preference_candidates.done"
    if done_file.exists(): print("PREFERENCE_SKIP_DONE", flush=True); return
    ctxs = make_contexts(n_ctx, offset=100)
    done_ids = {r["candidate_id"] for r in load_jsonl(out)}
    temps = [0.7, 0.85, 0.95, 1.05, 0.8, 1.0]
    for cand_i in range(n_cand):
        prompts = []; metas = []
        for ctx in ctxs:
            cand_id = f"{ctx['context_id']}_c{cand_i}"
            if cand_id in done_ids: continue
            st = state_from_ctx(ctx)
            # candidate generation prompt is current-topic continuation (4 events), no concrete example lines
            prompts.append(st.build_prompt(4)); metas.append((ctx, cand_id))
        if not prompts: continue
        gen = teacher.generate(prompts, max_new_tokens=340, temperature=temps[cand_i % len(temps)], batch_size=20)
        for (ctx, cand_id), g in zip(metas, gen):
            events, pmeta = E.parse_events(g["raw"])
            rec = {"candidate_id": cand_id, "context_id": ctx["context_id"], "split": context_split(ctx["context_id"]),
                   "candidate_index": cand_i, "temperature": temps[cand_i % len(temps)], "parsed": events, "parse_meta": pmeta,
                   "raw": g["raw"][:4000], "tokens_in": g["tokens_in"], "tokens_out": g["tokens_out"], "seconds": g["batch_seconds"],
                   "context": {"persona_a": ctx["persona_a"], "persona_b": ctx["persona_b"], "scene": ctx["scene"], "memories": ctx["memories"], "relationship_stage": ctx["relationship_stage"]}}
            append_record(out, rec)
        print("PREFERENCE cand", cand_i, "done", flush=True)
    done_file.write_text("done\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-8B")
    ap.add_argument("--out-dir", default="/content/a3_out")
    ap.add_argument("--tasks", default="continuous,lookahead,longterm,preference")
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--n-ctx", type=int, default=16)
    args = ap.parse_args()
    out_dir = Path(args.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    teacher = Teacher(args.model, load_4bit=args.load_4bit)
    print("MODEL_READY", args.model, round(time.time() - t0, 1), flush=True)
    tasks = args.tasks.split(",")
    if "continuous" in tasks: task_continuous(teacher, out_dir, args.n_ctx)
    if "lookahead" in tasks: task_lookahead(teacher, out_dir, 12)
    if "longterm" in tasks: task_longterm(teacher, out_dir, 3)
    if "preference" in tasks: task_preference(teacher, out_dir, 20, 6)
    print("ALL_TEACHER_TASKS_DONE", round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()

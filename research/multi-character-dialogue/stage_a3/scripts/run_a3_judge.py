#!/usr/bin/env python3
"""A3 independent LLM judge using Qwen2.5-14B-Instruct 4bit (different family from Qwen3-8B generator).
Judges good-vs-good preference candidates and continuous-vs-normal dialogues blind (no method names).
Synthetic/LLM judge scores, NOT human GT."""
from __future__ import annotations
import argparse, json, os, re, sys, time
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

RUBRIC = """あなたは日本語会話の厳格な評価者です。以下の文脈と会話を読み、9観点を1〜5点で採点してください。
観点:
1 react_natural: 直前の発言への反応の自然さ
2 joke_fresh: 冗談の新鮮さ（定型文の繰り返しや寒いだけの冗談は低評価）
3 interaction: キャラ同士の相互作用（相手の言葉を受けて展開しているか）
4 context_specific: 状況への具体的な言及
5 surprise_natural: 予想外だが不自然ではない反応
6 length_balance: 文章長のバランス（長すぎ・短すぎの偏り）
7 topic_continuity: 話題の継続性（無関係な一般論は低評価）
8 persona_consistency: 人格の一貫性と差別化
9 low_explanation: 過剰な説明・メタ発言の少なさ
overall: 総合的な面白さ・自然さ（1〜5）
user_reply: ユーザー発言がある場合の意味的応答の適切さ（なければ null）
出力は次のJSONのみ（説明禁止）: {"react_natural":1-5,"joke_fresh":1-5,"interaction":1-5,"context_specific":1-5,"surprise_natural":1-5,"length_balance":1-5,"topic_continuity":1-5,"persona_consistency":1-5,"low_explanation":1-5,"overall":1-5,"user_reply":1-5またはnull,"reason":"短い理由"}"""
KEYS = ["react_natural", "joke_fresh", "interaction", "context_specific", "surprise_natural", "length_balance", "topic_continuity", "persona_consistency", "low_explanation", "overall", "user_reply"]


def load_jsonl(p):
    if not Path(p).exists(): return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def parse_score(raw: str):
    t = raw.strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t); t = re.sub(r"\s*```$", "", t)
    i, j = t.find("{"), t.rfind("}")
    frag = t[i:j+1] if i >= 0 and j > i else t
    try:
        obj = json.loads(frag)
    except Exception:
        fix = re.sub(r"([\{,])\s*([A-Za-z_]+)\s*:", r'\1"\2":', frag).replace("'", '"')
        obj = json.loads(fix)
    out = {}
    for k in KEYS:
        v = obj.get(k)
        if v is not None and not isinstance(v, bool):
            try: out[k] = float(max(1, min(5, float(str(v).split()[0]))))
            except Exception: out[k] = None
        else: out[k] = None
    out["reason"] = str(obj.get("reason", ""))[:200]
    return out


def dialogue_text(events):
    lines = []
    for e in events:
        if not isinstance(e, dict): continue
        sp = e.get("speaker", "?"); tx = e.get("text", "")
        if sp == "SILENCE" or e.get("kind") == "silence": lines.append("（沈黙）")
        elif tx: lines.append(f"{sp}: {tx}")
    return "\n".join(lines)


def build_pref_prompt(rec):
    ctx = rec.get("context") or {}
    events = rec.get("parsed") or []
    return "\n".join([
        "【場面・人格・記憶】",
        f"A: {ctx.get('persona_a','')}", f"B: {ctx.get('persona_b','')}",
        f"関係性: {ctx.get('relationship_stage','')}",
        f"場面: {json.dumps(ctx.get('scene', {}), ensure_ascii=False)}",
        f"共有記憶: {json.dumps(ctx.get('memories', []), ensure_ascii=False)}",
        "【評価対象の会話】", dialogue_text(events),
        "上記を指定JSONで採点。",
    ])


def build_cont_prompt(rec):
    ctx = rec.get("context") or {}
    return "\n".join([
        "【場面・人格・記憶】",
        f"A: {ctx.get('persona_a','')}", f"B: {ctx.get('persona_b','')}",
        f"場面: {ctx.get('world','')}", f"出来事: {ctx.get('events', [])}",
        f"共有記憶: {ctx.get('memories', [])}",
        f"ユーザー発言: {rec.get('user_text') or 'なし'}",
        "【評価対象の会話（複数ターン連結）】", rec.get("dialogue_text", ""),
        "上記を指定JSONで採点。",
    ])


class Judge:
    def __init__(self, model="Qwen/Qwen2.5-14B-Instruct", load_4bit=True):
        self.tok = AutoTokenizer.from_pretrained(model, trust_remote_code=True)
        if self.tok.pad_token is None: self.tok.pad_token = self.tok.eos_token
        self.tok.padding_side = "left"
        kw = {"device_map": "auto", "trust_remote_code": True}
        if load_4bit:
            from transformers import BitsAndBytesConfig
            kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_quant_type="nf4")
        else:
            kw["torch_dtype"] = torch.bfloat16
        self.model = AutoModelForCausalLM.from_pretrained(model, **kw); self.model.eval()

    def score_batch(self, prompts, batch_size=16, max_new_tokens=160):
        out = []
        for bi in range(0, len(prompts), batch_size):
            batch = prompts[bi:bi+batch_size]
            chats = []
            for p in batch:
                msgs = [{"role": "system", "content": "あなたは公平で辛口な日本語会話評価者です。指定JSONのみ出力します。"}, {"role": "user", "content": p + "\n\n" + RUBRIC}]
                try: chats.append(self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False))
                except TypeError: chats.append(self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True))
            inp = self.tok(chats, return_tensors="pt", padding=True, truncation=True, max_length=1600).to(self.model.device)
            with torch.no_grad():
                gen = self.model.generate(**inp, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=self.tok.pad_token_id, eos_token_id=self.tok.eos_token_id)
            new = gen[:, inp["input_ids"].shape[1]:]
            texts = self.tok.batch_decode(new, skip_special_tokens=True)
            for raw in texts:
                ok = True; sc = None; err = None
                try: sc = parse_score(raw)
                except Exception as e: ok = False; err = str(e)[:150]
                out.append({"score": sc, "parse_ok": ok, "error": err, "raw": raw[:600]})
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teacher-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--model", default="Qwen/Qwen2.5-14B-Instruct")
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--max-train", type=int, default=0)
    args = ap.parse_args()
    td = Path(args.teacher_dir); od = Path(args.out_dir); od.mkdir(parents=True, exist_ok=True)
    judge = Judge(args.model, args.load_4bit)
    # 1) preference candidates
    pref = load_jsonl(td / "preference_candidates.jsonl")
    out_pref = od / "preference_judge.jsonl"
    done = {r["candidate_id"] for r in load_jsonl(out_pref)}
    todo = [r for r in pref if r["candidate_id"] not in done]
    if todo:
        prompts = [build_pref_prompt(r) for r in todo]
        scores = judge.score_batch(prompts, batch_size=16, max_new_tokens=170)
        with open(out_pref, "a", encoding="utf-8") as f:
            for r, s in zip(todo, scores):
                rec = {"candidate_id": r["candidate_id"], "context_id": r["context_id"], "split": r.get("split"), "candidate_index": r.get("candidate_index"),
                       "judge_model": args.model, "parse_ok": s["parse_ok"], "error": s["error"], "scores": s["score"], "raw": s["raw"]}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush(); os.fsync(f.fileno())
    print("PREF_JUDGE_DONE", len(todo), flush=True)
    # 2) continuous vs normal: aggregate dialogue per context/method
    cont = load_jsonl(td / "continuous.jsonl")
    agg = {}
    for r in cont:
        key = (r["method"], r["context_id"])
        d = agg.setdefault(key, {"method": r["method"], "context_id": r["context_id"], "split": r.get("split"), "events": [], "user_texts": [], "context": None})
        evs = r.get("displayed_this_turn") if r["method"] == "D_continuous" and r.get("displayed_this_turn") else r.get("parsed", [])
        # use all displayed if any, else accepted/parsed; include events across turns
        d["events"].extend(evs or [])
        if r.get("user_text"): d["user_texts"].append(r["user_text"])
        if d["context"] is None:
            # reconstruct context fields from parsed record metadata is not stored; load context by id from a3_contexts
            import a3_contexts as AC
            cid = r["context_id"]
            # find matching context in offsets 0..16
            allc = AC.make_contexts(16, offset=0)
            c = next((x for x in allc if x["context_id"] == cid), None)
            if c:
                d["context"] = {"persona_a": c["persona_a"], "persona_b": c["persona_b"], "relationship_stage": c["relationship_stage"],
                                "world": c["scene"]["world"], "events": [e["description"] for e in c["events"]], "memories": [m["text"] for m in c["memories"]]}
    out_cont = od / "continuous_judge.jsonl"
    done2 = {(r["method"], r["context_id"]) for r in load_jsonl(out_cont)}
    todo2 = [d for k, d in agg.items() if k not in done2]
    if todo2:
        prompts = []
        for d in todo2:
            rec = dict(d); rec["dialogue_text"] = dialogue_text(d["events"]); rec["user_text"] = " / ".join(d["user_texts"]) or None
            d["_prompt_rec"] = rec
            prompts.append(build_cont_prompt(rec))
        scores = judge.score_batch(prompts, batch_size=16, max_new_tokens=170)
        with open(out_cont, "a", encoding="utf-8") as f:
            for d, s in zip(todo2, scores):
                rec = {"method": d["method"], "context_id": d["context_id"], "split": d.get("split"), "judge_model": args.model,
                       "parse_ok": s["parse_ok"], "error": s["error"], "scores": s["score"], "dialogue_text": dialogue_text(d["events"]),
                       "user_texts": d["user_texts"], "raw": s["raw"]}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush(); os.fsync(f.fileno())
    print("CONT_JUDGE_DONE", len(todo2), flush=True)
    print("ALL_JUDGE_DONE", flush=True)


if __name__ == "__main__":
    main()

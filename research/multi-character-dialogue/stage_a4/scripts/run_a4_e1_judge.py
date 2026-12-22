#!/usr/bin/env python3
"""A4-E1 blind independent judge (Qwen2.5-14B-Instruct 4bit) with fixed RUBRIC."""
from __future__ import annotations
import argparse, json, os, re, sys, time
from collections import defaultdict
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

HERE = Path(__file__).resolve().parent
for p in [str(HERE), "/content"]:
    if p not in sys.path: sys.path.insert(0, p)
from a3_contexts import make_contexts

RUBRIC = """あなたは日本語会話の厳格で公平な評価者です。以下の文脈と会話を読み、9観点を1〜5点で採点してください。
観点:
1 react_natural: 直前の発言への反応の自然さ
2 joke_fresh: 冗談の新鮮さ（定型文の繰り返しや寒いだけの冗談は低評価。同じ話題・語句の堂々巡りも低評価）
3 interaction: キャラ同士の相互作用（相手の言葉を受けて展開しているか）
4 context_specific: 状況への具体的な言及
5 surprise_natural: 予想外だが不自然ではない反応
6 length_balance: 文章長のバランス（長すぎ・短すぎの偏り）
7 topic_continuity: 話題の継続性（無関係な一般論や同じ内容の反復は低評価）
8 persona_consistency: 人格の一貫性と差別化
9 low_explanation: 過剰な説明・メタ発言の少なさ
overall: 総合的な面白さ・自然さ（1〜5）
user_reply: 会話内にユーザー発言がある場合、キャラがそのユーザー発言に具体的に答えているかを1〜5で必ず数値採点する。ユーザー発言がない場合のみ null。
出力は次のJSONのみ（説明・コードフェンス禁止）:
{"react_natural":1-5,"joke_fresh":1-5,"interaction":1-5,"context_specific":1-5,"surprise_natural":1-5,"length_balance":1-5,"topic_continuity":1-5,"persona_consistency":1-5,"low_explanation":1-5,"overall":1-5,"user_reply":1-5またはnull,"reason":"40文字以内の簡潔な日本語の理由"}"""
KEYS = ["react_natural", "joke_fresh", "interaction", "context_specific", "surprise_natural", "length_balance", "topic_continuity", "persona_consistency", "low_explanation", "overall", "user_reply"]


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def parse_score(raw: str):
    t = raw.strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t); t = re.sub(r"\s*```$", "", t)
    i, j = t.find("{"), t.rfind("}")
    frag = t[i:j + 1] if i >= 0 and j > i else t
    try:
        obj = json.loads(frag)
    except Exception:
        fix = re.sub(r"([\{,])\s*([A-Za-z_]+)\s*:", r'\1"\2":', frag).replace("'", '"')
        obj = json.loads(fix)
    out = {}
    for k in KEYS:
        v = obj.get(k)
        if v is not None and not isinstance(v, bool) and str(v).strip().lower() != "null":
            try: out[k] = float(max(1, min(5, float(str(v).split()[0]))))
            except Exception: out[k] = None
        else: out[k] = None
    out["reason"] = str(obj.get("reason", ""))[:200]
    return out


def dialogue_text(events):
    out = []
    for e in events or []:
        if not isinstance(e, dict): continue
        if e.get("speaker") == "SILENCE" or e.get("kind") == "silence": out.append("（沈黙）")
        elif e.get("text"): out.append(f"{e.get('speaker')}: {e.get('text')}")
    return "\n".join(out)


def build_prompt(ctx, dtext, user_texts):
    return "\n".join([
        "【場面・人格・記憶】",
        f"A: {ctx.get('persona_a','')}", f"B: {ctx.get('persona_b','')}",
        f"関係性: {ctx.get('relationship_stage','')}",
        f"場面: {json.dumps(ctx.get('scene', {}), ensure_ascii=False)}",
        f"共有記憶: {json.dumps(ctx.get('memories', []), ensure_ascii=False)}",
        f"ユーザー発言（会話中の割込み）: {json.dumps(user_texts, ensure_ascii=False) if user_texts else 'なし'}",
        "【評価対象の会話】", dtext,
        "上記を指定JSONで採点。",
    ])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teacher", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Qwen/Qwen2.5-14B-Instruct")
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--n-ctx", type=int, default=12)
    ap.add_argument("--offset", type=int, default=200)
    args = ap.parse_args()
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists(): out.unlink()
    rows = load_jsonl(args.teacher)
    ctxs = {c["context_id"]: c for c in make_contexts(args.n_ctx, offset=args.offset)}
    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tok.pad_token is None: tok.pad_token = tok.eos_token
    tok.padding_side = "left"
    kw = {"device_map": "auto", "trust_remote_code": True}
    if args.load_4bit:
        from transformers import BitsAndBytesConfig
        kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=(torch.bfloat16 if torch.cuda.get_device_capability()[0] >= 8 else torch.float16), bnb_4bit_quant_type="nf4")
    model = AutoModelForCausalLM.from_pretrained(args.model, **kw); model.eval()
    load_s = round(time.time() - t0, 1)
    print("A4_E1_JUDGE_READY", load_s, flush=True)
    agg = {}
    for r in rows:
        cid = r["context_id"]; m = r["method"]
        key = (cid, m)
        if key not in agg:
            agg[key] = {"context_id": cid, "method": m, "split": r.get("split"), "events": [], "user_texts": []}
        evs = r.get("displayed_this_turn") if m != "C_normal" else r.get("parsed")
        if not evs: evs = r.get("accepted", []) if m != "C_normal" else r.get("parsed", [])
        agg[key]["events"].extend(evs or [])
        if r.get("user_text"): agg[key]["user_texts"].append(r["user_text"])
    items = []
    for (cid, m), d in sorted(agg.items()):
        ctx = ctxs.get(cid) or {"persona_a": "", "persona_b": "", "scene": {}, "memories": []}
        prompt = build_prompt(ctx, dialogue_text(d["events"]), d["user_texts"])
        items.append((cid, m, d, prompt))
    batch_size = 2; total_in = total_out = 0
    for bi in range(0, len(items), batch_size):
        batch = items[bi:bi + batch_size]
        chats = []
        for cid, m, d, p in batch:
            msgs = [{"role": "system", "content": "あなたは公平で辛口な日本語会話評価者です。指定JSONのみ出力します。"}, {"role": "user", "content": p + "\n\n" + RUBRIC}]
            try: chats.append(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False))
            except TypeError: chats.append(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True))
        inp = tok(chats, return_tensors="pt", padding=True, truncation=True, max_length=1300).to(model.device)
        with torch.no_grad():
            gen = model.generate(**inp, max_new_tokens=200, do_sample=False, pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id)
        new = gen[:, inp["input_ids"].shape[1]:]
        texts = tok.batch_decode(new, skip_special_tokens=True)
        for k, raw in enumerate(texts):
            cid, m, d, p = batch[k]
            ok = True; sc = None; err = None
            try: sc = parse_score(raw)
            except Exception as e: ok = False; err = str(e)[:150]
            tin = int((inp["input_ids"][k] != tok.pad_token_id).sum().item()); tout = int((new[k] != tok.pad_token_id).sum().item())
            total_in += tin; total_out += tout
            rec = {"context_id": cid, "method": m, "split": d.get("split"), "judge_model": args.model, "parse_ok": ok, "error": err,
                   "scores": sc, "raw": raw[:800], "tokens_in": tin, "tokens_out": tout, "user_texts": d["user_texts"]}
            with open(out, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush(); os.fsync(f.fileno())
        print("A4_E1_JUDGE_BATCH", bi // batch_size + 1, "of", (len(items) + batch_size - 1) // batch_size, flush=True)
    summary = {"load_seconds": load_s, "records": len(items), "tokens_in": total_in, "tokens_out": total_out, "seconds": round(time.time() - t0, 1)}
    Path(str(out).replace(".jsonl", ".summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A4_E1_JUDGE_DONE", json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Independent LLM judge (Qwen2.5-14B-Instruct, different from Qwen3-8B teacher) for A2-3/A2-6.
Scores actual dialogue text blind (no condition labels) on 1-5 rubric; resumable JSONL.
These are LLM/synthetic judge labels, NOT human ground truth."""
from __future__ import annotations
import argparse, json, random, re, time
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

RUBRIC = """あなたは日本語会話の厳格な評価者です。以下の会話を、ラベルや条件を知らされずに本文だけから1〜5点で採点してください。
評価観点:
1. naturalness: 日本語の自然さ（不自然な翻訳調・説明口調・キャラ崩壊がない）
2. banter_fun: 掛け合いの面白さ・テンポ（具体的な反応、ツッコミ、ユーモア。機械的な交互発言や棒読みは低評価）
3. context_fit: 場面・出来事・画面状況との整合（無関係な一般論は低評価）
4. persona_consistency: 二人の人格の一貫性と差別化
5. memory_use: 共有記憶・関係性の自然な活用（無理やりな言及や捏造は低評価）
出力は必ず次のJSONのみ（説明禁止）: {"naturalness":1-5,"banter_fun":1-5,"context_fit":1-5,"persona_consistency":1-5,"memory_use":1-5,"overall":1-5,"reason":"短い日本語コメント"}"""


def parse_score(text: str):
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t); t = re.sub(r"\s*```$", "", t)
    i, j = t.find("{"), t.rfind("}")
    frag = t[i:j + 1] if i >= 0 and j > i else t
    try:
        obj = json.loads(frag)
    except Exception:
        fix = re.sub(r"([\{,])\s*([A-Za-z_]+)\s*:", r'\1"\2":', frag)
        fix = fix.replace("'", '"')
        obj = json.loads(fix)
    keys = ["naturalness", "banter_fun", "context_fit", "persona_consistency", "memory_use", "overall"]
    out = {}
    for k in keys:
        v = obj.get(k)
        if isinstance(v, (int, float)): out[k] = float(max(1, min(5, v)))
        elif isinstance(v, str):
            m = re.search(r"[\d.]+", v); out[k] = float(max(1, min(5, float(m.group())))) if m else 3.0
        else: out[k] = 3.0
    out["reason"] = str(obj.get("reason", ""))[:200]
    return out


def make_prompt(rec: dict) -> str:
    ctx = rec["context"]
    mem = ctx.get("memory") or {}
    lines = []
    lines.append("場面情報:")
    lines.append(f"- 場面: {ctx.get('world', '')}")
    lines.append(f"- 出来事: {ctx.get('event', '')}")
    lines.append(f"- 画面状況: {ctx.get('screen_state', '')}")
    lines.append(f"- 関係: {ctx.get('relationship', '')} / 組み合わせ: {ctx.get('pair_label', '')}")
    lines.append(f"- Aの人格: {ctx.get('persona_a', '')}")
    lines.append(f"- Bの人格: {ctx.get('persona_b', '')}")
    lines.append(f"- 共有記憶: {mem.get('text', '')}")
    if ctx.get("user_line"): lines.append(f"- ユーザー発言: {ctx['user_line']}")
    lines.append("評価対象の会話文:")
    lines.append(rec["dialogue_text"])
    lines.append("上記のJSON評価のみを出力。")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Qwen/Qwen2.5-14B-Instruct")
    ap.add_argument("--train-n", type=int, default=120)
    ap.add_argument("--dev-n", type=int, default=60)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--max-new-tokens", type=int, default=130)
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--fit", action="store_true", help="use already sampled records only")
    args = ap.parse_args()
    data_dir = Path(args.data_dir); out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    samples = []
    if args.fit:
        for l in open(out, encoding="utf-8"):
            if l.strip():
                d = json.loads(l); samples.append(d)
    else:
        for split, n in (("train", args.train_n), ("dev", args.dev_n)):
            p = data_dir / f"{split}.jsonl"
            if not p.exists(): continue
            rows = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
            good = [r for r in rows if r["is_good"]]
            bad = [r for r in rows if not r["is_good"]]
            ng = int(round(n * 0.65)); nb = n - ng
            rng.shuffle(good); rng.shuffle(bad)
            pick = good[:ng] + bad[:nb]
            rng.shuffle(pick)
            for r in pick:
                samples.append({"id": r["id"], "split": split, "is_good": bool(r["is_good"]), "condition": r["condition"],
                                "bad_style": r.get("bad_style"), "scenario": r["context"].get("scenario"),
                                "dialogue_text": r["dialogue_text"], "context": r["context"]})
    # resume: load existing ids from out if not fit mode
    done = {}
    if out.exists():
        for l in open(out, encoding="utf-8"):
            if l.strip():
                try:
                    d = json.loads(l); done[d["id"]] = d
                except Exception: pass
        if done: samples = [s for s in samples if s["id"] not in done]
    if not samples:
        print("NOTHING_TO_JUDGE", flush=True); return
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
    t0 = time.time(); n_ok = 0; n_tot = 0
    with open(out, "a", encoding="utf-8") as fout:
        for bi in range(0, len(samples), args.batch_size):
            batch = samples[bi:bi + args.batch_size]
            prompts = []
            for r in batch:
                user = make_prompt(r)
                msgs = [{"role": "system", "content": "あなたは公平で辛口な日本語会話評価者です。指定JSONのみ出力します。"},
                        {"role": "user", "content": user + "\n\n" + RUBRIC}]
                try: prompts.append(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False))
                except TypeError: prompts.append(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True))
            inp = tok(prompts, return_tensors="pt", padding=True, truncation=True, max_length=1500).to(model.device)
            with torch.no_grad():
                gen = model.generate(**inp, max_new_tokens=args.max_new_tokens, do_sample=False, pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id)
            texts = tok.batch_decode(gen[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)
            for r, raw in zip(batch, texts):
                n_tot += 1
                try:
                    sc = parse_score(raw); ok = True; n_ok += 1
                except Exception as e:
                    sc = None; ok = False
                rec = {k: r[k] for k in ("id", "split", "is_good", "condition", "bad_style", "scenario")}
                rec.update({"judge_model": args.model, "score": sc["overall"] if sc else None, "scores": sc, "parse_ok": ok,
                            "raw": raw[:600]})
                fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fout.flush()
            print(f"judge batch {bi//args.batch_size} n={n_tot} ok={n_ok} elapsed={time.time()-t0:.1f}s", flush=True)
    print(f"JUDGE_DONE total={n_tot} parse_ok={n_ok} total_s={time.time()-t0:.1f}", flush=True)


if __name__ == "__main__":
    main()

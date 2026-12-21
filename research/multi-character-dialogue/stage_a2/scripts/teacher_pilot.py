#!/usr/bin/env python3
"""A2-1 teacher model pilot on Colab GPU: generate Japanese two-speaker banter JSON, measure
speed/VRAM/structured-output success and save samples. Uses open-weight Qwen models (Apache-2.0)."""
from __future__ import annotations
import argparse, json, os, re, time
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

SCENES = [
    {"id": "P01", "scenario": "casual", "world": "休日の昼下がり、縁側でお茶を飲みながら雑談している。", "event": "特に大きな出来事はなく、穏やかな空気。", "memory": "先週一緒に桜を見に行った。"},
    {"id": "P02", "scenario": "game_win", "world": "協力プレイのゲームで、難しいボス戦に挑んでいる。", "event": "ぎりぎりの体力でボスを撃破した。", "memory": "前回は同じボスに三連敗していた。"},
    {"id": "P03", "scenario": "game_sudden_swing", "world": "対戦ゲームの終盤、味方チームが大きくリードしていた。", "event": "突然のカウンターで形勢が逆転しそうになっている。", "memory": "過去にも似た逆転負けをしたことがある。"},
    {"id": "P04", "scenario": "funny_boke", "world": "探索ゲームで変な形の宝箱を見つけた。", "event": "宝箱が開いた瞬間、中から大量の靴下が出てきた。", "memory": "二人は前に「宝箱には靴下が入っている」という内輪ネタを作った。"},
    {"id": "P05", "scenario": "disagreement", "world": "次に進むルートを相談している。", "event": "Aは危険な近道を提案し、Bは安全な遠回りを提案している。", "memory": "前回の近道は落とし穴で失敗した。"},
    {"id": "P06", "scenario": "correction", "world": "謎解きパズルを解いている。", "event": "Bが「答えは赤い扉」と言ったが、Aは画面の表示は青い扉だと気づいた。", "memory": "Bは慌てると見間違えやすい。"},
    {"id": "P07", "scenario": "quiet", "world": "静かな図書館のような場面。", "event": "特に変化はなく、しばらく沈黙が流れている。", "memory": "二人は静かな場所が嫌いではない。"},
    {"id": "P08", "scenario": "past_memory", "world": "雨の日の縁側。", "event": "雨音を聞きながら、数日前の出来事を思い出している。", "memory": "数日前、二人で雨の中を走って帰り、びしょ濡れになった。"},
    {"id": "P09", "scenario": "surprise", "world": "物語ゲームのイベントシーン。", "event": "それまで敵だと思っていた案内人が実は味方だったと判明した。", "memory": "最初の村で親切にしてくれた人物だった。"},
    {"id": "P10", "scenario": "tsukkomi", "world": "料理ゲームで料理を作っている。", "event": "Aが砂糖と塩を間違えて大量に入れてしまった。", "memory": "Aは以前も同じ失敗をした。"},
    {"id": "P11", "scenario": "user_interrupt", "world": "ゲーム実況中に、ユーザーが画面の外から話しかけてきた。", "event": "ユーザーが「今のキャラ、誰？」と質問してきた。", "memory": "初見のキャラクターについて説明する必要がある。"},
    {"id": "P12", "scenario": "long_topic", "world": "ゲームの戦略について長く話している。", "event": "同じ話題が続いて少しマンネリ気味だが、新しいアイデアが浮かんだ。", "memory": "序盤に立てた作戦の話を覚えている。"},
]
SYSTEM = "あなたは日本語が得意な会話生成の専門家です。自然で軽快な掛け合いを生成します。"
PROMPT = """次の場面で、キャラクターAとBの短い日本語の掛け合いを生成してください。
A: 明るく好奇心旺盛、少しお茶目でツッコミが得意。語尾だけでなく価値観や反応の仕方が個性的。
B: 落ち着いて分析的、慎重だが時々毒舌。Aとは長く一緒にいるので遠慮がない。
条件: 4〜6行、1行は短く(40文字以内)、機械的な交互発言を避け必要なら同じ話者が続いてもよい。相づち・ツッコミ・具体的な反応を含め、説明口調やメタ発言は禁止。場面と記憶を自然に踏まえる。
場面: {world}
出来事: {event}
共有の記憶: {memory}
出力は必ず次のJSONオブジェクトのみ: {{"lines":[["A","発言"],["B","発言"], ...]}}"""


def extract_json(text: str):
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text); text = re.sub(r"\s*```$", "", text)
    i, j = text.find("{"), text.rfind("}")
    if i < 0 or j <= i: raise ValueError("no json object")
    obj = json.loads(text[i:j+1])
    lines = obj.get("lines")
    if not isinstance(lines, list) or not (2 <= len(lines) <= 10): raise ValueError("bad lines")
    for ln in lines:
        if not isinstance(ln, list) or len(ln) != 2 or ln[0] not in ("A", "B") or not isinstance(ln[1], str) or not (1 <= len(ln[1]) <= 140):
            raise ValueError("bad line")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen2.5-7B-Instruct")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-new-tokens", type=int, default=260)
    ap.add_argument("--batch-size", type=int, default=6)
    ap.add_argument("--samples-per-scene", type=int, default=2)
    ap.add_argument("--temperature", type=float, default=0.9)
    ap.add_argument("--load-4bit", action="store_true")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tok.pad_token is None: tok.pad_token = tok.eos_token
    tok.padding_side = "left"
    kw = {"device_map": "auto", "torch_dtype": torch.bfloat16, "trust_remote_code": True}
    if args.load_4bit:
        from transformers import BitsAndBytesConfig
        kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_quant_type="nf4")
        kw.pop("torch_dtype", None)
    model = AutoModelForCausalLM.from_pretrained(args.model, **kw)
    model.eval()
    load_s = round(time.time() - t0, 1)
    vram_after_load = round(torch.cuda.max_memory_allocated() / 1024**3, 2) if torch.cuda.is_available() else None
    tasks = []
    for s in SCENES:
        for k in range(args.samples_per_scene):
            tasks.append((s, k))
    results = []; parse_ok = 0; total_gen_tokens = 0; gen_seconds = 0.0; errors = []
    for bi in range(0, len(tasks), args.batch_size):
        batch = tasks[bi:bi + args.batch_size]
        prompts = []
        for s, k in batch:
            user = PROMPT.format(**s)
            messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
            try:
                text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
            except TypeError:
                text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            prompts.append(text)
        inp = tok(prompts, return_tensors="pt", padding=True, truncation=True, max_length=1024).to(model.device)
        ts = time.time()
        with torch.no_grad():
            gen = model.generate(**inp, max_new_tokens=args.max_new_tokens, do_sample=True, temperature=args.temperature, top_p=0.95,
                                 pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id)
        dt = time.time() - ts; gen_seconds += dt
        new_tokens = gen[:, inp["input_ids"].shape[1]:]
        ntok = int((new_tokens != tok.pad_token_id).sum().item())
        total_gen_tokens += ntok
        texts = tok.batch_decode(new_tokens, skip_special_tokens=True)
        for (s, k), raw in zip(batch, texts):
            ok = True; parsed = None; err = None
            try:
                parsed = extract_json(raw); parse_ok += 1
            except Exception as e:
                ok = False; err = str(e)[:200]; errors.append({"scene": s["id"], "raw": raw[:500], "error": err})
            rec = {"id": f"{s['id']}_{k}", "model": args.model, "scene": s, "sample": k, "raw": raw, "parsed": parsed, "parse_ok": ok, "error": err}
            results.append(rec)
    total_s = round(time.time() - t0, 1)
    summary = {"model": args.model, "samples": len(results), "parse_success_rate": round(parse_ok / len(results), 4),
               "load_seconds": load_s, "generation_seconds": round(gen_seconds, 2), "generated_tokens": total_gen_tokens,
               "tokens_per_sec": round(total_gen_tokens / max(1e-6, gen_seconds), 2), "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1024**3, 2) if torch.cuda.is_available() else None,
               "vram_after_load_gb": vram_after_load, "batch_size": args.batch_size, "max_new_tokens": args.max_new_tokens,
               "temperature": args.temperature, "load_4bit": args.load_4bit, "wall_seconds": total_s,
               "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None, "errors_sample": errors[:3]}
    (out / "samples.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in results) + "\n", encoding="utf-8")
    (out / "pilot_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("PILOT_DONE", json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

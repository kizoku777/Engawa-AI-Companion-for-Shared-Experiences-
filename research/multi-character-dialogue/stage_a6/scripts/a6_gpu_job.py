#!/usr/bin/env python3
"""Stage A6 GPU job on Colab: LoRA SFT (B synthetic / C human / D mix) + DPO (E) + eval generation.

All data is uploaded transiently; no paid API. Outputs adapters, generations,
metrics and GPU metadata to --out-dir for download. Conditions:
  A base prompt-only
  B LoRA SFT on existing synthetic dialogues (same example budget as C)
  C LoRA SFT on human A6 commentary
  D LoRA SFT on human+synthetic (50/50)
  E D + DPO preference pairs (chosen=human target, rejected=mismatched target)
"""
from __future__ import annotations

import argparse
import gc
import json
import math
import os
import random
import shutil
import sys
import time
from pathlib import Path

import torch

PROMPT_SYSTEM = (
    "あなたは日本語のゲーム実況の掛け合いを生成する。入力のゲーム・画面・直前の発話だけを使い、"
    "短く自然でテンポのよい次の1発言を1つだけ日本語で出力する。画面に映っていない出来事を断定せず、"
    "長い説明や同じ文の繰り返しを避ける。"
)


def log(msg, **kw):
    rec = {"t": round(time.time(), 3), "msg": msg}
    rec.update(kw)
    print(json.dumps(rec, ensure_ascii=False), flush=True)


def build_user(rec: dict) -> str:
    inp = rec["input"]
    prev = inp.get("prev") or []
    lines = [f"{p.get('speaker', '?')}: {p.get('text', '')}" for p in prev[-6:]]
    hud = ((inp.get("screen") or {}).get("hud_text") or "").strip()
    return (
        f"ゲーム: {inp.get('game_title', '')}\n"
        f"ジャンル: {inp.get('genre', '')}\n"
        f"画面の手がかり: {hud[:220] if hud else '（なし）'}\n"
        f"直前の発話:\n" + ("\n".join(lines) if lines else "（なし）") + "\n"
        f"次に話す話者: {inp.get('next_speaker_hint', '')}\n"
        "次の1発言だけを短く自然に出力:"
    )


class PromptBuilder:
    def __init__(self, tok):
        self.tok = tok

    def text(self, rec, add_generation_prompt=True):
        messages = [{"role": "system", "content": PROMPT_SYSTEM},
                    {"role": "user", "content": build_user(rec)}]
        try:
            return self.tok.apply_chat_template(messages, tokenize=False,
                                                add_generation_prompt=add_generation_prompt,
                                                enable_thinking=False)
        except TypeError:
            return self.tok.apply_chat_template(messages, tokenize=False,
                                                add_generation_prompt=add_generation_prompt)

    def encode_sft(self, rec, max_len=448):
        prompt = self.text(rec, True)
        target = rec["target"]["text"]
        p_ids = self.tok(prompt, add_special_tokens=False)["input_ids"]
        t_ids = self.tok(target, add_special_tokens=False)["input_ids"]
        if self.tok.eos_token_id is not None:
            t_ids = t_ids + [self.tok.eos_token_id]
        total = p_ids + t_ids
        if len(total) > max_len:
            # keep target, trim oldest prompt tokens
            keep_t = min(len(t_ids), max_len // 2)
            total = p_ids[: max(8, max_len - keep_t)] + t_ids[-keep_t:]
            n_prompt = max(0, len(total) - keep_t)
        else:
            n_prompt = len(p_ids)
        labels = [-100] * n_prompt + total[n_prompt:]
        return total, labels

    def encode_pair(self, rec, target_text, max_len=448):
        prompt = self.text(rec, True)
        p_ids = self.tok(prompt, add_special_tokens=False)["input_ids"]
        t_ids = self.tok(target_text, add_special_tokens=False)["input_ids"]
        if self.tok.eos_token_id is not None:
            t_ids = t_ids + [self.tok.eos_token_id]
        total = p_ids + t_ids
        if len(total) > max_len:
            keep_t = min(len(t_ids), max_len // 2)
            total = p_ids[: max(8, max_len - keep_t)] + t_ids[-keep_t:]
            n_prompt = max(0, len(total) - keep_t)
        else:
            n_prompt = len(p_ids)
        labels = [-100] * n_prompt + total[n_prompt:]
        return total, labels


def load_jsonl(path: Path, limit=None):
    rows = []
    if not path.exists():
        return rows
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
                if limit and len(rows) >= limit:
                    break
    return rows


def pad_batch(seqs, pad_id, labels=False):
    maxlen = max(len(x) if not labels else len(x[0]) for x in seqs)
    ids, labs = [], []
    for item in seqs:
        if labels:
            s, l = item
        else:
            s, l = item, None
        padn = maxlen - len(s)
        ids.append(s + [pad_id] * padn)
        if l is not None:
            labs.append(l + [-100] * padn)
    ids_t = torch.tensor(ids, dtype=torch.long)
    lab_t = torch.tensor(labs, dtype=torch.long) if labs else None
    return ids_t, lab_t


class LoadedModel:
    def __init__(self, model_name, load_4bit=False, gpu=True):
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.name = model_name
        self.tok = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
        if self.tok.pad_token is None:
            self.tok.pad_token = self.tok.eos_token
        kwargs = {"trust_remote_code": True}
        if load_4bit:
            from transformers import BitsAndBytesConfig
            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16,
                bnb_4bit_use_double_quant=True)
            kwargs["device_map"] = "auto"
            self.dtype = torch.float16
        else:
            self.dtype = torch.bfloat16 if (gpu and torch.cuda.is_available() and torch.cuda.get_device_capability(0)[0] >= 8) else torch.float16
            kwargs["torch_dtype"] = self.dtype
        t0 = time.time()
        self.model = AutoModelForCausalLM.from_pretrained(model_name, **kwargs)
        self.loaded_s = round(time.time() - t0, 2)
        if gpu and not load_4bit:
            self.model.to("cuda")
        self.model.eval()
        self.load_4bit = load_4bit
        log("model_loaded", model=model_name, seconds=self.loaded_s, dtype=str(self.dtype),
            cuda=torch.cuda.is_available(), device=(torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"))

    def attach_lora(self, r=16, alpha=32, dropout=0.05):
        from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
        if self.load_4bit:
            self.model = prepare_model_for_kbit_training(self.model)
        self.model.gradient_checkpointing_enable()
        try:
            self.model.enable_input_require_grads()
        except Exception:
            pass
        cfg = LoraConfig(r=r, lora_alpha=alpha, lora_dropout=dropout, bias="none", task_type="CAUSAL_LM",
                         target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
        self.model = get_peft_model(self.model, cfg)
        trainable = sum(p.numel() for p in self.model.parameters() if p.requires_grad)
        total = sum(p.numel() for p in self.model.parameters())
        log("lora_attached", trainable=trainable, total_params=total)
        return trainable


def train_sft(lm: LoadedModel, pb: PromptBuilder, rows: list[dict], out_adapter: Path,
              steps=120, grad_accum=4, lr=1e-4, max_len=448, seed=7):
    model = lm.model
    model.train()
    model.config.use_cache = False
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.01)
    rng = random.Random(seed)
    pad_id = lm.tok.pad_token_id if lm.tok.pad_token_id is not None else lm.tok.eos_token_id
    device = next(model.parameters()).device
    use_amp = torch.cuda.is_available()
    amp_dtype = torch.float16 if use_amp and torch.cuda.get_device_capability(0)[0] < 8 else torch.bfloat16
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp and amp_dtype == torch.float16)
    t0 = time.time()
    total_loss = 0.0
    examples_seen = 0
    tokens_seen = 0
    opt.zero_grad()
    for step in range(1, steps + 1):
        batch_loss = 0.0
        for a in range(grad_accum):
            rec = rng.choice(rows)
            ids, labels = pb.encode_sft(rec, max_len)
            examples_seen += 1
            tokens_seen += len(ids)
            x = torch.tensor([ids], dtype=torch.long, device=device)
            y = torch.tensor([labels], dtype=torch.long, device=device)
            with torch.amp.autocast("cuda", dtype=amp_dtype, enabled=use_amp):
                out = model(input_ids=x, labels=y)
                loss = out.loss / grad_accum
            if use_amp and amp_dtype == torch.float16:
                scaler.scale(loss).backward()
            else:
                loss.backward()
            batch_loss += float(loss.detach().cpu())
        if use_amp and amp_dtype == torch.float16:
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            scaler.step(opt)
            scaler.update()
        else:
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()
        opt.zero_grad(set_to_none=True)
        total_loss += batch_loss
        if step % 20 == 0 or step == 1 or step == steps:
            log("sft_step", step=step, steps=steps, loss=round(batch_loss, 4), elapsed_s=round(time.time() - t0, 1))
    model.eval()
    model.config.use_cache = True
    out_adapter.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(out_adapter))
    tok_dir = out_adapter / "tokenizer"
    lm.tok.save_pretrained(str(tok_dir))
    meta = {"steps": steps, "grad_accum": grad_accum, "lr": lr, "examples_seen": examples_seen,
            "tokens_seen": tokens_seen, "final_loss_avg": round(total_loss / max(1, steps), 4),
            "seconds": round(time.time() - t0, 1), "adapter": str(out_adapter)}
    (out_adapter / "train_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def logprob_sum(model, ids, labels, device, amp_dtype=None, use_amp=False):
    x = torch.tensor([ids], dtype=torch.long, device=device)
    y = torch.tensor([labels], dtype=torch.long, device=device)
    with torch.amp.autocast("cuda", dtype=amp_dtype, enabled=use_amp):
        logits = model(input_ids=x).logits[:, :-1, :].float()
    logp = torch.log_softmax(logits, dim=-1)
    tgt = y[:, 1:]
    mask = (tgt != -100)
    safe = tgt.clamp(min=0)
    gathered = logp.gather(-1, safe.unsqueeze(-1)).squeeze(-1)
    return float((gathered * mask).sum().item())


def train_dpo(lm: LoadedModel, pb: PromptBuilder, pairs: list[dict], out_adapter: Path,
              steps=60, lr=5e-5, beta=0.1, max_len=384, seed=11):
    model = lm.model
    device = next(model.parameters()).device
    use_amp = torch.cuda.is_available()
    amp_dtype = torch.float16 if use_amp and torch.cuda.get_device_capability(0)[0] < 8 else torch.bfloat16
    rng = random.Random(seed)
    # pre-tokenize pairs with prompt derived from the context-only input
    usable = []
    for p in pairs:
        rec = {"input": p["input_context"], "target": {"text": p["chosen"]}}
        c_ids, c_lab = pb.encode_pair(rec, p["chosen"], max_len)
        r_ids, r_lab = pb.encode_pair(rec, p["rejected"], max_len)
        if len(c_ids) < 8 or len(r_ids) < 8:
            continue
        usable.append((c_ids, c_lab, r_ids, r_lab))
    if not usable:
        return {"steps": 0, "note": "no_usable_pairs"}
    rng.shuffle(usable)
    # reference (base adapter disabled) logprobs
    model.eval()
    ref_c, ref_r = [], []
    for c_ids, c_lab, r_ids, r_lab in usable:
        with torch.no_grad(), model.disable_adapter():
            ref_c.append(logprob_sum(model, c_ids, c_lab, device, amp_dtype, use_amp))
            ref_r.append(logprob_sum(model, r_ids, r_lab, device, amp_dtype, use_amp))
    model.train()
    model.config.use_cache = False
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.0)
    t0 = time.time()
    losses = []
    for step in range(1, min(steps, len(usable)) + 1):
        idx = rng.randrange(len(usable))
        c_ids, c_lab, r_ids, r_lab = usable[idx]
        x_c = torch.tensor([c_ids], dtype=torch.long, device=device)
        y_c = torch.tensor([c_lab], dtype=torch.long, device=device)
        x_r = torch.tensor([r_ids], dtype=torch.long, device=device)
        y_r = torch.tensor([r_lab], dtype=torch.long, device=device)

        def diff_lp(x, y):
            logits = model(input_ids=x).logits[:, :-1, :].float()
            lp = torch.log_softmax(logits, dim=-1)
            tgt = y[:, 1:]
            mask = (tgt != -100)
            g = lp.gather(-1, tgt.clamp(min=0).unsqueeze(-1)).squeeze(-1)
            return (g * mask).sum()

        pi_c_t = diff_lp(x_c, y_c)
        pi_r_t = diff_lp(x_r, y_r)
        delta = (pi_c_t - ref_c[idx]) - (pi_r_t - ref_r[idx])
        loss = -torch.nn.functional.logsigmoid(beta * delta)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        opt.step()
        opt.zero_grad(set_to_none=True)
        losses.append(float(loss.detach().cpu()))
        if step % 10 == 0 or step == 1:
            log("dpo_step", step=step, loss=round(losses[-1], 4), elapsed_s=round(time.time() - t0, 1))
    model.eval()
    model.config.use_cache = True
    out_adapter.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(out_adapter))
    lm.tok.save_pretrained(str(out_adapter / "tokenizer"))
    meta = {"steps": len(losses), "pairs": len(usable), "beta": beta,
            "final_loss_avg": round(sum(losses[-20:]) / max(1, len(losses[-20:])), 4),
            "seconds": round(time.time() - t0, 1), "adapter": str(out_adapter)}
    (out_adapter / "train_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


@torch.no_grad()
def generate_batch(lm: LoadedModel, pb: PromptBuilder, rows: list[dict], max_new_tokens=40):
    model = lm.model
    model.eval()
    device = next(model.parameters()).device
    outs = []
    t0 = time.time()
    for rec in rows:
        prompt = pb.text(rec, True)
        enc = lm.tok(prompt, return_tensors="pt", add_special_tokens=False)
        enc = {k: v.to(device) for k, v in enc.items()}
        t1 = time.time()
        with torch.amp.autocast("cuda", dtype=lm.dtype, enabled=torch.cuda.is_available()):
            gen = model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False,
                                 pad_token_id=lm.tok.pad_token_id, eos_token_id=lm.tok.eos_token_id)
        dt = time.time() - t1
        new_ids = gen[0][enc["input_ids"].shape[1]:]
        text = lm.tok.decode(new_ids, skip_special_tokens=True).strip()
        outs.append({
            "id": rec["id"], "video_id": rec.get("video_id"), "split": rec.get("split"),
            "game_title": rec["input"].get("game_title"), "genre": rec["input"].get("genre"),
            "input": rec["input"], "reference": rec["target"],
            "generated": text, "latency_s": round(dt, 4),
            "output_tokens": int(len(new_ids)),
        })
    total = time.time() - t0
    log("generated", n=len(rows), seconds=round(total, 1), avg_s=round(total / max(1, len(rows)), 3))
    return outs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--model", default="Qwen/Qwen3-1.7B")
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--steps", type=int, default=120)
    ap.add_argument("--grad-accum", type=int, default=4)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--dpo-steps", type=int, default=60)
    ap.add_argument("--max-train", type=int, default=2400)
    ap.add_argument("--eval-n", type=int, default=32)
    ap.add_argument("--seed", type=int, default=20261223)
    ap.add_argument("--conditions", default="A,B,C,D,E")
    ap.add_argument("--skip-train", action="store_true")
    args = ap.parse_args()
    data = Path(args.data_dir)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    conds = [c.strip() for c in args.conditions.split(",") if c.strip()]
    gpu_info = {
        "torch": torch.__version__, "cuda": torch.cuda.is_available(),
        "cuda_version": torch.version.cuda,
        "device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu",
        "vram_total_gb": round(torch.cuda.get_device_properties(0).total_memory / 1e9, 2) if torch.cuda.is_available() else 0,
    }
    (out / "gpu_info.json").write_text(json.dumps(gpu_info, ensure_ascii=False, indent=2), encoding="utf-8")
    log("gpu_info", **gpu_info)

    human_train = load_jsonl(data / "next_utterance_train.jsonl", args.max_train)
    human_val = load_jsonl(data / "next_utterance_val.jsonl", 300)
    test = load_jsonl(data / "next_utterance_test.jsonl")
    synth_train = load_jsonl(data / "synthetic_train.jsonl", args.max_train)
    quality_pairs = load_jsonl(data / "quality_pairs_train.jsonl", 400)

    # deterministic evaluation subset balanced per test game (unseen games)
    by_game = {}
    for r in test:
        by_game.setdefault(r["video_id"], []).append(r)
    eval_rows = []
    per_game = max(1, math.ceil(args.eval_n / max(1, len(by_game))))
    for vid, rows in sorted(by_game.items()):
        rows = rows[:]
        rng.shuffle(rows)
        eval_rows.extend(rows[:per_game])
    eval_rows = eval_rows[: args.eval_n]
    log("data", human_train=len(human_train), synth=len(synth_train), test=len(test), eval=len(eval_rows),
        quality_pairs=len(quality_pairs), test_games=list(by_game))
    all_gens = {}
    summary = {"model": args.model, "gpu_info": gpu_info, "conditions": {}, "eval_n": len(eval_rows)}

    if "A" in conds:
        lm = LoadedModel(args.model, load_4bit=args.load_4bit)
        pb = PromptBuilder(lm.tok)
        t0 = time.time()
        gens = generate_batch(lm, pb, eval_rows)
        all_gens["A"] = gens
        summary["conditions"]["A"] = {"type": "base_prompt_only", "seconds": round(time.time() - t0, 1),
                                      "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2) if torch.cuda.is_available() else 0}
        write_gens(out, "A", gens)
        del lm, pb
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    def run_sft_condition(name, rows, steps):
        lm2 = LoadedModel(args.model, load_4bit=args.load_4bit)
        pb2 = PromptBuilder(lm2.tok)
        lm2.attach_lora()
        meta = train_sft(lm2, pb2, rows, out / f"adapter_{name}", steps=steps, grad_accum=args.grad_accum,
                         lr=args.lr, seed=args.seed + ord(name))
        t0 = time.time()
        gens = generate_batch(lm2, pb2, eval_rows)
        all_gens[name] = gens
        write_gens(out, name, gens)
        summary["conditions"][name] = {"type": "lora_sft", "train_records": len(rows), "train": meta,
                                       "eval_seconds": round(time.time() - t0, 1),
                                       "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2) if torch.cuda.is_available() else 0}
        return lm2, pb2

    if "B" in conds:
        rows = synth_train[: len(human_train)] if human_train else synth_train[: args.max_train]
        m, p = run_sft_condition("B", rows, args.steps)
        del m, p
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    if "C" in conds:
        m, p = run_sft_condition("C", human_train, args.steps)
        del m, p
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    if "D" in conds:
        n = max(1, min(len(human_train), len(synth_train)))
        half = n // 2
        mix = human_train[: n - half] + synth_train[:half]
        rng.shuffle(mix)
        d_model, d_pb = run_sft_condition("D", mix, args.steps)
        if "E" in conds:
            meta = train_dpo(d_model, d_pb, quality_pairs, out / "adapter_E", steps=args.dpo_steps,
                             lr=5e-5, beta=0.1, seed=args.seed + 5)
            t0 = time.time()
            gens = generate_batch(d_model, d_pb, eval_rows)
            all_gens["E"] = gens
            write_gens(out, "E", gens)
            summary["conditions"]["E"] = {"type": "lora_sft_plus_dpo", "dpo": meta,
                                          "eval_seconds": round(time.time() - t0, 1),
                                          "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2) if torch.cuda.is_available() else 0}
        del d_model, d_pb
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    (out / "train_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    log("job_done", conditions=list(summary["conditions"]))
    return 0


def write_gens(out: Path, name: str, gens):
    with (out / f"generations_{name}.jsonl").open("w", encoding="utf-8") as f:
        for g in gens:
            f.write(json.dumps(g, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    sys.exit(main())

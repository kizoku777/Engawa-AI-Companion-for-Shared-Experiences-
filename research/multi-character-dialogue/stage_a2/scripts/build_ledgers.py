#!/usr/bin/env python3
"""Build GPU_RESOURCE_LEDGER.json and TOKEN_USAGE_LEDGER.json from Stage A2 logs/artifacts."""
from __future__ import annotations
import argparse, glob, json, os, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # stage_a2


def load_jsonl(p):
    if not Path(p).exists(): return []
    out = []
    with open(p, encoding="utf-8") as f:
        for l in f:
            if l.strip():
                try: out.append(json.loads(l))
                except Exception: pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cu-start", type=float, default=271.07)
    ap.add_argument("--cu-end", type=float, required=True)
    ap.add_argument("--out-dir", default=str(ROOT))
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    data = ROOT / "data"; results = ROOT / "results"; logs = ROOT / "logs"; models = ROOT / "models"
    # ---------------- GPU ledger
    usage_log = []
    if (logs / "cu_usage_log.jsonl").exists():
        usage_log = load_jsonl(logs / "cu_usage_log.jsonl")
    used = round(args.cu_start - args.cu_end, 2)
    gpu_ledger = {
        "provider": "Google Colab", "gpu": "NVIDIA L4 22.03 GiB (A100 attempt returned HTTP 503 earlier)", "rate_cu_per_hr_measured": 2.73,
        "cu_start": args.cu_start, "cu_end": args.cu_end, "cu_used_total": used, "cu_budget_max": 50.0, "reserve_requirement_min": 30.0,
        "reserve_ok": args.cu_end >= 30.0, "budget_ok": used <= 50.0,
        "paid_api_calls": 0, "paid_api_usd": 0.0, "additional_purchases": 0,
        "usage_checkpoints": usage_log,
        "phases": [
            {"phase": "A2-0 audit (local CPU)", "cu": 0.0, "note": "no GPU"},
            {"phase": "A2-1 teacher pilots", "note": "L4 session start; pilots + failed bf16/attempts; included in total CU"},
            {"phase": "A2-2 generation", "note": "Qwen3-8B 4bit 4032 conversations; generation_seconds=2734.8; interrupted at 4032 due time-box"},
            {"phase": "A2-2 extras/replan labels", "note": "unseen 360, turntaking 96 rerun, nopersona 32, replan labels 576"},
            {"phase": "A2-3 independent judge", "note": "Qwen2.5-14B-Instruct 4bit 180 samples (204.7s generation)"},
            {"phase": "A2-5 dynamic commentary", "note": "virtual 10h target + rendered-screen ablation + realtime 30min run"},
            {"phase": "A2-3/A2-6/A2-7 local CPU training/eval", "cu": 0.0, "note": "no GPU; embeddings/transformer fine-tune on local CPU"},
        ],
        "session_stop_verification": "verified 2026-12-22T05:49:57+09:00: colab sessions -> none; usage -> balance 263.18, rate 0.00/hr, active assignments 0. First session engawa-mcd-a2 and second session engawa-mcd-a2r were reclaimed/expired by Colab; no active sessions remain.",
        "notes": ["CU consumption is computed from measured Colab balance difference (start 271.07 -> final balance), matching `colab usage` checkpoints.",
                  "Only one active Colab session was permitted by the account; a parallel session attempt was refused (no extra CU).",
                  "Local CPU measurements are desktop CPU results, not Android device latency."]
    }
    # ---------------- Token ledger
    tok_info = {"note": "Teacher input/output counts come from generation state/metrics and logs. Training/evaluation token counts use Qwen3-8B tokenizer locally for text tokenization when available; unique token IDs for main generation from generation state."}
    try:
        from transformers import AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-8B", trust_remote_code=True)
    except Exception:
        tokenizer = None
    if tokenizer:
        tok_info["tokenizer"] = "Qwen/Qwen3-8B AutoTokenizer (local cache)"
    # main generation
    gen_state = json.loads((data / "teacher_gen.state.json").read_text(encoding="utf-8")) if (data / "teacher_gen.state.json").exists() else {}
    gen_rows = load_jsonl(data / "teacher_gen.jsonl")
    gen_in = gen_state.get("input_tokens", sum(r.get("tokens_in", 0) for r in gen_rows))
    gen_out = gen_state.get("output_tokens", sum(r.get("tokens_out", 0) for r in gen_rows))
    gen_uniq_in = len(gen_state.get("unique_input_token_ids", [])); gen_uniq_out = len(gen_state.get("unique_output_token_ids", []))
    # extras metrics: original file + turns rerun (turns rerun replaces old turns token counts)
    em = json.loads((data / "gen_extras_metrics.json").read_text(encoding="utf-8")) if (data / "gen_extras_metrics.json").exists() else {}
    em2 = json.loads((data / "gen_extras_metrics_turns_rerun.json").read_text(encoding="utf-8")) if (data / "gen_extras_metrics_turns_rerun.json").exists() else {}
    sec = {}
    if em.get("sections"): sec.update(em["sections"])
    if em2.get("sections", {}).get("turntaking", {}).get("tokens_in", 0) > 0:
        sec["turntaking"] = em2["sections"]["turntaking"]
    extras_in = sum(v.get("tokens_in", 0) for v in sec.values()); extras_out = sum(v.get("tokens_out", 0) for v in sec.values())
    # replan labels tokens: reconstruct prompts if module available
    replan_in = replan_out = 0
    replan_rows = load_jsonl(data / "gen_replan_labels.jsonl")
    if tokenizer and replan_rows:
        try:
            sys.path.insert(0, str(ROOT / "scripts"))
            import generate_replan_labels as grl
            recs = grl.build_records(8)
            sym = {r["id"]: r for r in replan_rows}
            for r in recs:
                if r["id"] not in sym: continue
                msgs_text = r["prompt"]
                replan_in += len(tokenizer.encode(msgs_text, add_special_tokens=False))
                replan_out += len(tokenizer.encode(sym[r["id"]].get("raw", ""), add_special_tokens=False))
        except Exception as e:
            tok_info["replan_token_note"] = f"reconstruct failed: {e}"
    # judge tokens: reconstruct prompts and outputs
    judge_rows = load_jsonl(results / "judge_scores.jsonl"); judge_in = judge_out = 0
    if tokenizer and judge_rows:
        try:
            sys.path.insert(0, str(ROOT / "scripts"))
            import teacher_judge as tj
            ds_rows = {}
            for split in ("train", "dev"):
                for r in load_jsonl(data / "a2_dataset" / f"{split}.jsonl"): ds_rows[r["id"]] = r
            for r in judge_rows:
                judge_out += len(tokenizer.encode(r.get("raw", ""), add_special_tokens=False))
                sr = ds_rows.get(r["id"])
                if sr:
                    user = tj.make_prompt(sr) + "\n\n" + tj.RUBRIC
                    msgs = [{"role": "system", "content": "あなたは公平で辛口な日本語会話評価者です。指定JSONのみ出力します。"}, {"role": "user", "content": user}]
                    try:
                        prompt = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
                    except TypeError:
                        prompt = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
                    judge_in += len(tokenizer.encode(prompt, add_special_tokens=False))
            tok_info["judge_input_note"] = "judge input prompt tokens reconstructed from dataset contexts + rubric and tokenized with Qwen tokenizer; output tokens tokenized from raw judge outputs"
        except Exception as e:
            tok_info["judge_token_note"] = str(e)
    # commentary summaries
    commentary = {}
    for name in ("commentary_virtual", "commentary_rendered", "commentary_realtime"):
        sm = results / f"{name}.summary.json"
        if sm.exists():
            d = json.loads(sm.read_text(encoding="utf-8"))
            if "runs" in d:
                tin = sum(x.get("tokens_in", 0) for x in d["runs"]); tout = sum(x.get("tokens_out", 0) for x in d["runs"])
                commentary[name] = {"runs": len(d["runs"]), "tokens_in": tin, "tokens_out": tout, "virtual_hours_total": d.get("virtual_hours_total"),
                                    "teacher_seconds": round(sum(x.get("teacher_seconds", 0) for x in d["runs"]), 2)}
            else:
                commentary[name] = {"tokens_in": d.get("tokens_in", d.get("tokens_in_reconstructed", 0)), "tokens_out": d.get("tokens_out", d.get("tokens_out_tokenized", 0)),
                                    "minutes": d.get("minutes", d.get("observed_wall_minutes")), "wall_seconds": d.get("wall_seconds", d.get("observed_wall_seconds")),
                                    "note": d.get("note")}
    comm_in = sum(v.get("tokens_in", 0) for v in commentary.values()); comm_out = sum(v.get("tokens_out", 0) for v in commentary.values())
    # training tokens
    quality = json.loads((results / "quality_full/model_comparison.json").read_text(encoding="utf-8")) if (results / "quality_full/model_comparison.json").exists() else {}
    train_rows = load_jsonl(data / "a2_dataset/train.jsonl"); dev_rows = load_jsonl(data / "a2_dataset/dev.jsonl"); test_rows = load_jsonl(data / "a2_dataset/test.jsonl")
    def count_tokens(rows):
        if not tokenizer or not rows: return 0
        return int(sum(len(tokenizer.encode(r["dialogue_text"], add_special_tokens=False)) for r in rows))
    tr_tok = count_tokens(train_rows); dv_tok = count_tokens(dev_rows); te_tok = count_tokens(test_rows)
    ft_train_n = 2000; ft_epochs = 2; avg_tok = (tr_tok / len(train_rows)) if train_rows else 0
    ft_tokens_epoch_processed = int(round(ft_train_n * avg_tok * ft_epochs))
    unique_output_ids_all = set(gen_state.get("unique_output_token_ids", []))
    if tokenizer:
        for r in gen_rows[:2000]:
            if r.get("parse_ok"):
                unique_output_ids_all.update(tokenizer.encode(r.get("raw", ""), add_special_tokens=False))
    ledger = {
        "definitions": {
            "teacher_input_tokens": "sum of model input tokens counted during teacher generation / judge / commentary",
            "teacher_generated_tokens": "sum of model output tokens generated by teacher/judge",
            "unique_tokens_vs_epoch_processed": "unique = distinct token IDs/text n-grams in corpus; epoch_processed = tokens multiplied by training epochs (same data repeated counted each epoch)",
            "training_tokens": "tokens processed in neural training (ruri-v3-30m fine-tune: 2,000 stratified train dialogues x 2 epochs; other models are TF-IDF/embeddings/lightweight with token counts reported separately)",
            "evaluation_tokens": "tokens in sealed dev/test dialogues evaluated by text models; judge/commentary outputs counted under their own entries"
        },
        "main_dialogue_generation": {"records": len(gen_rows), "teacher_input_tokens": gen_in, "teacher_generated_tokens": gen_out,
                                     "unique_input_token_ids": gen_uniq_in, "unique_output_token_ids": gen_uniq_out,
                                     "generation_seconds": gen_state.get("generation_seconds")},
        "extras": {"sections": sec, "teacher_input_tokens": extras_in, "teacher_generated_tokens": extras_out},
        "replan_labels": {"records": len(replan_rows), "teacher_input_tokens_reconstructed": replan_in, "teacher_generated_tokens_reconstructed": replan_out},
        "independent_judge": {"records": len(judge_rows), "judge_model": "Qwen2.5-14B-Instruct 4bit", "judge_input_tokens_tokenized": judge_in, "judge_generated_tokens_tokenized": judge_out, "note": tok_info.get("judge_input_note")},
        "commentary": {"runs": commentary, "teacher_input_tokens": comm_in, "teacher_generated_tokens": comm_out},
        "teacher_totals": {"input_tokens": int(gen_in + extras_in + replan_in + comm_in + judge_in), "generated_tokens": int(gen_out + extras_out + replan_out + comm_out + judge_out),
                            "note": "includes teacher generation + judge input/output reconstructed from dataset; commentary virtual/rendered/real-time tokens from logs"},
        "training": {"unique_corpus_dialogues": len(train_rows), "unique_train_text_tokens_approx": tr_tok,
                     "neural_finetune_train_n": ft_train_n, "neural_finetune_epochs": ft_epochs,
                     "neural_finetune_epoch_processed_tokens": ft_tokens_epoch_processed,
                     "other_models": "TF-IDF / embeddings / logistic / MLP / runtime; embedding encoders process train+dev+test once; RankNet reuses cached embeddings",
                     "cached_embedding_text_tokens_all_splits_once": tr_tok + dv_tok + te_tok},
        "evaluation": {"dev_dialogues": len(dev_rows), "dev_tokens_approx": dv_tok, "test_dialogues": len(test_rows), "test_tokens_approx": te_tok,
                       "sealed_test_evaluations": 1, "judge_train_n": 120, "judge_dev_n": 60},
        "tokenizer_note": tok_info,
        "budget": {"token_target_reference": 1_000_000_000, "tokens_used_actual_total": int(gen_in + gen_out + extras_in + extras_out + replan_in + replan_out + comm_in + comm_out + judge_in + judge_out + ft_tokens_epoch_processed),
                   "note": "Far below 1B reference target; we did not waste tokens to hit a target. Paid API calls remain 0/$0."}
    }
    (out_dir / "GPU_RESOURCE_LEDGER.json").write_text(json.dumps(gpu_ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "TOKEN_USAGE_LEDGER.json").write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"cu_used": used, "cu_end": args.cu_end, "teacher_in": ledger["teacher_totals"]["input_tokens"],
                      "teacher_out": ledger["teacher_totals"]["generated_tokens"], "train_neural": ft_tokens_epoch_processed}, ensure_ascii=False))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Independent-ish lightweight LLM quality judge for A4 latency/E2 outputs.

Uses a separate OSS model (default Qwen/Qwen2.5-3B-Instruct 4bit) on the same
owned GPU session; no paid API. Scores naturalness, interest, screen fit,
user reply, anti-repetition, semantic completeness and overall on 1-5, and is
explicitly auxiliary (human/stronger judge still required for final claims).
"""
from __future__ import annotations
import argparse
import json
import os
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C
from run_a4_latency_bench import HFStreamEngine, append_jsonl, now_iso, parse_str_list

KEYS = ["natural", "interest", "screen_fit", "user_reply", "repetition_low", "completeness", "overall"]
RUBRIC = (
    "あなたは日本語会話の独立評価者です。画面情報・ユーザー質問・候補の発言を読み、各項目を1〜5点で採点してください。\n"
    "1 natural: 日本語として自然で会話として不自然でない\n"
    "2 interest: 面白さ・掛け合いの新鮮さ（説明口調や復唱は低評価）\n"
    "3 screen_fit: 現在の画面・出来事に実際に即している（未来の捏造は低評価）\n"
    "4 user_reply: ユーザー質問がある場合、最初の発言が直接答えているか（1〜5、質問がなければ null）\n"
    "5 repetition_low: 同じ内容・言い換え・定型句の繰り返しがないか（繰り返しが少ないほど高得点）\n"
    "6 completeness: 2〜4個の実質的で文として完結した発言があるか（無意味な相槌・途中切れは低評価）\n"
    "7 overall: 総合的な会話体験（自然さ・面白さ・画面整合）\n"
    "各項目は1〜5の整数で必ず採点する（user_replyのみ質問なしはnull）。全項目を1に固定せず、発言の実際の出来に応じて差をつける。理由は30字以内。\n"
    "出力は次のJSONオブジェクトのみ（<1-5>を実際の1〜5の整数に置換、スキーマの値をそのままコピーしない）。説明・コードフェンス禁止: "
    '{"natural":<1-5>,"interest":<1-5>,"screen_fit":<1-5>,"user_reply":<1-5 or null>,"repetition_low":<1-5>,"completeness":<1-5>,"overall":<1-5>,"reason":"30字以内の理由"}'
)


def load_rows(paths: list[str]) -> list[dict]:
    rows = []
    for p in paths:
        pp = Path(p)
        if not pp.exists():
            continue
        with open(pp, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    try:
                        rows.append(json.loads(line))
                    except Exception:
                        pass
    return rows


def select_samples(rows: list[dict], max_total: int = 64) -> list[dict]:
    latency = [r for r in rows if r.get("schema") == "engawa-a4-latency-v1" and not r.get("failure")]
    e2 = [r for r in rows if r.get("schema") == "engawa-a4-e2-v1" and (r.get("method_success") or r.get("events"))]
    # E2 rows contain nested calls_detail; only keep top-level if it has events/raw (B/D/E/F/G) or synthesize from priority/events for A/C.
    selected: list[dict] = []
    models = sorted({str(r.get("model")) for r in rows if r.get("model")})
    for model in models:
        lm = [r for r in latency if str(r.get("model")) == model]
        if lm:
            caps = sorted({r.get("cap") for r in lm})
            chosen_caps = [c for c in (48, 96) if c in caps] or caps[:2]
            fmts = sorted({r.get("format") for r in lm})
            modes = sorted({r.get("mode") for r in lm})
            scs = sorted({r.get("scenario_id") for r in lm})
            # Prefer a user-question scenario so user_reply is measured.
            user_sc = [r.get("scenario_id") for r in lm if r.get("user_question_present")]
            sc_pick = [user_sc[0]] if user_sc else ([scs[0]] if scs else [])
            for cap in chosen_caps:
                for fmt in fmts:
                    for mode in modes:
                        for sc in sc_pick:
                            match = [r for r in lm if r.get("cap") == cap and r.get("format") == fmt and r.get("mode") == mode and r.get("scenario_id") == sc]
                            if match:
                                selected.append(match[0])
        em = [r for r in e2 if str(r.get("model")) == model]
        if em:
            methods = sorted({r.get("e2_method") for r in em})
            modes = sorted({r.get("mode") for r in em})
            m0 = "duo" if "duo" in modes else (modes[0] if modes else None)
            m1 = "single" if "single" in modes else m0
            for meth in methods:
                for mode in dict.fromkeys([m0, m1]):
                    match = [r for r in em if r.get("e2_method") == meth and r.get("mode") == mode]
                    if match:
                        selected.append(match[0])
    # de-duplicate, cap total while preserving model coverage roughly
    out = []
    seen = set()
    for r in selected:
        k = id(r)
        row_key = (r.get("model"), r.get("scenario_id"), r.get("mode"), r.get("format"), r.get("cap"), r.get("e2_method"), r.get("request_key"))
        if row_key in seen:
            continue
        seen.add(row_key)
        out.append(r)
    if max_total and len(out) > max_total:
        # keep proportional-ish: take round-robin across model/source groups
        groups = defaultdict(list)
        for r in out:
            groups[(r.get("model"), "e2" if r.get("schema") == "engawa-a4-e2-v1" else "lat")].append(r)
        rr = []
        idxs = {k: 0 for k in groups}
        while len(rr) < max_total:
            added = False
            for k in sorted(groups):
                if idxs[k] < len(groups[k]) and len(rr) < max_total:
                    rr.append(groups[k][idxs[k]]); idxs[k] += 1; added = True
            if not added:
                break
        out = rr
    return out


def candidate_text(row: dict) -> tuple[str, list]:
    events = row.get("events") or []
    if row.get("schema") == "engawa-a4-e2-v1" and not events:
        # A_serial/C_prefetch store events at top-level? use calls_detail last/top raw fallback
        cd = row.get("calls_detail") or []
        if cd:
            events = []
            for c in cd:
                if isinstance(c, dict) and c.get("schema") == "engawa-a4-e2-v1":
                    events += c.get("events") or []
                elif isinstance(c, dict):
                    events += c.get("events") or []
            if row.get("e2_method") == "C_prefetch":
                events = events[:4]
    if events:
        txt = "\n".join(f"{e.get('speaker', '?')}: {e.get('text', '')}" for e in events if e.get("text"))
    else:
        txt = str(row.get("raw", ""))[:600]
    return txt, events


def build_judge_prompt(row: dict) -> str:
    sc = C.scenario_for_mode(next((s for s in C.SCENARIOS if s["id"] == row.get("scenario_id")), C.SCENARIOS[0]), row.get("mode", "duo"))
    screen = row.get("screen") or sc.get("screen", {})
    history = row.get("history") or sc.get("history", [])
    user_q = row.get("user_question") or sc.get("user_question")
    ctext, _ = candidate_text(row)
    lines = [
        f"【モード】{row.get('mode', 'duo')}",
        f"【キャラクターA】{sc.get('persona_a', '')}",
    ]
    if row.get("mode") != "single":
        lines.append(f"【キャラクターB】{sc.get('persona_b', '')}")
    lines += [
        f"【場面】{sc.get('world', '')}",
        f"【現在の画面】{json.dumps(screen, ensure_ascii=False)}",
        "【直前の会話】" + (" / ".join(history) if history else "なし"),
        f"【ユーザー質問】{user_q if user_q else 'なし'}",
        "【採点対象の候補発言】",
        ctext if ctext.strip() else "(発言なし・空)",
        "指定JSONのみで採点。",
    ]
    return "\n".join(lines)


def parse_scores(raw: str) -> dict:
    t = (raw or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t); t = re.sub(r"\s*```$", "", t)
    m = re.search(r"\{.*\}", t, flags=re.S)
    frag = m.group(0) if m else t
    try:
        obj = json.loads(frag)
    except Exception:
        return {"parse_error": True, "reason": ""}
    out = {}
    for k in KEYS:
        v = obj.get(k)
        if v is not None and not isinstance(v, bool):
            try:
                out[k] = float(max(1, min(5, float(str(v).split()[0]))))
            except Exception:
                out[k] = None
        else:
            out[k] = None
    out["reason"] = str(obj.get("reason", ""))[:200]
    out["parse_error"] = False
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen2.5-3B-Instruct")
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--dtype", default="auto", choices=["auto", "float16", "bfloat16", "float32"])
    ap.add_argument("--results", nargs="+", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--max-samples", type=int, default=64)
    ap.add_argument("--batch-size", type=int, default=2)
    ap.add_argument("--max-new-tokens", type=int, default=100)
    ap.add_argument("--max-total-seconds", type=float, default=360.0)
    ap.add_argument("--allow-cpu", action="store_true")
    args = ap.parse_args()
    out_dir = Path(args.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / "judge_results.jsonl"
    summary_path = out_dir / "summary.json"
    meta_path = out_dir / "meta.json"
    if results_path.exists():
        results_path.unlink()
    rows = load_rows(args.results)
    samples = select_samples(rows, args.max_samples)
    print(f"A4_JUDGE_START model={args.model} rows={len(rows)} samples={len(samples)}", flush=True)
    t0 = time.perf_counter()
    engine = HFStreamEngine(args.model, load_4bit=args.load_4bit, use_prefix_cache=False, dtype=args.dtype, allow_cpu=args.allow_cpu)
    print(f"A4_JUDGE_MODEL_READY load_s={engine.load_seconds} gpu={engine.gpu_name} dtype={engine.compute_dtype}", flush=True)

    def make_chat(user_text: str) -> str:
        msgs = [{"role": "system", "content": RUBRIC}, {"role": "user", "content": user_text}]
        try:
            return engine.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        except TypeError:
            return engine.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)

    torch = engine.torch
    total_in = 0
    total_out = 0
    done = 0
    errors = 0
    meta = {"schema": "engawa-a4-latency-judge-meta-v1", "started_jst": now_iso(), "model": args.model, "gpu": engine.gpu_name,
            "dtype": str(engine.compute_dtype), "load_4bit": args.load_4bit, "torch": engine.torch.__version__,
            "transformers": engine.transformers_version, "load_seconds": engine.load_seconds, "samples": len(samples),
            "note": "Auxiliary OSS LLM judge (separate from policy model). Human/stronger independent judge still required for final claims."}
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for bi in range(0, len(samples), args.batch_size):
        if (time.perf_counter() - t0) > args.max_total_seconds:
            print("A4_JUDGE_TIME_GUARD", flush=True)
            break
        batch = samples[bi:bi + args.batch_size]
        chats = [make_chat(build_judge_prompt(r)) for r in batch]
        try:
            inp = engine.tok(chats, return_tensors="pt", padding=True, truncation=True, max_length=2048).to(engine.device)
            t_g = time.perf_counter()
            with torch.inference_mode():
                gen = engine.model.generate(**inp, max_new_tokens=args.max_new_tokens, do_sample=False,
                                            pad_token_id=engine.tok.pad_token_id, eos_token_id=engine.tok.eos_token_id)
            raw_list = engine.tok.batch_decode(gen[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)
            gen_s = round(time.perf_counter() - t_g, 2)
        except Exception as e:
            errors += len(batch)
            for r in batch:
                rec = summarize_row(r, {"parse_error": True, "reason": f"generate_error:{type(e).__name__}:{e}"})
                append_jsonl(results_path, rec); done += 1
            print("A4_JUDGE_BATCH_ERROR", repr(e), flush=True)
            continue
        for k, (r, raw) in enumerate(zip(batch, raw_list)):
            scores = parse_scores(raw)
            rec = summarize_row(r, scores)
            rec["raw_judge"] = raw[:1200]
            rec["batch_gen_seconds"] = gen_s
            inp_tok = int((inp["input_ids"][k] != engine.tok.pad_token_id).sum().item())
            out_tok = int((gen[k, inp["input_ids"].shape[1]:] != engine.tok.pad_token_id).sum().item())
            rec["tokens_in"] = inp_tok; rec["tokens_out"] = out_tok
            total_in += inp_tok; total_out += out_tok
            append_jsonl(results_path, rec); done += 1
            print(f"A4_JUDGE_PROGRESS n={done}/{len(samples)} model={rec.get('model')} source={rec.get('source_type')} cfg={rec.get('config')} overall={scores.get('overall')} natural={scores.get('natural')} interest={scores.get('interest')} screen={scores.get('screen_fit')} user={scores.get('user_reply')} complete={scores.get('completeness')} parse_err={scores.get('parse_error')}", flush=True)

    judged = []
    if results_path.exists():
        with open(results_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    try: judged.append(json.loads(line))
                    except Exception: pass
    summary = summarize_judge(judged)
    meta.update({"finished_jst": now_iso(), "wall_seconds": round(time.perf_counter() - t0, 2), "samples_judged": done,
                 "errors": errors, "tokens_in": total_in, "tokens_out": total_out, "tokens_total": total_in + total_out,
                 "target_met": False})
    summary["meta"] = meta
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"A4_JUDGE_DONE samples={done} tokens_in={total_in} tokens_out={total_out} wall_s={meta['wall_seconds']}", flush=True)


def summarize_row(row: dict, scores: dict) -> dict:
    return {
        "schema": "engawa-a4-judge-v1",
        "timestamp_jst": now_iso(),
        "model": row.get("model"),
        "source_type": "e2" if row.get("schema") == "engawa-a4-e2-v1" else "latency",
        "scenario_id": row.get("scenario_id"),
        "mode": row.get("mode"),
        "format": row.get("format"),
        "cap": row.get("cap"),
        "e2_method": row.get("e2_method"),
        "config": f"cap{row.get('cap')}|{row.get('format')}|{row.get('mode')}" if row.get("schema") != "engawa-a4-e2-v1" else f"{row.get('e2_method')}|{row.get('mode')}",
        "scores": scores,
        "strict_success": row.get("strict_success"),
        "failure": row.get("failure"),
    }


def summarize_judge(rows: list[dict]) -> dict:
    def agg(rs: list[dict]) -> dict:
        parsed = [r for r in rs if not (r.get("scores") or {}).get("parse_error")]
        out = {"n": len(rs), "parse_rate": round(len(parsed) / max(1, len(rs)), 4), "judge_parse_errors": len(rs) - len(parsed)}
        for k in KEYS:
            vals = [float(r["scores"][k]) for r in parsed if isinstance((r.get("scores") or {}).get(k), (int, float))]
            out[k] = round(sum(vals) / len(vals), 3) if vals else None
        out["user_reply_n"] = len([r for r in parsed if isinstance((r.get("scores") or {}).get("user_reply"), (int, float))])
        return out
    groups = {"overall": rows}
    by_model = defaultdict(list); by_config = defaultdict(list); by_method = defaultdict(list)
    for r in rows:
        by_model[str(r.get("model"))].append(r)
        by_config[f"{r.get('model')}|{r.get('config')}"].append(r)
        if r.get("source_type") == "e2":
            by_method[f"{r.get('model')}|{r.get('e2_method')}|{r.get('mode')}"].append(r)
    return {"overall": agg(rows), "by_model": {k: agg(v) for k, v in by_model.items()},
            "by_config": {k: agg(v) for k, v in sorted(by_config.items())},
            "by_method": {k: agg(v) for k, v in sorted(by_method.items())}}


if __name__ == "__main__":
    main()

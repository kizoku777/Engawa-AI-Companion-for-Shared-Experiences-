#!/usr/bin/env python3
"""Run NVIDIA Nemotron 3.5 Decision 8B BF16 teacher on Colab GPU (A100+ only).

Requires transformers >= 5.23.0 with `pipeline("decision", trust_remote_code=True)`.
No paid API is used.  Every item requests option choice probabilities.

Modes:
  accuracy   : decision_attention_layout=state_sees_own_question (checkpoint default, one read per question)
  throughput : decision_attention_layout=state_sees_no_questions (state shared, faster on multi-question reads;
               on single-question pilot items it benchmarks the Deploy-layout alternative per model card)

Example:
  python scripts/run_nemotron_teacher.py --mode accuracy \\
      --output results/nemotron/accuracy_predictions.jsonl
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]
PILOT = RESEARCH_DIR / "data" / "pilot"
MODEL_ID = "nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16"
MODEL_REVISION = "cb83b363e8cbef0b2345a5f656eee0c5fc820146"


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", default=str(PILOT / "nemotron_inputs.jsonl"))
    ap.add_argument("--output", required=True)
    ap.add_argument("--model", default=MODEL_ID)
    ap.add_argument("--revision", default=MODEL_REVISION)
    ap.add_argument("--mode", choices=["accuracy", "throughput"], default="accuracy")
    ap.add_argument("--split", default=None)
    ap.add_argument("--axis", default=None)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--ids-file", default=None)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--max-input-tokens", type=int, default=8192)
    args = ap.parse_args()

    import torch
    from transformers import pipeline

    if not torch.cuda.is_available():
        raise SystemExit("CUDA is unavailable; Nemotron teacher must run on A100+ GPU.")
    torch.cuda.reset_peak_memory_stats()
    gpu_name = torch.cuda.get_device_name(0)
    vram_gb = torch.cuda.get_device_properties(0).total_memory / 1e9
    cap = torch.cuda.get_device_capability()
    print(f"GPU={gpu_name} VRAM={vram_gb:.1f}GB cap={cap} cuda={torch.cuda.is_available()}", flush=True)
    if cap[0] < 8:
        raise SystemExit("GPU compute capability below 8.0 (Ampere); refusing unsupported runtime.")
    allowed_gpu = any(x in gpu_name for x in ("A100", "H100", "H200", "L4"))
    if not allowed_gpu or ("L4" in gpu_name and vram_gb < 22.0):
        raise SystemExit(f"GPU not allowed (A100/H100/H200/L4 24GB only; T4 forbidden): {gpu_name} {vram_gb:.1f}GB")

    items = load_jsonl(Path(args.inputs))
    if args.split:
        items = [x for x in items if x.get("split") == args.split]
    if args.axis:
        axes = set(args.axis.split(","))
        items = [x for x in items if x.get("axis") in axes]
    if args.ids_file:
        raw = Path(args.ids_file).read_text(encoding="utf-8")
        ids = {l.strip().strip(",").strip('"') for l in raw.splitlines() if l.strip() and not l.strip().startswith(("{", "[", "#"))}
        items = [x for x in items if x["item_id"] in ids]
    if args.limit and args.limit > 0:
        items = items[: args.limit]

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out_path.exists() and not args.overwrite:
        for r in load_jsonl(out_path):
            if r.get("answers_ok"):
                done.add(r["item_id"])
    print(f"items={len(items)} already_done={len(done)} mode={args.mode}", flush=True)

    t_load0 = time.time()
    pipe = pipeline(
        "decision",
        model=args.model,
        revision=args.revision,
        trust_remote_code=True,
        device=0,
        dtype=torch.bfloat16,
    )
    load_s = time.time() - t_load0
    model = pipe.model if hasattr(pipe, "model") else pipe
    tokenizer = getattr(pipe, "tokenizer", None)
    if tokenizer is None:
        try:
            tokenizer = model._get_decision_tokenizer()
        except Exception:
            tokenizer = None
    print(f"loaded {args.model} in {load_s:.1f}s peak_vram={torch.cuda.max_memory_allocated()/1e9:.2f}GB", flush=True)

    layout = "state_sees_own_question" if args.mode == "accuracy" else "state_sees_no_questions"

    def run_one(state, questions, layout_name):
        with torch.inference_mode():
            return model.system_one(state=state, questions=questions, tokenizer=tokenizer,
                                    decision_attention_layout=layout_name)

    # tiny warmup on first item state copy (not saved)
    if items:
        try:
            _ = run_one(items[0]["state"], items[0]["questions"], layout)
        except Exception as exc:
            print(f"warmup warning: {type(exc).__name__}: {exc}", flush=True)

    meta_path = out_path.with_name(out_path.stem + "_meta.json")
    meta = {
        "schema": "engawa_nemotron_teacher_run_v1",
        "teacher_model": args.model,
        "teacher_revision": args.revision,
        "mode": args.mode,
        "decision_attention_layout": layout,
        "dtype": "bfloat16",
        "gpu_name": gpu_name,
        "gpu_vram_gb": vram_gb,
        "load_seconds": load_s,
        "inputs_path": str(args.inputs),
        "inputs_sha256": hashlib.sha256(Path(args.inputs).read_bytes()).hexdigest(),
        "n_selected": len(items),
        "started_unix": time.time(),
        "items": [],
    }
    lat = []
    with open(out_path, "a", encoding="utf-8") as fout:
        for idx, it in enumerate(items):
            iid = it["item_id"]
            if iid in done:
                continue
            t0 = time.time()
            error = None
            answers = None
            usage = None
            try:
                res = run_one(it["state"], it["questions"], layout)
                answers = res.get("answers")
                usage = res.get("usage")
                if not answers:
                    error = "empty_answers"
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
            elapsed = time.time() - t0
            if not error:
                lat.append(elapsed)
            rec = {
                "item_id": iid,
                "axis": it.get("axis"),
                "split": it.get("split"),
                "mode": args.mode,
                "answers_ok": error is None,
                "answers": answers,
                "usage": usage,
                "elapsed_s": elapsed,
                "error": error,
            }
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fout.flush()
            meta["items"].append({"item_id": iid, "error": error, "elapsed_s": elapsed, "usage": usage})
            if (idx + 1) % 10 == 0 or idx == len(items) - 1 or error:
                print(f"[{idx + 1}/{len(items)}] {iid} elapsed={elapsed:.3f}s total={sum(lat):.1f}s err={error}", flush=True)
    lat_sorted = sorted(lat)
    meta["finished_unix"] = time.time()
    meta["peak_vram_gb"] = torch.cuda.max_memory_allocated() / 1e9
    meta["summary"] = {
        "n_processed": len(meta["items"]),
        "n_errors": sum(1 for x in meta["items"] if x["error"]),
        "n_ok": len(lat),
        "elapsed_s_total": round(sum(lat), 3),
        "elapsed_s_mean": round(sum(lat) / len(lat), 4) if lat else None,
        "elapsed_s_p50": round(lat_sorted[len(lat_sorted) // 2], 4) if lat else None,
        "elapsed_s_p95": round(lat_sorted[min(len(lat_sorted) - 1, int(0.95 * (len(lat_sorted) - 1)))], 4) if lat else None,
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(meta["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

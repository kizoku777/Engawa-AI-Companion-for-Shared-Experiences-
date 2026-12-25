#!/usr/bin/env python3
"""4-bit weight-only (torchao INT4) proxy evaluation of official SenseNova-Decision-4B.

Reason: official GGUF Q4_K_M weights were downloaded and SHA256-verified, but the official C++ CUDA
build did not finish within the T4 Colab session (76 CUDA units on 2 vCPU), so GGUF inference is
UNVERIFIED. This script provides an on-GPU 4-bit weight-only measurement (different runtime from
GGUF, same checkpoint) for accuracy/memory/speed evidence, clearly labelled as a proxy.
"""
from __future__ import annotations
import argparse, base64, json, os, resource, subprocess, sys, time, traceback
from pathlib import Path
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
sys.path.insert(0, "/content/SenseNova-Decision")
try:
    import fla
    if not hasattr(fla, "__version__"): fla.__version__ = "0.6.2"
except Exception:
    pass
import torch
from sensenova_decision import load_model
sys.path.insert(0, "/content/scripts")
from eval_teacher import make_payload, parse_result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/content/sensenova_data")
    ap.add_argument("--out", default="/content/sensenova_out/int4_predictions.jsonl")
    ap.add_argument("--splits", default="val,test")
    ap.add_argument("--group-size", type=int, default=128)
    args = ap.parse_args()
    recs = [json.loads(l) for l in (Path(args.data) / "dataset_manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    todo = [r for r in recs if r["split"] in set(args.splits.split(","))]
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        done = {json.loads(l)["id"] for l in out.read_text(encoding="utf-8").splitlines() if l.strip()}
        todo = [r for r in todo if r["id"] not in done]
    print("INT4_TODO", len(todo), flush=True)
    if not todo:
        print("INT4_NOTHING", flush=True); return
    t0 = time.time()
    model = load_model("/content/models/SenseNova-Decision-4B", device="cuda")
    load_s = time.time() - t0
    # T4 has no native bf16: cast loaded weights to fp16 before 4-bit weight-only quantization.
    if torch.cuda.get_device_capability(0)[0] < 8:
        model.model.to(dtype=torch.float16)
    t1 = time.time()
    try:
        from torchao.quantization import quantize_
        # torchao 0.10.0 packs zero_points as bf16 when scales are fp16 on T4; cast zeros to scale dtype.
        import torchao.quantization.utils as qutils
        _orig_pack = qutils.pack_tinygemm_scales_and_zeros
        def _patched_pack(scales, zeros, dtype=torch.bfloat16):
            return _orig_pack(scales, zeros.to(dtype=dtype), dtype)
        qutils.pack_tinygemm_scales_and_zeros = _patched_pack
        try:
            from torchao.quantization import int4_weight_only
            cfg = int4_weight_only(group_size=args.group_size)
            mode = "int4_weight_only"
        except Exception:
            from torchao.quantization import Int4WeightOnlyConfig
            cfg = Int4WeightOnlyConfig(group_size=args.group_size)
            mode = "Int4WeightOnlyConfig"
        quantize_(model.model, cfg)
        quant_s = time.time() - t1
        print("INT4_QUANTIZED", mode, round(quant_s, 2), "vram_alloc_GB", round(torch.cuda.memory_allocated() / 2**30, 3),
              "vram_peak_GB", round(torch.cuda.max_memory_allocated() / 2**30, 3), flush=True)
    except Exception as e:
        print("INT4_QUANTIZE_ERROR", type(e).__name__, str(e)[:1000], flush=True)
        traceback.print_exc(); raise
    f = out.open("a", encoding="utf-8"); lat = []
    t2 = time.time()
    for i, r in enumerate(todo):
        jpeg = (Path(args.data) / r["image_rel"]).read_bytes()
        ts = time.time(); err = None
        try:
            res = model.predict(make_payload(jpeg)); parsed = parse_result(res)
        except Exception as e:
            parsed = None; err = f"{type(e).__name__}: {str(e)[:500]}"
            traceback.print_exc()
            if "out of memory" in str(e).lower(): raise
        dt = time.time() - ts
        row = {"id": r["id"], "source_id": r["source_id"], "split": r["split"], "category": r["category"],
               "frame_idx": r["frame_idx"], "latency_s": round(dt, 4), "error": err,
               "vram_peak_GB": round(torch.cuda.max_memory_allocated() / 2**30, 3)}
        if parsed: row.update(parsed)
        f.write(json.dumps(row, ensure_ascii=False) + "\n"); f.flush()
        if parsed: lat.append(dt)
        if i == 0 or (i + 1) % 10 == 0:
            avg = sum(lat[-10:]) / max(1, len(lat[-10:]))
            print("INT4_PROGRESS", json.dumps({"i": i + 1, "n": len(todo), "id": r["id"], "speak": None if not parsed else round(parsed["speak"], 3),
                  "scene": None if not parsed else parsed["scene"], "latency_s": round(dt, 3), "avg10_s": round(avg, 3),
                  "elapsed_s": round(time.time() - t2, 1), "eta_s": round(avg * (len(todo) - i - 1), 1),
                  "vram_peak_GB": row["vram_peak_GB"], "error": err}, ensure_ascii=False), flush=True)
    f.close()
    print("INT4_DONE", json.dumps({"load_s": round(load_s, 2), "quant_s": round(quant_s, 2), "n": len(lat),
          "latency_mean_s": round(sum(lat) / max(1, len(lat)), 4),
          "latency_median_s": round(sorted(lat)[len(lat)//2], 4) if lat else None,
          "vram_peak_GB": round(torch.cuda.max_memory_allocated() / 2**30, 3),
          "peak_rss_MB": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

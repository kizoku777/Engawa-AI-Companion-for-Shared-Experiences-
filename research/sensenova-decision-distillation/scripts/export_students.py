#!/usr/bin/env python3
"""Export distilled students to ONNX (FP32/FP16/INT8) and LiteRT/TFLite (FP32/INT8)."""
from __future__ import annotations
import argparse, hashlib, json, subprocess, sys, time, traceback
from pathlib import Path
import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from student_models import SmallStudent, ConvNextStudent, ExportWrapper, SCENES, FEATURE_KEYS


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def load_core(ckpt_path):
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    if ck["model_type"] == "small":
        core = SmallStudent(ck["backbone"], numeric_dim=ck.get("numeric_dim", 0), hidden=ck.get("hidden", 128), pretrained=False)
    elif ck["model_type"] == "m1gb":
        core = ConvNextStudent(ck.get("model_id", "convnext_base.fb_in22k_ft_in1k"), hidden=ck.get("hidden", 512), pretrained=True)
    else:
        raise ValueError(ck["model_type"])
    core.load_state_dict(ck["state_dict"])
    core.eval()
    return core, ck


def onnx_export(wrapper, inputs, path, input_names, numeric):
    import torch.onnx
    kwargs = dict(input_names=input_names, output_names=["speak", "scene_probs", "bbox"], opset_version=17, do_constant_folding=True)
    try:
        torch.onnx.export(wrapper, inputs if numeric else inputs[0], str(path), dynamo=False, **kwargs)
    except Exception as e:
        print("ONNX_LEGACY_FAIL", type(e).__name__, str(e)[:300], flush=True)
        torch.onnx.export(wrapper, tuple(inputs), str(path), dynamo=True, **kwargs)


def run_onnx(session, img, nums):
    feeds = {"image": img}
    if nums is not None: feeds["numeric"] = nums
    return session.run(None, feeds)


def run_tflite(interp, img, nums):
    interp.allocate_tensors()
    ins = interp.get_input_details()
    outs = interp.get_output_details()
    arrs = [img, nums] if nums is not None else [img]
    for d, a in zip(ins, arrs):
        interp.set_tensor(d["index"], a.astype(d["dtype"]))
    interp.invoke()
    return [interp.get_tensor(o["index"]) for o in outs]


def convert_tflite(wrapper, inputs, path, numeric):
    import litert_torch
    sample = inputs if numeric else (inputs[0],)
    edge = litert_torch.convert(wrapper, sample)
    edge.export(str(path))
    return True


def quantize_tflite(float_path, out_path):
    from litert_quantizer import quantizer, recipe
    if Path(out_path).exists():
        Path(out_path).unlink()
    qt = quantizer.Quantizer(str(float_path))
    qt.load_quantization_recipe(recipe.dynamic_wi8_afp32())
    q = qt.quantize()
    q.export_model(str(out_path))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--out", default="/content/sensenova_out/exports")
    ap.add_argument("--image-size", default="")
    ap.add_argument("--skip-tflite", action="store_true")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    print("STEP load_core", args.name, args.ckpt, flush=True)
    core, ck = load_core(args.ckpt)
    print("STEP loaded", ck.get("model_type"), flush=True)
    numeric = ck.get("numeric_dim", 0) > 0
    wrapper = ExportWrapper(core, numeric=numeric).eval()
    if ck["model_type"] == "m1gb":
        shape = (1, 3, 224, 224)
    else:
        shape = (1, 3, 160, 256) if not args.image_size else tuple(int(x) for x in args.image_size.split("x"))
        if len(shape) == 3: shape = (1, 3, shape[1], shape[2])
    torch.manual_seed(1)
    img = torch.randn(*shape)
    nums = torch.randn(1, len(FEATURE_KEYS)) if numeric else None
    with torch.no_grad():
        ref = wrapper(img, nums) if numeric else wrapper(img)
    ref_np = [x.detach().cpu().numpy() for x in ref]
    meta = {"name": args.name, "model_type": ck["model_type"], "numeric": numeric, "input_shape": list(shape),
            "n_params": int(sum(p.numel() for p in core.parameters())), "files": {}, "parity": {}, "errors": {}}
    np.save(out / f"{args.name}_sample_image.npy", img.numpy())
    if nums is not None: np.save(out / f"{args.name}_sample_numeric.npy", nums.numpy())
    # ONNX FP32
    onnx32 = out / f"{args.name}_fp32.onnx"
    print("STEP onnx_fp32", flush=True)
    try:
        inputs = (img, nums) if numeric else (img,)
        onnx_export(wrapper, inputs, onnx32, ["image", "numeric"] if numeric else ["image"], numeric)
        meta["files"][onnx32.name] = {"bytes": onnx32.stat().st_size, "MB": round(onnx32.stat().st_size / 1e6, 3), "sha256": sha256(onnx32)}
        import onnxruntime as ort
        sess = ort.InferenceSession(str(onnx32), providers=["CPUExecutionProvider"])
        o = run_onnx(sess, img.numpy(), nums.numpy() if numeric else None)
        meta["parity"]["onnx_fp32"] = {"max_abs_diff": [float(np.max(np.abs(a - b))) for a, b in zip(ref_np, o)], "ok": all(np.allclose(a, b, atol=2e-3) for a, b in zip(ref_np, o))}
    except Exception as e:
        meta["errors"]["onnx_fp32"] = f"{type(e).__name__}: {str(e)[:500]}"; traceback.print_exc()
    # FP16 ONNX
    onnx16 = out / f"{args.name}_fp16.onnx"
    if onnx32.exists():
        try:
            from onnxconverter_common import float16
            import onnx
            m = onnx.load(str(onnx32)); m16 = float16.convert_float_to_float16(m, keep_io_types=True); onnx.save(m16, str(onnx16))
            meta["files"][onnx16.name] = {"bytes": onnx16.stat().st_size, "MB": round(onnx16.stat().st_size / 1e6, 3), "sha256": sha256(onnx16)}
            sess = ort.InferenceSession(str(onnx16), providers=["CPUExecutionProvider"])
            o = run_onnx(sess, img.numpy(), nums.numpy() if numeric else None)
            meta["parity"]["onnx_fp16"] = {"max_abs_diff": [float(np.max(np.abs(a - b))) for a, b in zip(ref_np, o)], "ok": all(np.allclose(a, b, atol=3e-2) for a, b in zip(ref_np, o))}
        except Exception as e:
            meta["errors"]["onnx_fp16"] = f"{type(e).__name__}: {str(e)[:500]}"; traceback.print_exc()
    # INT8 dynamic ONNX (MatMul/Gemm/Conv where supported)
    onnx8 = out / f"{args.name}_int8.onnx"
    if onnx32.exists():
        try:
            from onnxruntime.quantization import quantize_dynamic, QuantType
            quantize_dynamic(str(onnx32), str(onnx8), weight_type=QuantType.QInt8, per_channel=False)
            meta["files"][onnx8.name] = {"bytes": onnx8.stat().st_size, "MB": round(onnx8.stat().st_size / 1e6, 3), "sha256": sha256(onnx8)}
            sess = ort.InferenceSession(str(onnx8), providers=["CPUExecutionProvider"])
            o = run_onnx(sess, img.numpy(), nums.numpy() if numeric else None)
            meta["parity"]["onnx_int8"] = {"max_abs_diff": [float(np.max(np.abs(a - b))) for a, b in zip(ref_np, o)], "ok": all(np.allclose(a, b, atol=0.15) for a, b in zip(ref_np, o))}
        except Exception as e:
            meta["errors"]["onnx_int8"] = f"{type(e).__name__}: {str(e)[:500]}"; traceback.print_exc()
    # LiteRT / TFLite
    if not args.skip_tflite:
        tf32 = out / f"{args.name}_fp32.tflite"
        print("STEP tflite_convert", flush=True)
        try:
            t0 = time.time(); convert_tflite(wrapper, (img, nums) if numeric else (img,), tf32, numeric)
            meta["files"][tf32.name] = {"bytes": tf32.stat().st_size, "MB": round(tf32.stat().st_size / 1e6, 3), "sha256": sha256(tf32), "convert_s": round(time.time() - t0, 2)}
            from ai_edge_litert.interpreter import Interpreter
            it = Interpreter(model_path=str(tf32)); o = run_tflite(it, img.numpy(), nums.numpy() if numeric else None)
            meta["parity"]["tflite_fp32"] = {"max_abs_diff": [float(np.max(np.abs(a - b))) for a, b in zip(ref_np, o)], "ok": all(np.allclose(a, b, atol=2e-3) for a, b in zip(ref_np, o))}
            tf8 = out / f"{args.name}_int8.tflite"
            try:
                quantize_tflite(tf32, tf8)
                meta["files"][tf8.name] = {"bytes": tf8.stat().st_size, "MB": round(tf8.stat().st_size / 1e6, 3), "sha256": sha256(tf8)}
                it8 = Interpreter(model_path=str(tf8)); o8 = run_tflite(it8, img.numpy(), nums.numpy() if numeric else None)
                meta["parity"]["tflite_int8"] = {"max_abs_diff": [float(np.max(np.abs(a - b))) for a, b in zip(ref_np, o8)], "ok": all(np.allclose(a, b, atol=0.15) for a, b in zip(ref_np, o8))}
            except Exception as e:
                meta["errors"]["tflite_int8"] = f"{type(e).__name__}: {str(e)[:500]}"; traceback.print_exc()
        except Exception as e:
            meta["errors"]["tflite_fp32"] = f"{type(e).__name__}: {str(e)[:500]}"; traceback.print_exc()
    (out / f"{args.name}_export_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("EXPORT_DONE", json.dumps(meta, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

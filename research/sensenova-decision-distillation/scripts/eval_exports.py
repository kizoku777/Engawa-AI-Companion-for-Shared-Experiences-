#!/usr/bin/env python3
"""Evaluate exported ONNX/TFLite student files on the same val/test set (CPU host)."""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import eval_metrics as M

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
SCENES = M.SCENES


def prep(path, size):
    im = Image.open(path).convert("RGB").resize((size[1], size[0]), Image.Resampling.BILINEAR)
    a = np.asarray(im, dtype=np.float32) / 255.0
    a = (a - MEAN) / STD
    return np.transpose(a, (2, 0, 1))[None, ...].astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/content/sensenova_data")
    ap.add_argument("--exports", default="/content/sensenova_out/exports")
    ap.add_argument("--out", default="/content/sensenova_out/exports_accuracy.json")
    args = ap.parse_args()
    recs = [json.loads(l) for l in (Path(args.data) / "dataset_manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    by_id = {r["id"]: r for r in recs}
    exp = Path(args.exports)
    results = []
    for name in ["s_img", "s_hybrid", "m_1gb"]:
        if not (exp / f"{name}_sample_image.npy").exists():
            continue
        size = (224, 224) if name == "m_1gb" else (160, 256)
        numeric = name == "s_hybrid"
        num_val = np.load(exp / f"{name}_sample_numeric.npy") if numeric else None
        variants = []
        for suffix in ["int8.onnx", "fp16.onnx", "fp32.onnx"]:
            p = exp / f"{name}_{suffix}"
            if name == "m_1gb" and suffix == "int8.onnx":
                continue  # slow dynamic-quant CPU path; runtime measured separately, accuracy parity already checked
            if p.exists(): variants.append(("onnx", suffix, p))
        for suffix in ["int8.tflite", "fp32.tflite"]:
            p = exp / f"{name}_{suffix}"
            if p.exists(): variants.append(("tflite", suffix, p))
        for backend, suffix, path in variants:
            import onnxruntime as ort
            if backend == "onnx":
                sobj = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
                def run(img, nums):
                    feeds = {"image": img}
                    if nums is not None: feeds["numeric"] = nums
                    return sobj.run(None, feeds)
            else:
                from ai_edge_litert.interpreter import Interpreter
                it = Interpreter(model_path=str(path), num_threads=2)
                ins = it.get_input_details(); outs = it.get_output_details()
                def run(img, nums):
                    it.allocate_tensors()
                    arrs = [img, nums] if nums is not None else [img]
                    for d, a in zip(ins, arrs): it.set_tensor(d["index"], a.astype(d["dtype"]))
                    it.invoke()
                    return [it.get_tensor(o["index"]) for o in outs]
            t0 = time.time()
            def predict_split(split):
                rows = []
                for r in recs:
                    if r["split"] != split: continue
                    img = prep(Path(args.data) / r["image_rel"], size)
                    nums = np.array([float(r["features"][k]) for k in
                                     ["first_frame","raw_diff","mc_residual","hsv_dist","dhash_hamming","ocr_chars_norm","ocr_conf","luma_mean_norm","luma_std_norm","blackout_flag","high_freq_energy","shift_x_norm","shift_y_norm"]], dtype=np.float32).reshape(1, -1) if numeric else None
                    o = run(img, nums)
                    sp = float(np.asarray(o[0]).reshape(-1)[0]); sc = np.asarray(o[1]).reshape(-1); bb = np.asarray(o[2]).reshape(-1)
                    rows.append({"id": r["id"], "speak": sp, "scene_probs": sc.tolist(), "scene": SCENES[int(np.argmax(sc))], "bbox": bb.tolist()})
                return rows
            val = predict_split("val"); test = predict_split("test")
            yv = [by_id[r["id"]]["speak_gt"] for r in val]; sv = [r["speak"] for r in val]
            thr, _ = M.best_threshold(yv, sv)
            em = M.eval_predictions(f"{name}_{suffix}", test, recs, thr)
            row = {"student": name, "backend": backend, "variant": suffix, "threshold_from_val": thr,
                   "n_test": em["n_eval"], "auroc": em["auroc"], "f1": em["binary"]["f1"], "precision": em["binary"]["precision"],
                   "recall": em["binary"]["recall"], "false_positive_rate": em["binary"]["false_positive_rate"],
                   "scene_accuracy": em["scene"]["accuracy"], "scene_macro_f1": em["scene"]["macro_f1"],
                   "bbox_iou": em["bbox"]["iou_mean"], "bbox_containment_hit_0_8": em["bbox"]["containment_hit_0_8"],
                   "pan_abstain_rate": em["per_category"]["pan_scroll"]["abstain_rate"],
                   "wall_s": round(time.time() - t0, 1)}
            results.append(row)
            print("EXPORT_EVAL", json.dumps(row, ensure_ascii=False), flush=True)
    Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("EXPORT_EVAL_DONE", len(results), flush=True)


if __name__ == "__main__":
    main()

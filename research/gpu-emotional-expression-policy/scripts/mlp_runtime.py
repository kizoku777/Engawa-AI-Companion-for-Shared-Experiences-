#!/usr/bin/env python3
"""Reference numpy inference for the exported int8 MLP artifact (EPM1 format)."""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path

import numpy as np

from features import DENSE_NAMES, extract_dense, hashed_sparse

HEAD_ORDER = ["preset", "emotion", "target", "mode", "continuity", "intensity", "abstain"]
SIGMOID = lambda x: 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, x))))

class MLPModel:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.meta = json.loads((self.directory / "meta.json").read_text(encoding="utf-8"))
        data = (self.directory / "model.bin").read_bytes()
        off = 0
        magic = data[off:off+4]; off += 4
        assert magic == b"EPM1", magic
        version, N, D, H, n_heads = struct.unpack_from("<IIIII", data, off); off += 20
        assert version == 1
        self.N, self.D, self.H = N, D, H
        self.heads = {}
        for _ in range(n_heads):
            ln, = struct.unpack_from("<I", data, off); off += 4
            name = data[off:off+ln].decode("utf-8"); off += ln
            C, = struct.unpack_from("<I", data, off); off += 4
            self.heads[name] = {"C": C}
        self.q_hashed = np.frombuffer(data, dtype=np.int8, count=N*H, offset=off).reshape(N, H); off += N*H
        self.q_dense = np.frombuffer(data, dtype=np.int8, count=D*H, offset=off).reshape(D, H); off += D*H
        self.w1_scale = np.frombuffer(data, dtype="<f4", count=H, offset=off).copy(); off += 4*H
        self.b1 = np.frombuffer(data, dtype="<f4", count=H, offset=off).copy(); off += 4*H
        for name in HEAD_ORDER:
            if name not in self.heads:
                continue
            C = self.heads[name]["C"]
            self.heads[name]["W"] = np.frombuffer(data, dtype=np.int8, count=H*C, offset=off).reshape(H, C).copy(); off += H*C
            self.heads[name]["scale"] = np.frombuffer(data, dtype="<f4", count=C, offset=off).copy(); off += 4*C
            self.heads[name]["bias"] = np.frombuffer(data, dtype="<f4", count=C, offset=off).copy(); off += 4*C
        assert off == len(data), (off, len(data))
        self.classes = self.meta["classes"]

    def logits(self, dense_raw, sparse):
        # Quantised weight accumulator is multiplied by the per-hidden scale; bias is raw.
        acc = dense_raw.astype(np.float32) @ self.q_dense.astype(np.float32)
        if len(sparse):
            idx = list(sparse.keys())
            vals = np.array([sparse[i] for i in idx], dtype=np.float32)
            acc = acc + vals @ self.q_hashed[idx].astype(np.float32)
        h = acc * self.w1_scale + self.b1
        h = np.maximum(h, 0.0)
        out = {}
        for name in HEAD_ORDER:
            if name not in self.heads:
                continue
            hd = self.heads[name]
            z = (h @ hd["W"].astype(np.float32)) * hd["scale"] + hd["bias"]
            out[name] = z
        return out

    def predict_one(self, row, mode_override=None):
        dense = np.asarray(extract_dense(row), dtype=np.float32)
        sp = hashed_sparse(row, self.N)
        z = self.logits(dense, sp)
        out = {}
        for name in ("preset", "emotion", "target", "mode", "continuity"):
            cls = self.classes[name]
            logits = z[name]
            idx = int(np.argmax(logits))
            out[name] = cls[idx]
            if name == "preset":
                ex = np.exp(logits - logits.max())
                prob = ex / ex.sum()
                out["preset_confidence"] = float(prob[idx])
                out["preset_probs"] = prob
        out["emotion_intensity"] = float(1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, float(z["intensity"][0]))))))
        out["abstain_prob"] = float(1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, float(z["abstain"][0]))))))
        out["confidence"] = round(min(1.0, max(0.0, out["preset_confidence"] * (1.0 - out["abstain_prob"]) + 0.05)), 4)
        out["abstained"] = bool(out["abstain_prob"] >= 0.5)
        # gesture derived exclusively from the existing preset->motion mapping
        from scenario_schema import MOTION_BY_PRESET
        out["gesture"] = MOTION_BY_PRESET[out["preset"]]
        out.pop("preset_probs", None)
        return out

    def predict_many(self, rows):
        return [self.predict_one(r) for r in rows]

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("model_dir")
    ap.add_argument("input_jsonl")
    ap.add_argument("output_jsonl")
    args = ap.parse_args()
    model = MLPModel(args.model_dir)
    rows = [json.loads(l) for l in Path(args.input_jsonl).read_text(encoding="utf-8").splitlines() if l.strip()]
    preds = model.predict_many(rows)
    with open(args.output_jsonl, "w", encoding="utf-8") as f:
        for r, p in zip(rows, preds):
            f.write(json.dumps({"scenario_id": r["id"], "split": r["split"], "pred": p}, ensure_ascii=False) + "\n")
    print("wrote", len(preds))

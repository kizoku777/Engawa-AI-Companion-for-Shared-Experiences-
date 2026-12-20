#!/usr/bin/env python3
"""Capacity sweep (1/5/10/20MB dense INT8 storage) for a teacher-probability student.

Only run when the pre-registered teacher-superiority threshold is met (e.g. body_animation).
Uses hashed character n-gram features from state text -> int8 linear softmax student,
trained with teacher probabilities (soft targets) and evaluated on independent calib/test.

Usage:
  python scripts/train_capacity_student.py \
    --train-inputs data/pilot/nemotron_body_train_inputs.jsonl \
    --train-teacher-results results/nemotron/body_train_predictions.jsonl \
    --eval-inputs data/pilot/nemotron_inputs.jsonl \
    --eval-references data/pilot/nemotron_references.json \
    --eval-teacher-results results/nemotron/accuracy_predictions.jsonl \
    --axis body_animation --output-dir models/capacity_body \
    --out-json results/capacity_body_tradeoff.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import zlib
from collections import Counter
from pathlib import Path

import numpy as np

RESEARCH_DIR = Path(__file__).resolve().parents[1]
CLASSES = ["nod", "laugh_shoulder", "side_glance_pause", "emotional_silence", "awkward_pause",
           "look_around", "startled", "book_react", "rest", "victory_comeback", "curious_lean",
           "wry_chuckle", "inside_joke_smile"]
BUDGETS = {"1MB": 1 * 1024 * 1024, "5MB": 5 * 1024 * 1024, "10MB": 10 * 1024 * 1024, "20MB": 20 * 1024 * 1024}


def load_jsonl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def features(text: str, D: int) -> dict[int, float]:
    t = text.lower()
    out = Counter()
    for n in (2, 3, 4):
        for i in range(0, max(0, len(t) - n + 1)):
            g = t[i:i + n]
            if g.strip():
                out[zlib.crc32((f"c{n}:" + g).encode("utf-8")) % D] += 1.0
    for w in t.split():
        if len(w) >= 2:
            out[zlib.crc32(("w:" + w).encode("utf-8")) % D] += 1.5
    # normalize counts
    norm = math.sqrt(sum(v * v for v in out.values())) or 1.0
    return {k: v / norm for k, v in out.items()}


def state_text(state: dict) -> str:
    return json.dumps(state, ensure_ascii=False, sort_keys=True)[:5000]


def softmax(z):
    z = z - np.max(z)
    e = np.exp(z)
    return e / (np.sum(e) + 1e-12)


def load_teacher_probs(path: Path):
    vals = {}
    for r in load_jsonl(path):
        a = r.get("answers") or {}
        if isinstance(a, dict) and "answers" in a:
            a = a["answers"]
        ans = a.get("decision") if isinstance(a, dict) else None
        if isinstance(ans, dict) and "probabilities" in ans:
            vals[r["item_id"]] = ans["probabilities"]
    return vals


def extract_examples(rows, probs_by_id=None, refs_by_id=None, axis="body_animation", require_teacher=True):
    xs = []
    for r in rows:
        if r.get("axis") != axis:
            continue
        iid = r["item_id"]
        if refs_by_id is not None and iid not in refs_by_id:
            continue
        if require_teacher:
            if iid not in probs_by_id:
                continue
            target = np.array([float(probs_by_id[iid].get(c, 0.0)) for c in CLASSES], dtype=np.float64)
            s = target.sum()
            if s <= 0:
                continue
            target /= s
            if refs_by_id is not None:
                exp = refs_by_id[iid]["expected_option"]
                if exp not in CLASSES:
                    continue
        else:
            continue
        xs.append((iid, state_text(r["state"]), target, refs_by_id[iid] if refs_by_id else None))
    return xs


def train_one(D: int, train: list, calib: list, test: list, epochs=10, lr=0.25, seed=123):
    C = len(CLASSES)
    W = np.zeros((D, C), dtype=np.float32)
    feats = [features(txt, D) for _, txt, _, _ in train]
    order = list(range(len(train)))
    rng = np.random.default_rng(seed)
    for ep in range(epochs):
        rng.shuffle(order)
        cur_lr = lr / (1.0 + 0.15 * ep)
        for i in order:
            ids = np.fromiter(feats[i].keys(), dtype=np.int64)
            xs = np.fromiter(feats[i].values(), dtype=np.float32)
            if len(ids) == 0:
                continue
            z = W[ids].T @ xs
            p = softmax(z)
            y = train[i][2]
            grad = (p - y).astype(np.float32)
            upd = cur_lr * np.outer(xs, grad)
            W[ids] -= upd
            # tiny weight decay keeps int8 magnitudes bounded
            W[ids] *= 0.9999

    def eval_split(split):
        feats_s = [features(txt, D) for _, txt, _, _ in split]
        y_true, y_pred = [], []
        for (iid, _, _, ref), f in zip(split, feats_s):
            ids = np.fromiter(f.keys(), dtype=np.int64)
            xs = np.fromiter(f.values(), dtype=np.float32)
            z = W[ids].T @ xs if len(ids) else np.zeros(C, dtype=np.float32)
            pred = CLASSES[int(np.argmax(z))]
            y_true.append(ref["expected_option"])
            y_pred.append(pred)
        acc = sum(1 for a, b in zip(y_true, y_pred) if a == b) / max(1, len(y_true))
        return acc, y_true, y_pred

    acc_cal, _, _ = eval_split(calib)
    acc_test, _, _ = eval_split(test)
    # quantize to int8 with per-tensor scale
    maxabs = float(np.max(np.abs(W))) or 1.0
    scale = maxabs / 127.0
    Q = np.clip(np.round(W / scale), -127, 127).astype(np.int8)
    Wq = Q.astype(np.float32) * scale

    def eval_split_q(split):
        feats_s = [features(txt, D) for _, txt, _, _ in split]
        ok = 0
        for (iid, _, _, ref), f in zip(split, feats_s):
            ids = np.fromiter(f.keys(), dtype=np.int64)
            xs = np.fromiter(f.values(), dtype=np.float32)
            z = Wq[ids].T @ xs if len(ids) else np.zeros(C, dtype=np.float32)
            ok += int(CLASSES[int(np.argmax(z))] == ref["expected_option"])
        return ok / max(1, len(split))

    return {
        "dim": D, "classes": C, "epochs": epochs, "lr": lr,
        "accuracy_calib_float": acc_cal, "accuracy_test_float": acc_test,
        "accuracy_calib_int8": eval_split_q(calib), "accuracy_test_int8": eval_split_q(test),
        "int8_scale": scale, "weights": Q,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-inputs", required=True)
    ap.add_argument("--train-teacher-results", required=True)
    ap.add_argument("--eval-inputs", required=True)
    ap.add_argument("--eval-references", required=True)
    ap.add_argument("--eval-teacher-results", required=True)
    ap.add_argument("--axis", default="body_animation")
    ap.add_argument("--output-dir", default=str(RESEARCH_DIR / "models" / "capacity_body"))
    ap.add_argument("--out-json", default=str(RESEARCH_DIR / "results" / "capacity_tradeoff.json"))
    ap.add_argument("--epochs", type=int, default=10)
    args = ap.parse_args()

    train_rows = load_jsonl(Path(args.train_inputs))
    train_teacher = load_teacher_probs(Path(args.train_teacher_results))
    train = extract_examples(train_rows, train_teacher, None, args.axis, require_teacher=True)
    eval_rows = load_jsonl(Path(args.eval_inputs))
    refs = json.loads(Path(args.eval_references).read_text(encoding="utf-8"))
    eval_teacher = load_teacher_probs(Path(args.eval_teacher_results))
    # For eval, split into calib/test refs (labels from independent references, not teacher probs)
    calib_rows = [r for r in eval_rows if r.get("axis") == args.axis and r.get("split") == "calib"]
    test_rows = [r for r in eval_rows if r.get("axis") == args.axis and r.get("split") == "test"]
    def from_refs(rows):
        out = []
        for r in rows:
            iid = r["item_id"]
            if iid in refs:
                out.append((iid, state_text(r["state"]), None, refs[iid]))
        return out
    calib = from_refs(calib_rows)
    test = from_refs(test_rows)
    if not train or not calib or not test:
        raise SystemExit(f"empty split: train={len(train)} calib={len(calib)} test={len(test)}")

    outdir = Path(args.output_dir)
    outdir.mkdir(parents=True, exist_ok=True)
    results = []
    for budget, cap_bytes in BUDGETS.items():
        C = len(CLASSES)
        D = max(512, int((cap_bytes - 4096) // C))
        res = train_one(D, train, calib, test, epochs=args.epochs)
        Q = res.pop("weights")
        name = f"{args.axis}_student_{budget.lower()}"
        wpath = outdir / f"{name}.weights.i8.bin"
        mpath = outdir / f"{name}.meta.json"
        Q.tofile(wpath)
        meta = {"schema": "engawa_capacity_student_v1", "axis": args.axis, "classes": CLASSES,
                "feature_hash": "crc32 c2/c3/c4 + word; L2 normalized", "dim": D,
                "int8_scale": res["int8_scale"], "weights_file": wpath.name,
                "weights_bytes": int(Q.nbytes), "budget": budget, "budget_bytes": cap_bytes,
                "accuracy_calib_int8": res["accuracy_calib_int8"], "accuracy_test_int8": res["accuracy_test_int8"],
                "provenance": "distilled from Nemotron teacher probabilities on Stage 12 train (authored labels/teacher soft targets); evaluation on independent Stage 12 eval calib/test"}
        mpath.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        actual = wpath.stat().st_size + mpath.stat().st_size
        row = {**res, "budget": budget, "budget_bytes": cap_bytes, "actual_model_bytes": actual,
               "weights_path": str(wpath), "meta_path": str(mpath)}
        results.append(row)
        print(budget, "D", D, "actual_bytes", actual, "calib_i8", round(res["accuracy_calib_int8"], 4),
              "test_i8", round(res["accuracy_test_int8"], 4))
    out = {"schema": "engawa_capacity_tradeoff_v1", "axis": args.axis, "n_train": len(train),
           "n_calib": len(calib), "n_test": len(test), "results": results}
    outp = Path(args.out_json); outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", outp)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Stage A7.1 on-device micro-model comparison (HOST CPU only; NOT phone).

Loads the Stage A7 T4-trained compact multi-task checkpoints (synthetic weak-label
data; no DeepSeek/A6 data), reproduces reported weak-label metrics on the same
seeds, and benchmarks host-CPU PyTorch / pure-NumPy batch=1 latency and sizes.
No weights of Gemma/Qwen micro-LLMs are downloaded; those are spec-level tiers.
"""
from __future__ import annotations
import json
import platform
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent
GPU_DIR = ROOT / "stage_a7" / "results" / "gpu"
SEED = 20261223

FEATURES = [
    "screen_change_magnitude", "time_since_last_speech_s_norm", "user_present", "user_is_question",
    "user_urgency", "current_speaker_is_A", "duo_mode", "recent_utterance_len_norm",
    "repetition_similarity", "memory_relevance", "relationship_closeness", "persona_consistency_risk",
    "screen_hud_present", "event_important", "quiet_scene", "lookahead_age_norm", "prefetch_lines_norm",
    "semantic_delta", "last_api_age_norm", "api_calls_last_min_norm", "emotion_A_valence", "emotion_A_arousal",
    "emotion_B_valence", "emotion_B_arousal", "relationship_tension", "genre_game", "genre_daily",
    "ocr_new_token_ratio", "comm_delay_norm", "cancel_requested", "speaker_consistency", "pending_lines_valid",
    "recent_failure", "topic_shift_prob", "last_speaker_is_A", "grounding_evidence",
]
TASKS = [
    ("R1_dialogue_quality", "binary"), ("R2_banter_quality", "binary"), ("R3_turn_taking", "binary"),
    ("R4_speech_timing", "binary"), ("R5_lookahead_validity", "binary"), ("R6_semantic_replan", "binary"),
    ("R7_memory_relevance", "binary"), ("R8_persona_consistency", "binary"), ("R9_relationship_context", "binary"),
    ("R10_grounding", "binary"), ("R11_repetition", "binary"), ("R12_api_invocation", "binary"),
    ("R13_nonverbal_reaction", "binary"), ("R14_dynamic_batch", "4class"),
]
NF = len(FEATURES)


def gen_data(n, seed, ood=False):
    """Exact copy of stage_a7/scripts/gpu_train_m1_m9.py gen_data (thin attribution)."""
    rng = np.random.default_rng(seed)
    x = np.zeros((n, NF), dtype=np.float32)
    x[:, 0] = rng.beta(2, 3, n); x[:, 1] = rng.gamma(2, 1.0, n) / 10.0
    x[:, 2] = (rng.random(n) < (0.35 if not ood else 0.55)).astype(float)
    x[:, 3] = x[:, 2] * (rng.random(n) < 0.6); x[:, 4] = rng.beta(1.5, 3, n) + 0.35 * x[:, 2] * x[:, 3]
    x[:, 5] = (rng.random(n) < 0.5); x[:, 6] = (rng.random(n) < 0.5); x[:, 7] = rng.beta(2, 4, n)
    x[:, 8] = rng.beta(1.5, 4, n); x[:, 9] = rng.beta(2, 2.5, n); x[:, 10] = rng.beta(2.5, 2, n)
    x[:, 11] = rng.beta(1.5, 3, n); x[:, 12] = (rng.random(n) < 0.75); x[:, 13] = rng.beta(2, 2.5, n) + 0.25 * x[:, 0]
    x[:, 14] = (rng.random(n) < 0.15); x[:, 15] = rng.beta(1.5, 3, n) * 3.0 / 3.0
    x[:, 16] = rng.integers(0, 5, n) / 4.0; x[:, 17] = rng.beta(1.8, 2.5, n)
    x[:, 18] = rng.beta(2, 2, n) * 10.0 / 10.0; x[:, 19] = rng.poisson(1.5, n) / 5.0
    x[:, 20] = rng.uniform(-1, 1, n); x[:, 21] = rng.beta(2, 2, n)
    x[:, 22] = rng.uniform(-1, 1, n); x[:, 23] = rng.beta(2, 2, n); x[:, 24] = rng.beta(1.5, 3, n)
    x[:, 25] = (rng.random(n) < 0.75); x[:, 26] = (rng.random(n) < 0.2); x[:, 27] = rng.beta(2, 3, n)
    x[:, 28] = rng.beta(2, 2, n); x[:, 29] = (rng.random(n) < 0.08); x[:, 30] = rng.beta(3, 1.5, n)
    x[:, 31] = rng.beta(2, 2, n); x[:, 32] = (rng.random(n) < 0.1); x[:, 33] = rng.beta(1.5, 3, n)
    x[:, 34] = (rng.random(n) < 0.5); x[:, 35] = rng.beta(2, 2, n)
    if ood:
        x[:, 0] = np.clip(x[:, 0] * 1.25, 0, 1); x[:, 1] = x[:, 1] * 0.65
        x[:, 6] = (rng.random(n) < 0.65); x[:, 8] = np.clip(x[:, 8] * 1.25, 0, 1)
        x[:, 17] = np.clip(x[:, 17] * 1.25, 0, 1); x[:, 33] = np.clip(x[:, 33] * 1.2, 0, 1)
    g = lambda s: rng.normal(0, s, n)
    labels = {}
    s1 = 1.6 * x[:, 35] + 1.2 * x[:, 13] - 2.6 * x[:, 8] - 2.0 * x[:, 11] + 0.8 * x[:, 2] * (x[:, 2] - 0.4) + g(0.55)
    labels["R1_dialogue_quality"] = (s1 > 0.15).astype(np.int64)
    s2 = 1.4 * x[:, 6] + 1.2 * (x[:, 21] + x[:, 23] - 0.6) + 0.8 * x[:, 10] - 1.2 * x[:, 14] + 0.9 * x[:, 6] * x[:, 0] + g(0.6)
    labels["R2_banter_quality"] = (s2 > 0.1).astype(np.int64)
    s3 = 1.5 * (x[:, 34] - 0.5) + 1.0 * x[:, 24] + 0.8 * x[:, 6] - 0.8 * x[:, 1] + g(0.7)
    labels["R3_turn_taking"] = (s3 > 0).astype(np.int64)
    s4 = 2.0 * x[:, 1] + 1.8 * x[:, 2] + 1.3 * x[:, 13] - 1.5 * x[:, 14] - 2.0 * (x[:, 1] < 0.12) + g(0.5)
    labels["R4_speech_timing"] = (s4 > 0.25).astype(np.int64)
    s5 = -2.2 * x[:, 15] - 2.0 * x[:, 17] - 1.6 * x[:, 2] + 0.8 * x[:, 31] + 0.6 * x[:, 29] + g(0.45)
    labels["R5_lookahead_validity"] = (s5 > -0.35).astype(np.int64)
    s6 = 2.4 * x[:, 17] + 1.6 * x[:, 13] + 1.2 * x[:, 2] - 1.2 * x[:, 15] - 0.8 * x[:, 31] + g(0.45)
    labels["R6_semantic_replan"] = (s6 > 0.55).astype(np.int64)
    s7 = 2.6 * x[:, 9] + 1.0 * x[:, 10] - 1.8 * x[:, 8] - 1.2 * x[:, 33] + 0.6 * x[:, 2] + g(0.5)
    labels["R7_memory_relevance"] = (s7 > 0.15).astype(np.int64)
    s8 = 2.4 * x[:, 30] - 2.8 * x[:, 11] - 1.4 * x[:, 17] + 0.7 * x[:, 12] + g(0.45)
    labels["R8_persona_consistency"] = (s8 > 0.2).astype(np.int64)
    s9 = 2.4 * x[:, 10] - 1.8 * x[:, 24] + 1.0 * x[:, 9] - 0.7 * x[:, 14] + g(0.5)
    labels["R9_relationship_context"] = (s9 > 0.2).astype(np.int64)
    s10 = 2.6 * x[:, 35] + 1.4 * x[:, 12] - 1.5 * x[:, 8] + 0.5 * x[:, 13] + g(0.45)
    labels["R10_grounding"] = (s10 > 0.25).astype(np.int64)
    s11 = 2.8 * x[:, 8] + 1.2 * x[:, 33] + 0.7 * x[:, 32] - 1.5 * x[:, 31] + g(0.4)
    labels["R11_repetition"] = (s11 > 0.75).astype(np.int64)
    s12 = 2.2 * x[:, 2] + 1.5 * x[:, 13] * (x[:, 0] > 0.35) + 1.2 * (x[:, 0] > 0.55) - 2.2 * x[:, 14] - 1.2 * (x[:, 18] < 0.05) + g(0.45)
    labels["R12_api_invocation"] = (s12 > 0.35).astype(np.int64)
    s13 = 1.8 * x[:, 21] + 1.4 * x[:, 13] + 1.0 * x[:, 2] - 1.5 * x[:, 14] + 0.8 * x[:, 0] + g(0.5)
    labels["R13_nonverbal_reaction"] = (s13 > 0.45).astype(np.int64)
    b = np.zeros(n); b[x[:, 2] > 0.5] += 1.4; b[x[:, 13] > 0.6] += 1.0; b[x[:, 14] > 0.5] -= 1.8
    b += 0.8 * (x[:, 1] > 0.35) - 0.7 * (x[:, 0] < 0.2) + g(0.45)
    labels["R14_dynamic_batch"] = np.digitize(b, [-0.55, 0.25, 1.15]).astype(np.int64)
    return x, labels


class MultiHeadMLP(nn.Module):
    def __init__(self, hidden=64, linear=False):
        super().__init__()
        if linear:
            self.encoder = nn.Identity(); d = NF
        else:
            self.encoder = nn.Sequential(nn.Linear(NF, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU()); d = hidden
        self.heads = nn.ModuleList([nn.Linear(d, 1 if k == "binary" else 4) for _, k in TASKS])

    def forward(self, x):
        z = self.encoder(x)
        return [h(z) for h in self.heads]


class RuleBaseline:
    def predict(self, x):
        b = lambda cond: cond.astype(np.int64)
        out = {}
        out["R1_dialogue_quality"] = b((x[:, 35] > 0.45) & (x[:, 8] < 0.6) & (x[:, 11] < 0.65))
        out["R2_banter_quality"] = b((x[:, 6] > 0.5) & (x[:, 0] > 0.35) & (x[:, 14] < 0.5))
        out["R3_turn_taking"] = b((x[:, 34] < 0.5) | (x[:, 24] > 0.6))
        out["R4_speech_timing"] = b((x[:, 1] > 0.3) | (x[:, 2] > 0.5) | (x[:, 13] > 0.65))
        out["R5_lookahead_validity"] = b((x[:, 15] < 0.8) & (x[:, 17] < 0.5) & (x[:, 2] < 0.5))
        out["R6_semantic_replan"] = b((x[:, 17] > 0.62) | (x[:, 2] > 0.5) | (x[:, 13] > 0.72))
        out["R7_memory_relevance"] = b((x[:, 9] > 0.52) & (x[:, 8] < 0.6))
        out["R8_persona_consistency"] = b((x[:, 30] > 0.55) & (x[:, 11] < 0.58))
        out["R9_relationship_context"] = b((x[:, 10] > 0.58) & (x[:, 24] < 0.55))
        out["R10_grounding"] = b((x[:, 35] > 0.5) & (x[:, 8] < 0.72))
        out["R11_repetition"] = b(x[:, 8] > 0.72)
        out["R12_api_invocation"] = b((x[:, 2] > 0.5) | ((x[:, 0] > 0.55) & (x[:, 14] < 0.5)) | (x[:, 13] > 0.72))
        out["R13_nonverbal_reaction"] = b((x[:, 21] > 0.6) | (x[:, 13] > 0.66))
        out["R14_dynamic_batch"] = np.digitize(x[:, 2] * 1.5 + x[:, 13] * 1.2 - x[:, 14] * 1.5 + x[:, 1] * 0.8, [-0.3, 0.8, 1.6]).astype(np.int64)
        return out


def accuracy(pred, y):
    return float(np.mean(np.asarray(pred) == np.asarray(y)))


def eval_loaded(model, x, labels, rule):
    model.eval()
    with torch.no_grad():
        logits = [t.numpy() for t in model(torch.from_numpy(x))]
    res = {}; preds = {}
    for i, (name, kind) in enumerate(TASKS):
        if kind == "binary":
            pr = 1 / (1 + np.exp(-logits[i].squeeze(-1)))
            pred = (pr >= 0.5).astype(np.int64); conf = np.maximum(pr, 1 - pr)
        else:
            e = np.exp(logits[i] - logits[i].max(axis=1, keepdims=True)); pr = e / e.sum(axis=1, keepdims=True)
            pred = pr.argmax(axis=1); conf = pr.max(axis=1)
        y = labels[name]; rpred = rule.predict(x)[name]
        fb = np.where(conf >= 0.6, pred, rpred)
        res[name] = {"accuracy": round(accuracy(pred, y), 4), "rule_accuracy": round(accuracy(rpred, y), 4),
                     "fallback_accuracy": round(accuracy(fb, y), 4), "fallback_coverage": round(float((conf >= 0.6).mean()), 4)}
        preds[name] = pred
    res["_mean_accuracy"] = round(float(np.mean([res[k]["accuracy"] for k, _ in TASKS])), 4)
    res["_mean_fallback_accuracy"] = round(float(np.mean([res[k]["fallback_accuracy"] for k, _ in TASKS])), 4)
    res["_mean_fallback_coverage"] = round(float(np.mean([res[k]["fallback_coverage"] for k, _ in TASKS])), 4)
    return res, preds


def np_forward(sd, model_name, x):
    if model_name == "linear_multihead":
        z = x
    else:
        w1 = sd["encoder.0.weight"].numpy(); b1 = sd["encoder.0.bias"].numpy()
        w2 = sd["encoder.2.weight"].numpy(); b2 = sd["encoder.2.bias"].numpy()
        z = x @ w1.T + b1; z = np.maximum(z, 0); z = z @ w2.T + b2; z = np.maximum(z, 0)
    outs = []
    for i in range(len(TASKS)):
        wk = f"heads.{i}.weight"; bk = f"heads.{i}.bias"
        outs.append(z @ sd[wk].numpy().T + sd[bk].numpy())
    return outs


def main():
    torch.set_num_threads(1)
    gpu_metrics = json.loads((GPU_DIR / "gpu_metrics.json").read_text(encoding="utf-8"))
    # reproduce test sets with same seeds (no training is run)
    x_iid, y_iid = gen_data(4000, SEED + 3, ood=False)
    x_ood, y_ood = gen_data(4000, SEED + 4, ood=True)
    rule = RuleBaseline()
    rule_iid = round(float(np.mean([accuracy(rule.predict(x_iid)[k], y_iid[k]) for k, _ in TASKS])), 4)
    rule_ood = round(float(np.mean([accuracy(rule.predict(x_ood)[k], y_ood[k]) for k, _ in TASKS])), 4)
    models = {}
    for name in ["linear_multihead", "mlp_h32", "mlp_h64", "mlp_h128", "mlp_h256"]:
        p = GPU_DIR / "models" / f"{name}.pt"
        ck = torch.load(p, map_location="cpu", weights_only=False)
        model = MultiHeadMLP(hidden=ck["hidden"], linear=ck["linear"])
        model.load_state_dict(ck["state_dict"]); model.eval()
        iid, preds_iid = eval_loaded(model, x_iid, y_iid, rule)
        ood, preds_ood = eval_loaded(model, x_ood, y_ood, rule)
        rep = gpu_metrics["models"][name]
        reproduced = abs(iid["_mean_accuracy"] - rep["iid"]["mean_accuracy"]) < 0.002 and abs(ood["_mean_accuracy"] - rep["ood"]["mean_accuracy"]) < 0.002
        # PyTorch CPU latency batch=1, single thread
        xb = torch.from_numpy(x_ood[:1])
        with torch.no_grad():
            for _ in range(50): _ = model(xb)
            lat = []
            for _ in range(500):
                st = time.perf_counter(); _ = model(xb); lat.append((time.perf_counter() - st) * 1000.0)
        lat.sort()
        lat_p50 = round(float(np.percentile(lat, 50)), 4); lat_p95 = round(float(np.percentile(lat, 95)), 4)
        # batch=32 throughput
        xb32 = torch.from_numpy(x_ood[:32])
        with torch.no_grad():
            for _ in range(5): _ = model(xb32)
            st = time.perf_counter()
            for _ in range(50): _ = model(xb32)
            per_call32 = (time.perf_counter() - st) / 50 * 1000.0
        # pure NumPy forward parity + latency
        try:
            np_out = np_forward(ck["state_dict"], name, x_ood[:8])
            with torch.no_grad():
                t_out = [t.numpy() for t in model(torch.from_numpy(x_ood[:8]))]
            max_diff = max(float(np.max(np.abs(a - b))) for a, b in zip(np_out, t_out))
            x1 = x_ood[:1]
            for _ in range(50): np_forward(ck["state_dict"], name, x1)
            nlat = []
            for _ in range(500):
                st = time.perf_counter(); np_forward(ck["state_dict"], name, x1); nlat.append((time.perf_counter() - st) * 1000.0)
            nlat.sort()
            np_p50 = round(float(np.percentile(nlat, 50)), 4); np_p95 = round(float(np.percentile(nlat, 95)), 4)
        except Exception as e:
            max_diff = None; np_p50 = np_p95 = None
        params = sum(t.numel() for t in ck["state_dict"].values())
        models[name] = {
            "params": int(params), "file_bytes": p.stat().st_size,
            "size_float32_kb": round(params * 4 / 1024, 2),
            "iid_mean_accuracy": iid["_mean_accuracy"], "ood_mean_accuracy": ood["_mean_accuracy"],
            "reported_iid": rep["iid"]["mean_accuracy"], "reported_ood": rep["ood"]["mean_accuracy"],
            "reproduces_reported_metrics": bool(reproduced),
            "iid_fallback_accuracy": iid["_mean_fallback_accuracy"], "ood_fallback_accuracy": ood["_mean_fallback_accuracy"],
            "r14_ood_accuracy": ood["R14_dynamic_batch"]["accuracy"], "r14_rule_ood_accuracy": ood["R14_dynamic_batch"]["rule_accuracy"],
            "r14_ood_fallback_accuracy": ood["R14_dynamic_batch"]["fallback_accuracy"],
            "pytorch_cpu_b1_p50_ms": lat_p50, "pytorch_cpu_b1_p95_ms": lat_p95,
            "pytorch_cpu_b32_per_call_ms": round(per_call32, 4),
            "numpy_cpu_b1_p50_ms": np_p50, "numpy_cpu_b1_p95_ms": np_p95,
            "numpy_vs_torch_max_abs_diff": round(max_diff, 6) if max_diff is not None else None,
            "per_task_ood": {k: ood[k] for k, _ in TASKS},
        }
    # RuleBaseline host latency over batch=1 (pure numpy)
    x1 = x_ood[:1]
    for _ in range(50): rule.predict(x1)
    rlat = []
    for _ in range(500):
        st = time.perf_counter(); rule.predict(x1); rlat.append((time.perf_counter() - st) * 1000.0)
    rlat.sort()
    # Spec-level model tiers (not downloaded, not run on device)
    tiers = [
        {"name": "deterministic_rule_policy", "params": 0, "weights_kb": 0, "runtime": "NumPy/Python or Java",
         "availability_here": "implemented and benchmarked on host", "license": "project code",
         "phone_latency": "UNVERIFIED"},
        {"name": "linear_multihead", "params": 629, "weights_kb": 2.46, "runtime": "PyTorch/NumPy/ONNX",
         "availability_here": "trained T4 weak-label; host benchmarked", "license": "project code",
         "phone_latency": "UNVERIFIED"},
        {"name": "mlp_h64", "params": 7633, "weights_kb": 29.82, "runtime": "PyTorch/NumPy/ONNX",
         "availability_here": "trained T4 weak-label; host benchmarked", "license": "project code",
         "phone_latency": "UNVERIFIED"},
        {"name": "mlp_h128", "params": 23441, "weights_kb": 91.57, "runtime": "PyTorch/NumPy/ONNX",
         "availability_here": "trained T4 weak-label; host benchmarked", "license": "project code",
         "phone_latency": "UNVERIFIED"},
        {"name": "mlp_h256", "params": 79633, "weights_kb": 311.07, "runtime": "PyTorch/NumPy/ONNX",
         "availability_here": "trained T4 weak-label; host benchmarked", "license": "project code",
         "phone_latency": "UNVERIFIED"},
        {"name": "existing_psd_method_F", "params": None, "weights_kb": 122.51, "runtime": "existing Android candidate (frozen)",
         "availability_here": "prior Stage PSD artifact; not retrained/re-run here", "license": "project artifact",
         "phone_latency": "prior design P50 0.359ms; not re-measured here"},
        {"name": "30M_encoder_tier_estimate", "params": 30_000_000, "weights_kb_bf16": round(30_000_000 * 2 / 1024, 1),
         "weights_kb_fp32": round(30_000_000 * 4 / 1024, 1), "weights_kb_int8_est": round(30_000_000 / 1024, 1),
         "runtime": "ONNX/TFLite/NNAPI (not implemented)", "availability_here": "NOT trained, NOT downloaded, NOT run",
         "license": "depends on chosen model", "phone_latency": "UNVERIFIED", "note": "parameter-count sizing tier only (estimate)"},
        {"name": "100M_encoder_tier_estimate", "params": 100_000_000, "weights_kb_bf16": round(100_000_000 * 2 / 1024, 1),
         "weights_kb_fp32": round(100_000_000 * 4 / 1024, 1), "weights_kb_int8_est": round(100_000_000 / 1024, 1),
         "runtime": "ONNX/TFLite/NNAPI (not implemented)", "availability_here": "NOT trained, NOT downloaded, NOT run",
         "license": "depends on chosen model", "phone_latency": "UNVERIFIED", "note": "parameter-count sizing tier only (estimate)"},
        {"name": "Gemma-3-270M", "params": 268_098_176, "weights_kb_bf16": round(268_098_176 * 2 / 1024, 1),
         "weights_kb_int8_est": round(268_098_176 / 1024, 1), "weights_kb_int4_est": round(268_098_176 * 0.5 / 1024, 1),
         "runtime": "llama.cpp/ONNX/MediaPipe (not implemented)", "availability_here": "NOT downloaded, NOT run",
         "license": "Gemma Terms of Use (custom, gated manual)", "phone_latency": "UNVERIFIED",
         "note": "HF API verified params; quantized sizes are estimates; requires license acceptance"},
        {"name": "Qwen3.5-0.8B", "params": 873_438_784, "weights_kb_bf16": round(873_438_784 * 2 / 1024, 1),
         "weights_kb_int8_est": round(873_438_784 / 1024, 1), "weights_kb_int4_est": round(873_438_784 * 0.5 / 1024, 1),
         "runtime": "llama.cpp/ONNX (not implemented)", "availability_here": "NOT downloaded, NOT run",
         "license": "Apache-2.0 (non-gated)", "phone_latency": "UNVERIFIED",
         "note": "HF API verified params; multimodal text/image/video; quantized sizes are estimates"},
    ]
    out = {
        "schema": "engawa-a7-1-on-device-micro-model-v1",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "host": {"platform": platform.platform(), "processor": platform.processor(), "python": sys.version.split()[0],
                 "torch": torch.__version__, "torch_threads": 1, "device": "CPU host (NOT Motorola edge 40 / NOT Android)"},
        "note": "Host CPU benchmark only. All MLP accuracy numbers are against synthetic weak-label rules, not real DeepSeek quality or human preference. No micro-LLM weights were downloaded or executed; device latency/RAM/power are UNVERIFIED.",
        "test_set_regeneration": {"iid_rows": 4000, "ood_rows": 4000, "seeds": [SEED + 3, SEED + 4],
                                  "rule_iid_mean_accuracy": rule_iid, "rule_ood_mean_accuracy": rule_ood,
                                  "reported_rule_iid": gpu_metrics["rule_baseline"]["iid_mean_accuracy"],
                                  "reported_rule_ood": gpu_metrics["rule_baseline"]["ood_mean_accuracy"]},
        "rule_host_cpu_b1": {"p50_ms": round(float(np.percentile(rlat, 50)), 4), "p95_ms": round(float(np.percentile(rlat, 95)), 4)},
        "models": models,
        "tiers": tiers,
        "recommendation": {
            "default": "deterministic rule policy (zero weights; host overhead measured) with optional mlp_h64 (29.82KB) as candidate shadow model",
            "not_recommended_now": ["Gemma-3-270M", "Qwen3.5-0.8B", "30M/100M encoders: no trained task model, no device benchmark, licenses/terms need review"],
            "conditions_before_device_claim": ["Android ONNX/TFLite conversion and instrumentation test", "Motorola edge 40 RAM/latency/thermal/battery measurements", "real-label training and independent evaluation"],
        },
    }
    out_path = STAGE / "results" / "on_device_micro.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A71_ONDEVICE_DONE", json.dumps({
        "all_reproduced": {k: v["reproduces_reported_metrics"] for k, v in models.items()},
        "mlp_h64": {k: models["mlp_h64"][k] for k in ("size_float32_kb", "iid_mean_accuracy", "ood_mean_accuracy", "pytorch_cpu_b1_p50_ms", "numpy_cpu_b1_p50_ms")},
        "rule_host_p50_ms": out["rule_host_cpu_b1"]["p50_ms"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

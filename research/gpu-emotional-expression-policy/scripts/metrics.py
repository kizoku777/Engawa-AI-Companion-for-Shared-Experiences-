#!/usr/bin/env python3
"""Shared metric implementations for Engawa PSD emotion-policy evaluation."""
from __future__ import annotations

import math
from collections import Counter, defaultdict

from scenario_schema import PRESETS

PASSIVE_PRESETS = {"normal_close", "normal2_close", "normal_open", "normal2_open"}
LOUD_PRESETS = {"big_smile", "wink_giggle", "shock_scream", "angry_shout", "sweat_panic", "sparkle_excited"}
EXPRESSIVE_PRESETS = set(PRESETS) - PASSIVE_PRESETS

def entropy_bits(counter: Counter, total: int) -> float:
    if total <= 0:
        return 0.0
    h = 0.0
    for c in counter.values():
        p = c / total
        if p > 0:
            h -= p * math.log2(p)
    return round(h, 3)

def percentile(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    if len(s) == 1:
        return round(s[0], 3)
    k = (len(s) - 1) * (q / 100.0)
    f = int(math.floor(k))
    c = min(f + 1, len(s) - 1)
    return round(s[f] + (s[c] - s[f]) * (k - f), 3)

def norm_pred(pred: dict) -> dict:
    """Accept rule/student/teacher output shapes and return common keys."""
    return {
        "preset": pred.get("preset", pred.get("preferred_preset", "normal_close")),
        "gesture": pred.get("gesture", pred.get("motion", "idle")),
        "emotion": pred.get("emotion", pred.get("self_emotion", "neutral")),
        "emotion_intensity": float(pred.get("emotion_intensity", pred.get("intensity", 0.5))),
        "target": pred.get("target", pred.get("emotion_target", "event")),
        "mode": pred.get("mode", pred.get("speech_mode", "speak")),
        "continuity": pred.get("continuity", "continue"),
        "confidence": float(pred.get("confidence", 0.5)),
        "abstained": bool(pred.get("abstained", False)),
        "extra_api_calls": int(pred.get("extra_api_calls", 0)),
    }

def pair_info(rows):
    """Return list of pair groups for the hand-authored gold persona/memory pairs."""
    pairs = []
    for cat in ("persona_expressiveness", "memory_familiarity"):
        idxs = [i for i, r in enumerate(rows) if r.get("category") == cat and r.get("split") == "test_ood"]
        for j in range(0, len(idxs) - 1, 2):
            pairs.append((idxs[j], idxs[j + 1]))
    return pairs

def evaluate_predictions(rows, preds, latencies_ms=None, model_size_kb=None, memory_mb=None, name="model"):
    assert len(rows) == len(preds), (len(rows), len(preds))
    n = len(rows)
    npreds = [norm_pred(p) for p in preds]
    counters = Counter()
    preset_counts = Counter()
    failures = []
    lat = list(latencies_ms) if latencies_ms is not None else []
    pair_ok = pair_diff = pair_total = 0
    pairs = pair_info(rows)
    for a, b in pairs:
        pa, pb = npreds[a], npreds[b]
        ia, ib = rows[a]["labels"]["ideal_presets"], rows[b]["labels"]["ideal_presets"]
        both_ideal = pa["preset"] in ia and pb["preset"] in ib
        pair_total += 1
        if both_ideal:
            pair_ok += 1
            if pa["preset"] != pb["preset"]:
                pair_diff += 1

    for r, p in zip(rows, npreds):
        lab = r["labels"]
        rt = r.get("runtime", {}) or {}
        preset = p["preset"]
        fit = preset in lab["acceptable_presets"]
        ideal = preset in lab["ideal_presets"]
        contra = preset in lab["forbidden_presets"]
        gest_fit = p["gesture"] in lab["acceptable_gestures"]
        emo_ok = p["emotion"] == lab["expected_emotion"]
        emo_accept = p["emotion"] in lab.get("acceptable_emotions", [lab["expected_emotion"]])
        int_err = abs(p["emotion_intensity"] - float(lab["expected_intensity"]))
        target_ok = p["target"] == lab["expected_target"]
        target_relevant = lab["expected_target"] != "none"
        mode_ok = p["mode"] in lab["acceptable_modes"]
        silence_ok = (p["mode"] == "speak") != bool(lab.get("silence_appropriate", False))
        cont_ok = p["continuity"] in lab.get("acceptable_continuities", [lab["expected_continuity"]])
        is_dup = bool(rt.get("duplicate_evidence", False)) or lab.get("expected_continuity") == "suppress"
        dup_err = False
        if is_dup:
            dup_err = not (p["continuity"] == "suppress" and preset == rt.get("prev_preset", "normal_close") and p["mode"] != "speak")
        # Unnecessary reaction: during a silent/observe scene the character speaks when a
        # non-speaking mode is expected, or fires a loud preset that is NOT in the scenario's
        # acceptable set. (Duplicate suppression legitimately keeps the previous loud preset;
        # quiet awe/focus may legitimately use an acceptable sparkle_excited face_only preset.)
        is_observe_scene = bool(lab.get("silence_appropriate", False))
        loud_not_acceptable = preset in LOUD_PRESETS and preset not in lab["acceptable_presets"]
        speak_in_silence = p["mode"] == "speak" and lab.get("expected_mode") != "speak"
        unnecessary = is_observe_scene and (speak_in_silence or loud_not_acceptable)
        # missed reaction: a scene that warrants a reaction gets an observe/neutral-passive dodge
        ideal_nonpassive = lab["ideal_presets"][0] not in PASSIVE_PRESETS
        missed = bool(lab.get("needs_reaction", True)) and (
            (p["mode"] == "observe" and lab["expected_mode"] != "observe") or
            (ideal_nonpassive and preset in PASSIVE_PRESETS)
        )
        abstain_expected = bool(lab.get("abstain_expected", False))
        pred_abstain = bool(p["abstained"]) or p["confidence"] < 0.45
        if abstain_expected:
            counters["abstain_n"] += 1
            if pred_abstain:
                counters["abstain_ok"] += 1
        else:
            counters["nonabstain_n"] += 1
            if pred_abstain:
                counters["false_abstain"] += 1
        counters["fit"] += int(fit)
        counters["ideal"] += int(ideal)
        counters["contra"] += int(contra)
        counters["gest_fit"] += int(gest_fit)
        counters["emo_ok"] += int(emo_ok)
        counters["emo_accept"] += int(emo_accept)
        counters["int_err_sum"] += int_err
        counters["target_ok"] += int(target_ok)
        counters["target_relevant"] += int(target_relevant)
        counters["target_ok_relevant"] += int(target_ok and target_relevant)
        counters["mode_ok"] += int(mode_ok)
        counters["silence_ok"] += int(silence_ok)
        counters["cont_ok"] += int(cont_ok)
        counters["dup_n"] += int(is_dup)
        counters["dup_err"] += int(dup_err)
        counters["observe_scene_n"] += int(is_observe_scene)
        counters["unnecessary"] += int(unnecessary)
        counters["needs_n"] += int(bool(lab.get("needs_reaction", True)))
        counters["missed"] += int(missed)
        counters["expressive"] += int(preset in EXPRESSIVE_PRESETS)
        counters["passive"] += int(preset in PASSIVE_PRESETS)
        counters["extra_api"] += int(p.get("extra_api_calls", 0))
        if lab.get("expected_continuity") not in (None, "continue"):
            counters["cont_nondefault_n"] += 1
            counters["cont_nondefault_ok"] += int(cont_ok)
        preset_counts[preset] += 1
        if not fit or contra:
            failures.append({
                "scenario_id": r.get("id"),
                "split": r.get("split"),
                "category": r.get("category"),
                "expected_mode": lab.get("expected_mode"),
                "expected_emotion": lab.get("expected_emotion"),
                "expected_target": lab.get("expected_target"),
                "ideal_presets": lab.get("ideal_presets"),
                "acceptable_presets": lab.get("acceptable_presets"),
                "forbidden_presets": lab.get("forbidden_presets"),
                "pred": p,
                "is_contradiction": bool(contra),
            })
    res = {
        "method": name,
        "n": n,
        "preset_fit_rate": round(100.0 * counters["fit"] / n, 2),
        "ideal_preset_rate": round(100.0 * counters["ideal"] / n, 2),
        "contradiction_rate": round(100.0 * counters["contra"] / n, 2),
        "gesture_fit_rate": round(100.0 * counters["gest_fit"] / n, 2),
        "emotion_accuracy": round(100.0 * counters["emo_ok"] / n, 2),
        "emotion_acceptable_rate": round(100.0 * counters["emo_accept"] / n, 2),
        "intensity_mae": round(counters["int_err_sum"] / n, 4),
        "target_accuracy": round(100.0 * counters["target_ok"] / n, 2),
        "target_misidentification_rate": round(100.0 * (counters["target_relevant"] - counters["target_ok_relevant"]) / max(1, counters["target_relevant"]), 2),
        "mode_accuracy": round(100.0 * counters["mode_ok"] / n, 2),
        "silence_decision_accuracy": round(100.0 * counters["silence_ok"] / n, 2),
        "continuity_accuracy": round(100.0 * counters["cont_ok"] / n, 2),
        "nondefault_continuity_accuracy": round(100.0 * counters["cont_nondefault_ok"] / max(1, counters["cont_nondefault_n"]), 2),
        "duplicate_reaction_error_rate": round(100.0 * counters["dup_err"] / max(1, counters["dup_n"]), 2),
        "unnecessary_reaction_rate": round(100.0 * counters["unnecessary"] / max(1, counters["observe_scene_n"]), 2),
        "missed_important_reaction_rate": round(100.0 * counters["missed"] / max(1, counters["needs_n"]), 2),
        "abstain_recall": round(100.0 * counters["abstain_ok"] / max(1, counters["abstain_n"]), 2),
        "false_abstain_rate": round(100.0 * counters["false_abstain"] / max(1, counters["nonabstain_n"]), 2),
        "expression_diversity_bits": entropy_bits(preset_counts, n),
        "unique_presets_used": len(preset_counts),
        "top1_preset_share": round(100.0 * max(preset_counts.values()) / n, 2) if preset_counts else 0.0,
        "expressive_preset_rate": round(100.0 * counters["expressive"] / n, 2),
        "passive_preset_rate": round(100.0 * counters["passive"] / n, 2),
        "extra_api_calls": counters["extra_api"],
        "pair_total": pair_total,
        "pair_both_ideal_rate": round(100.0 * pair_ok / max(1, pair_total), 2),
        "pair_sensitivity_rate": round(100.0 * pair_diff / max(1, pair_total), 2),
        "latency_p50_ms": percentile(lat, 50) if lat else None,
        "latency_p95_ms": percentile(lat, 95) if lat else None,
        "latency_p99_ms": percentile(lat, 99) if lat else None,
        "latency_mean_ms": round(sum(lat) / len(lat), 3) if lat else None,
        "model_size_kb": round(model_size_kb, 2) if model_size_kb is not None else None,
        "memory_mb": round(memory_mb, 2) if memory_mb is not None else None,
        "failure_count": len(failures),
        "preset_distribution": dict(preset_counts.most_common()),
    }
    return res, failures

def evaluate_strict(rows, preds, **kw):
    return evaluate_predictions(rows, preds, **kw)

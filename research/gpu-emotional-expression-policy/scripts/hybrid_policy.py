#!/usr/bin/env python3
"""Method F: existing rule guard + small model hybrid.

Safety-critical contexts (duplicate evidence, contested/low confidence, user distress,
study/reading quiet, explicit recognition correction) stay on the deterministic rule
fallback. Non-guard contexts use the compact model, with a dev-tuned confidence
threshold below which the rule decision is used. The output always uses the existing
18 preset keys and derived motion."""
from __future__ import annotations

from metrics import norm_pred
from rules_baseline import predict_rules
from scenario_schema import MOTION_BY_PRESET

SAFETY_REASONS = (
    "gate:duplicate",
    "abstain:",
    "guard:empathy_protection",
    "guard:third_person_or_quote",
    "guard:negated_joy",
    "guard:negated_anger",
    "guard:negated_fear",
    "guard:negated_surprise",
    "guard:contrast_tail_distress",
    "guard:distress_speech",
    "guard:double_negation",
    "guard:irony_sarcasm",
    "guard:playful_vs_anger",
    "guard:serious_anger",
    "afterglow:",
    "silent:",
)

def is_safety_rule(row, rule, model_pred, threshold, force_mode=False):
    rt = row.get("runtime", {}) or {}
    r = rule.get("reason", "")
    mconf = float(model_pred.get("confidence", 0.5))
    if bool(rt.get("duplicate_evidence", False)):
        return True
    if bool(rt.get("contested", False)) or float(rt.get("confidence", 0.9)) < 0.45:
        return True
    if bool(rt.get("user_distress", False)):
        return True
    # Study/reading quiet guard is protective only when there is no spoken draft;
    # engaged discussion about a book/problem (draft present) may still be lively.
    if r.startswith("guard:study_reading_quiet"):
        return not (row.get("character_utterance", "") or "").strip()
    if any(r.startswith(p) for p in SAFETY_REASONS):
        return True
    if mconf < threshold:
        return True
    if force_mode and r.startswith(("guard:study", "guard:empathy", "silent:", "afterglow:")):
        return True
    return False

def combine_prediction(row, model_pred, threshold=0.35, override_mode=True, force_mode=False, use_rule_modulation=True):
    rule = predict_rules(row)
    m = norm_pred(model_pred)
    if is_safety_rule(row, rule, m, threshold, force_mode=force_mode):
        out = dict(rule)
        # Keep model's intensity estimate only when it is a safety fallback? Rules intensity is calibrated
        # to runtime OCC; use rule intensity for safe fallback.
        out["gesture"] = MOTION_BY_PRESET.get(out["preset"], "idle")
        out["fallback_source"] = "rules"
        out["model_confidence"] = m["confidence"]
        out.pop("reason", None)
        return out
    # Keep existing deterministic memory/persona/fatigue modulation when it applies.
    # This preserves the explicit pair sensitivity of the existing adapter without
    # forcing the full rule preset decision on every turn.
    if use_rule_modulation and any(tag in rule.get("reason", "") for tag in ("+persona", "+mem_", "+fatigue")):
        out = dict(rule)
        out["gesture"] = MOTION_BY_PRESET.get(out["preset"], "idle")
        out["fallback_source"] = "rule_modulation"
        out["model_confidence"] = m["confidence"]
        out.pop("reason", None)
        return out
    out = dict(m)
    out["gesture"] = MOTION_BY_PRESET.get(out["preset"], "idle")
    out["abstained"] = bool(out.get("abstained", False)) and out["confidence"] < threshold
    if override_mode:
        # Mode/silence decision is safety-sensitive and handled deterministically by the rule guard.
        out["mode"] = rule["mode"]
    out["fallback_source"] = "model"
    out["model_confidence"] = m["confidence"]
    return out

def tune_threshold(dev_rows, dev_model_preds, thresholds=(0.25, 0.35, 0.45, 0.55, 0.65, 0.75), override_mode=True):
    """Tune on dev split weak labels only (never on gold)."""
    best = None
    for th in thresholds:
        preds = [combine_prediction(r, p, threshold=th, override_mode=override_mode) for r, p in zip(dev_rows, dev_model_preds)]
        # score: preset fit + ideal + gesture fit - contradiction - missed reaction
        fit = sum(p["preset"] in r["labels"]["acceptable_presets"] for r, p in zip(dev_rows, preds))
        ideal = sum(p["preset"] in r["labels"]["ideal_presets"] for r, p in zip(dev_rows, preds))
        contra = sum(p["preset"] in r["labels"]["forbidden_presets"] for r, p in zip(dev_rows, preds))
        missed = sum(bool(r["labels"].get("needs_reaction", True)) and p["preset"] in {"normal_close", "normal2_close", "normal_open", "normal2_open"} for r, p in zip(dev_rows, preds))
        score = (fit + 0.5 * ideal - 2.0 * contra - 0.25 * missed) / max(1, len(dev_rows))
        if best is None or score > best[0]:
            best = (score, th)
    return best[1], best[0]

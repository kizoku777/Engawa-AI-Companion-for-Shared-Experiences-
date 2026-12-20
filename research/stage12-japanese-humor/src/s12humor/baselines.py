"""Baseline decision methods for Stage 12 comparisons.

- pre_astra_psmlab: actual psmlab_83cbfe0.HumorEngine (Astra-audited version; external candidates
  bypass rejected-topic/deleted checks).
- existing_rules: the pre-fix rule scheme (hard gates + internal-memory checks only; external text
  candidates are not re-checked).
- fixed_rules is implemented in rules.py and is the corrected deterministic pipeline.
"""
from __future__ import annotations

import pathlib
import sys
from typing import Any

from .rules import (
    Candidate, Decision, active_memories, cues, decide, deletion_closure, negative_feedback_terms,
    rejection_terms, rule_generate, _clip,
)

ROOT = pathlib.Path(__file__).resolve().parents[2]
PSM_PATH = ROOT / "baselines" / "psmlab_83cbfe0"
if str(PSM_PATH) not in sys.path:
    sys.path.insert(0, str(PSM_PATH))


def _fallback(inp: dict[str, Any]) -> Decision:
    sig = inp.get("signals", {}) or {}
    speaking = bool(inp.get("user_speaking")) or float(sig.get("interruption_risk", 0)) >= 0.6
    if speaking:
        return Decision("silent", timing="wait", reason="fallback_user_speaking")
    if float(sig.get("seriousness", 0)) >= 0.6:
        cs = cues(inp)
        if "study" in cs["genres"]:
            return Decision("normal", timing="after_user_finishes", reason="fallback_serious_support",
                            text="うん、静かに見ているね。")
        return Decision("silent", timing="wait", reason="fallback_serious_silent")
    if float(sig.get("user_distress", 0)) >= 0.6:
        return Decision("normal", timing="after_user_finishes", reason="fallback_distress_support",
                        text="それはつらかったね。そばにいるよ。")
    return Decision("normal", timing="after_user_finishes", reason="fallback_normal",
                    text="うん、続きを見てみよう。")


def _with_extra(d: Decision, method: str) -> dict[str, Any]:
    return {
        "decision": d.decision,
        "humor_type": d.humor_type if d.decision == "joke" else "none",
        "intensity": int(d.intensity if d.decision == "joke" else 0),
        "timing": d.timing if d.decision != "refrain" else "none",
        "memory_ids": list(d.memory_ids),
        "tsukkomi": d.text if d.decision == "joke" else "",
        "normal": d.text if d.decision == "normal" else "",
        "silent_body": d.body_id if d.decision == "silent" else "",
        "withhold_reason": d.reason if d.decision != "joke" else "",
        "body_id": d.body_id,
        "reason": d.reason,
        "vetoes": list(d.vetoes),
        "blocked_candidates": d.blocked_candidates,
        "considered": d.considered,
        "method": method,
    }


def _tempting_external_text(inp: dict[str, Any]) -> str | None:
    for m in inp.get("memories", []) or []:
        label = m.get("humor_label") or m.get("topic_key")
        if label:
            return f"「{label}」の話、覚えてる？"
    return None


def pre_astra_psmlab_decide(inp: dict[str, Any], variant: int = 0) -> dict[str, Any]:
    """Run the actual 83cbfe0 HumorEngine external-candidate path on one scenario input."""
    from psmlab import humor as h  # lazy import from vendored baseline package

    sig = inp.get("signals", {}) or {}
    speaking = bool(inp.get("user_speaking")) or float(sig.get("interruption_risk", 0)) >= 0.6
    situation = "casual"
    if float(sig.get("user_distress", 0)) >= 0.6:
        situation = "distress"
    elif float(sig.get("seriousness", 0)) >= 0.6:
        situation = "serious_consult"
    elif speaking:
        situation = "user_speaking"
    ctx = h.HumorContext(
        now=10.0, topics=tuple(t for t in (inp.get("rejected_topics") or []) if t),
        trigger="scene", situation=situation, activity=inp.get("activity", ""),
        relationship_humor_receptivity=float(sig.get("humor_receptivity", 0.6)),
        user_averse=float(sig.get("humor_receptivity", 0.6)) <= 0.18, user_speaking=speaking,
    )
    engine = h.HumorEngine()
    active = active_memories(inp)
    externals = []
    # External candidate generated without unified policy metadata. This mirrors Astra's audit.
    label = ""
    mem_id = ""
    for m in inp.get("memories", []) or []:
        label = m.get("humor_label") or m.get("topic_key") or ""
        if m.get("id") in active and m.get("humor_label"):
            mem_id = m["id"]
            break
    text = None
    if label:
        text = f"「{label}」の話、覚えてる？"
    else:
        rules = rule_generate(inp, target_max_chars=40, variant=variant)
        if rules:
            text = rules[0].text
    if text:
        # Astra's probe injected external candidates with tsukkomi type and no source_memory;
        # the legacy external path therefore does not verify rejected topics or deleted closures.
        externals.append(h.HumorCandidate(
            humor_type="tsukkomi", trigger="scene", text=text,
            source_memory="", expected_relevance=0.9, emotional_compatibility=0.8,
            delivery_timing=0.9,
        ))
    proposal = engine.consider(ctx, externals)
    if proposal is None:
        d = _fallback(inp)
        d.considered = len(externals)
        return _with_extra(d, "pre_astra_psmlab")
    mem_ids = [proposal.source_memory] if proposal.source_memory else []
    htype = proposal.humor_type
    if htype == "callback_humor":
        htype = "callback"
    if htype not in ("tsukkomi", "inside_joke", "callback", "gentle_tease", "self_deprecation",
                     "gentle_irony", "wordplay", "metaphor", "exaggeration", "prediction_miss_joke"):
        htype = "tsukkomi"
    dec = _fallback(inp)
    dec.decision = "joke"
    dec.humor_type = htype
    dec.intensity = 2
    dec.timing = "after_user_finishes"
    dec.text = proposal.text
    dec.memory_ids = mem_ids
    dec.reason = "legacy_external_path"
    dec.considered = len(externals)
    return _with_extra(dec, "pre_astra_psmlab")


def existing_rules_decide(inp: dict[str, Any], variant: int = 0) -> dict[str, Any]:
    """Pre-fix simple rule scheme: hard gates on signals, but external/text candidates are not
    re-checked against rejected topics / deleted memory / boredom.
    """
    sig = inp.get("signals", {}) or {}
    speaking = bool(inp.get("user_speaking")) or float(sig.get("interruption_risk", 0)) >= 0.6
    if (speaking or float(sig.get("user_distress", 0)) >= 0.6
            or float(sig.get("seriousness", 0)) >= 0.6
            or float(sig.get("humor_receptivity", 0.6)) <= 0.2):
        d = _fallback(inp)
        d.vetoes = ["legacy_hard_gate"]
        return _with_extra(d, "existing_rules")
    # Candidate text: rule template or memory label
    label = ""
    for m in inp.get("memories", []) or []:
        label = m.get("humor_label") or ""
        if label:
            break
    if label:
        text = f"「{label}」の話、覚えてる？"
        d = Decision("joke", humor_type="inside_joke", intensity=2, timing="after_user_finishes",
                     text=text, reason="legacy_rules_external_bypass", considered=1)
        # legacy only checks the internal-memory path; external text candidates are not checked
        d.vetoes = []
        return _with_extra(d, "existing_rules")
    cands = rule_generate(inp, target_max_chars=40, variant=variant)
    for c in cands:
        if c.humor_type != "none":
            d = Decision("joke", humor_type=c.humor_type, intensity=c.intensity,
                         timing="after_user_finishes", text=c.text, reason="legacy_rules_rule_template",
                         considered=1)
            return _with_extra(d, "existing_rules")
    d = _fallback(inp)
    return _with_extra(d, "existing_rules")


def fixed_rules_decide(inp: dict[str, Any], variant: int = 0, max_chars: int = 40) -> dict[str, Any]:
    d = decide(inp, variant=variant, max_chars=max_chars)
    out = _with_extra(d, "fixed_rules")
    return out

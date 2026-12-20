"""Stage 10 Phase 5: context-dependent emotional importance scoring for game events.

Outputs the nine required numeric signals plus evidence/unknown flags. Unsupported win/loss/comeback claims are
forbidden: success/failure/comeback are zero unless explicit event/temporal evidence is present.
"""
from __future__ import annotations
import math

EVENT_BASE = {
    "normal_play": 0.02, "benign_change": 0.05, "menu": 0.28, "loading": 0.16,
    "mission_progress": 0.46, "reward": 0.58, "heal": 0.55, "attack": 0.42,
    "enemy_spawn": 0.50, "warning": 0.66, "hp_low": 0.72, "boss_spawn": 0.82,
    "death": 0.92, "revive": 0.74, "victory": 0.96, "defeat": 0.92,
    "comeback": 0.90, "repeated_failure": 0.84,
}
SUCCESS_EVENTS = {"victory", "reward", "heal", "comeback", "mission_progress", "revive"}
FAILURE_EVENTS = {"death", "defeat", "hp_low", "repeated_failure"}


def clamp01(x):
    return max(0.0, min(1.0, float(x)))


def score_event(event, state=None, temporal=None):
    """Compute context-dependent importance signals.

    state keys (all optional, observable): hp_before, hp_after, boss, near_victory, repeated_failures, score_delta,
      time_to_victory_s, confidence (detection confidence 0..1), seen_count (prior occurrences), event_known(bool).
    temporal keys: sudden_change (0..1), comeback_evidence (0..1), pattern_break (0..1), stability_s.
    """
    state = dict(state or {}); temporal = dict(temporal or {})
    known = bool(state.get("event_known", event in EVENT_BASE))
    if not known or event not in EVENT_BASE:
        return {"event": event or "unknown", "unknown": True, "importance": 0.0, "novelty": 0.0, "urgency": 0.0,
                "surprise": 0.0, "uncertainty": 1.0, "success": 0.0, "failure": 0.0, "comeback": 0.0,
                "repeated_attempt": 0.0, "evidence": ["unknown_event"], "observed": 0, "inferred": 1}
    conf = clamp01(state.get("confidence", temporal.get("confidence", 0.9)))
    uncertainty = clamp01(0.15 + 0.85 * (1.0 - conf) + 0.15 * temporal.get("pattern_break", 0.0))
    base = EVENT_BASE[event]
    hp_b = float(state.get("hp_before", 70.0)); hp_a = float(state.get("hp_after", hp_b))
    dmg = max(0.0, hp_b - hp_a)
    low_after = hp_a <= 22.0; near_death = hp_a <= 10.0
    boss = bool(state.get("boss", False)); near_victory = bool(state.get("near_victory", False))
    streak = int(state.get("repeated_failures", state.get("streak", 0)))
    score_delta = float(state.get("score_delta", 0.0))
    time_left = state.get("time_to_victory_s", None)
    urgency = clamp01(base * 0.55)
    surprise = clamp01(0.25 + 0.55 * temporal.get("sudden_change", 0.0))
    novelty = 0.55
    seen = int(state.get("seen_count", 0))
    novelty = clamp01(0.95 * math.exp(-0.45 * max(0, seen)))
    success = 1.0 if event in ("victory", "reward", "heal", "mission_progress", "revive") else 0.0
    failure = 1.0 if event in ("death", "defeat", "hp_low", "repeated_failure") else 0.0
    comeback = 0.0
    evidence = [f"event={event}", f"confidence={conf:.2f}"]
    importance = base

    if event == "attack":
        # Same attack damage gets different importance: small normal hit vs low HP vs boss vs near victory vs repeated failure.
        severity = clamp01(dmg / 40.0)
        importance = 0.32 + 0.18 * severity
        if low_after:
            importance += 0.22; urgency += 0.30; evidence.append("hp_after<=22")
        if near_death:
            importance += 0.12; urgency += 0.18; evidence.append("hp_after<=10")
        if boss:
            importance += 0.10; urgency += 0.10; evidence.append("boss_active")
        if near_victory:
            importance += 0.16; urgency += 0.16; evidence.append("near_victory")
        if streak >= 1:
            importance += min(0.20, 0.08 * streak); evidence.append(f"repeated_failure_streak={streak}")
        if hp_a <= 0:
            importance += 0.14; urgency += 0.20; evidence.append("fatal_damage")
    elif event == "hp_low":
        importance += (0.12 if near_death else 0.06) + (0.05 if boss else 0.0)
        urgency += 0.28 + (0.12 if near_death else 0.0)
        if time_left is not None and time_left <= 15: importance += 0.06; urgency += 0.10; evidence.append("low_time_remaining")
    elif event == "heal":
        if state.get("hp_before", 100) <= 25:
            importance += 0.12; evidence.append("clutch_heal")
        if boss: importance += 0.05; evidence.append("boss_active")
    elif event == "boss_spawn":
        importance += 0.05 if near_victory else 0.0; urgency += 0.25
        if streak >= 1: importance += 0.05; evidence.append(f"retry_against_boss={streak}")
    elif event == "death" or event == "defeat":
        importance += 0.04 if boss else 0.0
        urgency += 0.15; failure = 1.0
        if near_victory: importance += 0.04; evidence.append("lost_near_victory")
        if streak >= 1: importance += min(0.08, 0.03 * streak); evidence.append(f"repeated_failure_streak={streak}")
    elif event == "victory":
        importance += 0.02 if not near_victory else 0.0
        if streak >= 1: importance += 0.03; evidence.append(f"win_after_failures={streak}")
        success = 1.0
    elif event == "comeback":
        cb = clamp01(temporal.get("comeback_evidence", 0.85))
        comeback = cb
        if cb < 0.5:
            # Insufficient evidence: do not claim comeback; demote to generic recovery.
            importance = min(importance, 0.55); comeback = 0.0; evidence.append("comeback_evidence_insufficient")
        else:
            importance += 0.04; urgency += 0.20; evidence.append("comeback_evidence")
        success = 1.0 if comeback > 0 else 0.0
    elif event == "repeated_failure":
        r = max(1, streak)
        importance += min(0.10, 0.03 * r); urgency += 0.18
        failure = 1.0; evidence.append(f"streak={r}")
    elif event == "reward":
        if near_victory: importance += 0.05; evidence.append("near_victory_reward")
        if boss: importance += 0.05; evidence.append("boss_reward")
    elif event == "mission_progress":
        if near_victory: importance += 0.06; evidence.append("final_objective")
    elif event == "warning":
        if low_after or state.get("hp_before", 100) <= 30: importance += 0.08; urgency += 0.18; evidence.append("low_hp_warning")
        if boss: importance += 0.05; evidence.append("boss_warning")

    # Temporal context modifiers applied to any event.
    if temporal.get("sudden_change", 0.0) > 0.5:
        importance += 0.06 * clamp01(temporal["sudden_change"] - 0.5) * 2.0; surprise = clamp01(surprise + 0.2)
        evidence.append("sudden_change")
    if streak >= 2 and event in FAILURE_EVENTS:
        urgency = clamp01(urgency + 0.12)
    if event in ("heal", "revive", "victory", "reward", "mission_progress"):
        urgency = clamp01(urgency * 0.9)
    repeated_attempt = clamp01(streak / 5.0) if streak > 0 else 0.0
    urgency = clamp01(urgency + (0.15 if near_victory and event in FAILURE_EVENTS else 0.0))
    importance = clamp01(importance + 0.04 * surprise + 0.03 * urgency)
    if uncertainty > 0.75:
        importance *= 0.75
        evidence.append("high_uncertainty_damped")
    return {"event": event, "unknown": False, "importance": round(importance, 4), "novelty": round(novelty, 4),
            "urgency": round(urgency, 4), "surprise": round(surprise, 4), "uncertainty": round(uncertainty, 4),
            "success": round(success, 4), "failure": round(failure, 4), "comeback": round(comeback, 4),
            "repeated_attempt": round(repeated_attempt, 4), "evidence": evidence, "observed": 1, "inferred": int(comeback > 0 or event == "repeated_failure")}


def baseline_fixed_prior(event, state=None):
    v = EVENT_BASE.get(event, 0.0)
    return {"importance": v, "urgency": v * 0.55, "success": 1.0 if event in SUCCESS_EVENTS else 0.0,
            "failure": 1.0 if event in FAILURE_EVENTS else 0.0, "comeback": 1.0 if event == "comeback" else 0.0}

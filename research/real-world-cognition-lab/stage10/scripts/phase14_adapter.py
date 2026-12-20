"""Stage 10 Phase 5 adapter: map importance outputs to existing Phase 14 feature interfaces (no product code changes).

Targets (read-only references from integration/phase14-unified-companion @ 9b9745e / fix a30a2b8):
- dev.engawa.policy.SpontaneousSpeechGate.Features (22 floats) and SpontaneousSpeechGate.evaluate(...)
- dev.muse.plus.EmbodiedReactionScheduler (hint/activity/intensity/cooldown)
- dev.muse.plus.OccAppraisal.Input (desirability/expected/certainty/agency/...) and Appraisal.Feeling
"""
from __future__ import annotations

def to_gate_features(scores, activity="game", evidence_duplicate=0.0, budget_ok=1.0, recency_norm=0.2):
    """Return the 22-float vector in SpontaneousSpeechGate.Features order.

    Order: visualEventScore, sceneTransition, audioCueConf, audioAvailable, mediaDialogue, occIntensity,
    occArousal, occValenceAbs, expectationGap, foreshadowPayoff, predictionEvent, truthCorrection, userSpeaking,
    tenseScene, activityVideo, activityGame, activityReading, recencyNorm, utteranceLoad10m, embodiedReady,
    evidenceDuplicate, budgetOk.
    """
    imp = float(scores.get("importance", 0.0)); urg = float(scores.get("urgency", 0.0))
    sur = float(scores.get("surprise", 0.0)); unc = float(scores.get("uncertainty", 0.5))
    success = float(scores.get("success", 0.0)); fail = float(scores.get("failure", 0.0)); comeback = float(scores.get("comeback", 0.0))
    novelty = float(scores.get("novelty", 0.0)); rep = float(scores.get("repeated_attempt", 0.0))
    val_abs = max(success, fail * 0.9, comeback)
    arousal = min(1.0, 0.55 * imp + 0.35 * urg + 0.15 * sur)
    game = 1.0 if activity == "game" else 0.0; video = 1.0 if activity == "video" else 0.0; reading = 1.0 if activity == "reading" else 0.0
    return [
        imp,                         # visualEventScore (game UI event importance)
        min(1.0, 0.6 * sur + 0.4 * imp),  # sceneTransition (approximated from visual surprise)
        0.0, 0.0, 0.0,               # audioCueConf/audioAvailable/mediaDialogue: not produced by visual Stage10
        min(1.0, 0.4 * imp + 0.6 * val_abs),  # occIntensity
        arousal,                     # occArousal
        val_abs,                     # occValenceAbs
        min(1.0, 0.5 * sur + 0.5 * novelty),  # expectationGap
        comeback,                    # foreshadowPayoff proxy (comeback/closure magnitude)
        1.0 if (success > 0 or comeback > 0) else 0.0,  # predictionEvent proxy (outcome resolved)
        0.0,                         # truthCorrection (not a Stage10 claim)
        0.0,                         # userSpeaking (owned by Phase14 runtime)
        min(1.0, 0.5 * fail + 0.3 * urg + 0.4 * (1.0 - unc)),  # tenseScene
        video, game, reading, recency_norm, 0.0,
        1.0,                         # embodiedReady (runtime flag)
        min(1.0, evidence_duplicate), budget_ok,
    ]


def to_embodied_hint(scores):
    """Suggest an EmbodiedReactionScheduler-compatible activity/hint/intensity (scheduler enforces cooldowns)."""
    if scores.get("unknown"):
        return {"activity": "game", "hint": "NONE", "intensity": 0.0, "reason": "unknown_event_abstain"}
    imp = float(scores.get("importance", 0.0)); sur = float(scores.get("surprise", 0.0)); fail = float(scores.get("failure", 0.0))
    cb = float(scores.get("comeback", 0.0)); succ = float(scores.get("success", 0.0))
    if cb > 0.5 or (succ > 0.5 and imp >= 0.6):
        hint = "SURPRISE_GLANCE"; reason = "victory_or_comeback"
    elif fail > 0.5 and imp >= 0.7:
        hint = "QUIET_EMPATHY"; reason = "loss_or_low_hp"
    elif imp >= 0.65:
        hint = "ATTENTIVE_TENSE"; reason = "high_importance"
    elif sur >= 0.5 and imp >= 0.4:
        hint = "SURPRISE_GLANCE"; reason = "sudden_change"
    else:
        hint = "COOLDOWN_PRESENCE"; reason = "low_importance_no_action"
    return {"activity": "game", "hint": hint, "intensity": round(min(1.0, 0.4 * imp + 0.3 * sur + 0.3 * max(fail, cb)), 4), "reason": reason}


def to_occ_input(scores):
    """Map to OccAppraisal.Input fields (desirability/expected/certainty/agency)."""
    success = float(scores.get("success", 0.0)); fail = float(scores.get("failure", 0.0)); cb = float(scores.get("comeback", 0.0))
    desirability = max(-1.0, min(1.0, success + cb - fail))
    expected = 0.0
    certainty = max(0.05, min(1.0, 1.0 - float(scores.get("uncertainty", 0.5))))
    return {"desirability": round(desirability, 4), "expected": expected, "certainty": round(certainty, 4), "agency": -0.5,
            "outcome_known": bool(not scores.get("unknown") and (success > 0 or fail > 0 or cb > 0))}


def adapt(scores, activity="game"):
    return {"gate_features": to_gate_features(scores, activity), "embodied": to_embodied_hint(scores), "occ": to_occ_input(scores)}

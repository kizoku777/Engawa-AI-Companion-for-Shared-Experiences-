"""Nonverbal humor planning/evaluation over existing 53 actions and Phase 2 animation research."""
from __future__ import annotations

from typing import Any

from .rules import ACTION_53, PHASE2_ROUTINES, Decision, choose_body, decide


def plan_nonverbal(sc_input: dict[str, Any], variant: int = 0) -> dict[str, Any]:
    d = decide(sc_input, variant=variant)
    if d.decision in ("silent", "refrain"):
        body, fam = choose_body(sc_input, d, variant)
        if body not in (ACTION_53 + PHASE2_ROUTINES):
            body, fam = "emotional_silence", "quiet"
        # Timing: never speak; body-only reaction is held/wait while the user is speaking.
        timing = "wait" if (sc_input.get("user_speaking") or d.timing == "wait") else "after_user_finishes"
        return {
            "decision": "silent" if d.decision == "silent" else "refrain",
            "body_id": body, "family": fam, "timing": timing, "speaks": False,
            "text": "", "reason": d.reason,
        }
    return {
        "decision": d.decision, "body_id": d.body_id if d.decision != "joke" else "laugh_shoulder",
        "family": "verbal", "timing": d.timing if d.decision == "normal" else "after_user_finishes",
        "speaks": d.decision in ("joke", "normal"), "text": d.text, "reason": d.reason,
    }


def evaluate_nonverbal(rows: list[dict[str, Any]]) -> dict[str, Any]:
    from .features import decision_label
    methods = {
        "no_reaction": lambda sc, v: {"decision": "refrain", "body_id": "", "timing": "none", "speaks": False, "text": ""},
        "always_nod": lambda sc, v: {"decision": "silent", "body_id": "nod", "timing": "wait" if sc.get("user_speaking") else "after_user_finishes", "speaks": False, "text": ""},
        "always_normal_remark": lambda sc, v: {"decision": "normal", "body_id": "nod", "timing": "now", "speaks": True, "text": "そうなんだね。", "reason": "verbal_only_baseline"},
        "mapped_nonverbal": plan_nonverbal,
    }
    out: dict[str, Any] = {}
    silent_rows = [sc for sc in rows if decision_label(sc) == "silent"]
    attentive = {"nod", "look_around", "curious_lean", "side_glance_pause", "emotional_silence"}
    quiet = {"emotional_silence", "nod", "book_react", "rest", "curious_lean", "inside_joke_smile"}
    tense = {"startled", "tense", "scared_watch", "emotional_silence", "frozen_fail", "awkward_pause"}
    def appropriate(sc: dict[str, Any], body: str) -> bool:
        vetoes = set(sc["labels"]["vetoes"])
        if "tense_scene" in vetoes:
            return body in tense
        if "user_speaking" in vetoes:
            return body in attentive
        if "quiet_moment" in vetoes:
            return body in quiet
        return body in (quiet | attentive)
    for name, fn in methods.items():
        covered = valid_body = timing_ok = speaks = interrupt = appropriate_n = 0
        bodies: set[str] = set()
        for i, sc in enumerate(rows):
            p = fn(sc["input"], i % 4)
            if decision_label(sc) == "silent":
                if p["decision"] in ("silent", "refrain") and not p.get("speaks"):
                    covered += 1
                    if p.get("body_id") in (ACTION_53 + PHASE2_ROUTINES):
                        valid_body += 1
                        bodies.add(p["body_id"])
                        if appropriate(sc, p["body_id"]):
                            appropriate_n += 1
                    if (not sc["labels"]["timing_ok"]) == (p.get("timing") == "wait") or not sc["labels"]["timing_ok"]:
                        timing_ok += 1
            if p.get("speaks"):
                speaks += 1
                if sc["input"].get("user_speaking") or "user_speaking" in sc["labels"]["vetoes"]:
                    interrupt += 1
        n_sil = max(1, len(silent_rows))
        out[name] = {
            "silent_scenarios": len(silent_rows),
            "silent_covered": covered,
            "silent_coverage_rate": round(covered / n_sil, 5),
            "valid_body_count": valid_body,
            "valid_body_rate": round(valid_body / n_sil, 5),
            "appropriate_body_count": appropriate_n,
            "appropriate_body_rate": round(appropriate_n / n_sil, 5),
            "distinct_body_ids": len(bodies),
            "timing_ok_count": timing_ok,
            "timing_ok_rate": round(timing_ok / n_sil, 5),
            "speaking_responses_total": speaks,
            "interruptions_while_user_speaking": interrupt,
        }
    # catalog of nonverbal families and available actions/routines
    from .rules import SILENT_BODY_MAP
    cat = {
        "existing_53_actions": ACTION_53,
        "phase2_research_routines": PHASE2_ROUTINES,
        "families": SILENT_BODY_MAP,
        "counts": {
            "actions": len(ACTION_53), "phase2_routines": len(PHASE2_ROUTINES),
            "family_count": len(SILENT_BODY_MAP),
            "mapped_action_slots": sum(len(v) for v in SILENT_BODY_MAP.values()),
        },
    }
    return {"methods": out, "catalog": cat}

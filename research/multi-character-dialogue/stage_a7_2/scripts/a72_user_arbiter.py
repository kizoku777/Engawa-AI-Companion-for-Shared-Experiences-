#!/usr/bin/env python3
"""Stage A7.2 user-turn priority arbiter (device-side policy candidate).

Implements P0-P6 priority handling before DeepSeek generation / lookahead display:
- P0 stop/cancel/refusal: cancel prefetched speech, 1-line acknowledge, stop conversation.
- P1 explicit question/call/correction: cancel prefetch, answer first, max 2 lines.
- P2 user participation: center user, optional quick reaction, keep tone natural.
- P3 important screen change (separate event input)
- P4 character banter / P5 normal spontaneous / P6 light backchannel/nonverbal
Ambient inputs (other people's talk, game audio, video lines) are filtered from
direct user-turn handling; misrecognition triggers clarify/ignore, not fabricated answer.
Pure Python candidate mirrored later in Android Java candidate.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Any, Iterable

import a72_core as C

PRIORITY_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "P4": 4, "P5": 5, "P6": 6, "FILTERED": 9}
AMBIENT_TYPES = {"others_conversation", "game_audio", "video_line"}


@dataclass
class UserEventDecision:
    user_type: str
    priority: str
    action: str                 # respond_now | acknowledge_stop | clarify | observe | respond_p2
    respond_required: bool
    cancel_prefetch: bool
    max_lines: int
    first_line_direct_answer: bool
    stop_conversation: bool
    allow_character_banter_before_answer: bool
    suppress_api_call: bool
    deadline_ms: int
    note: str

    def to_dict(self):
        return asdict(self)


class UserTurnArbiter:
    def classify(self, user_text: str) -> tuple[str, str]:
        utype = C.classify_user_type(user_text)
        return utype, C.PRIORITY_BY_TYPE.get(utype, "P2")

    def decide(self, user_text: str | None, snap_threshold_ms: int = 100) -> UserEventDecision:
        if not user_text or not str(user_text).strip():
            return UserEventDecision("none", "NONE", "observe", False, False, 0, False, False, False, False, 0,
                                     "no user speech; handle screen/self events by lower priority")
        utype, prio = self.classify(user_text)
        if utype in AMBIENT_TYPES:
            return UserEventDecision(utype, "FILTERED", "observe", False, False, 0, False, False, True, True, 0,
                                     "ambient/other-person/game/video input; do not treat as user turn or answer it")
        if utype == "misrecognition":
            return UserEventDecision(utype, "P5", "clarify", False, False, 1, False, False, False, True, 500,
                                     "possible ASR misrecognition; do not fabricate an answer; clarify briefly only if useful")
        if utype == "stop_request":
            return UserEventDecision(utype, "P0", "acknowledge_stop", True, True, 1, True, True, False, False, snap_threshold_ms,
                                     "cancel prefetched lines immediately; short acknowledgment; stop conversation")
        if utype in ("direct_question", "call", "correction"):
            return UserEventDecision(utype, "P1", "respond_now", True, True, 2, True, False, False, False, snap_threshold_ms,
                                     "explicit user question/call/correction: answer directly in line 1; no banter first")
        if utype == "topic_change":
            return UserEventDecision(utype, "P1", "respond_now", True, True, 2, True, False, False, False, snap_threshold_ms,
                                     "topic change is user-led; acknowledge/answer first, then optional continuation")
        # P2 participation: impression/surprise/dissatisfaction/short backchannel/laugh/user_intent
        return UserEventDecision(utype, "P2", "respond_p2", False, False, 2, False, False, False, False, 300,
                                 "user participates; react naturally if speaking, do not force a direct answer or hijack")

    def should_answer(self, decision: UserEventDecision) -> bool:
        return decision.respond_required or decision.action == "respond_p2"

    def order_events(self, events: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
        """Stable priority ordering for mixed events with keys {kind, priority, ...}"""
        def key(ev):
            p = str(ev.get("priority") or "P6")
            if p == "FILTERED" or ev.get("kind") in ("ambient",):
                return (PRIORITY_RANK["FILTERED"],)
            return (PRIORITY_RANK.get(p, 6),)
        return sorted(list(events), key=key)

    def user_priority_events(self, user_text: str | None, screen_importance: str = "medium",
                             character_banter_pending: bool = False, normal_spontaneous: bool = False) -> list[dict[str, Any]]:
        """Create priority-tagged candidate events in P0-P6 order (excluding filtered ambient)."""
        events = []
        if user_text:
            d = self.decide(user_text)
            if d.priority != "FILTERED":
                events.append({"kind": "user", "priority": d.priority, "decision": d.to_dict()})
        if screen_importance == "high":
            events.append({"kind": "screen_change", "priority": "P3", "importance": "high"})
        elif screen_importance == "medium":
            events.append({"kind": "screen_change", "priority": "P5", "importance": "medium"})
        if character_banter_pending:
            events.append({"kind": "character_banter", "priority": "P4"})
        if normal_spontaneous:
            events.append({"kind": "spontaneous", "priority": "P5"})
        return self.order_events(events)

    def pick_first_speaker(self, decision: UserEventDecision, duo: bool, last_speaker: str | None = "A") -> str:
        if not duo:
            return "A"
        if decision.user_type in ("direct_question", "call", "correction", "stop_request", "topic_change"):
            # answer from the character who did not just speak / is addressed; deterministic candidate
            return "B" if last_speaker == "A" else "A"
        return "A" if last_speaker != "A" else "B"

    def validate_model_lines(self, lines: list[dict[str, str]], decision: UserEventDecision, single_mode: bool) -> dict[str, Any]:
        """Post-generation guard: no invented user speech, stop ack limit, direct answer first."""
        issues = []
        texts = [str(x.get("text") or "") for x in lines]
        speakers = [str(x.get("speaker") or "") for x in lines]
        if single_mode and any(s != "A" for s in speakers):
            issues.append("single_mode_non_A_speaker")
        if any(t.startswith("ユーザー") or "ユーザー:「" in t or "ユーザー：\"" in t for t in texts):
            issues.append("invented_user_speech")
        if decision.stop_conversation and len(lines) > 1:
            issues.append("stop_request_should_be_single_ack_max1")
        if decision.first_line_direct_answer and not texts:
            issues.append("missing_direct_answer")
        return {"ok": len(issues) == 0, "issues": issues, "line_count": len(lines)}


if __name__ == "__main__":
    arb = UserTurnArbiter()
    for c in C.load_user_priority_cases()[:6]:
        print(c["expected_type"], arb.decide(c["user_utterance"]).to_dict())

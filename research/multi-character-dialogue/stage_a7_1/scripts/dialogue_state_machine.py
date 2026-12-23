#!/usr/bin/env python3
"""Stage A7.1 Priority 5: utterance state machine for interrupt/display/history integrity.

States: GENERATING, GENERATED, QUEUED, DISPLAYING, DISPLAYED, PARTIALLY_DISPLAYED,
CANCELLED, EXPIRED, WAITING_USER, INTERRUPTED.

Guarantees:
- Undisplayed utterances never enter committed_history or memory context.
- Fully displayed utterances are never removed by cancel/screen-change.
- Partial display keeps only the actually displayed prefix in history (flagged).
- Late generation results from stale generation/world revision are ignored.
- In duo mode one speaker can be cancelled without cancelling the other speaker.
- Important screen changes discard only undisplayed queued lookahead.
- User-question waiting blocks spontaneous display until answer/timeout.
No API/TTS/GPU dependencies.
"""
from __future__ import annotations
import hashlib
from dataclasses import dataclass, field, asdict
from typing import Any, Optional

STATES = ["GENERATING", "GENERATED", "QUEUED", "DISPLAYING", "DISPLAYED", "PARTIALLY_DISPLAYED",
          "CANCELLED", "EXPIRED", "WAITING_USER", "INTERRUPTED"]
ACTIVE_UNDISPLAYED = {"GENERATING", "GENERATED", "QUEUED", "WAITING_USER"}


@dataclass
class Utterance:
    uid: str
    generation_id: int
    speaker: str
    text: str
    state: str = "GENERATED"
    world_revision: int = 0
    created_ms: float = 0.0
    ttl_ms: float = 8000.0
    displayed_chars: int = 0
    priority: int = 1
    reason: str = ""
    response_mode: str = "statement"  # statement | question | answer

    @property
    def displayed_prefix(self) -> str:
        return self.text[:max(0, min(len(self.text), self.displayed_chars))]


class DialogueStateMachine:
    def __init__(self, mode: str = "duo"):
        assert mode in ("single", "duo")
        self.mode = mode
        self.world_revision = 0
        self.generation_epoch = 0
        self._seq = 0
        self.items: dict[str, Utterance] = {}
        self.order: list[str] = []
        self.displayed_history: list[dict] = []   # only actually displayed (complete or partial prefix)
        self.memory_committed: list[dict] = []    # only fully DISPLAYED utterances
        self.waiting_user: bool = False
        self.waiting_for_uid: Optional[str] = None
        self.cancelled_generations: set[int] = set()
        self.interrupted_topic: Optional[dict] = None
        self.events: list[dict] = []

    def _log(self, event: str, **kw):
        self.events.append({"event": event, **kw})

    def _new_uid(self, gen_id: int) -> str:
        self._seq += 1
        return f"u_{gen_id}_{self._seq}"

    def begin_generation(self, speaker: str = "A") -> str:
        self.generation_epoch += 1
        uid = self._new_uid(self.generation_epoch)
        u = Utterance(uid=uid, generation_id=self.generation_epoch, speaker=speaker, text="", state="GENERATING",
                      world_revision=self.world_revision)
        self.items[uid] = u; self.order.append(uid)
        return uid

    def submit_generated(self, generation_id: int, lines: list[dict], now_ms: float = 0.0, ttl_ms: float = 8000.0) -> list[dict]:
        """Accept generated lines. Stale generation (< current epoch) is ignored."""
        if generation_id < self.generation_epoch or generation_id in self.cancelled_generations:
            self._log("stale_generation_ignored", generation_id=generation_id, current_epoch=self.generation_epoch)
            return []
        out = []
        for i, ln in enumerate(lines or []):
            sp = str(ln.get("speaker", "A"))
            if self.mode == "single" and sp != "A":
                self._log("speaker_violation_ignored", generation_id=generation_id, speaker=sp)
                continue
            if self.mode == "duo" and sp not in ("A", "B"):
                continue
            tx = str(ln.get("text", "")).strip()
            if not tx:
                continue
            uid = self._new_uid(generation_id)
            u = Utterance(uid=uid, generation_id=generation_id, speaker=sp, text=tx, state="QUEUED",
                          world_revision=self.world_revision, created_ms=now_ms, ttl_ms=ttl_ms,
                          priority=int(ln.get("priority", 1)), response_mode=str(ln.get("response_mode", "statement")))
            self.items[uid] = u; self.order.append(uid)
            out.append(asdict(u))
        return out

    def display_next(self, now_ms: float = 0.0) -> Optional[dict]:
        self.expire(now_ms)
        for uid in self.order:
            u = self.items.get(uid)
            if not u:
                continue
            if self.waiting_user and uid != self.waiting_for_uid:
                continue
            if u.state in ("QUEUED", "WAITING_USER"):
                u.state = "DISPLAYING"
                self._log("display_start", uid=uid, generation_id=u.generation_id, speaker=u.speaker)
                return asdict(u)
        return None

    def update_partial(self, uid: str, displayed_chars: int) -> dict:
        u = self.items[uid]
        if u.state not in ("DISPLAYING", "PARTIALLY_DISPLAYED"):
            raise ValueError(f"cannot update partial in state {u.state}")
        u.displayed_chars = max(0, min(len(u.text), int(displayed_chars)))
        if u.displayed_chars > 0:
            u.state = "PARTIALLY_DISPLAYED"
        return asdict(u)

    def finish_display(self, uid: str) -> dict:
        u = self.items[uid]
        if u.state not in ("DISPLAYING", "PARTIALLY_DISPLAYED"):
            raise ValueError(f"cannot finish display in state {u.state}")
        u.displayed_chars = len(u.text)
        u.state = "DISPLAYED"
        entry = {"uid": uid, "generation_id": u.generation_id, "speaker": u.speaker, "text": u.text, "partial": False}
        self.displayed_history.append(entry)
        self.memory_committed.append(entry)
        self._log("displayed", uid=uid, speaker=u.speaker)
        if self.waiting_for_uid == uid:
            self.waiting_user = False; self.waiting_for_uid = None
        return asdict(u)

    def cancel_partial(self, uid: str, reason: str = "interrupted") -> dict:
        """Stop display mid-way; commit only the actually displayed prefix, not hidden suffix."""
        u = self.items[uid]
        if u.state in ("GENERATING", "GENERATED", "QUEUED"):
            u.state = "CANCELLED"; u.reason = reason
            self._log("cancelled_before_display", uid=uid)
            return asdict(u)
        if u.state in ("DISPLAYING", "PARTIALLY_DISPLAYED"):
            u.reason = reason
            prefix = u.displayed_prefix
            u.state = "PARTIALLY_DISPLAYED"
            already = any(h.get("uid") == uid and h.get("partial") for h in self.displayed_history)
            if prefix and not already:
                entry = {"uid": uid, "generation_id": u.generation_id, "speaker": u.speaker, "text": prefix, "partial": True, "reason": reason}
                self.displayed_history.append(entry)
            if self.waiting_for_uid == uid:
                self.waiting_user = False; self.waiting_for_uid = None
            self._log("partial_display_committed", uid=uid, prefix_len=len(prefix), suffix_dropped=len(u.text) - len(prefix))
            return asdict(u)
        return asdict(u)

    def cancel_generation(self, generation_id: int, speaker: Optional[str] = None, reason: str = "cancel") -> list[str]:
        cancelled = []
        for uid in self.order:
            u = self.items[uid]
            if u.generation_id != generation_id:
                continue
            if speaker is not None and u.speaker != speaker:
                continue
            if u.state in ACTIVE_UNDISPLAYED:
                u.state = "CANCELLED"; u.reason = reason; cancelled.append(uid)
                self._log("cancelled", uid=uid, speaker=u.speaker)
            elif u.state in ("DISPLAYING", "PARTIALLY_DISPLAYED"):
                self.cancel_partial(uid, reason)
                cancelled.append(uid)
        if speaker is None:
            self.cancelled_generations.add(generation_id)
        return cancelled

    def interrupt_user(self, text: str, now_ms: float = 0.0, generation_id: Optional[int] = None) -> list[str]:
        """User interrupt: cancel undisplayed lookahead, keep displayed history, remember topic for resume."""
        cancelled = []
        for uid in self.order:
            u = self.items[uid]
            if u.state in ACTIVE_UNDISPLAYED or u.state in ("DISPLAYING", "PARTIALLY_DISPLAYED"):
                if u.state in ACTIVE_UNDISPLAYED:
                    u.state = "CANCELLED"; u.reason = "user_interrupt"; cancelled.append(uid)
                else:
                    self.cancel_partial(uid, "user_interrupt"); cancelled.append(uid)
        if self.displayed_history:
            last = self.displayed_history[-1]
            self.interrupted_topic = {"text": last["text"], "speaker": last["speaker"], "at_ms": now_ms}
        if generation_id is not None:
            self.cancelled_generations.add(generation_id)
        self._clear_wait_if_gone()
        self._log("user_interrupt", text=text[:100], cancelled=len(cancelled))
        return cancelled

    def screen_change(self, important: bool = True, now_ms: float = 0.0) -> list[str]:
        """World/screen changed: expire queued lookahead on older world revision; keep displayed."""
        self.world_revision += 1
        expired = []
        if important:
            for uid in self.order:
                u = self.items[uid]
                if u.world_revision < self.world_revision and u.state in ACTIVE_UNDISPLAYED:
                    u.state = "EXPIRED"; u.reason = "screen_changed_important"; expired.append(uid)
            # Displayed / partially displayed remain untouched
            self._clear_wait_if_gone()
            self._log("screen_change_important", revision=self.world_revision, expired=len(expired))
        else:
            self._log("screen_change_minor", revision=self.world_revision)
        return expired

    def late_result(self, generation_id: int, world_revision: int, now_ms: float = 0.0) -> bool:
        """Late result from a cancelled/stale generation or old world is ignored."""
        if generation_id < self.generation_epoch or generation_id in self.cancelled_generations or world_revision != self.world_revision:
            self._log("late_result_ignored", generation_id=generation_id, world_revision=world_revision, current_world=self.world_revision)
            return True
        return False

    def ask_user(self, uid: str, question_text: str = "") -> None:
        u = self.items[uid]
        u.response_mode = "question"
        self.waiting_user = True
        self.waiting_for_uid = uid
        if u.state in ("GENERATED", "QUEUED"):
            u.state = "WAITING_USER"
        self._log("waiting_user", uid=uid, question=question_text[:80])

    def user_reply(self) -> None:
        self.waiting_user = False
        self.waiting_for_uid = None
        if self.interrupted_topic:
            self._log("user_reply_topic_resume_available", topic=self.interrupted_topic.get("text", "")[:60])
        self._log("user_reply")

    def _clear_wait_if_gone(self):
        if self.waiting_user and self.waiting_for_uid:
            u = self.items.get(self.waiting_for_uid)
            if u is None or u.state in ("EXPIRED", "CANCELLED"):
                self.waiting_user = False
                self.waiting_for_uid = None

    def expire(self, now_ms: float = 0.0) -> list[str]:
        expired = []
        for uid in self.order:
            u = self.items[uid]
            if u.state in ACTIVE_UNDISPLAYED and u.ttl_ms is not None and now_ms - u.created_ms > u.ttl_ms:
                u.state = "EXPIRED"; u.reason = "ttl_expired"; expired.append(uid)
        self._clear_wait_if_gone()
        return expired

    def should_resume_topic(self) -> Optional[dict]:
        return dict(self.interrupted_topic) if self.interrupted_topic else None

    def mark_interrupted(self, uid: str, reason: str = "interrupt") -> dict:
        u = self.items[uid]
        if u.state not in ("DISPLAYED",):
            u.state = "INTERRUPTED"; u.reason = reason
        self._log("marked_interrupted", uid=uid)
        return asdict(u)

    def snapshot(self) -> dict:
        return {
            "mode": self.mode, "world_revision": self.world_revision, "generation_epoch": self.generation_epoch,
            "waiting_user": self.waiting_user, "state_counts": self._counts(),
            "displayed_history": list(self.displayed_history), "memory_committed": list(self.memory_committed),
            "interrupted_topic": self.interrupted_topic,
        }

    def _counts(self) -> dict:
        c = {s: 0 for s in STATES}
        for u in self.items.values():
            c[u.state] = c.get(u.state, 0) + 1
        return c


if __name__ == "__main__":
    sm = DialogueStateMachine("duo")
    sm.generation_epoch = 1
    sm.submit_generated(1, [{"speaker": "A", "text": "足場が崩れた！"}, {"speaker": "B", "text": "下が危ないぞ。"}], now_ms=0)
    u = sm.display_next(0); sm.finish_display(u["uid"])
    v = sm.display_next(10); sm.update_partial(v["uid"], 3); sm.cancel_partial(v["uid"], "user_interrupt")
    print(sm.snapshot())

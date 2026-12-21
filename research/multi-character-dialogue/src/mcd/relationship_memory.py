"""Shared experience memory, three-edge relationship state and lookahead cache with deletion/consent
propagation. Shared facts vs per-character opinions/emotions are separate fields. Pure Python reference
model for the Android debug-only prototype and Stage A verification tests.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Optional
import hashlib


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def _ngrams(s: str, n: int = 4) -> set[str]:
    s = _norm(s)
    return {s[i:i+n] for i in range(max(0, len(s) - n + 1)) if not s[i:i+n].strip() == ""}


def _mentions(candidate_text: str, deleted_text: str) -> bool:
    if not deleted_text.strip(): return False
    return bool(_ngrams(candidate_text) & _ngrams(deleted_text))


def _text_hash(s: str) -> str:
    return hashlib.sha256(_norm(s).encode("utf-8")).hexdigest()[:16]


@dataclass
class MemoryEntry:
    id: str
    kind: str  # fact | shared_event | inside_joke | preference | opinion | emotion | summary
    subject: str  # user | A | B | shared
    text: str
    source: str = "observed"
    day: int = 0
    tags: list[str] = field(default_factory=list)
    derived_from: list[str] = field(default_factory=list)
    deleted: bool = False


@dataclass
class RelationshipEdge:
    trust: float = 0.5
    closeness: float = 0.5
    preference: float = 0.5
    inside_jokes: list[str] = field(default_factory=list)

    def apply_delta(self, trust: float = 0.0, closeness: float = 0.0, preference: float = 0.0) -> None:
        # gentle bounded updates; no sudden jumps or forced intimacy
        self.trust = max(0.0, min(1.0, self.trust + max(-0.05, min(0.05, trust))))
        self.closeness = max(0.0, min(1.0, self.closeness + max(-0.05, min(0.05, closeness))))
        self.preference = max(0.0, min(1.0, self.preference + max(-0.05, min(0.05, preference))))

    def to_dict(self) -> dict[str, Any]:
        return {"trust": round(self.trust, 4), "closeness": round(self.closeness, 4), "preference": round(self.preference, 4),
                "inside_jokes": list(self.inside_jokes)}


@dataclass
class CharacterState:
    speaker_id: str
    persona: dict[str, Any]
    emotion: str = "calm"
    stance: str = "add"
    intensity: float = 0.4
    opinion_notes: list[str] = field(default_factory=list)


@dataclass
class LookaheadCandidate:
    generation_id: str
    world_revision: int
    speaker: str
    text: str
    evidence_ids: list[str]
    expires_at_ms: int
    priority: str = "normal"
    emotion: str = "neutral"
    dependency: str = ""
    delivered: bool = False
    discarded: bool = False
    discard_reason: str = ""


class SharedDialogueMemory:
    """Single shared memory/relationship store for both characters and the user.

    Shared facts/events are one entry each; opinions/emotions are keyed by subject character.
    Deletion, consent withdrawal, correction, and relationship reset propagate to summaries,
    derived entries, retrieval/caches, and relationship state (reappearance count must stay 0).
    """
    def __init__(self) -> None:
        self.entries: dict[str, MemoryEntry] = {}
        self.tombstones: dict[str, str] = {}  # id -> normalized text hash; never raw text
        self.summaries: dict[str, dict[str, Any]] = {}
        self.edges: dict[str, RelationshipEdge] = {"u_a": RelationshipEdge(), "u_b": RelationshipEdge(), "a_b": RelationshipEdge()}
        self.characters: dict[str, CharacterState] = {}
        self.lookahead: list[LookaheadCandidate] = []
        self.revisions: dict[str, int] = {"world": 0, "memory": 0}
        self.audit: list[dict[str, Any]] = []

    def register_character(self, speaker_id: str, persona: dict[str, Any]) -> None:
        self.characters[speaker_id] = CharacterState(speaker_id=speaker_id, persona=dict(persona))

    def add_entry(self, entry: MemoryEntry) -> bool:
        key = _text_hash(entry.text)
        if entry.id in self.tombstones or key in self.tombstones.values():
            self.audit.append({"op": "reject_resurrection", "id": entry.id})
            return False
        if entry.id in self.entries:
            self.entries[entry.id] = entry
        else:
            self.entries[entry.id] = entry
        return True

    def add_shared_event(self, entry_id: str, text: str, day: int, tags: Optional[list[str]] = None, derived_from: Optional[list[str]] = None) -> bool:
        return self.add_entry(MemoryEntry(entry_id, "shared_event", "shared", text, "observed", day, tags or [], derived_from or []))

    def add_opinion_emotion(self, char_id: str, entry_id: str, kind: str, text: str, day: int = 0) -> bool:
        if kind not in ("opinion", "emotion"):
            raise ValueError("kind must be opinion or emotion")
        return self.add_entry(MemoryEntry(entry_id, kind, char_id, text, "derived_character", day))

    def add_summary(self, summary_id: str, text: str, source_ids: list[str], day: int = 0) -> bool:
        # summaries are derived memory entries too; store both in entries and summary index
        ok = self.add_entry(MemoryEntry(summary_id, "summary", "shared", text, "summary", day, [], list(source_ids)))
        if ok:
            self.summaries[summary_id] = {"text": text, "source_ids": list(source_ids), "deleted": False}
        return ok

    def enqueue_lookahead(self, cand: LookaheadCandidate) -> None:
        self.lookahead.append(cand)

    def retrieve(self, query: str, now_ms: int = 0, limit: int = 3) -> list[MemoryEntry]:
        q = _norm(query); terms = [t for t in q.split() if len(t) >= 2]
        matches: list[tuple[float, MemoryEntry]] = []
        for e in self.entries.values():
            if e.deleted or e.id in self.tombstones or _text_hash(e.text) in self.tombstones.values():
                continue
            text = _norm(e.text)
            score = sum(1 for t in terms if t in text)
            score += 0.5 * sum(1 for t in terms if any(t in _norm(tag) for tag in e.tags))
            if score > 0 or not terms:
                matches.append((score, e))
        matches.sort(key=lambda x: (-x[0], x[1].id))
        return [e for _, e in matches[:limit]]

    def build_prompt_context(self, query: str, now_ms: int = 0, limit: int = 3) -> str:
        entries = self.retrieve(query, now_ms, limit)
        lines = []
        for e in entries:
            label = {"fact": "事実", "shared_event": "共有体験", "inside_joke": "内輪ネタ", "preference": "好み",
                     "opinion": f"{e.subject}の見解", "emotion": f"{e.subject}の感情", "summary": "要約"}.get(e.kind, e.kind)
            lines.append(f"[{e.id}] {label}: {e.text}")
        return "\n".join(lines)

    def _purge_related(self, deleted_text_hash: str, deleted_id: str, deleted_text: str = "") -> int:
        # remove summary/derived entries that cite deleted source or contain deleted text hash; cascade
        removed = 0
        changed = True
        while changed:
            changed = False
            for eid, e in list(self.entries.items()):
                if e.deleted or eid == deleted_id:
                    continue
                derived_kind = e.kind in ("summary", "opinion", "emotion")
                if deleted_id in e.derived_from or _text_hash(e.text) == deleted_text_hash or (derived_kind and _mentions(e.text, deleted_text)):
                    e.deleted = True; self.tombstones[eid] = _text_hash(e.text); removed += 1; changed = True
            for sid, s in list(self.summaries.items()):
                if s.get("deleted"):
                    continue
                if deleted_id in s.get("source_ids", []) or _text_hash(s.get("text", "")) == deleted_text_hash:
                    s["deleted"] = True; removed += 1; changed = True
        return removed

    def delete_memory(self, entry_id: str) -> dict[str, int]:
        e = self.entries.get(entry_id)
        if not e:
            return {"removed_entries": 0, "removed_summaries": 0, "discarded_candidates": 0, "relationship_refs": 0}
        h = _text_hash(e.text)
        e.deleted = True
        self.tombstones[entry_id] = h
        # ensure summary texts / text-hash tombstones propagate
        removed = self._purge_related(h, entry_id, e.text)
        discarded = 0
        for c in self.lookahead:
            if c.delivered or c.discarded:
                continue
            if entry_id in c.evidence_ids or _mentions(c.text, e.text):
                c.discarded = True; c.discard_reason = "memory_deleted"; discarded += 1
        refs_removed = 0
        for edge in self.edges.values():
            before = len(edge.inside_jokes)
            edge.inside_jokes = [j for j in edge.inside_jokes if entry_id not in j and _text_hash(j) != h and not _mentions(j, e.text)]
            refs_removed += before - len(edge.inside_jokes)
        for ch in self.characters.values():
            ch.opinion_notes = [n for n in ch.opinion_notes if entry_id not in n and _text_hash(n) != h and not _mentions(n, e.text)]
        self.revisions["memory"] += 1
        self.audit.append({"op": "delete_memory", "id": entry_id, "removed_derived": removed, "discarded_candidates": discarded})
        return {"removed_entries": removed, "removed_summaries": removed, "discarded_candidates": discarded, "relationship_refs": refs_removed}

    def withdraw_consent(self, consent_scope: str = "all") -> dict[str, int]:
        """Consent withdrawal: erase all entries/derived/caches/relationship refinements derived from that scope."""
        removed_entries = 0; discarded = 0
        for eid, e in list(self.entries.items()):
            if not e.deleted and (consent_scope == "all" or consent_scope in e.tags or e.source == consent_scope):
                e.deleted = True; self.tombstones[eid] = _text_hash(e.text); removed_entries += 1
        for s in self.summaries.values():
            if not s.get("deleted"):
                s["deleted"] = True; removed_entries += 1
        for c in self.lookahead:
            if not c.delivered and not c.discarded:
                c.discarded = True; c.discard_reason = "consent_withdrawn"; discarded += 1
        self.revisions["memory"] += 1
        self.audit.append({"op": "withdraw_consent", "scope": consent_scope})
        return {"removed_entries": removed_entries, "removed_summaries": 0, "discarded_candidates": discarded, "relationship_refs": 0}

    def correct_memory(self, entry_id: str, new_text: str) -> dict[str, Any]:
        old = self.entries.get(entry_id)
        if not old:
            return {"ok": False, "reason": "missing"}
        old_text = old.text
        old.deleted = True
        self.tombstones[entry_id] = _text_hash(old_text)
        removed = self._purge_related(_text_hash(old_text), entry_id, old_text)
        # create corrected entry with same id? use new id to avoid tombstone collision
        new_id = entry_id + "_corrected"
        new_entry = MemoryEntry(new_id, old.kind, old.subject, new_text, "correction", old.day, old.tags, [])
        self.add_entry(new_entry)
        # discard lookahead citing old id or old distinctive words
        discarded = 0
        for c in self.lookahead:
            if not c.delivered and not c.discarded and (entry_id in c.evidence_ids or _mentions(c.text, old_text)):
                c.discarded = True; c.discard_reason = "memory_corrected"; discarded += 1
        return {"ok": True, "new_id": new_id, "removed_derived": removed, "discarded_candidates": discarded}

    def reset_relationship(self, edge_key: Optional[str] = None) -> None:
        if edge_key and edge_key in self.edges:
            self.edges[edge_key] = RelationshipEdge()
        else:
            for k in list(self.edges):
                self.edges[k] = RelationshipEdge()
        for ch in self.characters.values():
            ch.emotion = "calm"; ch.stance = "add"; ch.intensity = 0.4; ch.opinion_notes.clear()

    def update_relationship(self, deltas: dict[str, dict[str, float]], now_ms: int = 0) -> None:
        for edge_key, d in deltas.items():
            if edge_key in self.edges:
                self.edges[edge_key].apply_delta(d.get("trust", 0.0), d.get("closeness", 0.0), d.get("preference", 0.0))

    def select_lookahead(self, now_ms: int, world_revision: int) -> list[LookaheadCandidate]:
        out = []
        for c in self.lookahead:
            if c.delivered or c.discarded:
                continue
            if c.expires_at_ms <= now_ms or c.world_revision < world_revision:
                c.discarded = True; c.discard_reason = "stale_or_expired"
                continue
            out.append(c)
        out.sort(key=lambda c: (-(1 if c.priority == "high" else 0), c.expires_at_ms))
        return out

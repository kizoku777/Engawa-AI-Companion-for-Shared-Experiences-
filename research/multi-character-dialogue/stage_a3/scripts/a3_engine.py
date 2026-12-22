#!/usr/bin/env python3
"""Stage A3 continuous multi-character conversation engine.

- Reuses the existing Engawa/Stage A `SharedDialogueMemory` reference implementation (no new DB).
- Keeps per-character personas/emotions/stances separate from shared memories/observation.
- Stateful history, topic, unresolved questions/jokes, displayed vs undisplayed lookahead,
  model-output vs parser-missing fields, display timing schedule, screen-change replanning.
- Streaming parser: incremental UTF-8 + JSON events/NDJSON, fail-closed on malformed/truncated.
- Prompts contain NO concrete example dialogue lines (fixes Stage A2 example mimicry).
"""
from __future__ import annotations
import codecs, hashlib, json, math, re, sys, time
from collections import Counter, deque
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Iterable

_here_path = Path(__file__).resolve()
ROOT = _here_path.parents[2] if len(_here_path.parents) > 2 else _here_path.parent
for _cand in [ROOT / "src", Path("/content"), Path("/content/src"), _here_path.parent]:
    if str(_cand) not in sys.path: sys.path.insert(0, str(_cand))
try:
    from mcd.relationship_memory import SharedDialogueMemory, MemoryEntry, LookaheadCandidate
except Exception:
    from relationship_memory import SharedDialogueMemory, MemoryEntry, LookaheadCandidate

TURN_KINDS = ["boke", "tsukkomi", "backchannel", "topic_intro", "disagree", "addition", "surprise",
              "prediction", "empathy", "joke_react", "quote_previous", "reuse_joke", "withdraw",
              "topic_close", "silence", "question", "answer", "observation", "title_comment", "reaction"]
EMOTIONS = ["calm", "happy", "excited", "surprised", "amused", "deadpan", "concerned", "curious", "tense", "annoyed"]
STANCES = ["agree", "tease", "oppose", "add", "correct", "abstain", "curious"]
FORBIDDEN_EXAMPLE_LINES = {"え、今の見た？", "見た見た、すごいな。"}

SYSTEM_PROMPT = ("あなたは日本語の自然会話を生成する脚本家です。キャラクターAとBの人格・3者間の関係性・"
                 "共有記憶・直近の会話履歴・現在の画面状況を踏まえ、自然な掛け合いを指定JSONのみで出力します。"
                 "説明文・メタ発言・制御用文字列を台詞に混ぜません。")


def norm_text(s: str) -> str:
    return re.sub(r"[\s\u3000]+", "", str(s or ""))


def char_overlap(a: str, b: str) -> float:
    a, b = norm_text(a), norm_text(b)
    if not a or not b: return 0.0
    ga = {a[i:i+2] for i in range(max(0, len(a)-1))} or {a}
    gb = {b[i:i+2] for i in range(max(0, len(b)-1))} or {b}
    return len(ga & gb) / max(1, len(ga | gb))


def scheduled_display_ms(text: str, kind: str = "main", emotion: str | None = None) -> int:
    """Display timing computed by the player/scheduler, kept separate from model output timing_ms."""
    if kind == "silence":
        return 1800
    n = len(text or "")
    if kind == "backchannel" or n <= 6:
        return 250
    if kind in ("joke_react", "boke", "tsukkomi") and n <= 18:
        return 380
    if emotion in ("surprised", "tense", "annoyed"):
        return 520
    return int(max(600, min(3200, n * 110)))  # rough reading/speech duration proxy (not TTS measured)


def parse_reply_to(v):
    if v is None: return None
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("user", "latest_user", "ユーザー"): return "user"
        try: return int(float(s))
        except Exception: return None
    if isinstance(v, (int, float)):
        try: return int(v)
        except Exception: return None
    return None


def validate_events(raw_events) -> list[dict]:
    if not isinstance(raw_events, list): raise ValueError("events must be a list")
    out = []
    for idx, e in enumerate(raw_events):
        if not isinstance(e, dict): continue
        speaker = str(e.get("speaker", "")).strip().upper()
        kind = str(e.get("kind", "")).strip() or None
        text = str(e.get("text", "") or "").strip()
        if speaker == "SILENCE" or kind == "silence":
            if speaker not in ("SILENCE", "A", "B"):
                continue
            out.append({"index": len(out), "speaker": "SILENCE", "kind": "silence", "text": "",
                        "emotion": str(e.get("emotion")).strip()[:24] if e.get("emotion") not in (None, "") else None,
                        "stance": str(e.get("stance")).strip()[:24] if e.get("stance") not in (None, "") else None,
                        "reply_to": None, "model_timing_ms": None,
                        "memory_ids": e.get("memory_ids") if isinstance(e.get("memory_ids"), list) else [],
                        "validity_condition": str(e.get("validity_condition", ""))[:200] or None,
                        "present": {k: k in e for k in ("speaker", "kind", "text", "emotion", "stance", "reply_to", "timing_ms", "memory_ids", "validity_condition")}})
            continue
        if speaker not in ("A", "B") or not text:
            continue
        # never allow raw control/example/placeholder text to be displayed
        if re.fullmatch(r"<[^>]*>", text) or "JSON" in text or text in FORBIDDEN_EXAMPLE_LINES:
            continue
        if len(text) > 160:
            text = text[:160]
        timing = e.get("timing_ms", e.get("timing"))
        try: timing_v = int(float(timing)) if timing is not None else None
        except Exception: timing_v = None
        if timing_v is not None: timing_v = max(100, min(3000, timing_v))
        emotion_raw = e.get("emotion"); stance_raw = e.get("stance")
        emotion = str(emotion_raw).strip()[:24] if emotion_raw not in (None, "") else None
        stance = str(stance_raw).strip()[:24] if stance_raw not in (None, "") else None
        out.append({"index": len(out), "speaker": speaker, "kind": kind, "text": text,
                    "emotion": emotion, "stance": stance, "reply_to": parse_reply_to(e.get("reply_to")),
                    "model_timing_ms": timing_v,
                    "memory_ids": [str(x) for x in (e.get("memory_ids") or []) if isinstance(x, (str, int))][:6],
                    "validity_condition": str(e.get("validity_condition", ""))[:200] or None,
                    "present": {k: k in e for k in ("speaker", "kind", "text", "emotion", "stance", "reply_to", "timing_ms", "memory_ids", "validity_condition")}})
    return out


def parse_events(raw: str) -> tuple[list[dict], dict]:
    """Parse model output; supports JSON object {"events":[...]} or NDJSON event objects."""
    t = (raw or "").strip()
    meta = {"format": None, "strict_json": False, "error": None}
    if not t:
        meta["error"] = "empty"; return [], meta
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t); t = re.sub(r"\s*```$", "", t)
    # whole JSON object/array
    i, j = t.find("{"), t.rfind("}")
    candidates = []
    if i >= 0 and j > i:
        frag = t[i:j+1]
        candidates.append(frag); candidates.append(re.sub(r",\s*([}\]])", r"\1", frag))
    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict) and "events" in obj:
                ev = validate_events(obj["events"])
                meta["format"] = "json_object"; meta["strict_json"] = True
                return ev, meta
            if isinstance(obj, list):
                ev = validate_events(obj)
                meta["format"] = "json_array"; meta["strict_json"] = True
                return ev, meta
        except Exception as ex:
            meta["error"] = str(ex)[:160]
    # NDJSON: one JSON object per line
    ev_all = []
    for line in t.splitlines():
        line = line.strip().rstrip(",")
        if not line or not line.startswith("{"): continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict) and "events" in obj: ev_all.extend(validate_events(obj["events"]))
            elif isinstance(obj, dict) and "speaker" in obj: ev_all.extend(validate_events([obj]))
        except Exception:
            continue
    if ev_all:
        meta["format"] = "ndjson"; meta["strict_json"] = False
        return ev_all, meta
    # array fragment without outer braces (recover complete objects if truncated)
    objs = re.findall(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', t)
    for o in objs:
        try:
            obj = json.loads(o)
            if isinstance(obj, dict) and "speaker" in obj: ev_all.extend(validate_events([obj]))
        except Exception:
            continue
    if ev_all:
        meta["format"] = "fragment_objects"; meta["strict_json"] = False
        return ev_all, meta
    meta["error"] = meta["error"] or "no parseable events"
    return [], meta


class A3StreamError(ValueError): pass


class A3StreamParser:
    """Incremental UTF-8 + JSON/NDJSON event stream parser (fail-closed, incomplete not emitted)."""
    def __init__(self, mode: str = "auto"):
        self.mode = mode
        self.decoder = codecs.getincrementaldecoder("utf-8")("strict")
        self.buf = ""
        self.pos = 0
        self.in_events = False
        self.events_seen = 0
        self.emitted = []
        self.cancelled = False
        self.failed = False
        self.error = None

    def cancel(self):
        self.cancelled = True; self.buf = ""; self.pos = 0

    def feed_bytes(self, chunk: bytes) -> list[dict]:
        if self.cancelled or self.failed: return []
        try:
            text = self.decoder.decode(chunk, final=False)
        except UnicodeDecodeError as e:
            self.failed = True; self.error = f"utf8_error:{e}"; raise A3StreamError(self.error)
        return self.feed_text(text)

    def feed_text(self, text: str) -> list[dict]:
        if self.cancelled or self.failed or not text: return []
        self.buf += text
        out = []
        if self.mode in ("ndjson",) or (self.mode == "auto" and '"events"' not in self.buf and "\n" in self.buf and '{"speaker"' in self.buf):
            return self._feed_ndjson()
        # JSON mode: locate "events" [ then scan balanced top-level objects
        if not self.in_events:
            m = re.search(r'"events"\s*:\s*\[', self.buf)
            if not m:
                # malformed complete-looking JSON? wait until finish
                return out
            self.in_events = True; self.pos = m.end()
        # skip separators
        while True:
            while self.pos < len(self.buf) and self.buf[self.pos] in " \t\r\n,":
                self.pos += 1
            if self.pos >= len(self.buf): break
            if self.buf[self.pos] == "]":
                break
            if self.buf[self.pos] != "{":
                # not a structured event object -> fail closed
                self.failed = True; self.error = f"unexpected char at {self.pos}: {self.buf[self.pos]!r}"; raise A3StreamError(self.error)
            end = self._scan_object(self.pos)
            if end is None:
                break  # incomplete object; wait for more bytes
            frag = self.buf[self.pos:end]
            try:
                obj = json.loads(frag)
            except Exception as e:
                self.failed = True; self.error = f"invalid_event_json:{e}"; raise A3StreamError(self.error)
            evs = validate_events([obj])
            if evs:
                out.extend(evs); self.events_seen += 1; self.emitted.extend(evs)
            self.pos = end
        return out

    def _scan_object(self, start: int):
        depth = 0; in_str = False; esc = False
        for i in range(start, len(self.buf)):
            c = self.buf[i]
            if in_str:
                if esc: esc = False
                elif c == "\\": esc = True
                elif c == '"': in_str = False
                continue
            if c == '"': in_str = True
            elif c == "{": depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0: return i + 1
        return None

    def _feed_ndjson(self) -> list[dict]:
        out = []
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            line = line.strip()
            if not line: continue
            try:
                obj = json.loads(line)
            except Exception as e:
                self.failed = True; self.error = f"invalid_ndjson:{e}"; raise A3StreamError(self.error)
            if isinstance(obj, dict) and "events" in obj: evs = validate_events(obj["events"])
            elif isinstance(obj, dict) and "speaker" in obj: evs = validate_events([obj])
            else: evs = []
            out.extend(evs); self.emitted.extend(evs)
        return out

    def finish(self) -> list[dict]:
        if self.cancelled or self.failed: return []
        out = []
        try:
            tail = self.decoder.decode(b"", final=True)
        except UnicodeDecodeError as e:
            self.failed = True; self.error = f"utf8_truncated:{e}"; raise A3StreamError(self.error)
        if tail: out.extend(self.feed_text(tail))
        if self.mode == "ndjson" or (not self.in_events and self.buf.strip()):
            out.extend(self._feed_ndjson())
        return out


class A3DialogueState:
    def __init__(self, context_id: str, persona_a: str, persona_b: str, scene: dict,
                 relationship_init: dict | None = None, memories: list[dict] | None = None):
        self.context_id = context_id
        self.persona_a = persona_a
        self.persona_b = persona_b
        self.scene = dict(scene or {})
        self.screen_state = {"summary": scene.get("world", ""), "event": scene.get("event", "START"),
                             "event_desc": "", "hp": 100, "score": 0, "tension": 3}
        self.recent_screen_changes = deque(maxlen=4)
        self.memory = SharedDialogueMemory()
        self.memory.register_character("A", {"persona": persona_a})
        self.memory.register_character("B", {"persona": persona_b})
        self.memory_catalog = {}
        for m in (memories or []):
            mid = str(m.get("id", f"m{len(self.memory_catalog)+1}"))
            kind = m.get("kind", "shared_event")
            if kind == "inside_joke":
                ok = self.memory.add_entry(MemoryEntry(mid, "inside_joke", "shared", m["text"], "observed", int(m.get("day", 1)), m.get("tags", [])))
            elif kind == "preference":
                ok = self.memory.add_entry(MemoryEntry(mid, "preference", "shared", m["text"], "observed", int(m.get("day", 1)), m.get("tags", [])))
            else:
                ok = self.memory.add_shared_event(mid, m["text"], int(m.get("day", 1)), m.get("tags", []))
            if ok: self.memory_catalog[mid] = m["text"]
        rel = relationship_init or {}
        for edge in ("u_a", "u_b", "a_b"):
            e = rel.get(edge) or {}
            self.memory.edges[edge].trust = float(e.get("trust", 0.5))
            self.memory.edges[edge].closeness = float(e.get("closeness", 0.5))
            self.memory.edges[edge].preference = float(e.get("preference", 0.5))
            self.memory.edges[edge].inside_jokes = list(e.get("inside_jokes", []))
        self.screen_state["event"] = scene.get("event", "START")
        self.screen_state["event_desc"] = scene.get("event", "")
        self.history: list[dict] = []          # displayed utterances/events
        self.undisplayed: list[dict] = []
        self.current_topic = scene.get("topic", scene.get("scenario", "雑談"))
        self.unresolved: list[dict] = []
        self.latest_user: dict | None = None
        self.world_revision = 0
        self.generation_id = 0
        self.silence_until_ms = 0
        self.stats = {"generated": 0, "displayed": 0, "rejected_duplicate": 0, "rejected_example": 0,
                      "discarded_replan": 0, "kept_replan": 0, "replans": 0, "user_interrupts": 0,
                      "silence_events": 0}

    def relationship_dict(self):
        return {k: self.memory.edges[k].to_dict() for k in ("u_a", "u_b", "a_b")}

    def memory_entries(self, query: str, limit: int = 6):
        # Reuse SharedDialogueMemory store; improve Japanese retrieval with char-bigram overlap
        # (Stage A2 relied on whitespace terms, which misses Japanese unsegmented text).
        q = query or ""
        terms = [t for t in re.split(r"[\s\u3000]+", q) if len(t) >= 2]
        scored = []
        for e in self.memory.entries.values():
            if e.deleted or e.id in self.memory.tombstones:
                continue
            score = 3.0 * char_overlap(q, e.text)
            score += sum(0.5 for t in terms if t in e.text)
            if e.kind == "inside_joke": score += 0.35
            if e.kind == "shared_event": score += 0.10
            scored.append((score, e.id, e))
        scored.sort(key=lambda x: (-x[0], x[1]))
        picked = [x[2] for x in scored[:limit]]
        # ensure at least one initial/shared memory and one inside joke can be seen when available
        for kind in ("shared_event", "inside_joke"):
            if not any(e.kind == kind for e in picked):
                cand = next((x[2] for x in scored if x[2].kind == kind), None)
                if cand is not None:
                    if len(picked) >= limit: picked = picked[:-1]
                    picked.append(cand)
        return picked

    def memory_ids_for_prompt(self, query: str):
        entries = self.memory_entries(query, limit=6)
        return [e.id for e in entries]

    def add_user_message(self, text: str):
        self.latest_user = {"text": text, "history_index": len(self.history), "resolved": False}
        self.history.append({"speaker": "USER", "text": text, "kind": "user", "emotion": None, "stance": None, "reply_to": None,
                             "displayed_at_ms": self.screen_state.get("time_ms", 0)})
        self.stats["user_interrupts"] += 1
        self.world_revision += 1

    def ingest_screen_event(self, event: dict, time_ms: int | None = None):
        prev = dict(self.screen_state)
        self.world_revision += 1
        self.screen_state = {**self.screen_state, **event}
        if time_ms is not None: self.screen_state["time_ms"] = time_ms
        desc = str(event.get("description", event.get("event_desc", event.get("event", ""))))
        event_id = event.get("event_id") or f"screen_{self.world_revision}"
        # shared observation entry (both characters share observation; no character-specific claim)
        if desc and event.get("record_memory", True):
            self.memory.add_shared_event(event_id, f"画面で観測: {desc}", day=int(event.get("day", 1)), tags=[str(event.get("event", "screen"))])
            self.memory_catalog[event_id] = f"画面で観測: {desc}"
        self.recent_screen_changes.append({"event": event.get("event"), "desc": desc, "time_ms": time_ms})
        # bounded relationship changes from scene meaning (not every event increases)
        valence = float(event.get("valence", 0.0) or 0.0)
        if valence:
            d = max(-0.03, min(0.03, valence * 0.03))
            self.memory.update_relationship({"u_a": {"trust": d, "closeness": d, "preference": d},
                                             "u_b": {"trust": d, "closeness": d, "preference": d},
                                             "a_b": {"trust": d, "closeness": d, "preference": d}})
        if event.get("topic"): self.current_topic = event["topic"]
        return {"prev": prev, "new": self.screen_state, "hp_delta": (self.screen_state.get("hp", 50) - prev.get("hp", 50)) if isinstance(prev.get("hp"), (int, float)) and isinstance(self.screen_state.get("hp"), (int, float)) else 0,
                "tension_delta": (self.screen_state.get("tension", 3) - prev.get("tension", 3)) if isinstance(prev.get("tension"), (int, float)) and isinstance(self.screen_state.get("tension"), (int, float)) else 0,
                "event_changed": prev.get("event") != self.screen_state.get("event"), "user_interrupt": False, "critical": bool(event.get("critical", False))}

    def build_prompt(self, n_events: int, start_hint: str | None = None, include_undisplayed: bool = True, extra_instruction: str = "") -> str:
        query = " ".join([str(self.current_topic or ""), str(self.screen_state.get("event_desc", "")), str(self.latest_user.get("text", "") if self.latest_user else ""),
                          self.persona_a, self.persona_b])
        mem_entries = self.memory_entries(query, limit=6)
        mem_lines = []
        for e in mem_entries:
            mem_lines.append(f"- [{e.id}] {e.text}")
        if not mem_lines:
            mem_lines.append("- なし")
        rel = self.relationship_dict()
        hist_lines = []
        for i, h in enumerate(self.history[-12:]):
            idx = max(0, len(self.history) - 12) + i
            sp = h.get("speaker"); tx = h.get("text"); kd = h.get("kind"); emo = h.get("emotion")
            hist_lines.append(f"{idx}: {sp} ({kd or 'main'}/{emo or 'unknown'}): {tx}")
        if not hist_lines: hist_lines.append("- まだ会話履歴はない")
        change_lines = [f"- {c.get('event')}: {c.get('desc')}" for c in list(self.recent_screen_changes)[-3:]] or ["- 変化なし"]
        unresolved_lines = [f"- {u.get('kind')} (by {u.get('speaker')}, idx {u.get('index')}): {u.get('text')}" for u in self.unresolved] or ["- なし"]
        undisp_lines = [f"- {u.get('speaker')} ({u.get('kind')}): {u.get('text')} [validity={u.get('validity_condition')}]" for u in self.undisplayed[-6:]] or ["- なし"]
        forbidden = list(dict.fromkeys([norm_text(h["text"]) for h in self.history if h.get("text")][-16:] +
                                        [norm_text(u["text"]) for u in self.undisplayed if u.get("text")]))
        latest_user = self.latest_user.get("text") if self.latest_user and not self.latest_user.get("resolved") else None
        if start_hint is None:
            # persona/context-based natural starting cue (not a global 50:50 rule)
            h = int(hashlib.sha256((self.context_id + "|" + str(self.screen_state.get("event", ""))).encode()).hexdigest()[:8], 16)
            start_hint = "B" if (h % 2 == 0 or "危" in str(self.screen_state.get("event_desc", "")) or "警告" in str(self.screen_state.get("event_desc", ""))) else "A"
        lines = [
            "【キャラクター】",
            f"A: {self.persona_a}",
            f"B: {self.persona_b}",
            "【3者間の関係性（trust/closeness/preference, 0..1, inside_jokes）】",
            json.dumps(rel, ensure_ascii=False),
            "【現在の画面状況】",
            json.dumps(self.screen_state, ensure_ascii=False),
            "【最近の画面変化】", *change_lines,
            "【現在の話題】", str(self.current_topic),
            "【共有記憶（参照してよいID付き。存在しない記憶を作らない）】", *mem_lines,
            "【直近の会話履歴（0始まりの行番号付き）】", *hist_lines,
            "【未解決の質問・冗談】", *unresolved_lines,
            "【ユーザーの最新発言】", (latest_user if latest_user else "なし"),
        ]
        if latest_user:
            lines += [
                "【最優先: ユーザー応答】",
                f"- 最初の1つ以上の発言で、ユーザーの最新発言「{latest_user}」に直接答える。reply_to は必ず \"user\" にする。",
                "- 相づち・鸚鵡返し・無関係な話題継続で逃げない。分からない場合は推測で捏造せず「分からない」と答える。",
            ]
        lines += [
            "【直前に表示済みの発言】", (f"{self.history[-1]['speaker']}: {self.history[-1]['text']}" if self.history else "なし"),
            "【未表示の先読み発言（重複禁止・必要なら継続/破棄判断の参考に）】", *undisp_lines,
            "【重複禁止リスト（これらと同じ/ほぼ同じ台詞を生成しない）】", " / ".join(forbidden[:20]) if forbidden else "なし",
            "【生成条件】",
            f"- 現在の話題について、続けて表示できる発言・沈黙イベントを最大{n_events}個生成する。",
            "- 未来の画面で起きていない出来事を予測・捏造しない。現在の画面状況と会話履歴に基づく。",
            "- 機械的なA→B交互を強制しない。Bが先に話しても、同じ話者が続いても、短い相づちや沈黙を挟んでもよい。",
            f"- 自然な開始役の目安: {start_hint}（不自然ならもう一方でもよい）。発話比率を50:50に固定しない。",
            "- 直前の発言に対して、言い換えだけでなく具体的な反応・ツッコミ・ボケ・意見・質問・共感のいずれかを返す。",
            "- 共有記憶/内輪ネタは自然に使える場合のみ使い、使ったら memory_ids にIDを入れる。",
            (f"- ユーザーの最新発言「{latest_user}」に、少なくとも1つの発言が reply_to=\"user\" で具体的に応答する。" if latest_user else "- ユーザー発言はない。"),
            "- speakerはA/B、または沈黙はspeaker=\"SILENCE\", kind=\"silence\", text=\"\"。",
            "- 各要素のフィールド: speaker, kind, text, emotion, stance, reply_to, timing_ms, memory_ids, validity_condition。",
            "- kind候補: " + ", ".join(TURN_KINDS),
            "- emotion候補: " + ", ".join(EMOTIONS) + " / stance候補: " + ", ".join(STANCES),
            "- reply_to: 履歴の行番号(整数)、ユーザー応答は \"user\"、不要なら null。",
            "- validity_condition: この発言が表示前に画面変化で無効になる条件を短く（例: 現在の話題/出来事が変わったら無効）。",
            "- timing_ms: 発言の間隔の目安(100..3000ms)をモデルが判断できれば整数、不要なら null。",
            "- 出力は次の構造のJSONオブジェクトのみ（説明・コードフェンス・例文なし）: {\"events\":[{\"speaker\":\"<AまたはB>\",\"kind\":\"<kind>\",\"text\":\"<日本語の発言>\",\"emotion\":\"<emotion>\",\"stance\":\"<stance>\",\"reply_to\":<整数|\"user\"|null>,\"timing_ms\":<整数|null>,\"memory_ids\":[\"<ID>\"],\"validity_condition\":\"<条件>\"}]}",
        ]
        if extra_instruction:
            lines.append("- 追加条件: " + extra_instruction)
        return "\n".join(lines)

    def apply_generated(self, events: list[dict], gen_id: int | None = None):
        self.generation_id = int(gen_id if gen_id is not None else self.generation_id + 1)
        seen_norm = {norm_text(h.get("text", "")) for h in self.history if h.get("text")}
        seen_norm |= {norm_text(u.get("text", "")) for u in self.undisplayed if u.get("text")}
        accepted = []
        for e in events:
            e = dict(e)
            e["generation_id"] = self.generation_id
            e["world_revision"] = self.world_revision
            if e.get("speaker") == "SILENCE":
                e["text"] = ""
                e["scheduled_gap_ms"] = scheduled_display_ms("", "silence")
                accepted.append(e); continue
            nt = norm_text(e.get("text", ""))
            if not nt: continue
            if e.get("text") in FORBIDDEN_EXAMPLE_LINES:
                self.stats["rejected_example"] += 1; continue
            if nt in seen_norm or any(char_overlap(e.get("text", ""), x.get("text", "")) >= 0.92 for x in self.undisplayed if x.get("text")) or nt in seen_norm:
                # exact duplicate/very close paraphrase in recent history/queue
                if nt in seen_norm or any(norm_text(x.get("text", "")) == nt for x in accepted):
                    self.stats["rejected_duplicate"] += 1; continue
            e["scheduled_gap_ms"] = scheduled_display_ms(e.get("text", ""), e.get("kind") or "main", e.get("emotion"))
            accepted.append(e); seen_norm.add(nt)
        # ensure no example lines even if model ignored
        self.undisplayed.extend(accepted)
        self.stats["generated"] += len(accepted)
        return accepted

    def _mark_displayed(self, e: dict, now_ms: int):
        e = dict(e)
        e["displayed_at_ms"] = now_ms
        self.history.append(e)
        self.stats["displayed"] += 1
        if e.get("speaker") == "SILENCE":
            self.stats["silence_events"] += 1; return e
        kind = e.get("kind")
        if kind in ("question",) or (e.get("text", "").rstrip().endswith(("?", "？"))):
            self.unresolved.append({"kind": "question", "speaker": e.get("speaker"), "text": e.get("text"), "index": len(self.history) - 1})
        if kind in ("joke_react", "boke", "reuse_joke"):
            if not any(u.get("text") == e.get("text") for u in self.unresolved):
                self.unresolved.append({"kind": "joke", "speaker": e.get("speaker"), "text": e.get("text"), "index": len(self.history) - 1})
        if e.get("reply_to") == "user" and self.latest_user is not None:
            self.latest_user["resolved"] = True
        self.unresolved = self.unresolved[-3:]
        return e

    def display_next(self, now_ms: int, min_gap_ms: int | None = None):
        if not self.undisplayed:
            return None
        e = self.undisplayed[0]
        wait = e.get("scheduled_gap_ms")
        if e.get("model_timing_ms") is not None:
            wait = e.get("model_timing_ms")
        if min_gap_ms is not None: wait = min_gap_ms
        if now_ms < self.silence_until_ms:
            return None
        # pop
        self.undisplayed.pop(0)
        if e.get("kind") == "silence" or e.get("speaker") == "SILENCE":
            self.silence_until_ms = now_ms + 1800
        e = self._mark_displayed(e, now_ms)
        e["next_gap_ms"] = wait
        return e

    def replan_after_screen_change(self, delta: dict, replan_model: dict | None = None, reason: str = ""):
        self.stats["replans"] += 1
        # deterministic safety: user interrupt / deleted consent / contradiction -> discard all undisplayed
        if delta.get("user_interrupt") or delta.get("deleted_or_consent") or delta.get("contradiction"):
            n = len(self.undisplayed); self.undisplayed.clear(); self.stats["discarded_replan"] += n
            return {"action": "REGENERATE_NOW", "discarded": n, "kept": 0, "reason": reason or "safety_override"}
        action = "KEEP_ALL"
        if replan_model:
            xs = [delta.get("hp_delta", 0) / 100.0, delta.get("score_delta", 0) / 400.0, delta.get("tension_delta", 0) / 10.0,
                  float(delta.get("surprise", 1.0 if delta.get("critical") else 0.4)), float(delta.get("critical", False)),
                  float(delta.get("user_interrupt", False)), float(delta.get("screen_change", delta.get("event_changed", False))),
                  float(delta.get("prev_hp", 50)) / 100.0, float(delta.get("prev_tension", 3)) / 10.0,
                  float(delta.get("new_hp", 50)) / 100.0, float(delta.get("new_tension", 3)) / 10.0,
                  float(delta.get("new_hp", 50) <= 0), float(delta.get("new_tension", 3) >= 8), float(delta.get("event_changed", False)),
                  float(delta.get("text_change", 0.5)), float(delta.get("event_special", False))]
            z = []
            for ci in range(len(replan_model["coef"])):
                s = replan_model["intercept"][ci]
                for j, x in enumerate(xs):
                    s += replan_model["coef"][ci][j] * ((x - replan_model["mean"][j]) / (replan_model["scale"][j] + 1e-9))
                z.append(s)
            action = replan_model["classes"][max(range(len(z)), key=lambda i: z[i])]
        elif delta.get("critical") or delta.get("event_changed") and delta.get("surprise", 0) > 0.72:
            action = "REGENERATE_NOW"
        elif delta.get("event_changed"):
            action = "PARTIAL_DISCARD"
        dropped = 0; kept = 0
        if action == "REGENERATE_NOW":
            dropped = len(self.undisplayed); self.undisplayed.clear()
        elif action == "PARTIAL_DISCARD":
            prev_ev = str(delta.get("prev", {}).get("event", ""))
            prev_desc = str(delta.get("prev", {}).get("event_desc", ""))
            survivors = []
            for u in self.undisplayed:
                vc = str(u.get("validity_condition") or "")
                old_ref = (prev_ev and prev_ev in (u.get("text", "") + vc)) or (prev_desc and char_overlap(prev_desc, u.get("text", "")) > 0.35)
                if not old_ref and u.get("kind") not in ("silence",):
                    survivors.append(u); kept += 1
                else:
                    dropped += 1
            self.undisplayed = survivors
        else:
            kept = len(self.undisplayed)
        self.stats["discarded_replan"] += dropped; self.stats["kept_replan"] += kept
        return {"action": action, "discarded": dropped, "kept": kept, "reason": reason}

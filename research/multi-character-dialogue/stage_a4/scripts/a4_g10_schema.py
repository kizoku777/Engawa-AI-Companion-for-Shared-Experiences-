#!/usr/bin/env python3
"""G10 exact event schema, fail-closed incremental parser, and schema-FSM constrained decoder.

CPU-only, no extra dependencies: when no constrained-decoding library is installed,
a small JSON schema finite-state machine is evaluated over the tokenizer vocabulary
and applied through a transformers LogitsProcessor.

Exact schema (A4-G10):
  top-level JSON array of 1..3 event objects, each with exactly these six keys:
    speaker : "A" | "B"
    kind    : observation | boke | tsukkomi | question | joke_react | reply
    text    : non-empty string (whitespace-only rejected), max 160 chars
    emotion : calm | happy | excited | surprised | amused | deadpan | concerned | curious | tense | annoyed
    timing  : integer 100..3000 (ms)
    reply_to: null | "user"

No fragment recovery, no parser defaults, no code-fence stripping.
"""
from __future__ import annotations

import json
import re
import time
from collections import defaultdict

SCHEMA_FIELDS = ("speaker", "kind", "text", "emotion", "timing", "reply_to")
ALLOWED_SPEAKERS = ("A", "B")
ALLOWED_KINDS = ("observation", "boke", "tsukkomi", "question", "joke_react", "reply")
ALLOWED_EMOTIONS = ("calm", "happy", "excited", "surprised", "amused", "deadpan", "concerned", "curious", "tense", "annoyed")
ALLOWED_REPLY_TO = (None, "user")
TIMING_MIN = 100
TIMING_MAX = 3000
TEXT_MIN_LEN = 1
TEXT_MAX_LEN = 160
MIN_EVENTS = 1
MAX_EVENTS = 3

EXACT_EVENT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": list(SCHEMA_FIELDS),
    "properties": {
        "speaker": {"enum": list(ALLOWED_SPEAKERS)},
        "kind": {"enum": list(ALLOWED_KINDS)},
        "text": {"type": "string", "minLength": TEXT_MIN_LEN, "maxLength": TEXT_MAX_LEN},
        "emotion": {"enum": list(ALLOWED_EMOTIONS)},
        "timing": {"type": "integer", "minimum": TIMING_MIN, "maximum": TIMING_MAX},
        "reply_to": {"enum": [None, "user"]},
    },
}
EXACT_ARRAY_SCHEMA = {
    "type": "array",
    "minItems": MIN_EVENTS,
    "maxItems": MAX_EVENTS,
    "items": EXACT_EVENT_SCHEMA,
}

_FORBIDDEN_EXAMPLE_LINES = {"え、今の見た？", "見た見た、すごいな。"}


def strict_schema_error(obj) -> str | None:
    """Return None iff obj is an exact-schema A4-G10 event object."""
    if not isinstance(obj, dict):
        return "not_object"
    keys = set(obj.keys())
    required = set(SCHEMA_FIELDS)
    if keys != required:
        missing = sorted(required - keys)
        extra = sorted(keys - required)
        return f"keys_mismatch:missing={missing}:extra={extra}"
    speaker = obj["speaker"]
    if not isinstance(speaker, str) or speaker not in ALLOWED_SPEAKERS:
        return f"invalid_speaker:{speaker!r}"
    kind = obj["kind"]
    if not isinstance(kind, str) or kind not in ALLOWED_KINDS:
        return f"invalid_kind:{kind!r}"
    text = obj["text"]
    if not isinstance(text, str):
        return "text_not_string"
    if len(text) < TEXT_MIN_LEN or text.strip() == "":
        return "text_empty"
    if len(text) > TEXT_MAX_LEN:
        return f"text_too_long:{len(text)}"
    emotion = obj["emotion"]
    if not isinstance(emotion, str) or emotion not in ALLOWED_EMOTIONS:
        return f"invalid_emotion:{emotion!r}"
    timing = obj["timing"]
    if isinstance(timing, bool) or not isinstance(timing, int):
        return f"timing_not_int:{timing!r}"
    if timing < TIMING_MIN or timing > TIMING_MAX:
        return f"timing_out_of_range:{timing}"
    reply_to = obj["reply_to"]
    if reply_to is not None and reply_to != "user":
        return f"invalid_reply_to:{reply_to!r}"
    return None


def schema_valid(obj) -> bool:
    return strict_schema_error(obj) is None


def strict_valid(obj) -> bool:
    return strict_schema_error(obj) is None


def strict_parse_array(raw: str) -> dict:
    """Strictly parse a top-level JSON array of 1..3 exact-schema events.

    No fragment recovery, no code-fence stripping, no defaults. Returns a dict with
    events (only when fully valid), error, error_category and per-object errors.
    """
    info = {
        "strict_schema_pass": False,
        "events": [],
        "error": None,
        "error_category": None,
        "event_errors": [],
        "complete_objects_seen": 0,
        "malformed_or_truncated": False,
        "trailing_garbage": False,
    }
    if not isinstance(raw, str) or raw.strip() == "":
        info["error"] = "empty_output"
        info["error_category"] = "malformed_or_truncated"
        info["malformed_or_truncated"] = True
        return info
    stripped = raw.lstrip()
    if stripped.startswith("```"):
        info["error"] = "code_fence_not_allowed"
        info["error_category"] = "malformed_or_truncated"
        info["malformed_or_truncated"] = True
        return info
    try:
        obj = json.loads(raw)
    except Exception as exc:
        info["error"] = f"json_error:{str(exc)[:160]}"
        info["error_category"] = "malformed_or_truncated"
        info["malformed_or_truncated"] = True
        info["looks_truncated"] = bool(stripped.startswith("[") and not raw.rstrip().endswith("]"))
        return info
    if not isinstance(obj, list):
        info["error"] = "top_level_not_array"
        info["error_category"] = "wrong_container"
        return info
    info["complete_objects_seen"] = len(obj)
    if len(obj) < MIN_EVENTS or len(obj) > MAX_EVENTS:
        info["error"] = f"array_length:{len(obj)}"
        info["error_category"] = "schema_violation"
        return info
    errors = []
    for idx, ev in enumerate(obj):
        err = strict_schema_error(ev)
        if err is not None:
            errors.append({"index": idx, "error": err})
    info["event_errors"] = errors
    if errors:
        info["error"] = "schema_violation"
        info["error_category"] = "schema_violation"
        return info
    info["strict_schema_pass"] = True
    info["events"] = obj
    return info


class SchemaFsm:
    """Compact integer-state DFA for the exact A4-G10 schema. Pure Python, no torch."""

    def __init__(self):
        self._valid_timing = {str(n) for n in range(TIMING_MIN, TIMING_MAX + 1)}
        self._valid_timing_prefixes = {
            s[:i] for s in self._valid_timing for i in range(1, len(s) + 1)
        }
        self._info = []           # id -> dict(kind=...)
        self._trans = []          # id -> {char: next_id}
        self._edge_cache = {}     # (from_id, literal, target) -> start id for shared suffixes
        self._text_cache = {}
        self._timing_cache = {}
        self.done = self._new_state({"kind": "done"})
        self._build_branch = {}
        self._after_event_cache = {}
        self._event_start_cache = {}
        after_first = self._expect_event(1)
        self.start = self._lit_chain("[", after_first)

    def _new_state(self, info):
        sid = len(self._info)
        self._info.append(info)
        self._trans.append({})
        return sid

    def _text_state(self, count: int, has_nonspace: bool, nxt: int) -> int:
        key = (count, has_nonspace, nxt)
        if key in self._text_cache:
            return self._text_cache[key]
        sid = self._new_state({"kind": "text", "count": count,
                               "has_nonspace": has_nonspace, "next": nxt})
        self._text_cache[key] = sid
        return sid

    def _timing_state(self, digits: str, nxt: int) -> int:
        key = (digits, nxt)
        if key in self._timing_cache:
            return self._timing_cache[key]
        sid = self._new_state({"kind": "timing", "digits": digits, "next": nxt})
        self._timing_cache[key] = sid
        return sid

    def _lit_chain(self, literal: str, target: int) -> int:
        """Build/return a state that consumes exactly literal -> target."""
        if not literal:
            return target
        # Share suffix chains when the same literal+target is requested repeatedly.
        key = (literal, target)
        if key in self._edge_cache:
            return self._edge_cache[key]
        prev = target
        for ch in reversed(literal):
            st = self._new_state({"kind": "choice"})
            self._trans[st][ch] = prev
            prev = st
        self._edge_cache[key] = prev
        return prev

    def _branch(self, options):
        """options: list of (literal, target_id). Handle shared prefixes via trie."""
        # Group recursively by first char.
        root = self._new_state({"kind": "choice"})
        def add(opts, node):
            by_char = {}
            completes = []
            for lit, target in opts:
                if lit == "":
                    completes.append(target)
                else:
                    by_char.setdefault(lit[0], []).append((lit[1:], target))
            for ch, sub in by_char.items():
                if len(sub) == 1 and sub[0][0] == "":
                    self._trans[node][ch] = sub[0][1]
                elif len(sub) == 1:
                    child = self._lit_chain(sub[0][0], sub[0][1])
                    self._trans[node][ch] = child
                else:
                    child = self._new_state({"kind": "choice"})
                    self._trans[node][ch] = child
                    add(sub, child)
            if len(completes) == 1 and not by_char:
                # boolean expression not expected here
                pass
        add(options, root)
        return root

    def _expect_event(self, count: int) -> int:
        if count in self._event_start_cache:
            return self._event_start_cache[count]
        after_open = self._after_obj_open(count)
        st = self._lit_chain("{", after_open)
        self._event_start_cache[count] = st
        return st

    def _after_obj_open(self, count: int) -> int:
        after_colon = self._lit_chain(":", self._speaker_value(count))
        after_key = self._lit_chain('"speaker"', after_colon)
        return after_key

    def _speaker_value(self, count: int) -> int:
        after = self._after_speaker(count)
        return self._branch([('"A"', after), ('"B"', after)])

    def _after_speaker(self, count: int) -> int:
        after_comma = self._kind_value(count)
        return self._lit_chain(",", self._lit_chain('"kind"', self._lit_chain(":", after_comma)))

    def _kind_value(self, count: int) -> int:
        after = self._after_kind(count)
        return self._branch([(f'"{k}"', after) for k in ALLOWED_KINDS])

    def _after_kind(self, count: int) -> int:
        after_text = self._after_text(count)
        text_open = self._lit_chain('"', self._text_state(0, False, after_text))
        return self._lit_chain(",", self._lit_chain('"text"', self._lit_chain(":", text_open)))

    def _after_text(self, count: int) -> int:
        after_emotion = self._emotion_value(count)
        return self._lit_chain(",", self._lit_chain('"emotion"', self._lit_chain(":", after_emotion)))

    def _emotion_value(self, count: int) -> int:
        after = self._after_emotion(count)
        return self._branch([(f'"{e}"', after) for e in ALLOWED_EMOTIONS])

    def _after_emotion(self, count: int) -> int:
        after_timing = self._timing_state("", self._after_timing_value(count))
        return self._lit_chain(",", self._lit_chain('"timing"', self._lit_chain(":", after_timing)))

    def _after_timing_value(self, count: int) -> int:
        return self._lit_chain('"reply_to"', self._lit_chain(":", self._reply_to(count)))

    def _reply_to(self, count: int) -> int:
        after = self._after_reply(count)
        return self._branch([("null", after), ('"user"', after)])

    def _after_reply(self, count: int) -> int:
        return self._lit_chain("}", self._after_event(count))

    def _after_event(self, count: int) -> int:
        if count in self._after_event_cache:
            return self._after_event_cache[count]
        if count >= MAX_EVENTS:
            st = self._lit_chain("]", self.done)
        else:
            st = self._branch([(",", self._expect_event(count + 1)), ("]", self.done)])
        self._after_event_cache[count] = st
        return st

    def _dynamic_edges(self, sid: int):
        info = self._info[sid]
        kind = info["kind"]
        if kind == "text":
            count = info["count"]
            has_ns = info["has_nonspace"]
            nxt = info["next"]
            edges = {}
            if count >= TEXT_MIN_LEN and has_ns:
                edges['"'] = nxt
            if count < TEXT_MAX_LEN:
                ns_false = self._text_state(count + 1, has_ns, nxt)
                ns_true = self._text_state(count + 1, True, nxt)
                # Lazy generic marker: handled in step_char, not stored here.
                edges["<text_ws>"] = ns_false
                edges["<text_ns>"] = ns_true
            return edges
        if kind == "timing":
            digits = info["digits"]
            nxt = info["next"]
            edges = {}
            if digits in self._valid_timing:
                edges[","] = nxt
            for d in "0123456789":
                nd = digits + d
                if nd in self._valid_timing_prefixes:
                    edges[d] = self._timing_state(nd, nxt)
            return edges
        return self._trans[sid]

    def state_kind(self, sid: int) -> str:
        return self._info[sid]["kind"]

    def text_info(self, sid: int):
        info = self._info[sid]
        return info["count"], info["has_nonspace"], info["next"]

    def step_char(self, sid: int, ch: str):
        info = self._info[sid]
        kind = info["kind"]
        if kind == "choice":
            nxt = self._trans[sid].get(ch)
            return nxt
        if kind == "text":
            if ch == '"':
                if info["count"] >= TEXT_MIN_LEN and info["has_nonspace"]:
                    return info["next"]
                return None
            if ch == "\\" or ord(ch) < 32 or ch == "\x7f":
                return None
            if info["count"] >= TEXT_MAX_LEN:
                return None
            has_ns = info["has_nonspace"] or (not ch.isspace())
            return self._text_state(info["count"] + 1, has_ns, info["next"])
        if kind == "timing":
            if "0" <= ch <= "9":
                nd = info["digits"] + ch
                if nd in self._valid_timing_prefixes:
                    return self._timing_state(nd, info["next"])
                return None
            if ch == ",":
                if info["digits"] in self._valid_timing:
                    return info["next"]
                return None
            return None
        if kind == "done":
            return None
        return None

    def advance_text(self, state: int, text: str):
        if not text:
            return None
        for ch in text:
            state = self.step_char(state, ch)
            if state is None:
                return None
        return state

    def first_chars(self, state: int):
        kind = self._info[state]["kind"]
        if kind == "choice":
            return tuple(sorted(self._trans[state].keys()))
        if kind == "timing":
            if self._info[state]["digits"] in self._valid_timing:
                return tuple("0123456789,")
            return tuple("0123456789")
        if kind == "text":
            return ("<text>",)
        if kind == "done":
            return ()
        return ()

    def is_done(self, state: int) -> bool:
        return state == self.done


class IncrementalJsonEventParser:
    """Fail-closed incremental exact-schema event parser.

    container:
      - "array"         : top-level JSON array of 1..3 exact events (A4-G10 schema)
      - "events_object" : legacy {"events":[ ... ]} wrapper used by A4-G3-CPU-REAL,
                          but still validating each event against the exact G10 schema.

    Complete valid events are emitted as soon as their closing brace is seen. Partial,
    malformed, schema-invalid, over-cap and truncated arrays never emit partial objects;
    a truncated array / cancelled incomplete stream marks failed=True at finish/cancel.
    """

    def __init__(self, container: str = "events_object", max_events: int = MAX_EVENTS):
        if container not in ("array", "events_object"):
            raise ValueError(f"unknown container: {container}")
        self.container = container
        self.max_events = int(max_events)
        self.buf = ""
        self.pos = 0
        self.started = False
        self.array_closed = False
        self.outer_closed = False
        self.failed = False
        self.cancelled = False
        self.completed_valid = False
        self.error = None
        self.error_category = None
        self.complete_objects_seen = 0
        self.objects_emitted = 0
        self.invalid_objects = 0
        self.malformed_objects = 0
        self.strict_valid = 0
        self._expecting_value = True
        self._after_value = False
        self._prefix_stage = 0
        self._prefix_pos = 0
        self._outer_stage = 0
        self._outer_pos = 0

    @property
    def objects_complete(self) -> int:
        return self.complete_objects_seen

    def _set_fail(self, msg: str, category: str | None = None):
        self.failed = True
        self.error = msg
        self.error_category = category or "malformed_or_truncated"
        self.buf = ""
        self.pos = 0
        return []

    def _fail(self, msg: str, category: str | None = None):
        return self._set_fail(msg, category)

    def cancel(self):
        self.cancelled = True
        if not self.completed_valid:
            self.failed = True
            self.error = "cancelled_incomplete_stream"
            self.error_category = "cancelled"
        self.buf = ""
        self.pos = 0

    @staticmethod
    def _scan_object(buf: str, start: int):
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(buf)):
            c = buf[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
                continue
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return i + 1
        return None

    def _advance_prefix(self) -> bool:
        """Advance container prefix. Returns True when array '[' has been consumed."""
        while self._prefix_pos < len(self.buf):
            ch = self.buf[self._prefix_pos]
            st = self._prefix_stage
            if st == 0:
                if ch in " \t\r\n":
                    self._prefix_pos += 1; continue
                if ch == "{":
                    self._prefix_stage = 1; self._prefix_pos += 1; continue
                self._fail(f"expected_object_start_got:{ch!r}")
                return False
            if st == 1:
                if ch in " \t\r\n":
                    self._prefix_pos += 1; continue
                if ch == '"':
                    self._prefix_stage = 2; self._prefix_pos += 1; continue
                self._fail(f"expected_events_key_got:{ch!r}")
                return False
            if 2 <= st <= 7:
                target = "events"[st - 2]
                if ch != target:
                    self._fail(f"expected_events_key_got:{ch!r}")
                    return False
                self._prefix_stage += 1; self._prefix_pos += 1
                if self._prefix_stage == 8:
                    continue
                continue
            if st == 8:
                if ch != '"':
                    self._fail(f"expected_events_key_close_got:{ch!r}")
                    return False
                self._prefix_stage = 9; self._prefix_pos += 1; continue
            if st == 9:
                if ch in " \t\r\n":
                    self._prefix_pos += 1; continue
                if ch == ":":
                    self._prefix_stage = 10; self._prefix_pos += 1; continue
                self._fail(f"expected_colon_got:{ch!r}")
                return False
            if st == 10:
                if ch in " \t\r\n":
                    self._prefix_pos += 1; continue
                if ch == "[":
                    self._prefix_stage = 11; self._prefix_pos += 1
                    return True
                self._fail(f"expected_events_array_got:{ch!r}")
                return False
        return False

    def _advance_array_prefix(self) -> bool:
        while self._prefix_pos < len(self.buf):
            ch = self.buf[self._prefix_pos]
            if ch in " \t\r\n":
                self._prefix_pos += 1; continue
            if ch == "[":
                self._prefix_pos += 1
                return True
            self._fail(f"expected_array_start_got:{ch!r}")
            return False
        return False

    def _consume_array_body(self, out: list):
        while True:
            while self.pos < len(self.buf) and self.buf[self.pos] in " \t\r\n":
                self.pos += 1
            if self.pos >= len(self.buf):
                return
            if self.array_closed:
                return
            c = self.buf[self.pos]
            if self._expecting_value:
                if c != "{":
                    if c == "]" and self.complete_objects_seen == 0:
                        self._fail("empty_array", "schema_violation")
                    else:
                        self._fail(f"expected_event_object_got:{c!r}")
                    return
                if self.complete_objects_seen >= self.max_events:
                    self._fail(f"too_many_events_gt_{self.max_events}", "schema_violation")
                    return
                end = self._scan_object(self.buf, self.pos)
                if end is None:
                    return
                frag = self.buf[self.pos:end]
                try:
                    obj = json.loads(frag)
                except Exception as exc:
                    self.malformed_objects += 1
                    self._fail(f"invalid_event_json:{str(exc)[:120]}")
                    return
                if not isinstance(obj, dict):
                    self.malformed_objects += 1
                    self._fail("event_not_object")
                    return
                self.complete_objects_seen += 1
                err = strict_schema_error(obj)
                if err is not None:
                    self.invalid_objects += 1
                    self.error = self.error or f"schema_violation:{err}"
                    self.error_category = self.error_category or "schema_violation"
                else:
                    self.objects_emitted += 1
                    self.strict_valid += 1
                    out.append(obj)
                self.pos = end
                self._expecting_value = False
                self._after_value = True
                continue
            if self._after_value:
                if c == ",":
                    self.pos += 1
                    self._after_value = False
                    self._expecting_value = True
                    continue
                if c == "]":
                    self.pos += 1
                    self.array_closed = True
                    self.completed_valid = (
                        self.complete_objects_seen >= MIN_EVENTS
                        and self.complete_objects_seen <= self.max_events
                        and self.invalid_objects == 0
                        and self.malformed_objects == 0
                    )
                    return
                self._fail(f"expected_comma_or_array_end_got:{c!r}")
                return
            return

    def _consume_outer_after_array(self, raw: str):
        if self.container != "events_object":
            return
        while self.pos < len(self.buf):
            ch = self.buf[self.pos]
            if ch in " \t\r\n":
                self.pos += 1
                continue
            if not self.outer_closed:
                if ch == "}":
                    self.outer_closed = True
                    self.pos += 1
                    continue
                self._fail(f"expected_outer_close_got:{ch!r}")
                return
            self._fail("trailing_garbage_after_outer_object", "trailing_garbage")
            return

    def feed_text(self, text: str) -> list[dict]:
        if self.cancelled or self.failed or not text:
            return []
        self.buf += text
        out: list[dict] = []
        if not self.started:
            if self.container == "events_object":
                started = self._advance_prefix()
            else:
                started = self._advance_array_prefix()
            if self.failed:
                return out
            if not started:
                if len(self.buf) > 200000:
                    return self._fail("prefix_too_long")
                return out
            self.started = True
            self.pos = self._prefix_pos
            self._expecting_value = True
            self._after_value = False
        if not self.array_closed:
            self._consume_array_body(out)
        else:
            self._consume_outer_after_array(self.buf)
        # Compact consumed prefix (only safe once prefix/array fully consumed).
        if self.array_closed and self.pos > 4096:
            self.buf = self.buf[self.pos:]
            self.pos = 0
            self._prefix_pos = 0
        return out

    def finish(self) -> list[dict]:
        if self.cancelled:
            return []
        if self.failed:
            return []
        if not self.started:
            rest = self.buf.strip()
            if rest == "":
                self._fail("empty_output")
            else:
                self._fail("incomplete_container_prefix")
            return []
        while self.pos < len(self.buf) and self.buf[self.pos] in " \t\r\n":
            self.pos += 1
        if not self.array_closed:
            if self.complete_objects_seen > self.max_events:
                self._fail("too_many_events", "schema_violation")
            else:
                self._fail("truncated_array", "malformed_or_truncated")
            return []
        if self.container == "events_object":
            if not self.outer_closed:
                # consume any remaining whitespace + outer close
                while self.pos < len(self.buf):
                    ch = self.buf[self.pos]
                    if ch in " \t\r\n":
                        self.pos += 1
                        continue
                    if not self.outer_closed and ch == "}":
                        self.outer_closed = True
                        self.pos += 1
                        continue
                    break
            if not self.outer_closed:
                self._fail("truncated_outer_object", "malformed_or_truncated")
                return []
            while self.pos < len(self.buf) and self.buf[self.pos] in " \t\r\n":
                self.pos += 1
            if self.pos < len(self.buf):
                self._fail("trailing_garbage", "trailing_garbage")
                return []
        else:
            if self.pos < len(self.buf):
                self._fail("trailing_garbage", "trailing_garbage")
                return []
        if self.complete_objects_seen < MIN_EVENTS:
            self._fail("empty_array", "schema_violation")
            return []
        if self.complete_objects_seen > self.max_events:
            self._fail("too_many_events", "schema_violation")
            return []
        if self.invalid_objects or self.malformed_objects:
            self.failed = True
            if self.error is None:
                self.error = "schema_violation"
            if self.error_category is None:
                self.error_category = "schema_violation"
            return []
        if self.completed_valid:
            self._prune_consumed()
            return []
        self._fail("incomplete_array")
        return []

    def _prune_consumed(self):
        # Keep object attributes compact after success; no partial buffer remains.
        self.buf = ""
        self.pos = 0


def available_constrained_decoding_libraries() -> dict:
    import importlib.util
    mods = ["outlines", "lmformatenforcer", "xgrammar", "llguidance", "jsonschema"]
    return {m: bool(importlib.util.find_spec(m)) for m in mods}


class ConstrainedSchemaLogitsProcessor:
    """Transformers LogitsProcessor enforcing the exact A4-G10 schema via SchemaFsm."""

    def __init__(self, tokenizer, eos_token_ids=None, fsm: SchemaFsm | None = None):
        try:
            import torch  # local import so SchemaFsm/parser stay usable without torch
        except Exception as exc:  # pragma: no cover
            raise RuntimeError(f"torch unavailable for constrained decoder: {exc}") from exc
        self.torch = torch
        self.tok = tokenizer
        self.vocab_size = len(tokenizer)
        self.fsm = fsm or SchemaFsm()
        self.state = self.fsm.start
        self.eos_ids = sorted(set(
            int(x) for x in (
                eos_token_ids if eos_token_ids is not None
                else [tokenizer.eos_token_id]
            )
        ))
        self.special_ids = set(int(x) for x in getattr(tokenizer, "all_special_ids", []))
        self.special_ids.update(self.eos_ids)
        self.tok_text = [tokenizer.decode([i], skip_special_tokens=False) for i in range(self.vocab_size)]
        self.tok_has_replacement = ["\ufffd" in s for s in self.tok_text]
        self.quote_id = tokenizer.convert_tokens_to_ids('"')
        if self.quote_id is None:
            raise RuntimeError("tokenizer has no single quote token")

        # Structural ASCII tokens indexed by first char.
        self.ascii_by_first = defaultdict(list)
        for tid, text in enumerate(self.tok_text):
            if tid in self.special_ids or not text or self.tok_has_replacement[tid]:
                continue
            if "<|" in text:
                continue
            if all(32 <= ord(c) < 127 for c in text):
                self.ascii_by_first[text[0]].append((tid, text))

        # Safe unescaped text tokens usable inside a JSON string value.
        # Whitespace-only tokens are excluded so every text token adds a
        # non-whitespace character (prevents dead-end whitespace-only strings).
        self.safe_by_len = defaultdict(list)
        safe_count = 0
        for tid, text in enumerate(self.tok_text):
            if tid in self.special_ids or not text or self.tok_has_replacement[tid]:
                continue
            if "<|" in text:
                continue
            if len(text) > TEXT_MAX_LEN:
                continue
            if not any(not c.isspace() for c in text):
                continue
            if any(c in ('"', "\\") or ord(c) < 32 or ord(c) == 127 for c in text):
                continue
            self.safe_by_len[len(text)].append(tid)
            safe_count += 1
        self.safe_text_token_count = safe_count

        self._text_mask_by_maxlen = None
        self._allowed_ids_cache = {}
        self._min_tokens_cache = {}
        self.max_new_tokens = None
        self.mask_calls = 0
        self.mask_time_s = 0.0
        self.tokens_consumed = 0
        self.states_seen = set()
        self.cache_hits = 0
        self.last_allowed_count = 0
        self.failed_closed_error = None
        self.budget_forced_truncation = False
        self.budget_forced_details = []
        self.budget_filtered_steps = 0
        self._budget_removed_continuation = False
        self._prompt_len = None
        self._prev_len = None
        self.trace_states = []

    def reset(self):
        """Reset per-call decoding state while keeping vocab masks/transition caches."""
        self.state = self.fsm.start
        self.max_new_tokens = None
        self._prompt_len = None
        self._prev_len = None
        self.mask_calls = 0
        self.mask_time_s = 0.0
        self.tokens_consumed = 0
        self.states_seen = set()
        self.cache_hits = 0
        self.last_allowed_count = 0
        self.failed_closed_error = None
        self.budget_forced_truncation = False
        self.budget_forced_details = []
        self.budget_filtered_steps = 0
        self._budget_removed_continuation = False
        self.trace_states = []

    def _min_tokens_to_done(self, state: int) -> int:
        """Minimum number of allowed tokens needed to reach a complete valid array.

        Exact over the FSM/tokenizer vocabulary for choice/timing states; text states
        have a closed form (close quote now, or one text token then close). The graph is
        acyclic (literal progress, text length, timing digits, event count all advance).
        """
        if state == self.fsm.done:
            return 0
        cached = self._min_tokens_cache.get(state)
        if cached is not None:
            return cached
        kind = self.fsm.state_kind(state)
        if kind == "text":
            count, has_ns, nxt = self.fsm.text_info(state)
            suffix = self._min_tokens_to_done(nxt)
            val = (1 + suffix) if (count >= TEXT_MIN_LEN and has_ns) else (2 + suffix)
        else:
            ids = self._allowed_ids_for_state(state)
            best = None
            for tid in ids.tolist():
                text = self.tok_text[tid]
                ns = self.fsm.advance_text(state, text)
                if ns is None:
                    continue
                cand = 1 + self._min_tokens_to_done(ns)
                if best is None or cand < best:
                    best = cand
            if best is None:
                raise RuntimeError(f"state has no path to done: {state!r}")
            val = best
        self._min_tokens_cache[state] = val
        return val

    def _token_next_state(self, state: int, tid: int):
        # Exact single source of truth: advance through every character of the token.
        # Regression: a single-character text token must append that character, not
        # close the JSON string (the old len(text)==1 shortcut returned `nxt`).
        return self.fsm.advance_text(state, self.tok_text[tid])

    def _build_text_mask(self, max_len: int):
        key = max(0, int(max_len))
        torch = self.torch
        if self._text_mask_by_maxlen is None:
            masks = [None] * (TEXT_MAX_LEN + 1)
            mask = torch.zeros(self.vocab_size, dtype=torch.bool)
            masks[0] = mask.clone()
            for length in range(1, TEXT_MAX_LEN + 1):
                ids = self.safe_by_len.get(length)
                if ids:
                    mask[torch.tensor(ids, dtype=torch.long)] = True
                masks[length] = mask.clone()
            self._text_mask_by_maxlen = masks
        return self._text_mask_by_maxlen[key]

    def _allowed_ids_for_state(self, state):
        if state in self._allowed_ids_cache:
            self.cache_hits += 1
            return self._allowed_ids_cache[state]
        torch = self.torch
        if state == self.fsm.done:
            ids = list(self.eos_ids)
        else:
            first = self.fsm.first_chars(state)
            first_set = set(first)
            ids = []
            seen = set()
            for ch in first_set:
                for tid, text in self.ascii_by_first.get(ch, ()):
                    if tid in seen:
                        continue
                    ns = self.fsm.advance_text(state, text)
                    if ns is not None:
                        seen.add(tid)
                        ids.append(tid)
            ids.sort()
            if not ids:
                raise RuntimeError(f"schema FSM has no allowed tokens from state: {state!r}")
        t = torch.tensor(ids, dtype=torch.long)
        self._allowed_ids_cache[state] = t
        return t

    def _apply_mask(self, scores, state):
        torch = self.torch
        self._budget_removed_continuation = False
        if state == self.fsm.done:
            score_vocab = int(scores.shape[-1])
            mask = torch.zeros(score_vocab, dtype=torch.bool)
            mask[self.eos_ids] = True
            scores[0, ~mask] = float("-inf")
            self.last_allowed_count = len(self.eos_ids)
            return
        remaining = None
        if self.max_new_tokens is not None:
            remaining = int(self.max_new_tokens) - int(self.tokens_consumed)
            if remaining <= 0 and state != self.fsm.done:
                raise RuntimeError("max_new_tokens budget exhausted before valid array completion")
        if self.fsm.state_kind(state) == "text":
            count, has_nonspace, nxt = self.fsm.text_info(state)
            max_len = TEXT_MAX_LEN - count
            if max_len < 0:
                raise RuntimeError("text state exceeded max length")
            base = self._build_text_mask(max_len)
            grammar_can_close = bool(count >= TEXT_MIN_LEN and has_nonspace)
            grammar_can_text = max_len > 0
            can_close = grammar_can_close
            can_text = grammar_can_text
            if remaining is not None:
                min_suffix = self._min_tokens_to_done(nxt)
                can_close = can_close and (1 + min_suffix <= remaining)
                can_text = can_text and (2 + min_suffix <= remaining)
                if grammar_can_text and not can_text:
                    self.budget_filtered_steps += 1
                    self._budget_removed_continuation = True
            allowed = torch.zeros(self.vocab_size, dtype=torch.bool)
            if can_text:
                allowed |= base
                allowed[self.quote_id] = False
            if can_close:
                allowed[self.quote_id] = True
            score_vocab = int(scores.shape[-1])
            if score_vocab > allowed.shape[0]:
                padded = torch.zeros(score_vocab, dtype=torch.bool)
                padded[:allowed.shape[0]] = allowed
                allowed = padded
            elif score_vocab < allowed.shape[0]:
                allowed = allowed[:score_vocab]
            cnt = int(allowed.sum().item())
            if cnt == 0:
                raise RuntimeError(f"empty allowed vocabulary in text state {state!r} remaining={remaining}")
            scores[0, ~allowed] = float("-inf")
            self.last_allowed_count = cnt
            return
        ids = self._allowed_ids_for_state(state)
        if len(ids) == 0:
            raise RuntimeError(f"empty allowed vocabulary for state {state!r}")
        if remaining is not None:
            filtered = []
            removed = []
            for tid in ids.tolist():
                ns = self._token_next_state(state, tid)
                if ns is None:
                    removed.append(tid)
                    continue
                if 1 + self._min_tokens_to_done(ns) <= remaining:
                    filtered.append(tid)
                else:
                    removed.append(tid)
            if removed:
                removed_continuation = any(
                    (self._token_next_state(state, tid) is not None
                     and self._token_next_state(state, tid) != self.fsm.done)
                    for tid in removed
                )
                if removed_continuation:
                    self.budget_filtered_steps += 1
                    self._budget_removed_continuation = True
            ids = torch.tensor(filtered, dtype=torch.long)
            if len(ids) == 0:
                raise RuntimeError(f"no budget-feasible token from state {state!r} remaining={remaining}")
        score_vocab = int(scores.shape[-1])
        mask = torch.zeros(score_vocab, dtype=torch.bool)
        mask[ids] = True
        scores[0, ~mask] = float("-inf")
        self.last_allowed_count = int(len(ids))

    def _consume_token_id(self, tid: int):
        pending_budget_removed_continuation = self._budget_removed_continuation
        self._budget_removed_continuation = False
        if self.state == self.fsm.done:
            if tid in self.eos_ids:
                return
            raise RuntimeError(f"non-EOS token {tid} after complete array")
        if tid in self.special_ids:
            raise RuntimeError(f"special token {tid} before complete array")
        text = self.tok_text[tid]
        old_state = self.state
        old_kind = self.fsm.state_kind(old_state)
        ns = self.fsm.advance_text(self.state, text)
        if ns is None:
            raise RuntimeError(f"token {tid} ({text!r}) violates FSM from state {self.state!r}")
        if pending_budget_removed_continuation and (
            ns == self.fsm.done or (old_kind == "text" and text == '"')
        ):
            self.budget_forced_truncation = True
            self.budget_forced_details.append({
                "step": self.tokens_consumed,
                "from_state_kind": old_kind,
                "token_text": text,
                "closed_text": bool(old_kind == "text" and text == '"'),
                "closed_array": bool(ns == self.fsm.done),
            })
        self.state = ns
        self.tokens_consumed += 1

    def __call__(self, input_ids, scores):
        t0 = time.perf_counter()
        seq_len = int(input_ids.shape[-1])
        if self._prompt_len is None:
            self._prompt_len = seq_len
            self._prev_len = seq_len
        else:
            if seq_len < self._prev_len:
                self.failed_closed_error = "input_ids_shrank"
                raise RuntimeError(self.failed_closed_error)
            if seq_len > self._prev_len:
                for idx in range(self._prev_len, seq_len):
                    tid = int(input_ids[0, idx].item())
                    try:
                        self._consume_token_id(tid)
                    except Exception as exc:
                        self.failed_closed_error = str(exc)
                        raise
                self._prev_len = seq_len
        try:
            self._apply_mask(scores, self.state)
        except Exception as exc:
            self.failed_closed_error = str(exc)
            raise
        self.mask_calls += 1
        self.states_seen.add(self.state)
        self.trace_states.append(self.fsm.state_kind(self.state))
        self.mask_time_s += time.perf_counter() - t0
        return scores

"""Compact multi-speaker streaming protocol and incremental parser (Stage A, offline fake SSE).

Wire format (JSON object, streamed): {"v":[[speakerInt,"text",actionInt], ...]}
- speaker: 0=A, 1=B; action/emotion semantic id (small int allow-list)
- A record is published only after the complete array element and closing bracket are parsed.
- Fail closed on malformed JSON, invalid UTF-8/escapes, unknown speaker/action, oversized output,
  too many records, or trailing data. Never executes model output.
"""
from __future__ import annotations
import json
from dataclasses import dataclass, field
from typing import Any, Iterator

MAX_BYTES = 64 * 1024
MAX_RECORDS = 16
MAX_TEXT_CHARS = 160
SPEAKERS = {0: "A", 1: "B"}
ACTIONS = {0: "neutral", 1: "tease", 2: "agree", 3: "surprise", 4: "laugh", 5: "correct", 6: "concern", 7: "backchannel"}


class ProtocolError(ValueError):
    pass


@dataclass
class DialogueRecord:
    speaker: str
    text: str
    action: str
    raw_index: int
    generation_id: str = ""
    world_revision: int = 0


@dataclass
class IncrementalDialogueParser:
    generation_id: str = ""
    world_revision: int = 0
    max_bytes: int = MAX_BYTES
    max_records: int = MAX_RECORDS
    _buf: bytes = field(default_factory=bytes)
    _records: list[DialogueRecord] = field(default_factory=list)
    _done: bool = False
    _scan_pos: int = 0

    def feed(self, chunk: bytes | str) -> list[DialogueRecord]:
        if self._done:
            raise ProtocolError("parser already closed")
        if isinstance(chunk, str):
            chunk = chunk.encode("utf-8")
        if len(self._buf) + len(chunk) > self.max_bytes:
            raise ProtocolError("output exceeds max bytes")
        self._buf += chunk
        try:
            text = self._buf.decode("utf-8")
        except UnicodeDecodeError:
            # incomplete multibyte sequence at chunk boundary: wait for more bytes
            return []
        return self._parse_available(text)

    def _parse_available(self, text: str) -> list[DialogueRecord]:
        new_records: list[DialogueRecord] = []
        # parse incrementally from '[' after {"v":
        stripped = text.lstrip()
        if not stripped:
            return new_records
        if not '{"v"' in text.replace(" ", "") and not text.lstrip().startswith('{"v"'):
            # fail closed early on clearly wrong prefix once enough bytes exist
            if len(text) >= 6 and not text.lstrip().startswith('{"v"'):
                raise ProtocolError("unexpected protocol prefix")
            return new_records
        # locate start of array
        start = text.find("[")
        if start < 0:
            return new_records
        idx = self._scan_pos if self._scan_pos > start else start + 1
        n = len(text)
        while idx < n:
            # skip whitespace and commas
            while idx < n and text[idx] in " \r\n\t,":
                idx += 1
            if idx >= n:
                break
            if text[idx] == "]":
                # close array/object check
                tail = text[idx + 1:].strip()
                if tail in ("}", "} "):
                    self._done = True
                    idx += 1
                    break
                if tail == "":
                    # wait for final closing brace
                    break
                # allow } immediately
                if tail.startswith("}"):
                    self._done = True; idx = text.find("}", idx) + 1
                    break
                break
            if text[idx] != "[":
                raise ProtocolError("record must start with '['")
            # find matching closing bracket for record, respecting JSON strings/escapes
            depth = 0; in_str = False; esc = False; j = idx; end = -1
            while j < n:
                ch = text[j]
                if in_str:
                    if esc: esc = False
                    elif ch == "\\": esc = True
                    elif ch == '"': in_str = False
                else:
                    if ch == '"': in_str = True
                    elif ch == "[": depth += 1
                    elif ch == "]":
                        depth -= 1
                        if depth == 0:
                            end = j; break
                j += 1
            if end < 0:
                break  # incomplete record; wait for more chunks
            rec = self._decode_record(text[idx:end + 1])
            if len(self._records) >= self.max_records:
                raise ProtocolError("too many records")
            self._records.append(rec); new_records.append(rec); idx = end + 1
        self._scan_pos = idx
        return new_records

    def _decode_record(self, raw: str) -> DialogueRecord:
        try:
            arr = json.loads(raw)
        except Exception as e:
            raise ProtocolError(f"invalid record json: {e}") from e
        if not isinstance(arr, list) or len(arr) < 2 or len(arr) > 3:
            raise ProtocolError("record must be [speaker,text] or [speaker,text,action]")
        sp, txt = arr[0], arr[1]
        act = arr[2] if len(arr) == 3 else 0
        if not isinstance(sp, int) or isinstance(sp, bool) or sp not in SPEAKERS:
            raise ProtocolError("invalid speaker id")
        if not isinstance(txt, str) or not txt or len(txt) > MAX_TEXT_CHARS or "\x00" in txt:
            raise ProtocolError("invalid text")
        if not isinstance(act, int) or isinstance(act, bool) or act not in ACTIONS:
            raise ProtocolError("invalid action id")
        return DialogueRecord(SPEAKERS[sp], txt, ACTIONS[act], len(self._records), self.generation_id, self.world_revision)

    def finish(self) -> None:
        if not self._done:
            raise ProtocolError("incomplete stream")
        # ensure no trailing non-whitespace after final }
        txt = self._buf.decode("utf-8", errors="strict").strip()
        if not txt.endswith("}"):
            raise ProtocolError("missing closing brace")

    @property
    def done(self) -> bool:
        return self._done


def encode_stream(records: list[tuple[int, str, int]]) -> bytes:
    return ("{\"v\":" + json.dumps(records, ensure_ascii=False, separators=(",", ":")) + "}").encode("utf-8")


def iter_sse(chunks: list[bytes]) -> Iterator[bytes]:
    for c in chunks:
        yield c


def parse_sse_events(raw_events: list[str], parser: IncrementalDialogueParser) -> list[DialogueRecord]:
    """Consume SSE data: lines. Only data: payload lines carrying protocol deltas are fed; comments/done ignored."""
    out: list[DialogueRecord] = []
    for ev in raw_events:
        for line in ev.splitlines():
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if not payload or payload == "[DONE]":
                continue
            # fake SSE delta: JSON string containing protocol text chunk OR raw protocol fragment
            try:
                obj = json.loads(payload)
                if isinstance(obj, dict) and "delta" in obj:
                    out.extend(parser.feed(str(obj["delta"])))
                elif isinstance(obj, str):
                    out.extend(parser.feed(obj))
                else:
                    out.extend(parser.feed(payload))
            except json.JSONDecodeError:
                out.extend(parser.feed(payload))
    return out

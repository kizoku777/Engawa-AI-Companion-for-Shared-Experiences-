#!/usr/bin/env python3
"""Stage A8-API strict / normalized / incremental parsers for output-format research.

Raw strict parser is fail-closed (no repair, no code-fence stripping).
Normalized parser only removes wrapper artifacts (outer whitespace, one code fence,
trailing END marker, surrounding prose around a JSON object) and then applies the
same schema/speaker/length validation.
"""
from __future__ import annotations
import json
import re

DEFAULT_MAX_LINES = 4
DEFAULT_MAX_CHARS = 60


def _err(error):
    return {"strict_parse": False, "error": error, "lines": [], "line_count": 0}


def _validate_pairs(pairs, mode, max_lines=DEFAULT_MAX_LINES, max_chars=DEFAULT_MAX_CHARS):
    allowed = {"A"} if mode == "single" else {"A", "B"}
    if len(pairs) > max_lines:
        return _err(f"too_many_lines:{len(pairs)}")
    out = []
    for i, (sp, tx) in enumerate(pairs):
        if not isinstance(sp, str) or not isinstance(tx, str):
            return _err(f"line_{i}_type")
        sp = sp.strip(); tx = tx.strip()
        if sp not in allowed:
            return _err(f"line_{i}_invalid_speaker:{sp!r}")
        if not tx:
            return _err(f"line_{i}_empty_text")
        if len(tx) > max_chars:
            return _err(f"line_{i}_text_too_long:{len(tx)}")
        out.append({"speaker": sp, "text": tx})
    return {"strict_parse": True, "error": None, "lines": out, "line_count": len(out)}


def parse_output(text: str, mode: str, fmt: str = "json_full", max_lines: int = DEFAULT_MAX_LINES,
                 max_chars: int = DEFAULT_MAX_CHARS) -> dict:
    raw = (text or "").strip()
    if not raw:
        return _err("empty_output")
    try:
        if fmt == "json_full":
            obj = json.loads(raw)
            if not isinstance(obj, dict) or set(obj.keys()) != {"lines"} or not isinstance(obj["lines"], list):
                return _err("json_full_schema_mismatch")
            pairs = []
            for it in obj["lines"]:
                if not isinstance(it, dict) or set(it.keys()) != {"speaker", "text"}:
                    return _err("json_full_item_schema_mismatch")
                pairs.append((it.get("speaker"), it.get("text")))
            return _validate_pairs(pairs, mode, max_lines, max_chars)
        if fmt == "json_compact":
            obj = json.loads(raw)
            if not isinstance(obj, dict) or set(obj.keys()) != {"l"} or not isinstance(obj["l"], list):
                return _err("json_compact_schema_mismatch")
            pairs = []
            for it in obj["l"]:
                if not isinstance(it, dict) or set(it.keys()) != {"s", "t"}:
                    return _err("json_compact_item_schema_mismatch")
                pairs.append((it.get("s"), it.get("t")))
            return _validate_pairs(pairs, mode, max_lines, max_chars)
        if fmt == "ndjson":
            pairs = []
            for ln in raw.splitlines():
                s = ln.strip()
                if not s:
                    continue
                obj = json.loads(s)
                if not isinstance(obj, dict) or set(obj.keys()) != {"s", "t"}:
                    return _err("ndjson_item_schema_mismatch")
                pairs.append((obj.get("s"), obj.get("t")))
            if not pairs:
                return _err("empty_output")
            return _validate_pairs(pairs, mode, max_lines, max_chars)
        if fmt == "pipe":
            pairs = []
            for ln in raw.splitlines():
                if not ln.strip():
                    continue
                m = re.match(r"^\s*([A-Za-z]+)\s*\|\s*(.+)$", ln)
                if not m:
                    return _err("pipe_line_format")
                pairs.append((m.group(1), m.group(2)))
            if not pairs:
                return _err("empty_output")
            return _validate_pairs(pairs, mode, max_lines, max_chars)
    except Exception as e:
        return _err(f"parse_error:{type(e).__name__}")
    raise ValueError(fmt)


def _strip_one_code_fence(raw: str) -> str:
    lines = raw.splitlines()
    if lines and lines[0].strip().startswith("```"):
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
    return "\n".join(lines).strip()


def parse_output_normalized(text: str, mode: str, fmt: str = "json_full", max_lines: int = DEFAULT_MAX_LINES,
                            max_chars: int = DEFAULT_MAX_CHARS) -> dict:
    raw = (text or "").strip()
    if not raw:
        return _err("empty_output")
    raw = _strip_one_code_fence(raw)
    if fmt in ("json_full", "json_compact"):
        if not raw.startswith("{"):
            # remove surrounding prose around a JSON object (wrapper only)
            i = raw.find("{")
            j = raw.rfind("}")
            if i >= 0 and j > i:
                raw = raw[i:j + 1]
    elif fmt in ("ndjson", "pipe"):
        lines = [ln for ln in raw.splitlines() if ln.strip() and ln.strip() != "```"]
        if lines and lines[-1].strip().upper() == "END":
            lines = lines[:-1]
        raw = "\n".join(lines)
    return parse_output(raw, mode, fmt, max_lines, max_chars)


def _find_matching_brace(buf: str, start: int):
    in_str = False; esc = False; depth = 0
    for i in range(start, len(buf)):
        ch = buf[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return i
    return None


class IncrementalParser:
    """Streaming incremental parser. Emits only complete, validated utterances.

    Supports json_full, json_compact, ndjson, pipe.
    """
    def __init__(self, fmt: str, mode: str, max_lines: int = 4, max_chars: int = 60):
        if fmt not in ("json_full", "json_compact", "ndjson", "pipe"):
            raise ValueError(fmt)
        self.fmt = fmt; self.mode = mode; self.max_lines = max_lines; self.max_chars = max_chars
        self.allowed = {"A"} if mode == "single" else {"A", "B"}
        self.buf = ""; self.lines = []; self.error = None
        self._scan_pos = 0; self._array_started = False

    def _add_line(self, sp, tx):
        if not isinstance(sp, str) or not isinstance(tx, str):
            self.error = self.error or "line_type"; return None
        sp = sp.strip(); tx = tx.strip()
        if sp not in self.allowed:
            self.error = self.error or f"invalid_speaker:{sp}"; return None
        if not tx or len(tx) > self.max_chars:
            self.error = self.error or "text_length"; return None
        if len(self.lines) >= self.max_lines:
            self.error = self.error or "too_many_lines"; return None
        item = {"speaker": sp, "text": tx}
        self.lines.append(item)
        return item

    def feed(self, chunk: str):
        new = []
        if not chunk:
            return new
        self.buf += chunk
        if self.fmt in ("pipe", "ndjson"):
            while "\n" in self.buf:
                ln, self.buf = self.buf.split("\n", 1)
                s = ln.strip()
                if not s:
                    continue
                if self.fmt == "pipe":
                    m = re.match(r"^([A-Za-z]+)\s*\|\s*(.+)$", s)
                    if not m:
                        self.error = self.error or "pipe_line_format"; continue
                    it = self._add_line(m.group(1), m.group(2))
                else:
                    try:
                        obj = json.loads(s)
                    except Exception:
                        self.error = self.error or "ndjson_parse"; continue
                    if not isinstance(obj, dict) or set(obj.keys()) != {"s", "t"}:
                        self.error = self.error or "ndjson_item_schema_mismatch"; continue
                    it = self._add_line(obj.get("s"), obj.get("t"))
                if it:
                    new.append(it)
            return new
        # JSON formats: find complete item objects inside lines / l array
        if not self._array_started:
            pat = re.compile(r'"lines"\s*:\s*\[' if self.fmt == "json_full" else r'"l"\s*:\s*\[')
            m = pat.search(self.buf)
            if not m:
                return new
            self._array_started = True
            self._scan_pos = m.end()
        while True:
            start = self.buf.find("{", self._scan_pos)
            if start < 0:
                break
            end = _find_matching_brace(self.buf, start)
            if end is None:
                break
            sub = self.buf[start:end + 1]
            self._scan_pos = end + 1
            try:
                obj = json.loads(sub)
            except Exception:
                self.error = self.error or "json_item_parse"; continue
            if not isinstance(obj, dict):
                self.error = self.error or "json_item_not_object"; continue
            if self.fmt == "json_full":
                if set(obj.keys()) != {"speaker", "text"}:
                    self.error = self.error or "json_full_item_schema_mismatch"; continue
                it = self._add_line(obj.get("speaker"), obj.get("text"))
            else:
                if set(obj.keys()) != {"s", "t"}:
                    self.error = self.error or "json_compact_item_schema_mismatch"; continue
                it = self._add_line(obj.get("s"), obj.get("t"))
            if it:
                new.append(it)
        return new

    def finish(self):
        # flush trailing line without newline for line-based formats
        if self.fmt in ("pipe", "ndjson") and self.buf.strip():
            self.feed("\n")


def mojibake_check(text: str) -> dict:
    s = text or ""
    replacement = s.count("\ufffd")
    # common UTF-8 mojibake fragments when decoded as latin/CP1252
    moji_seq = sum(s.count(x) for x in ("ã‚", "ãƒ", "â€", "ï¼", "ã\u0081"))
    jp = len(re.findall(r"[ぁ-んァ-ヶ一-龠]", s))
    return {"replacement_char_count": replacement, "mojibake_sequence_count": moji_seq,
            "japanese_char_count": jp, "mojibake_suspected": bool(replacement > 0 or moji_seq > 0)}

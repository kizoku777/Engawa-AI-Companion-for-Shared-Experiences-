#!/usr/bin/env python3
"""Stage A7.2 direct DeepSeek API adapter CANDIDATE (dry-run by default; NEVER calls paid API without explicit approval).

Features prepared for future approved pilots:
- OpenAI-compatible streaming SSE parser with TTFT / first-complete-utterance / full time tracking
- usage/cache accounting + official price formula (fetched 2026-12-23) + JPY/USD assumption
- budget guard: attempt reservation before transport, call cap, USD/JPY cap,
  pre-call kill-switch file (checked before each request; does not interrupt an in-flight request)
- timeout/retry/error safe-fail, attempt-level outcome ledger entries (including no-usage/error/timeout)
- no key logging, no network in dry-run
- incremental format parsers (pipe/quote/stream_end/ndjson) with EOF finish()/flush(),
  fail-closed error/done latches, and final parity with prompts_a72 strict parsing

Real paid execution requires BOTH explicit owner approval and passing dry_run=False with env key.
This repository/run does not contain an API key and performs 0 paid calls.
"""
from __future__ import annotations
import datetime
import json
import os
import re
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Callable, Iterable

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PRICING_PATH = ROOT / "data" / "official_pricing_20261223.json"
DEFAULT_MODEL = "deepseek-flash"
BASE_URL = "https://api.deepseek.com"
JPY_PER_USD_PLANNING = 150.0


def load_pricing(path=None):
    p = Path(path) if path else PRICING_PATH
    return json.loads(p.read_text(encoding="utf-8"))


def is_peak_utc(dt_utc: datetime.datetime | None = None) -> bool:
    """DeepSeek official page: peak 01:00-04:00 and 06:00-10:00 UTC Mon-Fri excluding CN holidays.
    Holiday calendar not embedded; caller can override with force_peak/force_offpeak."""
    dt = dt_utc or datetime.datetime.now(datetime.timezone.utc)
    if dt.weekday() >= 5:
        return False
    h = dt.hour + dt.minute / 60.0
    return (1.0 <= h < 4.0) or (6.0 <= h < 10.0)


def compute_cost_usd(usage: dict, pricing: dict, peak: bool = False) -> float:
    p = pricing["peak"] if peak else pricing["off_peak"]
    hit = float(usage.get("cache_hit_input_tokens") or 0)
    # Preserve an explicit zero cache_miss_input_tokens (100% cache hit) instead of
    # falling back to the full input_tokens count.
    if "cache_miss_input_tokens" in usage and usage.get("cache_miss_input_tokens") is not None:
        miss = float(usage["cache_miss_input_tokens"])
    else:
        miss = max(0.0, float(usage.get("input_tokens") or 0) - hit)
    out = float(usage.get("output_tokens") or 0) + float(usage.get("reasoning_tokens") or 0)
    return (hit * p["cache_hit_input"] + miss * p["cache_miss_input"] + out * p["output"]) / 1e6


class BudgetExceeded(RuntimeError):
    pass


class PaidApiDisabled(RuntimeError):
    pass


@dataclass
class BudgetGuard:
    max_calls: int = 50
    max_usd: float = 0.07   # e.g., 10 JPY at 150 JPY/USD planning assumption
    jpy_per_usd: float = JPY_PER_USD_PLANNING
    kill_switch_path: str | None = None
    pricing: dict = field(default_factory=load_pricing)
    calls: int = 0
    usd_spent_estimate: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_hit_input_tokens: int = 0
    cache_miss_input_tokens: int = 0
    jpy_allocated: float | None = None
    ledger_path: str | None = None
    _attempt_peaks: dict = field(default_factory=dict, repr=False)

    def __post_init__(self):
        if self.jpy_allocated is not None:
            self.max_usd = min(self.max_usd, self.jpy_allocated / self.jpy_per_usd)

    def _append_ledger(self, rec):
        if self.ledger_path:
            Path(self.ledger_path).parent.mkdir(parents=True, exist_ok=True)
            with open(self.ledger_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    @staticmethod
    def _usage_counts(usage):
        usage = usage or {}
        inp = int(usage.get("input_tokens") or 0)
        reasoning = int(usage.get("reasoning_tokens") or 0)
        out = int(usage.get("output_tokens") or 0) + reasoning
        hit = int(usage.get("cache_hit_input_tokens") or 0)
        miss_raw = usage.get("cache_miss_input_tokens")
        miss = int(miss_raw) if miss_raw is not None else 0
        return inp, out, hit, miss, reasoning

    def check_before_call(self):
        # Pre-call gate only: a kill-switch file is checked before each request and
        # does not interrupt a request already in flight.
        if self.kill_switch_path and Path(self.kill_switch_path).exists():
            raise BudgetExceeded("kill_switch_file_present")
        if self.calls >= self.max_calls:
            raise BudgetExceeded(f"max_calls_reached:{self.calls}/{self.max_calls}")
        if self.usd_spent_estimate >= self.max_usd:
            raise BudgetExceeded(f"max_usd_reached:{self.usd_spent_estimate:.6f}/{self.max_usd:.6f}")

    def begin_attempt(self, meta: dict | None = None):
        """Reserve one request attempt BEFORE transport; appends an attempt_start ledger entry."""
        self.check_before_call()
        peak = is_peak_utc()
        self.calls += 1
        attempt = self.calls
        self._attempt_peaks[attempt] = peak
        rec = {
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "event": "attempt_start", "attempt": attempt, "outcome": "in_flight",
            "peak": peak, "cost_usd_estimate": 0.0, "calls": self.calls,
            "usd_spent_estimate": round(self.usd_spent_estimate, 8),
            "jpy_estimate_at_assumption": round(self.usd_spent_estimate * self.jpy_per_usd, 4),
            "input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0,
            "cache_hit_input_tokens": 0, "cache_miss_input_tokens": 0,
        }
        if meta:
            rec["meta"] = dict(meta)
        self._append_ledger(rec)
        return attempt

    def end_attempt(self, attempt_id: int, usage: dict | None = None, outcome: str = "unknown",
                    peak: bool | None = None, meta: dict | None = None):
        """Record attempt outcome/usage. Calls were already counted by begin_attempt."""
        if peak is None:
            peak = self._attempt_peaks.pop(attempt_id, is_peak_utc())
        else:
            self._attempt_peaks.pop(attempt_id, None)
            peak = bool(peak)
        usage = dict(usage or {})
        cost = compute_cost_usd(usage, self.pricing, peak) if usage else 0.0
        inp, out, hit, miss, reasoning = self._usage_counts(usage)
        self.usd_spent_estimate += cost
        self.input_tokens += inp
        self.output_tokens += out
        self.cache_hit_input_tokens += hit
        self.cache_miss_input_tokens += miss
        rec = {
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "event": "attempt_end", "attempt": attempt_id, "outcome": outcome,
            "peak": peak, "cost_usd_estimate": round(cost, 8), "calls": self.calls,
            "usd_spent_estimate": round(self.usd_spent_estimate, 8),
            "jpy_estimate_at_assumption": round(self.usd_spent_estimate * self.jpy_per_usd, 4),
            "input_tokens": inp, "output_tokens": out, "reasoning_tokens": reasoning,
            "cache_hit_input_tokens": hit, "cache_miss_input_tokens": miss,
            "has_usage": bool(usage),
        }
        if meta:
            rec["meta"] = dict(meta)
        self._append_ledger(rec)
        if self.usd_spent_estimate > self.max_usd + 1e-12 or self.calls > self.max_calls:
            raise BudgetExceeded(f"budget_exceeded_after_call: usd={self.usd_spent_estimate:.6f} cap={self.max_usd:.6f} calls={self.calls}/{self.max_calls}")
        return rec

    def record(self, usage: dict, peak: bool | None = None, outcome: str = "usage_recorded", meta: dict | None = None):
        """Direct usage booking for compatibility (increments calls and writes one ledger entry)."""
        peak = is_peak_utc() if peak is None else bool(peak)
        usage = dict(usage or {})
        cost = compute_cost_usd(usage, self.pricing, peak)
        inp, out, hit, miss, reasoning = self._usage_counts(usage)
        self.calls += 1
        self.usd_spent_estimate += cost
        self.input_tokens += inp
        self.output_tokens += out
        self.cache_hit_input_tokens += hit
        self.cache_miss_input_tokens += miss
        rec = {
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "event": "usage_record", "attempt": self.calls, "outcome": outcome,
            "peak": peak, "cost_usd_estimate": round(cost, 8), "calls": self.calls,
            "usd_spent_estimate": round(self.usd_spent_estimate, 8),
            "jpy_estimate_at_assumption": round(self.usd_spent_estimate * self.jpy_per_usd, 4),
            "input_tokens": inp, "output_tokens": out, "reasoning_tokens": reasoning,
            "cache_hit_input_tokens": hit, "cache_miss_input_tokens": miss, "has_usage": True,
        }
        if meta:
            rec["meta"] = dict(meta)
        self._append_ledger(rec)
        if self.usd_spent_estimate > self.max_usd + 1e-12 or self.calls > self.max_calls:
            raise BudgetExceeded(f"budget_exceeded_after_call: usd={self.usd_spent_estimate:.6f} cap={self.max_usd:.6f} calls={self.calls}/{self.max_calls}")
        return rec

    def snapshot(self):
        return {"calls": self.calls, "max_calls": self.max_calls, "usd_spent_estimate": round(self.usd_spent_estimate, 8),
                "max_usd": self.max_usd, "jpy_allocated": self.jpy_allocated, "jpy_per_usd": self.jpy_per_usd,
                "jpy_estimate": round(self.usd_spent_estimate * self.jpy_per_usd, 3), "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens, "cache_hit_input_tokens": self.cache_hit_input_tokens,
                "cache_miss_input_tokens": self.cache_miss_input_tokens}


@dataclass
class StreamResult:
    text: str = ""
    utterance_lines: list = field(default_factory=list)
    ttft_ms: float | None = None
    first_complete_utterance_ms: float | None = None
    full_ms: float | None = None
    usage: dict = field(default_factory=dict)
    finish_reason: str | None = None
    error: str | None = None
    status: str = "not_started"


def _strict_validate_line_format(text, fmt, mode, max_lines=4, max_chars=60):
    """Strict reference validation for line formats; mirrors prompts_a72.parse_output."""
    raw = (text or "").strip()
    if not raw:
        return {"strict_parse": False, "error": "empty_output", "lines": [], "line_count": 0}
    allowed = {"A"} if mode == "single" else {"A", "B"}

    def fail(err):
        return {"strict_parse": False, "error": err, "lines": [], "line_count": 0}

    def valid(pairs):
        if len(pairs) > max_lines:
            return fail(f"too_many_lines:{len(pairs)}")
        out = []
        for i, (sp, tx) in enumerate(pairs):
            if not isinstance(sp, str) or not isinstance(tx, str):
                return fail(f"line_{i}_type")
            sp = sp.strip(); tx = tx.strip()
            if sp not in allowed:
                return fail(f"line_{i}_invalid_speaker:{sp!r}")
            if not tx:
                return fail(f"line_{i}_empty_text")
            if len(tx) > max_chars:
                return fail(f"line_{i}_text_too_long:{len(tx)}")
            out.append({"speaker": sp, "text": tx})
        return {"strict_parse": True, "error": None, "lines": out, "line_count": len(out)}

    try:
        if fmt == "ndjson":
            pairs = []
            for ln in raw.splitlines():
                s = ln.strip()
                if not s:
                    continue
                obj = json.loads(s)
                if not isinstance(obj, dict) or set(obj.keys()) != {"s", "t"}:
                    return fail("ndjson_item_schema_mismatch")
                pairs.append((obj.get("s"), obj.get("t")))
            if not pairs:
                return fail("empty_output")
            return valid(pairs)
        if fmt == "pipe":
            pairs = []
            for ln in raw.splitlines():
                if not ln.strip():
                    continue
                m = re.match(r"^\s*([A-Za-z]+)\s*\|\s*(.+)$", ln)
                if not m:
                    return fail("pipe_line_format")
                pairs.append((m.group(1), m.group(2)))
            if not pairs:
                return fail("empty_output")
            return valid(pairs)
        if fmt == "quote":
            pairs = []
            for ln in raw.splitlines():
                if not ln.strip():
                    continue
                m = re.match(r"^\s*([A-Za-z]+)\s*「(.+)」\s*$", ln)
                if not m:
                    return fail("quote_line_format")
                pairs.append((m.group(1), m.group(2)))
            if not pairs:
                return fail("empty_output")
            return valid(pairs)
        if fmt == "stream_end":
            lines = [ln for ln in raw.splitlines() if ln.strip()]
            if not lines:
                return fail("empty_output")
            if lines[-1].strip() != "END":
                return fail("missing_END_marker")
            pairs = []
            for ln in lines[:-1]:
                m = re.match(r"^\s*([A-Za-z]+)\s*\|\s*(.+)$", ln)
                if not m:
                    return fail("stream_line_format")
                pairs.append((m.group(1), m.group(2)))
            return valid(pairs)
    except Exception as e:
        return fail(f"parse_error:{type(e).__name__}")
    return fail("unsupported_format")


class IncrementalLineParser:
    """Streaming-friendly incremental parser for pipe/quote/stream_end/ndjson formats.
    Emits only complete utterances; never emits partial/uncertain text.
    Call finish() (or flush()) at EOF to resolve the trailing buffered line, enforce
    stream_end END, and guarantee final lines/error parity with strict parsing.
    error/done are fail-closed latches: no lines are emitted after either."""
    def __init__(self, fmt="pipe", mode="duo", max_lines=4, max_chars=60):
        self.fmt = fmt; self.mode = mode; self.buf = ""; self.lines = []; self.error = None; self.done = False
        self.max_lines = max_lines; self.max_chars = max_chars
        self.allowed = {"A"} if mode == "single" else {"A", "B"}
        self.finished = False
        self._raw_parts = []
        self._total_pairs = 0

    def _fail(self, msg):
        if self.error is None:
            self.error = msg
        self.lines = []

    def _parse_line(self, line):
        if not line.strip():
            return ("SKIP", None, None)
        if self.fmt == "stream_end":
            if line.strip() == "END":
                return ("END", None, None)
            m = re.match(r"^\s*([A-Za-z]+)\s*\|\s*(.+)$", line)
            if not m:
                return ("ERR", "stream_line_format", None)
            return ("PAIR", m.group(1), m.group(2))
        if self.fmt == "pipe":
            m = re.match(r"^\s*([A-Za-z]+)\s*\|\s*(.+)$", line)
            if not m:
                return ("ERR", "pipe_line_format", None)
            return ("PAIR", m.group(1), m.group(2))
        if self.fmt == "quote":
            m = re.match(r"^\s*([A-Za-z]+)\s*「(.+)」\s*$", line)
            if not m:
                return ("ERR", "quote_line_format", None)
            return ("PAIR", m.group(1), m.group(2))
        if self.fmt == "ndjson":
            try:
                obj = json.loads(line.strip())
            except Exception as e:
                return ("ERR", f"parse_error:{type(e).__name__}", None)
            if not isinstance(obj, dict) or set(obj.keys()) != {"s", "t"}:
                return ("ERR", "ndjson_item_schema_mismatch", None)
            return ("PAIR", obj.get("s"), obj.get("t"))
        return ("ERR", "unsupported_format", None)

    def _process_line(self, line):
        kind, a, b = self._parse_line(line)
        if kind == "SKIP":
            return []
        if kind == "END":
            self.done = True
            return []
        if kind == "ERR":
            self._fail(a)
            return []
        self._total_pairs += 1
        if self._total_pairs > self.max_lines:
            self._fail(f"too_many_lines:{self._total_pairs}")
            return []
        i = self._total_pairs - 1
        sp, tx = a, b
        if not isinstance(sp, str) or not isinstance(tx, str):
            self._fail(f"line_{i}_type")
            return []
        sp = sp.strip(); tx = tx.strip()
        if sp not in self.allowed:
            self._fail(f"line_{i}_invalid_speaker:{sp!r}")
            return []
        if not tx:
            self._fail(f"line_{i}_empty_text")
            return []
        if len(tx) > self.max_chars:
            self._fail(f"line_{i}_text_too_long:{len(tx)}")
            return []
        item = {"speaker": sp, "text": tx}
        self.lines.append(item)
        return [item]

    def feed(self, chunk: str):
        if self.finished:
            return []
        chunk = chunk or ""
        self._raw_parts.append(chunk)
        if self.done or self.error is not None:
            # Fail-closed latch: never emit after done/error. Any non-whitespace
            # content after stream_end END is rejected independent of chunking.
            if self.done and self.error is None and chunk.strip():
                self._fail("post_end_content")
            return []
        self.buf += chunk
        new = []
        while self.error is None and not self.done:
            nl = self.buf.find("\n")
            if nl < 0:
                break
            raw_line = self.buf[:nl]
            self.buf = self.buf[nl + 1:]
            if raw_line.endswith("\r"):
                raw_line = raw_line[:-1]
            if not raw_line.strip():
                continue
            out = self._process_line(raw_line)
            if out:
                new.extend(out)
        if self.done and self.error is None and self.buf.strip():
            self._fail("post_end_content")
        if self.error is not None:
            return []
        return new

    def finish(self):
        """EOF finalization: resolve trailing buffer, enforce END, match strict parser."""
        if self.finished:
            return []
        self.finished = True
        new = []
        if self.error is None and not self.done:
            tail = self.buf
            if tail.endswith("\r"):
                tail = tail[:-1]
            if tail.strip():
                self.buf = ""
                out = self._process_line(tail)
                if self.error is None:
                    new.extend(out)
        strict = _strict_validate_line_format("".join(self._raw_parts), self.fmt, self.mode,
                                              self.max_lines, self.max_chars)
        if strict["strict_parse"]:
            if self.error is not None or self.lines != strict["lines"]:
                self.error = self.error or "incremental_strict_mismatch"
                self.lines = []
                self.done = False
                return []
            self.lines = strict["lines"]
            self.error = None
            self.done = True
            return new
        self.error = strict["error"]
        self.lines = []
        self.done = False
        return []

    def flush(self):
        return self.finish()


def parse_sse_lines(lines: Iterable[str], start_time: float | None = None, incremental: IncrementalLineParser | None = None):
    """Parse OpenAI-compatible SSE lines into StreamResult-like dict with timestamps."""
    t0 = start_time or time.perf_counter()
    res = {"text": "", "ttft_ms": None, "first_complete_utterance_ms": None, "full_ms": None,
           "usage_raw": {}, "finish_reason": None, "error": None, "utterance_lines": [], "status": "streaming"}
    incremental = incremental
    first_nonempty = False
    for raw in lines:
        line = str(raw).strip()
        if not line:
            continue
        if line.startswith("data:"):
            line = line[5:].strip()
        if line == "[DONE]":
            break
        if line.startswith("{"):
            try:
                ev = json.loads(line)
            except Exception:
                continue
            if ev.get("error"):
                res["error"] = str(ev.get("error"))[:300]; res["status"] = "api_error"; break
            choices = ev.get("choices") or []
            if choices:
                ch = choices[0]
                delta = ch.get("delta") or {}
                content = delta.get("content")
                if isinstance(content, str) and content:
                    now = time.perf_counter()
                    if not first_nonempty:
                        first_nonempty = True; res["ttft_ms"] = round((now - t0) * 1000, 2)
                    res["text"] += content
                    if incremental is not None:
                        new_lines = incremental.feed(content)
                        if new_lines and res["first_complete_utterance_ms"] is None:
                            res["first_complete_utterance_ms"] = round((now - t0) * 1000, 2)
                        res["utterance_lines"].extend(new_lines)
                if ch.get("finish_reason"):
                    res["finish_reason"] = ch["finish_reason"]
            if ev.get("usage"):
                res["usage_raw"] = ev["usage"]
    now = time.perf_counter()
    res["full_ms"] = round((now - t0) * 1000, 2)
    if incremental is not None:
        try:
            tail = incremental.finish()
            if tail and res["first_complete_utterance_ms"] is None:
                res["first_complete_utterance_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        except Exception as e:
            if not incremental.error:
                incremental.error = f"parser_error:{type(e).__name__}"
        res["utterance_lines"] = incremental.lines
        if incremental.error and not res["error"]:
            res["error"] = incremental.error
            res["status"] = "parse_error"
    res["status"] = "ok" if (res["finish_reason"] is not None and not res["error"]) else res["status"]
    res.pop("usage_raw", None)
    return res


def normalize_usage(api_usage: dict):
    """Map DeepSeek/OpenAI usage to cache-hit/miss accounting (explicit zero preserved)."""
    prompt = int(api_usage.get("prompt_tokens") or 0)
    hit_raw = api_usage.get("prompt_cache_hit_tokens")
    if hit_raw is None:
        hit_raw = api_usage.get("cache_hit_tokens")
    hit = int(hit_raw or 0)
    miss_raw = api_usage.get("prompt_cache_miss_tokens")
    miss = int(miss_raw) if miss_raw is not None else max(0, prompt - hit)
    out = int(api_usage.get("completion_tokens") or 0)
    details = api_usage.get("completion_tokens_details") or {}
    reasoning = int(details.get("reasoning_tokens") or api_usage.get("reasoning_tokens") or 0)
    return {"input_tokens": prompt, "cache_hit_input_tokens": hit, "cache_miss_input_tokens": miss,
            "output_tokens": max(0, out - reasoning), "reasoning_tokens": reasoning, "raw": api_usage}


def build_request_payload(prompt: str, mode="duo", fmt="json_full", model=DEFAULT_MODEL, max_tokens=220, temperature=0.7, stream=True):
    sys_msg = ("あなたはEngawaの会話生成専用モデルです。入力の観測情報だけを使い、未来を捏造せず、指定形式のみを返します。")
    return {
        "model": model,
        "messages": [{"role": "system", "content": sys_msg}, {"role": "user", "content": prompt}],
        "stream": stream,
        "stream_options": {"include_usage": True},
        "max_tokens": max_tokens,
        "temperature": temperature,
        "response_format": {"type": "json_object"} if fmt == "json_full" else None,
    }


class DeepSeekDirectAdapter:
    """Candidate adapter. dry_run=True by default; requires dry_run=False AND owner approval to network."""
    def __init__(self, guard: BudgetGuard, api_key: str | None = None, dry_run: bool = True,
                 transport: Callable[[dict, dict, float, float], Iterable[str]] | None = None,
                 ledger_path: str | None = None):
        self.guard = guard; self.dry_run = dry_run; self._api_key = api_key or os.environ.get("DEEPSEEK_API_KEY")
        self.transport = transport  # injected test transport; real network only when None & approved
        self.ledger_path = ledger_path
        if ledger_path is not None:
            self.guard.ledger_path = ledger_path

    def build_and_check(self, prompt: str, mode="duo", fmt="pipe", model=DEFAULT_MODEL, max_tokens=220):
        if self.dry_run:
            raise PaidApiDisabled("dry_run=true: paid direct DeepSeek API is disabled (approval required)")
        self.guard.check_before_call()
        if not self._api_key and self.transport is None:
            raise RuntimeError("missing_DEEPSEEK_API_KEY")
        payload = build_request_payload(prompt, mode, fmt, model, max_tokens)
        # remove None optional fields
        return {k: v for k, v in payload.items() if v is not None}

    def stream_chat(self, prompt: str, mode="duo", fmt="pipe", model=DEFAULT_MODEL, max_tokens=220, timeout_s=30.0):
        payload = self.build_and_check(prompt, mode, fmt, model, max_tokens)
        inc = IncrementalLineParser(fmt=fmt, mode=mode) if fmt in ("pipe", "quote", "stream_end", "ndjson") else None
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"} if self._api_key else {}
        # Reserve/count the attempt BEFORE transport so max_calls covers every
        # no-usage/error/timeout/empty attempt, not only usage-bearing responses.
        attempt_id = self.guard.begin_attempt(meta={"fmt": fmt, "mode": mode, "model": model})
        closed = False

        def close_attempt(usage, outcome, meta=None):
            nonlocal closed
            if closed:
                return
            closed = True
            self.guard.end_attempt(attempt_id, usage=usage, outcome=outcome, meta=meta)

        t0 = time.perf_counter()
        try:
            if self.transport is not None:
                lines = self.transport(payload, headers, timeout_s, t0)
            else:
                import urllib.request
                req = urllib.request.Request(BASE_URL + "/chat/completions", data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
                # Streaming request; read lines with timeout and hard overall deadline
                resp = urllib.request.urlopen(req, timeout=timeout_s)
                def gen():
                    with resp:
                        for raw in resp:
                            if time.perf_counter() - t0 > timeout_s:
                                raise TimeoutError("overall_timeout")
                            yield raw.decode("utf-8", errors="replace")
                lines = gen()
            # We need usage normalization; parse_sse_lines drops raw usage; use internal parse here
            text = ""; ttft = None; first_utt = None; finish = None; usage_raw = {}; error = None; status = "streaming"
            for raw in lines:
                if time.perf_counter() - t0 > timeout_s:
                    error = "overall_timeout"; status = "timeout"; break
                s = str(raw).strip()
                if not s: continue
                if s.startswith("data:"): s = s[5:].strip()
                if s == "[DONE]": break
                if not s.startswith("{"): continue
                try: ev = json.loads(s)
                except Exception: continue
                if ev.get("error"): error = str(ev.get("error"))[:300]; status = "api_error"; break
                choices = ev.get("choices") or []
                if choices:
                    ch = choices[0]; delta = ch.get("delta") or {}; content = delta.get("content")
                    if isinstance(content, str) and content:
                        now = time.perf_counter()
                        if ttft is None: ttft = round((now - t0) * 1000, 2)
                        text += content
                        if inc is not None:
                            new_lines = inc.feed(content)
                            if new_lines and first_utt is None: first_utt = round((now - t0) * 1000, 2)
                    if ch.get("finish_reason"): finish = ch["finish_reason"]
                if ev.get("usage"): usage_raw = ev["usage"]
            if inc is not None:
                try:
                    tail_lines = inc.finish()
                    if tail_lines and first_utt is None:
                        first_utt = round((time.perf_counter() - t0) * 1000, 2)
                except Exception as e:
                    if not inc.error:
                        inc.error = f"parser_error:{type(e).__name__}"
                if inc.error and not error:
                    error = inc.error; status = "parse_error"
            full = round((time.perf_counter() - t0) * 1000, 2)
            usage = normalize_usage(usage_raw) if usage_raw else {}
            if error is None:
                if finish is not None:
                    status = "ok"
                else:
                    status = "incomplete_stream"
            close_attempt(usage, status, meta={"fmt": fmt, "mode": mode, "finish_reason": finish,
                                               "has_usage": bool(usage), "error": error})
            return StreamResult(text=text, utterance_lines=inc.lines if inc else [], ttft_ms=ttft, first_complete_utterance_ms=first_utt,
                                full_ms=full, usage=usage, finish_reason=finish, error=error, status=status)
        except BudgetExceeded:
            if not closed:
                try:
                    close_attempt({}, "budget_exceeded", meta={"error": "budget_exceeded"})
                except BudgetExceeded:
                    pass
            raise
        except TimeoutError:
            close_attempt({}, "timeout", meta={"error": "timeout"})
            return StreamResult(full_ms=round((time.perf_counter() - t0) * 1000, 2), error="timeout", status="timeout")
        except Exception as e:
            err = f"adapter_error:{type(e).__name__}"
            close_attempt({}, "error", meta={"error": err})
            return StreamResult(full_ms=round((time.perf_counter() - t0) * 1000, 2), error=err, status="error")


if __name__ == "__main__":
    print("direct_api_adapter: dry-run candidate; no paid calls. pricing source:", load_pricing()["source_url"])
    g = BudgetGuard(max_calls=10, jpy_allocated=10.0)
    print(g.snapshot())
    try:
        DeepSeekDirectAdapter(g).stream_chat("test")
    except PaidApiDisabled as e:
        print("dry_run_blocked:", e)

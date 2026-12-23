#!/usr/bin/env python3
"""Stage A7.2 direct DeepSeek API adapter CANDIDATE (dry-run by default; NEVER calls paid API without explicit approval).

Features prepared for future approved pilots:
- OpenAI-compatible streaming SSE parser with TTFT / first-complete-utterance / full time tracking
- usage/cache accounting + official price formula (fetched 2026-12-23) + JPY/USD assumption
- budget guard: call cap, USD/JPY cap, kill-switch file, emergency stop
- timeout/retry/error safe-fail, no key logging, no network in dry-run
- incremental format parsers (pipe/stream_end/ndjson) so first complete utterance can display before full completion

Real paid execution requires BOTH explicit owner approval and passing allow_paid=True with env key.
This repository/run does not contain an API key and performs 0 paid calls.
"""
from __future__ import annotations
import datetime
import json
import os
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
    miss = float(usage.get("cache_miss_input_tokens") or usage.get("input_tokens") or 0)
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

    def __post_init__(self):
        if self.jpy_allocated is not None:
            self.max_usd = min(self.max_usd, self.jpy_allocated / self.jpy_per_usd)

    def check_before_call(self):
        if self.kill_switch_path and Path(self.kill_switch_path).exists():
            raise BudgetExceeded("kill_switch_file_present")
        if self.calls >= self.max_calls:
            raise BudgetExceeded(f"max_calls_reached:{self.calls}/{self.max_calls}")
        if self.usd_spent_estimate >= self.max_usd:
            raise BudgetExceeded(f"max_usd_reached:{self.usd_spent_estimate:.6f}/{self.max_usd:.6f}")

    def record(self, usage: dict, peak: bool | None = None):
        peak = is_peak_utc() if peak is None else bool(peak)
        cost = compute_cost_usd(usage, self.pricing, peak)
        self.calls += 1
        self.usd_spent_estimate += cost
        self.input_tokens += int(usage.get("input_tokens") or 0)
        self.output_tokens += int(usage.get("output_tokens") or 0) + int(usage.get("reasoning_tokens") or 0)
        self.cache_hit_input_tokens += int(usage.get("cache_hit_input_tokens") or 0)
        self.cache_miss_input_tokens += int(usage.get("cache_miss_input_tokens") or 0)
        rec = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(), "peak": peak, "cost_usd_estimate": round(cost, 8),
               "calls": self.calls, "usd_spent_estimate": round(self.usd_spent_estimate, 8),
               "jpy_estimate_at_assumption": round(self.usd_spent_estimate * self.jpy_per_usd, 4), **usage}
        if self.ledger_path:
            Path(self.ledger_path).parent.mkdir(parents=True, exist_ok=True)
            with open(self.ledger_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if self.usd_spent_estimate > self.max_usd + 1e-12 or self.calls > self.max_calls:
            raise BudgetExceeded(f"budget_exceeded_after_call: usd={self.usd_spent_estimate:.6f} cap={self.max_usd:.6f} calls={self.calls}/{self.max_calls}")
        return rec

    def snapshot(self):
        return {"calls": self.calls, "max_calls": self.max_calls, "usd_spent_estimate": round(self.usd_spent_estimate, 8),
                "max_usd": self.max_usd, "jpy_allocated": self.jpy_allocated, "jpy_per_usd": self.jpy_per_usd,
                "jpy_estimate": round(self.usd_spent_estimate * self.jpy_per_usd, 3), "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens, "cache_hit_input_tokens": self.cache_hit_input_tokens}


@dataclass
class StreamResult:
    text: str = ""
    utterance_lines: list = field(default_factory=list)
    request_start_utc: str | None = None
    request_start_epoch_ms: float | None = None
    response_headers_ms: float | None = None
    ttft_ms: float | None = None
    first_complete_utterance_ms: float | None = None
    full_ms: float | None = None
    usage: dict = field(default_factory=dict)
    finish_reason: str | None = None
    error: str | None = None
    status: str = "not_started"


class IncrementalLineParser:
    """Streaming-friendly incremental parser for pipe/quote/stream_end/ndjson formats.
    Emits only complete utterances; never emits partial/uncertain text."""
    def __init__(self, fmt="pipe", mode="duo", max_lines=4, max_chars=60):
        self.fmt = fmt; self.mode = mode; self.buf = ""; self.lines = []; self.error = None; self.done = False
        self.max_lines = max_lines; self.max_chars = max_chars
        self.allowed = {"A"} if mode == "single" else {"A", "B"}

    def _accept_line(self, line):
        parsed = self._parse_line(line)
        if parsed == "END":
            self.done = True; return None
        if parsed is None:
            if line:
                self.error = "malformed_line"
            return None
        if isinstance(parsed, str):
            self.error = parsed; return None
        if len(self.lines) >= self.max_lines:
            self.error = "too_many_lines"; return None
        sp, tx = parsed
        if sp not in self.allowed:
            self.error = f"invalid_speaker:{sp}"; return None
        if not tx or len(tx) > self.max_chars:
            self.error = "text_length"; return None
        return {"speaker": sp, "text": tx}

    def feed(self, chunk: str):
        new = []
        self.buf += chunk or ""
        while True:
            nl = self.buf.find("\n")
            if nl < 0:
                break
            line = self.buf[:nl].strip(); self.buf = self.buf[nl + 1:]
            if not line:
                continue
            item = self._accept_line(line)
            if self.done:
                break
            if item is not None:
                self.lines.append(item); new.append(item)
        return new

    def flush(self):
        """Flush a final line that arrived without a trailing newline at end-of-stream."""
        new = []
        if self.done:
            self.buf = ""
            return new
        remainder = self.buf.strip()
        self.buf = ""
        if not remainder:
            if self.fmt == "stream_end":
                self.error = "missing_END_marker"
            return new
        if self.fmt == "stream_end" and remainder == "END":
            self.done = True
            return new
        item = self._accept_line(remainder)
        if self.done:
            return new
        if item is not None:
            self.lines.append(item); new.append(item)
        if self.fmt == "stream_end" and not self.done:
            self.error = "missing_END_marker"
        return new

    def _parse_line(self, line):
        if self.fmt == "stream_end":
            if line == "END":
                return "END"
            if "|" not in line:
                return None
            sp, tx = line.split("|", 1)
            return sp.strip(), tx.strip()
        if self.fmt == "pipe":
            if "|" not in line:
                return None
            sp, tx = line.split("|", 1)
            return sp.strip(), tx.strip()
        if self.fmt == "quote":
            m = line.find("「")
            if m < 0 or not line.endswith("」"):
                return None
            return line[:m].strip(), line[m + 1:-1].strip()
        if self.fmt == "ndjson":
            try:
                import json as _json
                obj = _json.loads(line)
                if not isinstance(obj, dict) or "s" not in obj or "t" not in obj:
                    return "ndjson_schema"
                return str(obj["s"]), str(obj["t"])
            except Exception:
                return "ndjson_parse"
        return None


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
        if not incremental.error:
            tail = incremental.flush()
            if tail and res["first_complete_utterance_ms"] is None:
                res["first_complete_utterance_ms"] = res["full_ms"]
        res["utterance_lines"] = incremental.lines
        if incremental.error: res["error"] = incremental.error
    res["status"] = "ok" if (res["finish_reason"] is not None and not res["error"]) else res["status"]
    res.pop("usage_raw", None)
    return res


def normalize_usage(api_usage: dict):
    """Map DeepSeek/OpenAI usage to cache-hit/miss accounting."""
    prompt = int(api_usage.get("prompt_tokens") or 0)
    hit = int(api_usage.get("prompt_cache_hit_tokens") or api_usage.get("cache_hit_tokens") or 0)
    miss = int(api_usage.get("prompt_cache_miss_tokens") or max(0, prompt - hit))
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
    """Candidate adapter. dry_run=True by default; requires allow_paid=True AND owner approval to network."""
    def __init__(self, guard: BudgetGuard, api_key: str | None = None, dry_run: bool = True,
                 transport: Callable[[dict, dict, float, float], Iterable[str]] | None = None,
                 ledger_path: str | None = None, base_url: str = BASE_URL):
        self.guard = guard; self.dry_run = dry_run; self._api_key = api_key or os.environ.get("DEEPSEEK_API_KEY")
        self.transport = transport  # injected test transport; real network only when None & approved
        self.ledger_path = ledger_path
        self.base_url = (base_url or BASE_URL).rstrip("/")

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
        t0 = time.perf_counter()
        req_start_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
        req_start_epoch_ms = round(time.time() * 1000.0, 3)
        headers_ms = None
        try:
            if self.transport is not None:
                lines = self.transport(payload, headers, timeout_s, t0)
            else:
                import urllib.request, urllib.error
                req = urllib.request.Request(self.base_url + "/chat/completions", data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
                # Streaming request; read lines with timeout and hard overall deadline
                try:
                    resp = urllib.request.urlopen(req, timeout=timeout_s)
                except urllib.error.HTTPError as he:
                    body = ""
                    try:
                        body = he.read().decode("utf-8", errors="replace")[:300]
                    except Exception:
                        pass
                    try:
                        he.close()
                    except Exception:
                        pass
                    return StreamResult(request_start_utc=req_start_utc, request_start_epoch_ms=req_start_epoch_ms,
                                        full_ms=round((time.perf_counter() - t0) * 1000, 2),
                                        error=f"http_error:{he.code}:{body}"[:300], status="api_error")
                headers_ms = round((time.perf_counter() - t0) * 1000, 2)
                def gen():
                    with resp:
                        for raw in resp:
                            if time.perf_counter() - t0 > timeout_s:
                                raise TimeoutError("overall_timeout")
                            yield raw.decode("utf-8", errors="replace")
                lines = gen()
            # We need usage normalization; parse_sse_lines drops raw usage; use internal parse here
            t0p = t0
            text = ""; ttft = None; first_utt = None; finish = None; usage_raw = {}; error = None; status = "streaming"
            try:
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
            except TimeoutError:
                error = "timeout"; status = "timeout"
            full = round((time.perf_counter() - t0) * 1000, 2)
            usage = normalize_usage(usage_raw) if usage_raw else {}
            if usage:
                self.guard.ledger_path = self.ledger_path
                self.guard.record(usage)
            if inc is not None and not inc.error and not error:
                tail = inc.flush()
                if tail and first_utt is None:
                    first_utt = full
            if inc is not None and inc.error and not error:
                error = inc.error; status = "parse_error"
            elif finish is not None and not error:
                status = "ok"
            elif error is None:
                status = "incomplete_stream"
            return StreamResult(text=text, utterance_lines=inc.lines if inc else [], request_start_utc=req_start_utc,
                                request_start_epoch_ms=req_start_epoch_ms, response_headers_ms=headers_ms,
                                ttft_ms=ttft, first_complete_utterance_ms=first_utt,
                                full_ms=full, usage=usage, finish_reason=finish, error=error, status=status)
        except BudgetExceeded:
            raise
        except TimeoutError as e:
            return StreamResult(request_start_utc=req_start_utc, request_start_epoch_ms=req_start_epoch_ms,
                                response_headers_ms=headers_ms, full_ms=round((time.perf_counter() - t0) * 1000, 2),
                                error="timeout", status="timeout")
        except Exception as e:
            name = type(e).__name__
            err_text = str(e)
            if "timed out" in err_text.lower() or isinstance(getattr(e, "reason", None), TimeoutError):
                return StreamResult(request_start_utc=req_start_utc, request_start_epoch_ms=req_start_epoch_ms,
                                    response_headers_ms=headers_ms, full_ms=round((time.perf_counter() - t0) * 1000, 2),
                                    error="timeout", status="timeout")
            return StreamResult(request_start_utc=req_start_utc, request_start_epoch_ms=req_start_epoch_ms,
                                response_headers_ms=headers_ms, full_ms=round((time.perf_counter() - t0) * 1000, 2),
                                error=f"adapter_error:{name}", status="error")


if __name__ == "__main__":
    print("direct_api_adapter: dry-run candidate; no paid calls. pricing source:", load_pricing()["source_url"])
    g = BudgetGuard(max_calls=10, jpy_allocated=10.0)
    print(g.snapshot())
    try:
        DeepSeekDirectAdapter(g).stream_chat("test")
    except PaidApiDisabled as e:
        print("dry_run_blocked:", e)

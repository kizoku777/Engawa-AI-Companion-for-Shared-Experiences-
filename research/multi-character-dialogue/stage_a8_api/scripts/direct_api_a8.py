#!/usr/bin/env python3
"""Stage A8-API direct DeepSeek API client (OpenAI-compatible /chat/completions).

Safety:
- Loads API key from DEEPSEEK_API_KEY env or existing local ~/.cline/data/secrets.json
  (key name deepSeekApiKey / A8_DEEPSEEK_API_KEY_FILE). Never prints or logs the key.
- Every paid request is guarded by budget_guard.BudgetGuard (reserve before call,
  settle actual usage or conservative reserved cost on timeout/error).
- Does not store non-public internal reasoning text (reasoning_content is ignored).
- Only synthetic scenarios are sent; no real user screen/chat/personal data.
- Supports streaming SSE timings T0..T7, incremental parsing, non-thinking mode,
  usage/cache accounting and actual-cost calculation.
"""
from __future__ import annotations
import argparse
import datetime
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Iterable

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
sys.path.insert(0, str(HERE))
import budget_guard as BG  # noqa: E402
import parsers_a8 as P  # noqa: E402

BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"
SYSTEM_PROMPT = (
    "あなたはEngawaの会話生成専用モデルです。入力メッセージに含まれる観測情報（現在の画面、HUD、画面変化、"
    "直近履歴、記憶、人格）だけを使い、未来の出来事を捏造せず、指定された形式のみを返します。"
    "説明・コードフェンス・メタ発言・ツール使用は禁止です。"
)


def load_deepseek_api_key() -> str:
    """Load key from approved existing local setting; never print/log it."""
    env_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if env_key:
        return env_key
    file_override = os.environ.get("A8_DEEPSEEK_API_KEY_FILE", "").strip()
    candidates = []
    if file_override:
        candidates.append(Path(file_override))
    candidates.append(Path.home() / ".cline" / "data" / "secrets.json")
    for p in candidates:
        try:
            if not p.exists():
                continue
            d = json.loads(p.read_text(encoding="utf-8"))
            for k in ("deepSeekApiKey", "DEEPSEEK_API_KEY"):
                v = d.get(k) if isinstance(d, dict) else None
                if isinstance(v, str) and v.strip():
                    return v.strip()
        except Exception:
            continue
    raise RuntimeError(
        "DeepSeek API key not found. Safe options: set DEEPSEEK_API_KEY in the process environment, "
        "or set A8_DEEPSEEK_API_KEY_FILE to a local secrets JSON file, or use the existing local "
        "~/.cline/data/secrets.json deepSeekApiKey entry. Do not paste secrets into chat or commit them."
    )


def sanitize(text: str, key: str | None) -> str:
    s = str(text or "")
    if key:
        s = s.replace(key, "[REDACTED_KEY]")
    import re
    s = re.sub(r"Bearer\s+[A-Za-z0-9._\-]+", "Bearer [REDACTED]", s)
    return s[:1000]


def normalize_usage(api_usage: dict | None) -> dict:
    u = api_usage or {}
    prompt = int(u.get("prompt_tokens") or 0)
    hit = int(u.get("prompt_cache_hit_tokens") or 0)
    miss = int(u.get("prompt_cache_miss_tokens") or 0)
    if hit + miss == 0 and prompt:
        miss = prompt
    if prompt == 0:
        prompt = hit + miss
    completion = int(u.get("completion_tokens") or 0)
    details = u.get("completion_tokens_details") or {}
    # Accept reasoning token breakdown under documented or provider-specific key; never store reasoning text.
    reasoning = int(details.get("reasoning_tokens") or u.get("reasoning_tokens") or 0)
    total = int(u.get("total_tokens") or (prompt + completion))
    return {
        "input_tokens": prompt,
        "cache_hit_input_tokens": hit,
        "cache_miss_input_tokens": miss,
        "completion_tokens": completion,
        "reasoning_tokens": reasoning,
        "visible_output_tokens": max(0, completion - reasoning) if completion >= reasoning else completion,
        "total_tokens": total,
        "raw_usage_redacted": u,
    }


def _sse_from_response(resp):
    with resp:
        for raw in resp:
            yield raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else str(raw)


class DirectDeepSeekClient:
    def __init__(self, guard: BG.BudgetGuard | None = None, *, raw_path: str | Path | None = None,
                 api_key_loader: Callable[[], str] | None = None,
                 transport: Callable[[dict, dict, float], Iterable[str]] | None = None,
                 base_url: str = BASE_URL, model: str = DEFAULT_MODEL):
        self.guard = guard or BG.BudgetGuard()
        self.raw_path = Path(raw_path) if raw_path else (STAGE / "data" / "raw_calls.jsonl")
        self._key_loader = api_key_loader
        self.transport = transport  # mock transport for tests: (payload, headers, timeout) -> iterable SSE lines
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._key = None

    def key(self) -> str:
        if self._key is None:
            self._key = (self._key_loader() if self._key_loader else load_deepseek_api_key())
        return self._key

    def build_payload(self, messages: list[dict], *, stream: bool, max_tokens: int, temperature: float = 0.7,
                      thinking: bool = False) -> dict:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": bool(stream),
            "max_tokens": int(max_tokens),
            "thinking": {"type": "enabled" if thinking else "disabled"},
        }
        if stream:
            payload["stream_options"] = {"include_usage": True}
        if not thinking:
            payload["temperature"] = float(temperature)
        return payload

    def _append_raw(self, rec: dict):
        self.raw_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.raw_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush(); os.fsync(f.fileno())

    def call(self, request_id: str, *, prompt: str | None = None, messages: list[dict] | None = None,
             experiment: str = "", method: str = "", scenario_id: str = "", mode: str = "duo",
             output_format: str = "json_full", stream: bool = True, max_tokens: int = 220,
             temperature: float = 0.7, thinking: bool = False, max_lines: int = 4, max_chars: int = 60,
             timeout_s: float = 25.0, purpose: str = "", extra_meta: dict | None = None,
             parse_output: bool = True, transport: Callable | None = None,
             on_line: Callable[[dict, float], None] | None = None) -> dict:
        """Execute one guarded direct API request and record a raw row.

        Prompt/messages must be authored synthetic scenario text only.
        """
        t0 = time.perf_counter()
        t0_wall = BG.iso_jst()
        now_dt = BG.now_utc()
        peak = BG.is_peak_utc(now_dt)
        if messages is None:
            if prompt is None:
                raise ValueError("prompt_or_messages_required")
            messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
            prompt_text_for_record = prompt
        else:
            prompt = None
            prompt_text_for_record = "\n\n".join(m.get("content", "") for m in messages)
        payload = self.build_payload(messages, stream=stream, max_tokens=max_tokens,
                                     temperature=temperature, thinking=thinking)
        payload_str = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        prompt_chars = sum(len(m.get("content", "")) for m in messages)
        prompt_bytes = len("\n".join(m.get("content", "") for m in messages).encode("utf-8"))
        prompt_sha = hashlib.sha256("\n".join(m.get("content", "") for m in messages).encode("utf-8")).hexdigest()
        t1 = time.perf_counter()

        rec = {
            "schema": "engawa-a8-direct-api-call-v1",
            "request_id": request_id, "experiment": experiment, "purpose": purpose,
            "method": method, "scenario_id": scenario_id, "mode": mode, "output_format": output_format,
            "model_requested": self.model, "thinking_requested": bool(thinking), "stream": bool(stream),
            "max_tokens": int(max_tokens), "temperature": temperature if not thinking else None,
            "prompt_chars": prompt_chars, "prompt_bytes": prompt_bytes, "prompt_sha256": prompt_sha,
            "prompt_text": prompt_text_for_record if len(prompt_text_for_record) <= 8000 else prompt_text_for_record[:8000],
            "messages_sha256": hashlib.sha256(payload_str.encode("utf-8")).hexdigest(),
            "started_at_jst": t0_wall, "started_at_utc": now_dt.isoformat(timespec="seconds"),
            "peak": peak, "extra_meta": extra_meta or {},
            "status": "not_started", "error": None, "http_status": None,
            "timings_ms": {}, "ttft_ms": None, "first_meaningful_utterance_ms": None,
            "first_displayable_ms": None, "full_ms": None, "t3_ms": None, "t4_ms": None, "t5_ms": None,
            "t6_ms": None, "t7_ms": None, "total_from_t0_ms": None,
            "assistant_text": "", "finish_reason": None, "usage_raw": None, "usage": {},
            "raw_parse": None, "normalized_parse": None, "incremental_error": None,
            "line_completion_offsets_ms": [], "line_gap_ms": [], "tokens_per_sec": None,
            "mojibake": None, "empty_output": None, "budget_settlement": None,
        }
        res = None; sent = False; timed_out = False; error = None; status = "error"
        api_key = None
        try:
            res = self.guard.reserve(request_id, prompt_chars, prompt_bytes, max_tokens=max_tokens,
                                     model=self.model, purpose=purpose or experiment)
            api_key = self.key()
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                       "Accept": "text/event-stream" if stream else "application/json"}
            t2 = time.perf_counter()
            sent = True
            inc = P.IncrementalParser(output_format, mode, max_lines=max_lines, max_chars=max_chars) if (stream and parse_output) else None
            ttft = None; t3 = None; t4 = None; t5 = None; t6 = None; t7 = None
            line_offsets = []
            text = ""; usage_raw = None; finish_reason = None
            if stream:
                tr = transport or self.transport
                if tr is not None:
                    lines_iter = tr(payload, headers, timeout_s)
                else:
                    req = urllib.request.Request(self.base_url + "/chat/completions", data=payload_str.encode("utf-8"),
                                                 headers=headers, method="POST")
                    try:
                        resp = urllib.request.urlopen(req, timeout=timeout_s)
                    except urllib.error.HTTPError as he:
                        body = ""
                        try:
                            body = he.read().decode("utf-8", errors="replace")
                        except Exception:
                            pass
                        rec["http_status"] = he.code
                        raise RuntimeError(f"http_error:{he.code}:{sanitize(body, api_key)}")
                    except Exception as e:
                        raise RuntimeError(f"network_error:{type(e).__name__}:{sanitize(str(e), api_key)}")
                    rec["http_status"] = getattr(resp, "status", 200)
                    lines_iter = _sse_from_response(resp)
                for raw in lines_iter:
                    nowp = time.perf_counter()
                    if nowp - t2 > timeout_s:
                        raise TimeoutError("overall_stream_timeout")
                    s = str(raw).strip()
                    if not s:
                        continue
                    if t3 is None:
                        t3 = nowp
                    if s.startswith("data:"):
                        s = s[5:].strip()
                    if s == "[DONE]":
                        break
                    if not s.startswith("{"):
                        continue
                    try:
                        ev = json.loads(s)
                    except Exception:
                        continue
                    if ev.get("error"):
                        raise RuntimeError("api_error:" + sanitize(str(ev.get("error")), api_key))
                    choices = ev.get("choices") or []
                    if choices:
                        ch = choices[0]
                        delta = ch.get("delta") or {}
                        content = delta.get("content")
                        if isinstance(content, str) and content:
                            if t4 is None:
                                t4 = nowp; ttft = (t4 - t2) * 1000.0
                            text += content
                            if inc is not None:
                                new_lines = inc.feed(content)
                                if new_lines:
                                    if t5 is None:
                                        t5 = nowp
                                        t6 = nowp
                                    off = round((nowp - t2) * 1000.0, 3)
                                    for nl in new_lines:
                                        line_offsets.append(off)
                                        if on_line is not None:
                                            try:
                                                on_line(nl, off)
                                            except Exception:
                                                pass
                        if ch.get("finish_reason"):
                            finish_reason = ch["finish_reason"]
                    if ev.get("usage"):
                        usage_raw = ev["usage"]
                # flush parser trailing line (pipe/ndjson without final newline)
                if inc is not None:
                    inc.finish()
                    if inc.lines and t5 is None:
                        t5 = time.perf_counter(); t6 = t5
            else:
                tr = transport or self.transport
                if tr is not None:
                    raw_lines = list(tr(payload, headers, timeout_s))
                    raw_json = "".join(raw_lines)
                else:
                    req = urllib.request.Request(self.base_url + "/chat/completions", data=payload_str.encode("utf-8"),
                                                 headers=headers, method="POST")
                    try:
                        resp = urllib.request.urlopen(req, timeout=timeout_s)
                        raw_json = resp.read().decode("utf-8", errors="replace")
                        rec["http_status"] = getattr(resp, "status", 200)
                    except urllib.error.HTTPError as he:
                        body = ""
                        try:
                            body = he.read().decode("utf-8", errors="replace")
                        except Exception:
                            pass
                        rec["http_status"] = he.code
                        raise RuntimeError(f"http_error:{he.code}:{sanitize(body, api_key)}")
                    except Exception as e:
                        raise RuntimeError(f"network_error:{type(e).__name__}:{sanitize(str(e), api_key)}")
                t3 = time.perf_counter()
                ev = json.loads(raw_json)
                if ev.get("error"):
                    raise RuntimeError("api_error:" + sanitize(str(ev.get("error")), api_key))
                ch = (ev.get("choices") or [{}])[0]
                msg = ch.get("message") or {}
                text = msg.get("content") or ""
                finish_reason = ch.get("finish_reason")
                usage_raw = ev.get("usage")
            t7 = time.perf_counter()
            usage = normalize_usage(usage_raw)
            raw_parse = P.parse_output(text, mode, output_format, max_lines=max_lines, max_chars=max_chars) if parse_output else None
            norm_parse = P.parse_output_normalized(text, mode, output_format, max_lines=max_lines, max_chars=max_chars) if parse_output else None
            # status semantics: ok if complete stream/finish; parse_error if generation completed but strict parse failed
            if stream:
                if finish_reason is None:
                    status = "incomplete_stream"; error = error or "incomplete_stream"
                elif raw_parse is not None and not raw_parse.get("strict_parse"):
                    status = "parse_error"
                else:
                    status = "ok"
            else:
                if finish_reason is None:
                    status = "incomplete_response"; error = error or "incomplete_response"
                elif raw_parse is not None and not raw_parse.get("strict_parse"):
                    status = "parse_error"
                else:
                    status = "ok"
            rec.update({
                "status": status, "error": error, "finish_reason": finish_reason,
                "assistant_text": text, "usage_raw": usage_raw, "usage": usage,
                "raw_parse": raw_parse, "normalized_parse": norm_parse,
                "incremental_error": (inc.error if inc is not None else None),
                "line_completion_offsets_ms": line_offsets,
                "line_gap_ms": [round(line_offsets[i] - line_offsets[i - 1], 3) for i in range(1, len(line_offsets))],
                "empty_output": (len(text.strip()) == 0),
                "mojibake": P.mojibake_check(text),
            })
            rec["timings_ms"] = {
                "T0_observation_input_to_T1_prompt_built": round((t1 - t0) * 1000.0, 3),
                "T1_prompt_built_to_T2_send_start": round((t2 - t1) * 1000.0, 3),
                "T2_send_to_T3_first_response": round((t3 - t2) * 1000.0, 3) if t3 else None,
                "T2_send_to_T4_first_content_token": round((t4 - t2) * 1000.0, 3) if t4 else None,
                "T2_send_to_T5_first_meaningful_utterance": round((t5 - t2) * 1000.0, 3) if t5 else None,
                "T2_send_to_T6_displayable": round((t6 - t2) * 1000.0, 3) if t6 else None,
                "T2_send_to_T7_full_completion": round((t7 - t2) * 1000.0, 3),
                "T0_observation_input_to_T7_full": round((t7 - t0) * 1000.0, 3),
                "T1_prompt_built_to_T7_full": round((t7 - t1) * 1000.0, 3),
            }
            rec["ttft_ms"] = round(ttft, 3) if ttft is not None else None
            rec["first_meaningful_utterance_ms"] = round((t5 - t2) * 1000.0, 3) if t5 is not None else None
            rec["first_displayable_ms"] = round((t6 - t2) * 1000.0, 3) if t6 is not None else None
            rec["full_ms"] = round((t7 - t2) * 1000.0, 3)
            rec["t3_ms"] = rec["timings_ms"]["T2_send_to_T3_first_response"]
            rec["t4_ms"] = rec["timings_ms"]["T2_send_to_T4_first_content_token"]
            rec["t5_ms"] = rec["timings_ms"]["T2_send_to_T5_first_meaningful_utterance"]
            rec["t6_ms"] = rec["timings_ms"]["T2_send_to_T6_displayable"]
            rec["t7_ms"] = rec["timings_ms"]["T2_send_to_T7_full_completion"]
            rec["total_from_t0_ms"] = rec["timings_ms"]["T0_observation_input_to_T7_full"]
            comp_tokens = int(usage.get("completion_tokens") or 0)
            if t7 > t2 and comp_tokens > 0:
                rec["tokens_per_sec"] = round(comp_tokens / max(1e-6, (t7 - (t4 or t2))), 2)
        except BG.BudgetStop as e:
            # do not send; return structured stop row
            status = "budget_stopped"; error = sanitize(str(e), None)
            rec["status"] = status; rec["error"] = error
            rec["total_from_t0_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
        except TimeoutError as e:
            timed_out = True; status = "timeout"; error = "timeout:" + sanitize(str(e), api_key)
            rec["status"] = status; rec["error"] = error
            rec["total_from_t0_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
        except Exception as e:
            status = "error"; error = f"{type(e).__name__}:{sanitize(str(e), api_key)}"
            rec["status"] = status; rec["error"] = error
            rec["total_from_t0_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
        finally:
            if res is not None:
                if not sent:
                    try:
                        self.guard.cancel_reservation(request_id, "not_sent")
                    except Exception:
                        pass
                else:
                    try:
                        norm = rec.get("usage") if rec.get("usage") else None
                        # parse_error still has actual usage; pass error=None for parse_error so actual usage is charged
                        settle_error = None if status in ("ok", "parse_error") else (error or status)
                        entry = self.guard.settle(request_id, normalized_usage=norm, peak=peak,
                                                  timed_out=timed_out, error=settle_error, status=status,
                                                  meta={"experiment": experiment, "scenario_id": scenario_id,
                                                        "method": method, "output_format": output_format})
                        rec["budget_settlement"] = entry
                    except Exception as e:
                        rec["budget_settlement"] = {"settle_error": sanitize(str(e), api_key)}
        # guard settlement cost summary into record
        if rec.get("budget_settlement") and "charged_usd" in rec["budget_settlement"]:
            st = rec["budget_settlement"]
            rec["cost_usd"] = st["charged_usd"]
            rec["cost_jpy_guard"] = st["charged_jpy_guard"]
            rec["cost_jpy_accounting"] = st["charged_jpy_accounting"]
            rec["charge_source"] = st["charge_source"]
        else:
            rec["cost_usd"] = 0.0; rec["cost_jpy_guard"] = 0.0; rec["cost_jpy_accounting"] = 0.0
        rec["raw_parse_success"] = bool(rec.get("raw_parse") and rec["raw_parse"].get("strict_parse"))
        rec["normalized_parse_success"] = bool(rec.get("normalized_parse") and rec["normalized_parse"].get("strict_parse"))
        self._append_raw(rec)
        return rec


if __name__ == "__main__":
    # Safe dry-run only by default. This CLI has no paid mode.
    print("stage A8 direct_api_a8: library + guarded client; paid calls via explicit experiment runners only.")

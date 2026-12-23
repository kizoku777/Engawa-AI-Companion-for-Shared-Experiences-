#!/usr/bin/env python3
"""Stage A7.2 direct DeepSeek API pre-registration + mock-only dry-run harness.

A7-DIRECT-API-PREREG-001.

This module contains NO network client and makes NO network/API calls. The live
transport is a hard-blocked placeholder that requires a separate approval file;
even with an approval file it refuses to run in this cycle. Only the injected
MockTransport executes, and its results are labeled MOCK_ONLY_NOT_LIVE_EVIDENCE.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A7_2 = HERE.parent
STAGE_A7 = STAGE_A7_2.parent / "stage_a7"
sys.path.insert(0, str(STAGE_A7 / "scripts"))
sys.path.insert(0, str(HERE))
import evaluate_a7 as base_eval  # noqa: E402
import prompts_a7  # noqa: E402
import contract_eval_a7_2 as contract  # noqa: E402

APPROVAL_DEFAULT = STAGE_A7_2 / "approval" / "PAID_API_APPROVAL.json"
APPROVAL_TEMPLATE = STAGE_A7_2 / "approval" / "PAID_API_APPROVAL.example.json"

# Official DeepSeek Flash pricing snapshot (2026-12-23, USD per 1M tokens).
PRICING = {
    "off_peak": {"cache_hit_input": Decimal("0.003"), "cache_miss_input": Decimal("0.15"), "output": Decimal("0.6")},
    "peak": {"cache_hit_input": Decimal("0.006"), "cache_miss_input": Decimal("0.3"), "output": Decimal("1.2")},
}
FX_JPY_PER_USD = Decimal("165")
PEAK_UTC_WINDOWS = [[1, 4], [6, 10]]  # Mon-Fri UTC; recorded for post-hoc classification only.

FORMATS = ["custom_a7_json", "json_min", "ndjson"]
PRIMARY_METHODS = ["D", "G"]
ALTERNATIVE_METHODS = ["H", "E"]
PRIMARY_CAPS = [64, 96]
EXPLORATION_CAPS = [24, 48, 128]

REQUEST_OUTCOMES = [
    "strict_success",
    "parse_failure",
    "timeout",
    "empty_output",
    "contamination/meta_leak",
    "hit_cap",
    "filler_forced_closure",
    "cancelled",
    "other",
]

TARGETS = {
    "first_meaningful_utterance_p50_ms_le": 1000.0,
    "all_utterances_complete_p95_ms_le": 3000.0,
    "all_utterances_complete_p95_ms_aim_le": 2000.0,
    "normal_utterance_gap_min_ms": 150.0,
    "normal_utterance_gap_max_ms": 600.0,
    "interrupt_ack_ms_le": 100.0,
    "format_strict_success_rate_ge": 0.995,
    "quality_gates": {
        "contamination_meta_leak_rate_all_attempts_eq": 0.0,
        "filler_forced_closure_rate_all_attempts_eq": 0.0,
        "screen_grounded_rate_given_strict_ge": 0.85,
        "user_reply_rate_given_strict_ge": 0.60,
        "duo_both_speakers_rate_given_strict_ge": 0.95,
    },
}

FILLER_SET = {"あー", "あ", "うん", "そう", "なるほど", "たしかに", "へえ", "ふーん", "はい"}
HIT_CAP_FINISH_REASONS = {"length", "max_tokens", "max_output_tokens", "cap", "hit_cap"}


class PaidAPIGateBlocked(RuntimeError):
    """Raised when any live paid-API path is attempted without valid approval."""


class LiveTransportDisabled(RuntimeError):
    """Live transport is intentionally not implemented in this CPU-only cycle."""


# ---------------------------------------------------------------------------
# Cost model
# ---------------------------------------------------------------------------
def compute_cost_breakdown(input_tokens: int, cache_hit_tokens: int, output_tokens: int,
                           reasoning_tokens: int = 0, peak: bool = False,
                           reasoning_as_output: bool = False) -> dict:
    price = PRICING["peak" if peak else "off_peak"]
    hit = max(0, int(cache_hit_tokens))
    total_in = max(0, int(input_tokens))
    uncached = max(0, total_in - hit)
    out = max(0, int(output_tokens))
    reas = max(0, int(reasoning_tokens))
    hit_cost = Decimal(hit) * price["cache_hit_input"] / Decimal(1_000_000)
    miss_cost = Decimal(uncached) * price["cache_miss_input"] / Decimal(1_000_000)
    out_cost = Decimal(out) * price["output"] / Decimal(1_000_000)
    reas_cost = (Decimal(reas) * price["output"] / Decimal(1_000_000)) if reasoning_as_output else Decimal(0)
    total = hit_cost + miss_cost + out_cost + reas_cost
    return {
        "tier": "peak" if peak else "off_peak",
        "cache_hit_tokens": hit,
        "cache_miss_tokens": uncached,
        "output_tokens": out,
        "reasoning_tokens": reas,
        "reasoning_billed_as_output_assumption": bool(reasoning_as_output),
        "cost_usd": float(round(total, 8)),
        "cost_jpy_fx165": float(round(total * FX_JPY_PER_USD, 4)),
    }


def compute_cost_usd(input_tokens: int, cache_hit_tokens: int, output_tokens: int,
                     reasoning_tokens: int = 0, peak: bool = False,
                     reasoning_as_output: bool = False) -> float:
    return compute_cost_breakdown(
        input_tokens, cache_hit_tokens, output_tokens, reasoning_tokens, peak, reasoning_as_output
    )["cost_usd"]


# ---------------------------------------------------------------------------
# Format parsers (strict, fail-closed)
# ---------------------------------------------------------------------------
def _allowed_speakers(mode: str):
    return {"A"} if mode == "single" else {"A", "B"}


def parse_json_min(text: str, mode: str) -> dict:
    raw = (text or "").strip()
    res = {"strict_parse": False, "error": None, "lines": [], "line_count": 0}
    if not raw:
        res["error"] = "empty_output"
        return res
    try:
        obj = json.loads(raw)
    except Exception as e:
        res["error"] = f"json_error:{type(e).__name__}"
        return res
    if not isinstance(obj, dict) or set(obj.keys()) != {"lines"}:
        res["error"] = "top_keys_mismatch"
        return res
    lines = obj.get("lines")
    if not isinstance(lines, list):
        res["error"] = "lines_not_list"
        return res
    if len(lines) > 4:
        res["error"] = f"too_many_lines:{len(lines)}"
        return res
    allowed = _allowed_speakers(mode)
    parsed = []
    for i, item in enumerate(lines):
        if not isinstance(item, dict) or set(item.keys()) != {"s", "t"}:
            res["error"] = f"line_{i}_keys_mismatch"
            return res
        sp, tx = item.get("s"), item.get("t")
        if not isinstance(sp, str) or sp.strip() not in allowed:
            res["error"] = f"line_{i}_invalid_speaker"
            return res
        if not isinstance(tx, str) or not tx.strip() or len(tx.strip()) > 60:
            res["error"] = f"line_{i}_invalid_text"
            return res
        parsed.append({"speaker": sp.strip(), "text": tx.strip()})
    res.update({"strict_parse": True, "lines": parsed, "line_count": len(parsed)})
    return res


def parse_ndjson(text: str, mode: str) -> dict:
    raw = (text or "").strip()
    res = {"strict_parse": False, "error": None, "lines": [], "line_count": 0}
    if not raw:
        res["error"] = "empty_output"
        return res
    raw_lines = [ln for ln in raw.splitlines() if ln.strip()]
    if len(raw_lines) > 4:
        res["error"] = f"too_many_lines:{len(raw_lines)}"
        return res
    if not raw_lines:
        res["error"] = "empty_output"
        return res
    allowed = _allowed_speakers(mode)
    parsed = []
    for i, ln in enumerate(raw_lines):
        try:
            item = json.loads(ln)
        except Exception as e:
            res["error"] = f"line_{i}_json_error:{type(e).__name__}"
            return res
        if not isinstance(item, dict) or set(item.keys()) != {"speaker", "text"}:
            res["error"] = f"line_{i}_keys_mismatch"
            return res
        sp, tx = item.get("speaker"), item.get("text")
        if not isinstance(sp, str) or sp.strip() not in allowed:
            res["error"] = f"line_{i}_invalid_speaker"
            return res
        if not isinstance(tx, str) or not tx.strip() or len(tx.strip()) > 60:
            res["error"] = f"line_{i}_invalid_text"
            return res
        parsed.append({"speaker": sp.strip(), "text": tx.strip()})
    res.update({"strict_parse": True, "lines": parsed, "line_count": len(parsed)})
    return res


def parse_format(text: str, mode: str, fmt: str) -> dict:
    if fmt == "custom_a7_json":
        r = prompts_a7.parse_output(text, mode)
        return {"strict_parse": r["strict_parse"], "error": r["error"], "lines": r["lines"],
                "line_count": r["line_count"]}
    if fmt == "json_min":
        return parse_json_min(text, mode)
    if fmt == "ndjson":
        return parse_ndjson(text, mode)
    raise ValueError(f"unknown format {fmt}")


def format_instruction(fmt: str, mode: str) -> str:
    allowed = "Aのみ" if mode == "single" else "AまたはB"
    if fmt == "custom_a7_json":
        return "（出力形式は上記の {\"lines\":[{\"speaker\":...,\"text\":...}]} 厳格JSONのみ）"
    if fmt == "json_min":
        return f"【出力形式】{{\"lines\":[{{\"s\":\"{allowed}\",\"t\":\"短い発言\"}}]}} の厳格JSONのみ。コードフェンス・説明・追加キー禁止。"
    if fmt == "ndjson":
        return f"【出力形式】1行1JSONオブジェクト。{{\"speaker\":\"{allowed}\",\"text\":\"短い発言\"}} を1〜4行。コードフェンス・説明・追加キー禁止。"
    raise ValueError(fmt)


# ---------------------------------------------------------------------------
# Approval gate + transports (NO network implementation)
# ---------------------------------------------------------------------------
def load_approval(path) -> dict | None:
    p = Path(path)
    if not p.exists():
        return None
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    required = ["approved", "approver", "approved_at", "max_calls", "max_usd"]
    if not all(k in doc for k in required):
        return None
    if doc.get("approved") is not True:
        return None
    if not isinstance(doc.get("approver"), str) or not doc["approver"].strip():
        return None
    if not isinstance(doc.get("approved_at"), str) or not doc["approved_at"].strip():
        return None
    try:
        if int(doc.get("max_calls", 0)) <= 0:
            return None
        if Decimal(str(doc.get("max_usd", 0))) <= 0:
            return None
    except Exception:
        return None
    return doc


def assert_paid_api_approved(path=APPROVAL_DEFAULT) -> dict:
    approval = load_approval(path)
    if approval is None:
        raise PaidAPIGateBlocked(
            "Paid DeepSeek API is BLOCKED: no valid separate approval file. "
            "Paid API calls remain 0 and USD 0."
        )
    return approval


class LiveTransport:
    """Hard-blocked placeholder. No network client exists in this module/cycle."""

    def send(self, request: dict, attempt_index: int = 0) -> dict:
        assert_paid_api_approved(request.get("approval_path") or APPROVAL_DEFAULT)
        raise LiveTransportDisabled(
            "Live direct-API transport is not implemented in this CPU-only cycle; "
            "paid_api_calls remains 0 until separate approval AND a later implementation cycle."
        )


class MockTransport:
    """Deterministic mock transport for every protocol branch. Makes no network calls."""

    def __init__(self, branch: str = "success_fast", matrix_mode: bool = False):
        self.branch = branch
        self.matrix_mode = matrix_mode
        self.calls = 0
        self.per_request_attempts = Counter()

    def _branch_for_request(self, request: dict) -> str:
        if not self.matrix_mode:
            return self.branch
        # Deterministic injected-branch schedule for dry-run harness exercise only.
        idx = request.get("matrix_index", 0)
        schedule = {
            17: "timeout", 19: "parse_failure", 23: "truncated_hit_cap", 29: "filler_forced_closure",
            31: "contamination_meta_leak", 37: "retry_then_success", 41: "cancelled",
            43: "slow_full", 47: "user_priority_miss", 53: "interrupt_late_ack",
            59: "success_cache_hit", 61: "empty_output", 67: "slow_first_meaningful",
            71: "retry_exhausted",
        }
        if idx in schedule:
            return schedule[idx]
        if idx % 5 == 0:
            return "success_cache_hit"
        return "success_fast"

    def send(self, request: dict, attempt_index: int = 0) -> dict:
        self.calls += 1
        branch = self._branch_for_request(request)
        attempts = mock_script(branch, request)
        idx = min(attempt_index, len(attempts) - 1)
        return attempts[idx]


def _usage(input_tokens=1300, cache_hit_tokens=0, output_tokens=110, reasoning_tokens=0):
    return {
        "input_tokens": input_tokens,
        "cache_hit_tokens": cache_hit_tokens,
        "cache_miss_tokens": max(0, input_tokens - cache_hit_tokens),
        "output_tokens": output_tokens,
        "reasoning_tokens": reasoning_tokens,
        "total_tokens": input_tokens + output_tokens + reasoning_tokens,
    }


def _success_attempt(text: str, first_token_ms: float, utterance_events: list[tuple[float, str, str]],
                     content_done_ms: float, usage: dict, finish_reason: str = "stop",
                     interrupt_ack_ms: float | None = 40.0) -> dict:
    events = [{"t_ms": first_token_ms, "type": "first_token"}]
    # stream content as one or two deltas (timing of first token is what TTFT measures)
    events.append({"t_ms": first_token_ms, "type": "delta", "text": text})
    for t_ms, speaker, utt_text in utterance_events:
        events.append({"t_ms": t_ms, "type": "utterance_complete", "speaker": speaker, "text": utt_text})
    events.append({"t_ms": content_done_ms, "type": "content_done", "finish_reason": finish_reason})
    events.append({"t_ms": content_done_ms + 2.0, "type": "done", "usage": usage})
    return {
        "http_status": 200,
        "events": events,
        "usage": usage,
        "interrupt_ack_ms": interrupt_ack_ms,
        "timed_out": False,
        "cancelled": False,
        "retryable_error": False,
        "error": None,
    }


def mock_script(branch: str, request: dict) -> list[dict]:
    mode = request.get("mode", "single")
    text_custom = '{"lines":[{"speaker":"A","text":"危ない、HP55だ！"},{"speaker":"B","text":"下がって！"}]}' if mode == "duo" else '{"lines":[{"speaker":"A","text":"危ない、HP55だ！"},{"speaker":"A","text":"立て直せるよ！"}]}'
    fmt = request.get("format", "custom_a7_json")
    if fmt == "json_min":
        text_custom = '{"lines":[{"s":"A","t":"危ない、HP55だ！"},{"s":"A","t":"立て直せるよ！"}]}'
    elif fmt == "ndjson":
        text_custom = '{"speaker":"A","text":"危ない、HP55だ！"}\n{"speaker":"A","text":"立て直せるよ！"}'
    utts = [("A", "危ない、HP55だ！"), ("A", "立て直せるよ！")]
    if mode == "duo":
        utts = [("A", "危ない、HP55だ！"), ("B", "下がって！")]
    if branch == "success_fast":
        return [_success_attempt(text_custom, 150.0, [(360.0, *utts[0]), (700.0, *utts[1])], 820.0, _usage(), "stop", 40.0)]
    if branch == "success_cache_hit":
        u = _usage(input_tokens=1300, cache_hit_tokens=1100, output_tokens=110)
        return [_success_attempt(text_custom, 140.0, [(340.0, *utts[0]), (680.0, *utts[1])], 800.0, u, "stop", 35.0)]
    if branch == "slow_first_meaningful":
        return [_success_attempt(text_custom, 150.0, [(1400.0, *utts[0]), (1800.0, *utts[1])], 1950.0, _usage(), "stop", 40.0)]
    if branch == "slow_full":
        return [_success_attempt(text_custom, 150.0, [(400.0, *utts[0]), (3100.0, *utts[1])], 3400.0, _usage(), "stop", 40.0)]
    if branch == "timeout":
        u = _usage(input_tokens=1250, output_tokens=0)
        return [{
            "http_status": 200,
            "events": [{"t_ms": 200.0, "type": "first_token"}, {"t_ms": 3000.0, "type": "error", "error": "timeout"}],
            "usage": u, "interrupt_ack_ms": None, "timed_out": True, "cancelled": False,
            "retryable_error": False, "error": "timeout",
        }]
    if branch == "empty_output":
        return [_success_attempt("", 120.0, [], 300.0, _usage(output_tokens=0), "stop", 30.0)]
    if branch == "parse_failure":
        return [_success_attempt("not json at all", 120.0, [], 320.0, _usage(), "stop", 30.0)]
    if branch == "contamination_meta_leak":
        return [_success_attempt("やったこと: ツールで確認しました。残っていること: 出力", 120.0, [], 380.0, _usage(), "stop", 30.0)]
    if branch == "truncated_hit_cap":
        partial = '{"lines":[{"speaker":"A","text":"危ない'
        return [_success_attempt(partial, 120.0, [], 500.0, _usage(), "length", 30.0)]
    if branch == "filler_forced_closure":
        filler = '{"lines":[{"speaker":"A","text":"うん"},{"speaker":"A","text":"そう"}]}'
        return [_success_attempt(filler, 120.0, [(300.0, "A", "うん"), (500.0, "A", "そう")], 650.0, _usage(), "stop", 30.0)]
    if branch == "retry_then_success":
        err = {
            "http_status": 429,
            "events": [{"t_ms": 80.0, "type": "error", "error": "rate_limited", "retryable": True}],
            "usage": _usage(input_tokens=500, output_tokens=0),
            "interrupt_ack_ms": None, "timed_out": False, "cancelled": False,
            "retryable_error": True, "error": "rate_limited",
        }
        ok = _success_attempt(text_custom, 130.0, [(330.0, *utts[0]), (650.0, *utts[1])], 760.0, _usage(), "stop", 35.0)
        return [err, ok]
    if branch == "retry_exhausted":
        err = {
            "http_status": 429,
            "events": [{"t_ms": 80.0, "type": "error", "error": "rate_limited", "retryable": True}],
            "usage": _usage(input_tokens=500, output_tokens=0),
            "interrupt_ack_ms": None, "timed_out": False, "cancelled": False,
            "retryable_error": True, "error": "rate_limited",
        }
        return [err, dict(err)]
    if branch == "cancelled":
        partial = '{"lines":[{"speaker":"A","text":"危ない'
        return [{
            "http_status": 200,
            "events": [
                {"t_ms": 120.0, "type": "first_token"},
                {"t_ms": 120.0, "type": "delta", "text": partial},
                {"t_ms": 260.0, "type": "cancelled"},
            ],
            "usage": _usage(input_tokens=1200, output_tokens=12),
            "interrupt_ack_ms": 45.0, "timed_out": False, "cancelled": True,
            "retryable_error": False, "error": None,
        }]
    if branch == "interrupt_late_ack":
        return [_success_attempt(text_custom, 150.0, [(360.0, *utts[0]), (700.0, *utts[1])], 820.0, _usage(), "stop", 180.0)]
    if branch == "user_priority_miss":
        if mode == "duo":
            ignored = '{"lines":[{"speaker":"A","text":"空が青いね"},{"speaker":"B","text":"そうだね"}]}'
            ev = [(350.0, "A", "空が青いね"), (650.0, "B", "そうだね")]
        else:
            ignored = '{"lines":[{"speaker":"A","text":"空が青いね"},{"speaker":"A","text":"のんびりしよう"}]}'
            ev = [(350.0, "A", "空が青いね"), (650.0, "A", "のんびりしよう")]
        return [_success_attempt(ignored, 140.0, ev, 760.0, _usage(), "stop", 35.0)]
    raise ValueError(f"unknown mock branch {branch}")


# ---------------------------------------------------------------------------
# Matrix + protocol
# ---------------------------------------------------------------------------
def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


_SCENARIO_CACHE = None


def load_scenarios():
    global _SCENARIO_CACHE
    if _SCENARIO_CACHE is None:
        p = STAGE_A7 / "data" / "scenarios_a7.jsonl"
        rows = []
        with p.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rows.append(json.loads(line))
        _SCENARIO_CACHE = rows
    return _SCENARIO_CACHE


def select_scenes(scenarios, n_single=12, n_duo=12):
    selected = []
    for mode, n in (("single", n_single), ("duo", n_duo)):
        pool = [s for s in scenarios if s["mode"] == mode]
        by_genre = defaultdict(list)
        for s in sorted(pool, key=lambda x: x["id"]):
            by_genre[s["genre"]].append(s)
        genres = sorted(by_genre)
        picked = []
        gi = 0
        while len(picked) < n and any(by_genre[g] for g in genres):
            g = genres[gi % len(genres)]
            gi += 1
            if by_genre[g]:
                picked.append(by_genre[g].pop(0))
        selected.extend(picked)
    return selected


def build_prompt_for_request(sc: dict, method: str, fmt: str) -> str:
    base = prompts_a7.build_prompt(sc, method)
    if fmt == "custom_a7_json":
        return base
    return base + "\n\n" + format_instruction(fmt, sc["mode"])


def build_matrix(scenarios=None):
    scenarios = scenarios or load_scenarios()
    by_id = {s["id"]: s for s in scenarios}
    selected24 = select_scenes(scenarios, 12, 12)
    selected12 = selected24[::2][:12]
    selected6 = selected12[::2][:6]
    selected8 = selected24[:4] + selected24[12:16]
    requests = []
    phases = []

    def add_phase(name, scene_list, methods, formats, caps, repeats=1, prefix_cache=False):
        start = len(requests)
        for sc in scene_list:
            for method in methods:
                for fmt in formats:
                    for cap in caps:
                        for rep in range(repeats):
                            prompt = build_prompt_for_request(sc, method, fmt)
                            requests.append({
                                "request_id": f"{name}_{len(requests):04d}",
                                "phase": name,
                                "matrix_index": len(requests),
                                "scenario_id": sc["id"],
                                "mode": sc["mode"],
                                "genre": sc["genre"],
                                "method": method,
                                "format": fmt,
                                "max_tokens": cap,
                                "stream": True,
                                "non_thinking": True,
                                "prefix_cache": bool(prefix_cache),
                                "repeat_index": rep,
                                "prompt_chars": len(prompt),
                                "prompt_sha256": sha256_text(prompt),
                            })
        phases.append({"phase": name, "requests": len(requests) - start, "prefix_cache": prefix_cache})

    add_phase("core_custom", selected24, PRIMARY_METHODS, ["custom_a7_json"], PRIMARY_CAPS)
    add_phase("format_compare", selected12, PRIMARY_METHODS, ["json_min", "ndjson"], PRIMARY_CAPS)
    add_phase("alt_methods", selected12, ALTERNATIVE_METHODS, ["custom_a7_json"], PRIMARY_CAPS)
    add_phase("cap_exploration", selected6, PRIMARY_METHODS, ["custom_a7_json"], EXPLORATION_CAPS)
    add_phase("prefix_cache", selected8, PRIMARY_METHODS, ["custom_a7_json"], [96], repeats=3, prefix_cache=True)
    return {
        "scenarios": selected24,
        "scene_ids": [s["id"] for s in selected24],
        "requests": requests,
        "phases": phases,
        "total_requests": len(requests),
    }


def measured_stage_a7_token_means():
    metrics = json.loads((STAGE_A7 / "results" / "a7_metrics.json").read_text(encoding="utf-8"))
    by = metrics.get("overall_by_method", {})
    n = sum(int(v.get("n", 0)) for v in by.values())
    if not n:
        return {"input_tokens": 1368.6, "output_tokens": 113.6, "reasoning_tokens": 315.5}
    return {
        "input_tokens": round(sum(v.get("tokens_input_mean", 0) * v.get("n", 0) for v in by.values()) / n, 1),
        "output_tokens": round(sum(v.get("tokens_output_mean", 0) * v.get("n", 0) for v in by.values()) / n, 1),
        "reasoning_tokens": round(sum(v.get("tokens_reasoning_mean", 0) * v.get("n", 0) for v in by.values()) / n, 1),
    }


def build_protocol():
    matrix = build_matrix()
    means = measured_stage_a7_token_means()
    n = matrix["total_requests"]
    # Planning estimate ONLY: apply Stage A7 measured per-row token means to mock matrix size.
    estimates = {}
    for hit_frac in (0.0, 0.5, 0.9):
        for tier in ("off_peak", "peak"):
            inp = means["input_tokens"] * n
            hit = inp * hit_frac
            out = means["output_tokens"] * n
            reas = means["reasoning_tokens"] * n
            cost = compute_cost_breakdown(int(round(inp)), int(round(hit)), int(round(out)), int(round(reas)),
                                          peak=(tier == "peak"), reasoning_as_output=False)
            estimates[f"hit_{int(hit_frac*100)}pct_{tier}"] = cost["cost_usd"]
    proposed_max_calls = int(math.ceil(n * 1.15))
    protocol = {
        "schema": "engawa-a7-2-direct-api-protocol-v1",
        "experiment_id": "A7-DIRECT-API-PREREG-001",
        "goal_id": "G19",
        "status": "FROZEN_PREREGISTERED_NOT_EXECUTED",
        "paid_api_calls": 0,
        "paid_api_usd": 0.0,
        "model_target": "DeepSeek Flash / deepseek-v4.1-flash (direct API; exact model id frozen at approval time)",
        "execution_gate": {
            "requires_separate_approval_file": str(APPROVAL_DEFAULT.as_posix()),
            "required_fields": ["approved=true", "approver", "approved_at", "max_calls", "max_usd"],
            "proposed_max_calls": proposed_max_calls,
            "proposed_max_usd": 1.0,
            "live_transport_implemented": False,
            "rule": "No paid API call may occur until separate owner approval exists AND a later implementation cycle enables live transport.",
        },
        "target_definitions_from_G18": TARGETS,
        "request_settings": {
            "stream": True,
            "non_thinking": True,
            "prefix_cache": "enabled where provider supports; cache hit/miss recorded from provider usage, never assumed",
            "timeout_ms": 3000,
            "max_retries": 1,
            "interrupt_target_ms": 100,
        },
        "matrix": {
            "scenes_total": len(matrix["scene_ids"]),
            "scene_ids": matrix["scene_ids"],
            "phases": matrix["phases"],
            "total_requests": n,
            "methods_primary": PRIMARY_METHODS,
            "methods_alternatives": ALTERNATIVE_METHODS,
            "formats_primary_custom": "custom_a7_json",
            "formats_comparison": ["json_min", "ndjson"],
            "caps_primary": PRIMARY_CAPS,
            "caps_bounded_exploration": EXPLORATION_CAPS,
            "modes": ["single", "duo"],
            "requests": matrix["requests"],
        },
        "timing_fields": [
            "t_request_start", "ttft_ms", "first_meaningful_utterance_ms",
            "all_utterances_complete_ms", "parse_start_ms", "parse_done_ms",
            "display_start_ms", "display_last_ms", "utterance_gaps_ms",
            "interrupt_ack_ms", "timeout_ms", "truncation", "filler_or_forced_closure",
            "retries", "cancellations", "usage", "cache_hit_tokens", "cache_miss_tokens",
            "cost_usd_off_peak", "cost_usd_peak",
        ],
        "failure_accounting": {
            "count_as_failure": [
                "timeout", "empty_output", "parse_failure", "contamination/meta_leak",
                "hit_cap/truncation", "filler_forced_closure", "cancelled",
                "retry_exhausted", "user_priority_miss (quality gate)",
            ],
            "request_outcomes": REQUEST_OUTCOMES,
            "denominators": ["all_attempts", "strict_conditional"],
        },
        "pricing_snapshot_2026_12_23": {
            "off_peak_usd_per_million": {"cache_hit_input": 0.003, "cache_miss_input": 0.15, "output": 0.6},
            "peak_usd_per_million": {"cache_hit_input": 0.006, "cache_miss_input": 0.3, "output": 1.2},
            "peak_utc_windows_mon_fri": PEAK_UTC_WINDOWS,
            "fx_jpy_per_usd": 165,
            "formula": "hit*price_hit + (input-hit)*price_miss + output*price_out (per 1M tokens)",
            "note": "Prices may change; verify at approval time. Reasoning-token billing treatment recorded separately as sensitivity.",
        },
        "planning_cost_estimate_not_billed": {
            "basis": "Stage A7 measured per-row token means applied to matrix size; NOT a quote/bill",
            "stage_a7_measured_means_per_row": means,
            "estimates_usd": estimates,
        },
        "mock_testing": {
            "branches": [
                "success_fast", "success_cache_hit", "slow_first_meaningful", "slow_full",
                "timeout", "empty_output", "parse_failure", "contamination_meta_leak",
                "truncated_hit_cap", "filler_forced_closure", "retry_then_success",
                "retry_exhausted", "cancelled", "interrupt_late_ack", "user_priority_miss",
            ],
            "mock_only_not_live_evidence": True,
        },
        "notes": [
            "T3/OpenCode wall time is NOT direct DeepSeek API latency and is not used as a target input.",
            "Mock dry-run results are harness verification only and never evidence of live API speed/quality/cost.",
            "No network/API library is imported or called by this module.",
        ],
    }
    return protocol, matrix


# ---------------------------------------------------------------------------
# Request execution + aggregation
# ---------------------------------------------------------------------------
def _pct(vals, p):
    vals = sorted(float(v) for v in vals if isinstance(v, (int, float)))
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * (p / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(vals) - 1)
    return round(vals[lo] + (vals[hi] - vals[lo]) * (k - lo), 3)


def _is_meaningful_utterance(text: str) -> bool:
    t = str(text or "").strip()
    if len(re.sub(r"[\s\u3000]+", "", t)) < 3:
        return False
    if t in FILLER_SET:
        return False
    if contract.SYSTEM_PROMPT_PATTERN.search(t) or contract.META_OR_DEV_PATTERN.search(t) or "DSML" in t:
        return False
    return True


def _display_gap_ms(text: str) -> int:
    return int(max(150, min(600, 120 + 12 * len(text or ""))))


def _user_priority_ok(scenario: dict, lines: list[dict]) -> bool | None:
    user = scenario.get("user_utterance")
    if not user:
        return None
    if not lines:
        return False
    first = str(lines[0].get("text", ""))
    norm_u = re.sub(r"[\s\u3000。、！？!?.,]+", "", user)
    norm_f = re.sub(r"[\s\u3000。、！？!?.,]+", "", first)
    if not norm_f:
        return False
    if norm_f == norm_u:
        return False  # echo is not a reply
    stop = set("ってはがをにでともてかよけどのでからなのねよ。、！？!?")
    uc = {c for c in norm_u if c not in stop}
    fc = {c for c in norm_f if c not in stop}
    overlap = len(uc & fc) / max(1, min(len(uc), len(fc))) if uc and fc else 0.0
    ack_prefixes = ("うん", "いや", "それは", "大丈夫", "危ない", "今", "待って", "そう", "ごめん", "ありがとう")
    return bool(overlap >= 0.25 or first.startswith(ack_prefixes))


def execute_request(request: dict, transport, max_retries: int = 1, timeout_ms: float = 3000.0,
                    approval_path=None) -> dict:
    """Execute one request through an injected transport (mock or hard-blocked live)."""
    scenarios = {s["id"]: s for s in load_scenarios()}
    scenario = scenarios[request["scenario_id"]]
    attempts = []
    retry_count = 0
    total_usage = {"input_tokens": 0, "cache_hit_tokens": 0, "cache_miss_tokens": 0,
                   "output_tokens": 0, "reasoning_tokens": 0, "total_tokens": 0}
    final_resp = None
    for attempt_index in range(max_retries + 1):
        if isinstance(transport, LiveTransport):
            # Never reachable without approval; even then no network path exists.
            req2 = dict(request)
            req2["approval_path"] = approval_path
            resp = transport.send(req2, attempt_index)
        else:
            resp = transport.send(request, attempt_index)
        final_resp = resp
        u = resp.get("usage") or {}
        for k in total_usage:
            total_usage[k] += int(u.get(k, 0) or 0)
        attempts.append({"attempt_index": attempt_index, "http_status": resp.get("http_status"),
                         "error": resp.get("error"), "retryable": resp.get("retryable_error"),
                         "timed_out": resp.get("timed_out"), "cancelled": resp.get("cancelled")})
        if resp.get("retryable_error") and attempt_index < max_retries:
            retry_count += 1
            continue
        break
    resp = final_resp
    events = sorted(resp.get("events") or [], key=lambda e: float(e.get("t_ms", 0)))
    text_parts = []
    first_token_ms = None
    content_done_ms = None
    done_ms = None
    utterance_events = []
    for ev in events:
        t = float(ev.get("t_ms", 0))
        typ = ev.get("type")
        if typ == "first_token" and first_token_ms is None:
            first_token_ms = t
        elif typ == "delta":
            if first_token_ms is None:
                first_token_ms = t
            text_parts.append(str(ev.get("text", "")))
        elif typ == "utterance_complete":
            utterance_events.append((t, str(ev.get("speaker", "")), str(ev.get("text", ""))))
        elif typ == "content_done":
            content_done_ms = t
        elif typ == "done":
            done_ms = t
    text = "".join(text_parts)
    response_end_ms = done_ms if done_ms is not None else content_done_ms
    timed_out = bool(resp.get("timed_out"))
    cancelled = bool(resp.get("cancelled"))
    finish_reason = next((ev.get("finish_reason") for ev in events if ev.get("type") == "content_done"), None)
    truncated = bool(finish_reason and str(finish_reason).lower() in HIT_CAP_FINISH_REASONS)
    forced_closure = str(finish_reason or "").lower() in {"forced_closure", "incomplete_stream"}
    retry_exhausted = bool(resp.get("retryable_error") and retry_count >= max_retries)

    parse_t0 = time.perf_counter()
    parsed = parse_format(text, request["mode"], request["format"]) if text else {"strict_parse": False, "error": "empty_output", "lines": [], "line_count": 0}
    parse_duration_ms = round((time.perf_counter() - parse_t0) * 1000.0, 6)
    lines = parsed["lines"] if parsed["strict_parse"] else []

    # first meaningful complete utterance timing: from streaming markers when available
    first_meaningful_ms = None
    first_meaningful_source = None
    for t_ms, speaker, utt_text in sorted(utterance_events, key=lambda x: x[0]):
        if _is_meaningful_utterance(utt_text):
            first_meaningful_ms = t_ms
            first_meaningful_source = "stream_utterance_complete"
            break
    if first_meaningful_ms is None and parsed["strict_parse"]:
        for ln in lines:
            if _is_meaningful_utterance(ln["text"]):
                first_meaningful_ms = content_done_ms
                first_meaningful_source = "derived_after_content_done"
                break
    all_complete_ms = content_done_ms if content_done_ms is not None else response_end_ms
    parse_start_ms = response_end_ms
    parse_done_ms = (parse_start_ms + parse_duration_ms) if parse_start_ms is not None else None
    display_start_ms = parse_done_ms
    gaps = [_display_gap_ms(ln["text"]) for ln in lines[:-1]] if lines else []
    display_last_ms = (display_start_ms + sum(gaps)) if display_start_ms is not None else None

    contamination = bool(
        text and (
            contract.SYSTEM_PROMPT_PATTERN.search(text)
            or contract.META_OR_DEV_PATTERN.search(text)
            or "DSML" in text
        )
    )
    filler_only = bool(lines) and all(str(ln.get("text", "")).strip() in FILLER_SET for ln in lines)
    filler_forced = bool(forced_closure or filler_only)
    user_priority_ok = _user_priority_ok(scenario, lines) if parsed["strict_parse"] else False if scenario.get("user_utterance") else None

    # Base A7 rule eval for quality gates (consistent with contract evaluator).
    raw_for_eval = {
        "parsed_lines": lines,
        "strict_parse": bool(parsed["strict_parse"]) and not timed_out and not truncated and not cancelled,
        "timed_out": timed_out,
        "parse_error": parsed.get("error"),
        "tokens": {"total_accounted": total_usage["total_tokens"], "input": total_usage["input_tokens"],
                   "output": total_usage["output_tokens"], "reasoning": total_usage["reasoning_tokens"],
                   "cache_read": total_usage["cache_hit_tokens"], "cache_write": 0},
        "wall_ms": response_end_ms,
        "assistant_text": text,
    }
    base_ev = base_eval.eval_row(raw_for_eval, scenario)

    # Outcome classification (failures never become success).
    if timed_out or str(resp.get("error") or "") == "timeout":
        outcome = "timeout"
    elif cancelled:
        outcome = "cancelled"
    elif retry_exhausted:
        outcome = "other"
    elif not text.strip():
        outcome = "empty_output"
    elif truncated:
        outcome = "hit_cap"
    elif contamination:
        outcome = "contamination/meta_leak"
    elif not parsed["strict_parse"]:
        outcome = "parse_failure"
    elif filler_forced:
        outcome = "filler_forced_closure"
    else:
        outcome = "strict_success"

    strict_success = outcome == "strict_success"
    quality_fail_reasons = []
    if not strict_success:
        quality_fail_reasons.append(outcome)
    if contamination and "contamination/meta_leak" not in quality_fail_reasons:
        quality_fail_reasons.append("contamination/meta_leak")
    if filler_forced and "filler_forced_closure" not in quality_fail_reasons:
        quality_fail_reasons.append("filler_forced_closure")
    if user_priority_ok is False:
        quality_fail_reasons.append("user_priority_miss")
    if not base_ev.get("screen_grounded") and strict_success:
        quality_fail_reasons.append("screen_grounding_miss")
    if base_ev.get("user_present") and not base_ev.get("user_reply") and strict_success:
        quality_fail_reasons.append("user_reply_miss")
    quality_gate_pass = bool(strict_success and not quality_fail_reasons)

    cost_off = compute_cost_breakdown(
        total_usage["input_tokens"], total_usage["cache_hit_tokens"],
        total_usage["output_tokens"], total_usage["reasoning_tokens"], peak=False,
    )
    cost_peak = compute_cost_breakdown(
        total_usage["input_tokens"], total_usage["cache_hit_tokens"],
        total_usage["output_tokens"], total_usage["reasoning_tokens"], peak=True,
    )
    cache_status = "hit" if total_usage["cache_hit_tokens"] > 0 and total_usage["cache_hit_tokens"] >= total_usage["input_tokens"] else (
        "partial" if total_usage["cache_hit_tokens"] > 0 else "miss"
    )
    return {
        "request_id": request["request_id"],
        "phase": request.get("phase"),
        "matrix_index": request.get("matrix_index"),
        "scenario_id": request["scenario_id"],
        "mode": request["mode"],
        "method": request["method"],
        "format": request["format"],
        "max_tokens": request["max_tokens"],
        "prefix_cache": request.get("prefix_cache"),
        "attempt_outcome": outcome,
        "strict_success": strict_success,
        "parse_error": parsed.get("error"),
        "line_count": len(lines),
        "parsed_lines": lines,
        "timed_out": timed_out,
        "truncated_hit_cap": truncated,
        "filler_or_forced_closure": filler_forced,
        "contamination_meta_leak": contamination,
        "cancelled": cancelled,
        "retry_exhausted": retry_exhausted,
        "retry_count": retry_count,
        "attempts": attempts,
        "user_priority_ok": user_priority_ok,
        "quality_gate_pass": quality_gate_pass,
        "quality_fail_reasons": quality_fail_reasons,
        # timing split (ms from request start)
        "ttft_ms": first_token_ms,
        "first_meaningful_utterance_ms": first_meaningful_ms,
        "first_meaningful_source": first_meaningful_source,
        "all_utterances_complete_ms": all_complete_ms,
        "parse_start_ms": parse_start_ms,
        "parse_done_ms": parse_done_ms,
        "parse_duration_ms": parse_duration_ms,
        "display_start_ms": display_start_ms,
        "display_last_ms": display_last_ms,
        "utterance_gaps_ms": gaps,
        "interrupt_ack_ms": resp.get("interrupt_ack_ms"),
        # usage/cost/cache
        "usage": total_usage,
        "cache_status": cache_status,
        "cost_usd_off_peak": cost_off["cost_usd"],
        "cost_usd_peak": cost_peak["cost_usd"],
        "cost_breakdown_off_peak": cost_off,
        # quality proxies consistent with Stage A7 contract
        "screen_grounded": base_ev.get("screen_grounded"),
        "user_reply": base_ev.get("user_reply"),
        "user_echo": base_ev.get("user_echo"),
        "duo_both_speakers": base_ev.get("duo_both_speakers"),
        "rule_score_100": base_ev.get("rule_score_100"),
    }


def aggregate_results(results: list[dict]) -> dict:
    n = len(results)
    if not n:
        return {"n": 0}
    strict = [r for r in results if r["strict_success"]]
    outcome_counts = Counter(r["attempt_outcome"] for r in results)
    user_all = [r for r in results if r.get("user_priority_ok") is not None]
    duo_all = [r for r in results if r.get("duo_both_speakers") is not None]
    duo_strict = [r for r in strict if r.get("duo_both_speakers") is not None]
    user_strict = [r for r in strict if r.get("user_priority_ok") is not None]
    gaps = [g for r in strict for g in (r.get("utterance_gaps_ms") or [])]
    ack = [r["interrupt_ack_ms"] for r in results if isinstance(r.get("interrupt_ack_ms"), (int, float))]
    latency_fields = ["ttft_ms", "first_meaningful_utterance_ms", "all_utterances_complete_ms",
                      "parse_done_ms", "display_last_ms"]
    latency = {}
    for f in latency_fields:
        vals = [r[f] for r in results if isinstance(r.get(f), (int, float))]
        latency[f] = {"n": len(vals), "p50": _pct(vals, 50), "p95": _pct(vals, 95), "max": round(max(vals), 3) if vals else None}
    cost_off = sum(float(r["cost_usd_off_peak"]) for r in results)
    cost_peak = sum(float(r["cost_usd_peak"]) for r in results)
    all_attempt = {
        "n": n,
        "strict_n": len(strict),
        "strict_parse_rate": round(len(strict) / n, 4),
        "attempt_outcome_counts": {k: outcome_counts.get(k, 0) for k in REQUEST_OUTCOMES},
        "attempt_outcome_rates": {k: round(outcome_counts.get(k, 0) / n, 4) for k in REQUEST_OUTCOMES},
        "contamination_meta_leak_rate": round(sum(1 for r in results if r["contamination_meta_leak"]) / n, 4),
        "filler_forced_closure_rate": round(sum(1 for r in results if r["filler_or_forced_closure"]) / n, 4),
        "user_priority_ok_rate": round(sum(1 for r in user_all if r["user_priority_ok"]) / len(user_all), 4) if user_all else None,
        "screen_grounded_rate": round(sum(1 for r in results if r.get("screen_grounded")) / n, 4),
        "mean_rule_score_100": round(sum(r.get("rule_score_100") or 0 for r in results) / n, 2),
    }
    strict_conditional = {
        "n": len(strict),
        "screen_grounded_rate": round(sum(1 for r in strict if r.get("screen_grounded")) / len(strict), 4) if strict else None,
        "user_reply_rate": round(sum(1 for r in strict if r.get("user_reply")) / len([r for r in strict if r.get("user_reply") is not None]), 4) if any(r.get("user_reply") is not None for r in strict) else None,
        "user_priority_ok_rate": round(sum(1 for r in user_strict if r["user_priority_ok"]) / len(user_strict), 4) if user_strict else None,
        "duo_both_speakers_rate": round(sum(1 for r in duo_strict if r.get("duo_both_speakers")) / len(duo_strict), 4) if duo_strict else None,
        "mean_rule_score_100": round(sum(r.get("rule_score_100") or 0 for r in strict) / len(strict), 2) if strict else None,
    }
    targets = TARGETS
    checks = {
        "first_meaningful_utterance_p50_ms_le_1000": bool(latency["first_meaningful_utterance_ms"]["p50"] is not None and latency["first_meaningful_utterance_ms"]["p50"] <= targets["first_meaningful_utterance_p50_ms_le"]),
        "all_utterances_complete_p95_ms_le_3000": bool(latency["all_utterances_complete_ms"]["p95"] is not None and latency["all_utterances_complete_ms"]["p95"] <= targets["all_utterances_complete_p95_ms_le"]),
        "all_utterances_complete_p95_ms_aim_le_2000": bool(latency["all_utterances_complete_ms"]["p95"] is not None and latency["all_utterances_complete_ms"]["p95"] <= targets["all_utterances_complete_p95_ms_aim_le"]),
        "normal_utterance_gap_within_150_600ms": bool(gaps and all(150 <= g <= 600 for g in gaps)),
        "interrupt_ack_all_le_100ms": bool(ack and all(a <= 100 for a in ack)),
        "interrupt_ack_p95_le_100ms": bool(ack and _pct(ack, 95) <= 100),
        "format_strict_success_rate_ge_0_995": bool(all_attempt["strict_parse_rate"] >= targets["format_strict_success_rate_ge"]),
        "no_contamination_meta_leak": bool(all_attempt["contamination_meta_leak_rate"] == 0.0),
        "no_filler_forced_closure": bool(all_attempt["filler_forced_closure_rate"] == 0.0),
        "screen_grounded_rate_given_strict_ge_0_85": bool(strict_conditional["screen_grounded_rate"] is not None and strict_conditional["screen_grounded_rate"] >= 0.85),
        "user_reply_rate_given_strict_ge_0_60": bool(strict_conditional["user_reply_rate"] is not None and strict_conditional["user_reply_rate"] >= 0.60),
        "duo_both_speakers_rate_given_strict_ge_0_95": bool(strict_conditional["duo_both_speakers_rate"] is not None and strict_conditional["duo_both_speakers_rate"] >= 0.95),
    }
    return {
        "n": n,
        "all_attempt": all_attempt,
        "strict_conditional": strict_conditional,
        "latency": latency,
        "interrupt_ack_ms": {"n": len(ack), "p50": _pct(ack, 50), "p95": _pct(ack, 95), "max": max(ack) if ack else None},
        "utterance_gaps_ms": {"n": len(gaps), "min": min(gaps) if gaps else None, "max": max(gaps) if gaps else None,
                              "p50": _pct(gaps, 50), "p95": _pct(gaps, 95)},
        "usage_totals": {k: sum(int(r["usage"].get(k, 0)) for r in results) for k in
                         ("input_tokens", "cache_hit_tokens", "cache_miss_tokens", "output_tokens", "reasoning_tokens", "total_tokens")},
        "cache_status_counts": dict(Counter(r["cache_status"] for r in results)),
        "cost_usd_off_peak_total": round(cost_off, 8),
        "cost_usd_peak_total": round(cost_peak, 8),
        "retry_total": sum(r["retry_count"] for r in results),
        "cancelled_total": sum(1 for r in results if r["cancelled"]),
        "target_checks": checks,
        "all_targets_met": bool(all(checks.values())),
    }


def run_benchmark(transport="mock", branch="success_fast", matrix_mode=False, approval_path=None,
                  requests=None, live=False):
    """Run dry-run (mock) or blocked live path. Never makes network calls."""
    if live or transport == "live":
        approval = load_approval(approval_path or APPROVAL_DEFAULT)
        return {
            "schema": "engawa-a7-2-direct-api-run-v1",
            "mode": "live",
            "status": "BLOCKED_PAID_API" if approval is None else "BLOCKED_LIVE_TRANSPORT_NOT_IMPLEMENTED",
            "approval_present": approval is not None,
            "paid_api_calls": 0,
            "paid_api_usd": 0.0,
            "note": "No network/API call was made. Paid API remains 0 calls/$0.",
        }
    mock = MockTransport(branch=branch, matrix_mode=matrix_mode)
    if requests is None:
        requests = build_matrix()["requests"]
    results = []
    for req in requests:
        results.append(execute_request(req, mock, max_retries=1, timeout_ms=3000.0, approval_path=approval_path))
    agg = aggregate_results(results)
    return {
        "schema": "engawa-a7-2-direct-api-run-v1",
        "experiment_id": "A7-DIRECT-API-PREREG-001",
        "mode": "mock_dry_run",
        "evidence_label": "MOCK_ONLY_NOT_LIVE_EVIDENCE",
        "paid_api_calls": 0,
        "paid_api_usd": 0.0,
        "mock_transport_calls": mock.calls,
        "mock_requests": len(results),
        "branch": branch if not matrix_mode else "matrix_schedule",
        "aggregate": agg,
        "results": results,
        "note": "Mock dry-run harness verification only; not direct API latency/quality/cost evidence.",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(STAGE_A7_2 / "results"))
    ap.add_argument("--write-dry-run", action="store_true")
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    protocol, matrix = build_protocol()
    (out_dir / "direct_api_protocol.json").write_text(
        json.dumps(protocol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    (out_dir / "direct_api_cost_estimate.json").write_text(
        json.dumps({
            "schema": "engawa-a7-2-direct-api-cost-estimate-v1",
            "note": "Planning estimate only, NOT billed; paid_api_calls=0, paid_api_usd=0.",
            "matrix_requests": matrix["total_requests"],
            "stage_a7_measured_means_per_row": protocol["planning_cost_estimate_not_billed"]["stage_a7_measured_means_per_row"],
            "estimates_usd": protocol["planning_cost_estimate_not_billed"]["estimates_usd"],
            "pricing_snapshot": protocol["pricing_snapshot_2026_12_23"],
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    approval_dir = STAGE_A7_2 / "approval"
    approval_dir.mkdir(parents=True, exist_ok=True)
    template = {
        "schema": "engawa-paid-api-approval-template-v1",
        "approved": False,
        "approver": "",
        "approved_at": "",
        "expires_at": "",
        "max_calls": 0,
        "max_usd": 0,
        "scope": "Stage A7.2 direct DeepSeek API latency/quality/cost measurement only",
        "note": "TEMPLATE ONLY. Keep approved=false; a separately authorized approval file is required.",
    }
    (approval_dir / "PAID_API_APPROVAL.example.json").write_text(
        json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    dry = run_benchmark(transport="mock", matrix_mode=True, approval_path=APPROVAL_DEFAULT)
    if args.write_dry_run:
        (out_dir / "direct_api_dry_run_report.json").write_text(
            json.dumps(dry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    print(json.dumps({
        "protocol_requests": matrix["total_requests"],
        "phases": protocol["matrix"]["phases"],
        "estimates_usd": protocol["planning_cost_estimate_not_billed"]["estimates_usd"],
        "dry_run_requests": dry["mock_requests"],
        "dry_run_paid_calls": dry["paid_api_calls"],
        "dry_run_outcomes": dry["aggregate"]["all_attempt"]["attempt_outcome_counts"],
        "all_targets_met_mock": dry["aggregate"]["all_targets_met"],
        "out_dir": str(out_dir),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

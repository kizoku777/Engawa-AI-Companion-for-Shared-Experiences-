#!/usr/bin/env python3
"""R10 (G19-R10-COMBINED-CONTRACT-001) frozen prompt builders.

- Baseline (a): frozen Stage A7 method H prompt + strict JSON-full parser
  (read from a7_prompts_snapshot.py, unchanged from base commit snapshot).
- Combined (b): U_user_priority + prompt-head format declaration + strict
  line-delimited NDJSON {"s","t"} format + output reminder at prompt tail.
- Retry (combined only): validator-triggered schema-only re-ask appended to
  the identical combined prompt. No failed output/repair content is echoed.

Prompts are materialized and hashed by build_r10_holdout.py BEFORE any
generation. This module must not be edited after freeze (hash recorded).
"""
from __future__ import annotations
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a7_prompts_snapshot as A7P
import a72_core as C
import prompts_a72 as P72

FORMAT_HEAD = (
    '【出力形式・最優先】1行につき1つのJSONオブジェクト {"s":"A","t":"日本語の発言"} のみを出力する。'
    "1〜4行、sは許可された話者のみ。配列・コードフェンス・説明・前置き・後書き・メタ発言・空出力は禁止。"
)

FORMAT_REMINDER = (
    '【出力リマインダー】出力は1行1つの完全なJSONオブジェクトのみ（{"s":"A","t":"日本語の発言"}）。'
    "最大4行、sは{speakers}のいずれか。説明・コードフェンス・配列・JSON以外の文字を一切含めない。"
)

RETRY_SUFFIX = (
    "【再出力・形式のみ】直前の出力は形式検証に失敗した。今回はJSON以外の文字（説明・コードフェンス・配列・前置き・後書き）を"
    '一切出力せず、1行につき1つの完全なJSONオブジェクト {"s":"A","t":"日本語の発言"} だけを1〜4行で出力する。'
    "sは許可された話者のみ。"
)

FILLER_TOKENS = set(C.FILLERS) | {"あ", "うん", "へえ", "そう", "なるほど", "たしかに", "はい", "ええ", "おお", "ふむ"}


def build_baseline_prompt(sc: dict) -> str:
    return A7P.build_prompt(sc, "H")


def build_combined_prompt(sc: dict) -> str:
    mode = sc["mode"]
    speakers = "Aのみ" if mode == "single" else "AまたはB"
    u = sc.get("user_utterance")
    if u:
        utype = C.classify_user_type(u)
        prio = C.PRIORITY_BY_TYPE.get(utype, "P2")
        prio_line = (
            f"【ユーザー優先度】{prio} / 種別={utype} / ユーザー発言=「{u}」→ "
            "1文目で直接応答必須（停止要求は了解1文）。"
        )
    else:
        prio_line = "【ユーザー発言】なし。画面と人格に沿って自然に反応。"
    parts = [
        FORMAT_HEAD,
        A7P.COMMON_RULES,
        A7P._input_block(sc),
        prio_line,
        P72.NEW_METHOD_INSTRUCTIONS["U_user_priority"],
        f"【話者】{speakers}。ユーザー発言を代弁・復唱しない。",
        FORMAT_REMINDER.replace("{speakers}", speakers),
    ]
    return "\n\n".join(parts)


def build_retry_prompt(combined_prompt: str) -> str:
    return combined_prompt + "\n\n" + RETRY_SUFFIX


def _strip_filler(t: str) -> str:
    return re.sub(r"[。！？!?、,.\s\u3000「」『』…]", "", str(t or ""))


def evaluate_output(text: str, mode: str, condition: str, timed_out: bool = False) -> dict:
    """Classify raw assistant text against the frozen strict contract.

    Contract pass = not timed_out, strict parser success, and not filler-only.
    Failure categories are reported separately and never repaired.
    """
    raw = (text or "").strip()
    if timed_out:
        return {"strict_parse": False, "contract_pass": False, "parse_error": "timeout",
                "failure_category": "timeout", "filler_only": False, "lines": [], "line_count": 0,
                "code_fence_present": "```" in raw}
    if not raw:
        return {"strict_parse": False, "contract_pass": False, "parse_error": "empty_output",
                "failure_category": "empty_output", "filler_only": False, "lines": [], "line_count": 0,
                "code_fence_present": False}
    if condition == "baseline":
        parsed = A7P.parse_output(raw, mode)
        lines = parsed.get("lines", [])
        err = parsed.get("error")
        fence = bool(parsed.get("code_fence_present"))
    else:
        # strict line-delimited NDJSON {"s","t"}: exact keys, allowed speaker,
        # non-empty text, <=60 chars, 1..4 lines, no fences/explanations.
        parsed = P72.parse_output(raw, mode, "ndjson")
        lines = parsed.get("lines", [])
        err = parsed.get("error")
        fence = "```" in raw
    strict = bool(parsed.get("strict_parse"))
    filler_only = bool(lines) and all(_strip_filler(x.get("text", "")) in FILLER_TOKENS for x in lines)
    contract_pass = bool(strict and not filler_only)
    if contract_pass:
        cat = None
    elif filler_only:
        cat = "filler_only"
    elif err in ("empty_output",):
        cat = "empty_output"
    elif err and ("JSONDecodeError" in err or "Extra data" in err or "Unterminated" in err):
        cat = "truncated_or_invalid_json"
    elif err and ("meta_or_extra" in err or "keys_mismatch" in err or "schema" in err or "type" in err
                  or "invalid_speaker" in err or "empty_text" in err or "too_long" in err
                  or "too_many" in err or "format" in err or "top_keys" in err or "not_object" in err
                  or "lines_not_list" in err or "not_list" in err):
        cat = "schema_invalid"
    else:
        cat = "strict_parse_failed"
    return {"strict_parse": strict, "contract_pass": contract_pass, "parse_error": err,
            "failure_category": cat, "filler_only": filler_only, "lines": lines,
            "line_count": len(lines), "code_fence_present": fence}

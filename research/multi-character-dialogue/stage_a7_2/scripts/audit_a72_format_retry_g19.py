#!/usr/bin/env python3
"""G19 CPU-only bounded audit of Stage A7.2 format and retry experiments.

This script performs no model generation, no network access, no GPU work and no
paid API calls. It re-parses and re-aggregates already committed raw JSONL rows,
checks provenance hashes/prompts/token accounting, and records two concrete
metric/claim issues discovered by the audit. Read-only primary artifacts.
"""
from __future__ import annotations

import hashlib
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESEARCH_ROOT = ROOT.parent
STAGE_A7 = RESEARCH_ROOT / "stage_a7"
sys.path.insert(0, str(HERE))

import a72_core as C
import analyze_formats_a72 as FMT_ANALYZER
import prompts_a72 as P

OUT_PATH = ROOT / "results" / "g19_cpu_retry_format_retry_audit.json"

# Read-only inputs, relative to research/multi-character-dialogue.
INPUT_PATHS = [
    "TOKEN_USAGE_LEDGER.json",
    "stage_a7/data/deepseek_raw.jsonl",
    "stage_a7/data/scenarios_a7.jsonl",
    "stage_a7_2/data/deepseek_formats.jsonl",
    "stage_a7_2/data/deepseek_formats_meta.json",
    "stage_a7_2/data/deepseek_retry_h.jsonl",
    "stage_a7_2/data/deepseek_retry_h_meta.json",
    "stage_a7_2/data/scenarios_a72_format.jsonl",
    "stage_a7_2/data/scenarios_a72_retry.jsonl",
    "stage_a7_2/results/format_analysis.json",
    "stage_a7_2/results/format_by_format.csv",
    "stage_a7_2/results/retry_analysis.json",
    "stage_a7_2/results/retry_targets.json",
    "stage_a7_2/scripts/a72_core.py",
    "stage_a7_2/scripts/analyze_formats_a72.py",
    "stage_a7_2/scripts/analyze_retry_a72.py",
    "stage_a7_2/scripts/generate_a72.py",
    "stage_a7_2/scripts/prompts_a72.py",
    "stage_a7_2/OUTPUT_STABILITY_REPORT.md",
    "stage_a7_2/RESEARCH_STATE.json",
    "stage_a7_2/FINAL_REPORT.md",
]

RETRY_CONTEXT = {
    "primary_failure_reason": (
        "The primary research agent failed because its turn was stopped after 15 minutes "
        "(15m), before it produced a completed result."
    ),
    "alternative_method": (
        "Do not resume the broad primary run and do not launch new generation, GPU, or "
        "paid-API work. Run a bounded deterministic CPU-only post-hoc audit/replay of the "
        "committed Stage A7.2 format (48 rows) and retry (16 rows) experiments: verify "
        "SHA-256 provenance, reconstruct prompts, re-parse every raw output, re-aggregate "
        "stored metrics/meta/token ledger entries, and scan failed/recovered outputs for "
        "conversation-only contamination."
    ),
    "new_model_generations": 0,
    "gpu_used": False,
    "gpu_cu": 0.0,
    "paid_api_calls": 0,
    "paid_api_usd": 0.0,
    "network_calls": 0,
    "canonical_ledgers_modified": False,
    "deferred_work": [
        "new bounded DeepSeek generation shards",
        "human blind evaluation by >=2 raters",
        "independent Antigravity Neon judge",
        "separately approved direct DeepSeek API TTFT/usage/cache/cost measurement",
        "Android real-device E2E and product-speed verification",
    ],
}

# Explicit deterministic markers for agent/tool/prompt/reasoning contamination.
META_MARKERS = {
    "tool_or_agent_status": [
        "\u30c4\u30fc\u30eb",  # tool
        "\u3084\u3063\u305f\u3053\u3068",  # what was done
        "\u6b8b\u3063\u3066\u3044\u308b",  # what remains
        "\u6b21\u306b\u3084\u308b\u3053\u3068",  # next action
        "\u4f5c\u696d",  # work
        "\u5909\u66f4",  # changes
        "\u30bf\u30b9\u30af",  # task
        "no tools ran",
        "nothing was written",
        "nothing left",
        "what i did",
        "what's left",
        "single text generation",
    ],
    "model_or_prompt_reasoning": [
        "# your model",
        "your model",
        "deepseek v4.1 flash",
        "system prompt",
        "the user message",
        "the user prompt",
        "roleplay/system instruction",
        "let me re-read",
        "let me",
        "wait,",
        "i should",
        "i'll",
        "final:",
        "output json only",
        "\u51fa\u529b\u6307\u793a",  # output instruction
        "\u6700\u7d42\u56de\u7b54\u306e\u307f",  # final answer only
    ],
    "dsml_tool_call_syntax": [
        "\uff5cDSML\uff5c",  # fullwidth-bar DSML delimiter
        "calls>",
        "invoke>",
        "parameter>",
    ],
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest() -> list[dict]:
    out = []
    for rel in INPUT_PATHS:
        p = RESEARCH_ROOT / rel
        out.append({"path": rel, "sha256": sha256_file(p), "bytes": p.stat().st_size})
    return out


def load_rows(path: Path) -> list[dict]:
    return list(C.load_jsonl(path))


def latest_wins(path: Path) -> tuple[dict, int]:
    rows = {}
    raw_lines = 0
    for r in C.load_jsonl(path):
        raw_lines += 1
        key = (r.get("scenario_id"), r.get("method"))
        if key[0] is not None and key[1] is not None:
            rows[key] = r
    return rows, raw_lines


def token_totals(rows: list[dict]) -> dict:
    fields = ["input", "output", "reasoning", "cache_read", "cache_write"]
    sums = {f: sum(int((r.get("tokens") or {}).get(f) or 0) for r in rows) for f in fields}
    sums["total_accounted"] = sum(int((r.get("tokens") or {}).get("total_accounted") or 0) for r in rows)
    return sums


def scan_meta(text: str) -> list[str]:
    low = (text or "").lower()
    hits = []
    for cat, markers in META_MARKERS.items():
        if any(m.lower() in low for m in markers):
            hits.append(cat)
    return sorted(hits)


def wilson_ci(k: int, n: int, z: float = 1.96) -> list[float]:
    if n <= 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [round(center - half, 4), round(center + half, 4)]


def regenerate_format_stored_analysis(scs: dict, rows: list[dict]) -> dict:
    """Independent recomputation of stored raw metrics and stored normalizer logic."""
    out = {}
    for method, fmt in P.FORMAT_PARSE.items():
        sub = [(sid, r) for (sid, m), r in sorted(rows.items()) if m == method]
        items = []
        for sid, r in sub:
            sc = scs[sid]
            raw = r.get("assistant_text") or ""
            parsed = P.parse_output(raw, sc["mode"], fmt)
            strict_raw = bool(parsed.get("strict_parse")) and not bool(r.get("timed_out"))
            norm = FMT_ANALYZER.none_destructive_normalize(raw, fmt)
            if norm is None:
                strict_normalized_stored = False
                strict_normalized_corrected = strict_raw
            else:
                np = P.parse_output(norm, sc["mode"], fmt)
                strict_normalized_stored = bool(np.get("strict_parse")) and not bool(r.get("timed_out"))
                strict_normalized_corrected = strict_normalized_stored
            toks = r.get("tokens") or {}
            items.append({
                "scenario_id": sid,
                "strict_raw": strict_raw,
                "strict_normalized_stored": strict_normalized_stored,
                "strict_normalized_corrected": strict_normalized_corrected,
                "norm_was_none": norm is None,
                "raw_text": raw,
                "parse_error": parsed.get("error") or r.get("parse_error"),
                "line_count": len(parsed.get("lines", [])) if strict_raw else 0,
                "tokens_total": int(toks.get("total_accounted") or 0),
                "tokens_output": int(toks.get("output") or 0),
                "chars": len(raw),
                "wall_ms": r.get("wall_ms"),
                "timed_out": bool(r.get("timed_out")),
            })
        n = len(items)
        raw_ok = [x for x in items if x["strict_raw"]]
        norm_ok = [x for x in items if x["strict_normalized_stored"]]
        corr_ok = [x for x in items if x["strict_normalized_corrected"]]
        valid_lines = sum(x["line_count"] for x in raw_ok)
        toks = [x["tokens_total"] for x in items]
        outs = [x["tokens_output"] for x in items]
        walls = [x["wall_ms"] for x in items if isinstance(x.get("wall_ms"), (int, float))]
        raw_rate = len(raw_ok) / n
        agg = {
            "n": n,
            "raw_strict_rate": round(raw_rate, 4),
            "normalized_strict_rate": round(len(norm_ok) / n, 4),
            "normalization_gain": round(len(norm_ok) / n - raw_rate, 4),
            "mean_lines_raw": round(valid_lines / n, 2),
            "valid_lines_total_raw": valid_lines,
            "tokens_total_mean": round(statistics.mean(toks), 1) if toks else 0,
            "tokens_output_mean": round(statistics.mean(outs), 1) if outs else 0,
            "tokens_per_valid_line_raw": round(sum(toks) / valid_lines, 1) if valid_lines else None,
            "output_tokens_per_valid_line_raw": round(sum(outs) / valid_lines, 1) if valid_lines else None,
            "chars_mean": round(statistics.mean([x["chars"] for x in items]), 1),
            "timeout_rate": round(sum(1 for x in items if x["timed_out"]) / n, 4),
            "empty_output_rate": round(sum(1 for x in items if not x["raw_text"].strip()) / n, 4),
            "parse_error_counts": dict(Counter(x["parse_error"] for x in items if not x["strict_raw"]).most_common()),
            "wall_p50_ms": round(statistics.median(walls), 1) if walls else None,
            "estimated_2try_success_if_independent": round(1 - (1 - raw_rate) ** 2, 4),
        }
        corrected = {
            "raw_strict_rate": round(raw_rate, 4),
            "normalized_strict_rate_corrected": round(len(corr_ok) / n, 4),
            "normalization_gain_corrected": round(len(corr_ok) / n - raw_rate, 4),
            "normalizer_none_rows": sum(1 for x in items if x["norm_was_none"]),
            "normalizer_none_on_raw_strict_rows": sum(1 for x in items if x["norm_was_none"] and x["strict_raw"]),
            "raw_strict_rows_marked_normalized_failure": sum(
                1 for x in items if x["norm_was_none"] and x["strict_raw"] and not x["strict_normalized_stored"]
            ),
            "recovered_rows": [x["scenario_id"] for x in items if x["strict_normalized_stored"] and not x["strict_raw"]],
            "stored_normalized_strict_rate": agg["normalized_strict_rate"],
            "stored_normalization_gain": agg["normalization_gain"],
            "normalization_bug_confirmed": (
                len(norm_ok) != len(corr_ok)
                and any(x["norm_was_none"] and x["strict_raw"] for x in items)
            ),
        }
        out[fmt] = {"raw": agg, "corrected": corrected, "items": items}
    return out


def recompute_retry(targets: list[dict], retry_rows: dict, scs: dict) -> dict:
    rows = []
    success = 0
    tokens = 0
    timeout = 0
    empty = 0
    for t in targets:
        r = retry_rows.get((t["scenario_id"], "H"))
        sc = scs.get(t["scenario_id"])
        if not r or not sc:
            rows.append({**t, "retry_found": False})
            continue
        p = C.canonical_parse(r, sc["mode"])
        ok = p["strict_parse"]
        success += 1 if ok else 0
        tokens += int((r.get("tokens") or {}).get("total_accounted") or 0)
        timeout += 1 if r.get("timed_out") else 0
        empty += 1 if not (r.get("assistant_text") or "").strip() else 0
        rows.append({
            **t,
            "retry_found": True,
            "retry_strict_parse": ok,
            "retry_parse_error": p.get("error") or r.get("parse_error"),
            "retry_timed_out": bool(r.get("timed_out")),
            "retry_line_count": p["line_count"],
            "retry_tokens": int((r.get("tokens") or {}).get("total_accounted") or 0),
            "retry_wall_ms": r.get("wall_ms"),
            "retry_texts": [x["text"] for x in p["lines"]],
            "converted_failure_to_success": bool(ok),
        })
    return {
        "schema": "engawa-a72-retry-analysis-v1",
        "n_targets": len(targets),
        "n_retried_found": sum(1 for x in rows if x.get("retry_found")),
        "success_count": success,
        "success_rate": round(success / max(1, len(targets)), 4),
        "timeouts": timeout,
        "empty_outputs": empty,
        "tokens_spent_on_retry": tokens,
        "converted_rows": [x["scenario_id"] for x in rows if x.get("converted_failure_to_success")],
        "rows": rows,
        "note": "Actual one retry of the same H prompt on 16 previously strict-failed scenarios; T3/OpenCode Go usage, not direct API; retry spend counted in token ledger.",
    }


def build_audit() -> dict:
    manifest = build_manifest()

    # ---------------- format experiment ----------------
    fmt_rows_list = load_rows(ROOT / "data" / "deepseek_formats.jsonl")
    fmt_meta = json.loads((ROOT / "data" / "deepseek_formats_meta.json").read_text(encoding="utf-8"))
    fmt_stored = json.loads((ROOT / "results" / "format_analysis.json").read_text(encoding="utf-8"))
    fmt_scs = C.load_scenarios(str(ROOT / "data" / "scenarios_a72_format.jsonl"))
    fmt_rows = {}
    for r in fmt_rows_list:
        fmt_rows[(r.get("scenario_id"), r.get("method"))] = r

    fmt_reparse_mismatches = []
    fmt_prompt_mismatches = []
    fmt_row_payload_mismatches = []
    for r in fmt_rows_list:
        sid = r["scenario_id"]
        sc = fmt_scs[sid]
        fmt = P.FORMAT_PARSE[r["method"]]
        parsed = P.parse_output(r.get("assistant_text") or "", sc["mode"], fmt)
        strict = bool(parsed.get("strict_parse")) and not bool(r.get("timed_out"))
        if (strict != bool(r.get("strict_parse"))
                or parsed.get("error") != r.get("parse_error")
                or parsed.get("lines", []) != r.get("parsed_lines")
                or len(parsed.get("lines", [])) != r.get("line_count")
                or fmt != r.get("format")):
            fmt_reparse_mismatches.append(sid + "|" + r["method"])
        prompt = P.build_prompt(sc, r["method"])
        ph = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        if len(prompt) != r.get("prompt_chars") or ph != r.get("prompt_sha256"):
            fmt_prompt_mismatches.append(sid + "|" + r["method"])
        if r.get("mode") != sc["mode"] or r.get("genre") != sc["genre"]:
            fmt_row_payload_mismatches.append(sid + "|" + r["method"])

    fmt_meta_mismatches = []
    if fmt_meta.get("rows_total_in_file_unique") != len(fmt_rows_list):
        fmt_meta_mismatches.append("rows_total_in_file_unique")
    if fmt_meta.get("scenarios_total") != len(fmt_scs):
        fmt_meta_mismatches.append("scenarios_total")
    toks = token_totals(fmt_rows_list)
    if fmt_meta.get("tokens_total_this_file") != toks["total_accounted"]:
        fmt_meta_mismatches.append("tokens_total_this_file")
    for k in ["input", "output", "reasoning", "cache_read", "cache_write"]:
        if (fmt_meta.get("tokens_breakdown") or {}).get(k) != toks[k]:
            fmt_meta_mismatches.append("tokens_breakdown." + k)
    for method, stats in (fmt_meta.get("by_method") or {}).items():
        sub = [r for r in fmt_rows_list if r.get("method") == method]
        expected = {
            "n": len(sub),
            "strict": sum(1 for r in sub if r.get("strict_parse")),
            "timeout": sum(1 for r in sub if r.get("timed_out")),
            "lines": sum(int(r.get("line_count") or 0) for r in sub),
            "tokens": sum(int((r.get("tokens") or {}).get("total_accounted") or 0) for r in sub),
            "wall_ms": [r.get("wall_ms") for r in sub],
        }
        for k, v in expected.items():
            if stats.get(k) != v:
                fmt_meta_mismatches.append(f"by_method.{method}.{k}")

    regen = regenerate_format_stored_analysis(fmt_scs, fmt_rows)
    fmt_agg_mismatches = []
    for fmt, entry in regen.items():
        stored = (fmt_stored.get("formats") or {}).get(fmt)
        if stored is None:
            fmt_agg_mismatches.append(fmt + ":missing")
            continue
        for k, v in entry["raw"].items():
            if stored.get(k) != v:
                fmt_agg_mismatches.append(fmt + "." + k)
    if fmt_stored.get("unique_rows") != len(fmt_rows):
        fmt_agg_mismatches.append("unique_rows")
    if fmt_stored.get("rows_total_in_file") != len(fmt_rows_list):
        fmt_agg_mismatches.append("rows_total_in_file")

    # Deterministic contamination scan, applied to every format row.
    fmt_meta_scan = []
    for r in fmt_rows_list:
        hits = scan_meta(r.get("assistant_text") or "")
        if hits:
            fmt_meta_scan.append({
                "scenario_id": r["scenario_id"], "method": r["method"], "format": r.get("format"),
                "strict_parse": bool(r.get("strict_parse")), "timed_out": bool(r.get("timed_out")),
                "empty_output": not (r.get("assistant_text") or "").strip(),
                "normalized_recovered": r["scenario_id"] == "a7_c0095" and r["method"] == "FMT_json_full",
                "text_chars": len(r.get("assistant_text") or ""),
                "meta_markers": hits,
            })
    fmt_nonempty_failures = [r for r in fmt_rows_list if not r.get("strict_parse") and (r.get("assistant_text") or "").strip()]
    fmt_flagged_failure_keys = {(x["scenario_id"], x["method"]) for x in fmt_meta_scan if not x["strict_parse"]}
    fmt_strict_flagged = [x for x in fmt_meta_scan if x["strict_parse"]]
    recovered_row = fmt_rows[("a7_c0095", "FMT_json_full")]
    recovered_scan = scan_meta(recovered_row.get("assistant_text") or "")
    recovered_final_json = FMT_ANALYZER.none_destructive_normalize(recovered_row.get("assistant_text") or "", "json_full")

    fmt_tool_calls = sum(int(r.get("tool_calls") or 0) for r in fmt_rows_list)
    fmt_tool_use_events = sum(1 for r in fmt_rows_list if "tool_use" in (r.get("event_types") or []))

    # ---------------- retry experiment ----------------
    retry_rows_list = load_rows(ROOT / "data" / "deepseek_retry_h.jsonl")
    retry_meta = json.loads((ROOT / "data" / "deepseek_retry_h_meta.json").read_text(encoding="utf-8"))
    retry_targets = json.loads((ROOT / "results" / "retry_targets.json").read_text(encoding="utf-8"))
    retry_stored = json.loads((ROOT / "results" / "retry_analysis.json").read_text(encoding="utf-8"))
    retry_scs = C.load_scenarios(str(ROOT / "data" / "scenarios_a72_retry.jsonl"))
    retry_rows = {}
    for r in retry_rows_list:
        retry_rows[(r.get("scenario_id"), r.get("method"))] = r
    recomputed_retry = recompute_retry(retry_targets, retry_rows, retry_scs)
    retry_analysis_exact_match = recomputed_retry == retry_stored

    retry_reparse_mismatches = []
    retry_prompt_mismatches = []
    retry_prompt_matches_original = 0
    retry_scenario_mismatches = []
    for r in retry_rows_list:
        sid = r["scenario_id"]
        sc = retry_scs[sid]
        p = C.canonical_parse(r, sc["mode"])
        if (p["strict_parse"] != bool(r.get("strict_parse"))
                or p.get("error") != r.get("parse_error")
                or p["lines"] != r.get("parsed_lines")
                or p["line_count"] != r.get("line_count")
                or r.get("format") != "json_full"):
            retry_reparse_mismatches.append(sid)
        prompt = P.build_prompt(sc, "H")
        ph = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        if len(prompt) != r.get("prompt_chars") or ph != r.get("prompt_sha256"):
            retry_prompt_mismatches.append(sid)

    # Compare retry scenarios and original prompt hashes with Stage A7.
    a7_scs = C.load_scenarios(str(STAGE_A7 / "data" / "scenarios_a7.jsonl"))
    a7_rows, a7_raw_lines = latest_wins(STAGE_A7 / "data" / "deepseek_raw.jsonl")
    for sid, sc in retry_scs.items():
        if a7_scs.get(sid) != sc:
            retry_scenario_mismatches.append(sid)
    a7_h = {sid: r for (sid, m), r in a7_rows.items() if m == "H"}
    a7_h_failures = {sid: r for sid, r in a7_h.items() if not r.get("strict_parse")}
    retry_target_errors = []
    for t in retry_targets:
        sid = t["scenario_id"]
        rr = retry_rows.get((sid, "H"))
        orig = a7_h_failures.get(sid)
        if orig is None:
            retry_target_errors.append(sid + ":not_original_H_failure")
            continue
        checks = [
            bool(orig.get("strict_parse")) == bool(t["original_strict_parse"]),
            orig.get("parse_error") == t["original_parse_error"],
            bool(orig.get("timed_out")) == bool(t["original_timed_out"]),
            int((orig.get("tokens") or {}).get("total_accounted") or 0) == t["original_tokens"],
            (not bool((orig.get("assistant_text") or "").strip())) == bool(t["original_empty"]),
            orig.get("prompt_sha256") == (rr.get("prompt_sha256") if rr else None),
        ]
        if not all(checks):
            retry_target_errors.append(sid + ":metadata_mismatch")
        if orig.get("prompt_sha256") == rr.get("prompt_sha256"):
            retry_prompt_matches_original += 1

    retry_meta_mismatches = []
    if retry_meta.get("rows_total_in_file_unique") != len(retry_rows_list):
        retry_meta_mismatches.append("rows_total_in_file_unique")
    if retry_meta.get("scenarios_total") != len(retry_scs):
        retry_meta_mismatches.append("scenarios_total")
    rtoks = token_totals(retry_rows_list)
    if retry_meta.get("tokens_total_this_file") != rtoks["total_accounted"]:
        retry_meta_mismatches.append("tokens_total_this_file")
    for k in ["input", "output", "reasoning", "cache_read", "cache_write"]:
        if (retry_meta.get("tokens_breakdown") or {}).get(k) != rtoks[k]:
            retry_meta_mismatches.append("tokens_breakdown." + k)
    for method, stats in (retry_meta.get("by_method") or {}).items():
        sub = [r for r in retry_rows_list if r.get("method") == method]
        expected = {
            "n": len(sub),
            "strict": sum(1 for r in sub if r.get("strict_parse")),
            "timeout": sum(1 for r in sub if r.get("timed_out")),
            "lines": sum(int(r.get("line_count") or 0) for r in sub),
            "tokens": sum(int((r.get("tokens") or {}).get("total_accounted") or 0) for r in sub),
            "wall_ms": [r.get("wall_ms") for r in sub],
        }
        for k, v in expected.items():
            if stats.get(k) != v:
                retry_meta_mismatches.append(f"by_method.{method}.{k}")

    retry_meta_scan = []
    for r in retry_rows_list:
        hits = scan_meta(r.get("assistant_text") or "")
        if hits:
            retry_meta_scan.append({
                "scenario_id": r["scenario_id"], "method": r["method"],
                "strict_parse": bool(r.get("strict_parse")), "timed_out": bool(r.get("timed_out")),
                "empty_output": not (r.get("assistant_text") or "").strip(),
                "text_chars": len(r.get("assistant_text") or ""),
                "meta_markers": hits,
            })
    retry_nonempty_failures = [r for r in retry_rows_list if not r.get("strict_parse") and (r.get("assistant_text") or "").strip()]
    retry_flagged_failure_keys = {(x["scenario_id"], x["method"]) for x in retry_meta_scan if not x["strict_parse"]}
    retry_strict_flagged = [x for x in retry_meta_scan if x["strict_parse"]]
    retry_tool_calls = sum(int(r.get("tool_calls") or 0) for r in retry_rows_list)
    retry_tool_use_events = sum(1 for r in retry_rows_list if "tool_use" in (r.get("event_types") or []))
    retry_tool_event_rows = [
        {
            "scenario_id": r["scenario_id"], "method": r.get("method"),
            "tool_calls": int(r.get("tool_calls") or 0),
            "event_types": r.get("event_types") or [],
            "strict_parse": bool(r.get("strict_parse")),
            "parse_error": r.get("parse_error"),
            "assistant_text_chars": len(r.get("assistant_text") or ""),
            "wall_ms": r.get("wall_ms"),
            "tokens": r.get("tokens") or {},
            "returncode": r.get("returncode"),
        }
        for r in retry_rows_list
        if int(r.get("tool_calls") or 0) > 0 or "tool_use" in (r.get("event_types") or [])
    ]
    retry_dsml_rows = [x["scenario_id"] for x in retry_meta_scan if "dsml_tool_call_syntax" in x["meta_markers"]]

    # Conversion by original error type and Wilson interval.
    conversion_by_error = {}
    for row in recomputed_retry["rows"]:
        err = row["original_parse_error"]
        bucket = conversion_by_error.setdefault(err, {"n": 0, "success": 0})
        bucket["n"] += 1
        bucket["success"] += 1 if row["retry_strict_parse"] else 0

    # Token ledger verification for these two experiments.
    ledger = json.loads((RESEARCH_ROOT / "TOKEN_USAGE_LEDGER.json").read_text(encoding="utf-8"))
    a72_ledger = (ledger.get("stage_a7_2_deepseek") or {}).get("experiments") or {}
    ledger_mismatches = []
    for name, rows_list, meta in [
        ("deepseek_formats.jsonl", fmt_rows_list, fmt_meta),
        ("deepseek_retry_h.jsonl", retry_rows_list, retry_meta),
    ]:
        entry = a72_ledger.get(name) or {}
        bt = token_totals(rows_list)
        expected = {
            "rows_in_file": len(rows_list),
            "tokens_total": bt["total_accounted"],
            "breakdown": {k: bt[k] for k in ["input", "output", "reasoning", "cache_read", "cache_write"]},
        }
        for k, v in expected.items():
            if entry.get(k) != v:
                ledger_mismatches.append(name + "." + k)
        if entry.get("tokens_total") != meta.get("tokens_total_this_file"):
            ledger_mismatches.append(name + ".meta_tokens_total_this_file")

    # Total format/retry row summary.
    fmt_raw_strict = sum(1 for r in fmt_rows_list if r.get("strict_parse"))
    fmt_corrected_norm = sum(
        1 for r in fmt_rows_list
        if regen[P.FORMAT_PARSE[r["method"]]]["items"]
        and next(
            x for x in regen[P.FORMAT_PARSE[r["method"]]]["items"]
            if x["scenario_id"] == r["scenario_id"]
        )["strict_normalized_corrected"]
    )
    fmt_stored_norm = sum(int((fmt_stored.get("formats") or {})[fmt].get("n", 0) * (fmt_stored.get("formats") or {})[fmt].get("normalized_strict_rate", 0)) for fmt in regen)

    retry_success = recomputed_retry["success_count"]
    retry_n = recomputed_retry["n_targets"]

    checks = {
        "format_reparse_matches_stored_48_of_48": not fmt_reparse_mismatches,
        "format_prompt_reconstruction_matches_48_of_48": not fmt_prompt_mismatches,
        "format_mode_genre_matches_scenarios_48_of_48": not fmt_row_payload_mismatches,
        "format_meta_matches_rows": not fmt_meta_mismatches,
        "format_raw_aggregates_match_stored": not fmt_agg_mismatches,
        "format_normalization_bug_reproduced": all(v["corrected"]["normalization_bug_confirmed"] for k, v in regen.items() if k in {"ndjson", "pipe", "quote", "stream_end"}),
        "retry_analysis_exactly_recomputed": retry_analysis_exact_match,
        "retry_reparse_matches_stored_16_of_16": not retry_reparse_mismatches,
        "retry_targets_are_original_H_failures_16_of_16": not retry_target_errors,
        "retry_scenarios_identical_to_A7_16_of_16": not retry_scenario_mismatches,
        "retry_prompt_hash_matches_original_H_16_of_16": retry_prompt_matches_original == len(retry_rows_list) and not retry_prompt_mismatches,
        "retry_meta_matches_rows": not retry_meta_mismatches,
        "token_ledger_entries_match_format_and_retry_rows": not ledger_mismatches,
        "format_rows_tool_calls_and_tool_use_events_all_zero": (fmt_tool_calls == 0 and fmt_tool_use_events == 0),
        "retry_tool_use_row_detected_and_matches_stored": (retry_tool_calls == 1 and retry_tool_use_events == 1 and [x["scenario_id"] for x in retry_tool_event_rows] == ["a7_c0037"]),
    }

    format_table = {}
    for fmt, entry in regen.items():
        c = entry["corrected"]
        format_table[fmt] = {
            "raw_strict_rate": c["raw_strict_rate"],
            "stored_normalized_strict_rate": c["stored_normalized_strict_rate"],
            "corrected_normalized_strict_rate": c["normalized_strict_rate_corrected"],
            "stored_normalization_gain": c["stored_normalization_gain"],
            "corrected_normalization_gain": c["normalization_gain_corrected"],
            "normalizer_none_rows": c["normalizer_none_rows"],
            "normalizer_none_on_raw_strict_rows": c["normalizer_none_on_raw_strict_rows"],
            "raw_strict_rows_marked_normalized_failure": c["raw_strict_rows_marked_normalized_failure"],
            "recovered_rows": c["recovered_rows"],
        }

    findings = [
        {
            "id": "G19-CPU-FMT-RETRY-F1",
            "severity": "high",
            "title": "Normalized format metrics treat 'no wrapper to strip' as parse failure",
            "detail": (
                "analyze_formats_a72.py calls none_destructive_normalize(); for the four line "
                "formats it returns None on every already-clean raw output, and agg/summarize "
                "counts None as strict_normalized=false. Consequently stored format_analysis.json "
                "reports normalized_strict_rate=0.0 and impossible negative normalization gains "
                "(-0.75 / -0.625) for ndjson/pipe/quote/stream_end, dropping 23 raw-strict rows. "
                "The intended identity behavior gives normalized=raw (gain 0) for those four formats; "
                "only json_full gains +0.125 from one recovered row."
            ),
            "evidence": {
                "affected_formats": ["ndjson", "pipe", "quote", "stream_end"],
                "raw_strict_rows_marked_failed_total": sum(v["raw_strict_rows_marked_normalized_failure"] for v in format_table.values()),
                "format_table": format_table,
                "impact_on_raw_ranking": "none: raw strict rates and 99.5% target failures are unchanged",
            },
            "recommended_action": (
                "Fix none_destructive_normalize/treat None as unchanged raw output; regenerate "
                "format_analysis.json, format_by_format.csv, and the report table."
            ),
        },
        {
            "id": "G19-CPU-FMT-RETRY-F2",
            "severity": "high",
            "title": "Conversation-only contamination appears in failed and normalized-recovered outputs",
            "detail": (
                "All 7 non-empty format failures and all 3 non-empty retry failures contain explicit "
                "agent/tool/prompt/reasoning meta markers, while 0 raw-strict-success rows do. "
                "The single normalization-recovered row (a7_c0095 FMT_json_full) is a 2,433-char "
                "`# Your Model` reasoning dump with system-prompt discussion, not clean dialogue. "
                "Two failed retry rows (a7_c0072, a7_c0080) contain DSML tool-call syntax "
                "without any recorded tool_use event in those rows, showing textual leakage; "
                "separately a7_c0037 records an actual tool_use event (finding F3). "
                "Strict parse alone therefore does not measure the G19 conversation-only "
                "cleanliness requirement; normalized 35/48 includes one contaminated recovered row."
            ),
            "evidence": {
                "format_nonempty_failures": len(fmt_nonempty_failures),
                "format_nonempty_failures_with_meta_markers": len(fmt_flagged_failure_keys),
                "format_strict_successes_with_meta_markers": len(fmt_strict_flagged),
                "format_meta_scan_rows": fmt_meta_scan,
                "recovered_row": {
                    "scenario_id": "a7_c0095",
                    "method": "FMT_json_full",
                    "raw_chars": len(recovered_row.get("assistant_text") or ""),
                    "raw_parse_error": recovered_row.get("parse_error"),
                    "output_tokens": int((recovered_row.get("tokens") or {}).get("output") or 0),
                    "wall_ms": recovered_row.get("wall_ms"),
                    "meta_markers": recovered_scan,
                    "extracted_json_chars": len(recovered_final_json or ""),
                },
                "retry_nonempty_failures": len(retry_nonempty_failures),
                "retry_nonempty_failures_with_meta_markers": len(retry_flagged_failure_keys),
                "retry_strict_successes_with_meta_markers": len(retry_strict_flagged),
                "retry_dsml_tool_call_rows": retry_dsml_rows,
                "retry_meta_scan_rows": retry_meta_scan,
                "tool_calls_and_tool_use_events": {"format": [fmt_tool_calls, fmt_tool_use_events], "retry": [retry_tool_calls, retry_tool_use_events]},
            },
            "recommended_action": (
                "Add an explicit meta/tool/CoT-contamination check to format/retry evaluators; "
                "do not count prose-embedded JSON dumps as clean conversation-only successes; "
                "report parse success and cleanliness success separately."
            ),
        },
        {
            "id": "G19-CPU-FMT-RETRY-F3",
            "severity": "high",
            "title": "One retry row records an actual tool_use event despite tools-disabled config",
            "detail": (
                "Retry row a7_c0037 (H, duo, empty_output) has tool_calls=1 and event_types "
                "['step_start','tool_use','step_finish'] with returncode=0 and empty assistant_text. "
                "generate_a72.py's isolated worker config sets all tools false and steps=1, so this "
                "contradicts a purely conversation-only, tool-free session assumption. The record "
                "does not show which tool was invoked or any resulting action; no repository/file "
                "effect can be inferred from this row alone. Format rows contain 0 tool_calls and "
                "0 tool_use events. Any row with tool_use should be excluded/flagged in G19 purity "
                "counts and the harness config/event semantics should be investigated."
            ),
            "evidence": {
                "tool_calls": retry_tool_calls,
                "tool_use_event_rows": retry_tool_use_events,
                "rows": retry_tool_event_rows,
                "format_tool_calls": fmt_tool_calls,
                "format_tool_use_events": fmt_tool_use_events,
            },
            "recommended_action": (
                "Audit OpenCode worker event logs/agent config for a7_c0037, exclude tool_use rows "
                "from conversation-only analysis, and add an automatic zero-tool_use provenance gate."
            ),
        },
        {
            "id": "G19-CPU-FMT-RETRY-F4",
            "severity": "medium",
            "title": "Retry result is a bounded parse-recovery signal, not a representative reliability estimate",
            "detail": (
                "The 16 retry targets are a valid subset of the 34 strict-failed Stage A7 method-H "
                "rows (47.1%); their selection rule/randomization is not documented. The verified "
                "result is 7/16 parse recoveries (43.75%, Wilson 95% CI 23.1%-66.8%): 3/7 empty-output "
                "failures, 3/8 JSONDecodeError failures, and 1/1 too-many-lines failure. Successes "
                "have no semantic/screen-grounding/human evaluation, so this cannot establish 99.5% "
                "reliability or generalize to all 34 H failures. All 16 prompts/scenarios are "
                "confirmed identical to the original H run."
            ),
            "evidence": {
                "H_failures_in_A7_raw": len(a7_h_failures),
                "retry_targets": len(retry_targets),
                "target_share_of_H_failures": round(len(retry_targets) / len(a7_h_failures), 4),
                "target_original_error_counts": dict(Counter(t["original_parse_error"] for t in retry_targets)),
                "success_count": retry_success,
                "success_rate": recomputed_retry["success_rate"],
                "wilson_95_ci": wilson_ci(retry_success, retry_n),
                "conversion_by_original_error": conversion_by_error,
                "retry_tokens_spent": recomputed_retry["tokens_spent_on_retry"],
            },
            "recommended_action": (
                "Record deterministic/random target-selection rules and report confidence intervals; "
                "add semantic/human checks before treating retry recoveries as quality successes."
            ),
        },
    ]

    audit = {
        "schema": "engawa-g19-cpu-retry-format-retry-audit-v1",
        "goal_id": "G19",
        "date_jst": "2026-12-23",
        "model": "opencode-go/deepseek-v4.1-flash",
        "mode": "bounded_cpu_only_post_hoc_audit_replay",
        "retry_context": RETRY_CONTEXT,
        "g19_status": {
            "status": "RESEARCHING",
            "achieved_claim": False,
            "why_not_achieved": (
                "No human blind evaluation, no independent Antigravity judge, no direct DeepSeek "
                "API TTFT/usage/cache/cost measurement (0 calls/$0), no Android real-device E2E, "
                "and no verified 2-3s product speed; this audit adds no generation or validation."
            ),
        },
        "input_manifest": manifest,
        "input_manifest_sha256": hashlib.sha256(
            json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest(),
        "mechanical_checks": checks,
        "all_mechanical_checks_passed": all(checks.values()),
        "format_experiment": {
            "rows_in_file": len(fmt_rows_list),
            "unique_rows": len(fmt_rows),
            "scenarios": len(fmt_scs),
            "raw_strict_successes": fmt_raw_strict,
            "raw_strict_rate": round(fmt_raw_strict / len(fmt_rows_list), 4),
            "raw_strict_failures": len(fmt_rows_list) - fmt_raw_strict,
            "empty_failure_rows": sum(1 for r in fmt_rows_list if not (r.get("assistant_text") or "").strip()),
            "stored_normalized_strict_successes": int(round(fmt_stored_norm)),
            "corrected_normalized_strict_successes": fmt_corrected_norm,
            "corrected_normalized_strict_rate": round(fmt_corrected_norm / len(fmt_rows_list), 4),
            "formats": format_table,
            "reparse_mismatches": fmt_reparse_mismatches,
            "prompt_mismatches": fmt_prompt_mismatches,
            "meta_mismatches": fmt_meta_mismatches,
            "aggregate_mismatches": fmt_agg_mismatches,
            "token_totals": toks,
            "meta_scan_rows": fmt_meta_scan,
        },
        "retry_experiment": {
            "rows_in_file": len(retry_rows_list),
            "unique_rows": len(retry_rows),
            "scenarios": len(retry_scs),
            "targets": len(retry_targets),
            "target_original_error_counts": dict(Counter(t["original_parse_error"] for t in retry_targets)),
            "n_retried_found": recomputed_retry["n_retried_found"],
            "success_count": retry_success,
            "success_rate": recomputed_retry["success_rate"],
            "wilson_95_ci": wilson_ci(retry_success, retry_n),
            "converted_rows": recomputed_retry["converted_rows"],
            "timeouts": recomputed_retry["timeouts"],
            "empty_outputs": recomputed_retry["empty_outputs"],
            "tokens_spent_on_retry": recomputed_retry["tokens_spent_on_retry"],
            "conversion_by_original_error": conversion_by_error,
            "a7_raw_lines": a7_raw_lines,
            "a7_H_unique": len(a7_h),
            "a7_H_failures": len(a7_h_failures),
            "target_share_of_H_failures": round(len(retry_targets) / len(a7_h_failures), 4),
            "target_errors": retry_target_errors,
            "scenario_mismatches": retry_scenario_mismatches,
            "prompt_hash_matches_original_H": retry_prompt_matches_original,
            "reparse_mismatches": retry_reparse_mismatches,
            "prompt_mismatches": retry_prompt_mismatches,
            "meta_mismatches": retry_meta_mismatches,
            "analysis_exact_match": retry_analysis_exact_match,
            "token_totals": rtoks,
            "meta_scan_rows": retry_meta_scan,
            "dsml_tool_call_rows": retry_dsml_rows,
            "tool_calls": retry_tool_calls,
            "tool_use_events": retry_tool_use_events,
            "tool_event_rows": retry_tool_event_rows,
        },
        "token_ledger_mismatches": ledger_mismatches,
        "findings": findings,
        "limits": [
            "Contamination flags are deterministic marker diagnostics, not human semantic adjudication.",
            "Format naturalness, dialogue quality, screen grounding and user-response quality are out of scope for this parse/accounting audit.",
            "Retry parse recoveries are syntactic only and have no semantic/quality assessment.",
            "T3/OpenCode wall times include agent/server overhead and are not direct API latency or product speed.",
            "No primary source or canonical ledger was modified; only new audit/report/test artifacts are added.",
        ],
    }
    return audit


def main() -> int:
    audit = build_audit()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {
        "out": str(OUT_PATH.relative_to(RESEARCH_ROOT)),
        "all_mechanical_checks_passed": audit["all_mechanical_checks_passed"],
        "findings": [f["id"] for f in audit["findings"]],
        "format_raw_strict": audit["format_experiment"]["raw_strict_successes"],
        "format_corrected_normalized": audit["format_experiment"]["corrected_normalized_strict_successes"],
        "retry_success": audit["retry_experiment"]["success_count"],
        "retry_targets": audit["retry_experiment"]["targets"],
        "g19_achieved_claim": audit["g19_status"]["achieved_claim"],
    }
    print("G19_FORMAT_RETRY_AUDIT_DONE", json.dumps(summary, ensure_ascii=False))
    return 0 if audit["all_mechanical_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

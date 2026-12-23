#!/usr/bin/env python3
"""Stage A7.2 Phase 3: actual DeepSeek output-format stability comparison."""
from __future__ import annotations
import csv
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
import a72_core as C
import prompts_a72 as P

OUT = ROOT / "results"


def none_destructive_normalize(raw, fmt):
    """Conservative wrapper normalization only: strip code fences/outer blank
    lines/leading prose around a complete exact payload. Never repairs malformed,
    truncated or schema-invalid payload content."""
    s = (raw or "").strip()
    if not s:
        return None
    candidates = [s]
    # strip single fenced block when content inside is complete
    m = re.fullmatch(r"```[a-zA-Z0-9_-]*\s*\n(.*?)\n```", s, flags=re.S)
    if m:
        candidates.append(m.group(1).strip())
    # leading/trailing prose around JSON object for json formats
    if fmt in ("json_full", "json_compact"):
        for m in re.finditer(r"\{", s):
            dec = json.JSONDecoder()
            try:
                obj, end = dec.raw_decode(s[m.start():])
                if isinstance(obj, dict):
                    candidates.append(json.dumps(obj, ensure_ascii=False))
                    break
            except Exception:
                continue
    for cand in candidates:
        if cand == s:
            continue
        return cand
    return None


def parse_fmt(text, mode, fmt):
    return P.parse_output(text, mode, fmt)


def summarize_results(rows, scs, method_fmt):
    items = []
    for (sid, method), r in sorted(rows.items()):
        sc = scs.get(sid)
        if not sc:
            continue
        fmt = method_fmt.get(method, r.get("format") or "json_full")
        raw = r.get("assistant_text") or ""
        p = parse_fmt(raw, sc["mode"], fmt)
        strict = bool(p.get("strict_parse")) and not bool(r.get("timed_out"))
        norm = none_destructive_normalize(raw, fmt)
        norm_parse = parse_fmt(norm, sc["mode"], fmt) if norm is not None else {"strict_parse": False, "lines": []}
        norm_ok = bool(norm_parse.get("strict_parse")) and not bool(r.get("timed_out"))
        lines = p.get("lines", []) if strict else []
        toks = r.get("tokens") or {}
        items.append({
            "scenario_id": sid, "method": method, "fmt": fmt, "mode": sc["mode"], "genre": sc["genre"],
            "strict_raw": strict, "strict_normalized": norm_ok, "parse_error": p.get("error") or r.get("parse_error"),
            "timed_out": bool(r.get("timed_out")), "line_count": len(lines),
            "texts": [x["text"] for x in lines], "raw_text": raw[:500],
            "tokens_total": int(toks.get("total_accounted") or 0), "tokens_input": int(toks.get("input") or 0),
            "tokens_output": int(toks.get("output") or 0), "tokens_reasoning": int(toks.get("reasoning") or 0),
            "chars": len(raw), "wall_ms": r.get("wall_ms"),
        })
    return items


def agg(items):
    n = len(items)
    if not n:
        return {"n": 0}
    raw_ok = [x for x in items if x["strict_raw"]]
    norm_ok = [x for x in items if x["strict_normalized"]]
    toks = [x["tokens_total"] for x in items]
    outputs = [x["tokens_output"] for x in items]
    valid_lines = sum(x["line_count"] for x in raw_ok)
    norm_valid_lines = sum(len(parse_fmt(C.JsonRawDummy if False else x["raw_text"], "duo", x["fmt"]).get("lines", [])) for x in [])  # placeholder not used
    walls = [x["wall_ms"] for x in items if isinstance(x.get("wall_ms"), (int, float))]
    raw_rate = len(raw_ok) / n
    norm_rate = len(norm_ok) / n
    return {
        "n": n,
        "raw_strict_rate": round(raw_rate, 4),
        "normalized_strict_rate": round(norm_rate, 4),
        "normalization_gain": round(norm_rate - raw_rate, 4),
        "mean_lines_raw": round(valid_lines / n, 2),
        "valid_lines_total_raw": valid_lines,
        "tokens_total_mean": round(statistics.mean(toks), 1) if toks else 0,
        "tokens_output_mean": round(statistics.mean(outputs), 1) if outputs else 0,
        "tokens_per_valid_line_raw": round(sum(toks) / valid_lines, 1) if valid_lines else None,
        "output_tokens_per_valid_line_raw": round(sum(outputs) / valid_lines, 1) if valid_lines else None,
        "chars_mean": round(statistics.mean([x["chars"] for x in items]), 1),
        "timeout_rate": round(sum(1 for x in items if x["timed_out"]) / n, 4),
        "empty_output_rate": round(sum(1 for x in items if not x["raw_text"].strip()) / n, 4),
        "parse_error_counts": dict(Counter(x["parse_error"] for x in items if not x["strict_raw"]).most_common()),
        "wall_p50_ms": C.A7P and round(statistics.median(walls), 1) if walls else None,
        "estimated_2try_success_if_independent": round(1 - (1 - raw_rate) ** 2, 4),
    }


FORMAT_STREAMABILITY = {
    "json_full": {"line_streamable_raw": False, "note": "single JSON object requires complete object/array or incremental JSON parser; first line cannot be emitted from raw strict parser until full JSON"},
    "json_compact": {"line_streamable_raw": False, "note": "single compact JSON object; same limitation as JSON full"},
    "ndjson": {"line_streamable_raw": True, "note": "newline-delimited objects can be parsed/displayed per complete line"},
    "pipe": {"line_streamable_raw": True, "note": "each newline is a complete speaker|text utterance"},
    "quote": {"line_streamable_raw": True, "note": "each newline is a complete speaker「text」 utterance"},
    "stream_end": {"line_streamable_raw": True, "note": "line-streamable with explicit END marker; incomplete tail is not displayed"},
}


def main():
    scs = C.load_scenarios(str(ROOT / "data" / "scenarios_a72_format.jsonl"))
    fp = ROOT / "data" / "deepseek_formats.jsonl"
    rows = {}
    raw_count = 0
    for r in C.load_jsonl(fp):
        raw_count += 1
        if r.get("scenario_id") and r.get("method"):
            rows[(r["scenario_id"], r["method"])] = r
    method_fmt = {m: P.FORMAT_PARSE[m] for m in P.FORMAT_PARSE}
    items = summarize_results(rows, scs, method_fmt)
    by_fmt = {}
    for m, fmt in method_fmt.items():
        sub = [x for x in items if x["method"] == m]
        if sub:
            by_fmt[fmt] = agg(sub)
    # also per scene sanity
    result = {
        "schema": "engawa-a72-format-stability-v1",
        "rows_file": str(fp), "rows_total_in_file": raw_count, "unique_rows": len(rows),
        "formats": by_fmt,
        "format_streamability": FORMAT_STREAMABILITY,
        "method_prompt_base": "Stage A7 G dynamic multi-utterance instructions + format-only differences; actual DeepSeek OpenCode Go isolated sessions",
        "note": "Strict parsers are format-specific and fail-closed; conservative normalization only strips code fences/outer prose around an exact complete payload; malformed/truncated content is never repaired. Japanese naturalness is evaluated separately; punctuation omission on short quips is not counted as format failure.",
    }
    # 99.5% target view
    target = {}
    for fmt, a in by_fmt.items():
        p = a["raw_strict_rate"]
        target[fmt] = {"raw_strict_rate": p, "met_99_5_raw": p >= 0.995,
                       "estimated_success_after_2_retries_independent": round(1 - (1 - p) ** 2, 4),
                       "met_99_5_after_2_retries_estimate": (1 - (1 - p) ** 2) >= 0.995}
    result["target_99_5_check"] = target
    (OUT / "format_analysis.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with open(OUT / "format_by_format.csv", "w", encoding="utf-8", newline="") as f:
        cols = ["format", "n", "raw_strict_rate", "normalized_strict_rate", "normalization_gain", "mean_lines_raw",
                "tokens_total_mean", "tokens_output_mean", "output_tokens_per_valid_line_raw", "tokens_per_valid_line_raw",
                "timeout_rate", "empty_output_rate", "wall_p50_ms", "estimated_2try_success_if_independent", "line_streamable_raw", "note"]
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for fmt, a in by_fmt.items():
            row = {"format": fmt, **{k: a.get(k) for k in cols[1:-2]},
                   "line_streamable_raw": FORMAT_STREAMABILITY.get(fmt, {}).get("line_streamable_raw"),
                   "note": FORMAT_STREAMABILITY.get(fmt, {}).get("note")}
            w.writerow(row)
    print("A72_FORMAT_ANALYSIS_DONE", json.dumps({"unique_rows": len(rows), "by_format": {k: {"n": v["n"], "raw": v["raw_strict_rate"], "norm": v["normalized_strict_rate"], "lines": v["mean_lines_raw"], "tok_out": v["tokens_output_mean"], "tok_per_line": v["output_tokens_per_valid_line_raw"]} for k, v in by_fmt.items()}}, ensure_ascii=False))


if __name__ == "__main__":
    main()

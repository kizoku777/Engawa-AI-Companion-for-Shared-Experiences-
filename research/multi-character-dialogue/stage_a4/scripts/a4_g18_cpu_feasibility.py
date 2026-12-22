#!/usr/bin/env python3
"""A4-G18-CPU-FEASIBILITY-001: CPU-only G18 latency feasibility audit.

This is the fallback retry after the primary G18 research agent timed out
(turn stopped after 15m).  It performs NO model inference, NO GPU work, NO
network access and NO paid API calls.  It uses:

- the read-only A4-E1 T4 measured teacher records (72 records, 23,364 output
  tokens, 1692.1 s wall -> 13.81 tok/s baseline),
- local-only Qwen tokenizers (Qwen3-8B and Qwen2.5-0.5B-Instruct) to count
  prompt/output/format-wrapper tokens,
- the existing A4 latency core scenarios, strict streaming formats, and
  display scheduler.

The result is a deterministic lower-bound feasibility analysis: it projects
decode-only latency at the measured baseline and computes required throughput
to meet G18 targets.  It is explicitly NOT real GPU latency evidence and can
never achieve G18.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import sys
from pathlib import Path
from statistics import mean
from typing import Any

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH = STAGE_A4.parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C  # noqa: E402

PREREG_PATH = STAGE_A4 / "results" / "g18_cpu_feasibility_prereg.json"
TEACHER_PATH = STAGE_A4 / "data" / "e1_teacher.jsonl"
TEACHER_SUMMARY_PATH = STAGE_A4 / "data" / "e1_teacher.summary.json"
DEFAULT_OUT = STAGE_A4 / "results" / "g18_cpu_feasibility_results.json"

FORMATS = ("json_min", "ndjson", "custom")
MODES = ("single", "duo")
N_UTTERANCES = (2, 3, 4)
CAPS = (24, 48, 64, 96, 128)
PROFILES = ("short", "medium", "long")
SIM_RATES = (13.81, 30.0, 50.0, 100.0)
BASELINE_TPS = 13.81
TARGET_FULL_MS = 3000.0
TARGET_STRETCH_MS = 2000.0
TARGET_FIRST_MS = 1000.0
TOKENIZER_IDS = ("Qwen/Qwen3-8B", "Qwen/Qwen2.5-0.5B-Instruct")

UTTERANCE_PROFILES: dict[str, list[str]] = {
    "short": [
        "足場が崩れた！",
        "下が危ないよ！",
        "急いで戻ろう。",
        "今がチャンスだ！",
    ],
    "medium": [
        "足場が崩れた、早く戻ろう！",
        "下の階はもう危ないみたい。",
        "今のうちに急いで逃げよう。",
        "画面の揺れがまだ続いてる。",
    ],
    "long": [
        "足場が崩れ始めたから、今すぐ安全な場所まで戻ろう！",
        "下の階はもう危ないから、早くここから逃げよう！",
        "画面の揺れがまだ続いてる、急いで安全な場所へ！",
        "今のうちに落ち着いて、安全なルートを探そう！",
    ],
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_sha256(obj: Any) -> str:
    data = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_tokenizers() -> dict[str, Any]:
    """Load tokenizers strictly from the local Hugging Face cache."""
    from transformers import AutoTokenizer

    cache_root = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
    out: dict[str, Any] = {}
    for model_id in TOKENIZER_IDS:
        folder = "models--" + model_id.replace("/", "--")
        snapshots = sorted((cache_root / folder / "snapshots").glob("*"))
        snapshot = next((p for p in snapshots if (p / "tokenizer.json").exists()), None)
        if snapshot is None:
            raise FileNotFoundError(f"local tokenizer snapshot not found for {model_id} under {cache_root}")
        tok = AutoTokenizer.from_pretrained(str(snapshot), local_files_only=True)
        out[model_id] = {
            "tokenizer": tok,
            "snapshot": snapshot.name,
            "vocab_size": int(len(tok)),
        }
    return out


def count_tokens(tok: Any, text: str) -> int:
    return len(tok.encode(text, add_special_tokens=False))


def format_output(utterances: list[tuple[str, str]], fmt: str) -> tuple[str, str]:
    """Return (full_output_text, prefix_through_first_event_close)."""
    if fmt == "json_min":
        objects = [json.dumps({"s": sp, "t": tx}, ensure_ascii=False, separators=(",", ":")) for sp, tx in utterances]
        full = '{"e":[' + ",".join(objects) + "]}"
        first_prefix = '{"e":[' + objects[0]
        return full, first_prefix
    if fmt == "ndjson":
        lines = [json.dumps({"s": sp, "t": tx}, ensure_ascii=False, separators=(",", ":")) for sp, tx in utterances]
        return "\n".join(lines), lines[0]
    if fmt == "custom":
        lines = [f"{sp}|{tx}" for sp, tx in utterances]
        return "\n".join(lines), lines[0]
    raise ValueError(f"unknown format: {fmt}")


def prefix_through_event(utterances: list[tuple[str, str]], fmt: str, k: int) -> str:
    """Streaming prefix ending at the closing token of event k (1-based)."""
    part = utterances[:k]
    if fmt == "json_min":
        objects = [json.dumps({"s": sp, "t": tx}, ensure_ascii=False, separators=(",", ":")) for sp, tx in part]
        return '{"e":[' + ",".join(objects)
    if fmt == "ndjson":
        lines = [json.dumps({"s": sp, "t": tx}, ensure_ascii=False, separators=(",", ":")) for sp, tx in part]
        return "\n".join(lines)
    if fmt == "custom":
        return "\n".join(f"{sp}|{tx}" for sp, tx in part)
    raise ValueError(f"unknown format: {fmt}")


def sample_utterances(profile: str, n: int, mode: str) -> list[tuple[str, str]]:
    lines = UTTERANCE_PROFILES[profile]
    out: list[tuple[str, str]] = []
    for i in range(n):
        speaker = "A" if mode == "single" else ("A" if i % 2 == 0 else "B")
        text = lines[i % len(lines)]
        if len(text) > 25:
            raise AssertionError(f"utterance exceeds 25 chars: {len(text)} {text}")
        out.append((speaker, text))
    return out


def prompt_tokens(tok: Any, scenario: dict[str, Any], mode: str, fmt: str, n: int) -> int:
    sc = C.scenario_for_mode(scenario, mode)
    sys_text, user_text = C.build_prompt(sc, fmt, n)
    try:
        rendered = tok.apply_chat_template(
            [{"role": "system", "content": sys_text}, {"role": "user", "content": user_text}],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
    except TypeError:
        rendered = tok.apply_chat_template(
            [{"role": "system", "content": sys_text}, {"role": "user", "content": user_text}],
            tokenize=False,
            add_generation_prompt=True,
        )
    return count_tokens(tok, rendered)


def agg_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    totals = [r["output_tokens"] for r in rows]
    firsts = [r["first_event_tokens"] for r in rows]
    prompts = [r["prompt_tokens"] for r in rows]
    return {
        "n": len(rows),
        "output_tokens_mean": round(mean(totals), 3) if totals else None,
        "output_tokens_p50": C.percentile(totals, 50),
        "output_tokens_p95": C.percentile(totals, 95),
        "output_tokens_min": min(totals) if totals else None,
        "output_tokens_max": max(totals) if totals else None,
        "first_event_tokens_mean": round(mean(firsts), 3) if firsts else None,
        "first_event_tokens_p50": C.percentile(firsts, 50),
        "first_event_tokens_p95": C.percentile(firsts, 95),
        "prompt_tokens_mean": round(mean(prompts), 3) if prompts else None,
        "prompt_tokens_p50": C.percentile(prompts, 50),
        "prompt_tokens_p95": C.percentile(prompts, 95),
    }


def analyze_e1() -> dict[str, Any]:
    rows = [json.loads(line) for line in TEACHER_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    summary = read_json(TEACHER_SUMMARY_PATH)
    total_tokens = sum(int(r["tokens_out"]) for r in rows)
    total_in = sum(int(r["tokens_in"]) for r in rows)
    record_seconds = sum(float(r["seconds"]) for r in rows)
    official_seconds = float(summary["total_seconds"])
    baseline_tps = total_tokens / official_seconds
    record_tps = total_tokens / record_seconds
    token_vals = [int(r["tokens_out"]) for r in rows]
    projected_ms = [t / baseline_tps * 1000.0 for t in token_vals]
    caps_out: dict[str, Any] = {}
    for cap in CAPS:
        capped_ms = [min(t, cap) / baseline_tps * 1000.0 for t in token_vals]
        caps_out[str(cap)] = {
            "cap_tokens": cap,
            "decode_only_floor_ms": round(cap / baseline_tps * 1000.0, 2),
            "truncates_actual_e1_output_rate": round(sum(1 for t in token_vals if t > cap) / len(token_vals), 4),
            "projected_capped_ms_p50": round(C.percentile(capped_ms, 50), 2),
            "projected_capped_ms_p95": round(C.percentile(capped_ms, 95), 2),
        }
    methods: dict[str, Any] = {}
    for method in sorted({r["method"] for r in rows}):
        sub = [r for r in rows if r["method"] == method]
        t = [int(r["tokens_out"]) for r in sub]
        methods[method] = {
            "records": len(sub),
            "tokens_in": sum(int(r["tokens_in"]) for r in sub),
            "tokens_out": sum(t),
            "record_seconds": round(sum(float(r["seconds"]) for r in sub), 3),
            "tokens_out_p50": C.percentile(t, 50),
            "tokens_out_p95": C.percentile(t, 95),
            "projected_decode_only_ms_p50": round(C.percentile(t, 50) / baseline_tps * 1000.0, 2),
            "projected_decode_only_ms_p95": round(C.percentile(t, 95) / baseline_tps * 1000.0, 2),
        }
    return {
        "records": len(rows),
        "tokens_in": total_in,
        "tokens_out": total_tokens,
        "record_seconds_sum": round(record_seconds, 3),
        "official_total_seconds": official_seconds,
        "baseline_tok_per_sec": round(baseline_tps, 4),
        "record_seconds_based_tok_per_sec": round(record_tps, 4),
        "tokens_out_p50": C.percentile(token_vals, 50),
        "tokens_out_p95": C.percentile(token_vals, 95),
        "tokens_out_min": min(token_vals),
        "tokens_out_max": max(token_vals),
        "projected_decode_only_ms_p50": round(C.percentile(projected_ms, 50), 2),
        "projected_decode_only_ms_p95": round(C.percentile(projected_ms, 95), 2),
        "projected_decode_only_ms_min": round(min(projected_ms), 2),
        "projected_under_3000ms_rate": round(sum(1 for ms in projected_ms if ms <= TARGET_FULL_MS) / len(projected_ms), 4),
        "projected_under_2000ms_rate": round(sum(1 for ms in projected_ms if ms <= TARGET_STRETCH_MS) / len(projected_ms), 4),
        "tokens_over_41_count": sum(1 for t in token_vals if t > 41),
        "max_tokens_in_3000ms_at_baseline": int(math.floor(baseline_tps * 3.0)),
        "max_tokens_in_1000ms_at_baseline": int(math.floor(baseline_tps * 1.0)),
        "by_method": methods,
        "caps_at_baseline": caps_out,
        "note": "Projected times are decode-only lower bounds at measured A4-E1 T4 average; prefill/client/parse/display are excluded, so real latency is higher.",
    }


def build_token_matrix(tokenizers: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    prompt_stats: dict[str, Any] = {}
    for tok_id, info in tokenizers.items():
        tok = info["tokenizer"]
        prompts_by_key: dict[tuple[str, str, str, int], int] = {}
        for scenario in C.SCENARIOS:
            for mode in MODES:
                for fmt in FORMATS:
                    for n in N_UTTERANCES:
                        prompts_by_key[(scenario["id"], mode, fmt, n)] = prompt_tokens(tok, scenario, mode, fmt, n)
        pvals = list(prompts_by_key.values())
        prompt_stats[tok_id] = {
            "snapshot": info["snapshot"],
            "vocab_size": info["vocab_size"],
            "prompt_tokens_p50": C.percentile(pvals, 50),
            "prompt_tokens_p95": C.percentile(pvals, 95),
            "prompt_tokens_min": min(pvals),
            "prompt_tokens_max": max(pvals),
        }
        for scenario in C.SCENARIOS:
            for mode in MODES:
                for fmt in FORMATS:
                    for n in N_UTTERANCES:
                        for profile in PROFILES:
                            utts = sample_utterances(profile, n, mode)
                            full, first_prefix = format_output(utts, fmt)
                            rows.append({
                                "tokenizer": tok_id,
                                "scenario_id": scenario["id"],
                                "mode": mode,
                                "format": fmt,
                                "n_utterances": n,
                                "profile": profile,
                                "prompt_tokens": prompts_by_key[(scenario["id"], mode, fmt, n)],
                                "output_tokens": count_tokens(tok, full),
                                "first_event_tokens": count_tokens(tok, first_prefix),
                            })
    return rows, prompt_stats


def summarize_matrix(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_tok_fmt: dict[str, Any] = {}
    by_tok_fmt_profile_n: dict[str, Any] = {}
    for tok_id in TOKENIZER_IDS:
        for fmt in FORMATS:
            sub = [r for r in rows if r["tokenizer"] == tok_id and r["format"] == fmt]
            by_tok_fmt[f"{tok_id}|{fmt}"] = agg_rows(sub)
            for profile in PROFILES:
                for n in N_UTTERANCES:
                    sub2 = [r for r in sub if r["profile"] == profile and r["n_utterances"] == n]
                    by_tok_fmt_profile_n[f"{tok_id}|{fmt}|{profile}|n{n}"] = agg_rows(sub2)

    # Format ordering check: custom < ndjson < json_min for every matched group.
    order_groups: dict[str, Any] = {}
    violations: list[str] = []
    for tok_id in TOKENIZER_IDS:
        for profile in PROFILES:
            for n in N_UTTERANCES:
                key = f"{tok_id}|{profile}|n{n}"
                means = {}
                for fmt in FORMATS:
                    sub = [r for r in rows if r["tokenizer"] == tok_id and r["format"] == fmt
                           and r["profile"] == profile and r["n_utterances"] == n]
                    means[fmt] = round(mean(r["output_tokens"] for r in sub), 4)
                ok = means["custom"] < means["ndjson"] < means["json_min"]
                order_groups[key] = {"mean_output_tokens": means, "custom_lt_ndjson_lt_json_min": ok}
                if not ok:
                    violations.append(key)

    # Cap fit / truncation analysis.
    cap_analysis: dict[str, Any] = {}
    for tok_id in TOKENIZER_IDS:
        for fmt in FORMATS:
            sub = [r for r in rows if r["tokenizer"] == tok_id and r["format"] == fmt]
            for cap in CAPS:
                fits = [r for r in sub if r["output_tokens"] <= cap]
                ms = [r["output_tokens"] / BASELINE_TPS * 1000.0 for r in fits]
                cap_analysis[f"{tok_id}|{fmt}|cap{cap}"] = {
                    "n": len(sub),
                    "fits_cap_count": len(fits),
                    "fits_cap_rate": round(len(fits) / len(sub), 4),
                    "truncation_failure_rate": round(1.0 - len(fits) / len(sub), 4),
                    "fits_decode_only_ms_p50": round(C.percentile(ms, 50), 2) if ms else None,
                    "fits_decode_only_ms_p95": round(C.percentile(ms, 95), 2) if ms else None,
                    "fits_under_3000ms_rate": round(sum(1 for x in ms if x <= TARGET_FULL_MS) / len(fits), 4) if fits else None,
                }

    # Required throughput to hit G18 targets (decode-only lower bound).
    req_rows: list[dict[str, Any]] = []
    for tok_id in TOKENIZER_IDS:
        for fmt in FORMATS:
            for profile in PROFILES:
                for n in N_UTTERANCES:
                    sub = [r for r in rows if r["tokenizer"] == tok_id and r["format"] == fmt
                           and r["profile"] == profile and r["n_utterances"] == n]
                    p95_out = C.percentile([r["output_tokens"] for r in sub], 95)
                    p50_first = C.percentile([r["first_event_tokens"] for r in sub], 50)
                    req_full = p95_out / (TARGET_FULL_MS / 1000.0)
                    req_first = p50_first / (TARGET_FIRST_MS / 1000.0)
                    req_rows.append({
                        "tokenizer": tok_id,
                        "format": fmt,
                        "profile": profile,
                        "n_utterances": n,
                        "output_tokens_p95": p95_out,
                        "first_event_tokens_p50": p50_first,
                        "required_tok_per_sec_full_p95_3s": round(req_full, 2),
                        "required_speedup_vs_13_81_full_p95_3s": round(req_full / BASELINE_TPS, 2),
                        "required_tok_per_sec_first_p50_1s": round(req_first, 2),
                        "required_speedup_vs_13_81_first_p50_1s": round(req_first / BASELINE_TPS, 2),
                    })
    req_by_key = {f"{r['tokenizer']}|{r['format']}|{r['profile']}|n{r['n_utterances']}": r for r in req_rows}
    req_summary = {
        "n_configs": len(req_rows),
        "required_full_p95_tok_per_sec_min": min(r["required_tok_per_sec_full_p95_3s"] for r in req_rows),
        "required_full_p95_tok_per_sec_p50": C.percentile([r["required_tok_per_sec_full_p95_3s"] for r in req_rows], 50),
        "required_full_p95_tok_per_sec_max": max(r["required_tok_per_sec_full_p95_3s"] for r in req_rows),
        "required_full_speedup_min": min(r["required_speedup_vs_13_81_full_p95_3s"] for r in req_rows),
        "required_full_speedup_p50": C.percentile([r["required_speedup_vs_13_81_full_p95_3s"] for r in req_rows], 50),
        "required_full_speedup_max": max(r["required_speedup_vs_13_81_full_p95_3s"] for r in req_rows),
        "required_first_p50_tok_per_sec_min": min(r["required_tok_per_sec_first_p50_1s"] for r in req_rows),
        "required_first_p50_tok_per_sec_p50": C.percentile([r["required_tok_per_sec_first_p50_1s"] for r in req_rows], 50),
        "required_first_p50_tok_per_sec_max": max(r["required_tok_per_sec_first_p50_1s"] for r in req_rows),
    }
    return {
        "by_tokenizer_format": by_tok_fmt,
        "by_tokenizer_format_profile_n": by_tok_fmt_profile_n,
        "format_order_check": {
            "custom_lt_ndjson_lt_json_min_all_groups": len(violations) == 0,
            "violations": violations,
            "groups": order_groups,
        },
        "cap_analysis": cap_analysis,
        "required_throughput_by_config": req_by_key,
        "required_throughput_summary": req_summary,
    }


def simulate_display_pacing(tokenizers: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    scenario = C.SCENARIOS[0]
    fmt = "custom"
    mode = "duo"
    profile = "medium"
    for tok_id, info in tokenizers.items():
        tok = info["tokenizer"]
        for n in N_UTTERANCES:
            utts = sample_utterances(profile, n, mode)
            events = [{"speaker": sp, "text": tx, "meaningful": True, "complete": True} for sp, tx in utts]
            arrival_tokens = [count_tokens(tok, prefix_through_event(utts, fmt, k)) for k in range(1, n + 1)]
            for rate in SIM_RATES:
                arrivals_ms = [t / rate * 1000.0 for t in arrival_tokens]
                sched = C.schedule_display(events, arrivals_ms, scenario.get("screen"), scenario.get("history"))
                key = f"{tok_id}|n{n}|rate{rate:g}"
                out[key] = {
                    "n_utterances": n,
                    "rate_tok_per_sec": rate,
                    "arrival_tokens_cumulative": arrival_tokens,
                    "arrival_ms": [round(x, 2) for x in arrivals_ms],
                    "display_times_ms": sched["display_times_ms"],
                    "display_gaps_actual_ms": sched["display_gaps_actual_ms"],
                    "display_gaps_target_ms": sched["display_gaps_target_ms"],
                    "gap_within_target_rate": sched["gap_within_target_rate"],
                    "first_display_ms": sched["first_display_ms"],
                    "last_display_start_ms": sched["last_display_start_ms"],
                }
    return out


def build_results() -> dict[str, Any]:
    prereg = read_json(PREREG_PATH)
    teacher_sha = sha256_file(TEACHER_PATH)
    summary_sha = sha256_file(TEACHER_SUMMARY_PATH)
    tokenizers = load_tokenizers()
    e1 = analyze_e1()
    rows, prompt_stats = build_token_matrix(tokenizers)
    matrix_summary = summarize_matrix(rows)
    display = simulate_display_pacing(tokenizers)

    baseline_capacity_ok = (
        e1["max_tokens_in_3000ms_at_baseline"] == 41
        and e1["max_tokens_in_1000ms_at_baseline"] == 13
    )
    e1_infeasible_ok = (
        e1["tokens_over_41_count"] == e1["records"]
        and e1["projected_under_3000ms_rate"] == 0.0
        and e1["projected_decode_only_ms_p50"] > 20000.0
        and e1["projected_decode_only_ms_p95"] > 30000.0
    )
    pacing_ok = True
    for tok_id in TOKENIZER_IDS:
        for n in N_UTTERANCES:
            base = display[f"{tok_id}|n{n}|rate13.81"]["gap_within_target_rate"]
            fast = display[f"{tok_id}|n{n}|rate100"]["gap_within_target_rate"]
            if base != 0.0 or fast != 1.0:
                pacing_ok = False

    predictions = {
        "P1_provenance": {
            "passed": teacher_sha == prereg["data_sources"]["e1_teacher_jsonl"]["sha256"]
            and summary_sha == prereg["data_sources"]["e1_teacher_summary_json"]["sha256"]
            and e1["records"] == 72 and e1["tokens_out"] == 23364
            and abs(e1["official_total_seconds"] - 1692.1) < 1e-6
            and abs(e1["baseline_tok_per_sec"] - 13.81) < 0.01,
            "actual": {"teacher_sha256": teacher_sha, "summary_sha256": summary_sha,
                       "records": e1["records"], "tokens_out": e1["tokens_out"],
                       "baseline_tok_per_sec": e1["baseline_tok_per_sec"]},
        },
        "P2_determinism": {
            "passed": None,
            "note": "Checked by running build_results() twice in main and by test_g18_cpu_feasibility.py.",
        },
        "P3_format_order": {
            "passed": matrix_summary["format_order_check"]["custom_lt_ndjson_lt_json_min_all_groups"],
            "violations": matrix_summary["format_order_check"]["violations"],
        },
        "P4_baseline_capacity": {
            "passed": baseline_capacity_ok,
            "actual": {"max_tokens_in_3000ms": e1["max_tokens_in_3000ms_at_baseline"],
                       "max_tokens_in_1000ms": e1["max_tokens_in_1000ms_at_baseline"]},
        },
        "P5_e1_infeasible_at_baseline": {
            "passed": e1_infeasible_ok,
            "actual": {"tokens_over_41_count": e1["tokens_over_41_count"],
                       "projected_under_3000ms_rate": e1["projected_under_3000ms_rate"],
                       "projected_decode_only_ms_p50": e1["projected_decode_only_ms_p50"],
                       "projected_decode_only_ms_p95": e1["projected_decode_only_ms_p95"]},
        },
        "P6_required_throughput": {
            "passed": matrix_summary["required_throughput_summary"]["n_configs"] > 0,
            "summary": matrix_summary["required_throughput_summary"],
        },
        "P7_display_pacing": {
            "passed": pacing_ok,
            "baseline_gap_rates": {f"{tok_id}|n{n}": display[f"{tok_id}|n{n}|rate13.81"]["gap_within_target_rate"]
                                   for tok_id in TOKENIZER_IDS for n in N_UTTERANCES},
            "rate100_gap_rates": {f"{tok_id}|n{n}": display[f"{tok_id}|n{n}|rate100"]["gap_within_target_rate"]
                                  for tok_id in TOKENIZER_IDS for n in N_UTTERANCES},
        },
    }

    base: dict[str, Any] = {
        "schema": "g18_cpu_feasibility_results_v1",
        "experiment_id": "A4-G18-CPU-FEASIBILITY-001",
        "goal_id": "G18",
        "achievedClaim": False,
        "research_evidence": False,
        "evidence_kind": "cpu_tokenizer_and_measured_throughput_feasibility_not_gpu_latency_evidence",
        "gpuUsed": False,
        "gpuSession": "none (CPU-only retry; no GPU/Colab/network/paid API calls)",
        "paid_api_usd": 0.0,
        "model_inference_used": False,
        "primary_failure": prereg["primary_failure"],
        "alternative_method": prereg["alternative_method"],
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "transformers": __import__("transformers").__version__,
            "tokenizers_local_only": True,
        },
        "prereg_path": "stage_a4/results/g18_cpu_feasibility_prereg.json",
        "prereg_sha256": sha256_file(PREREG_PATH),
        "data_provenance": {
            "e1_teacher_jsonl_sha256": teacher_sha,
            "e1_teacher_summary_json_sha256": summary_sha,
            "teacher_path": "stage_a4/data/e1_teacher.jsonl",
        },
        "baseline": {
            "source": "A4-E1 T4 Qwen3-8B 4bit measured teacher run",
            "tok_per_sec": e1["baseline_tok_per_sec"],
            "target_full_p95_ms": TARGET_FULL_MS,
            "target_stretch_p95_ms": TARGET_STRETCH_MS,
            "target_first_p50_ms": TARGET_FIRST_MS,
            "display_gap_ms": [150, 600],
        },
        "e1_measured_projection": e1,
        "tokenizer_prompt_stats": prompt_stats,
        "token_matrix_summary": matrix_summary,
        "display_pacing_simulation": display,
        "predictions": predictions,
        "unresolved": [
            "No real OSS model GPU run: G18 first meaningful P50 <=1s, full generation P95 <=3s, interrupt <=100ms and quality/human gates are not measured.",
            "Projected times are decode-only lower bounds at A4-E1 T4 average (13.81 tok/s) and exclude prefill/client/parse/display overhead.",
            "Tokenizer counts use local Qwen3-8B and Qwen2.5-0.5B-Instruct tokenizers on synthetic concise Japanese utterances, not live model outputs.",
            "Primary failure reason: agent turn stopped after 15m; primary CPU smoke on Qwen2.5-0.5B-Instruct also failed (prefill 11.85-13.19s > 8s timeout, 0 tokens).",
        ],
        "nextIdea": "When an owned GPU is available, run the staged A4-LAT-GPU-SCREEN-001 micro-screen with caps 24/48 first and lightweight Qwen3-1.7B/Qwen2.5-1.5B 4bit streaming, plus prefix KV cache; compare measured decode tok/s against the required-throughput table before any 150-request sweep. Do not spend GPU on CPU-infeasible broad sweeps.",
    }
    return base


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    # Build twice in-process to prove deterministic output.
    r1 = build_results()
    r2 = build_results()
    h1 = canonical_sha256(r1)
    h2 = canonical_sha256(r2)
    if h1 != h2:
        raise SystemExit(f"non-deterministic results: {h1} != {h2}")
    r1["determinism"] = {
        "two_in_process_runs_identical": True,
        "base_canonical_sha256": h1,
    }
    r1["predictions"]["P2_determinism"] = {
        "passed": True,
        "base_canonical_sha256": h1,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(r1, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print("G18_CPU_FEASIBILITY_DONE", json.dumps({
        "out": str(out_path),
        "sha256": canonical_sha256(r1),
        "baseline_tok_per_sec": r1["e1_measured_projection"]["baseline_tok_per_sec"],
        "predictions": {k: v.get("passed") for k, v in r1["predictions"].items()},
        "achievedClaim": r1["achievedClaim"],
        "gpuUsed": r1["gpuUsed"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

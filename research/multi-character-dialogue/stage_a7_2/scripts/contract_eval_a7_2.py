#!/usr/bin/env python3
"""Stage A7.2 metric-contract evaluator (A7-CONTRACT-001).

Read-only over the frozen Stage A7 raw JSONL/scenarios (stage_a7/). This script
recomputes the 920 latest-wins rows with the corrected split contract:

  * explicit per-attempt primary outcome enum:
      strict_success, parse_failure, timeout, empty_output,
      contamination/meta_leak, hit_cap, other
  * intended_silence is counted ONLY when explicitly declared/validated
    (never inferred from zero parsed lines)
  * all-attempt denominators and strict-conditional denominators reported side by side
  * raw-text leak/meta diagnostic is deterministic heuristic, NOT human-adjudicated

CPU-only, standard-library-only, no network/API/model/GPU calls.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A7_2 = HERE.parent
STAGE_A7 = STAGE_A7_2.parent / "stage_a7"
sys.path.insert(0, str(STAGE_A7 / "scripts"))
import evaluate_a7 as base_eval  # noqa: E402

PRIMARY_OUTCOMES = [
    "strict_success",
    "parse_failure",
    "timeout",
    "empty_output",
    "contamination/meta_leak",
    "hit_cap",
    "other",
]

SUB_OUTCOMES = [
    "strict_success",
    "timeout_empty",
    "timeout_nonempty",
    "empty_output",
    "schema_rejection",
    "system_prompt_leak",
    "tool_dsml_leak",
    "meta_or_dev_prose",
    "code_fence_wrapped_json",
    "prefixed_or_wrapped_json",
    "malformed_or_non_json",
    "hit_cap_explicit",
    "other",
]

SCHEMA_PARSE_ERRORS = {
    "line_0_invalid_speaker:'ユキ'",
    "top_keys_mismatch:['dialogue']",
    "too_many_lines:5",
}
SCHEMA_PARSE_ERROR_PREFIXES = (
    "line_",
    "top_keys_mismatch",
    "too_many_lines",
    "lines_not_list",
    "not_object",
)
SYSTEM_PROMPT_PATTERN = re.compile(
    r"#\s*Your Model|#\s*Code Mode|Provider ID: opencode-go|"
    r"DeepSeek V4\.1 Flash 1214|#\s*翻訳|あなたは日本語の自然な会話"
)
META_OR_DEV_PATTERN = re.compile(
    r"やったこと|残っていること|次にやること|次にやるべき|ツールは|ツールが|ツール実行|"
    r"ツール呼び出し|ツールを使|ツール未使用|呼ぶ必要のない|作業状況|状況報告|進捗報告|"
    r"作業報告|完了済み|実施済み|実施したこと|残り|引き継ぎ|サマリー|出力形式|JSONのみ|"
    r"JSONをそのまま|JSON形式|以下の通り|以下が最終|参考として|最後のステップ|最後の段階|"
    r"No tools? (?:were|was|ran)|no tool calls|What I did|What I have done|What's left|Left:|"
    r"I did not|I didn't|I couldn't|I need to output|I should output|Let me craft|Wait,|Hmm,|"
    r"Ready to output|Here (?:is|are)|Output JSON|Return only|as follows|#\s*出力|#\s*指令|"
    r"#5 T2|Source: `system`|noJSON|by the way|step limit|last step|tools won't run|"
    r"tools will not run",
    re.I,
)
HIT_CAP_FINISH_REASONS = {"length", "max_tokens", "max_output_tokens", "cap", "hit_cap"}
EXPLICIT_SILENCE_KEYS = ("intended_silence", "explicit_silence", "silence_declared")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def embedded_lines_json(text: str):
    """Return the first embedded JSON object with a list-valued 'lines' key."""
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text):
        try:
            obj, _end = decoder.raw_decode(text[match.start():])
        except Exception:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("lines"), list):
            return obj
    return None


def has_explicit_hit_cap(row: dict) -> bool:
    if row.get("hit_cap") is True or row.get("truncated") is True:
        return True
    finish = str(row.get("finish_reason") or row.get("stop_reason") or "").lower()
    if finish in HIT_CAP_FINISH_REASONS:
        return True
    if row.get("cap_hit") is True:
        return True
    return False


def classify_attempt(row: dict) -> tuple[str, str]:
    """Return (primary_outcome, sub_outcome) for one raw attempt row."""
    if has_explicit_hit_cap(row):
        return "hit_cap", "hit_cap_explicit"
    text = str(row.get("assistant_text") or "")
    stripped = text.strip()
    timed_out = bool(row.get("timed_out"))
    strict_parse = bool(row.get("strict_parse"))
    if timed_out:
        return "timeout", ("timeout_empty" if not stripped else "timeout_nonempty")
    if strict_parse:
        return "strict_success", "strict_success"
    if not stripped:
        return "empty_output", "empty_output"
    if SYSTEM_PROMPT_PATTERN.search(text):
        return "contamination/meta_leak", "system_prompt_leak"
    if "DSML" in text:
        return "contamination/meta_leak", "tool_dsml_leak"
    if META_OR_DEV_PATTERN.search(text):
        return "contamination/meta_leak", "meta_or_dev_prose"
    parse_error = str(row.get("parse_error") or "")
    if parse_error in SCHEMA_PARSE_ERRORS or any(parse_error.startswith(p) for p in SCHEMA_PARSE_ERROR_PREFIXES):
        return "parse_failure", "schema_rejection"
    if embedded_lines_json(text) is not None:
        if "```" in text:
            return "parse_failure", "code_fence_wrapped_json"
        return "parse_failure", "prefixed_or_wrapped_json"
    if parse_error.startswith("json_error") or parse_error.startswith("empty_output"):
        return "parse_failure", "malformed_or_non_json"
    return "other", "other"


def is_explicit_intended_silence(row: dict, base_eval_row: dict, primary_outcome: str) -> bool:
    """Intended silence requires an explicit declaration AND validated strict empty output."""
    declared = any(row.get(k) is True for k in EXPLICIT_SILENCE_KEYS)
    if not declared:
        return False
    if primary_outcome != "strict_success":
        return False
    if not base_eval_row.get("strict_parse") or base_eval_row.get("timeout"):
        return False
    if int(base_eval_row.get("line_count") or 0) != 0:
        return False
    return True


def evaluate_rows(raw_paths, scenarios_path):
    """Evaluate latest-wins rows with the split contract. Returns list of row dicts."""
    scenarios = base_eval.load_scenarios(Path(scenarios_path))
    latest, duplicates = base_eval.load_latest_rows(raw_paths)
    rows = []
    for (sid, method), raw in sorted(latest.items()):
        sc = scenarios.get(sid)
        if sc is None:
            continue
        ev = base_eval.eval_row(raw, sc)
        primary, sub = classify_attempt(raw)
        intended_silence = is_explicit_intended_silence(raw, ev, primary)
        strict_success = primary == "strict_success"
        rows.append({
            "scenario_id": sid,
            "method": method,
            "method_name": raw.get("method_name") or method,
            "mode": sc["mode"],
            "genre": sc["genre"],
            "raw_row": raw,
            "base": ev,
            "attempt_outcome": primary,
            "attempt_suboutcome": sub,
            "strict_success": strict_success,
            "intended_silence": intended_silence,
            "raw_text_contamination_meta_leak": primary == "contamination/meta_leak",
            "has_explicit_hit_cap_indicator": has_explicit_hit_cap(raw),
        })
    return rows, scenarios, duplicates


def rate(rows, key):
    if not rows:
        return None
    return round(sum(1 for r in rows if r.get(key)) / len(rows), 4)


def pct(vals, p):
    vals = sorted(float(v) for v in vals if isinstance(v, (int, float)))
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * (p / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


def aggregate(rows):
    """Aggregate with all-attempt and strict-conditional denominators side by side."""
    n = len(rows)
    if not n:
        return {"n": 0}
    strict = [r for r in rows if r["strict_success"]]
    non_strict = [r for r in rows if not r["strict_success"]]
    outcome_counts = Counter(r["attempt_outcome"] for r in rows)
    sub_counts = Counter(r["attempt_suboutcome"] for r in rows)

    def b(r, k):
        return r["base"].get(k)

    user_all = [r for r in rows if b(r, "user_present")]
    user_strict = [r for r in strict if b(r, "user_present")]
    duo_all = [r for r in rows if b(r, "duo_both_speakers") is not None]
    duo_strict = [r for r in strict if b(r, "duo_both_speakers") is not None]
    scores_all = [b(r, "rule_score_100") or 0 for r in rows]
    scores_strict = [b(r, "rule_score_100") or 0 for r in strict]
    lines_all = [b(r, "line_count") or 0 for r in rows]
    lines_strict = [b(r, "line_count") or 0 for r in strict]
    wall = [b(r, "wall_ms") for r in rows if isinstance(b(r, "wall_ms"), (int, float))]
    tokens_total = sum(int((b(r, "tokens") or {}).get("total_accounted") or 0) for r in rows)
    cache_read = sum(int((b(r, "tokens") or {}).get("cache_read") or 0) for r in rows)
    cache_write = sum(int((b(r, "tokens") or {}).get("cache_write") or 0) for r in rows)
    intended_n = sum(1 for r in rows if r["intended_silence"])

    return {
        "n_all_attempts": n,
        "strict_n": len(strict),
        "non_strict_n": len(non_strict),
        "strict_parse_rate": round(len(strict) / n, 4),
        "strict_parse_rate_conditional": 1.0 if strict else None,
        "intended_silence_n": intended_n,
        "intended_silence_rate_all_attempts": round(intended_n / n, 4),
        "intended_silence_rate_given_strict": round(intended_n / len(strict), 4) if strict else None,
        "attempt_outcome_counts": {k: outcome_counts.get(k, 0) for k in PRIMARY_OUTCOMES},
        "attempt_outcome_rates_all_attempts": {k: round(outcome_counts.get(k, 0) / n, 4) for k in PRIMARY_OUTCOMES},
        "attempt_suboutcome_counts": {k: sub_counts.get(k, 0) for k in SUB_OUTCOMES},
        "raw_text_contamination_meta_leak_rate_all_attempts": round(
            outcome_counts.get("contamination/meta_leak", 0) / n, 4
        ),
        "raw_text_contamination_meta_leak_rate_non_strict": round(
            outcome_counts.get("contamination/meta_leak", 0) / len(non_strict), 4
        ) if non_strict else None,
        # all-attempt quality rates
        "screen_grounded_rate_all_attempts": round(
            sum(1 for r in rows if b(r, "screen_grounded")) / n, 4
        ),
        "user_reply_rate_all_attempts": round(
            sum(1 for r in user_all if b(r, "user_reply")) / len(user_all), 4
        ) if user_all else None,
        "duo_both_speakers_rate_all_attempts": round(
            sum(1 for r in duo_all if b(r, "duo_both_speakers")) / len(duo_all), 4
        ) if duo_all else None,
        "mean_rule_score_100_all_attempts": round(statistics.mean(scores_all), 2),
        "mean_lines_all_attempts": round(statistics.mean(lines_all), 2),
        # strict-conditional quality rates (denominator = strict_success rows)
        "screen_grounded_rate_given_strict": round(
            sum(1 for r in strict if b(r, "screen_grounded")) / len(strict), 4
        ) if strict else None,
        "user_reply_rate_given_strict": round(
            sum(1 for r in user_strict if b(r, "user_reply")) / len(user_strict), 4
        ) if user_strict else None,
        "duo_both_speakers_rate_given_strict": round(
            sum(1 for r in duo_strict if b(r, "duo_both_speakers")) / len(duo_strict), 4
        ) if duo_strict else None,
        "mean_rule_score_100_given_strict": round(statistics.mean(scores_strict), 2) if strict else None,
        "mean_lines_given_strict": round(statistics.mean(lines_strict), 2) if strict else None,
        "all_sentence_end_rate_given_strict": round(
            sum(1 for r in strict if b(r, "all_sentence_end")) / len(strict), 4
        ) if strict else None,
        "parsed_line_meta_leak_rate_given_strict": round(
            sum(1 for r in strict if b(r, "meta_leak")) / len(strict), 4
        ) if strict else None,
        "repeat_flag_rate_given_strict": round(
            sum(1 for r in strict if b(r, "repeat_flag")) / len(strict), 4
        ) if strict else None,
        # token / wall diagnostics (T3/OpenCode wall is NOT direct API latency)
        "wall_p50_ms": pct(wall, 50),
        "wall_p95_ms": pct(wall, 95),
        "tokens_total": int(tokens_total),
        "tokens_mean": round(statistics.mean([(b(r, "tokens") or {}).get("total_accounted") or 0 for r in rows]), 1),
        "cache_read_total": cache_read,
        "cache_write_total": cache_write,
        "lines_per_call_all_attempts": round(statistics.mean(lines_all), 2),
    }


def build_doc(raw_paths=None, scenarios_path=None, stored_metrics_path=None):
    raw_paths = [Path(p) for p in (raw_paths or [
        STAGE_A7 / "data" / "deepseek_raw.jsonl",
        STAGE_A7 / "data" / "deepseek_extension.jsonl",
    ])]
    scenarios_path = Path(scenarios_path or (STAGE_A7 / "data" / "scenarios_a7.jsonl"))
    stored_metrics_path = Path(stored_metrics_path or (STAGE_A7 / "results" / "a7_metrics.json"))
    rows, scenarios, duplicates = evaluate_rows(raw_paths, scenarios_path)
    stored = json.loads(stored_metrics_path.read_text(encoding="utf-8"))

    groups = defaultdict(list)
    for r in rows:
        groups[(r["method"], r["mode"])].append(r)
        groups[(r["method"], "ALL")].append(r)
        groups[("ALL", r["mode"])].append(r)
    by_method = {m: aggregate([r for r in rows if r["method"] == m]) for m in sorted({r["method"] for r in rows})}
    by_method_mode = {f"{m}|{mode}": aggregate(rs) for (m, mode), rs in sorted(groups.items())}
    overall = aggregate(rows)

    # Reproduction check against the frozen Stage A7 stored metrics (base evaluator semantics).
    base_by_method = {m: base_eval.agg([r["base"] for r in rows if r["method"] == m]) for m in by_method}
    recomputed_failures = sum(
        1 for r in rows
        if (
            not r["base"]["strict_parse"]
            or r["base"]["timeout"]
            or r["base"]["repeat_flag"]
            or r["base"]["meta_leak"]
            or (r["base"]["user_present"] and not r["base"]["user_reply"])
            or not r["base"]["screen_grounded"]
            or not r["base"]["all_sentence_end"]
        )
    )
    reproduction = {
        "stored_evaluated_rows": stored.get("evaluated_rows"),
        "recomputed_evaluated_rows": len(rows),
        "stored_duplicates_ignored": stored.get("duplicates_ignored"),
        "recomputed_duplicates_ignored": duplicates,
        "stored_scenarios_total": stored.get("scenarios_total"),
        "recomputed_scenarios_total": len(scenarios),
        "stored_failure_counts": stored.get("failure_counts"),
        "recomputed_failure_counts": recomputed_failures,
        "stored_total_tokens": stored.get("total_tokens"),
        "recomputed_total_tokens": overall["tokens_total"],
        "stored_overall_by_method_matches_recomputed": stored.get("overall_by_method") == base_by_method,
    }
    reproduction["matches"] = bool(
        reproduction["stored_evaluated_rows"] == len(rows)
        and reproduction["stored_duplicates_ignored"] == duplicates
        and reproduction["stored_scenarios_total"] == len(scenarios)
        and reproduction["stored_failure_counts"] == recomputed_failures
        and reproduction["stored_total_tokens"] == overall["tokens_total"]
        and reproduction["stored_overall_by_method_matches_recomputed"]
    )

    # Raw-text deterministic leak/meta diagnostic (NOT human-adjudicated).
    leak_rows = [
        {
            "scenario_id": r["scenario_id"],
            "method": r["method"],
            "mode": r["mode"],
            "genre": r["genre"],
            "attempt_outcome": r["attempt_outcome"],
            "attempt_suboutcome": r["attempt_suboutcome"],
            "parse_error": r["raw_row"].get("parse_error"),
            "raw_text_snippet": str(r["raw_row"].get("assistant_text") or "")[:240],
            "diagnostic_label": "deterministic_regex_structure_heuristic_non_human_adjudicated",
        }
        for r in rows if r["attempt_outcome"] == "contamination/meta_leak"
    ]
    leak_subcounts = Counter(x["attempt_suboutcome"] for x in leak_rows)

    inputs = []
    for p in [*raw_paths, scenarios_path, stored_metrics_path]:
        inputs.append({
            "path": p.as_posix(),
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })

    doc = {
        "schema": "engawa-a7-2-contract-metrics-v1",
        "experiment_id": "A7-CONTRACT-001",
        "goal_id": "G19",
        "note": (
            "Rule/heuristic metrics over frozen Stage A7 OpenCode Go DeepSeek generations; "
            "NOT human evaluation, NOT independent judge, NOT direct DeepSeek API latency/cost. "
            "No new generations, tokens, GPU, or paid API calls were used for this recomputation."
        ),
        "contract": {
            "primary_outcome_enum": PRIMARY_OUTCOMES,
            "sub_outcome_enum": SUB_OUTCOMES,
            "intended_silence_rule": (
                "Counted ONLY when raw row explicitly declares intended_silence/explicit_silence/"
                "silence_declared=true AND outcome is strict_success AND line_count==0. "
                "Zero parsed lines without declaration is never intended silence."
            ),
            "denominators": {
                "all_attempts": "all 920 latest-wins rows",
                "strict_conditional": "only rows with attempt_outcome==strict_success (644)",
            },
            "raw_text_leak_diagnostic": (
                "Deterministic regex/structure heuristic over failed raw assistant_text; "
                "non-human-adjudicated diagnostic, not a quality label."
            ),
            "removed_misleading_fields": [
                "empty_silence_rate (conflated parse/timeout failures with silence)",
                "meta_leak_rate (parsed-lines-only scan hid 82 raw leak/meta rows)",
            ],
        },
        "inputs": inputs,
        "scope": {
            "raw_jsonl_lines_total": len(rows) + duplicates,
            "duplicates_ignored_latest_wins": duplicates,
            "evaluated_rows": len(rows),
            "scenarios": len(scenarios),
            "methods": sorted(by_method),
            "total_tokens_measured_existing": overall["tokens_total"],
        },
        "stored_metrics_reproduction": reproduction,
        "overall": overall,
        "by_method": by_method,
        "by_method_mode": by_method_mode,
        "leak_diagnostic": {
            "total_rows": len(leak_rows),
            "rate_all_attempts": round(len(leak_rows) / len(rows), 4) if rows else None,
            "rate_non_strict": round(len(leak_rows) / max(1, len(rows) - overall["strict_n"]), 4),
            "suboutcome_counts": dict(sorted(leak_subcounts.items())),
            "adjudication": "NON_HUMAN_ADJUDICATED_DETERMINISTIC_DIAGNOSTIC",
            "rows": leak_rows,
        },
        "intended_silence": {
            "explicit_validated_count": overall["intended_silence_n"],
            "strict_zero_line_count": sum(1 for r in rows if r["strict_success"] and (r["base"]["line_count"] or 0) == 0),
            "zero_line_non_strict_count": sum(1 for r in rows if not r["strict_success"] and (r["base"]["line_count"] or 0) == 0),
            "note": "All zero-line rows in Stage A7 are non-strict failures; none declares intended silence.",
        },
        "limitations": [
            "Deterministic rule heuristics only; not human evaluation and not an independent judge.",
            "Raw-text leak/meta classification is a heuristic diagnostic, non-human-adjudicated.",
            "T3/OpenCode wall time includes CLI/agent/session overhead and is NOT direct DeepSeek API latency.",
            "No direct DeepSeek API call, no GPU, no new generation/token spend in this experiment.",
            "Human blind evaluation, independent judge, direct API latency/cost/cache, Android device E2E remain UNVERIFIED.",
        ],
        "decision": {
            "goal_id": "G19",
            "status": "RESEARCHING",
            "achieved": False,
            "achieved_claim": False,
        },
    }
    return doc, rows


def write_outputs(doc, rows, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "a7_2_contract_metrics.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    (out_dir / "a7_2_leak_diagnostic.json").write_text(
        json.dumps({
            "schema": "engawa-a7-2-leak-diagnostic-v1",
            "adjudication": "NON_HUMAN_ADJUDICATED_DETERMINISTIC_DIAGNOSTIC",
            "total_rows": doc["leak_diagnostic"]["total_rows"],
            "rate_all_attempts": doc["leak_diagnostic"]["rate_all_attempts"],
            "rate_non_strict": doc["leak_diagnostic"]["rate_non_strict"],
            "suboutcome_counts": doc["leak_diagnostic"]["suboutcome_counts"],
            "rows": doc["leak_diagnostic"]["rows"],
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    cols = [
        "method", "mode", "n_all_attempts", "strict_n", "strict_parse_rate",
        "intended_silence_n", "intended_silence_rate_all_attempts",
        "contamination_meta_leak_rows", "raw_text_contamination_meta_leak_rate_all_attempts",
        "screen_grounded_rate_all_attempts", "screen_grounded_rate_given_strict",
        "user_reply_rate_all_attempts", "user_reply_rate_given_strict",
        "duo_both_speakers_rate_all_attempts", "duo_both_speakers_rate_given_strict",
        "mean_rule_score_100_all_attempts", "mean_rule_score_100_given_strict",
        "mean_lines_all_attempts", "mean_lines_given_strict",
        "wall_p50_ms", "wall_p95_ms", "tokens_total",
    ]
    rows_out = []
    for key, agg in [("ALL|ALL", doc["overall"])] + list(doc["by_method"].items()):
        if key == "ALL|ALL":
            method, mode = "ALL", "ALL"
        else:
            method, mode = key, "ALL"
        rows_out.append((method, mode, agg))
    for k, agg in doc["by_method_mode"].items():
        if k.endswith("|ALL"):
            continue
        method, mode = k.split("|", 1)
        rows_out.append((method, mode, agg))
    with (out_dir / "a7_2_model_comparison.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for method, mode, agg in rows_out:
            row = {
                "method": method, "mode": mode,
                "n_all_attempts": agg["n_all_attempts"],
                "strict_n": agg["strict_n"],
                "strict_parse_rate": agg["strict_parse_rate"],
                "intended_silence_n": agg["intended_silence_n"],
                "intended_silence_rate_all_attempts": agg["intended_silence_rate_all_attempts"],
                "contamination_meta_leak_rows": agg["attempt_outcome_counts"]["contamination/meta_leak"],
                "raw_text_contamination_meta_leak_rate_all_attempts": agg["raw_text_contamination_meta_leak_rate_all_attempts"],
                "screen_grounded_rate_all_attempts": agg["screen_grounded_rate_all_attempts"],
                "screen_grounded_rate_given_strict": agg["screen_grounded_rate_given_strict"],
                "user_reply_rate_all_attempts": agg["user_reply_rate_all_attempts"],
                "user_reply_rate_given_strict": agg["user_reply_rate_given_strict"],
                "duo_both_speakers_rate_all_attempts": agg["duo_both_speakers_rate_all_attempts"],
                "duo_both_speakers_rate_given_strict": agg["duo_both_speakers_rate_given_strict"],
                "mean_rule_score_100_all_attempts": agg["mean_rule_score_100_all_attempts"],
                "mean_rule_score_100_given_strict": agg["mean_rule_score_100_given_strict"],
                "mean_lines_all_attempts": agg["mean_lines_all_attempts"],
                "mean_lines_given_strict": agg["mean_lines_given_strict"],
                "wall_p50_ms": agg["wall_p50_ms"],
                "wall_p95_ms": agg["wall_p95_ms"],
                "tokens_total": agg["tokens_total"],
            }
            w.writerow(row)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(STAGE_A7_2 / "results"))
    args = ap.parse_args()
    doc, rows = build_doc()
    out_dir = Path(args.out_dir)
    write_outputs(doc, rows, out_dir)
    o = doc["overall"]
    print(json.dumps({
        "evaluated_rows": doc["scope"]["evaluated_rows"],
        "strict_success": o["strict_n"],
        "strict_parse_rate": o["strict_parse_rate"],
        "intended_silence": o["intended_silence_n"],
        "outcomes": o["attempt_outcome_counts"],
        "leak_diagnostic_rows": doc["leak_diagnostic"]["total_rows"],
        "stored_reproduced": doc["stored_metrics_reproduction"]["matches"],
        "out_dir": str(out_dir),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

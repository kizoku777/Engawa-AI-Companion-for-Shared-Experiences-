#!/usr/bin/env python3
"""Stage A7.3 CPU-only retry: metric-contract audit + combined-config feasibility.

Reads committed Stage A7.2 actual DeepSeek generation artifacts read-only,
recomputes a fail-closed attempt-outcome contract and writes deterministic
results under stage_a7_3/results/. Uses no network, model calls, GPU, paid API,
or canonical ledger edits.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
MULTI = STAGE.parent
A72 = MULTI / "stage_a7_2"
OUT = STAGE / "results"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(A72 / "scripts"))

import a72_core as C  # noqa: E402
import a73_metric_contract as M  # noqa: E402
import analyze_formats_a72 as AF  # noqa: E402
import prompts_a72 as P  # noqa: E402

MODEL = "opencode-go/deepseek-v4.1-flash"
MODEL_DISPLAY = "DeepSeek V4.1 Flash 1214"
PRIMARY_FAILURE_REASON = (
    "Primary research agent failed: the agent's turn was stopped because it was not done after 15 minutes."
)
ALTERNATIVE_METHOD = (
    "CPU-only deterministic post-hoc metric-contract audit and combined-configuration ceiling "
    "analysis over committed Stage A7.2 DeepSeek generations; no new generations, GPU, or paid API."
)

EXPERIMENTS = {
    "U_user_priority": {
        "data": "data/deepseek_user_priority.jsonl",
        "scenarios": "data/scenarios_a72_user.jsonl",
        "meta": "data/deepseek_user_priority_meta.json",
    },
    "formats": {
        "data": "data/deepseek_formats.jsonl",
        "scenarios": "data/scenarios_a72_format.jsonl",
        "meta": "data/deepseek_formats_meta.json",
    },
    "single": {
        "data": "data/deepseek_single.jsonl",
        "scenarios": "data/scenarios_a72_single.jsonl",
        "meta": "data/deepseek_single_meta.json",
    },
    "banter": {
        "data": "data/deepseek_banter.jsonl",
        "scenarios": "data/scenarios_a72_banter.jsonl",
        "meta": "data/deepseek_banter_meta.json",
    },
    "retry": {
        "data": "data/deepseek_retry_h.jsonl",
        "scenarios": "data/scenarios_a72_retry.jsonl",
        "meta": "data/deepseek_retry_h_meta.json",
    },
}

EXTRA_INPUTS = [
    A72 / "results" / "retry_targets.json",
    A72 / "results" / "user_response_analysis.json",
    A72 / "results" / "format_analysis.json",
    A72 / "results" / "retry_analysis.json",
]

STOP_ACK_MARKERS = [
    "わかった", "分かった", "了解", "やめる", "止ま", "ごめん", "静か", "休", "大丈夫", "はーい", "はい",
]


def rel_to_multi(path: Path) -> str:
    return path.resolve().relative_to(MULTI.resolve()).as_posix()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def rate(num: int | float, den: int | float) -> float | None:
    if not den:
        return None
    return M.round6(float(num) / float(den))


def parse_embedded_lines(obj: dict, mode: str, fmt: str) -> list[dict]:
    cand = json.dumps(obj, ensure_ascii=False)
    if fmt == "json_full":
        p = C.A7P.parse_output(cand, mode)
    else:
        p = P.parse_output(cand, mode, fmt)
    return p.get("lines", []) if p.get("strict_parse") else []


def build_item(exp_key: str, row: dict, sc: dict) -> dict:
    mode = sc["mode"]
    fmt = row.get("format") or "json_full"
    raw = row.get("assistant_text") or ""
    timed_out = bool(row.get("timed_out"))
    if exp_key == "formats":
        p = P.parse_output(raw, mode, fmt)
        strict = bool(p.get("strict_parse")) and not timed_out
        lines = p.get("lines", []) if strict else []
        error = p.get("error")
    else:
        cp = C.canonical_parse(row, mode)
        strict = bool(cp["strict_parse"])
        lines = cp["lines"] if strict else []
        error = cp.get("error")
    outcome = M.classify_attempt(raw, timed_out, strict, len(lines))
    meta_flag, meta_hits = M.is_raw_meta_heuristic(raw)
    embedded_exact = False
    embedded_scanned = 0
    embedded_obj = None
    embedded_lines: list[dict] = []
    normalized_strict = False
    if exp_key == "formats":
        norm_raw = AF.none_destructive_normalize(raw, fmt)
        if norm_raw is not None and not timed_out:
            np = P.parse_output(norm_raw, mode, fmt)
            normalized_strict = bool(np.get("strict_parse"))
    if outcome == "parse_failed_nonempty":

        def check_obj(obj: dict) -> bool:
            cand = json.dumps(obj, ensure_ascii=False)
            if fmt == "json_full":
                pp = C.A7P.parse_output(cand, mode)
            else:
                pp = P.parse_output(cand, mode, fmt)
            return bool(pp.get("strict_parse"))

        embedded_exact, embedded_scanned, embedded_obj = M.find_embedded_exact_schema(raw, check_obj)
        if embedded_exact and embedded_obj is not None:
            embedded_lines = parse_embedded_lines(embedded_obj, mode, fmt)
    stored_strict = row.get("strict_parse")
    stored_match = None if stored_strict is None else (bool(stored_strict) == strict)
    return {
        "scenario_id": row.get("scenario_id"),
        "method": row.get("method"),
        "fmt": fmt,
        "mode": mode,
        "genre": sc.get("genre"),
        "timed_out": timed_out,
        "strict": strict,
        "lines": lines,
        "line_count": len(lines),
        "outcome": outcome,
        "parse_error": error,
        "parse_error_shape": None if strict else M.parse_error_shape(raw, error, timed_out),
        "raw_chars": len(raw),
        "meta_heuristic": meta_flag,
        "meta_hits": meta_hits,
        "embedded_exact_json": embedded_exact,
        "embedded_scanned": embedded_scanned,
        "embedded_lines": embedded_lines,
        "normalized_strict": normalized_strict,
        "stored_strict_match": stored_match,
        "tokens_total": int((row.get("tokens") or {}).get("total_accounted") or 0),
    }


def summarize_items(items: list[dict]) -> dict:
    n = len(items)
    counts = Counter(it["outcome"] for it in items)
    outcome_counts = {o: counts.get(o, 0) for o in M.ATTEMPT_OUTCOMES}
    strict_n = outcome_counts["strict_nonempty"] + outcome_counts["strict_empty_intended_silence"]
    strict_nonempty = [it for it in items if it["outcome"] == "strict_nonempty"]
    shapes = Counter(it["parse_error_shape"] for it in items if not it["strict"])
    meta_all = sum(1 for it in items if it["meta_heuristic"])
    pf_ne = [it for it in items if it["outcome"] == "parse_failed_nonempty"]
    embedded = [it for it in pf_ne if it["embedded_exact_json"]]
    return {
        "n": n,
        "outcome_counts": outcome_counts,
        "strict_n": strict_n,
        "strict_nonempty_n": outcome_counts["strict_nonempty"],
        "intended_silence_n": outcome_counts["strict_empty_intended_silence"],
        "strict_parse_rate": rate(strict_n, n),
        "strict_nonempty_rate": rate(outcome_counts["strict_nonempty"], n),
        "intended_silence_rate": rate(outcome_counts["strict_empty_intended_silence"], n),
        "parse_failure_rate": rate(n - strict_n, n),
        "empty_output_rate": rate(outcome_counts["empty_output"], n),
        "timeout_rate": rate(outcome_counts["timeout"], n),
        "parse_failed_nonempty_rate": rate(outcome_counts["parse_failed_nonempty"], n),
        "strict_nonempty_mean_lines": M.round6(
            sum(it["line_count"] for it in strict_nonempty) / len(strict_nonempty)
        ) if strict_nonempty else None,
        "parse_failure_shapes": {k: shapes[k] for k in sorted(shapes)},
        "raw_meta_heuristic_n": meta_all,
        "raw_meta_heuristic_rate": rate(meta_all, n),
        "raw_meta_among_parse_failed_nonempty_n": sum(1 for it in pf_ne if it["meta_heuristic"]),
        "embedded_exact_json_n": len(embedded),
        "embedded_exact_json_rate_of_nonempty_parse_failures": rate(len(embedded), len(pf_ne)),
        "stored_strict_field_checked": sum(1 for it in items if it["stored_strict_match"] is not None),
        "stored_strict_field_matches": sum(1 for it in items if it["stored_strict_match"] is True),
        "stored_strict_field_mismatches": sum(1 for it in items if it["stored_strict_match"] is False),
    }


def failure_preview(items: list[dict], limit: int = 8) -> list[dict]:
    out = []
    for it in items:
        if it["strict"]:
            continue
        out.append({
            "scenario_id": it["scenario_id"],
            "method": it["method"],
            "format": it["fmt"],
            "outcome": it["outcome"],
            "parse_error_shape": it["parse_error_shape"],
            "raw_chars": it["raw_chars"],
            "raw_meta_heuristic": it["meta_heuristic"],
            "meta_hits": it["meta_hits"],
            "embedded_exact_json": it["embedded_exact_json"],
        })
        if len(out) >= limit:
            break
    return out


def user_subset(items: list[dict], scs: dict[str, dict]) -> dict:
    n = len(items)
    strict_n = 0
    strict_ref_n = 0
    strict_first_n = 0
    embedded_n = 0
    embedded_ref_n = 0
    embedded_first_n = 0
    stop_n = 0
    stop_strict_n = 0
    stop_ack_n = 0
    for it in items:
        sc = scs[it["scenario_id"]]
        u = sc.get("user_utterance") or ""
        utype = C.classify_user_type(u)
        if it["strict"] and it["lines"]:
            strict_n += 1
            ref = C.assess_user_response(it["lines"], u)
            if ref["responded"]:
                strict_ref_n += 1
            if ref["reply_first_line"]:
                strict_first_n += 1
        if utype == "stop_request":
            stop_n += 1
            if it["strict"]:
                stop_strict_n += 1
                joined = " ".join(x["text"] for x in it["lines"])
                if any(k in joined for k in STOP_ACK_MARKERS):
                    stop_ack_n += 1
        if it["outcome"] == "parse_failed_nonempty" and it["embedded_exact_json"] and it["embedded_lines"]:
            embedded_n += 1
            ref2 = C.assess_user_response(it["embedded_lines"], u)
            if ref2["responded"]:
                embedded_ref_n += 1
            if ref2["reply_first_line"]:
                embedded_first_n += 1
    extracted_n = strict_n + embedded_n
    extracted_ref_n = strict_ref_n + embedded_ref_n
    extracted_first_n = strict_first_n + embedded_first_n
    return {
        "n": n,
        "strict_n": strict_n,
        "strict_parse_rate": rate(strict_n, n),
        "strict_conditional_refined_reply_n": strict_ref_n,
        "strict_conditional_refined_reply_rate": rate(strict_ref_n, strict_n),
        "strict_conditional_refined_first_line_rate": rate(strict_first_n, strict_n),
        "all_attempt_refined_reply_n": strict_ref_n,
        "all_attempt_refined_reply_rate": rate(strict_ref_n, n),
        "embedded_exact_json_n": embedded_n,
        "embedded_exact_json_refined_reply_n": embedded_ref_n,
        "after_nondestructive_extraction_parse_n": extracted_n,
        "after_nondestructive_extraction_parse_rate": rate(extracted_n, n),
        "after_nondestructive_extraction_refined_reply_n": extracted_ref_n,
        "after_nondestructive_extraction_refined_reply_rate": rate(extracted_ref_n, n),
        "after_nondestructive_extraction_conditional_refined_reply_rate": rate(extracted_ref_n, extracted_n),
        "after_nondestructive_extraction_conditional_first_line_rate": rate(extracted_first_n, extracted_n),
        "stop_request_n": stop_n,
        "stop_request_strict_n": stop_strict_n,
        "stop_request_ack_n": stop_ack_n,
    }


def meta_crosscheck(meta_path: Path, rows: list[dict], items: list[dict], n_unique_keys: int) -> dict:
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    sum_total = sum(int((r.get("tokens") or {}).get("total_accounted") or 0) for r in rows)
    fields = ["input", "output", "reasoning", "cache_read", "cache_write"]
    recon_breakdown = {
        f: sum(int((r.get("tokens") or {}).get(f) or 0) for r in rows) for f in fields
    }
    stored_breakdown = {f: int((meta.get("tokens_breakdown") or {}).get(f) or 0) for f in fields}
    stored_total = meta.get("tokens_total_this_file")
    stored_unique = meta.get("rows_total_in_file_unique")
    return {
        "meta_file": rel_to_multi(meta_path),
        "rows_total_in_file_unique": {
            "stored": stored_unique,
            "recomputed": n_unique_keys,
            "match": stored_unique == n_unique_keys,
        },
        "tokens_total_this_file": {
            "stored": stored_total,
            "recomputed": sum_total,
            "match": stored_total == sum_total,
        },
        "tokens_breakdown": {
            "stored": stored_breakdown,
            "recomputed": recon_breakdown,
            "match": stored_breakdown == recon_breakdown,
        },
        "all_match": (
            stored_unique == n_unique_keys
            and stored_total == sum_total
            and stored_breakdown == recon_breakdown
        ),
    }


def add_check(checks: list[dict], name: str, stored, recomputed, digits: int | None = None) -> None:
    ok = False
    if stored is not None and recomputed is not None:
        if digits is not None:
            try:
                ok = round(float(recomputed), digits) == float(stored)
            except (TypeError, ValueError):
                ok = False
        else:
            ok = stored == recomputed
    checks.append({"name": name, "stored": stored, "recomputed": recomputed, "match": bool(ok)})


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    audit_inputs: list[dict] = []
    items_by_exp: dict[str, list[dict]] = {}
    rows_by_exp: dict[str, list[dict]] = {}
    scs_by_exp: dict[str, dict[str, dict]] = {}
    meta_checks: dict[str, dict] = {}

    for exp_key, spec in EXPERIMENTS.items():
        data_path = A72 / spec["data"]
        sc_path = A72 / spec["scenarios"]
        meta_path = A72 / spec["meta"]
        for p in (data_path, sc_path, meta_path):
            audit_inputs.append({
                "path": rel_to_multi(p),
                "bytes": p.stat().st_size,
                "sha256": sha256_file(p),
            })
        rows = C.load_jsonl(data_path)
        scs = C.load_scenarios(str(sc_path))
        rows_by_exp[exp_key] = rows
        scs_by_exp[exp_key] = scs
        items = [build_item(exp_key, r, scs[r["scenario_id"]]) for r in rows]
        items_by_exp[exp_key] = items
        keys = [(r.get("scenario_id"), r.get("method")) for r in rows]
        uniq = len(set(keys))
        meta_checks[exp_key] = meta_crosscheck(meta_path, rows, items, uniq)

    for p in EXTRA_INPUTS:
        audit_inputs.append({
            "path": rel_to_multi(p),
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })

    # ---------------- experiment aggregates ----------------
    experiments_out: dict[str, dict] = {}
    for exp_key, items in items_by_exp.items():
        agg = summarize_items(items)
        agg["failure_preview"] = failure_preview(items)
        agg["unique_keys"] = len({
            (r.get("scenario_id"), r.get("method")) for r in rows_by_exp[exp_key]
        })
        agg["rows_total"] = len(rows_by_exp[exp_key])
        agg["meta_crosscheck"] = meta_checks[exp_key]
        experiments_out[exp_key] = agg

    u_items = items_by_exp["U_user_priority"]
    u_scs = scs_by_exp["U_user_priority"]
    u_quality_all = user_subset(u_items, u_scs)
    a7_scenarios = C.load_scenarios()
    existing52_ids = set(a7_scenarios) & set(u_scs)
    u_p1_items = [
        it for it in u_items
        if it["scenario_id"] in existing52_ids
        and C.PRIORITY_BY_TYPE.get(C.classify_user_type(u_scs[it["scenario_id"]].get("user_utterance") or ""), "P2") == "P1"
    ]
    u_quality_p1 = user_subset(u_p1_items, u_scs)
    experiments_out["U_user_priority"]["quality"] = {
        "all": u_quality_all,
        "P1_existing52": u_quality_p1,
    }

    # format breakdown
    fmt_items = items_by_exp["formats"]
    fmt_scs = scs_by_exp["formats"]
    by_fmt: dict[str, dict] = {}
    for fmt in sorted({it["fmt"] for it in fmt_items}):
        sub = [it for it in fmt_items if it["fmt"] == fmt]
        s = summarize_items(sub)
        norm_ok = [it for it in sub if it["normalized_strict"]]
        s["normalized_strict_n"] = len(norm_ok)
        s["normalized_strict_rate"] = rate(len(norm_ok), len(sub))
        by_fmt[fmt] = s
    experiments_out["formats"]["by_format"] = by_fmt

    # banter breakdown by method
    banter_items = items_by_exp["banter"]
    experiments_out["banter"]["by_method"] = {
        m: summarize_items([it for it in banter_items if it["method"] == m])
        for m in sorted({it["method"] for it in banter_items})
    }

    # retry details
    retry_items = items_by_exp["retry"]
    retry_rows = rows_by_exp["retry"]
    retry_targets = json.loads((A72 / "results" / "retry_targets.json").read_text(encoding="utf-8"))
    retry_recovered = sorted(it["scenario_id"] for it in retry_items if it["strict"])
    retry_tokens = sum(it["tokens_total"] for it in retry_items)
    experiments_out["retry"]["recovered_scenarios"] = retry_recovered
    experiments_out["retry"]["retry_targets_n"] = len(retry_targets)
    experiments_out["retry"]["retry_target_scenarios_match"] = (
        {t["scenario_id"] for t in retry_targets} == {r["scenario_id"] for r in retry_rows}
    )
    experiments_out["retry"]["tokens_spent_on_retry"] = retry_tokens

    # ---------------- stored analysis cross-checks ----------------
    checks: list[dict] = []
    u_stored = json.loads((A72 / "results" / "user_response_analysis.json").read_text(encoding="utf-8"))
    f_stored = json.loads((A72 / "results" / "format_analysis.json").read_text(encoding="utf-8"))
    r_stored = json.loads((A72 / "results" / "retry_analysis.json").read_text(encoding="utf-8"))

    us = u_stored["new_u_overall"]
    add_check(checks, "U.new_u_overall.n", us["n"], u_quality_all["n"])
    add_check(checks, "U.new_u_overall.strict_n", us["strict_n"], u_quality_all["strict_n"])
    add_check(checks, "U.new_u_overall.strict_parse_rate", us["strict_parse_rate"], u_quality_all["strict_parse_rate"], 4)
    add_check(checks, "U.new_u_overall.strict_and_refined_reply_rate", us["strict_and_refined_reply_rate"],
              u_quality_all["all_attempt_refined_reply_rate"], 4)
    add_check(checks, "U.new_u_overall.refined_reply_rate_strict_only", us["refined_reply_rate_strict_only"],
              u_quality_all["strict_conditional_refined_reply_rate"], 4)
    add_check(checks, "U.new_u_stop_ack_count", u_stored["new_u_stop_ack_count"], u_quality_all["stop_request_ack_n"])
    add_check(checks, "U.new_u_stop_n", u_stored["new_u_stop_n"], u_quality_all["stop_request_n"])
    up1s = u_stored["new_u_existing52_p1"]
    add_check(checks, "U.P1.n", up1s["n"], u_quality_p1["n"])
    add_check(checks, "U.P1.strict_parse_rate", up1s["strict_parse_rate"], u_quality_p1["strict_parse_rate"], 4)
    add_check(checks, "U.P1.strict_and_refined_reply_rate", up1s["strict_and_refined_reply_rate"],
              u_quality_p1["all_attempt_refined_reply_rate"], 4)

    add_check(checks, "formats.rows_total_in_file", f_stored["rows_total_in_file"], len(fmt_items))
    add_check(checks, "formats.unique_rows", f_stored["unique_rows"], experiments_out["formats"]["unique_keys"])
    for fmt, stored_fmt in f_stored["formats"].items():
        ours = by_fmt.get(fmt)
        add_check(checks, f"formats.{fmt}.n", stored_fmt["n"], ours["n"] if ours else None)
        add_check(checks, f"formats.{fmt}.raw_strict_rate", stored_fmt["raw_strict_rate"],
                  ours["strict_parse_rate"] if ours else None, 4)
        add_check(checks, f"formats.{fmt}.normalized_strict_rate", stored_fmt["normalized_strict_rate"],
                  ours["normalized_strict_rate"] if ours else None, 4)

    add_check(checks, "retry.n_targets", r_stored["n_targets"], len(retry_items))
    add_check(checks, "retry.success_count", r_stored["success_count"],
              sum(1 for it in retry_items if it["strict"]))
    add_check(checks, "retry.success_rate", r_stored["success_rate"],
              experiments_out["retry"]["strict_parse_rate"], 4)
    add_check(checks, "retry.tokens_spent_on_retry", r_stored["tokens_spent_on_retry"], retry_tokens)
    add_check(checks, "retry.converted_rows", sorted(r_stored["converted_rows"]), retry_recovered)

    meta_all_match = all(m["all_match"] for m in meta_checks.values())
    stored_strict_checks = [
        {
            "experiment": exp_key,
            "checked": agg["stored_strict_field_checked"],
            "matches": agg["stored_strict_field_matches"],
            "mismatches": agg["stored_strict_field_mismatches"],
        }
        for exp_key, agg in experiments_out.items()
    ]
    cross_checks = {
        "meta_files_all_match": meta_all_match,
        "meta_files": meta_checks,
        "stored_strict_fields": stored_strict_checks,
        "stored_strict_fields_all_match": all(x["mismatches"] == 0 for x in stored_strict_checks),
        "stored_analyses": {
            "checks": checks,
            "match_count": sum(1 for c in checks if c["match"]),
            "total": len(checks),
            "all_match": all(c["match"] for c in checks),
        },
    }
    if not meta_all_match or not cross_checks["stored_strict_fields_all_match"] or not cross_checks["stored_analyses"]["all_match"]:
        write_json(OUT / "a73_crosscheck_failed.json", cross_checks)
        raise SystemExit("A7.3 cross-check failed; inspect results/a73_crosscheck_failed.json")
    stale_failed = OUT / "a73_crosscheck_failed.json"
    if stale_failed.exists():
        stale_failed.unlink()

    # ---------------- combined feasibility projections ----------------
    raw_best = max(by_fmt.values(), key=lambda x: (x["strict_parse_rate"], x["strict_n"]))
    raw_best_rate = raw_best["strict_parse_rate"]
    raw_best_formats = sorted(
        fmt for fmt, v in by_fmt.items() if v["strict_parse_rate"] == raw_best_rate
    )
    norm_best = max(by_fmt.items(), key=lambda kv: (kv[1]["normalized_strict_rate"], kv[1]["strict_n"]))
    norm_best_fmt, norm_best_stats = norm_best
    norm_best_rate = norm_best_stats["normalized_strict_rate"]
    retry_rate = experiments_out["retry"]["strict_parse_rate"]
    u_strict_rate = u_quality_all["strict_parse_rate"]
    u_strict_cond = u_quality_all["strict_conditional_refined_reply_rate"]
    u_all_ref = u_quality_all["all_attempt_refined_reply_rate"]
    u_extracted_parse = u_quality_all["after_nondestructive_extraction_parse_rate"]
    u_extracted_ref = u_quality_all["after_nondestructive_extraction_refined_reply_rate"]
    u_extracted_cond = u_quality_all["after_nondestructive_extraction_conditional_refined_reply_rate"]
    u_extracted_cond = u_extracted_cond if u_extracted_cond is not None else u_strict_cond

    # Independent two-attempt baseline formula used by Stage A7.2 format report.
    two_indep_raw = 1.0 - (1.0 - raw_best_rate) ** 2
    two_indep_norm = 1.0 - (1.0 - norm_best_rate) ** 2
    raw_1 = M.project_parse_success(raw_best_rate, retry_rate, 1)
    raw_2 = M.project_parse_success(raw_best_rate, retry_rate, 2)
    norm_1 = M.project_parse_success(norm_best_rate, retry_rate, 1)
    u_1 = M.project_quality(u_strict_rate, retry_rate, u_strict_cond, 1)
    req_fmt_1 = M.required_base_rate_for_target(0.995, retry_rate, 1)
    req_fmt_2 = M.required_base_rate_for_target(0.995, retry_rate, 2)
    min_retries_raw = M.min_retries_for_target(raw_best_rate, retry_rate, 0.995)
    min_retries_norm = M.min_retries_for_target(norm_best_rate, retry_rate, 0.995)

    projections = {
        "format_best_raw": {
            "base_rate": raw_best_rate,
            "best_formats": raw_best_formats,
            "after_1_retry_at_measured_rate": M.round6(M.project_parse_success(raw_best_rate, retry_rate, 1)),
            "after_2_retries_at_measured_rate": M.round6(M.project_parse_success(raw_best_rate, retry_rate, 2)),
            "after_2_independent_attempts_at_base_rate": M.round6(two_indep_raw),
            "min_retries_after_base_for_99_5": M.min_retries_for_target(raw_best_rate, retry_rate, 0.995),
            "target_99_5_met_with_1_retry": M.project_parse_success(raw_best_rate, retry_rate, 1) >= 0.995,
            "target_99_5_met_with_2_retries": M.project_parse_success(raw_best_rate, retry_rate, 2) >= 0.995,
        },
        "format_best_normalized": {
            "base_rate": norm_best_rate,
            "best_format": norm_best_fmt,
            "after_1_retry_at_measured_rate": M.round6(M.project_parse_success(norm_best_rate, retry_rate, 1)),
            "after_2_retries_at_measured_rate": M.round6(M.project_parse_success(norm_best_rate, retry_rate, 2)),
            "after_2_independent_attempts_at_base_rate": M.round6(two_indep_norm),
            "min_retries_after_base_for_99_5": M.min_retries_for_target(norm_best_rate, retry_rate, 0.995),
            "target_99_5_met_with_1_retry": M.project_parse_success(norm_best_rate, retry_rate, 1) >= 0.995,
            "target_99_5_met_with_2_independent_attempts": two_indep_norm >= 0.995,
        },
        "u_user_priority_all_attempt_refined": {
            "base_strict_rate": u_strict_rate,
            "strict_conditional_refined_rate": u_strict_cond,
            "base_all_attempt_refined_rate": u_all_ref,
            "after_1_retry_projected_rate": M.round6(
                M.project_quality(u_strict_rate, retry_rate, u_strict_cond, 1)
            ),
            "after_2_retries_projected_rate": M.round6(
                M.project_quality(u_strict_rate, retry_rate, u_strict_cond, 2)
            ),
            "unlimited_retries_ceiling_if_conditional_quality_unchanged": u_strict_cond,
            "target_98_met_with_1_retry": M.project_quality(u_strict_rate, retry_rate, u_strict_cond, 1) >= 0.98,
            "target_98_met_at_unlimited_retry_ceiling": u_strict_cond >= 0.98,
        },
        "u_after_nondestructive_extraction": {
            "base_parse_rate_after_extraction": u_extracted_parse,
            "all_attempt_refined_rate_after_extraction": u_extracted_ref,
            "conditional_refined_rate_after_extraction": u_extracted_cond,
            "after_1_more_retry_projected_refined_rate": M.round6(
                M.project_quality(u_extracted_parse, retry_rate, u_strict_cond, 1)
            ),
            "target_98_met_with_1_retry": (
                M.project_quality(u_extracted_parse, retry_rate, u_strict_cond, 1) >= 0.98
            ),
        },
        "required_base_rates": {
            "format_99_5_with_1_retry_at_measured_rate": M.round6(
                M.required_base_rate_for_target(0.995, retry_rate, 1)
            ),
            "format_99_5_with_2_retries_at_measured_rate": M.round6(
                M.required_base_rate_for_target(0.995, retry_rate, 2)
            ),
            "format_99_5_with_2_independent_base_attempts": M.round6(
                1.0 - (1.0 - 0.995) ** 0.5
            ),
            "u_required_conditional_quality_for_98_if_parse_reaches_1": M.round6(
                M.required_conditional_quality_for_target(0.98, 1.0) or 0.0
            ),
        },
    }

    feasibility = {
        "schema": "engawa-a73-combined-feasibility-v1",
        "analysis_version": "a73-1",
        "model": MODEL,
        "model_display": MODEL_DISPLAY,
        "primary_failure_reason": PRIMARY_FAILURE_REASON,
        "alternative_method": ALTERNATIVE_METHOD,
        "measurement_boundary": {
            "measured_inputs": (
                "Actual Stage A7.2 DeepSeek OpenCode Go generations (161 rows) and deterministic "
                "recomputation of their strict/refined/retry rates; no new generations."
            ),
            "projection": (
                "Deterministic arithmetic projections assuming a retry independently recovers a failed "
                "attempt at the measured 7/16 rate. Hypotheses, not measured future performance."
            ),
            "unverified": [
                "human blind evaluation (0 raters)",
                "independent non-family judge (Antigravity Neon unavailable)",
                "direct paid DeepSeek API latency/usage/cache/billing (0 calls/$0)",
                "Android real-device E2E",
            ],
        },
        "measured_inputs": {
            "formats_overall_strict_parse_rate": experiments_out["formats"]["strict_parse_rate"],
            "format_best_raw": {"rate": raw_best_rate, "formats": raw_best_formats},
            "format_best_normalized": {"rate": norm_best_rate, "format": norm_best_fmt},
            "retry_success_rate": retry_rate,
            "retry_success_n": sum(1 for it in retry_items if it["strict"]),
            "retry_n": len(retry_items),
            "u_strict_parse_rate": u_strict_rate,
            "u_strict_conditional_refined_rate": u_strict_cond,
            "u_all_attempt_refined_rate": u_all_ref,
            "u_nondestructive_extraction_parse_rate": u_extracted_parse,
            "u_nondestructive_extraction_refined_rate": u_extracted_ref,
        },
        "projections": projections,
        "conclusion": (
            "Combining the best measured user-priority prompt, line format, and one same-prompt retry "
            f"does not reach the G19 targets: best raw format {raw_best_rate:.1%} becomes {raw_1:.1%} "
            f"with one retry and {raw_2:.1%} with two retries at the measured {retry_rate:.2%} retry recovery; "
            f"best normalized format {norm_best_rate:.1%} becomes {norm_1:.1%} with one retry. "
            f"User-priority all-attempt refined reply ({u_all_ref:.1%}) is projected to about {u_1:.1%} "
            f"with one retry; its unlimited-retry ceiling is the measured strict-conditional quality "
            f"{u_strict_cond:.1%} < 98%, so 98% also requires conditional-quality improvement beyond parse "
            f"recovery. Reaching 99.5% format success needs base strict >={req_fmt_1:.2%} before one "
            f"measured-rate retry (or >={req_fmt_2:.2%} before two; {min_retries_raw} / {min_retries_norm} "
            "extra retries at measured rate even from best raw/normalized base), far above 75-87.5%; "
            "more retries alone are not a practical fix."
        ),
    }

    audit = {
        "schema": "engawa-a73-metric-contract-audit-v1",
        "analysis_version": "a73-1",
        "model": MODEL,
        "model_display": MODEL_DISPLAY,
        "primary_failure_reason": PRIMARY_FAILURE_REASON,
        "alternative_method": ALTERNATIVE_METHOD,
        "scope": {
            "goal_id": "G19",
            "gpu_used": False,
            "paid_api_calls": 0,
            "paid_api_usd": 0,
            "new_model_generations": 0,
            "canonical_ledger_edits": 0,
            "network_used": False,
            "achieved_claim": False,
        },
        "contract": {
            "attempt_outcomes": M.ATTEMPT_OUTCOMES,
            "rules": [
                "timeout: row.timed_out is true (highest priority)",
                "empty_output: raw assistant_text is empty/whitespace",
                "strict_empty_intended_silence: strict schema parse succeeds with zero lines (explicit {\"lines\":[]})",
                "strict_nonempty: strict schema parse succeeds with >=1 line",
                "parse_failed_nonempty: non-empty raw text fails the fail-closed strict parser",
            ],
            "raw_meta_markers_heuristic": M.RAW_META_MARKERS,
            "non_destructive_extraction_diagnostic": (
                "Scan non-empty parse failures for an embedded decoded JSON object that independently "
                "passes the strict schema parser; this is reported as a diagnostic recovery candidate, "
                "never counted as strict success."
            ),
        },
        "inputs": audit_inputs,
        "experiments": experiments_out,
        "stored_cross_checks": cross_checks,
        "findings": [
            "All 161 Stage A7.2 rows parsed deterministically with zero mismatch against stored strict_parse fields, meta row/token totals, and stored analysis aggregates.",
            f"U_user_priority: strict {u_quality_all['strict_n']}/61 ({u_strict_rate:.4f}); strict-conditional refined reply {u_quality_all['strict_conditional_refined_reply_n']}/{u_quality_all['strict_n']} ({u_strict_cond:.4f}); all-attempt refined reply {u_quality_all['all_attempt_refined_reply_n']}/61 ({u_all_ref:.4f}); intended silence rows={experiments_out['U_user_priority']['intended_silence_n']}.",
            f"U parse failures: empty_output={experiments_out['U_user_priority']['outcome_counts']['empty_output']}, non-empty parse failures={experiments_out['U_user_priority']['outcome_counts']['parse_failed_nonempty']}, of which embedded exact-schema JSON is non-destructively recoverable={u_quality_all['embedded_exact_json_n']}; raw meta/tool marker heuristic hits among U rows={experiments_out['U_user_priority']['raw_meta_heuristic_n']}.",
            f"Formats: raw strict range across formats {min(v['strict_parse_rate'] for v in by_fmt.values()):.3f}-{max(v['strict_parse_rate'] for v in by_fmt.values()):.3f}; best raw {raw_best_rate:.3f} ({','.join(raw_best_formats)}), best normalized {norm_best_rate:.3f} ({norm_best_fmt}); intended silence rows={experiments_out['formats']['intended_silence_n']}.",
            f"Retry: {sum(1 for it in retry_items if it['strict'])}/{len(retry_items)} = {retry_rate:.4f}, tokens={retry_tokens}; single strict {experiments_out['single']['strict_n']}/{experiments_out['single']['n']}; banter strict {experiments_out['banter']['strict_n']}/{experiments_out['banter']['n']}.",
            feasibility["conclusion"],
            "G19 remains RESEARCHING and achieved=false: human blind evaluation, independent judge, direct paid DeepSeek API measurement, and Android real-device E2E remain unverified; this CPU-only retry adds no GPU/paid-API evidence for those gates.",
        ],
    }

    write_json(OUT / "a73_input_sha256.json", {
        "schema": "engawa-a73-input-sha256-v1",
        "files": sorted(audit_inputs, key=lambda x: x["path"]),
    })
    write_json(OUT / "a73_metric_contract_audit.json", audit)
    write_json(OUT / "a73_combined_feasibility.json", feasibility)
    # Machine-readable summary of the two output hashes is intentionally not self-hashed.
    print("A73_ANALYSIS_DONE", json.dumps({
        "model": MODEL,
        "u_strict": u_strict_rate,
        "u_strict_conditional_refined": u_strict_cond,
        "u_all_attempt_refined": u_all_ref,
        "u_embedded_exact": u_quality_all["embedded_exact_json_n"],
        "formats_best_raw": raw_best_rate,
        "formats_best_normalized": norm_best_rate,
        "retry_rate": retry_rate,
        "checks": f"{cross_checks['stored_analyses']['match_count']}/{cross_checks['stored_analyses']['total']}",
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

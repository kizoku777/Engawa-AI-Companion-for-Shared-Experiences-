#!/usr/bin/env python3
"""G19 CPU-only retry audit of Stage A7.2 realistic API-cost and long-session simulations.

Deterministic, stdlib-only post-hoc audit. No network, no GPU, no paid API, no new
model generations, and no edits to canonical ledgers or original simulation outputs.

Writes only:
  results/g19_cpu_retry_5_cost_long_session_audit.json
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
import os
import pathlib
import re
import statistics
import subprocess
import sys
import tempfile
from collections import defaultdict

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
RESULTS = STAGE / "results"
OUT_JSON = RESULTS / "g19_cpu_retry_5_cost_long_session_audit.json"

sys.path.insert(0, str(HERE))
import a72_core as C  # noqa: E402

AUDIT_ID = "G19-CPU-RETRY-5"
MODEL = "opencode-go/deepseek-v4.1-flash"
PRIMARY_FAILURE_REASON = (
    "Primary research agent failed because its turn was stopped after 15 minutes, "
    "before it was done (15m timeout); the primary worktree was left uncommitted."
)
ALTERNATIVE_METHOD = (
    "Bounded deterministic CPU-only post-hoc audit of committed Stage A7.2 cost "
    "and long-session simulation artifacts (no generation/GPU/paid API): pin input "
    "hashes, independently recompute A7 line-fit inputs and price arithmetic, "
    "reproduce the deterministic long-session replay in a temp directory, verify "
    "report tables, and quantify model/reproducibility defects."
)

INPUT_RELS = [
    "scripts/simulate_cost_long_session_a72.py",
    "data/official_pricing_20261223.json",
    "results/api_cost_simulation.json",
    "results/api_cost_horizons.csv",
    "results/long_session_a72.json",
    "results/long_session_summary.csv",
    "results/LONG_SESSION_TRACES.jsonl",
    "API_COST_REALISTIC_REPORT.md",
    "LONG_SESSION_REPORT.md",
]

MODE_ORDER = ("single", "duo")
DURATIONS = ("10", "30", "60", "180")


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: pathlib.Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_csv(path: pathlib.Path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def price_cost(input_tokens, output_tokens, cache_hit_rate, peak, pricing, fixed_prefix_share=0.491):
    p = pricing["peak"] if peak else pricing["off_peak"]
    cacheable = input_tokens * fixed_prefix_share
    hit = cacheable * cache_hit_rate
    uncached = input_tokens - hit
    return (hit * p["cache_hit_input"] + uncached * p["cache_miss_input"] + output_tokens * p["output"]) / 1e6


def independent_fit_stats(rows):
    """Independent OLS recomputation of the A7 cost-simulation measured inputs."""
    out = {}
    for mode in MODE_ORDER:
        mrows = [r for r in rows if r.get("mode") == mode]
        strict = [r for r in mrows if r.get("strict_parse") and not r.get("timed_out")]
        fit_rows = []
        for r in strict:
            lines = r.get("parsed_lines") or []
            if 1 <= len(lines) <= 4:
                fit_rows.append((len(lines), r.get("tokens") or {}))
        params = {}
        for key in ("input", "output", "reasoning", "total_accounted"):
            xs = [float(x) for x, _ in fit_rows]
            ys = [float(t.get(key) or 0) for _, t in fit_rows]
            if len(set(xs)) < 2:
                a = statistics.mean(ys) if ys else 0.0
                b = 0.0
            else:
                mx = statistics.mean(xs)
                my = statistics.mean(ys)
                den = sum((x - mx) ** 2 for x in xs)
                b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0
                a = my - b * mx
            params[key] = {"a": a, "b": b}
        out[mode] = {
            "n": len(mrows),
            "strict_rate": len(strict) / max(1, len(mrows)),
            "n_fit": len(fit_rows),
            "params": params,
        }
    return out


def verify_measured_stats(stored, recomputed):
    mismatches = []
    checked = 0
    for mode in MODE_ORDER:
        s = stored[mode]
        r = recomputed[mode]
        checked += 1
        if s["n"] != r["n"]:
            mismatches.append(f"{mode}.n stored={s['n']} recomputed={r['n']}")
        checked += 1
        if abs(float(s["strict_rate"]) - float(r["strict_rate"])) > 5e-5:
            mismatches.append(f"{mode}.strict_rate stored={s['strict_rate']} recomputed={r['strict_rate']}")
        checked += 1
        if s["line_model"]["n_fit"] != r["n_fit"]:
            mismatches.append(f"{mode}.n_fit stored={s['line_model']['n_fit']} recomputed={r['n_fit']}")
        for key in ("input", "output", "reasoning", "total_accounted"):
            raw_val = s["line_model"]["raw"][key]
            for idx, coef in enumerate(("a", "b")):
                checked += 1
                sv = float(raw_val[coef] if isinstance(raw_val, dict) else raw_val[idx])
                rv = float(r["params"][key][coef])
                if abs(sv - rv) > 1e-6 * max(1.0, abs(sv)):
                    mismatches.append(f"{mode}.{key}.{coef} stored={sv} recomputed={rv}")
    return {"checked": checked, "mismatches": mismatches, "recomputed": recomputed}


def verify_cost_arithmetic(cost, pricing, csv_rows):
    findings_checks = {}
    savings_mismatches = []
    base_by_mode = {}
    for mode in MODE_ORDER:
        base_by_mode[mode] = next(
            r for r in csv_rows
            if r["mode"] == mode and int(float(r["monthly_hours"])) == 30
            and r["strategy"] == "A_batch1" and abs(float(r["cache_hit_rate"]) - 0.5) < 1e-9
        )
    checked_savings = 0
    for key, stored_sav in cost["savings_30h_cache50_offpeak_vs_A"].items():
        mode, strategy = key.split("|", 1)
        base = base_by_mode[mode]
        r = next(
            x for x in csv_rows
            if x["mode"] == mode and int(float(x["monthly_hours"])) == 30
            and x["strategy"] == strategy and abs(float(x["cache_hit_rate"]) - 0.5) < 1e-9
        )
        calc_call = 1 - float(r["calls"]) / max(1.0, float(base["calls"]))
        calc_tok = 1 - (float(r["tokens_input"]) + float(r["tokens_output_total"])) / max(
            1.0, float(base["tokens_input"]) + float(base["tokens_output_total"])
        )
        calc_cost = 1 - float(r["cost_usd_off_peak"]) / max(1e-9, float(base["cost_usd_off_peak"]))
        for name, calc in (
            ("call_reduction_vs_A", calc_call),
            ("token_reduction_vs_A", calc_tok),
            ("cost_reduction_vs_A_off_peak", calc_cost),
        ):
            checked_savings += 1
            if abs(float(stored_sav[name]) - calc) > 0.00011:
                savings_mismatches.append(f"{key}.{name} stored={stored_sav[name]} calc={calc}")
    findings_checks["savings_formula"] = {"checked": checked_savings, "mismatches": savings_mismatches}

    # Rebuild every horizon row from stored per-3000-turn sims using the documented formulas.
    param_mismatches = []
    checked_rows = 0
    calls_mismatch = valid_mismatch = token_in_mismatch = token_out_mismatch = cost_off_mismatch = cost_peak_mismatch = jpy_mismatch = 0
    for r in csv_rows:
        checked_rows += 1
        mode = r["mode"]
        hours = float(r["monthly_hours"])
        strategy = r["strategy"]
        cache_rate = float(r["cache_hit_rate"])
        sim = cost["simulated_strategies"][mode][strategy]
        scale = hours * 180.0 / float(sim["turns"])
        ctx = 1.0 + min(0.6, 0.0015 * hours)
        exp_calls = round(sim["calls"] * scale, 0)
        exp_valid = round(sim["valid_lines"] * scale, 0)
        exp_tin = round(sim["tokens_input"] * scale * ctx, 0)
        exp_tout = round((sim["tokens_output"] + sim["tokens_reasoning"]) * scale, 0)
        exp_cost_off = round(price_cost(exp_tin, exp_tout, cache_rate, False, pricing), 2)
        exp_cost_peak = round(price_cost(exp_tin, exp_tout, cache_rate, True, pricing), 2)
        exp_jpy = round(price_cost(exp_tin, exp_tout, cache_rate, False, pricing) * 150.0, 0)
        if abs(float(r["calls"]) - exp_calls) > 0.01:
            calls_mismatch += 1
        if abs(float(r["valid_lines"]) - exp_valid) > 0.01:
            valid_mismatch += 1
        if abs(float(r["tokens_input"]) - exp_tin) > 1.0:
            token_in_mismatch += 1
        if abs(float(r["tokens_output_total"]) - exp_tout) > 1.0:
            token_out_mismatch += 1
        if abs(float(r["cost_usd_off_peak"]) - exp_cost_off) > 0.011:
            cost_off_mismatch += 1
        if abs(float(r["cost_usd_peak"]) - exp_cost_peak) > 0.011:
            cost_peak_mismatch += 1
        if abs(float(r["cost_jpy_off_peak"]) - exp_jpy) > 1.0:
            jpy_mismatch += 1
        if abs(float(r["context_growth_factor"]) - round(ctx, 3)) > 1e-9:
            param_mismatches.append(f"{mode}/{hours}/{strategy}/{cache_rate}: ctx")
    findings_checks["horizon_reconstruction"] = {
        "checked_rows": checked_rows,
        "calls_mismatch": calls_mismatch,
        "valid_lines_mismatch": valid_mismatch,
        "tokens_input_mismatch": token_in_mismatch,
        "tokens_output_mismatch": token_out_mismatch,
        "cost_off_mismatch": cost_off_mismatch,
        "cost_peak_mismatch": cost_peak_mismatch,
        "jpy_mismatch": jpy_mismatch,
        "param_mismatch_count": len(param_mismatches),
    }
    return findings_checks


def parse_cost_monthly_report(report_text):
    rows = []
    for line in report_text.splitlines():
        if not line.startswith("| single |") and not line.startswith("| duo |"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 10:
            continue
        # Ignore the top savings table (5 columns would not match here); this table has 10.
        rows.append(
            {
                "mode": cells[0],
                "monthly_hours": float(cells[1]),
                "strategy": cells[2],
                "calls": float(cells[3]),
                "valid_lines": float(cells[4]),
                "tokens_input": float(cells[5]),
                "tokens_output_total": float(cells[6]),
                "cost_usd_off_peak": float(cells[7].replace("$", "")),
                "cost_usd_peak": float(cells[8].replace("$", "")),
                "cost_jpy_off_peak": float(cells[9].replace("¥", "")),
            }
        )
    return rows


def parse_cost_savings_report(report_text):
    rows = []
    for line in report_text.splitlines():
        if not (line.startswith("| single |") or line.startswith("| duo |")):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 5:
            continue
        rows.append(
            {
                "mode": cells[0],
                "strategy": cells[1],
                "call_reduction_vs_A": float(cells[2].rstrip("%")) / 100.0,
                "token_reduction_vs_A": float(cells[3].rstrip("%")) / 100.0,
                "cost_reduction_vs_A_off_peak": float(cells[4].rstrip("%")) / 100.0,
            }
        )
    return rows


def verify_cost_report(report_text, cost, csv_rows):
    mismatches = []
    monthly = parse_cost_monthly_report(report_text)
    csv_by_key = {}
    for r in csv_rows:
        if abs(float(r["cache_hit_rate"]) - 0.5) < 1e-9:
            key = (r["mode"], int(float(r["monthly_hours"])), r["strategy"])
            csv_by_key[key] = r
    checked_monthly = 0
    for row in monthly:
        key = (row["mode"], int(row["monthly_hours"]), row["strategy"])
        exp = csv_by_key.get(key)
        if exp is None:
            mismatches.append(f"monthly missing csv key {key}")
            continue
        for field in (
            "calls", "valid_lines", "tokens_input", "tokens_output_total",
            "cost_usd_off_peak", "cost_usd_peak", "cost_jpy_off_peak",
        ):
            checked_monthly += 1
            if abs(float(row[field]) - float(exp[field])) > 0.011:
                mismatches.append(f"monthly {key}.{field} report={row[field]} csv={exp[field]}")

    savings_rows = parse_cost_savings_report(report_text)
    checked_savings = 0
    for row in savings_rows:
        key = f"{row['mode']}|{row['strategy']}"
        exp = cost["savings_30h_cache50_offpeak_vs_A"].get(key)
        if exp is None:
            mismatches.append(f"savings report missing key {key}")
            continue
        for field in ("call_reduction_vs_A", "token_reduction_vs_A", "cost_reduction_vs_A_off_peak"):
            checked_savings += 1
            # Report percentages are rounded to one decimal place.
            if abs(round(float(exp[field]) * 100, 1) - round(row[field] * 100, 4)) > 0.051:
                mismatches.append(f"savings {key}.{field} report={row[field]} stored={exp[field]}")
    return {
        "monthly_rows": len(monthly),
        "checked_monthly_values": checked_monthly,
        "savings_rows": len(savings_rows),
        "checked_savings_values": checked_savings,
        "mismatches": mismatches,
    }


def verify_long_session(ls, csv_rows, trace_lines):
    mismatches = []
    # Summary rows recomputed from individual rows.
    summary_checked = 0
    for dur in DURATIONS:
        rs = [r for r in ls["rows"] if str(r["duration_min"]) == dur]
        s = ls["duration_summary"][dur]
        computed = {
            "sessions": len(rs),
            "virtual_turns": sum(r["virtual_turns"] for r in rs),
            "spoken_turns": sum(r["spoken_turns"] for r in rs),
            "empty_turns": sum(r["empty_turns"] for r in rs),
            "utterances": sum(r["utterances"] for r in rs),
            "api_calls": sum(r["api_calls"] for r in rs),
            "tokens": sum(r["tokens"] for r in rs),
            "gate_suppressed_turns": sum(r["gate_suppressed_turns"] for r in rs),
            "unused_prefetch_tokens": sum(r["unused_prefetch_tokens"] for r in rs),
            "events_p0": sum(r["events_p0"] for r in rs),
            "events_p1": sum(r["events_p1"] for r in rs),
            "events_p2": sum(r["events_p2"] for r in rs),
            "events_filtered": sum(r["events_filtered"] for r in rs),
        }
        for key, val in computed.items():
            summary_checked += 1
            if s.get(key) != val:
                mismatches.append(f"duration {dur}.{key} stored={s.get(key)} recomputed={val}")
        for key, fn in (
            ("mean_reuse_rate", lambda: statistics.mean([r["utterance_reuse_rate"] for r in rs])),
            ("user_reply_rate_mean", lambda: statistics.mean([r["user_reply_rate"] for r in rs if r["user_reply_rate"] is not None])),
            ("screen_grounded_rate_mean", lambda: statistics.mean([r["screen_grounded_rate"] for r in rs])),
            ("unused_prefetch_token_share", lambda: sum(r["unused_prefetch_tokens"] for r in rs) / max(1, sum(r["tokens"] for r in rs))),
        ):
            summary_checked += 1
            if abs(float(s.get(key)) - round(fn(), 4)) > 1e-9:
                mismatches.append(f"duration {dur}.{key} stored={s.get(key)} recomputed={round(fn(), 4)}")

    # CSV vs JSON rows (CSV renders None as empty string).
    csv_mismatches = 0
    csv_checked = 0
    for i, (cr, jr) in enumerate(zip(csv_rows, ls["rows"])):
        for key, jv in jr.items():
            csv_checked += 1
            cv = cr.get(key)
            if jv is None:
                ok = cv in ("", "None", None)
            elif isinstance(jv, bool):
                ok = str(jv).lower() == str(cv).lower()
            elif isinstance(jv, (int, float)):
                try:
                    ok = abs(float(cv) - float(jv)) < 1e-9
                except Exception:
                    ok = False
            else:
                ok = str(cv) == str(jv)
            if not ok:
                csv_mismatches += 1
                if csv_mismatches <= 5:
                    mismatches.append(f"csv row {i}.{key} csv={cv!r} json={jv!r}")
    if len(csv_rows) != len(ls["rows"]):
        mismatches.append(f"csv row count {len(csv_rows)} != json {len(ls['rows'])}")

    # JSONL traces vs embedded traces.
    traces_match = trace_lines == ls["traces"]

    # Gate-suppressed turns are also counted as empty turns.
    empty_gate_rows = [r for r in ls["rows"] if r["empty_turns"] > 0 or r["gate_suppressed_turns"] > 0]
    empty_eq_gate = sum(1 for r in empty_gate_rows if r["empty_turns"] == r["gate_suppressed_turns"])
    row_turn_sum_mismatch = [
        r for r in ls["rows"]
        if r["spoken_turns"] + r["empty_turns"] != r["virtual_turns"]
    ]

    # Low user-reply session groups.
    low_user = []
    for r in ls["rows"]:
        if r["user_turns"] > 0 and r["user_reply_rate"] is not None and r["user_reply_rate"] < 0.95:
            low_user.append(
                {
                    "genre": r["genre"], "mode": r["mode"], "duration_min": r["duration_min"],
                    "user_turns": r["user_turns"], "user_reply_rate": r["user_reply_rate"],
                    "estimated_replies": int(round(r["user_reply_rate"] * r["user_turns"])),
                }
            )
    all_user_turns = sum(r["user_turns"] for r in ls["rows"])
    all_user_replies = sum(int(round(r["user_reply_rate"] * r["user_turns"])) for r in ls["rows"] if r["user_turns"])
    nonnull_reply_sessions = [r for r in ls["rows"] if r["user_turns"] > 0]
    near_perfect = [r for r in nonnull_reply_sessions if r["user_reply_rate"] == 1.0]

    # Event totals and prefetch share denominators.
    event_totals = {
        "turns": sum(r["virtual_turns"] for r in ls["rows"]),
        "p0": sum(r["events_p0"] for r in ls["rows"]),
        "p1": sum(r["events_p1"] for r in ls["rows"]),
        "p2": sum(r["events_p2"] for r in ls["rows"]),
        "filtered": sum(r["events_filtered"] for r in ls["rows"]),
    }
    prefetch = {}
    for dur in DURATIONS:
        rs = [r for r in ls["rows"] if str(r["duration_min"]) == dur]
        delivered = sum(r["tokens"] for r in rs)
        unused = sum(r["unused_prefetch_tokens"] for r in rs)
        stored_share = ls["duration_summary"][dur]["unused_prefetch_token_share"]
        prefetch[dur] = {
            "delivered_tokens": delivered,
            "unused_prefetch_tokens": unused,
            "stored_share_of_delivered": stored_share,
            "recomputed_share_of_delivered": round(unused / max(1, delivered), 4),
            "share_if_total_includes_unused": round(unused / max(1, delivered + unused), 5),
        }
    unused_all = sum(r["unused_prefetch_tokens"] for r in ls["rows"])
    delivered_all = sum(r["tokens"] for r in ls["rows"])

    return {
        "summary_recomputation": {"checked": summary_checked, "mismatch_count": len([m for m in mismatches if m.startswith("duration ")]), "mismatches": [m for m in mismatches if m.startswith("duration ")]},
        "csv_vs_json": {"rows": len(csv_rows), "checked_values": csv_checked, "mismatch_count": csv_mismatches},
        "traces_match_json": traces_match,
        "traces_count": len(trace_lines),
        "gate_suppressed_also_empty": {
            "rows_checked": len(empty_gate_rows),
            "rows_empty_equals_gate": empty_eq_gate,
            "rows_with_nonzero_empty_or_gate": len(empty_gate_rows),
            "all_rows": len(ls["rows"]),
        },
        "spoken_plus_empty_equals_virtual": {"mismatch_count": len(row_turn_sum_mismatch), "checked_rows": len(ls["rows"])},
        "user_reply": {
            "pooled_replies": all_user_replies,
            "pooled_user_turns": all_user_turns,
            "pooled_rate": round(all_user_replies / max(1, all_user_turns), 5),
            "sessions_with_user_turns": len(nonnull_reply_sessions),
            "sessions_at_1_0": len(near_perfect),
            "low_reply_rows": low_user,
            "low_reply_total_turns": sum(x["user_turns"] for x in low_user),
            "low_reply_total_estimated_replies": sum(x["estimated_replies"] for x in low_user),
        },
        "event_totals": {
            **event_totals,
            "p1_share_of_turns": round(event_totals["p1"] / max(1, event_totals["turns"]), 5),
            "p2_share_of_turns": round(event_totals["p2"] / max(1, event_totals["turns"]), 5),
        },
        "prefetch": {
            "by_duration": prefetch,
            "overall_unused": unused_all,
            "overall_delivered_tokens": delivered_all,
            "overall_share_of_delivered": round(unused_all / max(1, delivered_all), 4),
            "overall_share_including_unused": round(unused_all / max(1, delivered_all + unused_all), 5),
        },
        "mismatch_count_total": len(mismatches),
        "mismatches_first": mismatches[:10],
    }


def reproduce_long_session(a7_rows, scs):
    spec = importlib.util.spec_from_file_location("simcost_a72_audit", HERE / "simulate_cost_long_session_a72.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    with tempfile.TemporaryDirectory(prefix="g19_retry5_ls_") as td:
        mod.OUT = pathlib.Path(td)
        return mod.simulate_long_session(a7_rows, scs)


def run_hashseed_probe(seeds=(1, 2, 3)):
    """Run the committed cost simulation in child processes with explicit hash salts.

    The committed script seeds each strategy with random.Random(1000 + hash(name) % 9999).
    PYTHONHASHSEED changes hash(name), so the same committed script yields different metrics.
    """
    probe_src = r'''
import importlib.util, json, pathlib, sys, tempfile
stage = pathlib.Path(STAGE_PATH)
sys.path.insert(0, str(stage / "scripts"))
spec = importlib.util.spec_from_file_location("simcost_probe", stage / "scripts" / "simulate_cost_long_session_a72.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
import a72_core as C
mod.OUT = pathlib.Path(tempfile.mkdtemp(prefix="g19_retry5_cost_"))
scs = C.load_scenarios(); rows = list(C.load_a7_unique_rows().values())
res = mod.compute_api_cost(rows, scs)
out = {
  "single_D_calls": res["simulated_strategies"]["single"]["D_batch4"]["calls"],
  "single_D_cost": res["simulated_strategies"]["single"]["D_batch4"]["cost_usd_off_peak"],
  "single_H_calls": res["simulated_strategies"]["single"]["H_dynamic_lookahead"]["calls"],
  "single_H_cost": res["simulated_strategies"]["single"]["H_dynamic_lookahead"]["cost_usd_off_peak"],
  "duo_D_calls": res["simulated_strategies"]["duo"]["D_batch4"]["calls"],
  "duo_D_cost": res["simulated_strategies"]["duo"]["D_batch4"]["cost_usd_off_peak"],
  "single_D_cost_reduction": res["savings_30h_cache50_offpeak_vs_A"]["single|D_batch4"]["cost_reduction_vs_A_off_peak"],
  "duo_D_cost_reduction": res["savings_30h_cache50_offpeak_vs_A"]["duo|D_batch4"]["cost_reduction_vs_A_off_peak"],
}
print(json.dumps(out, sort_keys=True))
'''.replace("STAGE_PATH", repr(str(STAGE)))
    results = {}
    errors = {}
    with tempfile.TemporaryDirectory(prefix="g19_retry5_probe_") as td:
        probe = pathlib.Path(td) / "probe.py"
        probe.write_text(probe_src, encoding="utf-8")
        for seed in seeds:
            env = dict(os.environ)
            env["PYTHONHASHSEED"] = str(seed)
            proc = subprocess.run(
                [sys.executable, "-X", "utf8", str(probe)],
                capture_output=True, text=True, env=env, timeout=90,
            )
            if proc.returncode != 0:
                errors[str(seed)] = proc.stderr[-1000:]
                continue
            lines = [ln for ln in proc.stdout.strip().splitlines() if ln.strip().startswith("{")]
            results[str(seed)] = json.loads(lines[-1]) if lines else None
    return {"seeds": list(seeds), "results": results, "errors": errors}


def source_line_numbers(text):
    lines = text.splitlines()
    patterns = {
        "hash_seed": "random.Random(1000 + hash(name) % 9999)",
        "D_definition": '("D_batch4", 4, dict(max_retries=1))',
        "G_definition": '("G_dynamic_observed", 4, dict(max_retries=1))',
        "H_definition": '("H_dynamic_lookahead", 4, dict(max_retries=1, lookahead=True))',
        "I_definition": '("I_dynamic_gate", 4, dict(max_retries=1, gate=True))',
        "gate_bernoulli": "if gate and rng.random() < p_gate_supp:",
        "lookahead_additive": "if rng.random() < p_stable:",
        "long_gate_empty": "empty += 1; talk_streak = 0",
        "long_event_count": 'elif dec.priority == "P1": events_p1 += 1',
    }
    found = {}
    for name, pat in patterns.items():
        found[name] = next((i + 1 for i, line in enumerate(lines) if pat in line), None)
    return found


def build_findings(cost, ls_metrics, source_lines, seed_probe):
    findings = []
    single = cost["simulated_strategies"]["single"]
    duo = cost["simulated_strategies"]["duo"]
    stored_single_d = single["D_batch4"]
    stored_single_g = single["G_dynamic_observed"]
    stored_single_h = single["H_dynamic_lookahead"]
    stored_duo_d = duo["D_batch4"]
    stored_duo_g = duo["G_dynamic_observed"]
    stored_duo_h = duo["H_dynamic_lookahead"]
    probe_results = seed_probe["results"]
    single_d_costs = [v["single_D_cost"] for v in probe_results.values() if v]
    single_d_calls = [v["single_D_calls"] for v in probe_results.values() if v]

    findings.append({
        "id": "R5-F1",
        "severity": "high",
        "title": "Cost simulation is not reproducible across Python processes because strategy RNG seeds use salted hash(name).",
        "evidence": (
            f"scripts/simulate_cost_long_session_a72.py:{source_lines['hash_seed']} uses "
            "random.Random(1000 + hash(name) % 9999). With PYTHONHASHSEED=1/2/3 the committed script "
            f"produced single_D_cost={single_d_costs} and single_D_calls={single_d_calls}, while stored "
            f"api_cost_simulation.json has single_D_cost={stored_single_d['cost_usd_off_peak']} and calls={stored_single_d['calls']}."
        ),
        "impact": (
            "Exact stored cost/call/token values and second-decimal savings are Monte Carlo draws from an "
            "unknown hash salt and cannot be regenerated by rerunning the script. Rounded headline percentages "
            "are stable to ~0.6 pp in the 3-seed probe, but exact JSON values are not."
        ),
        "recommendation": (
            "Replace hash(name) with explicit fixed integer seeds per strategy/mode, rerun with a recorded "
            "seed, and regenerate api_cost_simulation.json/csv/report from that deterministic run."
        ),
        "stored": {
            "single_D_calls": stored_single_d["calls"],
            "single_D_cost": stored_single_d["cost_usd_off_peak"],
        },
        "probe": seed_probe,
    })
    findings.append({
        "id": "R5-F2",
        "severity": "high",
        "title": "Lookahead H is modeled as additive prefetch overhead only; successful prefetches never replace generation calls.",
        "evidence": (
            f"simulate_cost_long_session_a72.py:{source_lines['lookahead_additive']} adds a prefetch call after a "
            "normal generation loop that already delivered the turn's target lines; neither cancelled nor retained "
            f"prefetches reduce later base calls/tokens. Stored single H_vs_D calls={stored_single_h['calls']} vs "
            f"{stored_single_d['calls']} (+{(stored_single_h['calls']/stored_single_d['calls']-1)*100:.1f}%), "
            f"cost_usd={stored_single_h['cost_usd_off_peak']} vs {stored_single_d['cost_usd_off_peak']} "
            f"(+{(stored_single_h['cost_usd_off_peak']/stored_single_d['cost_usd_off_peak']-1)*100:.1f}%); "
            f"duo H_vs_G calls={stored_duo_h['calls']} vs {stored_duo_g['calls']} "
            f"(+{(stored_duo_h['calls']/stored_duo_g['calls']-1)*100:.1f}%), cost={stored_duo_h['cost_usd_off_peak']} "
            f"vs {stored_duo_g['cost_usd_off_peak']} (+{(stored_duo_h['cost_usd_off_peak']/stored_duo_g['cost_usd_off_peak']-1)*100:.1f}%). "
            f"Single H prefetch_calls={stored_single_h['prefetch_calls']}, cancelled={stored_single_h['cancelled_prefetch_calls']}."
        ),
        "impact": (
            "H's reported 57.0%/54.9% cost reduction versus A is a batch4 strategy plus uncredited additive "
            "prefetch overhead, not a realistic lookahead saving. It is a conservative worst-case sensitivity, "
            "not an estimate of a production lookahead policy that uses retained prefetches."
        ),
        "recommendation": (
            "Model prefetched output as replacing the next stable turn's generation call when not invalidated, "
            "or relabel H explicitly as 'G/D + additive prefetch overhead (no reuse credit)' and report H vs G/D "
            "overhead instead of presenting it as a lookahead cost estimate."
        ),
    })
    findings.append({
        "id": "R5-F3",
        "severity": "medium",
        "title": "G_dynamic_observed is code-identical to D_batch4; their difference is only the salted RNG seed.",
        "evidence": (
            f"simulate_cost_long_session_a72.py:{source_lines['D_definition']} and :{source_lines['G_definition']} "
            "both use B=4, max_retries=1, and the same simulate_strategy loop/target distribution; only the strategy "
            f"name changes the seed. Stored single D/G cost={stored_single_d['cost_usd_off_peak']}/{stored_single_g['cost_usd_off_peak']}, "
            f"calls={stored_single_d['calls']}/{stored_single_g['calls']}; duo D/G cost={stored_duo_d['cost_usd_off_peak']}/{stored_duo_g['cost_usd_off_peak']}, "
            f"calls={stored_duo_d['calls']}/{stored_duo_g['calls']}."
        ),
        "impact": (
            "The report presents D_batch4 and G_dynamic_observed as different policies, but the implementation "
            "contains no distinct dynamic policy; observed differences are Monte Carlo noise. This overstates "
            "strategy coverage and makes G rows redundant."
        ),
        "recommendation": (
            "Either implement a genuinely distinct G policy (e.g., different batch caps or dynamic target rules) "
            "or merge/remove G and state that D is the observed-distribution batch4 policy."
        ),
    })
    findings.append({
        "id": "R5-F4",
        "severity": "medium",
        "title": "Cost-simulation gate I and lookahead H apply average Bernoulli probabilities without per-scene protection/invalidation semantics.",
        "evidence": (
            f"simulate_cost_long_session_a72.py:{source_lines['gate_bernoulli']} suppresses turns with rng.random() < "
            "p_gate_supp before target/scene selection; it has no current-scene identity and cannot enforce P0/P1/high-change "
            f"protection. Stored I gate_suppressed_turns single/duo={single['I_dynamic_gate']['gate_suppressed_turns']}/"
            f"{duo['I_dynamic_gate']['gate_suppressed_turns']}. H prefetch trigger/cancel is likewise an independent "
            "Bernoulli draw (p_cancel=1-p_stable), not tied to the actual next turn."
        ),
        "impact": (
            "The report's claim that I protects P0/P1 user speech and important screen changes is not implemented "
            "in the cost simulation. I is only a low-rate random suppression scenario (~2% assumed single), so its "
            "small incremental effect is an artifact of that average, not a real gate evaluation."
        ),
        "recommendation": (
            "Simulate actual per-turn scene/user/high-change sequences, assert zero suppression/invalidation on P0/P1 "
            "and high-importance events, and label I/H as approximate until then."
        ),
    })
    findings.append({
        "id": "R5-F5",
        "severity": "medium",
        "title": "Long-session empty_turns double-counts every gate-suppressed turn as an empty output turn.",
        "evidence": (
            f"simulate_cost_long_session_a72.py:{source_lines['long_gate_empty']} increments empty when suppressing a turn "
            f"and also increments gate_suppressed_turns. Stored rows with empty_turns>0 or gate_suppressed_turns>0: "
            f"{ls_metrics['gate_suppressed_also_empty']['rows_empty_equals_gate']}/{ls_metrics['gate_suppressed_also_empty']['rows_with_nonzero_empty_or_gate']} "
            "have empty_turns == gate_suppressed_turns; spoken+empty==virtual for "
            f"{ls_metrics['spoken_plus_empty_equals_virtual']['checked_rows']-ls_metrics['spoken_plus_empty_equals_virtual']['mismatch_count']}/{ls_metrics['spoken_plus_empty_equals_virtual']['checked_rows']} rows."
        ),
        "impact": (
            "The report table shows 'spoken 649 / empty 11 / gate suppressed 11' for 660 turns at 10 min; 11 is not "
            "an additional model empty-output count, it is exactly the gate-suppressed set. Empty output reliability "
            "and policy suppression are conflated."
        ),
        "recommendation": (
            "Keep separate counters: gate_suppressed_turns for policy suppression and model_empty_turns for actual "
            "empty outputs. Do not increment empty when suppressing; regenerate long_session JSON/CSV/report."
        ),
    })
    ev = ls_metrics["event_totals"]
    findings.append({
        "id": "R5-F6",
        "severity": "medium",
        "title": "Long-session report says P0/P1 events are nearly absent, but P1 occurs on ~35.6% of replayed turns.",
        "evidence": (
            f"Stored long_session_a72.json totals over {ev['turns']} turns: P0={ev['p0']}, P1={ev['p1']} "
            f"({ev['p1_share_of_turns']*100:.1f}%), P2={ev['p2']} ({ev['p2_share_of_turns']*100:.1f}%), "
            f"FILTERED={ev['filtered']}. LONG_SESSION_REPORT.md line 5 states user-priority P0/P1 events are "
            "'almost none' in the A7 synthetic pool."
        ),
        "impact": (
            "Only P0 is absent; P1 (direct questions, calls, corrections, topic changes) is one of the most frequent "
            "replay events. The report misstates coverage and may lead readers to assume user-priority replay is "
            "untested apart from the 9-case/45-Arbiter checks."
        ),
        "recommendation": (
            "Correct the report: P0=0, P1=6,585 (35.6%), P2=3,361 (18.2%), filtered=0; break down P1 subtypes and "
            "separate critical-case verification from pool coverage."
        ),
    })
    ur = ls_metrics["user_reply"]
    findings.append({
        "id": "R5-F7",
        "severity": "medium",
        "title": "Long-session '97-98% stable' user-reply claim is an unweighted session mean that hides one genre at ~50%.",
        "evidence": (
            f"Pooled stored rows: {ur['pooled_replies']}/{ur['pooled_user_turns']}={ur['pooled_rate']*100:.2f}%; "
            f"{ur['sessions_at_1_0']}/{ur['sessions_with_user_turns']} user-turn session groups are 1.0. "
            "Low rows: " + ", ".join(
                f"{x['genre']}/{x['mode']}/{x['duration_min']}m={x['estimated_replies']}/{x['user_turns']} ({x['user_reply_rate']})"
                for x in ur["low_reply_rows"]
            ) + f". These four rows total {ur['low_reply_total_estimated_replies']}/{ur['low_reply_total_turns']}."
        ),
        "impact": (
            "The 97.4-97.8% table values are means over 20 session-genre groups per duration, masking that "
            "strategy/single is near 50% at every duration while 19 other groups are near 100%. 'Stable 97-98%' "
            "overstates consistency and hides a genre-specific reply failure."
        ),
        "recommendation": (
            "Report pooled replies plus minimum/quantiles and per-genre breakdown; investigate why strategy/single "
            "G-method rows fail the refined user-response criterion; do not describe the rate as stable."
        ),
    })
    pf = ls_metrics["prefetch"]
    findings.append({
        "id": "R5-F8",
        "severity": "low",
        "title": "Long-session prefetch share divides by delivered tokens only and ignores cost of used prefetches.",
        "evidence": (
            f"Stored unused_prefetch_token_share uses unused/delivered: "
            + ", ".join(f"{d}m={pf['by_duration'][d]['recomputed_share_of_delivered']*100:.2f}%" for d in DURATIONS)
            + "; including unused in the denominator gives "
            + ", ".join(f"{d}m={pf['by_duration'][d]['share_if_total_includes_unused']*100:.2f}%" for d in DURATIONS)
            + f". Overall unused={pf['overall_unused']}, delivered={pf['overall_delivered_tokens']}."
        ),
        "impact": (
            "The report says unused tokens are ~6-8% of the whole, but of delivered+unused total they are 5.9-7.2%. "
            "Also, the replay counts prefetch calls separately but never credits successful prefetch hits as replacing "
            "an API call; api_calls equals spoken_turns in every row."
        ),
        "recommendation": (
            "Report both denominators; model reused prefetches as call savings or explicitly label long-session "
            "prefetch figures as additive unused-token overhead only."
        ),
    })
    return findings


def main():
    inputs = {}
    for rel in INPUT_RELS:
        p = STAGE / rel
        inputs[rel] = {"sha256": sha256_file(p), "bytes": p.stat().st_size}

    cost = load_json(RESULTS / "api_cost_simulation.json")
    pricing = load_json(STAGE / "data" / "official_pricing_20261223.json")
    csv_rows = load_csv(RESULTS / "api_cost_horizons.csv")
    ls = load_json(RESULTS / "long_session_a72.json")
    ls_csv = load_csv(RESULTS / "long_session_summary.csv")
    trace_lines = [json.loads(line) for line in (RESULTS / "LONG_SESSION_TRACES.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    cost_report = (STAGE / "API_COST_REALISTIC_REPORT.md").read_text(encoding="utf-8")
    ls_report = (STAGE / "LONG_SESSION_REPORT.md").read_text(encoding="utf-8")
    source_text = (STAGE / "scripts" / "simulate_cost_long_session_a72.py").read_text(encoding="utf-8")
    source_lines = source_line_numbers(source_text)

    scs = C.load_scenarios()
    a7_rows = list(C.load_a7_unique_rows().values())

    rec_stats = independent_fit_stats(a7_rows)
    checked_stats = verify_measured_stats(cost["measured_a7_stats"], rec_stats)
    cost_checks = verify_cost_arithmetic(cost, pricing, csv_rows)
    cost_report_check = verify_cost_report(cost_report, cost, csv_rows)
    ls_metrics = verify_long_session(ls, ls_csv, trace_lines)

    reproduced = reproduce_long_session(a7_rows, scs)
    reproduction = {
        "rows_exact": reproduced["rows"] == ls["rows"],
        "duration_summary_exact": reproduced["duration_summary"] == ls["duration_summary"],
        "traces_exact": reproduced["traces"] == ls["traces"],
        "sessions": reproduced["sessions"],
        "virtual_turns_total": reproduced["virtual_turns_total"],
        "simulated_virtual_hours": reproduced["simulated_virtual_hours"],
    }

    seed_probe = run_hashseed_probe()
    findings = build_findings(cost, ls_metrics, source_lines, seed_probe)

    single = cost["simulated_strategies"]["single"]
    duo = cost["simulated_strategies"]["duo"]
    strategy_metrics = {
        "single": {
            k: {
                "calls": single[k]["calls"], "cost_usd_off_peak": single[k]["cost_usd_off_peak"],
                "gate_suppressed_turns": single[k].get("gate_suppressed_turns"),
                "prefetch_calls": single[k].get("prefetch_calls"),
                "cancelled_prefetch_calls": single[k].get("cancelled_prefetch_calls"),
            } for k in ("A_batch1", "D_batch4", "G_dynamic_observed", "H_dynamic_lookahead", "I_dynamic_gate", "J_quality_first")
        },
        "duo": {
            k: {
                "calls": duo[k]["calls"], "cost_usd_off_peak": duo[k]["cost_usd_off_peak"],
                "gate_suppressed_turns": duo[k].get("gate_suppressed_turns"),
                "prefetch_calls": duo[k].get("prefetch_calls"),
                "cancelled_prefetch_calls": duo[k].get("cancelled_prefetch_calls"),
            } for k in ("A_batch1", "D_batch4", "G_dynamic_observed", "H_dynamic_lookahead", "I_dynamic_gate", "J_quality_first")
        },
        "savings_30h_cache50_offpeak_vs_A": cost["savings_30h_cache50_offpeak_vs_A"],
    }

    report = {
        "schema": "engawa-g19-a72-cost-long-session-audit-v1",
        "audit_id": AUDIT_ID,
        "date_jst": "2026-12-23",
        "model": MODEL,
        "mode": "bounded_cpu_only_post_hoc_audit",
        "retry_context": {
            "goal_id": "G19",
            "primary_failure_reason": PRIMARY_FAILURE_REASON,
            "alternative_method": ALTERNATIVE_METHOD,
            "new_model_generations": 0,
            "gpu_cu": 0.0,
            "gpu_session": None,
            "paid_api_calls": 0,
            "paid_api_usd": 0.0,
            "network_calls": 0,
            "canonical_ledger_edits": 0,
        },
        "inputs": inputs,
        "checks": {
            "a7_measured_stats_recomputed": checked_stats,
            "cost_arithmetic": cost_checks,
            "cost_report_tables": cost_report_check,
            "long_session_metrics": ls_metrics,
            "long_session_exact_reproduction": reproduction,
            "source_line_numbers": source_lines,
        },
        "strategy_metrics": strategy_metrics,
        "findings": findings,
        "finding_ids": [f["id"] for f in findings],
        "long_session_report_claims": {
            "stated_p0_p1_absent": "P0/P1イベントはA7合成プールにほとんど無い",
            "actual_p0": ls_metrics["event_totals"]["p0"],
            "actual_p1": ls_metrics["event_totals"]["p1"],
            "stated_user_reply_stable_97_98": True,
            "actual_pooled_user_reply_rate": ls_metrics["user_reply"]["pooled_rate"],
            "actual_low_user_reply_rows": len(ls_metrics["user_reply"]["low_reply_rows"]),
            "report_mentions_simulation_and_not_realtime": ("加速仮想リプレイ" in ls_report and "実時間" in ls_report),
        },
        "decision": {
            "goal_id": "G19",
            "status": "RESEARCHING",
            "achieved_claim": False,
            "reason": (
                "Audit is deterministic CPU-only post-hoc analysis of simulation artifacts. It does not add "
                "human/independent quality validation, direct DeepSeek API TTFT/usage/cache/billing, Android "
                "real-device E2E, or verified 2-3 s product speed. G19 remains RESEARCHING/unachieved."
            ),
        },
    }
    OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "audit": AUDIT_ID,
        "out": str(OUT_JSON),
        "findings": [f["id"] + ":" + f["severity"] for f in findings],
        "cost_stats_mismatches": len(checked_stats["mismatches"]),
        "cost_savings_mismatches": len(cost_checks["savings_formula"]["mismatches"]),
        "cost_report_mismatches": len(cost_report_check["mismatches"]),
        "long_session_mismatches": ls_metrics["mismatch_count_total"],
        "long_session_exact_reproduction": all(reproduction[k] for k in ("rows_exact", "duration_summary_exact", "traces_exact")),
        "seed_probe_errors": seed_probe["errors"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

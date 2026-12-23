#!/usr/bin/env python3
"""Stage A7.1 dynamic utterance-count / API-call / GPU policy simulation.

Grounded in measured A7/A7.1 DeepSeek rows (token usage, strict-parse success,
line counts) but the runtime policy simulation is SIMULATED and not a direct
API billing/latency measurement. GPU policy is rule-first; no online GPU calls.
"""
from __future__ import annotations
import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent
sys.path.insert(0, str(ROOT / "stage_a7" / "scripts"))
import evaluate_a7 as EV  # noqa: E402

SEED = 20261223
N_SIM = 2000
URGENT_KEYS = ["落下", "崩", "警告", "失敗", "成功", "消え", "攻撃", "発見", "急", "危"]
PRICE = {"offpeak": {"miss": 0.15, "out": 0.6}, "peak": {"miss": 0.30, "out": 1.2}}


def load_jsonl(path: Path):
    out = []
    if not path.exists():
        return out
    for line in path.open(encoding="utf-8"):
        if line.strip():
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def load_latest(paths):
    latest = {}
    for p in paths:
        for r in load_jsonl(Path(p)):
            latest[(r.get("scenario_id"), r.get("method"))] = r
    return latest


def classify_scene(sc):
    if sc.get("user_utterance"):
        return "user"
    obs = sc.get("screen", {}) or {}
    rc = str(obs.get("recent_change", "") or "")
    hud = obs.get("hud", {}) or {}
    important = (rc and rc != "画面の変化なし" and any(k in rc for k in URGENT_KEYS)) or bool(hud.get("warning"))
    if important:
        return "important"
    if sc["genre"] == "quiet" and (not rc or rc == "画面の変化なし"):
        return "quiet"
    return "calm"


def call_cost(row):
    t = row.get("tokens") or {}
    inp = int(t.get("input") or 0); out = int(t.get("output") or 0); rea = int(t.get("reasoning") or 0)
    return {
        "tokens": inp + out + rea,
        "offpeak": (inp * PRICE["offpeak"]["miss"] + (out + rea) * PRICE["offpeak"]["out"]) / 1e6,
        "peak": (inp * PRICE["peak"]["miss"] + (out + rea) * PRICE["peak"]["out"]) / 1e6,
        "input": inp, "output": out, "reasoning": rea,
    }


def build_attempt_pool(rows, method, n, rng):
    strict_rows = [r for r in rows if r.get("strict_parse") and not r.get("timed_out")]
    fail_rows = [r for r in rows if not r.get("strict_parse") or r.get("timed_out")]
    if not strict_rows:
        return None
    p_strict = len(strict_rows) / len(rows)
    pool = []
    for _ in range(n):
        ok = rng.random() < p_strict
        r = strict_rows[rng.randrange(len(strict_rows))] if ok else (fail_rows[rng.randrange(len(fail_rows))] if fail_rows else strict_rows[rng.randrange(len(strict_rows))])
        c = call_cost(r)
        pool.append({"ok": ok, "lines": max(0, int(r.get("line_count") or 1)) if ok else 0, "cost": c})
    return pool


def simulate(method, rows, turn_types, policy, rng, retries=1, keep_user_extras=False):
    pool = build_attempt_pool(rows, method, N_SIM * 4 + 100, rng)
    if pool is None:
        return None
    pidx = 0

    def do_call():
        nonlocal pidx
        calls = 0; ok = False; lines = 0
        for _ in range(retries + 1):
            calls += 1
            att = pool[pidx % len(pool)]; pidx += 1
            if att["ok"]:
                ok = True; lines = att["lines"]
                tok = att["cost"]["tokens"]; off = att["cost"]["offpeak"]; pe = att["cost"]["peak"]
                return ok, lines, tok, off, pe, calls
            tok = att["cost"]["tokens"]; off = att["cost"]["offpeak"]; pe = att["cost"]["peak"]
        return False, 0, tok, off, pe, calls

    calls = attempts_total = tokens = 0
    cost_off = cost_pe = 0.0
    displayed = 0; suppressed = 0; immediate_required = 0; immediate_served = 0
    wasted_lines = 0; buffer = 0; priority_calls = 0
    for turn in range(N_SIM):
        typ = turn_types[turn % len(turn_types)]
        if policy == "always_call":
            calls += 1
            ok, lines, tok, off, pe, att = do_call()
            attempts_total += att
            tokens += tok; cost_off += off; cost_pe += pe
            if typ in ("user", "important"):
                immediate_required += 1
                if ok and lines >= 1:
                    immediate_served += 1
            if ok and lines >= 1:
                displayed += 1
            continue
        if typ == "quiet":
            suppressed += 1
            if buffer > 0:
                wasted_lines += buffer; buffer = 0
            continue
        if typ == "user":
            immediate_required += 1
            if buffer > 0:
                wasted_lines += buffer; buffer = 0
            calls += 1; priority_calls += 1
            ok, lines, tok, off, pe, att = do_call()
            attempts_total += att
            tokens += tok; cost_off += off; cost_pe += pe
            if ok and lines >= 1:
                displayed += 1; immediate_served += 1
                extra = max(0, lines - 1)
                if keep_user_extras:
                    buffer = min(3, extra); wasted_lines += max(0, extra - buffer)
                else:
                    wasted_lines += extra
            continue
        if typ == "important":
            immediate_required += 1
            if buffer > 0:
                wasted_lines += buffer; buffer = 0
            calls += 1; priority_calls += 1
            ok, lines, tok, off, pe, att = do_call()
            attempts_total += att
            tokens += tok; cost_off += off; cost_pe += pe
            if ok and lines >= 1:
                displayed += 1; immediate_served += 1
                extra = max(0, lines - 1)
                buffer = min(3, extra); wasted_lines += max(0, extra - buffer)
            continue
        # calm
        if buffer > 0:
            displayed += 1; buffer -= 1
        else:
            calls += 1
            ok, lines, tok, off, pe, att = do_call()
            attempts_total += att
            tokens += tok; cost_off += off; cost_pe += pe
            if ok and lines >= 1:
                displayed += 1
                extra = max(0, lines - 1)
                buffer = min(3, extra); wasted_lines += max(0, extra - buffer)
    return {
        "method": method, "policy": policy, "simulated_turns": N_SIM,
        "calls": calls, "attempts_including_retries": attempts_total,
        "retry_rate_per_call": round((attempts_total - calls) / calls, 4) if calls else 0,
        "calls_per_turn": round(calls / N_SIM, 4),
        "tokens_total": tokens, "tokens_per_turn": round(tokens / N_SIM, 1),
        "est_cost_offpeak_usd": round(cost_off, 6), "est_cost_peak_usd": round(cost_pe, 6),
        "displayed_lines": displayed,
        "displayed_per_active_turn": round(displayed / max(1, N_SIM - suppressed), 4),
        "suppressed_quiet_turns": suppressed, "suppressed_rate": round(suppressed / N_SIM, 4),
        "immediate_required": immediate_required, "immediate_served": immediate_served,
        "immediate_served_rate": round(immediate_served / immediate_required, 4) if immediate_required else None,
        "priority_calls": priority_calls,
        "wasted_queued_lines": wasted_lines,
        "wasted_line_rate_of_generated": round(wasted_lines / max(1, displayed + wasted_lines), 4),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", default=str(ROOT / "stage_a7" / "data" / "scenarios_a7.jsonl"))
    ap.add_argument("--raw", nargs="+", default=[
        str(ROOT / "stage_a7" / "data" / "deepseek_raw.jsonl"),
        str(ROOT / "stage_a7" / "data" / "deepseek_extension.jsonl"),
        str(STAGE / "data" / "deepseek_mr_full.jsonl"),
    ])
    ap.add_argument("--out", default=str(STAGE / "results" / "dynamic_batch_policy.json"))
    args = ap.parse_args()
    scs = EV.load_scenarios(Path(args.scenarios))
    latest = load_latest(args.raw)
    rows_by_method = {}
    for (sid, m), r in latest.items():
        rows_by_method.setdefault(m, []).append(r)
    scene_types = [classify_scene(sc) for sc in scs.values()]
    type_counts = Counter(scene_types)
    # deterministic turn sequence shared by all policies/methods
    trng = random.Random(SEED)
    turn_types = [scene_types[trng.randrange(len(scene_types))] for _ in range(N_SIM)]
    methods = sorted(rows_by_method)
    policies = [("always_call", "always_call", False),
                ("dynamic_batch", "dynamic_batch", False),
                ("dynamic_batch_keep_user_extras", "dynamic_batch", True)]
    results = {}
    for m in methods:
        for label, policy, keep in policies:
            # Same seed per method across policies so the same attempt pool is consumed in order.
            rng = random.Random(SEED + sum(ord(c) for c in m) * 101)
            res = simulate(m, rows_by_method[m], turn_types, policy, rng, keep_user_extras=keep)
            if res:
                res["policy"] = label
                results[f"{m}|{label}"] = res
    reductions = {}
    for m in methods:
        a = results.get(f"{m}|always_call")
        for label in ("dynamic_batch", "dynamic_batch_keep_user_extras"):
            d = results.get(f"{m}|{label}")
            if not a or not d:
                continue
            reductions[f"{m}|{label}"] = {
                "calls_reduction_pct": round(100 * (1 - d["calls"] / a["calls"]), 2) if a["calls"] else None,
                "tokens_reduction_pct": round(100 * (1 - d["tokens_total"] / a["tokens_total"]), 2) if a["tokens_total"] else None,
                "cost_offpeak_reduction_pct": round(100 * (1 - d["est_cost_offpeak_usd"] / a["est_cost_offpeak_usd"]), 2) if a["est_cost_offpeak_usd"] else None,
                "immediate_served_rate_always": a["immediate_served_rate"],
                "immediate_served_rate_dynamic": d["immediate_served_rate"],
                "displayed_per_active_turn_always": a["displayed_per_active_turn"],
                "displayed_per_active_turn_dynamic": d["displayed_per_active_turn"],
            }
    # Prompt-switch estimate from measured row costs (per attempt, incl. failures) for H/D vs Q/R
    prompt_switch = {}
    for m in ["A", "D", "H", "Q", "R"]:
        rs = rows_by_method.get(m)
        if not rs:
            continue
        costs = [call_cost(r) for r in rs]
        strict_rs = [r for r in rs if r.get("strict_parse") and not r.get("timed_out")]
        prompt_switch[m] = {
            "rows": len(rs), "strict_rate": round(len(strict_rs) / len(rs), 4),
            "mean_tokens_per_attempt": round(sum(c["tokens"] for c in costs) / len(costs), 1),
            "mean_input_tokens_per_attempt": round(sum(c["input"] for c in costs) / len(costs), 1),
            "mean_output_tokens_per_attempt": round(sum(c["output"] for c in costs) / len(costs), 1),
            "mean_reasoning_tokens_per_attempt": round(sum(c["reasoning"] for c in costs) / len(costs), 1),
            "est_cost_offpeak_per_attempt_usd": round(sum(c["offpeak"] for c in costs) / len(costs), 8),
            "est_tokens_per_100_valid_lines": round(100 * sum(c["tokens"] for c in costs) / max(1, sum(int(r.get("line_count") or 0) for r in strict_rs)), 1),
        }
    if "H" in prompt_switch and "Q" in prompt_switch:
        prompt_switch["Q_vs_H"] = {
            "input_reduction_pct": round(100 * (1 - prompt_switch["Q"]["mean_input_tokens_per_attempt"] / prompt_switch["H"]["mean_input_tokens_per_attempt"]), 2),
            "total_token_reduction_pct": round(100 * (1 - prompt_switch["Q"]["mean_tokens_per_attempt"] / prompt_switch["H"]["mean_tokens_per_attempt"]), 2),
            "cost_offpeak_reduction_pct": round(100 * (1 - prompt_switch["Q"]["est_cost_offpeak_per_attempt_usd"] / prompt_switch["H"]["est_cost_offpeak_per_attempt_usd"]), 2) if prompt_switch["H"]["est_cost_offpeak_per_attempt_usd"] else None,
            "strict_rate_delta": round(prompt_switch["Q"]["strict_rate"] - prompt_switch["H"]["strict_rate"], 4),
        }
    gate_sensitivity = {}
    quiet_emp = type_counts.get("quiet", 0) / len(scene_types)
    for quiet_frac in (0.1, 0.2, 0.4, 0.6):
        gate_sensitivity[str(quiet_frac)] = {"calls_reduction_pct": round(100 * quiet_frac, 1),
                                             "note": "hypothetical quiet-turn fraction; empirical 100-scene fraction is %.4f" % quiet_emp}
    gpu_policy = {
        "online_gpu_calls": 0,
        "rationale": "All runtime gates (user priority, quiet suppression, important-change check, batch/queue decisions) are deterministic rules on observable features. No online cloud GPU call is permitted.",
        "existing_t4_r14_dynamic_batch": "A7 T4 weak-label R14 4-class: rule 68.4% vs mlp_h64 65.5% (fallback 68.9%, coverage 45.6%); learned head did not improve over rule on this task.",
        "on_device_candidate": "rule-first; optional mlp_h64 (29.82KB) only if a future registered experiment shows benefit on real labels and device latency budget; not deployed.",
        "future_gpu_experiment_rule": "Must be registered as unique PENDING in stage_a7_1/EXPERIMENT_REGISTRY.json before scout/worker may allocate GPU; COMPLETED experiments cannot be auto-reclaimed.",
    }
    out = {
        "schema": "engawa-a7-1-dynamic-batch-policy-v1",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "note": "Simulated runtime policy over measured DeepSeek row distributions (tokens, strict success, line count). NOT direct API billing/latency; paid API 0/$0. T3/OpenCode wall time not used as API latency.",
        "scenario_type_distribution": dict(type_counts),
        "scene_type_priority": {"user": "immediate 1-2 lines, highest priority, no silence",
                                "important": "immediate 1-2 lines, discard queued lookahead, extras may queue only for the new scene",
                                "calm": "batch/queue 2-4 lines amortized across turns via lookahead queue",
                                "quiet": "device-side gate suppresses API call (lines: 0) until user/important event or interval"},
        "simulation_assumptions": {
            "n_turns": N_SIM, "seed": SEED, "max_retries": 1,
            "turn_sequence": "2000 turns sampled once from the empirical 100-scene type distribution; shared across all methods and policies.",
            "call_outcomes": "pre-generated per method by bootstrap from actual rows: strict success draws from strict rows, failure from non-strict rows; both policies consume the same outcome sequence so call differences reflect policy only.",
            "cost_model": "official price snapshot assumptions: all input as cache miss; reasoning added to output. NOT actual billing.",
            "buffer_cap": 3,
            "variants": {"dynamic_batch": "user-turn extras discarded (conservative: avoids talking over user); important/calm extras queued",
                         "dynamic_batch_keep_user_extras": "user-turn extras capped at 3 queued (higher talkativeness risk; may be stale)"},
            "limitations": ["Simulation only; prompt compliance with 1-2 line requests is not assumed for cost savings.",
                            "Display timing/expiry within a turn is not modeled here; see results/conversation_recovery.json for state-machine replay.",
                            "Measured T3/OpenCode wall time is not direct API latency."],
        },
        "results": results,
        "reductions_vs_always_call": reductions,
        "prompt_switch_estimates": prompt_switch,
        "quiet_gate_sensitivity": gate_sensitivity,
        "gpu_policy": gpu_policy,
        "recommended_policy": {
            "prompt_default": "Q (compact input) with H/D fallback for quality-first; final choice requires human/independent evaluation because rule-score gaps are proxy only.",
            "max_lines_per_call": 4, "queued_lookahead_ttl_ms": 8000,
            "device_gate": ["suppress on quiet/no-change/no-user", "never suppress user question or important screen change"],
            "queued_extras_on_user_turn": "discard by default (conservative); keep only behind a separate prompt/cancel test",
            "gpu": "no online cloud GPU; rule-first gate; registered PENDING experiments only",
        },
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A71_POLICY_DONE", json.dumps({"scene_types": dict(type_counts),
                                         "sample_reductions": {k: v for k, v in reductions.items() if k.startswith(("H|", "Q|", "R|", "D|"))}}, ensure_ascii=False))


if __name__ == "__main__":
    main()

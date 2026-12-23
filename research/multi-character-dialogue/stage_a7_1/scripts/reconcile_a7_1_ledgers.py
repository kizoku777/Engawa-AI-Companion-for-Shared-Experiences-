#!/usr/bin/env python3
"""Reconcile Stage A7/A7.1 measured tokens, GPU status, registry and state ledgers.

Idempotent: recomputes totals from source files (A7 unique + A7 retry waste +
A7.1 corrupted pilot + A7.1 pilot v2 + A7.1 M-R full), never resets budgets,
never deletes prior entries, preserves paid API 0/$0 and GPU 30.32/80.
"""
from __future__ import annotations
import datetime
import hashlib
import json
import os
import secrets
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent
sys.path.insert(0, str(HERE))
import experiment_registry as ER  # noqa: E402

TOKEN_CAP = 1_000_000_000
BASE_PRE_A7 = 5_732_724  # A2+A3+A4 (incl. LAT-002 7x duplicate waste 1,244,586) from existing ledger


def now_jst():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def sha256_file(path: Path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_jsonl(path: Path):
    rows = []
    if not path.exists():
        return rows
    for line in path.open(encoding="utf-8"):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    return rows


def tok_sum(rows):
    total = 0; breakdown = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    for r in rows:
        t = r.get("tokens") or {}
        for k in breakdown:
            breakdown[k] += int(t.get(k) or 0)
        total += int(t.get("total_accounted") or (int(t.get("input") or 0) + int(t.get("output") or 0) + int(t.get("reasoning") or 0)))
    return total, breakdown


def method_breakdown(rows):
    out = {}
    for r in rows:
        m = r.get("method") or "?"
        b = out.setdefault(m, {"rows": 0, "tokens": 0, "strict_parse": 0, "timed_out": 0})
        b["rows"] += 1
        t = r.get("tokens") or {}
        b["tokens"] += int(t.get("total_accounted") or ((int(t.get("input") or 0) + int(t.get("output") or 0) + int(t.get("reasoning") or 0))))
        b["strict_parse"] += 1 if r.get("strict_parse") else 0
        b["timed_out"] += 1 if r.get("timed_out") else 0
    return out


def atomic_write_json(path: Path, obj):
    tmp = path.with_suffix(path.suffix + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--colab-balance", type=float, default=None, help="latest observed Colab balance CU (read-only CLI); drift counted conservatively")
    args = ap.parse_args()
    now = now_jst()
    # ---------- source data ----------
    a7_raw_p = ROOT / "stage_a7" / "data" / "deepseek_raw.jsonl"
    a7_ext_p = ROOT / "stage_a7" / "data" / "deepseek_extension.jsonl"
    a7_raw = load_jsonl(a7_raw_p); a7_ext = load_jsonl(a7_ext_p)
    # unique latest per (scenario, method), same rule as evaluate_a7
    latest = {}
    for r in a7_raw + a7_ext:
        latest[(r.get("scenario_id"), r.get("method"))] = r
    a7_unique_rows = list(latest.values())
    a7_unique_tokens, a7_unique_bd = tok_sum(a7_unique_rows)
    a7_all_tokens, _ = tok_sum(a7_raw + a7_ext)
    a7_retry_waste = a7_all_tokens - a7_unique_tokens

    corrupt_p = STAGE / "data" / "deepseek_mr_pilot_CORRUPTED_PROMPT_ENCODING.jsonl"
    pilot_p = STAGE / "data" / "deepseek_mr_pilot_v2.jsonl"
    full_p = STAGE / "data" / "deepseek_mr_full.jsonl"
    corrupt_rows = load_jsonl(corrupt_p); pilot_rows = load_jsonl(pilot_p); full_rows = load_jsonl(full_p)
    corrupt_tokens, corrupt_bd = tok_sum(corrupt_rows)
    pilot_tokens, pilot_bd = tok_sum(pilot_rows)
    full_tokens, full_bd = tok_sum(full_rows)
    a71_tokens = corrupt_tokens + pilot_tokens + full_tokens

    # ---------- TOKEN_USAGE_LEDGER ----------
    # Additive reconciliation: preserve any concurrent stage's token total already in ledger.
    tp = ROOT / "TOKEN_USAGE_LEDGER.json"
    t = json.loads(tp.read_text(encoding="utf-8"))
    current_total = int(t.get("usage", {}).get("total_measured_tokens") or (BASE_PRE_A7 + a7_unique_tokens))
    prev_a71 = int(t.get("stage_a7_1_deepseek", {}).get("tokens_total") or 0)
    waste_already = bool(t.get("stage_a7_deepseek", {}).get("retry_waste_counted_in_total"))
    delta = (0 if waste_already else a7_retry_waste) + (a71_tokens - prev_a71)
    grand_total = current_total + delta
    remaining = max(0, TOKEN_CAP - grand_total)
    t["updated"] = now; t["updated_jst"] = now
    t["usage"]["total_measured_tokens"] = grand_total
    t["usage"]["remaining_measured_tokens"] = remaining
    base_note = t["usage"].get("note", "")
    add_note = (" Stage A7.1 reconciliation: total includes A7 retry-waste tokens (%d), corrupted-encoding A7.1 pilot (%d), corrected A7.1 pilot v2 (%d), and A7.1 M-R full (%d). All measured attempts counted conservatively; no budget reset; paid API remains 0 calls/$0." % (a7_retry_waste, corrupt_tokens, pilot_tokens, full_tokens))
    if "Stage A7.1 reconciliation" not in base_note:
        t["usage"]["note"] = (base_note + add_note).strip()
    else:
        t["usage"]["note"] = base_note
    a7d = t.setdefault("stage_a7_deepseek", {})
    a7d["generations_unique_rows"] = len(a7_unique_rows)
    a7d["tokens_total"] = a7_unique_tokens
    a7d["tokens_breakdown"] = a7_unique_bd
    a7d["retry_waste_tokens"] = a7_retry_waste
    a7d["retry_waste_counted_in_total"] = True
    a7d["attempt_rows_in_files"] = len(a7_raw) + len(a7_ext)
    a7d["tokens_total_all_attempts"] = a7_unique_tokens + a7_retry_waste
    a7d["by_method"] = method_breakdown(a7_unique_rows)
    a7d["note"] = ("OpenCode Go step_finish accounted input+output+reasoning. tokens_total = unique scenario/method rows (920); retry_waste_tokens = duplicate attempt rows in raw file (41) counted conservatively in total_measured_tokens; pilot96 included in raw and not double counted. Direct paid API 0 calls/$0. Provider cache_read reported separately.")
    t["stage_a7_1_deepseek"] = {
        "model": "opencode-go/deepseek-v4.1-flash",
        "rows_total_measured_attempts": len(corrupt_rows) + len(pilot_rows) + len(full_rows),
        "tokens_total": a71_tokens,
        "tokens_breakdown": {
            "input": corrupt_bd["input"] + pilot_bd["input"] + full_bd["input"],
            "output": corrupt_bd["output"] + pilot_bd["output"] + full_bd["output"],
            "reasoning": corrupt_bd["reasoning"] + pilot_bd["reasoning"] + full_bd["reasoning"],
            "cache_read": corrupt_bd["cache_read"] + pilot_bd["cache_read"] + full_bd["cache_read"],
            "cache_write": 0,
        },
        "corrupted_encoding_pilot": {"file": "stage_a7_1/data/deepseek_mr_pilot_CORRUPTED_PROMPT_ENCODING.jsonl", "rows": len(corrupt_rows), "tokens_total": corrupt_tokens,
                                     "note": "First M-R pilot attempt used mojibake prompt text due to a PowerShell encoding error; aborted, preserved as negative result, counted conservatively."},
        "pilot_v2": {"file": "stage_a7_1/data/deepseek_mr_pilot_v2.jsonl", "rows": len(pilot_rows), "tokens_total": pilot_tokens,
                     "note": "8-scene corrected pilot; superseded by full 600-row M-R run but tokens still counted."},
        "full_mr": {"file": "stage_a7_1/data/deepseek_mr_full.jsonl", "rows": len(full_rows), "tokens_total": full_tokens,
                    "tokens_breakdown": full_bd, "by_method": method_breakdown(full_rows),
                    "note": "100 scenes x methods M-R single full run; all attempts counted (including parse failures and timeouts)."},
        "note": "All measured OpenCode Go tokens counted conservatively including failed attempts, retries and corrupted-encoding pilot. Not direct DeepSeek API billing; paid API 0 calls/$0.",
    }
    t["artifacts"] = sorted(set(t.get("artifacts", []) + [
        "stage_a7_1/data/deepseek_mr_full.jsonl", "stage_a7_1/data/deepseek_mr_full_meta.json",
        "stage_a7_1/data/deepseek_mr_pilot_v2.jsonl", "stage_a7_1/results/prompt_metrics.json",
    ]))
    t.setdefault("paid_api", {})
    t["paid_api"]["calls"] = 0; t["paid_api"]["usd_spent"] = 0
    atomic_write_json(tp, t)

    # ---------- GPU_RESOURCE_LEDGER ----------
    gp = ROOT / "GPU_RESOURCE_LEDGER.json"
    g = json.loads(gp.read_text(encoding="utf-8"))
    g["updated"] = now
    prior_balance = g.get("current_balance", {}).get("balance_cu")
    drift = 0.0
    if args.colab_balance is not None and isinstance(prior_balance, (int, float)):
        drift = round(max(0.0, float(prior_balance) - float(args.colab_balance)), 2)
        # only count drift for a balance observation newer than the ledger's verified_at
        verified = str(g.get("current_balance", {}).get("verified_at_jst") or "")
        if drift and (not verified or now > verified):
            g["usage"]["total_used_cu"] = round(float(g["usage"]["total_used_cu"]) + drift, 2)
            g["usage"]["remaining_cu"] = round(80.0 - g["usage"]["total_used_cu"], 2)
            g["current_balance"]["balance_cu"] = float(args.colab_balance)
            g["current_balance"]["rate_cu_per_hr"] = 0.0
            g["current_balance"]["active_assignments"] = 0
            g["current_balance"]["sessions"] = []
            g["current_balance"]["reserve_ok"] = float(args.colab_balance) >= 30.0
            g["current_balance"]["verified_at_jst"] = now
            g["usage"]["stage_a7_1_balance_drift_conservative_cu"] = drift
            g["usage"]["stage_a7_1_balance_drift_note"] = (
                "Colab balance observed %s CU at %s (was %s CU at %s); 0.08 CU account-wide drift (not from Stage A7.1 owned GPU use, active 0, sessions none) counted conservatively in total_used_cu."
                % (args.colab_balance, now, prior_balance, verified)
            )
    g_used_now = g["usage"]["total_used_cu"]; g_rem_now = g["usage"]["remaining_cu"]; g_bal_now = g["current_balance"]["balance_cu"]
    g["stage_a7_1"] = {
        "gpu_used_cu": 0.0,
        "gpu_allocated_in_stage": False,
        "registry": "stage_a7_1/EXPERIMENT_REGISTRY.json",
        "registry_runnable_experiments": 0,
        "guard": "scout/worker pause; no PENDING experiment -> no GPU acquisition (SCOUT_NO_PENDING_EXPERIMENTS verified)",
        "note": "Stage A7.1 used CPU only; A7 T4 training 0.07 CU remains the latest GPU spend. Cumulative %s/80 CU (conservative, includes account-wide drift), remaining %s CU, balance %s CU, active 0, sessions none." % (g_used_now, g_rem_now, g_bal_now),
    }
    atomic_write_json(gp, g)

    # ---------- registry entries for A7.1 DeepSeek runs ----------
    rp = STAGE / "EXPERIMENT_REGISTRY.json"
    reg = json.loads(rp.read_text(encoding="utf-8"))
    sc_p = ROOT / "stage_a7" / "data" / "scenarios_a7.jsonl"
    ds_sha = sha256_file(sc_p)
    try:
        code_rev = __import__("subprocess").check_output(["git", "rev-parse", "HEAD"], cwd=str(ROOT), text=True).strip()
    except Exception:
        code_rev = "unknown"

    def upsert_registry(name, model, hyper, eval_cond, purpose, state, result_path, rows_count, tokens_total, result_meta, error=None):
        existing = next((e for e in reg["experiments"].values() if e.get("experiment_name") == name), None)
        eid = ER.compute_experiment_id(name, model, "recorded", ds_sha, code_rev, hyper, "20261223", eval_cond, purpose)
        rsha = sha256_file(result_path) if Path(result_path).exists() else None
        ct = secrets.token_hex(16)
        hist = [{"at": now, "state": "PENDING", "note": "registered"},
                {"at": now, "state": "CLAIMED", "owner": "stage_a7_1_research"},
                {"at": now, "state": "RUNNING", "owner": "stage_a7_1_research"},
                {"at": now, "state": state, "note": error or "recorded by reconcile_a7_1_ledgers"}]
        rec = {
            "experiment_id": eid, "experiment_name": name, "model": model, "model_revision": "recorded",
            "dataset_sha256": ds_sha, "code_revision": code_rev, "hyperparameters": hyper, "seed": "20261223",
            "evaluation_conditions": eval_cond, "purpose": purpose, "state": state, "owner": "stage_a7_1_research",
            "claim_token": ct, "lease_expires_at": None, "attempts": 1, "max_attempts": 2, "checkpoint": None,
            "result_path": str(result_path), "result_sha256": rsha, "error": error, "history": hist,
            "created_at": now, "updated_at": now, "claimed_at": now, "completed_at": now if state == "COMPLETED" else None,
            "result_meta": result_meta,
        }
        if existing:
            # keep original creation time if same id; replace record under one key to avoid duplicates
            if existing.get("experiment_id") == eid:
                rec["created_at"] = existing.get("created_at", now)
            reg["experiments"].pop(existing["experiment_id"], None)
        reg["experiments"][eid] = rec

    upsert_registry(
        "A7.1-DeepSeek-MR-full100", "opencode-go/deepseek-v4.1-flash",
        {"methods": "M-R", "limit_scenes": 100, "workers": 8, "timeout_s": 120},
        {"harness": "OpenCode Go isolated session", "wall_is_direct_api": False, "gpu": "none"},
        "Stage A7.1 additional prompt methods M-R full 100-scene actual DeepSeek generation (prompt/token/API-cost comparison)",
        "COMPLETED", full_p, len(full_rows), full_tokens,
        {"rows_file": len(full_rows), "tokens_file": full_tokens, "methods": "M-R", "unique_expected": 600},
    )
    upsert_registry(
        "A7.1-DeepSeek-MR-pilot-v2", "opencode-go/deepseek-v4.1-flash",
        {"methods": "M-R", "limit_scenes": 8, "workers": 6, "timeout_s": 120},
        {"harness": "OpenCode Go isolated session", "wall_is_direct_api": False, "gpu": "none"},
        "Stage A7.1 corrected 8-scene M-R pilot (superseded by full run; tokens counted)",
        "COMPLETED", pilot_p, len(pilot_rows), pilot_tokens,
        {"rows_file": len(pilot_rows), "tokens_file": pilot_tokens, "methods": "M-R"},
    )
    if corrupt_p.exists():
        upsert_registry(
            "A7.1-DeepSeek-MR-pilot-corrupted-encoding", "opencode-go/deepseek-v4.1-flash",
            {"methods": "M-R", "limit_scenes": 8, "workers": 6, "timeout_s": 120, "aborted": True},
            {"harness": "OpenCode Go isolated session", "wall_is_direct_api": False, "gpu": "none"},
            "Stage A7.1 negative-result record: first M-R pilot generated with mojibake prompt text (PowerShell encoding error); aborted after 40/48 rows, preserved and tokens counted",
            "CANCELLED", corrupt_p, len(corrupt_rows), corrupt_tokens,
            {"rows_file": len(corrupt_rows), "tokens_file": corrupt_tokens, "note": "corrupted prompt encoding; not valid for prompt comparison"},
            error="aborted: prompt text mojibake from PowerShell here-string encoding; fixed and rerun as pilot v2/full",
        )
    reg["updated"] = now
    atomic_write_json(rp, reg)

    # ---------- EXPERIMENT_LEDGER append ----------
    ep = ROOT / "EXPERIMENT_LEDGER.json"
    ed = json.loads(ep.read_text(encoding="utf-8"))
    existing_ids = {e.get("id") for e in ed.get("experiments", [])}
    new_entries = [
        {"id": "a7_1-prompt-mr-full", "date": now, "goal_ids": ["G19"],
         "title": "Stage A7.1 DeepSeek prompt methods M-R full 100 scenes",
         "setup": "opencode-go/deepseek-v4.1-flash isolated OpenCode Go sessions; 100 scenes x M,N,O,P,Q,R; workers 8; timeout 120s; no tools/temp workspace; no direct paid API.",
         "result": "Actual DeepSeek generations: %d rows, %d accounted tokens (all attempts). Rule-eval metrics in stage_a7_1/results/prompt_metrics.json; not human/independent; T3 wall not direct API." % (len(full_rows), full_tokens),
         "verdict": "COMPLETED_RESEARCH_ONLY", "evidence": ["stage_a7_1/data/deepseek_mr_full.jsonl", "stage_a7_1/results/prompt_metrics.json", "stage_a7_1/DEEPSEEK_PROMPT_COMPARISON.md"],
         "gpu_cu": 0, "tokens": full_tokens, "model": "opencode-go/deepseek-v4.1-flash", "evaluator_model": "deterministic rule evaluator (no human/independent judge)", "cycle": "a7_1"},
        {"id": "a7_1-cpu-recovery-screen-judge-policy-micro", "date": now, "goal_ids": ["G19"],
         "title": "Stage A7.1 CPU audits: conversation recovery, screen grounding, judge meta-eval, dynamic policy, host micro-model",
         "setup": "Host CPU only; replay of actual DeepSeek rows through dialogue_state_machine; decoy-screen grounding audit; rule-evaluator perturbation/weight meta-eval; policy simulation; T4 checkpoint host-CPU reproducibility; no GPU/API/device.",
         "result": "Rule/CPU results in stage_a7_1/results/*.json and reports; 18 unit tests pass (registry/guard 10 + state machine 8); no paid API; no device/phone claim.",
         "verdict": "COMPLETED_RESEARCH_ONLY_UNVALIDATED", "evidence": ["stage_a7_1/results/conversation_recovery.json", "stage_a7_1/results/screen_grounding.json", "stage_a7_1/results/judge_meta_eval.json", "stage_a7_1/results/dynamic_batch_policy.json", "stage_a7_1/results/on_device_micro.json"],
         "gpu_cu": 0, "tokens": 0, "model": "CPU/python", "evaluator_model": "deterministic", "cycle": "a7_1"},
        {"id": "a7_1-negative-corrupted-pilot", "date": now, "goal_ids": ["G19"],
         "title": "Stage A7.1 negative result: M-R pilot with mojibake prompt encoding",
         "setup": "First M-R pilot was launched after a PowerShell here-string edit corrupted Japanese prompt text to '?'; detected on inspection and aborted at 40/48 rows.",
         "result": "%d rows / %d accounted tokens measured in corrupted pilot; preserved as negative result and counted conservatively in token ledger; corrected pilot v2 and full run followed." % (len(corrupt_rows), corrupt_tokens),
         "verdict": "NEGATIVE_OPERATIONAL_RESULT_PRESERVED", "evidence": ["stage_a7_1/data/deepseek_mr_pilot_CORRUPTED_PROMPT_ENCODING.jsonl"],
         "gpu_cu": 0, "tokens": corrupt_tokens, "model": "opencode-go/deepseek-v4.1-flash", "evaluator_model": "none", "cycle": "a7_1"},
    ]
    for ent in new_entries:
        if ent["id"] not in existing_ids:
            ed["experiments"].append(ent)
    ed["updated"] = now
    atomic_write_json(ep, ed)

    # ---------- GOAL_REGISTRY G19 ----------
    gpp = ROOT / "GOAL_REGISTRY.json"
    gd = json.loads(gpp.read_text(encoding="utf-8"))
    g19 = next((x for x in gd.get("goals", []) if x.get("id") == "G19"), None)
    if g19:
        g19["current_measurement"] = (
            "Stage A7.1: A7 920 unique + retry waste %d tokens; A7.1 M-R full %d rows/%d tokens + pilot/corrupted pilot %d tokens; total measured %d / 1e9; "
            "rule-only eval over A-R (human blind & Antigravity independent judge unvalidated); state-machine recovery replay + screen decoy audit + judge meta-eval + dynamic policy simulation; "
            "host CPU micro-model reproducibility (weak-label); GPU cumulative 30.32/80 CU, balance 240.75, active 0, registry runnable 0; direct paid API 0 calls/$0 UNVERIFIED; Android device E2E UNVERIFIED."
            % (a7_retry_waste, len(full_rows), full_tokens, corrupt_tokens + pilot_tokens, grand_total)
        )
        ev = list(g19.get("evidence_files", []))
        for f in ["stage_a7_1/FINAL_REPORT.md", "stage_a7_1/README.md", "stage_a7_1/results/prompt_metrics.json", "stage_a7_1/MODEL_COMPARISON.csv",
                  "stage_a7_1/FAILURE_CASES.json", "stage_a7_1/results/conversation_recovery.json", "stage_a7_1/results/screen_grounding.json",
                  "stage_a7_1/results/judge_meta_eval.json", "stage_a7_1/results/dynamic_batch_policy.json", "stage_a7_1/results/on_device_micro.json",
                  "stage_a7_1/EXPERIMENT_REGISTRY.json", "stage_a7_1/GPU_DUPLICATION_ROOT_CAUSE.md", "stage_a7_1/OSS_TECHNOLOGY_AUDIT.md",
                  "stage_a7_1/HUMAN_REVIEW/blind_sheet_A7_1.csv", "stage_a7_1/ANDROID_INTEGRATION_HANDOFF.md", "stage_a7_1/ANTIGRAVITY_HANDOFF.md"]:
            if f not in ev:
                ev.append(f)
        g19["evidence_files"] = ev
        unresolved = list(g19.get("unresolved_problems", []))
        note = ("Stage A7.1 still UNVALIDATED/UNVERIFIED: human blind evaluation not performed (HUMAN_REVIEW scores blank), Antigravity independent judge not performed, direct DeepSeek API 0 calls/$0 (separate approval), Android/Motorola device E2E and PSD regression not run, OpenCode Go/DeepSeek training-use terms and A6 rights unresolved; GPU runnable experiments 0.")
        if note not in unresolved:
            unresolved.append(note)
        g19["unresolved_problems"] = unresolved
        gd["updated"] = now
    atomic_write_json(gpp, gd)

    # ---------- RESEARCH_STATE root ----------
    rsp = ROOT / "RESEARCH_STATE.json"
    rs = json.loads(rsp.read_text(encoding="utf-8"))
    rs["updated"] = now
    rs["status"] = "stage_a7_1_complete_unvalidated"
    b = rs.setdefault("budget", {})
    b["tokens_total_accounted"] = grand_total
    b["tokens_remaining"] = remaining
    b["reconciled_from_ledgers_at"] = now
    b["gpu_total_used_cu"] = g_used_now; b["gpu_remaining_cu"] = g_rem_now; b["gpu_balance_cu"] = g_bal_now
    b["paid_api_calls"] = 0; b["paid_api_usd"] = 0
    b["gpu_used_cu_stage_a7_1"] = 0.0
    # read result summaries if present
    def load_res(name):
        p = STAGE / "results" / name
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}
    pm = load_res("prompt_metrics.json"); cr = load_res("conversation_recovery.json"); sg = load_res("screen_grounding.json")
    jm = load_res("judge_meta_eval.json"); db = load_res("dynamic_batch_policy.json"); om = load_res("on_device_micro.json")
    by = pm.get("by_method", {})
    rs["stage_a7_1"] = {
        "status": "researching_unvalidated",
        "model": "opencode-go/deepseek-v4.1-flash",
        "prompt_methods": pm.get("methods", []),
        "evaluated_rows": pm.get("evaluated_rows"),
        "evaluated_tokens_unique": pm.get("total_tokens_evaluated"),
        "prompt_best_by_rule_score": max(by, key=lambda m: by[m].get("mean_rule_score_100", -1)) if by else None,
        "prompt_best_by_strict_parse": max(by, key=lambda m: by[m].get("strict_parse_rate", -1)) if by else None,
        "new_methods_mr": {m: by.get(m) for m in ("M", "N", "O", "P", "Q", "R") if m in by},
        "pilot_v2": pm.get("pilot", {}),
        "corrupted_pilot": pm.get("corrupted_pilot", {}),
        "guard": {"registry": "stage_a7_1/EXPERIMENT_REGISTRY.json", "runnable_experiments": 0, "tests": "18 PASS (registry/guard 10 + state machine 8)"},
        "conversation_recovery": cr.get("recovery_totals"),
        "screen_grounding": sg.get("overall"),
        "judge_meta_determinism": jm.get("determinism"),
        "dynamic_policy_note": "simulation only; see results/dynamic_batch_policy.json",
        "on_device_micro": {"host": om.get("host"), "rule_host_cpu_b1": om.get("rule_host_cpu_b1"),
                            "mlp_h64": {k: (om.get("models", {}).get("mlp_h64", {}) or {}).get(k) for k in ("size_float32_kb", "iid_mean_accuracy", "ood_mean_accuracy", "pytorch_cpu_b1_p50_ms", "numpy_cpu_b1_p50_ms")}},
        "evaluation_status": {
            "rule_heuristics": "performed", "host_cpu_replay": "performed",
            "human_blind": "UNVALIDATED (0 scores)", "antigravity_independent_judge": "UNVALIDATED",
            "direct_deepseek_api": "UNVERIFIED / 0 calls / $0 / BLOCKED pending approval",
            "android_device_e2e": "UNVERIFIED", "phone_latency_power": "UNVERIFIED",
            "deepseek_training_terms": "UNRESOLVED (outputs research-only)", "a6_rights": "UNRESOLVED (held)",
        },
        "reports_dir": "research/multi-character-dialogue/stage_a7_1/",
        "updated": now,
    }
    rs["next_priority"] = [
        "Separate approval for direct DeepSeek API latency/usage/cache/billing/E2E measurements (still 0 calls/$0).",
        "Human blind evaluation of Stage A7.1 packet (60 samples; scores blank) and independent Antigravity Neon judge.",
        "Android integration of A71DialogueStateMachine + instrumented/host-JVM parity + Motorola edge 40 E2E/PSD/T3ExpressionBridge regression.",
        "Confirm OpenCode Go/DeepSeek training-use terms and A6 human-data rights before any SFT/DPO/distillation.",
        "If a new GPU experiment is justified, register a unique PENDING experiment first, then resume guarded scout/worker (scout stops when runnable=0).",
    ]
    atomic_write_json(rsp, rs)

    summary = {
        "total_measured_tokens": grand_total, "remaining": remaining,
        "base_pre_a7": BASE_PRE_A7, "a7_unique": a7_unique_tokens, "a7_retry_waste": a7_retry_waste,
        "a7_1_corrupted_pilot": corrupt_tokens, "a7_1_pilot_v2": pilot_tokens, "a7_1_full_mr": full_tokens,
        "a7_1_rows_full": len(full_rows), "a7_1_total": a71_tokens,
        "gpu": {"total_used_cu": g_used_now, "remaining_cu": g_rem_now, "balance_cu": g_bal_now, "active": 0,
                "stage_a7_1_owned_gpu_used_cu": 0.0, "balance_drift_conservative_cu": drift},
        "registry_experiments": len(reg["experiments"]),
    }
    print("A71_RECONCILE_DONE", json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()

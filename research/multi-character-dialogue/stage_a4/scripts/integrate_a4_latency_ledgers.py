#!/usr/bin/env python3
"""Integrate A4 latency/E2 top-priority directive into canonical ledgers.

Idempotent. Restores A4-E1 measured token total (workflow stale in-memory overwrite
had reverted 4,099,547 -> 3,975,149), registers G18 (2-3s whole-generation speed)
at top priority, and optionally ingests a completed GPU latency/E2 run directory
into token/GPU/experiment ledgers with explicit owned vs account-side accounting.
"""
from __future__ import annotations
import argparse
import datetime
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # stage_a4
RESEARCH = ROOT.parent


def now_iso():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def read_json(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {} if default is None else default


def write_json(p: Path, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


G18 = {
    "id": "G18",
    "title": "会話生成全体の2〜3秒以内高速化（最優先追加指令）",
    "status": "RESEARCHING",
    "priority": "TOP",
    "owner": "A4 latency/E2 GPU benchmark",
    "achievement_criteria": (
        "Real OSS model GPU run on owned Colab GPU: first meaningful utterance P50 <= 1s; "
        "request-start -> all-utterance full generation P95 <= 3s (stretch <= 2s); normal display gap "
        "0.15-0.60s; user interrupt processing <= 100ms. Not TTFT-only. Compare caps 24/48/64/96/128, "
        "json_min/ndjson/custom, 2-4 short utterances, single & duo, non-thinking, streaming, "
        "prefix/KV cache, quantization and lightweight models on G4/A100/L4/T4. Quality (naturalness, "
        "interest, screen fit) evaluated alongside speed; timeouts/unresponded/meaningless backchannels/"
        "truncation/forced JSON closure count as failures. Human/independent verification required for ACHIEVED."
    ),
    "current_measurement": (
        "A4-E1 T4 Qwen3-8B 4bit ~13.8 tok/s baseline (1692.1s for 23364 output tokens). "
        "A4 latency/E2 benchmark suite implemented (40 CPU tests pass); real GPU run queued via scout+worker "
        "automation because Colab active slot is occupied by another research session (do not stop unowned)."
    ),
    "comparison_baseline": (
        "A4-E1 T4 Qwen3-8B 4bit; A3 realtime 38.28s/call; paid DeepSeek API latency not measured (separate approval)."
    ),
    "evidence_files": [
        "A4_LATENCY_E2_IMPLEMENTATION.md",
        "stage_a4/scripts/a4_latency_core.py",
        "stage_a4/scripts/run_a4_latency_bench.py",
        "stage_a4/scripts/run_a4_e2_bench.py",
        "stage_a4/scripts/test_a4_latency.py",
        "stage_a4/scripts/a4_gpu_worker.py",
        "stage_a4/scripts/gpu_scout.py",
    ],
    "unresolved_problems": [
        "Real GPU measurement not yet run: Colab active slot occupied by unowned session engawa-psd-emotion-gpu (T4); scout/worker wait without stopping it or duplicating.",
        "vLLM/SGLang backend and G4/A100/L4 vs T4 cross-GPU comparison not yet measured.",
        "LLM/human quality evaluation of fast outputs and 10/30/60min durability not yet done.",
    ],
    "next_experiment": (
        "Run A4 latency/E2 via a4_gpu_worker when owned GPU is available: Qwen3-1.7B/4B 4bit streaming, "
        "caps 24/48/64/96/128 x json_min/ndjson/custom x single/duo, prefix KV cache, A-G methods; record "
        "P50/P95 split metrics, failures, quality heuristics and raw outputs for independent/human eval; "
        "then compare vLLM/SGLang/non-thinking/lightweight, prove fast+quality before large-scale data."
    ),
    "budget": {"gpu_cu_cap": 80, "reserve_min_cu": 30, "token_cap": 1000000000, "paid_api_usd": 0},
}


def restore_token_ledger():
    p = RESEARCH / "TOKEN_USAGE_LEDGER.json"
    d = read_json(p, {})
    usage = d.setdefault("usage", {})
    base = 3975149  # A3 and earlier measured tokens before A4-E1
    e1 = d.get("stage_a4_e1_gpu")
    if not isinstance(e1, dict) or int(e1.get("total", 0) or 0) != 124398:
        e1 = {"teacher": {"input": 76119, "output": 23364}, "judge": {"input": 22815, "output": 2100}, "total": 124398, "note": "actual T4 GPU A4-E1 run (measured)"}
        d["stage_a4_e1_gpu"] = e1
    latency_total = 0
    lat = d.get("stage_a4_latency_gpu")
    if isinstance(lat, dict):
        latency_total = int(lat.get("total", 0) or 0)
    total = base + int(e1.get("total", 0)) + latency_total
    usage["total_measured_tokens"] = total
    budget = d.setdefault("budget", {})
    cap = int(budget.get("research_token_cap", 1000000000) or 1000000000)
    usage["remaining_measured_tokens"] = max(0, cap - total)
    d["updated"] = now_iso()
    d["a4_e1_token_restore_note"] = "Restored A4-E1 124,398 measured tokens after workflow stale-memory overwrite; counts are measured tokens only."
    write_json(p, d)
    return {"total_measured_tokens": total, "stage_a4_e1_gpu": e1["total"], "stage_a4_latency_gpu": latency_total}


def add_g18():
    p = RESEARCH / "GOAL_REGISTRY.json"
    d = read_json(p, {})
    goals = d.get("goals", [])
    goals = [g for g in goals if g.get("id") != "G18"]
    g18 = dict(G18)
    # Preserve any existing evidence/results if rerun after real GPU results.
    old = next((g for g in read_json(p, {}).get("goals", []) if g.get("id") == "G18"), None) if isinstance(d.get("goals"), list) else None
    if old:
        g18 = {**old, **g18}
        g18["status"] = old.get("status", g18["status"])
    goals.insert(0, g18)
    d["goals"] = goals
    d["updated"] = now_iso()
    d["updated_by"] = "G18 top-priority 2-3s conversation generation directive"
    write_json(p, d)
    return [g["id"] for g in goals[:4]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger-only", action="store_true")
    ap.add_argument("--gpu-cu-delta", type=float, default=0.0)
    ap.add_argument("--run-id", default="")
    ap.add_argument("--latency-tokens", type=int, default=0)
    args = ap.parse_args()
    token = restore_token_ledger()
    goal_order = add_g18()
    gpu = None
    if args.ledger_only or args.gpu_cu_delta or args.run_id:
        gp = RESEARCH / "GPU_RESOURCE_LEDGER.json"
        gd = read_json(gp, {})
        if args.gpu_cu_delta:
            usage = gd.setdefault("usage", {})
            prev_owned = float(usage.get("stage_a4_latency_gpu_cu", 0) or 0)
            new_owned = round(prev_owned + args.gpu_cu_delta, 3)
            usage["stage_a4_latency_gpu_cu"] = new_owned
            total = round(15.79 + (new_owned), 2)  # account-side base 15.79 includes owned 14.19 + concurrent 1.60 observed 23:14 JST
            usage["total_used_cu"] = total
            usage["remaining_cu"] = round(max(0.0, 80.0 - total), 2)
            gd["updated"] = now_iso()
            gd["stage_a4_latency_run"] = {"run_id": args.run_id, "owned_cu_delta": args.gpu_cu_delta, "owned_cumulative_cu": new_owned, "note": "CU delta measured from Colab balance before/after worker-owned session only; concurrent unowned session usage not attributed."}
            write_json(gp, gd)
            gpu = {"owned_delta": args.gpu_cu_delta, "total_used": total, "remaining": usage["remaining_cu"]}
        if args.latency_tokens or args.run_id:
            tp = RESEARCH / "TOKEN_USAGE_LEDGER.json"
            td = read_json(tp, {})
            td["stage_a4_latency_gpu"] = {"total": int(args.latency_tokens), "run_id": args.run_id, "note": "actual owned GPU A4 latency/E2 run token accounting (prompt+output), measured from result JSONL"}
            write_json(tp, td)
            token = restore_token_ledger()
        gd2 = read_json(RESEARCH / "GPU_RESOURCE_LEDGER.json", {})
        gd2["stage_a4_latency_run"] = gd.get("stage_a4_latency_run") if gd else gd2.get("stage_a4_latency_run")
        print("LEDGER_INTEGRATED", json.dumps({"token": token, "goal_order": goal_order, "gpu": gpu}, ensure_ascii=False))
    else:
        print("LEDGER_INTEGRATED", json.dumps({"token": token, "goal_order": goal_order}, ensure_ascii=False))


if __name__ == "__main__":
    main()

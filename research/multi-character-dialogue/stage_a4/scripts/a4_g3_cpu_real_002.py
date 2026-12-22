#!/usr/bin/env python3
"""A4-G3-CPU-REAL-002: bounded CPU-only real-model validation (Qwen2.5-0.5B-Instruct).

Reuses the fixed A4-G3-CPU-REAL-001 harness (corrected p95/p99, fail-closed
malformed counters, pending-user priority protection) with a pre-registered
20-event schedule (10 user turns + 10 screen events), fixed seed, greedy
decoding, CUDA_VISIBLE_DEVICES='', HF offline/local_files_only.

This is a bounded CPU smoke validation only. It does not evaluate Japanese
naturalness or screen-fit quality and cannot mark G3 achieved.
"""
from __future__ import annotations

import os

os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import argparse
import hashlib
import json
import platform
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_g3_cpu_real as base  # noqa: E402

STAGE = HERE.parent
MCD = STAGE.parent
MCD_ROOT = MCD.parent
RESULTS = STAGE / "results"
PREREG_PATH = RESULTS / "a4_g3_cpu_real_002_prereg.json"
RESULTS_PATH = RESULTS / "a4_g3_cpu_real_002_results.json"
RAW_TRACE_PATH = RESULTS / "a4_g3_cpu_real_002_trace.jsonl"

EXPERIMENT_ID = "A4-G3-CPU-REAL-002"
FIXED_SEED = 20261222
HORIZON_S = 75.0
DRAIN_S = 15.0
MAX_NEW_TOKENS = base.MAX_NEW_TOKENS

# Pre-registered: 10 user turns + 10 screen events. The first screen gets a 12 s
# uninterrupted window so a valid screen event can reach/display through the
# scheduler before the first user turn; later events include cancel-ack windows.
SCHEDULE = [
    {"t": 0.0, "kind": "screen", "text": "cozy game opens; a raccoon approaches a treasure chest"},
    {"t": 12.0, "kind": "user", "text": "Is that really a treasure chest?"},
    {"t": 12.5, "kind": "screen", "text": "the chest creaks open and golden light spills out"},
    {"t": 16.0, "kind": "screen", "text": "a tiny slime hops out of the chest"},
    {"t": 18.0, "kind": "user", "text": "Wait, is that slime the boss?"},
    {"t": 18.5, "kind": "screen", "text": "the slime puffs up and blocks the doorway"},
    {"t": 22.0, "kind": "user", "text": "What should we do now?"},
    {"t": 23.0, "kind": "screen", "text": "a sparkling sword drops from the ceiling"},
    {"t": 27.0, "kind": "screen", "text": "the raccoon grabs the sword with both paws"},
    {"t": 29.0, "kind": "user", "text": "Does the raccoon know how to use a sword?"},
    {"t": 30.0, "kind": "screen", "text": "the slime splits into two smaller slimes"},
    {"t": 34.0, "kind": "user", "text": "Two slimes now? That seems unfair."},
    {"t": 35.0, "kind": "screen", "text": "the raccoon swings the sword and misses badly"},
    {"t": 39.0, "kind": "user", "text": "Can the slimes even be defeated?"},
    {"t": 40.0, "kind": "screen", "text": "one slime bounces onto a wooden crate"},
    {"t": 44.0, "kind": "user", "text": "Maybe we should use the environment."},
    {"t": 45.0, "kind": "screen", "text": "the crate wobbles and falls toward the slimes"},
    {"t": 49.0, "kind": "user", "text": "Did that actually work?"},
    {"t": 53.0, "kind": "user", "text": "That was a close one."},
    {"t": 57.0, "kind": "user", "text": "What happens next?"},
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def annotate_job_metrics(job: dict, setup: dict) -> dict:
    """Add explicit prefill-proxy/decode/TTFT breakdown without changing base results."""
    dur = job.get("duration_ms")
    ttft = job.get("first_token_ms")
    out_tokens = job.get("output_tokens")
    prefill_proxy = ttft  # prompt prefill + first-token step as measured by streamer
    decode_ms = round(dur - ttft, 2) if (dur is not None and ttft is not None) else None
    decode_steps = (out_tokens - 1) if isinstance(out_tokens, int) else None
    decode_per_token = round(decode_ms / decode_steps, 2) if (
        decode_ms is not None and decode_steps and decode_steps > 0) else None
    decode_tps = round(decode_steps / (decode_ms / 1000.0), 3) if (
        decode_steps and decode_ms and decode_ms > 0) else None
    job["prefill_plus_first_token_proxy_ms"] = prefill_proxy
    job["ttft_first_token_ms"] = ttft
    job["ttft_first_complete_event_ms"] = job.get("first_complete_event_ms")
    job["decode_ms_after_first_token"] = decode_ms
    job["decode_ms_per_token"] = decode_per_token
    job["decode_tokens_per_s"] = decode_tps
    job["decode_steps"] = decode_steps
    return job


def enrich_policy_summary(summary: dict, setup: dict) -> dict:
    for job in summary.get("jobs", []):
        annotate_job_metrics(job, setup)
    jobs = summary.get("jobs", [])
    screen_jobs = [j for j in jobs if j.get("purpose") == "screen_commentary"]
    user_jobs = [j for j in jobs if j.get("purpose") == "user_reply"]
    displayed = summary.get("displayed", [])
    screen_disp_any = [d for d in displayed if d.get("purpose") == "screen_commentary"]
    screen_disp_fresh = [d for d in screen_disp_any if not d.get("stale_screen")]
    summary["screen_commentary_jobs"] = len(screen_jobs)
    summary["screen_commentary_events_emitted"] = sum(j.get("events_emitted", 0) for j in screen_jobs)
    summary["screen_commentary_displayed_count"] = len(screen_disp_any)
    summary["screen_commentary_fresh_displayed_count"] = len(screen_disp_fresh)
    summary["screen_commentary_pacing_evaluable"] = len(screen_disp_fresh) > 0
    summary["screen_commentary_jobs_parse_failed"] = sum(1 for j in screen_jobs if j.get("parse_failed"))
    summary["screen_commentary_jobs_with_events"] = sum(1 for j in screen_jobs if j.get("events_emitted", 0) > 0)
    summary["user_reply_jobs"] = len(user_jobs)
    # Compact prefill/decode/TTFT aggregates across evaluated jobs.
    jobs_with_ttft = [j for j in jobs if j.get("first_token_ms") is not None]
    jobs_with_decode = [j for j in jobs if j.get("decode_ms_after_first_token") is not None]
    ttft_vals = [j["first_token_ms"] for j in jobs_with_ttft]
    decode_per_tok = [j["decode_ms_per_token"] for j in jobs_with_decode
                      if j.get("decode_ms_per_token") is not None]
    decode_vals = [j["decode_ms_after_first_token"] for j in jobs_with_decode]
    summary["prefill_plus_first_token_proxy_ms"] = {
        "count": len(ttft_vals),
        "median": base.percentile_nearest_rank(ttft_vals, 50),
        "p95": base.percentile_nearest_rank(ttft_vals, 95),
        "p99": base.percentile_nearest_rank(ttft_vals, 99),
        "max": max(ttft_vals) if ttft_vals else None,
    }
    summary["decode_ms_after_first_token"] = {
        "count": len(decode_vals),
        "median": base.percentile_nearest_rank(decode_vals, 50),
        "p95": base.percentile_nearest_rank(decode_vals, 95),
        "p99": base.percentile_nearest_rank(decode_vals, 99),
        "max": max(decode_vals) if decode_vals else None,
    }
    summary["decode_ms_per_token"] = {
        "count": len(decode_per_tok),
        "median": base.percentile_nearest_rank(decode_per_tok, 50),
        "p95": base.percentile_nearest_rank(decode_per_tok, 95),
        "p99": base.percentile_nearest_rank(decode_per_tok, 99),
        "max": max(decode_per_tok) if decode_per_tok else None,
    }
    summary["ttft_first_complete_event_ms"] = {
        "count": sum(1 for j in jobs if j.get("first_complete_event_ms") is not None),
        "median": base.percentile_nearest_rank(
            [j["first_complete_event_ms"] for j in jobs if j.get("first_complete_event_ms") is not None], 50),
        "p95": base.percentile_nearest_rank(
            [j["first_complete_event_ms"] for j in jobs if j.get("first_complete_event_ms") is not None], 95),
        "p99": base.percentile_nearest_rank(
            [j["first_complete_event_ms"] for j in jobs if j.get("first_complete_event_ms") is not None], 99),
    }
    # Ensure p95/p99 mean what they say (monotonic ordering documented in report).
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", default=str(base.DEFAULT_MODEL_DIR))
    ap.add_argument("--out", default=str(RESULTS_PATH))
    ap.add_argument("--trace", default=str(RAW_TRACE_PATH))
    ap.add_argument("--threads", type=int, default=base.TORCH_THREADS)
    args = ap.parse_args()

    model_dir = Path(args.model_dir)
    if not (model_dir / "model.safetensors").exists():
        raise SystemExit(f"Model weights missing at {model_dir}; cannot substitute simulation")
    if not PREREG_PATH.exists():
        raise SystemExit(f"Pre-registration missing: {PREREG_PATH}")
    prereg = json.loads(PREREG_PATH.read_text(encoding="utf-8"))
    if prereg.get("experiment_id") != EXPERIMENT_ID:
        raise SystemExit("prereg experiment_id mismatch")
    if prereg.get("schedule") != SCHEDULE:
        raise SystemExit("prereg schedule mismatch")
    prereg_sha = sha256_file(PREREG_PATH)

    random.seed(FIXED_SEED)
    if base.torch is not None:
        base.torch.manual_seed(FIXED_SEED)
    env, model_meta = base.build_environment(model_dir)
    env.update({
        "experiment_id": EXPERIMENT_ID,
        "fixed_seed": FIXED_SEED,
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES", ""),
        "hf_hub_offline": os.environ.get("HF_HUB_OFFLINE"),
        "local_files_only": True,
        "deterministic_greedy": True,
        "run_started_jst": base.now_jst(),
    })
    print(f"[A4-G3-CPU-REAL-002] loading {base.MODEL_ID}@{base.MODEL_REVISION[:12]} "
          f"on CPU threads={args.threads} offline/local_files_only", flush=True)
    model = base.LocalCpuModel(model_dir, threads=args.threads, max_new_tokens=MAX_NEW_TOKENS)

    per_policy = {}
    all_trace = []
    for policy in base.POLICIES:
        print(f"[A4-G3-CPU-REAL-002] running {policy}", flush=True)
        run = base.PolicyRun(policy, model, schedule=SCHEDULE,
                             horizon_s=HORIZON_S, drain_s=DRAIN_S)
        summary = run.run()
        trace_rows = summary.pop("trace_rows", [])
        enrich_policy_summary(summary, {})
        per_policy[policy] = summary
        all_trace.extend(trace_rows)
        print(f"[A4-G3-CPU-REAL-002] {policy} done: jobs={summary['job_count']} "
              f"displayed={summary['displayed_count']} "
              f"screen_disp={summary['screen_commentary_displayed_count']} "
              f"user_replied={summary['replied_user_count']}/{len(summary['user_results'])} "
              f"stale_user={summary['stale_user_displayed_count']} "
              f"parse_fail={summary['parse_failures']} "
              f"reply_p50={summary['user_reply_p50_ms']} reply_p95={summary['user_reply_p95_ms']}",
              flush=True)

    gate_eval = base.evaluate_gates(per_policy)
    env["run_finished_jst"] = base.now_jst()
    if base.psutil is not None:
        env["ram_available_gb_post_run"] = round(base.psutil.virtual_memory().available / 1e9, 2)

    result = {
        "schema": "engawa-a4-g3-cpu-real-results-v2",
        "experiment_id": EXPERIMENT_ID,
        "goal_id": "G3",
        "generated_jst": base.now_jst(),
        "evidence_label": (
            "REAL local CPU execution of Qwen2.5-0.5B-Instruct, bounded single-seed "
            "validation; NOT representative of Qwen3-8B/L4 or device; NOT a naturalness "
            "or screen-fit quality claim; G3 NOT ACHIEVED"),
        "preregistration": {
            "path": str(PREREG_PATH.relative_to(MCD)).replace("\\", "/"),
            "sha256": prereg_sha,
            "exists_before_run": True,
        },
        "scope": {
            "cpu_only": True,
            "gpu_used": False,
            "gpu_session": "none",
            "paid_api_calls": 0,
            "paid_api_usd": 0,
            "model_used": True,
            "network_used": False,
            "hf_offline": True,
            "local_files_only": True,
            "fixed_seed": FIXED_SEED,
            "seed_count": 1,
            "user_turns": sum(1 for e in SCHEDULE if e["kind"] == "user"),
            "screen_events": sum(1 for e in SCHEDULE if e["kind"] == "screen"),
            "horizon_seconds": HORIZON_S,
            "drain_seconds": DRAIN_S,
            "limitations": [
                "single fixed seed / single bounded run per policy",
                "0.5B CPU model (~few tokens/s), greedy decoding, 72 max new tokens",
                "strict schema/semantic quality not claimed; see strict_schema_rate and parse_failures",
                "screen commentary pacing is only evaluable if valid screen-commentary events are displayed",
            ],
        },
        "environment": env,
        "model": model_meta,
        "schedule": SCHEDULE,
        "horizon_seconds": HORIZON_S,
        "drain_seconds": DRAIN_S,
        "policies": per_policy,
        "gate_evaluation": gate_eval,
        "achieved_claim": False,
        "achieved_reason": (
            "Bounded single-seed 0.5B CPU validation cannot establish representative "
            "model/device pacing, Japanese naturalness, or screen-fit quality. "
            "G3 remains RESEARCHING (achieved=false)."),
    }
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with open(args.trace, "w", encoding="utf-8") as f:
        for row in all_trace:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"[A4-G3-CPU-REAL-002] gates: "
          f"{json.dumps({k: v['passed'] for k, v in gate_eval['gates'].items()})} "
          f"all={gate_eval['all_controller_gates_passed']}", flush=True)
    for policy, s in per_policy.items():
        print(f"[A4-G3-CPU-REAL-002] {policy}: screen_commentary_displayed="
              f"{s['screen_commentary_displayed_count']} evaluable={s['screen_commentary_pacing_evaluable']} "
              f"malformed_emitted={s['malformed_emitted_events']} malformed_displayed={s['malformed_displayed_events']} "
              f"pending_user_overwrite_blocked={s['pending_user_overwrite_blocked_count']}", flush=True)
    print(f"[A4-G3-CPU-REAL-002] wrote {args.out} and {args.trace}", flush=True)


if __name__ == "__main__":
    main()

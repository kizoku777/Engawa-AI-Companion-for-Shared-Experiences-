#!/usr/bin/env python3
"""G18 staged fast+quality screen runner (real OSS model; GPU for research evidence).

Stages (from frozen preregistration `stage_a4/results/g18_staged_preregistration.json`):
  plan          print request counts/plans without importing torch
  screen        A4-LAT-GPU-SCREEN-001 primary (Qwen3-1.7B) + optional fallback models
  expand        A4-LAT-GPU-EXPAND-001 cap/format/mode sweep with prefix cache + early stop
  e2            A4-E2-FAST-AG-001 methods A-G on winning format (cap 64, 600ms events)
  review-score  score blind human review ratings against prereg gates
  final         combine screen/expand/e2/review verdicts into achieved claim decision

CPU runs (`--allow-cpu`) are pipeline validation only and are always marked
`research_evidence=false`; only real owned-GPU runs can support a G18 claim.
No paid API, no forced JSON closure, no invented measurements.
"""
from __future__ import annotations
import argparse
import datetime
import gc
import hashlib
import json
import os
import re
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C
import g18_staged as G

PREREG_SHA_FIELD = "preregistration_sha256"


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def append_jsonl(path: Path, rec: dict) -> None:
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    if not path.exists():
        return rows
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows


def load_existing_keys(path: Path) -> set[str]:
    return {str(r.get("request_key")) for r in read_jsonl(path) if r.get("request_key")}


def sha256_file(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except Exception:
        return None


def make_logger(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)

    def log(msg: str):
        line = f"{now_iso()} {msg}"
        print(line, flush=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
            f.flush()
    return log


def get_engine(model: str, args, use_prefix_cache: bool = False):
    from run_a4_latency_bench import HFStreamEngine
    return HFStreamEngine(
        model,
        load_4bit=bool(args.load_4bit),
        use_prefix_cache=bool(use_prefix_cache),
        dtype="auto",
        allow_cpu=bool(args.allow_cpu),
    )


def engine_meta(engine, args, prereg: dict, prereg_path: Path, stage: str, extra: dict | None = None) -> dict:
    research_evidence = bool(engine.cuda and not args.allow_cpu)
    meta = {
        "schema": "g18_staged_meta_v1",
        "goal_id": "G18",
        "stage": stage,
        "started_or_finished_jst": now_iso(),
        "preregistration_path": str(prereg_path),
        PREREG_SHA_FIELD: sha256_file(prereg_path),
        "prereg_schema": prereg.get("schema"),
        "prereg_version": prereg.get("version"),
        "prereg_supersedes_sha256": (prereg.get("supersedes") or {}).get("sha256"),
        "model": engine.model_name,
        "gpu": engine.gpu_name,
        "cuda": bool(engine.cuda),
        "cuda_capability": list(engine.capability) if engine.capability else None,
        "dtype": str(engine.compute_dtype),
        "load_4bit": bool(args.load_4bit),
        "quantization": "4bit_nf4" if args.load_4bit else "none",
        "use_prefix_cache": bool(getattr(engine, "use_prefix_cache", False)),
        "load_seconds": engine.load_seconds,
        "non_thinking": True,
        "thinking_mode": "disabled",
        "transformers": engine.transformers_version,
        "torch": engine.torch.__version__,
        "research_evidence": research_evidence,
        "evidence_kind": "real_oss_gpu_inference" if research_evidence else "cpu_pipeline_validation_not_research_evidence",
        "paid_api": False,
        "note": ("Real OSS model run. Ownership of the Colab GPU session must be enforced by the "
                 "worker/scout before invoking this script; local GPU comms_ms=0 by construction. "
                 "CPU runs are never research evidence for G18 latency claims."),
    }
    if extra:
        meta.update(extra)
    return meta


def annotate_row(rec: dict, plan_row: dict, phase: str) -> dict:
    rec = dict(rec)
    rec["phase"] = phase
    rec["non_thinking"] = True
    rec["thinking_leak"] = bool(G.row_has_thinking_leak(rec))
    rec["request_key"] = plan_row["request_key"]
    if "mode" not in rec or rec.get("mode") is None:
        rec["mode"] = plan_row.get("mode")
    violation = G.row_single_mode_speaker_violation(rec)
    rec["single_mode_speaker_violation"] = violation
    if violation:
        # Defense in depth: even if an engine/parser accepted a non-A speaker in
        # single mode, the staged runner records a failure and never a success.
        rec["failure"] = True
        rec["strict_success"] = False
        reasons = list(rec.get("failure_reasons") or [])
        if "single_mode_speaker_violation" not in reasons:
            reasons.append("single_mode_speaker_violation")
        rec["failure_reasons"] = reasons
    return rec


def unhandled_error_record(plan_row: dict, model: str, gpu, scenario: dict, error: str,
                           elapsed_ms: float, schema: str = "engawa-a4-latency-v1") -> dict:
    """Failure row for an uncaught request exception; keeps elapsed latency in the distribution."""
    rec = {
        "schema": schema, "request_key": plan_row["request_key"], "timestamp_jst": now_iso(),
        "model": model, "gpu": gpu, "scenario_id": plan_row["scenario_id"], "mode": plan_row["mode"],
        "format": plan_row["format"], "cap": plan_row["cap"], "seed": plan_row["seed"],
        "failure": True, "timeout": False, "error": error, "failure_reasons": [error],
        "strict_success": False, "strict_parse_valid": False, "events": [], "raw": "", "quality": {},
        "user_question_present": bool(scenario.get("user_question")),
        "full_generation_ms": round(float(elapsed_ms), 2), "first_meaningful_ms": None,
        "ttft_ms": None, "tokens_out": 0, "traceback": traceback.format_exc()[-1200:],
    }
    if schema == "engawa-a4-e2-v1":
        rec.update({"e2_method": plan_row.get("e2_method"), "method_success": False, "method_failure": True})
    return rec


# ---------------------------------------------------------------------------
# Screen / fallback
# ---------------------------------------------------------------------------
def run_screen_attempt(model: str, out_dir: Path, args, prereg: dict, prereg_path: Path) -> dict:
    log = make_logger(out_dir / "progress.log")
    results_path = out_dir / "results.jsonl"
    if results_path.exists():
        if args.resume:
            pass
        elif args.overwrite:
            results_path.unlink()
        else:
            raise SystemExit(f"refusing to overwrite existing {results_path}; use --resume or --overwrite")
    existing_keys = load_existing_keys(results_path) if args.resume else set()
    fallback_ids = set(prereg["fallback"]["models"])
    stage_caps = prereg["fallback"]["hard_caps"] if model in fallback_ids else prereg["screen"]["hard_caps"]
    wall_cap = float(stage_caps["max_wall_seconds"])
    if args.max_wall_seconds and args.max_wall_seconds > 0:
        wall_cap = min(wall_cap, float(args.max_wall_seconds))
    t_start = time.perf_counter()
    log(f"G18_SCREEN_START model={model} out={out_dir} wall_cap={wall_cap}s allow_cpu={args.allow_cpu} resume={args.resume}")
    try:
        engine = get_engine(model, args, use_prefix_cache=False)
    except Exception as e:
        err = f"load_error:{type(e).__name__}:{e}"
        log(f"G18_SCREEN_LOAD_ERROR {err}")
        eval_res = {
            "stage": "screen", "verdict": "LOAD_ERROR", "complete": False, "expected_requests": int(prereg["screen"]["expected_requests"]),
            "completed_requests": 0, "smoke_requests": 0, "smoke_failures": 0, "metrics": {}, "gates": [],
            "speed_ok": False, "quality_ok": False, "all_gates_pass": False, "near_miss": False,
            "early_stop": None, "stopped_by_budget": False, "research_evidence": False,
            "load_error": err, "by_config": {},
        }
        meta = {"schema": "g18_staged_meta_v1", "stage": "screen", "model": model, "load_error": err,
                "research_evidence": False, "evidence_kind": "load_failed", "preregistration_sha256": sha256_file(prereg_path), "finished_jst": now_iso()}
        write_json(out_dir / "summary.json", {"schema": "g18_screen_summary_v1", "evaluation": eval_res, "meta": meta})
        write_json(out_dir / "blind_review.json", {"schema": "g18_blind_review_v1", "items": []})
        return {"model": model, "dir": str(out_dir), "verdict": "LOAD_ERROR", "load_error": err, "summary_path": str(out_dir / "summary.json")}
    meta = engine_meta(engine, args, prereg, prereg_path, "screen")
    plan = G.build_screen_plan(prereg, model, include_smoke=True)
    smoke_plan = [p for p in plan if p["phase"] == "smoke"]
    gate_plan = [p for p in plan if p["phase"] == "gate"]
    max_requests = args.max_requests or 0
    scenarios = G.scenarios_by_id()
    gen_cfg = prereg["generation"]
    early_stop_info = None
    stopped_by_budget = False
    smoke_aborted = False
    done_new = 0
    # smoke phase first
    for pr in smoke_plan:
        if pr["request_key"] in existing_keys:
            continue
        if max_requests and done_new >= max_requests:
            stopped_by_budget = True
            break
        if time.perf_counter() - t_start > wall_cap:
            stopped_by_budget = True
            break
        scenario = scenarios[pr["scenario_id"]]
        t_req = time.perf_counter()
        try:
            rec = engine.generate_request(
                scenario, pr["format"], int(pr["cap"]), pr["mode"], int(pr["seed"]),
                timeout_s=gen_cfg["timeout_s"], temperature=gen_cfg["temperature"], top_p=gen_cfg["top_p"],
                stop_after_utterances=gen_cfg["stop_after_utterances"], request_key=pr["request_key"],
                n_utterances=gen_cfg["n_utterances"],
            )
        except Exception as e:
            rec = unhandled_error_record(
                pr, model, engine.gpu_name, scenario, f"unhandled:{type(e).__name__}:{e}",
                (time.perf_counter() - t_req) * 1000,
            )
        rec = annotate_row(rec, pr, "smoke")
        append_jsonl(results_path, rec)
        existing_keys.add(pr["request_key"])
        done_new += 1
        log(f"G18_SCREEN_SMOKE sc={pr['scenario_id']} fmt={pr['format']} mode={pr['mode']} err={rec.get('error')} fail={rec.get('failure')} full={rec.get('full_generation_ms')}")
    rows_after_smoke = read_jsonl(results_path)
    smoke_rows = [r for r in rows_after_smoke if r.get("phase") == "smoke"]
    smoke_bad = [
        r for r in smoke_rows
        if r.get("error") or r.get("failure") or r.get("timeout") or r.get("strict_success") is False
    ]
    if smoke_bad:
        smoke_aborted = True
        log(f"G18_SCREEN_SMOKE_ABORT count={len(smoke_bad)}")
    existing_gate_rows = [r for r in rows_after_smoke if r.get("phase") != "smoke"]
    if existing_gate_rows and not smoke_aborted:
        early_stop_info = G.should_early_stop(rows_after_smoke, prereg, force_check=True)
        if early_stop_info:
            log(f"G18_SCREEN_EARLY_STOP_RESUME {json.dumps(early_stop_info, ensure_ascii=False)}")
    if not smoke_aborted and not early_stop_info and not (stopped_by_budget and len(smoke_rows) < len(smoke_plan)):
        for pr in gate_plan:
            if pr["request_key"] in existing_keys:
                continue
            if max_requests and done_new >= max_requests:
                stopped_by_budget = True
                break
            if time.perf_counter() - t_start > wall_cap:
                stopped_by_budget = True
                break
            scenario = scenarios[pr["scenario_id"]]
            t_req = time.perf_counter()
            try:
                rec = engine.generate_request(
                    scenario, pr["format"], int(pr["cap"]), pr["mode"], int(pr["seed"]),
                    timeout_s=gen_cfg["timeout_s"], temperature=gen_cfg["temperature"], top_p=gen_cfg["top_p"],
                    stop_after_utterances=gen_cfg["stop_after_utterances"], request_key=pr["request_key"],
                    n_utterances=gen_cfg["n_utterances"],
                )
            except Exception as e:
                rec = unhandled_error_record(
                    pr, model, engine.gpu_name, scenario, f"unhandled:{type(e).__name__}:{e}",
                    (time.perf_counter() - t_req) * 1000,
                )
            rec = annotate_row(rec, pr, "gate")
            append_jsonl(results_path, rec)
            existing_keys.add(pr["request_key"])
            done_new += 1
            log(
                "G18_SCREEN_PROGRESS "
                f"n_gate={len([r for r in (read_jsonl(results_path)) if r.get('phase') == 'gate'])} "
                f"fmt={pr['format']} mode={pr['mode']} seed={pr['seed']} sc={pr['scenario_id']} "
                f"first={rec.get('first_meaningful_ms')} full={rec.get('full_generation_ms')} "
                f"prefill={rec.get('prefill_ms')} decode={rec.get('decode_compute_ms')} "
                f"tok={rec.get('tokens_out')} ok={rec.get('strict_success')} fail={rec.get('failure')}"
            )
            rows_so_far = read_jsonl(results_path)
            es = G.should_early_stop(rows_so_far, prereg)
            if es:
                early_stop_info = es
                log(f"G18_SCREEN_EARLY_STOP {json.dumps(es, ensure_ascii=False)}")
                break
    wall = round(time.perf_counter() - t_start, 2)
    rows = read_jsonl(results_path)
    try:
        eval_res = G.evaluate_screen(rows, prereg, early_stop_info=early_stop_info,
                                     stopped_by_budget=stopped_by_budget, research_evidence=meta["research_evidence"])
    except Exception as e:
        eval_res = {"stage": "screen", "verdict": "EVAL_ERROR", "error": f"{type(e).__name__}:{e}"}
    eval_res["smoke_aborted"] = smoke_aborted
    if smoke_aborted and eval_res.get("verdict") != "FAIL_EARLY_STOP":
        eval_res["verdict"] = "SMOKE_FAILED"
    meta.update({
        "wall_seconds": wall,
        "wall_cap_seconds": wall_cap,
        "requested_gate_rows": len(gate_plan),
        "completed_gate_rows": len([r for r in rows if r.get("phase") == "gate"]),
        "completed_smoke_rows": len([r for r in rows if r.get("phase") == "smoke"]),
        "new_requests": done_new,
        "early_stop": early_stop_info,
        "stopped_by_budget": stopped_by_budget,
        "finished_jst": now_iso(),
    })
    write_json(out_dir / "summary.json", {"schema": "g18_screen_summary_v1", "evaluation": eval_res, "meta": meta})
    gate_rows = [r for r in rows if r.get("phase") == "gate"]
    packet, keymap = G.build_blind_review(gate_rows, prereg)
    write_json(out_dir / "blind_review.json", packet)
    write_json(out_dir / "blind_key.json", keymap)
    log(f"G18_SCREEN_DONE verdict={eval_res.get('verdict')} n={len(gate_rows)} wall={wall}s first_p50={((eval_res.get('metrics') or {}).get('first_meaningful_p50_ms'))} full_p95={((eval_res.get('metrics') or {}).get('full_generation_p95_ms'))}")
    try:
        del engine
        gc.collect()
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
    return {
        "model": model, "dir": str(out_dir), "verdict": eval_res.get("verdict"),
        "summary_path": str(out_dir / "summary.json"), "research_evidence": meta["research_evidence"],
        "completed_requests": eval_res.get("completed_requests"), "metrics": {
            k: (eval_res.get("metrics") or {}).get(k) for k in (
                "n", "failure_rate", "strict_success_rate", "first_meaningful_p50_ms",
                "full_generation_p95_ms", "display_gap_within_150_600_rate",
                "repetition_flag_rate", "screen_grounded_rate", "user_reply_heuristic_rate",
                "thinking_leak_rate", "mean_chars",
            )
        },
    }


def cmd_screen(args, prereg, prereg_path):
    out_root = Path(args.out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    primary = args.model or prereg["models"]["primary"]["id"]
    models = [primary]
    if not args.no_auto_fallback and not args.model:
        models += list(prereg["fallback"]["models"])
    elif args.include_fallback_models:
        models += list(prereg["fallback"]["models"])
    attempts = []
    selected = None
    log = make_logger(out_root / "progress.log")
    for i, model in enumerate(models):
        tag = G.model_tag(model)
        attempt_dir = out_root / f"attempt_{i}_{tag}"
        # If a previous auto run already has a verdict for this attempt, allow resume
        res = run_screen_attempt(model, attempt_dir, args, prereg, prereg_path)
        attempts.append(res)
        triggered = False
        if res.get("verdict") in ("PASS", "NEAR_MISS"):
            selected = res
            break
        # decide whether failure warrants next fallback model
        try:
            s = json.loads(Path(res["summary_path"]).read_text(encoding="utf-8"))
            triggered = G.fallback_triggered(s["evaluation"], prereg) or res.get("verdict") == "LOAD_ERROR"
        except Exception:
            triggered = res.get("verdict") in ("LOAD_ERROR", "FAIL", "FAIL_EARLY_STOP")
        log(f"G18_SCREEN_ATTEMPT model={model} verdict={res.get('verdict')} fallback_trigger={triggered}")
        if not triggered:
            break
        if args.max_requests and args.max_requests > 0:
            # CPU/limited validation runs must not auto-chain fallback models
            break
    if selected is None:
        # pick best diagnostic attempt (lowest full p95, prefer complete/pass)
        selected = None
    if selected is not None:
        next_action = "HUMAN_REVIEW_THEN_EXPAND" if selected["verdict"] == "PASS" else "HUMAN_REVIEW_THEN_EXPAND_NEAR_MISS"
    else:
        next_action = "SCREEN_FAILED_STOP_NO_BULK_DATA"
    verdict = {
        "schema": "g18_screen_verdict_v1",
        "goal_id": "G18",
        "experiment_id": prereg["screen"]["experiment_id"],
        "finished_jst": now_iso(),
        "primary_model": primary,
        "attempts": attempts,
        "selected_model": selected["model"] if selected else None,
        "selected_dir": selected["dir"] if selected else None,
        "selected_verdict": selected["verdict"] if selected else None,
        "next_action": next_action,
        "preregistration_sha256": sha256_file(prereg_path),
    }
    write_json(out_root / "screen_verdict.json", verdict)
    log(f"G18_SCREEN_VERDICT selected={verdict['selected_model']} verdict={verdict['selected_verdict']} next={next_action}")
    return verdict


# ---------------------------------------------------------------------------
# Expand
# ---------------------------------------------------------------------------
def run_expand(model: str, out_dir: Path, args, prereg: dict, prereg_path: Path) -> dict:
    log = make_logger(out_dir / "progress.log")
    results_path = out_dir / "results.jsonl"
    if results_path.exists():
        if args.resume:
            pass
        elif args.overwrite:
            results_path.unlink()
        else:
            raise SystemExit(f"refusing to overwrite existing {results_path}; use --resume or --overwrite")
    existing = load_existing_keys(results_path) if args.resume else set()
    wall_cap = float(prereg["expand"]["hard_caps"]["max_wall_seconds"])
    if args.max_wall_seconds and args.max_wall_seconds > 0:
        wall_cap = min(wall_cap, float(args.max_wall_seconds))
    t_start = time.perf_counter()
    log(f"G18_EXPAND_START model={model} out={out_dir} wall_cap={wall_cap}s prefix_cache=True")
    try:
        engine = get_engine(model, args, use_prefix_cache=True)
    except Exception as e:
        err = f"load_error:{type(e).__name__}:{e}"
        eval_res = {"stage": "expand", "verdict": "LOAD_ERROR", "complete_or_early_stopped": False,
                    "completed_requests": 0, "expected_requests": int(prereg["expand"]["expected_requests"]),
                    "metrics": {}, "gates": [], "by_config": {}, "best_config": None, "load_error": err,
                    "research_evidence": False}
        meta = {"schema": "g18_staged_meta_v1", "stage": "expand", "model": model, "load_error": err,
                "research_evidence": False, "evidence_kind": "load_failed", "preregistration_sha256": sha256_file(prereg_path), "finished_jst": now_iso()}
        write_json(out_dir / "summary.json", {"schema": "g18_expand_summary_v1", "evaluation": eval_res, "meta": meta})
        return {"verdict": "LOAD_ERROR", "dir": str(out_dir), "summary_path": str(out_dir / "summary.json")}
    meta = engine_meta(engine, args, prereg, prereg_path, "expand")
    # Warm prefix caches once per format before measuring steady-state reuse.
    warm = {}
    for fmt in prereg["expand"]["formats"]:
        try:
            sys_text, user_text = C.build_prompt(C.SCENARIOS[0], fmt)
            engine._prepare_inputs(sys_text, user_text)
            entry = engine.prefix_cache.get(sys_text)
            warm[fmt] = {"prefix_build_ms": entry["build_ms"] if entry else None, "prefix_tokens": entry["prefix_len"] if entry else None}
        except Exception as e:
            warm[fmt] = {"error": f"{type(e).__name__}:{e}"}
    meta["prefix_warmup"] = warm
    log(f"G18_EXPAND_PREFIX_WARMUP {json.dumps(warm, ensure_ascii=False)}")
    plan = G.build_expand_plan(prereg, model)
    scenarios = G.scenarios_by_id()
    gen_cfg = prereg["generation"]
    early_stop_info = None
    stopped_by_budget = False
    done_new = 0
    max_requests = args.max_requests or 0
    rows_pre = read_jsonl(results_path)
    if rows_pre:
        early_stop_info = G.should_stop_higher_caps(rows_pre, prereg)
        if early_stop_info:
            log(f"G18_EXPAND_EARLY_STOP_RESUME {json.dumps(early_stop_info, ensure_ascii=False)}")
    for pr in plan:
        if early_stop_info:
            break
        if pr["request_key"] in existing:
            continue
        if max_requests and done_new >= max_requests:
            stopped_by_budget = True
            break
        if time.perf_counter() - t_start > wall_cap:
            stopped_by_budget = True
            break
        scenario = scenarios[pr["scenario_id"]]
        t_req = time.perf_counter()
        try:
            rec = engine.generate_request(
                scenario, pr["format"], int(pr["cap"]), pr["mode"], int(pr["seed"]),
                timeout_s=gen_cfg["timeout_s"], temperature=gen_cfg["temperature"], top_p=gen_cfg["top_p"],
                stop_after_utterances=gen_cfg["stop_after_utterances"], request_key=pr["request_key"],
                n_utterances=gen_cfg["n_utterances"],
            )
        except Exception as e:
            rec = unhandled_error_record(
                pr, model, engine.gpu_name, scenario, f"unhandled:{type(e).__name__}:{e}",
                (time.perf_counter() - t_req) * 1000,
            )
        rec = annotate_row(rec, pr, "gate")
        append_jsonl(results_path, rec)
        existing.add(pr["request_key"])
        done_new += 1
        log(
            "G18_EXPAND_PROGRESS "
            f"n={len(existing)} cap={pr['cap']} fmt={pr['format']} mode={pr['mode']} sc={pr['scenario_id']} "
            f"first={rec.get('first_meaningful_ms')} full={rec.get('full_generation_ms')} "
            f"prefix_hit={rec.get('prefix_cache_hit')} ok={rec.get('strict_success')} fail={rec.get('failure')}"
        )
        rows_now = read_jsonl(results_path)
        es = G.should_stop_higher_caps(rows_now, prereg)
        if es:
            early_stop_info = es
            log(f"G18_EXPAND_EARLY_STOP {json.dumps(es, ensure_ascii=False)}")
            break
    wall = round(time.perf_counter() - t_start, 2)
    rows = read_jsonl(results_path)
    eval_res = G.evaluate_expand(rows, prereg, early_stop_info=early_stop_info,
                                 stopped_by_budget=stopped_by_budget, research_evidence=meta["research_evidence"])
    meta.update({
        "wall_seconds": wall, "wall_cap_seconds": wall_cap,
        "requested_gate_rows": len(plan), "completed_gate_rows": len(rows),
        "new_requests": done_new, "early_stop": early_stop_info,
        "stopped_by_budget": stopped_by_budget, "finished_jst": now_iso(),
    })
    write_json(out_dir / "summary.json", {"schema": "g18_expand_summary_v1", "evaluation": eval_res, "meta": meta})
    best = eval_res.get("best_config")
    if best:
        selected_rows = [
            r for r in rows
            if int(r.get("cap") or -1) == int(best.get("cap") or -2)
            and r.get("format") == best.get("format")
            and r.get("mode") == best.get("mode")
        ]
    else:
        selected_rows = []
    packet, keymap = G.build_blind_review(selected_rows, prereg)
    write_json(out_dir / "blind_review.json", packet)
    write_json(out_dir / "blind_key.json", keymap)
    log(f"G18_EXPAND_DONE verdict={eval_res.get('verdict')} rows={len(rows)} wall={wall}s best={json.dumps(best, ensure_ascii=False)}")
    try:
        del engine
        gc.collect()
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
    return {"verdict": eval_res.get("verdict"), "dir": str(out_dir), "summary_path": str(out_dir / "summary.json"),
            "best_config": best, "research_evidence": meta["research_evidence"]}


def cmd_expand(args, prereg, prereg_path):
    if not args.model:
        raise SystemExit("--model is required for expand (winning model from screen)")
    out_root = Path(args.out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    res = run_expand(args.model, out_root / "expand", args, prereg, prereg_path)
    write_json(out_root / "expand_verdict.json", {"schema": "g18_expand_verdict_v1", "goal_id": "G18",
                                                  "experiment_id": prereg["expand"]["experiment_id"],
                                                  "finished_jst": now_iso(), **res})
    return res


# ---------------------------------------------------------------------------
# E2
# ---------------------------------------------------------------------------
def run_e2(model: str, fmt: str, out_dir: Path, args, prereg: dict, prereg_path: Path) -> dict:
    log = make_logger(out_dir / "progress.log")
    results_path = out_dir / "results.jsonl"
    if results_path.exists():
        if args.resume:
            pass
        elif args.overwrite:
            results_path.unlink()
        else:
            raise SystemExit(f"refusing to overwrite existing {results_path}; use --resume or --overwrite")
    existing = load_existing_keys(results_path) if args.resume else set()
    wall_cap = float(prereg["e2"]["hard_caps"]["max_wall_seconds"])
    if args.max_wall_seconds and args.max_wall_seconds > 0:
        wall_cap = min(wall_cap, float(args.max_wall_seconds))
    t_start = time.perf_counter()
    log(f"G18_E2_START model={model} format={fmt} out={out_dir} wall_cap={wall_cap}s provisional={args.provisional}")
    try:
        engine = get_engine(model, args, use_prefix_cache=False)
    except Exception as e:
        err = f"load_error:{type(e).__name__}:{e}"
        eval_res = {"stage": "e2", "verdict": "LOAD_ERROR", "provisional": bool(args.provisional),
                    "complete_all_methods": False, "completed_requests": 0,
                    "expected_requests": int(prereg["e2"]["expected_requests"]),
                    "by_method": {}, "method_evals": {}, "winner_method": None, "eligible_methods": [],
                    "research_evidence": False, "load_error": err}
        meta = {"schema": "g18_staged_meta_v1", "stage": "e2", "model": model, "format": fmt, "load_error": err,
                "research_evidence": False, "evidence_kind": "load_failed", "preregistration_sha256": sha256_file(prereg_path), "finished_jst": now_iso()}
        write_json(out_dir / "summary.json", {"schema": "g18_e2_summary_v1", "evaluation": eval_res, "meta": meta})
        return {"verdict": "LOAD_ERROR", "dir": str(out_dir), "summary_path": str(out_dir / "summary.json")}
    meta = engine_meta(engine, args, prereg, prereg_path, "e2", extra={"format": fmt})
    import run_a4_e2_bench as E2
    from types import SimpleNamespace
    e2_cfg = prereg["e2"]
    gen_cfg = prereg["generation"]
    e2args = SimpleNamespace(
        timeout_s=gen_cfg["timeout_s"], temperature=gen_cfg["temperature"], top_p=gen_cfg["top_p"],
        cap=int(e2_cfg["cap"]), event_ms=float(e2_cfg["event_ms"]), format=fmt,
    )
    scenarios = G.scenarios_by_id()
    plan = G.build_e2_plan(prereg, model, fmt)
    done_new = 0
    stopped_by_budget = False
    max_requests = args.max_requests or 0
    for pr in plan:
        if pr["request_key"] in existing:
            continue
        if max_requests and done_new >= max_requests:
            stopped_by_budget = True
            break
        if time.perf_counter() - t_start > wall_cap:
            stopped_by_budget = True
            break
        scenario = scenarios[pr["scenario_id"]]
        idx = e2_cfg["scenario_ids"].index(pr["scenario_id"])
        method = pr["e2_method"]
        seed = int(pr["seed"])
        t_req = time.perf_counter()
        try:
            if method == "A":
                rec = E2.run_serial(engine, scenario, pr["mode"], e2args, seed, idx)
            elif method == "B":
                rec = E2.run_batch(engine, scenario, pr["mode"], e2args, seed, idx)
            elif method == "C":
                rec = E2.run_prefix_prefetch(engine, scenario, pr["mode"], e2args, seed, idx)
            elif method == "D":
                rec = E2.run_stream(engine, scenario, pr["mode"], e2args, seed, idx)
            elif method == "E":
                rec = E2.run_event_method(engine, scenario, pr["mode"], e2args, seed, idx, method="E_stream_cancel", cancel_mode="immediate")
            elif method == "F":
                rec = E2.run_event_method(engine, scenario, pr["mode"], e2args, seed, idx, method="F_stream_selective", cancel_mode="selective")
            elif method == "G":
                rec = E2.run_g(engine, scenario, pr["mode"], e2args, seed, idx)
            else:
                raise ValueError(f"unknown method {method}")
        except Exception as e:
            rec = unhandled_error_record(
                pr, model, engine.gpu_name, scenario, f"unhandled:{type(e).__name__}:{e}",
                (time.perf_counter() - t_req) * 1000, schema="engawa-a4-e2-v1",
            )
        rec = dict(rec)
        raw_method_label = rec.get("e2_method")
        if raw_method_label and raw_method_label != method:
            rec["e2_method_label"] = raw_method_label
        rec["e2_method"] = method
        rec["request_key"] = pr["request_key"]
        rec["phase"] = "gate"
        rec["non_thinking"] = True
        rec["thinking_leak"] = bool(G.row_has_thinking_leak(rec))
        if rec["thinking_leak"]:
            rec["method_success"] = False
            rec["method_failure"] = True
            rec["failure"] = True
        # Defense in depth for C1 in E2: a single-mode row with any non-A speaker
        # can never be recorded as a method success, even for event methods whose
        # success is defined by acknowledgment/timing.
        if G.row_single_mode_speaker_violation(rec):
            rec["single_mode_speaker_violation"] = True
            rec["method_success"] = False
            rec["method_failure"] = True
            rec["failure"] = True
            rec["strict_success"] = False
            reasons = list(rec.get("failure_reasons") or [])
            if "single_mode_speaker_violation" not in reasons:
                reasons.append("single_mode_speaker_violation")
            rec["failure_reasons"] = reasons
        append_jsonl(results_path, rec)
        existing.add(pr["request_key"])
        done_new += 1
        log(
            "G18_E2_PROGRESS "
            f"n={len(existing)} method={method} mode={pr['mode']} sc={pr['scenario_id']} "
            f"first={rec.get('first_meaningful_ms')} full={rec.get('full_generation_ms')} "
            f"interrupt={rec.get('interrupt_processing_ms')} resp={rec.get('user_response_from_interrupt_ms')} "
            f"stale={rec.get('stale_discard_rate')} ok={rec.get('method_success')}"
        )
    wall = round(time.perf_counter() - t_start, 2)
    rows = read_jsonl(results_path)
    eval_res = G.evaluate_e2(rows, prereg, provisional=bool(args.provisional), research_evidence=meta["research_evidence"])
    eval_res["wall_seconds"] = wall
    eval_res["stopped_by_budget"] = stopped_by_budget
    meta.update({"wall_seconds": wall, "wall_cap_seconds": wall_cap, "completed_rows": len(rows),
                 "new_requests": done_new, "stopped_by_budget": stopped_by_budget,
                 "provisional": bool(args.provisional), "finished_jst": now_iso()})
    write_json(out_dir / "summary.json", {"schema": "g18_e2_summary_v1", "evaluation": eval_res, "meta": meta})
    winner = eval_res.get("winner_method")
    selected_rows = [r for r in rows if r.get("e2_method") == winner] if winner else []
    # Blind review items must include user_question correctly per row: rebuild with enriched rows.
    enriched = []
    for r in selected_rows:
        sc = scenarios.get(r.get("scenario_id"), {})
        rr = dict(r)
        rr["user_question"] = r.get("user_question") or sc.get("user_question")
        rr["screen"] = r.get("screen") or sc.get("screen")
        rr["history"] = r.get("history") or sc.get("history")
        enriched.append(rr)
    packet, keymap = G.build_blind_review(enriched, prereg)
    write_json(out_dir / "blind_review.json", packet)
    write_json(out_dir / "blind_key.json", keymap)
    log(f"G18_E2_DONE verdict={eval_res.get('verdict')} winner={winner} rows={len(rows)} wall={wall}s")
    try:
        del engine
        gc.collect()
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
    return {"verdict": eval_res.get("verdict"), "dir": str(out_dir), "summary_path": str(out_dir / "summary.json"),
            "winner_method": winner, "provisional": bool(args.provisional), "research_evidence": meta["research_evidence"]}


def cmd_e2(args, prereg, prereg_path):
    if not args.model:
        raise SystemExit("--model is required for e2 (winning model)")
    out_root = Path(args.out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    res = run_e2(args.model, args.format, out_root / "e2", args, prereg, prereg_path)
    write_json(out_root / "e2_verdict.json", {"schema": "g18_e2_verdict_v1", "goal_id": "G18",
                                              "experiment_id": prereg["e2"]["experiment_id"],
                                              "finished_jst": now_iso(), **res})
    return res


# ---------------------------------------------------------------------------
# Review scoring / final claim
# ---------------------------------------------------------------------------
def cmd_review_score(args, prereg):
    packet = json.loads(Path(args.review_packet).read_text(encoding="utf-8"))
    ratings = json.loads(Path(args.ratings).read_text(encoding="utf-8"))
    ev = G.evaluate_review(packet, ratings, prereg)
    out = {"schema": "g18_review_verdict_v1", "goal_id": "G18", "finished_jst": now_iso(),
           "preregistration_sha256": sha256_file(Path(args.prereg)), **ev}
    if args.out:
        write_json(Path(args.out), out)
    print(json.dumps({"verdict": ev["verdict"], "metrics": ev["metrics"], "gates": ev["gates"]}, ensure_ascii=False, indent=2))
    return out


def cmd_final(args, prereg):
    def load(path):
        if not path:
            return None
        p = Path(path)
        if not p.exists():
            return None
        return json.loads(p.read_text(encoding="utf-8"))
    screen = load(args.screen_summary)
    expand = load(args.expand_summary)
    e2 = load(args.e2_summary)
    review = load(args.review_verdict)
    screen_ev = (screen or {}).get("evaluation") if isinstance(screen, dict) and "evaluation" in screen else screen
    expand_ev = (expand or {}).get("evaluation") if isinstance(expand, dict) and "evaluation" in expand else expand
    e2_ev = (e2 or {}).get("evaluation") if isinstance(e2, dict) and "evaluation" in e2 else e2
    review_ev = (review or {}).get("evaluation") if isinstance(review, dict) and "evaluation" in review else review
    evidence_flags = []
    for doc in (screen, expand, e2):
        if isinstance(doc, dict):
            if "meta" in doc and isinstance(doc["meta"], dict):
                evidence_flags.append(bool(doc["meta"].get("research_evidence")))
            elif "research_evidence" in doc:
                evidence_flags.append(bool(doc.get("research_evidence")))
    # Require real evidence from whichever base/e2 runs were supplied; absent docs do not count.
    present_flags = [f for f in evidence_flags]
    research_evidence = bool(present_flags) and all(present_flags)
    res = G.final_achieved(screen_ev, expand_ev, e2_ev, review_ev, research_evidence)
    out = {"schema": "g18_final_status_v1", "goal_id": "G18", "finished_jst": now_iso(),
           "preregistration_sha256": sha256_file(Path(args.prereg)),
           "inputs": {"screen": args.screen_summary, "expand": args.expand_summary,
                      "e2": args.e2_summary, "review": args.review_verdict},
           "research_evidence_flags": evidence_flags, **res}
    if args.out:
        write_json(Path(args.out), out)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["plan", "screen", "expand", "e2", "review-score", "final"])
    ap.add_argument("--prereg", default=str(G.DEFAULT_PREREG))
    ap.add_argument("--expected-prereg-sha256", default="")
    ap.add_argument("--model", default="")
    ap.add_argument("--format", default="ndjson", choices=["json_min", "ndjson", "custom"])
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--allow-cpu", action="store_true", help="CPU pipeline validation only; marked non-research-evidence")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--max-wall-seconds", type=float, default=0.0)
    ap.add_argument("--max-requests", type=int, default=0)
    ap.add_argument("--no-auto-fallback", action="store_true")
    ap.add_argument("--include-fallback-models", action="store_true")
    ap.add_argument("--provisional", action="store_true", help="E2 provisional: heuristics pass but human review not yet done")
    ap.add_argument("--review-packet", default="")
    ap.add_argument("--ratings", default="")
    ap.add_argument("--screen-summary", default="")
    ap.add_argument("--expand-summary", default="")
    ap.add_argument("--e2-summary", default="")
    ap.add_argument("--review-verdict", default="")
    args = ap.parse_args()
    prereg_path = Path(args.prereg)
    expected_sha = getattr(args, "expected_prereg_sha256", "") or (
        G.EXPECTED_PREREG_V2_SHA256 if prereg_path.name == "g18_staged_preregistration_v2.json" else ""
    )
    if expected_sha:
        pin_ok, actual_sha = G.verify_prereg_sha256(prereg_path, expected_sha)
        if not pin_ok:
            raise SystemExit(
                f"preregistration hash mismatch: expected {expected_sha}, got {actual_sha} ({prereg_path})"
            )
    prereg = G.load_prereg(prereg_path)
    if args.stage == "plan":
        primary = args.model or prereg["models"]["primary"]["id"]
        out = {
            "preregistration": str(prereg_path),
            "preregistration_sha256": sha256_file(prereg_path),
            "preregistration_sha256_verified": bool(expected_sha) and sha256_file(prereg_path) == expected_sha,
            "expected_prereg_sha256": expected_sha or None,
            "cuda_env_hint_only": os.environ.get("CUDA_VISIBLE_DEVICES", ""),
            "screen_primary": {"count": len(G.build_screen_plan(prereg, primary)), "smoke": 2, "gate": 32},
            "screen_fallback": {m: len(G.build_screen_plan(prereg, m)) for m in prereg["fallback"]["models"]},
            "expand": {"count": len(G.build_expand_plan(prereg, primary)), "caps": prereg["expand"]["caps"]},
            "e2": {"count": len(G.build_e2_plan(prereg, primary, args.format)), "methods": prereg["e2"]["methods"]},
            "note": "Plan only; no model loaded, no GPU used. CUDA availability is checked by the runner.",
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return
    if args.stage == "screen":
        if not args.out_dir:
            raise SystemExit("--out-dir is required")
        if not prereg["models"]["primary"]["id"].startswith("Qwen/Qwen3") and not args.model:
            raise SystemExit("unexpected model")
        cmd_screen(args, prereg, prereg_path)
        return
    if args.stage == "expand":
        if not args.out_dir:
            raise SystemExit("--out-dir is required")
        cmd_expand(args, prereg, prereg_path)
        return
    if args.stage == "e2":
        if not args.out_dir:
            raise SystemExit("--out-dir is required")
        cmd_e2(args, prereg, prereg_path)
        return
    if args.stage == "review-score":
        if not args.review_packet or not args.ratings:
            raise SystemExit("--review-packet and --ratings are required")
        cmd_review_score(args, prereg)
        return
    if args.stage == "final":
        cmd_final(args, prereg)
        return


if __name__ == "__main__":
    main()

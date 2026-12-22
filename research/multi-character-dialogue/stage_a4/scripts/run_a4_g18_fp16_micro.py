#!/usr/bin/env python3
"""G18 alternative micro-screen runner: non-quantized FP16 batch-1 (owned GPU).

Experiment A4-LAT-GPU-SCREEN-FP16-MICRO-001 is a separate alternative to the
frozen v2 primary screen A4-LAT-GPU-SCREEN-001.  It runs only when the primary
remains blocked/fails and a fresh owned GPU slot is available in a GPU-enabled
cycle.  This script never edits frozen v2 and never calls Colab/paid APIs.

  plan    print plan/counts/pin status without importing torch
  screen  run 2 smoke + 24 gate requests (cap 24/48, ndjson/custom, single/duo,
           Qwen2.5-1.5B-Instruct FP16 batch 1, non-thinking streaming) and
           evaluate the frozen strict gates/early-stop; optional 0.5B fallback

CPU runs (`--allow-cpu`) are pipeline validation only, always marked
research_evidence=false, and never satisfy G18.
"""
from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C
import g18_staged as G
import g18_fp16_micro as M
from run_a4_g18_staged import (
    annotate_row,
    append_jsonl,
    load_existing_keys,
    make_logger,
    now_iso,
    read_jsonl,
    unhandled_error_record,
    write_json,
)

PREREG_SHA_FIELD = "preregistration_sha256"


def get_engine(model: str, args):
    from run_a4_latency_bench import HFStreamEngine
    return HFStreamEngine(
        model,
        load_4bit=False,
        use_prefix_cache=False,
        dtype="float16",
        allow_cpu=bool(args.allow_cpu),
    )


def engine_meta(engine, args, prereg: dict, prereg_path: Path) -> dict:
    research_evidence = bool(engine.cuda and not args.allow_cpu)
    return {
        "schema": "g18_fp16_micro_meta_v1",
        "goal_id": "G18",
        "experiment_id": M.EXPERIMENT_ID,
        "stage": "screen_fp16_micro",
        "started_or_finished_jst": now_iso(),
        "preregistration_path": str(prereg_path),
        PREREG_SHA_FIELD: M.sha256_file(prereg_path),
        "prereg_schema": prereg.get("schema"),
        "prereg_version": prereg.get("version"),
        "frozen_v2_sha256_unchanged_reference": (prereg.get("relationship_to_frozen_v2") or {}).get("frozen_v2_sha256"),
        "model": engine.model_name,
        "gpu": engine.gpu_name,
        "cuda": bool(engine.cuda),
        "cuda_capability": list(engine.capability) if engine.capability else None,
        "dtype": str(engine.compute_dtype),
        "fp16": bool(str(engine.compute_dtype).endswith("float16")),
        "quantization": "none",
        "load_4bit": False,
        "batch_size": 1,
        "use_prefix_cache": False,
        "load_seconds": engine.load_seconds,
        "non_thinking": True,
        "thinking_mode": "disabled",
        "transformers": engine.transformers_version,
        "torch": engine.torch.__version__,
        "research_evidence": research_evidence,
        "evidence_kind": "real_oss_gpu_inference" if research_evidence else "cpu_pipeline_validation_not_research_evidence",
        "paid_api": False,
        "note": ("Real OSS model FP16 batch-1 run on a worker-verified owned GPU slot. "
                 "CPU/mock runs are never G18 research evidence."),
    }


def run_attempt(model: str, out_dir: Path, args, prereg: dict, prereg_path: Path) -> dict:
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
    log(f"G18_FP16_MICRO_START model={model} out={out_dir} wall_cap={wall_cap}s allow_cpu={args.allow_cpu} resume={args.resume}")
    try:
        engine = get_engine(model, args)
    except Exception as e:
        err = f"load_error:{type(e).__name__}:{e}"
        log(f"G18_FP16_MICRO_LOAD_ERROR {err}")
        eval_res = {
            "stage": "screen_fp16_micro", "experiment_id": M.EXPERIMENT_ID,
            "verdict": "LOAD_ERROR", "complete": False,
            "expected_requests": int(prereg["screen"]["expected_requests"]),
            "completed_requests": 0, "smoke_requests": 0, "smoke_failures": 0,
            "metrics": {}, "gates": [], "speed_ok": False, "quality_ok": False,
            "all_gates_pass": False, "near_miss": False, "early_stop": None,
            "stopped_by_budget": False, "research_evidence": False,
            "load_error": err, "by_config": {},
        }
        meta = {
            "schema": "g18_fp16_micro_meta_v1", "goal_id": "G18", "experiment_id": M.EXPERIMENT_ID,
            "stage": "screen_fp16_micro", "model": model, "load_error": err,
            "research_evidence": False, "evidence_kind": "load_failed",
            PREREG_SHA_FIELD: M.sha256_file(prereg_path), "finished_jst": now_iso(),
        }
        write_json(out_dir / "summary.json", {"schema": "g18_fp16_micro_summary_v1", "evaluation": eval_res, "meta": meta})
        write_json(out_dir / "blind_review.json", {"schema": "g18_blind_review_v1", "items": []})
        return {"model": model, "dir": str(out_dir), "verdict": "LOAD_ERROR", "load_error": err,
                "summary_path": str(out_dir / "summary.json"), "research_evidence": False}

    meta = engine_meta(engine, args, prereg, prereg_path)
    plan = M.build_fp16_plan(prereg, model, include_smoke=True)
    smoke_plan = [p for p in plan if p["phase"] == "smoke"]
    gate_plan = [p for p in plan if p["phase"] == "gate"]
    max_requests = args.max_requests or 0
    scenarios = {s["id"]: s for s in C.SCENARIOS}
    gen_cfg = prereg["generation"]
    early_stop_info = None
    stopped_by_budget = False
    smoke_aborted = False
    done_new = 0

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
        log(f"G18_FP16_MICRO_SMOKE sc={pr['scenario_id']} fmt={pr['format']} cap={pr['cap']} mode={pr['mode']} "
            f"err={rec.get('error')} fail={rec.get('failure')} full={rec.get('full_generation_ms')}")

    rows_after_smoke = read_jsonl(results_path)
    smoke_rows = [r for r in rows_after_smoke if r.get("phase") == "smoke"]
    smoke_bad = [
        r for r in smoke_rows
        if r.get("error") or r.get("failure") or r.get("timeout") or r.get("strict_success") is False
    ]
    if smoke_bad:
        smoke_aborted = True
        log(f"G18_FP16_MICRO_SMOKE_ABORT count={len(smoke_bad)}")
    existing_gate_rows = [r for r in rows_after_smoke if r.get("phase") != "smoke"]
    if existing_gate_rows and not smoke_aborted:
        early_stop_info = G.should_early_stop(rows_after_smoke, prereg, force_check=True)
        if early_stop_info:
            log(f"G18_FP16_MICRO_EARLY_STOP_RESUME {json.dumps(early_stop_info, ensure_ascii=False)}")
    smoke_complete = len(smoke_rows) >= len(smoke_plan) and not smoke_bad
    if smoke_complete and not early_stop_info:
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
            log(f"G18_FP16_MICRO_PROGRESS cap={pr['cap']} fmt={pr['format']} mode={pr['mode']} "
                f"sc={pr['scenario_id']} first={rec.get('first_meaningful_ms')} "
                f"full={rec.get('full_generation_ms')} tok={rec.get('tokens_out')} "
                f"ok={rec.get('strict_success')} fail={rec.get('failure')}")
            rows_so_far = read_jsonl(results_path)
            es = G.should_early_stop(rows_so_far, prereg)
            if es:
                early_stop_info = es
                log(f"G18_FP16_MICRO_EARLY_STOP {json.dumps(es, ensure_ascii=False)}")
                break

    wall = round(time.perf_counter() - t_start, 2)
    rows = read_jsonl(results_path)
    try:
        eval_res = M.evaluate_screen(
            rows, prereg, early_stop_info=early_stop_info,
            stopped_by_budget=stopped_by_budget, research_evidence=meta["research_evidence"],
        )
    except Exception as e:
        eval_res = {"stage": "screen_fp16_micro", "experiment_id": M.EXPERIMENT_ID,
                    "verdict": "EVAL_ERROR", "error": f"{type(e).__name__}:{e}"}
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
    write_json(out_dir / "summary.json", {"schema": "g18_fp16_micro_summary_v1", "evaluation": eval_res, "meta": meta})
    gate_rows = [r for r in rows if r.get("phase") == "gate"]
    packet, keymap = G.build_blind_review(gate_rows, prereg)
    write_json(out_dir / "blind_review.json", packet)
    write_json(out_dir / "blind_key.json", keymap)
    log(f"G18_FP16_MICRO_DONE verdict={eval_res.get('verdict')} n={len(gate_rows)} wall={wall}s "
        f"first_p50={((eval_res.get('metrics') or {}).get('first_meaningful_p50_ms'))} "
        f"full_p95={((eval_res.get('metrics') or {}).get('full_generation_p95_ms'))}")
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
        "completed_requests": eval_res.get("completed_requests"),
        "metrics": {k: (eval_res.get("metrics") or {}).get(k) for k in (
            "n", "failure_rate", "strict_success_rate", "first_meaningful_p50_ms",
            "full_generation_p95_ms", "display_gap_within_150_600_rate",
            "repetition_flag_rate", "screen_grounded_rate", "user_reply_heuristic_rate",
            "thinking_leak_rate", "mean_chars",
        )},
    }


def cmd_screen(args, prereg: dict, prereg_path: Path) -> dict:
    out_root = Path(args.out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    primary = args.model or prereg["models"]["primary"]["id"]
    models = [primary]
    fallback_ids = [m["id"] for m in prereg["models"]["fallback"]]
    if not args.no_auto_fallback and not args.model:
        models += [m for m in fallback_ids if m not in models]
    elif args.include_fallback_models:
        models += [m for m in fallback_ids if m not in models]
    attempts = []
    selected = None
    log = make_logger(out_root / "progress.log")
    for i, model in enumerate(models):
        attempt_dir = out_root / f"attempt_{i}_{G.model_tag(model)}"
        res = run_attempt(model, attempt_dir, args, prereg, prereg_path)
        attempts.append(res)
        if res.get("verdict") in ("PASS", "NEAR_MISS"):
            selected = res
            break
        try:
            s = json.loads(Path(res["summary_path"]).read_text(encoding="utf-8"))
            triggered = M.fallback_triggered(s["evaluation"], prereg) or res.get("verdict") == "LOAD_ERROR"
        except Exception:
            triggered = res.get("verdict") in ("LOAD_ERROR", "FAIL", "FAIL_EARLY_STOP")
        log(f"G18_FP16_MICRO_ATTEMPT model={model} verdict={res.get('verdict')} fallback_trigger={triggered}")
        if not triggered:
            break
        if args.max_requests and args.max_requests > 0:
            # CPU/limited validation runs must not auto-chain fallback models.
            break
    if selected is not None:
        next_action = "HUMAN_REVIEW_THEN_EXPAND" if selected["verdict"] == "PASS" else "HUMAN_REVIEW_THEN_EXPAND_NEAR_MISS"
    else:
        next_action = "SCREEN_FAILED_STOP_NO_BULK_DATA"
    verdict = {
        "schema": "g18_fp16_screen_verdict_v1",
        "goal_id": "G18",
        "experiment_id": M.EXPERIMENT_ID,
        "finished_jst": now_iso(),
        "primary_model": primary,
        "attempts": attempts,
        "selected_model": selected["model"] if selected else None,
        "selected_dir": selected["dir"] if selected else None,
        "selected_verdict": selected["verdict"] if selected else None,
        "next_action": next_action,
        PREREG_SHA_FIELD: M.sha256_file(prereg_path),
        "research_evidence": bool(selected.get("research_evidence")) if selected else False,
    }
    write_json(out_root / "screen_verdict.json", verdict)
    log(f"G18_FP16_MICRO_VERDICT selected={verdict['selected_model']} verdict={verdict['selected_verdict']} next={next_action}")
    return verdict


def cmd_plan(args, prereg: dict, prereg_path: Path, expected_sha: str) -> dict:
    errs = M.validate_prereg_design(prereg)
    actual = M.sha256_file(prereg_path)
    primary = args.model or prereg["models"]["primary"]["id"]
    try:
        prereg_display = prereg_path.resolve().relative_to(M.STAGE_A4.parent).as_posix()
    except Exception:
        prereg_display = str(prereg_path)
    plan = M.build_fp16_plan(prereg, primary)
    smoke = [p for p in plan if p["phase"] == "smoke"]
    gate = [p for p in plan if p["phase"] == "gate"]
    out = {
        "schema": "g18_fp16_micro_plan_v1",
        "goal_id": "G18",
        "experiment_id": M.EXPERIMENT_ID,
        "preregistration": prereg_display,
        "preregistration_sha256": actual,
        "expected_prereg_sha256": expected_sha or None,
        "preregistration_sha256_verified": bool(expected_sha) and actual == expected_sha,
        "design_valid": not errs,
        "design_errors": errs,
        "primary_model": primary,
        "primary_plan": {"total": len(plan), "smoke": len(smoke), "gate": len(gate)},
        "fallback_plans": {m: M.plan_counts(prereg, m) for m in prereg["fallback"]["models"]},
        "caps": prereg["screen"]["caps"],
        "formats": prereg["screen"]["formats"],
        "modes": prereg["screen"]["modes"],
        "scenario_ids": prereg["screen"]["scenario_ids"],
        "seeds": prereg["screen"]["seeds"],
        "smoke_requests": [{k: r[k] for k in ("scenario_id", "format", "mode", "cap", "seed")} for r in
                           (prereg["screen"]["smoke"]["requests"])],
        "gates": prereg["screen"]["gates"],
        "hard_caps": prereg["screen"]["hard_caps"],
        "fallback_hard_caps": prereg["fallback"]["hard_caps"],
        "early_stop": prereg["screen"]["early_stop"],
        "batch_size": 1,
        "dtype": "float16",
        "load_4bit": False,
        "gpu_used": False,
        "gpu_session": None,
        "research_evidence": False,
        "note": "Plan only; no model loaded, no GPU used, no Colab call. Not research evidence.",
    }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["plan", "screen"])
    ap.add_argument("--prereg", default=str(M.DEFAULT_PREREG))
    ap.add_argument("--expected-prereg-sha256", default="")
    ap.add_argument("--model", default="")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--allow-cpu", action="store_true", help="CPU pipeline validation only; marked non-research-evidence")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--max-wall-seconds", type=float, default=0.0)
    ap.add_argument("--max-requests", type=int, default=0)
    ap.add_argument("--no-auto-fallback", action="store_true")
    ap.add_argument("--include-fallback-models", action="store_true")
    args = ap.parse_args()
    prereg_path = Path(args.prereg)
    expected = args.expected_prereg_sha256 or ""
    if not expected and prereg_path.resolve() == M.DEFAULT_PREREG.resolve():
        expected = M.EXPECTED_PREREG_SHA256
    if args.stage == "screen" and not expected:
        raise SystemExit("--expected-prereg-sha256 is required for screen runs")
    if expected:
        ok, actual = M.verify_prereg_sha256(prereg_path, expected)
        if not ok:
            raise SystemExit(f"preregistration hash mismatch: expected {expected}, got {actual} ({prereg_path})")
    prereg = M.load_prereg(prereg_path)
    if args.stage == "plan":
        out = cmd_plan(args, prereg, prereg_path, expected)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        if not out["design_valid"]:
            raise SystemExit(2)
        return
    errs = M.validate_prereg_design(prereg)
    if errs:
        raise SystemExit(f"FP16 micro prereg design invalid: {errs}")
    if not args.out_dir:
        raise SystemExit("--out-dir is required")
    cmd_screen(args, prereg, prereg_path)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""G18 bounded CPU-only micro-pilot (A4-G18-CPU-MICRO-001).

Scope: retry after the primary G18 research agent was stopped (not done after
15m). This script runs a tiny, pre-registered CPU-only pipeline validation on
the locally cached Qwen2.5-0.5B-Instruct model. It records real CPU prefill,
decode, first-meaningful-utterance and full-generation timings plus strict
parser / failure / quality-heuristic outcomes.

It is NOT GPU target evidence and never claims G18 achievement. No GPU, no
network/model download, and no paid API are used.
"""
from __future__ import annotations
import argparse
import datetime
import hashlib
import json
import os
import platform
import sys
import time
import traceback
from pathlib import Path
from typing import Any

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C  # noqa: E402
import run_a4_latency_bench as B  # noqa: E402

STAGE_A4 = HERE.parent
DEFAULT_PREREG = STAGE_A4 / "results" / "g18_cpu_micro_prereg.json"
DEFAULT_OUT = STAGE_A4 / "results" / "g18_cpu_micro_results.json"
SCHEMA = "engawa-g18-cpu-micro-results-v1"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_prereg(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        prereg = json.load(f)
    if prereg.get("schema") != "engawa-g18-cpu-micro-prereg-v1":
        raise ValueError("unexpected prereg schema")
    if prereg.get("goal_id") != "G18":
        raise ValueError("prereg is not for goal G18")
    return prereg


def validate_prereg(prereg: dict[str, Any], check_model_path: bool = True) -> dict[str, Any]:
    reqs = prereg.get("requests")
    if not isinstance(reqs, list) or not reqs:
        raise ValueError("prereg has no requests")
    model = prereg.get("model") or {}
    runtime = prereg.get("runtime") or {}
    if int(runtime.get("expected_requests", -1)) != len(reqs):
        raise ValueError("runtime.expected_requests does not match requests")
    if model.get("dtype") != "float32" or model.get("device") != "CPU":
        raise ValueError("CPU micro-pilot prereg must fix CPU float32")
    if model.get("load_4bit") is not False:
        raise ValueError("prereg must not request 4bit on CPU")
    if bool(prereg.get("research_evidence")) or bool(prereg.get("achieved_claim")):
        raise ValueError("CPU micro-pilot prereg must not claim research evidence or achievement")

    scenario_ids = {s["id"] for s in C.SCENARIOS}
    seen = set()
    for r in reqs:
        sid = r.get("scenario_id")
        if sid not in scenario_ids:
            raise ValueError(f"unknown scenario_id: {sid}")
        if r.get("format") not in C.FORMAT_INSTRUCTIONS:
            raise ValueError(f"unknown format: {r.get('format')}")
        if r.get("mode") not in ("single", "duo"):
            raise ValueError(f"unknown mode: {r.get('mode')}")
        cap = int(r.get("cap", 0))
        if cap <= 0:
            raise ValueError("cap must be positive")
        key = (sid, r.get("mode"), r.get("format"), cap)
        if key in seen:
            raise ValueError(f"duplicate request config: {key}")
        seen.add(key)

    if check_model_path:
        model_path = Path(model["local_path"])
        if not model_path.is_dir():
            raise FileNotFoundError(f"preregistered local model path missing: {model_path}")
        cfg_path = model_path / "config.json"
        if not cfg_path.is_file():
            raise FileNotFoundError(f"model config missing: {cfg_path}")
        actual_cfg_sha = sha256_file(cfg_path).lower()
        if actual_cfg_sha != str(model["config_sha256"]).lower():
            raise ValueError("model config sha256 mismatch against prereg")
        weights = model_path / "model.safetensors"
        if not weights.is_file():
            raise FileNotFoundError(f"model weights missing: {weights}")
        if weights.stat().st_size != int(model["model_safetensors_bytes"]):
            raise ValueError("model.safetensors size mismatch against prereg")
    return model


def make_request_key(prereg: dict[str, Any], req: dict[str, Any]) -> str:
    model = prereg["model"]
    return B.make_request_key(
        model.get("repo_id", "Qwen/Qwen2.5-0.5B-Instruct"),
        req["scenario_id"],
        req["mode"],
        req["format"],
        int(req["cap"]),
        int(model.get("seed", 20261223)),
        float(model.get("temperature", 0.0)),
        bool(model.get("use_prefix_cache", False)),
    )


def _error_row(prereg: dict[str, Any], req: dict[str, Any], request_key: str, exc: Exception) -> dict[str, Any]:
    model = prereg["model"]
    err = f"unhandled:{type(exc).__name__}:{exc}"
    return {
        "schema": "engawa-a4-latency-v1",
        "request_id": req["id"],
        "request_key": request_key,
        "timestamp_jst": B.now_iso(),
        "model": model.get("repo_id"),
        "backend": "transformers_manual_stream",
        "quantization": "none",
        "dtype": "torch.float32",
        "gpu": "CPU",
        "scenario_id": req["scenario_id"],
        "mode": req["mode"],
        "format": req["format"],
        "cap": int(req["cap"]),
        "seed": int(model.get("seed", 20261223)),
        "timeout_s": float(model.get("timeout_s", 120.0)),
        "user_question_present": bool(next((s for s in C.SCENARIOS if s["id"] == req["scenario_id"]), {}).get("user_question")),
        "raw": "",
        "events": [],
        "strict_parse_valid": False,
        "strict_success": False,
        "timeout": False,
        "error": err,
        "tokens_out": 0,
        "failure": True,
        "failure_reasons": [err[:200]],
        "full_generation_ms": None,
        "quality": {},
    }


def _append_jsonl(path: Path, row: dict[str, Any]) -> None:
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def _pct(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return round(numerator / denominator, 4)


def evaluate_predictions(rows: list[dict[str, Any]], prereg: dict[str, Any]) -> list[dict[str, Any]]:
    expected = len(prereg["requests"])
    n = len(rows)
    p1 = (n == expected) and all(int(r.get("tokens_out") or 0) > 0 and not r.get("timeout") for r in rows)
    p2a = (all(not (r.get("first_meaningful_ms") is not None and float(r["first_meaningful_ms"]) <= 1000.0) for r in rows) if rows else None)
    p2b = (all(not (r.get("full_generation_ms") is not None and float(r["full_generation_ms"]) <= 3000.0) for r in rows) if rows else None)
    non_error = [r for r in rows if not r.get("error")]
    p3 = bool(non_error) and all(float(r.get("prefill_ms") or 0.0) > 8000.0 for r in non_error)
    p4 = bool(rows) and all(
        not (
            r.get("strict_success")
            and (r.get("truncated") or r.get("hit_cap") or not r.get("strict_parse_valid"))
        )
        for r in rows
    )
    observed = {
        "rows": n,
        "expected_rows": expected,
        "rows_with_tokens": sum(1 for r in rows if int(r.get("tokens_out") or 0) > 0),
        "timeout_rows": sum(1 for r in rows if r.get("timeout")),
        "error_rows": sum(1 for r in rows if r.get("error")),
        "first_meaningful_le_1000_rows": sum(1 for r in rows if r.get("first_meaningful_ms") is not None and float(r["first_meaningful_ms"]) <= 1000.0),
        "full_generation_le_3000_rows": sum(1 for r in rows if r.get("full_generation_ms") is not None and float(r["full_generation_ms"]) <= 3000.0),
        "prefill_ms_min": min([float(r["prefill_ms"]) for r in non_error if r.get("prefill_ms") is not None], default=None),
        "prefill_ms_max": max([float(r["prefill_ms"]) for r in non_error if r.get("prefill_ms") is not None], default=None),
        "truncated_or_capped_rows": sum(1 for r in rows if r.get("truncated") or r.get("hit_cap")),
        "fake_closure_violations": sum(
            1
            for r in rows
            if r.get("strict_success") and (r.get("truncated") or r.get("hit_cap") or not r.get("strict_parse_valid"))
        ),
    }
    desc = {p["id"]: p["description"] for p in prereg.get("predictions", [])}
    return [
        {"id": "P1", "description": desc.get("P1", ""), "passed": bool(p1), "observed": {k: observed[k] for k in ("rows", "expected_rows", "rows_with_tokens", "timeout_rows", "error_rows")}},
        {"id": "P2a", "description": desc.get("P2a", ""), "passed": p2a, "observed": {"first_meaningful_le_1000_rows": observed["first_meaningful_le_1000_rows"], "rows": n}},
        {"id": "P2b", "description": desc.get("P2b", ""), "passed": p2b, "observed": {"full_generation_le_3000_rows": observed["full_generation_le_3000_rows"], "rows": n}},
        {"id": "P3", "description": desc.get("P3", ""), "passed": bool(p3), "observed": {"prefill_ms_min": observed["prefill_ms_min"], "prefill_ms_max": observed["prefill_ms_max"], "non_error_rows": len(non_error)}},
        {"id": "P4", "description": desc.get("P4", ""), "passed": bool(p4), "observed": {"truncated_or_capped_rows": observed["truncated_or_capped_rows"], "fake_closure_violations": observed["fake_closure_violations"]}},
    ]


def _agg_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def vals(key: str) -> list[float]:
        return [float(r[key]) for r in rows if r.get(key) is not None]

    n = len(rows)
    tokens = [int(r.get("tokens_out") or 0) for r in rows]
    user_rows = [r for r in rows if r.get("user_question_present")]
    return {
        "n": n,
        "strict_success_count": sum(1 for r in rows if r.get("strict_success")),
        "strict_parse_valid_count": sum(1 for r in rows if r.get("strict_parse_valid")),
        "failure_count": sum(1 for r in rows if r.get("failure")),
        "timeout_count": sum(1 for r in rows if r.get("timeout")),
        "error_count": sum(1 for r in rows if r.get("error")),
        "hit_cap_count": sum(1 for r in rows if r.get("hit_cap")),
        "truncated_count": sum(1 for r in rows if r.get("truncated")),
        "eos_hit_count": sum(1 for r in rows if r.get("eos_hit")),
        "early_stop_count": sum(1 for r in rows if r.get("early_stop")),
        "meaningful_ge2_count": sum(1 for r in rows if int(r.get("meaningful_count") or 0) >= 2),
        "screen_grounded_count": sum(1 for r in rows if r.get("screen_grounded_heuristic")),
        "repetition_flag_count": sum(1 for r in rows if r.get("repetition_flag")),
        "user_question_rows": len(user_rows),
        "user_reply_heuristic_count": sum(1 for r in user_rows if r.get("user_reply_heuristic")),
        "tokens_out_total": sum(tokens),
        "tokens_out_mean": round(sum(tokens) / n, 2) if n else None,
        "prefill_ms_p50": C.percentile(vals("prefill_ms"), 50),
        "prefill_ms_p95": C.percentile(vals("prefill_ms"), 95),
        "decode_ms_p50": C.percentile(vals("decode_compute_ms"), 50),
        "decode_tok_per_sec_p50": C.percentile(vals("decode_tok_per_sec"), 50),
        "first_meaningful_ms_p50": C.percentile(vals("first_meaningful_ms"), 50),
        "first_meaningful_ms_p95": C.percentile(vals("first_meaningful_ms"), 95),
        "full_generation_ms_p50": C.percentile(vals("full_generation_ms"), 50),
        "full_generation_ms_p95": C.percentile(vals("full_generation_ms"), 95),
        "mean_chars": round(sum(float(r.get("mean_chars") or 0.0) for r in rows) / n, 2) if n else None,
    }


def summarize_micro(
    rows: list[dict[str, Any]],
    prereg: dict[str, Any],
    prereg_sha256: str,
    meta: dict[str, Any],
) -> dict[str, Any]:
    base = C.summarize(rows)
    counts = _agg_rows(rows)
    by_format = {}
    for fmt in sorted({r.get("format") for r in rows if r.get("format")}):
        by_format[fmt] = _agg_rows([r for r in rows if r.get("format") == fmt])
    first_p50 = base["overall"]["first_meaningful_ms"]["p50"]
    full_p95 = base["overall"]["full_generation_ms"]["p95"]
    expected = len(prereg["requests"])
    summary = {
        "schema": SCHEMA,
        "experiment_id": prereg["experiment_id"],
        "goal_id": prereg["goal_id"],
        "created_jst": prereg["created_jst"],
        "finished_jst": meta.get("finished_jst"),
        "prereg_path": str(meta.get("prereg_path")),
        "prereg_sha256": prereg_sha256,
        "agent_model": prereg["agent_model"],
        "experiment_model": prereg["model"]["repo_id"],
        "evidence_kind": prereg["evidence_kind"],
        "research_evidence": False,
        "achieved_claim": False,
        "gpu_used": False,
        "gpu_session": None,
        "paid_api_usd": 0.0,
        "primary_failure": prereg["primary_failure"],
        "alternative_method": prereg["alternative_method"],
        "meta": {
            "device": meta.get("device"),
            "dtype": meta.get("dtype"),
            "model_path": prereg["model"]["local_path"],
            "resolved_snapshot_revision": prereg["model"]["resolved_snapshot_revision"],
            "load_4bit": False,
            "use_prefix_cache": False,
            "non_thinking": True,
            "temperature": prereg["model"]["temperature"],
            "top_p": prereg["model"]["top_p"],
            "seed": prereg["model"]["seed"],
            "timeout_s": prereg["model"]["timeout_s"],
            "load_seconds": meta.get("load_seconds"),
            "wall_seconds": meta.get("wall_seconds"),
            "python": platform.python_version(),
            "torch": meta.get("torch"),
            "transformers": meta.get("transformers"),
            "platform": platform.platform(),
            "offline_env": {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"},
        },
        "completion": {
            "expected_requests": expected,
            "completed_requests": len(rows),
            "complete": len(rows) == expected and not bool(meta.get("stopped_by_budget")),
            "stopped_by_budget": bool(meta.get("stopped_by_budget")),
            "unhandled_errors": int(meta.get("unhandled_errors") or 0),
            "wall_budget_s": float(prereg["runtime"].get("wall_budget_s", 420.0)),
        },
        "counts": counts,
        "by_format": by_format,
        "g18_speed_checks_cpu_only": {
            "first_meaningful_p50_ms": first_p50,
            "first_meaningful_p50_le_1000": bool(first_p50 is not None and first_p50 <= 1000.0),
            "full_generation_p95_ms": full_p95,
            "full_generation_p95_le_3000": bool(full_p95 is not None and full_p95 <= 3000.0),
            "g18_achieved": False,
            "note": "CPU float32 0.5B pipeline validation; even passing a speed threshold here would not be target-model/GPU evidence.",
        },
        "predictions": evaluate_predictions(rows, prereg),
        "base_summary": base,
        "rows": rows,
    }
    return summary


def execute_micro(
    prereg: dict[str, Any],
    prereg_path: Path,
    out_path: Path,
    engine: Any,
    t_start: float,
    load_seconds: float,
    engine_meta: dict[str, Any] | None = None,
    progress_fn: Any = print,
) -> dict[str, Any]:
    """Run frozen requests through an engine-like object and write results."""
    validate_prereg(prereg, check_model_path=False)
    prereg_sha = sha256_file(prereg_path)
    model = prereg["model"]
    scenarios = {s["id"]: s for s in C.SCENARIOS}
    rows_path = out_path.with_name(out_path.stem + ".rows.jsonl")
    if rows_path.exists():
        rows_path.unlink()
    rows: list[dict[str, Any]] = []
    stopped_by_budget = False
    unhandled_errors = 0
    wall_budget = float(prereg["runtime"].get("wall_budget_s", 420.0))
    expected = len(prereg["requests"])
    for i, req in enumerate(prereg["requests"]):
        if (time.perf_counter() - t_start) > wall_budget:
            stopped_by_budget = True
            progress_fn(f"G18_CPU_MICRO_BUDGET_STOP before={req['id']} elapsed_s={time.perf_counter() - t_start:.1f}")
            break
        scenario = scenarios[req["scenario_id"]]
        key = make_request_key(prereg, req)
        try:
            rec = engine.generate_request(
                scenario,
                req["format"],
                int(req["cap"]),
                req["mode"],
                int(model.get("seed", 20261223)),
                timeout_s=float(model.get("timeout_s", 120.0)),
                temperature=float(model.get("temperature", 0.0)),
                top_p=float(model.get("top_p", 1.0)),
                stop_after_utterances=int(model.get("stop_after_utterances", 4)),
                request_key=key,
            )
        except Exception as exc:  # noqa: BLE001
            unhandled_errors += 1
            rec = _error_row(prereg, req, key, exc)
            rec["traceback"] = traceback.format_exc()[-1200:]
        rec["request_id"] = req["id"]
        rec["request_purpose"] = req.get("purpose")
        rec["prereg_experiment_id"] = prereg["experiment_id"]
        rec["research_evidence"] = False
        rec["cpu_only"] = True
        _append_jsonl(rows_path, rec)
        rows.append(rec)
        progress_fn(
            "G18_CPU_MICRO_PROGRESS "
            f"n={len(rows)}/{expected} id={req['id']} sc={req['scenario_id']} fmt={req['format']} "
            f"mode={req['mode']} cap={req['cap']} tok={rec.get('tokens_out')} "
            f"prefill={rec.get('prefill_ms')} decode_tok_s={rec.get('decode_tok_per_sec')} "
            f"first={rec.get('first_meaningful_ms')} full={rec.get('full_generation_ms')} "
            f"ok={rec.get('strict_success')} fail={rec.get('failure')} "
            f"reasons={','.join(rec.get('failure_reasons') or [])[:120]}"
        )
    wall_seconds = round(time.perf_counter() - t_start, 2)
    meta = dict(engine_meta or {})
    meta.update(
        {
            "finished_jst": B.now_iso(),
            "load_seconds": round(float(load_seconds), 2),
            "wall_seconds": wall_seconds,
            "stopped_by_budget": stopped_by_budget,
            "unhandled_errors": unhandled_errors,
            "prereg_path": str(prereg_path),
        }
    )
    summary = summarize_micro(rows, prereg, prereg_sha, meta)
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prereg", default=str(DEFAULT_PREREG))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--validate-only", action="store_true")
    args = ap.parse_args()
    prereg_path = Path(args.prereg)
    out_path = Path(args.out)
    prereg = load_prereg(prereg_path)
    validate_prereg(prereg, check_model_path=True)
    if args.validate_only:
        print(json.dumps({"valid": True, "requests": len(prereg["requests"]), "prereg_sha256": sha256_file(prereg_path)}, indent=2))
        return
    if out_path.exists() and not args.overwrite:
        raise SystemExit(f"refusing to overwrite existing {out_path}; use --overwrite")
    if out_path.exists() and args.overwrite:
        out_path.unlink()
    model = prereg["model"]
    print(f"G18_CPU_MICRO_START experiment={prereg['experiment_id']} model={model['repo_id']} device=CPU dtype=float32 timeout_s={model['timeout_s']} rows={len(prereg['requests'])}", flush=True)
    t_start = time.perf_counter()
    # Imported only after offline env and prereg validation.
    engine = B.HFStreamEngine(
        model["local_path"],
        load_4bit=False,
        use_prefix_cache=False,
        dtype="float32",
        allow_cpu=True,
    )
    load_seconds = time.perf_counter() - t_start
    engine_meta = {
        "device": engine.gpu_name,
        "dtype": str(engine.compute_dtype),
        "torch": engine.torch.__version__,
        "transformers": engine.transformers_version,
        "load_4bit": False,
        "use_prefix_cache": False,
    }
    summary = execute_micro(prereg, prereg_path, out_path, engine, t_start, load_seconds, engine_meta)
    ov = summary["base_summary"]["overall"]
    print(
        "G18_CPU_MICRO_DONE "
        f"complete={summary['completion']['complete']} rows={summary['completion']['completed_requests']}/{summary['completion']['expected_requests']} "
        f"load_s={summary['meta']['load_seconds']} wall_s={summary['meta']['wall_seconds']} "
        f"strict_success={ov['strict_success_rate']} failures={ov['failures']} timeouts={ov['timeouts']} "
        f"first_p50={ov['first_meaningful_ms']['p50']} full_p95={ov['full_generation_ms']['p95']} "
        f"out={out_path}",
        flush=True,
    )


if __name__ == "__main__":
    main()

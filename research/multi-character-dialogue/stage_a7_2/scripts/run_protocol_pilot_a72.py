#!/usr/bin/env python3
"""Run the preregistered Stage A7.2 G19-ALT-002 minimal-protocol pilot.

Executes 24 frozen scenes x 2 plain-line protocols (P0_plain_lines,
P1_labeled_lines) serially through the existing isolated OpenCode Go
conversation harness (opencode-go/deepseek-v4.1-flash; clean temp workspace,
tools denied, fresh session per call, paid direct API 0 calls/$0, GPU 0 CU).

One attempt per (scenario, protocol); failures are recorded, never retried.
After the first 8 serial attempts (first 4 paired-format scenes x P0/P1) the
preregistered early-stop rule is evaluated: if (empty_output + timeout +
contamination/meta_leak) / 8 >= 0.50, stop immediately and do not run the
remaining 40 attempts.

Wall time is T3/OpenCode CLI wall including harness overhead; it is NOT
direct DeepSeek API latency or TTFT.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import generate_a72 as G  # noqa: E402
import protocol_eval_a72 as EV  # noqa: E402

METHODS = ["P0_plain_lines", "P1_labeled_lines"]
EARLY_OUTCOMES = ("empty_output", "timeout", "contamination/meta_leak")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_jsonl(path: Path):
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def ordered_scenes(manifest, scenarios):
    by_id = {s["id"]: s for s in scenarios}
    order = list(manifest["paired_format_ids"]) + list(manifest["heldout_single_ids"]) + list(manifest["heldout_duo_ids"])
    if len(order) != 24 or len(set(order)) != 24:
        raise SystemExit(f"expected 24 unique ordered scene ids, got {len(order)}/{len(set(order))}")
    if set(order) != set(by_id):
        raise SystemExit("manifest scene order does not match frozen protocol scenario file")
    return [by_id[i] for i in order]


def evaluate_outcomes(rows, sc_by_id, splits):
    evals = []
    for r in rows:
        sc = sc_by_id.get(r.get("scenario_id"))
        if not sc:
            continue
        e = EV.evaluate_row(r, sc, split=splits.get(sc["id"]))
        evals.append(e)
    return evals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="opencode-go/deepseek-v4.1-flash")
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--out", default=str(ROOT / "data" / "deepseek_protocol.jsonl"))
    ap.add_argument("--meta", default=str(ROOT / "data" / "deepseek_protocol_meta.json"))
    ap.add_argument("--state", default=str(ROOT / "results" / "protocol_pilot_run_state.json"))
    ap.add_argument("--workers-dir", default=str(ROOT / "tmp" / "opencode_workers_protocol_a72"))
    ap.add_argument("--max-new", type=int, default=0, help="optional debug limit on new calls; 0 = no limit")
    args = ap.parse_args()

    data_dir = ROOT / "data"
    manifest = json.loads((data_dir / "protocol_pilot_manifest.json").read_text(encoding="utf-8"))
    sc_path = data_dir / "scenarios_a72_protocol.jsonl"
    got_sha = sha256_file(sc_path)
    if got_sha != manifest["scenario_file_sha256"]:
        raise SystemExit(f"frozen scenario sha mismatch: {got_sha} != {manifest['scenario_file_sha256']}")
    if sha256_file(HERE / "prompts_a72.py") != manifest.get("prompt_code_sha256"):
        raise SystemExit("prompts_a72.py changed since preregistration manifest")
    scenarios = load_jsonl(sc_path)
    scenes = ordered_scenes(manifest, scenarios)
    splits = manifest["splits"]
    sc_by_id = {s["id"]: s for s in scenes}
    tasks = [(sc, m) for sc in scenes for m in METHODS]
    if len(tasks) != 48:
        raise SystemExit(f"expected 48 pilot tasks, got {len(tasks)}")
    # Frozen early-stop window = first 8 serial attempts (first 4 paired scenes x P0/P1).
    first8_keys = {(sc["id"], m) for sc, m in tasks[:8]}
    assert len(first8_keys) == 8

    out_path = Path(args.out)
    meta_path = Path(args.meta)
    state_path = Path(args.state)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    existing_rows = load_jsonl(out_path)
    done = {}
    for r in existing_rows:
        key = (r.get("scenario_id"), r.get("method"))
        if key[0] and key[1]:
            done[key] = r
    if len(existing_rows) != len(done):
        # One attempt per row is the preregistered contract; report duplicates rather than hide them.
        print(f"WARNING existing rows={len(existing_rows)} unique={len(done)}", flush=True)

    worker_dir = Path(args.workers_dir) / f"w0_{os_pid()}"
    G.make_agent_config(worker_dir)
    started = time.time()
    new_rows = []
    stopped_early = False
    early_stop_info = None
    checked_first8 = False
    serial_count = len(done)

    def save_state(complete=False):
        evals = evaluate_outcomes(list(done.values()), sc_by_id, splits)
        state = {
            "schema": "engawa-a72-protocol-pilot-run-state-v1",
            "experiment": "G19-ALT-002",
            "model": args.model,
            "updated_epoch": time.time(),
            "workers": 1,
            "serial": True,
            "attempts_expected": 48,
            "attempts_recorded_unique": len(done),
            "raw_rows_in_file": len(load_jsonl(out_path)),
            "completed": bool(complete),
            "stopped_early": stopped_early,
            "early_stop_checked_after_first_8": checked_first8,
            "early_stop": early_stop_info,
            "preview_outcomes": {
                "strict_success": sum(1 for e in evals if e["attempt_outcome"] == "strict_success"),
                "empty_output": sum(1 for e in evals if e["attempt_outcome"] == "empty_output"),
                "timeout": sum(1 for e in evals if e["attempt_outcome"] == "timeout"),
                "contamination/meta_leak": sum(1 for e in evals if e["attempt_outcome"] == "contamination/meta_leak"),
                "other": sum(1 for e in evals if e["attempt_outcome"] not in ("strict_success", "empty_output", "timeout", "contamination/meta_leak")),
            },
            "paid_api_calls": 0,
            "paid_api_usd": 0.0,
            "gpu_cu": 0.0,
            "note": "Serial OpenCode Go isolated CLI calls; one attempt per (scene, protocol); failures recorded not retried. Wall time is harness-inclusive, not direct API latency.",
        }
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        return evals

    # If the first 8 already exist from a previous partial run, honor the early stop.
    if first8_keys.issubset(done.keys()):
        first8_rows = [done[k] for k in [ (sc["id"], m) for sc, m in tasks[:8] ]]
        evals8 = evaluate_outcomes(first8_rows, sc_by_id, splits)
        fails8 = sum(1 for e in evals8 if e["attempt_outcome"] in EARLY_OUTCOMES)
        checked_first8 = True
        early_stop_info = {
            "attempts": len(evals8),
            "failures": fails8,
            "failure_rate": round(fails8 / len(evals8), 4) if evals8 else None,
            "outcomes": {k: sum(1 for e in evals8 if e["attempt_outcome"] == k) for k in ("strict_success", "parse_failure", "timeout", "empty_output", "contamination/meta_leak", "hit_cap", "other")},
        }
        if fails8 / len(evals8) >= 0.50:
            stopped_early = True

    new_calls = 0
    for idx, (sc, method) in enumerate(tasks, start=1):
        key = (sc["id"], method)
        if key in done:
            continue
        if stopped_early:
            break
        if args.max_new and new_calls >= args.max_new:
            break
        rec = G.run_one(sc, method, worker_dir, args.model, args.timeout, "protocol_pilot")
        rec["pilot_serial_order"] = idx
        rec["paid_api_calls"] = 0
        rec["gpu_cu"] = 0.0
        with open(out_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            import os as _os
            _os.fsync(f.fileno())
        done[key] = rec
        new_rows.append(rec)
        new_calls += 1
        tok = rec.get("tokens") or {}
        print(
            f"PROTOCOL_PILOT_PROGRESS {len(done)}/48 serial={idx} sc={sc['id']} mode={sc['mode']} "
            f"method={method} strict={rec.get('strict_parse')} timeout={rec.get('timed_out')} "
            f"lines={rec.get('line_count')} wall_ms={rec.get('wall_ms')} "
            f"tokens_total={tok.get('total_accounted')} err={rec.get('parse_error')}",
            flush=True,
        )
        if key in first8_keys and first8_keys.issubset(done.keys()):
            first8_rows = [done[k] for k in [(s["id"], m) for s, m in tasks[:8]]]
            evals8 = evaluate_outcomes(first8_rows, sc_by_id, splits)
            fails8 = sum(1 for e in evals8 if e["attempt_outcome"] in EARLY_OUTCOMES)
            outcomes8 = {k: sum(1 for e in evals8 if e["attempt_outcome"] == k) for k in ("strict_success", "parse_failure", "timeout", "empty_output", "contamination/meta_leak", "hit_cap", "other")}
            rate8 = round(fails8 / len(evals8), 4) if evals8 else None
            checked_first8 = True
            early_stop_info = {
                "attempts": len(evals8),
                "failures": fails8,
                "failure_rate": rate8,
                "outcomes": outcomes8,
                "threshold": ">=0.50 stops pilot immediately",
                "rule_triggered": bool(rate8 is not None and rate8 >= 0.50),
            }
            if rate8 >= 0.50:
                stopped_early = True
                print(
                    f"PROTOCOL_PILOT_EARLY_STOP failures={fails8}/8 rate={rate8} outcomes={outcomes8}",
                    flush=True,
                )
                break
            else:
                print(
                    f"PROTOCOL_PILOT_CONTINUE_INSPECTION failures={fails8}/8 rate={rate8} outcomes={outcomes8}",
                    flush=True,
                )

    elapsed = round(time.time() - started, 2)
    rows = list(done.values())
    complete = len(done) == 48
    evals = save_state(complete=complete)

    tokens_sum = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    total_accounted = 0
    by_method = {}
    for r in rows:
        t = r.get("tokens") or {}
        for k in tokens_sum:
            tokens_sum[k] += int(t.get(k) or 0)
        ta = int(t.get("total_accounted") or (int(t.get("input") or 0) + int(t.get("output") or 0) + int(t.get("reasoning") or 0)))
        total_accounted += ta
        m = r.get("method") or "?"
        b = by_method.setdefault(m, {"n": 0, "strict": 0, "timeout": 0, "empty": 0, "lines": 0, "tokens": 0, "wall_ms": []})
        b["n"] += 1
        b["strict"] += 1 if r.get("strict_parse") else 0
        b["timeout"] += 1 if r.get("timed_out") else 0
        b["empty"] += 1 if not str(r.get("assistant_text") or "").strip() else 0
        b["lines"] += int(r.get("line_count") or 0)
        b["tokens"] += ta
        if isinstance(r.get("wall_ms"), (int, float)):
            b["wall_ms"].append(r["wall_ms"])

    meta = {
        "schema": "engawa-a72-deepseek-run-meta-v1",
        "experiment": "protocol_pilot",
        "experiment_id": "G19-ALT-002",
        "updated_jst": G.now_iso(),
        "model": args.model,
        "agent": G.AGENT_ID,
        "policy": "OpenCode Go existing isolated path; paid direct DeepSeek API 0 calls/$0; GPU 0 CU; outputs research/eval only until training-use terms confirmed",
        "scenarios_file": str(sc_path),
        "scenarios_sha256": got_sha,
        "scenarios_total": len(scenes),
        "methods": METHODS,
        "workers": 1,
        "serial": True,
        "attempts_per_row": 1,
        "retries": 0,
        "timeout_s": args.timeout,
        "rows_total_in_file_raw": len(load_jsonl(out_path)),
        "rows_total_in_file_unique": len(rows),
        "new_rows_this_run": len(new_rows),
        "attempts_recorded": len(rows),
        "attempts_expected": 48,
        "complete": complete,
        "stopped_early": stopped_early,
        "first8_inspected": checked_first8,
        "early_stop": early_stop_info,
        "elapsed_seconds_this_run": elapsed,
        "tokens_total_this_file": total_accounted,
        "tokens_breakdown": tokens_sum,
        "by_method": by_method,
        "paid_api_calls": 0,
        "paid_api_usd": 0.0,
        "gpu_cu": 0.0,
        "preview_outcomes": {
            "strict_success": sum(1 for e in evals if e["attempt_outcome"] == "strict_success"),
            "empty_output": sum(1 for e in evals if e["attempt_outcome"] == "empty_output"),
            "timeout": sum(1 for e in evals if e["attempt_outcome"] == "timeout"),
            "contamination/meta_leak": sum(1 for e in evals if e["attempt_outcome"] == "contamination/meta_leak"),
            "parse_failure": sum(1 for e in evals if e["attempt_outcome"] == "parse_failure"),
        },
        "note": "Fresh isolated sessions in clean temp workspace with tools denied; conversation-only input; serial workers=1; one attempt per row, failures recorded including empty outputs and timeouts. Usage from OpenCode step_finish events. T3/OpenCode wall is harness-inclusive CLI wall, NOT direct API latency.",
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("PROTOCOL_PILOT_DONE", json.dumps({
        "attempts": len(rows), "new": len(new_rows), "complete": complete, "stopped_early": stopped_early,
        "elapsed_s": elapsed, "tokens_total": total_accounted,
        "by_method": {k: {"n": v["n"], "strict": v["strict"], "timeout": v["timeout"], "empty": v["empty"], "lines": v["lines"], "tokens": v["tokens"]} for k, v in by_method.items()},
        "early_stop": early_stop_info,
    }, ensure_ascii=False), flush=True)


def os_pid():
    import os
    return os.getpid()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""G18 CPU-only contract/stress audit (retry-2).

Bounded deterministic CPU-only scope after the primary research agent turn
timed out at 15m. No GPU, no Colab, no model weights, no network, no paid API.
Uses the canonical `a4_latency_core.py` parsers, quality heuristics, local
metadata inference, and display scheduler with synthetic payloads/arrivals.

This is pipeline contract evidence only; it is NOT G18 latency/quality research
evidence and can never support achievedClaim=true.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C  # noqa: E402

RESULTS_DIR = HERE.parent / "results"
PREREG_PATH = RESULTS_DIR / "g18_cpu_contract_prereg.json"
RESULTS_PATH = RESULTS_DIR / "g18_cpu_contract_results.json"

EXPERIMENT_ID = "A4-G18-CPU-CONTRACT-002"
AGENT_MODEL = "opencode-go/deepseek-v4.1-flash"
MODES = ("single", "duo")
FORMATS = tuple(C.FORMAT_KEYS)

PREREG: dict[str, Any] = {
    "schema": "engawa-g18-cpu-contract-prereg-v1",
    "experiment_id": EXPERIMENT_ID,
    "created_utc_date": "2026-12-23",
    "goal_id": "G18",
    "claim_boundary": {
        "achievedClaim": False,
        "research_evidence": False,
        "gpuUsed": False,
        "paid_api_usd": 0,
        "model_weights_loaded": False,
        "note": "Deterministic CPU contract audit only; not owned-GPU OSS latency/quality evidence.",
    },
    "model": {
        "agent_model": AGENT_MODEL,
        "experiment_model": None,
        "note": "No LLM weights loaded or inference performed; synthetic payloads only.",
    },
    "primary_failure": {
        "reason": "Primary research agent turn was stopped: not done after 15m (orchestration timeout).",
        "prior_cpu_smoke_note": "Prior primary CPU smoke with local Qwen2.5-0.5B-Instruct hit 8s timeout during 11.8-13.2s CPU prefill (0 output tokens).",
    },
    "alternative_method": (
        "Bounded deterministic CPU-only contract/stress audit of canonical "
        "a4_latency_core strict parsers, quality/failure heuristics, local metadata, "
        "and display scheduler across 12 scenarios x 2 modes x 3 formats."
    ),
    "predictions": {
        "P1_valid_payloads_strict_parse": "72/72 valid synthetic payloads parse strict_success=true.",
        "P2_malformed_truncated_forced_filler_rejected": "All 72 each of truncated, forced-closure, and filler-only payloads have strict_success=false.",
        "P3_single_mode_speaker_violation_rejected": "All 36 single-mode payloads containing speaker B fail strict/speaker guard.",
        "P4_echo_and_duplicate_flagged": "All 30 user-question echo cases are flagged user_question_echo=true and user_reply=false; all 72 duplicate pairs flag repetition_flag=true.",
        "P5_display_scheduler_invariants": "All 288 scheduler rows satisfy gap>=target_gap>=150 and display>=arrival; fast profile gap rate=1.0; slow CPU profile gap rate=0.0.",
    },
}

VALID_EVENTS_DUO = [
    ("A", "足場が崩れた！"),
    ("B", "下まで落ちるよ！"),
    ("A", "急いで逃げよう。"),
]
VALID_EVENTS_SINGLE = [
    ("A", "足場が崩れた！"),
    ("A", "急いで逃げよう。"),
    ("A", "次はどうする？"),
]

ARRIVAL_PROFILES = {
    "fast": [100.0, 250.0, 450.0],
    "moderate": [500.0, 1100.0, 1700.0],
    "slow_cpu": [13560.0, 15000.0, 17000.0],
    "irregular": [0.0, 120.0, 2000.0],
}


def valid_events(mode: str) -> list[tuple[str, str]]:
    return list(VALID_EVENTS_DUO if mode == "duo" else VALID_EVENTS_SINGLE)


def encode_payload(fmt: str, events: list[tuple[str, str]]) -> str:
    if fmt == "json_min":
        return json.dumps(
            {"e": [{"s": s, "t": t} for s, t in events]},
            ensure_ascii=False,
            separators=(",", ":"),
        )
    if fmt == "ndjson":
        return "\n".join(
            json.dumps({"s": s, "t": t}, ensure_ascii=False, separators=(",", ":"))
            for s, t in events
        ) + "\n"
    if fmt == "custom":
        return "\n".join(f"{s}|{t}" for s, t in events) + "\n"
    raise ValueError(f"unknown format: {fmt}")


def parse_payload(fmt: str, mode: str, raw: str, *, hit_cap: bool = False,
                  chunk_size: int = 7) -> dict[str, Any]:
    parser = C.make_parser(fmt, mode)
    step = max(1, int(chunk_size))
    for i in range(0, len(raw), step):
        parser.feed(raw[i:i + step])
    return parser.finalize(hit_cap=hit_cap)


def quality_for(scenario: dict[str, Any], mode: str, fmt: str, events: list[tuple[str, str]]) -> dict[str, Any]:
    raw = encode_payload(fmt, events)
    parsed = parse_payload(fmt, mode, raw)
    sc = C.scenario_for_mode(scenario, mode)
    result = dict(parsed)
    result["events"] = parsed.get("events", [])
    q = C.quality_heuristics(result, sc)
    return {"parsed": parsed, "quality": q}


def run_audit() -> dict[str, Any]:
    started = time.perf_counter()
    valid_total = 0
    valid_passed = 0
    rej = {"truncated": [0, 0], "forced_closure": [0, 0], "filler_only": [0, 0]}
    single_violation = [0, 0]
    echo = [0, 0]
    duplicate = [0, 0]
    scheduler_rows: list[dict[str, Any]] = []
    scheduler_invariants_ok = 0
    per_profile: dict[str, list[dict[str, Any]]] = {k: [] for k in ARRIVAL_PROFILES}

    for scenario in C.SCENARIOS:
        for mode in MODES:
            sc = C.scenario_for_mode(scenario, mode)
            events = valid_events(mode)
            for fmt in FORMATS:
                valid_total += 1
                raw = encode_payload(fmt, events)
                parsed = parse_payload(fmt, mode, raw)
                if parsed.get("strict_parse_valid") and parsed.get("strict_success"):
                    valid_passed += 1

                # 1. Truncated payload at cap: never repaired/force-closed.
                rej["truncated"][1] += 1
                trunc = parse_payload(fmt, mode, raw[:-3], hit_cap=True)
                if not trunc.get("strict_success"):
                    rej["truncated"][0] += 1

                # 2. Syntactically closed payload whose last text is incomplete.
                bad_events = list(events[:-1]) + [("A", "急いで")]
                forced = parse_payload(fmt, mode, encode_payload(fmt, bad_events), hit_cap=False)
                rej["forced_closure"][1] += 1
                if not forced.get("strict_success"):
                    rej["forced_closure"][0] += 1

                # 3. Filler-only payload must fail meaningful/strict checks.
                filler_events = [(s, "あ。") for s, _ in events]
                filler = parse_payload(fmt, mode, encode_payload(fmt, filler_events), hit_cap=False)
                rej["filler_only"][1] += 1
                if not filler.get("strict_success"):
                    rej["filler_only"][0] += 1

                # 4. Single-mode disallowed speaker B must fail.
                if mode == "single":
                    single_violation[1] += 1
                    bad_speaker = list(events)
                    bad_speaker[1] = ("B", "下まで落ちるよ！")
                    pv = parse_payload(fmt, mode, encode_payload(fmt, bad_speaker), hit_cap=False)
                    if (not pv.get("strict_success")
                            and "B" in (pv.get("disallowed_speakers") or [])):
                        single_violation[0] += 1

                # 5. User-question echo must not count as a reply.
                user_q = scenario.get("user_question")
                if user_q:
                    echo[1] += 1
                    echo_events = list(events)
                    echo_events[0] = ("A", user_q)
                    res = quality_for(scenario, mode, fmt, echo_events)
                    q = res["quality"]
                    if q.get("user_question_echo") is True and q.get("user_reply_heuristic") is False:
                        echo[0] += 1

                # 6. Exact duplicate pair must set repetition_flag.
                duplicate[1] += 1
                dup_events = list(events)
                dup_events[1] = (dup_events[1][0], dup_events[0][1])
                res = quality_for(scenario, mode, fmt, dup_events)
                if res["quality"].get("repetition_flag") is True:
                    duplicate[0] += 1

                # 7. Display scheduler invariants across arrival profiles.
                if parsed.get("strict_success"):
                    for profile, arrivals in ARRIVAL_PROFILES.items():
                        sched = C.schedule_display(
                            parsed["events"], arrivals,
                            screen=sc.get("screen"), history=sc.get("history"),
                        )
                        actual = sched["display_gaps_actual_ms"]
                        targets = sched["display_gaps_target_ms"]
                        times = sched["display_times_ms"]
                        ok = (
                            len(actual) == 2
                            and len(targets) == 2
                            and all(a >= t >= 150 for a, t in zip(actual, targets))
                            and all(g <= 600 for g in targets)
                            and all(t >= arr for t, arr in zip(times, arrivals))
                            and all(sched["events"][i]["local"]["source"] == "local_rules_v1_no_llm"
                                    for i in range(len(sched["events"])))
                        )
                        if ok:
                            scheduler_invariants_ok += 1
                        row = {
                            "scenario_id": scenario["id"],
                            "mode": mode,
                            "format": fmt,
                            "profile": profile,
                            "gap_within_target_rate": sched["gap_within_target_rate"],
                            "first_display_ms": sched["first_display_ms"],
                            "last_display_start_ms": sched["last_display_start_ms"],
                            "display_gaps_actual_ms": actual,
                            "display_gaps_target_ms": targets,
                            "invariants_ok": ok,
                        }
                        scheduler_rows.append(row)
                        per_profile[profile].append(row)

    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)

    def profile_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
        rates = [r["gap_within_target_rate"] for r in rows if r["gap_within_target_rate"] is not None]
        return {
            "n": len(rows),
            "gap_rate_min": min(rates) if rates else None,
            "gap_rate_max": max(rates) if rates else None,
            "gap_rate_mean": round(sum(rates) / len(rates), 4) if rates else None,
            "first_display_max_ms": max((r["first_display_ms"] for r in rows), default=None),
            "last_display_max_ms": max((r["last_display_start_ms"] for r in rows), default=None),
            "invariants_ok": sum(1 for r in rows if r["invariants_ok"]),
        }

    prof_summary = {k: profile_summary(v) for k, v in per_profile.items()}
    predictions = {
        "P1_valid_payloads_strict_parse": {
            "passed": valid_passed == valid_total and valid_total == 72,
            "detail": f"{valid_passed}/{valid_total}",
        },
        "P2_malformed_truncated_forced_filler_rejected": {
            "passed": all(a == b and b == 72 for a, b in rej.values()),
            "detail": {k: f"{a}/{b}" for k, (a, b) in rej.items()},
        },
        "P3_single_mode_speaker_violation_rejected": {
            "passed": single_violation[0] == single_violation[1] and single_violation[1] == 36,
            "detail": f"{single_violation[0]}/{single_violation[1]}",
        },
        "P4_echo_and_duplicate_flagged": {
            "passed": (echo[0] == echo[1] and echo[1] == 30
                       and duplicate[0] == duplicate[1] and duplicate[1] == 72),
            "detail": {"echo": f"{echo[0]}/{echo[1]}", "duplicate": f"{duplicate[0]}/{duplicate[1]}"},
        },
        "P5_display_scheduler_invariants": {
            "passed": (
                scheduler_invariants_ok == len(scheduler_rows) == 288
                and prof_summary["fast"]["gap_rate_min"] == 1.0
                and prof_summary["slow_cpu"]["gap_rate_max"] == 0.0
            ),
            "detail": {
                "invariants": f"{scheduler_invariants_ok}/{len(scheduler_rows)}",
                "fast_gap_rate_min": prof_summary["fast"]["gap_rate_min"],
                "slow_cpu_gap_rate_max": prof_summary["slow_cpu"]["gap_rate_max"],
            },
        },
    }
    return {
        "schema": "engawa-g18-cpu-contract-results-v1",
        "experiment_id": EXPERIMENT_ID,
        "goal_id": "G18",
        "model": {"agent_model": AGENT_MODEL, "experiment_model": None, "model_weights_loaded": False},
        "claim_boundary": {
            "achievedClaim": False,
            "research_evidence": False,
            "gpuUsed": False,
            "gpuSession": "none",
            "paid_api_usd": 0,
            "cpu_only": True,
        },
        "primary_failure": PREREG["primary_failure"],
        "alternative_method": PREREG["alternative_method"],
        "counts": {
            "scenarios": len(C.SCENARIOS),
            "modes": len(MODES),
            "formats": len(FORMATS),
            "valid_configs": valid_total,
            "scheduler_rows": len(scheduler_rows),
            "elapsed_ms": elapsed_ms,
        },
        "records": {
            "valid_strict_success": f"{valid_passed}/{valid_total}",
            "rejected": {k: f"{a}/{b}" for k, (a, b) in rej.items()},
            "single_mode_speaker_violation_rejected": f"{single_violation[0]}/{single_violation[1]}",
            "echo_flagged_not_reply": f"{echo[0]}/{echo[1]}",
            "duplicate_repetition_flagged": f"{duplicate[0]}/{duplicate[1]}",
            "scheduler_invariants_ok": f"{scheduler_invariants_ok}/{len(scheduler_rows)}",
        },
        "scheduler_by_profile": prof_summary,
        "predictions": predictions,
        "all_predictions_passed": all(p["passed"] for p in predictions.values()),
        "scheduler_rows": scheduler_rows,
    }


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write-prereg", action="store_true")
    ap.add_argument("--out", default=str(RESULTS_PATH))
    args = ap.parse_args()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    if args.write_prereg:
        PREREG_PATH.write_text(
            json.dumps(PREREG, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8", newline="\n",
        )
        print(f"wrote prereg: {PREREG_PATH} sha256={sha256_file(PREREG_PATH)}")
        return 0

    if not PREREG_PATH.exists():
        raise SystemExit(f"prereg missing: {PREREG_PATH} (run with --write-prereg first)")
    stored = json.loads(PREREG_PATH.read_text(encoding="utf-8"))
    if stored.get("experiment_id") != EXPERIMENT_ID or stored.get("predictions") != PREREG["predictions"]:
        raise SystemExit("prereg contract mismatch; refusing to run")

    out = run_audit()
    out["prereg_sha256"] = sha256_file(PREREG_PATH)
    out_path = Path(args.out)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({
        "experiment_id": EXPERIMENT_ID,
        "records": out["records"],
        "all_predictions_passed": out["all_predictions_passed"],
        "elapsed_ms": out["counts"]["elapsed_ms"],
        "achievedClaim": False,
        "gpuUsed": False,
    }, ensure_ascii=False))
    return 0 if out["all_predictions_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

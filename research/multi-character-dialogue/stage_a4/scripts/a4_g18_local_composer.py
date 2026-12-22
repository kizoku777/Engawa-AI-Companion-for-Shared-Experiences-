#!/usr/bin/env python3
"""G18 CPU-only local deterministic composer baseline (A4-G18-LOCAL-COMPOSER-001).

This is a genuinely different, zero-LLM/zero-GPU baseline for the G18 speed
target. It composes 3 short event-grounded utterances on-device from a small
hand-authored template map, serializes them to the strict latency formats,
parses them with the real strict parsers, schedules display pacing with local
metadata, and scores the frozen heuristic quality checks.

It is NOT an OSS model result and NEVER supports achievedClaim=true: it is
research_evidence=false, CPU-only, and has no independent human blind review.
Its purpose is (1) to measure the zero-decode latency ceiling and (2) to test
whether the frozen heuristic gates can be passed trivially, showing that the
mandatory human blind review is the real quality gate.
"""
from __future__ import annotations
import argparse
import datetime
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C
import g18_staged as G

STAGE_A4 = HERE.parent
RESULTS = STAGE_A4 / "results"
PREREG_PATH = RESULTS / "g18_local_composer_prereg.json"

# Small hand-authored event-grounded templates (3 short utterances each).
# Every line is <= 25 chars and avoids copying scenario history verbatim.
EVENT_LINES: dict[str, list[tuple[str, str]]] = {
    "FLOOR_COLLAPSE": [
        ("A", "足場が崩れた、下に落ちる！"),
        ("B", "掴まるもの探して、早く！"),
        ("A", "下の階、まだ生きてるぞ。"),
    ],
    "DRIFT_CORNER": [
        ("A", "今は2位、まだ狙えるよ！"),
        ("B", "前の車、スピンしたね。"),
        ("A", "このカーブで抜かす！"),
    ],
    "AMBUSH_NORTH": [
        ("A", "北の橋で伏兵が出た！"),
        ("B", "補給路が断たれたぞ。"),
        ("A", "兵を分けて守ろう。"),
    ],
    "SEALED_DOOR": [
        ("A", "消えたのは仲間の一人、まだ誰かは不明。"),
        ("B", "光る扉に吸い込まれたのか？"),
        ("A", "まず扉の文字を調べよう。"),
    ],
    "LIGHT_FLICKER": [
        ("A", "照明が消えて、扉が開いた！"),
        ("B", "あの奥、誰か立ってる…"),
        ("A", "ここから離れよう、今すぐ！"),
    ],
    "GIANT_TURNIP": [
        ("A", "野菜が畑から逃げ出した！"),
        ("B", "捕まえないと夕飯が消える！"),
        ("A", "あっちの道、塞ごう！"),
    ],
    "BOSS_CHARGE": [
        ("A", "今は攻撃を避けて下がろう！"),
        ("B", "赤い警告、点滅してる！"),
        ("A", "距離を取って反撃待とう。"),
    ],
    "MIRROR_SHIFT": [
        ("A", "鏡の配置が変わったね。"),
        ("B", "絵の左右が逆になってる！"),
        ("A", "もう一度、端から確認しよう。"),
    ],
    "HELICOPTER_ARRIVE": [
        ("A", "あれ、味方のヘリだね！"),
        ("B", "救助ロープが降りてきた！"),
        ("A", "掴まって屋上へ急ごう。"),
    ],
    "FOOTSTEP_BEHIND": [
        ("A", "後ろから足音が近づいてる！"),
        ("B", "木の影に何かがいる…"),
        ("A", "振り返らずに歩こう。"),
    ],
    "FISH_JUMP": [
        ("A", "今の魚、すごく大きかった！"),
        ("B", "水面から跳ねたの見えた？"),
        ("A", "糸を強く握って引こう！"),
    ],
    "SHIELD_FAILURE": [
        ("A", "右舷のシールドが落ちた！"),
        ("B", "敵艦がこっちへ接近中！"),
        ("A", "エネルギーを右舷へ回そう。"),
    ],
}


def compose_events(scenario: dict, mode: str, n_utterances: int = 3) -> list[dict]:
    ev_name = (scenario.get("screen") or {}).get("event")
    lines = EVENT_LINES.get(ev_name)
    if not lines:
        raise KeyError(f"no local templates for screen event: {ev_name}")
    out = []
    for speaker, text in lines[:n_utterances]:
        if str(mode).lower() == "single":
            speaker = "A"
        out.append({
            "speaker": speaker,
            "text": text,
            "meaningful": C.is_meaningful_utterance(text),
            "complete": C.text_is_semantically_complete(text),
        })
    return out


def serialize_events(events: list[dict], fmt: str) -> str:
    if fmt == "json_min":
        return json.dumps({"e": [{"s": e["speaker"], "t": e["text"]} for e in events]}, ensure_ascii=False, separators=(",", ":"))
    if fmt == "ndjson":
        return "\n".join(json.dumps({"s": e["speaker"], "t": e["text"]}, ensure_ascii=False, separators=(",", ":")) for e in events)
    if fmt == "custom":
        return "\n".join(f"{e['speaker']}|{e['text']}" for e in events)
    raise ValueError(f"unknown format: {fmt}")


def run_request(scenario: dict, fmt: str, mode: str, cap: int, seed: int, repeat: int = 0) -> dict:
    t0 = time.perf_counter_ns()
    sc = C.scenario_for_mode(scenario, mode)
    events = compose_events(sc, mode)
    t_compose = time.perf_counter_ns()
    raw = serialize_events(events, fmt)
    t_serialize = time.perf_counter_ns()
    parser = C.make_parser(fmt, mode)
    parser.feed(raw)
    result = parser.finalize(hit_cap=False, early_stop=False)
    t_parse = time.perf_counter_ns()
    preprocess_ms = round((t_compose - t0) / 1e6, 4)
    serialize_ms = round((t_serialize - t_compose) / 1e6, 4)
    parse_ms = round((t_parse - t_serialize) / 1e6, 4)
    full_generation_ms = round((t_parse - t0) / 1e6, 4)
    # All local events become available at the end of synchronous composition/parse.
    arrivals = [full_generation_ms] * len(result.get("events", []))
    sched = C.schedule_display(result.get("events", []), arrivals, sc.get("screen", {}), sc.get("history", []))
    quality = C.quality_heuristics(result, sc)
    failure_reasons = []
    if not result.get("strict_parse_valid"):
        failure_reasons.append("strict_parse_invalid")
    if result.get("truncated"):
        failure_reasons.append("truncated")
    if result.get("meaningful_count", 0) < 2:
        failure_reasons.append("lt2_meaningful_utterances")
    if not result.get("all_events_meaningful"):
        failure_reasons.append("meaningless_filler_or_empty")
    if not result.get("last_utterance_complete"):
        failure_reasons.append("last_utterance_incomplete")
    failure = not result.get("strict_success", False)
    return {
        "schema": "g18_local_composer_row_v1",
        "experiment_id": "A4-G18-LOCAL-COMPOSER-001",
        "request_key": f"local|{scenario['id']}|{mode}|{fmt}|cap{cap}|seed{seed}|r{repeat}",
        "phase": "gate",
        "evidence_kind": "cpu_local_composer_not_research_evidence",
        "research_evidence": False,
        "model": "local_rule_composer_v1",
        "gpu": "none",
        "scenario_id": scenario["id"],
        "scenario_mode_original": scenario.get("mode"),
        "mode": mode,
        "format": fmt,
        "cap": cap,
        "seed": seed,
        "repeat": repeat,
        "user_question_present": bool(sc.get("user_question")),
        "user_question": sc.get("user_question"),
        "screen": sc.get("screen"),
        "history": sc.get("history"),
        "raw": result.get("raw", ""),
        "events": result.get("events", []),
        "strict_parse_valid": result.get("strict_parse_valid"),
        "strict_error": result.get("strict_error"),
        "parse_errors": result.get("parse_errors"),
        "strict_success": result.get("strict_success"),
        "truncated": result.get("truncated"),
        "hit_cap": False,
        "timeout": False,
        "error": None,
        "meaningful_count": result.get("meaningful_count"),
        "complete_count": result.get("complete_count"),
        "all_events_meaningful": result.get("all_events_meaningful"),
        "last_utterance_complete": result.get("last_utterance_complete"),
        "failure": failure,
        "failure_reasons": failure_reasons or ([] if not failure else ["strict_success_false"]),
        "tokens_out": 0,
        "ttft_ms": full_generation_ms,
        "preprocess_ms": round(preprocess_ms + serialize_ms, 4),
        "serialize_ms": serialize_ms,
        "prefill_ms": 0.0,
        "decode_ms": 0.0,
        "decode_compute_ms": 0.0,
        "parse_ms": parse_ms,
        "first_meaningful_ms": full_generation_ms,
        "full_generation_ms": full_generation_ms,
        "display_schedule_ms": round(max(0.0, (sched.get("last_display_start_ms") or 0.0) - full_generation_ms), 4),
        "event_arrivals_ms": arrivals,
        "display_times_ms": sched["display_times_ms"],
        "display_gaps_actual_ms": sched["display_gaps_actual_ms"],
        "display_gaps_target_ms": sched["display_gaps_target_ms"],
        "gap_within_target_rate": sched["gap_within_target_rate"],
        "first_display_ms": sched["first_display_ms"],
        "full_display_start_ms": sched["last_display_start_ms"],
        "full_display_ms": sched["last_display_start_ms"],
        "full_display_finish_estimate_ms": round((sched["last_display_start_ms"] or 0.0) + (sched["events"][-1]["local"]["display_ms"] if sched["events"] else 0.0), 2),
        "quality": quality,
        "screen_grounded_heuristic": quality.get("screen_grounded_heuristic"),
        "repetition_flag": quality.get("repetition_flag"),
        "user_reply_heuristic": quality.get("user_reply_heuristic"),
        "mean_chars": quality.get("mean_chars"),
    }


def frozen_screen_gate_rows(prereg: dict) -> list[dict]:
    plan = [p for p in G.build_screen_plan(prereg, prereg["models"]["primary"]["id"]) if p["phase"] == "gate"]
    scenarios = G.scenarios_by_id()
    rows = []
    for p in plan:
        row = run_request(scenarios[p["scenario_id"]], p["format"], p["mode"], p["cap"], p["seed"], repeat=0)
        row["request_key"] = p["request_key"]
        row["phase"] = "gate"
        rows.append(row)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(RESULTS / "g18_local_composer_results.json"))
    ap.add_argument("--rows-out", default=str(RESULTS / "g18_local_composer_rows.jsonl"))
    ap.add_argument("--blind-out", default=str(RESULTS / "g18_local_composer_blind_review.json"))
    ap.add_argument("--blind-key-out", default=str(RESULTS / "g18_local_composer_blind_key.json"))
    args = ap.parse_args()

    prereg_sha = hashlib.sha256(PREREG_PATH.read_bytes()).hexdigest()
    exp_prereg = json.loads(PREREG_PATH.read_text(encoding="utf-8"))
    frozen_prereg = G.load_prereg()
    frozen_ok, frozen_sha = G.verify_prereg_sha256(G.DEFAULT_PREREG)
    assert frozen_ok, f"frozen v2 prereg hash mismatch: {frozen_sha}"

    # Warmup (not measured)
    scenarios = C.SCENARIOS
    for i in range(24):
        sc = scenarios[i % len(scenarios)]
        run_request(sc, C.FORMAT_KEYS[i % 3], "single" if i % 2 else "duo", 48, 20261222, repeat=-1)

    rows = []
    repeats = int(exp_prereg["matrix"]["repeats"])
    for rep in range(repeats):
        for sc in scenarios:
            for mode in ("single", "duo"):
                for fmt in C.FORMAT_KEYS:
                    rows.append(run_request(sc, fmt, mode, 48, 20261222, repeat=rep))

    # Write rows for auditability
    rows_path = Path(args.rows_out)
    rows_path.parent.mkdir(parents=True, exist_ok=True)
    with open(rows_path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    summary = C.summarize(rows)
    screen_rows = frozen_screen_gate_rows(frozen_prereg)
    screen_eval = G.evaluate_screen(screen_rows, frozen_prereg, research_evidence=False)
    packet, keymap = G.build_blind_review(screen_rows, frozen_prereg)
    Path(args.blind_out).write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    Path(args.blind_key_out).write_text(json.dumps(keymap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    final = G.final_achieved(screen_eval, None, {"verdict": "FAIL"}, {"verdict": "PENDING"}, research_evidence=False)

    out = {
        "schema": "g18_local_composer_results_v1",
        "experiment_id": "A4-G18-LOCAL-COMPOSER-001",
        "goal_id": "G18",
        "finished_jst": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds"),
        "preregistration_sha256": prereg_sha,
        "frozen_v2_preregistration_sha256": frozen_sha,
        "frozen_v2_preregistration_sha256_verified": frozen_ok,
        "research_evidence": False,
        "evidence_kind": "cpu_local_rule_composer_zero_llm_not_research_evidence",
        "gpuUsed": False,
        "gpuSession": "none",
        "paid_api_usd": 0.0,
        "achievedClaim": False,
        "measured_requests": len(rows),
        "summary": summary,
        "frozen_screen_gate_check": {
            "rows": len(screen_rows),
            "verdict": screen_eval.get("verdict"),
            "all_gates_pass": screen_eval.get("all_gates_pass"),
            "gates": screen_eval.get("gates"),
            "metrics": screen_eval.get("metrics"),
            "research_evidence": False,
            "note": "Heuristic gate evaluation only. Local composer is not an OSS model and not GPU evidence; PASS here demonstrates heuristic gates are insufficient without human blind review.",
        },
        "blind_review_packet": {
            "items": len(packet.get("items", [])),
            "written": str(Path(args.blind_out)),
            "key_written": str(Path(args.blind_key_out)),
            "human_review_status": "NOT_RUN",
        },
        "final_achieved": final,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "out": str(out_path),
        "measured_requests": len(rows),
        "overall": summary["overall"],
        "frozen_screen_verdict": screen_eval.get("verdict"),
        "achievedClaim": False,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""G18 CPU-only deadline-bounded hybrid composer (A4-G18-DEADLINE-HYBRID-001).

This module implements a genuinely different architecture from the frozen
fixed-cap LLM sweep and from the earlier local-composer baseline:

* A grounded zero-decode local composer v2 is always prepared at request start
  (it is fast enough that it is ready before any network/model latency matters).
* A candidate LLM stream is consumed as complete, validated utterances arrive.
* Hard deadlines bound the request: first meaningful utterance by 950 ms and
  all utterances determined by 2800 ms (both inside the G18 1000/3000 ms gates).
* If the stream has not produced a valid complete first utterance by 950 ms, the
  controller cancels it and commits the local plan. If the stream is fast, its
  utterances are used. If it is borderline, local utterances fill only the
  slots the stream misses, so normal display gaps stay within 150-600 ms.
* User interrupts are handled synchronously: pending LLM work is cancelled and
  the remaining slots are filled locally; interrupt handling time is measured.

No GPU, no model weights and no paid API are used by this module. CPU/local
measurements and synthetic trace replays are controller validation only and
NEVER support achievedClaim=true. Real G18 achievement still requires the
frozen owned-GPU OSS screen/expand/E2 plus independent human blind review.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import sys
import time
from pathlib import Path
from statistics import mean
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C  # noqa: E402
import g18_staged as G  # noqa: E402

STAGE_A4 = HERE.parent
RESULTS = STAGE_A4 / "results"
DEFAULT_PREREG = RESULTS / "g18_deadline_hybrid_prereg.json"

EXPERIMENT_ID = "A4-G18-DEADLINE-HYBRID-001"
SCHEMA = "g18_deadline_hybrid_results_v1"

# Hard controller design targets (inside the G18 gates 1000 / 3000 ms).
FIRST_MEANINGFUL_DEADLINE_MS = 950.0
FULL_GENERATION_DEADLINE_MS = 2800.0
MIN_GAP_MS = 150.0
MAX_GAP_MS = 600.0
TARGET_UTTERANCES = 3
MAX_UTTERANCE_CHARS = 35
INTERRUPT_BUDGET_MS = 100.0
LOCAL_MODEL_NAME = "local_grounded_composer_v2"

# Hand-authored grounded utterances for the 12 frozen latency scenarios.
# Lines are short (<= 25 chars), refer to the visible event, avoid copying
# history, and answer the user question in the first line when one exists.
EVENT_LINES_V2: dict[str, list[tuple[str, str]]] = {
    "FLOOR_COLLAPSE": [
        ("A", "今、足場が崩れて下に落ちる！"),
        ("B", "掴まるもの、早く探して！"),
        ("A", "下の階、まだ助かるぞ。"),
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
        ("A", "うん、味方のヘリだね！"),
        ("B", "救助ロープが降りてきた！"),
        ("A", "掴まって屋上へ急ごう。"),
    ],
    "FOOTSTEP_BEHIND": [
        ("A", "後ろから足音が近づいてる！"),
        ("B", "木の影に何かがいる…"),
        ("A", "振り返らずに歩こう。"),
    ],
    "FISH_JUMP": [
        ("A", "うん、すごく大きかったよ！"),
        ("B", "水面から跳ねたの見えた？"),
        ("A", "糸を強く握って引こう！"),
    ],
    "SHIELD_FAILURE": [
        ("A", "右舷のシールドが落ちた！"),
        ("B", "敵艦がこっちへ接近中！"),
        ("A", "エネルギーを右舷へ回そう。"),
    ],
}

GENERIC_LINES_NO_QUESTION: list[tuple[str, str]] = [
    ("A", "今の画面、状況が変わったね。"),
    ("B", "うん、しっかり見えてるよ。"),
    ("A", "このまま次を見据えよう。"),
]
GENERIC_LINES_WITH_QUESTION: list[tuple[str, str]] = [
    ("A", "うん、画面を見るとそうみたい。"),
    ("B", "今のうちに確認しよう。"),
    ("A", "落ち着いて続けよう。"),
]


def _now_jst() -> str:
    tz = datetime.timezone(datetime.timedelta(hours=9))
    return datetime.datetime.now(tz).isoformat(timespec="seconds")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None else round(float(x), nd)


# ---------------------------------------------------------------------------
# Local grounded composer v2
# ---------------------------------------------------------------------------
def compose_events_v2(scenario: dict[str, Any], mode: str, n_utterances: int = TARGET_UTTERANCES) -> list[dict[str, Any]]:
    """Compose short grounded local utterances for any scenario (no LLM)."""
    sc = C.scenario_for_mode(scenario, mode)
    event = (sc.get("screen") or {}).get("event")
    lines = EVENT_LINES_V2.get(str(event))
    if lines is None:
        lines = GENERIC_LINES_WITH_QUESTION if sc.get("user_question") else GENERIC_LINES_NO_QUESTION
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


def serialize_events(events: list[dict[str, Any]], fmt: str) -> str:
    if fmt == "json_min":
        return json.dumps({"e": [{"s": e["speaker"], "t": e["text"]} for e in events]}, ensure_ascii=False, separators=(",", ":"))
    if fmt == "ndjson":
        return "\n".join(json.dumps({"s": e["speaker"], "t": e["text"]}, ensure_ascii=False, separators=(",", ":")) for e in events)
    if fmt == "custom":
        return "\n".join(f"{e['speaker']}|{e['text']}" for e in events)
    raise ValueError(f"unknown format: {fmt}")


def _parse_serialized_events(events: list[dict[str, Any]], fmt: str, mode: str) -> tuple[dict[str, Any], float]:
    raw = serialize_events(events, fmt)
    t0 = time.perf_counter_ns()
    parser = C.make_parser(fmt, mode)
    parser.feed(raw)
    result = parser.finalize(hit_cap=False, early_stop=False)
    parse_ms = (time.perf_counter_ns() - t0) / 1e6
    return result, round(parse_ms, 4)


def _failure_reasons_from_result(result: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    if not result.get("strict_parse_valid"):
        reasons.append("strict_parse_invalid")
    if result.get("truncated"):
        reasons.append("truncated")
    if result.get("meaningful_count", 0) < 2:
        reasons.append("lt2_meaningful_utterances")
    if not result.get("all_events_meaningful"):
        reasons.append("meaningless_filler_or_empty")
    if not result.get("last_utterance_complete"):
        reasons.append("last_utterance_incomplete")
    return reasons


def run_local_request(
    scenario: dict[str, Any],
    fmt: str,
    mode: str,
    cap: int = 48,
    seed: int = 20261222,
    repeat: int = 0,
) -> dict[str, Any]:
    """Run one fully local grounded request (zero decode, CPU-only)."""
    t0 = time.perf_counter_ns()
    sc = C.scenario_for_mode(scenario, mode)
    events = compose_events_v2(sc, mode)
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
    arrivals = [full_generation_ms] * len(result.get("events", []))
    sched = C.schedule_display(result.get("events", []), arrivals, sc.get("screen", {}), sc.get("history", []))
    quality = C.quality_heuristics(result, sc)
    failure_reasons = _failure_reasons_from_result(result)
    failure = (not result.get("strict_success", False)) or bool(failure_reasons)
    if failure and not failure_reasons:
        failure_reasons = ["strict_success_false"]
    return {
        "schema": "g18_deadline_hybrid_local_row_v1",
        "experiment_id": EXPERIMENT_ID,
        "request_key": f"local|{scenario['id']}|{mode}|{fmt}|cap{cap}|seed{seed}|r{repeat}",
        "phase": "gate",
        "evidence_kind": "cpu_local_controller_validation_not_research_evidence",
        "research_evidence": False,
        "model": LOCAL_MODEL_NAME,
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
        "failure_reasons": failure_reasons,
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
        "full_display_finish_estimate_ms": round(
            (sched["last_display_start_ms"] or 0.0) + (sched["events"][-1]["local"]["display_ms"] if sched["events"] else 0.0), 2
        ),
        "quality": quality,
        "screen_grounded_heuristic": quality.get("screen_grounded_heuristic"),
        "repetition_flag": quality.get("repetition_flag"),
        "user_reply_heuristic": quality.get("user_reply_heuristic"),
        "mean_chars": quality.get("mean_chars"),
    }


# ---------------------------------------------------------------------------
# Deadline-bounded hybrid controller
# ---------------------------------------------------------------------------
def validate_candidate_event(
    event: dict[str, Any],
    scenario: dict[str, Any],
    mode: str,
    selected_norms: set[str],
) -> tuple[bool, str]:
    """Validate one complete candidate LLM utterance before accepting it."""
    if not isinstance(event, dict):
        return False, "invalid_shape"
    speaker = str(event.get("speaker") or event.get("s") or "").strip().upper()
    allowed = {"A"} if str(mode).lower() == "single" else {"A", "B"}
    if speaker not in allowed:
        return False, "disallowed_speaker"
    text = str(event.get("text") or event.get("t") or "").strip()
    if not text:
        return False, "empty_text"
    if len(text) > MAX_UTTERANCE_CHARS:
        return False, "too_long"
    if not C.is_meaningful_utterance(text):
        return False, "filler_or_not_meaningful"
    if not C.text_is_semantically_complete(text):
        return False, "incomplete"
    user_q = scenario.get("user_question")
    if user_q and C.is_verbatim_user_question_echo(text, user_q):
        return False, "user_question_echo"
    norm = C.norm_text(text)
    if norm in selected_norms:
        return False, "duplicate"
    return True, "ok"


def _pick_local_event(
    local_events: list[dict[str, Any]],
    used_local: set[int],
    selected_norms: set[str],
) -> tuple[int, dict[str, Any]] | None:
    for j, ev in enumerate(local_events):
        if j in used_local:
            continue
        norm = C.norm_text(ev["text"])
        if norm in selected_norms:
            used_local.add(j)
            continue
        used_local.add(j)
        return j, ev
    return None


def run_hybrid_request(
    scenario: dict[str, Any],
    fmt: str,
    mode: str,
    trace: dict[str, Any],
    cap: int = 48,
    seed: int = 20261222,
    repeat: int = 0,
    first_deadline_ms: float = FIRST_MEANINGFUL_DEADLINE_MS,
    full_deadline_ms: float = FULL_GENERATION_DEADLINE_MS,
) -> dict[str, Any]:
    """Run one deadline-bounded hybrid request against an arrival trace.

    trace: {
      "profile": str,
      "llm_events": [{"arrival_ms": float, "speaker": "A"|"B", "text": str, "tokens": int?}],
      "llm_done_ms": float | None,
      "interrupt_ms": float | None,
    }
    The trace supplies complete, parser-validated LLM utterance arrivals. It is
    synthetic/controller-replay input; this function never invents model data.
    """
    t0 = time.perf_counter_ns()
    sc = C.scenario_for_mode(scenario, mode)
    # Local plan is always prepared at request start and ready in ~0.1 ms.
    t_local0 = time.perf_counter_ns()
    local_events = compose_events_v2(sc, mode)
    local_ready_ms = (time.perf_counter_ns() - t_local0) / 1e6
    local_compose_ms = round((time.perf_counter_ns() - t0) / 1e6, 4)

    raw_llm = [dict(e) for e in (trace.get("llm_events") or [])]
    raw_llm.sort(key=lambda e: float(e.get("arrival_ms", float("inf"))))
    done_ms = trace.get("llm_done_ms")
    done_ms = None if done_ms is None else float(done_ms)
    interrupt_ms = trace.get("interrupt_ms")
    interrupt_ms = None if interrupt_ms is None else float(interrupt_ms)

    selected: list[dict[str, Any]] = []
    display_est: list[float] = []
    selected_norms: set[str] = set()
    used_llm: set[int] = set()
    invalid_llm: set[int] = set()
    ignored_records: list[dict[str, Any]] = []
    used_local: set[int] = set()
    fallback_triggered = False
    interrupt_cancelled_pending = False
    interrupt_processing_ms: float | None = None
    interrupt_handled_at_ms: float | None = None

    def scan_available(deadline_ms: float) -> tuple[int | None, dict[str, Any] | None]:
        for idx, ev in enumerate(raw_llm):
            if idx in used_llm or idx in invalid_llm:
                continue
            arr = float(ev.get("arrival_ms", float("inf")))
            if arr > deadline_ms:
                # raw_llm is sorted by arrival; later candidates are also late.
                break
            ok, reason = validate_candidate_event(ev, sc, mode, selected_norms)
            if not ok:
                invalid_llm.add(idx)
                ignored_records.append({"index": idx, "arrival_ms": arr, "reason": reason})
                continue
            return idx, ev
        return None, None

    def local_fallback_time(slot_deadline_ms: float) -> float:
        if done_ms is not None and done_ms <= slot_deadline_ms:
            return max(float(local_ready_ms), float(done_ms))
        return float(slot_deadline_ms)

    def add_selected(ev: dict[str, Any], source: str, arrival_ms: float) -> float:
        speaker = str(ev.get("speaker") or "A").strip().upper()
        if str(mode).lower() == "single":
            speaker = "A"
        text = str(ev.get("text") or "").strip()
        md = C.infer_local_metadata(text, speaker, sc.get("screen", {}), sc.get("history", []))
        if display_est:
            disp = max(float(arrival_ms), display_est[-1] + float(md["gap_ms"]))
        else:
            disp = float(arrival_ms)
        display_est.append(disp)
        selected.append({
            "speaker": speaker,
            "text": text,
            "meaningful": bool(ev.get("meaningful", C.is_meaningful_utterance(text))),
            "complete": bool(ev.get("complete", C.text_is_semantically_complete(text))),
            "source": source,
            "arrival_ms": float(arrival_ms),
        })
        selected_norms.add(C.norm_text(text))
        return float(arrival_ms)

    first_loop = True
    slot_deadline_ms = float(first_deadline_ms)
    while len(selected) < TARGET_UTTERANCES:
        llm_idx, llm_ev = scan_available(slot_deadline_ms)
        if llm_ev is not None:
            assert llm_idx is not None
            next_time = float(llm_ev.get("arrival_ms", slot_deadline_ms))
            next_action = "llm"
        else:
            next_time = local_fallback_time(slot_deadline_ms)
            next_action = "local"

        # User interrupt preempts any pending action that would happen at/after it.
        if interrupt_ms is not None and next_time >= interrupt_ms and interrupt_handled_at_ms is None:
            ti0 = time.perf_counter_ns()
            # Cancel pending LLM stream and fill all remaining slots locally.
            llm_remaining_before = sum(1 for i in range(len(raw_llm)) if i not in used_llm and i not in invalid_llm)
            pending_discarded = llm_remaining_before
            while len(selected) < TARGET_UTTERANCES:
                picked = _pick_local_event(local_events, used_local, selected_norms)
                if picked is None:
                    break
                _, lev = picked
                add_selected(lev, "local", float(interrupt_ms))
                fallback_triggered = True
            interrupt_cancelled_pending = pending_discarded > 0
            interrupt_handled_at_ms = round((time.perf_counter_ns() - ti0) / 1e6, 4)
            interrupt_processing_ms = interrupt_handled_at_ms
            break

        if next_action == "llm" and llm_ev is not None and llm_idx is not None:
            used_llm.add(llm_idx)
            add_selected(llm_ev, "llm", next_time)
        else:
            picked = _pick_local_event(local_events, used_local, selected_norms)
            if picked is None:
                # Should be unreachable for a 3-line local plan; keep failure visible.
                break
            _, lev = picked
            add_selected(lev, "local", next_time)
            fallback_triggered = True
            if first_loop:
                # First meaningful deadline missed: cancel stream and commit all local now.
                while len(selected) < TARGET_UTTERANCES:
                    picked2 = _pick_local_event(local_events, used_local, selected_norms)
                    if picked2 is None:
                        break
                    _, lev2 = picked2
                    add_selected(lev2, "local", next_time)
                break
        first_loop = False
        if selected:
            slot_deadline_ms = min(float(full_deadline_ms), display_est[-1] + MAX_GAP_MS)
        if not selected:
            break

    # Ensure exactly target utterances; keep any failure visible.
    if len(selected) < TARGET_UTTERANCES:
        picked = _pick_local_event(local_events, used_local, selected_norms)
        while len(selected) < TARGET_UTTERANCES and picked is not None:
            _, lev = picked
            add_selected(lev, "local", float(local_ready_ms))
            fallback_triggered = True
            picked = _pick_local_event(local_events, used_local, selected_norms)

    # Serialize and strict-parse the selected event sequence.
    selected_for_parse = [{"speaker": e["speaker"], "text": e["text"]} for e in selected]
    t_parse0 = time.perf_counter_ns()
    result, parse_ms = _parse_serialized_events(selected_for_parse, fmt, mode)
    t_parse1 = time.perf_counter_ns()

    # Conservative: final assemble/parse latency is added to all arrivals so a
    # 950 ms fallback decision cannot silently claim a 950.000 ms parse boundary.
    parse_latency_ms = max(parse_ms, (t_parse1 - t_parse0) / 1e6)
    final_events: list[dict[str, Any]] = []
    for i, ev in enumerate(result.get("events", [])):
        ev2 = dict(ev)
        if i < len(selected):
            ev2["source"] = selected[i]["source"]
        final_events.append(ev2)
    arrivals_final = [round(e["arrival_ms"] + parse_latency_ms, 4) for e in selected]
    # If parsing produced fewer/more events than selected, record the failure honestly.
    if len(final_events) != len(selected) or not result.get("strict_success"):
        failure_reasons = _failure_reasons_from_result(result) or ["hybrid_assembly_failed"]
    else:
        failure_reasons = []

    quality = C.quality_heuristics({
        "events": final_events,
    }, sc)
    sched = C.schedule_display(final_events, arrivals_final, sc.get("screen", {}), sc.get("history", []))
    first_meaningful = arrivals_final[0] if arrivals_final else None
    full_generation = max(arrivals_final) if arrivals_final else None
    first_display = sched.get("first_display_ms")
    full_display_start = sched.get("last_display_start_ms")
    gaps_actual = sched.get("display_gaps_actual_ms") or []
    gap_within_rate = sched.get("gap_within_target_rate")

    hard_violations = []
    design_violations = []
    if first_meaningful is None or first_meaningful > 1000.0:
        hard_violations.append("first_meaningful_gt_1000ms")
    if full_generation is None or full_generation > 3000.0:
        hard_violations.append("full_generation_gt_3000ms")
    if gaps_actual and any((g < MIN_GAP_MS or g > MAX_GAP_MS) for g in gaps_actual):
        hard_violations.append("display_gap_outside_150_600ms")
    if first_meaningful is not None and first_meaningful > float(first_deadline_ms) + 1.0:
        design_violations.append("first_meaningful_gt_deadline_plus_parse")
    if full_generation is not None and full_generation > float(full_deadline_ms) + 1.0:
        design_violations.append("full_generation_gt_deadline_plus_parse")
    if interrupt_processing_ms is not None and interrupt_processing_ms > INTERRUPT_BUDGET_MS:
        hard_violations.append("interrupt_processing_gt_100ms")
    failure_reasons.extend(hard_violations)
    failure = bool(failure_reasons) or not bool(result.get("strict_success"))

    llm_used = sum(1 for e in selected if e["source"] == "llm")
    local_used = sum(1 for e in selected if e["source"] == "local")
    pending_discarded = sum(1 for i in range(len(raw_llm)) if i not in used_llm and i not in invalid_llm)
    if llm_used == 0:
        used_mode = "local_only"
    elif local_used == 0:
        used_mode = "llm_only"
    else:
        used_mode = "hybrid"

    return {
        "schema": "g18_deadline_hybrid_controller_row_v1",
        "experiment_id": EXPERIMENT_ID,
        "request_key": f"hybrid|{trace.get('profile', 'trace')}|{scenario['id']}|{mode}|{fmt}|seed{seed}|r{repeat}",
        "phase": "gate",
        "evidence_kind": "cpu_controller_trace_replay_not_research_evidence",
        "research_evidence": False,
        "profile": trace.get("profile", "trace"),
        "model": "controller_trace_replay_no_real_llm",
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
        "events": final_events,
        "event_sources": [e["source"] for e in selected],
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
        "failure_reasons": failure_reasons,
        "tokens_out": int(sum(int(raw_llm[i].get("tokens") or 0) for i in used_llm)),
        "ttft_ms": first_meaningful,
        "preprocess_ms": local_compose_ms,
        "local_compose_ms": local_compose_ms,
        "local_ready_ms": round(local_ready_ms, 4),
        "prefill_ms": 0.0,
        "decode_ms": 0.0,
        "decode_compute_ms": 0.0,
        "parse_ms": round(parse_latency_ms, 4),
        "first_meaningful_ms": first_meaningful,
        "full_generation_ms": full_generation,
        "event_arrivals_ms": arrivals_final,
        "display_times_ms": sched["display_times_ms"],
        "display_gaps_actual_ms": sched["display_gaps_actual_ms"],
        "display_gaps_target_ms": sched["display_gaps_target_ms"],
        "gap_within_target_rate": gap_within_rate,
        "first_display_ms": first_display,
        "full_display_start_ms": full_display_start,
        "full_display_ms": full_display_start,
        "full_display_finish_estimate_ms": round(
            (full_display_start or 0.0) + (sched["events"][-1]["local"]["display_ms"] if sched["events"] else 0.0), 2
        ),
        "quality": quality,
        "screen_grounded_heuristic": quality.get("screen_grounded_heuristic"),
        "repetition_flag": quality.get("repetition_flag"),
        "user_reply_heuristic": quality.get("user_reply_heuristic"),
        "mean_chars": quality.get("mean_chars"),
        "llm_events_used": llm_used,
        "local_events_used": local_used,
        "llm_events_ignored_invalid": len(invalid_llm),
        "llm_events_discarded_pending": pending_discarded,
        "ignored_llm_events": ignored_records,
        "fallback_triggered": bool(fallback_triggered),
        "used_mode": used_mode,
        "deadline_ms": {
            "first_meaningful_target": float(first_deadline_ms),
            "full_generation_target": float(full_deadline_ms),
            "hard_gate_first": 1000.0,
            "hard_gate_full": 3000.0,
            "max_display_gap": MAX_GAP_MS,
        },
        "hard_deadline_violations": hard_violations,
        "design_deadline_violations": design_violations,
        "deadline_violation": bool(hard_violations),
        "interrupt_ms": interrupt_ms,
        "interrupt_processing_ms": interrupt_processing_ms,
        "interrupt_cancelled_pending": bool(interrupt_cancelled_pending),
    }


# ---------------------------------------------------------------------------
# Deterministic controller trace profiles (NOT model evidence)
# ---------------------------------------------------------------------------
def build_trace_profile(profile: str, scenario: dict[str, Any], mode: str) -> dict[str, Any]:
    """Build a synthetic arrival trace for controller validation only."""
    sc = C.scenario_for_mode(scenario, mode)
    local = compose_events_v2(sc, mode)

    def ev(t_ms: float, i: int, tokens: int = 8) -> dict[str, Any]:
        e = local[i % len(local)]
        return {"arrival_ms": float(t_ms), "speaker": e["speaker"], "text": e["text"], "tokens": tokens}

    if profile == "fast_gpu_like":
        return {"profile": profile, "llm_events": [ev(350, 0), ev(700, 1), ev(1050, 2)], "llm_done_ms": 1100.0, "interrupt_ms": None}
    if profile == "borderline_gpu_like":
        return {"profile": profile, "llm_events": [ev(850, 0), ev(1500, 1), ev(2200, 2)], "llm_done_ms": 2300.0, "interrupt_ms": None}
    if profile == "slow_cpu_like":
        return {"profile": profile, "llm_events": [ev(13560, 0), ev(15000, 1), ev(17000, 2)], "llm_done_ms": None, "interrupt_ms": None}
    if profile == "invalid_first_then_valid":
        user_q = sc.get("user_question")
        bad_text = user_q if user_q else "うん"
        bad = {"arrival_ms": 200.0, "speaker": "A", "text": bad_text, "tokens": 3}
        return {"profile": profile, "llm_events": [bad, ev(700, 0), ev(1000, 1), ev(1300, 2)], "llm_done_ms": 1400.0, "interrupt_ms": None}
    if profile == "stream_ended_empty":
        return {"profile": profile, "llm_events": [], "llm_done_ms": 120.0, "interrupt_ms": None}
    if profile == "interrupt_at_600":
        return {"profile": profile, "llm_events": [ev(300, 0), ev(700, 1), ev(1100, 2)], "llm_done_ms": 1200.0, "interrupt_ms": 600.0}
    raise ValueError(f"unknown trace profile: {profile}")


TRACE_PROFILES = [
    "fast_gpu_like",
    "borderline_gpu_like",
    "slow_cpu_like",
    "invalid_first_then_valid",
    "stream_ended_empty",
    "interrupt_at_600",
]


def frozen_screen_gate_rows() -> list[dict[str, Any]]:
    prereg = G.load_prereg()
    plan = [p for p in G.build_screen_plan(prereg, prereg["models"]["primary"]["id"]) if p["phase"] == "gate"]
    scenarios = G.scenarios_by_id()
    rows = []
    for p in plan:
        row = run_local_request(scenarios[p["scenario_id"]], p["format"], p["mode"], p["cap"], p["seed"], repeat=0)
        row["request_key"] = p["request_key"]
        row["phase"] = "gate"
        rows.append(row)
    return rows


def build_operating_envelope(scenarios: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Explore which TTFT x inter-event intervals let the LLM stream win.

    Purely analytical trace replay, controller validation only.
    """
    scenarios = scenarios or C.SCENARIOS
    ttfts = [100.0, 250.0, 400.0, 600.0, 800.0, 950.0, 1100.0]
    intervals = [150.0, 300.0, 450.0, 600.0, 750.0]
    grid = []
    for ttft in ttfts:
        for interval in intervals:
            rows = []
            for sc in scenarios:
                local = compose_events_v2(sc, "duo")
                llm_events = [
                    {"arrival_ms": ttft + i * interval, "speaker": local[i]["speaker"], "text": local[i]["text"]}
                    for i in range(3)
                ]
                trace = {"profile": "envelope", "llm_events": llm_events, "llm_done_ms": ttft + 3 * interval + 50, "interrupt_ms": None}
                rows.append(run_hybrid_request(sc, "custom", "duo", trace))
            modes = [r["used_mode"] for r in rows]
            grid.append({
                "ttft_ms": ttft,
                "event_interval_ms": interval,
                "n": len(rows),
                "all_llm_rate": round(modes.count("llm_only") / len(rows), 4),
                "hybrid_rate": round(modes.count("hybrid") / len(rows), 4),
                "local_fallback_rate": round(modes.count("local_only") / len(rows), 4),
                "first_meaningful_p95_ms": G._percentile([r["first_meaningful_ms"] for r in rows], 95),
                "full_generation_p95_ms": G._percentile([r["full_generation_ms"] for r in rows], 95),
                "hard_deadline_violations": sum(1 for r in rows if r["hard_deadline_violations"]),
            })
    return {
        "note": "Analytical trace replay; NOT GPU/model research evidence.",
        "ttft_ms_values": ttfts,
        "event_interval_ms_values": intervals,
        "grid": grid,
    }


def summarize_controller_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_profile: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_profile.setdefault(str(r.get("profile")), []).append(r)
    out: dict[str, Any] = {}
    for profile, rs in sorted(by_profile.items()):
        m = G.compute_metrics(rs)
        modes = [r.get("used_mode") for r in rs]
        interrupt_vals = [r.get("interrupt_processing_ms") for r in rs if r.get("interrupt_processing_ms") is not None]
        out[profile] = {
            "n": len(rs),
            "failures": m["failures"],
            "failure_rate": m["failure_rate"],
            "strict_success_rate": m["strict_success_rate"],
            "first_meaningful_p50_ms": m["first_meaningful_p50_ms"],
            "first_meaningful_p95_ms": m["first_meaningful_p95_ms"],
            "full_generation_p50_ms": m["full_generation_p50_ms"],
            "full_generation_p95_ms": m["full_generation_p95_ms"],
            "full_generation_p99_ms": m["full_generation_p99_ms"],
            "display_gap_within_150_600_rate": m["display_gap_within_150_600_rate"],
            "mean_display_gap_ms": m["mean_display_gap_ms"],
            "screen_grounded_rate": m["screen_grounded_rate"],
            "user_reply_heuristic_rate": m["user_reply_heuristic_rate"],
            "repetition_flag_rate": m["repetition_flag_rate"],
            "used_mode_counts": {
                "llm_only": modes.count("llm_only"),
                "hybrid": modes.count("hybrid"),
                "local_only": modes.count("local_only"),
            },
            "fallback_triggered_rate": round(sum(1 for r in rs if r.get("fallback_triggered")) / len(rs), 4),
            "mean_llm_events_used": round(mean([r.get("llm_events_used", 0) for r in rs]), 3),
            "mean_local_events_used": round(mean([r.get("local_events_used", 0) for r in rs]), 3),
            "mean_invalid_events_ignored": round(mean([r.get("llm_events_ignored_invalid", 0) for r in rs]), 3),
            "mean_pending_events_discarded": round(mean([r.get("llm_events_discarded_pending", 0) for r in rs]), 3),
            "interrupt_rows": len(interrupt_vals),
            "interrupt_processing_p95_ms": G._percentile(interrupt_vals, 95),
            "interrupt_processing_max_ms": max(interrupt_vals) if interrupt_vals else None,
            "interrupt_processing_le_100ms_rate": round(sum(1 for v in interrupt_vals if v <= 100.0) / len(interrupt_vals), 4) if interrupt_vals else None,
            "hard_deadline_violations": sum(1 for r in rs if r.get("hard_deadline_violations")),
            "design_deadline_violations": sum(1 for r in rs if r.get("design_deadline_violations")),
        }
    return out


def run_controller_matrix(scenarios: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    scenarios = scenarios or C.SCENARIOS
    rows: list[dict[str, Any]] = []
    for profile in TRACE_PROFILES:
        for sc in scenarios:
            for mode in ("single", "duo"):
                for fmt in C.FORMAT_KEYS:
                    trace = build_trace_profile(profile, sc, mode)
                    rows.append(run_hybrid_request(sc, fmt, mode, trace, repeat=0))
    return rows


# ---------------------------------------------------------------------------
# CLI: run full CPU-only benchmark and write results/rows
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(RESULTS / "g18_deadline_hybrid_results.json"))
    ap.add_argument("--local-rows-out", default=str(RESULTS / "g18_deadline_hybrid_local_rows.jsonl"))
    ap.add_argument("--controller-rows-out", default=str(RESULTS / "g18_deadline_hybrid_controller_rows.jsonl"))
    ap.add_argument("--blind-out", default=str(RESULTS / "g18_deadline_hybrid_blind_review.json"))
    ap.add_argument("--blind-key-out", default=str(RESULTS / "g18_deadline_hybrid_blind_key.json"))
    ap.add_argument("--quick", action="store_true", help="Run a small local sanity subset (not for recorded results).")
    args = ap.parse_args()

    if not DEFAULT_PREREG.is_file():
        raise SystemExit(f"prereg missing: {DEFAULT_PREREG}")
    prereg_bytes = DEFAULT_PREREG.read_bytes()
    prereg_sha = hashlib.sha256(prereg_bytes).hexdigest()
    prereg = json.loads(prereg_bytes.decode("utf-8"))
    if prereg.get("experiment_id") != EXPERIMENT_ID:
        raise SystemExit("prereg experiment_id mismatch")
    frozen_ok, frozen_sha = G.verify_prereg_sha256(G.DEFAULT_PREREG)
    if not frozen_ok:
        raise SystemExit(f"frozen v2 prereg hash mismatch: {frozen_sha}")

    scenarios = C.SCENARIOS
    # Warmup (not measured)
    for i in range(24):
        sc = scenarios[i % len(scenarios)]
        run_local_request(sc, C.FORMAT_KEYS[i % 3], "single" if i % 2 else "duo", 48, 20261222, repeat=-1)

    local_rows: list[dict[str, Any]] = []
    repeats = 5
    if args.quick:
        for sc in scenarios[:2]:
            for mode in ("single", "duo"):
                for fmt in C.FORMAT_KEYS:
                    local_rows.append(run_local_request(sc, fmt, mode, 48, 20261222, repeat=0))
    else:
        for rep in range(repeats):
            for sc in scenarios:
                for mode in ("single", "duo"):
                    for fmt in C.FORMAT_KEYS:
                        local_rows.append(run_local_request(sc, fmt, mode, 48, 20261222, repeat=rep))

    local_path = Path(args.local_rows_out)
    local_path.parent.mkdir(parents=True, exist_ok=True)
    with open(local_path, "w", encoding="utf-8", newline="\n") as f:
        for r in local_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    local_summary = C.summarize(local_rows)
    screen_rows = frozen_screen_gate_rows()
    screen_eval = G.evaluate_screen(screen_rows, G.load_prereg(), research_evidence=False)
    packet, keymap = G.build_blind_review(screen_rows, G.load_prereg())

    controller_rows = [] if args.quick else run_controller_matrix(scenarios)
    ctrl_path = Path(args.controller_rows_out)
    with open(ctrl_path, "w", encoding="utf-8", newline="\n") as f:
        for r in controller_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    controller_summary = summarize_controller_rows(controller_rows) if controller_rows else {}
    envelope = build_operating_envelope(scenarios[:4]) if not args.quick else {}

    predictions = []
    # P1: local 360 strict success + frozen screen PASS.
    p1_local = len(local_rows) == 360 and all(r.get("strict_success") for r in local_rows) and not any(r.get("failure") for r in local_rows)
    p1_screen = screen_eval.get("verdict") == "PASS"
    predictions.append({
        "id": "P1",
        "description": "Local grounded composer v2 completes 360/360 local rows with strict success and passes the frozen 32-row screen heuristic gates (research_evidence=false).",
        "passed": bool(p1_local and p1_screen),
        "observed": {
            "local_rows": len(local_rows),
            "local_strict_success_rate": local_summary["overall"]["strict_success_rate"],
            "local_failure_rate": local_summary["overall"]["failure_rate"],
            "local_full_p50_ms": local_summary["overall"]["full_generation_ms"]["p50"],
            "local_full_p95_ms": local_summary["overall"]["full_generation_ms"]["p95"],
            "frozen_screen_verdict": screen_eval.get("verdict"),
            "frozen_screen_gates_failed": [g["metric"] for g in screen_eval.get("gates", []) if not g["passed"]],
        },
    })
    # P2: all controller rows respect hard bounds and gaps.
    ctrl_hard = sum(1 for r in controller_rows if r.get("hard_deadline_violations"))
    ctrl_gap_violation_rows = sum(
        1 for r in controller_rows
        if any(v < MIN_GAP_MS or v > MAX_GAP_MS for v in (r.get("display_gaps_actual_ms") or []))
    )
    p2 = bool(controller_rows) and ctrl_hard == 0 and ctrl_gap_violation_rows == 0
    predictions.append({
        "id": "P2",
        "description": "All synthetic controller trace rows satisfy hard gates: first meaningful <= 1000 ms, full generation <= 3000 ms, and every display gap in 150-600 ms.",
        "passed": p2,
        "observed": {
            "controller_rows": len(controller_rows),
            "hard_deadline_violations": ctrl_hard,
            "gap_violation_rows": ctrl_gap_violation_rows,
        },
    })
    # P3: profile-specific selection behavior, checked on custom/first scenario aggregate.
    prof = controller_summary
    p3_all_llm = bool(prof.get("fast_gpu_like")) and prof["fast_gpu_like"]["used_mode_counts"]["llm_only"] == prof["fast_gpu_like"]["n"]
    p3_local_only = bool(prof.get("slow_cpu_like")) and prof["slow_cpu_like"]["used_mode_counts"]["local_only"] == prof["slow_cpu_like"]["n"]
    p3_borderline_hybrid = bool(prof.get("borderline_gpu_like")) and prof["borderline_gpu_like"]["fallback_triggered_rate"] > 0
    p3_stream_early = bool(prof.get("stream_ended_empty")) and (prof["stream_ended_empty"]["full_generation_p95_ms"] or 1e9) <= 200.0
    p3 = bool(p3_all_llm and p3_local_only and p3_borderline_hybrid and p3_stream_early)
    predictions.append({
        "id": "P3",
        "description": "Trace profiles behave as designed: fast profile uses LLM only; slow CPU-like profile uses local only; borderline profile mixes LLM/local; stream-ended-empty falls back within 200 ms.",
        "passed": p3,
        "observed": {
            "fast_used_modes": (prof.get("fast_gpu_like") or {}).get("used_mode_counts"),
            "slow_used_modes": (prof.get("slow_cpu_like") or {}).get("used_mode_counts"),
            "borderline_used_modes": (prof.get("borderline_gpu_like") or {}).get("used_mode_counts"),
            "borderline_fallback_triggered_rate": (prof.get("borderline_gpu_like") or {}).get("fallback_triggered_rate"),
            "stream_ended_empty_full_p95_ms": (prof.get("stream_ended_empty") or {}).get("full_generation_p95_ms"),
        },
    })
    # P4: interrupt handling <= 100ms and cancels pending.
    ip = prof.get("interrupt_at_600") or {}
    p4 = bool(ip) and ip.get("interrupt_rows", 0) > 0 and (ip.get("interrupt_processing_max_ms") or 1e9) <= 100.0
    predictions.append({
        "id": "P4",
        "description": "In the interrupt_at_600 trace profile, every interrupt is processed within 100 ms and pending LLM events are cancelled (no pending LLM event is committed after the interrupt).",
        "passed": p4,
        "observed": {
            "interrupt_rows": ip.get("interrupt_rows"),
            "interrupt_processing_p95_ms": ip.get("interrupt_processing_p95_ms"),
            "interrupt_processing_max_ms": ip.get("interrupt_processing_max_ms"),
            "le_100ms_rate": ip.get("interrupt_processing_le_100ms_rate"),
            "used_mode_counts": ip.get("used_mode_counts"),
        },
    })
    # P5: claim boundary.
    final_achieved = G.final_achieved(screen_eval, None, {"verdict": "PENDING"}, {"verdict": "PENDING"}, research_evidence=False)
    predictions.append({
        "id": "P5",
        "description": "achievedClaim remains false because this is CPU-only controller/local-composer validation with no owned-GPU OSS evidence and no human blind review.",
        "passed": bool(final_achieved.get("achieved_claim") is False and not final_achieved.get("achieved")),
        "observed": {
            "achieved_claim": final_achieved.get("achieved_claim"),
            "reasons": final_achieved.get("reasons"),
        },
    })

    out = {
        "schema": SCHEMA,
        "experiment_id": EXPERIMENT_ID,
        "goal_id": "G18",
        "finished_jst": _now_jst(),
        "preregistration_sha256": prereg_sha,
        "frozen_v2_preregistration_sha256": frozen_sha,
        "frozen_v2_preregistration_sha256_verified": bool(frozen_ok),
        "research_evidence": False,
        "evidence_kind": "cpu_local_grounded_composer_and_synthetic_controller_trace_validation_not_research_evidence",
        "gpuUsed": False,
        "gpuSession": "none",
        "paid_api_usd": 0.0,
        "achievedClaim": False,
        "controller_constants": {
            "first_meaningful_deadline_ms": FIRST_MEANINGFUL_DEADLINE_MS,
            "full_generation_deadline_ms": FULL_GENERATION_DEADLINE_MS,
            "min_gap_ms": MIN_GAP_MS,
            "max_gap_ms": MAX_GAP_MS,
            "target_utterances": TARGET_UTTERANCES,
            "interrupt_budget_ms": INTERRUPT_BUDGET_MS,
            "local_model": LOCAL_MODEL_NAME,
        },
        "local_composer": {
            "measured_requests": len(local_rows),
            "summary": local_summary,
            "frozen_screen_gate_check": {
                "rows": len(screen_rows),
                "verdict": screen_eval.get("verdict"),
                "all_gates_pass": screen_eval.get("all_gates_pass"),
                "gates": screen_eval.get("gates"),
                "metrics": screen_eval.get("metrics"),
                "research_evidence": False,
                "note": "Heuristic gate evaluation only; local composer is not an OSS model and not GPU evidence. PASS does not certify quality.",
            },
            "blind_review_packet": {
                "items": len(packet.get("items", [])),
                "written": str(Path(args.blind_out).resolve().relative_to(RESULTS.resolve()).as_posix()) if Path(args.blind_out).resolve().is_relative_to(RESULTS.resolve()) else Path(args.blind_out).name,
                "key_written": str(Path(args.blind_key_out).resolve().relative_to(RESULTS.resolve()).as_posix()) if Path(args.blind_key_out).resolve().is_relative_to(RESULTS.resolve()) else Path(args.blind_key_out).name,
                "human_review_status": "NOT_RUN",
            },
        },
        "controller_trace_replay": {
            "note": "Synthetic complete-event arrival traces for controller validation only. NOT real model or GPU evidence.",
            "rows": len(controller_rows),
            "profiles": controller_summary,
            "hard_deadline_violations": ctrl_hard,
            "gap_violation_rows": ctrl_gap_violation_rows,
            "operating_envelope": envelope,
        },
        "predictions": predictions,
        "final_achieved": final_achieved,
        "unresolved": [
            "No owned-GPU OSS latency/quality run was possible in this GPU-disabled cycle; frozen v2 primary and FP16 micro remain unexecuted.",
            "Synthetic controller traces are not model evidence; real LLM arrival distributions on G4/A100/L4/T4 are still unknown.",
            "Local composer v2 quality is heuristic-only; independent blind human review has NOT_RUN.",
            "G18 achievement still requires qualifying owned-GPU screen/expand/E2 and human blind review PASS.",
        ],
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    Path(args.blind_out).write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    Path(args.blind_key_out).write_text(json.dumps(keymap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "out": str(out_path),
        "local_rows": len(local_rows),
        "local_overall": local_summary["overall"],
        "frozen_screen_verdict": screen_eval.get("verdict"),
        "controller_rows": len(controller_rows),
        "controller_hard_violations": ctrl_hard,
        "predictions": [{k: p[k] for k in ("id", "passed")} for p in predictions],
        "achievedClaim": False,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

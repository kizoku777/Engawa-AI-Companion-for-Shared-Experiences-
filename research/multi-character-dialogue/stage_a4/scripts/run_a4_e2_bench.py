#!/usr/bin/env python3
"""Stage A4-E2 real-model comparison: methods A-G under a dynamic game trace.

Uses the same real OSS model engine as run_a4_latency_bench.py (GPU, manual
token streaming). Synthetic trace timing is explicit and recorded; model calls
are real. Metrics: first meaningful utterance, user interrupt processing,
event reaction, display gaps, stale discard rate, quality heuristics, missing
responses, call equivalents, wasted tokens on cancel.

Methods:
  A_serial            two sequential single-utterance calls
  B_batch             one batch multi-utterance call, displayed after completion
  C_prefetch          batch call then async prefetch of the next turn during display
  D_stream            single-call streaming display
  E_stream_cancel     streaming + immediate cancel on screen change/user interrupt
  F_stream_selective  streaming + selective cancel (keep committed, drop lookahead)
  G_variable_prefetch streaming + variable length selected by local rule controller
  H_parallel_latest parallel candidate buffering + Latest selection (arXiv:2606.13322 style)
  I_parallel_oldest parallel candidate buffering + Oldest selection
  J_parallel_random parallel candidate buffering + Random reference selection
"""
from __future__ import annotations
import argparse
import copy
import datetime
import json
import os
import platform
import sys
import threading
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C
from run_a4_latency_bench import HFStreamEngine, append_jsonl, now_iso, parse_int_list, parse_str_list


def make_event(scenario: dict, idx: int, event_ms: int, cancel_mode: str) -> dict:
    if idx % 2 == 0:
        return {"type": "user_interrupt", "text": "今の大丈夫？", "time_ms": float(event_ms), "cancel_mode": cancel_mode}
    return {"type": "screen_change", "description": "画面が大きく変化した", "time_ms": float(event_ms), "cancel_mode": cancel_mode}


def followup_scenario(scenario: dict, events: list[dict], predicted: bool = True) -> dict:
    sc = copy.deepcopy(scenario)
    extra = []
    for ev in events or []:
        if ev.get("text"):
            extra.append(f"{ev.get('speaker', 'A')}: {ev['text']}")
    sc["history"] = list(sc.get("history", []))[-4:] + extra[-4:]
    sc["user_question"] = None
    if not predicted:
        sc["screen"] = dict(sc.get("screen", {}))
        sc["screen"]["event"] = str(sc["screen"].get("event", "EVENT")) + "_CHANGED"
        sc["screen"]["description"] = "画面が大きく変化した: " + str(sc["screen"].get("description", ""))
    return sc


def priority_scenario(scenario: dict, committed_events: list[dict], user_text: str) -> dict:
    sc = copy.deepcopy(scenario)
    extra = []
    for ev in committed_events or []:
        if ev.get("text"):
            extra.append(f"{ev.get('speaker', 'A')}: {ev['text']}")
    sc["history"] = list(sc.get("history", []))[-4:] + extra[-3:]
    sc["user_question"] = user_text
    return sc


def has_one_good_utterance(rec: dict) -> bool:
    if rec.get("timeout") or rec.get("error") or rec.get("thinking_leak"):
        return False
    evs = rec.get("events") or []
    meaningful = [e for e in evs if e.get("meaningful")]
    return bool(meaningful) and bool(meaningful[0].get("complete")) and bool(rec.get("strict_parse_valid")) and not rec.get("truncated")


def run_serial(engine, scenario, mode, args, seed, idx):
    rec1 = engine.generate_request(
        scenario, getattr(args, "format", "custom"), 40, mode, seed, timeout_s=args.timeout_s,
        temperature=args.temperature, top_p=args.top_p, stop_after_utterances=1,
        request_key=f"A1|{scenario['id']}|{mode}|{seed}", n_utterances=1,
    )
    sc2 = followup_scenario(scenario, rec1.get("events", []), predicted=True)
    rec2 = engine.generate_request(
        sc2, getattr(args, "format", "custom"), 40, mode, seed + 1, timeout_s=args.timeout_s,
        temperature=args.temperature, top_p=args.top_p, stop_after_utterances=1,
        request_key=f"A2|{scenario['id']}|{mode}|{seed}", n_utterances=1,
    )
    events = (rec1.get("events") or []) + (rec2.get("events") or [])
    arrivals = list(rec1.get("event_arrivals_ms") or [])
    offset = rec1.get("full_generation_ms") or 0.0
    arrivals += [offset + float(a) for a in (rec2.get("event_arrivals_ms") or [])]
    sc_mod = C.scenario_for_mode(scenario, mode)
    sched = C.schedule_display(events, arrivals, sc_mod.get("screen", {}), sc_mod.get("history", []))
    quality = C.quality_heuristics({"events": events}, sc_mod)
    full_ms = round((rec1.get("full_generation_ms") or 0.0) + (rec2.get("full_generation_ms") or 0.0), 2)
    first_ms = rec1.get("first_meaningful_ms")
    method_success = has_one_good_utterance(rec1) and has_one_good_utterance(rec2) and len([e for e in events if e.get("meaningful")]) >= 2
    return {
        "schema": "engawa-a4-e2-v1", "e2_method": "A_serial", "timestamp_jst": now_iso(),
        "model": engine.model_name, "gpu": engine.gpu_name, "scenario_id": scenario["id"], "mode": mode,
        "seed": seed, "calls": 2, "tokens_total": int(rec1.get("tokens_out") or 0) + int(rec2.get("tokens_out") or 0),
        "first_meaningful_ms": first_ms, "first_visible_ms": first_ms,
        "full_generation_ms": full_ms, "full_display_start_ms": sched["last_display_start_ms"],
        "display_times_ms": sched["display_times_ms"], "display_gaps_actual_ms": sched["display_gaps_actual_ms"],
        "gap_within_target_rate": sched["gap_within_target_rate"],
        "events": events, "raw": (rec1.get("raw", "") + " || " + rec2.get("raw", "")).strip(),
        "quality": quality, "screen_grounded_heuristic": quality.get("screen_grounded_heuristic"),
        "repetition_flag": quality.get("repetition_flag"), "user_reply_heuristic": quality.get("user_reply_heuristic"),
        "mean_chars": quality.get("mean_chars"),
        "strict_success": method_success, "failure": not method_success,
        "method_success": method_success, "method_failure": not method_success,
        "failure_reasons": [] if method_success else ["serial_call_invalid_or_incomplete"],
        "calls_detail": [rec1, rec2],
        "event_fired": False, "event_not_triggered": False, "event_applicable": False,
    }


def run_batch(engine, scenario, mode, args, seed, idx):
    rec = engine.generate_request(
        scenario, getattr(args, "format", "custom"), args.cap, mode, seed, timeout_s=args.timeout_s,
        temperature=args.temperature, top_p=args.top_p, stop_after_utterances=4,
        request_key=f"B|{scenario['id']}|{mode}|{seed}", n_utterances=3,
    )
    # Batch UI only shows utterances after full generation completes.
    first_visible = rec.get("full_generation_ms")
    evs = rec.get("events") or []
    if evs:
        sched = C.schedule_display(evs, [float(first_visible or 0.0)] * len(evs), rec.get("screen", {}), rec.get("history", []))
    else:
        sched = {"display_times_ms": [], "last_display_start_ms": None, "display_gaps_actual_ms": [], "gap_within_target_rate": None}
    rec = dict(rec)
    rec.update({
        "schema": "engawa-a4-e2-v1", "e2_method": "B_batch", "calls": 1,
        "tokens_total": rec.get("tokens_out"), "first_visible_ms": first_visible,
        "full_display_start_ms": sched["last_display_start_ms"],
        "display_times_ms": sched["display_times_ms"], "display_gaps_actual_ms": sched["display_gaps_actual_ms"],
        "gap_within_target_rate": sched["gap_within_target_rate"],
        "method_success": bool(rec.get("strict_success")), "method_failure": not bool(rec.get("strict_success")),
        "event_fired": False, "event_not_triggered": False, "event_applicable": False,
    })
    return rec


def run_stream(engine, scenario, mode, args, seed, idx):
    rec = engine.generate_request(
        scenario, getattr(args, "format", "custom"), args.cap, mode, seed, timeout_s=args.timeout_s,
        temperature=args.temperature, top_p=args.top_p, stop_after_utterances=4,
        request_key=f"D|{scenario['id']}|{mode}|{seed}", n_utterances=3,
    )
    rec = dict(rec)
    rec.update({
        "schema": "engawa-a4-e2-v1", "e2_method": "D_stream", "calls": 1,
        "tokens_total": rec.get("tokens_out"), "first_visible_ms": rec.get("first_meaningful_ms"),
        "method_success": bool(rec.get("strict_success")), "method_failure": not bool(rec.get("strict_success")),
        "event_fired": False, "event_not_triggered": False, "event_applicable": False,
    })
    return rec


def run_event_method(engine, scenario, mode, args, seed, idx, method, cancel_mode, cap_override=None, n_utt=3):
    ev = make_event(scenario, idx, args.event_ms, cancel_mode)
    cap = cap_override or args.cap
    rec = engine.generate_request(
        scenario, getattr(args, "format", "custom"), cap, mode, seed, timeout_s=args.timeout_s,
        temperature=args.temperature, top_p=args.top_p, stop_after_utterances=4,
        request_key=f"{method}|{scenario['id']}|{mode}|{seed}", n_utterances=n_utt,
        event=ev,
    )
    rec = dict(rec)
    rec.update({
        "schema": "engawa-a4-e2-v1", "e2_method": method, "calls": 1,
        "tokens_total": rec.get("tokens_out"),
        "first_visible_ms": rec.get("first_display_ms"),
        "event_applicable": True,
        "event_not_triggered": bool(rec.get("event_not_triggered", not rec.get("event_fired"))),
    })
    priority = None
    if ev["type"] == "user_interrupt" and rec.get("event_fired"):
        committed = rec.get("committed_events_at_event") or []
        sc_p = priority_scenario(scenario, committed, ev["text"])
        priority = engine.generate_request(
            sc_p, getattr(args, "format", "custom"), 32, mode, seed + 77, timeout_s=args.timeout_s,
            temperature=args.temperature, top_p=args.top_p, stop_after_utterances=1,
            request_key=f"{method}|priority|{scenario['id']}|{mode}|{seed}", n_utterances=1,
        )
        rec["priority_reply"] = priority
        rec["priority_reply_ok"] = has_one_good_utterance(priority)
        rec["user_response_from_interrupt_ms"] = round(float(rec.get("interrupt_processing_ms") or 0.0) + float(priority.get("first_meaningful_ms") or 0.0), 2) if priority.get("first_meaningful_ms") is not None else None
        rec["calls"] = 2
        rec["tokens_total"] = int(rec.get("tokens_out") or 0) + int(priority.get("tokens_out") or 0)
    if rec.get("event_not_triggered"):
        # Generation completed before the synthetic event time; no intervention needed.
        rec["method_success"] = bool(rec.get("strict_success"))
    elif ev["type"] == "user_interrupt":
        rec["method_success"] = bool(rec.get("event_ack_ms") is not None and rec.get("priority_reply_ok"))
    else:
        rec["method_success"] = bool(rec.get("event_ack_ms") is not None and not rec.get("timeout") and not rec.get("error"))
    if ev["type"] == "screen_change":
        # Committed utterances before event are kept; undisplayed lookahead is discarded.
        rec["stale_kept_displayed"] = 0
    rec["method_failure"] = not rec["method_success"]
    return rec


def run_prefix_prefetch(engine, scenario, mode, args, seed, idx):
    rec1 = engine.generate_request(
        scenario, getattr(args, "format", "custom"), args.cap, mode, seed, timeout_s=args.timeout_s,
        temperature=args.temperature, top_p=args.top_p, stop_after_utterances=4,
        request_key=f"C1|{scenario['id']}|{mode}|{seed}", n_utterances=3,
    )
    sc2 = followup_scenario(scenario, rec1.get("events", []), predicted=True)
    box = {}

    def job():
        try:
            box["rec2"] = engine.generate_request(
                sc2, getattr(args, "format", "custom"), args.cap, mode, seed + 5, timeout_s=args.timeout_s,
                temperature=args.temperature, top_p=args.top_p, stop_after_utterances=4,
                request_key=f"C2|{scenario['id']}|{mode}|{seed}", n_utterances=3,
            )
        except Exception as e:
            box["error"] = f"{type(e).__name__}:{e}"

    t_launch = time.perf_counter()
    th = threading.Thread(target=job)
    th.start()
    th.join()
    rec2 = box.get("rec2") or {"events": [], "tokens_out": 0, "full_generation_ms": 0.0, "strict_success": False, "error": box.get("error")}
    launch_offset = round((t_launch - t_launch) * 1000 + float(rec1.get("full_generation_ms") or 0.0), 2)
    rec2_ready = round(launch_offset + float(rec2.get("full_generation_ms") or 0.0), 2)
    display_finish = rec1.get("full_display_finish_estimate_ms") or rec1.get("full_generation_ms") or 0.0
    stable = (idx % 2 == 0)
    prefetch_useful = rec2_ready <= display_finish + 50
    stale_discard_tokens = 0
    stale_discard_events = 0
    fresh = None
    response_wait_ms = None
    if stable:
        response_wait_ms = round(max(0.0, rec2_ready - display_finish), 2)
    else:
        # Screen changed at display_finish: prefetched turn is stale and discarded;
        # a fresh request for the changed screen is measured from that boundary.
        stale_discard_tokens = int(rec2.get("tokens_out") or 0)
        stale_discard_events = len(rec2.get("events") or [])
        sc3 = followup_scenario(scenario, rec1.get("events", []), predicted=False)
        fresh = engine.generate_request(
            sc3, getattr(args, "format", "custom"), args.cap, mode, seed + 9, timeout_s=args.timeout_s,
            temperature=args.temperature, top_p=args.top_p, stop_after_utterances=4,
            request_key=f"C3|{scenario['id']}|{mode}|{seed}", n_utterances=3,
        )
        response_wait_ms = fresh.get("first_meaningful_ms")
    events1 = rec1.get("events") or []
    method_success = bool(rec1.get("strict_success")) and (bool(rec2.get("strict_success")) or bool(fresh and fresh.get("strict_success")))
    rec = {
        "schema": "engawa-a4-e2-v1", "e2_method": "C_prefetch", "timestamp_jst": now_iso(),
        "model": engine.model_name, "gpu": engine.gpu_name, "scenario_id": scenario["id"], "mode": mode,
        "seed": seed, "calls": 2 if stable else 3,
        "tokens_total": int(rec1.get("tokens_out") or 0) + int(rec2.get("tokens_out") or 0) + int((fresh or {}).get("tokens_out") or 0),
        "first_meaningful_ms": rec1.get("first_meaningful_ms"), "first_visible_ms": rec1.get("first_display_ms"),
        "full_generation_ms": rec1.get("full_generation_ms"),
        "display_times_ms": rec1.get("display_times_ms"), "display_gaps_actual_ms": rec1.get("display_gaps_actual_ms"),
        "gap_within_target_rate": rec1.get("gap_within_target_rate"),
        "events": events1, "raw": rec1.get("raw"), "quality": rec1.get("quality"),
        "screen_grounded_heuristic": rec1.get("screen_grounded_heuristic"),
        "repetition_flag": rec1.get("repetition_flag"), "user_reply_heuristic": rec1.get("user_reply_heuristic"),
        "mean_chars": rec1.get("mean_chars"),
        "prefetch_ready_ms_from_trace_start": rec2_ready,
        "first_turn_display_finish_estimate_ms": display_finish,
        "prefetch_useful": prefetch_useful,
        "prefetch_mode": "stable" if stable else "screen_change",
        "prefetch_response_wait_ms": response_wait_ms,
        "stale_discard_tokens": stale_discard_tokens,
        "stale_discard_events": stale_discard_events,
        "stale_discard_rate": round(stale_discard_events / max(1, len(events1) + len(rec2.get("events") or [])), 4) if events1 else None,
        "wasted_tokens_after_event": stale_discard_tokens,
        "event_fired": False, "event_not_triggered": False, "event_applicable": False,
        "strict_success": method_success, "failure": not method_success,
        "method_success": method_success, "method_failure": not method_success,
        "failure_reasons": [] if method_success else ["prefetch_call_invalid_or_incomplete"],
        "prefetch_error": rec2.get("error"),
        "calls_detail": [rec1, rec2] + ([fresh] if fresh else []),
    }
    return rec


def run_g(engine, scenario, mode, args, seed, idx):
    sc_mod = C.scenario_for_mode(scenario, mode)
    tension = sc_mod.get("screen", {}).get("tension", 0) or 0
    unstable = bool(sc_mod.get("user_question")) or tension >= 8
    decision = {
        "cap": 32 if unstable else 64,
        "target_utterances": 2 if unstable else 4,
        "prefetch_enabled": not unstable,
        "reason": "user_question_or_high_tension" if unstable else "stable_screen_prefetch_possible",
        "controller": "local_rule_lightweight_no_llm",
    }
    rec = run_event_method(
        engine, scenario, mode, args, seed, idx, method="G_variable_prefetch",
        cancel_mode="selective", cap_override=decision["cap"],
        n_utt=2 if decision["target_utterances"] == 2 else 3,
    )
    rec["controller_decision"] = decision
    return rec


def updated_screen_scenario(scenario: dict) -> dict:
    """Newer gameplay segment: screen has advanced relative to the original scenario."""
    sc = copy.deepcopy(scenario)
    screen = dict(sc.get("screen", {}))
    screen["event"] = str(screen.get("event", "EVENT")) + "_NEXT"
    screen["description"] = "画面が更新された: " + str(screen.get("description", ""))
    try:
        screen["tension"] = min(10, (screen.get("tension") or 5) + 1)
    except Exception:
        pass
    sc["screen"] = screen
    sc["user_question"] = None
    return sc


def run_parallel_policy(engine, scenario, mode, args, seed, idx, policy: str):
    """Parallel candidate generation + Latest/Oldest/Random selection (paper-inspired).

    Candidate A is generated from the current screen; candidate B from an updated
    screen segment. Both are generated with the real model and buffered relative to
    a synthetic playback boundary (args.parallel_playback_ms). On a single serialized
    GPU the two candidate calls do not execute concurrently; this is recorded honestly.
    At the boundary: Latest waits for the newest candidate (B), Oldest uses earliest
    candidate (A), Random picks deterministically with the seed. Screen alignment and
    inter-utterance silence are measured; stale selection counts as method failure.
    """
    c1 = engine.generate_request(
        scenario, "custom", args.cap, mode, seed, timeout_s=args.timeout_s,
        temperature=args.temperature, top_p=args.top_p, stop_after_utterances=4,
        request_key=f"{policy}_C1|{scenario['id']}|{mode}|{seed}", n_utterances=3,
    )
    sc2 = updated_screen_scenario(scenario)
    c2 = engine.generate_request(
        sc2, "custom", args.cap, mode, seed + 11, timeout_s=args.timeout_s,
        temperature=args.temperature, top_p=args.top_p, stop_after_utterances=4,
        request_key=f"{policy}_C2|{scenario['id']}|{mode}|{seed}", n_utterances=3,
    )
    c1_full = float(c1.get("full_generation_ms") or 0.0)
    c2_full = float(c2.get("full_generation_ms") or 0.0)
    c1_ready = round(c1_full, 2)
    c2_ready = round(c1_full + c2_full, 2)  # serialized single-GPU candidate completion times
    boundary = float(getattr(args, "parallel_playback_ms", 1500.0))
    if policy == "latest":
        selected, other, ready = c2, c1, c2_ready
        pick = "candidate_B_newer_screen"
    elif policy == "oldest":
        selected, other, ready = c1, c2, c1_ready
        pick = "candidate_A_older_screen"
    elif policy == "random":
        pick_b = ((int(seed) + int(idx)) % 2) == 1
        selected, other, ready = (c2, c1, c2_ready) if pick_b else (c1, c2, c1_ready)
        pick = "candidate_B_newer_screen" if pick_b else "candidate_A_older_screen"
    else:
        raise ValueError(policy)
    silence_ms = round(max(0.0, ready - boundary), 2)
    first_visible_ms = round(boundary + silence_ms, 2)
    stale_selection = bool(selected is c1)  # actual screen at boundary is the updated segment
    screen_match = not stale_selection
    evs = selected.get("events") or []
    sched = C.schedule_display(evs, [first_visible_ms] * len(evs), selected.get("screen", {}), selected.get("history", [])) if evs else {"display_times_ms": [], "last_display_start_ms": None, "display_gaps_actual_ms": [], "gap_within_target_rate": None, "first_display_ms": None}
    quality = selected.get("quality") or C.quality_heuristics(selected, C.scenario_for_mode(scenario, mode))
    selected_strict = bool(selected.get("strict_success"))
    method_success = bool(selected_strict and screen_match and not selected.get("timeout") and not selected.get("error"))
    fm_vals = [v for v in [c1.get("first_meaningful_ms"), (c1_full + c2.get("first_meaningful_ms")) if c2.get("first_meaningful_ms") is not None else None] if v is not None]
    first_meaningful = min(fm_vals) if fm_vals else None
    policy_name = {"latest": "H_parallel_latest", "oldest": "I_parallel_oldest", "random": "J_parallel_random"}[policy]
    rec = {
        "schema": "engawa-a4-e2-v1", "e2_method": policy_name, "timestamp_jst": now_iso(),
        "model": engine.model_name, "gpu": engine.gpu_name, "scenario_id": scenario["id"], "mode": mode,
        "seed": seed, "calls": 2,
        "tokens_total": int(c1.get("tokens_out") or 0) + int(c2.get("tokens_out") or 0),
        "first_meaningful_ms": first_meaningful, "first_visible_ms": first_visible_ms,
        "full_generation_ms": c2_ready,
        "display_times_ms": sched.get("display_times_ms"), "display_gaps_actual_ms": sched.get("display_gaps_actual_ms"),
        "gap_within_target_rate": sched.get("gap_within_target_rate"),
        "full_display_start_ms": sched.get("last_display_start_ms"),
        "events": evs, "raw": selected.get("raw"), "quality": quality,
        "screen_grounded_heuristic": quality.get("screen_grounded_heuristic"),
        "repetition_flag": quality.get("repetition_flag"), "user_reply_heuristic": quality.get("user_reply_heuristic"),
        "mean_chars": quality.get("mean_chars"),
        "policy": policy, "selected_candidate": pick, "selected_stale": stale_selection,
        "screen_match_at_boundary": screen_match, "stale_selection": stale_selection,
        "playback_boundary_ms": boundary, "selected_ready_ms": ready,
        "inter_utterance_silence_ms": silence_ms,
        "oldest_silence_ms": round(max(0.0, c1_ready - boundary), 2),
        "latest_silence_ms": round(max(0.0, c2_ready - boundary), 2),
        "candidate1_ready_ms": c1_ready, "candidate2_ready_ms": c2_ready,
        "parallel_execution": "serialized_single_gpu_candidates_not_true_concurrent",
        "selected_strict_success": selected_strict,
        "event_fired": False, "event_not_triggered": False, "event_applicable": False,
        "strict_success": selected_strict, "failure": not selected_strict,
        "failure_reasons": [] if method_success else (["stale_selection"] if not screen_match else ["selected_candidate_invalid_or_incomplete"]),
        "method_success": method_success, "method_failure": not method_success,
        "calls_detail": [c1, c2],
    }
    return rec


def enforce_single_mode_row(rec: dict) -> dict:
    """C5: single mode must never count a non-A speaker violation as success."""
    if str(rec.get("mode", "")).lower() != "single":
        return rec
    bad = set()
    def scan(events):
        for e in events or []:
            if isinstance(e, dict):
                sp = str(e.get("speaker", "")).upper()
                if sp and sp not in ("A", "SILENCE"):
                    bad.add(sp)
    scan(rec.get("events"))
    pr = rec.get("priority_reply")
    if isinstance(pr, dict):
        scan(pr.get("events"))
        for sp in pr.get("disallowed_speakers") or []:
            bad.add(str(sp))
    for sp in rec.get("disallowed_speakers") or []:
        bad.add(str(sp))
    if bad:
        rec["single_mode_speaker_violation"] = sorted(bad)
        rec["strict_success"] = False
        rec["failure"] = True
        rec["method_success"] = False
        rec["method_failure"] = True
        reasons = list(rec.get("failure_reasons") or [])
        note = "single_mode_speaker_violation:" + ",".join(sorted(bad))
        if note not in reasons:
            reasons.append(note)
        rec["failure_reasons"] = reasons
    return rec


def summarize_e2(rows: list[dict]) -> dict:
    def agg(rs: list[dict]) -> dict:
        ok = [r for r in rs]
        def pct(key, p):
            vals = [r.get(key) for r in rs if isinstance(r.get(key), (int, float))]
            return C.percentile(vals, p)
        interrupt_vals = [r.get("interrupt_processing_ms") for r in rs if isinstance(r.get("interrupt_processing_ms"), (int, float))]
        resp_vals = [r.get("user_response_from_interrupt_ms") for r in rs if isinstance(r.get("user_response_from_interrupt_ms"), (int, float))]
        stale_vals = [r.get("stale_discard_rate") for r in rs if isinstance(r.get("stale_discard_rate"), (int, float))]
        return {
            "n": len(rs),
            "calls_mean": round(sum((r.get("calls") or 0) for r in rs) / max(1, len(rs)), 2),
            "tokens_total_mean": round(sum((r.get("tokens_total") or 0) for r in rs) / max(1, len(rs)), 1),
            "method_success_rate": round(sum(1 for r in rs if r.get("method_success")) / max(1, len(rs)), 4),
            "timeout_rate": round(sum(1 for r in rs if r.get("timeout")) / max(1, len(rs)), 4),
            "event_not_triggered_count": sum(1 for r in rs if r.get("event_applicable") and r.get("event_not_triggered")),
            "first_meaningful_p50_ms": pct("first_meaningful_ms", 50),
            "first_meaningful_p95_ms": pct("first_meaningful_ms", 95),
            "first_visible_p50_ms": pct("first_visible_ms", 50),
            "first_visible_p95_ms": pct("first_visible_ms", 95),
            "full_generation_p50_ms": pct("full_generation_ms", 50),
            "full_generation_p95_ms": pct("full_generation_ms", 95),
            "interrupt_processing_p50_ms": C.percentile(interrupt_vals, 50),
            "interrupt_processing_p95_ms": C.percentile(interrupt_vals, 95),
            "interrupt_processing_max_ms": max(interrupt_vals) if interrupt_vals else None,
            "user_response_from_interrupt_p50_ms": C.percentile(resp_vals, 50),
            "user_response_from_interrupt_p95_ms": C.percentile(resp_vals, 95),
            "stale_discard_rate_mean": round(sum(stale_vals) / len(stale_vals), 4) if stale_vals else None,
            "wasted_tokens_after_event_mean": round(sum((r.get("wasted_tokens_after_event") or 0) for r in rs) / max(1, len(rs)), 2),
            "gap_within_150_600_rate": round(sum((r.get("gap_within_target_rate") or 0) for r in rs) / max(1, len(rs)), 4),
            "screen_grounded_rate": round(sum(1 for r in rs if r.get("screen_grounded_heuristic")) / max(1, len(rs)), 4),
            "repetition_flag_rate": round(sum(1 for r in rs if r.get("repetition_flag")) / max(1, len(rs)), 4),
            "user_reply_heuristic_rate": round(sum(1 for r in rs if r.get("user_reply_heuristic")) / max(1, len([r for r in rs if r.get("user_question_present") or r.get("priority_reply_ok")])), 4) if any(r.get("user_question_present") or r.get("priority_reply_ok") for r in rs) else None,
            "mean_inter_utterance_silence_ms": round(sum((r.get("inter_utterance_silence_ms") or 0) for r in rs) / max(1, len(rs)), 2),
            "stale_selection_rate": round(sum(1 for r in rs if r.get("stale_selection")) / max(1, len(rs)), 4) if any(r.get("e2_method", "").startswith(("H_", "I_", "J_")) for r in rs) else None,
        }
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(str(r.get("e2_method")), []).append(r)
    return {
        "overall": agg(rows),
        "by_method": {k: agg(v) for k, v in sorted(groups.items())},
        "targets": {"first_meaningful_p50_ms": 1000, "full_generation_p95_ms": 3000, "display_gap_ms": [150, 600], "interrupt_processing_ms": 100},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-1.7B")
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--dtype", default="auto", choices=["auto", "float16", "bfloat16", "float32"])
    ap.add_argument("--use-prefix-cache", action="store_true")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--format", default="custom", choices=["json_min", "ndjson", "custom"])
    ap.add_argument("--methods", default="A,B,C,D,E,F,G")
    ap.add_argument("--modes", default="duo,single")
    ap.add_argument("--scenario-ids", default="")
    ap.add_argument("--n-scenarios", type=int, default=4)
    ap.add_argument("--cap", type=int, default=64)
    ap.add_argument("--event-ms", type=float, default=600.0)
    ap.add_argument("--parallel-playback-ms", type=float, default=1500.0)
    ap.add_argument("--timeout-s", type=float, default=8.0)
    ap.add_argument("--temperature", type=float, default=0.75)
    ap.add_argument("--top-p", type=float, default=0.9)
    ap.add_argument("--seed-base", type=int, default=20261222)
    ap.add_argument("--max-total-seconds", type=float, default=0.0)
    ap.add_argument("--max-requests", type=int, default=0)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--allow-cpu", action="store_true")
    args = ap.parse_args()

    out_dir = Path(args.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / "results.jsonl"; progress_path = out_dir / "progress.log"; summary_path = out_dir / "summary.json"; meta_path = out_dir / "meta.json"
    if results_path.exists() and not args.resume:
        if args.overwrite:
            results_path.unlink()
        else:
            raise SystemExit(f"refusing to overwrite existing {results_path}; use --resume or --overwrite")
    existing = set()
    if args.resume and results_path.exists():
        with open(results_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    try:
                        r = json.loads(line); existing.add(r.get("request_key") or f"{r.get('e2_method')}|{r.get('scenario_id')}|{r.get('mode')}|{r.get('seed')}")
                    except Exception:
                        pass
    scenarios = C.SCENARIOS
    if args.scenario_ids:
        wanted = set(parse_str_list(args.scenario_ids)); scenarios = [s for s in scenarios if s["id"] in wanted]
    if args.n_scenarios > 0:
        scenarios = scenarios[:args.n_scenarios]
    modes = parse_str_list(args.modes)
    methods = parse_str_list(args.methods)

    def log(msg):
        line = f"{now_iso()} {msg}"
        print(line, flush=True)
        with open(progress_path, "a", encoding="utf-8") as f:
            f.write(line + "\n"); f.flush()

    log(f"A4_E2_START model={args.model} methods={methods} modes={modes} scenarios={[s['id'] for s in scenarios]}")
    t_all = time.perf_counter()
    engine = HFStreamEngine(args.model, load_4bit=args.load_4bit, use_prefix_cache=args.use_prefix_cache, dtype=args.dtype, allow_cpu=args.allow_cpu)
    meta = {
        "schema": "engawa-a4-e2-meta-v1", "started_jst": now_iso(), "model": args.model, "gpu": engine.gpu_name,
        "dtype": str(engine.compute_dtype), "torch": engine.torch.__version__, "transformers": engine.transformers_version,
        "load_seconds": engine.load_seconds, "methods": methods, "modes": modes, "scenario_ids": [s["id"] for s in scenarios],
        "format": args.format, "cap": args.cap, "event_ms": args.event_ms, "parallel_playback_ms": args.parallel_playback_ms,
        "timeout_s": args.timeout_s, "temperature": args.temperature, "top_p": args.top_p,
        "note": "Real OSS model calls; synthetic event/playback timing is explicit. C prefetch trace: turn1 done -> prefetch turn2 during turn1 display; stable vs screen_change at turn1 display end. H/I/J: paper arXiv:2606.13322-style buffered parallel candidates with Latest/Oldest/Random selection; single-GPU candidate calls are serialized (not true concurrent inference).",
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log(f"A4_E2_MODEL_READY load_s={engine.load_seconds} gpu={engine.gpu_name} dtype={engine.compute_dtype}")
    done = 0; stopped_by_guard = False; errors = 0
    for method in methods:
        for mode in modes:
            for idx, scenario in enumerate(scenarios):
                if args.max_requests and done >= args.max_requests:
                    stopped_by_guard = True; break
                if args.max_total_seconds and (time.perf_counter() - t_all) > args.max_total_seconds:
                    stopped_by_guard = True; break
                seed = args.seed_base + idx + 1000 * methods.index(method) + (0 if mode == "duo" else 50)
                key = f"{method}|{scenario['id']}|{mode}|{seed}"
                if key in existing:
                    continue
                try:
                    if method == "A":
                        rec = run_serial(engine, scenario, mode, args, seed, idx)
                    elif method == "B":
                        rec = run_batch(engine, scenario, mode, args, seed, idx)
                    elif method == "C":
                        rec = run_prefix_prefetch(engine, scenario, mode, args, seed, idx)
                    elif method == "D":
                        rec = run_stream(engine, scenario, mode, args, seed, idx)
                    elif method == "E":
                        rec = run_event_method(engine, scenario, mode, args, seed, idx, method="E_stream_cancel", cancel_mode="immediate")
                    elif method == "F":
                        rec = run_event_method(engine, scenario, mode, args, seed, idx, method="F_stream_selective", cancel_mode="selective")
                    elif method == "G":
                        rec = run_g(engine, scenario, mode, args, seed, idx)
                    elif method in ("H", "I", "J"):
                        policy = {"H": "latest", "I": "oldest", "J": "random"}[method]
                        rec = run_parallel_policy(engine, scenario, mode, args, seed, idx, policy)
                    else:
                        raise ValueError(f"unknown method {method}")
                    rec = enforce_single_mode_row(rec)
                    rec["request_key"] = key
                except Exception as e:
                    errors += 1
                    rec = {
                        "schema": "engawa-a4-e2-v1", "request_key": key, "e2_method": method, "scenario_id": scenario["id"], "mode": mode,
                        "seed": seed, "error": f"unhandled:{type(e).__name__}:{e}", "failure": True, "method_failure": True,
                        "method_success": False, "traceback": traceback.format_exc()[-1200:], "timestamp_jst": now_iso(),
                    }
                append_jsonl(results_path, rec); existing.add(key); done += 1
                log(f"A4_E2_PROGRESS n={done} method={method} mode={mode} sc={scenario['id']} first={rec.get('first_meaningful_ms')} full={rec.get('full_generation_ms')} calls={rec.get('calls')} tokens={rec.get('tokens_total')} ok={rec.get('method_success')} interrupt={rec.get('interrupt_processing_ms')} stale={rec.get('stale_discard_rate')}")
            if stopped_by_guard:
                break
        if stopped_by_guard:
            break
    wall = round(time.perf_counter() - t_all, 2)
    rows = []
    if results_path.exists():
        with open(results_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    try:
                        rows.append(json.loads(line))
                    except Exception:
                        pass
    summary = summarize_e2(rows)
    summary["meta"] = {"model": args.model, "gpu": engine.gpu_name, "dtype": str(engine.compute_dtype), "wall_seconds": wall,
                       "completed": not stopped_by_guard, "stopped_by_guard": stopped_by_guard, "new_experiments": done, "unhandled_errors": errors, "finished_jst": now_iso()}
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log(f"A4_E2_DONE wall_s={wall} rows={len(rows)} completed={not stopped_by_guard}")


if __name__ == "__main__":
    main()

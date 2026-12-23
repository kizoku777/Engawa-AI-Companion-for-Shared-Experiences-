#!/usr/bin/env python3
"""Stage A8-API short real-time commentary simulation (PC wall-clock; NOT Android device).

Runs actual streaming direct API calls (Y-style compact input + pipe output), feeds
incremental lines into the Stage A7.1 DialogueStateMachine queue/scheduler, and
exercises duo screen change, single mode, and user interruption.
"""
from __future__ import annotations
import json
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "stage_a7_1" / "scripts"))
import budget_guard as BG  # noqa: E402
import direct_api_a8 as D  # noqa: E402
import prompts_a8 as PR  # noqa: E402
from dialogue_state_machine import DialogueStateMachine  # noqa: E402


def gap_ms(text):
    return max(150, min(600, int(round(120 + 12 * len(str(text))))))


def run_turn(client, req_id, sc, sm, *, interrupt_after_seconds: float | None = None,
             screen_change_at: float | None = None, partial_on_interrupt: bool = False,
             user_interrupt_text: str = "ちょっと待って", target_lines: int | None = None):
    """Run one streaming API call in a thread and drive the state machine in real time."""
    if target_lines:
        prompt = PR.build_line_count_prompt(sc, target_lines)
    else:
        prompt = PR.build_v_prompt(sc, fmt="pipe", input_mode="compact")
    incoming = []; lock = threading.Lock(); finished = {"done": False}
    def on_line(line, off):
        with lock:
            incoming.append({"line": line, "offset_ms": off, "arrived_wall": time.perf_counter()})
    try:
        sm.begin_generation("A")
        gen = sm.generation_epoch
    except Exception:
        gen = sm.generation_epoch
    result_holder = {}
    def worker():
        result_holder["rec"] = client.call(req_id, prompt=prompt, experiment="realtime_sim", method="Y_RT",
                                           scenario_id=sc["id"], mode=sc["mode"], output_format="pipe",
                                           stream=True, max_tokens=220, timeout_s=25.0,
                                           purpose="Stage A8 short real-time commentary simulation", on_line=on_line)
        finished["done"] = True
    th = threading.Thread(target=worker, daemon=True)
    t_start = time.perf_counter(); th.start()
    display_log = []; events = []
    screen_changed = False; interrupted = False; screen_change_triggered = False
    current_uid = None; current_start = None; current_gap = 0
    last_display_end = t_start
    while True:
        now = time.perf_counter()
        elapsed = now - t_start
        # collect newly streamed lines
        with lock:
            new_items = incoming[:]; incoming.clear()
        for it in new_items:
            lm = it["line"]
            if interrupted or screen_changed:
                events.append({"event": "late_line_ignored_after_cancel", "line": lm})
                continue
            new_uid = sm.submit_generated(gen, [lm], now_ms=(now - t_start) * 1000.0, ttl_ms=8000.0)
            events.append({"event": "line_queued", "line": lm, "api_offset_ms": it["offset_ms"]})
        # trigger important screen change once a first line is displayed/displaying and a queued lookahead exists
        if (screen_change_at is not None and not screen_changed and elapsed >= screen_change_at and display_log
                and any(u.state == "QUEUED" for u in sm.items.values())):
            expired = sm.screen_change(important=True)
            screen_changed = True; screen_change_triggered = True
            events.append({"event": "screen_change_important", "expired_count": len(expired),
                           "displayed_kept": len(sm.displayed_history)})
        # trigger user interruption while a line is DISPLAYING (partial) or after a displayed line
        if (interrupt_after_seconds is not None and not interrupted and elapsed >= interrupt_after_seconds
                and (current_uid is not None or sm.displayed_history)):
            if current_uid and partial_on_interrupt:
                u = sm.items.get(current_uid)
                if u and u.state == "DISPLAYING":
                    sm.update_partial(current_uid, max(1, min(len(u.text) - 1, len(u.text) // 2)))
            sm.interrupt_user(user_interrupt_text, now_ms=(now - t_start) * 1000.0, generation_id=gen)
            interrupted = True
            current_uid = None
            events.append({"event": "user_interrupt", "history_len": len(sm.displayed_history),
                           "topic": sm.should_resume_topic()})
        # start/display/finish one utterance at a time
        if current_uid is None and not sm.waiting_user and not interrupted and not screen_changed:
            u = sm.display_next((now - t_start) * 1000.0)
            if u:
                current_uid = u["uid"]; current_start = now; current_gap = gap_ms(u["text"])
                display_log.append({"uid": u["uid"], "speaker": u["speaker"], "text": u["text"],
                                    "display_start_offset_ms": round((now - t_start) * 1000.0, 2),
                                    "scheduled_gap_ms": current_gap})
                events.append({"event": "display_start", "uid": u["uid"], "speaker": u["speaker"]})
        elif current_uid is not None:
            if now - current_start >= current_gap / 1000.0:
                if sm.items[current_uid].state in ("DISPLAYING", "PARTIALLY_DISPLAYED"):
                    sm.finish_display(current_uid)
                    events.append({"event": "displayed", "uid": current_uid})
                current_uid = None
        if finished["done"] and current_uid is None:
            with lock:
                queued_left = any(u.state == "QUEUED" for u in sm.items.values()) if not (screen_changed or interrupted) else False
                if not incoming and not queued_left:
                    break
        if elapsed > 30.0:
            events.append({"event": "sim_timeout"}); break
        time.sleep(0.01)
    th.join(timeout=5.0)
    rec = result_holder.get("rec") or {"status": "error", "error": "no_result"}
    return {
        "request_id": req_id, "scenario_id": sc["id"], "mode": sc["mode"], "status": rec.get("status"),
        "raw_parse": rec.get("raw_parse_success"), "ttft_ms": rec.get("ttft_ms"),
        "first_utterance_ms": rec.get("first_meaningful_utterance_ms"), "full_ms": rec.get("full_ms"),
        "cost_jpy": rec.get("cost_jpy_accounting"),
        "line_offsets_ms": rec.get("line_completion_offsets_ms"),
        "display_log": display_log, "events": events,
        "screen_change_triggered": screen_change_triggered,
        "state_snapshot": sm.snapshot(),
        "violations": [], "generation": gen,
    }


def main():
    p = STAGE / "data" / "scenarios_a8.jsonl"
    scs = {r["id"]: r for r in (json.loads(l) for l in open(p, encoding="utf-8") if l.strip())}
    rawp = STAGE / "data" / "raw_calls.jsonl"
    existing = {json.loads(l).get("request_id") for l in open(rawp, encoding="utf-8") if l.strip()} if rawp.exists() else set()
    guard = BG.BudgetGuard(); client = D.DirectDeepSeekClient(guard)
    out = {"schema": "engawa-a8-realtime-sim-v1", "generated_at_jst": BG.iso_jst(),
           "note": "PC wall-clock simulation with actual streaming API; display gaps simulated; NOT Android device. Real-time (not accelerated).",
           "scenarios": {}}
    # 1) duo with important screen change mid-turn (target exactly 3 lines so lookahead queue exists)
    if not any(k.startswith("rt2_duo_") for k in existing):
        sm = DialogueStateMachine("duo")
        r1 = run_turn(client, "rt2_duo_01", scs["a8_action_enemy_approach_duo"], sm, screen_change_at=0.0, target_lines=3)
        r2 = run_turn(client, "rt2_duo_02", scs["a8_boss_victory_duo"], sm, target_lines=2)
        queued_after = [u.state for u in sm.items.values() if u.state == "QUEUED"]
        v = []
        if queued_after: v.append("queued_items_left_after_duo")
        if not r1.get("screen_change_triggered"): v.append("screen_change_not_triggered")
        if len(sm.memory_committed) != len([h for h in sm.displayed_history if not h.get("partial")]): v.append("memory_history_mismatch")
        out["scenarios"]["duo_screen_change_lookahead"] = {"turns": [r1, r2], "displayed_history": sm.displayed_history,
                                                 "memory_committed": sm.memory_committed,
                                                 "violations": v}
    # 2) single mode 2 turns (exciting victory then shared memory scene)
    if not any(k.startswith("rt2_single_") for k in existing):
        sm2 = DialogueStateMachine("single")
        r1 = run_turn(client, "rt2_single_01", scs["a8_boss_victory_single"], sm2)
        r2 = run_turn(client, "rt2_single_02", scs["a8_shared_memory_single"], sm2)
        bad_speakers = [u.speaker for u in sm2.items.values() if u.speaker != "A"]
        v = []
        if bad_speakers: v.append("non_A_speaker")
        if not sm2.displayed_history: v.append("no_displayed_lines_single")
        out["scenarios"]["single_two_turns"] = {"turns": [r1, r2], "displayed_history": sm2.displayed_history,
                                                 "violations": v}
    # 3) user interruption: interrupt during first call, then answer user
    if not any(k.startswith("rt2_interrupt_") for k in existing):
        sm3 = DialogueStateMachine("duo")
        r1 = run_turn(client, "rt2_interrupt_01", scs["a8_user_question_duo"], sm3,
                      interrupt_after_seconds=0.0, partial_on_interrupt=True)
        r2 = run_turn(client, "rt2_interrupt_02", scs["a8_user_interruption_duo"], sm3)
        v = []
        if not sm3.memory_committed: v.append("no_memory_after_interrupt_recovery")
        if not sm3.interrupted_topic: v.append("topic_not_recorded")
        # undisplayed/partial suffix must not be in memory; displayed partial prefix may be in displayed_history only
        partial_entries = [h for h in sm3.displayed_history if h.get("partial")]
        if any(h.get("partial") for h in sm3.memory_committed): v.append("partial_committed_to_memory")
        out["scenarios"]["user_interrupt"] = {"turns": [r1, r2], "displayed_history": sm3.displayed_history,
                                               "memory_committed": sm3.memory_committed,
                                               "interrupted_topic": sm3.interrupted_topic, "violations": v}
    out["guard_snapshot"] = guard.snapshot()
    (STAGE / "results" / "realtime_sim_run.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    g = guard.snapshot()
    print("A8_REALTIME_SIM_DONE", json.dumps({"scenarios": {k: len(v["turns"]) for k, v in out["scenarios"].items()},
                                               "violations": {k: v["violations"] for k, v in out["scenarios"].items()},
                                               "committed_jpy": g["committed_jpy_accounting"],
                                               "remaining_usable_jpy": g["remaining_usable_jpy"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

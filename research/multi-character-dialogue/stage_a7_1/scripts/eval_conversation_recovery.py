#!/usr/bin/env python3
"""Stage A7.1 conversation recovery replay + turn-taking analysis (CPU only).

Replays actual DeepSeek output rows (A-R) through dialogue_state_machine.py under
interrupt / screen-change / stale-result / waiting-user / TTL / duo-cancel events.
No API, GPU, TTS, or Android device involved; timings are host Python overhead only.
"""
from __future__ import annotations
import argparse
import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent
sys.path.insert(0, str(ROOT / "stage_a7" / "scripts"))
sys.path.insert(0, str(HERE))
import evaluate_a7 as EV  # noqa: E402
from dialogue_state_machine import DialogueStateMachine  # noqa: E402


def load_jsonl(path: Path):
    out = []
    if not path.exists():
        return out
    for line in path.open(encoding="utf-8"):
        if line.strip():
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def load_latest(paths):
    latest, dups = {}, 0
    for p in paths:
        for r in load_jsonl(Path(p)):
            k = (r.get("scenario_id"), r.get("method"))
            if k in latest:
                dups += 1
            latest[k] = r
    return latest, dups


def prep(sm, lines, now=0.0, ttl=5000.0):
    sm.begin_generation("A")
    gid = sm.generation_epoch
    sub = sm.submit_generated(gid, lines, now_ms=now, ttl_ms=ttl)
    return gid, sub


def replay_case(row, sc, case: str):
    """Return (ok, detail) for one event scenario on one real generation row."""
    lines = row.get("parsed_lines") or []
    lines = [x for x in lines if isinstance(x, dict) and str(x.get("text", "")).strip()]
    if not lines:
        return None  # no displayable output for strict/silent rows
    mode = sc["mode"]
    sm = DialogueStateMachine(mode)
    detail = {}
    try:
        if case == "full_display":
            gid, sub = prep(sm, lines, now=1000.0, ttl=8000.0)
            if len(sub) != len(lines):
                # single mode may drop invalid speakers; submit_generated filters B. Keep filtered count.
                pass
            shown = []
            while True:
                u = sm.display_next(1000.0)
                if not u:
                    break
                sm.finish_display(u["uid"])
                shown.append(u["text"])
            ok = shown == [str(x["text"]).strip() for x in sub]
            ok = ok and len(sm.memory_committed) == len(sub) and len(sm.displayed_history) == len(sub)
            detail = {"shown": len(shown), "submitted": len(sub)}
            return ok, detail
        if case == "screen_change_after_first":
            gid, sub = prep(sm, lines, now=1000.0, ttl=8000.0)
            u = sm.display_next(1000.0)
            sm.finish_display(u["uid"])
            before = len(sm.memory_committed)
            expired = sm.screen_change(important=True)
            ok = len(sm.memory_committed) == before == 1
            ok = ok and sm.items[u["uid"]].state == "DISPLAYED"
            ok = ok and all(sm.items[x].state in ("EXPIRED", "DISPLAYED") for x in expired)
            # new generation after screen change works
            gid2, sub2 = prep(sm, [{"speaker": "A", "text": "画面が変わった。"}], now=2000.0, ttl=8000.0)
            u2 = sm.display_next(2000.0)
            ok = ok and u2 is not None
            if u2:
                sm.finish_display(u2["uid"])
                ok = ok and len(sm.memory_committed) == 2
            detail = {"submitted": len(sub), "expired_queued": len(expired)}
            return ok, detail
        if case == "user_interrupt_partial":
            gid, sub = prep(sm, lines, now=1000.0, ttl=8000.0)
            u = sm.display_next(1000.0)
            text = u["text"]
            part = max(1, min(len(text) - 1, len(text) // 2)) if len(text) > 1 else 1
            sm.update_partial(u["uid"], part)
            sm.interrupt_user("ちょっと待って", now_ms=1200.0)
            prefix = text[:part]
            hist_texts = [h["text"] for h in sm.displayed_history]
            ok = prefix in hist_texts
            if len(text) > 1 and part < len(text):
                ok = ok and text not in hist_texts and text not in [m["text"] for m in sm.memory_committed]
            ok = ok and all(m.get("partial") for m in sm.displayed_history)
            ok = ok and sm.should_resume_topic() is not None
            # later lines cancelled/expired, never displayed
            ok = ok and all(sm.items[x].state in ("PARTIALLY_DISPLAYED", "CANCELLED") for x in sm.items if x != u["uid"] or sm.items[x].state == "PARTIALLY_DISPLAYED")
            detail = {"prefix_len": len(prefix), "full_len": len(text), "history_len": len(hist_texts)}
            return ok, detail
        if case == "duo_single_speaker_cancel":
            if mode != "duo":
                return None
            gid, sub = prep(sm, lines, now=1000.0, ttl=8000.0)
            has_b = any(x["speaker"] == "B" for x in sub)
            has_a = any(x["speaker"] == "A" for x in sub)
            cancelled = sm.cancel_generation(gid, speaker="B")
            b_left_queued = any(u.speaker == "B" and u.state == "QUEUED" for u in sm.items.values())
            a_left_queued = any(u.speaker == "A" and u.state == "QUEUED" for u in sm.items.values())
            ok = (not b_left_queued) and (not cancelled or len([x for x in cancelled if sm.items[x].speaker == "B"]) == len(cancelled))
            if has_a:
                ok = ok and a_left_queued
                nxt = sm.display_next(1000.0)
                ok = ok and nxt is not None and nxt["speaker"] == "A"
                if nxt:
                    sm.finish_display(nxt["uid"])
            detail = {"cancelled_B": len(cancelled), "A_kept": a_left_queued, "has_B": has_b}
            return ok, detail
        if case == "waiting_user_priority":
            gid, sub = prep(sm, lines, now=1000.0, ttl=8000.0)
            if not sub:
                return None
            # Prefer a question line if present else first line
            target = next((x for x in sub if str(x["text"]).rstrip().endswith(("？", "?"))), sub[0])
            sm.ask_user(target["uid"], target["text"])
            ok = sm.waiting_user is True
            nxt = sm.display_next(1000.0)
            ok = ok and nxt is not None and nxt["uid"] == target["uid"]
            if nxt:
                sm.finish_display(nxt["uid"])
                ok = ok and sm.waiting_user is False
                ok = ok and sm.memory_committed and sm.memory_committed[-1]["uid"] == target["uid"]
            sm.user_reply()
            detail = {"target_speaker": target["speaker"]}
            return ok, detail
        if case == "stale_late_result":
            gid, sub = prep(sm, lines, now=1000.0, ttl=8000.0)
            sm.screen_change(important=True)
            old_world = 0
            sm.begin_generation("A")
            # old generation result must be rejected
            late = sm.submit_generated(gid, lines, now_ms=2000.0, ttl_ms=8000.0)
            ok = late == []
            ok = ok and sm.late_result(gid, old_world) is True
            # current gen with current world is accepted for late check (not stale)
            ok = ok and sm.late_result(sm.generation_epoch, sm.world_revision) is False
            ok = ok and len(sm.memory_committed) == 0
            detail = {"old_gen": gid, "new_gen": sm.generation_epoch}
            return ok, detail
        if case == "ttl_expiry":
            gid, sub = prep(sm, lines, now=1000.0, ttl=1500.0)
            exp = sm.expire(3000.0)
            displayable = [x for x in sm.items.values() if x.state == "QUEUED"]
            ok = len(displayable) == 0
            ok = ok and sm.display_next(3000.0) is None
            ok = ok and len(sm.memory_committed) == 0
            detail = {"submitted": len(sub), "expired": len(exp)}
            return ok, detail
        if case == "waiting_question_ttl":
            gid, sub = prep(sm, lines, now=1000.0, ttl=1500.0)
            if not sub:
                return None
            sm.ask_user(sub[0]["uid"], sub[0]["text"])
            ok = sm.waiting_user is True
            sm.expire(4000.0)
            ok = ok and sm.waiting_user is False and sm.display_next(4000.0) is None
            return ok, {"cleared": True}
        return None
    except Exception as e:
        return False, {"exception": f"{type(e).__name__}: {e}"}


CASES = ["full_display", "screen_change_after_first", "user_interrupt_partial", "duo_single_speaker_cancel",
         "waiting_user_priority", "stale_late_result", "ttl_expiry", "waiting_question_ttl"]


def display_duration_ms(text):
    return max(150, min(600, int(round(120 + 12 * len(str(text))))))


def is_question(text):
    return str(text).rstrip().endswith(("？", "?"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", default=str(ROOT / "stage_a7" / "data" / "scenarios_a7.jsonl"))
    ap.add_argument("--raw", nargs="+", default=[
        str(ROOT / "stage_a7" / "data" / "deepseek_raw.jsonl"),
        str(ROOT / "stage_a7" / "data" / "deepseek_extension.jsonl"),
        str(STAGE / "data" / "deepseek_mr_full.jsonl"),
    ])
    ap.add_argument("--out", default=str(STAGE / "results" / "conversation_recovery.json"))
    args = ap.parse_args()
    scs = EV.load_scenarios(Path(args.scenarios))
    latest, dups = load_latest(args.raw)

    recovery_counts = {c: {"tested": 0, "passed": 0, "failed": 0, "fail_examples": []} for c in CASES}
    event_times_ms = []
    rows = []
    for (sid, method), r in sorted(latest.items()):
        sc = scs.get(sid)
        if not sc:
            continue
        rows.append((sid, method, r, sc))
        for case in CASES:
            t0 = time.perf_counter()
            res = replay_case(r, sc, case)
            dt_ms = (time.perf_counter() - t0) * 1000
            if res is None:
                continue
            ok, detail = res
            recovery_counts[case]["tested"] += 1
            event_times_ms.append(dt_ms)
            if ok:
                recovery_counts[case]["passed"] += 1
            else:
                recovery_counts[case]["failed"] += 1
                if len(recovery_counts[case]["fail_examples"]) < 5:
                    recovery_counts[case]["fail_examples"].append({"scenario_id": sid, "method": method, "detail": detail})
    # Multi-turn continuous simulation: replay 10 scenes x methods as sequential turns in one state machine per mode.
    multi = {"single": {"turns": 0, "lines_displayed": 0, "violations": 0, "events": 0},
             "duo": {"turns": 0, "lines_displayed": 0, "violations": 0, "events": 0}}
    for mode in ("single", "duo"):
        sm = DialogueStateMachine(mode)
        by_sid = {}
        for sid, method, r, sc in rows:
            if sc["mode"] != mode:
                continue
            lines = [x for x in (r.get("parsed_lines") or []) if isinstance(x, dict) and str(x.get("text", "")).strip()]
            if not lines:
                continue
            by_sid.setdefault(sid, []).append((method, lines))
        # play first 10 scenes * selected first method per scene cycling through available methods in order
        scene_ids = sorted(by_sid)[:10]
        for ti, sid in enumerate(scene_ids):
            # rotate methods to cover variety
            choices = by_sid[sid]
            method, lines = choices[ti % len(choices)]
            gid, sub = prep(sm, lines, now=1000.0 + ti * 10000.0, ttl=8000.0)
            multi[mode]["turns"] += 1
            # every 3rd turn simulate screen change before display (expire queued)
            if ti % 3 == 2:
                sm.screen_change(important=True)
                multi[mode]["events"] += 1
                exp = [u for u in sm.items.values() if u.state == "EXPIRED"]
                multi[mode]["events"] += len(exp)
                # displayed history must not include them
                if any(u.uid in [h["uid"] for h in sm.displayed_history] for u in exp):
                    multi[mode]["violations"] += 1
                continue
            while True:
                u = sm.display_next(1000.0 + ti * 10000.0)
                if not u:
                    break
                # Check invariant: nothing enters history before display finishes/cancels
                if u["uid"] in [h["uid"] for h in sm.displayed_history]:
                    multi[mode]["violations"] += 1
                sm.finish_display(u["uid"])
                multi[mode]["lines_displayed"] += 1
                multi[mode]["events"] += 1
        # invariant: memory_committed == displayed_history complete entries
    # Turn-taking metrics from strict displayed outputs
    by_method = {}
    methods = sorted({m for (_, m, _, _) in rows})
    for m in methods:
        rs = [(sid, r, sc) for (sid, mm, r, sc) in rows if mm == m]
        strict = [(sid, r, sc) for (sid, r, sc) in rs if r.get("strict_parse")]
        line_counts = Counter(min(4, int(r.get("line_count") or 0)) for _, r, _ in strict)
        n = len(strict)
        user_rows = [(sid, r, sc) for (sid, r, sc) in strict if sc.get("user_utterance")]
        duo_rows = [(sid, r, sc) for (sid, r, sc) in strict if sc["mode"] == "duo" and r.get("parsed_lines")]
        alt = alt_total = 0
        same = 0
        for _, r, _ in duo_rows:
            sp = [x.get("speaker") for x in r["parsed_lines"]]
            for a, b in zip(sp, sp[1:]):
                alt_total += 1
                if a != b:
                    alt += 1
                else:
                    same += 1
        # policy adherence: recommended range
        def allowed(sc):
            if sc.get("user_utterance"):
                return (1, 2)
            obs = sc.get("screen", {})
            rc = str(obs.get("recent_change", ""))
            urgent = any(k in rc for k in ("落下", "崩", "警告", "失敗", "成功", "消え", "攻撃", "発見", "急", "危"))
            if urgent:
                return (1, 2)
            if sc["genre"] == "quiet" and (not rc or rc == "画面の変化なし"):
                return (0, 0)
            if sc["genre"] in ("action", "horror", "survival"):
                return (1, 3)
            return (2, 4)
        within = over = under = 0
        for sid, r, sc in strict:
            lo, hi = allowed(sc)
            lc = int(r.get("line_count") or 0)
            if lo <= lc <= hi:
                within += 1
            elif lc > hi:
                over += 1
            else:
                under += 1
        # display schedule durations
        durations = [display_duration_ms(x.get("text", "")) for _, r, _ in strict for x in (r.get("parsed_lines") or [])]
        user_first_len = []
        for _, r, _ in user_rows:
            lines = r.get("parsed_lines") or []
            if lines:
                user_first_len.append(len(str(lines[0].get("text", ""))))
        by_method[m] = {
            "n_rows": len(rs), "n_strict": n,
            "silent_0_rate_strict": round(line_counts.get(0, 0) / n, 4) if n else None,
            "one_line_rate_strict": round(line_counts.get(1, 0) / n, 4) if n else None,
            "two_line_rate_strict": round(line_counts.get(2, 0) / n, 4) if n else None,
            "three_line_rate_strict": round(line_counts.get(3, 0) / n, 4) if n else None,
            "four_line_rate_strict": round(line_counts.get(4, 0) / n, 4) if n else None,
            "mean_lines_strict": round(statistics.mean([int(r.get("line_count") or 0) for _, r, _ in strict]), 2) if strict else None,
            "user_present_strict": len(user_rows),
            "user_reply_rate_strict": round(sum(1 for sid, r, sc in user_rows if EV.eval_row(r, sc)["user_reply"]) / len(user_rows), 4) if user_rows else None,
            "user_first_line_chars_mean": round(statistics.mean(user_first_len), 1) if user_first_len else None,
            "duo_adjacent_speaker_change_rate": round(alt / alt_total, 4) if alt_total else None,
            "duo_adjacent_same_speaker_rate": round(same / alt_total, 4) if alt_total else None,
            "policy_within_rate": round(within / n, 4) if n else None,
            "policy_over_talkative_rate": round(over / n, 4) if n else None,
            "policy_under_silent_rate": round(under / n, 4) if n else None,
            "display_duration_p50_ms_sim": round(statistics.median(durations), 1) if durations else None,
            "display_duration_p95_ms_sim": round(EV.pct(durations, 95), 1) if durations else None,
        }
    # Overall recovery summary
    total_tested = sum(v["tested"] for v in recovery_counts.values())
    total_passed = sum(v["passed"] for v in recovery_counts.values())
    total_failed = sum(v["failed"] for v in recovery_counts.values())
    out = {
        "schema": "engawa-a7-1-conversation-recovery-v1",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "note": "Replay of actual DeepSeek output rows through the Stage A7.1 utterance state machine on host CPU. No API/TTS/Android device execution; timings are host Python overhead, not device latency.",
        "rows_replayed": len(rows), "duplicates_ignored": dups,
        "recovery_tests": recovery_counts,
        "recovery_totals": {"tested": total_tested, "passed": total_passed, "failed": total_failed,
                            "pass_rate": round(total_passed / total_tested, 4) if total_tested else None},
        "host_python_event_time_ms": {"n": len(event_times_ms), "p50": round(EV.pct(event_times_ms, 50), 4) if event_times_ms else None,
                                      "p95": round(EV.pct(event_times_ms, 95), 4) if event_times_ms else None,
                                      "mean": round(statistics.mean(event_times_ms), 4) if event_times_ms else None},
        "multi_turn_simulation": multi,
        "turn_taking_by_method": by_method,
        "policy_definition": {
            "user_utterance": {"lines": [1, 2], "immediate": True, "note": "first line must directly answer; no silence"},
            "important_recent_change_keywords": ["落下", "崩", "警告", "失敗", "成功", "消え", "攻撃", "発見", "急", "危"],
            "important_change": {"lines": [1, 2]},
            "quiet_no_change": {"lines": [0, 0], "note": "device-side gate may suppress the API call entirely"},
            "action_horror_survival": {"lines": [1, 3]},
            "other_calm": {"lines": [2, 4]},
            "display_gap_ms": "clamp(150, 600, 120 + 12*chars) (same candidate formula as A7 display scheduler; simulation only)",
        },
        "limitations": [
            "Host Python replay only; no Android Kotlin/Java or real-time audio/TTS.",
            "No real user interruption dataset; event scenarios are synthetic and deterministic.",
            "Turn-taking policy ranges are heuristic design choices, not human-validated.",
        ],
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A71_RECOVERY_DONE", json.dumps({"rows": len(rows), "recovery": out["recovery_totals"],
                                           "host_ms": out["host_python_event_time_ms"],
                                           "multi": multi}, ensure_ascii=False))


if __name__ == "__main__":
    main()

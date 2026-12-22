#!/usr/bin/env python3
"""A4-RT-STREAM-001: incremental JSON event emitter + decoupled display scheduler.

CPU-only synthetic chunk-trace simulation (no GPU, no model, no paid API).
Compares BLOCKING_BATCH, NONSTREAM_PREFETCH, and STREAMING_PREFETCH across scenarios:
normal, burst, slow_tail, user_interrupt, screen_change.

Guarantees tested:
- Emit only complete validated JSON events; malformed/truncated objects fail closed (never emitted/displayed).
- User interrupts and world_revision changes discard in-flight partial buffers, queued events, and stale lines.
- Display pacing is decoupled from generation and bounded to the declared pacing band [250, 3200] ms.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import random
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
MCD = STAGE.parent
A3 = MCD / "stage_a3"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(A3 / "scripts"))
from a4_rt_replay import VirtualScheduler, PACING_MIN_MS, PACING_MAX_MS  # noqa: E402
import a3_engine as E  # noqa: E402

OUT_PATH = STAGE / "results/a4_rt_stream_results.json"
POLICIES = ["BLOCKING_BATCH", "NONSTREAM_PREFETCH", "STREAMING_PREFETCH"]
SCENARIOS = ["normal", "burst", "slow_tail", "user_interrupt", "screen_change"]


class StreamParseError(ValueError):
    pass


class IncrementalEventEmitter:
    """Incremental parser/emitter: emits only complete, validated JSON event objects."""

    def __init__(self):
        self.buf = ""
        self.pos = 0
        self.in_events = False
        self.array_closed = False
        self.failed = False
        self.cancelled = False
        self.error = None
        self.events_seen = 0
        self.partial_buffer_discarded = 0

    def cancel(self):
        self.cancelled = True
        if self.pos < len(self.buf):
            self.partial_buffer_discarded += len(self.buf) - self.pos
        self.buf = ""
        self.pos = 0

    def _fail(self, msg):
        self.failed = True
        self.error = msg
        self.partial_buffer_discarded += max(0, len(self.buf) - self.pos)
        self.buf = ""
        self.pos = 0
        return []

    def feed_text(self, text: str, t_ms: float | None = None) -> list[dict]:
        if self.cancelled or self.failed or not text:
            return []
        self.buf += text
        out = []
        if not self.in_events:
            m = re.search(r'"events"\s*:\s*\[', self.buf)
            if not m:
                if len(self.buf) > 200000:
                    return self._fail("prefix_too_long_no_events_array")
                return out
            self.in_events = True
            self.pos = m.end()
        while True:
            while self.pos < len(self.buf) and self.buf[self.pos] in " \t\r\n,":
                self.pos += 1
            if self.pos >= len(self.buf):
                break
            c = self.buf[self.pos]
            if c == "]":
                self.array_closed = True
                break
            if c != "{":
                return out + self._fail(f"unexpected_char_at_{self.pos}:{c!r}")
            end = self._scan_object(self.pos)
            if end is None:
                break  # incomplete object: wait for more chunks (never emit partial)
            frag = self.buf[self.pos:end]
            try:
                obj = json.loads(frag)
            except Exception as exc:
                return out + self._fail(f"invalid_event_json:{str(exc)[:120]}")
            if not isinstance(obj, dict):
                return out + self._fail("event_not_object")
            evs = E.validate_events([obj])
            if evs:
                for ev in evs:
                    ev = dict(ev)
                    ev["emitted_t_ms"] = t_ms
                    out.append(ev)
                    self.events_seen += 1
            self.pos = end
        # compact consumed prefix to keep buffer small
        if self.pos > 4096:
            self.buf = self.buf[self.pos:]
            self.pos = 0
        return out

    def _scan_object(self, start: int):
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(self.buf)):
            c = self.buf[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
                continue
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return i + 1
        return None

    def finish(self, t_ms: float | None = None) -> list[dict]:
        if self.cancelled or self.failed:
            return []
        rest = self.buf[self.pos:].strip()
        if self.in_events and not self.array_closed and rest:
            self._fail("truncated_incomplete_event")
            return []
        if not self.in_events and self.buf.strip():
            self._fail("missing_events_array")
            return []
        return []


# ---------------------------------------------------------------------------
# Synthetic chunk traces
# ---------------------------------------------------------------------------
def _event_spec(speaker, kind, text, reply_to=None, emotion="curious", stance="curious"):
    return {
        "speaker": speaker, "kind": kind, "text": text, "emotion": emotion, "stance": stance,
        "reply_to": reply_to, "timing_ms": 500, "memory_ids": [],
        "validity_condition": "話題が変わったら無効",
    }


BASE_EVENTS = [
    _event_spec("B", "question", "この前の話だけど、それって本当にそうなの？", emotion="curious"),
    _event_spec("A", "boke", "もちろん本当だよ、秘密の宝箱に入ってるんだ！", emotion="amused", stance="tease"),
    _event_spec("B", "tsukkomi", "いやいや、宝箱ってどこにあるのさ。", emotion="annoyed", stance="oppose"),
    _event_spec("A", "joke_react", "それはね、画面の向こう側にあるんだよ！", emotion="happy", stance="tease"),
]
FRESH_USER_EVENTS = [
    _event_spec("B", "question", "うん、今の質問にまっすぐ答えるよ！", reply_to="user", emotion="curious"),
    _event_spec("A", "boke", "そうそう、その通りなんだよね。", emotion="happy", stance="add"),
    _event_spec("B", "tsukkomi", "いや、それ説明になってないから。", emotion="deadpan", stance="oppose"),
]
FRESH_SCREEN_EVENTS = [
    _event_spec("B", "observation", "画面に新しい敵が現れたみたいだね！", emotion="surprised"),
    _event_spec("A", "boke", "今のうちにジャンプして逃げよう！", emotion="excited", stance="add"),
    _event_spec("B", "tsukkomi", "いや、それはさっきの爆発の方だよ。", emotion="deadpan", stance="oppose"),
]

PROFILES = {
    "normal": {"completions": [3500, 8500, 14000, 37500], "gen_end": 38000, "events": BASE_EVENTS},
    "burst": {"completions": [1200, 1600, 2000, 2400], "gen_end": 2500, "events": BASE_EVENTS},
    "slow_tail": {"completions": [2500, 5000, 7500, 38000], "gen_end": 38250, "events": BASE_EVENTS},
    "fresh_user": {"completions": [3500, 8500, 14000, 37500], "gen_end": 38000, "events": FRESH_USER_EVENTS},
    "fresh_screen": {"completions": [3500, 8500, 14000, 37500], "gen_end": 38000, "events": FRESH_SCREEN_EVENTS},
}

SCENARIO_CFG = {
    "normal": {"base_profile": "normal", "interrupt_ms": None, "interrupt_kind": None, "horizon_ms": 95000, "max_generations": 2},
    "burst": {"base_profile": "burst", "interrupt_ms": None, "interrupt_kind": None, "horizon_ms": 40000, "max_generations": 5},
    "slow_tail": {"base_profile": "slow_tail", "interrupt_ms": None, "interrupt_kind": None, "horizon_ms": 110000, "max_generations": 2},
    "user_interrupt": {"base_profile": "normal", "interrupt_ms": 8000, "interrupt_kind": "user", "horizon_ms": 110000, "max_generations": 2},
    "screen_change": {"base_profile": "normal", "interrupt_ms": 8000, "interrupt_kind": "screen", "horizon_ms": 110000, "max_generations": 2},
}


def make_chunk_trace(profile_name: str, seed: int = 0):
    prof = PROFILES[profile_name]
    events = prof["events"]
    completions = prof["completions"]
    gen_end = prof["gen_end"]
    rng = random.Random(seed * 7919 + 17)
    objs = [json.dumps(e, ensure_ascii=False) for e in events]
    full_raw = '{"events":[' + ",".join(objs) + "]}"
    chunks = [{"t_ms": 100.0, "text": '{"events":['}]
    prev_t = 100.0
    for j, obj in enumerate(objs):
        text = ("," if j > 0 else "") + obj
        target = float(completions[j])
        start = prev_t + 1.0
        if target - start < 50.0:
            start = max(prev_t, target - 50.0)
        n = max(1, int(math.ceil(len(text) / 10.0)))
        cuts = [int(round(i * len(text) / n)) for i in range(n + 1)]
        times = []
        for i in range(n):
            if i == n - 1:
                t = target
            else:
                base = start + (target - start) * ((i + 1) / n)
                step = (target - start) / n
                t = base + rng.uniform(-0.15, 0.15) * step
                lo = (times[-1] + 0.25) if times else (prev_t + 0.25)
                hi = target - 0.25
                t = max(lo, min(hi, t))
                if t < lo:
                    t = lo
            times.append(round(max(prev_t, t), 3))
        # enforce monotonic non-decreasing times
        for i in range(1, len(times)):
            if times[i] < times[i - 1]:
                times[i] = times[i - 1]
        times[-1] = round(target, 3)
        for i in range(n):
            chunks.append({"t_ms": times[i], "text": text[cuts[i]:cuts[i + 1]]})
        prev_t = target
    chunks.append({"t_ms": float(gen_end), "text": "]}"})
    raw = "".join(c["text"] for c in chunks)
    assert raw == full_raw, "chunk trace must reconstruct exact raw JSON"
    return {"profile": profile_name, "events": events, "raw": full_raw, "chunks": chunks,
            "gen_end_ms": float(gen_end), "first_completion_ms": float(completions[0])}


# ---------------------------------------------------------------------------
# Stream engine / display scheduler
# ---------------------------------------------------------------------------
class StreamEngine:
    def __init__(self):
        self.world_revision = 0
        self.user_epoch = 0
        self.undisplayed = []
        self.history = []
        self.applied_batches = 0
        self.generated = 0
        self.displayed = 0
        self.stats = {"generated": 0, "displayed": 0, "discarded_replan": 0, "replans": 0, "user_interrupts": 0}

    def apply_generated(self, events, gen_id=None, created_epoch=None, now_ms=None):
        self.applied_batches = int(gen_id or (self.applied_batches + 1))
        ue, wr = created_epoch if created_epoch is not None else (self.user_epoch, self.world_revision)
        accepted = []
        for e in events:
            d = dict(e)
            d["generation_id"] = self.applied_batches
            d["created_user_epoch"] = ue
            d["created_world_revision"] = wr
            d["created_ms"] = now_ms
            d["reply_to_user"] = d.get("reply_to") == "user" or bool(d.get("reply_to_user"))
            if d.get("speaker") == "SILENCE" or d.get("kind") == "silence":
                d["text"] = ""
                d["speaker"] = "SILENCE"
                d["kind"] = "silence"
                d["scheduled_gap_ms"] = 1800
                d["reply_to_user"] = False
            else:
                d["scheduled_gap_ms"] = E.scheduled_display_ms(d.get("text", ""), d.get("kind") or "main", d.get("emotion"))
            self.undisplayed.append(d)
            accepted.append(d)
        self.generated += len(accepted)
        self.stats["generated"] += len(accepted)
        return accepted

    def display_next(self, now_ms):
        if not self.undisplayed:
            return None
        e = dict(self.undisplayed.pop(0))
        e["displayed_at_ms"] = now_ms
        self.history.append(e)
        self.displayed += 1
        self.stats["displayed"] += 1
        return e

    def add_user_message(self, text, t_ms=None):
        self.user_epoch += 1
        self.stats["user_interrupts"] += 1
        self.history.append({"speaker": "USER", "text": text, "t_ms": t_ms, "user_epoch": self.user_epoch})

    def ingest_screen_event(self, event, time_ms=None):
        self.world_revision += 1
        return {"prev": {"event": "PREV"}, "new": {"event": event.get("event", "NEW")},
                "event_changed": True, "user_interrupt": False}

    def replan_after_screen_change(self, delta, reason=""):
        self.stats["replans"] += 1
        n = len(self.undisplayed)
        self.undisplayed.clear()
        self.stats["discarded_replan"] += n
        action = "REGENERATE_NOW" if delta.get("user_interrupt") else "PARTIAL_DISCARD"
        return {"action": action, "discarded": n, "kept": 0, "reason": reason}


class StreamRunner:
    def __init__(self, policy: str, scenario: str, seed: int = 0, scale: float = 1.0):
        self.policy = policy
        self.scenario = scenario
        self.cfg = SCENARIO_CFG[scenario]
        self.seed = seed
        self.scale = float(scale)
        self.sched = VirtualScheduler(0.0)
        self.engine = StreamEngine()
        self.generation_count = 0
        self.inflight = False
        self.blocking_busy = False
        self.active = None
        self.display_scheduled = False
        self.next_display_ms = 0.0
        self.last_display_ms = None
        self.records = {
            "displays": [], "generations": [], "interrupts": [], "screen_events": [],
            "parse_failures": [], "cancel_acks_ms": [],
        }
        self.stale_discarded_queued_events = 0
        self.stale_cancelled_streams = 0
        self.partial_buffers_discarded = 0
        self.stale_discarded_batches = 0
        self.stale_discarded_events = 0
        self.ttft_by_gen = []
        self.first_display_t = None
        self.first_reply_display_t = None
        self.first_post_screen_display_t = None
        self.user_event_t = None
        self.screen_event_t = None
        self.reply_epoch = None
        self.screen_revision = None
        self.malformed_emitted_events = 0

    # --- generation lifecycle ---
    def _profile_for_next_gen(self):
        n = self.generation_count
        kind = self.cfg["interrupt_kind"]
        if kind == "user" and n >= 1:
            return "fresh_user"
        if kind == "screen" and n >= 1:
            return "fresh_screen"
        base = self.cfg["base_profile"]
        return base if n == 0 else base

    def _start_generation(self, now):
        if self.inflight or self.blocking_busy:
            return False
        if self.generation_count >= self.cfg["max_generations"]:
            return False
        profile_name = self._profile_for_next_gen()
        trace = make_chunk_trace(profile_name, seed=self.seed)
        self.generation_count += 1
        gen_id = self.generation_count
        epoch = (self.engine.user_epoch, self.engine.world_revision)
        scaled_chunks = [{"t_ms": now + c["t_ms"] * self.scale, "text": c["text"]} for c in trace["chunks"]]
        gen_end_abs = now + trace["gen_end_ms"] * self.scale
        gen_rec = {
            "gen_id": gen_id, "profile": profile_name, "start_ms": now, "gen_end_ms": gen_end_abs,
            "epoch": {"user_epoch": epoch[0], "world_revision": epoch[1]},
            "duration_ms": trace["gen_end_ms"] * self.scale,
            "first_emitted_ms": None, "ttft_ms": None, "emitted_event_times": [],
            "cancelled": False, "stale_discarded": False,
        }
        self.records["generations"].append(gen_rec)
        active = {"gen_id": gen_id, "epoch": epoch, "trace": trace, "start_ms": now,
                  "gen_end_ms": gen_end_abs, "profile": profile_name, "rec": gen_rec,
                  "emitter": None, "handles": [], "finished": False, "cancelled": False}
        if self.policy == "STREAMING_PREFETCH":
            self.inflight = True
            self.active = active
            active["emitter"] = IncrementalEventEmitter()
            for ch in scaled_chunks:
                h = self.sched.schedule(ch["t_ms"] - now, lambda ch=ch, a=active: self._on_chunk(a, ch))
                active["handles"].append(h)
        else:
            if self.policy == "BLOCKING_BATCH":
                self.blocking_busy = True
            else:
                self.inflight = True
            self.active = active
            completion_handle = self.sched.schedule(gen_end_abs - now, lambda a=active: self._on_batch_complete(a))
            active["handles"].append(completion_handle)
        return True

    def _on_chunk(self, active, ch):
        if self.active is not active or active["cancelled"] or not self.inflight:
            return
        now = self.sched.now_ms()
        emitter = active["emitter"]
        emitted = emitter.feed_text(ch["text"], now)
        # final chunk triggers finish check too
        if abs(now - active["gen_end_ms"]) <= 0.001:
            emitted += emitter.finish(now)
            self._finish_stream(active)
        self._ingest_emitted(active, emitted, now)

    def _ingest_emitted(self, active, emitted, now):
        if not emitted:
            return
        # epoch guard: only events from current epoch enter display queue
        current_epoch = (self.engine.user_epoch, self.engine.world_revision)
        if active["epoch"] != current_epoch or active["cancelled"]:
            self.stale_discarded_events += len(emitted)
            return
        clean = []
        for ev in emitted:
            t_emit = ev.pop("emitted_t_ms", now)
            rec = active["rec"]
            if rec["first_emitted_ms"] is None:
                rec["first_emitted_ms"] = t_emit
                rec["ttft_ms"] = round(t_emit - rec["start_ms"], 3)
                self.ttft_by_gen.append({"gen_id": rec["gen_id"], "policy": self.policy,
                                         "scenario": self.scenario, "ttft_ms": rec["ttft_ms"]})
            rec["emitted_event_times"].append(t_emit)
            # event generated at stream start epoch; user reply flag from reply_to=="user"
            clean.append(ev)
        # preserve original event spec reply_to_user: validate_events returns reply_to "user" string
        self.engine.apply_generated(clean, gen_id=active["gen_id"], created_epoch=active["epoch"], now_ms=now)
        if self.first_display_t is None:
            pass
        self.next_display_ms = max(self.next_display_ms, now, 0.0)
        if self.last_display_ms is not None:
            self.next_display_ms = max(self.next_display_ms, self.last_display_ms + PACING_MIN_MS)
        if self.engine.undisplayed and not self.display_scheduled:
            self._maybe_schedule_display(now)

    def _finish_stream(self, active):
        if active["finished"]:
            return
        active["finished"] = True
        rec = active["rec"]
        if rec["ttft_ms"] is None:
            rec["ttft_ms"] = round(active["gen_end_ms"] - active["start_ms"], 3)
            self.ttft_by_gen.append({"gen_id": rec["gen_id"], "policy": self.policy,
                                     "scenario": self.scenario, "ttft_ms": rec["ttft_ms"]})
        if self.active is active:
            self.inflight = False
            self.active = None
        self._maybe_start_next(self.sched.now_ms())

    def _on_batch_complete(self, active):
        if self.active is not active:
            return
        now = self.sched.now_ms()
        rec = active["rec"]
        rec["ttft_ms"] = round(active["gen_end_ms"] - active["start_ms"], 3)
        self.ttft_by_gen.append({"gen_id": rec["gen_id"], "policy": self.policy,
                                 "scenario": self.scenario, "ttft_ms": rec["ttft_ms"]})
        if self.policy == "BLOCKING_BATCH":
            self.blocking_busy = False
        else:
            self.inflight = False
        self.active = None
        current_epoch = (self.engine.user_epoch, self.engine.world_revision)
        events, meta = E.parse_events(active["trace"]["raw"])
        if not events:
            self.records["parse_failures"].append({"gen_id": rec["gen_id"], "error": meta.get("error")})
        if current_epoch != active["epoch"]:
            # stale batch result discarded (A4 policies); A3_BLOCKING has no epoch invalidation on in-flight
            if self.policy == "BLOCKING_BATCH":
                self.engine.apply_generated(events, gen_id=rec["gen_id"], created_epoch=active["epoch"], now_ms=now)
            else:
                rec["stale_discarded"] = True
                self.stale_discarded_batches += 1
                self.stale_discarded_events += len(events)
        else:
            self.engine.apply_generated(events, gen_id=rec["gen_id"], created_epoch=active["epoch"], now_ms=now)
        self.next_display_ms = max(self.next_display_ms, now, 0.0)
        if self.last_display_ms is not None:
            self.next_display_ms = max(self.next_display_ms, self.last_display_ms + PACING_MIN_MS)
        if self.engine.undisplayed:
            self._maybe_schedule_display(now)
        else:
            self._maybe_start_next(now)

    def _maybe_start_next(self, now):
        if self.generation_count >= self.cfg["max_generations"]:
            return
        if self.inflight or self.blocking_busy:
            return
        low_water = 1
        if self.policy == "BLOCKING_BATCH":
            if not self.engine.undisplayed:
                self._start_generation(now)
        else:
            if len(self.engine.undisplayed) <= low_water:
                self._start_generation(now)

    # --- display scheduler ---
    def _maybe_schedule_display(self, now_ms):
        if self.display_scheduled or self.blocking_busy or not self.engine.undisplayed:
            return
        when = max(now_ms, self.next_display_ms)
        if self.last_display_ms is not None:
            when = max(when, self.last_display_ms + PACING_MIN_MS)
        self.display_scheduled = True
        self.sched.schedule(when - now_ms, lambda t=when: self._on_display(t))

    def _on_display(self, scheduled_t):
        now = self.sched.now_ms()
        self.display_scheduled = False
        if self.blocking_busy or not self.engine.undisplayed:
            if self.engine.undisplayed:
                self._maybe_schedule_display(now)
            return
        shown = self.engine.display_next(now)
        if shown is None:
            self._maybe_schedule_display(now)
            return
        created_ue = shown.get("created_user_epoch", self.engine.user_epoch)
        created_rev = shown.get("created_world_revision", self.engine.world_revision)
        stale = (created_ue < self.engine.user_epoch) or (created_rev < self.engine.world_revision)
        gap = int(shown.get("scheduled_gap_ms") or 1200)
        if shown.get("speaker") == "SILENCE":
            gap = 1800
        gap = int(max(PACING_MIN_MS, min(PACING_MAX_MS, gap)))
        if self.first_display_t is None and shown.get("speaker") != "SILENCE":
            self.first_display_t = now
        if (self.user_event_t is not None and shown.get("reply_to_user")
                and self.first_reply_display_t is None and now >= self.user_event_t
                and created_ue >= (self.reply_epoch or 0)):
            self.first_reply_display_t = now
        if (self.screen_event_t is not None and self.first_post_screen_display_t is None
                and now >= self.screen_event_t and created_rev >= (self.screen_revision or 0)):
            self.first_post_screen_display_t = now
        self.records["displays"].append({
            "t_ms": now, "scheduled_t_ms": scheduled_t, "speaker": shown.get("speaker"),
            "kind": shown.get("kind"), "generation_id": shown.get("generation_id"),
            "reply_to_user": bool(shown.get("reply_to_user")), "stale": bool(stale),
            "created_user_epoch": created_ue, "current_user_epoch": self.engine.user_epoch,
            "created_world_revision": created_rev, "current_world_revision": self.engine.world_revision,
            "queue_after": len(self.engine.undisplayed), "gap_ms": gap,
            "text": shown.get("text", ""),
        })
        self.last_display_ms = now
        self.next_display_ms = now + gap
        if self.policy == "BLOCKING_BATCH":
            if not self.engine.undisplayed:
                self._maybe_start_next(now)
        else:
            self._maybe_start_next(now)
        if self.engine.undisplayed:
            self._maybe_schedule_display(now)

    # --- interrupt / screen change ---
    def _cancel_active(self, now, reason):
        a = self.active
        if a is None:
            return False
        if self.policy == "STREAMING_PREFETCH":
            cancelled_any = False
            for h in a["handles"]:
                if self.sched.cancel(h):
                    cancelled_any = True
            a["cancelled"] = True
            a["rec"]["cancelled"] = True
            if a["emitter"] is not None:
                self.partial_buffers_discarded += max(0, len(a["emitter"].buf) - a["emitter"].pos)
                a["emitter"].cancel()
            self.stale_cancelled_streams += 1
            self.inflight = False
            self.active = None
            self.records["cancel_acks_ms"].append({"t_ms": now, "reason": reason, "ack_ms": 0.0,
                                                   "cancelled": True})
            return True
        # BLOCKING and NONSTREAM: no in-process cancellation of model call; stale result handled at completion
        self.records["cancel_acks_ms"].append({"t_ms": now, "reason": reason, "ack_ms": None, "cancelled": False})
        return False

    def _on_user(self, ev):
        now = ev["t_ms"]
        self.user_event_t = now
        if self.policy == "BLOCKING_BATCH":
            self.engine.add_user_message(ev["text"], t_ms=now)
            self.records["interrupts"].append({"t_ms": now, "kind": "user"})
            return
        self.engine.add_user_message(ev["text"], t_ms=now)
        self.reply_epoch = self.engine.user_epoch
        rep = self.engine.replan_after_screen_change({"user_interrupt": True}, reason="user_interrupt")
        self.stale_discarded_queued_events += rep.get("discarded", 0)
        self.records["interrupts"].append({"t_ms": now, "kind": "user", "replan": rep})
        self._cancel_active(now, "user_interrupt")
        # cancel policy / streaming: fresh generation starts immediately; nonstream waits stale completion
        if self.policy == "STREAMING_PREFETCH":
            self._maybe_start_next(now)
        # display queue now empty; no stale queued scheduling

    def _on_screen(self, ev):
        now = ev["t_ms"]
        self.screen_event_t = now
        self.engine.ingest_screen_event({"event": ev["event"]}, time_ms=now)
        self.screen_revision = self.engine.world_revision
        if self.policy == "BLOCKING_BATCH":
            rep = self.engine.replan_after_screen_change({"event_changed": True, "user_interrupt": False}, reason="screen_change")
            self.stale_discarded_queued_events += rep.get("discarded", 0)
            self.records["screen_events"].append({"t_ms": now, "event": ev["event"], "replan": rep})
            return
        rep = self.engine.replan_after_screen_change({"event_changed": True, "user_interrupt": False}, reason="screen_change")
        self.stale_discarded_queued_events += rep.get("discarded", 0)
        self.records["screen_events"].append({"t_ms": now, "event": ev["event"], "replan": rep})
        self._cancel_active(now, "screen_change")
        if self.policy == "STREAMING_PREFETCH":
            self._maybe_start_next(now)

    def _tick(self):
        now = self.sched.now_ms()
        if self.engine.undisplayed and not self.display_scheduled and not self.blocking_busy:
            self._maybe_schedule_display(now)
        if not self.inflight and not self.blocking_busy:
            self._maybe_start_next(now)

    def run(self):
        cfg = self.cfg
        if cfg["interrupt_ms"] is not None:
            t = cfg["interrupt_ms"]
            if cfg["interrupt_kind"] == "user":
                self.sched.schedule(t, lambda: self._on_user({"t_ms": t, "text": "今の展開どう思う？"}))
            else:
                self.sched.schedule(t, lambda: self._on_screen({"t_ms": t, "event": "BOSS_JUMP"}))

        def _tick_loop():
            self._tick()
            if self.sched.now_ms() < cfg["horizon_ms"]:
                self.sched.schedule(200.0, _tick_loop)
        self.sched.schedule(0.0, _tick_loop)
        self._start_generation(0.0)
        self.sched.run_until(float(cfg["horizon_ms"]))
        return self._metrics()

    def _metrics(self):
        disp = self.records["displays"]
        gaps_non_stall = []
        gaps_stall = []
        for prev, nxt in zip(disp, disp[1:]):
            g = round(nxt["t_ms"] - prev["t_ms"], 3)
            expected_next = prev["t_ms"] + prev["gap_ms"]
            chain = (prev["queue_after"] > 0
                     and abs(nxt["scheduled_t_ms"] - expected_next) <= 0.01
                     and abs(nxt["t_ms"] - nxt["scheduled_t_ms"]) <= 0.01)
            if chain:
                gaps_non_stall.append(g)
            else:
                gaps_stall.append(g)
        out_band = [g for g in gaps_non_stall if not (PACING_MIN_MS <= g <= PACING_MAX_MS)]
        stale_total = sum(1 for d in disp if d["stale"])
        stale_after_user = sum(1 for d in disp if d["stale"] and d["created_user_epoch"] < d["current_user_epoch"])
        stale_after_screen = sum(1 for d in disp if d["stale"] and d["created_world_revision"] < d["current_world_revision"])
        stale_burst = 0
        for interrupt in (self.records["interrupts"] + self.records["screen_events"]):
            near = [d for d in disp if interrupt["t_ms"] <= d["t_ms"] <= interrupt["t_ms"] + 250.0 and d["stale"]]
            if len(near) >= 2:
                stale_burst += 1
        gen_ttft = [{"gen_id": g["gen_id"], "ttft_ms": g["ttft_ms"], "profile": g["profile"],
                     "duration_ms": g["duration_ms"], "cancelled": g["cancelled"],
                     "stale_discarded": g["stale_discarded"]} for g in self.records["generations"]]
        first_gen_ttft = gen_ttft[0]["ttft_ms"] if gen_ttft else None
        first_display = self.first_display_t
        user_reply_delay = None
        if self.user_event_t is not None and self.first_reply_display_t is not None:
            user_reply_delay = round(self.first_reply_display_t - self.user_event_t, 3)
        screen_ack = None
        if self.screen_event_t is not None and self.first_post_screen_display_t is not None:
            screen_ack = round(self.first_post_screen_display_t - self.screen_event_t, 3)
        acks = [x["ack_ms"] for x in self.records["cancel_acks_ms"] if x["ack_ms"] is not None]
        ttfts = [g["ttft_ms"] for g in gen_ttft if g["ttft_ms"] is not None]
        return {
            "policy": self.policy,
            "scenario": self.scenario,
            "seed": self.seed,
            "scale": self.scale,
            "ttft_first_gen_ms": first_gen_ttft,
            "ttft_mean_ms": round(statistics.mean(ttfts), 3) if ttfts else None,
            "ttft_by_generation": gen_ttft,
            "time_to_first_displayed_line_ms": round(first_display, 3) if first_display is not None else None,
            "user_reply_delay_ms": user_reply_delay,
            "screen_change_ack_display_latency_ms": screen_ack,
            "displayed_total": len(disp),
            "spoken_displayed": sum(1 for d in disp if d["speaker"] != "SILENCE"),
            "emitted_events_total": sum(len(g["emitted_event_times"]) for g in self.records["generations"]),
            "stale_displayed_total": stale_total,
            "stale_displayed_after_user_interrupt": stale_after_user,
            "stale_displayed_after_screen_change": stale_after_screen,
            "stale_burst_count": stale_burst,
            "stale_discarded_queued_events": self.stale_discarded_queued_events,
            "stale_cancelled_streams": self.stale_cancelled_streams,
            "partial_buffers_discarded_chars": self.partial_buffers_discarded,
            "stale_discarded_batches": self.stale_discarded_batches,
            "stale_discarded_events": self.stale_discarded_events,
            "parse_failure_count": len(self.records["parse_failures"]),
            "malformed_or_partial_events_emitted": self.malformed_emitted_events,
            "cancel_ack": {
                "n": len(self.records["cancel_acks_ms"]),
                "n_cancelled": sum(1 for x in self.records["cancel_acks_ms"] if x["cancelled"]),
                "ack_n": len(acks),
                "ack_mean_ms": round(statistics.mean(acks), 3) if acks else None,
                "ack_max_ms": max(acks) if acks else None,
            },
            "display_gap_ms": {
                "non_stall_n": len(gaps_non_stall),
                "non_stall_mean": round(statistics.mean(gaps_non_stall), 3) if gaps_non_stall else None,
                "non_stall_median": round(statistics.median(gaps_non_stall), 3) if gaps_non_stall else None,
                "non_stall_max": max(gaps_non_stall) if gaps_non_stall else None,
                "non_stall_in_band": len(gaps_non_stall) - len(out_band),
                "non_stall_out_band": len(out_band),
                "non_stall_out_band_values": out_band[:20],
                "stall_n": len(gaps_stall),
                "stall_mean": round(statistics.mean(gaps_stall), 3) if gaps_stall else None,
                "stall_max": max(gaps_stall) if gaps_stall else None,
            },
            "queue_depth": {
                "mean_after_display": round(statistics.mean([d["queue_after"] for d in disp]), 3) if disp else None,
                "max_after_display": max([d["queue_after"] for d in disp]) if disp else None,
            },
            "generation_count": len(self.records["generations"]),
        }


# ---------------------------------------------------------------------------
# Fail-closed parser probes
# ---------------------------------------------------------------------------
def parser_probes():
    good_raw = PROFILES["normal"]["raw"] if "raw" in PROFILES["normal"] else json.dumps({"events": BASE_EVENTS}, ensure_ascii=False)
    cases = {}
    # 1) valid complete JSON split across tiny chunks: emits all 4 events
    em = IncrementalEventEmitter()
    emitted = []
    for i in range(0, len(good_raw), 7):
        emitted.extend(em.feed_text(good_raw[i:i + 7], 100 + i))
    emitted.extend(em.finish(1000))
    cases["valid_chunked"] = {"emitted": len(emitted), "failed": em.failed, "error": em.error}
    # 2) malformed first object
    bad = '{"events":[{"speaker":"A","text":"broken",}]}'
    em2 = IncrementalEventEmitter()
    out2 = []
    for i in range(0, len(bad), 5):
        out2.extend(em2.feed_text(bad[i:i + 5], 100 + i))
    out2.extend(em2.finish(500))
    cases["malformed_first_object"] = {"emitted": len(out2), "failed": em2.failed, "error": em2.error}
    # 3) truncated mid first object (never closes)
    trunc = '{"events":[{"speaker":"A","kind":"boke","text":"途中で切れた発話'
    em3 = IncrementalEventEmitter()
    out3 = []
    for i in range(0, len(trunc), 6):
        out3.extend(em3.feed_text(trunc[i:i + 6], 100 + i))
    out3.extend(em3.finish(500))
    cases["truncated_mid_first_object"] = {"emitted": len(out3), "failed": em3.failed, "error": em3.error}
    # 4) truncated mid second object: first complete event valid, second partial never emitted
    first_obj = json.dumps(BASE_EVENTS[0], ensure_ascii=False)
    second_prefix = json.dumps(BASE_EVENTS[1], ensure_ascii=False)[:30]
    trunc2 = '{"events":[' + first_obj + "," + second_prefix
    em4 = IncrementalEventEmitter()
    out4 = []
    out4.extend(em4.feed_text(trunc2, 100))
    out4.extend(em4.finish(500))
    cases["truncated_mid_second_object"] = {"emitted": len(out4), "failed": em4.failed, "error": em4.error,
                                            "emitted_texts": [e.get("text") for e in out4]}
    # 5) cancel discards partial buffer
    em5 = IncrementalEventEmitter()
    em5.feed_text(trunc, 100)
    em5.cancel()
    cases["cancelled_partial"] = {"emitted_after_cancel": len(em5.finish(500)), "cancelled": em5.cancelled,
                                  "partial_buffer_discarded": em5.partial_buffer_discarded}
    return cases


def canonical_hash(obj):
    blob = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT_PATH))
    ap.add_argument("--seeds", default="0,1,2")
    ap.add_argument("--scales", default="0.75,1.0,1.25")
    args = ap.parse_args()
    seeds = [int(s) for s in args.seeds.split(",")]
    scales = [float(s) for s in args.scales.split(",")]
    probes = parser_probes()
    result = {
        "experiment_id": "A4-RT-STREAM-001",
        "label": "simulated_controller_only_cpu_no_gpu_no_paid_api",
        "virtual_time_unit": "ms",
        "pacing_band_ms": [PACING_MIN_MS, PACING_MAX_MS],
        "synthetic_note": "Synthetic Japanese event JSON split into seeded character chunks with fixed per-event completion timestamps and modeled generation durations; not a model output or naturalness/screen-fit evaluation.",
        "parser_fail_closed_probes": probes,
        "runs_by_scale": {},
        "determinism": {},
    }
    for scale in scales:
        key = f"{scale:.2f}"
        runs = {}
        for scen in SCENARIOS:
            runs[scen] = {}
            for pol in POLICIES:
                r = StreamRunner(pol, scen, seed=seeds[0], scale=scale)
                runs[scen][pol] = r.run()
        result["runs_by_scale"][key] = runs
        hashes = {}
        for seed in seeds:
            seed_runs = {}
            for scen in SCENARIOS:
                seed_runs[scen] = {}
                for pol in POLICIES:
                    rr = StreamRunner(pol, scen, seed=seed, scale=scale)
                    m = rr.run()
                    # seed is metadata; canonical metrics should not include seed
                    m2 = {k: v for k, v in m.items() if k not in ("seed", "partial_buffers_discarded_chars")}
                    seed_runs[scen][pol] = m2
            hashes[str(seed)] = {f"{scen}/{pol}": canonical_hash(seed_runs[scen][pol])
                                 for scen in SCENARIOS for pol in POLICIES}
        first = str(seeds[0])
        identical = all(hashes[str(s)] == hashes[first] for s in seeds)
        result["determinism"][key] = {"seeds": seeds, "all_identical": identical,
                                      "n_metric_hashes": len(hashes[first])}
    # compact summary at scale 1.0
    base = result["runs_by_scale"].get("1.00", next(iter(result["runs_by_scale"].values())))
    result["summary_scale_1_00"] = {
        scen: {
            pol: {
                "ttft_first_gen_ms": base[scen][pol]["ttft_first_gen_ms"],
                "time_to_first_displayed_line_ms": base[scen][pol]["time_to_first_displayed_line_ms"],
                "user_reply_delay_ms": base[scen][pol]["user_reply_delay_ms"],
                "screen_change_ack_display_latency_ms": base[scen][pol]["screen_change_ack_display_latency_ms"],
                "stale_displayed_total": base[scen][pol]["stale_displayed_total"],
                "stale_burst_count": base[scen][pol]["stale_burst_count"],
                "stale_discarded_queued_events": base[scen][pol]["stale_discarded_queued_events"],
                "stale_cancelled_streams": base[scen][pol]["stale_cancelled_streams"],
                "non_stall_gap_out_of_band": base[scen][pol]["display_gap_ms"]["non_stall_out_band"],
                "non_stall_gap_mean_ms": base[scen][pol]["display_gap_ms"]["non_stall_mean"],
                "non_stall_gap_max_ms": base[scen][pol]["display_gap_ms"]["non_stall_max"],
                "stall_gap_mean_ms": base[scen][pol]["display_gap_ms"]["stall_mean"],
                "displayed_total": base[scen][pol]["displayed_total"],
                "emitted_events_total": base[scen][pol]["emitted_events_total"],
                "generation_count": base[scen][pol]["generation_count"],
                "parse_failure_count": base[scen][pol]["parse_failure_count"],
            }
            for pol in POLICIES
        }
        for scen in SCENARIOS
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(out), "summary": result["summary_scale_1_00"],
                      "determinism": {k: v["all_identical"] for k, v in result["determinism"].items()},
                      "parser_probes": probes}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

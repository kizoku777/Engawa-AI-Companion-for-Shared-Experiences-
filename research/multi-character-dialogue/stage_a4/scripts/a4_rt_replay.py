#!/usr/bin/env python3
"""A4-RT-REPLAY-001: clock-injected deterministic CPU-only replay of A3 realtime timing trace.

Reads the recorded A3 realtime JSONL trace READ-ONLY with provenance checks, replays observed generation
durations and user/perception arrival times through:
  - A3_BLOCKING: single blocking generation when queue empty, no immediate user-interrupt replan.
  - A4_E2_PREFETCH: PrefetchController (virtual scheduler, epoch invalidation, no in-flight cancel).
  - A4_RT_IMMEDIATE_CANCEL_REPLAN: PrefetchController(cancel_inflight=True) cancels stale in-flight at interrupt/replan.

No GPU, no model, no paid API. All results are simulated/controller-only and use virtual time (ms).
"""
from __future__ import annotations
import argparse
import hashlib
import heapq
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
MCD = STAGE.parent
A3 = MCD / "stage_a3"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(A3 / "scripts"))
from a4_prefetch_controller import PrefetchController  # noqa: E402

TRACE_PATH = A3 / "data/realtime/realtime.jsonl"
METRICS_PATH = A3 / "results/realtime_metrics.json"
OUT_PATH = STAGE / "results/a4_rt_replay_results.json"

EXPECTED = {
    "generation_calls": 43,
    "generation_latency_s_mean": 38.28,
    "generation_latency_s_min": 28.4,
    "generation_latency_s_max": 42.81,
    "displayed_events": 90,
    "generated_accepted_events": 106,
    "user_interrupts": 14,
    "screen_events": 59,
}
PACING_MIN_MS = 250
PACING_MAX_MS = 3200
HORIZON_MS = 1820.99 * 1000.0


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_jsonl(path: Path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# ---------------------------------------------------------------------------
# Provenance check (read-only)
# ---------------------------------------------------------------------------
def check_provenance():
    rows = load_jsonl(TRACE_PATH)
    gens = [r for r in rows if r.get("kind") == "generation"]
    disp = [r for r in rows if r.get("kind") == "displayed"]
    users = [r for r in rows if r.get("kind") == "user_message"]
    perc = [r for r in rows if r.get("kind") == "perception"]
    lats = [float(g["generation_latency_s"]) for g in gens]
    observed = {
        "generation_calls": len(gens),
        "generation_latency_s_mean": round(statistics.mean(lats), 2),
        "generation_latency_s_min": round(min(lats), 2),
        "generation_latency_s_max": round(max(lats), 2),
        "displayed_events": len(disp),
        "generated_accepted_events": sum(int(g.get("n_accepted", 0)) for g in gens),
        "user_interrupts": len(users),
        "screen_events": len(perc),
    }
    mismatches = {k: {"expected": v, "observed": observed.get(k)} for k, v in EXPECTED.items() if observed.get(k) != v}
    if mismatches:
        raise RuntimeError(f"TRACE_PROVENANCE_MISMATCH: {mismatches}")
    metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    extra = {
        "recorded_generation_seconds_sum": round(sum(lats), 2),
        "metrics_generation_seconds_sum": metrics.get("generation_seconds_sum"),
        "recorded_last_row_t_wall_seconds": round(max(float(r["t_wall"]) for r in rows), 3),
        "metrics_observed_wall_seconds": metrics.get("observed_wall_seconds_from_log"),
        "wall_seconds_delta": round(float(metrics.get("observed_wall_seconds_from_log")) - max(float(r["t_wall"]) for r in rows), 3),
        "recorded_state_stats": metrics.get("state_stats_from_summary"),
    }
    if round(sum(lats), 2) != extra["metrics_generation_seconds_sum"]:
        raise RuntimeError("TRACE_PROVENANCE_MISMATCH: generation_seconds_sum")
    if abs(extra["wall_seconds_delta"]) > 0.5:
        raise RuntimeError("TRACE_PROVENANCE_MISMATCH: wall_seconds")
    provenance = {
        "trace_path": "stage_a3/data/realtime/realtime.jsonl",
        "trace_sha256": sha256_file(TRACE_PATH),
        "metrics_path": "stage_a3/results/realtime_metrics.json",
        "metrics_sha256": sha256_file(METRICS_PATH),
        "expected_counts": EXPECTED,
        "observed_counts": observed,
        "mismatches": mismatches,
        "extra_cross_checks": extra,
        "read_only": True,
    }
    return rows, provenance


# ---------------------------------------------------------------------------
# Virtual clock / scheduler
# ---------------------------------------------------------------------------
class _Handle:
    __slots__ = ("cancelled", "when_ms", "seq")

    def __init__(self, when_ms, seq):
        self.cancelled = False
        self.when_ms = when_ms
        self.seq = seq


class VirtualScheduler:
    def __init__(self, start_ms: float = 0.0):
        self._now = float(start_ms)
        self._heap = []
        self._seq = 0
        self.cancelled_count = 0

    def now_ms(self):
        return self._now

    def schedule(self, delay_ms: float, callback):
        when = self._now + max(0.0, float(delay_ms))
        self._seq += 1
        h = _Handle(when, self._seq)
        heapq.heappush(self._heap, (when, self._seq, h, callback))
        return h

    def cancel(self, handle):
        if handle is None or handle.cancelled:
            return False
        handle.cancelled = True
        self.cancelled_count += 1
        return True

    def run_until(self, end_ms: float):
        while self._heap:
            when, _seq, h, cb = self._heap[0]
            if when > end_ms:
                break
            heapq.heappop(self._heap)
            if when > self._now:
                self._now = when
            if h.cancelled:
                continue
            cb()


# ---------------------------------------------------------------------------
# Replay engine
# ---------------------------------------------------------------------------
class TraceEngine:
    """Minimal A3-like state engine for virtual-time timing replay (no model calls)."""

    def __init__(self):
        self.world_revision = 0
        self.user_epoch = 0
        self.undisplayed = []
        self.history = []
        self.latest_user = None
        self.pending_user = None
        self.current_reply_epoch = 0
        self.applied_batches = 0
        self.generated = 0
        self.displayed = 0
        self.discarded_by_replan = 0        # noqa: F841 (compat with controller expectations)
        self.stats = {"generated": 0, "displayed": 0, "rejected_duplicate": 0, "discarded_replan": 0,
                      "kept_replan": 0, "replans": 0, "user_interrupts": 0}

    def build_prompt(self, n):
        return f"replay prompt n={n} rev={self.world_revision} user_epoch={self.user_epoch}"

    def apply_generated(self, events, gen_id=None):
        self.applied_batches = int(gen_id or (self.applied_batches + 1))
        accepted = []
        for e in events:
            d = dict(e)
            d["generation_id"] = self.applied_batches
            d["world_revision"] = self.world_revision
            d["user_epoch"] = self.user_epoch
            d["created_user_epoch"] = d.get("_gen_start_user_epoch", self.user_epoch)
            d["created_world_revision"] = d.get("_gen_start_world_revision", self.world_revision)
            d["created_ms"] = self._now_provider() if self._now_provider else None
            if d.get("speaker") == "SILENCE" or d.get("kind") == "silence":
                d["text"] = ""
                d["speaker"] = "SILENCE"
                d["kind"] = "silence"
                d["scheduled_gap_ms"] = 1800
                d["reply_to_user"] = False
            self.undisplayed.append(d)
            accepted.append(d)
        self.generated += len(accepted)
        self.stats["generated"] += len(accepted)
        return accepted

    def display_next(self, now_ms):
        if not self.undisplayed:
            return None
        e = self.undisplayed.pop(0)
        e = dict(e)
        e["displayed_at_ms"] = now_ms
        self.history.append(e)
        self.displayed += 1
        self.stats["displayed"] += 1
        if e.get("reply_to_user") and self.latest_user is not None:
            self.latest_user["resolved"] = True
        return e

    def add_user_message(self, text, t_ms=None):
        self.user_epoch += 1
        self.latest_user = {"text": text, "t_ms": t_ms, "user_epoch": self.user_epoch, "resolved": False}
        self.history.append({"speaker": "USER", "text": text, "t_ms": t_ms, "user_epoch": self.user_epoch})
        self.stats["user_interrupts"] += 1

    def ingest_screen_event(self, event, time_ms=None):
        prev = {"event": "PREV"}
        self.world_revision += 1
        return {"prev": prev, "new": {"event": event.get("event", "NEW")}, "event_changed": True,
                "user_interrupt": False, "critical": False, "time_ms": time_ms}

    def replan_after_screen_change(self, delta, replan_model=None, reason=""):
        self.stats["replans"] += 1
        n = len(self.undisplayed)
        self.undisplayed.clear()
        self.stats["discarded_replan"] += n
        if delta.get("user_interrupt"):
            return {"action": "REGENERATE_NOW", "discarded": n, "kept": 0, "reason": reason or "user_interrupt"}
        # Fail-safe screen-change policy: queued pre-revision events are stale; discard all.
        return {"action": "PARTIAL_DISCARD", "discarded": n, "kept": 0, "reason": reason or "screen_change"}


# ---------------------------------------------------------------------------
# Trace parsing / scripted outputs
# ---------------------------------------------------------------------------
def build_trace_script(rows):
    gens = [r for r in rows if r.get("kind") == "generation"]
    disp = [r for r in rows if r.get("kind") == "displayed"]
    users = [r for r in rows if r.get("kind") == "user_message"]
    perc = [r for r in rows if r.get("kind") == "perception"]
    durations_ms = [round(float(g["generation_latency_s"]) * 1000.0, 3) for g in gens]
    by_gen = defaultdict(list)
    for d in disp:
        by_gen[int(d.get("generation_id") or 0)].append(d)
    outputs = {}
    for g in gens:
        call = int(g["call"])
        n_acc = int(g.get("n_accepted", 0))
        evs = []
        for d in by_gen.get(call, [])[:n_acc]:
            sp = d.get("speaker", "B")
            kd = d.get("turn_kind") or "reaction"
            gap = d.get("scheduled_gap_ms")
            if gap is None:
                gap = 1800 if sp == "SILENCE" else 1200
            evs.append({
                "speaker": sp,
                "kind": "silence" if sp == "SILENCE" else kd,
                "text": "" if sp == "SILENCE" else str(d.get("text", "")),
                "scheduled_gap_ms": int(gap),
                "model_timing_ms": d.get("model_timing_ms"),
                "reply_to_user": False,
                "reply_to": None,
            })
        idx = 0
        while len(evs) < n_acc:
            idx += 1
            evs.append({"speaker": "A" if idx % 2 else "B", "kind": "reaction",
                        "text": f"replay filler call={call} idx={idx}", "scheduled_gap_ms": 1200,
                        "model_timing_ms": None, "reply_to_user": False, "reply_to": None})
        outputs[call] = evs
    user_events = [{"t_ms": round(float(r["t_wall"]) * 1000.0, 3), "text": r.get("text", "")} for r in users]
    screen_events = [{"t_ms": round(float(r["t_wall"]) * 1000.0, 3),
                      "event": (r.get("perceived") or {}).get("event_guess", "SCREEN")} for r in perc]
    return {"durations_ms": durations_ms, "outputs": outputs, "num_calls": len(gens),
            "user_events": user_events, "screen_events": screen_events,
            "observed_displayed": [{"t_ms": round(float(d["t_wall"]) * 1000.0, 3),
                                    "generation_id": d.get("generation_id")} for d in disp]}


# ---------------------------------------------------------------------------
# Policy simulation
# ---------------------------------------------------------------------------
class ReplayRunner:
    def __init__(self, policy: str, script: dict, scale: float = 1.0):
        self.policy = policy
        self.script = script
        self.scale = float(scale)
        self.sched = VirtualScheduler(0.0)
        self.engine = TraceEngine()
        self.engine._now_provider = self.sched.now_ms
        self.calls_started = 0
        self.records = {
            "displays": [],
            "user_events": [],
            "screen_events": [],
            "generations_started": [],
            "generations_completed": [],
            "cancels": [],
        }
        self.blocking_busy = False
        self.next_display_ms = 0.0
        self.display_scheduled = False
        self.last_display_ms = None
        self.queue_nonempty_after_last_display = False
        self.stale_display_count = 0
        self.stale_burst_count = 0
        self.controller = None
        if policy == "A4_E2_PREFETCH":
            self.controller = PrefetchController(self.engine, self._gen, n_events=3, low_water=1,
                                                 retry_empty=1, async_mode=True, scheduler=self.sched,
                                                 latency_fn=self._latency, cancel_inflight=False)
        elif policy == "A4_RT_IMMEDIATE_CANCEL_REPLAN":
            self.controller = PrefetchController(self.engine, self._gen, n_events=3, low_water=1,
                                                 retry_empty=1, async_mode=True, scheduler=self.sched,
                                                 latency_fn=self._latency, cancel_inflight=True)
        elif policy != "A3_BLOCKING":
            raise ValueError(f"unknown policy {policy}")

    # --- scripted fake generation (outputs fixed at call start; visibility delayed by latency_fn) ---
    def _latency(self, prompt, n):
        return self._next_call()["duration_ms"]

    def _next_call(self):
        idx = self.calls_started
        self.calls_started += 1
        n = self.script["num_calls"]
        call = (idx % n) + 1
        dur = self.script["durations_ms"][idx % n] * self.scale
        return {"idx": idx, "call": call, "duration_ms": dur}

    def _gen(self, prompt, n):
        info = self._pending_call or self._next_call()
        self._pending_call = None
        call = info["call"]
        events = []
        pending_user = self.engine.latest_user is not None and not self.engine.latest_user.get("resolved")
        overlaid = False
        for e in self.script["outputs"].get(call, []):
            d = dict(e)
            d["reply_to_user"] = False
            d["reply_to"] = None
            if pending_user and not overlaid and d.get("speaker") != "SILENCE":
                d["reply_to_user"] = True
                d["reply_to"] = "user"
                d["text"] = "replay simulated user reply"
                overlaid = True
            events.append(d)
        return events

    # Note: controller calls latency_fn then generate_fn; keep call ordinal synchronized.
    def _latency(self, prompt, n):  # noqa: F811
        info = self._next_call()
        self._pending_call = info
        info_out = dict(info)
        start_t = self.sched.now_ms()
        self.records["generations_started"].append({"t_ms": start_t, "call_idx": info["idx"],
                                                     "call": info["call"], "duration_ms": info["duration_ms"],
                                                     "epoch": (self.engine.world_revision, self.engine.user_epoch)})
        return info_out["duration_ms"]

    def _gen(self, prompt, n):  # noqa: F811
        info = self._pending_call
        self._pending_call = None
        if info is None:
            info = self._next_call()
        call = info["call"]
        start_t = self.records["generations_started"][-1]["t_ms"] if self.records["generations_started"] else self.sched.now_ms()
        self.records["generations_completed"].append({"t_ms": start_t + info["duration_ms"], "call_idx": info["idx"],
                                                       "call": info["call"]})
        events = []
        pending_user = self.engine.latest_user is not None and not self.engine.latest_user.get("resolved")
        overlaid = False
        for e in self.script["outputs"].get(call, []):
            d = dict(e)
            d["reply_to_user"] = False
            d["reply_to"] = None
            if pending_user and not overlaid and d.get("speaker") != "SILENCE":
                d["reply_to_user"] = True
                d["reply_to"] = "user"
                d["text"] = "replay simulated user reply"
                overlaid = True
            events.append(d)
        return events

    # --- scheduling helpers ---
    def _maybe_schedule_display(self, now_ms):
        if self.display_scheduled:
            return
        if self.blocking_busy:
            return
        if not self.engine.undisplayed:
            return
        when = max(now_ms, self.next_display_ms)
        if self.last_display_ms is not None:
            when = max(when, self.last_display_ms + PACING_MIN_MS)
        self.display_scheduled = True
        self.sched.schedule(when - now_ms, lambda: self._on_display(when))

    def _on_display(self, scheduled_t):
        now = self.sched.now_ms()
        self.display_scheduled = False
        if self.blocking_busy or not self.engine.undisplayed:
            self._maybe_schedule_display(now)
            return
        queue_before = len(self.engine.undisplayed)
        if self.controller is not None:
            shown = self.controller.display_due(now)
        else:
            shown = self.engine.display_next(now)
        if shown is None:
            self._maybe_schedule_display(now)
            return
        # stale check
        created_ue = shown.get("created_user_epoch", self.engine.user_epoch)
        created_rev = shown.get("created_world_revision", self.engine.world_revision)
        stale = (created_ue < self.engine.user_epoch) or (created_rev < self.engine.world_revision)
        if stale:
            self.stale_display_count += 1
        gap_ms = shown.get("scheduled_gap_ms") or 1200
        if shown.get("speaker") == "SILENCE":
            gap_ms = 1800
        gap_clamped = int(max(PACING_MIN_MS, min(PACING_MAX_MS, gap_ms)))
        # non-stall if next event was already queued right after this display
        non_stall = len(self.engine.undisplayed) > 0
        self.records["displays"].append({
            "t_ms": now, "scheduled_t_ms": scheduled_t, "speaker": shown.get("speaker"),
            "kind": shown.get("kind"), "generation_id": shown.get("generation_id"),
            "reply_to_user": bool(shown.get("reply_to_user")), "stale": bool(stale),
            "created_user_epoch": created_ue, "current_user_epoch": self.engine.user_epoch,
            "created_world_revision": created_rev, "current_world_revision": self.engine.world_revision,
            "queue_before": queue_before, "queue_after": len(self.engine.undisplayed),
            "non_stall_next": non_stall, "gap_ms": gap_clamped,
            "model_timing_ms": shown.get("model_timing_ms"),
            "text": shown.get("text", ""),
        })
        self.last_display_ms = now
        self.next_display_ms = now + gap_clamped
        # trigger prefetch immediately if controller path (display_due already did) / blocking next gen
        if self.controller is None:
            if not self.engine.undisplayed:
                self._start_blocking_generation(now)
        else:
            self._controller_maybe_prefetch(now)
        if self.engine.undisplayed:
            self._maybe_schedule_display(now)

    def _controller_maybe_prefetch(self, now):
        if self.controller is None:
            return
        ctrl = self.controller
        with ctrl.lock:
            inflight = ctrl.inflight
            qlen = len(self.engine.undisplayed)
        if not inflight and qlen <= ctrl.low_water:
            ctrl.prefetch_blocking()

    def _start_blocking_generation(self, now):
        if self.blocking_busy or self.engine.undisplayed:
            return
        self.blocking_busy = True
        info = self._next_call()
        start = now
        self.records["generations_started"].append({"t_ms": start, "call_idx": info["idx"], "call": info["call"],
                                                     "duration_ms": info["duration_ms"],
                                                     "epoch": (self.engine.world_revision, self.engine.user_epoch)})
        self._pending_call = info
        start_user_epoch = self.engine.user_epoch
        start_world_revision = self.engine.world_revision
        events = self._gen(None, 3)
        for e in events:
            e["_gen_start_user_epoch"] = start_user_epoch
            e["_gen_start_world_revision"] = start_world_revision
        duration = info["duration_ms"]

        def _done():
            nonlocal busy
            self.blocking_busy = False
            self.records["generations_completed"].append({"t_ms": self.sched.now_ms(), "call_idx": info["idx"],
                                                           "call": info["call"]})
            # A3 blocking applies output even if world_revision/user epoch changed during generation.
            if events:
                self.engine.apply_generated(events, gen_id=self.engine.applied_batches + 1)
            self.next_display_ms = max(self.next_display_ms, self.sched.now_ms(), 0.0)
            if self.last_display_ms is not None:
                self.next_display_ms = max(self.next_display_ms, self.last_display_ms + PACING_MIN_MS)
            if self.engine.undisplayed:
                self._maybe_schedule_display(self.sched.now_ms())
            else:
                self._start_blocking_generation(self.sched.now_ms())

        busy = True
        self.sched.schedule(duration, _done)

    # --- external trace events ---
    def _on_user(self, ev):
        now = ev["t_ms"]
        self.records["user_events"].append({"t_ms": now, "text": ev["text"], "user_epoch_before": self.engine.user_epoch})
        if self.controller is not None:
            rep = self.controller.on_user_message(ev["text"], int(now))
            self.records["cancels"].append({"t_ms": now, "kind": "user_interrupt", "controller": True,
                                            "cancel_ack_ms": 0.0 if self.controller.cancel_inflight else None,
                                            "cancelled": bool(self.controller.cancel_inflight)})
            self.records["user_events"][-1]["replan"] = rep
            self._controller_maybe_prefetch(now)
        else:
            self.engine.add_user_message(ev["text"], t_ms=now)
            self.records["cancels"].append({"t_ms": now, "kind": "user_interrupt", "controller": False,
                                            "cancel_ack_ms": None, "cancelled": False})
            # A3 stored log had no immediate user-interrupt replan.
        # reset display timing minimally; queued events keep their current schedule
        if self.engine.undisplayed:
            self._maybe_schedule_display(now)

    def _on_screen(self, ev):
        now = ev["t_ms"]
        self.records["screen_events"].append({"t_ms": now, "event": ev["event"], "world_revision_before": self.engine.world_revision})
        if self.controller is not None:
            delta = self.controller.on_screen_event({"event": ev["event"]}, int(now))
            self.records["screen_events"][-1]["replan"] = delta.get("replan")
            self.records["cancels"].append({"t_ms": now, "kind": "screen_change", "controller": True,
                                            "cancel_ack_ms": 0.0 if self.controller.cancel_inflight else None,
                                            "cancelled": bool(self.controller.cancel_inflight)})
            self._controller_maybe_prefetch(now)
        else:
            self.engine.ingest_screen_event({"event": ev["event"]}, time_ms=int(now))
            rep = self.engine.replan_after_screen_change({"prev": {}, "new": {}, "event_changed": True, "user_interrupt": False},
                                                          reason="screen_change")
            self.records["screen_events"][-1]["replan"] = rep
            self.records["cancels"].append({"t_ms": now, "kind": "screen_change", "controller": False,
                                            "cancel_ack_ms": None, "cancelled": False})
            if self.engine.undisplayed:
                self._maybe_schedule_display(now)
        if not self.engine.undisplayed and not self.display_scheduled:
            self.display_scheduled = False

    def _on_tick(self):
        now = self.sched.now_ms()
        if self.controller is None:
            if not self.blocking_busy and not self.engine.undisplayed and not self.display_scheduled:
                self._start_blocking_generation(now)
        else:
            self._controller_maybe_prefetch(now)
            if self.engine.undisplayed and not self.display_scheduled:
                self._maybe_schedule_display(now)

    def run(self):
        # schedule external trace arrivals
        for ev in self.script["user_events"]:
            self.sched.schedule(ev["t_ms"], lambda e=ev: self._on_user(e))
        for ev in self.script["screen_events"]:
            self.sched.schedule(ev["t_ms"], lambda e=ev: self._on_screen(e))
        # periodic housekeeping every 200ms virtual time (mirrors A3 loop sleep 0.25s)
        def _tick():
            self._on_tick()
            if self.sched.now_ms() < HORIZON_MS:
                self.sched.schedule(200.0, _tick)
        self.sched.schedule(0.0, _tick)
        if self.controller is not None:
            self.controller.prefetch_blocking(force=True)
        else:
            self._start_blocking_generation(0.0)
        self.sched.run_until(HORIZON_MS)
        return self._metrics()

    def _metrics(self):
        disp = self.records["displays"]
        user_events = self.records["user_events"]
        gen_starts = self.records["generations_started"]
        # explicit user-reply latency per user event: first reply_to_user display created at/after user epoch
        per_user = []
        for u in user_events:
            ue = u["user_epoch_before"] + 1
            reply = next((d for d in disp if d["t_ms"] >= u["t_ms"] and d["reply_to_user"]
                          and d["created_user_epoch"] >= ue), None)
            lat = round(reply["t_ms"] - u["t_ms"], 3) if reply else None
            stale_before = 0
            stale_burst = 0
            if reply:
                pre = [d for d in disp if u["t_ms"] <= d["t_ms"] < reply["t_ms"]]
                # stale lines explicitly from pre-interrupt generation
                stale_before = sum(1 for d in pre if d["created_user_epoch"] < ue)
                stale_near = [d for d in pre if d["stale"] and d["t_ms"] <= u["t_ms"] + 250.0]
                stale_burst = 1 if len(stale_near) >= 2 else 0
            # latency from user interrupt to next fresh generation start (post-interrupt epoch)
            fresh_gen = next((g for g in gen_starts if g["t_ms"] >= u["t_ms"]
                              and g.get("epoch", (0, 0))[1] >= ue), None)
            fresh_start_lat = round(fresh_gen["t_ms"] - u["t_ms"], 3) if fresh_gen else None
            per_user.append({"t_ms": u["t_ms"], "reply_t_ms": reply["t_ms"] if reply else None,
                             "latency_ms": lat, "stale_lines_before_reply": stale_before,
                             "stale_burst": stale_burst, "replied": reply is not None,
                             "fresh_generation_start_latency_ms": fresh_start_lat})
        lats = [p["latency_ms"] for p in per_user if p["latency_ms"] is not None]
        fresh_starts = [p["fresh_generation_start_latency_ms"] for p in per_user
                        if p.get("fresh_generation_start_latency_ms") is not None]
        stale_counts = [p["stale_lines_before_reply"] for p in per_user]
        # stale display counts (any displayed item from superseded epoch)
        total_stale = sum(1 for d in disp if d["stale"])
        # stale burst: >=2 stale displays within 250ms after interrupt/revision event
        interrupt_times = sorted([u["t_ms"] for u in user_events] + [s["t_ms"] for s in self.records["screen_events"]])
        stale_burst_total = 0
        for it in interrupt_times:
            near = [d for d in disp if it <= d["t_ms"] <= it + 250.0 and d["stale"]]
            if len(near) >= 2:
                stale_burst_total += 1
        # display gaps: consecutive displays classified non-stall if next was queued after previous display
        gaps_non_stall = []
        gaps_stall = []
        for prev, nxt in zip(disp, disp[1:]):
            g = round(nxt["t_ms"] - prev["t_ms"], 3)
            expected_next = prev["t_ms"] + prev["gap_ms"]
            from_pacing_chain = (prev["queue_after"] > 0
                                 and abs(nxt["scheduled_t_ms"] - expected_next) <= 0.01
                                 and abs(nxt["t_ms"] - nxt["scheduled_t_ms"]) <= 0.01)
            if from_pacing_chain:
                gaps_non_stall.append(g)
            else:
                gaps_stall.append(g)
        in_band = sum(1 for g in gaps_non_stall if PACING_MIN_MS <= g <= PACING_MAX_MS)
        out_band = [g for g in gaps_non_stall if not (PACING_MIN_MS <= g <= PACING_MAX_MS)]
        # TTFT: non-streaming replay policies only make events available at generation completion.
        first_avail = []
        for g in gen_starts:
            first_avail.append(g["duration_ms"])
        # end-to-end user reply latency stats
        implicit = [p["latency_ms"] for p in per_user if p["latency_ms"] is None]
        # generation stats
        ctrl_stats = self.controller.stats if self.controller is not None else {
            "generation_calls": len(gen_starts), "applied_batches": self.engine.applied_batches,
            "applied_events": self.engine.generated, "stale_discarded_batches": 0, "stale_discarded_events": 0,
            "empty_failures": 0, "retries": 0, "user_interrupts": self.engine.stats["user_interrupts"],
            "screen_replans": self.engine.stats["replans"], "cancelled_batches": 0, "cancel_acks": 0,
            "cancel_ack_latencies_ms": []}
        # cancel ack latency stats
        acks = [x for x in ctrl_stats.get("cancel_ack_latencies_ms", []) if x is not None]
        # stale discarded events from controller stats; A3 doesn't discard user-stale
        metrics = {
            "policy": self.policy,
            "scale": self.scale,
            "displayed_total": len(disp),
            "spoken_displayed": sum(1 for d in disp if d["speaker"] != "SILENCE"),
            "generation_calls": len(gen_starts),
            "controller_stats": {k: v for k, v in ctrl_stats.items() if k != "cancel_ack_latencies_ms"},
            "stale_displayed_total": total_stale,
            "stale_displayed_after_user_interrupt": sum(1 for d in disp if d["stale"] and d["created_user_epoch"] < d["current_user_epoch"]),
            "stale_displayed_after_screen_change": sum(1 for d in disp if d["stale"] and d["created_world_revision"] < d["current_world_revision"]),
            "stale_burst_count": stale_burst_total,
            "user_interrupts": len(user_events),
            "screen_events": len(self.records["screen_events"]),
            "explicit_user_reply": {
                "n": len(lats), "n_unreplied": len(implicit),
                "mean_ms": round(statistics.mean(lats), 3) if lats else None,
                "median_ms": round(statistics.median(lats), 3) if lats else None,
                "max_ms": max(lats) if lats else None,
                "min_ms": min(lats) if lats else None,
            },
            "stale_lines_before_reply": {
                "n": len(stale_counts),
                "mean": round(statistics.mean(stale_counts), 3) if stale_counts else None,
                "max": max(stale_counts) if stale_counts else None,
                "total": sum(stale_counts),
            },
            "fresh_generation_start_latency": {
                "n": len(fresh_starts),
                "mean_ms": round(statistics.mean(fresh_starts), 3) if fresh_starts else None,
                "median_ms": round(statistics.median(fresh_starts), 3) if fresh_starts else None,
                "max_ms": max(fresh_starts) if fresh_starts else None,
            },
            "explicit_reply_phase_split": {
                "casual_before_600s": {
                    "n_replied": sum(1 for p in per_user if p["t_ms"] < 600000 and p["latency_ms"] is not None),
                    "mean_ms": (round(statistics.mean([p["latency_ms"] for p in per_user
                                                       if p["t_ms"] < 600000 and p["latency_ms"] is not None]), 3)
                                if any(p["t_ms"] < 600000 and p["latency_ms"] is not None for p in per_user) else None),
                },
                "game_from_600s": {
                    "n_replied": sum(1 for p in per_user if p["t_ms"] >= 600000 and p["latency_ms"] is not None),
                    "mean_ms": (round(statistics.mean([p["latency_ms"] for p in per_user
                                                       if p["t_ms"] >= 600000 and p["latency_ms"] is not None]), 3)
                                if any(p["t_ms"] >= 600000 and p["latency_ms"] is not None for p in per_user) else None),
                },
            },
            "per_user": per_user,
            "cancel_replan": {
                "events": len(self.records["cancels"]),
                "cancelled_events": sum(1 for c in self.records["cancels"] if c["cancelled"]),
                "cancel_ack_n": len(acks),
                "cancel_ack_mean_ms": round(statistics.mean(acks), 3) if acks else None,
                "cancel_ack_max_ms": max(acks) if acks else None,
            },
            "display_gap_ms": {
                "non_stall_n": len(gaps_non_stall),
                "non_stall_mean": round(statistics.mean(gaps_non_stall), 3) if gaps_non_stall else None,
                "non_stall_median": round(statistics.median(gaps_non_stall), 3) if gaps_non_stall else None,
                "non_stall_p95": (sorted(gaps_non_stall)[max(0, int(0.95 * (len(gaps_non_stall) - 1)))] if gaps_non_stall else None),
                "non_stall_max": max(gaps_non_stall) if gaps_non_stall else None,
                "non_stall_in_band": in_band,
                "non_stall_out_band": len(out_band),
                "non_stall_out_band_values": out_band[:20],
                "stall_n": len(gaps_stall),
                "stall_mean": round(statistics.mean(gaps_stall), 3) if gaps_stall else None,
                "stall_median": round(statistics.median(gaps_stall), 3) if gaps_stall else None,
                "stall_max": max(gaps_stall) if gaps_stall else None,
            },
            "queue_depth": {
                "mean_after_display": round(statistics.mean([d["queue_after"] for d in disp]), 3) if disp else None,
                "max_after_display": max([d["queue_after"] for d in disp]) if disp else None,
            },
            "generation_available_ms": {
                "mean_duration": round(statistics.mean(first_avail), 3) if first_avail else None,
            },
        }
        return metrics


def run_all(rows, scale=1.0):
    script = build_trace_script(rows)
    out = {}
    for policy in ("A3_BLOCKING", "A4_E2_PREFETCH", "A4_RT_IMMEDIATE_CANCEL_REPLAN"):
        runner = ReplayRunner(policy, script, scale=scale)
        out[policy] = runner.run()
    return out


def canonical_hash(obj):
    blob = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT_PATH))
    ap.add_argument("--seeds", default="0,1,2")
    ap.add_argument("--scales", default="0.75,1.0,1.25")
    args = ap.parse_args()
    rows, provenance = check_provenance()
    seeds = [int(s) for s in args.seeds.split(",")]
    scales = [float(s) for s in args.scales.split(",")]
    result = {
        "experiment_id": "A4-RT-REPLAY-001",
        "label": "simulated_controller_only_cpu_no_gpu_no_paid_api",
        "virtual_time_unit": "ms",
        "provenance": provenance,
        "pacing_band_ms": [PACING_MIN_MS, PACING_MAX_MS],
        "horizon_ms": HORIZON_MS,
        "note": "Fake engine replays observed A3 generation durations and user/perception arrival times. Semantic reply overlay assumes the first spoken event of the next fresh generation after an unresolved user message is reply_to_user=True (simulated semantics, not a model result).",
        "runs_by_scale": {},
        "determinism": {},
        "recorded_a3_user_diagnostics_reference": {
            "explicit_reply_latency_s": {"n": 9, "mean": 36.89, "median": 38.13, "max": 99.17},
            "stale_lines_before_reply": {"n": 14, "mean": 0.86, "max": 4},
        },
    }
    for scale in scales:
        runs = run_all(rows, scale=scale)
        key = f"{scale:.2f}"
        result["runs_by_scale"][key] = runs
        hashes = {}
        for seed in seeds:
            seed_runs = run_all(rows, scale=scale)
            hashes[str(seed)] = {p: canonical_hash(seed_runs[p]) for p in seed_runs}
        first_seed = str(seeds[0])
        identical = all(hashes[str(s)] == hashes[first_seed] for s in seeds)
        result["determinism"][key] = {"seeds": seeds, "hashes": hashes, "identical_across_seeds": identical}
    # summary compact table for scale 1.0
    base = result["runs_by_scale"].get("1.00", next(iter(result["runs_by_scale"].values())))
    result["summary_scale_1_00"] = {
        p: {
            "explicit_user_reply_mean_ms": base[p]["explicit_user_reply"]["mean_ms"],
            "explicit_user_reply_median_ms": base[p]["explicit_user_reply"]["median_ms"],
            "explicit_user_reply_max_ms": base[p]["explicit_user_reply"]["max_ms"],
            "explicit_user_reply_n": base[p]["explicit_user_reply"]["n"],
            "stale_displayed_total": base[p]["stale_displayed_total"],
            "stale_burst_count": base[p]["stale_burst_count"],
            "stale_lines_before_reply_mean": base[p]["stale_lines_before_reply"]["mean"],
            "stale_lines_before_reply_max": base[p]["stale_lines_before_reply"]["max"],
            "non_stall_gap_mean_ms": base[p]["display_gap_ms"]["non_stall_mean"],
            "non_stall_gap_p95_ms": base[p]["display_gap_ms"]["non_stall_p95"],
            "non_stall_gap_out_of_band": base[p]["display_gap_ms"]["non_stall_out_band"],
            "stall_gap_mean_ms": base[p]["display_gap_ms"]["stall_mean"],
            "stall_gap_median_ms": base[p]["display_gap_ms"]["stall_median"],
            "displayed_total": base[p]["displayed_total"],
            "generation_calls": base[p]["generation_calls"],
            "cancelled_batches": base[p]["controller_stats"].get("cancelled_batches"),
            "stale_discarded_batches": base[p]["controller_stats"].get("stale_discarded_batches"),
            "queue_depth_max": base[p]["queue_depth"]["max_after_display"],
        }
        for p in base
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(out), "summary": result["summary_scale_1_00"],
                      "determinism": {k: v["identical_across_seeds"] for k, v in result["determinism"].items()},
                      "provenance_sha256": provenance["trace_sha256"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

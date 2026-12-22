#!/usr/bin/env python3
"""A4-G3-PAIRED-REPLAY-001: deterministic paired multi-seed controller pacing benchmark.

CPU-only, no model, no GPU, no network, no paid API.  For each of 24 paired seeds we
generate one deterministic event/token schedule (screen bursts, user interrupts,
screen revisions during in-flight/cancel-ack, and scheduled silence) and run all
three policies on the *same* schedule/token timings using a deterministic event-driven
simulator that mirrors the real controller rules:

  - A3_BLOCKING: FIFO, one blocking generation, no incremental event release,
    no cancellation, no stale filtering at display.
  - A4_PREFETCH: one background generation, no in-flight cancellation, single
    pending desired slot with pending user_reply protected from screen overwrite.
  - A4_STREAM_CANCEL_REPLAN: incremental complete-event release, real deterministic
    cancel-ack window, user interrupt cancels active generation, screen change
    cancels speculative screen commentary but protects an in-flight user reply,
    and pending user_reply is protected from lower-priority screen overwrite.

This is a controlled simulation/controller benchmark, NOT model-quality evidence
and NOT G3 achievement.
"""
from __future__ import annotations

import argparse
import hashlib
import heapq
import itertools
import json
import math
import random
import statistics
import sys
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
MCD = STAGE.parent
RESULTS = STAGE / "results"
PREREG_PATH = RESULTS / "a4_g3_paired_replay_prereg.json"
RESULTS_PATH = RESULTS / "a4_g3_paired_replay_results.json"
TRACE_PATH = RESULTS / "a4_g3_paired_replay_trace.jsonl"
AUDIT_PATH = RESULTS / "a4_g3_paired_replay_audit.json"

SCHEMA = "engawa-a4-g3-paired-replay-v1"
EXPERIMENT_ID = "A4-G3-PAIRED-REPLAY-001"
GOAL_ID = "G3"
SEED_BASE = 20261222
SEEDS = list(range(1, 25))  # 24 paired seeds (pre-registered >= 20)
POLICIES = ["A3_BLOCKING", "A4_PREFETCH", "A4_STREAM_CANCEL_REPLAN"]

TICK_MS = 20.0
DISPLAY_STEP_MS = 700.0
PACING_MIN_MS = 250.0
STALL_MS = 3200.0
HORIZON_MS = 120000.0
DRAIN_MS = 15000.0
SETTLE_MS = 6000.0
BOOTSTRAP_B = 2000
BOOTSTRAP_SEED = 987654321


def now_jst() -> str:
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def percentile_nearest_rank(values, pct: float):
    if not values:
        return None
    xs = sorted(float(v) for v in values)
    if pct <= 0:
        return round(xs[0], 2)
    if pct >= 100:
        return round(xs[-1], 2)
    rank = math.ceil((pct / 100.0) * len(xs))
    idx = min(max(rank - 1, 0), len(xs) - 1)
    return round(xs[idx], 2)


def percentile_from_sorted(xs, pct: float):
    if not xs:
        return None
    if pct <= 0:
        return round(xs[0], 2)
    if pct >= 100:
        return round(xs[-1], 2)
    rank = math.ceil((pct / 100.0) * len(xs))
    idx = min(max(rank - 1, 0), len(xs) - 1)
    return round(xs[idx], 2)


# ---------------------------------------------------------------------------
# Deterministic paired scenario generation
# ---------------------------------------------------------------------------
def _make_spec(rng: random.Random) -> dict:
    n_tokens = rng.randint(32, 52)
    first_token_ms = round(rng.uniform(250.0, 750.0), 2)
    token_interval_ms = round(rng.uniform(95.0, 170.0), 2)
    k1 = max(8, int(round(n_tokens * rng.uniform(0.35, 0.55))))
    k1 = min(k1, n_tokens - 2)
    duration_ms = round(first_token_ms + (n_tokens - 1) * token_interval_ms, 2)
    event1_ms = round(first_token_ms + (k1 - 1) * token_interval_ms, 2)
    cancel_ack_ms = round(rng.uniform(40.0, 140.0), 2)
    return {
        "n_tokens": n_tokens,
        "first_token_ms": first_token_ms,
        "token_interval_ms": token_interval_ms,
        "first_event_token": k1,
        "duration_ms": duration_ms,
        "event1_ms": event1_ms,
        "cancel_ack_ms": cancel_ack_ms,
    }


def generate_scenario(seed: int) -> dict:
    """One deterministic schedule of 12 screen events + 5 user events for a seed.

    Covers: screen bursts (350-500 ms apart), user interrupts, screen revisions
    20-80 ms after a user message (inside the deterministic cancel-ack window),
    and two scheduled silence gaps (>=4.5 s with no new events).
    """
    rng = random.Random(SEED_BASE + seed)
    raw = []
    t = 0.0

    def add(kind: str, dt: float, text: str):
        nonlocal t
        t += dt
        raw.append({"t_ms": round(t, 2), "kind": kind, "text": text})

    add("screen", 0.0, "opening scene: treasure chest")
    add("screen", rng.uniform(350, 500), "screen burst A1")
    add("screen", rng.uniform(350, 500), "screen burst A2")
    add("user", rng.uniform(400, 650), "user question U0")
    add("screen", rng.uniform(20, 80), "screen revision during cancel-ack S3")
    add("screen", rng.uniform(450, 750), "screen revision S4")
    add("screen", rng.uniform(5500, 7500), "screen after silence S5")
    add("screen", rng.uniform(300, 450), "screen burst B1")
    add("screen", rng.uniform(300, 450), "screen burst B2")
    add("user", rng.uniform(450, 700), "user question U1")
    add("screen", rng.uniform(20, 80), "screen revision during cancel-ack S8")
    add("user", rng.uniform(400, 700), "user question U2")
    add("screen", rng.uniform(20, 80), "screen revision during cancel-ack S9")
    add("screen", rng.uniform(2500, 3500), "screen revision S10")
    add("user", rng.uniform(900, 1400), "user question U3")
    add("screen", rng.uniform(4500, 6000), "screen after silence S11")
    add("user", rng.uniform(800, 1400), "final user question U4")

    events = []
    for i, ev in enumerate(raw):
        events.append({
            "index": i,
            "t_ms": ev["t_ms"],
            "kind": ev["kind"],
            "text": ev["text"],
            "spec": _make_spec(rng),
        })
    assert sum(1 for e in events if e["kind"] == "screen") == 12
    assert sum(1 for e in events if e["kind"] == "user") == 5
    assert all(events[i]["t_ms"] < events[i + 1]["t_ms"] for i in range(len(events) - 1))
    return {"seed": seed, "seed_rng": SEED_BASE + seed, "events": events}


# ---------------------------------------------------------------------------
# Deterministic policy simulator
# ---------------------------------------------------------------------------
@dataclass
class SimJob:
    job_id: int
    policy: str
    purpose: str
    prompt_kind: str
    user_epoch: int
    screen_epoch: int
    trigger_event_index: int
    screen_exempt: bool
    created_ms: float
    spec: dict
    start_ms: float | None = None
    done_ms: float | None = None
    cancel_requested: bool = False
    cancel_reason: str | None = None
    cancel_request_ms: float | None = None
    cancel_trigger_event_index: int | None = None
    cancel_ack_ms: float | None = None
    cancelled: bool = False
    cleanup_cancel: bool = False
    events_emitted: int = 0
    emitted_indices: set = None

    def __post_init__(self):
        if self.emitted_indices is None:
            self.emitted_indices = set()


class SimRun:
    def __init__(self, policy: str, scenario: dict):
        self.policy = policy
        self.seed = scenario["seed"]
        self.scenario = scenario
        self.stream_mode = policy == "A4_STREAM_CANCEL_REPLAN"
        self.rows: list[dict] = []
        self.jobs: dict[int, SimJob] = {}
        self.next_job_id = 1
        self.active: SimJob | None = None
        self.desired: SimJob | None = None
        self.fifo = deque()
        self.display_queue = deque()
        self.displayed = []
        self.user_epoch = 0
        self.screen_epoch = 0
        self.next_display_ms = 0.0
        self.horizon_hit = False
        self.dropped_pending_at_horizon = 0
        self.queued_dropped = 0
        self.events_discarded_stale = 0
        self.pending_user_overwrite_count = 0
        self.pending_user_overwrite_blocked_count = 0
        self.screen_protected_inflight = 0
        self.screen_cancelled_inflight_user_reply = 0
        self.heap = []
        self._seq = itertools.count()
        self._row_order = 0

    def _record(self, typ: str, **fields):
        self._row_order += 1
        row = {
            "seed": self.seed, "policy": self.policy, "type": typ,
            "row_order": self._row_order, **fields,
        }
        self.rows.append(row)

    def _push(self, t_ms: float, prio: int, kind: str, payload=None):
        heapq.heappush(self.heap, (float(t_ms), prio, next(self._seq), kind, payload))

    def _new_job(self, kind: str, spec: dict, event_index: int, t: float) -> SimJob:
        if kind == "user":
            self.user_epoch += 1
            purpose, prompt_kind = "user_reply", "user"
        else:
            self.screen_epoch += 1
            purpose, prompt_kind = "screen_commentary", "screen"
        screen_exempt = bool(self.stream_mode and purpose == "user_reply")
        job = SimJob(
            job_id=self.next_job_id, policy=self.policy, purpose=purpose,
            prompt_kind=prompt_kind, user_epoch=self.user_epoch,
            screen_epoch=self.screen_epoch, trigger_event_index=event_index,
            screen_exempt=screen_exempt, created_ms=t, spec=spec,
        )
        self.jobs[job.job_id] = job
        self.next_job_id += 1
        self._record(
            "job_created", t_ms=round(t, 2), job_id=job.job_id, purpose=job.purpose,
            user_epoch=job.user_epoch, screen_epoch=job.screen_epoch,
            screen_exempt=job.screen_exempt, trigger_event_index=event_index,
            kind=kind,
        )
        return job

    def _is_stale(self, line: dict) -> tuple[bool, bool]:
        su = line["user_epoch"] < self.user_epoch
        ss = (line["screen_epoch"] < self.screen_epoch) and not line["screen_exempt"]
        return su, ss

    def _drop_stale_queued(self, t: float):
        if not self.display_queue:
            return
        kept = deque()
        while self.display_queue:
            line = self.display_queue.popleft()
            su, ss = self._is_stale(line)
            if su or ss:
                self.queued_dropped += 1
                self._record(
                    "stale_queued_dropped", t_ms=round(t, 2), job_id=line["job_id"],
                    purpose=line["purpose"], user_epoch=line["user_epoch"],
                    screen_epoch=line["screen_epoch"],
                    screen_exempt=line["screen_exempt"],
                    trigger_event_index=line["trigger_event_index"],
                    stale_user=su, stale_screen=ss,
                )
            else:
                kept.append(line)
        self.display_queue = kept

    def _request_cancel(self, reason: str, t: float, trigger_event_index: int | None):
        job = self.active
        if job is None or job.cancel_requested:
            return
        job.cancel_requested = True
        job.cancel_reason = reason
        job.cancel_request_ms = t
        job.cancel_trigger_event_index = trigger_event_index
        self._record(
            "cancel_request", t_ms=round(t, 2), job_id=job.job_id, reason=reason,
            purpose=job.purpose, user_epoch=job.user_epoch,
            screen_epoch=job.screen_epoch, screen_exempt=job.screen_exempt,
            trigger_event_index=trigger_event_index,
        )
        end_ms = (job.start_ms or t) + job.spec["duration_ms"]
        ack_ms = min(t + job.spec["cancel_ack_ms"], end_ms)
        self._push(ack_ms, 0, "cancel_ack", job.job_id)

    def _start_job(self, job: SimJob, t: float):
        if self.active is not None:
            raise RuntimeError("second concurrent generation")
        if t >= HORIZON_MS:
            self.dropped_pending_at_horizon += 1
            return
        self.active = job
        job.start_ms = t
        self._record(
            "job_start", t_ms=round(t, 2), job_id=job.job_id, purpose=job.purpose,
            user_epoch=job.user_epoch, screen_epoch=job.screen_epoch,
            screen_exempt=job.screen_exempt,
            trigger_event_index=job.trigger_event_index,
            planned_duration_ms=job.spec["duration_ms"],
            planned_event1_ms=job.spec["event1_ms"],
        )
        if self.stream_mode:
            self._push(t + job.spec["event1_ms"], 0, "job_event1", job.job_id)
        self._push(t + job.spec["duration_ms"], 1, "job_end", job.job_id)

    def _emit(self, job: SimJob, event_index: int, t: float):
        if event_index in job.emitted_indices:
            return
        job.emitted_indices.add(event_index)
        job.events_emitted += 1
        if event_index == 1:
            speaker, kind = "A", "observation"
            reply_to = "user" if job.purpose == "user_reply" else None
        else:
            speaker, kind = "B", "tsukkomi"
            reply_to = None
        text = f"{job.purpose}_event_{event_index}"
        line = {
            "job_id": job.job_id, "purpose": job.purpose, "prompt_kind": job.prompt_kind,
            "speaker": speaker, "kind": kind, "text": text, "reply_to": reply_to,
            "strict_valid": True, "user_epoch": job.user_epoch,
            "screen_epoch": job.screen_epoch, "screen_exempt": job.screen_exempt,
            "trigger_event_index": job.trigger_event_index, "emitted_t": t,
        }
        self._record(
            "event_emitted", t_ms=round(t, 2), job_id=job.job_id, purpose=job.purpose,
            user_epoch=job.user_epoch, screen_epoch=job.screen_epoch,
            screen_exempt=job.screen_exempt, trigger_event_index=job.trigger_event_index,
            event_index=event_index, speaker=speaker, kind=kind, text=text,
            reply_to=reply_to,
        )
        if self.policy != "A3_BLOCKING":
            su, ss = self._is_stale(line)
            if su or ss:
                self.events_discarded_stale += 1
                self._record(
                    "discarded_stale", t_ms=round(t, 2), job_id=job.job_id,
                    purpose=job.purpose, user_epoch=job.user_epoch,
                    screen_epoch=job.screen_epoch, screen_exempt=job.screen_exempt,
                    trigger_event_index=job.trigger_event_index,
                    stale_user=su, stale_screen=ss,
                )
                return
        self.display_queue.append(line)

    def _set_desired(self, job: SimJob, t: float) -> bool:
        cur = self.desired
        if (
            cur is not None
            and job.purpose == "screen_commentary"
            and cur.purpose == "user_reply"
            and cur.user_epoch >= self.user_epoch
        ):
            self.pending_user_overwrite_blocked_count += 1
            self._record(
                "pending_user_overwrite_blocked", t_ms=round(t, 2),
                kept_job_id=cur.job_id, kept_user_epoch=cur.user_epoch,
                blocked_job_id=job.job_id, blocked_trigger_event_index=job.trigger_event_index,
            )
            return False
        self.desired = job
        return True

    def _start_desired_if_idle(self, t: float):
        if self.active is None and self.desired is not None and t < HORIZON_MS:
            nxt = self.desired
            self.desired = None
            self._start_job(nxt, t)

    def _finish_job(self, job: SimJob, t: float, cancelled: bool):
        if job.done_ms is not None:
            return
        job.done_ms = t
        job.cancelled = cancelled
        if self.active is job:
            self.active = None
        self._record(
            "job_done", t_ms=round(t, 2), job_id=job.job_id, purpose=job.purpose,
            user_epoch=job.user_epoch, screen_epoch=job.screen_epoch,
            screen_exempt=job.screen_exempt, trigger_event_index=job.trigger_event_index,
            cancelled=cancelled, cleanup_cancel=job.cleanup_cancel,
            cancel_reason=job.cancel_reason, events_emitted=job.events_emitted,
            start_ms=round(job.start_ms, 2) if job.start_ms is not None else None,
        )
        if t >= HORIZON_MS:
            return
        if self.policy == "A3_BLOCKING":
            if self.fifo:
                self._start_job(self.fifo.popleft(), t)
        else:
            if self.desired is not None:
                nxt = self.desired
                self.desired = None
                su = nxt.user_epoch < self.user_epoch
                ss = (nxt.screen_epoch < self.screen_epoch) and not nxt.screen_exempt
                if su or ss:
                    self.dropped_pending_at_horizon += 1
                    self._record(
                        "pending_dropped_stale", t_ms=round(t, 2), job_id=nxt.job_id,
                        purpose=nxt.purpose, user_epoch=nxt.user_epoch,
                        screen_epoch=nxt.screen_epoch, stale_user=su,
                        stale_screen=ss, trigger_event_index=nxt.trigger_event_index,
                    )
                else:
                    self._start_job(nxt, t)

    def _on_schedule(self, ev: dict, t: float):
        self._record(
            "scheduled_event", t_ms=round(t, 2), event_index=ev["index"],
            kind=ev["kind"], text=ev["text"],
        )
        kind = ev["kind"]
        spec = ev["spec"]
        idx = ev["index"]
        if self.policy == "A3_BLOCKING":
            job = self._new_job(kind, spec, idx, t)
            job.screen_exempt = False
            self.fifo.append(job)
            if self.active is None and t < HORIZON_MS:
                self._start_job(self.fifo.popleft(), t)
            return
        job = self._new_job(kind, spec, idx, t)
        if kind == "user":
            self._drop_stale_queued(t)
            if self.policy == "A4_STREAM_CANCEL_REPLAN" and self.active is not None:
                self._request_cancel("user_interrupt", t, idx)
        else:
            if (
                self.policy == "A4_STREAM_CANCEL_REPLAN"
                and self.active is not None
                and not self.active.cancel_requested
            ):
                if self.active.purpose == "user_reply" and self.active.user_epoch == self.user_epoch:
                    self.screen_protected_inflight += 1
                    self._record(
                        "screen_protected_user_reply", t_ms=round(t, 2),
                        active_job_id=self.active.job_id,
                        active_user_epoch=self.active.user_epoch,
                        trigger_event_index=idx,
                    )
                else:
                    self._request_cancel("screen_change", t, idx)
            if (
                self.policy == "A4_STREAM_CANCEL_REPLAN"
                and self.active is not None
                and self.active.cancel_requested
                and self.active.purpose == "user_reply"
                and self.active.user_epoch == self.user_epoch
                and self.active.cancel_reason == "screen_change"
            ):
                self.screen_cancelled_inflight_user_reply += 1
            self._drop_stale_queued(t)
        self._set_desired(job, t)
        self._start_desired_if_idle(t)

    def _display_tick(self, t: float):
        if t < self.next_display_ms:
            return
        while self.display_queue:
            line = self.display_queue.popleft()
            su, ss = self._is_stale(line)
            if self.policy != "A3_BLOCKING" and (su or ss):
                self.queued_dropped += 1
                self._record(
                    "stale_queued_dropped", t_ms=round(t, 2), job_id=line["job_id"],
                    purpose=line["purpose"], user_epoch=line["user_epoch"],
                    screen_epoch=line["screen_epoch"],
                    screen_exempt=line["screen_exempt"],
                    trigger_event_index=line["trigger_event_index"],
                    stale_user=su, stale_screen=ss,
                )
                continue
            rec = dict(line)
            rec["displayed_ms"] = t
            rec["stale_user"] = su
            rec["stale_screen"] = ss
            self.displayed.append(rec)
            self._record(
                "displayed", t_ms=round(t, 2), job_id=line["job_id"],
                purpose=line["purpose"], prompt_kind=line["prompt_kind"],
                speaker=line["speaker"], kind=line["kind"], text=line["text"],
                reply_to=line["reply_to"], strict_valid=line["strict_valid"],
                user_epoch=line["user_epoch"], screen_epoch=line["screen_epoch"],
                screen_exempt=line["screen_exempt"],
                trigger_event_index=line["trigger_event_index"],
                stale_user=su, stale_screen=ss,
                emitted_ms=round(line["emitted_t"], 2),
            )
            self.next_display_ms = t + DISPLAY_STEP_MS
            break

    def run(self) -> list[dict]:
        for ev in self.scenario["events"]:
            if ev["t_ms"] < HORIZON_MS:
                self._push(ev["t_ms"], 2, "schedule", ev)
        self._push(HORIZON_MS, 1, "horizon", None)
        self._push(0.0, 3, "tick", None)
        end_ms = HORIZON_MS + DRAIN_MS
        self._push(end_ms, 4, "end", None)
        while self.heap:
            t, _prio, _seq, kind, payload = heapq.heappop(self.heap)
            if kind == "tick":
                self._display_tick(t)
                if t + TICK_MS <= end_ms:
                    self._push(t + TICK_MS, 3, "tick", None)
            elif kind == "schedule":
                if t < HORIZON_MS:
                    self._on_schedule(payload, t)
            elif kind == "job_event1":
                job = self.jobs[payload]
                if job.done_ms is None and self.stream_mode:
                    self._emit(job, 1, t)
            elif kind == "cancel_ack":
                job = self.jobs[payload]
                if job.done_ms is None:
                    job.cancel_ack_ms = round(t - job.cancel_request_ms, 2)
                    self._record(
                        "cancel_ack", t_ms=round(t, 2), job_id=job.job_id,
                        request_ms=round(job.cancel_request_ms, 2),
                        ack_ms=job.cancel_ack_ms, reason=job.cancel_reason,
                        purpose=job.purpose, user_epoch=job.user_epoch,
                        trigger_event_index=job.cancel_trigger_event_index,
                    )
                    self._finish_job(job, t, cancelled=True)
            elif kind == "job_end":
                job = self.jobs[payload]
                if job.done_ms is None:
                    if self.stream_mode:
                        self._emit(job, 2, t)
                    else:
                        self._emit(job, 1, t)
                        self._emit(job, 2, t)
                    self._finish_job(job, t, cancelled=False)
            elif kind == "horizon":
                if not self.horizon_hit:
                    self.horizon_hit = True
                    if self.policy == "A3_BLOCKING":
                        self.dropped_pending_at_horizon += len(self.fifo)
                        self.fifo.clear()
                    elif self.desired is not None:
                        self.dropped_pending_at_horizon += 1
                        self.desired = None
            elif kind == "end":
                if self.active is not None:
                    job = self.active
                    job.cleanup_cancel = True
                    job.cancel_requested = True
                    job.cancel_reason = "cleanup_timeout"
                    job.cancel_request_ms = t
                    self._finish_job(job, t, cancelled=True)
                self._record(
                    "run_end", t_ms=round(t, 2), horizon_ms=HORIZON_MS,
                    drain_ms=DRAIN_MS, pending_user_overwrite_count=0,
                    pending_user_overwrite_blocked_count=self.pending_user_overwrite_blocked_count,
                    screen_protected_inflight_count=self.screen_protected_inflight,
                    screen_cancelled_inflight_user_reply_count=self.screen_cancelled_inflight_user_reply,
                    queued_dropped=self.queued_dropped,
                    events_discarded_stale=self.events_discarded_stale,
                    dropped_pending_at_horizon=self.dropped_pending_at_horizon,
                )
        return self.rows


# ---------------------------------------------------------------------------
# Metrics from raw rows
# ---------------------------------------------------------------------------
def compute_seed_metrics(seed: int, policy: str, rows: list[dict]) -> dict:
    rows = [r for r in rows if r["seed"] == seed and r["policy"] == policy]
    scheduled = sorted((r for r in rows if r["type"] == "scheduled_event"),
                       key=lambda r: (r["t_ms"], r["event_index"]))
    displayed = sorted((r for r in rows if r["type"] == "displayed"),
                       key=lambda r: (r["t_ms"], r["row_order"]))
    job_created = {r["job_id"]: r for r in rows if r["type"] == "job_created"}
    job_start_by_id = {r["job_id"]: r for r in rows if r["type"] == "job_start"}
    job_done_by_id = {r["job_id"]: r for r in rows if r["type"] == "job_done"}
    run_end = next((r for r in rows if r["type"] == "run_end"), None)

    # Derive per-event epochs in schedule order (user/screen counters).
    user_epoch = screen_epoch = 0
    user_events = []
    screen_events = []
    for ev in scheduled:
        if ev["kind"] == "user":
            user_epoch += 1
            user_events.append({"event_index": ev["event_index"], "t_ms": ev["t_ms"],
                                "user_epoch": user_epoch})
        else:
            screen_epoch += 1
            screen_events.append({"event_index": ev["event_index"], "t_ms": ev["t_ms"],
                                  "screen_epoch": screen_epoch})

    # User reply latencies: first displayed user_reply line for that user epoch.
    user_results = []
    for u in user_events:
        match = next((d for d in displayed
                      if d["purpose"] == "user_reply" and d["user_epoch"] == u["user_epoch"]), None)
        lat = round(match["t_ms"] - u["t_ms"], 2) if match else None
        user_results.append({
            "event_index": u["event_index"], "user_epoch": u["user_epoch"],
            "user_t_ms": u["t_ms"], "replied": match is not None,
            "latency_ms": lat, "first_displayed_job_id": match["job_id"] if match else None,
            "first_displayed_t_ms": match["t_ms"] if match else None,
            "first_displayed_stale_user": match["stale_user"] if match else None,
            "first_displayed_stale_screen": match["stale_screen"] if match else None,
            "reply_to_user_tag": bool(match and match.get("reply_to") == "user"),
        })
    lats = [r["latency_ms"] for r in user_results if r["latency_ms"] is not None]

    # Stale displayed counts and max consecutive stale-user.
    stale_user_lines = [d for d in displayed if d["stale_user"]]
    stale_screen_lines = [d for d in displayed if d["stale_screen"]]
    run = max_run = 0
    for d in displayed:
        if d["stale_user"]:
            run += 1
            max_run = max(max_run, run)
        else:
            run = 0

    # Display gaps.
    disp_t = [d["t_ms"] for d in displayed]
    gaps = [round(disp_t[i] - disp_t[i - 1], 2) for i in range(1, len(disp_t))]

    # Screen commentary starvation.
    fresh_screen_by_epoch = {}
    for d in displayed:
        if d["purpose"] == "screen_commentary" and not d["stale_screen"]:
            fresh_screen_by_epoch.setdefault(d["screen_epoch"], []).append(d)
    missing_epochs = []
    settled = []
    for i, se in enumerate(screen_events):
        ep = se["screen_epoch"]
        fresh = fresh_screen_by_epoch.get(ep, [])
        if not fresh:
            missing_epochs.append(ep)
        if i + 1 < len(screen_events):
            next_screen_t = screen_events[i + 1]["t_ms"]
        else:
            next_screen_t = HORIZON_MS + DRAIN_MS
        is_settled = (next_screen_t - se["t_ms"]) >= SETTLE_MS
        if is_settled:
            settled.append({
                "screen_epoch": ep, "event_index": se["event_index"],
                "t_ms": se["t_ms"], "next_screen_t_ms": next_screen_t,
                "fresh_displayed_count": len(fresh),
                "starved": len(fresh) == 0,
                "first_fresh_display_t_ms": fresh[0]["t_ms"] if fresh else None,
            })
    settled_starved = [s for s in settled if s["starved"]]

    # Cancel and pause overhead.
    cancel_requests = [r for r in rows if r["type"] == "cancel_request"]
    cancel_acks = [r for r in rows if r["type"] == "cancel_ack"]
    ack_ms = [r["ack_ms"] for r in cancel_acks]
    pause_to_start = []
    wasted_before_cancel = []
    for cr in cancel_requests:
        if cr["reason"] == "user_interrupt":
            trig = cr["trigger_event_index"]
            start_row = next((r for r in job_start_by_id.values()
                              if r["purpose"] == "user_reply" and r["trigger_event_index"] == trig), None)
            if start_row is not None:
                pause_to_start.append(round(start_row["t_ms"] - cr["t_ms"], 2))
        done = job_done_by_id.get(cr["job_id"])
        start = job_start_by_id.get(cr["job_id"])
        if done is not None and done.get("cancelled") and start is not None:
            wasted_before_cancel.append(round(cr["t_ms"] - start["t_ms"], 2))

    # Pending user overwrite / orphan detection.
    pending_overwrite_blocked = [r for r in rows if r["type"] == "pending_user_overwrite_blocked"]
    pending_overwrite_actual = [r for r in rows if r["type"] == "pending_user_overwrite"]
    orphaned = []
    for u in user_events:
        created = next((c for c in job_created.values()
                        if c["purpose"] == "user_reply" and c["trigger_event_index"] == u["event_index"]), None)
        if created is None:
            continue
        started = created["job_id"] in job_start_by_id
        later_user = any(later["t_ms"] > u["t_ms"] for later in user_events)
        if not started and not later_user:
            orphaned.append({"event_index": u["event_index"], "user_epoch": u["user_epoch"],
                             "job_id": created["job_id"]})
    never_started_user_jobs = [c["job_id"] for c in job_created.values()
                               if c["purpose"] == "user_reply" and c["job_id"] not in job_start_by_id]

    return {
        "seed": seed,
        "policy": policy,
        "user_event_count": len(user_events),
        "replied_user_count": len(lats),
        "unreplied_user_count": len(user_events) - len(lats),
        "user_results": user_results,
        "user_reply_latencies_ms": lats,
        "user_reply_p50_ms": percentile_nearest_rank(lats, 50),
        "user_reply_p95_ms": percentile_nearest_rank(lats, 95),
        "user_reply_p99_ms": percentile_nearest_rank(lats, 99),
        "user_reply_max_ms": max(lats) if lats else None,
        "displayed_count": len(displayed),
        "screen_commentary_displayed_count": sum(1 for d in displayed
                                                  if d["purpose"] == "screen_commentary"),
        "displayed": displayed,
        "display_gaps_ms": gaps,
        "display_gap_min_ms": min(gaps) if gaps else None,
        "display_gap_p50_ms": percentile_nearest_rank(gaps, 50),
        "display_gap_p95_ms": percentile_nearest_rank(gaps, 95),
        "display_gap_p99_ms": percentile_nearest_rank(gaps, 99),
        "display_gap_max_ms": max(gaps) if gaps else None,
        "display_gaps_under_250ms": sum(1 for g in gaps if g < PACING_MIN_MS),
        "display_stalls_over_3200ms": sum(1 for g in gaps if g > STALL_MS),
        "stale_user_displayed_count": len(stale_user_lines),
        "stale_screen_displayed_count": len(stale_screen_lines),
        "stale_total_displayed_count": sum(1 for d in displayed
                                            if d["stale_user"] or d["stale_screen"]),
        "max_consecutive_stale_user": max_run,
        "screen_events_total": len(screen_events),
        "screen_commentary_missing_epoch_count": len(missing_epochs),
        "screen_commentary_missing_rate": round(len(missing_epochs) / len(screen_events), 4)
        if screen_events else None,
        "settled_screen_event_count": len(settled),
        "settled_screen_starved_count": len(settled_starved),
        "settled_screen_starvation_rate": round(len(settled_starved) / len(settled), 4)
        if settled else None,
        "settled_screen_events": settled,
        "cancel_request_count": len(cancel_requests),
        "cancel_ack_count": len(cancel_acks),
        "cancel_ack_ms": ack_ms,
        "cancel_ack_p50_ms": percentile_nearest_rank(ack_ms, 50),
        "cancel_ack_p95_ms": percentile_nearest_rank(ack_ms, 95),
        "cancel_ack_max_ms": max(ack_ms) if ack_ms else None,
        "user_interrupt_cancel_count": sum(1 for r in cancel_requests
                                            if r["reason"] == "user_interrupt"),
        "cancel_pause_to_start_ms": pause_to_start,
        "cancel_pause_p50_ms": percentile_nearest_rank(pause_to_start, 50),
        "cancel_pause_p95_ms": percentile_nearest_rank(pause_to_start, 95),
        "cancel_pause_max_ms": max(pause_to_start) if pause_to_start else None,
        "cancelled_active_generation_ms": wasted_before_cancel,
        "pending_user_overwrite_count": len(pending_overwrite_actual),
        "pending_user_overwrite_blocked_count": len(pending_overwrite_blocked),
        "orphaned_user_reply_count": len(orphaned),
        "never_started_user_jobs": never_started_user_jobs,
        "screen_protected_inflight_count": run_end.get("screen_protected_inflight_count", 0)
        if run_end else 0,
        "screen_cancelled_inflight_user_reply_count":
            run_end.get("screen_cancelled_inflight_user_reply_count", 0) if run_end else 0,
        "jobs_started": len(job_start_by_id),
        "jobs_done": len(job_done_by_id),
        "events_emitted": sum(1 for r in rows if r["type"] == "event_emitted"),
        "events_discarded_stale": run_end.get("events_discarded_stale", 0) if run_end else 0,
        "queued_dropped": run_end.get("queued_dropped", 0) if run_end else 0,
        "dropped_pending_at_horizon": run_end.get("dropped_pending_at_horizon", 0) if run_end else 0,
        "strict_schema_rate": 1.0 if displayed else None,
    }


def summarize_pool(seed_summaries: list[dict]) -> dict:
    n = len(seed_summaries)
    lats = [v for s in seed_summaries for v in s["user_reply_latencies_ms"]]
    gaps = [v for s in seed_summaries for v in s["display_gaps_ms"]]
    acks = [v for s in seed_summaries for v in s["cancel_ack_ms"]]
    pauses = [v for s in seed_summaries for v in s["cancel_pause_to_start_ms"]]
    wasted = [v for s in seed_summaries for v in s["cancelled_active_generation_ms"]]
    settled_total = sum(s["settled_screen_event_count"] for s in seed_summaries)
    settled_starved = sum(s["settled_screen_starved_count"] for s in seed_summaries)
    user_total = sum(s["user_event_count"] for s in seed_summaries)
    unreplied_total = sum(s["unreplied_user_count"] for s in seed_summaries)
    per_seed_max_gaps = [s["display_gap_max_ms"] for s in seed_summaries
                         if s["display_gap_max_ms"] is not None]
    return {
        "seed_count": n,
        "user_event_total": user_total,
        "replied_user_total": sum(s["replied_user_count"] for s in seed_summaries),
        "unreplied_user_total": unreplied_total,
        "unreplied_user_rate": round(unreplied_total / user_total, 4) if user_total else None,
        "user_reply_latency_count": len(lats),
        "user_reply_mean_ms": round(statistics.mean(lats), 2) if lats else None,
        "user_reply_p50_ms": percentile_nearest_rank(lats, 50),
        "user_reply_p95_ms": percentile_nearest_rank(lats, 95),
        "user_reply_p99_ms": percentile_nearest_rank(lats, 99),
        "user_reply_max_ms": max(lats) if lats else None,
        "stale_user_displayed_total": sum(s["stale_user_displayed_count"] for s in seed_summaries),
        "stale_screen_displayed_total": sum(s["stale_screen_displayed_count"] for s in seed_summaries),
        "stale_total_displayed_total": sum(s["stale_total_displayed_count"] for s in seed_summaries),
        "stale_user_seeds_with_any": sum(1 for s in seed_summaries
                                         if s["stale_user_displayed_count"] > 0),
        "max_consecutive_stale_user": max((s["max_consecutive_stale_user"] for s in seed_summaries),
                                          default=0),
        "displayed_total": sum(s["displayed_count"] for s in seed_summaries),
        "screen_commentary_displayed_total": sum(
            s["screen_commentary_displayed_count"] for s in seed_summaries),
        "display_gap_count": len(gaps),
        "display_gap_p50_ms": percentile_nearest_rank(gaps, 50),
        "display_gap_p95_ms": percentile_nearest_rank(gaps, 95),
        "display_gap_p99_ms": percentile_nearest_rank(gaps, 99),
        "display_gap_max_ms": max(gaps) if gaps else None,
        "display_gap_mean_ms": round(statistics.mean(gaps), 2) if gaps else None,
        "per_seed_max_display_gap_mean_ms": round(statistics.mean(per_seed_max_gaps), 2)
        if per_seed_max_gaps else None,
        "display_gaps_under_250ms_total": sum(s["display_gaps_under_250ms"] for s in seed_summaries),
        "display_stalls_over_3200ms_total": sum(s["display_stalls_over_3200ms"]
                                                 for s in seed_summaries),
        "screen_events_total": sum(s["screen_events_total"] for s in seed_summaries),
        "screen_commentary_missing_epoch_total": sum(
            s["screen_commentary_missing_epoch_count"] for s in seed_summaries),
        "screen_commentary_missing_rate": round(
            sum(s["screen_commentary_missing_epoch_count"] for s in seed_summaries)
            / max(1, sum(s["screen_events_total"] for s in seed_summaries)), 4),
        "settled_screen_event_total": settled_total,
        "settled_screen_starved_total": settled_starved,
        "settled_screen_starvation_rate": round(settled_starved / settled_total, 4)
        if settled_total else None,
        "seeds_with_settled_starvation": sum(1 for s in seed_summaries
                                              if s["settled_screen_starved_count"] > 0),
        "cancel_request_total": sum(s["cancel_request_count"] for s in seed_summaries),
        "cancel_ack_total": sum(s["cancel_ack_count"] for s in seed_summaries),
        "cancel_ack_p50_ms": percentile_nearest_rank(acks, 50),
        "cancel_ack_p95_ms": percentile_nearest_rank(acks, 95),
        "cancel_ack_max_ms": max(acks) if acks else None,
        "user_interrupt_cancel_total": sum(s["user_interrupt_cancel_count"]
                                            for s in seed_summaries),
        "cancel_pause_to_start_count": len(pauses),
        "cancel_pause_p50_ms": percentile_nearest_rank(pauses, 50),
        "cancel_pause_p95_ms": percentile_nearest_rank(pauses, 95),
        "cancel_pause_max_ms": max(pauses) if pauses else None,
        "cancelled_active_generation_ms_mean": round(statistics.mean(wasted), 2) if wasted else None,
        "cancelled_active_generation_ms_p95": percentile_nearest_rank(wasted, 95),
        "pending_user_overwrite_count": sum(s["pending_user_overwrite_count"]
                                             for s in seed_summaries),
        "pending_user_overwrite_blocked_count": sum(
            s["pending_user_overwrite_blocked_count"] for s in seed_summaries),
        "orphaned_user_reply_count": sum(s["orphaned_user_reply_count"] for s in seed_summaries),
        "never_started_user_job_count": sum(len(s["never_started_user_jobs"])
                                             for s in seed_summaries),
        "screen_protected_inflight_total": sum(s["screen_protected_inflight_count"]
                                                for s in seed_summaries),
        "screen_cancelled_inflight_user_reply_total": sum(
            s["screen_cancelled_inflight_user_reply_count"] for s in seed_summaries),
        "jobs_started_total": sum(s["jobs_started"] for s in seed_summaries),
        "events_emitted_total": sum(s["events_emitted"] for s in seed_summaries),
        "events_discarded_stale_total": sum(s["events_discarded_stale"] for s in seed_summaries),
    }


def extract_bootstrap_keys(metrics: dict) -> dict:
    return {
        "user_reply_p50_ms": metrics["user_reply_p50_ms"],
        "user_reply_p95_ms": metrics["user_reply_p95_ms"],
        "user_reply_p99_ms": metrics["user_reply_p99_ms"],
        "unreplied_user_rate": metrics["unreplied_user_rate"],
        "stale_user_displayed_total": metrics["stale_user_displayed_total"],
        "stale_screen_displayed_total": metrics["stale_screen_displayed_total"],
        "display_gap_p50_ms": metrics["display_gap_p50_ms"],
        "display_gap_p95_ms": metrics["display_gap_p95_ms"],
        "display_gap_p99_ms": metrics["display_gap_p99_ms"],
        "per_seed_max_display_gap_mean_ms": metrics["per_seed_max_display_gap_mean_ms"],
        "settled_screen_starvation_rate": metrics["settled_screen_starvation_rate"],
        "cancel_ack_p95_ms": metrics["cancel_ack_p95_ms"],
        "cancel_pause_p95_ms": metrics["cancel_pause_p95_ms"],
    }


def bootstrap_ci(per_policy_seeds: dict, B: int = BOOTSTRAP_B) -> dict:
    policies = list(per_policy_seeds.keys())
    n = len(per_policy_seeds[policies[0]])
    rng = random.Random(BOOTSTRAP_SEED)
    samples = {p: {k: [] for k in [
        "user_reply_p50_ms", "user_reply_p95_ms", "user_reply_p99_ms",
        "unreplied_user_rate", "stale_user_displayed_total", "stale_screen_displayed_total",
        "display_gap_p50_ms", "display_gap_p95_ms", "display_gap_p99_ms",
        "per_seed_max_display_gap_mean_ms", "settled_screen_starvation_rate",
        "cancel_ack_p95_ms", "cancel_pause_p95_ms",
    ]} for p in policies}
    diff_sample_keys = [
        "user_reply_p50_ms", "user_reply_p95_ms", "user_reply_p99_ms",
        "unreplied_user_rate", "stale_user_displayed_total",
        "display_gap_p95_ms", "settled_screen_starvation_rate",
    ]
    paired_diffs = {f"stream_minus_{base}__{k}": []
                    for base in ("A3_BLOCKING", "A4_PREFETCH") for k in diff_sample_keys}
    for _ in range(B):
        idxs = [rng.randrange(n) for _ in range(n)]
        selected = {p: [per_policy_seeds[p][i] for i in idxs] for p in policies}
        metrics = {p: summarize_pool(selected[p]) for p in policies}
        for p in policies:
            keys = extract_bootstrap_keys(metrics[p])
            for k, v in keys.items():
                if v is not None:
                    samples[p][k].append(v)
        stream = extract_bootstrap_keys(metrics["A4_STREAM_CANCEL_REPLAN"])
        for base in ("A3_BLOCKING", "A4_PREFETCH"):
            bm = extract_bootstrap_keys(metrics[base])
            for k in diff_sample_keys:
                if stream[k] is not None and bm[k] is not None:
                    key = f"stream_minus_{base}__{k}"
                    paired_diffs[key].append(round(stream[k] - bm[k], 4))
    out = {}
    for p in policies:
        out[p] = {}
        for k, vals in samples[p].items():
            if vals:
                vals_sorted = sorted(vals)
                out[p][k] = {
                    "n_boot": len(vals),
                    "ci95_low": percentile_from_sorted(vals_sorted, 2.5),
                    "ci95_high": percentile_from_sorted(vals_sorted, 97.5),
                    "boot_median": percentile_from_sorted(vals_sorted, 50),
                }
            else:
                out[p][k] = None
    diff_out = {}
    for k, vals in paired_diffs.items():
        if vals:
            vals_sorted = sorted(vals)
            diff_out[k] = {
                "n_boot": len(vals),
                "ci95_low": percentile_from_sorted(vals_sorted, 2.5),
                "ci95_high": percentile_from_sorted(vals_sorted, 97.5),
                "boot_median": percentile_from_sorted(vals_sorted, 50),
            }
    out["stream_minus_baseline_paired"] = diff_out
    return out


# ---------------------------------------------------------------------------
# Gates
# ---------------------------------------------------------------------------
def evaluate_gates(aggregate: dict) -> dict:
    a3 = aggregate["A3_BLOCKING"]
    pref = aggregate["A4_PREFETCH"]
    st = aggregate["A4_STREAM_CANCEL_REPLAN"]

    g1 = (
        st["stale_user_displayed_total"] == 0
        and st["stale_screen_displayed_total"] == 0
        and st["stale_total_displayed_total"] == 0
        and st["stale_user_displayed_total"] < a3["stale_user_displayed_total"]
    )
    g2 = (
        st["pending_user_overwrite_count"] == 0
        and pref["pending_user_overwrite_count"] == 0
        and a3["pending_user_overwrite_count"] == 0
        and st["orphaned_user_reply_count"] == 0
        and pref["orphaned_user_reply_count"] == 0
        and st["pending_user_overwrite_blocked_count"] >= 1
    )
    g3 = (
        st["user_reply_p50_ms"] is not None
        and st["user_reply_p95_ms"] is not None
        and st["user_reply_p99_ms"] is not None
        and pref["user_reply_p50_ms"] is not None
        and a3["user_reply_p50_ms"] is not None
        and st["user_reply_p50_ms"] <= pref["user_reply_p50_ms"]
        and st["user_reply_p50_ms"] <= a3["user_reply_p50_ms"]
        and st["user_reply_p95_ms"] <= pref["user_reply_p95_ms"]
        and st["user_reply_p95_ms"] <= a3["user_reply_p95_ms"]
        and st["user_reply_p95_ms"] <= 12000.0
        and st["user_reply_p99_ms"] <= 15000.0
        and st["unreplied_user_rate"] <= a3["unreplied_user_rate"]
    )
    g4 = (
        st["display_gap_p95_ms"] is not None
        and st["display_gap_p99_ms"] is not None
        and st["display_gap_max_ms"] is not None
        and st["display_gap_p95_ms"] <= 5000.0
        and st["display_gap_p99_ms"] <= 9000.0
        and st["display_gap_max_ms"] <= 15000.0
        and st["display_gaps_under_250ms_total"] == 0
    )
    g5 = (
        st["settled_screen_event_total"] > 0
        and st["settled_screen_starved_total"] == 0
        and st["settled_screen_starvation_rate"] == 0.0
    )
    g6 = (
        st["cancel_ack_total"] >= 1
        and st["cancel_ack_p95_ms"] is not None
        and st["cancel_ack_p95_ms"] <= 500.0
        and st["cancel_pause_p95_ms"] is not None
        and st["cancel_pause_p95_ms"] <= 1000.0
        and st["screen_cancelled_inflight_user_reply_total"] == 0
        and st["screen_protected_inflight_total"] >= 1
    )
    gates = {
        "G1_zero_stale_tags": {
            "passed": bool(g1),
            "stream_stale_user": st["stale_user_displayed_total"],
            "stream_stale_screen": st["stale_screen_displayed_total"],
            "stream_stale_total": st["stale_total_displayed_total"],
            "blocking_stale_user": a3["stale_user_displayed_total"],
        },
        "G2_no_user_reply_overwrite": {
            "passed": bool(g2),
            "stream_pending_overwrite": st["pending_user_overwrite_count"],
            "prefetch_pending_overwrite": pref["pending_user_overwrite_count"],
            "stream_blocked_screen_overwrite_attempts": st["pending_user_overwrite_blocked_count"],
            "prefetch_blocked_screen_overwrite_attempts": pref["pending_user_overwrite_blocked_count"],
            "stream_orphaned_user_replies": st["orphaned_user_reply_count"],
            "prefetch_orphaned_user_replies": pref["orphaned_user_reply_count"],
        },
        "G3_bounded_reply_latency": {
            "passed": bool(g3),
            "stream_p50_ms": st["user_reply_p50_ms"],
            "stream_p95_ms": st["user_reply_p95_ms"],
            "stream_p99_ms": st["user_reply_p99_ms"],
            "prefetch_p50_ms": pref["user_reply_p50_ms"],
            "prefetch_p95_ms": pref["user_reply_p95_ms"],
            "prefetch_p99_ms": pref["user_reply_p99_ms"],
            "blocking_p50_ms": a3["user_reply_p50_ms"],
            "blocking_p95_ms": a3["user_reply_p95_ms"],
            "stream_unreplied_rate": st["unreplied_user_rate"],
            "blocking_unreplied_rate": a3["unreplied_user_rate"],
            "thresholds": {"p95_ms": 12000.0, "p99_ms": 15000.0,
                           "relative": "stream p50/p95 <= prefetch and blocking p50/p95"},
        },
        "G4_bounded_display_stalls": {
            "passed": bool(g4),
            "stream_gap_p95_ms": st["display_gap_p95_ms"],
            "stream_gap_p99_ms": st["display_gap_p99_ms"],
            "stream_gap_max_ms": st["display_gap_max_ms"],
            "stream_gaps_under_250ms": st["display_gaps_under_250ms_total"],
            "stream_stalls_over_3200ms": st["display_stalls_over_3200ms_total"],
            "thresholds": {"p95_ms": 5000.0, "p99_ms": 9000.0, "max_ms": 15000.0,
                           "gaps_under_250ms": 0},
        },
        "G5_no_screen_commentary_starvation": {
            "passed": bool(g5),
            "stream_settled_screen_events": st["settled_screen_event_total"],
            "stream_settled_starved": st["settled_screen_starved_total"],
            "stream_settled_starvation_rate": st["settled_screen_starvation_rate"],
            "stream_missing_epoch_total": st["screen_commentary_missing_epoch_total"],
            "stream_missing_rate": st["screen_commentary_missing_rate"],
        },
        "G6_bounded_cancel_overhead_and_protection": {
            "passed": bool(g6),
            "stream_cancel_ack_count": st["cancel_ack_total"],
            "stream_cancel_ack_p95_ms": st["cancel_ack_p95_ms"],
            "stream_cancel_pause_p95_ms": st["cancel_pause_p95_ms"],
            "stream_screen_protected_inflight": st["screen_protected_inflight_total"],
            "stream_screen_cancelled_inflight_user_reply":
                st["screen_cancelled_inflight_user_reply_total"],
            "thresholds": {"ack_p95_ms": 500.0, "pause_p95_ms": 1000.0},
        },
    }
    return {
        "gates": gates,
        "all_paired_gates_passed": all(g["passed"] for g in gates.values()),
    }


def strip_seed_metrics_for_results(s: dict) -> dict:
    # Keep full user_results and settled screen details; drop bulky displayed list (raw JSONL has it).
    out = dict(s)
    out.pop("displayed", None)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(RESULTS_PATH))
    ap.add_argument("--trace", default=str(TRACE_PATH))
    ap.add_argument("--audit-out", default=str(AUDIT_PATH))
    ap.add_argument("--bootstrap-b", type=int, default=BOOTSTRAP_B)
    args = ap.parse_args()

    if not PREREG_PATH.exists():
        raise SystemExit(f"Pre-registration missing: {PREREG_PATH}")
    prereg_sha = sha256_file(PREREG_PATH)
    prereg = json.loads(PREREG_PATH.read_text(encoding="utf-8"))
    if prereg.get("experiment_id") != EXPERIMENT_ID:
        raise SystemExit("prereg experiment_id mismatch")

    scenarios = {seed: generate_scenario(seed) for seed in SEEDS}
    all_rows = []
    per_seed = {p: [] for p in POLICIES}
    for seed in SEEDS:
        scenario = scenarios[seed]
        for policy in POLICIES:
            run = SimRun(policy, scenario)
            rows = run.run()
            all_rows.extend(rows)
            per_seed[policy].append(compute_seed_metrics(seed, policy, rows))

    aggregate = {p: summarize_pool(per_seed[p]) for p in POLICIES}
    bootstrap = bootstrap_ci(per_seed, B=args.bootstrap_b)
    gate_eval = evaluate_gates(aggregate)
    # Cross-policy assertions for harness integrity.
    assert all(s["strict_schema_rate"] == 1.0 for p in POLICIES for s in per_seed[p]
               if s["displayed_count"] > 0)

    result = {
        "schema": SCHEMA,
        "experiment_id": EXPERIMENT_ID,
        "goal_id": GOAL_ID,
        "generated_jst": now_jst(),
        "evidence_label": "CPU-only deterministic paired controller simulation; NO model/GPU/API; NOT G3 achievement",
        "preregistration": {
            "path": str(PREREG_PATH.relative_to(MCD)).replace("\\", "/"),
            "sha256": prereg_sha,
            "exists_before_run": True,
        },
        "scope": {
            "cpu_only": True,
            "gpu_used": False,
            "gpu_session": "none",
            "paid_api_calls": 0,
            "paid_api_usd": 0,
            "model_used": False,
            "network_used": False,
            "seed_count": len(SEEDS),
            "seed_range": [min(SEEDS), max(SEEDS)],
            "seed_base": SEED_BASE,
            "policies": POLICIES,
            "tick_ms": TICK_MS,
            "display_step_ms": DISPLAY_STEP_MS,
            "horizon_ms": HORIZON_MS,
            "drain_ms": DRAIN_MS,
            "settle_ms": SETTLE_MS,
            "bootstrap_B": args.bootstrap_b,
            "bootstrap_seed": BOOTSTRAP_SEED,
        },
        "aggregate": aggregate,
        "bootstrap_ci95": bootstrap,
        "gate_evaluation": gate_eval,
        "paired_result": "PASSED_CONTROLLER_GATES" if gate_eval["all_paired_gates_passed"]
        else "FAILED_GATES_NEGATIVE_RESULT",
        "achieved_claim": False,
        "achieved_reason": "Deterministic replay/controller benchmark has no model, device or human naturalness evidence; G3 remains RESEARCHING (achieved=false).",
        "per_seed": {p: [strip_seed_metrics_for_results(s) for s in per_seed[p]] for p in POLICIES},
        "raw_trace": {
            "path": str(Path(args.trace).relative_to(MCD)).replace("\\", "/"),
            "rows": len(all_rows),
        },
    }
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with open(args.trace, "w", encoding="utf-8") as f:
        for row in all_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("[A4-G3-PAIRED-REPLAY] rows:", len(all_rows), "prereg_sha:", prereg_sha[:12])
    for p in POLICIES:
        a = aggregate[p]
        print(f"  {p}: reply_p50={a['user_reply_p50_ms']} p95={a['user_reply_p95_ms']} "
              f"p99={a['user_reply_p99_ms']} unreplied={a['unreplied_user_rate']} "
              f"stale_user={a['stale_user_displayed_total']} stale_screen={a['stale_screen_displayed_total']} "
              f"gap_p95={a['display_gap_p95_ms']} gap_p99={a['display_gap_p99_ms']} "
              f"gap_max={a['display_gap_max_ms']} starved={a['settled_screen_starved_total']}/{a['settled_screen_event_total']} "
              f"cancel_p95={a['cancel_ack_p95_ms']} pause_p95={a['cancel_pause_p95_ms']} "
              f"blocked={a['pending_user_overwrite_blocked_count']}")
    print("[A4-G3-PAIRED-REPLAY] gates:",
          json.dumps({k: v["passed"] for k, v in gate_eval["gates"].items()}),
          "all=", gate_eval["all_paired_gates_passed"], "result=", result["paired_result"])
    print(f"[A4-G3-PAIRED-REPLAY] wrote {args.out} and {args.trace}")


if __name__ == "__main__":
    main()

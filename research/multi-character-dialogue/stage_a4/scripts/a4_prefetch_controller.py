#!/usr/bin/env python3
"""A4-E2 prototype: non-blocking prefetch controller with immediate user-interrupt/screen invalidation.

Designed for the Stage A3/A4 dialogue state engine; unit-testable with fake engines (no GPU/API).
- Prefetches the next batch while the current queue is still being displayed (queue length <= 1).
- Captures epoch = (engine.world_revision, interrupt_epoch); results from an older epoch are discarded.
- User interrupts and screen changes immediately replan/discard undisplayed lines and invalidate in-flight generation.
- Empty/failed parsed output is retried once, then dropped fail-closed (never fabricated).
"""
from __future__ import annotations
import threading
import time
from typing import Any, Callable


class PrefetchController:
    def __init__(self, engine: Any, generate_fn: Callable[[str, int], list[dict]], n_events: int = 3,
                 low_water: int = 1, retry_empty: int = 1, async_mode: bool = True):
        self.engine = engine
        self.generate_fn = generate_fn
        self.n_events = int(n_events)
        self.low_water = int(low_water)
        self.retry_empty = int(retry_empty)
        self.async_mode = async_mode
        self.lock = threading.RLock()
        self.inflight = False
        self.inflight_epoch = None
        self.interrupt_epoch = 0
        self.stop_event = threading.Event()
        self.thread = None
        self.stats = {"generation_calls": 0, "applied_batches": 0, "applied_events": 0, "stale_discarded_batches": 0,
                      "stale_discarded_events": 0, "empty_failures": 0, "retries": 0, "user_interrupts": 0, "screen_replans": 0}

    def _epoch(self):
        return (int(getattr(self.engine, "world_revision", 0)), int(self.interrupt_epoch))

    def queue_len(self):
        with self.lock:
            return len(getattr(self.engine, "undisplayed", []) or [])

    def _generate_and_apply(self):
        with self.lock:
            epoch = self._epoch()
            prompt = self.engine.build_prompt(self.n_events)
            self.inflight = True
            self.inflight_epoch = epoch
        events = []
        attempts = 0
        try:
            while attempts <= self.retry_empty:
                attempts += 1
                with self.lock:
                    self.stats["generation_calls"] += 1
                res = self.generate_fn(prompt, self.n_events)
                events = list(res or [])
                if events:
                    break
                if attempts <= self.retry_empty:
                    with self.lock:
                        self.stats["retries"] += 1
        except Exception as exc:
            with self.lock:
                self.stats["empty_failures"] += 1
                self.stats["last_error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
                self.inflight = False
            return
        with self.lock:
            current = self._epoch()
            if current != epoch:
                self.stats["stale_discarded_batches"] += 1
                self.stats["stale_discarded_events"] += len(events)
                self.inflight = False
                return
            if not events:
                self.stats["empty_failures"] += 1
                self.inflight = False
                return
            accepted = self.engine.apply_generated(events, gen_id=self.stats["applied_batches"] + 1)
            self.stats["applied_batches"] += 1
            self.stats["applied_events"] += len(accepted or [])
            self.inflight = False
            self.last_events = accepted

    def prefetch_blocking(self, force: bool = False) -> bool:
        with self.lock:
            if self.inflight:
                return False
            if not force and len(getattr(self.engine, "undisplayed", []) or []) > self.low_water:
                return False
        if self.async_mode:
            t = threading.Thread(target=self._generate_and_apply, daemon=True)
            self.thread = t
            t.start()
            return True
        self._generate_and_apply()
        return True

    def wait_idle(self, timeout: float = 5.0) -> bool:
        t = self.thread
        if t is not None and t.is_alive():
            t.join(timeout)
            return not t.is_alive()
        return True

    def on_user_message(self, text: str, now_ms: int) -> dict:
        with self.lock:
            self.interrupt_epoch += 1
            if hasattr(self.engine, "add_user_message"):
                self.engine.add_user_message(text)
            rep = {}
            if hasattr(self.engine, "replan_after_screen_change"):
                rep = self.engine.replan_after_screen_change({"user_interrupt": True}, replan_model=None, reason="user_interrupt") or {}
            self.stats["user_interrupts"] += 1
            self.last_user_replan = rep
            return rep

    def on_screen_event(self, event: dict, now_ms: int) -> dict:
        with self.lock:
            self.interrupt_epoch += 1
            delta = self.engine.ingest_screen_event(event, time_ms=now_ms) if hasattr(self.engine, "ingest_screen_event") else {"event_changed": True}
            if hasattr(self.engine, "replan_after_screen_change"):
                rep = self.engine.replan_after_screen_change(delta, replan_model=None, reason="screen_change") or {}
                delta["replan"] = rep
            self.stats["screen_replans"] += 1
            self.last_screen_delta = delta
            return delta

    def display_due(self, now_ms: int):
        with self.lock:
            shown = self.engine.display_next(now_ms) if hasattr(self.engine, "display_next") else None
        if self.async_mode:
            self.prefetch_blocking()
        return shown

    def stop(self):
        self.stop_event.set()

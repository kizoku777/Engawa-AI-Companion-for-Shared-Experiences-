#!/usr/bin/env python3
"""Unit tests for A4 prefetch controller (no GPU, no paid API, no real model)."""
from __future__ import annotations
import sys, threading, time, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from a4_prefetch_controller import PrefetchController


class FakeEngine:
    def __init__(self, undisplayed=None):
        self.world_revision = 0
        self.undisplayed = list(undisplayed or [])
        self.history = []
        self.applied = []
        self.prompts = []

    def build_prompt(self, n):
        self.prompts.append((n, self.world_revision))
        return f"prompt n={n} rev={self.world_revision}"

    def apply_generated(self, events, gen_id=None):
        acc = []
        for e in events:
            d = dict(e); d["generation_id"] = gen_id
            self.undisplayed.append(d); acc.append(d)
        self.applied.extend(acc)
        return acc

    def display_next(self, now_ms):
        if not self.undisplayed: return None
        return self.undisplayed.pop(0)

    def add_user_message(self, text):
        self.history.append({"speaker": "USER", "text": text})
        self.world_revision += 1

    def replan_after_screen_change(self, delta, replan_model=None, reason=""):
        if delta.get("user_interrupt"):
            n = len(self.undisplayed); self.undisplayed.clear()
            return {"action": "REGENERATE_NOW", "discarded": n, "kept": 0}
        n = len(self.undisplayed); self.undisplayed = [u for u in self.undisplayed if u.get("keep")]
        return {"action": "PARTIAL_DISCARD", "discarded": n - len(self.undisplayed), "kept": len(self.undisplayed)}

    def ingest_screen_event(self, event, time_ms=None):
        self.world_revision += 1
        return {"event_changed": True, "prev": {"event": "OLD"}, "new": {"event": event.get("event", "NEW")}}


def ev(text="A: hello", keep=False):
    return {"speaker": "A", "kind": "reaction", "text": text, "keep": keep}


class PrefetchTests(unittest.TestCase):
    def test_prefetch_while_queue_nonempty(self):
        eng = FakeEngine([ev("old")])
        started = threading.Event(); release = threading.Event(); calls = []
        def gen(prompt, n):
            calls.append(prompt); started.set(); release.wait(2.0)
            return [ev("new1"), ev("new2")]
        c = PrefetchController(eng, gen, n_events=3, low_water=1, async_mode=True)
        self.assertTrue(c.prefetch_blocking())  # queue len 1 <= low_water 1, prefetch while nonempty
        self.assertTrue(started.wait(1.0))
        self.assertTrue(c.inflight)
        self.assertEqual(len(eng.undisplayed), 1)  # old line still queued while generation in flight
        release.set(); self.assertTrue(c.wait_idle(3.0))
        self.assertFalse(c.inflight)
        self.assertEqual(len(eng.undisplayed), 3)
        self.assertEqual(c.stats["applied_batches"], 1)
        self.assertEqual(c.stats["applied_events"], 2)

    def test_user_interrupt_discards_stale_inflight(self):
        eng = FakeEngine([ev("old queued")])
        started = threading.Event(); release = threading.Event()
        def gen(prompt, n):
            started.set(); release.wait(2.0); return [ev("stale response")]
        c = PrefetchController(eng, gen, n_events=3, async_mode=True)
        c.prefetch_blocking(force=True)
        self.assertTrue(started.wait(1.0))
        rep = c.on_user_message("今のキャラ誰？", 1000)
        self.assertEqual(rep["action"], "REGENERATE_NOW")
        self.assertEqual(rep["discarded"], 1)  # old queued discarded immediately
        self.assertEqual(eng.history[-1]["text"], "今のキャラ誰？")
        release.set(); self.assertTrue(c.wait_idle(3.0))
        # in-flight old-generation result must be discarded because epoch changed
        self.assertEqual(c.stats["stale_discarded_batches"], 1)
        self.assertEqual(c.stats["applied_batches"], 0)
        self.assertEqual(eng.undisplayed, [])

    def test_screen_change_replans_and_invalidates_inflight(self):
        eng = FakeEngine([ev("old keep", keep=True), ev("old stale", keep=False)])
        started = threading.Event(); release = threading.Event()
        def gen(prompt, n):
            started.set(); release.wait(2.0); return [ev("stale screen talk")]
        c = PrefetchController(eng, gen, n_events=3, async_mode=True)
        c.prefetch_blocking(force=True)
        self.assertTrue(started.wait(1.0))
        delta = c.on_screen_event({"event": "BOSS_JUMP"}, 2000)
        self.assertEqual(delta["replan"]["action"], "PARTIAL_DISCARD")
        self.assertEqual(delta["replan"]["discarded"], 1)
        self.assertEqual([u["text"] for u in eng.undisplayed], ["old keep"])
        self.assertEqual(eng.world_revision, 1)
        release.set(); self.assertTrue(c.wait_idle(3.0))
        self.assertEqual(c.stats["stale_discarded_batches"], 1)
        self.assertEqual(c.stats["screen_replans"], 1)
        self.assertEqual([u["text"] for u in eng.undisplayed], ["old keep"])

    def test_user_interrupt_allows_fresh_generation_after(self):
        eng = FakeEngine([ev("old")])
        def gen(prompt, n):
            return [ev("fresh answer " + prompt.split("rev=")[1])]
        c = PrefetchController(eng, gen, n_events=3, async_mode=False)
        c.on_user_message("次はどうするの？", 100)
        c.prefetch_blocking(force=True)
        self.assertEqual(c.stats["applied_batches"], 1)
        self.assertEqual(len(eng.undisplayed), 1)
        self.assertEqual(eng.undisplayed[0]["text"], "fresh answer 1")

    def test_empty_parse_retry_and_fail_closed(self):
        eng = FakeEngine()
        seq = iter([[], [ev("second try")]])
        def gen(prompt, n): return next(seq, [])
        c = PrefetchController(eng, gen, n_events=3, retry_empty=1, async_mode=False)
        c.prefetch_blocking(force=True)
        self.assertEqual(c.stats["generation_calls"], 2)
        self.assertEqual(c.stats["retries"], 1)
        self.assertEqual(c.stats["applied_events"], 1)
        self.assertEqual(len(eng.undisplayed), 1)

        eng2 = FakeEngine()
        c2 = PrefetchController(eng2, lambda p, n: [], n_events=3, retry_empty=1, async_mode=False)
        c2.prefetch_blocking(force=True)
        self.assertEqual(c2.stats["generation_calls"], 2)
        self.assertEqual(c2.stats["empty_failures"], 1)
        self.assertEqual(c2.stats["applied_batches"], 0)
        self.assertEqual(eng2.undisplayed, [])

    def test_display_due_triggers_prefetch_when_low(self):
        eng = FakeEngine([ev("one")])
        calls = []
        def gen(prompt, n): calls.append(prompt); return [ev("two")]
        c = PrefetchController(eng, gen, n_events=3, low_water=1, async_mode=True)
        shown = c.display_due(500)
        self.assertEqual(shown["text"], "one")
        # display_due calls prefetch_blocking; queue now 0 -> starts async generation
        time.sleep(0.05)
        self.assertTrue(c.wait_idle(2.0))
        self.assertEqual(len(calls), 1)
        self.assertEqual([u["text"] for u in eng.undisplayed], ["two"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

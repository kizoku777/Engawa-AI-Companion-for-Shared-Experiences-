#!/usr/bin/env python3
"""CPU tests for Stage A7.1 Priority 5 conversation recovery/state machine."""
from __future__ import annotations
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dialogue_state_machine import DialogueStateMachine, STATES


class StateMachineTests(unittest.TestCase):
    def setUp(self):
        self.sm = DialogueStateMachine("duo")
        self.sm.begin_generation("A")  # epoch 1, ignored empty GENERATING placeholder
        self.sm.generation_epoch = 1
        self.generated = self.sm.submit_generated(1, [
            {"speaker": "A", "text": "足場が崩れた！", "response_mode": "statement"},
            {"speaker": "B", "text": "下が危ないってば。", "response_mode": "statement"},
            {"speaker": "A", "text": "急いで戻ろう。", "response_mode": "statement"},
        ], now_ms=1000, ttl_ms=5000)

    def test_undisplayed_never_enters_history_or_memory(self):
        self.assertEqual(self.sm.displayed_history, [])
        self.assertEqual(self.sm.memory_committed, [])
        # cancel before display
        self.sm.cancel_generation(1, reason="interrupt")
        self.assertEqual(self.sm.displayed_history, [])
        self.assertEqual(self.sm.memory_committed, [])
        self.assertTrue(all(u.state in ("CANCELLED", "GENERATING") for u in self.sm.items.values()))

    def test_displayed_preserved_after_screen_change_and_cancel(self):
        u = self.sm.display_next(1100)
        self.assertIsNotNone(u)
        self.sm.finish_display(u["uid"])
        self.assertEqual(len(self.sm.memory_committed), 1)
        # important screen change expires queued but keeps displayed
        self.sm.screen_change(important=True)
        self.assertEqual(len(self.sm.memory_committed), 1)
        self.assertEqual(self.sm.items[u["uid"]].state, "DISPLAYED")
        states = [x.state for x in self.sm.items.values()]
        self.assertIn("EXPIRED", states)
        # cancel generation after display does not remove displayed
        self.sm.cancel_generation(1)
        self.assertEqual(len(self.sm.memory_committed), 1)
        self.assertEqual(self.sm.displayed_history[0]["text"], "足場が崩れた！")

    def test_partial_display_commits_only_shown_prefix(self):
        u = self.sm.display_next(1100)
        self.sm.update_partial(u["uid"], 4)  # "足場が崩"
        res = self.sm.cancel_partial(u["uid"], "user_interrupt")
        self.assertEqual(res["state"], "PARTIALLY_DISPLAYED")
        self.assertEqual(len(self.sm.displayed_history), 1)
        entry = self.sm.displayed_history[0]
        self.assertTrue(entry["partial"])
        self.assertEqual(entry["text"], "足場が崩")
        self.assertNotIn("れた", entry["text"])
        # hidden suffix never enters memory_committed
        self.assertEqual(self.sm.memory_committed, [])

    def test_late_generation_and_stale_world_ignored(self):
        self.sm.generation_epoch = 2
        # old gen 1 result ignored even if submitted late
        out = self.sm.submit_generated(1, [{"speaker": "A", "text": "古い発言。"}])
        self.assertEqual(out, [])
        self.assertTrue(self.sm.late_result(1, self.sm.world_revision))
        # current generation old world result ignored
        self.sm.screen_change(important=True)
        self.assertTrue(self.sm.late_result(2, 0))
        self.assertFalse(self.sm.late_result(2, self.sm.world_revision))

    def test_duo_cancel_one_speaker_keeps_other(self):
        self.sm.cancel_generation(1, speaker="A")
        b_items = [u for u in self.sm.items.values() if u.speaker == "B"]
        a_items = [u for u in self.sm.items.values() if u.speaker == "A"]
        self.assertTrue(any(u.state == "QUEUED" for u in b_items))
        self.assertTrue(all(u.state == "CANCELLED" for u in a_items))

    def test_user_question_wait_blocks_spontaneous_then_answers(self):
        # queue question from A then spontaneous from B; ask_user sets WAITING_USER priority
        q = self.generated[1] if self.generated[1]["speaker"] == "B" else self.generated[0]
        self.sm.ask_user(q["uid"], q["text"])
        self.assertTrue(self.sm.waiting_user)
        # display_next must return the waiting question, not other queued lines
        nxt = self.sm.display_next(1200)
        self.assertEqual(nxt["uid"], q["uid"])
        self.sm.finish_display(q["uid"])
        self.assertFalse(self.sm.waiting_user)
        self.assertEqual(self.sm.memory_committed[-1]["uid"], q["uid"])
        self.sm.user_reply()

    def test_ttl_expiry_and_topic_resume(self):
        # display one then interrupt; queue expires by ttl
        u = self.sm.display_next(1100); self.sm.finish_display(u["uid"])
        self.sm.interrupt_user("ちょっと待って", now_ms=1200)
        topic = self.sm.should_resume_topic()
        self.assertIsNotNone(topic)
        self.assertEqual(topic["speaker"], u["speaker"])
        expired = self.sm.expire(7000)
        self.assertTrue(all(self.sm.items[x].state == "EXPIRED" or x == u["uid"] for x in expired) or expired == [])

    def test_all_states_defined_and_single_mode_speaker_guard(self):
        self.assertEqual(set(STATES), {"GENERATING","GENERATED","QUEUED","DISPLAYING","DISPLAYED","PARTIALLY_DISPLAYED","CANCELLED","EXPIRED","WAITING_USER","INTERRUPTED"})
        sm = DialogueStateMachine("single")
        sm.begin_generation("A")
        out = sm.submit_generated(sm.generation_epoch, [{"speaker": "B", "text": "だめ。"}, {"speaker": "A", "text": "いいよ。"}])
        self.assertEqual([x["speaker"] for x in out], ["A"])
        # mark interrupted helper state
        u = sm.display_next(0); sm.finish_display(u["uid"])
        rec = sm.mark_interrupted(u["uid"])
        self.assertEqual(rec["state"], "DISPLAYED")  # displayed utterances are never rewritten; interrupted logged separately


if __name__ == "__main__":
    unittest.main(verbosity=2)

#!/usr/bin/env python3
import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import a3_engine as E


def sample_events(n=2):
    return [{"speaker": "B", "kind": "surprise", "text": "うわ、今の爆発すごいな！", "emotion": "surprised", "stance": "add", "reply_to": None, "timing_ms": 220, "memory_ids": ["m1"], "validity_condition": "爆発の話題が続く間"},
            {"speaker": "B", "kind": "tsukkomi", "text": "って言ってる場合か、HP減ってるぞ。", "emotion": "concerned", "stance": "tease", "reply_to": 0, "timing_ms": 150, "memory_ids": [], "validity_condition": "HPが減っている間"},
            {"speaker": "A", "kind": "backchannel", "text": "あはは、まだ平気平気。", "emotion": "amused", "stance": "tease", "reply_to": 1, "timing_ms": 120, "memory_ids": [], "validity_condition": "現在の話題の間"}][:n]


class TestA3Engine(unittest.TestCase):
    def make_state(self):
        st = E.A3DialogueState("ctx_test", "明るく好奇心旺盛、ツッコミもボケもできる。", "落ち着いて分析的、時々毒舌。",
                               {"world": "横スクロールアクションのボス戦。", "event": "EXPLOSION", "topic": "ボス戦"},
                               relationship_init={"u_a": {"trust": .6, "closeness": .5, "preference": .5}, "u_b": {"trust": .5, "closeness": .4, "preference": .5}, "a_b": {"trust": .7, "closeness": .6, "preference": .6, "inside_jokes": ["宝箱には靴下"]}},
                               memories=[{"id": "m1", "kind": "shared_event", "text": "前回は同じボスに三連敗した。", "day": 3},
                                         {"id": "m2", "kind": "inside_joke", "text": "宝箱には必ず靴下が入っているという内輪ネタ。", "day": 7}])
        return st

    def test_prompt_has_no_concrete_example_and_has_required_context(self):
        st = self.make_state(); st.add_user_message("今のキャラ誰？"); st.ingest_screen_event({"event": "BOSS_JUMP", "description": "ボスが天井から降りてきた", "event_desc": "ボスが天井から降りてきた", "hp": 70, "tension": 8, "valence": -0.5})
        p = st.build_prompt(4)
        for must in ["明るく好奇心旺盛", "落ち着いて分析的", "BOSS_JUMP", "ボスが天井から降りてきた", "前回は同じボスに三連敗した", "宝箱には必ず靴下", "今のキャラ誰", "【直近の会話履歴", "【未解決の質問・冗談】", "【未表示の先読み発言", "reply_to"]:
            self.assertIn(must, p)
        self.assertNotIn("え、今の見た？", p); self.assertNotIn("見た見た、すごいな。", p)
        self.assertIn("未来の画面で起きていない出来事を予測・捏造しない", p)

    def test_parse_events_preserves_missing_fields_and_rejects_examples(self):
        raw = json.dumps({"events": [{"speaker": "A", "text": "今の爆発、派手だったな！"}, {"speaker": "B", "kind": "backchannel", "text": "え、今の見た？", "emotion": "neutral"}]}, ensure_ascii=False)
        ev, meta = E.parse_events(raw)
        self.assertEqual(len(ev), 1); self.assertEqual(meta["format"], "json_object")
        self.assertIsNone(ev[0]["emotion"]); self.assertFalse(ev[0]["present"]["timing_ms"]); self.assertIsNone(ev[0]["model_timing_ms"])
        nd = json.dumps({"speaker": "B", "text": "まだ続くぞ", "emotion": "calm", "timing_ms": 300}, ensure_ascii=False) + "\n" + json.dumps({"speaker": "A", "text": "うん、行こう！", "timing_ms": 180}, ensure_ascii=False)
        ev2, meta2 = E.parse_events(nd)
        self.assertEqual([e["speaker"] for e in ev2], ["B", "A"]); self.assertEqual(ev2[0]["model_timing_ms"], 300); self.assertIsNone(ev2[1]["emotion"])

    def test_stream_parser_utf8_split_and_incremental_yield(self):
        raw = json.dumps({"events": sample_events(2)}, ensure_ascii=False).encode("utf-8")
        p = E.A3StreamParser(); got = []
        # split at every byte boundary (covers multi-byte UTF-8 and JSON object splits)
        for i in range(0, len(raw), 3):
            got.extend(p.feed_bytes(raw[i:i+3]))
        got.extend(p.finish())
        self.assertEqual([e["speaker"] for e in got], ["B", "B"])
        self.assertEqual(got[0]["text"], "うわ、今の爆発すごいな！")
        # should emit first complete event before the stream closes (incremental)
        p2 = E.A3StreamParser(); e1 = sample_events(1)[0]
        frag = '{"events":[' + json.dumps(e1, ensure_ascii=False) + ', '  # second object incomplete
        got2 = p2.feed_bytes(frag.encode("utf-8"))
        self.assertEqual(len(got2), 1)
        self.assertEqual(p2.feed_bytes('{"speaker":"A","text":"途中'.encode("utf-8")), [])

    def test_stream_parser_fail_closed_and_cancel(self):
        p = E.A3StreamParser()
        with self.assertRaises(E.A3StreamError):
            p.feed_bytes(b'{"events":[{"speaker":"A","text": broken}]}')
        self.assertTrue(p.failed)
        self.assertEqual(p.feed_bytes(b'{"events":[]}'), [])
        p2 = E.A3StreamParser(); p2.feed_bytes(b'{"events":[{"speaker":"A","text":"ok",')
        p2.cancel(); self.assertEqual(p2.finish(), [])
        p3 = E.A3StreamParser()
        with self.assertRaises(E.A3StreamError):
            p3.feed_bytes(b'{"events":[{"speaker":"A","text":"\xff\xfe"}]}')

    def test_state_history_display_duplicate_and_replan(self):
        st = self.make_state(); st.add_user_message("それ次どうするの？")
        ev, _ = E.parse_events(json.dumps({"events": sample_events(3) + [{"speaker": "A", "kind": "answer", "text": "うわ、今の爆発すごいな！", "reply_to": "user"}]}, ensure_ascii=False))
        acc = st.apply_generated(ev, gen_id=1)
        self.assertEqual(len(acc), 3)  # exact duplicate of first line rejected
        self.assertGreaterEqual(st.stats["rejected_duplicate"], 1)
        d1 = st.display_next(100); self.assertEqual(d1["speaker"], "B"); self.assertEqual(d1["displayed_at_ms"], 100)
        # prompt now includes displayed history
        p = st.build_prompt(2); self.assertIn("うわ、今の爆発すごいな！", p)
        # add a line replying to user so resolution works
        st.undisplayed = []
        ev2, _ = E.parse_events(json.dumps({"events": [{"speaker": "A", "kind": "answer", "text": "次は右の敵を狙うんだよ", "reply_to": "user", "emotion": "happy", "timing_ms": 200}]}, ensure_ascii=False))
        st.apply_generated(ev2, gen_id=2)
        # user interjection during lookahead: replan must discard undisplayed, keep history immutable
        hist_before = len(st.history)
        delta = {"user_interrupt": True, "prev": st.screen_state, "new": st.screen_state}
        rep = st.replan_after_screen_change(delta)
        self.assertEqual(rep["action"], "REGENERATE_NOW"); self.assertEqual(len(st.undisplayed), 0)
        d2 = st.display_next(200); self.assertIsNone(d2)
        self.assertEqual(len(st.history), hist_before)
        # silence event handling
        st.apply_generated([{"speaker": "SILENCE", "kind": "silence", "text": "", "scheduled_gap_ms": 10}], gen_id=3)
        self.assertEqual(st.display_next(300)["speaker"], "SILENCE")

    def test_replan_partial_discard_keeps_valid_unrelated_line(self):
        st = self.make_state()
        st.ingest_screen_event({"event": "EXPLOSION", "event_desc": "トラックが爆発した", "hp": 80, "tension": 9, "valence": -0.5})
        ev, _ = E.parse_events(json.dumps({"events": [
            {"speaker": "A", "text": "トラックが爆発したな！", "validity_condition": "EXPLOSIONの間"},
            {"speaker": "B", "text": "次はどうなるかな", "validity_condition": "話題が続く間"}]}, ensure_ascii=False))
        st.apply_generated(ev, gen_id=1)
        # monkey set partial discard via no model? construct delta with event_changed and use no model => PARTIAL_DISCARD
        delta = {"event_changed": True, "prev": {"event": "EXPLOSION", "event_desc": "トラックが爆発した"}, "new": {"event": "POWERUP"}, "critical": False, "surprise": 0.3}
        rep = st.replan_after_screen_change(delta, replan_model=None)
        self.assertEqual(rep["action"], "PARTIAL_DISCARD")
        self.assertEqual(len(st.undisplayed), 1)  # explosion line dropped, unrelated line kept
        self.assertEqual(rep["discarded"], 1); self.assertEqual(rep["kept"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

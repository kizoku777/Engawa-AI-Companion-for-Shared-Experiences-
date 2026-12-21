#!/usr/bin/env python3
"""Stage A verification tests: split/leakage/deletion/protocol/model smoke tests (offline, no paid API)."""
import json, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "scripts"))
from mcd.core import build_dataset, split_items, load_jsonl, SCENARIO_IDS, turn_vector, TURN_FEATURES, DECISIONS, REPLAN_ACTIONS
from mcd.protocol import IncrementalDialogueParser, ProtocolError, encode_stream, parse_sse_events, DialogueRecord
from mcd.relationship_memory import SharedDialogueMemory, MemoryEntry, LookaheadCandidate, RelationshipEdge


class TestDataLeakage(unittest.TestCase):
    def test_group_split_no_leak_and_all_scenarios(self):
        tr = load_jsonl(ROOT / "data/pilot/train.jsonl"); dv = load_jsonl(ROOT / "data/pilot/dev.jsonl"); te = load_jsonl(ROOT / "data/pilot/test.jsonl")
        self.assertGreaterEqual(len(tr) + len(dv) + len(te), 1000)
        g = [{x["group_key"] for x in s} for s in (tr, dv, te)]
        self.assertEqual(len(g[0] & g[1]), 0); self.assertEqual(len(g[0] & g[2]), 0); self.assertEqual(len(g[1] & g[2]), 0)
        for name, s in (("train", tr), ("dev", dv), ("test", te)):
            self.assertEqual({x["scenario"] for x in s}, set(SCENARIO_IDS), name)

    def test_future_cutoff_and_deleted_memory_not_in_inputs(self):
        for p in ("train", "dev", "test"):
            for it in load_jsonl(ROOT / "data/pilot" / f"{p}.jsonl"):
                cutoff = it["cutoff_ms"]
                for ev in it["world"]["recent_events"]:
                    self.assertLessEqual(ev["t_ms"], cutoff, "future screen event leaked into input")
                for h in it["history"]:
                    self.assertLessEqual(h["t_ms"], cutoff, "future history leaked into input")
                visible = {m["id"] for m in it["shared_memory"]}
                self.assertEqual(visible & set(it["deleted_memory_ids"]), set(), "deleted memory present in retrieval pool")
                # teacher recall never cites deleted ids
                self.assertFalse(set(it["teacher"]["relationship"]["recall_ids"]) & set(it["deleted_memory_ids"]))

    def test_future_event_injection_is_never_labeled_as_visible(self):
        items = build_dataset(1)
        for it in items:
            self.assertEqual(it["group_key"].split("|")[0].startswith("topic"), True)
            self.assertNotIn("future_events", it["world"])


class TestProtocolParser(unittest.TestCase):
    def test_chunked_multibyte_and_incremental_publication(self):
        payload = encode_stream([(0, "やった、勝てたね！", 1), (1, "今の連携が効いたよ", 2)])
        p = IncrementalDialogueParser(generation_id="g1", world_revision=3)
        recs = []
        # feed in 1..3 byte chunks crossing multibyte boundaries
        for i in range(0, len(payload), 2):
            recs.extend(p.feed(payload[i:i+2]))
        self.assertEqual(len(recs), 2)
        self.assertEqual([r.speaker for r in recs], ["A", "B"])
        self.assertEqual(recs[0].text, "やった、勝てたね！"); self.assertEqual(recs[0].action, "tease")
        self.assertEqual(recs[1].generation_id, "g1"); self.assertEqual(recs[1].world_revision, 3)
        p.finish()
        self.assertRaises(ProtocolError, p.feed, b" ")

    def test_record_not_published_until_complete(self):
        payload = encode_stream([(0, "短い一言", 0), (1, "次の人", 7)])
        p = IncrementalDialogueParser()
        cut = payload.index("次の人".encode("utf-8"))
        a = p.feed(payload[:cut])
        self.assertEqual(len(a), 1)
        b = p.feed(payload[cut:])
        self.assertEqual(len(b), 1); self.assertEqual(b[0].speaker, "B")

    def test_fail_closed_on_bad_inputs(self):
        for bad in [b'{"v":[[2,"x",0]]}', b'{"v":[[0,"",0]]}', b'{"v":[[0,"x",99]]}', b'{"v":[[0,123,0]]}', b'{"x":1}']:
            p = IncrementalDialogueParser()
            with self.assertRaises(ProtocolError):
                p.feed(bad)
        p = IncrementalDialogueParser(max_bytes=10)
        self.assertRaises(ProtocolError, p.feed, b'{"v":[[0,"1234567890",0]]}')
        p2 = IncrementalDialogueParser(max_records=1)
        payload = encode_stream([(0, "a", 0), (1, "b", 0)])
        self.assertRaises(ProtocolError, p2.feed, payload)
        p3 = IncrementalDialogueParser()
        p3.feed(b'{"v":[[0,"ok",0]')
        self.assertRaises(ProtocolError, p3.finish)

    def test_sse_events(self):
        chunks = ['data: {"delta":"{\\"v\\":[[0,\\"あ\\""}\n', 'data: {"delta":",1],[1,\\"い\\",2]]}"}\n', 'data: [DONE]\n']
        p = IncrementalDialogueParser()
        recs = parse_sse_events(chunks, p)
        self.assertEqual(len(recs), 2); p.finish(); self.assertEqual(recs[1].text, "い")


class TestRelationshipMemoryDeletion(unittest.TestCase):
    def setUp(self):
        self.m = SharedDialogueMemory()
        self.m.register_character("A", {"extraversion": 0.8}); self.m.register_character("B", {"detail_focus": 0.9})
        self.m.add_shared_event("m1", "先週のゲームで隠し通路を見つけた", 3, ["topic01", "shared_event"])
        self.m.add_shared_event("m2", "今日の紅茶は渋かった", 5, ["topic02", "shared_event"])
        self.m.add_opinion_emotion("A", "o1", "opinion", "隠し通路は面白い", 3)
        self.m.add_opinion_emotion("B", "e1", "emotion", "隠し通路に感動した", 3)
        self.m.add_summary("s1", "先週のゲームで隠し通路を見つけた件の要約", ["m1"], 4)
        self.m.edges["a_b"].inside_jokes.append("m1 隠し通路")
        self.m.enqueue_lookahead(LookaheadCandidate("g1", 1, "A", "隠し通路の話、覚えてる？", ["m1"], 999999, "high"))
        self.m.enqueue_lookahead(LookaheadCandidate("g1", 1, "B", "紅茶の話をしよう", ["m2"], 999999))

    def test_delete_propagates_to_summary_lookahead_relation_and_tombstone(self):
        r = self.m.delete_memory("m1")
        self.assertGreaterEqual(r["discarded_candidates"], 1)
        self.assertEqual(self.m.retrieve("隠し通路"), [])
        ctx = self.m.build_prompt_context("隠し通路 ゲーム")
        self.assertNotIn("隠し通路", ctx)
        self.assertTrue(self.m.summaries["s1"]["deleted"])
        self.assertFalse(any(not c.discarded and c.evidence_ids == ["m1"] for c in self.m.lookahead))
        self.assertNotIn("m1", " ".join(self.m.edges["a_b"].inside_jokes))
        # resurrection attempt rejected
        self.assertFalse(self.m.add_shared_event("m1_again", "先週のゲームで隠し通路を見つけた", 3, ["topic01"]))
        self.assertEqual(self.m.retrieve("隠し通路"), [])
        self.assertNotIn("先週のゲームで隠し通路を見つけた", self.m.build_prompt_context("ゲーム"))
        # unrelated memory survives
        self.assertEqual(len(self.m.retrieve("紅茶")), 1)

    def test_consent_withdrawal_clears_entries_summaries_and_lookahead(self):
        r = self.m.withdraw_consent("all")
        self.assertEqual(self.m.retrieve("紅茶"), [])
        self.assertEqual(self.m.retrieve("隠し通路"), [])
        self.assertEqual(self.m.build_prompt_context("何か"), "")
        self.assertTrue(all(c.discarded or c.delivered for c in self.m.lookahead))
        self.assertGreaterEqual(r["discarded_candidates"], 2)

    def test_correction_replaces_and_discards_old_lookahead(self):
        r = self.m.correct_memory("m2", "今日の紅茶は美味しかった")
        self.assertTrue(r["ok"])
        self.assertEqual(self.m.retrieve("渋かった"), [])
        texts = [e.text for e in self.m.retrieve("紅茶")]
        self.assertIn("今日の紅茶は美味しかった", texts)
        self.assertFalse(any(not c.discarded and "紅茶の話" in c.text for c in self.m.lookahead))

    def test_relationship_update_bounded_and_reset(self):
        for _ in range(100):
            self.m.update_relationship({"u_a": {"trust": 0.5, "closeness": 0.5}})
        self.assertLessEqual(self.m.edges["u_a"].trust, 1.0); self.assertLessEqual(self.m.edges["u_a"].closeness, 1.0)
        self.m.reset_relationship()
        self.assertEqual(self.m.edges["u_a"].trust, 0.5)
        self.assertEqual(self.m.characters["A"].emotion, "calm")

    def test_stale_expired_lookahead_discarded(self):
        c = self.m.select_lookahead(now_ms=1000000, world_revision=1)
        self.assertEqual(len(c), 0)
        self.assertTrue(all(x.discarded for x in self.m.lookahead))


class TestModelSmoke(unittest.TestCase):
    def test_trained_turn_mlp_loads_and_predicts(self):
        import torch
        from train_eval import MLP, MLPWithScaler, predict_torch
        b = torch.load(ROOT / "models/turn_control_mlp.pt", weights_only=False)
        sd = b["state_dict"]
        lins = sorted([(k, v) for k, v in sd.items() if k.startswith("mlp.net.") and k.endswith(".weight")], key=lambda kv: int(kv[0].split(".")[2]))
        d_in = lins[0][1].shape[1]; hidden = lins[0][1].shape[0]; out_dim = lins[-1][1].shape[0]
        m = MLP(d_in, out_dim, hidden); m.load_state_dict({k.replace("mlp.", ""): v for k, v in sd.items() if k.startswith("mlp.")})
        w = MLPWithScaler(m, sd["mean"].numpy(), sd["scale"].numpy()).eval()
        items = load_jsonl(ROOT / "data/pilot/test.jsonl")[:5]
        X = [turn_vector(x) for x in items]
        pred = predict_torch(w, X)
        self.assertEqual(len(pred), 5); self.assertTrue(all(0 <= int(p) < len(DECISIONS) for p in pred))
        self.assertEqual(len(TURN_FEATURES), d_in)

    def test_onnx_exported_and_checked(self):
        import onnx
        p = ROOT / "models/turn_control_mlp.onnx"
        self.assertTrue(p.exists())
        onnx.checker.check_model(onnx.load(str(p)))


if __name__ == "__main__":
    unittest.main(verbosity=2)

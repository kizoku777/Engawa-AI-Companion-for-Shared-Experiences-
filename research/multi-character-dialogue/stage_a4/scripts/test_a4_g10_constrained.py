#!/usr/bin/env python3
"""Tests for A4-G10: schema FSM, tokenizer mask, exact parser, and FAILCLOSED-002."""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")

import a4_g10_schema as S  # noqa: E402
import a4_g10_failclosed as FC  # noqa: E402

MODEL_DIR = (
    Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen2.5-0.5B-Instruct/snapshots"
    / "7ae557604adf67be50417f59c2c2f167def9a775"
)


def ev(**kw):
    base = {"speaker": "A", "kind": "observation", "text": "短い日本語", "emotion": "calm",
            "timing": 400, "reply_to": None}
    base.update(kw)
    return base


class TestSchemaAndFsm(unittest.TestCase):
    def test_exact_schema_accepts_and_rejects(self):
        self.assertIsNone(S.strict_schema_error(ev()))
        self.assertIsNone(S.strict_schema_error(ev(reply_to="user")))
        bads = [
            ev(speaker="Engawa"), ev(kind="reaction"), ev(emotion="neutral"),
            ev(timing=99), ev(timing=3001), ev(timing=True), ev(text=""),
            ev(text="   "), ev(reply_to=0), ev(extra=1),
            {k: v for k, v in ev().items() if k != "timing"},
        ]
        for b in bads:
            self.assertIsNotNone(S.strict_schema_error(b), b)

    def test_strict_parse_no_fences_or_fragments(self):
        valid = json.dumps([ev()], ensure_ascii=False, separators=(",", ":"))
        self.assertTrue(S.strict_parse_array(valid)["strict_schema_pass"])
        self.assertFalse(S.strict_parse_array("```json\n" + valid + "\n```")["strict_schema_pass"])
        self.assertFalse(S.strict_parse_array(valid[:-1])["strict_schema_pass"])
        self.assertFalse(S.strict_parse_array(json.dumps({"events": [ev()]}))["strict_schema_pass"])
        self.assertFalse(S.strict_parse_array(json.dumps([ev()] * 4))["strict_schema_pass"])
        self.assertFalse(S.strict_parse_array(valid + " x")["strict_schema_pass"])

    def test_fsm_accepts_1_2_3_events_and_rejects_invalid(self):
        fsm = S.SchemaFsm()
        for n in (1, 2, 3):
            raw = json.dumps([ev(text=f"発言{i}") for i in range(n)], ensure_ascii=False, separators=(",", ":"))
            st = fsm.start
            for ch in raw:
                st = fsm.step_char(st, ch)
                self.assertIsNotNone(st, (n, ch))
            self.assertTrue(fsm.is_done(st))
        bads = [
            json.dumps([ev()] * 4, ensure_ascii=False),
            json.dumps([ev(speaker="C")], ensure_ascii=False),
            json.dumps([ev(timing=3001)], ensure_ascii=False),
            json.dumps([ev()], ensure_ascii=False)[:-1],
            "[]",
            json.dumps({"events": [ev()]}, ensure_ascii=False),
        ]
        for raw in bads:
            st = fsm.start
            ok = True
            for ch in raw:
                st = fsm.step_char(st, ch)
                if st is None:
                    ok = False
                    break
            self.assertFalse(ok and fsm.is_done(st), raw)


class TestIncrementalParser(unittest.TestCase):
    def test_chunk_sizes_match_and_no_partial_emitted(self):
        raw = FC.make_valid_array(2)
        for cs in (1, 2, 5, 1000):
            p, emitted = FC.feed_chunked(raw, "array", cs)
            self.assertFalse(p.failed)
            self.assertEqual(len(emitted), 2)
            self.assertTrue(all(S.strict_schema_error(e) is None for e in emitted))
            self.assertTrue(p.array_closed)

    def test_truncated_array_counted_as_failure(self):
        raw = FC.make_valid_array(2)
        for cut in (1, 10, len(raw) - 1, len(raw) - 5):
            p, emitted = FC.feed_chunked(raw[:cut], "array", 3)
            self.assertTrue(p.failed, cut)
            self.assertTrue(all(S.strict_schema_error(e) is None for e in emitted))

    def test_cancel_incomplete_fails_and_emits_no_partial(self):
        raw = FC.make_valid_array(2)
        p = S.IncrementalJsonEventParser(container="array")
        emitted = p.feed_text(raw[:len(raw) // 2])
        p.cancel()
        emitted += p.finish()
        self.assertTrue(p.cancelled and p.failed)
        self.assertEqual(p.error_category, "cancelled")
        self.assertTrue(all(S.strict_schema_error(e) is None for e in emitted))

    def test_injected_stream_checks_pass(self):
        checks, failures = FC.injected_stream_checks()
        self.assertEqual(failures, [])
        self.assertGreater(checks["token_limit_prefix_truncations_checked"], 50)


class TestTokenizerMaskFeasibility(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not MODEL_DIR.exists():
            raise unittest.SkipTest("cached Qwen2.5-0.5B tokenizer not present")
        from transformers import AutoTokenizer
        cls.tok = AutoTokenizer.from_pretrained(str(MODEL_DIR), local_files_only=True)

    def test_mask_and_budget_forced_completion(self):
        import torch
        lp = S.ConstrainedSchemaLogitsProcessor(self.tok, eos_token_ids=[151645, 151643])
        lp._min_tokens_to_done(lp.fsm.start)
        # Start mask only permits valid array starts; invalid token is -inf.
        inp = torch.tensor([[10, 11]], dtype=torch.long)
        scores = lp(inp, torch.zeros((1, len(self.tok))))
        allowed = (scores[0].isfinite()).nonzero().squeeze(1).tolist()
        self.assertTrue(all(lp.tok_text[t].startswith("[") for t in allowed))
        self.assertTrue(torch.isinf(scores[0, self.tok.convert_tokens_to_ids("A")]))
        # Arbitrary allowed choices with max_new_tokens=104 must always close validly.
        for mult in (7919, 104729):
            lp.reset()
            lp.max_new_tokens = 104
            inp2 = torch.tensor([[10, 11]], dtype=torch.long)
            parts = []
            for step in range(104):
                s = lp(inp2, torch.zeros((1, len(self.tok))))
                if lp.state == lp.fsm.done:
                    break
                al = (s[0].isfinite()).nonzero().squeeze(1).tolist()
                tid = al[(step * mult) % len(al)]
                if tid in (151645, 151643):
                    break
                parts.append(lp.tok_text[tid])
                inp2 = torch.cat([inp2, torch.tensor([[tid]], dtype=torch.long)], dim=1)
            raw = "".join(parts)
            self.assertTrue(S.strict_parse_array(raw)["strict_schema_pass"], raw)
            self.assertLessEqual(len(parts), 104)


class TestFailClosedRawOutputs(unittest.TestCase):
    def test_g3_raw_outputs_fail_closed_no_malformed_emit(self):
        pts = FC.load_g3_raw_outputs()
        self.assertGreater(len(pts), 0)
        for item in pts:
            r = FC.check_raw_output(item["label"], item["raw"], item["container"])
            self.assertEqual(r["malformed_emitted_events"], 0, item["label"])
            self.assertEqual(r["failures"], [], item["label"])

    def test_g10_raw_outputs_and_mask_replay(self):
        if not FC.G10_RAW_PATH.exists():
            self.skipTest("G10 raw outputs not generated yet")
        summary = FC.run_failclosed()
        self.assertTrue(summary["all_failclosed_checks_passed"], summary["failures"][:10])
        self.assertEqual(summary["malformed_emitted_events_total"], 0)
        self.assertTrue(summary["complete_event_counts_match_reparse"])


if __name__ == "__main__":
    unittest.main()

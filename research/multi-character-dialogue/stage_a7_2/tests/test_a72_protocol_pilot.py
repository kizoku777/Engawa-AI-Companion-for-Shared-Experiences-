#!/usr/bin/env python3
"""Unit tests for Stage A7.2 G19-ALT-002/003 minimal plain-line protocols."""
from __future__ import annotations
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))
import prompts_a72 as P  # noqa: E402
import protocol_eval_a72 as EV  # noqa: E402


def load_scene(i=0):
    rows = [json.loads(l) for l in (ROOT / "data" / "scenarios_a72_protocol.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    return rows[i]


class ProtocolParserTests(unittest.TestCase):
    def test_p0_plain_assigns_speakers(self):
        r = P.parse_output("客足だけじゃないね。\nおかわり待ってるみたい。", "duo", "proto_plain")
        self.assertTrue(r["strict_parse"])
        self.assertEqual([x["speaker"] for x in r["lines"]], ["A", "B"])
        self.assertEqual(r["speaker_assignment"], "client_alternating_AB")
        r2 = P.parse_output("客足だけじゃないね。\nおかわり待ってるみたい。\n雨ひどいね。", "single", "proto_plain")
        self.assertTrue(r2["strict_parse"])
        self.assertEqual([x["speaker"] for x in r2["lines"]], ["A", "A", "A"])

    def test_p0_plain_rejects_labels_json_prose_fence_and_limits(self):
        for text, errpart in [
            ("A: 客足だけじゃないね。", "protocol_violation"),
            ("A|客足だけじゃないね。", "protocol_violation"),
            ('{"lines":[{"speaker":"A","text":"やあ"}]}', "protocol_violation"),
            ("```\n客足だけじゃないね。\n```", "protocol_violation"),
            ("- 客足だけじゃないね。", "protocol_violation"),
            ("1. 客足だけじゃないね。", "protocol_violation"),
            ("ツールは使いません。", "protocol_violation"),
            ("あ" * 61, "text_too_long"),
            ("1\n2\n3\n4\n5", "too_many_lines"),
            ("", "empty_output"),
        ]:
            r = P.parse_output(text, "duo", "proto_plain")
            self.assertFalse(r["strict_parse"], text)
            self.assertIn(errpart, str(r["error"]), text)

    def test_p1_labeled_parses_and_single_restricts_a(self):
        r = P.parse_output("A: やあ。\nB：どうも。", "duo", "proto_labeled")
        self.assertTrue(r["strict_parse"])
        self.assertEqual([(x["speaker"], x["text"]) for x in r["lines"]], [("A", "やあ。"), ("B", "どうも。")])
        self.assertEqual(r["speaker_assignment"], "labels")
        bad = P.parse_output("B: やあ。", "single", "proto_labeled")
        self.assertFalse(bad["strict_parse"])
        self.assertIn("invalid_speaker", str(bad["error"]))
        for text in ["やあ。", "A やあ。", "C: やあ。", "A: ", "A: ```x```"]:
            self.assertFalse(P.parse_output(text, "duo", "proto_labeled")["strict_parse"], text)

    def test_prompts_are_minimal_plain_line_protocols(self):
        sc = load_scene()
        p0 = P.build_prompt(sc, "P0_plain_lines")
        p1 = P.build_prompt(sc, "P1_labeled_lines")
        self.assertIn("【出力形式】1行に日本語の発言本文だけ", p0)
        self.assertNotIn('"lines"', p0)
        self.assertIn("クライアントが1行目=A", p0)
        self.assertIn("A:本文", p1)
        self.assertNotIn('"lines"', p1)


class ProtocolEvalTests(unittest.TestCase):
    def test_outcomes_and_incremental_replay(self):
        sc = load_scene()
        row = {
            "scenario_id": sc["id"], "method": "P0_plain_lines", "method_name": "P0_plain_lines",
            "assistant_text": "客足だけじゃないね。\nおかわり待ってるみたい。", "timed_out": False,
            "tokens": {"input": 100, "output": 20, "reasoning": 5, "total_accounted": 125},
            "wall_ms": 1000.0,
        }
        e = EV.evaluate_row(row, sc, split="paired_format")
        self.assertTrue(e["strict_parse"])
        self.assertEqual(e["attempt_outcome"], "strict_success")
        self.assertEqual([x["speaker"] for x in e["lines"]], ["A", "B"] if sc["mode"] == "duo" else ["A", "A"])
        self.assertTrue(e["incremental_compatible"])
        self.assertTrue(e["incremental"]["emitted_before_end"] >= 1)
        agg = EV.aggregate([e])
        self.assertEqual(agg["strict_n"], 1)
        self.assertEqual(agg["output_tokens_per_valid_line"]["all_attempt_tokens_over_strict_valid_lines"], 10.0)
        empty = dict(row, assistant_text="", timed_out=False)
        e2 = EV.evaluate_row(empty, sc, split="paired_format")
        self.assertEqual(e2["attempt_outcome"], "empty_output")
        timeout = dict(row, timed_out=True)
        e3 = EV.evaluate_row(timeout, sc, split="paired_format")
        self.assertEqual(e3["attempt_outcome"], "timeout")
        leak = dict(row, assistant_text="やったこと: ツールは使いませんでした。")
        e4 = EV.evaluate_row(leak, sc, split="paired_format")
        self.assertEqual(e4["attempt_outcome"], "contamination/meta_leak")
        agg4 = EV.aggregate([e, e2, e3, e4])
        self.assertEqual(agg4["strict_n"], 1)
        self.assertEqual(agg4["empty_output_rate_all_attempts"], 0.25)
        self.assertEqual(agg4["timeout_rate_all_attempts"], 0.25)
        self.assertEqual(agg4["meta_leak_rate_all_attempts"], 0.25)
        self.assertEqual(agg4["contract_strict_success_all_attempts"]["rate"], 0.25)

    def test_frozen_prereg_manifest_has_24_scenes_and_gate(self):
        man = json.loads((ROOT / "data" / "protocol_pilot_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(man["scenarios_total"], 24)
        self.assertEqual(man["modes"], {"duo": 12, "single": 12})
        self.assertEqual(len(man["paired_format_ids"]), 8)
        self.assertEqual(len(man["heldout_single_ids"]), 8)
        self.assertEqual(len(man["heldout_duo_ids"]), 8)
        self.assertEqual(man["gate"]["frozen_pipe_paired_strict_count"], 6)
        self.assertEqual(man["gate"]["frozen_json_full_paired_strict_count"], 6)
        self.assertEqual(man["gate"]["continue_rule"]["primary"].find(">= 7/8") >= 0, True)
        self.assertEqual(man["execution"]["paid_api_calls"], 0)
        self.assertEqual(man["execution"]["gpu_cu"], 0.0)
        self.assertTrue(man["execution"]["serial"])


if __name__ == "__main__":
    unittest.main()

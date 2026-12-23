#!/usr/bin/env python3
"""Synthetic regression tests for the Stage A7.2 metric contract (A7-CONTRACT-001)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
warnings.filterwarnings("ignore", category=ResourceWarning)
import contract_eval_a7_2 as ce  # noqa: E402


def scenario(sid="s1", mode="single", genre="action", user="どうする？"):
    return {
        "id": sid,
        "mode": mode,
        "genre": genre,
        "setting": "test scene",
        "persona_a": "A: test",
        "persona_b": "B: test" if mode == "duo" else "",
        "relationship": {},
        "emotion_a": "calm",
        "emotion_b": None,
        "screen": {
            "observation": "HP55 警告",
            "hud": {"hp": 55},
            "recent_change": "落下した",
            "prior_context": "",
        },
        "history": [],
        "memories": [],
        "user_utterance": user,
        "evidence_keywords": ["HP55", "警告"],
    }


def raw_row(sid="s1", method="D", mode="single", text="", strict=False, timed_out=False, parse_error=None, **extra):
    parsed = []
    if strict:
        parsed = [{"speaker": "A", "text": "危ない、HP55だ！"}]
    row = {
        "scenario_id": sid,
        "method": method,
        "method_name": f"{method}_test",
        "mode": mode,
        "genre": "action",
        "assistant_text": text,
        "strict_parse": strict,
        "timed_out": timed_out,
        "parse_error": parse_error,
        "parsed_lines": parsed,
        "line_count": len(parsed),
        "tokens": {"total_accounted": 10, "input": 5, "output": 5, "reasoning": 0, "cache_read": 0, "cache_write": 0},
        "wall_ms": 100.0,
    }
    row.update(extra)
    return row


def run_temp(rows, scenarios):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        rp = td / "raw.jsonl"
        sp = td / "scenarios.jsonl"
        rp.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        sp.write_text("\n".join(json.dumps(s, ensure_ascii=False) for s in scenarios) + "\n", encoding="utf-8")
        return ce.evaluate_rows([rp], sp)


class ContractClassificationTests(unittest.TestCase):
    def test_zero_parsed_lines_without_declaration_is_not_intended_silence(self):
        rows, _, _ = run_temp([raw_row(text="", strict=False, parse_error="empty_output")], [scenario()])
        r = rows[0]
        self.assertEqual(r["attempt_outcome"], "empty_output")
        self.assertFalse(r["intended_silence"])
        agg = ce.aggregate(rows)
        self.assertEqual(agg["intended_silence_n"], 0)
        self.assertNotIn("empty_silence_rate", agg)
        self.assertNotIn("meta_leak_rate", agg)

    def test_strict_zero_lines_without_declaration_is_not_intended_silence(self):
        row = raw_row(text='{"lines":[]}', strict=True)
        row["parsed_lines"] = []
        row["line_count"] = 0
        rows, _, _ = run_temp([row], [scenario()])
        r = rows[0]
        self.assertEqual(r["attempt_outcome"], "strict_success")
        self.assertFalse(r["intended_silence"])

    def test_explicit_validated_intended_silence_is_counted(self):
        row = raw_row(text='{"lines":[]}', strict=True, intended_silence=True)
        row["parsed_lines"] = []
        row["line_count"] = 0
        rows, _, _ = run_temp([row], [scenario(genre="quiet")])
        r = rows[0]
        self.assertTrue(r["intended_silence"])
        agg = ce.aggregate(rows)
        self.assertEqual(agg["intended_silence_n"], 1)
        self.assertEqual(agg["intended_silence_rate_all_attempts"], 1.0)
        self.assertEqual(agg["intended_silence_rate_given_strict"], 1.0)

    def test_declared_silence_with_nonempty_lines_is_not_intended_silence(self):
        rows, _, _ = run_temp([raw_row(text='{"lines":[{"speaker":"A","text":"やあ"}]}', strict=True, intended_silence=True)], [scenario()])
        self.assertFalse(rows[0]["intended_silence"])

    def test_declared_silence_on_failed_row_is_not_intended_silence(self):
        rows, _, _ = run_temp([raw_row(text="", strict=False, parse_error="empty_output", intended_silence=True)], [scenario()])
        self.assertFalse(rows[0]["intended_silence"])

    def test_timeout_empty_and_nonempty(self):
        rows, _, _ = run_temp([
            raw_row(sid="s1", text="", strict=False, timed_out=True, parse_error="empty_output"),
            raw_row(sid="s2", text='{"lines":[{"speaker":"A","text":"まって"}]}', strict=True, timed_out=True),
        ], [scenario("s1"), scenario("s2")])
        self.assertEqual([r["attempt_outcome"] for r in rows], ["timeout", "timeout"])
        self.assertEqual([r["attempt_suboutcome"] for r in rows], ["timeout_empty", "timeout_nonempty"])
        # strict_parse true but timed_out must NOT be strict_success
        self.assertEqual(ce.aggregate(rows)["strict_n"], 0)

    def test_contamination_meta_leak_variants(self):
        cases = [
            ("# Your Model\nProvider ID: opencode-go", "system_prompt_leak"),
            ("<tool DSML call>", "tool_dsml_leak"),
            ("やったこと: ファイルを確認しました", "meta_or_dev_prose"),
        ]
        rows = []
        for i, (txt, sub) in enumerate(cases):
            r = raw_row(sid=f"s{i}", text=txt, strict=False, parse_error="json_error:JSONDecodeError")
            rows.append(r)
        out, _, _ = run_temp(rows, [scenario(f"s{i}") for i in range(len(cases))])
        for r, (_, sub) in zip(out, cases):
            self.assertEqual(r["attempt_outcome"], "contamination/meta_leak")
            self.assertEqual(r["attempt_suboutcome"], sub)
        agg = ce.aggregate(out)
        self.assertEqual(agg["attempt_outcome_counts"]["contamination/meta_leak"], 3)
        self.assertEqual(agg["raw_text_contamination_meta_leak_rate_all_attempts"], 1.0)

    def test_parse_failure_variants(self):
        cases = [
            ('```json\n{"lines":[]}\n```', "code_fence_wrapped_json", "json_error:JSONDecodeError"),
            ('前置き {"lines":[]}', "prefixed_or_wrapped_json", "json_error:JSONDecodeError"),
            ("not json at all", "malformed_or_non_json", "json_error:JSONDecodeError"),
            ('{"lines":[{"speaker":"A","text":"x"}]}', "schema_rejection", "line_0_invalid_speaker:'ユキ'"),
        ]
        rows = []
        for i, (txt, _, pe) in enumerate(cases):
            rows.append(raw_row(sid=f"p{i}", text=txt, strict=False, parse_error=pe))
        out, _, _ = run_temp(rows, [scenario(f"p{i}") for i in range(len(cases))])
        for r, (_, sub, _) in zip(out, cases):
            self.assertEqual(r["attempt_outcome"], "parse_failure")
            self.assertEqual(r["attempt_suboutcome"], sub)

    def test_hit_cap_requires_explicit_indicator(self):
        rows = [
            raw_row(sid="h1", text='{"lines":[]}', strict=True, finish_reason="length"),
            raw_row(sid="h2", text="partial", strict=False, hit_cap=True),
            raw_row(sid="h3", text="partial", strict=False, parse_error="json_error:JSONDecodeError"),
        ]
        out, _, _ = run_temp(rows, [scenario("h1"), scenario("h2"), scenario("h3")])
        self.assertEqual([r["attempt_outcome"] for r in out], ["hit_cap", "hit_cap", "parse_failure"])
        self.assertEqual(out[0]["attempt_suboutcome"], "hit_cap_explicit")
        self.assertEqual(ce.aggregate(out)["attempt_outcome_counts"]["hit_cap"], 2)

    def test_other_fallback(self):
        rows, _, _ = run_temp([raw_row(text="???", strict=False, parse_error="weird_unknown_error")], [scenario()])
        self.assertEqual(rows[0]["attempt_outcome"], "other")

    def test_latest_wins_duplicate_handling(self):
        earlier = raw_row(method="D", text="", strict=False, parse_error="empty_output")
        later = raw_row(method="D", text='{"lines":[{"speaker":"A","text":"危ない、HP55だ！"}]}', strict=True)
        rows, _, dups = run_temp([earlier, later], [scenario()])
        self.assertEqual(dups, 1)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["attempt_outcome"], "strict_success")

    def test_all_attempt_vs_strict_conditional_denominators(self):
        rows_in = [
            raw_row(sid="s1", method="D", text='{"lines":[{"speaker":"A","text":"危ない、HP55だ！"}]}', strict=True),
            raw_row(sid="s2", method="D", text="", strict=False, parse_error="empty_output"),
        ]
        out, _, _ = run_temp(rows_in, [scenario("s1"), scenario("s2")])
        agg = ce.aggregate(out)
        self.assertEqual(agg["n_all_attempts"], 2)
        self.assertEqual(agg["strict_n"], 1)
        self.assertEqual(agg["strict_parse_rate"], 0.5)
        self.assertEqual(agg["screen_grounded_rate_all_attempts"], 0.5)
        self.assertEqual(agg["screen_grounded_rate_given_strict"], 1.0)
        self.assertEqual(agg["user_reply_rate_all_attempts"], 0.5)
        self.assertEqual(agg["user_reply_rate_given_strict"], 1.0)
        # failed row rule score is 0 for non-quiet genre; strict row gets full score
        self.assertLess(agg["mean_rule_score_100_all_attempts"], agg["mean_rule_score_100_given_strict"])

    def test_duo_conditional_denominator(self):
        duo_text = '{"lines":[{"speaker":"A","text":"危ない、HP55だ！"},{"speaker":"B","text":"下がって！"}]}'
        row_ok = raw_row(sid="d1", method="E", mode="duo", text=duo_text, strict=True)
        row_ok["parsed_lines"] = [{"speaker": "A", "text": "危ない、HP55だ！"}, {"speaker": "B", "text": "下がって！"}]
        row_ok["line_count"] = 2
        row_fail = raw_row(sid="d2", method="E", mode="duo", text="", strict=False, parse_error="empty_output")
        out, _, _ = run_temp([row_ok, row_fail], [scenario("d1", mode="duo"), scenario("d2", mode="duo")])
        agg = ce.aggregate(out)
        self.assertEqual(agg["duo_both_speakers_rate_all_attempts"], 0.5)
        self.assertEqual(agg["duo_both_speakers_rate_given_strict"], 1.0)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Unit tests for A4 latency benchmark core/parsers/scheduler (CPU only; no GPU/API)."""
from __future__ import annotations
import hashlib
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C
import run_a4_latency_bench as RLB

CAPS = (24, 48, 64, 96, 128)
MODES = ("single", "duo")
N_UTTERANCE_COUNTS = (1, 2, 3, 4)


def _token_proxy(text: str) -> int:
    """Dependency-free deterministic token proxy used only for regressions.

    Counts CJK characters, alphanumeric runs, and punctuation marks as one
    token each. Actual local Qwen tokenizer measurements are produced by
    `a4_g18_e0_preflight.py` and written to `results/g18_e0_preflight.json`.
    """
    return len(re.findall(r"[A-Za-z0-9_]+|[\u3040-\u30ff\u3400-\u9fff]|[^\s]", text))


def _prompt_fingerprint(sys_text: str, user_text: str) -> str:
    return hashlib.sha256((sys_text + "\0" + user_text).encode("utf-8")).hexdigest()


class _StubLogits:
    """1x1-vocab look-alike supporting `logits[0, -1, :]` without torch."""

    def __getitem__(self, _key):
        return self


def _stub_stream_engine(payload: str):
    """Minimal HFStreamEngine stand-in for parser/finalize regression tests.

    No torch/model load: deterministic one-character decode tokens followed by
    an EOS stop token. Exercises the real HFStreamEngine.generate_request path.
    """
    chars = list(payload)
    mapping = {i + 1: ch for i, ch in enumerate(chars)}
    tokens = [i + 1 for i in range(len(chars))] + [9999]
    it = iter(tokens)
    eng = object.__new__(RLB.HFStreamEngine)
    eng.model_name = "stub-model"
    eng.gpu_name = "CPU"
    eng.cuda = False
    eng.capability = None
    eng.compute_dtype = "stub32"
    eng.transformers_version = "stub"
    eng.load_4bit = False
    eng.device = "cpu"
    eng.stop_ids = {9999}
    eng.torch = SimpleNamespace(
        manual_seed=lambda *a, **k: None,
        tensor=lambda *a, **k: None,
        long=0,
        cuda=SimpleNamespace(manual_seed_all=lambda *a, **k: None),
    )
    eng.tok = SimpleNamespace(
        decode=lambda ids, skip_special_tokens=True: "".join(mapping[i] for i in ids if i in mapping)
    )
    eng._prepare_inputs = lambda sys_text, user_text: (
        None, None, {"prompt_tokens_total": 10, "prefill_tokens": 10, "prefix_cache_hit": False}
    )
    eng._clone_cache_arg = lambda entry: None
    eng._sync = lambda: None
    eng._sample = lambda logits, temperature, top_p: next(it)
    eng._forward = lambda input_ids, past: SimpleNamespace(logits=_StubLogits(), past_key_values=None)
    return eng


class TestPromptConstruction(unittest.TestCase):
    def test_format_instructions_once_for_all_formats_modes_and_caps(self):
        for scenario in C.SCENARIOS:
            for mode in MODES:
                sc = C.scenario_for_mode(scenario, mode)
                for fmt in C.FORMAT_KEYS:
                    instr = C.FORMAT_INSTRUCTIONS[fmt]
                    for n in N_UTTERANCE_COUNTS:
                        sys_text, user_text = C.build_prompt(sc, fmt, n_utterances=n)
                        combined = sys_text + "\n" + user_text
                        self.assertEqual(sys_text, C.SYSTEM_PROMPT, (scenario["id"], mode, fmt))
                        self.assertNotIn(instr, sys_text)
                        self.assertEqual(user_text.count(instr), 1, (scenario["id"], mode, fmt, n))
                        self.assertEqual(combined.count(instr), 1, (scenario["id"], mode, fmt, n))
                        self.assertEqual(combined.count("【出力形式】"), 1, (scenario["id"], mode, fmt, n))

    def test_prompt_token_count_regression_no_duplicate_format_block(self):
        checked = 0
        for scenario in C.SCENARIOS:
            for mode in MODES:
                sc = C.scenario_for_mode(scenario, mode)
                for fmt in C.FORMAT_KEYS:
                    sys_text, user_text = C.build_prompt(sc, fmt, n_utterances=3)
                    fixed = sys_text + "\n" + user_text
                    instr = C.FORMAT_INSTRUCTIONS[fmt]
                    legacy_sys = C.SYSTEM_PROMPT + ("\n" + instr if fmt in ("ndjson", "custom") else "")
                    legacy = legacy_sys + "\n" + user_text
                    if fmt in ("ndjson", "custom"):
                        self.assertLess(_token_proxy(fixed), _token_proxy(legacy), (scenario["id"], mode, fmt))
                        self.assertEqual(_token_proxy(fixed), _token_proxy(legacy) - _token_proxy(instr))
                    else:
                        self.assertEqual(_token_proxy(fixed), _token_proxy(legacy))
                    checked += 1
        self.assertEqual(checked, len(C.SCENARIOS) * len(MODES) * len(C.FORMAT_KEYS))

    def test_prompt_equalized_across_caps_formats_and_modes(self):
        for scenario in C.SCENARIOS:
            for mode in MODES:
                sc = C.scenario_for_mode(scenario, mode)
                for fmt in C.FORMAT_KEYS:
                    fingerprints_by_cap = {}
                    token_counts_by_cap = {}
                    for cap in CAPS:
                        # `cap` is a decode-budget setting and intentionally not an input to
                        # build_prompt(); recording it here proves the request text is equal.
                        sys_text, user_text = C.build_prompt(sc, fmt, n_utterances=3)
                        fingerprints_by_cap[cap] = _prompt_fingerprint(sys_text, user_text)
                        token_counts_by_cap[cap] = _token_proxy(sys_text + "\n" + user_text)
                    self.assertEqual(len(set(fingerprints_by_cap.values())), 1, (scenario["id"], mode, fmt))
                    self.assertEqual(len(set(token_counts_by_cap.values())), 1, (scenario["id"], mode, fmt))
                    sys_text, user_text = C.build_prompt(sc, fmt, n_utterances=3)
                    if mode == "single":
                        self.assertNotIn("【キャラクターB】", user_text)
                        if scenario.get("persona_b"):
                            self.assertNotIn(scenario["persona_b"], user_text)
                    else:
                        self.assertIn("【キャラクターB】", user_text)


class TestParsers(unittest.TestCase):
    def test_json_min_streaming_complete(self):
        p = C.make_parser("json_min")
        full = '{"e":[{"s":"A","t":"足場が崩れた！"},{"s":"B","t":"下が危ないぞ。"}]}'
        got = []
        for ch in [full[:12], full[12:30], full[30:]]:
            got += p.feed(ch)
        self.assertEqual([e["speaker"] for e in got], ["A", "B"])
        r = p.finalize(hit_cap=False)
        self.assertTrue(r["strict_parse_valid"])
        self.assertTrue(r["strict_success"])
        self.assertEqual(r["meaningful_count"], 2)

    def test_json_min_truncated_is_not_repaired(self):
        p = C.make_parser("json_min")
        p.feed('{"e":[{"s":"A","t":"足場が崩れた！"},{"s":"B","t":"下が危ない')
        r = p.finalize(hit_cap=True)
        self.assertFalse(r["strict_parse_valid"])
        self.assertFalse(r["strict_success"])
        self.assertTrue(r["hit_cap"])
        self.assertEqual(len(r["events"]), 1)

    def test_json_min_single_utterance_not_success(self):
        p = C.make_parser("json_min")
        p.feed('{"e":[{"s":"A","t":"足場が崩れた！"}]}')
        r = p.finalize(hit_cap=False)
        self.assertTrue(r["strict_parse_valid"])
        self.assertFalse(r["strict_success"])  # <2 meaningful utterances

    def test_ndjson_streaming_and_truncated_tail(self):
        p = C.make_parser("ndjson")
        got = p.feed('{"s":"A","t":"まずい、崩れる！"}\n{"s":"B","t":"走って！')
        self.assertEqual(len(got), 1)
        r = p.finalize(hit_cap=True)
        self.assertFalse(r["strict_parse_valid"])
        self.assertFalse(r["strict_success"])
        self.assertEqual(len(r["events"]), 1)

    def test_ndjson_success(self):
        p = C.make_parser("ndjson")
        p.feed('{"s":"A","t":"まずい、崩れる！"}\n{"s":"B","t":"走って！"}\n')
        r = p.finalize(hit_cap=False)
        self.assertTrue(r["strict_parse_valid"])
        self.assertTrue(r["strict_success"])

    def test_custom_streaming(self):
        p = C.make_parser("custom")
        got = []
        got += p.feed("A|足場が崩れた！\n")
        got += p.feed("B|下が危ないってば。\n")
        self.assertEqual([(e["speaker"], e["text"]) for e in got],
                         [("A", "足場が崩れた！"), ("B", "下が危ないってば。")])
        r = p.finalize(hit_cap=False)
        self.assertTrue(r["strict_success"])

    def test_custom_truncated_incomplete_tail_rejected(self):
        p = C.make_parser("custom")
        got = p.feed("A|足場が崩れた！\nB|下が危ないってば、")
        self.assertEqual(len(got), 1)
        r = p.finalize(hit_cap=True)
        self.assertFalse(r["strict_success"])
        self.assertEqual(len(r["events"]), 1)

    def test_custom_rejects_json_or_bullets(self):
        p = C.make_parser("custom")
        p.feed('A|{"s":"A","t":"だめ"}\n')
        r = p.finalize(hit_cap=False)
        self.assertFalse(r["strict_success"])
        self.assertEqual(len(r["events"]), 0)

    def test_single_mode_rejects_non_a_speaker_all_formats(self):
        cases = [
            ("json_min", '{"e":[{"s":"A","t":"二位だよ！"},{"s":"B","t":"二位だよ！"}]}'),
            ("ndjson", '{"s":"A","t":"二位だよ！"}\n{"s":"B","t":"二位だよ！"}\n'),
            ("custom", "A|二位だよ！\nB|二位だよ！\n"),
        ]
        for fmt, raw in cases:
            with self.subTest(fmt=fmt):
                p = C.make_parser(fmt, mode="single")
                p.feed(raw)
                r = p.finalize(hit_cap=False)
                self.assertIn("B", r["disallowed_speakers"], (fmt, r))
                self.assertFalse(r["strict_parse_valid"], fmt)
                self.assertFalse(r["strict_success"], fmt)
                self.assertEqual([e["speaker"] for e in r["events"]], ["A"], fmt)
                self.assertTrue(any("disallowed_speaker" in str(e) for e in r["parse_errors"]), (fmt, r["parse_errors"]))
                # Duo mode remains A/B-compatible.
                pd = C.make_parser(fmt, mode="duo")
                pd.feed(raw)
                rd = pd.finalize(hit_cap=False)
                self.assertTrue(rd["strict_parse_valid"], fmt)
                self.assertEqual([e["speaker"] for e in rd["events"]], ["A", "B"], fmt)

    def test_custom_rejected_or_incomplete_line_is_never_strict_success(self):
        # A rejected line (bullet prefix) must invalidate the whole document,
        # even when two other lines are valid meaningful utterances.
        p = C.make_parser("custom", mode="single")
        p.feed("A|足場が崩れた！\nA|・下が危ない！\nA|急いで逃げよう！\n")
        r = p.finalize(hit_cap=False)
        self.assertFalse(r["strict_parse_valid"])
        self.assertFalse(r["strict_success"])
        self.assertIn("non_plain_text", r["parse_errors"])
        self.assertEqual(len(r["events"]), 2)
        # An unterminated incomplete final line is truncation, not success.
        p = C.make_parser("custom", mode="single")
        p.feed("A|足場が崩れた！\nA|急いで逃げよう！\nA|下が危ないってば、")
        r = p.finalize(hit_cap=False)
        self.assertFalse(r["strict_parse_valid"])
        self.assertFalse(r["strict_success"])
        self.assertIn("incomplete_tail", r["parse_errors"])
        # Placeholder text is also rejected strictly.
        p = C.make_parser("custom", mode="single")
        p.feed("A|足場が崩れた！\nA|<本文>\nA|急いで逃げよう！\n")
        r = p.finalize(hit_cap=False)
        self.assertFalse(r["strict_parse_valid"])
        self.assertFalse(r["strict_success"])

    def test_json_min_strict_schema_rejects_extra_keys_and_non_string_text(self):
        bad_docs = [
            '{"e":[{"s":"A","t":"足場が崩れた！"},{"x":1},{"s":"A","t":"急いで逃げよう！"}]}',
            '{"e":[{"s":"A","t":"足場が崩れた！"},{"s":"A","t":12345}]}',
            '{"e":[{"s":"A","t":"足場が崩れた！","x":1},{"s":"A","t":"急いで逃げよう！"}]}',
            '{"e":[{"s":"A","t":"足場が崩れた！"},{"s":"A","t":"急いで逃げよう！"}],"extra":1}',
        ]
        for raw in bad_docs:
            with self.subTest(raw=raw):
                p = C.make_parser("json_min", mode="single")
                p.feed(raw)
                r = p.finalize(hit_cap=False)
                self.assertFalse(r["strict_parse_valid"], raw)
                self.assertFalse(r["strict_success"], raw)
                self.assertIsNotNone(r["strict_error"], raw)

    def test_ndjson_strict_schema_rejects_extra_key_or_non_string_text(self):
        for raw in (
            '{"s":"A","t":"足場が崩れた！"}\n{"s":"A","t":12345}\n',
            '{"s":"A","t":"足場が崩れた！"}\n{"s":"A","t":"急いで逃げよう！","x":1}\n',
        ):
            with self.subTest(raw=raw):
                p = C.make_parser("ndjson", mode="single")
                p.feed(raw)
                r = p.finalize(hit_cap=False)
                self.assertFalse(r["strict_parse_valid"], raw)
                self.assertFalse(r["strict_success"], raw)
                self.assertEqual([e["text"] for e in r["events"]], ["足場が崩れた！"], raw)


class TestRunnerFinalizeAndSingleMode(unittest.TestCase):
    def test_unterminated_final_ndjson_and_custom_line_sets_first_timings(self):
        for fmt, payload in (("ndjson", '{"s":"A","t":"今って何位？"}'), ("custom", "A|今って何位？")):
            with self.subTest(fmt=fmt):
                eng = _stub_stream_engine(payload)
                rec = eng.generate_request(
                    C.SCENARIOS[1], fmt, 48, "single", 20261223, timeout_s=8.0,
                    temperature=0.0, top_p=1.0, stop_after_utterances=4,
                    request_key="k", n_utterances=3,
                )
                self.assertEqual([e["text"] for e in rec["events"]], ["今って何位？"])
                self.assertIsNotNone(rec["first_utterance_ms"])
                self.assertIsNotNone(rec["first_meaningful_ms"])
                self.assertEqual(rec["first_utterance_ms"], rec["first_meaningful_ms"])
                self.assertEqual(rec["first_utterance_ms"], rec["event_arrivals_ms"][0])
                self.assertTrue(rec["failure"])
                self.assertIn("lt2_meaningful_utterances", rec["failure_reasons"])
                # Verbatim question echo is not credited as a user reply.
                self.assertFalse(rec["user_reply_heuristic"])
                self.assertTrue(rec["user_question_echo"])

    def test_runner_rejects_non_a_speaker_in_single_mode(self):
        cases = [
            ("json_min", '{"e":[{"s":"A","t":"二位だよ！"},{"s":"B","t":"二位だよ！"}]}'),
            ("ndjson", '{"s":"A","t":"二位だよ！"}\n{"s":"B","t":"二位だよ！"}\n'),
            ("custom", "A|二位だよ！\nB|二位だよ！\n"),
        ]
        for fmt, payload in cases:
            with self.subTest(fmt=fmt):
                eng = _stub_stream_engine(payload)
                rec = eng.generate_request(
                    C.SCENARIOS[1], fmt, 200, "single", 20261223, timeout_s=8.0,
                    temperature=0.0, top_p=1.0, stop_after_utterances=4,
                    request_key="k", n_utterances=3,
                )
                self.assertTrue(rec["failure"], fmt)
                self.assertFalse(rec["strict_success"], fmt)
                self.assertIn("B", rec["disallowed_speakers"], fmt)
                self.assertTrue(all(e["speaker"] == "A" for e in rec["events"]), fmt)
                self.assertTrue(
                    any("disallowed_speaker" in str(r) for r in rec["failure_reasons"]),
                    (fmt, rec["failure_reasons"]),
                )


class TestMeaningfulness(unittest.TestCase):
    def test_fillers_rejected(self):
        for t in ["", "あ", "うん", "うん。", "なるほど", "……", "！？", "<本文>", "短い発言", "本文"]:
            self.assertFalse(C.is_meaningful_utterance(t), t)
        for t in ["足場が崩れた！", "今の魚、大きかった？", "まずい、下が崩れる"]:
            self.assertTrue(C.is_meaningful_utterance(t), t)

    def test_completeness(self):
        self.assertTrue(C.text_is_semantically_complete("足場が崩れた！"))
        self.assertTrue(C.text_is_semantically_complete("今の魚、大きかった？"))
        self.assertTrue(C.text_is_semantically_complete("やばい"))
        self.assertFalse(C.text_is_semantically_complete("下が危ないってば、"))
        self.assertFalse(C.text_is_semantically_complete("下が危な"))
        self.assertFalse(C.text_is_semantically_complete("これは"))
        self.assertFalse(C.text_is_semantically_complete("開いた「扉"))


class TestMetadataAndScheduler(unittest.TestCase):
    def setUp(self):
        self.events = [
            {"speaker": "A", "text": "足場が崩れた！", "meaningful": True, "complete": True},
            {"speaker": "B", "text": "下が危ないってば。", "meaningful": True, "complete": True},
            {"speaker": "A", "text": "急いで戻ろう。", "meaningful": True, "complete": True},
        ]

    def test_local_metadata_no_llm(self):
        md = C.infer_local_metadata("足場が崩れた！", "A", {"tension": 9})
        self.assertEqual(md["source"], "local_rules_v1_no_llm")
        self.assertIn(md["emotion"], ("tense", "excited", "amused", "calm"))
        self.assertTrue(150 <= md["gap_ms"] <= 600)
        self.assertTrue(md["expires_on_screen_change"])
        self.assertGreater(md["display_ms"], 0)

    def test_display_gap_target(self):
        # All ready immediately -> display gaps must be within 150..600ms.
        sched = C.schedule_display(self.events, [0, 0, 0])
        self.assertEqual(len(sched["display_gaps_actual_ms"]), 2)
        for g in sched["display_gaps_actual_ms"]:
            self.assertTrue(150 <= g <= 600, g)
        self.assertEqual(sched["gap_within_target_rate"], 1.0)

    def test_slow_arrival_recorded(self):
        sched = C.schedule_display(self.events, [0, 1200, 2500])
        self.assertEqual(sched["display_times_ms"][1], 1200)
        self.assertGreater(sched["display_gaps_actual_ms"][0], 600)
        self.assertLess(sched["gap_within_target_rate"], 1.0)

    def test_quality_repetition_and_user_reply(self):
        sc = C.SCENARIOS[1]
        fake = {"events": [
            {"speaker": "A", "text": "今2位だよ！", "meaningful": True},
            {"speaker": "B", "text": "今2位だよ！", "meaningful": True},
        ]}
        q = C.quality_heuristics(fake, sc)
        self.assertTrue(q["user_reply_heuristic"])
        self.assertTrue(q["repetition_flag"])

    def test_user_reply_rejects_verbatim_question_echo(self):
        sc = C.scenario_for_mode(C.SCENARIOS[1], "single")
        for echo in ("今って何位？", "今って何位", " 今って何位? "):
            with self.subTest(echo=echo):
                fake = {"events": [
                    {"speaker": "A", "text": echo, "meaningful": True},
                    {"speaker": "A", "text": "二位だよ！", "meaningful": True},
                ]}
                q = C.quality_heuristics(fake, sc)
                self.assertFalse(q["user_reply_heuristic"], echo)
                self.assertTrue(q["user_question_echo"], echo)
        fake_ok = {"events": [
            {"speaker": "A", "text": "今2位だよ！", "meaningful": True},
            {"speaker": "A", "text": "追い上げるよ！", "meaningful": True},
        ]}
        q_ok = C.quality_heuristics(fake_ok, sc)
        self.assertTrue(q_ok["user_reply_heuristic"])
        self.assertFalse(q_ok["user_question_echo"])

    def test_quality_flags_single_mode_speaker_violation(self):
        sc = C.scenario_for_mode(C.SCENARIOS[0], "single")
        fake = {"events": [
            {"speaker": "A", "text": "足場が崩れた！", "meaningful": True},
            {"speaker": "B", "text": "下が危ない！", "meaningful": True},
        ]}
        q = C.quality_heuristics(fake, sc)
        self.assertTrue(q["single_mode_speaker_violation"])

    def test_percentile(self):
        self.assertEqual(C.percentile([1, 2, 3, 4, 5], 50), 3.0)
        self.assertAlmostEqual(C.percentile([1, 2, 3, 4, 5], 95), 4.8)
        self.assertIsNone(C.percentile([], 50))

    def test_summary_stratified(self):
        rows = [
            {"cap": 24, "format": "custom", "mode": "duo", "first_meaningful_ms": 500, "full_generation_ms": 1500, "strict_success": True, "failure": False, "timeout": False, "gap_within_target_rate": 1.0, "user_question_present": False, "screen_grounded_heuristic": True, "repetition_flag": False, "mean_chars": 12},
            {"cap": 24, "format": "custom", "mode": "duo", "first_meaningful_ms": 1200, "full_generation_ms": 3500, "strict_success": False, "failure": True, "timeout": True, "gap_within_target_rate": 0.0, "user_question_present": False, "screen_grounded_heuristic": False, "repetition_flag": True, "mean_chars": 10},
        ]
        s = C.summarize(rows)
        self.assertEqual(s["overall"]["n"], 2)
        self.assertEqual(s["overall"]["failures"], 1)
        self.assertIn("cap=24|fmt=custom|mode=duo", s["by_config"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

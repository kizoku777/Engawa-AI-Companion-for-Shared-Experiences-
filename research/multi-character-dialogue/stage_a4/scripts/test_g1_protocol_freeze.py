#!/usr/bin/env python3
"""CPU-only regression tests for the G1 render/gate closure patch.

No GPU, no real model calls, no network, no paid API. The runner main() tests
use a deterministic in-process stub for _load_teacher/_generate_batch.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
for _p in (HERE, RESEARCH_DIR / "stage_a3" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import g1_adversarial_calibration as calib  # noqa: E402
import g1_eval_indep as indep  # noqa: E402
import g1_eval_prep as prep  # noqa: E402
import g1_run_single_event as runner  # noqa: E402
import g1_visibility as visibility  # noqa: E402


def _stub_generate_batch(raw_factory):
    calls = {"prompts": []}

    def _generate(tok, model, prompts, max_new_tokens, temperature, top_p):
        calls["prompts"].extend(list(prompts))
        out = []
        for prompt in prompts:
            out.append(
                {
                    "raw": raw_factory(prompt),
                    "tokens_in": 1,
                    "tokens_out": 1,
                    "seconds": 0.0,
                }
            )
        return out

    return _generate, calls


class TestG1VisibilitySelector(unittest.TestCase):
    def test_both_renderers_share_single_selector(self):
        self.assertIs(prep.visible_events_for_row, visibility.visible_events_for_row)
        self.assertIs(runner.visible_events_for_row, visibility.visible_events_for_row)

    def test_d_a4_empty_displayed_never_falls_back_to_parsed(self):
        row = {
            "context_id": "g1_c001",
            "method": "D_A4",
            "turn": 1,
            "user_text": "今のキャラ誰？",
            "parsed": [{"speaker": "A", "text": "HIDDEN_DUPLICATE_TEXT"}],
            "displayed_this_turn": [],
        }
        self.assertEqual(prep.visible_events_for_row(row), [])
        self.assertEqual(runner.visible_events_for_row(row), [])
        visible = {
            "context_id": "g1_c001",
            "method": "D_A4",
            "turn": 0,
            "user_text": None,
            "parsed": [{"speaker": "A", "text": "VISIBLE_TEXT"}],
            "displayed_this_turn": [{"speaker": "A", "text": "VISIBLE_TEXT"}],
        }
        for renderer in (runner.render_blinded_dialogue, prep.render_conversation):
            text = renderer([row, visible])
            self.assertNotIn("HIDDEN_DUPLICATE_TEXT", text)
            self.assertIn("VISIBLE_TEXT", text)
            self.assertIn("ユーザー: 今のキャラ誰？", text)

    def test_sentinel_fallbacks_for_legacy_rows(self):
        legacy = {"method": "D_A4", "turn": 0, "parsed": [{"speaker": "A", "text": "legacy"}]}
        self.assertEqual(visibility.visible_events_for_row(legacy)[0]["text"], "legacy")
        accepted = dict(legacy, displayed_this_turn=None, accepted=[{"speaker": "B", "text": "accepted"}])
        self.assertEqual(visibility.visible_events_for_row(accepted)[0]["text"], "accepted")
        empty_accepted = dict(legacy, accepted=[])
        self.assertEqual(visibility.visible_events_for_row(empty_accepted), [])
        malformed = dict(legacy, displayed_this_turn="not-a-list")
        self.assertEqual(visibility.visible_events_for_row(malformed), [])


class TestG1RunnerMockedMain(unittest.TestCase):
    def _run_main(self, tmpdir: Path, n_ctx: int, raw_factory, batch_size: int = 1):
        out = tmpdir / "rows.jsonl"
        argv = [
            "g1_run_single_event.py",
            "--out",
            str(out),
            "--n-ctx",
            str(n_ctx),
            "--batch-size",
            str(batch_size),
        ]
        generate, calls = _stub_generate_batch(raw_factory)
        with mock.patch.object(runner, "_load_teacher", return_value=(None, None, None)), mock.patch.object(
            runner, "_generate_batch", side_effect=generate
        ), mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            runner.main()
        rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line.strip()]
        summary = json.loads(Path(str(out).replace(".jsonl", ".summary.json")).read_text(encoding="utf-8"))
        return rows, summary, calls["prompts"]

    def test_mocked_main_retry_suppression_loop_hides_unresolved_duplicates(self):
        with tempfile.TemporaryDirectory() as td:
            rows, summary, prompts = self._run_main(
                Path(td), 1, lambda prompt: "同じ一言です。", batch_size=1
            )
            self.assertEqual(len(rows), 9)
            self.assertEqual(summary["records"], 9)
            self.assertGreaterEqual(summary["near_duplicate_guard"]["rejections"], 4)
            self.assertEqual(summary["near_duplicate_guard"]["unresolved"], 2)

            d4 = sorted([r for r in rows if r["method"] == "D_A4"], key=lambda r: r["turn"])
            self.assertEqual([r["turn"] for r in d4], [0, 1, 2])
            self.assertEqual([bool(r["displayed_this_turn"]) for r in d4], [True, False, False])
            for r in d4[1:]:
                self.assertEqual(r["displayed_this_turn"], [])
                self.assertTrue(r["parsed"])
                self.assertEqual(r["parsed"][0]["text"], "同じ一言です。")
                self.assertTrue(r["near_duplicate_guard"]["violation_unresolved"])
                self.assertFalse(r["near_duplicate_guard"]["passed"])
                self.assertEqual(r["near_duplicate_guard"]["retries"], runner.MAX_NEAR_DUPLICATE_RETRIES)

            for renderer in (runner.render_blinded_dialogue, prep.render_conversation):
                text = renderer(d4)
                self.assertEqual(text.count("同じ一言です。"), 1)
            # Hidden turn-1 duplicate must not enter the D_A4 turn-2 history prompt.
            d4_prompts = [p for p in prompts if "類似度0.80以上" in p]
            self.assertTrue(d4_prompts)
            for prompt in d4_prompts:
                self.assertLessEqual(prompt.count("同じ一言です。"), 1)


class TestG1StubModelEndToEnd(unittest.TestCase):
    def test_main_rows_both_renderers_judge_and_human_contracts(self):
        counter = {"n": 0}
        duplicate = "反復する一言です。"

        def raw_factory(prompt: str) -> str:
            if "類似度0.80以上" in prompt:
                return duplicate
            counter["n"] += 1
            return f"場面に合った固有の発言{counter['n']}番です。"

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            out = tmp / "rows.jsonl"
            argv = [
                "g1_run_single_event.py",
                "--out",
                str(out),
                "--n-ctx",
                "16",
                "--batch-size",
                "2",
            ]
            generate, _ = _stub_generate_batch(raw_factory)
            with mock.patch.object(runner, "_load_teacher", return_value=(None, None, None)), mock.patch.object(
                runner, "_generate_batch", side_effect=generate
            ), mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
                runner.main()

            rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line.strip()]
            summary = json.loads(Path(str(out).replace(".jsonl", ".summary.json")).read_text(encoding="utf-8"))
            self.assertEqual(len(rows), 144)
            self.assertEqual(summary["records"], 144)
            self.assertEqual(summary["near_duplicate_guard"]["unresolved"], 32)
            self.assertEqual(summary["near_duplicate_guard"]["rejections"], 64)

            # 1) Both blind renderers agree and never leak unresolved duplicates.
            samples, contexts, status, missing = prep.build_blind_items(16, prep.DEFAULT_SEED, out)
            self.assertEqual(status, "POPULATED_FROM_G1_SINGLE_EVENT_OUTPUTS")
            self.assertEqual(missing, [])
            self.assertEqual(len(samples), 48)
            self.assertEqual(len(contexts), 16)
            by_cm = {}
            for row in rows:
                by_cm.setdefault((row["context_id"], row["method"]), []).append(row)
            for sample in samples:
                cm_rows = by_cm[(sample["context_id"], sample["method"])]
                blind_runner = runner.render_blinded_dialogue(cm_rows)
                blind_prep = prep.render_conversation(cm_rows)
                self.assertEqual(blind_runner, blind_prep)
                self.assertEqual(blind_runner, sample["dialogue"])
                self.assertNotIn("D_A4", blind_runner)
                self.assertNotIn("C_normal", blind_runner)
                if sample["method"] == "D_A4":
                    self.assertEqual(blind_runner.count(duplicate), 1)
                for row in cm_rows:
                    if row["displayed_this_turn"] == []:
                        self.assertEqual(prep.visible_events_for_row(row), [])
                        self.assertEqual(runner.visible_events_for_row(row), [])

            # 2) Judge contract accepts the 48 blind items structurally (synthetic scores, no model calls).
            judge_items = []
            for sample in samples:
                user_present = bool(sample["has_user_turn"])
                judge_items.append(
                    {
                        "context_id": sample["context_id"],
                        "method": sample["method"],
                        "judge_model": "meta-llama/Llama-3.1-8B-Instruct",
                        "user_present": user_present,
                        "user_texts": ["今のキャラ誰？"] if user_present else [],
                        "parse_ok": True,
                        "scores": {
                            "naturalness_jp": 4,
                            "coherence": 4,
                            "repetition": 4,
                            "overall_g1": 4,
                            "example_mimicry": False,
                            "incoherence_flag": False,
                            "meta_leakage_flag": False,
                            "user_reply_quality": 4 if user_present else None,
                            "reason": "自然な日本語で文脈に沿って応答している",
                        },
                    }
                )
            screening = calib.golden_screening_flags()
            judge_gate = indep.apply_judge_gates(judge_items, screening)
            self.assertTrue(judge_gate["judge_gate_passed"])

            # 3) Human contract accepts item-aware blank/N/A user_reply_quality on non-user items.
            key = json.loads(indep.KEY_PATH.read_text(encoding="utf-8"))
            ratings = {}
            for meta in key["samples"]:
                sid = meta["sample_id"]
                if meta["has_user_turn"]:
                    ratings[sid] = [calib.rater_row("r1"), calib.rater_row("r2")]
                else:
                    ratings[sid] = [
                        calib.rater_row("r1", urq=""),
                        calib.rater_row("r2", urq="N/A"),
                    ]
            human_gate = indep.apply_human_gates(ratings, frozen_before_unblind=True)
            self.assertTrue(human_gate["gates"]["H3_no_placeholder_or_missing_scores"])
            self.assertTrue(human_gate["human_gate_passed"])


class TestG1HumanGateFreeze(unittest.TestCase):
    def test_example_mimicry_must_be_binary_0_or_1(self):
        ratings = calib.golden_ratings()
        sid = next(iter(ratings))
        ratings[sid][0]["example_mimicry_0_1"] = 0.5
        h = indep.apply_human_gates(ratings, frozen_before_unblind=True)
        self.assertFalse(h["gates"]["H3_no_placeholder_or_missing_scores"])
        self.assertFalse(h["human_gate_passed"])
        self.assertTrue(
            any(
                e.get("type") == "non_binary_value" and e.get("column") == "example_mimicry_0_1"
                for e in h["h3_row_errors"]
            )
        )
        # Binary string/int values remain valid.
        ratings_ok = calib.golden_ratings()
        ratings_ok[sid][0]["example_mimicry_0_1"] = "1"
        ratings_ok[sid][1]["example_mimicry_0_1"] = 0
        h_ok = indep.apply_human_gates(ratings_ok, frozen_before_unblind=True)
        self.assertTrue(h_ok["gates"]["H3_no_placeholder_or_missing_scores"])
        self.assertTrue(h_ok["human_gate_passed"])

    def test_h2_combined_per_rater_rejection_counts_split_votes(self):
        key = json.loads(indep.KEY_PATH.read_text(encoding="utf-8"))
        d4 = [s for s in key["samples"] if s["_method"] == "D_A4"]
        ratings = calib.golden_ratings()
        # Two raters reject two D_A4 contexts on different dimensions:
        # r1 on naturalness, r2 on mimicry -> combined 2/2 rejecting raters.
        for s in d4[:2]:
            ratings[s["sample_id"]][0]["naturalness_jp_1to5"] = 2.0
            ratings[s["sample_id"]][0]["example_mimicry_0_1"] = 0
            ratings[s["sample_id"]][1]["naturalness_jp_1to5"] = 4.0
            ratings[s["sample_id"]][1]["example_mimicry_0_1"] = 1
        h = indep.apply_human_gates(ratings, frozen_before_unblind=True)
        self.assertEqual(h["h2_bad_counts"]["D_A4"], 2)
        self.assertGreater(h["h2_rates"]["D_A4"], 0.10)
        self.assertFalse(h["gates"]["H2_no_majority_rejection"])
        self.assertFalse(h["human_gate_passed"])

        # A single rejecting rater out of two is not a majority and must not count as bad.
        ratings_one = calib.golden_ratings()
        s = d4[0]
        ratings_one[s["sample_id"]][0]["naturalness_jp_1to5"] = 2.0
        ratings_one[s["sample_id"]][0]["example_mimicry_0_1"] = 0
        ratings_one[s["sample_id"]][1]["naturalness_jp_1to5"] = 4.0
        ratings_one[s["sample_id"]][1]["example_mimicry_0_1"] = 0
        h_one = indep.apply_human_gates(ratings_one, frozen_before_unblind=True)
        self.assertEqual(h_one["h2_bad_counts"]["D_A4"], 0)
        self.assertTrue(h_one["gates"]["H2_no_majority_rejection"])

    def test_h3_user_reply_quality_required_only_on_user_items(self):
        key = json.loads(indep.KEY_PATH.read_text(encoding="utf-8"))
        user_meta = next(s for s in key["samples"] if s["has_user_turn"])
        nonuser_meta = next(s for s in key["samples"] if not s["has_user_turn"])
        user_sid = user_meta["sample_id"]
        nonuser_sid = nonuser_meta["sample_id"]

        # Non-user items may be blank, N/A, None, or omit the key.
        ratings = calib.golden_ratings()
        for s in key["samples"]:
            if s["has_user_turn"]:
                continue
            sid = s["sample_id"]
            ratings[sid][0]["user_reply_quality_1to5"] = ""
            ratings[sid][1]["user_reply_quality_1to5"] = "N/A"
        del ratings[nonuser_sid][0]["user_reply_quality_1to5"]
        ratings[nonuser_sid][1]["user_reply_quality_1to5"] = None
        h = indep.apply_human_gates(ratings, frozen_before_unblind=True)
        self.assertTrue(h["gates"]["H3_no_placeholder_or_missing_scores"], h["h3_row_errors"][:5])
        self.assertTrue(h["human_gate_passed"])

        # User items still require a numeric 1..5 value; blank, N/A, or missing fails H3.
        for bad_value in ("", "N/A"):
            ratings_bad = calib.golden_ratings()
            ratings_bad[user_sid][0]["user_reply_quality_1to5"] = bad_value
            h_bad = indep.apply_human_gates(ratings_bad, frozen_before_unblind=True)
            self.assertFalse(h_bad["gates"]["H3_no_placeholder_or_missing_scores"])
            self.assertFalse(h_bad["human_gate_passed"])
            self.assertTrue(
                any(
                    e.get("sample_id") == user_sid
                    and e.get("column") == "user_reply_quality_1to5"
                    and e.get("type") in ("blank_value", "na_on_user_item")
                    for e in h_bad["h3_row_errors"]
                )
            )
        ratings_missing = calib.golden_ratings()
        del ratings_missing[user_sid][0]["user_reply_quality_1to5"]
        h_missing = indep.apply_human_gates(ratings_missing, frozen_before_unblind=True)
        self.assertFalse(h_missing["gates"]["H3_no_placeholder_or_missing_scores"])
        self.assertTrue(
            any(
                e.get("type") == "missing_column"
                and e.get("sample_id") == user_sid
                and e.get("column") == "user_reply_quality_1to5"
                for e in h_missing["h3_row_errors"]
            )
        )

    def test_h3_unknown_user_metadata_fails_closed(self):
        key = json.loads(indep.KEY_PATH.read_text(encoding="utf-8"))
        nonuser_meta = next(s for s in key["samples"] if not s["has_user_turn"])
        sid = nonuser_meta["sample_id"]
        patched_key = copy.deepcopy(key)
        target = next(s for s in patched_key["samples"] if s["sample_id"] == sid)
        target.pop("has_user_turn", None)
        target.pop("user_turns", None)
        ratings = calib.golden_ratings()
        ratings[sid][0]["user_reply_quality_1to5"] = ""
        with tempfile.TemporaryDirectory() as td:
            key_path = Path(td) / "key.json"
            key_path.write_text(json.dumps(patched_key, ensure_ascii=False), encoding="utf-8")
            with mock.patch.object(indep, "KEY_PATH", key_path):
                h = indep.apply_human_gates(ratings, frozen_before_unblind=True)
        self.assertFalse(h["gates"]["H3_no_placeholder_or_missing_scores"])
        self.assertFalse(h["human_gate_passed"])
        self.assertTrue(
            any(
                e.get("sample_id") == sid
                and e.get("column") == "user_reply_quality_1to5"
                and e.get("type") == "blank_value"
                for e in h["h3_row_errors"]
            )
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)

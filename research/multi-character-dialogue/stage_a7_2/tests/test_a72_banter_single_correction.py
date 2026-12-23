#!/usr/bin/env python3
"""Deterministic regression tests for the corrected Stage A7.2 banter/single analyzer.

Verifies G19 scope-3 audit findings F1-F5 plus provenance-manifest drift.
CPU-only, no network/model/GPU/paid-API calls.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MCD = ROOT.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import a72_core as C  # noqa: E402
import analyze_banter_single_a72 as A  # noqa: E402


def _load_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class A72BanterSingleCorrectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result, cls.a7s, cls.a7d, cls.a7m, cls.new_single, cls.new_banter, \
            cls.base_s, cls.base_b, cls.base_s12, cls.base_b12 = A.build_analysis()
        cls.scs = C.load_scenarios()
        cls.a7_rows = list(C.load_a7_unique_rows().values())

    # ---- F1: A7_A-H baseline strictly methods A-H ----
    def test_f1_baseline_a_to_h_only(self):
        res = self.result
        bs = res["a7_single_subset_A_H_methods"]
        bb = res["a7_banter_subset_A_H_methods"]
        self.assertEqual(bs["n"], 96)
        self.assertEqual(bs["strict_n"], 67)
        self.assertEqual(bs["strict_rate"], round(67 / 96, 4))
        self.assertAlmostEqual(bs["single_companion_proxy_100"], 96.76, places=2)
        self.assertEqual(bb["n"], 96)
        self.assertEqual(bb["strict_n"], 66)
        self.assertEqual(bb["strict_rate"], round(66 / 96, 4))
        self.assertAlmostEqual(bb["banter_chemistry_proxy_100"], 69.60, places=2)
        # all-12 is retained only under explicitly labelled keys
        self.assertEqual(res["a7_single_subset_all12_methods_explicit"]["n"], 112)
        self.assertEqual(res["a7_banter_subset_all12_methods_explicit"]["n"], 120)

    def test_f1_deltas_against_a_to_h_baseline(self):
        d = self.result["new_vs_A_H_baseline"]
        self.assertEqual(d["baseline_method_filter"], "A-H only")
        self.assertAlmostEqual(d["S1_single_natural"]["proxy_delta_vs_A_H"], -1.76, places=2)
        self.assertAlmostEqual(d["T1_banter_chemistry"]["proxy_delta_vs_A_H"], 0.57, places=2)
        self.assertAlmostEqual(d["T2_long_session_variety"]["proxy_delta_vs_A_H"], 2.90, places=2)
        self.assertEqual(d["S1_single_natural"]["strict_n"], 6)
        self.assertEqual(d["S1_single_natural"]["n"], 12)
        self.assertEqual(d["T1_banter_chemistry"]["strict_n"], 10)
        self.assertEqual(d["T2_long_session_variety"]["strict_n"], 10)
        self.assertAlmostEqual(self.new_banter["T1_banter_chemistry"]["banter_chemistry_proxy_100"], 70.17, places=2)
        self.assertAlmostEqual(self.new_banter["T2_long_session_variety"]["banter_chemistry_proxy_100"], 72.50, places=2)
        self.assertAlmostEqual(self.new_single["S1_single_natural"]["single_companion_proxy_100"], 95.0, places=2)

    # ---- F2: mode-filtered tables with own denominators ----
    def test_f2_mode_specific_denominators_and_columns(self):
        sA = self.a7s["A"]
        dA = self.a7d["A"]
        self.assertEqual(sA["n"], 50)
        self.assertEqual(sA["strict_n"], 33)
        self.assertEqual(sA["strict_rate"], 0.66)
        self.assertEqual(sA["mode_filter"], "single")
        self.assertEqual(dA["n"], 50)
        self.assertEqual(dA["strict_n"], 36)
        self.assertEqual(dA["strict_rate"], 0.72)
        self.assertEqual(dA["mode_filter"], "duo")
        # assistant/explain reported on each mode's own strict rows, not mixed
        self.assertAlmostEqual(sA["assistant_or_explain_rate"], 0.0909, places=4)
        self.assertAlmostEqual(dA["assistant_or_explain_rate"], 0.1667, places=4)
        # G humor rate differs between mode-filtered duo (0.0) and mixed/other
        self.assertEqual(self.a7d["G"]["humor_marker_rate"], 0.0)
        # every strict-based marker column denominator equals that mode's strict_n
        for m, s in self.a7s.items():
            self.assertEqual(s["mode_filter"], "single")
            self.assertEqual(s["single_strict_n"], s["strict_n"])
            self.assertEqual(s["duo_strict_n"], 0)
        for m, s in self.a7d.items():
            self.assertEqual(s["mode_filter"], "duo")
            self.assertEqual(s["duo_strict_n"], s["strict_n"])
            self.assertEqual(s["single_strict_n"], 0)

    # ---- F3: lexical cue / overlap decomposition, no semantic reaction claim ----
    def test_f3_reaction_decomposition_counts(self):
        dec = self.result["lexical_cue_and_speaker_decomposition_all_a7_duo_strict"]
        self.assertEqual(dec["duo_strict_rows"], 319)
        self.assertEqual(dec["total_transitions"], 804)
        self.assertEqual(dec["cue_only"], 334)
        self.assertEqual(dec["overlap_only"], 4)
        self.assertEqual(dec["both"], 5)
        self.assertEqual(dec["neither"], 461)
        self.assertEqual(dec["cue_only"] + dec["overlap_only"] + dec["both"] + dec["neither"], 804)
        self.assertEqual(dec["lexical_cue_involved"], 339)
        self.assertEqual(dec["overlap_involved"], 9)
        self.assertEqual(dec["cue_or_overlap"], 343)
        tc = self.result["a7_duo_overall_all_methods"]["transition_counts"]
        self.assertEqual(tc["total"], 804)
        self.assertEqual(tc["cue_only"], 334)
        self.assertEqual(tc["overlap_only"], 4)
        self.assertEqual(tc["both"], 5)
        self.assertEqual(tc["neither"], 461)
        # old semantic-sounding key must be gone from JSON metric sections
        self.assertNotIn("reaction_to_prev_rate", json.dumps(self.result, ensure_ascii=False))

    # ---- F4: true speaker-change rate and corrected adjacency ----
    def test_f4_true_speaker_change_rate(self):
        dec = self.result["lexical_cue_and_speaker_decomposition_all_a7_duo_strict"]
        self.assertEqual(dec["speaker_changes"], 794)
        self.assertEqual(dec["total_transitions"], 804)
        self.assertEqual(dec["same_speaker_adjacent"], 10)
        self.assertAlmostEqual(dec["speaker_change_rate"], round(794 / 804, 4), places=4)
        self.assertAlmostEqual(794 / 804, 0.9876, places=3)
        # concrete row with same-speaker adjacency: D / a7_c0005 has 1 change of 3 transitions
        row = next(r for r in self.a7_rows if r.get("method") == "D" and r.get("scenario_id") == "a7_c0005")
        m = A.line_metrics(row, self.scs["a7_c0005"])
        self.assertTrue(m["strict"])
        self.assertEqual(m["transition_count"], 3)
        self.assertEqual(m["speaker_change_count"], 1)
        self.assertAlmostEqual(m["adjacent_change_rate"], 1 / 3, places=4)
        self.assertNotEqual(m["adjacent_change_rate"], 1.0)
        # banter proxy explicitly exposes its 25-point fixed floor
        self.assertEqual(m["banter_proxy_fixed_floor"], 25)
        self.assertEqual(m["banter_proxy_effective_max_variable"], 75)

    # ---- F5: single proxy strict-conditional, all_A parser-guaranteed ----
    def test_f5_single_proxy_strict_conditional_and_all_A(self):
        so = self.result["a7_single_overall_all_methods"]
        self.assertEqual(so["n"], 460)
        self.assertEqual(so["strict_n"], 325)
        self.assertEqual(so["all_A_count"], 325)
        self.assertEqual(so["all_A_rate_single"], 1.0)
        self.assertAlmostEqual(so["single_proxy_median_100"], 100.0, places=2)
        self.assertAlmostEqual(so["single_proxy_mean_100"], 96.09, places=2)
        self.assertAlmostEqual(so["single_companion_proxy_100"], 96.09, places=2)
        self.assertEqual(so["single_proxy_n"], 325)
        self.assertTrue(so["single_proxy_strict_conditional"])
        # core-75 removes the parser-guaranteed 25 all_A points
        self.assertAlmostEqual(so["single_companion_proxy_core_75"], 71.09, places=2)
        s1 = self.new_single["S1_single_natural"]
        self.assertEqual(s1["strict_n"], 6)
        self.assertEqual(s1["n"], 12)
        self.assertEqual(s1["single_proxy_n"], 6)
        self.assertEqual(s1["strict_rate"], 0.5)
        self.assertTrue(s1["single_proxy_strict_conditional"])
        self.assertAlmostEqual(s1["single_companion_proxy_100"], 95.0, places=2)
        self.assertAlmostEqual(s1["single_companion_proxy_core_75"], 70.0, places=2)
        # strict-conditional proxies have all-attempt strict rate beside them
        for s in list(self.new_single.values()) + list(self.new_banter.values()):
            self.assertIn("strict_rate_all_attempts", s)
            self.assertEqual(s["strict_rate_all_attempts"], round(s["strict_n"] / s["n"], 4))

    # ---- CSV / reports / provenance ----
    def test_csv_baseline_labels_and_mode_rows(self):
        with open(ROOT / "results" / "banter_single_comparison.csv", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        base = [r for r in rows if r["name"] == "A7_A-H"]
        self.assertEqual({r["dataset"] for r in base},
                         {"A7_baseline_same_single12", "A7_baseline_same_banter12"})
        self.assertTrue(all(r["n"] == "96" for r in base))
        all12 = [r for r in rows if r["name"] == "A7_all12_I-L_included"]
        self.assertEqual(len(all12), 2)
        self.assertEqual({r["n"] for r in all12}, {"112", "120"})
        datasets = {r["dataset"] for r in rows}
        self.assertIn("A7_single_by_method", datasets)
        self.assertIn("A7_duo_by_method", datasets)
        # no mixed-mode column confusion in mode-specific datasets
        for r in rows:
            if r["dataset"] == "A7_single_by_method":
                self.assertEqual(int(r["n"]), 50 if r["name"] in "ABCDEFGH" else 15)
            if r["dataset"] == "A7_duo_by_method":
                self.assertEqual(int(r["n"]), 50 if r["name"] in "ABCDEFGH" else 15)

    def test_reports_reflect_corrected_values_and_labels(self):
        single = (ROOT / "SINGLE_CHARACTER_REPORT.md").read_text(encoding="utf-8")
        multi = (ROOT / "MULTI_CHARACTER_REPORT.md").read_text(encoding="utf-8")
        banter = (ROOT / "BANTER_QUALITY_REPORT.md").read_text(encoding="utf-8")
        for txt in (single, multi, banter):
            self.assertIn("A7_A-H", txt)
            self.assertIn("n=96", txt)
            self.assertNotIn("reaction_to_prev", txt)
            self.assertNotIn("reaction to prev", txt.lower())
            self.assertIn("strict-conditional", txt)
        self.assertIn("96.76", single)
        self.assertIn("-1.76", single)
        self.assertIn("325/325", single)
        self.assertIn("100.0 / mean 96.09", single)
        self.assertIn("core_75", single)
        self.assertIn("69.60", multi)
        self.assertIn("+0.57", multi)
        self.assertIn("+2.90", multi)
        self.assertIn("794/804", multi)
        self.assertIn("cue-only", multi)
        self.assertIn("overlap-only", multi)
        self.assertIn("cue-only 334 / overlap-only 4 / both 5 / neither 461", banter)
        self.assertIn("69.60", banter)
        self.assertIn("+0.57", banter)
        self.assertIn("+2.90", banter)
        self.assertIn("794/804", banter)
        self.assertIn("25点固定", banter)
        # stored JSON is the regenerated corrected artifact
        stored = _load_json(ROOT / "results" / "banter_single_analysis.json")
        self.assertEqual(stored["schema"], "engawa-a72-banter-single-v2-corrected")
        self.assertAlmostEqual(stored["a7_single_subset_A_H_methods"]["single_companion_proxy_100"], 96.76, places=2)
        self.assertAlmostEqual(stored["a7_banter_subset_A_H_methods"]["banter_chemistry_proxy_100"], 69.60, places=2)

    def test_provenance_manifest_matches_actual_read_dependencies(self):
        manifest_p = ROOT / "results" / "banter_single_provenance_manifest.json"
        self.assertTrue(manifest_p.exists())
        manifest = _load_json(manifest_p)
        self.assertEqual(manifest["schema"], "engawa-a72-banter-single-provenance-v1")
        paths = [f["path"] for f in manifest["files"]]
        self.assertEqual(sorted(paths), sorted(A.ANALYZER_READ_DEPENDENCIES))
        self.assertEqual(manifest["file_count"], len(A.ANALYZER_READ_DEPENDENCIES))
        for entry in manifest["files"]:
            p = MCD / entry["path"]
            self.assertTrue(p.exists(), entry["path"])
            raw = p.read_bytes()
            self.assertEqual(entry["bytes"], len(raw), entry["path"])
            self.assertEqual(entry["sha256"], hashlib.sha256(raw).hexdigest(), entry["path"])
        blob = json.dumps(sorted(manifest["files"], key=lambda x: x["path"]), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self.assertEqual(manifest["input_manifest_sha256"], hashlib.sha256(blob).hexdigest())
        rg = manifest["report_generator"]
        self.assertEqual(rg["path"], "stage_a7_2/scripts/build_reports_a72.py")
        rgp = MCD / rg["path"]
        self.assertEqual(rg["sha256"], _sha256(rgp))
        self.assertEqual(rg["bytes"], len(rgp.read_bytes()))
        # declared dependency list must include the actual raw/scenario sources used by the analyzer
        for required in [
            "stage_a7_2/data/scenarios_a72_single.jsonl",
            "stage_a7_2/data/scenarios_a72_banter.jsonl",
            "stage_a7_2/data/deepseek_single.jsonl",
            "stage_a7_2/data/deepseek_banter.jsonl",
            "stage_a7/data/scenarios_a7.jsonl",
            "stage_a7/data/deepseek_raw.jsonl",
            "stage_a7/data/deepseek_extension.jsonl",
            "stage_a7_2/scripts/a72_core.py",
            "stage_a7_2/scripts/a7_prompts_snapshot.py",
        ]:
            self.assertIn(required, paths)


if __name__ == "__main__":
    unittest.main()

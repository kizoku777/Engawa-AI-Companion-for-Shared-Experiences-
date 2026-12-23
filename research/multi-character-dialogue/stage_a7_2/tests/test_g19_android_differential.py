#!/usr/bin/env python3
"""Stdlib-only validation for the G19 CPU-only Android-candidate differential retry."""
from __future__ import annotations

import ast
import hashlib
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT.parent.parent.parent
AUDIT_JSON = ROOT / "results" / "g19_cpu_retry_android_differential_audit.json"
REPORT = ROOT / "G19_CPU_RETRY_ANDROID_DIFFERENTIAL_REPORT.md"
SCRIPT = ROOT / "scripts" / "audit_a72_android_g19_retry.py"
sys.path.insert(0, str(ROOT / "scripts"))
import audit_a72_android_g19_retry as A  # noqa: E402


def load_audit():
    return json.loads(AUDIT_JSON.read_text(encoding="utf-8"))


class TestG19AndroidDifferential(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = load_audit()
        cls.findings = {f["id"]: f for f in cls.d["findings"]}

    def test_01_schema_status_and_retry_context(self):
        d = self.d
        self.assertEqual(d["schema"], "engawa-g19-cpu-retry-android-differential-v1")
        self.assertEqual(d["goal_id"], "G19")
        self.assertEqual(d["model"], "opencode-go/deepseek-v4.1-flash")
        self.assertFalse(d["achieved_claim"])
        self.assertEqual(d["g19_status"], "RESEARCHING_NOT_ACHIEVED")
        self.assertFalse(d["gpu_used"])
        self.assertEqual(d["mode"], "bounded CPU-only deterministic post-hoc differential audit; host-JVM OpenJDK, NOT Android device")
        rc = d["retry_context"]
        self.assertIn("15 minutes", rc["primary_failure_reason"])
        self.assertIn("stopped", rc["primary_failure_reason"])
        self.assertIn("bounded", rc["alternative_method"])
        self.assertTrue(rc["scope"])
        self.assertTrue(rc["deferred"])
        self.assertFalse(d["environment"]["network_used"])
        self.assertFalse(d["environment"]["torch_or_gpu_used"])

    def test_02_manifest_hashes_and_determinism_metadata(self):
        d = self.d
        manifest = d["input_manifest"]
        self.assertEqual(len(manifest), 32)
        paths = set()
        for item in manifest:
            p = REPO / item["path"]
            self.assertTrue(p.exists(), item["path"])
            self.assertEqual(A.sha256_file(p), item["sha256"], item["path"])
            self.assertEqual(p.stat().st_size, item["bytes"], item["path"])
            paths.add(item["path"])
        canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"))
        self.assertEqual(hashlib.sha256(canonical.encode("utf-8")).hexdigest(), d["input_manifest_sha256"])
        self.assertEqual(d["input_manifest_sha256"], "4f729898cc4c17e64ecb9cfffa8603ef9cc86d1435eb5576125b77304954c812")
        self.assertIn("research/multi-character-dialogue/stage_a7_2/results/android_a72_runtime_parity.json", paths)
        self.assertIn("research/multi-character-dialogue/stage_a7_2/android/src/dev/muse/research/dialogue/A72UserArbiter.java", paths)
        self.assertNotIn("fresh_timing_ms", d["existing_runtime_test_reproduction"])

    def test_03_existing_runtime_parity_reproduced(self):
        r = self.d["existing_runtime_test_reproduction"]
        self.assertTrue(r["all_compared_keys_equal"])
        self.assertEqual(len(r["compared_keys"]), 18)
        self.assertTrue(all(r["key_equal"].values()))
        self.assertIn("OpenJDK 17", r["fresh_runtime"])
        self.assertIn("NOT Android device", r["fresh_runtime"])

    def test_04_parser_differential_counts(self):
        p = self.d["parser_differential"]
        ov = p["overall"]
        self.assertEqual(ov["cases"], 7068)
        self.assertEqual(ov["agree"], 7005)
        self.assertEqual(ov["strict_mismatches"], 60)
        self.assertEqual(ov["line_mismatches_both_strict"], 3)
        self.assertEqual(ov["agreement_rate"], 0.9911)
        self.assertEqual(ov["categories"]["both_strict_lines_differ"], 3)
        self.assertEqual(ov["categories"]["python_strict_java_reject"], 20)
        self.assertEqual(ov["categories"]["python_reject_java_strict"], 40)
        by = p["by_corpus"]
        self.assertEqual((by["committed_vectors"]["cases"], by["committed_vectors"]["agree"]), (145, 145))
        self.assertEqual((by["raw_cross_format"]["cases"], by["raw_cross_format"]["agree"]), (6486, 6486))
        self.assertEqual((by["synthetic"]["cases"], by["synthetic"]["agree"]), (101, 72))
        self.assertEqual((by["mutation"]["cases"], by["mutation"]["agree"]), (336, 302))
        self.assertEqual(by["raw_cross_format"]["strict_mismatches"], 0)
        self.assertEqual(by["raw_cross_format"]["line_mismatches_both_strict"], 0)
        base = p["baseline"]
        self.assertEqual(base, {"cases": 145, "oracle_strict": 145, "oracle_lines": 145, "harness_agree": 145})
        self.assertEqual(self.d["corpus"]["raw_rows"], 1081)
        self.assertEqual(self.d["corpus"]["raw_rows_with_missing_mode_defaulted_duo"], 0)

    def test_05_parser_findings_and_raw_scan(self):
        scan = self.d["corpus"]["raw_text_feature_scan"]
        self.assertEqual(scan["rows_with_astral_codepoint"], 0)
        self.assertEqual(scan["rows_with_bom"], 0)
        self.assertEqual(scan["rows_with_lone_cr"], 0)
        self.assertEqual(scan["rows_with_u2028_u2029"], 0)
        self.assertEqual(scan["rows_with_nbsp"], 0)
        self.assertEqual(scan["rows_with_ideographic_space"], 1)
        self.assertIn("6486/6486", self.findings["R7-P0"]["detail"])
        self.assertIn("26 strict mismatches and 3 line mismatches", self.findings["R7-P2"]["detail"])
        self.assertIn("46 BOM mismatches (12 synthetic + 34 mutated", self.findings["R7-P3"]["detail"])
        self.assertIn("6 emoji-60", self.findings["R7-P4"]["detail"])
        self.assertIn("11 whitespace", self.findings["R7-P5"]["detail"])
        self.assertEqual(self.findings["R7-P4"]["severity"], "high")

    def test_06_user_arbiter_mismatch_breakdown(self):
        u = self.d["user_arbiter_differential"]
        self.assertEqual(u["overall"], {"cases": 1433, "agree": 1170, "agreement_rate": 0.8165, "mismatches": 263})
        self.assertEqual(u["mismatch_field_counts"], {"allow_banter": 263})
        self.assertEqual(u["mismatch_type_pair_counts"], {"misrecognition->misrecognition": 263})
        self.assertEqual(u["by_corpus"]["committed45"], {"cases": 45, "agree": 42, "mismatches": 3})
        self.assertEqual(u["by_corpus"]["scenario_user_utterances"], {"cases": 47, "agree": 46, "mismatches": 1})
        self.assertEqual(u["by_corpus"]["synthetic_user"], {"cases": 1341, "agree": 1082, "mismatches": 259})
        self.assertEqual(u["baseline"], {"cases": 45, "expected_type_matches_vector": 45, "java_agree_with_python": 45})
        self.assertTrue(all("allow_banter" in x["diff_fields"] for x in u["mismatch_examples"]))
        self.assertIn("263/1433", self.findings["R7-U1"]["detail"])
        self.assertIn("allowBanterBeforeAnswer", self.findings["R7-U1"]["title"])

    def test_07_incremental_defect_metrics(self):
        inc = self.d["incremental_audit"]
        raw = inc["by_corpus"]["format_raw_rows"]
        self.assertEqual(raw["cases"], 144)
        self.assertEqual(raw["batch_strict_cases"], 102)
        self.assertEqual(raw["batch_strict_lines_equal"], 18)
        self.assertEqual(raw["batch_strict_missed_final_line"], 51)
        self.assertEqual(raw["batch_strict_done_true"], 0)
        self.assertEqual(raw["batch_rejected_cases"], 42)
        self.assertEqual(raw["emitted_lines_on_batch_rejected"], 6)
        self.assertEqual(raw["missing_error_when_batch_rejected"], 24)
        syn = inc["by_corpus"]["synthetic_incremental"]
        self.assertEqual(syn["cases"], 36)
        self.assertEqual(syn["batch_strict_cases"], 15)
        self.assertEqual(syn["batch_strict_lines_equal"], 12)
        self.assertEqual(syn["batch_rejected_cases"], 21)
        self.assertEqual(syn["emitted_lines_on_batch_rejected"], 21)
        self.assertEqual(syn["missing_error_when_batch_rejected"], 9)
        by_fmt = inc["by_format_raw_rows"]
        self.assertEqual(by_fmt["stream_end"]["batch_strict_lines_equal"], 18)
        for fmt in ("json_full", "json_compact", "ndjson", "pipe", "quote"):
            self.assertEqual(by_fmt[fmt]["batch_strict_lines_equal"], 0, fmt)
        self.assertIn("18/102", self.findings["R7-I5"]["detail"])
        self.assertIn("0/102", self.findings["R7-I6"]["detail"])
        for fid in ("R7-I1", "R7-I2", "R7-I3", "R7-I4", "R7-I5", "R7-I6", "R7-I7"):
            self.assertIn(fid, self.findings)

    def test_08_incremental_chunk_invariance_except_post_end(self):
        inc = self.d["incremental_audit"]
        ov = inc["overall"]
        self.assertEqual(ov["cases"], 180)
        self.assertEqual(ov["chunk_groups"], 60)
        self.assertEqual(ov["chunk_groups_consistent_summary"], 59)
        self.assertEqual(ov["chunk_groups_consistent_full_lines"], 59)
        bad = inc["chunk_inconsistent_groups"]
        self.assertEqual(len(bad), 1)
        self.assertIn("stream_extra_after_END", bad[0]["group"])
        self.assertEqual(bad[0]["by_chunk"]["1"]["n_lines"], 2)
        self.assertEqual(bad[0]["by_chunk"]["3"]["n_lines"], 2)
        self.assertEqual(bad[0]["by_chunk"]["0"]["n_lines"], 1)
        self.assertTrue(all(v["done"] for v in bad[0]["by_chunk"].values()))
        self.assertIn("1/60", self.findings["R7-I7"]["detail"])

    def test_09_findings_and_report(self):
        ids = [f["id"] for f in self.d["findings"]]
        self.assertEqual(len(ids), len(set(ids)))
        severities = Counter(f["severity"] for f in self.d["findings"])
        self.assertEqual(severities["high"], 6)
        self.assertEqual(severities["medium"], 8)
        self.assertEqual(severities["info"], 2)
        self.assertTrue(REPORT.exists())
        text = REPORT.read_text(encoding="utf-8")
        for needle in (
            "15 minutes", "Alternative method", "G19 remains RESEARCHING", "achievedClaim=false",
            "opencode-go/deepseek-v4.1-flash", "R7-U1", "263/1,433", "18/102", "0/102", "59/60",
            "3173f23ff39d4484e7f424e4f38e02e5ca3871c1167c1a0b3aab6f2bc40aa490",
        ):
            self.assertIn(needle, text)
        self.assertIn("0 calls / $0", text)

    def test_10_script_is_stdlib_offline_cpu_only(self):
        src = SCRIPT.read_text(encoding="utf-8")
        tree = ast.parse(src)
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])
        allowed = {
            "__future__", "base64", "hashlib", "json", "os", "platform", "shutil", "subprocess",
            "sys", "tempfile", "collections", "pathlib", "a72_core", "prompts_a72",
            "a72_user_arbiter", "a7_prompts_snapshot",
        }
        self.assertTrue(imports.issubset(allowed), sorted(imports - allowed))
        self.assertNotIn("http://", src)
        self.assertNotIn("https://", src)
        self.assertNotIn("socket", src)
        self.assertNotIn("requests", src)
        self.assertNotIn("urllib", src)
        self.assertNotIn("cuda", src.lower())
        self.assertNotIn("colab", src.lower())
        self.assertIn('run_cmd(["javac"', src)

    def test_11_python_reference_edge_oracles(self):
        self.assertFalse(A.py_parse("\ufeffA|a", "duo", "pipe")["strict"])
        self.assertTrue(A.py_parse("A|\ufeff", "duo", "pipe")["strict"])
        self.assertTrue(A.py_parse("A|" + ("😀" * 60), "duo", "pipe")["strict"])
        self.assertEqual(A.py_parse("A|\ufeff", "duo", "pipe")["lines"], [{"speaker": "A", "text": "\ufeff"}])
        cr = A.py_parse("A|a\rB|b", "duo", "pipe")
        self.assertTrue(cr["strict"])
        self.assertEqual(len(cr["lines"]), 2)
        self.assertTrue(A.py_parse("A「こんにちは」 ", "duo", "quote")["strict"])

    def test_12_budget_and_nonachievement_boundaries(self):
        b = self.d["budget"]
        self.assertEqual(b["gpu_cu_this_cycle"], 0.0)
        self.assertEqual(b["paid_api_calls"], 0)
        self.assertEqual(b["paid_api_usd"], 0.0)
        self.assertEqual(b["new_model_generations"], 0)
        self.assertEqual(b["new_research_tokens"], 0)
        self.assertEqual(b["canonical_ledgers_modified"], 0)
        self.assertEqual(self.findings["R7-B1"]["severity"], "info")
        self.assertIn("RESEARCHING", self.findings["R7-B1"]["detail"] + self.d["g19_status"])
        self.assertIn("0/$0", self.findings["R7-B1"]["detail"])


if __name__ == "__main__":
    unittest.main()

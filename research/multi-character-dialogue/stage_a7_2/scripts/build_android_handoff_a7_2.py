#!/usr/bin/env python3
"""Stage A7.2 Android contract handoff builder (CPU-only, no device claim).

Generates contract-level vectors from the corrected 920-row evaluation plus
synthetic edge cases for the Android research candidate handoff. Does NOT copy
or modify stage_a7/android Java sources and does NOT claim device E2E.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A7_2 = HERE.parent
sys.path.insert(0, str(HERE))
import contract_eval_a7_2 as ce  # noqa: E402

ACTION_BY_OUTCOME = {
    "strict_success": "display",
    "timeout": "reject_timeout",
    "empty_output": "reject_empty_output",
    "contamination/meta_leak": "reject_contamination_meta_leak",
    "parse_failure": "reject_parse_failure",
    "hit_cap": "reject_hit_cap",
    "other": "reject_other",
}


def display_gap(text: str) -> int:
    return int(max(150, min(600, 120 + 12 * len(text or ""))))


def build(out_dir: Path | None = None):
    out_dir = Path(out_dir or (STAGE_A7_2 / "android"))
    out_dir.mkdir(parents=True, exist_ok=True)
    doc, rows = ce.build_doc()
    vectors = []
    for r in rows:
        raw = r["raw_row"]
        b = r["base"]
        action = ACTION_BY_OUTCOME[r["attempt_outcome"]]
        if r["intended_silence"]:
            action = "intended_silence_no_display"
        lines = b.get("parsed_lines") or []
        gaps = [display_gap(ln["text"]) for ln in lines[:-1]] if action == "display" else []
        vectors.append({
            "vector_id": f"{r['scenario_id']}_{r['method']}",
            "source": "stage_a7_920_latest_wins",
            "scenario_id": r["scenario_id"],
            "method": r["method"],
            "mode": r["mode"],
            "attempt_outcome": r["attempt_outcome"],
            "attempt_suboutcome": r["attempt_suboutcome"],
            "strict_success": r["strict_success"],
            "intended_silence": r["intended_silence"],
            "line_count": len(lines),
            "expected_action": action,
            "display_gaps_ms": gaps,
            "display_gap_bounds_ok": all(150 <= g <= 600 for g in gaps),
            "raw_text_sha256": hashlib.sha256(str(raw.get("assistant_text") or "").encode("utf-8")).hexdigest(),
            "parsed_lines": lines if action == "display" else [],
        })
    synthetic = [
        {"vector_id": "synthetic_explicit_intended_silence", "source": "synthetic_contract_test",
         "scenario_id": "synthetic", "method": "G", "mode": "single", "attempt_outcome": "strict_success",
         "attempt_suboutcome": "strict_success", "strict_success": True, "intended_silence": True,
         "line_count": 0, "expected_action": "intended_silence_no_display", "display_gaps_ms": [],
         "display_gap_bounds_ok": True, "raw_text_sha256": hashlib.sha256(b'{"lines":[]}').hexdigest(),
         "parsed_lines": []},
        {"vector_id": "synthetic_zero_lines_no_declaration", "source": "synthetic_contract_test",
         "scenario_id": "synthetic", "method": "G", "mode": "single", "attempt_outcome": "empty_output",
         "attempt_suboutcome": "empty_output", "strict_success": False, "intended_silence": False,
         "line_count": 0, "expected_action": "reject_empty_output", "display_gaps_ms": [],
         "display_gap_bounds_ok": True, "raw_text_sha256": hashlib.sha256(b"").hexdigest(),
         "parsed_lines": []},
        {"vector_id": "synthetic_hit_cap", "source": "synthetic_contract_test",
         "scenario_id": "synthetic", "method": "D", "mode": "single", "attempt_outcome": "hit_cap",
         "attempt_suboutcome": "hit_cap_explicit", "strict_success": False, "intended_silence": False,
         "line_count": 0, "expected_action": "reject_hit_cap", "display_gaps_ms": [],
         "display_gap_bounds_ok": True, "raw_text_sha256": hashlib.sha256(b'{"lines":[{"speaker":"A"').hexdigest(),
         "parsed_lines": []},
        {"vector_id": "synthetic_contamination", "source": "synthetic_contract_test",
         "scenario_id": "synthetic", "method": "H", "mode": "single", "attempt_outcome": "contamination/meta_leak",
         "attempt_suboutcome": "meta_or_dev_prose", "strict_success": False, "intended_silence": False,
         "line_count": 0, "expected_action": "reject_contamination_meta_leak", "display_gaps_ms": [],
         "display_gap_bounds_ok": True, "raw_text_sha256": hashlib.sha256("やったこと: 確認".encode("utf-8")).hexdigest(),
         "parsed_lines": []},
        {"vector_id": "synthetic_timeout", "source": "synthetic_contract_test",
         "scenario_id": "synthetic", "method": "B", "mode": "single", "attempt_outcome": "timeout",
         "attempt_suboutcome": "timeout_empty", "strict_success": False, "intended_silence": False,
         "line_count": 0, "expected_action": "reject_timeout", "display_gaps_ms": [],
         "display_gap_bounds_ok": True, "raw_text_sha256": hashlib.sha256(b"").hexdigest(),
         "parsed_lines": []},
        {"vector_id": "synthetic_parse_failure", "source": "synthetic_contract_test",
         "scenario_id": "synthetic", "method": "A", "mode": "duo", "attempt_outcome": "parse_failure",
         "attempt_suboutcome": "malformed_or_non_json", "strict_success": False, "intended_silence": False,
         "line_count": 0, "expected_action": "reject_parse_failure", "display_gaps_ms": [],
         "display_gap_bounds_ok": True, "raw_text_sha256": hashlib.sha256(b"not json").hexdigest(),
         "parsed_lines": []},
    ]
    all_vectors = vectors + synthetic
    with (out_dir / "android_contract_vectors.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for v in all_vectors:
            f.write(json.dumps(v, ensure_ascii=False) + "\n")
    action_counts = Counter(v["expected_action"] for v in all_vectors)
    summary = {
        "schema": "engawa-a7-2-android-contract-handoff-v1",
        "experiment_id": "A7-EVAL-PACKAGE-001-android-handoff",
        "candidate_reference": "stage_a7/android/src/dev/muse/research/dialogue/ (unchanged)",
        "vectors_total": len(all_vectors),
        "stage_a7_vectors": len(vectors),
        "synthetic_vectors": len(synthetic),
        "expected_action_counts": dict(sorted(action_counts.items())),
        "all_display_gap_bounds_ok": all(v["display_gap_bounds_ok"] for v in all_vectors),
        "intended_silence_vectors": sum(1 for v in all_vectors if v["intended_silence"]),
        "stage_a7_host_jvm_parity": {"vectors": 920, "parser_agree": 920, "strict_agree": 644, "runtime": "host-JVM NOT Android device"},
        "android_device_e2e": "UNVERIFIED_NOT_RUN",
        "product_wiring": False,
        "main_merge": False,
        "psd_modified": False,
        "irodori_tts": False,
    }
    (out_dir / "android_contract_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    handoff = """# ANDROID_HANDOFF — Stage A7.2 contract-aware handoff

- Status: **research candidate handoff only**. No Android device/emulator E2E, no product wiring, no main merge, no PSD changes, no Irodori TTS.
- The existing pure-Java candidate in `stage_a7/android/src/dev/muse/research/dialogue/` (`A7DialogueParser`, `A7DisplayScheduler`, `A7CandidateRuntimeTest`) is **unchanged** and remains the implementation reference. Stage A7 host-JVM parity was 920/920 (strict 644/644); host-JVM timing is NOT device timing.

## A7.2 contract additions for the Android candidate

1. **Attempt outcome enum** on parser/transport result: `strict_success`, `parse_failure`, `timeout`, `empty_output`, `contamination/meta_leak`, `hit_cap`, `other` (plus explicit `intended_silence` flag and deterministic raw-text screening diagnostic).
2. **Intended silence only when explicit and validated**: `intended_silence=true` AND strict parse AND zero lines. Zero parsed lines without explicit declaration must be rejected as failure (`empty_output`/`parse_failure`), never displayed as silence.
3. **Hit-cap/truncation detection**: surface provider `finish_reason=length`/`max_tokens` or explicit truncation as `hit_cap`; never attempt repair/display of partial JSON.
4. **Contamination/meta-leak screening**: system-prompt/tool-DSML/dev-prose output is rejected before display. The 82-row Stage A7 raw-text diagnostic is deterministic/non-human-adjudicated; on-device screening should fail closed.
5. **Display scheduler unchanged**: gap = `clamp(150, 600, 120 + 12*chars)` ms; prefetched turn cancels on user interrupt or `semanticDelta > 0.5`; only confirmed displayed lines trigger expression/gesture updates (IC-001 / T3ExpressionBridge), displayed lines are never retroactively changed.
6. **Direct API timing fields to measure on device after approval**: request-start → TTFT → first meaningful complete utterance → all complete utterances → parse → display; interrupt ack <= 100 ms; normal utterance gap 150–600 ms; timeouts/truncation/filler/forced closure count as failures. Direct paid API remains **0 calls/$0** until separate approval.

## Frozen vectors

- `android/android_contract_vectors.jsonl`: 920 Stage A7 latest-wins vectors + 6 synthetic contract edge cases = **926** vectors. Each has `attempt_outcome`, `intended_silence`, `strict_success`, `expected_action`, `display_gaps_ms`, `display_gap_bounds_ok`.
- `android/android_contract_summary.json`: counts and status.

## Next steps for Android owner (gated)

1. Import the unchanged candidate as a research module and run host-JVM tests on the 926 contract vectors (expected action mapping above).
2. Add instrumented tests on a real device (e.g. Motorola edge 40) for interrupt <=100 ms, 150–600 ms gaps, 60 fps/PSD 18-expression regression, memory/thermal/battery.
3. Keep direct-API path disabled until separate paid-API approval; demo evidence must label fixed script / pre-generated replay / T3 / direct API / emulator / device separately.
4. Do not merge to main, enable by default, publish APK, modify PSD assets, or use Irodori TTS.
"""
    (STAGE_A7_2 / "ANDROID_HANDOFF.md").write_text(handoff, encoding="utf-8", newline="\n")
    return summary, all_vectors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(STAGE_A7_2 / "android"))
    args = ap.parse_args()
    summary, _ = build(Path(args.out_dir))
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()

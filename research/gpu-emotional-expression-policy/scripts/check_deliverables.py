#!/usr/bin/env python3
"""Final deliverable and schema sanity checker for research/gpu-emotional-expression-policy."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIRED = [
    "EXISTING_RESEARCH_AUDIT.md", "PSD_RUNTIME_INTERFACE.md", "TEACHER_MODEL_COMPARISON.md",
    "TEACHER_QUALITY_REPORT.md", "DATASET_MANIFEST.json", "SPEECH_GESTURE_CONSISTENCY_REPORT.md",
    "PERSONALITY_MEMORY_ABLATION.md", "TEMPORAL_EXPRESSION_REPORT.md", "NONVERBAL_COMMUNICATION_REPORT.md",
    "DISTILLATION_REPORT.md", "MODEL_COMPARISON.csv", "INDEPENDENT_EVALUATION.md", "FAILURE_CASES.json",
    "ANDROID_RUNTIME_REPORT.md", "ANTIGRAVITY_INTEGRATION_HANDOFF.md", "CU_USAGE.md", "RESEARCH_STATE.json",
    "PROGRESS.md", "README.md", "notebooks/engawa_psd_emotion_policy_colab.ipynb",
    "scripts/evaluate_all.py", "scripts/train_mlp_gbdt_colab.py", "scripts/run_teachers_colab.py",
    "scripts/verify_java_parity.py", "android/src/dev/muse/research/emotionpolicy/EmotionPolicyRuntime.java",
]
def main():
    missing = [p for p in REQUIRED if not (ROOT / p).exists()]
    errors = []
    if missing:
        errors.append("missing: " + ", ".join(missing))
    # JSON validity
    for p in ["DATASET_MANIFEST.json", "RESEARCH_STATE.json", "FAILURE_CASES.json"]:
        fp = ROOT / p
        if fp.exists():
            try:
                json.loads(fp.read_text(encoding="utf-8"))
            except Exception as e:
                errors.append(f"{p}: invalid JSON: {e}")
    # CSV
    fp = ROOT / "MODEL_COMPARISON.csv"
    if fp.exists():
        rows = list(csv.DictReader(fp.open(encoding="utf-8")))
        if not rows:
            errors.append("MODEL_COMPARISON.csv empty")
        required_methods = {"A_rules_existing", "neutral_only_failure_baseline"}
        got = {r["method_id"] for r in rows}
        if not required_methods <= got:
            errors.append(f"MODEL_COMPARISON missing {required_methods - got}")
    # notebook
    nb = ROOT / "notebooks/engawa_psd_emotion_policy_colab.ipynb"
    if nb.exists():
        try:
            json.loads(nb.read_text(encoding="utf-8"))
        except Exception as e:
            errors.append("notebook invalid JSON: " + str(e))
    # no TBD in final docs (except archived?)
    if not errors:
        print("DELIVERABLES_OK")
    else:
        print("DELIVERABLES_ERRORS:")
        for e in errors:
            print(" -", e)
        sys.exit(1)

if __name__ == "__main__":
    main()

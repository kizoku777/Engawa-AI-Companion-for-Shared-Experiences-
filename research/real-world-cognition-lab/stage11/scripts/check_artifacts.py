"""Final artifact integrity check for Stage 11 (run locally before commit/push)."""
from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = [
    "FINAL_REPORT.md", "OSS_AUDIO_SURVEY.md", "DATASET_MANIFEST.json", "AUDIO_TEACHER_COMPARISON.csv",
    "MODEL_COMPARISON.csv", "ABLATION_RESULTS.csv", "FALSE_TRIGGER_ANALYSIS.md", "CONTINUOUS_AUDIO_REPORT.md",
    "CONVERSATION_TIMING_REPORT.md", "AUDIO_VISUAL_FUSION_REPORT.md", "ANDROID_INTEGRATION_HANDOFF.md",
    "LICENSE_AUDIT.md", "FAILURE_CASES.json", "CU_USAGE.md", "REPRODUCE.md", "PROGRESS.md",
    "RESEARCH_STATE.json", "SHA256SUMS.txt", "PRIOR_RESEARCH_REUSE.md", "RESEARCH_PLAN.md",
]
RAW_EXT = {".wav", ".mp3", ".flac", ".ogg", ".mp4", ".webm", ".mkv", ".npz", ".npy", ".parquet", ".tar", ".bz2", ".zip"}
ALLOWED_WEIGHTS = {".onnx"}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def main():
    errs = []
    for f in REQUIRED:
        p = ROOT / f
        if not p.exists() or p.stat().st_size == 0:
            errs.append(f"missing required artifact {f}")
    for f in ("DATASET_MANIFEST.json", "FAILURE_CASES.json", "RESEARCH_STATE.json"):
        if (ROOT / f).exists():
            try:
                json.loads((ROOT / f).read_text(encoding="utf-8"))
            except Exception as e:
                errs.append(f"invalid json {f}: {e}")
    for f in ("AUDIO_TEACHER_COMPARISON.csv", "MODEL_COMPARISON.csv", "ABLATION_RESULTS.csv"):
        p = ROOT / f
        if p.exists():
            rows = list(csv.reader(p.open(encoding="utf-8")))
            if len(rows) < 2:
                errs.append(f"csv too short {f}")
    # tracked files raw media check (git ls-files)
    try:
        out = subprocess.check_output(["git", "ls-files"], cwd=str(ROOT), text=True)
        for rel in out.splitlines():
            ext = Path(rel).suffix.lower()
            if ext in RAW_EXT:
                errs.append(f"raw media/cache file tracked: {rel}")
            if ext in ALLOWED_WEIGHTS and Path(rel).stat().st_size > 2_000_000:
                errs.append(f"weight >2MB tracked (avoid large binaries): {rel}")
    except Exception as e:
        print("git ls-files check skipped/err:", e)
    # SHA256SUMS check
    sp = ROOT / "SHA256SUMS.txt"
    if sp.exists():
        listed = {}
        for line in sp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            h, rel = line.split(None, 1)
            listed[rel.strip().lstrip("*")] = h.strip()
        for f in REQUIRED:
            if f != "SHA256SUMS.txt" and f not in listed:
                errs.append(f"SHA256SUMS missing {f}")
        for rel, h in listed.items():
            p = ROOT / rel
            if not p.exists():
                errs.append(f"SHA256SUMS file missing on disk: {rel}")
            elif sha256(p) != h:
                errs.append(f"SHA256 mismatch: {rel}")
    else:
        errs.append("SHA256SUMS.txt missing")
    if errs:
        print("ARTIFACT_CHECK_FAIL")
        for e in errs:
            print(" -", e)
        sys.exit(1)
    print("ARTIFACT_CHECK_OK", len(REQUIRED), "required files")


if __name__ == "__main__":
    main()

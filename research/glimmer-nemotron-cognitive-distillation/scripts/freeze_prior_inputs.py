#!/usr/bin/env python3
"""Freeze selected prior research inputs into this branch (read-only reuse).

The source branches are read through git; no branch, worktree, or product file is
modified.  All copied payloads are recorded with source ref, commit SHA, source path,
byte size, and SHA-256 in inputs/prior/PRIOR_MANIFEST.json.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = RESEARCH_DIR.parents[1]
OUT_ROOT = RESEARCH_DIR / "inputs" / "prior"

# (destination relative path, source ref, commit SHA, source path)
SOURCES = [
    # Stage 15: semantic video/SNS/Web corpora + published reference metrics
    ("release_commit", "origin/research/stage15-semantic-experience-understanding",
     "11d09f29699569bfa6390f10826c65078073b22e", None),
]
STAGE15 = "origin/research/stage15-semantic-experience-understanding"
STAGE15_SHA = "11d09f29699569bfa6390f10826c65078073b22e"
STAGE15_P = "research/stage15-semantic-experience-understanding/"

STAGE2 = "origin/research/social-web-understanding-stage2"
STAGE2_SHA = "57f0497054a4c866321190989bf48015d271de26"
STAGE2_P = "research/social-web-understanding-stage2/"

STAGE12 = "origin/research/stage12-japanese-humor"
STAGE12_SHA = "481528d1171b97f808e30360b10c8709e6b83cac"
STAGE12_P = "research/stage12-japanese-humor/"

STAGE14 = "origin/research/stage14-practical-mobile-screen"
STAGE14_SHA = "af68ccfd19a18fad19790e15ffe33b9396c7e875"
STAGE14_P = "research/real-world-cognition-lab/stage14/"

STAGE13 = "origin/research/stage13-teacher-distillation"
STAGE13_SHA = "1fe657842744f77f732b604014f74573f6ad57f3"
STAGE13_P = "research/real-world-cognition-lab/stage13/"

FILES: list[tuple[str, str, str, str]] = []
for f in [
    "data/benchmark_manifest.json",
    "data/benchmark_sns.json",
    "data/benchmark_video.json",
    "data/benchmark_web.json",
    "data/injection_cases.json",
    "data/sns_corpus.json",
    "data/source_manifest.json",
    "data/split_assertions.json",
    "data/video_corpus.json",
    "data/video_download_manifest.json",
    "data/web_corpus.json",
    "results/eval_all.json",
    "results/important_coverage_stage15.json",
    "results/memory_retrieval_stage15.json",
    "results/injection_eval.json",
    "results/distillation_stage15.json",
    "results/eval_video.json",
    "results/eval_sns.json",
    "results/eval_web.json",
    "scripts/methods.py",
    "FINAL_REPORT.md",
    "EXISTING_RESEARCH_REUSE.md",
    "LICENSE_AUDIT.md",
]:
    dest = "stage15/" + f.replace("scripts/methods.py", "methods_reference.py")
    FILES.append((dest, STAGE15, STAGE15_SHA, STAGE15_P + f))

for f in [
    "data/real_screens.json",
    "data/reference_screens.json",
    "results/real_eval.json",
    "results/real_memory.json",
    "results/real_memory_embed.json",
    "results/ocr_old_rapidocr123.json",
    "results/ocr_modern_rapidocr310.json",
    "results/distillation_real.json",
    "src/stage2_eval.py",
    "src/stage2_ref.py",
    "FINAL_REPORT.md",
    "PRIVACY_AND_LICENSE_AUDIT.md",
]:
    FILES.append(("stage2/" + f, STAGE2, STAGE2_SHA, STAGE2_P + f))

for f in [
    "data/train_scenarios.jsonl",
    "data/eval_scenarios.jsonl",
    "data/DATASET_MANIFEST.json",
    "data/FREEZE.json",
    "results/eval_methods_authored.csv",
    "results/eval_methods_authored.json",
    "results/nonverbal_evaluation.json",
    "results/ablation_eval.json",
    "src/s12humor/__init__.py",
    "src/s12humor/baselines.py",
    "src/s12humor/data_gen.py",
    "src/s12humor/eval_harness.py",
    "src/s12humor/features.py",
    "src/s12humor/inside_joke.py",
    "src/s12humor/models.py",
    "src/s12humor/nonverbal.py",
    "src/s12humor/prompt.py",
    "src/s12humor/rules.py",
    "src/s12humor/schema.py",
    "src/s12humor/teacher_eval.py",
    "scripts/run_local_experiments.py",
    "models/decision_tree_authored.json",
    "models/linear_authored.json",
    "models/linear_authored.tsv",
    "models/mlp_authored.json",
    "models/mlp_authored.tsv",
    "FINAL_REPORT.md",
    "LICENSE_AUDIT.md",
    "DATASET_MANIFEST.json",
]:
    FILES.append(("stage12/" + f, STAGE12, STAGE12_SHA, STAGE12_P + f))

for f in [
    "data/s14_dataset_manifest.json",
    "data/s14_split_assertions.json",
    "data/s14_teacher_items_manifest.json",
    "data/s14_attribution_labels.json",
    "data/synthetic_s14_new_manifest.json",
    "data/sns_s14_new_manifest.json",
    "data/web_s14_new_manifest.json",
    "data/youtube_s14_new_manifest.json",
    "results/s14_matched_comparisons.json",
    "FINAL_REPORT.md",
    "DEEPSEEK_DELEGATION_REPORT.md",
    "DISTILLATION_REPORT.md",
    "TEACHER_COMPARISON_REPORT.md",
    "LICENSE_AUDIT.md",
]:
    FILES.append(("stage14/" + f, STAGE14, STAGE14_SHA, STAGE14_P + f))

for f in [
    "fixtures/game_windows_v13_manifest.json",
    "results/game_teacher_scored.json",
    "results/game_baselines_4frame.json",
    "results/game_distill_dino.json",
    "FINAL_REPORT.md",
    "GAME_SEMANTIC_UNDERSTANDING_REPORT.md",
    "LICENSE_AUDIT.md",
]:
    FILES.append(("stage13/" + f, STAGE13, STAGE13_SHA, STAGE13_P + f))

# Stage 2 allowed image fixtures (57 CC BY-SA Wikipedia screenshots) + attribution
STAGE2_ALLOWED = [
    "fixtures/real_screens_allowed/ATTRIBUTION.md",
]


def git(*args: str, binary: bool = False):
    return subprocess.run(
        ["git", "-C", str(REPO_ROOT), *args],
        check=True,
        capture_output=True,
        text=False if binary else True,
    ).stdout


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ensure_ref(ref: str, sha: str) -> None:
    try:
        got = git("rev-parse", ref).strip()
        if got == sha:
            return
    except Exception:
        pass
    if ref == STAGE15:
        print(f"fetching {ref} from origin ...", file=sys.stderr)
        subprocess.run(["git", "-C", str(REPO_ROOT), "fetch", "origin", ref], check=False)
    try:
        got = git("rev-parse", ref).strip()
    except Exception as exc:
        raise SystemExit(f"missing git ref {ref}: {exc}")
    if got != sha:
        print(f"WARNING: {ref} resolved to {got}, expected {sha}", file=sys.stderr)


def main() -> None:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema": "engawa_glimmer_nemotron_prior_inputs_v1",
        "note": "Read-only frozen copies of prior research artifacts used for reuse and matched comparison. Source branches were not modified.",
        "sources": {
            "stage15": {"commit": STAGE15_SHA, "branch": "research/stage15-semantic-experience-understanding"},
            "stage2": {"commit": STAGE2_SHA, "branch": "research/social-web-understanding-stage2"},
            "stage12": {"commit": STAGE12_SHA, "branch": "research/stage12-japanese-humor"},
            "stage14": {"commit": STAGE14_SHA, "branch": "research/stage14-practical-mobile-screen"},
            "stage13": {"commit": STAGE13_SHA, "branch": "research/stage13-teacher-distillation"},
        },
        "files": [],
    }
    refs = {STAGE15: STAGE15_SHA, STAGE2: STAGE2_SHA, STAGE12: STAGE12_SHA,
            STAGE14: STAGE14_SHA, STAGE13: STAGE13_SHA}
    for ref, sha in refs.items():
        ensure_ref(ref, sha)

    # Stage 2 allowed screenshots (list from git tree)
    allowed = [
        line for line in git("ls-tree", "-r", "--name-only", STAGE2).splitlines()
        if line.startswith(STAGE2_P + "fixtures/real_screens_allowed/")
        and line.endswith(".jpg")
    ]
    allowed_sorted = sorted(allowed, key=lambda p: os.path.basename(p))
    for i, src in enumerate(allowed_sorted):
        rel = "fixtures/real_screens_allowed/" + os.path.basename(src)
        dest = "stage2/" + rel
        FILES.append((dest, STAGE2, STAGE2_SHA, src))

    for dest_rel, ref, sha, src in FILES:
        if not src:
            continue
        try:
            data = git("show", f"{ref}:{src}", binary=True)
        except subprocess.CalledProcessError as exc:
            print(f"MISSING {ref}:{src}: {exc}", file=sys.stderr)
            continue
        dst = OUT_ROOT / dest_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and dst.read_bytes() == data:
            status = "present_identical"
        else:
            dst.write_bytes(data)
            status = "written"
        manifest["files"].append({
            "path": dest_rel,
            "source_ref": ref,
            "source_commit": sha,
            "source_path": src,
            "bytes": len(data),
            "sha256": sha256_bytes(data),
            "status": status,
        })
        print(f"{status:18s} {len(data):>9d} {dest_rel}")

    # Also freeze Stage 2 allowed metadata subset (57 records) for compact fixture use.
    try:
        real = json.loads((OUT_ROOT / "stage2" / "data" / "real_screens.json").read_text(encoding="utf-8"))
        refs_all = json.loads((OUT_ROOT / "stage2" / "data" / "reference_screens.json").read_text(encoding="utf-8"))
        allowed_ids = {p.rsplit("/", 1)[-1][:-4] for p in allowed_sorted}
        subset = [x for x in real if x.get("screen_id") in allowed_ids]
        sub_refs = {k: v for k, v in refs_all.items() if k in allowed_ids}
        out_meta = OUT_ROOT / "stage2" / "data" / "allowed_screens_meta.json"
        out_meta.write_text(json.dumps({"screens": subset, "references": sub_refs}, ensure_ascii=False, indent=2), encoding="utf-8")
        raw = out_meta.read_bytes()
        manifest["files"].append({
            "path": "stage2/data/allowed_screens_meta.json",
            "source_ref": STAGE2,
            "source_commit": STAGE2_SHA,
            "source_path": "derived from data/real_screens.json + data/reference_screens.json (57 allowed IDs)",
            "bytes": len(raw),
            "sha256": sha256_bytes(raw),
            "status": "derived",
        })
        print(f"{'derived':18s} {len(raw):>9d} stage2/data/allowed_screens_meta.json")
    except Exception as exc:
        print(f"WARNING deriving allowed_screens_meta: {exc}", file=sys.stderr)

    (OUT_ROOT / "PRIOR_MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote {OUT_ROOT / 'PRIOR_MANIFEST.json'} ({len(manifest['files'])} entries)")


if __name__ == "__main__":
    main()

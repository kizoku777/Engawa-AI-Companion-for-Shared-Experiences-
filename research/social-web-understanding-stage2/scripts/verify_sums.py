"""Verify SHA256SUMS.txt entries and detect missing/extra files."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDE_DIRS = {"__pycache__", ".pytest_cache"}
EXCLUDE_SUFFIX = {".pyc", ".pyo"}
EXCLUDE_REL = {"SHA256SUMS.txt", "data/real_screens_raw.json"}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    sums = ROOT / "SHA256SUMS.txt"
    if not sums.exists():
        print("MISSING SHA256SUMS.txt"); return 1
    expected = {}
    for line in sums.read_text(encoding="utf-8").splitlines():
        if line.strip():
            h, rel = line.split("  ", 1)
            expected[rel] = h
    bad = []
    for rel, h in expected.items():
        p = ROOT / rel
        if not p.exists():
            bad.append(("MISSING", rel))
        elif sha256_file(p) != h:
            bad.append(("MISMATCH", rel))
    extras = []
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        r = rel.as_posix()
        if any(part in EXCLUDE_DIRS for part in rel.parts) or r in EXCLUDE_REL or p.suffix in EXCLUDE_SUFFIX:
            continue
        if r.startswith("results/") and p.suffix == ".log":
            continue
        if r.startswith("results/") and rel.name in ("partial_ocr_probe.txt", "exp_ground_debug.txt", "smoke_teacher_out.txt", "teacher_pilot_inspect.txt"):
            continue
        if r not in expected:
            extras.append(r)
    print(f"listed={len(expected)} bad={len(bad)} extra_unlisted={len(extras)}")
    for k, r in bad[:20]:
        print(k, r)
    for r in extras[:20]:
        print("EXTRA", r)
    if bad or extras:
        return 1
    print("SHA256SUMS OK (all listed files match, no unlisted files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

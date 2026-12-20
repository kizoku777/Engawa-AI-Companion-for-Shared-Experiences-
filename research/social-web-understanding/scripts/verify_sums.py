"""Verify SHA256SUMS.txt entries and detect missing/extra files (caches excluded)."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDE_DIRS = {"__pycache__", ".pytest_cache"}
EXCLUDE_NAMES = {"SHA256SUMS.txt"}
EXCLUDE_SUFFIX = {".pyc", ".pyo"}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    sums = ROOT / "SHA256SUMS.txt"
    if not sums.exists():
        print("MISSING SHA256SUMS.txt")
        return 1
    expected = {}
    for line in sums.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        h, rel = line.split("  ", 1)
        expected[rel] = h
    bad = []
    for rel, h in expected.items():
        p = ROOT / rel
        if not p.exists():
            bad.append(("MISSING", rel))
        else:
            got = sha256_file(p)
            if got != h:
                bad.append(("MISMATCH", rel))
    listed = set(expected)
    extras = []
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if any(part in EXCLUDE_DIRS for part in rel.parts):
            continue
        if rel.name in EXCLUDE_NAMES or p.suffix in EXCLUDE_SUFFIX:
            continue
        if rel.as_posix() not in listed:
            extras.append(rel.as_posix())
    print(f"listed={len(expected)} bad={len(bad)} extra_unlisted={len(extras)}")
    for kind, rel in bad[:20]:
        print(kind, rel)
    for rel in extras[:20]:
        print("EXTRA", rel)
    if bad or extras:
        return 1
    print("SHA256SUMS OK (all listed files match, no unlisted files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

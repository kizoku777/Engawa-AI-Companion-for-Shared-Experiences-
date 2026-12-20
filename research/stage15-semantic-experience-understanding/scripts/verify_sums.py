"""Verify SHA256SUMS.txt entries and detect missing/extra files."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from make_sums import included, ROOT, sha256_file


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
        if included(rel) and rel.as_posix() not in expected:
            extras.append(rel.as_posix())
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

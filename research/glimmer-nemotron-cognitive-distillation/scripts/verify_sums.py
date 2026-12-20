#!/usr/bin/env python3
"""Verify SHA256SUMS.txt entries."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main() -> int:
    rows = (RESEARCH_DIR / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    bad = []
    for line in rows:
        if not line.strip():
            continue
        h, rel = line.split("  ", 1)
        p = RESEARCH_DIR / rel
        if not p.exists():
            bad.append(f"MISSING {rel}")
        elif sha(p) != h:
            bad.append(f"MISMATCH {rel}")
    if bad:
        print("\n".join(bad))
        return 1
    print(f"verified {len(rows)} sha256 entries OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Generate SHA256SUMS.txt for all Stage 12 deliverables (excluding caches and SHA256SUMS.txt itself)."""
from __future__ import annotations

import hashlib
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXCLUDE_DIRS = {"__pycache__", ".git", ".pytest_cache"}
EXCLUDE_FILES = {"SHA256SUMS.txt"}
EXCLUDE_SUFFIX = {".pyc", ".pyo"}


def sha(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    files = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if any(part in EXCLUDE_DIRS for part in rel.parts):
            continue
        if p.name in EXCLUDE_FILES or p.suffix in EXCLUDE_SUFFIX:
            continue
        files.append((rel.as_posix(), p))
    lines = [f"{sha(p)}  {rel}" for rel, p in files]
    (ROOT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote SHA256SUMS.txt entries", len(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

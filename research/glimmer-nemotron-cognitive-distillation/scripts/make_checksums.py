#!/usr/bin/env python3
"""Generate SHA256SUMS.txt for committed research artifacts (excludes logs/caches/itself)."""
from __future__ import annotations

import hashlib
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]
EXCLUDE_DIRS = {".git", "__pycache__", ".pytest_cache", "logs"}
EXCLUDE_FILES = {"SHA256SUMS.txt"}


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main() -> None:
    rows = []
    for p in sorted(RESEARCH_DIR.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(RESEARCH_DIR)
        if any(part in EXCLUDE_DIRS for part in rel.parts):
            continue
        if str(rel) in EXCLUDE_FILES or p.name.endswith(".pyc") or p.name.endswith(".part"):
            continue
        rows.append(f"{sha(p)}  {rel.as_posix()}")
    (RESEARCH_DIR / "SHA256SUMS.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"wrote SHA256SUMS.txt entries={len(rows)}")


if __name__ == "__main__":
    main()

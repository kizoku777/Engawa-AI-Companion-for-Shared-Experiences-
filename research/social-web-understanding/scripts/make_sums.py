"""Generate SHA256SUMS.txt for every tracked artifact in this research directory (excluding caches and SHA itself)."""
from __future__ import annotations

import hashlib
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
    files = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if any(part in EXCLUDE_DIRS for part in rel.parts):
            continue
        if rel.name in EXCLUDE_NAMES or p.suffix in EXCLUDE_SUFFIX:
            continue
        files.append((rel.as_posix(), p))
    lines = [f"{sha256_file(p)}  {rel}" for rel, p in files]
    (ROOT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", len(lines), "entries, total bytes", sum(p.stat().st_size for _, p in files))


if __name__ == "__main__":
    main()

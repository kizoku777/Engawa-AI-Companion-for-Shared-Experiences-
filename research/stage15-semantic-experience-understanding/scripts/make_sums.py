"""Generate SHA256SUMS.txt for Stage 15 research directory (excludes caches, transient logs, and itself)."""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDE_DIRS = {"__pycache__", ".pytest_cache"}
EXCLUDE_SUFFIX = {".pyc", ".pyo"}
EXCLUDE_REL = {"SHA256SUMS.txt"}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def included(rel: Path) -> bool:
    r = rel.as_posix()
    if any(part in EXCLUDE_DIRS for part in rel.parts) or r in EXCLUDE_REL or rel.suffix in EXCLUDE_SUFFIX:
        return False
    if r.startswith("results/") and (rel.suffix == ".log" or rel.name.startswith("_")):
        return False
    return True


def main():
    files = [(p.relative_to(ROOT).as_posix(), p) for p in sorted(ROOT.rglob("*")) if p.is_file() and included(p.relative_to(ROOT))]
    lines = [f"{sha256_file(p)}  {rel}" for rel, p in files]
    (ROOT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", len(lines), "entries; total bytes", sum(p.stat().st_size for _, p in files))


if __name__ == "__main__":
    main()

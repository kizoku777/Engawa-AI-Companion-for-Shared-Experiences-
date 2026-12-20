"""Generate SHA256SUMS.txt for Stage 2 research directory (excludes caches, raw temp metadata, and itself)."""
from __future__ import annotations

import hashlib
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
    files = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if any(part in EXCLUDE_DIRS for part in rel.parts) or rel.as_posix() in EXCLUDE_REL or p.suffix in EXCLUDE_SUFFIX:
            continue
        # ignore transient log files
        if rel.as_posix().startswith("results/") and rel.suffix == ".log":
            continue
        if rel.as_posix().startswith("results/") and rel.name in ("partial_ocr_probe.txt", "exp_ground_debug.txt", "smoke_teacher_out.txt", "teacher_pilot_inspect.txt"):
            continue
        files.append((rel.as_posix(), p))
    lines = [f"{sha256_file(p)}  {rel}" for rel, p in files]
    (ROOT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", len(lines), "entries; total bytes", sum(p.stat().st_size for _, p in files))


if __name__ == "__main__":
    main()

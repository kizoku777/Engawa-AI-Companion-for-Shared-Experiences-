"""Generate SHA256SUMS.txt for all committed Stage 10.6 files (excludes itself, __pycache__, *.pyc, *.log)."""
from __future__ import annotations
import hashlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "SHA256SUMS.txt"


def main():
    lines = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if rel == "SHA256SUMS.txt" or "__pycache__" in p.parts or p.suffix in (".pyc", ".log"):
            continue
        h = hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        lines.append(f"{h.hexdigest()}  {rel}")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("wrote SHA256SUMS.txt entries", len(lines))


if __name__ == "__main__":
    main()

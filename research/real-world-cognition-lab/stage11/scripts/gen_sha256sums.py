"""Generate SHA256SUMS.txt for Stage 11 artifacts (excludes raw media / caches via git ignore rules)."""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def main():
    try:
        out = subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=str(ROOT), text=True)
        files = sorted({ln.strip() for ln in out.splitlines() if ln.strip()})
        files = [f for f in files if (ROOT / f).exists() and f != "SHA256SUMS.txt" and "__pycache__" not in f]
    except Exception:
        files = sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in ROOT.rglob("*")
                       if p.is_file() and p.name != "SHA256SUMS.txt" and "__pycache__" not in p.parts)
    lines = [f"{sha256(ROOT / f)}  {f}" for f in files]
    (ROOT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("SHA256SUMS written:", len(lines), "files")


if __name__ == "__main__":
    main()

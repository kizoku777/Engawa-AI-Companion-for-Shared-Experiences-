#!/usr/bin/env python3
"""Create local zips for Colab upload (code/prior/pilot + ephemeral screen assets + video frames)."""
from __future__ import annotations

import os
import zipfile
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]
OUT_DIR = Path(os.environ.get("TEMP") or os.environ.get("LOCALAPPDATA", str(Path.home()))) / "opencode" / "gl_bundle"


def add_tree(zf: zipfile.ZipFile, root: Path, arc_prefix: str, skip_dirs=("__pycache__", ".pytest_cache", "logs", ".git")):
    for p in sorted(root.rglob("*")):
        if p.is_dir():
            continue
        rel = p.relative_to(root)
        if any(part in skip_dirs for part in rel.parts):
            continue
        zf.write(p, str(Path(arc_prefix) / rel))


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    research_zip = OUT_DIR / "gl_research_bundle.zip"
    with zipfile.ZipFile(research_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        add_tree(zf, RESEARCH_DIR, "gl/research/glimmer-nemotron-cognitive-distillation")
    print("wrote", research_zip, research_zip.stat().st_size)
    scratch = Path(os.environ.get("TEMP") or "") / "opencode"
    for name, src, arc in [
        ("gl_assets.zip", scratch / "gl_assets", "gl_assets"),
        ("sweb2_shots.zip", scratch / "sweb2_shots", "sweb2_shots"),
    ]:
        if not src.exists():
            print("SKIP missing", src)
            continue
        out = OUT_DIR / name
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as zf:
            add_tree(zf, src, arc, skip_dirs=())
        print("wrote", out, out.stat().st_size)
    # optional Stage14 data for unseen layout expansion (not primary pilot)
    s14 = scratch / "s14-data"
    if s14.exists():
        out = OUT_DIR / "s14-data.zip"
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as zf:
            add_tree(zf, s14, "s14-data", skip_dirs=())
        print("wrote", out, out.stat().st_size)


if __name__ == "__main__":
    main()

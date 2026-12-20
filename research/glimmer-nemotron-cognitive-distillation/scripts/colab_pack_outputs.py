#!/usr/bin/env python3
"""Executed via `colab exec --file`: pack remote research results/logs into /content/gl_outputs.zip."""
import json
import os
import subprocess
import zipfile
from pathlib import Path

RDIR = Path("/content/gl/research/glimmer-nemotron-cognitive-distillation")
LOGS = Path("/content/gl/logs")


def main():
    out = Path("/content/gl_outputs.zip")
    files = []
    for root in [RDIR / "results", RDIR / "models", LOGS]:
        if root.exists():
            for p in root.rglob("*"):
                if p.is_file() and "__pycache__" not in p.parts:
                    files.append(p)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in files:
            rel = str(p).replace("/content/gl/research/glimmer-nemotron-cognitive-distillation/", "research/")
            rel = rel.replace("/content/gl/", "gl/")
            zf.write(p, rel)
    extra = {}
    for d in RDIR.rglob("*_meta.json"):
        if d.is_file():
            extra[str(d)] = d.stat().st_size
    print(json.dumps({"zip": str(out), "bytes": out.stat().st_size, "files": len(files), "meta_files": extra}, indent=2))


if __name__ == "__main__":
    main()

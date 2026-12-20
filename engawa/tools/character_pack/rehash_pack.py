#!/usr/bin/env python3
"""Rebuilds manifest.json -> files sha256/bytes hashes and texture width/height for a pack copy.

Usage:
    python rehash_pack.py path/to/pack_dir [--dry-run]

Only use this on a pack copy you own. Never run it on bundled packs without intending to change them.
The tool refuses unsafe paths and size/limit violations, keeps unknown manifest fields, and writes
manifest.json atomically.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from validate_pack import MAX_FILES, MAX_JSON, MAX_TEXTURE, MAX_TOTAL, MAX_DIM, MIN_DIM, image_dims, safe_path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pack_dir", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="report changes without writing manifest.json")
    args = ap.parse_args()
    pack = args.pack_dir
    manifest_path = pack / "manifest.json"
    if not manifest_path.is_file():
        print(f"ERROR manifest.json not found in {pack}")
        return 1
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    listed = set((manifest.get("files") or {}).keys())
    actual = []
    for root, _dirs, names in os.walk(pack):
        for name in names:
            p = Path(root) / name
            rel = p.relative_to(pack).as_posix()
            if rel == "manifest.json":
                continue
            actual.append(rel)
    actual_set = set(actual)
    missing = sorted(listed - actual_set)
    if missing:
        print("ERROR manifest.files references missing files: " + ", ".join(missing))
        return 1
    extra = sorted(actual_set - listed)
    if extra:
        print("Note: adding previously unlisted files to manifest.files: " + ", ".join(extra))
    all_files = sorted(actual_set | listed)
    if len(all_files) + 1 > MAX_FILES:
        print(f"ERROR {len(all_files) + 1} files exceeds MAX_FILES={MAX_FILES}")
        return 1
    files_table = {}
    total = 0
    for rel in all_files:
        if not safe_path(rel):
            print(f"ERROR unsafe path: {rel!r}")
            return 1
        p = pack / rel
        data = p.read_bytes()
        cap = MAX_JSON if rel.endswith(".json") else MAX_TEXTURE
        if len(data) > cap:
            print(f"ERROR {rel} is {len(data)} bytes (limit {cap})")
            return 1
        total += len(data)
        if total > MAX_TOTAL:
            print(f"ERROR pack total exceeds {MAX_TOTAL} bytes")
            return 1
        files_table[rel] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        if rel.endswith(".json"):
            try:
                json.loads(data.decode("utf-8"))
            except Exception as exc:
                print(f"ERROR invalid JSON in {rel}: {exc}")
                return 1
    manifest["files"] = files_table
    textures = manifest.get("textures")
    if isinstance(textures, list):
        for t in textures:
            if not isinstance(t, dict) or not isinstance(t.get("path"), str):
                continue
            data = (pack / t["path"]).read_bytes() if (pack / t["path"]).is_file() else b""
            dims = image_dims(data)
            if dims is None:
                print(f"ERROR texture {t.get('path')} is not a PNG/WebP file")
                return 1
            if not (MIN_DIM <= dims[0] <= MAX_DIM and MIN_DIM <= dims[1] <= MAX_DIM):
                print(f"ERROR texture {t.get('path')} dimensions {dims} outside {MIN_DIM}..{MAX_DIM}")
                return 1
            t["width"], t["height"] = dims
    text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    if args.dry_run:
        print(f"DRY RUN: would hash {len(files_table)} files and update {len(manifest.get('textures', []))} texture dimensions")
        return 0
    tmp = manifest_path.with_suffix(".json.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(manifest_path)
    print(f"Updated {manifest_path} with hashes for {len(files_table)} files and {len(manifest.get('textures', []))} texture dimensions")
    return 0


if __name__ == "__main__":
    sys.exit(main())

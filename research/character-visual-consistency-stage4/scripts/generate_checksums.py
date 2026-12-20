#!/usr/bin/env python3
"""Generate DEMOS/MEDIA_INVENTORY.json and SHA256SUMS.txt for all Stage 4 deliverables."""
import hashlib
import json
import pathlib

S4 = pathlib.Path(__file__).resolve().parent.parent
DEMOS = S4 / "DEMOS"


def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    media = []
    for p in sorted(DEMOS.rglob("*")):
        if not p.is_file() or p.name in ("MEDIA_INVENTORY.json", "demos_manifest.json"):
            continue
        rel = p.relative_to(S4).as_posix()
        media.append({
            "path": rel,
            "local_abs_path": str(p),
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })
    (DEMOS / "MEDIA_INVENTORY.json").write_text(json.dumps({
        "regeneration_script": "scripts/phase6_9_analyze_and_build_demos.py",
        "total_media_files": len(media),
        "files": media,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    sums = []
    for p in sorted(S4.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(S4).as_posix()
        if rel.startswith(".cache/") or "/.build/" in rel or "__pycache__/" in rel or rel == "SHA256SUMS.txt":
            continue
        sums.append(f"{sha256_file(p)}  {rel}")
    (S4 / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    print(f"Generated MEDIA_INVENTORY.json ({len(media)} media files) and SHA256SUMS.txt ({len(sums)} files).")


if __name__ == "__main__":
    main()

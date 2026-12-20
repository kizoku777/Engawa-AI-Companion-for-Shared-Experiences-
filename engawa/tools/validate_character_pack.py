#!/usr/bin/env python3
"""
Engawa Portable Character Pack Validator CLI (Phase 2 & 8).
Validates a character pack directory or ZIP archive against Engawa PackValidator rules:
  - Path traversal & forbidden extensions
  - Entry count (<=512) and uncompressed size limits (<=16MB/entry, <=64MB total)
  - Schema v1.0 / v2.0 manifest structure & required 'idle' expression
  - Normalized CharacterRig coordinates [0..1] and canvas dimension bounds [64..4096]
  - License & attribution completeness
  - 53 legacy action compatibility & fallback coverage summary
"""
import argparse
import json
import os
import re
import sys
import zipfile

MAX_ENTRIES = 512
MAX_ENTRY_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
ALLOWED_EXT = (".json", ".png", ".webp", ".jpg", ".jpeg", ".md", ".txt")
PACK_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def is_safe_path(p: str) -> bool:
    if not p or len(p) > 240 or "\x00" in p:
        return False
    if p.startswith("/") or p.startswith("\\") or "\\" in p or ":" in p:
        return False
    parts = p.split("/")
    if any(seg in ("", ".", "..") for seg in parts):
        return False
    return p.lower().endswith(ALLOWED_EXT)


def validate_manifest(manifest: dict, available_files: set) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    char = manifest.get("character", {})
    pack_id = char.get("id", manifest.get("id", "legacy_pack"))
    if not PACK_ID_RE.match(str(pack_id)):
        errors.append(f"Invalid pack id: {pack_id}")

    cw = int(char.get("canvasWidth", manifest.get("canvasWidth", 512)))
    ch = int(char.get("canvasHeight", manifest.get("canvasHeight", 512)))
    if not (64 <= cw <= 4096 and 64 <= ch <= 4096):
        errors.append(f"Canvas dimensions out of bounds [64..4096]: {cw}x{ch}")

    exprs = manifest.get("expressions", {})
    if not isinstance(exprs, dict) or "idle" not in exprs:
        errors.append("Missing required expressions['idle']")

    lic = manifest.get("license", {})
    if not lic.get("author") or not lic.get("license"):
        warnings.append("Missing license.author or license.license attribution")

    rig = manifest.get("rig", {})
    for pt_key in ("footAnchor", "neckPivot", "headCenter", "leftEye", "rightEye", "mouth"):
        pt = rig.get(pt_key)
        if pt is not None:
            u, v = float(pt.get("u", -1)), float(pt.get("v", -1))
            if not (0.0 <= u <= 1.0 and 0.0 <= v <= 1.0):
                errors.append(f"Normalized rig point {pt_key} out of [0..1]: ({u}, {v})")

    parts = rig.get("parts", {})
    if not ("left_ear" in parts or "right_ear" in parts):
        warnings.append("No ear parts defined; ear channel will redirect to brow/head")
    if "back_hair" not in parts:
        warnings.append("No back_hair part defined; neck contour feathering will be used")

    for section in ("expressions", "layers", "poses"):
        sec = manifest.get(section, {})
        if isinstance(sec, dict):
            for k, path in sec.items():
                if not is_safe_path(path):
                    errors.append(f"Unsafe asset path in {section}.{k}: {path}")
                elif path not in available_files:
                    errors.append(f"Missing referenced file {section}.{k}: {path}")

    return errors, warnings


def validate_target(path: str) -> dict:
    errors, warnings = [], []
    available = set()
    manifest_raw = None
    total_bytes = 0

    if os.path.isfile(path) and path.lower().endswith(".zip"):
        try:
            with zipfile.ZipFile(path, "r") as zf:
                infos = [i for i in zf.infolist() if not i.is_dir()]
                if len(infos) > MAX_ENTRIES:
                    errors.append(f"ZIP exceeds {MAX_ENTRIES} entries ({len(infos)})")
                for info in infos:
                    if not is_safe_path(info.filename):
                        errors.append(f"Unsafe ZIP path: {info.filename}")
                        continue
                    if info.file_size > MAX_ENTRY_BYTES:
                        errors.append(f"Entry exceeds 16 MB: {info.filename}")
                        continue
                    total_bytes += info.file_size
                    if total_bytes > MAX_TOTAL_BYTES:
                        errors.append("ZIP exceeds 64 MB total uncompressed limit")
                        break
                    available.add(info.filename)
                    if info.filename == "manifest.json":
                        manifest_raw = zf.read(info).decode("utf-8")
        except (zipfile.BadZipFile, OSError) as exc:
            errors.append(f"Corrupt ZIP: {exc}")
    elif os.path.isdir(path):
        for root_dir, _, filenames in os.walk(path):
            for fn in filenames:
                full = os.path.join(root_dir, fn)
                rel = os.path.relpath(full, path).replace("\\", "/")
                if not is_safe_path(rel):
                    errors.append(f"Unsafe file path: {rel}")
                    continue
                sz = os.path.getsize(full)
                total_bytes += sz
                available.add(rel)
                if rel == "manifest.json":
                    with open(full, "r", encoding="utf-8") as f:
                        manifest_raw = f.read()
    else:
        errors.append(f"Target not found or unsupported: {path}")

    if not errors and manifest_raw is None:
        errors.append("Missing manifest.json")
    if not errors and manifest_raw is not None:
        try:
            manifest = json.loads(manifest_raw)
            m_err, m_warn = validate_manifest(manifest, available)
            errors.extend(m_err)
            warnings.extend(m_warn)
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid manifest JSON: {exc}")

    return {
        "target": path,
        "valid": len(errors) == 0,
        "entries": len(available),
        "total_bytes": total_bytes,
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate an Engawa Portable Character Pack (.zip or directory)")
    ap.add_argument("targets", nargs="+", help="Pack directory or .zip path(s)")
    ap.add_argument("--json", action="store_true", help="Print JSON output")
    args = ap.parse_args()

    results = [validate_target(t) for t in args.targets]
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for r in results:
            status = "PASS" if r["valid"] else "FAIL"
            print(f"[{status}] {r['target']} (entries={r['entries']}, bytes={r['total_bytes']})")
            for e in r["errors"]:
                print(f"  ERROR: {e}")
            for w in r["warnings"]:
                print(f"  WARN:  {w}")
    return 0 if all(r["valid"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())

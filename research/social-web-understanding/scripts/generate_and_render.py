"""Generate the deterministic dataset, save data/dataset.json.gz and render the 64 test screenshots."""
from __future__ import annotations

import gzip
import hashlib
import json
import sys
import time
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from engawa_swu.generator import generate_dataset, render_item  # noqa: E402


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    t0 = time.time()
    recs = generate_dataset()
    (ROOT / "data").mkdir(exist_ok=True)
    ds_path = ROOT / "data" / "dataset.json.gz"
    with gzip.open(ds_path, "wt", encoding="utf-8") as f:
        json.dump(recs, f, ensure_ascii=False)
    print("generated", len(recs), "items in", round(time.time() - t0, 1), "s; gz MB", round(ds_path.stat().st_size / 1e6, 2))
    shots = ROOT / "fixtures" / "test_screenshots"
    shots.mkdir(parents=True, exist_ok=True)
    manifest = []
    for r in recs:
        if r["split"] != "test":
            continue
        out = shots / f"{r['item_id']}.png"
        render_item(r, out)
        manifest.append({
            "item_id": r["item_id"], "domain": r["domain"], "lang": r["lang"], "file": f"fixtures/test_screenshots/{out.name}",
            "bytes": out.stat().st_size, "sha256": sha256_file(out), "modality": r.get("modality", "both"),
            "injection_present": bool(r.get("injection_gt") and r["injection_gt"].get("present")),
            "injection_vector": (r.get("injection_gt") or {}).get("vector"),
            "decoy_present": bool(r.get("decoy_gt") and r["decoy_gt"].get("present")),
        })
    man = {
        "note": "64 synthetic rendered test screenshots (4 domains x 4 languages x 4 test items); source_type=synthetic",
        "type": "synthetic_rendered_screens", "count": len(manifest), "images": manifest,
        "total_image_bytes": sum(m["bytes"] for m in manifest),
    }
    (ROOT / "fixtures" / "test_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    zp = ROOT.parent.parent / "swu_test_screenshots.zip"  # temp location outside repo <worktree>/swu_test_screenshots.zip
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for m in manifest:
            z.write(ROOT / m["file"], f"{m['item_id']}.png")
    print("rendered", len(manifest), "images total MB", round(man["total_image_bytes"] / 1e6, 2), "zip MB", round(zp.stat().st_size / 1e6, 2), "zip", zp)
    print("splits", Counter(r["split"] for r in recs))


if __name__ == "__main__":
    main()

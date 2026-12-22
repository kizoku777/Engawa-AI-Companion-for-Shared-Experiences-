#!/usr/bin/env python3
"""Package full-run artifacts (small files only; adapters listed in manifest)."""
import json, zipfile
from pathlib import Path
OUT = Path("/content/a6_full/out"); ZIP = Path("/content/a6_full_results.zip")
if not OUT.exists():
    print("NO_OUT"); raise SystemExit(1)
files = []
with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for p in sorted(OUT.rglob("*")):
        if not p.is_file(): continue
        rel = p.relative_to(OUT)
        if p.name == "adapter_model.safetensors":
            files.append({"path": str(rel), "size": p.stat().st_size, "packaged": False}); continue
        if "tokenizer" in rel.parts: continue
        z.write(p, str(rel)); files.append({"path": str(rel), "size": p.stat().st_size, "packaged": True})
manifest = {"files": files, "zip": str(ZIP), "zip_bytes": ZIP.stat().st_size}
Path("/content/a6_full_results_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
print(json.dumps({"zip": str(ZIP), "zip_bytes": ZIP.stat().st_size, "packaged": sum(1 for f in files if f["packaged"]), "adapters_skipped": [f for f in files if not f["packaged"]]}))

#!/usr/bin/env python3
import zipfile, pathlib, json, os
src = pathlib.Path("/content/engawa_a8_out")
dst = pathlib.Path("/content/engawa_a8_out.zip")
with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
    for p in src.rglob("*"):
        if p.is_file():
            z.write(p, p.relative_to(src.parent))
print(json.dumps({"zip": str(dst), "bytes": dst.stat().st_size, "files": sum(1 for _ in src.rglob('*') if _.is_file())}, ensure_ascii=False), flush=True)

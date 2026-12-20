#!/usr/bin/env python3
"""Stage 14: build tesseract.js OCR jobs for NEW Stage-14 captures (old indep OCR outputs are reused from sweb-data/ocr)."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
S14_DATA = Path(os.environ.get("S14_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\s14-data"))
DATA = json.loads((ROOT / "data" / "s14_dataset_manifest.json").read_text(encoding="utf-8"))


def langs_for(lang: str) -> str:
    if lang == "ja": return "jpn+eng"
    if lang == "zh-hans": return "chi_sim+eng"
    if lang == "zh-hant": return "chi_tra+eng"
    return "eng"


def main():
    jobs = []
    for p in DATA["web"]:
        if p["origin"] == "new_s14" and p.get("screenshot_ok") and p.get("screenshot_path") and os.path.exists(p["screenshot_path"]):
            jobs.append({"id": "s14web__" + p["id"], "path": p["screenshot_path"], "langs": langs_for(p.get("lang", "en"))})
    for s in DATA["sns_synthetic"]:
        if s["origin"] == "new_s14" and s.get("screenshot_ok") and s.get("screenshot_path") and os.path.exists(s["screenshot_path"]):
            jobs.append({"id": "s14syn__" + s["id"], "path": s["screenshot_path"], "langs": langs_for(s.get("lang", "en"))})
    for v in DATA["youtube"]:
        if v["origin"] == "new_s14" and v.get("thumbnail_path") and os.path.exists(v["thumbnail_path"]):
            jobs.append({"id": "s14yt__" + v["id"], "path": v["thumbnail_path"], "langs": langs_for(v.get("lang", "en"))})
    for s in DATA["sns_real"]:
        if s["origin"] == "new_s14" and s.get("screenshot_path") and os.path.exists(s["screenshot_path"]):
            jobs.append({"id": "s14sns__" + s["id"], "path": s["screenshot_path"], "langs": "eng"})
    out = S14_DATA / "ocr_jobs.json"
    out.write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter
    print("wrote", out, len(jobs), Counter(j["id"].split("__")[0] for j in jobs))


if __name__ == "__main__":
    main()

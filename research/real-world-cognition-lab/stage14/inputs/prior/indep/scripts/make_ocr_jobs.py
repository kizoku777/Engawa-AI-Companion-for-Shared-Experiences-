#!/usr/bin/env python3
"""Build the OCR job list for scripts/ocr_batch.js from the capture manifests (web / youtube / sns / synthetic)."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_TMP = Path(os.environ.get("SWEB_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb-data"))


def langs_for(lang: str) -> str:
    if lang == "ja":
        return "jpn+eng"
    if lang == "zh-hans":
        return "chi_sim+eng"
    if lang == "zh-hant":
        return "chi_tra+eng"
    return "eng"


def main():
    jobs = []
    web = ROOT / "data" / "web_capture_manifest.json"
    if web.exists():
        for p in json.loads(web.read_text(encoding="utf-8")).get("pages", []):
            if p.get("screenshot_ok") and p.get("screenshot_path_ephemeral") and Path(p["screenshot_path_ephemeral"]).exists():
                jobs.append({"id": "web__" + p["id"], "path": p["screenshot_path_ephemeral"], "langs": langs_for(p.get("lang", "en"))})
    yt = ROOT / "data" / "youtube_capture_manifest.json"
    if yt.exists():
        for v in json.loads(yt.read_text(encoding="utf-8")).get("videos", []):
            if v.get("thumbnail_sha256") and v.get("thumbnail_path_ephemeral") and Path(v["thumbnail_path_ephemeral"]).exists():
                jobs.append({"id": "yt__" + v["id"], "path": v["thumbnail_path_ephemeral"], "langs": langs_for(v.get("search_hl", "en"))})
    syn = ROOT / "data" / "synthetic_sns_manifest.json"
    if syn.exists():
        for s in json.loads(syn.read_text(encoding="utf-8")).get("items", []):
            if s.get("screenshot_ok") and Path(s.get("screenshot_path_ephemeral", "")).exists():
                jobs.append({"id": "syn__" + s["id"], "path": s["screenshot_path_ephemeral"], "langs": langs_for(s["authored_labels"]["lang"])})
    sns = ROOT / "data" / "sns_capture_manifest.json"
    if sns.exists():
        for s in json.loads(sns.read_text(encoding="utf-8")).get("items", []):
            if Path(s.get("path_ephemeral", "")).exists():
                jobs.append({"id": "sns__" + s["id"], "path": s["path_ephemeral"], "langs": "eng"})
    out = DATA_TMP / "ocr_jobs.json"
    out.write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
    by_prefix = {}
    for j in jobs:
        k = j["id"].split("__")[0]
        by_prefix[k] = by_prefix.get(k, 0) + 1
    print("wrote", out, len(jobs), by_prefix)


if __name__ == "__main__":
    main()

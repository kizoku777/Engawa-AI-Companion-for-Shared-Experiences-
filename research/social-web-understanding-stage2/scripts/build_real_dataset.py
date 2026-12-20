"""Select valid real captures, assign languages/splits, write fixtures and image zip for OCR."""
from __future__ import annotations

import hashlib
import json
import shutil
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
TEMP_SHOTS = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\sweb2_shots")
LANGS = ["ja", "en", "zh-Hant", "zh-Hans"]


def main():
    raw = json.loads((DATA / "real_screens_raw.json").read_text(encoding="utf-8"))
    valid = [r for r in raw if r.get("valid")]
    out = []
    allowed_dir = ROOT / "fixtures" / "real_screens_allowed"
    allowed_dir.mkdir(parents=True, exist_ok=True)
    for r in valid:
        cat = r["category"]
        subtype = (r.get("meta_candidate") or {}).get("subtype", "")
        if cat == "x_sns":
            lang = r.get("lang_detected") or r.get("lang_hint")
        else:
            lang = r.get("lang_hint") if r.get("lang_hint") in LANGS else (r.get("lang_detected") or "en")
        if lang not in LANGS:
            lang = "en"
        # storage policy: only Wikipedia screenshots are CC BY-SA 4.0 and stored in repo; others derived-only.
        source = r.get("requested_source", "")
        is_wiki = cat == "web" and "Wikipedia" in source
        storage = "repo_committable" if is_wiki else "derived_only"
        img_rel = f"fixtures/real_screens_allowed/{r['screen_id']}.jpg" if is_wiki else None
        if is_wiki:
            src = Path(r["screenshot_temp"])
            if src.exists():
                shutil.copy2(src, ROOT / img_rel)
        # deterministic stratified split by category + language using sha256
        h = int(hashlib.sha256(f"{cat}|{lang}|{r['url']}".encode("utf-8")).hexdigest()[:8], 16) % 100
        split = "train" if h < 55 else ("calib" if h < 75 else "test")
        rec = {
            "screen_id": r["screen_id"], "category": cat, "language": lang,
            "capture_locale_lang": r.get("lang_hint"), "text_lang_detected": r.get("lang_detected"),
            "split": split, "source_kind": subtype or cat if cat != "web" else ("wikipedia" if is_wiki else ("arxiv" if "arxiv" in r.get("url", "") else "docs")),
            "url": r["url"], "final_url": r.get("final_url"), "requested_source": source,
            "page_title": r.get("page_title", ""), "license_note": r.get("license_note", ""),
            "storage": storage, "screenshot_file": img_rel, "screenshot_temp": r["screenshot_temp"],
            "screenshot_sha256": r.get("screenshot_sha256"), "screenshot_bytes": r.get("screenshot_bytes"),
            "captured_at": r.get("captured_at"), "viewport": r.get("viewport"),
            "dom": r.get("dom", {}), "ocr_lines_old": [], "ocr_lines_modern": [],
            "valid": True,
        }
        out.append(rec)
    def clean(o):
        if isinstance(o, str):
            return o.encode("utf-8", "ignore").decode("utf-8")
        if isinstance(o, list):
            return [clean(x) for x in o]
        if isinstance(o, dict):
            return {clean(k): clean(v) for k, v in o.items()}
        return o
    out = clean(out)
    # category balance validation
    cnt = Counter((x["category"], x["language"]) for x in out)
    split_cnt = Counter((x["split"], x["category"]) for x in out)
    (DATA / "real_screens.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    lang_map = {x["screen_id"]: x["language"] for x in out}
    (DATA / "ocr_lang_map.json").write_text(json.dumps(lang_map, ensure_ascii=False, indent=1), encoding="utf-8")
    # zip all images
    zip_path = ROOT.parent / "sweb2_real_screens.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for x in out:
            p = Path(x["screenshot_temp"])
            if p.exists():
                z.write(p, f"{x['screen_id']}.jpg")
    print("selected", len(out), "repo images", sum(1 for x in out if x["storage"] == "repo_committable"),
          "cc bytes MB", round(sum(x["screenshot_bytes"] or 0 for x in out if x["storage"] == "repo_committable") / 1e6, 2),
          "zip MB", round(zip_path.stat().st_size / 1e6, 2))
    print("by category/lang", dict(sorted(cnt.items())))
    print("by split/category", dict(sorted(split_cnt.items())))
    print("by split", Counter(x["split"] for x in out))
    print("source kinds", Counter((x["category"], x["source_kind"]) for x in out))


if __name__ == "__main__":
    main()

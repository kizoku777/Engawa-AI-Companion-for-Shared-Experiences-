"""Generate REAL_SCREEN_DATASET_MANIFEST.json and metadata summaries for Stage 2."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RES = ROOT / "results"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    screens = json.loads((DATA / "real_screens.json").read_text(encoding="utf-8"))
    cands = json.loads((DATA / "url_candidates.json").read_text(encoding="utf-8"))
    yt = json.loads((DATA / "youtube_urls.json").read_text(encoding="utf-8"))
    refs = json.loads((DATA / "reference_screens.json").read_text(encoding="utf-8"))
    raw = json.loads((DATA / "real_screens_raw.json").read_text(encoding="utf-8"))
    counts = Counter((x["category"], x["language"], x["split"]) for x in screens)
    cat_counts = Counter(x["category"] for x in screens)
    lang_counts = Counter(x["language"] for x in screens)
    split_counts = Counter(x["split"] for x in screens)
    kind_counts = Counter((x["category"], x["source_kind"]) for x in screens)
    storage_counts = Counter(x["storage"] for x in screens)
    # duplicate checks
    urls = [x["final_url"] or x["url"] for x in screens]
    dup_urls = len(urls) - len(set(urls))
    # split leakage by final URL
    url_splits = {}
    for x in screens:
        url_splits.setdefault(x["final_url"] or x["url"], set()).add(x["split"])
    split_url_overlap = sum(1 for v in url_splits.values() if len(v) > 1)
    allowed = sorted((ROOT / "fixtures" / "real_screens_allowed").glob("*.jpg"))
    files = {}
    for rel in ["data/real_screens.json", "data/reference_screens.json",
                "data/ocr_lang_map.json", "data/url_candidates.json", "data/youtube_urls.json",
                "data/teacher_4b_subset.json",
                "fixtures/real_screens_allowed"]:
        p = ROOT / rel
        if p.is_file():
            files[rel] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    for p in sorted(RES.glob("*.json")):
        files[f"results/{p.name}"] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    for p in sorted((ROOT / "fixtures").glob("real_replay_*.json")):
        files[f"fixtures/{p.name}"] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    manifest = {
        "schema": "engawa_s2_real_screen_dataset_manifest_v1",
        "title": "Engawa Social & Web Understanding Stage 2 — Real Screen Dataset",
        "captured_date_utc": "2026-12-20",
        "capture_method": "Microsoft Edge headless (mobile viewport 412x915, DPR1, locale/UA per language) via playwright-core; public pages only; no login, no paywall/DM/DRM/ToS bypass, no private accounts or credentials.",
        "total_valid_real_screens": len(screens),
        "target_range": "200-500",
        "category_counts": dict(cat_counts),
        "language_counts": dict(lang_counts),
        "split_counts": dict(split_counts),
        "source_kind_counts": {f"{k[0]}:{k[1]}": v for k, v in sorted(kind_counts.items())},
        "category_language_split_counts": {f"{k[0]}|{k[1]}|{k[2]}": v for k, v in sorted(counts.items())},
        "storage_counts": dict(storage_counts),
        "committable_screenshot_files": len(allowed),
        "committable_screenshot_bytes_estimate": sum(x["screenshot_bytes"] or 0 for x in screens if x["storage"] == "repo_committable"),
        "unique_urls": len(set(urls)), "duplicate_urls_among_valid": dup_urls,
        "cross_split_shared_url_count": split_url_overlap,
        "split_isolation": {
            "method": "sha256(category|language|url) mod 100 -> train<55, calib<75, test>=75",
            "cross_split_same_url": split_url_overlap,
        },
        "languages": ["ja", "en", "zh-Hant", "zh-Hans"],
        "label_provenance": {
            "human_labels": 0,
            "teacher_vlm_labels_used_as_ground_truth": 0,
            "independent_reference": "Browser DOM/accessibility-derived visible text lines, headings, image alt, regions and anchors captured at the same moment (stage2_ref.py).",
            "reference_limitations": "DOM token-line reconstruction can merge UI fragments (seen in a few banners); it is independent of OCR/teacher but not a human transcription. Attribution references are extracted from visible DOM anchors/title/host.",
            "ocr_ground_truth": "DOM-derived visible-text reference; real OCR outputs evaluated against it (RapidOCR 1.2.3, RapidOCR 3.10 lang-specific, Qwen3-VL OCR if run).",
        },
        "privacy_and_license": {
            "private_accounts": 0, "dms": 0, "credentials": 0, "paywalled_or_drm": 0,
            "x_public_embeds": {"count": kind_counts.get(("x_sns", "x_embed"), 0), "source": "official platform.twitter.com embed pages for public posts", "screenshot_storage": "not committed (derived fixture only; URL/hash recorded)"},
            "mastodon_public_posts": {"count": kind_counts.get(("x_sns", "mastodon"), 0), "source": "Mastodon public tag RSS feeds and public post pages (substitute for X feed; X login not used)", "screenshot_storage": "not committed"},
            "youtube_public_watch_pages": {"count": kind_counts.get(("youtube", "youtube"), 0), "source": "public mobile YouTube watch pages discovered via public search (no login; video media blocked)", "screenshot_storage": "not committed"},
            "wikipedia": {"count": kind_counts.get(("web", "wikipedia"), 0), "license": "CC BY-SA 4.0", "screenshot_storage": "committed with attribution URL/title in fixtures/real_screens_allowed"},
            "arxiv_and_docs": {"count": kind_counts.get(("web", "arxiv"), 0) + kind_counts.get(("web", "docs"), 0), "screenshot_storage": "not committed (derived only)"},
            "unknown_public_sites": {"count": kind_counts.get(("unknown_site", "unknown_site"), 0), "note": "public web apps/sites in mobile browser; native Android app screens not captured (no device/emulator).", "screenshot_storage": "not committed"},
        },
        "known_limitations": [
            "X app feed requires login; only public X post embeds (27) captured; SNS category supplemented with Mastodon (100) as explicitly allowed substitution.",
            "Native Android app screenshots / AccessibilityService trees were not available; browser DOM/accessibility-derived nodes are used as the accessibility route proxy. Unknown apps are actually unknown public mobile web apps/sites.",
            "Chinese SNS (zh-Hans) coverage is thin (2 of 127 SNS screens); language distribution is imbalanced.",
            "YouTube captures are public watch pages with paused/embedded video frames and UI, not recorded multi-minute playback with audio.",
            "No human evaluation labels were collected; DOM-derived references are independent of OCR/teacher but imperfect.",
            "Raw screenshots of X/Mastodon/YouTube/other non-CC pages are not committed; their URL/SHA-256/hash/reference/DOM/OCR fixtures are saved and re-capture script is provided.",
        ],
        "capture_counts": {"url_candidates": len(cands), "youtube_candidates": len(yt), "raw_attempts": len(raw),
                           "valid": sum(1 for r in raw if r.get("valid")), "invalid": sum(1 for r in raw if not r.get("valid"))},
        "files": files,
        "reference_coverage": {"screens_with_attribution": sum(1 for r in refs.values() if r["reference_attribution"]),
                               "screens_with_important_lines": sum(1 for r in refs.values() if r["reference_important_lines"])},
    }
    out = ROOT / "REAL_SCREEN_DATASET_MANIFEST.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", out, "screens", len(screens), "counts", dict(cat_counts), dict(lang_counts))


if __name__ == "__main__":
    main()

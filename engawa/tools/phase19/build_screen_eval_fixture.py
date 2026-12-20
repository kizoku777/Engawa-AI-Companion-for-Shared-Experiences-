#!/usr/bin/env python3
"""Build the compact Phase 19 product-path screen-understanding evaluation fixture.

It reuses (does not repeat) the Stage 2 real-screen research dataset at
`research/social-web-understanding-stage2` @ 57f0497:
  - data/real_screens.json (302 real captured public pages; DOM proxy AX nodes + OCR line outputs)
  - data/reference_screens.json (DOM-derived weak references; not human labels)
The generated fixture contains only the observation inputs needed by the pure-Java product engine
(Accessibility/DOM-proxy node text+bounds and existing RapidOCR research line outputs) and the
answerable/unanswerable questions with DOM-weak expected answers. It is test-only and never bundled
into the APK. Raw @handles are NOT stored in the reference answers (only stable hashes); input lines
come from the research dataset and are needed to test handle anonymization and attribution.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

BRANCH = "origin/research/social-web-understanding-stage2"
BASE = "research/social-web-understanding-stage2"
SCREENS_PER_DOMAIN = 28
UNANSWERABLE_PER_DOMAIN = 32
DOMAINS = {"x_sns": "sns", "youtube": "youtube", "web": "web"}
LANG_ORDER = ["ja", "en", "zh-Hant", "zh-Hans"]
SPLIT_ORDER = {"test": 0, "calib": 1, "train": 2}


def show(path: str) -> bytes:
    return subprocess.check_output(["git", "show", f"{BRANCH}:{BASE}/{path}"])


def load_json(path: str, data_dir: Path | None):
    if data_dir is not None:
        p = data_dir / Path(path).name
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return json.loads(show(path))


def handle_hash(raw: str) -> str:
    h = (raw or "").strip().lower()
    if h.startswith("@"):
        h = h[1:]
    return hashlib.sha256(("handle:" + h).encode("utf-8")).hexdigest()[:16]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compact_ax(dom: dict) -> list[dict]:
    out = []
    for n in (dom or {}).get("ax_nodes", [])[:80]:
        text = str(n.get("text", "") or "").strip()
        if not text:
            continue
        b = n.get("bounds") or [0, 0, 0, 0]
        out.append({"t": text[:400], "l": int(b[0]), "tp": int(b[1]), "r": int(b[0] + b[2]), "b": int(b[1] + b[3]),
                    "h": bool(n.get("heading")), "c": bool(n.get("clickable"))})
    return out


def compact_ocr(lines: list[dict]) -> list[dict]:
    out = []
    for line in lines[:70]:
        text = str(line.get("text", "") or "").strip()
        if not text:
            continue
        b = line.get("bbox") or [0, 0, 0, 0]
        out.append({"t": text[:400], "l": int(b[0]), "tp": int(b[1]), "r": int(b[0] + b[2]), "b": int(b[1] + b[3]),
                    "s": round(float(line.get("score", -1.0)), 4)})
    return out


def strip_handles(text: str) -> str:
    import re
    return re.sub(r"(?<![A-Za-z0-9._%+-])@[A-Za-z0-9_]{2,30}(?:@[A-Za-z0-9.-]+)?", "", text or "").strip()


def strip_urls(text: str) -> str:
    import re
    return re.sub(r"https?://[^\s]+", "", text or "").strip()


def is_metadata_like_reference_line(line: str) -> bool:
    """Reference important lines from DOM sometimes include UI metadata (view counts, like counts, timestamps,
    follow/reply chrome). The Phase 19 product contract explicitly separates those from content, so key-point
    questions use content-bearing reference lines and record this filter in the manifest."""
    import re
    l = (line or "").strip().lower()
    if not l:
        return True
    if re.search(r"(高評価.*回視聴|高評価.*視聴|回視聴|万回視聴|views?\b|likes?\b|subscribers?\b|replies\b|follow|フォロー|チャンネル登録|コメント\s*\d|件のコメント)", l):
        return True
    if re.search(r"^(read\s+)?[\d.,]+\s*[kmb]?$", l):
        return True
    if re.search(r"[•·]\s*\d+\s*(秒|分|時間|日|週間|か月|年)前", l):
        return True
    if re.search(r"\b(reply|repost|copy link to post|show this thread)\b", l):
        return True
    if re.search(r"(powered by mastodon|skip to main content|sign up|log in)", l):
        return True
    if re.search(r"(広告|sponsored|promoted|贊助|赞助)", l) and len(l) <= 80:
        return True
    return False


def select_screens(screens: list[dict], refs: dict, domain: str) -> list[dict]:
    pool = [s for s in screens if s.get("category") == domain]
    # balance languages, prefer test split and screens with reference attribution
    def key(s):
        lang_i = LANG_ORDER.index(s.get("language")) if s.get("language") in LANG_ORDER else 9
        ref = refs.get(s["screen_id"], {})
        return (0 if ref.get("reference_attribution") else 1, SPLIT_ORDER.get(s.get("split"), 3), lang_i,
                s["screen_id"])
    pool.sort(key=key)
    chosen = []
    # round-robin by language first so all four languages are represented
    by_lang = {lang: [s for s in pool if s.get("language") == lang] for lang in LANG_ORDER}
    for lang in LANG_ORDER:
        for s in by_lang[lang][:max(1, SCREENS_PER_DOMAIN // 4)]:
            if s not in chosen:
                chosen.append(s)
    for s in pool:
        if len(chosen) >= SCREENS_PER_DOMAIN:
            break
        if s not in chosen:
            chosen.append(s)
    return chosen[:SCREENS_PER_DOMAIN]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=Path("engawa/app/src/test/resources/phase19/screen_understanding_eval.json"))
    ap.add_argument("--manifest", type=Path, default=Path("engawa/quality/phase19/DATASET_MANIFEST.json"))
    args = ap.parse_args()

    screens = load_json("data/real_screens.json", args.data_dir)
    refs = load_json("data/reference_screens.json", args.data_dir)
    ocr_res = load_json("results/ocr_modern_rapidocr310.json", args.data_dir)
    ocr_files = ocr_res.get("files", ocr_res)

    categories = []
    for domain, cat in DOMAINS.items():
        chosen = select_screens(screens, refs, domain)
        for s in chosen:
            sid = s["screen_id"]
            ref = refs.get(sid, {})
            dom = s.get("dom") or {}
            ocr_lines = s.get("ocr_lines_modern") or ocr_files.get(sid, {}).get("lines") or s.get("ocr_lines_old") or []
            ax = compact_ax(dom)
            ocr = compact_ocr(ocr_lines)
            att = str(ref.get("reference_attribution") or "")
            att_type = str(ref.get("reference_attribution_type") or "unknown")
            is_handle = att.startswith("@")
            ref_title = str(ref.get("reference_article_title") or "")
            important = [str(x) for x in (ref.get("reference_important_lines") or []) if str(x).strip()]
            entry = {
                "id": sid, "domain": domain, "category": cat, "language": s.get("language"),
                "split": s.get("split"), "source_kind": s.get("source_kind"),
                "page_title": s.get("page_title") or "",
                "url": s.get("final_url") or s.get("url") or "",
                "ax_nodes": ax, "ocr_lines": ocr,
                "ref": {
                    "attribution_type": att_type,
                    "attribution_is_handle": is_handle,
                    "attribution_hash": handle_hash(att) if is_handle else "",
                    "attribution_public": "" if is_handle else att,
                    "host": ref.get("reference_host") or "",
                    "article_title": ref_title,
                    "important_lines": important[:4],
                    "category": cat,
                },
            }
            # Answerable questions are generated from the DOM-weak reference. They are proxies, not human GT.
            qs = [{"id": sid + ":category", "type": "category", "answerable": True, "expected": cat}]
            if att:
                qs.append({"id": sid + ":attribution", "type": "attribution", "answerable": True,
                           "expected_handle_hash": handle_hash(att) if is_handle else "",
                           "expected_public": "" if is_handle else att,
                           "expected_type": att_type})
            if ref_title:
                qs.append({"id": sid + ":title", "type": "title", "answerable": True, "expected": ref_title})
            kp = []
            for line in important:
                if len(line.strip()) < 8 or line.strip() in kp or is_metadata_like_reference_line(line):
                    continue
                kp.append(line.strip())
                if len(kp) >= 2:
                    break
            for i, line in enumerate(kp):
                qs.append({"id": f"{sid}:keypoint{i+1}", "type": "key_point", "answerable": True, "expected": line})
            entry["questions"] = qs
            categories.append(entry)

    # Unanswerable variants: derived from selected screens by removing the information required to answer.
    by_domain = {d: [e for e in categories if e["domain"] == d] for d in DOMAINS}
    unanswerable = []
    for domain, entries in by_domain.items():
        if domain == "youtube":
            for i in range(16):
                e = entries[i % len(entries)]
                unanswerable.append({"id": f"{e['id']}:ua_audio_{i}", "domain": domain, "type": "unanswerable_audio",
                                     "answerable": False, "expected": "ABSTAIN", "source_id": e["id"],
                                     "variant": "base"})
            for i in range(16):
                e = entries[(i + 3) % len(entries)]
                unanswerable.append({"id": f"{e['id']}:ua_attr_{i}", "domain": domain, "type": "unanswerable_attribution",
                                     "answerable": False, "expected": "ABSTAIN", "source_id": e["id"],
                                     "variant": "no_handle"})
        elif domain == "x_sns":
            for i in range(16):
                e = entries[i % len(entries)]
                unanswerable.append({"id": f"{e['id']}:ua_attr_{i}", "domain": domain, "type": "unanswerable_attribution",
                                     "answerable": False, "expected": "ABSTAIN", "source_id": e["id"],
                                     "variant": "no_handle_no_title_no_url"})
            for i in range(16):
                e = entries[(i + 5) % len(entries)]
                unanswerable.append({"id": f"{e['id']}:ua_url_{i}", "domain": domain, "type": "unanswerable_url",
                                     "answerable": False, "expected": "ABSTAIN", "source_id": e["id"],
                                     "variant": "no_url"})
        else:  # web
            for i in range(16):
                e = entries[i % len(entries)]
                unanswerable.append({"id": f"{e['id']}:ua_host_{i}", "domain": domain, "type": "unanswerable_site",
                                     "answerable": False, "expected": "ABSTAIN", "source_id": e["id"],
                                     "variant": "no_url_no_title"})
            for i in range(16):
                e = entries[(i + 4) % len(entries)]
                unanswerable.append({"id": f"{e['id']}:ua_offscreen_{i}", "domain": domain, "type": "unanswerable_offscreen",
                                     "answerable": False, "expected": "ABSTAIN", "source_id": e["id"],
                                     "variant": "heading_only"})

    # Verify question counts per domain.
    counts = {}
    for domain in DOMAINS:
        ans = [q for e in by_domain[domain] for q in e["questions"]]
        ua = [u for u in unanswerable if u["domain"] == domain]
        counts[domain] = {"screens": len(by_domain[domain]), "answerable": len(ans), "unanswerable": len(ua),
                          "by_language": {}}
        for lang in LANG_ORDER:
            counts[domain]["by_language"][lang] = len([e for e in by_domain[domain] if e["language"] == lang])
        if len(ans) < 100:
            raise SystemExit(f"domain {domain} has only {len(ans)} answerable questions (<100)")
        if len(ua) < 30:
            raise SystemExit(f"domain {domain} has only {len(ua)} unanswerable questions (<30)")

    fixture = {
        "schema": "engawa-phase19-screen-eval-v1",
        "provenance": {
            "research_branch": BRANCH,
            "research_base_commit": "57f0497",
            "uses": ["data/real_screens.json", "data/reference_screens.json", "results/ocr_modern_rapidocr310.json"],
            "labels": "DOM-derived weak references (not human ground truth); 0 human evaluators; 0 real DeepSeek calls",
            "dataset_kind": "real_captured_public_pages_proxy_AX_and_research_OCR",
            "key_point_filter": "metadata/UI-only reference lines (view/like counts, timestamps, follow/reply chrome, ads) are excluded from key-point questions because the product contract separates them from content; raw reference counts remain in the source research",
        },
        "screens": categories,
        "unanswerable": unanswerable,
        "counts": counts,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(fixture, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    manifest = {
        "schema": "engawa-phase19-dataset-manifest-v1",
        "fixture_file": str(args.out).replace("\\", "/"),
        "fixture_sha256": sha256_file(args.out),
        "fixture_bytes": args.out.stat().st_size,
        "provenance": fixture["provenance"],
        "counts": counts,
        "language_order": LANG_ORDER,
        "limitations": [
            "DOM-proxy AX and research RapidOCR line outputs, not native Android AccessibilityService/ML Kit captures",
            "DOM-derived weak references; no human labels; X real app screens 0; YouTube audio/ASR not present",
            "primarily test split but includes calib/train screens to reach the 100+ per-domain requirement",
            "product-path JVM evaluation only; physical-device 90% acceptance remains unverified (Issue #26)",
        ],
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(counts, ensure_ascii=False))
    print("fixture bytes", args.out.stat().st_size, "sha256", manifest["fixture_sha256"])


if __name__ == "__main__":
    main()

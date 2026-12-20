#!/usr/bin/env python3
"""Stage 14: merge prior (indep b38293d) + new (s14-data) captures into one dataset manifest with disjoint train/eval splits.

Splits (no site/title/channel/layout overlap):
  web: train_wiki = Wikipedia-family hosts (weak-label training pool) | eval_web = non-wiki sites (incl. unknown designs)
  youtube: train_channel vs eval_channel = disjoint author/channel sets (deterministic split) ; titles disjoint asserted
  sns synthetic: train_layout = prior 24 authored screens (6 seen scene types) | eval_sns_unseen_layout = new 20 screens (5 unseen scene types)
  sns real (Commons): unlabeled descriptive pool (old 31 + new)
Outputs: data/s14_dataset_manifest.json, data/s14_split_assertions.json
"""
from __future__ import annotations

import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
PRIOR = ROOT / "inputs" / "prior" / "indep"
OLD_DATA = Path(os.environ.get("SWEB_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb-data"))
NEW_DATA = Path(os.environ.get("S14_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\s14-data"))


def load(p: Path, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def host(url: str) -> str:
    try:
        return urlparse(url).netloc.lower()
    except Exception:
        return ""


def web_split(pid: str, url: str, new_flag: bool, new_group: str = "") -> str:
    h = host(url)
    wiki_hosts = ("wikipedia.org", "wikibooks.org", "wikinews.org")
    if new_flag:
        return "train_wiki" if new_group == "train_wiki" else ("eval_unknown" if new_group == "eval_unknown" else "eval_web")
    if pid == "simple_wiki":
        return "eval_unknown"  # portal-like Main_Page (dom_title 'Wikipedia' collides with www.wikipedia.org portal; host simple.wikipedia.org stays eval-only)
    is_wiki = h.endswith("wikipedia.org") or h.endswith("wikibooks.org") or h.endswith("wikinews.org")
    if is_wiki and not h.startswith("www.wikipedia.org"):
        return "train_wiki"
    if pid in ("gnu_home", "wikidata_q42", "archive_org", "hatena_bookmark", "zenn_home"):
        return "eval_unknown"
    return "eval_web"


def main():
    man = {"schema": "engawa-s14-dataset-manifest-v1", "web": [], "youtube": [], "sns_synthetic": [], "sns_real": []}

    # ---------------- web ----------------
    old_web = load(PRIOR / "data" / "web_capture_manifest.json", {}).get("pages", [])
    new_web = load(ROOT / "data" / "web_s14_new_manifest.json", {}).get("pages", [])
    for p in old_web:
        sp = web_split(p["id"], p.get("url", ""), False)
        man["web"].append({"id": p["id"], "origin": "prior_b38293d", "url": p.get("url"), "host": host(p.get("url", "")),
                           "lang": p.get("lang"), "category": p.get("category"), "split": sp,
                           "screenshot_ok": bool(p.get("screenshot_ok")), "dom_ok": bool(p.get("dom_ok") or (p.get("n_paragraphs") or 0) > 0),
                           "screenshot_path": p.get("screenshot_path_ephemeral"), "dom_path": str(OLD_DATA / "dom_raw" / f"{p['id']}.html"),
                           "dom_title": p.get("dom_title"), "n_paragraphs": p.get("n_paragraphs"), "n_links": p.get("n_links")})
    for p in new_web:
        sp = web_split(p["id"], p.get("url", ""), True, p.get("split_group", ""))
        man["web"].append({"id": p["id"], "origin": "new_s14", "url": p.get("url"), "host": host(p.get("url", "")),
                           "lang": p.get("lang"), "category": p.get("category"), "split": sp,
                           "screenshot_ok": bool(p.get("screenshot_ok")), "dom_ok": bool(p.get("dom_ok")),
                           "screenshot_path": p.get("screenshot_path_ephemeral"), "dom_path": str(NEW_DATA / "dom_raw" / f"{p['id']}.html"),
                           "dom_title": p.get("dom_title"), "n_paragraphs": p.get("n_paragraphs"), "n_links": p.get("n_links")})

    # ---------------- youtube ----------------
    old_yt = load(PRIOR / "data" / "youtube_capture_manifest.json", {}).get("videos", [])
    new_yt = load(ROOT / "data" / "youtube_s14_new_manifest.json", {}).get("videos", [])
    yt_all = []
    for v in old_yt:
        yt_all.append({"id": v["id"], "origin": "prior_b38293d", "title": v.get("title"), "channel": v.get("author_name"),
                       "lang_query": v.get("search_hl"), "thumbnail_path": v.get("thumbnail_path_ephemeral"),
                       "transcript": v.get("transcript"), "transcript_path": v.get("transcript_file_ephemeral")})
    for v in new_yt:
        yt_all.append({"id": v["id"], "origin": "new_s14", "title": v.get("title"), "channel": v.get("author_name"),
                       "lang_query": v.get("search_hl"), "thumbnail_path": v.get("thumbnail_path_ephemeral"),
                       "transcript": v.get("transcript"), "transcript_path": v.get("transcript_file_ephemeral")})
    # deterministic channel split with balancing: sort unique channels, alternate by sorted order (eval gets even indices)
    channels = sorted({(v.get("channel") or "").strip() for v in yt_all if (v.get("channel") or "").strip()})
    ch_split = {c: ("eval_channel" if i % 2 == 0 else "train_channel") for i, c in enumerate(channels)}
    # rebalance if needed so both sides have >= 8 with-transcript videos
    def counts():
        tr = Counter()
        for v in yt_all:
            if (v.get("transcript") or {}).get("ok"):
                tr[ch_split.get((v.get("channel") or "").strip(), "train_channel")] += 1
        return tr
    # Phase 1: balance transcript-bearing channels; Phase 2: distribute remaining channels to balance total video counts.
    ch_stats = defaultdict(lambda: [0, 0])
    for v in yt_all:
        c = (v.get("channel") or "").strip()
        ch_stats[c][0 if (v.get("transcript") or {}).get("ok") else 1] += 1
    order_tr = sorted([c for c in ch_stats if ch_stats[c][0] > 0], key=lambda c: (-ch_stats[c][0], c))
    e = t = 0
    for c in order_tr:
        if e <= t:
            ch_split[c] = "eval_channel"; e += ch_stats[c][0]; 
        else:
            ch_split[c] = "train_channel"; t += ch_stats[c][0]
    ev_total = sum(sum(ch_stats[c]) for c in ch_stats if ch_split.get(c) == "eval_channel")
    tr_total = sum(sum(ch_stats[c]) for c in ch_stats if ch_split.get(c) != "eval_channel")
    order_notr = sorted([c for c in ch_stats if ch_stats[c][0] == 0], key=lambda c: (-ch_stats[c][1], c))
    for c in order_notr:
        if ev_total <= tr_total:
            ch_split[c] = "eval_channel"; ev_total += ch_stats[c][1]
        else:
            ch_split[c] = "train_channel"; tr_total += ch_stats[c][1]
    for v in yt_all:
        v["split"] = ch_split.get((v.get("channel") or "").strip(), "train_channel")
        v["has_transcript"] = bool((v.get("transcript") or {}).get("ok"))
        v["lang"] = v.get("lang_query")
        man["youtube"].append(v)

    # ---------------- synthetic SNS ----------------
    old_syn = load(PRIOR / "data" / "synthetic_sns_manifest.json", {}).get("items", [])
    new_syn = load(ROOT / "data" / "synthetic_s14_new_manifest.json", {}).get("items", [])
    for s in old_syn:
        man["sns_synthetic"].append({"id": s["id"], "origin": "prior_b38293d", "split": "train_layout", "scene": s["authored_labels"]["scene"],
                                     "lang": s["authored_labels"]["lang"], "authored_labels": s["authored_labels"],
                                     "screenshot_ok": bool(s.get("screenshot_ok")), "screenshot_path": s.get("screenshot_path_ephemeral")})
    for s in new_syn:
        man["sns_synthetic"].append({"id": s["id"], "origin": "new_s14", "split": "eval_sns_unseen_layout", "scene": s["authored_labels"]["scene"],
                                     "lang": s["authored_labels"]["lang"], "authored_labels": s["authored_labels"],
                                     "screenshot_ok": bool(s.get("screenshot_ok")), "screenshot_path": s.get("screenshot_path_ephemeral")})

    # ---------------- real Commons SNS ----------------
    old_sns = load(PRIOR / "data" / "sns_capture_manifest.json", {}).get("items", [])
    new_sns = load(ROOT / "data" / "sns_s14_new_manifest.json", {}).get("items", [])
    for s in old_sns:
        man["sns_real"].append({"id": s["id"], "origin": "prior_b38293d", "cluster": s.get("cluster"), "license": s.get("license"),
                                "commons_title": s.get("commons_title"), "screenshot_path": s.get("path_ephemeral")})
    for s in new_sns:
        man["sns_real"].append({"id": s["id"], "origin": "new_s14", "cluster": s.get("cluster"), "license": s.get("license"),
                                "commons_title": s.get("commons_title"), "screenshot_path": s.get("path_ephemeral")})

    # ---------------- assertions ----------------
    assert_ = {}
    wtr = [p for p in man["web"] if p["split"] == "train_wiki"]; wev = [p for p in man["web"] if p["split"].startswith("eval")]
    assert_["web_host_overlap_train_eval"] = sorted({p["host"] for p in wtr} & {p["host"] for p in wev})
    assert_["web_title_overlap_train_eval"] = sorted({(p.get("dom_title") or "").strip().lower() for p in wtr} & {(p.get("dom_title") or "").strip().lower() for p in wev} - {""})
    ytr = [v for v in man["youtube"] if v["split"] == "train_channel"]; yev = [v for v in man["youtube"] if v["split"] == "eval_channel"]
    assert_["yt_channel_overlap_train_eval"] = sorted({(v["channel"] or "").strip() for v in ytr} & {(v["channel"] or "").strip() for v in yev})
    assert_["yt_title_overlap_train_eval"] = sorted({(v["title"] or "").strip().lower() for v in ytr} & {(v["title"] or "").strip().lower() for v in yev} - {""})
    assert_["sns_scene_overlap_train_eval"] = sorted({s["scene"] for s in man["sns_synthetic"] if s["split"] == "train_layout"} & {s["scene"] for s in man["sns_synthetic"] if s["split"] == "eval_sns_unseen_layout"})
    assert_["sns_screenshot_id_overlap"] = sorted({s["id"] for s in man["sns_synthetic"] if s["split"] == "train_layout"} & {s["id"] for s in man["sns_synthetic"] if s["split"] == "eval_sns_unseen_layout"})
    assert_["all_clean"] = all(len(v) == 0 for v in assert_.values())

    summary = {
        "web": {"n_total": len(man["web"]), "by_split": dict(Counter(p["split"] for p in man["web"])),
                "by_origin": dict(Counter(p["origin"] for p in man["web"])),
                "screenshot_ok_by_split": {k: sum(1 for p in man["web"] if p["split"] == k and p["screenshot_ok"]) for k in sorted({p["split"] for p in man["web"]})},
                "by_split_lang": {f"{s}__{l}": v for (s, l), v in sorted(Counter((p["split"], p["lang"]) for p in man["web"]).items())}},
        "youtube": {"n_total": len(man["youtube"]), "by_split": dict(Counter(v["split"] for v in man["youtube"])),
                    "transcripts_total": sum(1 for v in man["youtube"] if v.get("has_transcript")),
                    "transcripts_by_split": dict(Counter(v["split"] for v in man["youtube"] if v.get("has_transcript"))),
                    "by_split_lang": {f"{s}__{l}": v for (s, l), v in sorted(Counter((v["split"], v["lang"]) for v in man["youtube"]).items())},
                    "n_channels": len(channels)},
        "sns_synthetic": {"n_total": len(man["sns_synthetic"]), "by_split": dict(Counter(s["split"] for s in man["sns_synthetic"])),
                          "eval_scenes": sorted({s["scene"] for s in man["sns_synthetic"] if s["split"] == "eval_sns_unseen_layout"}),
                          "train_scenes": sorted({s["scene"] for s in man["sns_synthetic"] if s["split"] == "train_layout"})},
        "sns_real": {"n_total": len(man["sns_real"]), "by_origin": dict(Counter(s["origin"] for s in man["sns_real"])),
                     "by_cluster": dict(Counter(s.get("cluster") for s in man["sns_real"])),
                     "by_license": dict(Counter(s.get("license") for s in man["sns_real"]))},
    }
    out = {"schema": "engawa-s14-dataset-manifest-v1", "summary": summary, "split_assertions": assert_, **man}
    (ROOT / "data" / "s14_dataset_manifest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "data" / "s14_split_assertions.json").write_text(json.dumps(assert_, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1)[:2500])
    print("ASSERTIONS", assert_)


if __name__ == "__main__":
    main()

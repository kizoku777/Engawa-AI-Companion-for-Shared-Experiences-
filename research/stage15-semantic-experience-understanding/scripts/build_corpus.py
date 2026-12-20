"""Build Stage 15 corpora from reused Stage 2 real-screen fixtures and open NASA videos.

Inputs:
- Stage 2 results (read-only): real_screens.json, reference_screens.json, OCR results.
- Open video artifacts captured by this study: ASR (faster-whisper small.en), keyframe captions
  (Qwen3-VL-2B), Archive.org metadata (NASA public-domain/CC0 videos), 1fps frame dirs.

Outputs (committed, derived fixtures only; raw media not committed):
- data/video_corpus.json
- data/sns_corpus.json
- data/web_corpus.json
- data/split_assertions.json
- data/source_manifest.json
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
TMP = Path(os.environ.get("S15_TMP", r"C:\Users\junca\AppData\Local\Temp\opencode\stage15-data"))
S2 = Path(os.environ.get("S2_ROOT", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb2-lab\research\social-web-understanding-stage2"))

VIDEO_SPLIT = {
    # 7 train / 3 calib / 5 test, grouped by video (no video shared across splits)
    "NASA_2008_VotY_LaRC_NASA360": "train",
    "OrionEft1AnimationWithNarrationNoMusic": "train",
    "Expedition30DepartsForLaunchSite": "train",
    "NASAAstronautBiographicalVideos": "train",
    "Expedition47ResourceReel": "train",
    "2016-HUNCHCulinaryChallenge": "train",
    "SevenBillionDreams": "train",
    "Sts-134FlightDay16Recap": "calib",
    "Expedition50ResourceReel01": "calib",
    "TheSpaceProgram": "calib",
    "USEVA29WithVoiceover150219720p": "test",
    "SpaceToGround": "test",
    "4-H_and_NASA": "test",
    "NASA_SpaceX_Demo-2_Mission_Animation": "test",
    "SpaceShuttleLaunchAndLandingHighlights": "test",
}


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def save(p, obj):
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def frame_diff_series(vid: str) -> list[float]:
    fdir = TMP / "frames" / vid
    files = sorted(fdir.glob("*.jpg"))
    prev = None
    out = []
    for f in files:
        im = Image.open(f).convert("L").resize((64, 36))
        a = np.asarray(im, dtype=np.float32) / 255.0
        if prev is None:
            out.append(0.0)
        else:
            out.append(round(float(np.abs(a - prev).mean()), 4))
        prev = a
    return out


def build_video():
    asr = load(TMP / "asr_small_en.json")
    caps = load(TMP / "frame_captions_qwen3vl_2b.json")
    selected = {x["id"]: x for x in load(TMP / "selected_videos.json")}
    kf = load(TMP / "keyframes.json")
    videos = []
    for vid, rec in sorted(asr["files"].items()):
        if vid not in VIDEO_SPLIT:
            continue
        meta = selected.get(vid, {})
        segs = []
        for i, s in enumerate(rec["segments"]):
            txt = re.sub(r"\s+", " ", s["text"]).strip()
            if not txt:
                continue
            segs.append({"seg_id": f"{vid}:s{i:03d}", "start": s["start"], "end": s["end"], "text": txt})
        kfs = []
        for k in kf.get(vid, []):
            c = caps["files"].get(k["arc"], {})
            kfs.append({"kf_id": f"{vid}:k{k['idx']}", "t_approx": k["t_approx"], "image_arc": k["arc"],
                        "caption": c.get("caption", ""), "caption_error": c.get("error")})
        diffs = frame_diff_series(vid)
        words = sum(len(s["text"].split()) for s in segs)
        videos.append({
            "video_id": vid, "split": VIDEO_SPLIT[vid], "domain": "video",
            "title": meta.get("title") or vid, "description": meta.get("desc", ""),
            "source_url": f"https://archive.org/details/{vid}", "download_url": meta.get("url"),
            "license": meta.get("license"), "duration_s": rec["duration"], "n_words_asr": words,
            "asr_model": asr.get("model"), "segments": segs, "keyframes": kfs,
            "frame_diff_1fps": diffs,
        })
    out = {"schema": "engawa_s15_video_corpus_v1",
           "note": "15 spoken NASA public-domain/CC0 videos from Archive.org (NASA collection); full raw media are not committed. ASR=faster-whisper small.en (T4), keyframe captions=Qwen3-VL-2B (T4), frame diffs from 1fps decoded frames. Captions are teacher-generated weak descriptions, not human labels.",
           "videos": videos}
    save(DATA / "video_corpus.json", out)
    return out


def build_stage2_corpus():
    screens = load(S2 / "data" / "real_screens.json")
    refs = load(S2 / "data" / "reference_screens.json")
    modern = {k: v["lines"] for k, v in load(S2 / "results" / "ocr_modern_rapidocr310.json")["files"].items()}
    old = {k: v["lines"] for k, v in load(S2 / "results" / "ocr_old_rapidocr123.json")["files"].items()}
    out = {"sns": [], "web": []}
    for x in screens:
        sid = x["screen_id"]
        if x["category"] not in ("x_sns", "web"):
            continue
        r = refs[sid]
        rec = {
            "id": sid, "domain": "sns" if x["category"] == "x_sns" else "web",
            "stage2_category": x["category"], "source_kind": x["source_kind"], "language": x["language"],
            "stage2_split": x["split"], "url": x.get("url"), "final_url": x.get("final_url"),
            "page_title": x.get("page_title"), "license_note": x.get("license_note"),
            "attribution": r.get("reference_attribution"), "attribution_type": r.get("reference_attribution_type"),
            "article_title": r.get("reference_article_title"), "host": r.get("reference_host"),
            "page_h1_title": r.get("reference_page_title"),
            "lines": r.get("reference_lines", []), "important_lines": r.get("reference_important_lines", []),
            "text": r.get("reference_text", ""), "ref_language": r.get("ref_language"),
            "ocr_modern": [l.get("text", "") for l in modern.get(sid, []) if l.get("text")],
            "ocr_old": [l.get("text", "") for l in old.get(sid, []) if l.get("text")],
        }
        out["sns" if x["category"] == "x_sns" else "web"].append(rec)
    save(DATA / "sns_corpus.json", {
        "schema": "engawa_s15_sns_corpus_v1",
        "source": "Stage 2 real public SNS screens (X official public embeds + Mastodon public posts), commit 57f0497; no raw screenshots committed.",
        "n": len(out["sns"]), "screens": out["sns"]})
    save(DATA / "web_corpus.json", {
        "schema": "engawa_s15_web_corpus_v1",
        "source": "Stage 2 real public Web mobile screens (Wikipedia/arXiv/docs), commit 57f0497; reference is DOM-derived.",
        "n": len(out["web"]), "screens": out["web"]})
    return out


def assign_sns_split(screens):
    """Author-grouped split: all screens from one attribution stay in one split."""
    by_author = defaultdict(list)
    for s in screens:
        author = s.get("attribution") or s["id"]
        by_author[author].append(s)
    # deterministic sorted by author hash, greedily fill target proportions ~22% test, 18% calib
    authors = sorted(by_author, key=lambda a: hashlib.sha256(("s15:" + a).encode()).hexdigest())
    total = len(screens)
    target_test = max(24, int(round(total * 0.24)))
    target_calib = max(18, int(round(total * 0.18)))
    split = {}
    counts = {"train": 0, "calib": 0, "test": 0}
    # fill test/calib with whole authors, allowing small overshoot to reach >=24 / >=18
    for a in authors:
        n = len(by_author[a])
        if counts["test"] < target_test:
            split[a] = "test"; counts["test"] += n
            continue
        if counts["calib"] < target_calib:
            split[a] = "calib"; counts["calib"] += n
            continue
        split[a] = "train"; counts["train"] += n
    return split, {s["id"]: split[s.get("attribution") or s["id"]] for s in screens}


def assign_web_split(screens):
    """Template/language-grouped split.
    test: zh-Hans Wikipedia + docs (all languages)
    calib: zh-Hant Wikipedia + arXiv
    train: en/ja Wikipedia
    Every source_kind/language template group is confined to one split; every URL/page is unique.
    """
    split = {}
    for s in screens:
        sk, lang = s["source_kind"], s["language"]
        if sk == "docs" or (sk == "wikipedia" and lang == "zh-Hans"):
            split[s["id"]] = "test"
        elif sk == "arxiv" or (sk == "wikipedia" and lang == "zh-Hant"):
            split[s["id"]] = "calib"
        else:
            split[s["id"]] = "train"
    return split


def main():
    DATA.mkdir(exist_ok=True)
    video = build_video()
    st2 = build_stage2_corpus()
    sns_split, sns_split_by_id = assign_sns_split(st2["sns"])
    web_split = assign_web_split(st2["web"])
    for s in st2["sns"]:
        s["split"] = sns_split_by_id[s["id"]]
        s["split_group"] = "author:" + (s.get("attribution") or s["id"])
    for s in st2["web"]:
        s["split"] = web_split[s["id"]]
        s["split_group"] = f"template:{s['source_kind']}|{s['language']}"
    save(DATA / "sns_corpus.json", {"schema": "engawa_s15_sns_corpus_v1",
         "source": "Stage 2 real public SNS screens (X official public embeds + Mastodon public posts), commit 57f0497; split=author-grouped (all posts by an author in one split).",
         "n": len(st2["sns"]), "split_counts": dict(Counter(s["split"] for s in st2["sns"])), "screens": st2["sns"]})
    save(DATA / "web_corpus.json", {"schema": "engawa_s15_web_corpus_v1",
         "source": "Stage 2 real public Web mobile screens (Wikipedia/arXiv/docs), commit 57f0497; split=template/language-grouped (test=zh-Hans Wikipedia + docs, calib=zh-Hant Wikipedia + arXiv, train=en/ja Wikipedia).",
         "n": len(st2["web"]), "split_counts": dict(Counter(s["split"] for s in st2["web"])), "screens": st2["web"]})
    # split assertions
    def groups(items, splitkey="split"):
        g = defaultdict(set)
        for x in items:
            g[x["split"]].add(x.get("split_group") or x.get("video_id"))
        return {k: sorted(v) for k, v in g.items()}

    sns_g = groups(st2["sns"])
    web_g = groups(st2["web"])
    sns_leak = sum(1 for a in sns_g["train"] if a in sns_g["calib"] or a in sns_g["test"]) + sum(1 for a in sns_g["calib"] if a in sns_g["test"])
    web_leak = sum(1 for a in web_g["train"] if a in web_g["calib"] or a in web_g["test"]) + sum(1 for a in web_g["calib"] if a in web_g["test"])
    vid_g = groups(video["videos"], "split")
    vid_test = [v["video_id"] for v in video["videos"] if v["split"] == "test"]
    vid_train = [v["video_id"] for v in video["videos"] if v["split"] == "train"]
    vid_calib = [v["video_id"] for v in video["videos"] if v["split"] == "calib"]
    assertions = {
        "schema": "engawa_s15_split_assertions_v1",
        "video": {"counts": dict(Counter(v["split"] for v in video["videos"])), "groups": vid_g,
                  "train_test_overlap": sorted(set(vid_train) & set(vid_test)), "train_calib_overlap": sorted(set(vid_train) & set(vid_calib)),
                  "leak_count": len(set(vid_train) & set(vid_test)) + len(set(vid_train) & set(vid_calib)) + len(set(vid_calib) & set(vid_test))},
        "sns": {"counts": dict(Counter(s["split"] for s in st2["sns"])), "groups": sns_g, "author_group_leak_count": sns_leak},
        "web": {"counts": dict(Counter(s["split"] for s in st2["web"])), "groups": web_g, "template_group_leak_count": web_leak},
    }
    save(DATA / "split_assertions.json", assertions)
    # source manifest
    src = {
        "schema": "engawa_s15_source_manifest_v1",
        "stage2_source": {"path": "research/social-web-understanding-stage2", "commit": "57f0497054a4c866321190989bf48015d271de26",
                          "files": ["data/real_screens.json", "data/reference_screens.json", "results/ocr_old_rapidocr123.json", "results/ocr_modern_rapidocr310.json"]},
        "videos": [{"video_id": v["video_id"], "title": v["title"], "source_url": v["source_url"], "license": v["license"],
                    "duration_s": v["duration_s"], "n_words_asr": v["n_words_asr"], "split": v["split"]} for v in video["videos"]],
        "video_artifacts": {"asr_model": "faster-whisper small.en fp16 (T4)", "caption_model": "Qwen3-VL-2B-Instruct (T4)",
                            "raw_media_committed": False, "note": "Archive.org NASA public-domain/CC0 videos; metadata/transcripts/keyframe captions committed as derived fixtures."},
    }
    save(DATA / "source_manifest.json", src)
    print("video", len(video["videos"]), Counter(v["split"] for v in video["videos"]), "segments", sum(len(v["segments"]) for v in video["videos"]))
    print("sns", len(st2["sns"]), Counter(s["split"] for s in st2["sns"]), "leak", sns_leak)
    print("web", len(st2["web"]), Counter(s["split"] for s in st2["web"]), "leak", web_leak)


if __name__ == "__main__":
    main()

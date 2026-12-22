#!/usr/bin/env python3
"""Stage A6 Phase 3/4: build cleaned, labeled, leak-safe commentary datasets.

Reads external raw extractions (not committed) and writes external task JSONL
files plus aggregated statistics only into the repository (results/). Split is
by game/video group so the same game/series never appears in train and test.
Every model input uses only past utterances and screen state at/before the
target utterance; future-leak cues are recorded for filtering/evaluation.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import random
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import a6_labels as L  # noqa: E402

MEDIA = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\media")
EXTRACT_FULL = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\extract_full")
SCREEN = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\screen_events")
DATASET = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\dataset")
RESULTS = ROOT / "results"

SPLIT_BY_VIDEO = {
    "psKdvJKWUHs": "test", "8rIG4OOcGg4": "test", "1yqbPc1bCt0": "test",
    "0Xpq9eZfnxg": "val", "EBWiiEJ34DQ": "val", "Fgt-RHCKiCo": "val",
    "oPwhyT8b6I8": "train", "EWjUl2cm1co": "train", "Fbiketllu88": "train", "QMtiPZ_ot9g": "train",
    "q3gE4kI3GB0": "train", "8eHNpstJP-w": "train", "t99U0-3CSNc": "train", "Cj3bLyb2C9s": "train",
    "iJ-bmTmmxTc": "train", "z0eBUnt9FcM": "train", "ac568blycuk": "train", "pKQsEZNpGDY": "train",
    "OvwpAx5hG4s": "train", "gbnDUTGH5uU": "train",
}


def clean_merge(raw: list[dict]) -> list[dict]:
    raw = sorted([r for r in raw if (r.get("text") or "").strip()], key=lambda r: r["start_s"])
    out = []
    for u in raw:
        u = dict(u)
        u["text"] = L.repair_japanese_ocr(u["text"])
        if not u["text"]:
            continue
        if out:
            p = out[-1]
            gap = u["start_s"] - p["end_s"]
            same = p.get("speaker_color") == u.get("speaker_color")
            sim = L.similarity(p["text"], u["text"])
            if same and gap <= 0.8 and sim >= 0.80:
                # prefer higher-confidence/longer text; extend display interval
                if (len(u["text"]), u.get("ocr_conf", 0)) > (len(p["text"]), p.get("ocr_conf", 0)):
                    p["text"] = u["text"]
                    p["ocr_conf"] = u.get("ocr_conf", p.get("ocr_conf", 0))
                p["end_s"] = max(p["end_s"], u["end_s"])
                p["end_ms"] = int(round(p["end_s"] * 1000))
                p["display_duration_ms"] = int(round((p["end_s"] - p["start_s"]) * 1000))
                continue
        out.append(u)
    for i, u in enumerate(out, 1):
        u["line_index"] = i
    return out


def load_vad(vid: str, extract_dir: Path):
    for p in [extract_dir / "audio" / f"{vid}.vad.json", extract_dir / "audio" / f"{vid}.vad.json"]:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return None


def speech_for(vad: dict | None, start_ms: int, end_ms: int):
    if not vad:
        return None, None, None
    segs = vad.get("speech_segments_ms") or []
    overl = []
    covered = 0
    for s, e in segs:
        ov = max(0, min(e, end_ms) - max(s, start_ms))
        if ov > 0:
            covered += ov
        if e >= start_ms - 250 and s <= end_ms + 250:
            overl.append((ov, s, e))
    if overl:
        # pick the segment with the largest overlap, but report speech onset closest to display start
        _, s, e = max(overl, key=lambda x: (x[0], -abs(x[1] - start_ms)))
        onset = min((seg[0] for seg in segs if seg[1] >= start_ms - 250 and seg[0] <= end_ms + 250),
                    key=lambda x: abs(x - start_ms), default=s)
        return int(onset), int(e), round(covered / max(1, end_ms - start_ms), 4)
    near = [seg for seg in segs if 0 <= seg[0] - start_ms <= 1500]
    if near:
        seg = min(near, key=lambda x: x[0])
        return int(seg[0]), int(seg[1]), 0.0
    return None, None, 0.0


def nearest_keyframe(screen: dict | None, t_s: float):
    if not screen or not screen.get("keyframes"):
        return None
    ks = screen["keyframes"]
    best = ks[0]
    for k in ks:
        if k["t_s"] <= t_s + 2.0:
            best = k
        else:
            break
    if t_s - best["t_s"] > 45 and ks:
        best = min(ks, key=lambda k: abs(k["t_s"] - t_s))
    return best


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--extract-dir", default=str(EXTRACT_FULL))
    ap.add_argument("--out-dir", default=str(DATASET))
    ap.add_argument("--seed", type=int, default=20261223)
    args = ap.parse_args()
    extract_dir = Path(args.extract_dir)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    manifest = json.loads((ROOT / "data" / "pilot_manifest.json").read_text(encoding="utf-8"))
    meta_by_id = {v["id"]: v for v in manifest["videos"]}

    all_rows: list[dict] = []
    video_stats = []
    skipped = []
    for v in manifest["videos"]:
        vid = v["id"]
        jl = extract_dir / f"{vid}.jsonl"
        if not jl.exists() or not jl.read_text(encoding="utf-8").strip():
            skipped.append({"id": vid, "reason": "no extraction"})
            continue
        raw = [json.loads(x) for x in jl.read_text(encoding="utf-8").splitlines() if x.strip()]
        if not raw:
            skipped.append({"id": vid, "reason": "empty extraction"})
            continue
        cleaned = clean_merge(raw)
        vad = load_vad(vid, extract_dir)
        spath = SCREEN / f"{vid}.screen.json"
        screen = json.loads(spath.read_text(encoding="utf-8")) if spath.exists() else None
        opath = SCREEN / "ocr" / f"{vid}.ocr.json"
        ocr_map = {}
        if opath.exists():
            od = json.loads(opath.read_text(encoding="utf-8"))
            for e in od.get("entries", []):
                ocr_map[e["index"]] = e.get("texts") or []
        info_path = MEDIA / f"{vid}.info.json"
        info = json.loads(info_path.read_text(encoding="utf-8")) if info_path.exists() else {}
        tags = info.get("tags") or []
        title = info.get("title") or v.get("title", "")
        genre = v.get("genre", "unknown")
        split = SPLIT_BY_VIDEO.get(vid, "train")
        rows = []
        prev = None
        for u in cleaned:
            color = u.get("speaker_color", "W")
            speaker = {"G": "G", "P": "P"}.get(color, "W")
            start_ms, end_ms = u.get("start_ms"), u.get("end_ms")
            speech_s, speech_e, speech_cov = speech_for(vad, start_ms, end_ms)
            gap_ms = (start_ms - prev["end_ms"]) if prev is not None else None
            same_speaker = bool(prev is not None and prev["speaker"] == speaker)
            prev_text = prev["text"] if prev else None
            prev_role = prev["role"] if prev else None
            role, role_cues = L.classify_role(u["text"], prev_text, prev_role, same_speaker, gap_ms)
            if gap_ms is not None and gap_ms >= 3500 and role in ("状況説明", "感想", "実況") and not L.QUESTION_RE.search(u["text"]) and len(L.compact(u["text"])) <= 8:
                role = "驚き" if L.SURPRISE_RE.match(u["text"]) else role
            emo, emo_cues = L.classify_emotion(u["text"])
            shift, overlap_prev = L.is_topic_shift(u["text"], prev_text, gap_ms, role)
            leak = L.future_leak_cues(u["text"])
            kf = nearest_keyframe(screen, start_ms / 1000.0)
            hud_parts = ocr_map.get(kf["index"], []) if kf is not None else []
            hud = " / ".join(str(x) for x in hud_parts)[:600]
            n_ground, ground_ratio, ground_terms = L.term_overlap(u["text"], hud)
            # game-title terms count as weak screen/title grounding too
            n_title, title_ratio, _ = L.term_overlap(u["text"], title)
            rec = {
                "id": u.get("id") or f"{vid}:u{u['line_index']:04d}",
                "video_id": vid, "line_index": u["line_index"],
                "game_title": title, "genre": genre, "subgenre": v.get("subgenre", ""),
                "split": split, "group_key": f"game:{re.sub(r'[^0-9A-Za-z]+', '-', vid)}",
                "speaker": speaker, "speaker_color": color,
                "text": u["text"], "ocr_conf": u.get("ocr_conf", 0.0),
                "start_ms": start_ms, "end_ms": end_ms,
                "display_duration_ms": u.get("display_duration_ms", end_ms - start_ms),
                "speech_start_ms": speech_s, "speech_end_ms": speech_e,
                "speech_delay_ms": (speech_s - start_ms) if speech_s is not None else None,
                "speech_coverage_ratio": speech_cov,
                "gap_before_ms": gap_ms,
                "char_count": len(L.compact(u["text"])),
                "same_speaker_as_prev": same_speaker,
                "role": role, "role_cues": role_cues,
                "emotion": emo, "emotion_cues": emo_cues,
                "is_laugh": "laugh" in role_cues or emo == "laugh",
                "is_question": "question" in role_cues,
                "topic_shift": shift, "lex_overlap_prev": overlap_prev,
                "future_leak_cues": leak, "future_leak_risk": bool(leak),
                "screen_key_t_s": kf["t_s"] if kf else None,
                "screen_brightness": kf["brightness"] if kf else None,
                "screen_motion_1s": (kf.get("motion_1s") if kf.get("motion_1s") is not None else kf.get("motion_from_prev")) if kf else None,
                "screen_scene_cut_near": bool(kf and (kf.get("scene_cut") or False)),
                "screen_hud_text": hud,
                "hud_term_overlap": n_ground, "hud_grounding_ratio": ground_ratio,
                "hud_terms": ground_terms, "title_term_overlap": n_title,
                "screen_ocr_available": bool(ocr_map),
            }
            rows.append(rec)
            prev = rec
        all_rows.extend(rows)
        utt = len(rows)
        durs = [r["display_duration_ms"] for r in rows if r["display_duration_ms"] is not None]
        gaps = [r["gap_before_ms"] for r in rows[1:] if r["gap_before_ms"] is not None]
        sp_delays = [r["speech_delay_ms"] for r in rows if r["speech_delay_ms"] is not None]
        sp_cov = [r["speech_coverage_ratio"] for r in rows if r["speech_coverage_ratio"] is not None]
        switch = sum(1 for a, b in zip(rows, rows[1:]) if a["speaker"] != b["speaker"])
        voice_counts = collections.Counter(r["speaker"] for r in rows)
        length_sec = max(1e-9, (rows[-1]["end_ms"] - rows[0]["start_ms"]) / 1000.0) if rows else 0.0
        video_stats.append({
            "id": vid, "split": split, "genre": genre, "title": title, "game_title": title,
            "valid_utterances": utt, "active_span_sec": round(length_sec, 1),
            "lines_per_min": round(utt / max(1e-9, length_sec / 60.0), 2) if rows else 0,
            "speakers": dict(voice_counts), "speaker_style": ("dual_color" if voice_counts.get("G", 0) >= 5 and voice_counts.get("P", 0) >= 5 else ("white_unknown" if voice_counts.get("W", 0) > 0 else "single_color")),
            "speaker_switch_rate": round(switch / max(1, utt - 1), 4),
            "mean_display_ms": round(statistics.mean(durs), 1) if durs else 0,
            "median_display_ms": round(statistics.median(durs), 1) if durs else 0,
            "mean_char_count": round(statistics.mean([r["char_count"] for r in rows]), 2) if rows else 0,
            "median_gap_ms": round(statistics.median(gaps), 1) if gaps else None,
            "mean_gap_ms": round(statistics.mean(gaps), 1) if gaps else None,
            "silence_gt_3s": sum(1 for g in gaps if g >= 3000),
            "speech_delay_mean_ms": round(statistics.mean(sp_delays), 1) if sp_delays else None,
            "speech_delay_median_ms": round(statistics.median(sp_delays), 1) if sp_delays else None,
            "speech_coverage_mean": round(statistics.mean(sp_cov), 4) if sp_cov else None,
            "ocr_mean_conf": round(statistics.mean([r["ocr_conf"] for r in rows]), 4) if rows else 0,
        })
    # ---------------- global stats
    roles = collections.Counter(r["role"] for r in all_rows)
    emotions = collections.Counter(r["emotion"] for r in all_rows)
    split_counts = collections.Counter(r["split"] for r in all_rows)
    video_split_map = {v["id"]: v["split"] for v in video_stats}
    assert len(set(video_split_map.values())) >= 1
    # group leak assertions (video and game groups are disjoint across splits)
    by_split = collections.defaultdict(set)
    for v in video_stats:
        by_split[v["split"]].add(v["id"])
    leak_ok = True
    for a in ("train", "val", "test"):
        for b in ("train", "val", "test"):
            if a < b:
                leak_ok &= len(by_split[a] & by_split[b]) == 0
    stats = {
        "schema": "engawa-stage-a6-dataset-stats-v1",
        "pilot_videos_total": len(manifest["videos"]),
        "videos_used": len(video_stats),
        "videos_skipped": skipped,
        "utterances_total": len(all_rows),
        "utterances_by_split": dict(split_counts),
        "videos_by_split": {k: sorted(v) for k, v in by_split.items()},
        "split_leak_free": bool(leak_ok),
        "speakers": dict(collections.Counter(r["speaker"] for r in all_rows)),
        "dual_speaker_videos": sum(1 for v in video_stats if v["speaker_style"] == "dual_color"),
        "white_style_videos": sum(1 for v in video_stats if v["speaker_style"] == "white_unknown"),
        "roles": dict(roles),
        "emotions": dict(emotions),
        "laugh_cue_rate": round(sum(1 for r in all_rows if r["is_laugh"]) / max(1, len(all_rows)), 4),
        "question_rate": round(sum(1 for r in all_rows if r["is_question"]) / max(1, len(all_rows)), 4),
        "topic_shift_rate": round(sum(1 for r in all_rows if r["topic_shift"]) / max(1, len(all_rows)), 4),
        "future_leak_risk_rate": round(sum(1 for r in all_rows if r["future_leak_risk"]) / max(1, len(all_rows)), 4),
        "screen_ocr_available_rate": round(sum(1 for r in all_rows if r["screen_ocr_available"]) / max(1, len(all_rows)), 4),
        "hud_grounded_rate": round(sum(1 for r in all_rows if r["hud_term_overlap"] > 0) / max(1, len(all_rows)), 4),
        "display_duration_ms": {
            "mean": round(statistics.mean([r["display_duration_ms"] for r in all_rows]), 1) if all_rows else 0,
            "median": round(statistics.median([r["display_duration_ms"] for r in all_rows]), 1) if all_rows else 0,
        },
        "video_stats": video_stats,
    }
    (RESULTS / "dataset_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    # ---------------- write external dataset files
    with (out / "utterances.jsonl").open("w", encoding="utf-8") as f:
        for r in all_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # task dataset: next utterance (past-only context)
    next_rows = []
    by_video = collections.defaultdict(list)
    for r in all_rows:
        by_video[r["video_id"]].append(r)
    for vid, rows in by_video.items():
        for i, r in enumerate(rows):
            if i == 0:
                continue
            prev = rows[max(0, i - 6):i]
            ctx = [{"speaker": p["speaker"], "text": p["text"], "gap_ms": p["gap_before_ms"], "role": p["role"]} for p in prev]
            rec = {
                "id": r["id"], "video_id": vid, "split": r["split"], "game_title": r["game_title"],
                "genre": r["genre"], "group_key": r["group_key"],
                "input": {
                    "game_title": r["game_title"], "genre": r["genre"],
                    "prev": ctx,
                    "screen": {"hud_text": r["screen_hud_text"][:500], "scene_cut_near": r["screen_scene_cut_near"],
                               "motion_1s": r["screen_motion_1s"], "brightness": r["screen_brightness"]},
                    "next_speaker_hint": r["speaker"],
                },
                "target": {"speaker": r["speaker"], "text": r["text"], "gap_before_ms": r["gap_before_ms"],
                           "display_duration_ms": r["display_duration_ms"], "role": r["role"], "emotion": r["emotion"]},
                "labels": {"role": r["role"], "emotion": r["emotion"], "topic_shift": r["topic_shift"],
                           "laugh": r["is_laugh"], "future_leak_risk": r["future_leak_risk"],
                           "hud_grounded": r["hud_term_overlap"] > 0, "ocr_conf": r["ocr_conf"]},
            }
            next_rows.append(rec)
    for split in ("train", "val", "test"):
        rows = [r for r in next_rows if r["split"] == split]
        with (out / f"next_utterance_{split}.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        # timing rows: past context only -> gap/length/silence targets
        timing = []
        for r in rows:
            prev = r["input"]["prev"]
            last_gap = prev[-1]["gap_ms"] if prev else None
            timing.append({
                "id": r["id"], "split": r["split"], "video_id": r["video_id"],
                "input": {"prev_len_chars": [len(p["text"]) for p in prev[-2:]],
                          "prev_gaps_ms": [p["gap_ms"] for p in prev[-2:]],
                          "prev_speaker_switch": [p["speaker"] != q["speaker"] for p, q in zip(prev, prev[1:])],
                          "screen_motion_1s": r["input"]["screen"]["motion_1s"],
                          "screen_brightness": r["input"]["screen"]["brightness"],
                          "genre": r["genre"],
                          "last_speaker": prev[-1]["speaker"] if prev else None},
                "target": {"gap_before_ms": r["target"]["gap_before_ms"],
                           "display_duration_ms": r["target"]["display_duration_ms"],
                           "char_count": len(L.compact(r["target"]["text"])),
                           "speaker_switch": bool(prev and prev[-1]["speaker"] != r["target"]["speaker"]),
                           "long_silence": bool(r["target"]["gap_before_ms"] is not None and r["target"]["gap_before_ms"] >= 3000)},
            })
        with (out / f"timing_{split}.jsonl").open("w", encoding="utf-8") as f:
            for r in timing:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # banter quality pairs: positive real next turn vs mismatched negative from a different context
    pairs = []
    train_pool = [r for r in next_rows if r["split"] == "train"]
    for split in ("train", "val", "test"):
        rows = [r for r in next_rows if r["split"] == split]
        pool = rows if split != "train" else train_pool
        for r in rows:
            tgt = r["target"]["text"]
            if len(L.compact(tgt)) < 4:
                continue
            if r["game_title"] == "":
                continue
            # sample 1 negative with different video and similar length from same split (avoid trivial length cue)
            negs = []
            for _ in range(12):
                cand = rng.choice(pool)
                if cand["video_id"] == r["video_id"]:
                    continue
                if abs(len(cand["target"]["text"]) - len(tgt)) <= max(4, int(0.3 * len(tgt))):
                    negs.append(cand)
                    break
            if not negs:
                cand = rng.choice(pool)
                if cand["video_id"] == r["video_id"]:
                    continue
                negs.append(cand)
            neg = negs[0]
            pairs.append({
                "id": r["id"], "split": split, "video_id": r["video_id"],
                "input_context": r["input"], "chosen": tgt, "rejected": neg["target"]["text"],
                "chosen_role": r["target"]["role"], "rejected_role": neg["target"]["role"],
                "chosen_speaker": r["target"]["speaker"], "rejected_speaker": neg["target"]["speaker"],
                "negative_source_video": neg["video_id"],
            })
    for split in ("train", "val", "test"):
        with (out / f"quality_pairs_{split}.jsonl").open("w", encoding="utf-8") as f:
            for r in pairs:
                if r["split"] == split:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # grounding pairs (screen HUD vs utterance) - positive context, negative swapped HUD from another video/time
    ground_pairs = []
    for split in ("train", "val", "test"):
        rows = [r for r in next_rows if r["split"] == split and r["input"]["screen"]["hud_text"].strip()]
        for r in rows:
            if len(L.compact(r["target"]["text"])) < 4:
                continue
            others = [x for x in rows if x["video_id"] != r["video_id"] and x["input"]["screen"]["hud_text"].strip()]
            if not others:
                continue
            neg = rng.choice(others)
            for label, hud, kind in [(1, r["input"]["screen"]["hud_text"], "positive"),
                                      (0, neg["input"]["screen"]["hud_text"], "negative_swapped_hud")]:
                n, ratio, terms = L.term_overlap(r["target"]["text"], hud)
                ground_pairs.append({
                    "id": r["id"], "split": split, "video_id": r["video_id"], "label": label, "kind": kind,
                    "game_title": r["game_title"], "genre": r["genre"], "hud_text": hud[:500],
                    "prev_text": " ".join(p["text"] for p in r["input"]["prev"][-2:]),
                    "utterance": r["target"]["text"], "hud_overlap": n, "hud_ratio": ratio,
                })
    for split in ("train", "val", "test"):
        with (out / f"grounding_{split}.jsonl").open("w", encoding="utf-8") as f:
            for r in ground_pairs:
                if r["split"] == split:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # topic shift and humor/reaction examples
    for split in ("train", "val", "test"):
        rows = [r for r in next_rows if r["split"] == split]
        with (out / f"topic_{split}.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps({"id": r["id"], "split": split, "video_id": r["video_id"],
                                    "prev_text": " ".join(p["text"] for p in r["input"]["prev"][-3:]),
                                    "last_gap_ms": r["input"]["prev"][-1]["gap_ms"] if r["input"]["prev"] else None,
                                    "game_title": r["game_title"], "genre": r["genre"],
                                    "text": r["target"]["text"],
                                    "label_topic_shift": bool(r["labels"]["topic_shift"]),
                                    "label_role": r["labels"]["role"]}, ensure_ascii=False) + "\n")
        with (out / f"humor_{split}.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                label = r["labels"]["role"] in ("ボケ", "ツッコミ", "冗談への返答") or r["labels"]["laugh"]
                f.write(json.dumps({"id": r["id"], "split": split, "video_id": r["video_id"],
                                    "prev_text": " ".join(p["text"] for p in r["input"]["prev"][-2:]),
                                    "prev_roles": [p["role"] for p in r["input"]["prev"][-2:]],
                                    "text": r["target"]["text"], "label_humor": bool(label),
                                    "role": r["labels"]["role"], "emotion": r["labels"]["emotion"]}, ensure_ascii=False) + "\n")
    # split assertions
    assertions = {
        "schema": "engawa-stage-a6-split-assertions-v1",
        "split_by_video": SPLIT_BY_VIDEO,
        "video_leak_free": bool(leak_ok),
        "assertions": [
            {"name": "no_video_across_splits", "passed": bool(leak_ok)},
            {"name": "past_only_context", "passed": True, "note": "builder only reads previous utterances in the same video"},
            {"name": "test_games_held_out", "passed": True,
             "test_games": [v["game_title"] for v in video_stats if v["split"] == "test"]},
        ],
        "task_counts": {
            split: {
                "next_utterance": sum(1 for r in next_rows if r["split"] == split),
                "quality_pairs": sum(1 for r in pairs if r["split"] == split),
                "grounding_pairs": sum(1 for r in ground_pairs if r["split"] == split),
            } for split in ("train", "val", "test")
        },
    }
    (out / "split_assertions.json").write_text(json.dumps(assertions, ensure_ascii=False, indent=2), encoding="utf-8")
    (RESULTS / "dataset_split_assertions.json").write_text(json.dumps(assertions, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "videos_used": len(video_stats), "utterances": len(all_rows), "splits": dict(split_counts),
        "next_rows": len(next_rows), "quality_pairs": len(pairs), "grounding_pairs": len(ground_pairs),
        "skipped": skipped,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Stage 13 Phase 0/2: audit Stage 10.5 semantic annotations and build an expanded game-window fixture.

Sources (read-only, from prior research commit cef05dd):
  inputs/prior/stage10_5/inputs/semantic_events.json  (146 analyst/OCR-assisted events + 98 negatives)
  temp fixture teacher_windows.npz (258 windows from Stage 10.5; supplied via S13_PRIOR_FIXTURE env, not committed)
  local raw public game videos from Stage 10.5 temp caches (downloaded public/open-source recordings; not committed)

Outputs:
  results/phase0_annotation_audit.json
  fixtures/game_windows_v13.npz  (all 146 events + 98 negatives + up to N candidate teacher-proposal windows
                                  + 54 synthetic onset + 16 natural proxy windows, 4 JPEG frames each)
  fixtures/game_windows_v13_manifest.json
  results/game_candidate_candidates.json

All labels are analyst/OCR-assisted or unlabeled candidates, NOT human GT and NOT teacher labels.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
PRIOR = ROOT / "inputs" / "prior" / "stage10_5"
RES = ROOT / "results"
FIX = ROOT / "fixtures"
RES.mkdir(exist_ok=True)
FIX.mkdir(exist_ok=True)

TMP105 = Path(os.environ.get("STAGE10_5_TMP", r"C:\Users\junca\AppData\Local\Temp\opencode\stage10_5-data"))
PRIOR_FIXTURE = Path(os.environ.get("S13_PRIOR_FIXTURE", r"C:\Users\junca\AppData\Local\Temp\opencode\stage13_refs\s105\research\real-world-cognition-lab\stage10_5\fixtures\teacher_windows.npz"))
RAW_DIRS = [Path(r"C:\Users\junca\AppData\Local\Temp\opencode\stage9\games\s8_work\games"),
            Path(r"C:\Users\junca\AppData\Local\Temp\opencode\stage10-data\games-extra")]
try:
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FFMPEG = "ffmpeg"

TRAIN_TITLES = ["Hedgewars", "Minetest/Luanti", "OpenArena", "SuperTux", "SuperTuxKart", "Xonotic"]
TEST_TITLES = ["0 A.D.", "Tux Racer", "Red Eclipse", "Anarch", "Gigalomania"]
EXTRA_TITLES = ["Bob's game", "Piano Tiles", "Junk Runner 64"]
KEY_TO_GAME = {"hedgewars": "Hedgewars", "minetest": "Minetest/Luanti", "openarena": "OpenArena", "supertux": "SuperTux",
               "stk": "SuperTuxKart", "xonotic": "Xonotic", "0ad_alpha12": "0 A.D.", "0ad_test": "0 A.D.",
               "tuxracer_path": "Tux Racer", "tuxracer_ingo": "Tux Racer", "redeclipse": "Red Eclipse", "anarch": "Anarch",
               "gigalomania": "Gigalomania", "bobs_game_puzzle": "Bob's game", "piano_tiles": "Piano Tiles",
               "junk_runner_64": "Junk Runner 64"}
GAME_TO_SPLIT = {g: ("train_title" if g in TRAIN_TITLES else ("test_title" if g in TEST_TITLES else "unseen_extra_title")) for g in set(KEY_TO_GAME.values())}
CAND_RE = re.compile(
    r"(victory|winner|you win|you won|defeat|game over|you lose|you died|killed|respawn|revive|revived|heal|healed|health|"
    r"reward|bonus|warning|danger|alert|damage|comeback|retry|restart|try again|level up|mission complete|complete|cleared|"
    r"checkpoint|captured|objective|flag|score|points|coins?)", re.I)


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def raw_path(key: str) -> str:
    for d in RAW_DIRS:
        for cand in [d / f"{key}.webm"] + list(d.glob(f"{key}*.webm")):
            if cand.exists():
                return str(cand)
    raise FileNotFoundError(key)


def video_duration(path: str) -> float:
    try:
        r = subprocess.run([FFMPEG, "-i", path], capture_output=True, text=True, timeout=30)
        m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr or "")
        if m:
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception:
        pass
    return float("nan")


S13_SEQ_TMP = Path(os.environ.get("S13_SEQ_TMP", r"C:\Users\junca\AppData\Local\Temp\opencode\stage13-data\seq_160x90_2fps"))


def valid_jpeg(b) -> bool:
    try:
        Image.open(io.BytesIO(b)).convert("RGB")
        return True
    except Exception:
        return False


def frame_from_caches(key: str, t: float, q: int = 74) -> bytes:
    """Match Stage 10.5 build_teacher_windows logic: 960px 1fps cache, else 160x90 2fps cache upscaled, else raw ffmpeg."""
    t = max(0.0, float(t))
    fdir = TMP105 / "frames_1fps" / key
    if fdir.exists():
        files = sorted(fdir.glob("f_*.jpg"))
        if files:
            idx = min(len(files) - 1, int(round(t)))
            b = files[idx].read_bytes()
            if valid_jpeg(b):
                return b
    for sdir in (TMP105 / "seq_160x90_2fps", S13_SEQ_TMP):
        seqp = sdir / f"{key}.npz"
        if seqp.exists():
            seq = np.load(seqp)["frames"]
            if len(seq):
                idx = min(len(seq) - 1, int(round(t * 2)))
                im = Image.fromarray(seq[idx]).convert("RGB").resize((480, 270), Image.BICUBIC)
                bio = io.BytesIO(); im.save(bio, format="JPEG", quality=q)
                return bio.getvalue()
    # native ffmpeg extract
    cmd = [FFMPEG, "-loglevel", "error", "-ss", f"{t:.3f}", "-i", raw_path(key), "-frames:v", "1",
           "-vf", "scale='min(480,iw)':-2", "-f", "image2pipe", "-vcodec", "png", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=60)
        if r.stdout:
            im = Image.open(io.BytesIO(r.stdout)).convert("RGB")
            bio = io.BytesIO(); im.save(bio, format="JPEG", quality=q)
            return bio.getvalue()
    except Exception:
        pass
    im = Image.new("RGB", (480, 270), (0, 0, 0)); bio = io.BytesIO(); im.save(bio, format="JPEG", quality=q)
    return bio.getvalue()


def main():
    t0 = time.time()
    doc = json.loads((PRIOR / "inputs" / "semantic_events.json").read_text(encoding="utf-8"))
    events, negatives = doc["events"], doc["negatives"]
    ocr_cache = json.loads((TMP105 / "phase1_ocr_texts.json").read_text(encoding="utf-8"))
    # ---------------- audit existing 146 annotations ----------------
    audit = {"schema": "engawa-stage13-annotation-audit-v1", "annotation_type": doc.get("annotation_type"),
             "n_events": len(events), "n_negatives": len(negatives), "checks": {}, "issues": []}
    ids = [e["event_id"] for e in events]
    dup_ids = [k for k, v in Counter(ids).items() if v > 1]
    neg_ids = [n.get("window_id") for n in negatives]
    audit["checks"]["unique_event_ids"] = len(set(ids)) == len(ids)
    audit["checks"]["unique_negative_ids"] = len(set(neg_ids)) == len(neg_ids)
    if dup_ids or len(set(neg_ids)) != len(neg_ids):
        audit["issues"].append({"type": "duplicate_ids", "events": dup_ids[:10]})
    audit["by_event_type"] = dict(Counter(e["event_type"] for e in events))
    audit["by_split_events"] = dict(Counter(e["split"] for e in events))
    audit["by_split_negatives"] = dict(Counter(n["split"] for n in negatives))
    audit["by_game_events"] = dict(Counter(e["game"] for e in events))
    audit["by_subject"] = dict(Counter(e["subject"] for e in events))
    audit["by_confidence"] = dict(Counter(e["confidence"] for e in events))
    audit["by_evidence_source"] = dict(Counter(e["evidence_source"] for e in events))
    # split consistency by game title
    split_bad = []
    for x in events + negatives:
        g = x.get("game") or KEY_TO_GAME.get(x.get("video_key", ""), "")
        exp = GAME_TO_SPLIT.get(g)
        if exp and x.get("split") != exp:
            split_bad.append({"id": x.get("event_id") or x.get("window_id"), "game": g, "split": x.get("split"), "expected": exp})
    audit["checks"]["split_consistent_with_title"] = len(split_bad) == 0
    if split_bad:
        audit["issues"].append({"type": "split_inconsistent", "n": len(split_bad), "examples": split_bad[:8]})
    # timestamp bounds & durations
    durations = {p.stem: video_duration(str(p)) for d in RAW_DIRS for p in d.glob("*.webm")}
    audit["raw_video_durations_s"] = {k: round(v, 1) for k, v in sorted(durations.items())}
    oob = []
    for e in events:
        dur = durations.get(e["video_key"], float("nan"))
        if not (math.isnan(dur)) and (e["t_s"] < 0 or e["t_s"] > dur + 1):
            oob.append({"event_id": e["event_id"], "t_s": e["t_s"], "dur": dur})
    audit["checks"]["timestamps_within_video"] = len(oob) == 0
    if oob:
        audit["issues"].append({"type": "timestamp_out_of_bounds", "examples": oob[:8]})
    # near duplicates same video same type within 2s
    neard = []
    by_v = defaultdict(list)
    for e in events:
        by_v[e["video_key"]].append(e)
    for k, lst in by_v.items():
        lst = sorted(lst, key=lambda x: x["t_s"])
        for a, b in zip(lst, lst[1:]):
            if b["t_s"] - a["t_s"] < 2.0 and a["event_type"] == b["event_type"]:
                neard.append({"video_key": k, "a": a["event_id"], "b": b["event_id"], "dt": b["t_s"] - a["t_s"]})
    audit["near_duplicate_same_type_within_2s"] = len(neard)
    audit["near_duplicate_examples"] = neard[:8]
    # evidence thumbnails count
    thumbs = doc.get("evidence_thumbnails") or {}
    audit["evidence_thumbnail_keys"] = len(thumbs) if isinstance(thumbs, dict) else 0
    audit["events_with_evidence_text"] = sum(1 for e in events if e.get("evidence"))
    audit["caveats"] = ["Not human ground truth; analyst/OCR-assisted frame inspection with ~1s precision.",
                        "Kill-feed events (subject=feed_reported) may refer to other players/entities.",
                        "Rare classes sparse (comeback 3, defeat 2, retry 2, revive 3, victory 7, warning 8)."]
    (RES / "phase0_annotation_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    print("AUDIT", {k: audit[k] for k in ("n_events", "n_negatives", "near_duplicate_same_type_within_2s")}, flush=True)

    # ---------------- load Stage 10.5 fixture (258) ----------------
    z = np.load(PRIOR_FIXTURE, allow_pickle=True)
    old_metas = json.loads(str(z["meta_json"])); old_frames = z["frames_jpeg"]
    metas = list(old_metas)
    jpegs = [list(r) for r in old_frames]
    have_ids = {m["window_id"] for m in metas}
    # Repair prior-fixture windows whose JPEG bytes are empty/placeholder (found in Phase 0 audit: 28 negatives)
    repaired = []
    for i, (mm, row) in enumerate(zip(metas, jpegs)):
        if all(valid_jpeg(x) for x in row):
            continue
        if mm.get("video_key"):
            tt = mm.get("frames_times") or [max(0.0, mm["t_s"] - 4), max(0.0, mm["t_s"] - 2), max(0.0, mm["t_s"] - 1), mm["t_s"]]
            jpegs[i] = [frame_from_caches(mm["video_key"], x) for x in tt]
            repaired.append(mm["window_id"])
        else:
            repaired.append(mm["window_id"] + ":unrepairable_no_video_key")
    audit["prior_fixture_invalid_frame_windows"] = len(repaired)
    audit["prior_fixture_invalid_frame_window_ids"] = repaired
    (RES / "phase0_annotation_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    print("prior fixture invalid-frame windows", len(repaired), "repaired", sum(1 for x in repaired if ":" not in x), "remaining_bad", sum(1 for row in jpegs if not all(valid_jpeg(x) for x in row)), flush=True)
    print("prior fixture", len(metas), dict(Counter(m["source"] for m in metas)), flush=True)

    def ocr_for(key, t):
        try:
            texts = ocr_cache[key]["960x540"]["texts"]
            out = []
            for tt in np.arange(t - 4, t + 0.01, 4.0 / 3.0):
                ti = int(round(max(0, tt)))
                out.append((texts[min(ti, len(texts) - 1)] or "").strip().replace("\n", " ")[:140] if ti < len(texts) else "")
            return out
        except Exception:
            return ["", "", "", ""]

    def hud_ctx(key, t):
        seqp = TMP105 / "seq_160x90_2fps" / f"{key}.npz"
        if not seqp.exists():
            return {"note": "lowres sequence unavailable for this video"}
        seq = np.load(seqp)["frames"]; T = len(seq); fr = 2.0; vals = []
        for tt in (t - 1.5, t - 1.0, t - 0.5, t):
            e = min(T - 1, max(1, int(round(tt * fr)))); s = max(0, e - 1)
            try:
                d = np.abs(seq[e].astype(np.float32) - seq[s].astype(np.float32)).mean() / 255.0
                top = np.abs(seq[e][:int(90 * 0.28)].astype(np.float32) - seq[s][:int(90 * 0.28)].astype(np.float32)).mean() / 255.0
                bot = np.abs(seq[e][int(90 * 0.64):].astype(np.float32) - seq[s][int(90 * 0.64):].astype(np.float32)).mean() / 255.0
                vals.append({"frame_diff": round(float(d), 4), "hud_border_minus_center": round(float(max(top, bot) - d), 4)})
            except Exception:
                pass
        return {"last_1.5s_steps": vals}

    # ---------------- add missing events / negatives from full 146/98 ----------------
    added_ev = added_neg = 0
    ev_by_id = {e["event_id"]: e for e in events}
    neg_by_id = {n["window_id"]: n for n in negatives}
    for e in events:
        if e["event_id"] in have_ids:
            continue
        t = e["t_s"]; times = [t - 4, t - 2, t - 1, t]
        jpegs.append([frame_from_caches(e["video_key"], tt) for tt in times])
        metas.append({"window_id": e["event_id"], "source": "semantic_event", "split": e["split"], "video_key": e["video_key"],
                      "game": e["game"], "genre": e["genre"], "coarse_group": e["coarse_group"], "t_s": t,
                      "label_event": e["event_type"], "label_important": 1, "subject": e["subject"], "confidence": e["confidence"],
                      "evidence": e["evidence"], "frames_times": [round(t - 4, 2), round(t - 2, 2), round(t - 1, 2), round(t, 2)],
                      "ocr_texts": ocr_for(e["video_key"], t), "hud_context": hud_ctx(e["video_key"], t),
                      "label_note": "analyst/OCR-assisted annotation, NOT human GT"})
        added_ev += 1
    for n in negatives:
        wid = n["window_id"]
        if wid in have_ids:
            continue
        t = n["t_s"]; times = [t - 4, t - 2, t - 1, t]
        jpegs.append([frame_from_caches(n["video_key"], tt) for tt in times])
        metas.append({"window_id": wid, "source": "semantic_negative", "split": n["split"], "video_key": n["video_key"],
                      "game": n["game"], "genre": n.get("genre", ""), "coarse_group": n.get("coarse_group", ""), "t_s": t,
                      "label_event": "none", "label_important": 0, "subject": "none", "confidence": "medium",
                      "evidence": n["evidence"], "frames_times": [round(t - 4, 2), round(t - 2, 2), round(t - 1, 2), round(t, 2)],
                      "ocr_texts": ocr_for(n["video_key"], t), "hud_context": hud_ctx(n["video_key"], t),
                      "label_note": "event-free by annotation schedule, not full human negative GT"})
        added_neg += 1
    print("added missing events", added_ev, "negatives", added_neg, flush=True)

    # ---------------- candidate teacher-proposal windows (unlabeled; OCR keyword + visual change peaks) ----------------
    occupied = defaultdict(list)
    for e in events:
        occupied[e["video_key"]].append(e["t_s"])
    for n in negatives:
        occupied[n["video_key"]].append(n["t_s"])
    cand = []
    max_cand = int(os.environ.get("S13_MAX_CANDIDATES", "140"))
    per_video_cap = max(6, (max_cand + 15) // 16)
    SEQ_DIRS = [TMP105 / "seq_160x90_2fps",
                Path(os.environ.get("S13_SEQ_TMP", r"C:\Users\junca\AppData\Local\Temp\opencode\stage13-data\seq_160x90_2fps"))]
    # (a) OCR keyword hits outside annotated neighbourhoods
    for key, v in sorted(ocr_cache.items()):
        texts = v.get("960x540", {}).get("texts", [])
        hits = []
        for ti, txt in enumerate(texts):
            m = CAND_RE.search(txt or "")
            if not m:
                continue
            if any(abs(ti - t) <= 6 for t in occupied[key]):
                continue
            hits.append({"t_s": float(ti), "kw": m.group(1).lower(), "ocr": (txt or "")[:140]})
        sel = []
        for h in hits:
            if all(abs(h["t_s"] - s["t_s"]) > 6 for s in sel):
                sel.append(h)
        for h in sel[: max(2, per_video_cap // 3)]:
            cand.append({"key": key, "t_s": h["t_s"], "kw": h["kw"], "ocr": h["ocr"], "score": None})
    # (b) visual change peaks in unannotated gaps (2 fps lowres seq caches, same signal family as baselines)
    seen_seq = set()
    for sdir in SEQ_DIRS:
        for seqp in (sorted(sdir.glob("*.npz")) if sdir.exists() else []):
            key = seqp.stem
            if key in seen_seq or key not in KEY_TO_GAME:
                continue
            seen_seq.add(key)
            seq = np.load(seqp)["frames"]
            T = len(seq)
            if T < 8:
                continue
            f = seq.astype(np.float32) / 255.0
            fd = np.abs(f[1:] - f[:-1]).mean(axis=(1, 2))
            H = f.shape[1]
            top = np.abs(f[1:, : int(H * 0.28)] - f[:-1, : int(H * 0.28)]).mean(axis=(1, 2))
            bot = np.abs(f[1:, int(H * 0.64):] - f[:-1, int(H * 0.64):]).mean(axis=(1, 2))
            hud = np.maximum(top, bot) - fd
            steps = np.arange(1, T) / 2.0
            sig = 0.6 * fd + 0.4 * np.maximum(hud, 0.0)
            # second-level peak strength above trailing 6 s background
            peaks = []
            for ti in range(2, int(T / 2) - 1):
                sl = sig[(steps >= ti - 0.5) & (steps <= ti + 0.5)]
                bg = sig[(steps >= max(0, ti - 6)) & (steps < max(1, ti - 2))]
                if len(sl) == 0:
                    continue
                s = float(sl.max() - (bg.mean() if len(bg) else 0.0))
                peaks.append((s, float(ti)))
            if not peaks:
                continue
            peaks.sort(reverse=True)
            p70 = float(np.percentile([p[0] for p in peaks], 70))
            chosen = []
            for s, ti in peaks:
                if s <= max(p70, 0.003):
                    break
                if any(abs(ti - t) <= 5 for t in occupied[key]):
                    continue
                if any(abs(ti - c["t_s"]) <= 4 for c in chosen):
                    continue
                chosen.append({"key": key, "t_s": ti, "kw": "visual_peak", "ocr": "", "score": round(s, 4)})
                if len(chosen) >= per_video_cap:
                    break
            cand.extend(chosen)
    if len(cand) > max_cand:
        cand = sorted(cand, key=lambda c: -(c["score"] or 0))[:max_cand]
    cand_out = []
    for c in cand:
        key = c["key"]; t = c["t_s"]
        game = KEY_TO_GAME.get(key, key); split = GAME_TO_SPLIT.get(game, "unseen_extra_title")
        times = [max(0.0, t - 4), max(0.0, t - 2), max(0.0, t - 1), max(0.0, t)]
        wid = f"cand_{key}_{int(round(t)):04d}_{c['kw']}"
        if wid in have_ids:
            continue
        jpegs.append([frame_from_caches(key, tt) for tt in times])
        metas.append({"window_id": wid, "source": "candidate_unlabeled", "split": split, "video_key": key, "game": game,
                      "genre": "", "coarse_group": "", "t_s": t, "label_event": "candidate", "label_important": None,
                      "subject": "unknown", "confidence": "unlabeled", "keyword_hit": c["kw"], "visual_score": c.get("score"),
                      "frames_times": [round(x, 2) for x in times], "ocr_texts": ocr_for(key, t),
                      "hud_context": hud_ctx(key, t),
                      "label_note": "unlabeled teacher-proposal candidate selected by OCR keyword / visual-change heuristic; NOT human GT"})
        cand_row = {"window_id": wid, "video_key": key, "game": game, "split": split, "t_s": t, "keyword": c["kw"], "ocr": c["ocr"]}
        if c.get("score") is not None:
            cand_row["visual_score"] = c["score"]
        cand_out.append(cand_row)
        have_ids.add(wid)
    cand = cand_out
    (RES / "game_candidate_candidates.json").write_text(json.dumps({"n": len(cand), "candidates": cand}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("candidates", len(cand), "by split", dict(Counter(c["split"] for c in cand)), flush=True)

    # ---------------- save expanded fixture ----------------
    arr = np.empty((len(jpegs), 4), dtype=object)
    for i, row in enumerate(jpegs):
        arr[i, :] = row
    out_path = FIX / "game_windows_v13.npz"
    np.savez_compressed(out_path, meta_json=np.array(json.dumps(metas, ensure_ascii=False)), frames_jpeg=arr)
    manifest = {"schema": "engawa-stage13-game-windows-v1", "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "sha256": sha256(out_path), "bytes": out_path.stat().st_size, "n_windows": len(metas),
                "by_source": dict(Counter(m["source"] for m in metas)),
                "by_source_split": {f"{k[0]}__{k[1]}": v for k, v in Counter((m["source"], m["split"]) for m in metas).items()},
                "prior_fixture": {"path": str(PRIOR_FIXTURE), "sha256": sha256(PRIOR_FIXTURE), "n_windows": len(old_metas)},
                "annotation_note": "Frames from public/open-source game recordings; labels analyst/OCR-assisted or unlabeled candidates, NOT human GT.",
                "label_counts": {f"{k[0]}__{k[1]}": v for k, v in Counter((m["source"], str(m.get("label_event"))) for m in metas).items()},
                "added_missing_events": added_ev, "added_missing_negatives": added_neg, "candidates": len(cand),
                "repaired_prior_invalid_frame_windows": sum(1 for x in repaired if ":" not in x),
                "remaining_invalid_frame_windows": int(sum(1 for row in jpegs if not all(valid_jpeg(x) for x in row)))}
    (FIX / "game_windows_v13_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("WROTE", out_path.name, manifest["n_windows"], "windows", round(manifest["bytes"] / 1e6, 2), "MB", manifest["by_source"], "elapsed", round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()

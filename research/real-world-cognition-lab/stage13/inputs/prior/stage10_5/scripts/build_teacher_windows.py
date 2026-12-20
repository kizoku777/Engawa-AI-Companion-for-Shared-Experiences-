"""Build the Stage 10.5 teacher-comparison window archive (fixtures/teacher_windows.npz).

Sources:
  - synthetic: 54 clips (3 per event, test_unknown templates) regenerated with the Stage 10 simulator; frames [5,6,7,8] (no future frames after onset 8)
  - semantic_event: all annotated held-out test/train events + a capped subset (default all events capped at 150)
  - semantic_negative: event-free negative windows (capped, balanced by split)
  - natural_proxy: 16 Stage 10 windows (OCR numeric-change proxy labels, NOT human GT)
Frames are JPEG 480 px wide (aspect preserved) at 4 times per window ending at the evaluated time (no future frames).
OCR text and HUD-change context are automatic noisy aids; labels are NEVER passed to the teacher prompt.

Run: python -X utf8 scripts/build_teacher_windows.py
"""
from __future__ import annotations
import argparse, io, json, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_5_common as S
from stage10_gpu_core import generate_clips, frame_feature_row
import s10_common as C

SEQ_DIR = S.DATA_TMP / "seq_160x90_2fps"


def _frame_jpeg(key, t, q=74):
    """Fast local frame source: 960 px 1 fps JPEG cache when available, else 160x90 2 fps sequence upscaled to 480x270."""
    t = max(0.0, float(t))
    fdir = S.DATA_TMP / "frames_1fps" / key
    if fdir.exists():
        files = sorted(fdir.glob("f_*.jpg"))
        if files:
            idx = min(len(files) - 1, int(round(t)))
            return files[idx].read_bytes()
    p = SEQ_DIR / f"{key}.npz"
    if p.exists():
        seq = np.load(p)["frames"]; idx = min(len(seq) - 1, int(round(t * 2)))
        im = Image.fromarray(seq[idx]).convert("RGB").resize((480, 270), Image.BICUBIC)
        bio = io.BytesIO(); im.save(bio, format="JPEG", quality=q); return bio.getvalue()
    return b"\xff\xd8\xff\xd9"


def window_task(args):
    wid, key, times, q = args
    return wid, [_frame_jpeg(key, t, q) for t in times]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--semantic-events-limit", type=int, default=120); ap.add_argument("--neg-per-split", type=int, default=25); ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args(); t0 = time.time()
    doc = json.loads((S.INPUTS / "semantic_events.json").read_text(encoding="utf-8")); events = doc["events"]; negatives = doc["negatives"]
    p1 = json.loads((S.DATA_TMP / "phase1_ocr_texts.json").read_text(encoding="utf-8")) if (S.DATA_TMP / "phase1_ocr_texts.json").exists() else {}
    seq_cache = {}
    def hud_ctx(key, t):
        p = SEQ_DIR / f"{key}.npz"
        if not p.exists(): return {"note": "lowres sequence unavailable"}
        if key not in seq_cache: seq_cache[key] = np.array(np.load(p)["frames"])
        seq = seq_cache[key]; T = len(seq); fr = 2.0
        vals = []
        for tt in [t - 1.5, t - 1.0, t - 0.5, t]:
            e = min(T - 1, max(1, int(round(tt * fr)))); s = max(0, e - 1)
            try:
                r = frame_feature_row(seq[s], seq[e], ocr_text=None)
                vals.append({"frame_diff": round(r["frame_diff"], 4), "sc_conf": round(r["sc_conf"], 3), "sc_kind": r["sc_kind"],
                             "hud_border_minus_center": round(r["hud_border_minus_center"], 4), "hud_edge_delta": round(r["hud_edge_delta"], 4)})
            except Exception: pass
        return {"last_1.5s_steps": vals}
    def ocr_for(key, t):
        try:
            texts = p1[key]["960x540"]["texts"]
            out = []
            for tt in np.arange(t - 4, t + 0.01, 4.0 / 3.0):
                ti = int(round(max(0, tt)))
                out.append((texts[min(ti, len(texts) - 1)] or "").strip().replace("\n", " ")[:140] if ti < 90 else "")
            return out
        except Exception:
            return ["", "", "", ""]
    metas = []; jpeg_rows = []
    # ---- synthetic 54 (fresh frames 5,6,7,8; no future) ----
    clips, cm = generate_clips("test_unknown", 3)
    try:
        syn_jpeg_all = []
        for i in range(len(clips)):
            jbs = []
            for t in [5, 6, 7, 8]:
                im = Image.fromarray(clips[i, t]).convert("RGB").resize((480, 270), Image.BICUBIC)
                bio = io.BytesIO(); im.save(bio, format="JPEG", quality=76); jbs.append(bio.getvalue())
            m = cm[i]
            metas.append({"window_id": f"syn_{i:03d}", "source": "synthetic_onset", "split": "synthetic_unknown_template",
                          "label_event": m["event"], "label_important": int(m["event"] in C.IMPORTANT_EVENTS), "subject": "synthetic",
                          "genre": "synthetic_ui", "coarse_group": "synthetic", "frames_times": [-1.5, -1.0, -0.5, 0.0],
                          "ocr_texts": ["", "", "", ""], "hud_context": {"note": "synthetic clip frames t=5,6,7,8; onset at frame 8 (t=8/2fps=4.0s)"},
                          "label_note": "exact simulator event; synthetic controlled, not real-game GT"})
            syn_jpeg_all.append(jbs)
        jpeg_rows += syn_jpeg_all
    except Exception as e:
        print("synthetic window error", repr(e)[:200], flush=True)
    # ---- semantic events ----
    ev_sel = events[:]; rng = np.random.RandomState(20251221); rng.shuffle(ev_sel); ev_sel = ev_sel[:a.semantic_events_limit]
    tasks = []
    for e in ev_sel:
        t = e["t_s"]; times = [t - 4, t - 2, t - 1, t]
        wid = e["event_id"]; tasks.append((wid, e["video_key"], times, 74))
    neg_sel = []
    for sp in ("train_title", "test_title", "unseen_extra_title"):
        cand = [n for n in negatives if n["split"] == sp]; rng.shuffle(cand); neg_sel += cand[:a.neg_per_split]
    for n in neg_sel:
        t = n["t_s"]; tasks.append((n["window_id"], n["video_key"], [t - 4, t - 2, t - 1, t], 74))
    print("extracting semantic teacher frames:", len(tasks), "windows", flush=True)
    jmap = {}
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        for wid, jpegs in ex.map(window_task, tasks):
            jmap[wid] = jpegs
    for e in ev_sel:
        t = e["t_s"]; wid = e["event_id"]
        metas.append({"window_id": wid, "source": "semantic_event", "split": e["split"], "video_key": e["video_key"], "game": e["game"], "genre": e["genre"], "coarse_group": e["coarse_group"],
                      "t_s": t, "label_event": e["event_type"], "label_important": 1, "subject": e["subject"], "confidence": e["confidence"], "evidence": e["evidence"],
                      "frames_times": [round(t - 4, 2), round(t - 2, 2), round(t - 1, 2), round(t, 2)], "ocr_texts": ocr_for(e["video_key"], t), "hud_context": hud_ctx(e["video_key"], t),
                      "label_note": "analyst/OCR-assisted annotation, NOT human GT"})
        jpeg_rows.append(jmap[wid])
    for n in neg_sel:
        t = n["t_s"]; wid = n["window_id"]
        metas.append({"window_id": wid, "source": "semantic_negative", "split": n["split"], "video_key": n["video_key"], "game": n["game"], "genre": n["genre"], "coarse_group": n["coarse_group"],
                      "t_s": t, "label_event": "none", "label_important": 0, "subject": "none", "confidence": "medium", "evidence": n["evidence"],
                      "frames_times": [round(t - 4, 2), round(t - 2, 2), round(t - 1, 2), round(t, 2)], "ocr_texts": ocr_for(n["video_key"], t), "hud_context": hud_ctx(n["video_key"], t),
                      "label_note": "event-free by annotation schedule, not full human negative GT"})
        jpeg_rows.append(jmap[wid])
    # ---- natural proxy 16 (Stage 10 fixture) ----
    try:
        z = np.load(S.S10 / "fixtures/stage10_teacher_subset_frames.npz", allow_pickle=True)
        nat = np.asarray(z["nat_frames"], dtype=np.uint8); nat_meta = json.loads(str(z["nat_meta"]))
        for i in range(len(nat)):
            jbs = []
            for t in range(4):
                im = Image.fromarray(nat[i, t]).convert("RGB").resize((480, 270), Image.BICUBIC)
                bio = io.BytesIO(); im.save(bio, format="JPEG", quality=76); jbs.append(bio.getvalue())
            m = nat_meta[i]
            metas.append({"window_id": f"natproxy_{i:02d}", "source": "natural_proxy", "split": "natural_proxy", "video_key": m["key"], "label_event": m["event"],
                          "label_important": int(m["important"]), "subject": "proxy", "confidence": "proxy", "genre": "mixed_open_source", "coarse_group": "mixed",
                          "frames_times": [-11.0, -7.0, -3.0, 0.0], "ocr_texts": ["", "", "", ""], "hud_context": {"note": "Stage 10 natural proxy window"},
                          "label_note": "OCR numeric-token-change proxy, NOT human GT"})
            jpeg_rows.append(jbs)
    except Exception as e:
        print("natural proxy window error", repr(e)[:200], flush=True)
    arr = np.empty((len(jpeg_rows), 4), dtype=object)
    for i, row in enumerate(jpeg_rows): arr[i, :] = row
    S.FIX.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(S.FIX / "teacher_windows.npz", meta_json=np.array(json.dumps(metas, ensure_ascii=False)), frames_jpeg=arr)
    sz = (S.FIX / "teacher_windows.npz").stat().st_size
    from collections import Counter
    print("wrote teacher_windows.npz", len(metas), "windows", round(sz / 1e6, 2), "MB", dict(Counter(m["source"] for m in metas)), "elapsed", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()

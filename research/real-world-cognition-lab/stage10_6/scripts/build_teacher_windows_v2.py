"""Build Stage 10.6 teacher evaluation fixture (fixtures/teacher_windows_v2.npz) from semantic_events_v2 + Stage 10.5 fixture.

Selection:
  - semantic analyst events (spaced >=6 s within a video) for train / val / final_test
  - proxy windows (analyst-spaced subset of OCR-proxy positives) for train / val / final_test
  - event-free negatives (analyst + proxy negatives, spaced >=6 s from selected events/windows)
  - synthetic 54 windows and natural_proxy 16 windows reused from Stage 10.5 fixture (synthetic is controlled only)
Each window: 4 JPEG frames (oldest..NOW, 480 px wide) + one high-res NOW JPEG (960 px when local 1 fps cache exists, else
upscaled 160x90) + OCR/noisy HUD context + past-OCR-event list (NO ground-truth labels or future frames in any prompt context).

Outputs: fixtures/teacher_windows_v2.npz, results/teacher_windows_v2_stats.json
"""
from __future__ import annotations
import io, json, sys, time
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S
import s10_common as C

TMP5 = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\stage10_5-data")
FPS1 = TMP5 / "frames_1fps"; SEQ = TMP5 / "seq_160x90_2fps"
P1 = S.lj(TMP5 / "phase1_ocr_texts.json", {})
_SEQ_CACHE = {}
_FPS1_CACHE = {}
def get_fps1(key):
    if key not in _FPS1_CACHE:
        d = FPS1 / key; _FPS1_CACHE[key] = sorted(d.glob("f_*.jpg")) if d.exists() else []
    return _FPS1_CACHE[key]
def get_seq(key):
    if key not in _SEQ_CACHE:
        p = SEQ / f"{key}.npz"; _SEQ_CACHE[key] = np.load(p)["frames"] if p.exists() else None
    return _SEQ_CACHE[key]


def frame_jpeg(key, t, hi=False, q=72):
    t = max(0.0, float(t))
    files = get_fps1(key)
    if files:
            idx = min(len(files) - 1, int(round(t)))
            b = files[idx].read_bytes()
            if hi:
                return b
            try:
                im = Image.open(io.BytesIO(b)).convert("RGB")
                if im.width > 480: im = im.resize((480, int(round(im.height * 480 / im.width))), Image.BICUBIC)
                bio = io.BytesIO(); im.save(bio, format="JPEG", quality=q); return bio.getvalue()
            except Exception:
                return b
    seq = get_seq(key)
    if seq is not None:
        idx = min(len(seq) - 1, int(round(t * 2)))
        im = Image.fromarray(seq[idx]).convert("RGB")
        if hi: im = im.resize((960, 540), Image.BICUBIC)
        else: im = im.resize((480, 270), Image.BICUBIC)
        bio = io.BytesIO(); im.save(bio, format="JPEG", quality=q); return bio.getvalue()
    im = Image.new("RGB", (480, 270), (20, 20, 20)); bio = io.BytesIO(); im.save(bio, format="JPEG", quality=q); return bio.getvalue()


def ocr4(key, t):
    try:
        texts = P1[key]["960x540"]["texts"]
        return [(texts[min(len(texts) - 1, int(round(max(0, t + dt))))] or "").strip().replace("\n", " ")[:130] if 0 <= int(round(t + dt)) < 90 else "" for dt in (-4, -2, -1, 0)]
    except Exception:
        return ["", "", "", ""]


def past_ocr_events(key, t):
    try:
        texts = P1[key]["960x540"]["texts"]; out = []; prev = None
        a = max(0, int(round(t - 60))); b = max(0, int(round(t)) - 1)
        for ti in range(a, min(b + 1, len(texts))):
            txt = texts[ti] or ""; of = C.ocr_rule_features(txt); nums = tuple(sorted(of["numbers"]))
            if prev is not None and (nums != prev or of["cue_count"] > 0):
                out.append({"rel_s": round(ti - t, 1), "kind": "ocr_number_change" if nums != prev else "ocr_cue", "cues": [k for k, v in of["cues"].items() if v][:3], "nums": list(nums[-4:])})
            prev = nums
        return out[-8:]
    except Exception:
        return []


def hud_ctx(key, t):
    seq = get_seq(key)
    if seq is None: return {"note": "lowres sequence unavailable"}
    T = len(seq); vals = []
    for tt in (t - 1.5, t - 1.0, t - 0.5, t):
        e = min(T - 1, max(1, int(round(tt * 2)))); s = max(0, e - 1)
        try:
            from stage10_gpu_core import frame_feature_row
            r = frame_feature_row(seq[s], seq[e], ocr_text=None)
            vals.append({"frame_diff": round(r["frame_diff"], 4), "sc_conf": round(r["sc_conf"], 3), "sc_kind": r["sc_kind"], "hud_border_minus_center": round(r["hud_border_minus_center"], 4), "hud_edge_delta": round(r["hud_edge_delta"], 4)})
        except Exception:
            pass
    return {"last_1.5s_steps": vals}


def select_spaced(items, gap=6.0):
    out = []; last = -10**9
    for it in sorted(items, key=lambda x: x["t_s"]):
        if it["t_s"] - last >= gap: out.append(it); last = it["t_s"]
    return out


def main():
    t0 = time.time()
    doc = S.lj(S.INPUTS / "semantic_events_v2.json"); sem = doc["semantic_events"]; proxy = doc["ocr_proxy_events"]; negs = doc["negatives"]
    metas = []; jpegs4 = []; jpeghi = []
    # 1) analyst semantic events spaced >=6s per video/split (keep across videos; final_test still included for final report only)
    sel_sem = []
    by_vs = {}
    for e in sem: by_vs.setdefault((e["split"], e["video_key"]), []).append(e)
    for (sp, k), items in by_vs.items(): sel_sem += select_spaced(items, 6.0)
    # 2) proxy positives spaced >=6s per video/split, capped per split/video
    sel_proxy = []
    by_vs_p = {}
    for e in proxy: by_vs_p.setdefault((e["split"], e["video_key"]), []).append(e)
    for (sp, k), items in by_vs_p.items():
        sp_items = select_spaced(items, 6.0)
        # cap per video: 14 for train/val, 8 for final_test (keeps teacher run bounded)
        cap = 8 if sp == "final_test" else 12
        sel_proxy += sp_items[:cap]
    # 3) negatives spaced >=6s from any selected window in same video
    sel_negs = []
    sel_times = {}
    for e in sel_sem + sel_proxy: sel_times.setdefault(e["video_key"], []).append(e["t_s"])
    neg_by_v = {}
    for n in negs: neg_by_v.setdefault((n["split"], n["video_key"]), []).append(n)
    for (sp, k), items in neg_by_v.items():
        cand = sorted(items, key=lambda x: x["t_s"]); last = -10**9; got = 0
        for n in cand:
            if got >= (5 if sp == "final_test" else 6): break
            if any(abs(n["t_s"] - et) <= 5.0 for et in sel_times.get(k, [])): continue
            if n["t_s"] - last >= 6.0:
                sel_negs.append(n); last = n["t_s"]; got += 1
    print("selected:", len(sel_sem), "semantic,", len(sel_proxy), "proxy,", len(sel_negs), "negatives", flush=True)
    # build semantic windows
    idx = 0
    for group, items, is_event in [("semantic_event", sel_sem, True), ("proxy_event", sel_proxy, True), ("semantic_negative", sel_negs, False)]:
        for e in items:
            k = e["video_key"]; t = float(e["t_s"]); times = [round(t - 4, 2), round(t - 2, 2), round(t - 1, 2), round(t, 2)]
            wid = f"s106_{group[:4]}_{idx:04d}_{k}_{int(t):03d}"; idx += 1
            jj = [frame_jpeg(k, tt, hi=False) for tt in times]; hj = frame_jpeg(k, t, hi=True)
            metas.append({"window_id": wid, "source": group, "split": e["split"], "tier": e.get("tier", "analyst_semantic"), "video_key": k, "game": e["game"],
                          "genre": e["genre"], "coarse_group": e.get("coarse_group", e["genre"]), "t_s": t, "label_event": e["event_type"], "label_important": int(is_event),
                          "subject": e.get("subject", "none"), "confidence": e.get("confidence", "proxy"), "evidence": e.get("evidence", "")[:220],
                          "frames_times": times, "ocr_texts": ocr4(k, t), "hud_context": hud_ctx(k, t), "past_ocr_events": past_ocr_events(k, t),
                          "label_note": "analyst/OCR-assisted annotation, NOT human GT" if e.get("tier") == "analyst_semantic" else "automatic OCR-proxy label, NOT human/teacher GT"})
            jpegs4.append(jj); jpeghi.append(hj)
    # 4) synthetic + natural proxy from Stage 10.5 fixture
    z = np.load(S.S10_5 / "fixtures/teacher_windows.npz", allow_pickle=True)
    m5 = json.loads(str(z["meta_json"])); fr5 = z["frames_jpeg"]
    for i, m in enumerate(m5):
        if m["source"] not in ("synthetic_onset", "natural_proxy"): continue
        jj = [bytes(b) for b in fr5[i]]; hj = jj[3]
        mm = dict(m); mm["window_id"] = "s106_" + ("syn" if m["source"] == "synthetic_onset" else "nat") + f"_{i:03d}"
        mm["tier"] = "synthetic_exact" if m["source"] == "synthetic_onset" else "stage10_natural_proxy"
        mm["past_ocr_events"] = []
        metas.append(mm); jpegs4.append(jj); jpeghi.append(hj)
    arr4 = np.empty((len(jpegs4), 4), dtype=object); arrhi = np.empty(len(jpegs4), dtype=object)
    for i, row in enumerate(jpegs4): arr4[i, :] = row
    for i, b in enumerate(jpeghi): arrhi[i] = b
    np.savez_compressed(S.FIX / "teacher_windows_v2.npz", meta_json=np.array(json.dumps(metas, ensure_ascii=False)), frames_jpeg=arr4, frame_now_hi_jpeg=arrhi)
    st = {"schema": "engawa-stage10_6-teacher-windows-stats", "n_windows": len(metas), "bytes": (S.FIX / "teacher_windows_v2.npz").stat().st_size,
          "by_source": dict(Counter(m["source"] for m in metas)), "by_split": dict(Counter(m["split"] for m in metas)),
          "by_important": dict(Counter(int(m.get("label_important", 0)) for m in metas)), "by_tier": dict(Counter(m.get("tier", "unknown") for m in metas)),
          "selection": {"semantic_spacing_s": 6.0, "proxy_spacing_s": 6.0, "proxy_cap_per_video": {"final_test": 8, "others": 12}, "negatives_cap_per_video": {"final_test": 5, "others": 6}},
          "prompt_no_leakage": "labels never included in prompts; frames only up to evaluated time; past_ocr_events are automatic OCR-derived prior observations (no GT annotations); final_test split reserved for final report"}
    S.sj(S.RES / "teacher_windows_v2_stats.json", st)
    print(json.dumps(st, ensure_ascii=False, indent=1)[:1600]); print("elapsed", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()

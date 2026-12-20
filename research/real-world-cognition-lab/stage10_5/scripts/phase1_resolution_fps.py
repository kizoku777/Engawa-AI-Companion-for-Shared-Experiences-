"""Stage 10.5 Phase 1: resolution / FPS input-information ablation on the real open-source game corpus.

Settings: full-frame 160x90, 320x180, 640x360, 960x540 at 1/2/5/10 fps (decoded once at 960x540@10fps, downscaled), plus
native-resolution HUD ROI (top 28% + bottom 36% relative bands, capped at 1920 wide) for OCR.

Outputs:
  results/phase1_resolution_fps.json
  RESOLUTION_FPS_ABLATION.csv
  temp OCR text cache under %TEMP%/opencode/stage10_5-data/phase1_ocr_texts.json
Run: python -X utf8 scripts/phase1_resolution_fps.py
"""
from __future__ import annotations
import csv, json, os, subprocess, sys, time, math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import cv2
import imageio_ffmpeg
from PIL import Image
import winocr

ROOT = Path(__file__).resolve().parent.parent
S10 = ROOT.parent / "stage10"
sys.path.insert(0, str(S10 / "scripts"))
import s10_common as C  # noqa: E402

DATA_TMP = Path(os.environ.get("S10_5_TMP", r"C:\Users\junca\AppData\Local\Temp\opencode\stage10_5-data"))
DATA_TMP.mkdir(parents=True, exist_ok=True)
RES = ROOT / "results"; RES.mkdir(exist_ok=True)
RAW_DIRS = [Path(os.environ.get("S10_RAW_REUSED", r"C:\Users\junca\AppData\Local\Temp\opencode\stage9\games\s8_work\games")),
            Path(os.environ.get("S10_RAW_EXTRA", r"C:\Users\junca\AppData\Local\Temp\opencode\stage10-data\games-extra"))]
FF = imageio_ffmpeg.get_ffmpeg_exe()
RES_LIST = [("160x90", 160, 90), ("320x180", 320, 180), ("640x360", 640, 360), ("960x540", 960, 540)]
FPS_LIST = [1, 2, 5, 10]
BASE_W, BASE_H = 960, 540
ROI_TOP, ROI_BOT = 0.28, 0.36


def raw_path(key):
    for d in RAW_DIRS:
        for cand in [d / f"{key}.webm"] + list(d.glob(f"{key}*.webm")):
            if cand.exists(): return str(cand)
    raise FileNotFoundError(key)


def load_meta():
    meta = json.loads((S10 / "inputs" / "games_s10_meta.json").read_text(encoding="utf-8"))
    z = np.load(S10 / "inputs" / "games_s10_frames.npz", allow_pickle=True)
    y = np.array(z["y_proxy"]).astype(int); offsets = json.loads(str(z["offsets"])); keys = [str(k) for k in z["keys"].tolist()]
    return meta, keys, offsets, y


def feat_scores(prev_u8, cur_u8):
    """Lightweight equivalents of Stage 10 A/B/F scores (single-thread friendly)."""
    diff = cv2.absdiff(cur_u8, prev_u8)
    # A: mean absolute RGB difference (normalized), same as Stage 10 frame_diff
    A = float(cv2.mean(diff)[0]) / 255.0
    # B: ScreenChangeAnalyzer port on a 64x36 luma grid
    lp = cv2.resize(cv2.cvtColor(prev_u8, cv2.COLOR_RGB2GRAY), (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32)
    lc = cv2.resize(cv2.cvtColor(cur_u8, cv2.COLOR_RGB2GRAY), (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32)
    sc = C.screen_change_analyze(lp, lc)
    B = float(sc["confidence"] if sc["important"] else sc["confidence"] * 0.35)
    # F: HUD region score = 4*(max border band - center) + 1.5*(edge energy delta), relative bands (no fixed coordinates)
    dm = diff.mean(2, dtype=np.float32) * (1.0 / 255.0)
    h, w = dm.shape
    top = float(dm[:max(1, h // 4)].mean()); bottom = float(dm[int(h * 0.7):].mean())
    left = float(dm[:, :max(1, w // 5)].mean()); right = float(dm[:, -max(1, w // 5):].mean())
    center = float(dm[max(1, h // 4):int(h * 0.7), max(1, w // 5):-max(1, w // 5)].mean())
    border = max(top, bottom, left, right)
    gp = cv2.cvtColor(prev_u8, cv2.COLOR_RGB2GRAY).astype(np.float32) * (1.0 / 255.0)
    gc = cv2.cvtColor(cur_u8, cv2.COLOR_RGB2GRAY).astype(np.float32) * (1.0 / 255.0)
    ep = float(np.abs(np.diff(gp, axis=1)).mean()); ec = float(np.abs(np.diff(gc, axis=1)).mean())
    F = float((border - center) * 4.0 + (ec - ep) * 1.5)
    return A, B, F


def feature_worker(args):
    key, path, max_secs = args
    cv2.setNumThreads(1)
    nb = BASE_W * BASE_H * 3
    cmd = [FF, "-loglevel", "error", "-i", path, "-t", str(max_secs), "-vf", f"fps=10,scale={BASE_W}:{BASE_H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    prev = {}  # (res,fps) -> frame
    out = {r[0]: {f: {"A": [], "B": [], "F": []} for f in FPS_LIST} for r in RES_LIST}
    cur_base = None; kframe = 0; t0 = time.time()
    while True:
        buf = proc.stdout.read(nb)
        if len(buf) < nb: break
        cur_base = np.frombuffer(buf, dtype=np.uint8).reshape(BASE_H, BASE_W, 3)
        for name, w, h in RES_LIST:
            cur = cur_base if (w == BASE_W and h == BASE_H) else cv2.resize(cur_base, (w, h), interpolation=cv2.INTER_AREA)
            for f in FPS_LIST:
                if (kframe * f) % 10 != 0: continue
                p = prev.get((name, f))
                if p is None: p = cur  # first frame -> self (score 0); aligns with 1 fps t=0 convention
                A, B, F = feat_scores(p, cur)
                out[name][f]["A"].append(A); out[name][f]["B"].append(B); out[name][f]["F"].append(F)
                prev[(name, f)] = cur
        kframe += 1
    proc.wait()
    return key, out, kframe, round(time.time() - t0, 2)


def _ocr_text(img_u8):
    im = Image.fromarray(img_u8)
    r = winocr.recognize_pil_sync(im, lang="en")
    return (r.get("text", "") if isinstance(r, dict) else str(r)).strip()


def _read_raw_frames(cmd, w, h, max_frames=200):
    nb = w * h * 3
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = 0
    while n < max_frames:
        buf = proc.stdout.read(nb)
        if len(buf) < nb: break
        yield np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 3); n += 1
    proc.stdout.close(); proc.wait()


def _roi_dims(path, max_secs):
    fc = (f"[0:v]fps=1,split=2[a][b];[a]crop=iw:trunc(ih*{ROI_TOP}/2)*2:0:0[top];"
          f"[b]crop=iw:trunc(ih*{ROI_BOT}/2)*2:0:ih-trunc(ih*{ROI_BOT}/2)*2[bot];[top][bot]vstack=inputs=2,"
          f"scale='min(1920,iw)':-2[out]")
    r = subprocess.run([FF, "-loglevel", "error", "-i", path, "-frames:v", "1", "-filter_complex", fc, "-map", "[out]", "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
    im = Image.open(__import__("io").BytesIO(r.stdout)); return im.size  # (w,h)


def ocr_worker(args):
    key, path, max_secs = args
    res = {}
    # full-frame settings, 1 fps
    for name, w, h in RES_LIST:
        cmd = [FF, "-loglevel", "error", "-i", path, "-t", str(max_secs), "-vf", f"fps=1,scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        texts = []; lats = []
        for fr in _read_raw_frames(cmd, w, h):
            # OCR input: for <=320 wide, upscale to 480 wide (Stage 10 style) so the engine sees the same render scale;
            # for >=640 feed the true resolution.
            if w < 480:
                fw = 480; fh = int(round(h * 480 / w))
                fr_in = cv2.resize(fr, (fw, fh), interpolation=cv2.INTER_CUBIC)
            else:
                fr_in = fr
            t0 = time.perf_counter(); txt = _ocr_text(fr_in); lats.append((time.perf_counter() - t0) * 1000.0)
            texts.append(txt)
        res[name] = {"texts": texts, "lats": lats, "fed_size": [int(fr_in.shape[1]), int(fr_in.shape[0])]}
    # native ROI (1 fps)
    rw, rh = _roi_dims(path, max_secs)
    fc = (f"[0:v]fps=1,split=2[a][b];[a]crop=iw:trunc(ih*{ROI_TOP}/2)*2:0:0[top];"
          f"[b]crop=iw:trunc(ih*{ROI_BOT}/2)*2:0:ih-trunc(ih*{ROI_BOT}/2)*2[bot];[top][bot]vstack=inputs=2,"
          f"scale='min(1920,iw)':-2[out]")
    cmd = [FF, "-loglevel", "error", "-i", path, "-t", str(max_secs), "-filter_complex", fc, "-map", "[out]", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    texts = []; lats = []
    for fr in _read_raw_frames(cmd, rw, rh):
        t0 = time.perf_counter(); txt = _ocr_text(fr); lats.append((time.perf_counter() - t0) * 1000.0); texts.append(txt)
    res["native_ROI"] = {"texts": texts, "lats": lats, "fed_size": [int(rw), int(rh)]}
    return key, res


def aggregate_auroc(scores_by_key, keys, offsets, y):
    """Aggregate per-frame scores (at fps f) into (t-1,t] second windows and evaluate vs 1 fps proxy labels y[t].
    scores_by_key[k][res_name][f] = list of per-frame scores."""
    rows = {}
    for name, _, _ in RES_LIST:
        for f in FPS_LIST:
            ys = []; smax = []; smean = []
            for k in keys:
                o, n = offsets[k]
                if y[o] < 0: continue
                sc = np.asarray(scores_by_key[k][name][f], dtype=float)
                for t in range(1, n):
                    a = (t - 1) * f + 1; b = min(len(sc), t * f + 1)
                    if b <= a: continue
                    seg = sc[a:b]
                    ys.append(int(y[o + t] > 0)); smax.append(float(seg.max())); smean.append(float(seg.mean()))
            ys = np.array(ys); smax = np.array(smax); smean = np.array(smean)
            rows[(name, f)] = {"n": int(len(ys)), "pos": int(ys.sum()),
                               "auroc_max": None if C.auroc(ys, smax) is None else round(float(C.auroc(ys, smax)), 4),
                               "auroc_mean": None if C.auroc(ys, smean) is None else round(float(C.auroc(ys, smean)), 4),
                               "ap_max": None if C.average_precision(ys, smax) is None else round(float(C.average_precision(ys, smax)), 4),
                               "ap_mean": None if C.average_precision(ys, smean) is None else round(float(C.average_precision(ys, smean)), 4)}
    return rows


def feature_latency_bench(path):
    nb = BASE_W * BASE_H * 3
    cmd = [FF, "-loglevel", "error", "-i", path, "-t", "6", "-vf", f"fps=10,scale={BASE_W}:{BASE_H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    frames = []
    for fr in _read_raw_frames(cmd, BASE_W, BASE_H, max_frames=40): frames.append(fr.copy())
    if len(frames) < 2: raise RuntimeError(f"latency bench decoded {len(frames)} frames")
    out = {}
    for name, w, h in RES_LIST:
        frs = [cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA) if (w, h) != (BASE_W, BASE_H) else f for f in frames]
        # warmup
        for i in range(1, 8): feat_scores(frs[i - 1], frs[i])
        lats = []
        for rep in range(3):
            for i in range(1, len(frs)):
                t0 = time.perf_counter(); feat_scores(frs[i - 1], frs[i]); lats.append((time.perf_counter() - t0) * 1000.0)
        lats = np.array(lats)
        out[name] = {"feature_ms_p50": round(float(np.percentile(lats, 50)), 3), "feature_ms_p95": round(float(np.percentile(lats, 95)), 3),
                     "feature_ms_mean": round(float(lats.mean()), 3), "n_timed": int(len(lats))}
    return out


def ocr_stats(texts, lats):
    n = len(texts); txt = [t or "" for t in texts]
    nonempty = sum(1 for t in txt if t.strip()) / max(1, n)
    digit = sum(1 for t in txt if any(x.isdigit() for x in C.ocr_text_tokens(t))) / max(1, n)
    cues = sum(1 for t in txt if C.ocr_rule_features(t)["cue_count"] > 0) / max(1, n)
    chars = float(np.mean([len(t) for t in txt])) if n else 0.0
    l = np.array(lats, float) if lats else np.array([0.0])
    return {"frames": n, "nonempty_rate": round(nonempty, 4), "digit_frame_rate": round(digit, 4), "cue_frame_rate": round(cues, 4),
            "mean_text_chars": round(chars, 2), "ocr_ms_p50": round(float(np.percentile(l, 50)), 2), "ocr_ms_p95": round(float(np.percentile(l, 95)), 2)}


def main():
    t_start = time.time()
    meta, keys, offsets, y = load_meta()
    paths = {k: raw_path(k) for k in keys}
    video_info = {v["key"]: v for v in meta["videos"]}
    max_secs = 90
    workers = min(6, os.cpu_count() or 4)
    # ---------- feature streaming ----------
    print(f"[phase1] feature workers={workers} videos={len(keys)}", flush=True)
    feat_all = {}; decode_info = {}; ckpt_dir = DATA_TMP / "phase1_feat"; ckpt_dir.mkdir(parents=True, exist_ok=True)
    todo = []
    for k in keys:
        cp = ckpt_dir / f"{k}.json"
        if cp.exists():
            try:
                j = json.loads(cp.read_text(encoding="utf-8"))
                raw = j["feat"]; fixed = {}
                for rn, fd in raw.items():
                    fixed[rn] = {}
                    for fk, scores in fd.items():
                        fixed[rn][int(fk)] = {m: [float(x) for x in scores[m]] for m in ("A", "B", "F")}
                feat_all[k] = fixed; decode_info[k] = j["info"]
                print(f"[phase1] features {k}: loaded checkpoint", flush=True); continue
            except Exception as e: print("checkpoint load failed", k, e, flush=True)
        todo.append(k)
    if todo:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            for key, out, nframes, dt in ex.map(feature_worker, [(k, paths[k], max_secs) for k in todo]):
                feat_all[key] = out; decode_info[key] = {"frames_10fps": int(nframes), "worker_seconds": dt}
                (ckpt_dir / f"{key}.json").write_text(json.dumps({"feat": out, "info": decode_info[key]}), encoding="utf-8")
                print(f"[phase1] features {key}: frames={nframes} worker_s={dt} (checkpoint saved)", flush=True)
    feat_rows = {}
    for method in ("A", "B", "F"):
        d = {k: {name: {f: feat_all[k][name][f][method] for f in FPS_LIST} for name, _, _ in RES_LIST} for k in keys}
        feat_rows[method] = aggregate_auroc(d, keys, offsets, y)
    # ---------- latency bench (single process) ----------
    lat_bench = feature_latency_bench(paths["openarena"])
    print("[phase1] latency", lat_bench, flush=True)
    # ---------- OCR ----------
    print("[phase1] OCR start", flush=True)
    ocr_all = {}; ocr_ckpt = DATA_TMP / "phase1_ocr_ckpt"; ocr_ckpt.mkdir(parents=True, exist_ok=True)
    ocr_todo = []
    for k in keys:
        cp = ocr_ckpt / f"{k}.json"
        if cp.exists():
            try:
                ocr_all[k] = json.loads(cp.read_text(encoding="utf-8")); print(f"[phase1] ocr {k}: loaded checkpoint", flush=True); continue
            except Exception as e: print("ocr checkpoint load failed", k, e, flush=True)
        ocr_todo.append(k)
    if ocr_todo:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            for key, res in ex.map(ocr_worker, [(k, paths[k], max_secs) for k in ocr_todo]):
                ocr_all[key] = res
                (ocr_ckpt / f"{key}.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
                print(f"[phase1] ocr {key}: " + ", ".join(f"{s}:{len(res[s]['texts'])}" for s in res), flush=True)
    # cache OCR texts (temp) and build stats
    cache = {k: {s: {"texts": ocr_all[k][s]["texts"], "fed_size": ocr_all[k][s]["fed_size"]} for s in ocr_all[k]} for k in keys}
    (DATA_TMP / "phase1_ocr_texts.json").write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    settings = ["160x90", "320x180", "640x360", "960x540", "native_ROI"]
    ocr_summary = {}
    for s in settings:
        all_texts = []; all_lats = []
        for k in keys:
            d = ocr_all[k][s]; all_texts += d["texts"]; all_lats += d["lats"]
        st = ocr_stats(all_texts, all_lats); st["fed_size_example"] = ocr_all[keys[0]][s]["fed_size"]
        # numeric-change AUROC vs proxy labels (labeled videos only) + positive recall
        ys = []; sc = []
        for k in keys:
            o, n = offsets[k]
            if y[o] < 0: continue
            texts = ocr_all[k][s]["texts"]
            prev = None
            for t in range(min(n, len(texts))):
                if t == 0: prev = None
                nums = tuple(sorted(int(x) for x in C.ocr_text_tokens(texts[t]) if x.isdigit()))
                change = 1.0 if (prev is not None and nums != prev) else 0.0
                cue = C.ocr_rule_features(texts[t])["cue_count"]
                if t >= 1:
                    ys.append(int(y[o + t] > 0)); sc.append(change + 0.35 * cue)
                prev = nums
        ys = np.array(ys); sc = np.array(sc)
        st["proxy_n"] = int(len(ys)); st["proxy_pos"] = int(ys.sum())
        st["numeric_change_auroc"] = None if C.auroc(ys, sc) is None else round(float(C.auroc(ys, sc)), 4)
        st["numeric_change_ap"] = None if C.average_precision(ys, sc) is None else round(float(C.average_precision(ys, sc)), 4)
        st["numeric_change_detect_rate_on_proxy_pos"] = round(float((sc[ys == 1] > 0).mean()), 4) if (ys == 1).any() else None
        st["numeric_change_detect_rate_on_proxy_neg"] = round(float((sc[ys == 0] > 0).mean()), 4) if (ys == 0).any() else None
        ocr_summary[s] = st
        print(f"[phase1] OCR {s}: {st}", flush=True)
    # ---------- assemble JSON + CSV ----------
    full = {"schema": "engawa-stage10_5-phase1-resolution-fps-v1", "elapsed_s": round(time.time() - t_start, 1),
            "protocol": {"videos": len(keys), "labeled_videos": 13, "labeled_seconds": int((y >= 0).sum()),
                         "decode_base": "960x540 @ 10 fps first 90 s per video; lower resolutions via INTER_AREA; fps subsets every 1/2/5/10 frames",
                         "proxy_labels": "Stage-8 1 fps OCR numeric-token-change y_proxy (automatic, NOT human GT); per-second window score = max (or mean) over frames in (t-1, t]",
                         "ocr": "Windows OCR (winocr, English only); frames <=320 wide upscaled to 480 wide before OCR (Stage 10 style), >=640 fed true size; native_ROI = top 28% + bottom 36% relative bands capped at 1920 wide",
                         "note": "OCR engine is English-only; JP/ZH OCR is not measured here."},
            "video_decode": decode_info, "feature_rows": {m: {f"{r}|{f}": v for (r, f), v in feat_rows[m].items()} for m in feat_rows},
            "feature_latency": lat_bench, "ocr": ocr_summary}
    (RES / "phase1_resolution_fps.json").write_text(json.dumps(full, ensure_ascii=False, indent=2), encoding="utf-8")
    # CSV rows: each resolution x fps (full-frame) + native_ROI x fps (OCR-only rows repeat OCR values; visual AUROC blank)
    csv_rows = []
    for name, w, h in RES_LIST:
        lat = lat_bench[name]
        for f in FPS_LIST:
            row = {"setting_type": "full_frame", "resolution": name, "fps": f, "pixels": w * h,
                   "bytes_per_frame_rgb": w * h * 3, "mb_per_min_uncompressed": round(w * h * 3 * f * 60 / 1e6, 2),
                   "feature_ms_p50": lat["feature_ms_p50"], "feature_ms_p95": lat["feature_ms_p95"]}
            for m, label in [("A", "frame_diff"), ("B", "screen_change"), ("F", "hud_region")]:
                r = feat_rows[m][(name, f)]
                row[f"auroc_{label}_max"] = r["auroc_max"]; row[f"auroc_{label}_mean"] = r["auroc_mean"]; row[f"ap_{label}_max"] = r["ap_max"]
            if f == 1:
                row["n_seconds"] = r["n"]; row["n_pos"] = r["pos"]
                row["ocr_nonempty_rate"] = ocr_summary[name]["nonempty_rate"]; row["ocr_digit_frame_rate"] = ocr_summary[name]["digit_frame_rate"]
                row["ocr_ms_p50"] = ocr_summary[name]["ocr_ms_p50"]; row["ocr_ms_p95"] = ocr_summary[name]["ocr_ms_p95"]
                row["ocr_numeric_change_auroc"] = ocr_summary[name]["numeric_change_auroc"]; row["ocr_fed_size"] = "x".join(map(str, ocr_summary[name]["fed_size_example"]))
            else:
                row["n_seconds"] = r["n"]; row["n_pos"] = r["pos"]
            csv_rows.append(row)
    # native ROI OCR-only rows (OCR sampled at 1 fps; repeated for fps column for display comparability)
    for f in FPS_LIST:
        o = ocr_summary["native_ROI"]
        csv_rows.append({"setting_type": "native_ROI_OCR_only", "resolution": "native_ROI", "fps": f, "pixels": o["fed_size_example"][0] * o["fed_size_example"][1],
                         "ocr_nonempty_rate": o["nonempty_rate"], "ocr_digit_frame_rate": o["digit_frame_rate"], "ocr_ms_p50": o["ocr_ms_p50"], "ocr_ms_p95": o["ocr_ms_p95"],
                         "ocr_numeric_change_auroc": o["numeric_change_auroc"], "ocr_fed_size": "x".join(map(str, o["fed_size_example"])), "n_seconds": o["proxy_n"], "n_pos": o["proxy_pos"]})
    fields = ["setting_type", "resolution", "fps", "pixels", "bytes_per_frame_rgb", "mb_per_min_uncompressed", "feature_ms_p50", "feature_ms_p95",
              "auroc_frame_diff_max", "auroc_frame_diff_mean", "auroc_screen_change_max", "auroc_screen_change_mean", "auroc_hud_region_max", "auroc_hud_region_mean",
              "ap_frame_diff_max", "ap_screen_change_max", "ap_hud_region_max", "n_seconds", "n_pos", "ocr_nonempty_rate", "ocr_digit_frame_rate", "ocr_ms_p50", "ocr_ms_p95",
              "ocr_numeric_change_auroc", "ocr_fed_size"]
    with (ROOT / "RESOLUTION_FPS_ABLATION.csv").open("w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore"); wr.writeheader()
        for r in csv_rows: wr.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})
    print("[phase1] DONE elapsed", round(time.time() - t_start, 1), flush=True)


if __name__ == "__main__":
    main()

"""Stage 10 GPU/CPU core pipeline: real-game proxy OCR, synthetic UI corpus, baselines A-H, GameUI-Net training,
teacher comparison (Qwen3-VL / DINOv2), quantization + CPU latency, RR/ablation outputs.

Run on a Colab L4/GPU VM after unpacking the stage10 directory:
  python -X utf8 scripts/stage10_gpu_core.py
Environment:
  S10_ROOT            override stage10 root (default parent of scripts/)
  S10_TEACHERS        comma-separated HF VLM ids (default Qwen3-VL-4B + 2B)
  S10_DINO=1          evaluate DINOv2-small embedding-change teacher (default 1)
  S10_TEACHER_SYN=54  synthetic teacher clips (3/event)
  S10_TEACHER_REAL=24 natural proxy clips
  S10_TRAIN_EPOCHS=7
"""
from __future__ import annotations
import csv, gc, json, math, os, random, re, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(os.environ.get("S10_ROOT", Path(__file__).resolve().parent.parent))
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import s10_common as C
from simulator import generate_templates, make_clip
from PIL import Image
RES = ROOT / "results"; RES.mkdir(parents=True, exist_ok=True)
WEIGHTS = ROOT / "weights"; WEIGHTS.mkdir(parents=True, exist_ok=True)
INPUTS = ROOT / "inputs"
LOG_START = time.time()
def log(msg):
    print(f"[{time.strftime('%H:%M:%S')} +{time.time()-LOG_START:.0f}s] {msg}", flush=True)

# ---------------- optional heavy imports ----------------
import torch, torch.nn as nn, torch.nn.functional as F
device = "cuda" if torch.cuda.is_available() else "cpu"
torch.backends.cudnn.benchmark = True

def set_seed(seed=1010):
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    if torch.cuda.is_available(): torch.cuda.manual_seed_all(seed)
set_seed(1010)

# ---------------- data helpers ----------------
templates = generate_templates()

def clip_seed(split, ev_idx, idx):
    return int(hashlib_seed(f"s10:{split}:{ev_idx}:{idx}"))
def hashlib_seed(s):
    import hashlib
    return int(hashlib.sha256(s.encode()).hexdigest()[:8], 16)

def generate_clips(split, per_event, seed_offset=0):
    clips = []; metas = []
    tpls = templates[split]
    for ei, ev in enumerate(C.EVENTS):
        for i in range(per_event):
            tpl = tpls[(ei * 3 + i) % len(tpls)]
            seed = clip_seed(split, ei, i + seed_offset)
            arr, meta = make_clip(tpl, ev, seed)
            clips.append(arr); metas.append(meta)
    return np.stack(clips, 0), metas

def input_tensor_batch(clips, pairs, device_=None):
    """clips uint8 [N,T,H,W,3], pairs list[(n,t)] -> model input [B,7,H,W] float32."""
    B = len(pairs); H, W = clips.shape[2], clips.shape[3]
    x = np.empty((B, 7, H, W), np.float32)
    for k, (ci, t) in enumerate(pairs):
        cur = clips[ci, t].astype(np.float32) / 255.0
        prev = clips[ci, max(0, t - 1)].astype(np.float32) / 255.0
        diff = np.abs(cur - prev).mean(2)
        x[k, :3] = cur.transpose(2, 0, 1); x[k, 3:6] = prev.transpose(2, 0, 1); x[k, 6] = diff
    t = torch.from_numpy(x)
    return t.to(device_) if device_ is not None else t

# ---------------- model ----------------
class GameUINet(nn.Module):
    def __init__(self, n_classes=len(C.EVENTS), base=24):
        super().__init__()
        def blk(i, o, stride=2, k=3):
            return nn.Sequential(nn.Conv2d(i, o, k, stride, k // 2), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                                 nn.Conv2d(o, o, 3, 1, 1), nn.BatchNorm2d(o), nn.ReLU(inplace=True))
        self.f = nn.Sequential(blk(7, base, 2), blk(base, base * 2, 2), blk(base * 2, 64, 2), blk(64, 96, 2), blk(96, 96, 1))
        self.head = nn.Sequential(nn.Linear(96 * 6 + 96 + 96, 96), nn.ReLU(inplace=True), nn.Dropout(0.1))
        self.cls = nn.Linear(96, n_classes)
        self.imp = nn.Linear(96, 1)
        self.aux = nn.Linear(96, 3)  # boss, terminal, low_hp auxiliary (from event label, weak regularization)
    def forward(self, x):
        h = self.f(x); grid = F.avg_pool2d(h, kernel_size=(2, 5), stride=(2, 5)).flatten(1); mx = F.adaptive_max_pool2d(h, 1).flatten(1); av = F.adaptive_avg_pool2d(h, 1).flatten(1)
        z = self.head(torch.cat([grid, mx, av], 1))
        return self.cls(z), self.imp(z).squeeze(-1), self.aux(z)

AUX_BY_EVENT = {e: [int(e in ("boss_spawn",)), int(e in ("death", "defeat", "victory")), int(e in ("hp_low", "death", "defeat", "repeated_failure"))] for e in C.EVENTS}

@torch.no_grad()
def predict_clips(model, clips, pairs, bs=256):
    model.eval(); out_cls = []; out_imp = []; out_aux = []
    for i in range(0, len(pairs), bs):
        x = input_tensor_batch(clips, pairs[i:i + bs], device)
        c, im, a = model(x)
        out_cls.append(torch.softmax(c.float(), -1).cpu().numpy()); out_imp.append(torch.sigmoid(im.float()).cpu().numpy()); out_aux.append(torch.sigmoid(a.float()).cpu().numpy())
    return np.concatenate(out_cls, 0), np.concatenate(out_imp, 0), np.concatenate(out_aux, 0)

def clip_predictions(model, clips, onset=C.ONSET, win=4, bs=256):
    """Returns per-clip class probs [N,18] (max over post window), imp prob [N], all frame probs stack."""
    N, T = clips.shape[0], clips.shape[1]
    pairs = [(ci, t) for ci in range(N) for t in range(T)]
    cls, imp, aux = predict_clips(model, clips, pairs, bs)
    cls = cls.reshape(N, T, -1); imp = imp.reshape(N, T); aux = aux.reshape(N, T, -1)
    end = min(T, onset + win)
    return cls[:, onset:end].max(1), imp[:, onset:end].max(1), cls, imp, aux

# ---------------- OCR helpers ----------------
import shutil
_TESS_BIN = shutil.which("tesseract")
TESS_OK = False; _tess_langs = "eng"
if _TESS_BIN and os.environ.get("S10_NO_OCR", "0") != "1":
    try:
        import pytesseract
        from PIL import Image
        pytesseract.pytesseract.tesseract_cmd = _TESS_BIN
        try:
            avail = pytesseract.get_languages(config="")
            extra = [l for l in ("jpn", "chi_sim") if l in avail]
            if extra: _tess_langs = "eng+" + "+".join(extra)
        except Exception: pass
        TESS_OK = True
    except Exception as e:
        log(f"tesseract unavailable: {e!r}")
WINOCR_OK = False
if not TESS_OK and os.environ.get("S10_NO_OCR", "0") != "1":
    try:
        import winocr
        WINOCR_OK = True; _tess_langs = "winocr-en"
    except Exception:
        WINOCR_OK = False
OCR_BACKEND = "tesseract" if TESS_OK else ("winocr" if WINOCR_OK else "none")

def ocr_image(img_u8):
    if TESS_OK:
        try:
            im = Image.fromarray(img_u8).resize((320, 180), Image.BICUBIC).convert("L")
            return pytesseract.image_to_string(im, lang=_tess_langs, config="--psm 6").strip()
        except Exception:
            pass
    if WINOCR_OK:
        try:
            im = Image.fromarray(img_u8).resize((480, 270), Image.BICUBIC)
            r = winocr.recognize_pil_sync(im, lang="en")
            return (r.get("text", "") if isinstance(r, dict) else str(r)).strip()
        except Exception:
            return ""
    return ""

# ---------------- load real corpus ----------------
def load_real():
    z = np.load(INPUTS / "games_s10_frames.npz", allow_pickle=True)
    frames = np.array(z["frames"]); y = np.array(z["y_proxy"]).astype(int)
    keys = [str(k) for k in z["keys"].tolist()]; offsets = json.loads(str(z["offsets"]))
    meta = C.lj(INPUTS / "games_s10_meta.json", {})
    return frames, y, keys, offsets, meta

def real_ocr_cache(frames, keys, offsets, cache_path=RES / "real_ocr_text.json"):
    cache = C.lj(cache_path, {})
    if cache and len(cache.get("texts", [])) == len(frames):
        return cache["texts"]
    texts = [ocr_image(frames[i]) for i in range(len(frames))]
    C.sj(cache_path, {"texts": texts, "langs": _tess_langs})
    return texts

def fill_extra_proxy_labels(frames, y, keys, offsets, texts):
    """Run Stage-8-style OCR numeric-token-change proxy for frames lacking y (the 3 extra videos)."""
    changed = 0; y = y.copy()
    for k in keys:
        o, n = offsets[k]
        if n <= 0 or np.all(y[o:o + n] >= 0): continue
        prev_nums = None
        for t in range(n):
            nums = tuple(int(x) for x in C.ocr_text_tokens(texts[o + t]) if x.isdigit())
            if t == 0 or prev_nums is None:
                y[o + t] = 0
            else:
                y[o + t] = int(nums != prev_nums)
                if y[o + t]: changed += 1
            prev_nums = nums
    return y, int(changed)

# ---------------- audio-free feature extraction for baselines A/B/E/F ----------------
def frame_feature_row(prev_u8, cur_u8, ocr_text=None):
    import hashlib
    # A frame diff / global pixel stats
    p = prev_u8.astype(np.float32) / 255.0; c = cur_u8.astype(np.float32) / 255.0
    diff = np.abs(c - p)
    row = {"frame_diff": float(diff.mean()), "frame_diff_max": float(diff.max()), "frame_diff_p95": float(np.percentile(diff, 95)),
           "brightness_delta": float(abs(c.mean() - p.mean()))}
    ld = 0.299 * diff[..., 0] + 0.587 * diff[..., 1] + 0.114 * diff[..., 2]
    row["luma_diff"] = float(ld.mean())
    # B ScreenChangeAnalyzer on 64x36 luma grid
    gp = C._luma_grid(prev_u8, 64, 36); gc = C._luma_grid(cur_u8, 64, 36)
    sc = C.screen_change_analyze(gp, gc)
    row["sc_kind"] = sc["kind"]; row["sc_conf"] = sc["confidence"]; row["sc_important"] = int(sc["important"])
    row["sc_hud"] = sc["hudDiff"]; row["sc_sub"] = sc["subDiff"]; row["sc_global"] = sc["globalDiff"]; row["sc_max"] = sc["max"]; row["sc_pan_res"] = sc["panResidual"]
    # F HUD region features
    hf = C.hud_region_features(prev_u8, cur_u8); row.update({f"hud_{k}": v for k, v in hf.items()})
    # E OCR/rules features
    if ocr_text is not None:
        of = C.ocr_rule_features(ocr_text); row["ocr_n_numbers"] = of["n_numbers"]; row["ocr_cue_count"] = of["cue_count"]
        row["ocr_text_len"] = of["text_len"]
        for k, v in of["cues"].items(): row[f"ocr_cue_{k}"] = v
        row["ocr_numbers"] = of["numbers"]
    return row

def extract_frame_features(clips_or_frames, per_clip=False, texts=None):
    """For array [N,T,H,W,3] returns list-of-dicts per transition (or per clip). texts aligned [N*T]."""
    N = len(clips_or_frames); T = clips_or_frames.shape[1] if clips_or_frames.ndim == 5 else 1
    out = []
    idx = 0
    for ci in range(N):
        rows = []
        for t in range(T):
            if T == 1 or t == 0:
                prev = clips_or_frames[ci, 0] if T > 1 else clips_or_frames[ci]
                cur = prev
            else:
                prev = clips_or_frames[ci, t - 1]; cur = clips_or_frames[ci, t]
            txt = texts[idx] if texts is not None else None
            rows.append(frame_feature_row(prev, cur, txt)); idx += 1
        out.append(rows)
    return out

# ---------------- Stage-8/9 CNN baselines ----------------
class S9EventCNN(nn.Module):
    def __init__(self, in_ch=7, base=24):
        super().__init__()
        def blk(i, o, stride=2, k=3): return nn.Sequential(nn.Conv2d(i, o, k, stride, k // 2), nn.BatchNorm2d(o), nn.ReLU(inplace=True), nn.Conv2d(o, o, 3, 1, 1), nn.BatchNorm2d(o), nn.ReLU(inplace=True))
        self.f = nn.Sequential(blk(in_ch, base, 2), blk(base, base * 2, 2), blk(base * 2, 64, 2), blk(64, 96, 2), blk(96, 96, 1))
        self.head = nn.Sequential(nn.Linear(96 * 6 + 96 + 96, 96), nn.ReLU(inplace=True), nn.Dropout(0.1), nn.Linear(96, 1))
    def forward(self, x):
        h = self.f(x); grid = F.adaptive_avg_pool2d(h, (2, 3)).flatten(1); mx = F.adaptive_max_pool2d(h, 1).flatten(1); av = F.adaptive_avg_pool2d(h, 1).flatten(1)
        return self.head(torch.cat([grid, mx, av], 1)).squeeze(-1)

def load_s9_cnn(path):
    ck = torch.load(path, map_location="cpu", weights_only=False)
    m = S9EventCNN(int(ck.get("in_ch", 7)), int(ck.get("base", 24)))
    m.load_state_dict(ck["state_dict"]); m.to(device).eval(); return m

class S8FrameCNN(nn.Module):
    def __init__(self):
        super().__init__()
        def cbr(i, o, s=1): return nn.Sequential(nn.Conv2d(i, o, 3, s, 1), nn.BatchNorm2d(o), nn.ReLU(inplace=True))
        self.f = nn.Sequential(cbr(4, 16, 2), cbr(16, 32, 2), cbr(32, 64, 2), cbr(64, 64, 1))
        self.head = nn.Sequential(nn.Flatten(), nn.Linear(64 * 2 * 3, 48), nn.ReLU(inplace=True), nn.Dropout(0.1), nn.Linear(48, 1))
    def forward(self, x):
        x = self.f(x); x = F.adaptive_avg_pool2d(x, (2, 3)); return self.head(x).squeeze(-1)

def s8_cnn_input_pair(prev_u8, cur_u8):
    import cv2
    pg = cv2.cvtColor(prev_u8, cv2.COLOR_RGB2GRAY); cg = cv2.cvtColor(cur_u8, cv2.COLOR_RGB2GRAY)
    diff = np.abs(cur_u8.astype(np.int16) - prev_u8.astype(np.int16)).max(2).astype(np.float32) / 255.0
    c0 = cv2.resize(cg, (96, 54), interpolation=cv2.INTER_AREA); c1 = cv2.resize(pg, (96, 54), interpolation=cv2.INTER_AREA)
    c2 = cv2.resize(np.sqrt(np.clip(diff, 0, 1)), (96, 54), interpolation=cv2.INTER_AREA)
    e1 = cv2.Canny(cg, 80, 160); e2 = cv2.Canny(pg, 80, 160); ed = np.abs((e1 > 0).astype(np.float32) - (e2 > 0).astype(np.float32))
    c3 = cv2.resize(ed, (96, 54), interpolation=cv2.INTER_AREA)
    return np.stack([c0, c1, (c2 * 255).astype(np.uint8), (c3 * 255).astype(np.uint8)], 0)

@torch.no_grad()
def s8_predict_pairs(m, pairs_u8):
    outs = []
    for i in range(0, len(pairs_u8), 128):
        b = pairs_u8[i:i + 128].astype(np.float32) / 255.0
        x = torch.from_numpy(b).to(device)
        outs.append(torch.sigmoid(m(x)).reshape(-1).cpu().numpy())
    return np.concatenate(outs) if outs else np.zeros(0, np.float32)

@torch.no_grad()
def s9_predict_clips(m, clips, bs=128):
    N, T = clips.shape[0], clips.shape[1]
    pairs = [(ci, t) for ci in range(N) for t in range(T)]
    outs = []
    for i in range(0, len(pairs), bs):
        x = input_tensor_batch(clips, pairs[i:i + bs], device)
        outs.append(torch.sigmoid(m(x)).reshape(-1).cpu().numpy())
    return np.concatenate(outs).reshape(N, T)

# ---------------- teacher evaluation ----------------
TEACHER_PROMPT = (
    "You are analyzing 4 frames sampled from a 10-second game screen recording at 2 fps. "
    "Frame 1 and 2 are BEFORE an event; frames 3 and 4 are at/after an event onset. "
    "Some UI state may or may not have changed: normal play, benign background motion/pan/zoom/flash, menu, loading, "
    "HP low, heal, warning, attack, enemy spawn, boss spawn, death, revive, victory, defeat, comeback, reward, mission progress, repeated failure.\n"
    "Do not assume unseen future frames. Only use the 4 frames.\n"
    "Return ONLY a JSON object with keys: game_state (short object/string), visible_entities (array), hud_observations (array or object), "
    "event_type (one of: " + ", ".join(C.EVENTS) + "), evidence (array of short observations), confidence (0.0-1.0), "
    "alternative_interpretation (string or null), unknown (boolean).\n"
    "Do not write outside JSON."
)

def parse_teacher_output(raw):
    p = C.parse_teacher_json(raw)
    required = ["game_state", "visible_entities", "hud_observations", "event_type", "evidence", "confidence", "alternative_interpretation", "unknown"]
    if not isinstance(p, dict): return None, False
    ok = all(k in p for k in required)
    return p, ok

def teacher_predict_vlm(hf_id, images_list, max_new_tokens=180):
    """images_list: list of list[PIL.Image] (4 frames each). Returns predictions + timing."""
    import transformers
    from PIL import Image
    proc = transformers.AutoProcessor.from_pretrained(hf_id)
    cls = None
    for cname in ["Qwen3VLForConditionalGeneration", "Qwen2_5_VLForConditionalGeneration", "AutoModelForImageTextToText"]:
        try: cls = getattr(transformers, cname); break
        except Exception: pass
    if cls is None: raise RuntimeError("no VLM class")
    kw = {"device_map": {"": "cuda"}, "low_cpu_mem_usage": True, "attn_implementation": "sdpa"}
    t0 = time.time()
    try: model = cls.from_pretrained(hf_id, dtype=torch.float16, **kw)
    except TypeError: model = cls.from_pretrained(hf_id, torch_dtype=torch.float16, **kw)
    model.eval(); load_s = time.time() - t0
    log(f"teacher {hf_id} loaded in {load_s:.1f}s vram={torch.cuda.max_memory_allocated()/1e9:.2f}GB")
    preds = []; lat = []
    for i, imgs in enumerate(images_list):
        content = [{"type": "image", "image": im} for im in imgs] + [{"type": "text", "text": TEACHER_PROMPT}]
        messages = [{"role": "user", "content": content}]
        tt = time.time()
        try:
            inputs = proc.apply_chat_template(messages, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt")
            inputs = {k: (v.to("cuda") if hasattr(v, "to") else v) for k, v in inputs.items()}
        except Exception:
            text = proc.apply_chat_template([{"role": "user", "content": [({"type": "image"} if c["type"] == "image" else {"type": "text", "text": c["text"]}) for c in content]}], tokenize=False, add_generation_prompt=True)
            inputs = proc(text=[text], images=imgs, padding=True, return_tensors="pt")
            inputs = {k: (v.to("cuda") if hasattr(v, "to") else v) for k, v in inputs.items()}
        try:
            with torch.inference_mode(): out = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
            nin = inputs["input_ids"].shape[1]; raw = proc.decode(out[0, nin:], skip_special_tokens=True)
            lt = time.time() - tt; lat.append(lt)
            parsed, ok = parse_teacher_output(raw); preds.append({"raw": raw, "parsed": parsed, "schema_ok": ok, "latency_s": round(lt, 2)})
        except Exception as e:
            preds.append({"raw": None, "parsed": None, "schema_ok": False, "error": repr(e)[:180]})
    vram = round(torch.cuda.max_memory_allocated() / 1e9, 2)
    del model; gc.collect(); torch.cuda.empty_cache()
    return preds, {"hf_id": hf_id, "load_s": round(load_s, 1), "vram_peak_gb": vram,
                   "latency_mean_s": round(float(np.mean(lat)), 3) if lat else None,
                   "latency_p95_s": round(float(np.percentile(lat, 95)), 3) if lat else None}

def teacher_metrics(preds, truths):
    valid = 0; schema_ok = 0; det_ok = 0; imp_tp = imp_n = ben_ok = ben_n = type_ok = type_n = 0
    conf_list = []; brier = []; unknown_rate = 0; unknown_correct = 0
    for pr, tr in zip(preds, truths):
        p = pr.get("parsed"); truth_imp = bool(tr["important"]); truth_ev = tr["event"]
        pr["truth"] = {"event": truth_ev, "important": truth_imp}
        if not isinstance(p, dict): pr["valid"] = False; continue
        ev = str(p.get("event_type", "")).strip()
        conf = p.get("confidence")
        try: conf = float(conf)
        except Exception: conf = None
        unknown = p.get("unknown")
        ok = pr.get("schema_ok") and conf is not None and np.isfinite(conf)
        if ok: schema_ok += 1; valid += 1
        pred_unknown = bool(unknown) if isinstance(unknown, bool) else False
        if pred_unknown: unknown_rate += 1
        if "pred_imp" in pr:
            pred_imp = bool(pr["pred_imp"])
        else:
            pred_imp = (ev in C.IMPORTANT_EVENTS) and not pred_unknown
        if truth_imp:
            imp_n += 1
            if pred_imp: imp_tp += 1; det_ok += 1
            type_n += 1
            if ev == truth_ev: type_ok += 1
        else:
            ben_n += 1
            if not pred_imp: ben_ok += 1; det_ok += 1
        if pred_unknown == (not truth_imp): unknown_correct += 1
        if conf is not None:
            conf_list.append(conf); brier.append((conf - (1.0 if pred_imp == truth_imp else 0.0)) ** 2)
        pr["valid"] = ok; pr["det_correct"] = (pred_imp == truth_imp); pr["type_correct"] = (ev == truth_ev)
    n = max(1, len(preds))
    return {"n": len(preds), "n_important": imp_n, "n_non_important": ben_n, "json_schema_valid_rate": round(schema_ok / n, 4),
            "detection_accuracy": round(det_ok / n, 4), "important_recall": round(imp_tp / max(1, imp_n), 4),
            "non_important_specificity": round(ben_ok / max(1, ben_n), 4),
            "important_precision": round(imp_tp / max(1, imp_tp + (ben_n - ben_ok)), 4),
            "event_type_accuracy_on_important": round(type_ok / max(1, type_n), 4),
            "unknown_prediction_rate": round(unknown_rate / n, 4), "unknown_correct_rate": round(unknown_correct / n, 4),
            "confidence_mean": round(float(np.mean(conf_list)), 4) if conf_list else None,
            "brier_detection": round(float(np.mean(brier)), 4) if brier else None}

# ---------------- main ----------------
def main():
    results = {"schema": "engawa-stage10-core-results-v1", "device": device, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    if device == "cuda": results["gpu"] = torch.cuda.get_device_name(0); results["vram_gb"] = round(torch.cuda.get_device_properties(0).total_memory / 1e9, 1)
    log(f"device={device} gpu={results.get('gpu')}")

    # 1. real game corpus + OCR features
    real_frames, y_real, real_keys, real_offsets, real_meta = load_real()
    log(f"real corpus {real_frames.shape} keys={len(real_keys)} y_valid={(y_real>=0).sum()}")
    real_texts = real_ocr_cache(real_frames, real_keys, real_offsets)
    extra_changed = 0
    if OCR_BACKEND == "tesseract":
        y_real, extra_changed = fill_extra_proxy_labels(real_frames, y_real, real_keys, real_offsets, real_texts)
    log(f"extra proxy labels filled: {extra_changed} positive frames; labeled={int((y_real>=0).sum())} pos={int((y_real>0).sum())}")
    # frame features for natural corpus (transition t uses prev frame within same video; first frame of each video prev=self)
    real_rows = []
    for ci in range(len(real_frames)):
        prev = real_frames[ci - 1] if ci > 0 else real_frames[ci]
        # reset prev at video boundaries
        for k in real_keys:
            o, n = real_offsets[k]
            if ci == o: prev = real_frames[ci]; break
        real_rows.append(frame_feature_row(prev, real_frames[ci], real_texts[ci]))
    labeled_mask = y_real >= 0
    results["real_corpus"] = {"n_frames": int(len(real_frames)), "n_videos": len(real_keys), "n_titles": real_meta.get("n_titles"),
                              "genres": real_meta.get("genres"), "labeled_frames": int(labeled_mask.sum()),
                              "unlabeled_frames": int((~labeled_mask).sum()), "positive_frames": int((y_real > 0).sum()),
                              "positive_rate": round(float((y_real[labeled_mask] > 0).mean()), 4) if labeled_mask.any() else None,
                              "ocr_backend": OCR_BACKEND, "ocr_langs": _tess_langs,
                              "note": "y_proxy is OCR numeric-token-change proxy (automatic, NOT human GT). 13 Stage-8/9 videos (1,050 frames, 11 titles) have labels; 3 extra Commons videos (195 frames) are included in the 14-title corpus and used for teacher/unlabeled inspection. Natural proxy metrics are computed on labeled frames only."}
    C.sj(RES / "real_ocr_proxy.json", {"keys": real_keys, "offsets": real_offsets, "y_proxy": y_real.tolist(), "extra_positive": extra_changed})

    # title mapping / title-held-out split (game-title level, never frame-random for title generalization)
    key_to_title = {v["key"]: v.get("game", v["key"]) for v in real_meta.get("videos", [])}
    frame_title = np.empty(len(y_real), dtype=object)
    for k in real_keys:
        o, n = real_offsets[k]
        if n > 0: frame_title[o:o + n] = key_to_title.get(k, k)
    labeled_titles = sorted({str(t) for t in frame_title[labeled_mask]})
    preferred_test = ["0 A.D.", "Tux Racer", "Red Eclipse", "Anarch", "Gigalomania"]
    test_titles = [t for t in preferred_test if t in labeled_titles]
    train_titles = [t for t in labeled_titles if t not in test_titles]
    train_title_mask = np.array([str(t) in train_titles for t in frame_title])
    test_title_mask = np.array([str(t) in test_titles for t in frame_title])
    results["real_corpus"]["labeled_titles"] = labeled_titles
    results["real_corpus"]["title_split"] = {"train_titles": train_titles, "test_titles": test_titles,
                                             "split_unit": "game title (not recording/frame)"}
    def natural_metrics(score, mask=None):
        y = y_real.copy(); s = np.asarray(score, float)
        base_mask = (y >= 0)
        if mask is None: mask = np.ones(len(y), bool)
        m = mask & base_mask
        yy = y[m]; ss = s[m]
        out = {"n": int(len(yy)), "pos": int((yy > 0).sum()), "auroc": round_or_none(C.auroc(yy > 0, ss)),
               "average_precision": round_or_none(C.average_precision(yy > 0, ss)),
               "auroc_ci95": C.bootstrap_ci(yy > 0, ss, lambda a, b: C.auroc(a, b))}
        per_title = {}
        for k in real_keys:
            o, n = real_offsets[k]
            if n <= 1: continue
            idx = np.arange(o + 1, o + n)
            idx = idx[y_real[idx] >= 0]
            if len(idx) == 0: continue
            pt = {"n": int(len(idx)), "pos": int((y_real[idx] > 0).sum()), "title": key_to_title.get(k, k),
                  "auroc": round_or_none(C.auroc(y_real[idx] > 0, s[idx]))}
            if key_to_title.get(k, k) in test_titles: pt["split"] = "test_title"
            elif key_to_title.get(k, k) in train_titles: pt["split"] = "train_title"
            per_title[k] = pt
        out["per_title"] = per_title
        return out
    def round_or_none(v):
        return None if v is None or not np.isfinite(v) else round(float(v), 4)

    # 2. synthetic datasets
    log("generating synthetic clips ...")
    train_clips, train_meta = generate_clips("train", 24)
    val_clips, val_meta = generate_clips("val", 4)
    known_clips, known_meta = generate_clips("test_known", 6)
    unknown_clips, unknown_meta = generate_clips("test_unknown", 8)
    calib_clips, calib_meta = generate_clips("train", 4, seed_offset=5000)
    log(f"synthetic clips train={train_clips.shape} val={val_clips.shape} known={known_clips.shape} unknown={unknown_clips.shape} calib={calib_clips.shape}")

    # baseline features on synthetic eval splits (A/B/F; OCR for E on key frames only)
    def syn_eval_features(clips, metas, with_ocr=True):
        # OCR on frames 6 (pre) and 12 (post) per clip only (cost-efficient, 2 calls/clip)
        texts = None
        if with_ocr:
            texts = []
            for ci in range(len(clips)):
                for t in range(clips.shape[1]):
                    if t in (6, 12): texts.append(ocr_image(clips[ci, t]))
                    else: texts.append("")
        rows = extract_frame_features(clips, texts=texts)
        return rows
    val_feat = syn_eval_features(val_clips, val_meta, True)
    known_feat = syn_eval_features(known_clips, known_meta, True)
    unknown_feat = syn_eval_features(unknown_clips, unknown_meta, True)
    calib_feat = syn_eval_features(calib_clips, calib_meta, True)
    log("synthetic OCR/feature extraction done")

    def clip_score_from_rows(rows, key, onset=C.ONSET, win=4):
        return np.array([max(r[key] for r in rr[onset:onset + win]) for rr in rows], dtype=float)
    def clip_metas_arrays(metas):
        y_imp = np.array([m["important"] for m in metas], int)
        y_ev = np.array([C.EVENT_INDEX[m["event"]] for m in metas], int)
        return y_imp, y_ev
    val_y_imp, val_y_ev = clip_metas_arrays(val_meta)
    known_y_imp, known_y_ev = clip_metas_arrays(known_meta)
    unknown_y_imp, unknown_y_ev = clip_metas_arrays(unknown_meta)
    all_eval_clips = np.concatenate([known_clips, unknown_clips], 0)
    all_eval_meta = known_meta + unknown_meta
    all_eval_y_imp, all_eval_y_ev = np.concatenate([known_y_imp, unknown_y_imp]), np.concatenate([known_y_ev, unknown_y_ev])
    all_eval_feat = known_feat + unknown_feat

    # natural baseline scores A/B/F/E
    natural_scores = {}
    natural_scores["A_frame_diff"] = np.array([r["frame_diff"] for r in real_rows])
    natural_scores["B_screen_change_analyzer"] = np.array([r["sc_conf"] if r["sc_important"] else r["sc_conf"] * 0.35 for r in real_rows])
    natural_scores["B_hud_score"] = np.array([r["sc_hud"] * 4.0 + (0.4 if r["sc_kind"] == "HUD" else 0.0) for r in real_rows])
    natural_scores["F_hud_region_tracking"] = np.array([r["hud_border_minus_center"] * 4.0 + r["hud_edge_delta"] * 1.5 for r in real_rows])
    # E OCR numeric-token change score: difference in numeric token set vs previous frame's OCR is not stored; use text numeric cue + numbers count proxy
    # recompute frame-to-frame OCR number delta using cached texts and video boundaries
    e_nat = np.zeros(len(real_frames), dtype=float)
    prev_nums = None
    for ci in range(len(real_frames)):
        for k in real_keys:
            o, n = real_offsets[k]
            if ci == o: prev_nums = None; break
        nums = tuple(int(x) for x in C.ocr_text_tokens(real_texts[ci]) if x.isdigit())
        cue = C.ocr_rule_features(real_texts[ci])["cue_count"]
        e_nat[ci] = (1.0 if (prev_nums is not None and nums != prev_nums) else 0.0) + 0.35 * cue
        prev_nums = nums
    natural_scores["E_ocr_rules"] = e_nat
    # synthetic OCR clip scores: numeric delta between frame 6/12 + cue presence in post frame
    def ocr_clip_score(rows, clips):
        out = []
        for ci, rr in enumerate(rows):
            pre = rr[6]; post = rr[12]
            # text numeric delta not directly in row; rows carry ocr_numbers at those frames; compare at row level
            pre_nums = tuple(pre.get("ocr_numbers", [])); post_nums = tuple(post.get("ocr_numbers", []))
            delta = 1.0 if (pre_nums != post_nums and post_nums) else 0.0
            cue = post.get("ocr_cue_count", 0)
            out.append(delta + 0.4 * cue)
        return np.array(out, float)
    val_scores = {k: clip_score_from_rows(val_feat, k) for k in ["frame_diff", "sc_conf", "hud_border_minus_center"]}
    val_scores["B_screen_change_analyzer"] = np.array([max((r["sc_conf"] if r["sc_important"] else r["sc_conf"] * 0.35) for r in rr[C.ONSET:C.ONSET+4]) for rr in val_feat])
    val_scores["F_hud_region_tracking"] = clip_score_from_rows(val_feat, "hud_border_minus_center") * 4.0 + clip_score_from_rows(val_feat, "hud_edge_delta") * 1.5
    val_scores["E_ocr_rules"] = ocr_clip_score(val_feat, val_clips)
    def syn_scores_for(rows, clips):
        d = {}
        d["A_frame_diff"] = clip_score_from_rows(rows, "frame_diff")
        d["B_screen_change_analyzer"] = np.array([max((r["sc_conf"] if r["sc_important"] else r["sc_conf"] * 0.35) for r in rr[C.ONSET:C.ONSET+4]) for rr in rows])
        d["F_hud_region_tracking"] = clip_score_from_rows(rows, "hud_border_minus_center") * 4.0 + clip_score_from_rows(rows, "hud_edge_delta") * 1.5
        d["E_ocr_rules"] = ocr_clip_score(rows, clips)
        return d
    val_syn_scores = syn_scores_for(val_feat, val_clips)
    eval_syn_scores = syn_scores_for(all_eval_feat, all_eval_clips)

    # 3. frozen S8/S9 CNN baselines
    log("loading frozen Stage 8/9 CNN baselines ...")
    s8 = None; s9 = None
    try:
        s8 = S8FrameCNN(); ck = torch.load(INPUTS / "reused_stage9" / "s8_vis_cnn.pt", map_location="cpu", weights_only=False); s8.load_state_dict(ck["state_dict"]); s8.to(device).eval()
        pairs = np.stack([s8_cnn_input_pair(real_frames[ci - 1] if ci > 0 else real_frames[ci], real_frames[ci]) for ci in range(len(real_frames))], 0)
        # fix first frames of videos
        for k in real_keys:
            o, n = real_offsets[k]; pairs[o] = s8_cnn_input_pair(real_frames[o], real_frames[o])
        natural_scores["C_s8_cnn"] = s8_predict_pairs(s8, pairs)
        # synthetic clip prob = max post window
        syn_s8 = []
        for name, cl in [("val", val_clips), ("known", known_clips), ("unknown", unknown_clips)]:
            N, T = cl.shape[:2]; arr = []
            for ci in range(N):
                p = np.stack([s8_cnn_input_pair(cl[ci, max(0, t - 1)], cl[ci, t]) for t in range(T)], 0)
                pr = s8_predict_pairs(s8, p); arr.append(float(pr[C.ONSET:C.ONSET + 4].max()))
            if name == "val": val_scores["C_s8_cnn"] = np.array(arr)
            else: eval_syn_scores["C_s8_cnn"] = np.concatenate([eval_syn_scores.get("C_s8_cnn", np.zeros(0)), arr]) if name == "known" else np.concatenate([eval_syn_scores["C_s8_cnn"], arr])
        log("S8-CNN baseline done")
    except Exception as e:
        results["s8_error"] = repr(e)[:300]; log(f"S8 error {e!r}")
    try:
        s9 = load_s9_cnn(INPUTS / "reused_stage9" / "s9_vis_cnn.pt")
        # natural frame pairs
        p_cur = torch.from_numpy(real_frames.astype(np.float32) / 255.0).permute(0, 3, 1, 2)
        p_prev = torch.roll(p_cur, 1, 0)
        for k in real_keys:
            o, n = real_offsets[k]; p_prev[o] = p_cur[o]
        s9_nat = []
        with torch.no_grad():
            for i in range(0, len(real_frames), 128):
                cur = p_cur[i:i + 128].to(device); prev = p_prev[i:i + 128].to(device); diff = (cur - prev).abs().mean(1, keepdim=True)
                o = torch.sigmoid(s9(torch.cat([cur, prev, diff], 1))).reshape(-1).cpu().numpy(); s9_nat.append(o)
        natural_scores["D_s9_cnn"] = np.concatenate(s9_nat)
        for name, cl in [("val", val_clips), ("known", known_clips), ("unknown", unknown_clips)]:
            pr = s9_predict_clips(s9, cl); sc = pr[:, C.ONSET:C.ONSET + 4].max(1)
            if name == "val": val_scores["D_s9_cnn"] = sc
            else: eval_syn_scores["D_s9_cnn"] = np.concatenate([eval_syn_scores.get("D_s9_cnn", np.zeros(0)), sc]) if name == "known" else np.concatenate([eval_syn_scores["D_s9_cnn"], sc])
        log("S9-CNN baseline done")
    except Exception as e:
        results["s9_error"] = repr(e)[:300]; log(f"S9 error {e!r}")

    # 4. train GameUI-Net (model G)
    log("training GameUI-Net ...")
    train_idx = []
    for ci, m in enumerate(train_meta):
        ev_i = C.EVENT_INDEX[m["event"]]
        for t in range(train_clips.shape[1]):
            lbl = ev_i if t >= C.ONSET else C.EVENT_INDEX["normal_play"]
            imp = int(t >= C.ONSET and m["important"])
            aux = AUX_BY_EVENT[m["event"]] if t >= C.ONSET else [0, 0, 0]
            train_idx.append((ci, t, lbl, imp, aux))
    rng = random.Random(1011)
    model = GameUINet().to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    epochs = int(os.environ.get("S10_TRAIN_EPOCHS", "7"))
    steps_per_epoch = math.ceil(len(train_idx) / 64); sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs * steps_per_epoch)
    imp_pos_weight = torch.tensor([3.0], device=device)
    for ep in range(epochs):
        rng.shuffle(train_idx); model.train(); tot_loss = 0; nb = 0; t0 = time.time()
        for b0 in range(0, len(train_idx), 64):
            batch = train_idx[b0:b0 + 64]
            x = input_tensor_batch(train_clips, [(ci, t) for ci, t, _, _, _ in batch], device)
            # light augmentation: brightness/contrast, small spatial shift, noise (applied identically to cur/prev, diff recomputed)
            if ep > 0 or b0 > 0:
                gain = torch.empty(len(batch), 1, 1, 1, device=device).uniform_(0.85, 1.15)
                bias = torch.empty(len(batch), 1, 1, 1, device=device).uniform_(-0.06, 0.06)
                x[:, :6] = torch.clamp(x[:, :6] * gain + bias, 0, 1)
                if rng.random() < 0.5:
                    dx, dy = rng.randint(-3, 3), rng.randint(-2, 2)
                    if dx or dy: x[:, :6] = torch.roll(x[:, :6], shifts=(dy, dx), dims=(2, 3))
                x[:, 6] = (x[:, :3] - x[:, 3:6]).abs().mean(1)
                if rng.random() < 0.4: x[:, :6] = torch.clamp(x[:, :6] + torch.randn_like(x[:, :6]) * 0.015, 0, 1)
            y_cls = torch.tensor([b[2] for b in batch], dtype=torch.long, device=device)
            y_imp = torch.tensor([b[3] for b in batch], dtype=torch.float32, device=device)
            y_aux = torch.tensor([b[4] for b in batch], dtype=torch.float32, device=device)
            cls, imp, aux = model(x)
            loss = F.cross_entropy(cls, y_cls, label_smoothing=0.03) + F.binary_cross_entropy_with_logits(imp, y_imp, pos_weight=imp_pos_weight) * 1.2 + F.binary_cross_entropy_with_logits(aux, y_aux) * 0.5
            opt.zero_grad(); loss.backward(); opt.step(); sched.step()
            tot_loss += float(loss.item()); nb += 1
        log(f"epoch {ep+1}/{epochs} loss={tot_loss/max(1,nb):.4f} time={time.time()-t0:.1f}s")
    model.eval()
    torch.save({"state_dict": model.state_dict(), "n_classes": len(C.EVENTS), "base": 24, "events": C.EVENTS,
                "input": "7ch RGB cur+prev+absdiff 160x90", "seed": 1010}, WEIGHTS / "gameui_net_fp32.pt")
    n_params = sum(p.numel() for p in model.parameters())
    results["model_g"] = {"params": int(n_params), "checkpoint": "weights/gameui_net_fp32.pt", "epochs": epochs}

    # eval model G on synthetic clips
    def eval_model_clips(model, clips):
        return clip_predictions(model, clips, bs=256)
    val_cls_g, val_imp_g, _, _, _ = eval_model_clips(model, val_clips)
    known_cls_g, known_imp_g, _, _, _ = eval_model_clips(model, known_clips)
    unknown_cls_g, unknown_imp_g, _, _, _ = eval_model_clips(model, unknown_clips)
    eval_cls_g = np.concatenate([known_cls_g, unknown_cls_g], 0); eval_imp_g = np.concatenate([known_imp_g, unknown_imp_g], 0)

    # natural frame probs for G
    def model_natural_scores(model, frames):
        pairs = [(i, 0) for i in range(len(frames))]
        # custom input: prev per video boundary
        x = np.empty((len(frames), 7, C.H, C.W), np.float32); prev = None
        oset = {o for o, n in real_offsets.values()}
        for i in range(len(frames)):
            if i in oset or prev is None: prev = frames[i]
            cur = frames[i].astype(np.float32) / 255.0; pr = prev.astype(np.float32) / 255.0
            x[i, :3] = cur.transpose(2, 0, 1); x[i, 3:6] = pr.transpose(2, 0, 1); x[i, 6] = np.abs(cur - pr).mean(2)
            prev = frames[i]
        outs = []
        with torch.no_grad():
            for i in range(0, len(x), 256):
                c, imp, aux = model(torch.from_numpy(x[i:i + 256]).to(device))
                outs.append(torch.sigmoid(imp.float()).cpu().numpy())
        return np.concatenate(outs)
    natural_scores["G_gameui_net"] = model_natural_scores(model, real_frames)

    # 5. fusion H (logistic regression on calibration clips; features from G + A/B/F/E)
    from sklearn.linear_model import LogisticRegression
    def fusion_frame_features(rows, cls_probs, imp_probs):
        out = []
        for rr, cp, ip in zip(rows, cls_probs, imp_probs):
            ent = float(-(cp * np.log(np.clip(cp, 1e-6, 1.0))).sum())
            out.append([float(ip), float(cp.max()), ent, rr["frame_diff"], rr["sc_conf"], rr["sc_hud"], rr["hud_border_minus_center"], rr["hud_edge_delta"], rr["hud_global_mae"], rr.get("ocr_cue_count", 0) * 0.1, rr.get("ocr_n_numbers", 0) * 0.05])
        return np.array(out, dtype=np.float32)
    # calibration clip features: use frame-level pairs with labels at post window? Clip-level logistic regression on max post features + aggregate
    calib_cls_g, calib_imp_g, calib_cls_all, calib_imp_all, _ = eval_model_clips(model, calib_clips)
    calib_feat_frames = fusion_frame_features([r for rr in calib_feat for r in rr], calib_cls_all.reshape(-1, len(C.EVENTS)), calib_imp_all.reshape(-1))
    calib_feat_frames = calib_feat_frames.reshape(len(calib_clips), calib_clips.shape[1], -1)
    def clip_agg(X, onset=C.ONSET, win=4):
        return X[:, onset:onset + win].max(1)
    X_calib = clip_agg(calib_feat_frames); y_calib = np.array([m["important"] for m in calib_meta], int)
    fusion = LogisticRegression(max_iter=500, C=1.0, class_weight="balanced").fit(X_calib, y_calib)
    def fusion_scores(rows, cls_all, imp_all):
        F_ = fusion_frame_features([r for rr in rows for r in rr], cls_all.reshape(-1, len(C.EVENTS)), imp_all.reshape(-1)).reshape(len(rows), -1, len(C.EVENTS) * 0 + 11)
        return fusion.predict_proba(clip_agg(F_))[:, 1], clip_agg(F_)
    # need full frame probs for eval clips
    _, _, known_cls_all, known_imp_all, _ = eval_model_clips(model, known_clips)
    _, _, unknown_cls_all, unknown_imp_all, _ = eval_model_clips(model, unknown_clips)
    known_fuse, known_fuse_feat = fusion_scores(known_feat, known_cls_all, known_imp_all)
    unknown_fuse, unknown_fuse_feat = fusion_scores(unknown_feat, unknown_cls_all, unknown_imp_all)
    eval_fuse = np.concatenate([known_fuse, unknown_fuse])
    # natural fusion frame features
    # build natural per-frame G class probs and cls probs for fusion
    def model_natural_all(model, frames):
        x = np.empty((len(frames), 7, C.H, C.W), np.float32); prev = None; oset = {o for o, n in real_offsets.values()}
        for i in range(len(frames)):
            if i in oset or prev is None: prev = frames[i]
            cur = frames[i].astype(np.float32) / 255.0; pr = prev.astype(np.float32) / 255.0
            x[i, :3] = cur.transpose(2, 0, 1); x[i, 3:6] = pr.transpose(2, 0, 1); x[i, 6] = np.abs(cur - pr).mean(2); prev = frames[i]
        cls = []; imp = []
        with torch.no_grad():
            for i in range(0, len(x), 256):
                c, im, aux = model(torch.from_numpy(x[i:i + 256]).to(device))
                cls.append(torch.softmax(c.float(), -1).cpu().numpy()); imp.append(torch.sigmoid(im.float()).cpu().numpy())
        return np.concatenate(cls), np.concatenate(imp)
    nat_cls_g, nat_imp_g = model_natural_all(model, real_frames)
    nat_frames_feat = fusion_frame_features(real_rows, nat_cls_g, nat_imp_g)
    # Natural-domain fusion: train on real train-title frames only, evaluate on held-out titles.
    try:
        fit_mask = train_title_mask & labeled_mask
        real_fusion = LogisticRegression(max_iter=800, class_weight="balanced", random_state=77).fit(nat_frames_feat[fit_mask], (y_real[fit_mask] > 0).astype(int))
        natural_scores["H_fusion"] = real_fusion.predict_proba(nat_frames_feat)[:, 1]
    except Exception as e:
        log(f"real fusion fit failed: {e!r}"); natural_scores["H_fusion"] = fusion.predict_proba(nat_frames_feat)[:, 1]
    # event type for H: G argmax, but OCR cue override for strong cues on synthetic clip (using post frame rules)
    def event_pred_from(fuse_or_cls, rows=None):
        return None
    # 6. synthetic metrics tables
    syn_results = {"splits": {}, "methods": {}}
    def evaluate_method(name, val_scores_, eval_scores_, y_val, y_eval, event_pred_eval=None, event_pred_val=None, natural_score=None):
        th, vf1, vm = C.best_threshold(y_val, val_scores_, "f1")
        pred = (eval_scores_ >= th).astype(int)
        bm = C.binary_metrics(y_eval, pred)
        out = {"threshold_val_f1": round(th, 4), "val_precision": vm["precision"], "val_recall": vm["recall"],
               "precision": bm["precision"], "recall": bm["recall"], "f1": bm["f1"], "accuracy": bm["accuracy"],
               "specificity": bm["specificity"], "tp": bm["tp"], "fp": bm["fp"], "fn": bm["fn"], "tn": bm["tn"],
               "precision_ci95": C.wilson_ci(bm["tp"], bm["tp"] + bm["fp"]),
               "recall_ci95": C.wilson_ci(bm["tp"], bm["tp"] + bm["fn"]),
               "auroc": round_or_none(C.auroc(y_eval, eval_scores_))}
        if natural_score is not None:
            out["natural_proxy"] = natural_metrics(natural_score)
            out["natural_proxy_test_titles"] = natural_metrics(natural_score, mask=test_title_mask)
        return out
    # build eval arrays for all methods
    methods = {}
    # Combine known+unknown metrics overall and split
    y_all_imp = all_eval_y_imp; y_all_ev = all_eval_y_ev
    val_y_imp2 = val_y_imp
    # helper to compute split metrics by known/unknown index slices
    split_slices = {"known": slice(0, len(known_clips)), "unknown": slice(len(known_clips), None)}
    method_eval_scores = {}
    for n in ["A_frame_diff", "B_screen_change_analyzer", "F_hud_region_tracking", "E_ocr_rules"]:
        method_eval_scores[n] = eval_syn_scores[n]
    if "C_s8_cnn" in eval_syn_scores: method_eval_scores["C_s8_cnn"] = eval_syn_scores["C_s8_cnn"]
    if "D_s9_cnn" in eval_syn_scores: method_eval_scores["D_s9_cnn"] = eval_syn_scores["D_s9_cnn"]
    method_eval_scores["G_gameui_net"] = eval_imp_g
    method_eval_scores["H_fusion"] = eval_fuse
    val_score_map = {"A_frame_diff": val_scores["frame_diff"], "B_screen_change_analyzer": val_scores.get("B_screen_change_analyzer"), "F_hud_region_tracking": val_scores.get("F_hud_region_tracking"), "E_ocr_rules": val_scores.get("E_ocr_rules"), "G_gameui_net": val_imp_g, "H_fusion": None}
    if "C_s8_cnn" in val_scores: val_score_map["C_s8_cnn"] = val_scores["C_s8_cnn"]
    if "D_s9_cnn" in val_scores: val_score_map["D_s9_cnn"] = val_scores["D_s9_cnn"]
    # H val scores
    _, _, val_cls_all, val_imp_all, _ = eval_model_clips(model, val_clips)
    val_fuse, _ = fusion_scores(val_feat, val_cls_all, val_imp_all)
    val_score_map["H_fusion"] = val_fuse
    for n, es in method_eval_scores.items():
        vs = val_score_map.get(n)
        if vs is None: continue
        m_all = evaluate_method(n, vs, es, val_y_imp2, y_all_imp, natural_score=natural_scores.get(n)) if n in natural_scores else evaluate_method(n, vs, es, val_y_imp2, y_all_imp)
        m_all["per_split"] = {}
        for sp, sl in split_slices.items():
            ys = (known_y_imp if sp == "known" else unknown_y_imp); ss = es[sl]
            th, _, _ = C.best_threshold(val_y_imp2, vs, "f1")
            bm = C.binary_metrics(ys, (ss >= th).astype(int))
            m_all["per_split"][sp] = {**bm, "auroc": round_or_none(C.auroc(ys, ss))}
        methods[n] = m_all
    syn_results["methods"] = methods
    syn_results["binary_important_metrics"] = "threshold tuned on synthetic val (F1); natural proxy AUROC/AP threshold-free; y_proxy for real games is OCR numeric-change proxy, not human GT"
    # event type classification for G (clip argmax over post classes)
    def event_metrics(cls_probs, y_ev, rows=None, predict=None):
        pred_idx = cls_probs.argmax(1) if predict is None else predict
        labels = list(C.EVENTS); ynames = [C.EVENTS[i] for i in y_ev]; pnames = [C.EVENTS[i] for i in pred_idx]
        cm = C.confusion_matrix(ynames, pnames, labels)
        acc = float(np.mean(np.array(pred_idx) == np.array(y_ev)))
        imp_true = np.array([e in C.IMPORTANT_EVENTS for e in ynames]); imp_pred = np.array([e in C.IMPORTANT_EVENTS for e in pnames])
        im = C.binary_metrics(imp_true.astype(int), imp_pred.astype(int))
        return {"accuracy": round(acc, 4), "macro_f1": round(C.macro_f1_from_cm(cm), 4), "binary_important_precision": im["precision"],
                "binary_important_recall": im["recall"], "binary_important_f1": im["f1"], "confusion_matrix": cm.tolist(), "labels": labels}
    ev_g_all = event_metrics(eval_cls_g, y_all_ev)
    ev_g_known = event_metrics(known_cls_g, known_y_ev); ev_g_unknown = event_metrics(unknown_cls_g, unknown_y_ev)
    # G/H clip-level binary metrics from argmax event (not thresholded independent imp head) for severe-state analysis
    # H event type pred: G argmax with simple OCR keyword override when strong cue exists on post frame
    def h_event_pred(cls_probs, rows):
        pred = cls_probs.argmax(1).copy()
        cue_to_event = {"warning": "warning", "victory": "victory", "defeat": "defeat", "loading": "loading", "menu": "menu", "revive": "revive", "reward": "reward", "boss": "boss_spawn", "mission": "mission_progress"}
        for i, rr in enumerate(rows):
            post = rr[12]; cues = {k: post.get(f"ocr_cue_{k}", 0) for k in cue_to_event}
            strong = [cue_to_event[k] for k, v in cues.items() if v and cue_to_event[k] in C.EVENT_INDEX]
            if len(strong) == 1:
                e = strong[0]
                # only override when G is uncertain or predicted non-important but OCR cue is clear
                gtop = cls_probs[i].max()
                if gtop < 0.8 or (C.EVENTS[pred[i]] in C.NON_IMPORTANT_EVENTS): pred[i] = C.EVENT_INDEX[e]
        return pred
    h_pred_all = h_event_pred(np.concatenate([known_cls_all[:, C.ONSET:C.ONSET + 4].mean(1), unknown_cls_all[:, C.ONSET:C.ONSET + 4].mean(1)], 0), all_eval_feat)
    ev_h_all = event_metrics(np.concatenate([known_cls_g, unknown_cls_g], 0), y_all_ev, predict=h_pred_all)
    ev_h_known = event_metrics(known_cls_g, known_y_ev, predict=h_pred_all[:len(known_clips)])
    ev_h_unknown = event_metrics(unknown_cls_g, unknown_y_ev, predict=h_pred_all[len(known_clips):])
    syn_results["event_type"] = {"G_gameui_net": {"all": ev_g_all, "known": ev_g_known, "unknown": ev_g_unknown},
                                 "H_fusion": {"all": ev_h_all, "known": ev_h_known, "unknown": ev_h_unknown}}
    # severe-state false assertion: death/defeat/victory misclassified as non-important or opposite terminal
    terminal = {"death", "defeat", "victory"}
    def severe_stats(y_ev, pred_idx):
        ynames = [C.EVENTS[i] for i in y_ev]; pnames = [C.EVENTS[i] for i in pred_idx]
        n = 0; missed = 0; flipped = 0; nonimp = 0
        for yt, pt in zip(ynames, pnames):
            if yt in terminal:
                n += 1
                if pt not in terminal: missed += 1
                if (yt == "victory" and pt in ("defeat", "death")) or (yt in ("defeat", "death") and pt == "victory"): flipped += 1
            if yt not in C.IMPORTANT_EVENTS and pt in terminal: nonimp += 1
        return {"terminal_events": n, "terminal_missed_rate": round(missed / max(1, n), 4), "terminal_opposite_flip_rate": round(flipped / max(1, n), 4),
                "non_important_called_terminal": nonimp}
    syn_results["severe_state"] = {"G": severe_stats(y_all_ev, eval_cls_g.argmax(1)), "H": severe_stats(y_all_ev, h_pred_all)}
    results["synthetic"] = syn_results

    # 7. teacher comparison
    teacher_out = {"schema": "engawa-stage10-teacher-comparison-v1", "models": {}, "synthetic_subset": {}, "natural_subset": {}}
    # synthetic teacher subset: 3 per event from unknown templates (54 clips)
    sub_meta = []; sub_imgs = []; sub_indices = []
    for ei, ev in enumerate(C.EVENTS):
        got = 0
        for ci, m in enumerate(unknown_meta):
            if m["event"] == ev and got < 3:
                sub_indices.append(ci); sub_meta.append(m)
                sub_imgs.append([Image.fromarray(unknown_clips[ci, t]).convert("RGB") for t in (6, 7, 8, 10)]); got += 1
    log(f"teacher synthetic subset {len(sub_imgs)} clips")
    # natural teacher subset: 24 windows, 12 proxy positive (contains y=1 near end) / 12 negative (all y=0)
    nat_windows = []
    # build per video transition runs
    for k in real_keys:
        o, n = real_offsets[k]
        ys = y_real[o:o + n]
        # positive windows: last frame y=1 and start 11 frames earlier
        pos = [t for t in range(11, n) if ys[t] == 1]
        neg = [t for t in range(11, n) if ys[t - 11:t + 1].sum() == 0]
        if pos: nat_windows.append((k, o, pos[min(2, len(pos) - 1)], 1))
        if neg: nat_windows.append((k, o, neg[len(neg) // 2], 0))
    # cap to 24 balanced across titles: collect positives & negatives separately
    pos_w = [w for w in nat_windows if w[3] == 1]; neg_w = [w for w in nat_windows if w[3] == 0]
    random.Random(1012).shuffle(pos_w); random.Random(1013).shuffle(neg_w)
    n_each = int(os.environ.get("S10_TEACHER_REAL", "24")) // 2
    nat_sel = pos_w[:n_each] + neg_w[:n_each]
    nat_imgs = []; nat_meta = []
    for k, o, t, positive in nat_sel:
        idxs = [o + max(0, t - 11), o + max(0, t - 7), o + max(0, t - 3), o + t]
        nat_imgs.append([Image.fromarray(real_frames[j]).convert("RGB") for j in idxs])
        nat_meta.append({"key": k, "end_frame": int(t), "important": bool(positive), "event": "hud_change" if positive else "normal_play", "proxy": True})
    teacher_out["synthetic_subset"] = {"n": len(sub_meta), "events": [m["event"] for m in sub_meta],
                                       "note": "unknown-test templates; exact synthetic GT; 4 frames at t=6,7,8,10 (no future after t=10)"}
    teacher_out["natural_subset"] = {"n": len(nat_meta), "note": "real open-source game windows; binary label is Stage-8-style OCR numeric-change proxy (NOT human GT)", "items": nat_meta}
    # save subset frames fixture compact (54 clips x4 frames)
    np.savez_compressed(ROOT / "fixtures" / "stage10_teacher_subset_frames.npz",
                        syn_frames=np.stack([np.stack([np.asarray(im) for im in ims], 0) for ims in sub_imgs], 0),
                        nat_frames=np.stack([np.stack([np.asarray(im) for im in ims], 0) for ims in nat_imgs], 0),
                        syn_meta=np.array(json.dumps(sub_meta, ensure_ascii=False)), nat_meta=np.array(json.dumps(nat_meta, ensure_ascii=False)))
    # DINOv2-small embedding-change teacher
    if os.environ.get("S10_DINO", "1") == "1":
        try:
            from transformers import Dinov2Model
            t0 = time.time(); dm = Dinov2Model.from_pretrained("facebook/dinov2-small").to(device).eval()
            mean_t = torch.tensor([0.485, 0.456, 0.406], device=device)[None, :, None, None]; std_t = torch.tensor([0.229, 0.224, 0.225], device=device)[None, :, None, None]
            @torch.no_grad()
            def dino_emb(u8):
                outs = []
                for i in range(0, len(u8), 128):
                    x = torch.from_numpy(np.ascontiguousarray(u8[i:i + 128])).to(device).float().permute(0, 3, 1, 2) / 255.0
                    x = F.interpolate(x, size=(224, 224), mode="bilinear", align_corners=False); x = (x - mean_t) / std_t
                    e = F.normalize(dm(pixel_values=x).last_hidden_state[:, 0].float(), dim=-1); outs.append(e.cpu().numpy())
                return np.concatenate(outs, 0)
            # synthetic unknown clips: consecutive frame cosine distance (score clip=max post window)
            flat = unknown_clips.reshape(-1, C.H, C.W, 3); embs = dino_emb(flat).reshape(len(unknown_clips), unknown_clips.shape[1], -1)
            dist = np.zeros((len(unknown_clips), unknown_clips.shape[1]), np.float32)
            for t in range(1, unknown_clips.shape[1]): dist[:, t] = 1.0 - (embs[:, t] * embs[:, t - 1]).sum(1)
            dino_syn = dist[:, C.ONSET:C.ONSET + 4].max(1)
            # natural frames
            nat_emb = dino_emb(real_frames); nat_dist = np.zeros(len(real_frames), np.float32); prev = None
            for i in range(len(real_frames)):
                if i == 0 or any(i == o for o, n in real_offsets.values()): prev = nat_emb[i]
                nat_dist[i] = 1.0 - float((nat_emb[i] * prev).sum()); prev = nat_emb[i]
            dino_nat = natural_metrics(nat_dist)
            # evaluate binary important with threshold tuned on val clips? compute val clips dino too
            val_flat = val_clips.reshape(-1, C.H, C.W, 3); ve = dino_emb(val_flat).reshape(len(val_clips), val_clips.shape[1], -1)
            vd = np.zeros((len(val_clips), val_clips.shape[1]), np.float32)
            for t in range(1, val_clips.shape[1]): vd[:, t] = 1.0 - (ve[:, t] * ve[:, t - 1]).sum(1)
            dino_val = vd[:, C.ONSET:C.ONSET + 4].max(1)
            th, _, _ = C.best_threshold(val_y_imp, dino_val, "f1")
            dino_bm = C.binary_metrics(y_all_imp, (dino_syn >= th).astype(int))
            teacher_out["models"]["dinov2_small"] = {"kind": "embedding_change", "hf_id": "facebook/dinov2-small", "license": "Apache-2.0",
                                                    "synthetic_binary": {**dino_bm, "auroc": round_or_none(C.auroc(y_all_imp, dino_syn))},
                                                    "natural_proxy": dino_nat, "elapsed_s": round(time.time() - t0, 1)}
            del dm; gc.collect(); torch.cuda.empty_cache(); log("DINOv2-small teacher done")
        except Exception as e:
            teacher_out["models"]["dinov2_small"] = {"error": repr(e)[:300]}; log(f"DINO error {e!r}")
    # VLM teachers
    teacher_ids = [x.strip() for x in os.environ.get("S10_TEACHERS", "Qwen/Qwen3-VL-4B-Instruct,Qwen/Qwen3-VL-2B-Instruct").split(",") if x.strip()]
    for hf in teacher_ids:
        try:
            log(f"running teacher {hf} on {len(sub_imgs)} synthetic + {len(nat_imgs)} natural clips ...")
            # combine synthetic + natural in one load, separate results
            all_imgs = sub_imgs + nat_imgs
            preds, meta_run = teacher_predict_vlm(hf, all_imgs)
            syn_preds = preds[:len(sub_imgs)]; nat_preds = preds[len(sub_imgs):]
            syn_m = teacher_metrics(syn_preds, [{"event": m["event"], "important": bool(m["important"])} for m in sub_meta])
            nat_m = teacher_metrics(nat_preds, [{"event": m["event"], "important": bool(m["important"])} for m in nat_meta])
            key = hf.split("/")[-1]
            teacher_out["models"][key] = {"kind": "vlm", "hf_id": hf, "license": "Apache-2.0" if "Qwen3" in hf else "check",
                                           "synthetic": syn_m, "natural_proxy": nat_m, "run": meta_run,
                                           "elapsed_total_s": round(meta_run["latency_mean_s"] * len(all_imgs), 1) if meta_run.get("latency_mean_s") else None}
            teacher_out[f"{key}_predictions"] = {"synthetic": syn_preds, "natural": nat_preds}
            log(f"teacher {key}: syn det_acc={syn_m['detection_accuracy']} type_acc={syn_m['event_type_accuracy_on_important']} schema={syn_m['json_schema_valid_rate']} lat={meta_run['latency_mean_s']}s")
            C.sj(RES / "teacher_outputs.json", {k: v for k, v in teacher_out.items() if k.endswith("predictions")})
        except Exception as e:
            teacher_out["models"][hf] = {"error": repr(e)[:400]}; log(f"teacher {hf} failed: {e!r}")
            gc.collect(); torch.cuda.empty_cache()
    # evaluate G/H on same teacher subsets for direct comparison
    syn_sub_arr = np.stack([unknown_clips[ci] for ci in sub_indices], 0)
    g_cls_sub, g_imp_sub, g_cls_all_sub, g_imp_all_sub, _ = clip_predictions(model, syn_sub_arr)
    g_syn_sub_m = teacher_metrics([{"parsed": {"event_type": C.EVENTS[int(g_cls_sub[i].argmax())], "confidence": float(g_imp_sub[i]), "unknown": bool(g_imp_sub[i] < 0.3), "schema_ok": True}, "schema_ok": True} for i in range(len(sub_indices))], [{"event": m["event"], "important": bool(m["important"])} for m in sub_meta])
    # natural subset G metrics using natural frame probs at end frame
    g_nat_vals = []
    for k, o, t, pos in nat_sel:
        j = o + t; g_nat_vals.append(float(nat_imp_g[j]))
    g_nat_pred = [{"pred_imp": s >= 0.5, "parsed": {"event_type": "mission_progress" if s >= 0.5 else "normal_play", "confidence": s, "unknown": False, "schema_ok": True}, "schema_ok": True} for s in g_nat_vals]
    g_nat_m = teacher_metrics(g_nat_pred, [{"event": m["event"], "important": bool(m["important"])} for m in nat_meta])
    g_nat_m["note"] = "natural proxy label is binary OCR numeric change; event_type accuracy not meaningful for natural clips"
    teacher_out["models"]["G_gameui_net"] = {"kind": "student", "synthetic": g_syn_sub_m, "natural_proxy": g_nat_m,
                                             "note": "student trained on synthetic train templates; natural proxy threshold fixed 0.5; synthetic uses argmax class"}
    # H fusion metrics on subsets (binary threshold tuned on val; synthetic event type from G+OCR override)
    h_nat_vals = [float(natural_scores["H_fusion"][o + t]) for k, o, t, pos in nat_sel]
    h_th, _, _ = C.best_threshold(val_y_imp, val_fuse, "f1")
    h_nat_m = teacher_metrics([{"pred_imp": s >= h_th, "parsed": {"event_type": "mission_progress" if s >= h_th else "normal_play", "confidence": float(s), "unknown": False, "schema_ok": True}, "schema_ok": True} for s in h_nat_vals], [{"event": m["event"], "important": bool(m["important"])} for m in nat_meta])
    h_nat_m["note"] = "natural proxy label is binary OCR numeric change; event_type accuracy not meaningful for natural clips"
    h_syn_sub_pred = h_event_pred(np.concatenate([g_cls_sub[:, C.ONSET:C.ONSET+4].mean(1)], 0), [unknown_feat[ci] for ci in sub_indices]) if False else None
    # compute clip event predictions for sub clips using unknown_feat rows subset
    sub_rows = [unknown_feat[ci] for ci in sub_indices]
    h_sub_ev = h_event_pred(g_cls_sub, sub_rows)
    h_syn_sub_m = teacher_metrics([{"parsed": {"event_type": C.EVENTS[int(h_sub_ev[i])], "confidence": float(unknown_fuse[ci]), "unknown": False, "schema_ok": True}, "schema_ok": True} for i, ci in enumerate(sub_indices)], [{"event": m["event"], "important": bool(m["important"])} for m in sub_meta])
    teacher_out["models"]["H_fusion"] = {"kind": "fusion", "synthetic": h_syn_sub_m, "natural_proxy": h_nat_m}
    results["teacher"] = {k: v for k, v in teacher_out.items() if not k.endswith("_predictions")}

    # 8. quantitative metrics save before quantization
    results["latency_stage"] = {"status": "pending_quantization"}
    C.sj(RES / "core_results.json", results)
    log("core results saved; starting ONNX export/quantization ...")

    # 9. ONNX export + quantization + CPU latency
    quant_out = {"schema": "engawa-stage10-quantization-v1", "input_shape": [1, 7, C.H, C.W], "models": {}, "runtime_note": "ONNX Runtime CPU single-thread where available; torch CPU fallback otherwise"}
    try:
        import onnx
        dummy = torch.randn(1, 7, C.H, C.W, device=device)
        onnx_fp32 = WEIGHTS / "gameui_net_fp32.onnx"
        torch.onnx.export(model, (dummy,), str(onnx_fp32), input_names=["input"], output_names=["logits_cls", "logit_imp", "logits_aux"],
                          opset_version=17, do_constant_folding=True, dynamo=False)
        quant_out["models"]["fp32"] = {"bytes": onnx_fp32.stat().st_size}
        onnx_fp16 = WEIGHTS / "gameui_net_fp16.onnx"
        try:
            from onnxconverter_common import float16
            m16 = onnx.load(str(onnx_fp32)); m16 = float16.convert_float_to_float16(m16, keep_io_types=True, disable_shape_infer=True)
            onnx.save(m16, str(onnx_fp16)); quant_out["models"]["fp16"] = {"bytes": onnx_fp16.stat().st_size}
        except Exception as e:
            quant_out["models"]["fp16"] = {"error": repr(e)[:250]}
        try:
            import onnxruntime as ort
        except Exception as missing_ort:
            ort = None; quant_out["onnxruntime_error"] = repr(missing_ort)[:200]
        onnx_dyn = WEIGHTS / "gameui_net_dyn_int8.onnx"; onnx_static = WEIGHTS / "gameui_net_static_int8.onnx"
        test_pairs = [(ci, t) for ci in range(len(unknown_clips)) for t in range(unknown_clips.shape[1])][:2000]
        X_test = input_tensor_batch(unknown_clips, test_pairs).numpy()[:256]
        if ort is not None:
            from onnxruntime.quantization import quantize_dynamic, quantize_static, QuantFormat, QuantType, CalibrationDataReader
            sess = ort.InferenceSession(str(onnx_fp32), providers=["CPUExecutionProvider"])
            x_np = dummy.cpu().numpy(); ort_out = sess.run(None, {"input": x_np}); torch_out = [t.detach().cpu().numpy() for t in model(dummy)]
            quant_out["models"]["fp32"]["parity_max_abs_diff"] = float(max(np.abs(a - b).max() for a, b in zip(ort_out, torch_out)))
            try:
                quantize_dynamic(str(onnx_fp32), str(onnx_dyn), weight_type=QuantType.QUInt8)
                quant_out["models"]["dynamic_int8"] = {"bytes": onnx_dyn.stat().st_size}
            except Exception as e: quant_out["models"]["dynamic_int8"] = {"error": repr(e)[:250]}
            try:
                class Reader(CalibrationDataReader):
                    def __init__(self, samples): self.it = iter([{"input": s} for s in samples])
                    def get_next(self):
                        try: return next(self.it)
                        except StopIteration: return None
                    def rewind(self): pass
                rngc = np.random.RandomState(55); idxs = rngc.choice(len(train_clips), 48, replace=False)
                samples = [input_tensor_batch(train_clips, [(int(ci), C.ONSET)]).numpy() for ci in idxs]
                quantize_static(str(onnx_fp32), str(onnx_static), Reader(samples), quant_format=QuantFormat.QDQ,
                                activation_type=QuantType.QUInt8, weight_type=QuantType.QUInt8, per_channel=True)
                quant_out["models"]["static_int8"] = {"bytes": onnx_static.stat().st_size}
            except Exception as e: quant_out["models"]["static_int8"] = {"error": repr(e)[:300]}
            so = ort.SessionOptions(); so.intra_op_num_threads = 1; so.inter_op_num_threads = 1
            with torch.no_grad(): tc, ti, _ = model(torch.from_numpy(X_test).to(device)); tc = tc.cpu().numpy(); ti = ti.cpu().numpy()
            for name, path in [("fp32", onnx_fp32), ("fp16", onnx_fp16), ("dynamic_int8", onnx_dyn), ("static_int8", onnx_static)]:
                if not path.exists() or not isinstance(quant_out["models"].get(name), dict) or "error" in quant_out["models"].get(name, {}): continue
                try:
                    sess = ort.InferenceSession(str(path), sess_options=so, providers=["CPUExecutionProvider"])
                    for _ in range(10): sess.run(None, {"input": X_test[:1]})
                    lat = []
                    for i in range(200):
                        t0 = time.perf_counter(); sess.run(None, {"input": X_test[i % len(X_test):i % len(X_test) + 1]}); lat.append((time.perf_counter() - t0) * 1000.0)
                    lat = np.array(lat); outs_all = []; imp_all = []
                    for i in range(0, len(X_test), 64):
                        o = sess.run(None, {"input": X_test[i:i + 64]}); outs_all.append(o[0]); imp_all.append(o[1])
                    cls_o = np.concatenate(outs_all, 0); imp_o = np.concatenate(imp_all, 0)
                    par_cls = float(np.abs(cls_o - tc).max()); par_imp = float(np.abs((imp_o.squeeze(-1) if imp_o.ndim == 2 else imp_o) - ti).max())
                    quant_out["models"][name].update({"cpu_p50_ms": round(float(np.percentile(lat, 50)), 3), "cpu_p95_ms": round(float(np.percentile(lat, 95)), 3),
                                                      "cpu_mean_ms": round(float(lat.mean()), 3), "parity_cls_max_abs_diff": round(par_cls, 5), "parity_imp_max_abs_diff": round(par_imp, 5)})
                    log(f"ORT {name}: p95={quant_out['models'][name]['cpu_p95_ms']}ms parity_cls={par_cls:.5f}")
                except Exception as e:
                    quant_out["models"][name]["latency_error"] = repr(e)[:250]; log(f"ORT {name} error {e!r}")
        # torch CPU latency fallback (single thread; same X_test batch1)
        try:
            torch.set_num_threads(1)
            m_cpu = model.to("cpu").eval(); Xc = torch.from_numpy(X_test[:1])
            with torch.no_grad():
                for _ in range(10): m_cpu(Xc)
                lat = []
                for i in range(100):
                    t0 = time.perf_counter(); m_cpu(Xc); lat.append((time.perf_counter() - t0) * 1000.0)
            quant_out["torch_cpu_p95_ms"] = round(float(np.percentile(lat, 95)), 3); quant_out["torch_cpu_mean_ms"] = round(float(np.mean(lat)), 3)
            model.to(device)
        except Exception as e: quant_out["torch_cpu_error"] = repr(e)[:150]
        # torch GPU latency for reference
        if device == "cuda":
            try:
                x = torch.from_numpy(X_test[:1]).to(device)
                with torch.no_grad():
                    for _ in range(20): model(x)
                    torch.cuda.synchronize(); lat = []
                    for _ in range(200):
                        t0 = time.perf_counter(); model(x); torch.cuda.synchronize(); lat.append((time.perf_counter() - t0) * 1000.0)
                quant_out["gpu_torch_p95_ms"] = round(float(np.percentile(lat, 95)), 3)
            except Exception as e: quant_out["gpu_torch_error"] = repr(e)[:150]
    except Exception as e:
        quant_out["error"] = repr(e)[:500]; log(f"quantization error {e!r}")
    results["quantization"] = quant_out

    # feature extraction latency proxy on CPU for A/B/F (numpy), measured on synthetic frames
    try:
        import cv2
        t0 = time.perf_counter(); n = 0
        for i in range(1, 101):
            frame_feature_row(real_frames[i - 1], real_frames[i], real_texts[i]); n += 1
        results["feature_cpu_ms_per_frame"] = round((time.perf_counter() - t0) * 1000.0 / n, 3)
    except Exception as e: results["feature_cpu_error"] = repr(e)[:200]
    results["elapsed_s"] = round(time.time() - LOG_START, 1)
    C.sj(RES / "core_results.json", results)
    log("CORE_DONE " + json.dumps({"elapsed_s": results["elapsed_s"], "model_params": results.get("model_g", {}).get("params"), "device": device}))

if __name__ == "__main__":
    main()

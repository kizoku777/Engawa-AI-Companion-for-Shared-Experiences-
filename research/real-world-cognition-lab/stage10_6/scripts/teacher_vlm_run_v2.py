"""Stage 10.6 Phase 2: GPU VLM teacher runner with input-mode ablation (A-G), checkpoint/resume, and model failure capture.

Input fixture: fixtures/teacher_windows_v2.npz (meta_json, frames_jpeg[N,4], frame_now_hi_jpeg[N]).
Modes:
  A single current image
  B high-resolution current image
  C 2x2 composite of 4 time frames (oldest -> NOW)
  D 2x2 composite of HUD ROI crops (top 25% + bottom 38% bands) from the 4 frames
  E C + OCR text (automatic)
  F E + prior automatic OCR event list (past only; never labels/future)
  G F + genre + HUD-change context (full integration)
Prompts never include ground-truth labels, game title, or future frames. Teacher outputs are pseudo-labels, NEVER human GT.

Checkpointing: one JSONL per (model_tag, mode) under results/teacher_ckpt/; resume skips completed window_ids.
Run on GPU (Colab A100 preferred):
  python -X utf8 scripts/teacher_vlm_run_v2.py --models Qwen/Qwen3-VL-2B-Instruct,Qwen/Qwen3-VL-4B-Instruct,Qwen/Qwen3-VL-8B-Instruct \
      --modes C,A,B,D,E,F,G --splits final_test,val,synthetic --max-windows 60 --max-seconds 1500
"""
from __future__ import annotations
import argparse, gc, io, json, os, re, sys, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S  # noqa: E402

EVENT_CHOICES = ["victory", "defeat", "damage", "heal", "death", "revive", "warning", "reward", "comeback", "retry",
                 "hud_number_change_proxy", "hp_low", "attack", "enemy_spawn", "boss_spawn", "mission_progress",
                 "repeated_failure", "menu", "loading", "benign_change", "normal_play", "unknown", "none"]
EVENT_SET = set(EVENT_CHOICES)
TILE_W, TILE_H = 480, 270


def get_font():
    try: return ImageFont.truetype("arial.ttf", 13)
    except Exception: return ImageFont.load_default()


def img_from_bytes(b):
    return Image.open(io.BytesIO(bytes(b))).convert("RGB")


def make_composite(images, labels, cols=2, rows=2, tile_w=TILE_W, tile_h=TILE_H):
    canvas = Image.new("RGB", (tile_w * cols, tile_h * rows + 10 * rows), (15, 15, 15)); d = ImageDraw.Draw(canvas); font = get_font()
    for i, im in enumerate(images[:cols * rows]):
        r, c = divmod(i, cols); x = c * tile_w; y = r * (tile_h + 10) + 10
        canvas.paste(im.resize((tile_w, tile_h), Image.BICUBIC), (x, y))
        d.rectangle([x, y, x + 250, y + 16], fill=(0, 0, 0)); d.text((x + 3, y + 1), labels[i], fill=(255, 235, 80), font=font)
    return canvas


def hud_roi(im):
    """Relative HUD ROI: top 25% + bottom 38% bands stacked (no game-specific coordinates)."""
    w, h = im.size; top = im.crop((0, 0, w, int(h * 0.25))); bot = im.crop((0, int(h * 0.62), w, h))
    out = Image.new("RGB", (w, top.height + bot.height)); out.paste(top, (0, 0)); out.paste(bot, (0, top.height)); return out


def build_inputs(mode, meta, frames4, hi_jpeg):
    imgs4 = [img_from_bytes(b) for b in frames4]; times = meta.get("frames_times") or [-4, -2, -1, 0]
    labels = [f"Frame {i+1}/4 t={times[i]:.1f}s" + (" (NOW)" if i == 3 else "") for i in range(4)]
    if mode == "A":
        return [imgs4[3]], "single current screen (NOW; no earlier frames)"
    if mode == "B":
        return [img_from_bytes(hi_jpeg) if hi_jpeg is not None else imgs4[3]], "single current screen at highest available resolution (NOW; no earlier frames)"
    if mode == "C": return [make_composite(imgs4, labels)], "2x2 composite: top-left oldest -> bottom-right NOW"
    if mode == "D":
        rois = [hud_roi(im) for im in imgs4]; return [make_composite(rois, labels)], "2x2 composite of HUD ROI crops (top 25% + bottom 38% bands) per frame"
    if mode in ("E", "F", "G"): return [make_composite(imgs4, labels)], "2x2 composite: top-left oldest -> bottom-right NOW"
    raise ValueError(mode)


def prompt_for(mode, meta, visual_desc):
    ocr = meta.get("ocr_texts") or []
    ocr_s = " | ".join(f"F{i+1}: {(t or '')[:120]}" for i, t in enumerate(ocr)) or "(none/empty)"
    past = meta.get("past_ocr_events") or []
    past_s = "; ".join(f"t{e.get('rel_s')}s {e.get('kind')} cues={e.get('cues')} nums={e.get('nums')}" for e in past[-6:]) or "(none)"
    hud = json.dumps(meta.get("hud_context") or {}, ensure_ascii=False)[:280]
    genre = meta.get("genre", "unknown"); coarse = meta.get("coarse_group")
    ctx_lines = []
    if mode in ("E", "F", "G"): ctx_lines.append(f"- OCR text on frames 1..4 (automatic, noisy, may be empty): {ocr_s}")
    if mode in ("F", "G"): ctx_lines.append(f"- Prior automatic OCR events in previous 60 s (oldest -> newest; no labels): {past_s}")
    if mode == "G":
        ctx_lines.append(f"- genre (coarse): {genre} ({coarse})")
        ctx_lines.append(f"- HUD-change context (automatic frame features): {hud}")
    ctx = "\n".join(ctx_lines) if ctx_lines else "- (no OCR/context provided in this mode; rely on visual evidence only)"
    choices = ", ".join(f'"{e}"' for e in EVENT_CHOICES)
    return f"""You are a careful game-screen observation assistant for a companion app. You cannot control the game.
Visual input: {visual_desc}. Only frames up to NOW are visible; do not assume future frames.
Use the image evidence first; OCR/context values are noisy automatic aids and may be empty or wrong.

Return ONLY one valid JSON object (no markdown) with EXACTLY these keys:
{{
  "observed_facts": [2-5 short visible facts],
  "current_state": "short visible game state",
  "important_events": [{{"event_type": one of {choices}, "evidence": "short visible evidence", "confidence": 0.0-1.0}}],
  "change_since_previous": "what changed from earlier frames to now (or 'no clear change' / 'not available')",
  "causal_candidates": ["possible cause(s) visible or plausible, mark speculation"],
  "relation_to_past": "relation to prior events if provided/visible, else 'none'",
  "win_loss_evidence": "visible win/loss evidence or 'none visible'",
  "importance": 0.0-1.0,
  "uncertainty": 0.0-1.0,
  "abstain": true/false,
  "unknown": true/false,
  "primary_event_type": one of {choices},
  "is_important": true/false,
  "win_loss": "none" | "win" | "loss" | "uncertain",
  "consult_cloud_llm": true/false
}}
Rules:
- OUTPUT MUST BE COMPACT: observed_facts at most 2 items (<=10 words each); important_events at most 1 item; current_state <=16 words; change_since_previous <=16 words; causal_candidates at most 2 items (<=10 words each); relation_to_past and win_loss_evidence <=16 words. No extra keys, no markdown, no newlines inside strings.
- If only ordinary play with no clear event: primary_event_type="normal_play" (or "none"), is_important=false, important_events=[], importance low.
- Prefer the 10 semantic event types (victory, defeat, damage, heal, death, revive, warning, reward, comeback, retry) when clearly visible; otherwise use an allowed event type or "none".
- Only claim win/loss with visible evidence (banner, final scoreboard, death screen); else win_loss="none" or "uncertain".
- Mark speculation as speculation in causal_candidates/relation_to_past; never present guesses as observed facts.
- Set abstain/unknown true when evidence is too ambiguous.
- consult_cloud_llm=true only when important/uncertain/insufficient evidence.

CONTEXT (automatic; no labels, no future):
{ctx}
"""


def extract_json(text):
    if not isinstance(text, str): return None
    t = re.sub(r"^```(?:json)?\s*", "", text.strip()); t = re.sub(r"\s*```$", "", t)
    try: return json.loads(t)
    except Exception: pass
    start = t.find("{")
    if start < 0: return None
    depth = 0; ins = False; esc = False
    for i in range(start, len(t)):
        ch = t[i]
        if ins:
            if esc: esc = False
            elif ch == "\\": esc = True
            elif ch == '"': ins = False
        else:
            if ch == '"': ins = True
            elif ch == "{": depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    sub = t[start:i + 1]
                    try: return json.loads(sub)
                    except Exception:
                        try: return json.loads(sub.replace("'", '"'))
                        except Exception: return None
    return None


IMPORTANT_TYPES = {"victory", "defeat", "damage", "heal", "death", "revive", "warning", "reward", "comeback", "retry", "hp_low", "attack", "enemy_spawn", "boss_spawn", "mission_progress", "repeated_failure"}


def normalize(parsed):
    if not isinstance(parsed, dict): return {"valid": False, "error": "not_dict"}
    def g(k, d=None): return parsed.get(k, d)
    def b(v, d=False):
        if isinstance(v, bool): return v
        if isinstance(v, str): return v.strip().lower() in ("true", "1", "yes")
        return d
    def f(v, d=0.0):
        try: return float(v)
        except Exception: return d
    primary = str(g("primary_event_type", "none") or "none").strip().lower()
    ies = g("important_events", []) or []
    if not isinstance(ies, list): ies = []
    et = [str(e.get("event_type", "") or "").strip().lower() for e in ies if isinstance(e, dict)]
    et = [x for x in et if x]
    if primary in ("", "none") and et: primary = et[0]
    imp = g("is_important", None)
    if imp is None: imp = primary in IMPORTANT_TYPES or len(et) > 0
    imp = b(imp)
    wl = str(g("win_loss", "none") or "none").strip().lower()
    if wl not in ("none", "win", "loss", "uncertain"): wl = "uncertain"
    return {"valid": True, "observed_facts": g("observed_facts", []), "current_state": g("current_state", ""), "important_events": ies, "event_types": et,
            "change_since_previous": g("change_since_previous", ""), "causal_candidates": g("causal_candidates", []), "relation_to_past": g("relation_to_past", ""),
            "win_loss_evidence": g("win_loss_evidence", ""), "importance": f(g("importance", 0.0)), "uncertainty": f(g("uncertainty", 0.5)),
            "abstain": b(g("abstain", False)), "unknown": b(g("unknown", False)), "primary_event_type": primary, "is_important": imp,
            "win_loss": wl, "consult_cloud_llm": b(g("consult_cloud_llm", False)), "keys_present": sorted(parsed.keys())}


def load_model(mid, device, torch, transformers):
    CLS = None
    if "internvl" in mid.lower():
        cands = ["AutoModelForImageTextToText", "AutoModel"]
    else:
        cands = ["Qwen3VLForConditionalGeneration", "Qwen2_5_VLForConditionalGeneration", "AutoModelForImageTextToText"]
    for cname in cands:
        try: CLS = getattr(transformers, cname); break
        except Exception: pass
    if CLS is None: raise RuntimeError("no VLM class")
    import inspect
    proc = transformers.AutoProcessor.from_pretrained(mid, trust_remote_code=True)
    kw = dict(low_cpu_mem_usage=True, trust_remote_code=True)
    if device == "cuda":
        kw["device_map"] = "cuda"
        try: sig = inspect.signature(CLS.from_pretrained); quant_kw = {"torch_dtype": torch.bfloat16} if "torch_dtype" in sig.parameters or "dtype" not in sig.parameters else {"dtype": torch.bfloat16}
        except Exception: quant_kw = {"torch_dtype": torch.bfloat16}
        kw.update(quant_kw)
    else:
        kw["torch_dtype"] = torch.float32
    try:
        model = CLS.from_pretrained(mid, **kw)
    except TypeError:
        kw.pop("torch_dtype", None); kw.pop("dtype", None); kw.update({"dtype": torch.bfloat16} if device == "cuda" else {"dtype": torch.float32})
        model = CLS.from_pretrained(mid, **kw)
    model.eval(); return proc, model


def run_generate(proc, model, images, prompt, device, torch, max_new_tokens=320):
    messages = [{"role": "user", "content": [{"type": "image"} for _ in images] + [{"type": "text", "text": prompt}]}]
    text = proc.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    try:
        inputs = proc(text=[text], images=images, padding=True, return_tensors="pt")
    except Exception:
        inputs = proc(images=images, text=[text], padding=True, return_tensors="pt")
    inputs = {k: (v.to(model.device) if hasattr(v, "to") else v) for k, v in inputs.items()}
    with torch.no_grad():
        out = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
    gen = out[:, inputs["input_ids"].shape[1]:]
    return proc.batch_decode(gen, skip_special_tokens=True)[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="Qwen/Qwen3-VL-2B-Instruct,Qwen/Qwen3-VL-4B-Instruct,Qwen/Qwen3-VL-8B-Instruct")
    ap.add_argument("--windows", default=str(S.FIX / "teacher_windows_v2.npz"))
    ap.add_argument("--modes", default="C"); ap.add_argument("--splits", default="")
    ap.add_argument("--sources", default=""); ap.add_argument("--max-windows", type=int, default=0); ap.add_argument("--max-seconds", type=float, default=0.0)
    ap.add_argument("--max-new-tokens", type=int, default=520); ap.add_argument("--cpu", action="store_true"); ap.add_argument("--tag-suffix", default="")
    ap.add_argument("--ckpt-dir", default=str(S.RES / "teacher_ckpt")); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--ids-file", default="", help="JSON file with list of window_ids or dict containing window_ids")
    ap.add_argument("--ids-name", default="", help="if ids-file is a dict of named subsets, select this key")
    a = ap.parse_args()
    import torch, transformers
    device = "cpu" if a.cpu or not torch.cuda.is_available() else "cuda"
    print(f"[teacher-v2] torch={torch.__version__} transformers={transformers.__version__} device={device} cuda={torch.cuda.is_available()}", flush=True)
    if device == "cuda": print("[teacher-v2] gpu=", torch.cuda.get_device_name(0), flush=True)
    z = np.load(a.windows, allow_pickle=True); metas = json.loads(str(z["meta_json"])); frames = z["frames_jpeg"]; hi = z["frame_now_hi_jpeg"] if "frame_now_hi_jpeg" in z.files else None
    idxs = list(range(len(metas)))
    if a.ids_file:
        raw_ids = json.loads(Path(a.ids_file).read_text(encoding="utf-8"))
        if isinstance(raw_ids, dict) and a.ids_name: raw_ids = raw_ids[a.ids_name]
        wids = raw_ids.get("window_ids") if isinstance(raw_ids, dict) else raw_ids
        wids = set(wids); idxs = [i for i in idxs if metas[i]["window_id"] in wids]
    if a.splits: sp = set(a.splits.split(",")); idxs = [i for i in idxs if metas[i].get("split") in sp]
    if a.sources: sc = set(a.sources.split(",")); idxs = [i for i in idxs if metas[i].get("source") in sc]
    if a.max_windows: idxs = idxs[:a.max_windows]
    print(f"[teacher-v2] windows={len(idxs)} of {len(metas)} modes={a.modes}", flush=True)
    ckdir = Path(a.ckpt_dir); ckdir.mkdir(parents=True, exist_ok=True)
    for mid in [m.strip() for m in a.models.split(",") if m.strip()]:
        tag = re.sub(r"[^A-Za-z0-9_]+", "_", mid.split("/")[-1]) + a.tag_suffix
        try: proc, model = load_model(mid, device, torch, transformers)
        except Exception as e:
            S.sj(S.RES / f"teacher_v2_{tag}_error.json", {"model": mid, "error": repr(e)[:600], "device": device}); print("[teacher-v2] LOAD FAILED", mid, repr(e)[:250], flush=True); continue
        if device == "cuda": torch.cuda.reset_peak_memory_stats()
        for mode in [m.strip() for m in a.modes.split(",") if m.strip()]:
            ckpt = ckdir / f"{tag}_{mode}.jsonl"; done = set(); valid_done = 0
            if ckpt.exists():
                for line in ckpt.read_text(encoding="utf-8").splitlines():
                    try:
                        _r = json.loads(line); done.add(_r["window_id"]); valid_done += int(bool(_r.get("norm", {}).get("valid")))
                    except Exception: pass
            prior_done = len(done)
            todo = [i for i in idxs if metas[i]["window_id"] not in done]
            print(f"[teacher-v2] {tag} mode={mode} todo={len(todo)} done={len(done)}", flush=True)
            t0 = time.time(); lats = []
            with ckpt.open("a", encoding="utf-8") as fh, torch.no_grad():
                for n, wi in enumerate(todo):
                    m = metas[wi]; t_win = time.perf_counter()
                    try:
                        imgs, vdesc = build_inputs(mode, m, frames[wi], hi[wi] if hi is not None else None)
                        prompt = prompt_for(mode, m, vdesc)
                        resp = run_generate(proc, model, imgs, prompt, device, torch, a.max_new_tokens)
                    except Exception as e:
                        resp = ""
                    lat = time.perf_counter() - t_win; lats.append(lat)
                    parsed = extract_json(resp); norm = normalize(parsed) if parsed is not None else {"valid": False, "error": "json_parse_failed"}
                    rec = {"window_id": m["window_id"], "index": int(wi), "model": mid, "mode": mode, "raw": resp[:1800], "parsed": parsed, "norm": norm, "latency_s": round(lat, 3)}
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n"); fh.flush()
                    if norm.get("valid"): valid_done += 1
                    if (n + 1) % 5 == 0 or (n + 1) == len(todo):
                        print(f"[teacher-v2] {tag} {mode} {n+1}/{len(todo)} mean_lat={np.mean(lats):.2f}s json_ok={valid_done / max(1, prior_done + n + 1):.3f} type={norm.get('primary_event_type', 'INVALID')} imp={norm.get('is_important', None) if norm.get('valid') else None}", flush=True)
                    if a.max_seconds and (time.time() - t0) > a.max_seconds:
                        print("[teacher-v2] max-seconds reached; checkpoint saved; stopping this mode", flush=True); break
            # consolidate mode results
            recs = []
            if ckpt.exists():
                for line in ckpt.read_text(encoding="utf-8").splitlines():
                    try: recs.append(json.loads(line))
                    except Exception: pass
            recs.sort(key=lambda r: r.get("index", 0))
            vram_peak = torch.cuda.max_memory_allocated() / 1e9 if device == "cuda" else None
            summary = {"model": mid, "tag": tag, "mode": mode, "device": device, "gpu": (torch.cuda.get_device_name(0) if device == "cuda" else None),
                       "n_records": len(recs), "elapsed_s": round(time.time() - t0, 1), "json_valid_rate": round(float(np.mean([bool(r.get("norm", {}).get("valid")) for r in recs])) if recs else 0.0, 4),
                       "latency_mean_s": round(float(np.mean([r.get("latency_s", 0) for r in recs])) if recs else 0.0, 3),
                       "latency_p95_s": round(float(np.percentile([r.get("latency_s", 0) for r in recs], 95)) if recs else 0.0, 3),
                       "vram_peak_alloc_gb": None if vram_peak is None else round(vram_peak, 3), "ckpt": str(ckpt)}
            S.sj(S.RES / f"teacher_v2_{tag}_{mode}.json", {"summary": summary, "records": recs})
        try: del model
        except Exception: pass
        gc.collect()
        if device == "cuda": torch.cuda.empty_cache()
    print("[teacher-v2] DONE", flush=True)


if __name__ == "__main__":
    main()

"""Stage 10.5 Phase 3: VLM teacher comparison runner (GPU recommended; CPU fallback possible for smoke tests).

Inputs:
  fixtures/teacher_windows.npz  (built by build_teacher_windows.py): meta_json + frames_jpeg[N,4]
Outputs:
  results/teacher_predictions_<model_tag>.json  (per-window raw/parsed output, latency, VRAM)
  results/teacher_run_<model_tag>.json          (summary metrics)

Model IDs (Apache-2.0): Qwen/Qwen3-VL-2B-Instruct, Qwen/Qwen3-VL-4B-Instruct, Qwen/Qwen3-VL-8B-Instruct
No future frames or labels are passed to the model. Teacher outputs are pseudo-labels, never treated as human ground truth.

Run on GPU (Colab):
  pip install -q -U transformers accelerate
  python -X utf8 scripts/teacher_vlm_run.py --models Qwen/Qwen3-VL-2B-Instruct,Qwen/Qwen3-VL-4B-Instruct,Qwen/Qwen3-VL-8B-Instruct
Options: --limit N --max-new-tokens 320 --cpu (force CPU) --tag-suffix
"""
from __future__ import annotations
import argparse, io, json, math, os, re, sys, time, gc
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_5_common as S  # noqa: E402

EVENT_CHOICES = ["victory", "defeat", "damage", "heal", "death", "revive", "warning", "reward", "comeback", "retry",
                 "hp_low", "attack", "enemy_spawn", "boss_spawn", "mission_progress", "repeated_failure", "menu", "loading",
                 "benign_change", "normal_play", "unknown", "none"]
PROMPT_TEMPLATE = """You are a careful game-screen observation assistant for a companion app. You cannot control the game.
You see a 2x2 composite image of 4 frames from one game session, ordered:
top-left = frame 1 (oldest), top-right = frame 2, bottom-left = frame 3, bottom-right = frame 4 (NOW, current screen).
Only these frames up to NOW are visible; do not assume anything about future frames.
Use the image evidence first; OCR text and HUD-change numbers are noisy automatic aids and may be empty or wrong.

Return ONLY one valid JSON object (no markdown fences) with EXACTLY these keys:
{{
  "observed_facts": [2-5 short strings describing what is visibly on screen],
  "current_state": "short description of the current visible game state",
  "important_events": [{{"event_type": one of {choices}, "evidence": "short visible evidence", "confidence": 0.0-1.0}}],
  "change_since_previous": "short description of what changed from earlier frames to now (or 'no clear change')",
  "win_loss_evidence": "visible evidence for win/loss, or 'none visible'",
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
- If the sequence shows only ordinary play with no clear game event, set primary_event_type="normal_play" (or "none"), is_important=false, important_events=[], importance low.
- If one of the 10 semantic events (victory, defeat, damage, heal, death, revive, warning, reward, comeback, retry) is clearly visible, use that event_type as primary_event_type.
- Only claim win/loss when there is visible evidence (victory/defeat banner, final scoreboard, death screen, etc.); otherwise win_loss="none" or "uncertain" and explain in win_loss_evidence.
- Set abstain/unknown true when visual/OCR evidence is too ambiguous to identify the event.
- consult_cloud_llm=true only if important, uncertain, or evidence is insufficient.

CONTEXT (automatic, may be empty/noisy):
- genre: {genre}
- OCR texts from frame 1..4 (oldest to now): {ocr}
- HUD-change scores (frame-delta): {hud}
"""


def make_composite(frames_jpeg, times, tile_w=480, tile_h=270):
    canvas = Image.new("RGB", (tile_w * 2, tile_h * 2 + 20), (15, 15, 15))
    d = ImageDraw.Draw(canvas)
    try: font = ImageFont.truetype("arial.ttf", 13)
    except Exception: font = ImageFont.load_default()
    for i, jb in enumerate(frames_jpeg[:4]):
        im = Image.open(io.BytesIO(jb)).convert("RGB").resize((tile_w, tile_h), Image.BICUBIC)
        r, c = divmod(i, 2); x = c * tile_w; y = r * (tile_h + 10) + 10
        canvas.paste(im, (x, y))
        label = f"Frame {i+1}/4  t={times[i]:.1f}s" + ("  (NOW)" if i == 3 else "")
        d.rectangle([x, y, x + 230, y + 16], fill=(0, 0, 0))
        d.text((x + 3, y + 1), label, fill=(255, 235, 80), font=font)
    return canvas


def extract_json(text):
    if not isinstance(text, str): return None
    t = text.strip()
    # strip markdown fences
    t = re.sub(r"^```(?:json)?\s*", "", t); t = re.sub(r"\s*```$", "", t)
    try: return json.loads(t)
    except Exception: pass
    # first balanced object
    start = t.find("{")
    if start < 0: return None
    depth = 0; in_str = False; esc = False
    for i in range(start, len(t)):
        ch = t[i]
        if in_str:
            if esc: esc = False
            elif ch == "\\": esc = True
            elif ch == '"': in_str = False
        else:
            if ch == '"': in_str = True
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


def normalize_prediction(parsed):
    """Returns flat normalized dict from teacher JSON; handles minor key/type variations."""
    if not isinstance(parsed, dict): return {"valid": False, "error": "not_dict"}
    def getf(k, default=None):
        v = parsed.get(k, default)
        try:
            if isinstance(v, str) and v.strip().lower() in ("true", "false"): return v.strip().lower() == "true"
            if k in ("importance", "uncertainty") and v is not None: return float(v)
        except Exception: return default
        return v
    primary = str(getf("primary_event_type", "none") or "none").strip().lower()
    # derive primary from important_events if missing/none but events listed
    ies = getf("important_events", []) or []
    if not isinstance(ies, list): ies = []
    ev_types = []
    for e in ies:
        if isinstance(e, dict):
            et = str(e.get("event_type", "") or "").strip().lower()
            if et: ev_types.append(et)
    if primary in ("none", "") and ev_types: primary = ev_types[0]
    imp = getf("is_important", None)
    important_set = {"victory", "defeat", "damage", "heal", "death", "revive", "warning", "reward", "comeback", "retry", "hp_low", "attack", "enemy_spawn", "boss_spawn", "mission_progress", "repeated_failure"}
    if imp is None: imp = primary in important_set or len(ev_types) > 0
    if not isinstance(imp, bool): imp = str(imp).strip().lower() in ("true", "1", "yes")
    abstain = getf("abstain", False); unknown = getf("unknown", False)
    abstain = bool(abstain) if isinstance(abstain, bool) else str(abstain).strip().lower() in ("true", "1", "yes")
    unknown = bool(unknown) if isinstance(unknown, bool) else str(unknown).strip().lower() in ("true", "1", "yes")
    wl = str(getf("win_loss", "none") or "none").strip().lower()
    if wl not in ("none", "win", "loss", "uncertain"): wl = "uncertain"
    confs = []
    for e in ies:
        if isinstance(e, dict):
            try: confs.append(float(e.get("confidence", 0.5)))
            except Exception: pass
    return {"valid": True, "observed_facts": getf("observed_facts", []), "current_state": getf("current_state", ""),
            "important_events": ies, "event_types": ev_types, "change_since_previous": getf("change_since_previous", ""),
            "win_loss_evidence": getf("win_loss_evidence", ""), "importance": getf("importance", 0.0), "uncertainty": getf("uncertainty", 0.5),
            "abstain": abstain, "unknown": unknown, "primary_event_type": primary, "is_important": bool(imp),
            "win_loss": wl, "consult_cloud_llm": bool(getf("consult_cloud_llm", False)), "mean_event_confidence": (float(np.mean(confs)) if confs else None),
            "keys_present": sorted(parsed.keys())}


def build_prompt(meta):
    ocr = meta.get("ocr_texts") or []
    ocr_s = " | ".join(f"F{i+1}: {(t or '')[:120]}" for i, t in enumerate(ocr)) or "(none/empty)"
    hud = meta.get("hud_context") or {}
    hud_s = json.dumps(hud, ensure_ascii=False)[:260]
    genre = meta.get("genre", "unknown")
    if meta.get("coarse_group"): genre = f"{genre} (coarse: {meta['coarse_group']})"
    choices = ", ".join(f'"{e}"' for e in EVENT_CHOICES)
    return PROMPT_TEMPLATE.format(choices=choices, genre=genre, ocr=ocr_s, hud=hud_s)


def evaluate_predictions(records):
    """Generic summaries by subset; exact detailed scoring is done in score_teacher.py."""
    out = {"n": len(records), "json_valid_rate": None, "latency_mean_s": None, "latency_p95_s": None}
    valids = [r for r in records if r.get("norm", {}).get("valid")]
    out["json_valid_rate"] = round(len(valids) / max(1, len(records)), 4)
    lats = [r["latency_s"] for r in records if r.get("latency_s") is not None]
    if lats:
        out["latency_mean_s"] = round(float(np.mean(lats)), 3); out["latency_p95_s"] = round(float(np.percentile(lats, 95)), 3)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="Qwen/Qwen3-VL-2B-Instruct,Qwen/Qwen3-VL-4B-Instruct,Qwen/Qwen3-VL-8B-Instruct")
    ap.add_argument("--windows", default=str(S.FIX / "teacher_windows.npz"))
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--max-new-tokens", type=int, default=320)
    ap.add_argument("--cpu", action="store_true"); ap.add_argument("--tag-suffix", default="")
    ap.add_argument("--max-seconds", type=float, default=0.0)
    ap.add_argument("--only-ids", default="")
    a = ap.parse_args()
    import torch
    device = "cpu" if a.cpu or not torch.cuda.is_available() else "cuda"
    print(f"[teacher] torch={torch.__version__} device={device} cuda={torch.cuda.is_available()}", flush=True)
    if device == "cuda": print("[teacher] gpu=", torch.cuda.get_device_name(0), flush=True)
    z = np.load(a.windows, allow_pickle=True)
    metas = json.loads(str(z["meta_json"])); frames = z["frames_jpeg"]
    if a.only_ids:
        ids = set(a.only_ids.split(",")); idxs = [i for i, m in enumerate(metas) if m["window_id"] in ids]
    else:
        idxs = list(range(len(metas)))
    if a.limit: idxs = idxs[:a.limit]
    print(f"[teacher] windows={len(idxs)} of {len(metas)}", flush=True)
    import transformers
    print("[teacher] transformers", transformers.__version__, flush=True)
    from transformers import AutoProcessor
    CLS = None
    for cname in ["Qwen3VLForConditionalGeneration", "Qwen2_5_VLForConditionalGeneration", "AutoModelForImageTextToText"]:
        try: CLS = getattr(transformers, cname); break
        except Exception: pass
    if CLS is None: raise RuntimeError("No Qwen-VL model class in transformers")
    model_ids = [m.strip() for m in a.models.split(",") if m.strip()]
    for mid in model_ids:
        tag = mid.split("/")[-1].replace("-Instruct", "").replace(".", "_") + a.tag_suffix
        out_pred = S.RES / f"teacher_predictions_{tag}.json"; out_sum = S.RES / f"teacher_run_{tag}.json"
        if out_pred.exists() and not a.tag_suffix and a.limit == 0 and not a.only_ids:
            pass  # allow overwrite; no skip to keep simple
        t_load = time.time()
        try:
            proc = AutoProcessor.from_pretrained(mid)
            kw = {"device_map": ("cuda" if device == "cuda" else None)} if device == "cuda" else {}
            if device == "cuda":
                try:
                    model = CLS.from_pretrained(mid, torch_dtype=torch.bfloat16, low_cpu_mem_usage=True, attn_implementation="sdpa", **kw)
                except TypeError:
                    model = CLS.from_pretrained(mid, dtype=torch.bfloat16, low_cpu_mem_usage=True, **kw)
            else:
                model = CLS.from_pretrained(mid, torch_dtype=torch.float32, low_cpu_mem_usage=True)
            model.eval(); load_s = round(time.time() - t_load, 2)
            if device == "cuda":
                torch.cuda.reset_peak_memory_stats(); vram_alloc_load = torch.cuda.memory_allocated() / 1e9
            else: vram_alloc_load = None
            records = []; t_start = time.time(); errors = 0
            for n, wi in enumerate(idxs):
                m = metas[wi]; times = m.get("frames_times") or [-3.0, -2.0, -1.0, 0.0]
                comp = make_composite(frames[wi], times)
                prompt = build_prompt(m)
                messages = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt}]}]
                t0 = time.perf_counter()
                try:
                    text = proc.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
                    try:
                        inputs = proc(text=[text], images=[comp], padding=True, return_tensors="pt")
                    except Exception:
                        inputs = proc(images=[comp], text=[text], padding=True, return_tensors="pt")
                    inputs = {k: (v.to(model.device) if hasattr(v, "to") else v) for k, v in inputs.items()}
                    with torch.no_grad():
                        out = model.generate(**inputs, max_new_tokens=a.max_new_tokens, do_sample=False)
                    gen = out[:, inputs["input_ids"].shape[1]:]
                    resp = proc.batch_decode(gen, skip_special_tokens=True)[0]
                except Exception as e:
                    resp = ""; errors += 1
                    if errors <= 3: print(f"[teacher] error {mid} win {m.get('window_id')}: {e!r}", flush=True)
                lat = time.perf_counter() - t0
                parsed = extract_json(resp)
                norm = normalize_prediction(parsed) if parsed is not None else {"valid": False, "error": "json_parse_failed"}
                records.append({"window_id": m.get("window_id"), "index": int(wi), "model": mid, "raw": resp[:1600], "parsed": parsed, "norm": norm,
                                "latency_s": round(lat, 3), "frames_times": times})
                if (n + 1) % 10 == 0 or (n + 1) == len(idxs):
                    print(f"[teacher] {tag} {n+1}/{len(idxs)} mean_lat={np.mean([r['latency_s'] for r in records]):.2f}s json_ok={np.mean([r['norm'].get('valid', False) for r in records]):.2f}", flush=True)
                if a.max_seconds and (time.time() - t_start) > a.max_seconds:
                    print("[teacher] max-seconds reached; stopping early", flush=True); break
            vram_peak = torch.cuda.max_memory_allocated() / 1e9 if device == "cuda" else None
            vram_reserved = torch.cuda.max_memory_reserved() / 1e9 if device == "cuda" else None
            summary = {"model": mid, "tag": tag, "device": device, "gpu": (torch.cuda.get_device_name(0) if device == "cuda" else None),
                       "load_s": load_s, "vram_load_gb": None if vram_alloc_load is None else round(vram_alloc_load, 3),
                       "vram_peak_alloc_gb": None if vram_peak is None else round(vram_peak, 3),
                       "vram_peak_reserved_gb": None if vram_reserved is None else round(vram_reserved, 3),
                       "n_windows": len(records), "errors": errors, "elapsed_s": round(time.time() - t_start, 1), **evaluate_predictions(records),
                       "prompt_sha256_note": "single composite 2x2 image + genre + OCR + HUD context; no labels/future"}
            out_pred.write_text(json.dumps({"summary": summary, "records": records}, ensure_ascii=False, indent=1), encoding="utf-8")
            out_sum.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
            print("[teacher] DONE", tag, summary, flush=True)
        except Exception as e:
            err = {"model": mid, "error": repr(e)[:500], "device": device}
            (S.RES / f"teacher_run_{tag}_error.json").write_text(json.dumps(err, indent=2), encoding="utf-8")
            print("[teacher] MODEL FAILED", mid, repr(e)[:300], flush=True)
        finally:
            try: del model
            except Exception: pass
            gc.collect()
            if device == "cuda": torch.cuda.empty_cache()


if __name__ == "__main__":
    main()

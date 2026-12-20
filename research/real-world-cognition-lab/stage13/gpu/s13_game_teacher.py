#!/usr/bin/env python3
"""Stage 13 game-understanding VLM teacher runner (Colab GPU; CPU possible only for smoke).

Usage (on Colab, files under /content/s13):
  python /content/s13/gpu/s13_game_teacher.py --root /content/s13 \
      --models "Qwen/Qwen3-VL-2B-Instruct,Qwen/Qwen3-VL-4B-Instruct,Qwen/Qwen3-VL-8B-Instruct" \
      --out /content/s13/out/game_teacher

- Windows come from fixtures/game_windows_v13.npz (4 frames per window; no future frames, labels never passed).
- One 2x2 composite image + text context (genre, noisy OCR, noisy HUD-change numbers) per window.
- Deterministic greedy decoding. Append-only JSONL per model so runs are resumable; summary JSON at end.
- Teacher outputs are pseudo-labels, NEVER human ground truth.
"""
from __future__ import annotations

import argparse
import gc
import io
import json
import os
import re
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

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

PROMPT_NO_CONTEXT = """You are a careful game-screen observation assistant for a companion app. You cannot control the game.
You see a 2x2 composite image of 4 frames from one game session, ordered:
top-left = frame 1 (oldest), top-right = frame 2, bottom-left = frame 3, bottom-right = frame 4 (NOW, current screen).
Only these frames up to NOW are visible; do not assume anything about future frames.
Use only the visible image evidence.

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
- Only claim win/loss when there is visible evidence; otherwise win_loss="none" or "uncertain".
- Set abstain/unknown true when image evidence is too ambiguous to identify the event.
- consult_cloud_llm=true only if important, uncertain, or evidence is insufficient.
"""


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def make_composite(frames_jpeg, times, tile_w=480, tile_h=270):
    canvas = Image.new("RGB", (tile_w * 2, tile_h * 2 + 20), (15, 15, 15))
    d = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("arial.ttf", 13)
    except Exception:
        font = ImageFont.load_default()
    for i, jb in enumerate(frames_jpeg[:4]):
        im = Image.open(io.BytesIO(jb)).convert("RGB").resize((tile_w, tile_h), Image.BICUBIC)
        r, c = divmod(i, 2)
        x = c * tile_w
        y = r * (tile_h + 10) + 10
        canvas.paste(im, (x, y))
        label = f"Frame {i+1}/4  t={times[i]:.1f}s" + ("  (NOW)" if i == 3 else "")
        d.rectangle([x, y, x + 230, y + 16], fill=(0, 0, 0))
        d.text((x + 3, y + 1), label, fill=(255, 235, 80), font=font)
    return canvas


def extract_json(text):
    if not isinstance(text, str):
        return None
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    try:
        return json.loads(t)
    except Exception:
        pass
    start = t.find("{")
    if start < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(t)):
        ch = t[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    sub = t[start:i + 1]
                    try:
                        return json.loads(sub)
                    except Exception:
                        try:
                            return json.loads(sub.replace("'", '"'))
                        except Exception:
                            return None
    return None


def normalize_prediction(parsed):
    if not isinstance(parsed, dict):
        return {"valid": False, "error": "not_dict"}
    def getf(k, default=None):
        v = parsed.get(k, default)
        try:
            if isinstance(v, str) and v.strip().lower() in ("true", "false"):
                return v.strip().lower() == "true"
            if k in ("importance", "uncertainty") and v is not None:
                return float(v)
        except Exception:
            return default
        return v
    primary = str(getf("primary_event_type", "none") or "none").strip().lower()
    ies = getf("important_events", []) or []
    if not isinstance(ies, list):
        ies = []
    ev_types = []
    for e in ies:
        if isinstance(e, dict):
            et = str(e.get("event_type", "") or "").strip().lower()
            if et:
                ev_types.append(et)
    if primary in ("none", "") and ev_types:
        primary = ev_types[0]
    imp = getf("is_important", None)
    important_set = {"victory", "defeat", "damage", "heal", "death", "revive", "warning", "reward", "comeback", "retry",
                     "hp_low", "attack", "enemy_spawn", "boss_spawn", "mission_progress", "repeated_failure"}
    if imp is None:
        imp = primary in important_set or len(ev_types) > 0
    if not isinstance(imp, bool):
        imp = str(imp).strip().lower() in ("true", "1", "yes")
    def as_bool(v):
        return v if isinstance(v, bool) else str(v).strip().lower() in ("true", "1", "yes")
    abstain = as_bool(getf("abstain", False))
    unknown = as_bool(getf("unknown", False))
    wl = str(getf("win_loss", "none") or "none").strip().lower()
    if wl not in ("win", "loss", "none", "uncertain"):
        wl = "uncertain"
    confs = []
    for e in ies:
        if isinstance(e, dict):
            try:
                confs.append(float(e.get("confidence", 0.5)))
            except Exception:
                pass
    try:
        importance = float(getf("importance", 0.0) or 0.0)
    except Exception:
        importance = 0.0
    try:
        uncertainty = float(getf("uncertainty", 0.5) or 0.5)
    except Exception:
        uncertainty = 0.5
    return {"valid": True, "observed_facts": getf("observed_facts", []), "current_state": getf("current_state", ""),
            "important_events": ies, "event_types": ev_types, "change_since_previous": getf("change_since_previous", ""),
            "win_loss_evidence": getf("win_loss_evidence", ""), "importance": importance, "uncertainty": uncertainty,
            "abstain": abstain, "unknown": unknown, "primary_event_type": primary, "is_important": bool(imp),
            "win_loss": wl, "consult_cloud_llm": as_bool(getf("consult_cloud_llm", False)),
            "mean_event_confidence": (float(np.mean(confs)) if confs else None), "keys_present": sorted(parsed.keys())}


def build_prompt(meta, mode="full"):
    choices = ", ".join(f'"{e}"' for e in EVENT_CHOICES)
    genre = meta.get("genre") or "unknown"
    ocr = meta.get("ocr_texts") or []
    ocr_s = " | ".join(f"F{i+1}: {(t or '')[:120]}" for i, t in enumerate(ocr)) or "(none/empty)"
    hud = meta.get("hud_context") or {}
    hud_s = json.dumps(hud, ensure_ascii=False)[:260]
    if mode == "no_context":
        return PROMPT_NO_CONTEXT.format(choices=choices)
    return PROMPT_TEMPLATE.format(choices=choices, genre=genre, ocr=ocr_s, hud=hud_s)


def tag_for(repo):
    t = repo.split("/")[-1].replace("-Instruct", "").replace(".", "_")
    return t


def get_model_class(transformers):
    for cname in ["Qwen3VLForConditionalGeneration", "Qwen2_5_VLForConditionalGeneration", "AutoModelForImageTextToText"]:
        try:
            return getattr(transformers, cname)
        except Exception:
            continue
    return None


def priority_key(m):
    src = m.get("source", "")
    order = {"semantic_event": 0, "semantic_negative": 1, "candidate_unlabeled": 2, "synthetic_onset": 3, "natural_proxy": 4}
    return (order.get(src, 5),)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/content/s13")
    ap.add_argument("--windows", default="fixtures/game_windows_v13.npz")
    ap.add_argument("--out", default="out/game_teacher")
    ap.add_argument("--models", default="Qwen/Qwen3-VL-2B-Instruct")
    ap.add_argument("--max-new-tokens", type=int, default=300)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--mode", default="full", choices=["full", "no_context"])
    ap.add_argument("--order", default="priority", choices=["priority", "fixture"])
    ap.add_argument("--only-sources", default="")
    ap.add_argument("--only-splits", default="")
    ap.add_argument("--max-seconds", type=float, default=0.0)
    ap.add_argument("--time-budget-s", type=float, default=0.0, help="stop starting new windows after this many seconds for the whole run")
    a = ap.parse_args()
    root = Path(a.root)
    out_dir = root / a.out if not os.path.isabs(a.out) else Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    win_path = Path(a.windows) if os.path.isabs(a.windows) else root / a.windows

    import torch
    import transformers
    device = "cuda" if torch.cuda.is_available() else "cpu"
    gpu_name = torch.cuda.get_device_name(0) if device == "cuda" else "cpu"
    log(f"torch={torch.__version__} transformers={transformers.__version__} device={device} gpu={gpu_name}")
    if device == "cuda":
        p = torch.cuda.get_device_properties(0)
        log(f"vram_total_gb={p.total_memory / 1024**3:.2f}")
    env = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "torch": torch.__version__,
           "transformers": transformers.__version__, "device": device, "gpu": gpu_name,
           "cuda": torch.version.cuda, "python": sys.version.split()[0]}
    (out_dir / f"env_{a.mode}.json").write_text(json.dumps(env, indent=2), encoding="utf-8")

    z = np.load(win_path, allow_pickle=True)
    metas = json.loads(str(z["meta_json"]))
    frames = z["frames_jpeg"]
    idxs = list(range(len(metas)))
    if a.only_sources:
        srcs = set(a.only_sources.split(","))
        idxs = [i for i in idxs if metas[i].get("source") in srcs]
    if a.only_splits:
        sps = set(a.only_splits.split(","))
        idxs = [i for i in idxs if metas[i].get("split") in sps]
    if a.order == "priority":
        idxs = sorted(idxs, key=lambda i: (priority_key(metas[i]), i))
    if a.limit:
        idxs = idxs[:a.limit]
    log(f"windows={len(idxs)} of {len(metas)} mode={a.mode} order={a.order}")

    from transformers import AutoProcessor
    CLS = get_model_class(transformers)
    if CLS is None:
        log("ERROR: no Qwen3-VL/Qwen2.5-VL class in installed transformers; upgrade transformers first")
        return 2
    run_t0 = time.time()
    for repo in [m.strip() for m in a.models.split(",") if m.strip()]:
        tag = tag_for(repo) + ("_nocontext" if a.mode == "no_context" else "")
        pred_path = out_dir / f"pred_{tag}.jsonl"
        sum_path = out_dir / f"run_{tag}.json"
        done = {}
        if pred_path.exists():
            for line in pred_path.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(line)
                    done[r["window_id"]] = r
                except Exception:
                    pass
        todo = [wi for wi in idxs if metas[wi]["window_id"] not in done]
        log(f"MODEL {repo} tag={tag} done={len(done)} todo={len(todo)}")
        if not todo:
            continue
        if a.time_budget_s and (time.time() - run_t0) > a.time_budget_s:
            log("time budget reached before loading model; stop")
            break
        t_load = time.time()
        model = None
        try:
            proc = AutoProcessor.from_pretrained(repo, trust_remote_code=False)
            kw = {"device_map": "cuda"} if device == "cuda" else {}
            try:
                model = CLS.from_pretrained(repo, torch_dtype=torch.bfloat16 if device == "cuda" else torch.float32,
                                            low_cpu_mem_usage=True, attn_implementation="sdpa", **kw)
            except TypeError:
                model = CLS.from_pretrained(repo, dtype=torch.bfloat16 if device == "cuda" else torch.float32,
                                            low_cpu_mem_usage=True, **kw)
            model.eval()
            load_s = round(time.time() - t_load, 1)
            if device == "cuda":
                torch.cuda.reset_peak_memory_stats()
            log(f"loaded {tag} in {load_s}s")
            errors = 0
            records = list(done.values())
            t_start = time.time()
            for n, wi in enumerate(todo):
                if a.max_seconds and (time.time() - t_start) > a.max_seconds:
                    log("max-seconds reached; stopping model early")
                    break
                if a.time_budget_s and (time.time() - run_t0) > a.time_budget_s:
                    log("time budget reached; stopping model early")
                    break
                m = metas[wi]
                times = m.get("frames_times") or [-3.0, -2.0, -1.0, 0.0]
                try:
                    comp = make_composite(frames[wi], times)
                    prompt = build_prompt(m, a.mode)
                    messages = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt}]}]
                    text = proc.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
                    try:
                        inputs = proc(text=[text], images=[comp], padding=True, return_tensors="pt")
                    except Exception:
                        inputs = proc(images=[comp], text=[text], padding=True, return_tensors="pt")
                    inputs = {k: (v.to(model.device) if hasattr(v, "to") else v) for k, v in inputs.items()}
                    t0 = time.perf_counter()
                    with torch.no_grad():
                        out = model.generate(**inputs, max_new_tokens=a.max_new_tokens, do_sample=False)
                    gen = out[:, inputs["input_ids"].shape[1]:]
                    resp = proc.batch_decode(gen, skip_special_tokens=True)[0]
                    lat = time.perf_counter() - t0
                    parsed = extract_json(resp)
                    norm = normalize_prediction(parsed) if parsed is not None else {"valid": False, "error": "json_parse_failed"}
                    rec = {"window_id": m["window_id"], "index": int(wi), "model": repo, "source": m.get("source"),
                           "split": m.get("split"), "t_s": m.get("t_s"), "raw": resp[:2000], "parsed": parsed,
                           "norm": norm, "latency_s": round(lat, 3), "frames_times": times, "mode": a.mode}
                except Exception as e:
                    errors += 1
                    rec = {"window_id": m["window_id"], "index": int(wi), "model": repo, "source": m.get("source"),
                           "split": m.get("split"), "t_s": m.get("t_s"), "raw": "", "parsed": None,
                           "norm": {"valid": False, "error": repr(e)[:200]}, "latency_s": None, "mode": a.mode}
                    if errors <= 3:
                        log(f"error {tag} win {m.get('window_id')}: {repr(e)[:200]}")
                with open(pred_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                records.append(rec)
                if (n + 1) % 20 == 0 or (n + 1) == len(todo):
                    lats = [r["latency_s"] for r in records if r.get("latency_s")]
                    ok = np.mean([1 if (r.get("norm") or {}).get("valid") else 0 for r in records])
                    log(f"{tag} {n + 1}/{len(todo)} total={len(records)} mean_lat={np.mean(lats):.2f}s json_ok={ok:.2f} errors={errors}")
            peak = torch.cuda.max_memory_allocated() / 1024**3 if device == "cuda" else None
            lats = [r["latency_s"] for r in records if r.get("latency_s")]
            summary = {"model": repo, "tag": tag, "mode": a.mode, "device": device, "gpu": gpu_name, "load_s": load_s,
                       "vram_peak_gb": None if peak is None else round(peak, 3), "n_records": len(records),
                       "n_new_this_run": len(records) - len(done), "errors": errors,
                       "elapsed_s": round(time.time() - t_start, 1),
                       "json_valid_rate": round(float(np.mean([1 if (r.get("norm") or {}).get("valid") else 0 for r in records])), 4) if records else None,
                       "latency_mean_s": round(float(np.mean(lats)), 3) if lats else None,
                       "latency_p95_s": round(float(np.percentile(lats, 95)), 3) if lats else None,
                       "prompt_sha256_note": "2x2 composite image + optional OCR/HUD context; no labels/future"}
            sum_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
            log("DONE " + json.dumps(summary, ensure_ascii=False))
        except Exception as e:
            log(f"MODEL_FAILED {tag}: {repr(e)[:400]}")
            (out_dir / f"run_{tag}_error.json").write_text(json.dumps({"model": repo, "error": repr(e)[:600], "gpu": gpu_name}, indent=2), encoding="utf-8")
        finally:
            try:
                del model
            except Exception:
                pass
            gc.collect()
            if device == "cuda":
                torch.cuda.empty_cache()
    log("ALL_DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

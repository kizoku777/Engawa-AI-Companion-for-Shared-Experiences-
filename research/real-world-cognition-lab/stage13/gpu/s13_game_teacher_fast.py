#!/usr/bin/env python3
"""Stage 13 fast game teacher runner (T4-friendly): fp16, concise JSON prompt (same keys as Stage10.5 scorer), batched.

Usage:
  python s13_game_teacher_fast.py --root /content/s13 --models "Qwen/Qwen3-VL-2B-Instruct" \
      --out out/game_teacher_fast --dtype float16 --batch-size 4 --max-new-tokens 200 --order priority
Resumes by window_id from <out>/pred_<tag>.jsonl. Appends one JSON line per window. No paid API.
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
import torch
from PIL import Image, ImageDraw, ImageFont

EVENT_CHOICES = ["victory", "defeat", "damage", "heal", "death", "revive", "warning", "reward", "comeback", "retry",
                 "hp_low", "attack", "enemy_spawn", "boss_spawn", "mission_progress", "repeated_failure", "menu", "loading",
                 "benign_change", "normal_play", "unknown", "none"]

PROMPT_CONCISE = """You are a careful game-screen observation assistant for a companion app. You cannot control the game.
You see a 2x2 composite image of 4 frames from one game session, ordered:
top-left = frame 1 (oldest), top-right = frame 2, bottom-left = frame 3, bottom-right = frame 4 (NOW, current screen).
Only these frames up to NOW are visible; do not assume anything about future frames. Use image evidence first; OCR and HUD-change numbers are noisy automatic aids (may be empty or wrong).

Return ONLY one valid COMPACT JSON object (no markdown fences, no extra text) with EXACTLY these keys:
{{"observed_facts":["...","..."],"current_state":"...","important_events":[{{"event_type":"...","evidence":"...","confidence":0.0}}],"change_since_previous":"...","win_loss_evidence":"...","importance":0.0,"uncertainty":0.5,"abstain":false,"unknown":false,"primary_event_type":"...","is_important":false,"win_loss":"none","consult_cloud_llm":false}}

Be extremely concise (whole JSON under 150 tokens):
- observed_facts: at most 2 items, each <= 8 words.
- current_state: <= 10 words. change_since_previous: <= 8 words ("no clear change" if none).
- important_events: [] or at most 1 item, evidence <= 8 words, confidence 0.0-1.0.
- win_loss_evidence: <= 8 words ("none visible" if none).
Rules:
- event_type / primary_event_type must be one of: {choices}.
- If only ordinary play with no clear visible event: primary_event_type="normal_play" (or "none"), is_important=false, important_events=[], importance low.
- Use one of the 10 semantic events (victory, defeat, damage, heal, death, revive, warning, reward, comeback, retry) as primary_event_type only when clearly visible.
- win_loss: "win" or "loss" only with visible evidence (banner/scoreboard/etc.); otherwise "none" or "uncertain".
- abstain/unknown true only when visual evidence is too ambiguous.
- consult_cloud_llm=true only if important/uncertain.
CONTEXT (automatic, may be noisy): genre={genre}; OCR(frame1..4)={ocr}; HUD={hud}"""


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def make_composite(frames_jpeg, times, tile_w=384, tile_h=216):
    canvas = Image.new("RGB", (tile_w * 2, tile_h * 2 + 18), (15, 15, 15))
    d = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("arial.ttf", 12)
    except Exception:
        font = ImageFont.load_default()
    for i, jb in enumerate(frames_jpeg[:4]):
        im = Image.open(io.BytesIO(jb)).convert("RGB").resize((tile_w, tile_h), Image.BICUBIC)
        r, c = divmod(i, 2)
        x = c * tile_w
        y = r * (tile_h + 9) + 9
        canvas.paste(im, (x, y))
        label = f"F{i+1} t={times[i]:.1f}s" + (" NOW" if i == 3 else "")
        d.rectangle([x, y, x + 130, y + 15], fill=(0, 0, 0))
        d.text((x + 3, y + 1), label, fill=(255, 235, 80), font=font)
    return canvas


def build_prompt(meta):
    choices = ", ".join(f'"{e}"' for e in EVENT_CHOICES)
    genre = meta.get("genre") or "unknown"
    ocr = meta.get("ocr_texts") or []
    ocr_s = " | ".join((t or "")[:60] for t in ocr[:4]) or "(none)"
    hud = json.dumps(meta.get("hud_context") or {}, ensure_ascii=False)[:160]
    return PROMPT_CONCISE.format(choices=choices, genre=genre, ocr=ocr_s, hud=hud)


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
    s = t.find("{")
    if s < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(s, len(t)):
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
                    try:
                        return json.loads(t[s:i + 1])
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
            "abstain": as_bool(getf("abstain", False)), "unknown": as_bool(getf("unknown", False)),
            "primary_event_type": primary, "is_important": bool(imp), "win_loss": wl,
            "consult_cloud_llm": as_bool(getf("consult_cloud_llm", False)),
            "mean_event_confidence": (float(np.mean(confs)) if confs else None), "keys_present": sorted(parsed.keys())}


def priority_key(m):
    src = m.get("source", "")
    order = {"semantic_event": 0, "semantic_negative": 1, "candidate_unlabeled": 2, "synthetic_onset": 3, "natural_proxy": 4}
    return (order.get(src, 5),)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/content/s13")
    ap.add_argument("--windows", default="fixtures/game_windows_v13.npz")
    ap.add_argument("--out", default="out/game_teacher_fast")
    ap.add_argument("--models", required=True)
    ap.add_argument("--dtype", default="float16", choices=["float16", "bfloat16", "float32"])
    ap.add_argument("--batch-size", type=int, default=4)
    ap.add_argument("--max-new-tokens", type=int, default=200)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only-ids", default="")
    ap.add_argument("--order", default="priority", choices=["priority", "fixture"])
    ap.add_argument("--tile-w", type=int, default=384)
    ap.add_argument("--tile-h", type=int, default=216)
    ap.add_argument("--max-seconds", type=float, default=0.0)
    a = ap.parse_args()
    root = Path(a.root)
    out_dir = root / a.out
    out_dir.mkdir(parents=True, exist_ok=True)
    z = np.load(root / a.windows, allow_pickle=True)
    metas = json.loads(str(z["meta_json"]))
    frames = z["frames_jpeg"]
    idxs = list(range(len(metas)))
    if a.only_ids:
        ids = set(a.only_ids.split(","))
        idxs = [i for i in idxs if metas[i]["window_id"] in ids]
    if a.order == "priority":
        idxs = sorted(idxs, key=lambda i: (priority_key(metas[i]), i))
    if a.limit:
        idxs = idxs[:a.limit]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    import transformers
    from transformers import AutoProcessor

    log(f"torch={torch.__version__} transformers={transformers.__version__} device={device} gpu={torch.cuda.get_device_name(0) if device=='cuda' else 'cpu'} windows={len(idxs)} dtype={a.dtype} bs={a.batch_size}")
    dtype = {"float16": torch.float16, "bfloat16": torch.bfloat16, "float32": torch.float32}[a.dtype]
    CLS = getattr(transformers, "Qwen3VLForConditionalGeneration", None) or getattr(transformers, "AutoModelForImageTextToText")
    for repo in [m.strip() for m in a.models.split(",") if m.strip()]:
        tag = repo.split("/")[-1].replace("-Instruct", "").replace(".", "_")
        pred_path = out_dir / f"pred_{tag}.jsonl"
        done = set()
        if pred_path.exists():
            for line in pred_path.read_text(encoding="utf-8").splitlines():
                try:
                    done.add(json.loads(line)["window_id"])
                except Exception:
                    pass
        todo = [wi for wi in idxs if metas[wi]["window_id"] not in done]
        log(f"MODEL {repo} tag={tag} done={len(done)} todo={len(todo)}")
        if not todo:
            continue
        model = None
        t_load = time.time()
        try:
            proc = AutoProcessor.from_pretrained(repo, trust_remote_code=False)
            try:
                proc.tokenizer.padding_side = "left"
            except Exception:
                pass
            model = CLS.from_pretrained(repo, torch_dtype=dtype if device == "cuda" else torch.float32,
                                        low_cpu_mem_usage=True, device_map=("cuda" if device == "cuda" else None),
                                        attn_implementation="sdpa")
            model.eval()
            log(f"loaded {tag} in {time.time() - t_load:.1f}s")
            if device == "cuda":
                torch.cuda.reset_peak_memory_stats()
            errors = 0
            recs = []
            t_start = time.time()
            for start in range(0, len(todo), a.batch_size):
                batch_idx = todo[start:start + a.batch_size]
                t0 = time.perf_counter()
                try:
                    comps, texts = [], []
                    for wi in batch_idx:
                        m = metas[wi]
                        times = m.get("frames_times") or [-3.0, -2.0, -1.0, 0.0]
                        comps.append(make_composite(frames[wi], times, a.tile_w, a.tile_h))
                        prompt = build_prompt(m)
                        msgs = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt}]}]
                        texts.append(proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True))
                    try:
                        inputs = proc(text=texts, images=comps, padding=True, return_tensors="pt")
                    except Exception:
                        inputs = proc(images=comps, text=texts, padding=True, return_tensors="pt")
                    inputs = {k: (v.to(model.device) if hasattr(v, "to") else v) for k, v in inputs.items()}
                    with torch.no_grad():
                        out = model.generate(**inputs, max_new_tokens=a.max_new_tokens, do_sample=False)
                    gen = out[:, inputs["input_ids"].shape[1]:]
                    resps = proc.batch_decode(gen, skip_special_tokens=True)
                    dt = time.perf_counter() - t0
                    for j, wi in enumerate(batch_idx):
                        m = metas[wi]
                        resp = resps[j]
                        parsed = extract_json(resp)
                        norm = normalize_prediction(parsed) if parsed is not None else {"valid": False, "error": "json_parse_failed"}
                        rec = {"window_id": m["window_id"], "index": int(wi), "model": repo, "source": m.get("source"),
                               "split": m.get("split"), "t_s": m.get("t_s"), "raw": resp[:2500], "parsed": parsed, "norm": norm,
                               "latency_s": round(dt / len(batch_idx), 3), "batch_s": round(dt, 2), "frames_times": m.get("frames_times"), "mode": "concise_fast"}
                        with open(pred_path, "a", encoding="utf-8") as f:
                            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        recs.append(rec)
                except Exception as e:
                    errors += 1
                    for wi in batch_idx:
                        m = metas[wi]
                        rec = {"window_id": m["window_id"], "index": int(wi), "model": repo, "source": m.get("source"), "split": m.get("split"),
                               "t_s": m.get("t_s"), "raw": "", "parsed": None, "norm": {"valid": False, "error": repr(e)[:200]},
                               "latency_s": None, "batch_s": None, "mode": "concise_fast"}
                        with open(pred_path, "a", encoding="utf-8") as f:
                            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        recs.append(rec)
                    if errors <= 3:
                        log(f"batch error {tag}: {repr(e)[:200]}")
                if len(recs) % 20 < a.batch_size or (start + a.batch_size) >= len(todo):
                    valid = np.mean([1 if (r.get("norm") or {}).get("valid") else 0 for r in recs])
                    lats = [r["latency_s"] for r in recs if r.get("latency_s")]
                    log(f"{tag} {len(recs)}/{len(todo)} valid={valid:.2f} mean_lat={np.mean(lats) if lats else 0:.2f}s/win errors={errors} elapsed={time.time()-t_start:.0f}s")
                if a.max_seconds and (time.time() - t_start) > a.max_seconds:
                    log("max-seconds reached; stop")
                    break
            peak = torch.cuda.max_memory_allocated() / 1024 ** 3 if device == "cuda" else None
            summary = {"model": repo, "tag": tag, "mode": "concise_fast", "dtype": a.dtype, "batch_size": a.batch_size,
                       "gpu": torch.cuda.get_device_name(0) if device == "cuda" else "cpu", "load_s": round(time.time() - t_load, 1),
                       "n_records": len(recs), "errors": errors, "elapsed_s": round(time.time() - t_start, 1),
                       "json_valid_rate": round(float(np.mean([1 if (r.get("norm") or {}).get("valid") else 0 for r in recs])), 4) if recs else None,
                       "latency_mean_s": round(float(np.mean([r["latency_s"] for r in recs if r.get("latency_s")])), 3) if any(r.get("latency_s") for r in recs) else None,
                       "vram_peak_gb": None if peak is None else round(peak, 3)}
            (out_dir / f"run_{tag}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
            log("DONE " + json.dumps(summary))
        except Exception as e:
            log(f"MODEL_FAILED {tag}: {repr(e)[:400]}")
            (out_dir / f"run_{tag}_error.json").write_text(json.dumps({"model": repo, "error": repr(e)[:800]}, indent=2), encoding="utf-8")
        finally:
            try:
                del model
            except Exception:
                pass
            gc.collect()
            if device == "cuda":
                torch.cuda.empty_cache()
    log("ALL_DONE")


if __name__ == "__main__":
    main()

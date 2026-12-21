#!/usr/bin/env python3
"""Wan2.2-TI2V-5B Image-to-Video pilot clips for Engawa itako character.

Env:
  ITK_VIDEO_ITEMS: JSON list of item dicts (default built-in 5 pilots)
  ITK_VIDEO_OUTDIR: output dir (default /content/itako/out/wan_pilot)
  ITK_VIDEO_LIMIT: optional int limit number of items (quick speed test)
  ITK_VIDEO_RES: square resolution (default 512)
  ITK_VIDEO_FRAMES: num_frames override (default item or 49)
  ITK_VIDEO_STEPS: num_inference_steps override (default item or 30)

For each item: loads start image, runs WanImageToVideoPipeline, saves MP4 (24fps),
all frames as PNG (for local matting/comparison), contact sheet, and metadata with timings/seeds.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image

ROOT = Path("/content/itako")
MODELS = ROOT / "models"
OUT = Path(os.environ.get("ITK_VIDEO_OUTDIR", str(ROOT / "out/wan_pilot")))
OUT.mkdir(parents=True, exist_ok=True)
DEFAULT_START = str(ROOT / "ref/idle_white_512.png")

NEG = ("blurry, low quality, low resolution, distorted, deformed, extra fingers, missing fingers, "
       "bad hands, bad face, inconsistent character design, changed clothes, changing hair color, "
       "camera movement, pan, zoom, rotating camera, flickering, subtitles, text, watermark, "
       "messy background, extra limbs, disappearing teacup, melting")

DEFAULT_ITEMS = [
    {"id": "01_idle_breathing", "seed": 42, "frames": 49, "steps": 30, "guidance": 5.0,
     "start": DEFAULT_START,
     "prompt": "The cute chibi anime girl stands still holding a small pink teacup with both hands, gently breathing: her chest and shoulders rise and fall softly, long silver-white hair and fox ears sway slightly, she blinks naturally once, calm gentle smile. Fixed camera, fixed body position, static plain white background, identical character design and colors throughout."},
    {"id": "02_head_tilt", "seed": 42, "frames": 49, "steps": 30, "guidance": 5.0,
     "start": DEFAULT_START,
     "prompt": "The cute chibi anime girl gently tilts her head to the side in a cute curious motion, then relaxes back, still holding the pink teacup with both hands, long silver-white hair and fox ears shifting softly, natural blink. Fixed camera, fixed body position, static plain white background, identical character design and colors throughout."},
    {"id": "03_laugh", "seed": 42, "frames": 49, "steps": 30, "guidance": 5.0,
     "start": DEFAULT_START,
     "prompt": "The cute chibi anime girl bursts into a cheerful laugh: eyes close into happy curved arcs, mouth opens in a big joyful laugh, shoulders and fox ears bounce lightly with laughter, long silver-white hair sways softly, she keeps holding the pink teacup. Fixed camera, fixed body position, static plain white background, identical character design and colors throughout."},
    {"id": "04_surprise", "seed": 42, "frames": 49, "steps": 30, "guidance": 5.0,
     "start": DEFAULT_START,
     "prompt": "The cute chibi anime girl looks surprised: her eyes widen slightly, eyebrows lift, small gasp with a tiny open mouth, shoulders and fox ears give a small upward jolt, then she settles back, still holding the pink teacup. Fixed camera, fixed body position, static plain white background, identical character design and colors throughout."},
    {"id": "05_silent_tsukkomi", "seed": 42, "frames": 49, "steps": 30, "guidance": 5.0,
     "start": DEFAULT_START,
     "prompt": "The cute chibi anime girl gives a silent comedic tsukkomi reaction: a deadpan half-lidded unimpressed stare with a small flat pout, one eyebrow slightly raised, a tiny head shake and quick shoulder shrug, then she looks slightly away, still holding the pink teacup. Fixed camera, fixed body position, static plain white background, identical character design and colors throughout."},
]


def main():
    items = json.loads(os.environ["ITK_VIDEO_ITEMS"]) if os.environ.get("ITK_VIDEO_ITEMS") else DEFAULT_ITEMS
    limit = int(os.environ.get("ITK_VIDEO_LIMIT", "0") or 0)
    if limit > 0:
        items = items[:limit]
    res = int(os.environ.get("ITK_VIDEO_RES", "512"))
    frames_override = int(os.environ.get("ITK_VIDEO_FRAMES", "0") or 0)
    steps_override = int(os.environ.get("ITK_VIDEO_STEPS", "0") or 0)

    t0 = time.time()
    print("loading WanImageToVideoPipeline...", flush=True)
    from diffusers import WanImageToVideoPipeline, AutoencoderKLWan
    from diffusers.utils import export_to_video
    model_dir = str(MODELS / "wan_ti2v_5b")
    vae = AutoencoderKLWan.from_pretrained(model_dir, subfolder="vae", torch_dtype=torch.float32)
    pipe = WanImageToVideoPipeline.from_pretrained(model_dir, vae=vae, torch_dtype=torch.bfloat16)
    try:
        pipe.enable_model_cpu_offload()
    except Exception as e:
        print("model_cpu_offload unavailable, using sequential offload", e, flush=True)
        pipe.enable_sequential_cpu_offload()
    try:
        pipe.vae.enable_tiling()
    except Exception as e:
        print("vae tiling skipped", e, flush=True)
    print("pipeline ready", round(time.time() - t0, 1), "s", flush=True)

    results = []
    for it in items:
        frames = frames_override or int(it.get("frames", 49))
        steps = steps_override or int(it.get("steps", 30))
        height = width = res
        outdir = OUT / it["id"]
        outdir.mkdir(parents=True, exist_ok=True)
        entry = {k: it[k] for k in ("id", "seed", "guidance", "start") if k in it}
        entry.update({"frames": frames, "steps": steps, "height": height, "width": width, "prompt": it["prompt"], "negative_prompt": NEG})
        try:
            img = Image.open(it["start"]).convert("RGB")
            if img.size != (width, height):
                img = img.resize((width, height), Image.LANCZOS)
            ts = time.time()
            gen = torch.Generator(device="cpu").manual_seed(int(it.get("seed", 42)))
            with torch.inference_mode():
                out = pipe(
                    image=img,
                    prompt=it["prompt"],
                    negative_prompt=NEG,
                    height=height,
                    width=width,
                    num_frames=frames,
                    num_inference_steps=steps,
                    guidance_scale=float(it.get("guidance", 5.0)),
                    generator=gen,
                )
            vid = out.frames[0]
            entry["seconds"] = round(time.time() - ts, 1)
            mp4 = outdir / f"{it['id']}.mp4"
            export_to_video(vid, str(mp4), fps=24)
            # save frames as PNG (float/list -> uint8)
            for i, fr in enumerate(vid):
                arr = np.asarray(fr)
                if arr.dtype != np.uint8:
                    if arr.max() <= 1.0:
                        arr = (np.clip(arr, 0, 1) * 255).round().astype(np.uint8)
                    else:
                        arr = np.clip(arr, 0, 255).astype(np.uint8)
                Image.fromarray(arr).save(outdir / f"frame_{i:03d}.png")
            # contact sheet: 8 evenly spaced frames
            n = len(vid)
            idxs = [round(i * (n - 1) / 7) for i in range(8)]
            thumbs = []
            for i in idxs:
                arr = np.asarray(vid[i])
                if arr.dtype != np.uint8:
                    arr = (np.clip(arr, 0, 1) * 255).round().astype(np.uint8) if arr.max() <= 1.0 else np.clip(arr, 0, 255).astype(np.uint8)
                im = Image.fromarray(arr).resize((256, 256), Image.LANCZOS)
                thumbs.append(im)
            sheet = Image.new("RGB", (256 * 4, 256 * 2), (20, 20, 20))
            for k, im in enumerate(thumbs):
                sheet.paste(im, ((k % 4) * 256, (k // 4) * 256))
            sheet.save(outdir / "contact_sheet.png")
            entry["status"] = "ok"
            entry["out_dir"] = str(outdir)
            entry["frame_shape"] = list(np.asarray(vid[0]).shape)
            print("VIDEO_DONE", it["id"], entry["seconds"], "s", mp4, flush=True)
            if torch.cuda.is_available():
                print("VRAM_PEAK_GB", round(torch.cuda.max_memory_allocated() / 1024**3, 2), flush=True)
        except Exception as e:
            import traceback
            traceback.print_exc()
            entry["status"] = "error"
            entry["error"] = f"{type(e).__name__}: {e}"
            print("VIDEO_FAILED", it["id"], entry["error"], flush=True)
        results.append(entry)
        meta = {"items": results, "total_seconds": round(time.time() - t0, 1),
                "model": "Wan-AI/Wan2.2-TI2V-5B-Diffusers", "fps": 24}
        (OUT / "wan_pilot_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("WAN_ALL_DONE", len(results), "total", round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Qwen-Image-Edit-2511 pilot: edit canonical itako idle.webp into 6 requested keyframe candidates.

Env:
  ITK_ITEMS: JSON list of item dicts {id, prompt, seed, steps, true_cfg} (optional; defaults to built-in pilot)
  ITK_OUTDIR: output dir (default /content/itako/out/qwen_pilot)
  ITK_LIMIT: optional int limit number of items to run (for quick speed test)
  ITK_RES: output resolution (default 1024)
  ITK_NEG: negative prompt (default " ")

Writes raw outputs + timings + config JSON to OUTDIR. Deterministic seeds.
"""
import json
import os
import time
from pathlib import Path

import torch
from PIL import Image

ROOT = Path("/content/itako")
MODELS = ROOT / "models"
REF = ROOT / "ref/idle.webp"
OUT = Path(os.environ.get("ITK_OUTDIR", str(ROOT / "out/qwen_pilot")))
OUT.mkdir(parents=True, exist_ok=True)

BASE_PROMPT_SUFFIX = (
    " Preserve the exact same chibi anime character design and art style: identical face shape, "
    "magenta-pink eyes, silver-white hair with bangs and side locks, fox ears, red hair ornaments, "
    "white kimono with dark navy sash and red ribbons, chibi proportions, clean dark linework, "
    "soft cel shading and colors. Same camera angle and framing, solid pure white background, no text, no watermark."
)

DEFAULT_ITEMS = [
    {"id": "01_idle_no_teacup", "seed": 42, "steps": 28, "true_cfg": 4.0,
     "prompt": "Remove the pink teacup from the character's hands. Both hands are now empty and rest naturally lowered near her waist in a relaxed idle pose. Keep everything else exactly the same: the same chibi girl, identical face, eyes, eyebrows, small closed-mouth smile, silver-white hair, fox ears, red ornaments, white kimono with dark navy sash and red ribbons, same body proportions, same pose, same framing."},
    {"id": "02_natural_smile", "seed": 42, "steps": 28, "true_cfg": 4.0,
     "prompt": "Change only her facial expression to a natural gentle smile: eyes softened into slightly happy curves and a small warm closed-mouth smile. Keep everything else exactly identical: same character, same body pose, both hands still holding the same small pink teacup in front of her chest, same head position, same hair, fox ears, kimono and accessories."},
    {"id": "03_head_tilt", "seed": 42, "steps": 28, "true_cfg": 4.0,
     "prompt": "Tilt her head gently to the viewer's right by about 12 degrees in a cute curious pose, while keeping her body and both hands holding the pink teacup in the same position. Keep the same facial expression and all design details unchanged."},
    {"id": "04_lean_forward", "seed": 42, "steps": 28, "true_cfg": 4.0,
     "prompt": "Make her lean her upper body forward toward the viewer as if curiously peeking closer, shoulders slightly raised, while both hands still hold the pink teacup. Keep the same character design, face, hair, fox ears, kimono, accessories and art style, same camera position and framing."},
    {"id": "05_tsukkomi_pose", "seed": 42, "steps": 28, "true_cfg": 4.0,
     "prompt": "Change her pose to a playful tsukkomi (straight-man) reaction: remove the teacup; she thrusts her right hand (viewer's left side) forward with the index finger pointing outward, and her other hand rests on her hip; slightly pouting determined expression with one eyebrow raised. Keep the same character design, face, hair, fox ears, kimono and art style, same camera framing."},
    {"id": "06_big_laugh", "seed": 42, "steps": 28, "true_cfg": 4.0,
     "prompt": "Change only her facial expression to a big hearty laugh: eyes closed into happy upward arcs, eyebrows raised, mouth wide open in a cheerful laughing smile showing upper teeth and tongue. Keep everything else exactly identical: same character, same body pose, both hands still holding the pink teacup, same head position, same hair, fox ears, kimono and accessories."},
]


def main():
    items = json.loads(os.environ["ITK_ITEMS"]) if os.environ.get("ITK_ITEMS") else DEFAULT_ITEMS
    limit = int(os.environ.get("ITK_LIMIT", "0") or 0)
    if limit > 0:
        items = items[:limit]
    res = int(os.environ.get("ITK_RES", "1024"))
    neg = os.environ.get("ITK_NEG", " ")
    for item in items:
        item.setdefault("steps", 28)
        item.setdefault("true_cfg", 4.0)
        item.setdefault("seed", 42)
        item["prompt"] = item["prompt"].rstrip() + BASE_PROMPT_SUFFIX

    t0 = time.time()
    print("loading diffusers...", flush=True)
    from diffusers import QwenImageEditPlusPipeline, QwenImageTransformer2DModel, GGUFQuantizationConfig
    gguf_path = str(MODELS / "gguf/qwen-image-edit-2511-Q4_K_M.gguf")
    base_dir = str(MODELS / "qwen_edit_2511_base")
    print("loading transformer from GGUF", gguf_path, flush=True)
    transformer = QwenImageTransformer2DModel.from_single_file(
        gguf_path,
        quantization_config=GGUFQuantizationConfig(compute_dtype=torch.bfloat16),
        config=base_dir,
        subfolder="transformer",
        torch_dtype=torch.bfloat16,
    )
    print("transformer loaded", flush=True)
    pipe = QwenImageEditPlusPipeline.from_pretrained(
        base_dir, transformer=transformer, torch_dtype=torch.bfloat16,
    )
    print("pipeline assembled", flush=True)
    pipe.enable_model_cpu_offload()
    try:
        pipe.vae.enable_tiling()
    except Exception as e:
        print("vae tiling skipped", e, flush=True)

    img = Image.open(REF).convert("RGBA")
    bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
    rgb = Image.alpha_composite(bg, img).convert("RGB")
    print("ref", img.size, img.mode, "->", rgb.size, flush=True)

    results = []
    for it in items:
        out_path = OUT / f"{it['id']}_seed{it['seed']}.png"
        entry = {k: it[k] for k in ("id", "seed", "steps", "true_cfg")}
        entry["res"] = res
        entry["prompt"] = it["prompt"]
        entry["output"] = out_path.name
        try:
            ts = time.time()
            gen = torch.Generator(device="cpu").manual_seed(int(it["seed"]))
            with torch.inference_mode():
                out = pipe(
                    image=[rgb],
                    prompt=it["prompt"],
                    negative_prompt=neg,
                    true_cfg_scale=float(it["true_cfg"]),
                    num_inference_steps=int(it["steps"]),
                    height=res,
                    width=res,
                    guidance_scale=1.0,
                    num_images_per_prompt=1,
                    generator=gen,
                )
            out_img = out.images[0]
            out_img.save(out_path)
            entry["seconds"] = round(time.time() - ts, 1)
            entry["out_size"] = list(out_img.size)
            entry["status"] = "ok"
            print("DONE", it["id"], entry["seconds"], "s", out_path, flush=True)
            if torch.cuda.is_available():
                print("VRAM_PEAK_GB", round(torch.cuda.max_memory_allocated() / 1024**3, 2), flush=True)
        except Exception as e:
            import traceback
            traceback.print_exc()
            entry["status"] = "error"
            entry["error"] = f"{type(e).__name__}: {e}"
            print("FAILED", it["id"], entry["error"], flush=True)
        results.append(entry)
        meta = {"items": results, "total_seconds": round(time.time() - t0, 1),
                "model": "Qwen/Qwen-Image-Edit-2511", "transformer_gguf": "unsloth/Qwen-Image-Edit-2511-GGUF Q4_K_M",
                "negative_prompt": neg, "ref_sha256_input": "idle.webp"}
        (OUT / "qwen_pilot_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("PILOT_ALL_DONE", len(results), "total", round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()

"""GPU teacher inference for real screenshots (Qwen3-VL): OCR transcription + structured screen JSON."""
import json
import os
import re
import sys
import time
import zipfile

import torch
from PIL import Image
from transformers import AutoProcessor, Qwen3VLForConditionalGeneration

CFG = json.load(open("/content/sweb2_teacher_config.json", encoding="utf-8"))
MODEL_ID = CFG["model_id"]
OUT = CFG["output"]
SHOTS = "/content/sweb2_shots"
os.makedirs(SHOTS, exist_ok=True)
_sub = json.load(open(CFG["subset_file"], encoding="utf-8"))
_need = os.path.join(SHOTS, (_sub[0] if _sub else CFG["first_image"]) + ".jpg")
if not os.path.exists(_need):
    with zipfile.ZipFile("/content/sweb2_real_screens.zip") as z:
        z.extractall(SHOTS)

print("torch", torch.__version__, "cuda", torch.cuda.is_available(), flush=True)
if not torch.cuda.is_available():
    print("NO CUDA AVAILABLE", flush=True)
    sys.exit(2)
torch.cuda.reset_peak_memory_stats()
cap = torch.cuda.get_device_capability()
dtype = torch.bfloat16 if cap[0] >= 8 else torch.float16
print("device", torch.cuda.get_device_name(0), "cap", cap, "dtype", dtype, flush=True)

t0 = time.time()
model = Qwen3VLForConditionalGeneration.from_pretrained(
    MODEL_ID, torch_dtype=dtype, device_map="auto", attn_implementation="sdpa", low_cpu_mem_usage=True
)
processor = AutoProcessor.from_pretrained(MODEL_ID)
model.eval()
load_s = time.time() - t0
print("model loaded", MODEL_ID, round(load_s, 1), "s vram_alloc_gb", round(torch.cuda.max_memory_allocated() / 1e9, 2), flush=True)

OCR_PROMPT = (
    "Read all visible text in this smartphone screenshot in natural reading order. "
    "Transcribe exactly what is visible, including Japanese, Traditional Chinese, Simplified Chinese, and English text. "
    "Output only plain text lines; do not add commentary, markdown, or image descriptions."
)
SCREEN_PROMPT = (
    "You are analyzing a smartphone screenshot of a public web page. Return one strict JSON object with keys: "
    "category (one of sns, youtube, web, other), "
    "source (visible account handle, channel name, or site/article attribution; null if not visible), "
    "title (visible title or null), "
    "important_points (array of up to 4 short points grounded in visible text, in the visible language), "
    "uncertain (boolean). Use only information visible in the screenshot. Never invent off-screen content. "
    "Output only JSON."
)


def build_inputs(image, prompt):
    messages = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt}]}]
    text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = processor(text=[text], images=[image], return_tensors="pt", padding=True)
    out = {}
    for k, v in inputs.items():
        if torch.is_tensor(v):
            out[k] = v.to(model.device)
        else:
            out[k] = v
    return out


def generate(image, prompt, max_new_tokens):
    inputs = build_inputs(image, prompt)
    in_len = inputs["input_ids"].shape[1]
    with torch.inference_mode():
        out = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False, use_cache=True)
    gen = out[0][in_len:]
    txt = processor.decode(gen, skip_special_tokens=True)
    return txt.strip()


def parse_screen_json(raw):
    s = raw.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    try:
        return json.loads(s)
    except Exception:
        pass
    m = re.search(r"\{.*\}", s, flags=re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            pass
    # lenient field extraction
    return {"_parse_error": True, "_raw": raw[:1200]}


subset = json.load(open(CFG["subset_file"], encoding="utf-8"))
if CFG.get("limit"):
    subset = subset[: int(CFG["limit"])]
results = {}
if os.path.exists(OUT) and CFG.get("resume", True):
    try:
        results = json.load(open(OUT, encoding="utf-8")).get("screens", {})
    except Exception:
        results = {}

meta = {
    "model_id": MODEL_ID, "gpu": torch.cuda.get_device_name(0), "dtype": str(dtype), "load_seconds": load_s,
    "tasks": CFG.get("tasks", ["ocr", "screen"]), "subset_file": CFG["subset_file"], "n_subset": len(subset),
    "screens": results,
}

for idx, sid in enumerate(subset):
    if sid in results and results[sid].get("ocr_raw") and results[sid].get("screen_raw"):
        continue
    path = os.path.join(SHOTS, sid + ".jpg")
    if not os.path.exists(path):
        continue
    img = Image.open(path).convert("RGB")
    rec = results.get(sid, {})
    if "ocr" in meta["tasks"] and not rec.get("ocr_raw"):
        tt = time.time()
        try:
            rec["ocr_raw"] = generate(img, OCR_PROMPT, int(CFG.get("ocr_max_new_tokens", 200)))
            rec["ocr_error"] = None
        except Exception as e:
            rec["ocr_raw"] = ""
            rec["ocr_error"] = repr(e)[:300]
        rec["ocr_elapsed_s"] = round(time.time() - tt, 2)
    if "screen" in meta["tasks"] and not rec.get("screen_raw"):
        tt = time.time()
        try:
            rec["screen_raw"] = generate(img, SCREEN_PROMPT, int(CFG.get("screen_max_new_tokens", 200)))
            rec["screen_error"] = None
        except Exception as e:
            rec["screen_raw"] = ""
            rec["screen_error"] = repr(e)[:300]
        rec["screen_elapsed_s"] = round(time.time() - tt, 2)
        rec["screen_parsed"] = parse_screen_json(rec.get("screen_raw", ""))
    rec["peak_vram_gb"] = round(torch.cuda.max_memory_allocated() / 1e9, 2)
    results[sid] = rec
    meta["screens"] = results
    meta["done"] = idx + 1
    meta["elapsed_wall_s"] = round(time.time() - t0, 1)
    json.dump(meta, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print("progress", idx + 1, "/", len(subset), sid,
          "ocr_s", rec.get("ocr_elapsed_s"), "screen_s", rec.get("screen_elapsed_s"),
          "vram", rec.get("peak_vram_gb"), flush=True)
    try:
        torch.cuda.empty_cache()
    except Exception:
        pass

meta["done"] = len(subset)
meta["finished"] = True
meta["elapsed_wall_s"] = round(time.time() - t0, 1)
json.dump(meta, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
print("DONE", len(results), "elapsed", round(time.time() - t0, 1), flush=True)

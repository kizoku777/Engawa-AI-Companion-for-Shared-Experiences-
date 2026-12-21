#!/usr/bin/env python3
"""SAM2.1 prompt-based part segmentation of canonical itako idle.webp on GPU.

Outputs raw SAM2 masks per part with prompts/scores to /content/itako/out/parts_sam2/.
Refinement/partitioning happens locally (or in refine_parts.py) using these masks + color/ROI rules.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image

ROOT = Path("/content/itako")
REF = ROOT / "ref/idle.webp"
OUT = Path(os.environ.get("ITK_PARTS_OUT", str(ROOT / "out/parts_sam2")))
OUT.mkdir(parents=True, exist_ok=True)

# Each part: id, positive points, negative points, box [x0,y0,x1,y1], optional color hint
PARTS = [
    {"id": "left_fox_ear", "pos": [[225, 105], [238, 78]], "neg": [[320, 250]], "box": [185, 50, 272, 185]},
    {"id": "right_fox_ear", "pos": [[385, 105], [372, 78]], "neg": [[320, 250]], "box": [333, 50, 415, 185]},
    {"id": "hair_bow", "pos": [[272, 85], [330, 85]], "neg": [[320, 200]], "box": [240, 65, 356, 104]},
    {"id": "face_skin", "pos": [[312, 248], [298, 190], [348, 195]], "neg": [[277, 222], [343, 220], [318, 256], [250, 220], [380, 220]], "box": [250, 168, 382, 276]},
    {"id": "left_eye", "pos": [[277, 220], [262, 222], [292, 222]], "neg": [[343, 220], [318, 256]], "box": [248, 200, 305, 244]},
    {"id": "right_eye", "pos": [[343, 218], [328, 220], [358, 220]], "neg": [[277, 220], [318, 256]], "box": [318, 196, 378, 242]},
    {"id": "left_brow", "pos": [[277, 190], [265, 194], [290, 194]], "neg": [[277, 222]], "box": [250, 178, 306, 212]},
    {"id": "right_brow", "pos": [[343, 188], [330, 192], [356, 192]], "neg": [[343, 220]], "box": [320, 175, 374, 210]},
    {"id": "mouth", "pos": [[318, 253], [312, 255], [325, 255]], "neg": [[318, 230]], "box": [298, 240, 338, 272]},
    {"id": "bangs", "pos": [[285, 150], [330, 150], [315, 118], [300, 180], [345, 180]], "neg": [[225, 105], [385, 105], [300, 230], [340, 230]], "box": [240, 98, 372, 212]},
    {"id": "side_hair_left", "pos": [[270, 260], [262, 340], [272, 410]], "neg": [[320, 330]], "box": [238, 180, 306, 448]},
    {"id": "side_hair_right", "pos": [[368, 260], [380, 340], [365, 410]], "neg": [[320, 330]], "box": [338, 180, 406, 448]},
    {"id": "back_hair_left", "pos": [[200, 250], [185, 340], [215, 400]], "neg": [[320, 330]], "box": [150, 130, 272, 452]},
    {"id": "back_hair_right", "pos": [[415, 250], [425, 340], [400, 400]], "neg": [[320, 330]], "box": [368, 130, 456, 452]},
    {"id": "hair_lower_back", "pos": [[240, 410], [320, 435], [390, 410]], "neg": [[320, 300]], "box": [200, 378, 442, 456]},
    {"id": "torso_kimono", "pos": [[320, 330], [310, 400], [350, 410], [320, 285]], "neg": [[250, 330], [390, 330]], "box": [258, 262, 384, 488]},
    {"id": "arm_left_sleeve", "pos": [[258, 350], [245, 310], [252, 385]], "neg": [[320, 400]], "box": [222, 282, 302, 425]},
    {"id": "arm_right_sleeve", "pos": [[385, 350], [395, 310], [390, 385]], "neg": [[320, 400]], "box": [335, 282, 422, 425]},
    {"id": "hand_left", "pos": [[290, 315], [300, 306], [283, 320]], "neg": [[318, 312]], "box": [276, 290, 312, 338]},
    {"id": "hand_right", "pos": [[342, 315], [335, 306], [350, 320]], "neg": [[318, 312]], "box": [328, 290, 364, 338]},
    {"id": "teacup", "pos": [[318, 312], [318, 304], [308, 316], [329, 316]], "neg": [[290, 315], [342, 315]], "box": [292, 294, 346, 332]},
    {"id": "red_ornament_left", "pos": [[247, 287]], "neg": [[320, 330]], "box": [225, 266, 272, 311]},
    {"id": "red_ornament_right", "pos": [[369, 285]], "neg": [[320, 330]], "box": [346, 260, 392, 306]},
    {"id": "red_ribbon_back_left", "pos": [[243, 345], [265, 362]], "neg": [[320, 330]], "box": [214, 314, 292, 392]},
    {"id": "red_ribbon_back_right", "pos": [[405, 350], [390, 362]], "neg": [[320, 330]], "box": [374, 314, 436, 396]},
    {"id": "obi_cord_bow", "pos": [[320, 350], [310, 362], [330, 362]], "neg": [[320, 410]], "box": [288, 326, 352, 384]},
    {"id": "feet", "pos": [[310, 470], [350, 470]], "neg": [[320, 430]], "box": [282, 444, 382, 492]},
]


def main():
    from transformers import Sam2Model, Sam2Processor
    t0 = time.time()
    model_id = "facebook/sam2.1-hiera-large"
    print("loading", model_id, flush=True)
    processor = Sam2Processor.from_pretrained(model_id)
    model = Sam2Model.from_pretrained(model_id, device_map="auto")
    model.eval()
    print("loaded", round(time.time() - t0, 1), "s", flush=True)

    im = Image.open(REF).convert("RGBA")
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    rgb = Image.alpha_composite(bg, im).convert("RGB")
    W, H = rgb.size
    meta = {"model": model_id, "model_revision": getattr(model.config, "_commit_hash", None),
            "input": "idle.webp", "size": [W, H], "parts": []}
    np.save(OUT / "alpha.npy", np.array(im)[:, :, 3])
    rgb.save(OUT / "ref_rgb_white.png")

    for part in PARTS:
        ts = time.time()
        pts = [part["pos"] + part["neg"]]
        labels = [[1] * len(part["pos"]) + [0] * len(part["neg"])]
        boxes = [[part["box"]]]
        try:
            inputs = processor(images=rgb, input_points=[[pts]], input_labels=[[labels]], input_boxes=boxes, return_tensors="pt")
            # shape checks: input_points expected [batch, point_batch, num_points, 2]; fix nesting if needed
        except Exception as e:
            print("proc error", part["id"], e, flush=True)
            raise
        device = next(model.parameters()).device
        inputs = {k: (v.to(device) if torch.is_tensor(v) else v) for k, v in inputs.items()}
        with torch.no_grad():
            out = model(**inputs, multimask_output=True)
        masks = processor.post_process_masks(out.pred_masks.cpu(), inputs["original_sizes"])[0]
        scores = out.iou_scores.cpu().numpy().reshape(-1).tolist()
        # masks shape: [num_objects? , num_masks, H, W] or [1, 3, H, W]
        m = masks[0].numpy() if masks.ndim == 4 else masks.numpy()
        if m.ndim == 2:
            m = m[None]
        # If processor stacked point_batch dims differently, squeeze to (3,H,W)
        if m.shape[0] != 3 and m.size == 3 * H * W:
            m = m.reshape(3, H, W)
        candidates = []
        for k in range(min(3, m.shape[0])):
            mk = m[k] > 0.5
            mi = mk.astype(np.uint8) * 255
            Image.fromarray(mi).save(OUT / f"{part['id']}_m{k}.png")
            candidates.append({"k": k, "score": float(scores[k]) if k < len(scores) else None, "area": int(mk.sum())})
        (OUT / f"{part['id']}_box.json").write_text(json.dumps({"pos": part["pos"], "neg": part["neg"], "box": part["box"], "candidates": candidates}, indent=2), encoding="utf-8")
        meta["parts"].append({"id": part["id"], "box": part["box"], "pos": part["pos"], "neg": part["neg"], "candidates": candidates, "seconds": round(time.time() - ts, 2)})
        print("PART", part["id"], round(time.time() - ts, 2), "s", candidates, flush=True)
    (OUT / "sam2_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("SAM2_ALL_DONE", round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()

"""Phase 3 multilingual OCR evaluation on synthetic Stage 10 templates (JP/EN/ZH overlays; upscaled 4x).

Generates overlay frames for selected events across test_unknown/test_known templates, runs Windows OCR (English pack)
locally, writes GT json + frames into temp for RapidOCR (Chinese+English model) run via WSL helper.
"""
from __future__ import annotations
import json, sys, time
from pathlib import Path
from PIL import Image
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S
import simulator as SIM
import winocr

OUT = S.DATA_TMP / "ocr_eval_frames"; OUT.mkdir(parents=True, exist_ok=True)
# Event -> TEXT key used by simulator overlays (inspect simulator TEXT dict)
KEYMAP = {"warning": "warning", "death": "death", "revive": "revive", "victory": "victory", "defeat": "defeat", "reward": "reward", "menu": "menu", "loading": "loading", "comeback": "comeback", "retry": "retry", "hp_low": "hp", "attack": "attack"}


def norm(s): return "".join(str(s or "").lower().split())


def main():
    T = SIM.generate_templates(); tpls = T["test_unknown"] + T["test_known"]
    events = ["warning", "death", "revive", "victory", "defeat", "reward", "menu", "loading", "comeback", "retry"]
    gt = []; t0 = time.time()
    for ti, tpl in enumerate(tpls):
        lang = tpl.get("lang", "en")
        for ei, ev in enumerate(events):
            key = KEYMAP.get(ev)
            if key not in SIM.TEXT or lang not in SIM.TEXT[key]: continue
            gt_text = SIM.TEXT[key][lang]
            try:
                arr, meta = SIM.make_clip(tpl, ev, 900000 + ti * 31 + ei)
            except Exception:
                continue
            im = Image.fromarray(arr[12]).resize((640, 360), Image.BICUBIC)
            fn = f"{tpl['id']}_{ev}_{lang}.png"; im.save(OUT / fn)
            r = winocr.recognize_pil_sync(im, lang="en"); wtxt = (r.get("text", "") if isinstance(r, dict) else str(r)).strip()
            gt.append({"file": fn, "template_id": tpl["id"], "event": ev, "lang": lang, "gt_text": gt_text, "winocr_text": wtxt})
    S.sj(OUT / "gt.json", gt)
    langs = sorted(set(g["lang"] for g in gt))
    summary = {}
    for lang in langs:
        rows = [g for g in gt if g["lang"] == lang]
        nonempty = sum(1 for g in rows if g["winocr_text"].strip()) / max(1, len(rows))
        hit = sum(1 for g in rows if norm(g["gt_text"]) and norm(g["winocr_text"]) and (norm(g["gt_text"]) in norm(g["winocr_text"]) or norm(g["winocr_text"]) in norm(g["gt_text"]))) / max(1, len(rows))
        exact = sum(1 for g in rows if norm(g["gt_text"]) and norm(g["winocr_text"]) and norm(g["gt_text"]) == norm(g["winocr_text"])) / max(1, len(rows))
        summary[lang] = {"n": len(rows), "winocr_nonempty_rate": round(nonempty, 4), "winocr_gt_contains_rate": round(hit, 4), "winocr_exact_rate": round(exact, 4)}
    S.sj(S.RES / "ocr_multilingual_winocr.json", {"n_frames": len(gt), "by_lang": summary, "samples": gt[:12], "note": "synthetic Stage 10 templates upscaled 4x; WinOCR English pack only; GT text from simulator TEXT dict"})
    print(json.dumps(summary, indent=1), "frames", len(gt), "elapsed", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Stage A3 self-authored rendered game environment + pixel-only visual perception.
Unlike Stage A2, HUD does NOT contain the ground-truth event code/description; perception uses
OpenCV color/shape/contour detectors and frame differences only. Ideal-event input is kept only
as a labeled upper-bound condition in evaluation. This is still a self-authored mock game, not
an OSS commercial game or Android ML Kit/Engawa perception execution.
"""
from __future__ import annotations
import math, random
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import cv2

W, H = 960, 540
FONT_JA = next((p for p in [r"C:\Windows\Fonts\msgothic.ttc", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"] if Path(p).exists()), r"C:\Windows\Fonts\arial.ttf")


def _font(size):
    return ImageFont.truetype(FONT_JA, size)


EVENTS = {
    "action": [("BOSS_JUMP", "ボスが天井から飛び降りてきた", "boss"), ("EXPLOSION", "トラックが横転して爆発した", "explosion"), ("POWERUP", "パワーアップアイテムを取った", "powerup")],
    "strategy": [("AMBUSH", "敵軍が裏道から奇襲してきた", "ambush"), ("RESOURCE", "資源を確保した", "resource")],
    "exploration": [("CHEST_OPENS", "光る宝箱が開いた", "chest"), ("TRAP", "足元の罠が作動した", "trap")],
    "puzzle": [("MIRROR_TURN", "鏡を回してレーザーを反射させた", "laser"), ("TIME_LOW", "残り時間が少なくなった", "timer")],
    "narrative": [("REVEAL", "案内人が敵のスパイだと判明した", "reveal")],
    "unpredictable": [("WATERMELON_RAIN", "空から大量のスイカが降ってきた", "watermelon"), ("GRAVITY_FLIP", "重力が反転した", "flip")],
}


@dataclass
class Event:
    t: float; code: str; desc: str; visual: str; hp: int; score: int; tension: int; valence: float


def make_episode(genre: str, seed: int = 1, n_events: int = 8, duration: float = 60.0):
    rng = random.Random(seed * 101 + sum(ord(c) for c in genre))
    evs = EVENTS.get(genre, EVENTS["action"])
    out = []; hp = 82; score = 0; tension = 4
    for i in range(n_events):
        code, desc, visual = evs[i % len(evs)]
        hp = max(5, min(100, hp + rng.randint(-12, 8))); score += rng.randint(40, 180); tension = max(1, min(10, tension + rng.randint(-1, 2)))
        out.append(Event(t=round((i + 0.3) * duration / n_events, 2), code=code, desc=desc, visual=visual, hp=hp, score=score, tension=tension, valence=rng.uniform(-0.4, 0.4)))
    return genre, seed, duration, out


def render_frame(ev: Event, t: float, frame_i: int = 0, bubbles=None):
    """Render visual scene. HUD has only numbers (HP/SCORE/TEN), NO event code/desc text."""
    img = Image.new("RGB", (W, H), (16, 22, 34)); d = ImageDraw.Draw(img)
    # generic background
    for k in range(12):
        x = (k * 97 + int(t * 12)) % (W + 100) - 50
        y = 150 + (k * 53) % 260
        d.rectangle([x, y, x + 42, y + 26], outline=(36, 58, 76), width=2)
    # visual event drawing (distinct colors/shapes)
    pulse = 0.5 + 0.5 * math.sin(t * 6.0)
    cx, cy = 480, 300
    if ev.visual == "boss":
        d.rectangle([cx - 70, 70 + int(18 * pulse), cx + 70, 240], fill=(125, 24, 36), outline=(35, 10, 14), width=4)
        d.ellipse([cx - 42, 116, cx - 18, 140], fill=(255, 215, 60)); d.ellipse([cx + 18, 116, cx + 42, 140], fill=(255, 215, 60))
    elif ev.visual == "explosion":
        for r in (150, 105, 65):
            d.ellipse([cx - r, cy - r + int(8 * pulse), cx + r, cy + r + int(8 * pulse)], fill=(240, 68 + int(80 * pulse), 24))
        d.ellipse([cx - 42, cy - 42, cx + 42, cy + 42], fill=(255, 235, 120))
    elif ev.visual == "watermelon":
        for k in range(22):
            x = (k * 61 + 40) % W; y = 60 + (k * 83 + int((t * 120 + k * 20) % 360))
            d.ellipse([x - 24, y - 18, x + 24, y + 18], fill=(42, 170, 62), outline=(12, 70, 26), width=3)
    elif ev.visual == "chest":
        d.rectangle([cx - 110, 250, cx + 110, 390], outline=(250, 210, 50), width=8)
        d.arc([cx - 110, 180, cx + 110, 330], 180, 360, fill=(255, 225, 70), width=8)
        d.rectangle([cx - 20, 285, cx + 20, 315], fill=(255, 235, 100))
    elif ev.visual == "laser":
        d.line([(80, 420), (cx, 240), (W - 80, 300)], fill=(40, 235, 245), width=8)
        d.rectangle([cx - 26, 214, cx + 26, 266], outline=(230, 90, 255), width=6); d.line([(cx - 18, 230), (cx + 18, 250)], fill=(230, 90, 255), width=4)
    elif ev.visual == "ambush":
        for k in range(7):
            x = W - 80 - k * 52; y = 240 + (k % 2) * 46
            d.polygon([(x, y - 28), (x + 26, y + 28), (x - 26, y + 28)], fill=(142, 72, 200))
    elif ev.visual == "reveal":
        d.ellipse([cx - 70, 180, cx + 70, 360], fill=(72, 40, 140)); d.rectangle([cx - 80, 165, cx + 80, 235], fill=(72, 40, 140))
        d.ellipse([cx - 50, 246, cx - 12, 284], fill=(255, 30, 30)); d.ellipse([cx + 12, 246, cx + 50, 284], fill=(255, 30, 30))
    elif ev.visual == "trap":
        for k in range(10):
            x = cx - 140 + k * 30; d.polygon([(x, 390), (x + 15, 330), (x + 30, 390)], fill=(255, 110, 28))
    elif ev.visual == "powerup":
        d.ellipse([cx - 46, 250, cx + 46, 342], fill=(70, 220, 255)); d.rectangle([cx - 10, 285, cx + 10, 320], fill=(255, 255, 255))
    elif ev.visual == "resource":
        for k in range(4):
            d.ellipse([300 + k * 70, 310, 356 + k * 70, 366], fill=(255, 170, 20))
    elif ev.visual == "timer":
        d.ellipse([cx - 80, 210, cx + 80, 370], outline=(255, 70, 70), width=10); d.line([(cx, 290), (cx, 232)], fill=(255, 70, 70), width=8); d.line([(cx, 290), (cx + 42, 310)], fill=(255, 70, 70), width=8)
    elif ev.visual == "flip":
        for k in range(8):
            y = 120 + k * 44; d.line([(120, y), (840, 380 - y // 2)], fill=(80, 80, 250), width=5)
        d.rectangle([cx - 30, cy - 30, cx + 30, cy + 30], fill=(230, 230, 255))
    else:
        d.ellipse([cx - 50, cy - 50, cx + 50, cy + 50], fill=(130, 200, 130))
    # HUD: numbers only, no event code/desc
    d.rectangle([0, 0, W, 64], fill=(8, 10, 16))
    d.text((20, 18), f"HP {ev.hp:03d}    SCORE {ev.score:05d}    TENSION {ev.tension:02d}", font=_font(28), fill=(230, 240, 230))
    # commentary bubbles for videos (not part of perception image? render separately via overlay if needed)
    if bubbles:
        y = 86
        for b in bubbles[-4:]:
            sp = b.get("speaker", "A"); tx = b.get("text", "")[:72]
            bg = (245, 248, 255) if sp == "A" else (255, 242, 224)
            d.rounded_rectangle([300, y, W - 16, y + 66], radius=12, fill=bg, outline=(80, 80, 100), width=2)
            d.text((314, y + 8), f"{sp} {b.get('emotion','')}", font=_font(18), fill=(130, 40, 40))
            d.text((314, y + 32), tx, font=_font(20), fill=(20, 20, 26))
            y += 76
            if y > H - 120: break
    return img


def perceive_frame(prev_img: Image.Image | None, img: Image.Image) -> dict:
    """Pixel-only perception using OpenCV color/shape/contour detectors + frame differences."""
    arr = np.array(img.convert("RGB"))
    hsv = cv2.cvtColor(arr, cv2.COLOR_RGB2HSV)
    # ignore HUD region
    roi = arr[100:H - 20, :, :]; hroi = hsv[100:H - 20, :, :]
    Hh, Ww = roi.shape[:2]
    def mask_count(lo, hi):
        m = cv2.inRange(hroi, np.array(lo), np.array(hi))
        return float((m > 0).mean())
    red = (mask_count((0, 140, 150), (14, 255, 255)) + mask_count((170, 140, 150), (180, 255, 255)))
    orange = mask_count((8, 120, 150), (28, 255, 255))
    green = mask_count((40, 90, 60), (85, 255, 255))
    cyan = mask_count((80, 120, 150), (100, 255, 255))
    purple = mask_count((120, 80, 100), (150, 255, 255))
    yellow = mask_count((20, 120, 150), (38, 255, 255))
    blue = mask_count((100, 120, 150), (125, 255, 255))
    maroon = mask_count((165, 90, 40), (179, 255, 150))
    guess, conf, obs = "SCENE_STEADY", 0.4, "画面に大きな変化はない"
    if orange + red > 0.075:
        guess, conf, obs = "EXPLOSION", min(1.0, (orange + red) * 8), "画面中央に赤い爆発エフェクトが広がっている"
    elif 0.005 < green < 0.08:
        guess, conf, obs = "WATERMELON_RAIN", min(1.0, green * 20), "空から緑色の丸い物体が大量に降ってきている"
    elif blue > 0.03:
        guess, conf, obs = "GRAVITY_FLIP", min(1.0, blue * 10), "青い線が斜めに走り、重力が反転したように見える"
    elif purple > 0.040:
        guess, conf, obs = "REVEAL", min(1.0, purple * 12), "暗いフードの人物の目が赤く光っている"
    elif cyan > 0.008 and purple < 0.0012:
        guess, conf, obs = "POWERUP", min(1.0, cyan * 35), "シアン色に光る丸いアイテムが浮いている"
    elif cyan > 0.008:
        guess, conf, obs = "MIRROR_TURN", min(1.0, cyan * 40), "シアン色の光線が鏡のようなものに反射している"
    elif purple > 0.012:
        guess, conf, obs = "AMBUSH", min(1.0, purple * 15), "画面右から紫の三角の集団が迫ってきている"
    elif yellow > 0.010:
        guess, conf, obs = "CHEST_OPENS", min(1.0, yellow * 20), "黄色く光る箱のようなものが開いている"
    elif red > 0.004 and orange < 0.004:
        guess, conf, obs = "TIME_LOW", min(1.0, red * 40), "赤い円形のタイマーのようなものが表示されている"
    elif orange > 0.008 and red > 0.008:
        guess, conf, obs = "TRAP", min(1.0, orange * 15), "画面下に尖った罠のようなものが並んでいる"
    elif orange > 0.008:
        guess, conf, obs = "RESOURCE", min(1.0, orange * 20), "橙色の丸い資源のようなものが複数並んでいる"
    elif maroon > 0.02:
        guess, conf, obs = "BOSS_JUMP", min(1.0, maroon * 15), "画面上部に大きな赤黒い影が現れた"
    diff = 0.0; hist = 0.0
    if prev_img is not None:
        parr = np.array(prev_img.convert("RGB"))
        diff = float(np.abs(roi.astype(np.float32) - parr[100:H - 20, :, :].astype(np.float32)).mean() / 255.0)
        h1 = np.histogram(roi[:, :, 0], bins=16, range=(0, 255))[0].astype(np.float32); h2 = np.histogram(parr[100:H - 20, :, :][:, :, 0], bins=16, range=(0, 255))[0].astype(np.float32)
        hist = float(1 - (h1 @ h2) / ((np.linalg.norm(h1) * np.linalg.norm(h2)) + 1e-6))
    return {"event_guess": guess, "observation": obs, "confidence": round(float(conf), 3), "pixel_diff": round(diff, 4),
            "hist_change": round(hist, 4), "change_score": round(max(diff * 4, hist), 4)}


def evaluate_perception(seeds=(1, 2, 3, 4)):
    rows = []
    for genre in EVENTS:
        for seed in seeds:
            g, sd, dur, evs = make_episode(genre, seed, 6, 60.0)
            prev = None
            for ev in evs:
                img = render_frame(ev, ev.t, 0, None)
                p = perceive_frame(prev, img)
                rows.append({"genre": genre, "code": ev.code, "visual": ev.visual, "guess": p["event_guess"], "conf": p["confidence"], "diff": p["pixel_diff"]})
                prev = img
    # map visual/code aliases where detector returns related visual class (exact code match by event->visual mapping)
    visual_to_guess = {"boss": "BOSS_JUMP", "explosion": "EXPLOSION", "watermelon": "WATERMELON_RAIN", "chest": "CHEST_OPENS", "laser": "MIRROR_TURN", "ambush": "AMBUSH", "reveal": "REVEAL", "flip": "GRAVITY_FLIP", "trap": "TRAP", "powerup": "POWERUP", "resource": "RESOURCE", "timer": "TIME_LOW"}
    exact = sum(1 for r in rows if visual_to_guess.get(r["visual"]) == r["guess"])
    return {"n_frames": len(rows), "exact_label_accuracy": round(exact / max(1, len(rows)), 4), "details": rows}


if __name__ == "__main__":
    import json, sys
    r = evaluate_perception()
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("results/perception_a3.json")
    out.write_text(json.dumps(r, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("PERCEPTION", r["n_frames"], r["exact_label_accuracy"])

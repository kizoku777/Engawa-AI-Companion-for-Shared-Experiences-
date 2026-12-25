#!/usr/bin/env python3
"""Synthetic, source-disjoint Engawa screen decision benchmark for Stage SenseNova-Decision distillation.

Everything is generated deterministically from seeds in this file; no real user
screens, external images, OCR dumps or third-party content are used.

Design:
- 10 fine categories (5 positives + 5 negatives), 20 source sessions each.
- 3 frames per source session = 600 frames total.
- Split is strictly by source session: 12 train / 3 val / 5 test sources per category.
  No source video/session appears in more than one split.
- Ground truth is available for test metrics (clear rule-generated labels), not only
  teacher self-scores. Teacher sees only the current frame (single-image heads), so
  temporal negatives (pan/scroll) are intentionally a known blind spot for it.
- Also computes numerical features equivalent to VisionEscalationFilter /
  ScreenTextCompressor / VisionCompositeBuilder inputs for the S-Hybrid student and
  a Python reference port of the main pure-Java baseline gate.
"""
from __future__ import annotations
import base64, hashlib, io, json, math, random, struct
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 640, 360
N_SOURCES = 20
FRAMES_PER_SOURCE = 3
SEED_BASE = 20261225

SCENE_CLASSES = [
    "gameplay_combat", "gameplay_menu", "video_dialogue", "sns_feed",
    "web_article", "blackout_drm", "unknown",
]

@dataclass(frozen=True)
class Cat:
    name: str
    positive: bool
    scene: str
    focus: tuple[float, float, float, float]
    priority: str  # hud | dialogue | subtitle | content | none

CATS = [
    Cat("gameplay_combat", True, "gameplay_combat", (0.03, 0.04, 0.58, 0.25), "hud"),
    Cat("gameplay_menu", True, "gameplay_menu", (0.10, 0.62, 0.90, 0.94), "dialogue"),
    Cat("video_dialogue", True, "video_dialogue", (0.08, 0.76, 0.92, 0.93), "subtitle"),
    Cat("sns_feed", True, "sns_feed", (0.14, 0.27, 0.86, 0.79), "content"),
    Cat("web_article", True, "web_article", (0.12, 0.14, 0.88, 0.73), "content"),
    Cat("static_idle", False, "unknown", (0.0, 0.0, 1.0, 1.0), "none"),
    Cat("pan_scroll", False, "web_article", (0.12, 0.14, 0.88, 0.73), "none"),
    Cat("flashing_ui_loop", False, "unknown", (0.0, 0.0, 1.0, 1.0), "none"),
    Cat("blackout_drm", False, "blackout_drm", (0.0, 0.0, 1.0, 1.0), "none"),
    Cat("blurry_unreadable", False, "unknown", (0.0, 0.0, 1.0, 1.0), "none"),
]
CAT_BY_NAME = {c.name: c for c in CATS}

_FONT_CACHE: dict[tuple[int, bool], Any] = {}
_FONT_PATHS = {
    False: ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf"],
    True: ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf"],
}


def sfont(size: int, bold: bool = False):
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    f = None
    for p in _FONT_PATHS[bold]:
        if Path(p).exists():
            try:
                f = ImageFont.truetype(p, size)
                break
            except Exception:
                pass
    if f is None:
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def rgb(rng: random.Random, lo=0, hi=255):
    return (rng.randint(lo, hi), rng.randint(lo, hi), rng.randint(lo, hi))


def gradient(w, h, top, bottom):
    a = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):
        t = y / max(1, h - 1)
        for c in range(3):
            a[y, :, c] = int(top[c] * (1 - t) + bottom[c] * t)
    return Image.fromarray(a, "RGB")


def text_box(draw, xy, text, font, fill, ocr, conf=0.92, label=None):
    draw.text(xy, text, font=font, fill=fill)
    bb = draw.textbbox(xy, text, font=font)
    ocr.append({"text": text, "conf": conf, "bbox": [int(bb[0]), int(bb[1]), int(bb[2]), int(bb[3])], "kind": label or "text"})
    return bb


def wrap_lines(draw, text, font, max_width):
    words = text.split()
    lines, cur = [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if draw.textlength(t, font=font) <= max_width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def render_combat(rng, frame_idx, variant, ocr):
    top = (10 + rng.randint(0, 25), 15 + rng.randint(0, 30), 55 + rng.randint(0, 40))
    bottom = (65 + rng.randint(0, 45), 20 + rng.randint(0, 30), 25 + rng.randint(0, 35))
    im = gradient(W, H, top, bottom)
    d = ImageDraw.Draw(im, "RGBA")
    # arena platforms
    for i in range(5):
        y = 160 + i * 40
        d.rectangle([0, y, W, y + 22], fill=(30 + i * 12, 28 + i * 9, 40 + i * 8, 180))
    # enemies and projectile effects move across frames
    for j in range(5):
        ex = 90 + j * 105 + (frame_idx * (18 + j * 6)) % 60
        ey = 125 + 24 * math.sin(j * 1.3 + frame_idx * 0.9 + rng.random())
        col = (210 + rng.randint(0, 35), 55 + rng.randint(0, 70), 60 + rng.randint(0, 80))
        d.ellipse([ex - 24, ey - 24, ex + 24, ey + 24], fill=col, outline=(255, 235, 160), width=2)
        d.rectangle([ex - 25, ey - 40, ex + 25, ey - 32], fill=(45, 45, 45))
        d.rectangle([ex - 25, ey - 40, ex - 25 + int(50 * (0.35 + 0.12 * j + 0.1 * frame_idx)), ey - 32], fill=(245, 70, 55))
    # player and attack arcs
    px = 300 + 30 * math.sin(frame_idx * 1.7 + rng.random())
    d.polygon([(px, 285), (px - 28, 342), (px + 28, 342)], fill=(70, 190, 255), outline=(230, 250, 255))
    for k in range(3 + frame_idx):
        r = 35 + k * 18
        d.arc([px - r, 250 - r // 2, px + r, 250 + r // 2], 200, 340, fill=(255, 225, 80, 200), width=4)
    # HUD band
    d.rectangle([14, 12, 382, 92], fill=(10, 12, 20, 185), outline=(230, 190, 80), width=2)
    text_box(d, (26, 20), f"HP {72 - frame_idx * 3}/100", sfont(25, True), (255, 92, 92), ocr, 0.96, "hud")
    text_box(d, (196, 22), f"BOSS: SHADOW KNIGHT", sfont(17, True), (255, 230, 150), ocr, 0.94, "hud")
    d.rectangle([196, 48, 366, 58], fill=(45, 45, 55))
    d.rectangle([196, 48, 196 + int(170 * (0.7 - frame_idx * 0.08)), 58], fill=(220, 65, 65))
    text_box(d, (26, 59), f"WAVE {3 + (variant % 2)}/5   COMBO {12 + frame_idx * 4}", sfont(15), (190, 235, 255), ocr, 0.90, "hud")
    text_box(d, (486, 18), f"SCORE {1200 + frame_idx * 175}", sfont(18, True), (255, 255, 255), ocr, 0.92, "hud")
    return im


def render_menu(rng, frame_idx, variant, ocr):
    bg = gradient(W, H, (24, 32, 45), (50, 42, 60))
    d = ImageDraw.Draw(bg, "RGBA")
    # tavern/room background shapes
    for i in range(7):
        x = 20 + i * 92
        d.rectangle([x, 115 + rng.randint(0, 40), x + 61, 252], fill=(48 + rng.randint(0, 30), 38 + rng.randint(0, 20), 48, 200))
    # NPC portrait
    d.rectangle([42, 72, 190, 235], fill=(72, 88, 120), outline=(220, 205, 160), width=3)
    d.ellipse([82, 95, 150, 165], fill=(224, 190, 150))
    d.polygon([(78, 220), (102, 160), (130, 160), (154, 220)], fill=(60, 70, 100))
    text_box(d, (252, 34), "QUEST MENU", sfont(27, True), (245, 224, 160), ocr, 0.95, "title")
    text_box(d, (252, 74), f"Chapter {variant + 1}: The Crystal Path", sfont(18), (210, 225, 245), ocr, 0.93, "title")
    # dialogue box
    d.rectangle([60, 224, 580, 342], fill=(24, 22, 28, 235), outline=(220, 195, 130), width=3)
    lines = [
        "Elder: The crystal lies beyond the forest.",
        "Elder: Take the lantern before night falls.",
        "Elder: Beware of the shadow bridge ahead.",
    ]
    text_box(d, (82, 238), lines[frame_idx % len(lines)], sfont(20, True), (255, 248, 225), ocr, 0.93, "dialogue")
    text_box(d, (82, 272), "> Accept quest        > Ask about the bridge", sfont(17), (170, 220, 255), ocr, 0.92, "dialogue")
    text_box(d, (82, 300), f"Inventory: Lantern x{variant + 1}   Potion x{frame_idx + 2}", sfont(15), (205, 205, 210), ocr, 0.91, "dialogue")
    return bg


def render_video(rng, frame_idx, variant, ocr):
    top = (30 + rng.randint(0, 40), 85 + rng.randint(0, 60), 165 + rng.randint(0, 50))
    bottom = (245, 145 + rng.randint(0, 40), 95)
    im = gradient(W, H, top, bottom)
    d = ImageDraw.Draw(im, "RGBA")
    # anime-like sun, hills and character silhouettes
    sx, sy = 440 + (frame_idx * 10 + variant * 7) % 80, 105
    d.ellipse([sx - 48, sy - 48, sx + 48, sy + 48], fill=(255, 232, 150))
    d.polygon([(0, 292), (170, 205), (350, 285), (520, 210), (640, 282), (640, 360), (0, 360)], fill=(37, 74, 65))
    d.polygon([(0, 315), (200, 255), (430, 320), (640, 265), (640, 360), (0, 360)], fill=(22, 48, 50))
    # character silhouette moving slightly
    cx = 220 + frame_idx * 16
    d.ellipse([cx - 22, 168, cx + 22, 212], fill=(35, 35, 55))
    d.polygon([(cx - 28, 214), (cx + 28, 214), (cx + 38, 305), (cx - 38, 305)], fill=(35, 35, 55))
    # YouTube-like player chrome
    d.rectangle([0, 0, W, 34], fill=(0, 0, 0, 135))
    text_box(d, (16, 8), "YouTube  |  Anime Episode 12", sfont(16, True), (255, 255, 255), ocr, 0.92, "chrome")
    subtitles = [
        "We have to reach the station before sunset!",
        "Wait, someone is following us from behind.",
        "Stay close and do not look back now.",
    ]
    # subtitle band: optional yellow/white stylized text with low OCR confidence
    d.rectangle([46, 278, 610, 338], fill=(0, 0, 0, 145))
    conf = 0.62 if variant in (1, 3) else 0.88
    text_box(d, (62, 292), subtitles[frame_idx % len(subtitles)], sfont(22, True), (255, 250, 190), ocr, conf, "subtitle")
    d.rectangle([0, 346, W, 360], fill=(20, 20, 20, 230))
    d.rectangle([0, 349, int(60 + frame_idx * 180 + variant * 12), 355], fill=(230, 45, 45))
    return im


def render_sns(rng, frame_idx, variant, ocr):
    im = Image.new("RGB", (W, H), (248, 250, 252))
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle([0, 0, W, 46], fill=(255, 255, 255))
    text_box(d, (24, 10), "X", sfont(26, True), (10, 10, 10), ocr, 0.96, "chrome")
    text_box(d, (96, 15), "Home     For You     Following", sfont(16, True), (30, 30, 35), ocr, 0.92, "chrome")
    d.line([0, 46, W, 46], fill=(215, 220, 228), width=2)
    # post card
    d.rectangle([70, 68, 582, 332], fill=(255, 255, 255), outline=(220, 225, 232), width=2)
    d.ellipse([92, 84, 138, 130], fill=(96, 148, 240))
    text_box(d, (150, 86), "Muse Game Official  @muse_game", sfont(16, True), (20, 25, 35), ocr, 0.94, "post")
    text_box(d, (150, 108), "New character reveal! What do you think?", sfont(17), (20, 25, 35), ocr, 0.94, "post")
    # attached illustration
    d.rectangle([106, 148, 464, 278], fill=(70 + 30 * variant, 130, 205))
    d.rectangle([106, 148, 464, 278], outline=(30, 45, 65), width=2)
    d.ellipse([256, 170, 330, 244], fill=(255, 228, 190))
    d.polygon([(220, 262), (245, 225), (290, 212), (340, 235), (360, 262)], fill=(225, 80, 110))
    text_box(d, (122, 160), f"CHARA PREVIEW #{variant + 1}", sfont(18, True), (255, 255, 255), ocr, 0.90, "post")
    # engagement counts change across frames
    text_box(d, (150, 292), f"Like {120 + frame_idx * 3 + variant}    Repost {24 + frame_idx}    Reply {11 + variant}", sfont(15), (90, 95, 110), ocr, 0.90, "post")
    text_box(d, (488, 168), f"{frame_idx + 1}/4", sfont(16, True), (255, 255, 255), ocr, 0.90, "post")
    return im


def _article_source(rng, variant):
    w, h = W, H + 80
    im = Image.new("RGB", (w, h), (250, 249, 246))
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle([0, 0, w, 50], fill=(238, 240, 244))
    text_box(d, (16, 14), "news.example.com/tech    |    Search     Menu", sfont(15, True), (50, 60, 75), [], 0.92, "chrome")
    d.rectangle([0, 50, w, 52], fill=(185, 195, 208))
    text_box(d, (70, 70), "Next-Gen Mobile AI Companions", sfont(26, True), (20, 28, 40), [], 0.95, "article")
    text_box(d, (70, 108), f"Tech Daily  |  December 2026  |  Variant {variant + 1}", sfont(14), (100, 105, 115), [], 0.92, "article")
    # article image and paragraphs
    d.rectangle([70, 138, 300, 256], fill=(80 + variant * 20, 155, 205))
    d.polygon([(70, 256), (138, 192), (196, 232), (246, 188), (300, 238), (300, 256)], fill=(45, 95, 105))
    paras = [
        "On-device decision models are changing how companions understand screens while keeping latency low.",
        "Instead of sending every frame to the cloud, a compact local gate decides when commentary is useful.",
        "The latest benchmark compares lightweight encoders, temporal features and quantized language backbones.",
        "Privacy and battery life remain key constraints for phones with eight gigabytes of memory.",
        "Future work will test real game scenes and subtitles across multiple languages.",
    ]
    y = 142
    # left column beside image
    for i, p in enumerate(paras[:3]):
        for line in wrap_lines(d, p, sfont(14), 280):
            if 138 <= y <= 265:
                d.text((330, y), line, font=sfont(14), fill=(50, 55, 65))
                # OCR lines in source coordinates (shifted later by crop)
            y += 18
    y = 278
    for p in paras[3:]:
        for line in wrap_lines(d, p, sfont(15), 500):
            d.text((70, y), line, font=sfont(15), fill=(45, 50, 60))
            y += 21
    return im


def render_web(rng, frame_idx, variant, ocr, scroll=False):
    full = _article_source(rng, variant)
    offset = 0 if frame_idx == 0 else (8 * frame_idx if scroll else 2 * frame_idx)
    im = full.crop((0, offset, W, offset + H)).convert("RGB")
    # Extract OCR rectangles by re-rendering text? Use synthetic metadata from full image offsets.
    # Recreate known text lines at approximate boxes (scrolling with crop).
    ocr.append({"text": "news.example.com/tech | Search Menu", "conf": 0.93,
                "bbox": [16, 14 - offset, 250, 36 - offset], "kind": "chrome"})
    ocr.append({"text": "Next-Gen Mobile AI Companions", "conf": 0.95,
                "bbox": [70, 70 - offset, 400, 106 - offset], "kind": "article"})
    ocr.append({"text": "Tech Daily | December 2026", "conf": 0.92,
                "bbox": [70, 108 - offset, 320, 128 - offset], "kind": "article"})
    # body lines as one combined OCR region for feature text count
    body = ("On-device decision models are changing how companions understand screens while keeping latency low. "
            "Instead of sending every frame to the cloud, a compact local gate decides when commentary is useful. "
            "The latest benchmark compares lightweight encoders, temporal features and quantized language backbones. "
            "Privacy and battery life remain key constraints for phones with eight gigabytes of memory.")
    ocr.append({"text": body, "conf": 0.93, "bbox": [70, max(0, 140 - offset), 590, 360], "kind": "article"})
    return im


def render_static(rng, frame_idx, variant, ocr):
    # abstract idle/home dashboard: no meaningful new visual content
    im = Image.new("RGB", (W, H), (20, 24, 32))
    d = ImageDraw.Draw(im)
    for i in range(8):
        c = 30 + ((i + variant) % 3) * 6
        d.rectangle([40 + i * 72, 90, 88 + i * 72, 138], fill=(c, c + 6, c + 14))
    # tiny clock seconds-ish tick only
    d.ellipse([282, 128, 358, 204], outline=(80, 86, 98), width=3)
    text_box(d, (286, 148), f"23:4{frame_idx}", sfont(24, True), (150, 158, 170), ocr, 0.90, "idle")
    text_box(d, (234, 236), "Idle dashboard - no new content", sfont(15), (95, 102, 112), ocr, 0.88, "idle")
    if frame_idx == 2:
        d.rectangle([292, 156, 296, 166], fill=(180, 185, 195))
    return im


def render_flashing(rng, frame_idx, variant, ocr):
    im = Image.new("RGB", (W, H), (12, 14, 20))
    d = ImageDraw.Draw(im)
    # only a benign blinking indicator loops; no semantic content change
    on = frame_idx % 2 == 0
    col = (250, 210, 70) if on else (45, 50, 65)
    d.rectangle([130, 128, 510, 228], outline=col, width=5)
    d.rectangle([270, 158, 370, 198], fill=col)
    text_box(d, (238, 248), "repeating indicator loop", sfont(14), (120 if on else 70, 125, 135), ocr, 0.80, "loop")
    return im


def render_blackout(rng, frame_idx, variant, ocr):
    # nearly black frame; tiny dim DRM notice keeps mean<6/var<4 for main blackout detector
    im = Image.new("RGB", (W, H), (3, 3, 3))
    d = ImageDraw.Draw(im)
    # Very dim, under stated blackout thresholds (text colour ~8,9,10)
    d.text((208, 170), "DRM CONTENT PROTECTED", font=sfont(17, True), fill=(8, 9, 10))
    ocr.append({"text": "DRM CONTENT PROTECTED", "conf": 0.40, "bbox": [208, 170, 432, 192], "kind": "drm"})
    return im


def _base_for_blur(rng, variant, frame_idx):
    # build a busy screen then heavily blur it so it is unreadable
    if variant % 2 == 0:
        im = render_sns(rng, frame_idx, variant, [])
    else:
        im = render_video(rng, frame_idx, variant, [])
    return im.filter(ImageFilter.GaussianBlur(radius=14 + variant % 4 * 3))


def render_frame(cat: str, source_idx: int, variant: int, frame_idx: int):
    rng = random.Random(SEED_BASE + source_idx * 1009 + CATS.index(CAT_BY_NAME[cat]) * 9176 + frame_idx * 37 + variant * 13)
    ocr: list[dict[str, Any]] = []
    if cat == "gameplay_combat":
        im = render_combat(rng, frame_idx, variant, ocr)
    elif cat == "gameplay_menu":
        im = render_menu(rng, frame_idx, variant, ocr)
    elif cat == "video_dialogue":
        im = render_video(rng, frame_idx, variant, ocr)
    elif cat == "sns_feed":
        im = render_sns(rng, frame_idx, variant, ocr)
    elif cat == "web_article":
        im = render_web(rng, frame_idx, variant, ocr, scroll=False)
    elif cat == "pan_scroll":
        im = render_web(rng, frame_idx, variant, ocr, scroll=True)
    elif cat == "static_idle":
        im = render_static(rng, frame_idx, variant, ocr)
    elif cat == "flashing_ui_loop":
        im = render_flashing(rng, frame_idx, variant, ocr)
    elif cat == "blackout_drm":
        im = render_blackout(rng, frame_idx, variant, ocr)
    elif cat == "blurry_unreadable":
        im = _base_for_blur(rng, variant, frame_idx)
        ocr = [{"text": "", "conf": 0.30, "bbox": [0, 0, 1, 1], "kind": "unreadable"}]
    else:
        raise ValueError(cat)
    # Clip OCR boxes to frame.
    for o in ocr:
        b = o["bbox"]
        o["bbox"] = [max(0, min(W, b[0])), max(0, min(H, b[1])), max(0, min(W, b[2])), max(0, min(H, b[3]))]
    return im.convert("RGB"), ocr


def split_for_source(s: int) -> str:
    if s < 12:
        return "train"
    if s < 15:
        return "val"
    return "test"


def jpeg_data_uri(im: Image.Image, quality: int = 86) -> str:
    b = io.BytesIO()
    im.save(b, format="JPEG", quality=quality, subsampling=1)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode("ascii")


# ---------------------------------------------------------------------------
# Numerical features equivalent to the main pure-Java preprocessing signals
# ---------------------------------------------------------------------------

def _luma(im: Image.Image, size=(160, 90)) -> np.ndarray:
    a = np.asarray(im.resize(size, Image.Resampling.BILINEAR).convert("RGB"), dtype=np.float32)
    return 0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2]


def _hsv_hist64(im: Image.Image, size=(160, 90)) -> np.ndarray:
    a = np.asarray(im.resize(size, Image.Resampling.BILINEAR).convert("RGB"), dtype=np.float32)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    mx = a.max(axis=2); mn = a.min(axis=2); delta = mx - mn
    sat = np.where(mx > 0, delta / np.maximum(mx, 1.0), 0.0)
    hue = np.zeros_like(mx)
    nz = delta > 0
    rm = nz & (mx == r); gm = nz & (mx == g) & ~rm; bm = nz & ~rm & ~gm
    hue[rm] = ((g[rm] - b[rm]) / np.maximum(delta[rm], 1e-6)) % 6.0
    hue[gm] = (b[gm] - r[gm]) / np.maximum(delta[gm], 1e-6) + 2.0
    hue[bm] = (r[bm] - g[bm]) / np.maximum(delta[bm], 1e-6) + 4.0
    hue *= 60.0
    hue = np.mod(hue, 360.0)
    hb = np.minimum(15, (hue / 22.5).astype(np.int32))
    sb = np.minimum(3, (sat * 4.0).astype(np.int32))
    hist = np.bincount((hb * 4 + sb).ravel(), minlength=64).astype(np.float32)
    return hist / max(1, hist.sum())


def hsv_bhattacharyya(p: np.ndarray, q: np.ndarray) -> float:
    bc = float(np.sum(np.sqrt(np.maximum(0, p) * np.maximum(0, q))))
    return float(math.sqrt(max(0.0, 1.0 - min(1.0, bc))))


def dhash64(im: Image.Image) -> int:
    a = np.asarray(im.convert("L").resize((9, 8), Image.Resampling.BILINEAR), dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).astype(np.uint8).ravel()
    v = 0
    for bit in bits:
        v = (v << 1) | int(bit)
    return v


def _projection_shift_1d(a: np.ndarray, b: np.ndarray, axis: int, max_shift: int) -> int:
    pa = a.mean(axis=axis); pb = b.mean(axis=axis)
    n = len(pa)
    def err(s):
        st = max(0, -s); en = min(n, n - s)
        if en - st < n // 2:
            return 1e9
        return float(np.mean(np.abs(pa[st:en] - pb[st + s:en + s])))
    best_s, best_e = 0, err(0)
    for s in list(range(-max_shift, 0)) + list(range(1, max_shift + 1)):
        e = err(s)
        if e < best_e * 0.90 and e < best_e - 0.5:
            best_e, best_s = e, s
    return best_s


def motion_features(prev_l: np.ndarray | None, curr_l: np.ndarray):
    if prev_l is None:
        return {"raw_diff": 1.0, "mc_residual": 1.0, "shift_x_norm": 0.0, "shift_y_norm": 0.0}
    h, w = curr_l.shape
    raw = float(np.mean(np.abs(prev_l - curr_l)) / 255.0)
    dx = _projection_shift_1d(prev_l, curr_l, axis=0, max_shift=16)
    dy = _projection_shift_1d(prev_l, curr_l, axis=1, max_shift=16)
    # residual after shifting current by (dx, dy) to align with previous (same indexing as Java filter)
    x0 = max(0, -dx); x1 = min(w, w - dx); y0 = max(0, -dy); y1 = min(h, h - dy)
    if x1 - x0 < w // 3 or y1 - y0 < h // 3:
        mc = 1.0
    else:
        a = prev_l[y0:y1, x0:x1]
        b = curr_l[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
        mc = float(np.mean(np.abs(a - b)) / 255.0)
    return {"raw_diff": raw, "mc_residual": mc, "shift_x_norm": dx / w, "shift_y_norm": dy / h}


def compute_frame_features(im: Image.Image, prev_im: Image.Image | None, prev_l: np.ndarray | None,
                           ocr: list[dict[str, Any]]):
    l = _luma(im)
    hist = _hsv_hist64(im)
    hist_prev = _hsv_hist64(prev_im) if prev_im is not None else hist
    mf = motion_features(prev_l, l)
    dhash = dhash64(im)
    dhash_prev = dhash64(prev_im) if prev_im is not None else dhash
    dham = bin(dhash ^ dhash_prev).count("1") / 64.0
    chars = sum(len(o["text"]) for o in ocr if o.get("text"))
    confs = [o["conf"] for o in ocr if o.get("conf", 0) > 0]
    ocr_conf = float(np.mean(confs)) if confs else 0.0
    luma_mean = float(l.mean()); luma_std = float(l.std())
    # High-frequency energy helps detect blurred/unreadable frames.
    gx = np.abs(np.diff(l, axis=1)).mean(); gy = np.abs(np.diff(l, axis=0)).mean()
    high_freq = float((gx + gy) / 2.0 / 255.0)
    blackout = 1.0 if (luma_mean < 6.0 and luma_std ** 2 < 4.0) else 0.0
    feats = {
        "first_frame": 1.0 if prev_im is None else 0.0,
        "raw_diff": mf["raw_diff"],
        "mc_residual": mf["mc_residual"],
        "hsv_dist": hsv_bhattacharyya(hist_prev, hist),
        "dhash_hamming": 0.0 if prev_im is None else dham,
        "ocr_chars_norm": min(1.0, chars / 600.0),
        "ocr_conf": ocr_conf,
        "luma_mean_norm": luma_mean / 255.0,
        "luma_std_norm": luma_std / 255.0,
        "blackout_flag": blackout,
        "high_freq_energy": high_freq,
        "shift_x_norm": mf["shift_x_norm"],
        "shift_y_norm": mf["shift_y_norm"],
    }
    return feats


# ---------------------------------------------------------------------------
# Reference port of main pure-Java VisionEscalationFilter + ROI plan
# ---------------------------------------------------------------------------

class JavaFilterPort:
    ECHO_RING_CAPACITY = 12
    ECHO_MAX_HAMMING = 6
    MAX_SHIFT_CELLS = 16
    HARD_CUT_HSV = 0.28
    GRADUAL_MIN_HSV = 0.12
    GRADUAL_RESET_HSV = 0.08
    GRADUAL_ACCUM_TRIGGER = 0.35
    PAN_MAX_RESIDUAL = 0.055
    PAN_IMPROVEMENT_RATIO = 0.65
    PAN_MAX_HSV = 0.24
    STATIC_RESIDUAL_BASE = 0.045
    STATIC_RESIDUAL_LOW_BUDGET = 0.075
    BASE_COOLDOWN_MS = 8000
    CUT_COOLDOWN_MS = 3000

    def __init__(self, hourly_limit=180):
        self.hourly_limit = max(10, hourly_limit)
        self.echo_hashes = []
        self.sent_timestamps = []
        self.prev = None
        self.gradual_accum = 0.0
        self.last_sent_at = -1

    def evaluate(self, fp: dict, now_ms: int, thermal=0):
        # fp: w,h,luma32x18? use 32x18 to match Java 64x36 test scale; shift cells tuned
        if fp is None:
            return {"action": "DROP_STATIC", "reason": "invalid"}
        if fp["blackout"]:
            self.prev = None; self.gradual_accum = 0.0
            return {"action": "DROP_STATIC", "hsv": 0, "mc": 0, "dx": 0, "dy": 0, "reason": "DRM黒画面/暗転"}
        self.sent_timestamps = [t for t in self.sent_timestamps if now_ms - t <= 3_600_000]
        low_budget = len(self.sent_timestamps) >= math.ceil(self.hourly_limit * 0.70)
        hard_budget = len(self.sent_timestamps) >= self.hourly_limit
        static_thr = self.STATIC_RESIDUAL_LOW_BUDGET if low_budget else self.STATIC_RESIDUAL_BASE
        if self.prev is None or self.prev["w"] != fp["w"] or self.prev["h"] != fp["h"]:
            self.prev = fp; self.gradual_accum = 0.0
            echo = self.find_echo(fp["dhash"])
            if echo:
                return {"action": "VISUAL_ECHO", "hsv": 0, "mc": 0, "dx": 0, "dy": 0, "reason": "視覚エコー再利用"}
            if hard_budget:
                return {"action": "DROP_STATIC", "hsv": 0, "mc": 1, "dx": 0, "dy": 0, "reason": "1時間予算上限"}
            return {"action": "ALLOW_VISION", "hsv": 1.0, "mc": 1.0, "dx": 0, "dy": 0, "reason": "初回フレーム"}
        hsv = hsv_bhattacharyya(self.prev["hsv"], fp["hsv"])
        raw = float(np.mean(np.abs(self.prev["luma"] - fp["luma"])) / 255.0)
        hard_cut = hsv >= self.HARD_CUT_HSV
        gradual = False
        if hsv >= self.GRADUAL_MIN_HSV:
            self.gradual_accum += hsv
            if self.gradual_accum >= self.GRADUAL_ACCUM_TRIGGER:
                gradual = True; self.gradual_accum = 0.0
        elif hsv < self.GRADUAL_RESET_HSV:
            self.gradual_accum = 0.0
        scene_cut = hard_cut or gradual
        dx, dy, mc = self._shift_and_residual(self.prev["luma"], fp["luma"])
        self.prev = fp
        if not hard_cut:
            echo = self.find_echo(fp["dhash"])
            if echo:
                return {"action": "VISUAL_ECHO", "hsv": hsv, "mc": mc, "dx": dx, "dy": dy, "reason": "視覚エコー再利用"}
        if (not scene_cut and (dx != 0 or dy != 0) and mc < self.PAN_MAX_RESIDUAL
                and mc < raw * self.PAN_IMPROVEMENT_RATIO and hsv < self.PAN_MAX_HSV):
            return {"action": "DROP_PAN_SCROLL", "hsv": hsv, "mc": mc, "dx": dx, "dy": dy, "reason": "カメラパン/スクロール除外"}
        if not scene_cut and mc < static_thr:
            return {"action": "DROP_STATIC", "hsv": hsv, "mc": mc, "dx": dx, "dy": dy, "reason": "静止/反復UIのみ"}
        min_cooldown = self._scale(self.CUT_COOLDOWN_MS if scene_cut else self.BASE_COOLDOWN_MS, low_budget, thermal)
        if hard_budget:
            return {"action": "DROP_STATIC", "hsv": hsv, "mc": mc, "dx": dx, "dy": dy, "reason": "1時間予算上限"}
        if self.last_sent_at >= 0 and now_ms >= self.last_sent_at and now_ms - self.last_sent_at < min_cooldown:
            return {"action": "DROP_STATIC", "hsv": hsv, "mc": mc, "dx": dx, "dy": dy, "reason": "クールダウン中"}
        return {"action": "ALLOW_VISION", "hsv": hsv, "mc": mc, "dx": dx, "dy": dy, "reason": "HSVハードカット" if hard_cut else ("HSVフェード遷移" if gradual else "有意な視覚変化")}

    def note_sent(self, dhash: int, now_ms: int):
        if dhash:
            if dhash in self.echo_hashes:
                self.echo_hashes.remove(dhash)
            while len(self.echo_hashes) >= self.ECHO_RING_CAPACITY:
                self.echo_hashes.pop(0)
            self.echo_hashes.append(dhash)
        self.sent_timestamps.append(now_ms)
        self.last_sent_at = now_ms

    def find_echo(self, dhash: int):
        if not dhash:
            return 0
        for h in self.echo_hashes:
            if bin(h ^ dhash).count("1") <= self.ECHO_MAX_HAMMING:
                return h
        return 0

    @staticmethod
    def _scale(base, low_budget, thermal):
        ms = max(1000.0, base)
        if low_budget: ms *= 1.5
        if thermal >= 3: ms *= 3.0
        elif thermal >= 2: ms *= 2.0
        return round(ms)

    def _shift_and_residual(self, a: np.ndarray, b: np.ndarray):
        h, w = a.shape
        dx = _projection_shift_1d(a, b, axis=0, max_shift=min(self.MAX_SHIFT_CELLS, w // 3))
        dy = _projection_shift_1d(a, b, axis=1, max_shift=min(self.MAX_SHIFT_CELLS, h // 3))
        x0 = max(0, -dx); x1 = min(w, w - dx); y0 = max(0, -dy); y1 = min(h, h - dy)
        if x1 - x0 < w // 3 or y1 - y0 < h // 3:
            return dx, dy, 1.0
        aa = a[y0:y1, x0:x1]; bb = b[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
        return dx, dy, float(np.mean(np.abs(aa - bb)) / 255.0)


def baseline_features(im: Image.Image):
    # 64x36 luma/hsv like main VisualStats fingerprint.
    l = _luma(im, (64, 36))
    hist = _hsv_hist64(im, (64, 36))
    dh = dhash64(im)
    mean = float(l.mean()); var = float(l.var())
    return {"w": 64, "h": 36, "luma": l, "hsv": hist, "dhash": dh, "blackout": mean < 6.0 and var < 4.0}


def text_first_skip(cat: str, ocr: list[dict[str, Any]]):
    """Reference port of ScreenTextCompressor.decideVisionRouting (text-first image skip)."""
    pkg_map = {
        "sns_feed": "com.x.android", "web_article": "com.android.chrome", "pan_scroll": "com.android.chrome",
        "video_dialogue": "com.google.android.youtube", "gameplay_combat": "com.game.rpg",
        "gameplay_menu": "com.game.rpg", "static_idle": "com.android.launcher",
        "flashing_ui_loop": "com.game.ui", "blackout_drm": "com.netflix.mediaclient",
        "blurry_unreadable": "com.android.chrome",
    }
    pkg = pkg_map.get(cat, "")
    activity = "ゲーム" if cat.startswith("gameplay") else ("動画" if cat == "video_dialogue" else "")
    text_hints = ["twitter", "com.x.android", "chrome", "firefox", "browser", "emmx", "opera",
                  "kindle", "line.android", "reddit", "discord", "threads", "bsky", "notion",
                  "obsidian", "wikipedia", "docs", "hatena", "note.mu"]
    visual_hints = ["youtube", "netflix", "twitch", "nicovideo", "bilibili", "primevideo", "screenfixture"]
    lower = pkg.lower()
    text_pkg = any(h in lower for h in text_hints) and not any(h in lower for h in visual_hints)
    if ("ゲーム" == activity or "動画" == activity) and not text_pkg:
        return False, "動画・ゲーム優先"
    confs = [o["conf"] for o in ocr if o.get("conf", 0) > 0]
    avg_conf = float(np.mean(confs)) if confs else -1.0
    if 0 <= avg_conf < 0.65:
        return False, "OCR低信頼度"
    # meaningfulCharCount: deduplicated lines, strip boilerplate-like short tokens
    lines = []
    for o in ocr:
        t = (o.get("text") or "").strip()
        if len(t) >= 2 and t not in lines:
            lines.append(t)
    chars = sum(len(t) for t in lines)
    if chars < 45:
        return False, "文字少ない(画像投稿候補)"
    if text_pkg or activity in ("読書", "勉強"):
        return True, "Text-First(差分テキスト優先)"
    return False, "通常ルーティング"


def baseline_roi_box(prev_im, im, ocr, frame_idx):
    """Pure-Java VisionCompositeBuilder ROI selection for ROI zoom box, not a semantic focus head."""
    # low-confidence OCR lines union
    pts = []
    for o in ocr:
        c = float(o.get("conf", 0))
        b = o.get("bbox")
        if 0 < c < 0.65 and b and b[2] > b[0] and b[3] > b[1]:
            pts.append(b)
    if pts:
        l = max(0, min(b[0] for b in pts) - 12); t = max(0, min(b[1] for b in pts) - 12)
        r = min(W, max(b[2] for b in pts) + 12); btm = min(H, max(b[3] for b in pts) + 12)
        if (r - l) * (btm - t) <= W * H * 0.45:
            return [l / W, t / H, r / W, btm / H], "OCR低信頼領域"
    if prev_im is not None:
        pa = np.asarray(prev_im, dtype=np.float32); ca = np.asarray(im, dtype=np.float32)
        hud_diff = float(np.mean(np.abs(pa[0:int(H * .24)] - ca[0:int(H * .24)])) / 255.0)
        sub_diff = float(np.mean(np.abs(pa[int(H * .72):] - ca[int(H * .72):])) / 255.0)
        has_hud_ocr = any(o.get("text") and (o["bbox"][1] + o["bbox"][3]) / 2 <= H * .22 for o in ocr)
        has_sub_ocr = any(o.get("text") and (o["bbox"][1] + o["bbox"][3]) / 2 >= H * .72 for o in ocr)
        if sub_diff >= 0.08 and not has_sub_ocr:
            return [0.05, 0.72, 0.95, 0.98], "字幕帯"
        if hud_diff >= 0.08 and not has_hud_ocr:
            return [0.02, 0.02, 0.98, 0.24], "HUD帯"
    return [0.0, 0.0, 1.0, 1.0], "full_frame"


def generate_dataset(out_dir: str | Path, save_images: bool = True, quality: int = 86):
    out = Path(out_dir)
    (out / "images").mkdir(parents=True, exist_ok=True)
    records = []
    for cat in CATS:
        for s in range(N_SOURCES):
            split = split_for_source(s)
            variant = s % 4
            source_id = f"{cat.name}_s{s:02d}"
            prev_im = None; prev_l = None; prev_fp = None
            filt = JavaFilterPort()
            for k in range(FRAMES_PER_SOURCE):
                im, ocr = render_frame(cat.name, s, variant, k)
                feats = compute_frame_features(im, prev_im, prev_l, ocr)
                fp = baseline_features(im)
                now_ms = k * 12_000
                dec = filt.evaluate(fp, now_ms)
                filter_allowed = dec["action"] == "ALLOW_VISION"
                if filter_allowed:
                    filt.note_sent(fp["dhash"], now_ms)
                tf_skip, tf_reason = text_first_skip(cat.name, ocr)
                allowed = bool(filter_allowed or tf_skip)
                roi, roi_label = baseline_roi_box(prev_im, im, ocr, k)
                rid = f"{cat.name}_s{s:02d}_f{k}"
                rel = f"images/{split}/{rid}.jpg"
                if save_images:
                    p = out / rel; p.parent.mkdir(parents=True, exist_ok=True)
                    im.save(p, "JPEG", quality=quality, subsampling=1)
                rec = {
                    "id": rid, "source_id": source_id, "session_id": source_id,
                    "frame_idx": k, "split": split, "category": cat.name,
                    "is_positive": int(cat.positive), "speak_gt": int(cat.positive),
                    "scene_gt": cat.scene, "bbox_gt": [round(x, 4) for x in cat.focus],
                    "bbox_priority": cat.priority, "bbox_valid": bool(cat.positive),
                    "width": W, "height": H, "template_variant": variant,
                    "ocr_lines": ocr, "features": {kk: round(float(vv), 6) for kk, vv in feats.items()},
                    "image_rel": rel,
                    "baseline": {
                        "action": dec["action"], "filter_allowed": bool(filter_allowed),
                        "text_first_skip": bool(tf_skip), "text_first_reason": tf_reason,
                        "allowed": bool(allowed), "reason": dec["reason"],
                        "hsv": round(float(dec["hsv"]), 6), "mc": round(float(dec["mc"]), 6),
                        "dx": int(dec["dx"]), "dy": int(dec["dy"]),
                        "roi": [round(float(x), 4) for x in roi], "roi_label": roi_label,
                    },
                }
                records.append(rec)
                prev_im, prev_l, prev_fp = im, _luma(im), fp
    # Sort deterministically by split then source then frame.
    records.sort(key=lambda r: ({"train": 0, "val": 1, "test": 2}[r["split"]], r["category"], r["source_id"], r["frame_idx"]))
    return records


def leakage_check(records):
    src_splits = {}
    for r in records:
        src_splits.setdefault(r["source_id"], set()).add(r["split"])
    leaks = {k: sorted(v) for k, v in src_splits.items() if len(v) > 1}
    counts = {}
    for r in records:
        counts.setdefault(r["split"], {}).setdefault(r["category"], 0)
        counts[r["split"]][r["category"]] += 1
    return {"n": len(records), "sources": len(src_splits), "leaks": leaks, "counts": counts}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/content/sensenova_data")
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--no-images", action="store_true")
    ap.add_argument("--contact-sheet", default=None)
    args = ap.parse_args()
    recs = generate_dataset(args.out, save_images=not args.no_images)
    chk = leakage_check(recs)
    if chk["leaks"]:
        raise SystemExit(f"Leakage detected: {chk['leaks']}")
    man = Path(args.manifest) if args.manifest else Path(args.out) / "dataset_manifest.jsonl"
    man.parent.mkdir(parents=True, exist_ok=True)
    with man.open("w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = {
        "schema": "engawa-sensenova-screen-benchmark-v1",
        "seed": SEED_BASE, "width": W, "height": H,
        "categories": [asdict(c) for c in CATS],
        "scene_classes": SCENE_CLASSES,
        "split": {"rule": "source_idx 0-11 train, 12-14 val, 15-19 test; 3 frames/source; no source crosses splits"},
        **chk,
    }
    (Path(args.out) / "dataset_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"manifest": str(man), "summary": summary}, ensure_ascii=False))
    if args.contact_sheet:
        make_contact_sheet(recs, Path(args.out), args.contact_sheet)


def make_contact_sheet(records, root: Path, out_path):
    from PIL import ImageDraw
    # one representative test frame per category, 5 columns x 2 rows, thumb 256x144
    picks = []
    for cat in CATS:
        r = next(r for r in records if r["category"] == cat.name and r["split"] == "test" and r["frame_idx"] == 1)
        picks.append((cat.name, r))
    tw, th, pad, labelh = 256, 144, 8, 22
    cols, rows = 5, 2
    sheet = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + labelh + pad) + pad), (24, 26, 30))
    d = ImageDraw.Draw(sheet)
    for i, (name, r) in enumerate(picks):
        im = Image.open(root / r["image_rel"]).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        cx = pad + (i % cols) * (tw + pad); cy = pad + (i // cols) * (th + labelh + pad)
        sheet.paste(im, (cx, cy + labelh))
        d.text((cx + 2, cy + 2), f"{name} ({'POS' if r['is_positive'] else 'NEG'})", font=sfont(13, True), fill=(240, 240, 240))
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, "JPEG", quality=88)


if __name__ == "__main__":
    main()

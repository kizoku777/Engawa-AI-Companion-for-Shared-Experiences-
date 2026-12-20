"""Deterministic synthetic game-UI simulator for Stage 10 (full event taxonomy, multilingual HUD, unknown templates).

Frames are 160x90 RGB at 2 fps. Each clip is 20 frames (10s) with event onset at frame 8 (4s) by default.
Templates (layout/palette/language/background/scale) are split by template ID so held-out styles/titles
never appear in training. This is a *controlled synthetic* corpus, kept distinct from the real-game proxy corpus.
"""
from __future__ import annotations
import hashlib, math, os, random, string
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

from s10_common import W, H, FPS, EVENTS, EVENT_IMPORTANCE_PRIOR, IMPORTANT_EVENTS, NON_IMPORTANT_EVENTS, ONSET, CLIP_LEN

FONT_CANDIDATES = [
    os.environ.get("S10_FONT", ""),
    "/content/s10_work/NotoSansCJKjp-Regular.otf",
    r"C:\Users\junca\AppData\Local\Temp\opencode\stage10-data\NotoSansCJKjp-Regular.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
_FONT_CACHE = {}
def get_font(size, lang="en"):
    size = int(max(6, min(18, size)))
    key = (size, lang if lang in ("ja", "zh") else "en")
    if key in _FONT_CACHE: return _FONT_CACHE[key]
    path = None
    for c in FONT_CANDIDATES:
        if c and Path(c).is_file(): path = c; break
    try: f = ImageFont.truetype(path, size) if path else ImageFont.load_default()
    except Exception:
        try: f = ImageFont.load_default(size=size)
        except Exception: f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f

TEXT = {
    "hp": {"en": "HP", "ja": "HP", "zh": "生命"},
    "score": {"en": "SCORE", "ja": "スコア", "zh": "分数"},
    "time": {"en": "TIME", "ja": "時間", "zh": "时间"},
    "mission": {"en": "MISSION", "ja": "ミッション", "zh": "任务"},
    "boss": {"en": "BOSS", "ja": "ボス", "zh": "首领"},
    "warning": {"en": "WARNING", "ja": "警告", "zh": "警告"},
    "attack": {"en": "HIT", "ja": "ヒット", "zh": "命中"},
    "enemy": {"en": "ENEMY", "ja": "敵", "zh": "敌人"},
    "death": {"en": "YOU DIED", "ja": "死亡", "zh": "你死了"},
    "revive": {"en": "REVIVE", "ja": "復活", "zh": "复活"},
    "victory": {"en": "VICTORY", "ja": "勝利", "zh": "胜利"},
    "defeat": {"en": "DEFEAT", "ja": "敗北", "zh": "失败"},
    "comeback": {"en": "COMEBACK", "ja": "逆転", "zh": "逆转"},
    "reward": {"en": "REWARD", "ja": "報酬", "zh": "奖励"},
    "mission_up": {"en": "MISSION", "ja": "ミッション", "zh": "任务"},
    "menu": {"en": "MENU", "ja": "メニュー", "zh": "菜单"},
    "start": {"en": "START", "ja": "スタート", "zh": "开始"},
    "options": {"en": "OPTIONS", "ja": "設定", "zh": "选项"},
    "quit": {"en": "QUIT", "ja": "終了", "zh": "退出"},
    "continue": {"en": "CONTINUE", "ja": "つづける", "zh": "继续"},
    "loading": {"en": "LOADING", "ja": "読み込み中", "zh": "加载中"},
    "retry": {"en": "RETRY", "ja": "リトライ", "zh": "重试"},
    "attempt": {"en": "ATTEMPT", "ja": "挑戦", "zh": "尝试"},
    "danger": {"en": "DANGER", "ja": "危険", "zh": "危险"},
    "clear": {"en": "CLEAR", "ja": "クリア", "zh": "通关"},
    "new_game": {"en": "NEW GAME", "ja": "はじめから", "zh": "新游戏"},
}

PALETTES = [
    {"bg": (24, 30, 46), "bg2": (42, 54, 82), "panel": (16, 20, 32), "text": (238, 242, 250), "accent": (86, 176, 250),
     "good": (70, 210, 110), "bad": (232, 70, 66), "warn": (250, 206, 70), "gold": (252, 214, 92)},
    {"bg": (74, 58, 42), "bg2": (126, 98, 66), "panel": (38, 30, 24), "text": (250, 244, 226), "accent": (250, 170, 70),
     "good": (112, 208, 102), "bad": (224, 74, 60), "warn": (255, 214, 82), "gold": (255, 216, 92)},
    {"bg": (226, 232, 240), "bg2": (178, 196, 224), "panel": (42, 54, 80), "text": (245, 248, 255), "accent": (64, 132, 220),
     "good": (48, 170, 92), "bad": (214, 60, 62), "warn": (230, 154, 34), "gold": (228, 170, 42)},
    {"bg": (34, 60, 48), "bg2": (64, 106, 78), "panel": (18, 32, 26), "text": (240, 248, 236), "accent": (104, 220, 154),
     "good": (92, 216, 112), "bad": (236, 82, 72), "warn": (244, 200, 72), "gold": (248, 208, 88)},
    {"bg": (56, 28, 72), "bg2": (104, 56, 128), "panel": (30, 16, 44), "text": (255, 240, 250), "accent": (244, 128, 220),
     "good": (110, 220, 150), "bad": (240, 76, 96), "warn": (252, 208, 92), "gold": (250, 206, 100)},
    {"bg": (14, 48, 62), "bg2": (22, 96, 112), "panel": (8, 26, 34), "text": (230, 250, 250), "accent": (78, 220, 236),
     "good": (76, 226, 150), "bad": (242, 82, 82), "warn": (250, 204, 76), "gold": (252, 212, 96)},
]
LANGS = ["en", "ja", "zh"]

def _template_seed(split, idx):
    return int(hashlib.sha256(f"stage10-ui-template:{split}:{idx}".encode()).hexdigest()[:8], 16)

def generate_templates():
    """Deterministic template/title split: train 36, val 8, known-test 8, unknown-test 12 (64 styles)."""
    specs = [("train", 36), ("val", 8), ("test_known", 8), ("test_unknown", 12)]
    out = {"train": [], "val": [], "test_known": [], "test_unknown": []}
    for split, n in specs:
        for i in range(n):
            rng = random.Random(_template_seed(split, i))
            if split == "test_unknown":
                # Held-out layout family / palette / language combinations and larger/smaller fonts/positions.
                palette = PALETTES[(i * 2 + 3) % len(PALETTES)]
                lang = ["ja", "zh", "en"][i % 3]
                layout_family = 2 if i % 2 == 0 else 3
                font_scale = rng.choice([0.82, 1.12, 1.25])
                bg_style = 2 + (i % 2)
            else:
                palette = rng.choice(PALETTES)
                lang = "en" if split == "train" and rng.random() < 0.5 else rng.choice(LANGS)
                layout_family = rng.choice([0, 0, 1, 1])
                font_scale = rng.choice([0.9, 1.0, 1.08])
                bg_style = rng.choice([0, 1])
            t = {
                "id": f"{split}_{i:02d}", "split": split, "title": f"SyntheticGame_{split}_{i:02d}",
                "lang": lang, "palette": palette, "layout_family": layout_family,
                "font_scale": font_scale, "bg_style": bg_style,
                "hud_top": rng.choice([0, 1]) if layout_family == 0 else (1 if layout_family == 2 else 0),
                "hud_side": rng.choice([0, 1]) if layout_family in (0, 2) else 1,
                "bar_w": rng.randint(44, 70), "boss_bar_w": rng.randint(64, 104),
                "hud_y": rng.choice([2, 4, 6]), "score_y": rng.choice([2, 4, 6]),
                "mission_y": rng.choice([14, 18, 22]), "font_size": max(6, int(round(7 * font_scale))),
                "banner_size": max(8, int(round(11 * font_scale))),
                "world_amp": rng.uniform(0.6, 1.4), "world_speed": rng.uniform(0.6, 1.4),
                "hud_alpha": rng.uniform(0.82, 1.0),
                "seed": rng.randint(0, 10**9),
            }
            out[split].append(t)
    return out

# ---------------- drawing primitives ----------------

def _round_rect(d, box, fill, outline=None, width=1, radius=2):
    try: d.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)
    except Exception: d.rectangle(box, fill=fill, outline=outline, width=width)

def _text_center(d, cx, cy, text, font, fill):
    bb = d.textbbox((0, 0), text, font=font); tw = bb[2] - bb[0]; th = bb[3] - bb[1]
    d.text((cx - tw / 2, cy - th / 2 - 1), text, font=font, fill=fill)

def _draw_background(d, tpl, t, seed, shift_x=0.0, shift_y=0.0, brightness=1.0):
    p = tpl["palette"]; W_, H_ = W, H
    # vertical gradient bands
    for y in range(H_):
        k = y / max(1, H_ - 1)
        c = tuple(int(p["bg"][i] * (1 - k) + p["bg2"][i] * k) for i in range(3))
        d.line([(0, y), (W_, y)], fill=c)
    rng = random.Random(seed)
    # distant shapes / terrain (parallax motion)
    ph = (t * 0.045 * tpl["world_speed"])
    for i in range(5):
        w = rng.randint(18, 46); h = rng.randint(8, 22)
        x = int((rng.randint(0, W_ + 40) + ph * (0.5 + 0.3 * i) + shift_x) % (W_ + 40)) - 20
        y = int((H_ * 0.55 + rng.randint(-4, 18) + shift_y) % (H_ + 12)) - 6
        c = tuple(max(0, min(255, int(p["bg2"][j] * (0.8 + 0.08 * i)))) for j in range(3))
        d.rectangle([x, y, x + w, y + h], fill=c)
    # moving world particles / characters (benign motion)
    for i in range(4):
        x0 = rng.randint(6, W_ - 8); y0 = rng.randint(int(H_ * 0.35), int(H_ * 0.8))
        x = int((x0 + t * rng.uniform(0.6, 2.2) * tpl["world_speed"] + shift_x) % (W_ - 8))
        y = int(y0 + 2.5 * math.sin((t + i * 1.7) * 0.55 + tpl["world_amp"]) + shift_y)
        c = p["accent"] if i % 2 == 0 else p["text"]
        d.ellipse([x, y, x + 4, y + 4], fill=tuple(int(v * 0.85) for v in c))
    if tpl["bg_style"] in (1, 3):
        # ground line / platform
        gy = int(H_ * 0.78 + shift_y)
        d.rectangle([0, gy, W_, H_], fill=tuple(int(v * 0.75) for v in p["bg2"]))
        for i in range(3):
            x = int((i * 58 + t * 2 * tpl["world_speed"] + shift_x) % W_)
            d.line([(x, gy), (x + 10, gy + 8)], fill=p["panel"], width=2)

def _draw_hud(d, tpl, state):
    p = tpl["palette"]; lang = tpl["lang"]; fs = tpl["font_size"]; font = get_font(fs, lang)
    # HP bar top-left/top-right depending layout; no fixed absolute coordinates across templates
    bw = tpl["bar_w"]; bh = 5; y = tpl["hud_y"]
    if tpl["hud_side"] == 0: x = 3
    else: x = W - bw - 3
    _round_rect(d, [x - 1, y - 1, x + bw + 1, y + bh + 1], p["panel"], p["text"], 1, 1)
    frac = max(0.0, min(1.0, state["hp"] / 100.0))
    color = p["good"] if frac > 0.35 else p["bad"]
    if frac > 0: d.rectangle([x, y, x + max(1, int(bw * frac)), y + bh], fill=color)
    hp_label = f"{TEXT['hp'][lang]} {int(state['hp'])}"
    d.text((x, y + bh + 1), hp_label, font=font, fill=p["text"])
    # score top/bottom opposite side
    sy = tpl["score_y"] if tpl["hud_top"] == 0 else H - 14
    s_txt = f"{TEXT['score'][lang]} {state['score']}"
    if tpl["hud_side"] == 0: sx = W - 52
    else: sx = 3
    _round_rect(d, [sx, sy, sx + 48, sy + 8], p["panel"], p["accent"], 1, 1)
    d.text((sx + 2, sy), s_txt, font=get_font(max(5, fs - 1), lang), fill=p["gold"])
    # timer / mission tracker
    my = tpl["mission_y"] if tpl["hud_top"] == 0 else H - 24
    m_txt = f"{TEXT['mission'][lang]} {state['mission']}/{state['mission_max']}"
    _round_rect(d, [3, my, 62, my + 9], p["panel"], p["accent"], 0, 1)
    d.text((5, my), m_txt, font=get_font(max(5, fs - 1), lang), fill=p["text"])
    # progress bar
    d.rectangle([3, my + 10, 62, my + 12], fill=(40, 44, 52))
    d.rectangle([3, my + 10, 3 + int(59 * state["mission"] / max(1, state["mission_max"])), my + 12], fill=p["accent"])
    # optional boss bar
    if state.get("boss"):
        bx = (W - tpl["boss_bar_w"]) // 2; by = 2 if tpl["hud_top"] == 0 else H - 16
        _round_rect(d, [bx - 1, by - 1, bx + tpl["boss_bar_w"] + 1, by + 6], p["panel"], p["bad"], 1, 1)
        frac_b = max(0.0, min(1.0, state["boss_hp"] / 100.0))
        d.rectangle([bx, by, bx + max(1, int(tpl["boss_bar_w"] * frac_b)), by + 5], fill=p["bad"])
        d.text((bx, by + 7), f"{TEXT['boss'][lang]} {state.get('boss_name', 'DARK')}", font=get_font(max(5, fs - 1), lang), fill=p["text"])

def _overlay_event_if_needed(img, tpl, event, post_t):
    """Draw post-onset event visuals (returns new RGB image)."""
    p = tpl["palette"]; lang = tpl["lang"]; fs = tpl["font_size"]; bs = tpl["banner_size"]
    im = img.copy(); d = ImageDraw.Draw(im)
    font = get_font(bs, lang); small = get_font(fs, lang)
    cx, cy = W // 2, H // 2
    if event == "warning":
        _round_rect(d, [10, 2, W - 10, 2 + bs + 8], p["bad"], p["warn"], 2, 2)
        _text_center(d, cx, 2 + (bs + 8) / 2, TEXT["warning"][lang], font, p["warn"])
        # hazard stripes
        for x in range(12, W - 12, 12):
            d.polygon([(x, 2 + bs + 8), (x + 5, 2 + bs + 8), (x + 11, 2 + bs + 4), (x + 6, 2 + bs + 4)], fill=p["panel"])
    elif event == "attack":
        # slash + impact burst near center/target
        d.line([(cx - 20, cy - 12), (cx + 16, cy + 12)], fill=p["text"], width=3)
        d.line([(cx - 12, cy + 14), (cx + 18, cy - 14)], fill=p["warn"], width=2)
        for r in (5, 9):
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=p["bad"], width=1)
        d.text((cx + 18, cy - 14), f"-{10 + (post_t % 7)}", font=font, fill=p["bad"])
    elif event == "enemy_spawn":
        ex = 8 if (tpl["seed"] % 2 == 0) else W - 26
        ey = int(H * 0.48)
        d.ellipse([ex, ey, ex + 16, ey + 16], fill=p["bad"], outline=p["text"])
        d.rectangle([ex + 4, ey + 5, ex + 6, ey + 8], fill=p["panel"]); d.rectangle([ex + 10, ey + 5, ex + 12, ey + 8], fill=p["panel"])
        d.text((ex, ey - 10), TEXT["enemy"][lang], font=small, fill=p["warn"])
    elif event == "boss_spawn":
        d.rectangle([0, 0, W, 4], fill=p["bad"]); d.rectangle([0, H - 5, W, H], fill=p["bad"])
        _round_rect(d, [W // 2 - 30, 8, W // 2 + 30, 8 + bs + 8], p["panel"], p["bad"], 2, 2)
        _text_center(d, cx, 8 + (bs + 8) / 2, TEXT["boss"][lang] + "!", font, p["bad"])
        # large silhouette
        d.ellipse([cx - 22, cy - 10, cx + 22, cy + 34], outline=p["bad"], width=2)
    elif event == "death":
        # dark red overlay + big label
        ov = Image.new("RGBA", (W, H), (60, 0, 0, 135)); im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB"); d = ImageDraw.Draw(im)
        _text_center(d, cx, cy - 2, TEXT["death"][lang], get_font(bs + 1, lang), p["text"])
        d.rectangle([cx - 24, cy + 12, cx + 24, cy + 15], fill=p["bad"])
    elif event == "revive":
        d.ellipse([cx - 26, cy - 16, cx + 26, cy + 16], outline=p["good"], width=2)
        _text_center(d, cx, cy, TEXT["revive"][lang], font, p["good"])
        d.line([(cx, cy - 26), (cx, cy - 18)], fill=p["good"], width=2); d.line([(cx - 4, cy - 22), (cx + 4, cy - 22)], fill=p["good"], width=2)
    elif event == "victory":
        d.rectangle([0, 0, W, H], outline=p["gold"], width=3)
        _round_rect(d, [cx - 40, cy - 15, cx + 40, cy + 15], p["panel"], p["gold"], 2, 3)
        _text_center(d, cx, cy, TEXT["victory"][lang], font, p["gold"])
        for i in range(5):
            sx = 14 + i * 32; d.polygon([(sx, 8), (sx + 3, 14), (sx + 9, 14), (sx + 4, 18), (sx + 6, 24), (sx, 20), (sx - 6, 24), (sx - 4, 18), (sx - 9, 14), (sx - 3, 14)], fill=p["gold"])
    elif event == "defeat":
        d.rectangle([0, 0, W, H], outline=p["bad"], width=3)
        _round_rect(d, [cx - 38, cy - 14, cx + 38, cy + 14], p["panel"], p["bad"], 2, 3)
        _text_center(d, cx, cy, TEXT["defeat"][lang], font, p["bad"])
        d.line([(cx - 30, cy + 20), (cx + 30, cy + 20)], fill=p["text"], width=1)
    elif event == "comeback":
        _round_rect(d, [cx - 42, 20, cx + 42, 20 + bs + 10], p["panel"], p["good"], 2, 2)
        _text_center(d, cx, 20 + (bs + 10) / 2, TEXT["comeback"][lang], font, p["good"])
        # up arrow & sparkles
        d.polygon([(cx, 8), (cx - 7, 18), (cx + 7, 18)], fill=p["good"])
        for sx in (10, W - 14): d.ellipse([sx, 12, sx + 4, 16], fill=p["warn"])
    elif event == "reward":
        _round_rect(d, [cx - 34, cy - 18, cx + 34, cy + 18], p["panel"], p["gold"], 2, 3)
        _text_center(d, cx - 6, cy - 5, TEXT["reward"][lang], small, p["gold"])
        _text_center(d, cx - 6, cy + 7, "+100", font, p["warn"])
        d.ellipse([cx + 18, cy - 6, cx + 28, cy + 4], fill=p["gold"], outline=p["panel"])
        d.ellipse([cx - 28, cy - 10, cx - 20, cy - 2], fill=p["gold"], outline=p["panel"])
    elif event == "mission_progress":
        # mission text/bar increment & notification
        _round_rect(d, [W - 76, 22, W - 3, 22 + bs + 9], p["panel"], p["accent"], 2, 2)
        _text_center(d, W - 39, 22 + (bs + 9) / 2, f"{TEXT['mission_up'][lang]} +1", font, p["accent"])
    elif event == "menu":
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 120)); im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB"); d = ImageDraw.Draw(im)
        _round_rect(d, [cx - 40, 10, cx + 40, H - 8], p["panel"], p["accent"], 2, 3)
        _text_center(d, cx, 20, TEXT["menu"][lang], font, p["text"])
        for j, key in enumerate(["continue", "start", "options", "quit"]):
            yy = 32 + j * 12
            _round_rect(d, [cx - 30, yy - 1, cx + 30, yy + 8], p["bg2"] if j else p["accent"], p["text"], 1, 1)
            _text_center(d, cx, yy + 3.5, TEXT[key][lang], small, p["text"])
    elif event == "loading":
        d.rectangle([0, 0, W, H], fill=p["panel"])
        _text_center(d, cx, cy - 8, TEXT["loading"][lang], font, p["text"])
        d.rectangle([cx - 38, cy + 6, cx + 38, cy + 12], outline=p["text"], width=1)
        d.rectangle([cx - 34, cy + 8, cx - 34 + int(36 + 36 * ((post_t % 5) / 5.0)), cy + 10], fill=p["accent"])
        for k in range(4):
            d.ellipse([cx - 20 + k * 12, cy + 20, cx - 14 + k * 12, cy + 26], fill=p["accent"] if k <= (post_t % 4) else p["bg2"])
    elif event == "repeated_failure":
        _round_rect(d, [cx - 34, 12, cx + 34, 12 + bs + 20], p["panel"], p["bad"], 2, 2)
        _text_center(d, cx, 12 + bs // 2 + 3, f"{TEXT['retry'][lang]} x3", font, p["bad"])
        for k in range(3):
            _text_center(d, cx - 18 + k * 18, 12 + bs + 12, "X", small, p["bad"] if k < 2 else p["warn"])
    return im

def _pre_post_state(tpl, event, clip_seed):
    rng = random.Random(clip_seed ^ tpl["seed"])
    pre = {"hp": rng.randint(62, 100), "score": rng.randint(100, 900), "mission": rng.randint(1, 3), "mission_max": 5,
           "boss": False, "boss_hp": 100, "boss_name": ["DARK", "OMEGA", "魔王", "暗影"][rng.randrange(4)]}
    post = dict(pre)
    if event == "hp_low":
        pre["hp"] = rng.randint(42, 55); post["hp"] = rng.randint(8, 20)
    elif event == "heal":
        pre["hp"] = rng.randint(20, 40); post["hp"] = min(100, pre["hp"] + rng.randint(28, 48))
    elif event == "comeback":
        pre["hp"] = rng.randint(6, 18); pre["score"] = rng.randint(80, 200); post["hp"] = rng.randint(42, 68); post["score"] = pre["score"] + rng.randint(120, 260)
    elif event == "reward":
        post["score"] = pre["score"] + rng.choice([50, 100, 150, 300])
    elif event == "mission_progress":
        post["mission"] = min(pre["mission_max"], pre["mission"] + 1)
    elif event == "boss_spawn":
        post["boss"] = True; post["boss_hp"] = 100
    elif event == "death":
        post["hp"] = 0
    elif event == "revive":
        pre["hp"] = 0; post["hp"] = rng.randint(50, 80)
    elif event == "victory":
        post["score"] = pre["score"] + rng.randint(200, 500)
    elif event == "defeat":
        post["hp"] = 0
    elif event == "repeated_failure":
        pre["hp"] = rng.randint(5, 20); post["hp"] = 0
    return pre, post

def make_clip(tpl, event, clip_seed, n_frames=CLIP_LEN, onset=ONSET, returns_meta=True):
    """Render one clip `(n_frames, H, W, 3) uint8` and metadata."""
    rng = random.Random(clip_seed ^ (tpl["seed"] * 31))
    pre, post = _pre_post_state(tpl, event, clip_seed)
    frames = []
    pan = rng.choice([-1, 1]) * rng.uniform(6.0, 12.0) if event == "benign_change" else 0.0
    zoom = rng.uniform(0.94, 1.07) if event == "benign_change" and rng.random() < 0.5 else 1.0
    flash = rng.uniform(0.12, 0.28) if event == "benign_change" and rng.random() < 0.6 else 0.0
    for t in range(n_frames):
        state = dict(pre if t < onset else post)
        if event == "comeback" and t >= onset:
            state["hp"] = int(pre["hp"] + (post["hp"] - pre["hp"]) * min(1.0, (t - onset + 1) / 4.0))
            state["score"] = int(pre["score"] + (post["score"] - pre["score"]) * min(1.0, (t - onset + 1) / 4.0))
        if event == "heal" and t >= onset:
            state["hp"] = int(pre["hp"] + (post["hp"] - pre["hp"]) * min(1.0, (t - onset + 1) / 3.0))
        if event == "benign_change" and t >= onset:
            k = (t - onset + 1)
            state = dict(pre)
        im = Image.new("RGB", (W, H), tpl["palette"]["bg"])
        d = ImageDraw.Draw(im)
        sx = pan * max(0, (t - onset + 1)) * 0.3 if event == "benign_change" and t >= onset else 0.0
        _draw_background(d, tpl, t, tpl["seed"] + 17, sx, 0.0)
        if event == "megadraw":
            pass
        _draw_hud(d, tpl, state)
        if event in ("hp_low", "heal", "comeback") and t >= onset:
            # extra warning/feedback cue near HP bar when dangerous / healing
            if state["hp"] <= 22:
                bx = 3 if tpl["hud_side"] == 0 else W - tpl["bar_w"] - 3
                d.rectangle([bx - 2, tpl["hud_y"] - 2, bx + tpl["bar_w"] + 2, tpl["hud_y"] + 7], outline=tpl["palette"]["bad"], width=1)
                d.polygon([(bx + tpl["bar_w"] + 4, tpl["hud_y"]), (bx + tpl["bar_w"] + 12, tpl["hud_y"] + 4), (bx + tpl["bar_w"] + 4, tpl["hud_y"] + 8)], fill=tpl["palette"]["warn"])
            elif event == "heal":
                bx = 3 if tpl["hud_side"] == 0 else W - tpl["bar_w"] - 3
                d.rectangle([bx - 2, tpl["hud_y"] - 2, bx + tpl["bar_w"] + 2, tpl["hud_y"] + 7], outline=tpl["palette"]["good"], width=1)
                d.rectangle([bx + tpl["bar_w"] + 4, tpl["hud_y"] + 2, bx + tpl["bar_w"] + 10, tpl["hud_y"] + 6], fill=tpl["palette"]["good"])
                d.rectangle([bx + tpl["bar_w"] + 6, tpl["hud_y"], bx + tpl["bar_w"] + 8, tpl["hud_y"] + 8], fill=tpl["palette"]["good"])
        if event not in ("normal_play", "benign_change") and t >= onset:
            im = _overlay_event_if_needed(im, tpl, event, t - onset)
        if event == "benign_change" and t >= onset:
            if flash > 0:
                im = ImageEnhance.Brightness(im).enhance(1.0 + flash * (0.5 if (t - onset) % 2 == 0 else -0.35))
            if zoom != 1.0:
                nw, nh = max(16, int(W * zoom)), max(9, int(H * zoom)); im = im.resize((nw, nh)).resize((W, H))
        if tpl["hud_alpha"] < 0.999:
            # subtle global brightness blend (template style)
            im = ImageEnhance.Contrast(im).enhance(0.94 + 0.08 * tpl["hud_alpha"])
        frames.append(np.asarray(im, dtype=np.uint8))
    arr = np.stack(frames, 0)
    if not returns_meta: return arr
    meta = {
        "template_id": tpl["id"], "template_split": tpl["split"], "title": tpl["title"], "lang": tpl["lang"],
        "layout_family": tpl["layout_family"], "event": event, "onset_frame": onset, "fps": FPS,
        "important": int(event in IMPORTANT_EVENTS), "importance_prior": EVENT_IMPORTANCE_PRIOR[event],
        "observed": int(event not in ("benign_change", "normal_play", "repeated_failure", "comeback")),
        "inferred": int(event in ("repeated_failure", "comeback")),
        "evidence": [f"hud_layout={tpl['layout_family']}", f"pre_hp={pre['hp']}", f"post_hp={post['hp']}",
                     f"pre_score={pre['score']}", f"post_score={post['score']}", f"pre_mission={pre['mission']}",
                     f"post_mission={post['mission']}", f"boss={int(post.get('boss', False))}"],
        "clip_seed": int(clip_seed),
    }
    return arr, meta

# ---------------- temporal sequence simulator ----------------

PHASES = ["calm", "enemy_spawn", "attack", "hp_low", "heal", "boss_spawn", "comeback", "victory", "defeat", "repeated_failure"]
FRAME_LABELS = ["advantage", "danger", "healing", "win", "loss", "repeated_failure", "improvement", "sudden_change", "comeback", "calm"]

def make_sequence(tpl, scenario, seed, n_frames=240, onset=16):
    """Build a 120 s @2fps game session with phase transitions and exact per-frame state labels.

    scenario: "comeback_win", "defeat_repeat", "boss_win", "calm_long", "heal_clutch", or "unknown_pattern".
    Returns frames uint8 [T,H,W,3], per-frame labels dict arrays, event list.
    """
    rng = random.Random(seed ^ (tpl["seed"] * 13))
    if scenario == "comeback_win":
        script = [("calm", 0, 0.45), ("enemy_spawn", 2, 0.42), ("attack", 4, 0.40), ("hp_low", 6, 0.18), ("heal", 8, 0.34), ("comeback", 10, 0.58), ("boss_spawn", 12, 0.52), ("attack", 14, 0.50), ("victory", 16, 0.95)]
    elif scenario == "defeat_repeat":
        script = [("calm", 0, 0.42), ("enemy_spawn", 2, 0.40), ("attack", 4, 0.38), ("hp_low", 6, 0.16), ("attack", 8, 0.12), ("defeat", 10, 0.05), ("repeated_failure", 12, 0.10), ("hp_low", 14, 0.16), ("defeat", 16, 0.95)]
    elif scenario == "boss_win":
        script = [("calm", 0, 0.45), ("boss_spawn", 3, 0.42), ("attack", 6, 0.45), ("hp_low", 9, 0.20), ("heal", 11, 0.36), ("attack", 13, 0.55), ("victory", 16, 0.95)]
    elif scenario == "calm_long":
        script = [("calm", 0, 0.42), ("calm", 6, 0.44), ("enemy_spawn", 12, 0.42), ("attack", 14, 0.43), ("calm", 17, 0.45)]
    elif scenario == "heal_clutch":
        script = [("calm", 0, 0.44), ("enemy_spawn", 3, 0.40), ("hp_low", 7, 0.15), ("attack", 9, 0.14), ("heal", 11, 0.36), ("attack", 13, 0.42), ("victory", 16, 0.95)]
    else:
        script = [("calm", 0, 0.43), ("attack", 5, 0.40), ("hp_low", 9, 0.19), ("heal", 13, 0.38), ("calm", 17, 0.44)]
    script = sorted(script, key=lambda x: x[1])
    # scale scripted 0..16 s template onto the requested sequence duration (leave ~8 s in final phase)
    span = max(1.0, n_frames / FPS - 8.0)
    script = [(ph, round(start_s / 16.0 * span, 2), adv) for ph, start_s, adv in script]
    # explicit labels arrays
    labels = {k: np.zeros(n_frames, dtype=np.int8) for k in FRAME_LABELS}
    events = []
    # initial calm frames
    labels["calm"][:] = 1
    state = {"hp": rng.randint(72, 95), "score": rng.randint(200, 500), "mission": 2, "mission_max": 5,
             "boss": False, "boss_hp": 100, "boss_name": "DARK"}
    frames = []
    active_overlay = None; overlay_until = 0; last_phase = None
    for t in range(n_frames):
        # determine current scripted phase (latest start <= t)
        cur = script[0]
        for s in script:
            if s[1] * FPS <= t: cur = s
        ph, start_s, adv = cur
        if ph != last_phase:
            events.append({"t": t, "time_s": round(t / FPS, 2), "event": ph, "phase": ph, "evidence": [f"script={scenario}"], "observed": 1,
                           "important": int(ph not in ("calm",))})
            last_phase = ph
            if ph == "hp_low": state["hp"] = min(state["hp"], rng.randint(10, 20))
            elif ph == "heal": state["hp"] = min(100, state["hp"] + rng.randint(25, 40))
            elif ph == "defeat": state["hp"] = 0
            elif ph == "victory": state["hp"] = max(state["hp"], 45); state["score"] += 300
            elif ph == "boss_spawn": state["boss"] = True; state["boss_hp"] = 100
            elif ph == "attack": state["boss_hp"] = max(10, state["boss_hp"] - 12)
            elif ph == "repeated_failure": state["hp"] = 0
            active_overlay = ph if ph in ("warning", "attack", "enemy_spawn", "boss_spawn", "death", "revive", "victory", "defeat", "comeback", "reward", "menu", "loading", "repeated_failure", "hp_low", "heal") else None
            overlay_until = t + 12
        # labels by phase
        labels["calm"][t] = int(ph == "calm")
        labels["danger"][t] = int(ph in ("hp_low", "enemy_spawn", "boss_spawn", "attack", "repeated_failure") or state["hp"] <= 22)
        labels["advantage"][t] = int(adv >= 0.50 and ph not in ("hp_low", "defeat", "repeated_failure"))
        labels["healing"][t] = int(ph == "heal")
        labels["win"][t] = int(ph == "victory")
        labels["loss"][t] = int(ph == "defeat")
        labels["repeated_failure"][t] = int(ph == "repeated_failure")
        labels["improvement"][t] = int(ph == "comeback" or (ph == "heal" and state["hp"] > 30))
        labels["comeback"][t] = int(ph == "comeback")
        labels["sudden_change"][t] = int(t in [s[1] * FPS for s in script if s[0] in ("hp_low", "death", "defeat", "victory", "boss_spawn", "comeback", "heal")])
        # draw
        local_event = ph
        im = Image.new("RGB", (W, H), tpl["palette"]["bg"]); d = ImageDraw.Draw(im)
        _draw_background(d, tpl, t, tpl["seed"] + 19, 0.0, 0.0)
        _draw_hud(d, tpl, state)
        if ph in ("hp_low", "heal", "comeback") and t >= next(s[1] * FPS for s in script if s[0] == ph):
            pass
        if active_overlay is not None and t < overlay_until and active_overlay in ("warning", "attack", "enemy_spawn", "boss_spawn", "death", "revive", "victory", "defeat", "comeback", "reward", "menu", "loading", "repeated_failure"):
            im = _overlay_event_if_needed(im, tpl, active_overlay, t)
        # for hp_low/heal/comeback draw HP cue overlay minimally via state + flag
        if active_overlay in ("hp_low", "heal", "comeback") and t < overlay_until:
            dd = ImageDraw.Draw(im); p = tpl["palette"]
            bx = 3 if tpl["hud_side"] == 0 else W - tpl["bar_w"] - 3
            col = p["bad"] if active_overlay == "hp_low" else p["good"]
            dd.rectangle([bx - 2, tpl["hud_y"] - 2, bx + tpl["bar_w"] + 2, tpl["hud_y"] + 7], outline=col, width=2)
            if active_overlay == "comeback":
                dd.polygon([(bx + tpl["bar_w"] + 4, tpl["hud_y"] + 1), (bx + tpl["bar_w"] + 11, tpl["hud_y"] + 5), (bx + tpl["bar_w"] + 4, tpl["hud_y"] + 9)], fill=p["good"])
        frames.append(np.asarray(im, dtype=np.uint8))
    return np.stack(frames, 0), labels, events, {"scenario": scenario, "template_id": tpl["id"], "split": tpl["split"],
                                                  "n_frames": n_frames, "duration_s": n_frames / FPS, "script": script}

def phase_windows(n_frames, seconds):
    w = max(1, int(round(seconds * FPS)))
    return w

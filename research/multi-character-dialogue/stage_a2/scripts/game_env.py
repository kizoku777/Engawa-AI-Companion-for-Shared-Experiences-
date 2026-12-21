#!/usr/bin/env python3
"""Rendered mock game environments for Stage A2-5 (original, license-clean content).

Generates deterministic game episodes for action/strategy/exploration/puzzle/RPG/chaotic-sim
genres, renders 960x540 frames with a pixel HUD, and provides an Engawa-style perception
approximation: pixel change detection + template-OCR of the rendered HUD (no external OCR
binary needed). The ground-truth event stream is kept separate for ideal-perception tests.
"""
from __future__ import annotations
import hashlib, math, random
from dataclasses import dataclass, field, asdict
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 960, 540


def _first_font(candidates):
    for p in candidates:
        if Path(p).exists():
            return p
    return candidates[-1]


FONT_JA = _first_font([r"C:\Windows\Fonts\msgothic.ttc", r"C:\Windows\Fonts\meiryo.ttc", r"C:\Windows\Fonts\YuGothM.ttc",
                       "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", r"C:\Windows\Fonts\arial.ttf"])
FONT_MONO = _first_font([r"C:\Windows\Fonts\consola.ttf", "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf", r"C:\Windows\Fonts\arial.ttf"])

HUD_Y = 14
HUD_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_:.-/ "


def _font(path, size):
    return ImageFont.truetype(path, size)


_MONO_19 = _font(FONT_MONO, 19)
CELL_W = int(round(_MONO_19.getlength("A")))
CELL_H = max(24, int(_MONO_19.getmetrics()[0] + _MONO_19.getmetrics()[1]))


@dataclass
class GameEvent:
    t: float
    event: str
    state: dict
    surprise: float
    tension: float
    description_ja: str
    hint: str = ""
    critical: bool = False


@dataclass
class Episode:
    genre: str
    seed: int
    duration: float
    events: list = field(default_factory=list)


def _make_states(genre: str, rng: random.Random, n: int, duration: float):
    states = []
    hp = rng.randint(40, 100); score = 0; tension = rng.randint(1, 4); level = 1
    for i in range(n):
        t = round((i + 0.2 + rng.random() * 0.3) * duration / n, 2)
        surprise = round(rng.random(), 2)
        kind = "steady"
        if genre == "action":
            ev = rng.choice(["ENEMY_WAVE", "BOSS_JUMP", "DODGE", "EXPLOSION", "POWERUP", "GOAL_NEAR"])
            hp = max(0, min(100, hp + rng.randint(-22, 14)))
            score += rng.randint(50, 400)
            tension = 9 if ev in ("BOSS_JUMP", "EXPLOSION") else rng.randint(4, 8)
            ja = {"ENEMY_WAVE": "敵の大群が現れた！", "BOSS_JUMP": "ボスが天井から飛び降りてきた！", "DODGE": "華麗に攻撃をかわした！",
                  "EXPLOSION": "トラックが横転して爆発した！", "POWERUP": "パワーアップアイテムを取った！", "GOAL_NEAR": "ゴールが見えてきた！"}[ev]
        elif genre == "strategy":
            ev = rng.choice(["SCOUT", "AMBUSH", "RESOURCE", "SIEGE", "ALLIANCE", "RETREAT"])
            score += rng.randint(10, 80); tension = rng.randint(3, 9)
            ja = {"SCOUT": "斥候が敵の陣地を発見した。", "AMBUSH": "敵軍が裏道から奇襲を仕掛けてきた！", "RESOURCE": "資源を確保した。",
                  "SIEGE": "城への包囲が始まった。", "ALLIANCE": "同盟が成立した。", "RETREAT": "部隊を撤退させた。"}[ev]
        elif genre == "exploration":
            ev = rng.choice(["FIND_RELIC", "HIDDEN_DOOR", "TRAP", "VIEWPOINT", "LOST", "DISCOVERY"])
            score += rng.randint(20, 150); tension = rng.randint(2, 8)
            ja = {"FIND_RELIC": "光る遺物を見つけた！", "HIDDEN_DOOR": "壁に隠し扉を見つけた。", "TRAP": "足元の罠が作動した！",
                  "VIEWPOINT": "美しい風景が広がっている。", "LOST": "道に迷ってしまった。", "DISCOVERY": "地図にない場所を発見した！"}[ev]
        elif genre == "puzzle":
            ev = rng.choice(["MIRROR", "LASER", "CODE_ROTATE", "WRONG", "SOLVE_STEP", "TIME_LOW"])
            score += rng.randint(30, 120); tension = 8 if ev == "TIME_LOW" else rng.randint(3, 7)
            ja = {"MIRROR": "鏡を回して光の向きを変えた。", "LASER": "レーザーが結晶に反射した。", "CODE_ROTATE": "暗号の文字を入れ替えた。",
                  "WRONG": "入力した答えが一文字違っていた。", "SOLVE_STEP": "仕掛けが一つ解除された！", "TIME_LOW": "残り時間はあと10秒！"}[ev]
        elif genre == "narrative":
            ev = rng.choice(["DIALOGUE", "REVEAL", "CHOICE", "MEMORY", "BELL", "TWIST"])
            score += rng.randint(0, 50); tension = rng.randint(2, 9)
            ja = {"DIALOGUE": "仲間が思わぬ本音を打ち明けた。", "REVEAL": "案内人が敵のスパイだと判明した！", "CHOICE": "選択肢が提示された。",
                  "MEMORY": "過去の記憶がフラッシュバックした。", "BELL": "遠くで鐘の音が鳴っている。", "TWIST": "物語の展開が急転した！"}[ev]
        else:
            ev = rng.choice(["METEOR_SWARM", "GRAVITY_FLIP", "RANDOM_GAME", "FLOATING_OBJECTS", "TSUNAMI", "CONFETTI"])
            score += rng.randint(0, 200); tension = rng.randint(5, 10)
            ja = {"METEOR_SWARM": "突然、隕石の雨が降ってきた！", "GRAVITY_FLIP": "重力が反転して空へ吸い込まれる！", "RANDOM_GAME": "突然、リズムゲームに変わった！",
                  "FLOATING_OBJECTS": "大量のスイカが空から降ってきた！", "TSUNAMI": "画面の奥から巨大な波が押し寄せる！", "CONFETTI": "クラッカーが弾けて画面がまっ白になった！"}[ev]
        if surprise > 0.72: critical = True
        else: critical = False
        state = {"hp": hp, "score": score, "level": level, "tension": tension, "event": ev, "critical": critical,
                 "surprise": surprise, "time": t, "duration": duration}
        states.append(GameEvent(t=t, event=ev, state=state, surprise=surprise, tension=float(tension), description_ja=ja, critical=critical))
    return states


def make_episode(genre: str, seed: int = 1, duration: float = 60.0, n_events: int = 16) -> Episode:
    rng = random.Random(seed * 1009 + sum(ord(c) for c in genre))
    return Episode(genre=genre, seed=seed, duration=duration, events=_make_states(genre, rng, n_events, duration))


def state_at(ep: Episode, t: float):
    cur = None
    prev_t = 0.0
    for e in ep.events:
        if e.t <= t: cur = e
        else:
            prev_t = e.t; break
    if cur is None:
        e0 = ep.events[0]
        st = {"hp": 100, "score": 0, "level": 1, "tension": 2, "event": "READY", "critical": False, "surprise": 0.1, "time": t}
        return st, None, 0.0
    st = dict(cur.state); st["time"] = t
    # simple smooth updates after event
    dt = max(0.0, t - cur.t)
    st["tension"] = max(1, int(round(cur.tension * max(0.35, 1.0 - dt / 12.0))))
    return st, cur, max(0.0, 1.0 - dt / 2.5)


def _genre_scene(draw, genre, st, t, flash, frame_i):
    # palette and simple procedural shapes (original content)
    palettes = {
        "action": ((20, 24, 48), (255, 80, 60), (80, 210, 255)),
        "strategy": ((28, 38, 34), (240, 200, 80), (120, 220, 150)),
        "exploration": ((18, 36, 48), (140, 220, 170), (250, 230, 150)),
        "puzzle": ((32, 22, 48), (240, 120, 255), (120, 240, 220)),
        "narrative": ((34, 26, 28), (255, 190, 120), (220, 210, 255)),
        "unpredictable": ((16, 42, 42), (255, 110, 180), (120, 255, 230)),
    }
    bg, a, b = palettes.get(genre, ((20, 20, 20), (255, 255, 255), (200, 200, 200)))
    draw.rectangle([0, 0, W, H], fill=bg)
    # parallax background shapes based on genre
    for k in range(14):
        x = (k * 97 + int(t * (12 + k % 5))) % (W + 120) - 60
        y = 160 + (k * 53) % 240
        r = 18 + (k * 13) % 45
        col = tuple(int(c * (0.35 + 0.08 * (k % 4))) for c in a)
        if genre == "action": draw.rectangle([x, y, x + r * 2, y + r], outline=col, width=2)
        elif genre == "strategy": draw.rectangle([x, y, x + 46, y + 46], outline=col, width=2)
        elif genre == "exploration": draw.ellipse([x, y, x + r, y + r], outline=col, width=2)
        elif genre == "puzzle": draw.rectangle([x, y, x + 38, y + 38], outline=col, width=2); draw.line([x, y, x + 38, y + 38], fill=col, width=1)
        elif genre == "narrative": draw.polygon([(x, y), (x + 60, y + 90), (x - 60, y + 90)], outline=col)
        else: draw.ellipse([x, y, x + r + 20, y + r - 10], fill=col)
    # main player / focus object
    cx, cy = 480, 310 + int(12 * math.sin(t * 2.2 + frame_i * 0.1))
    if genre == "action":
        draw.rectangle([cx - 24, cy - 24, cx + 24, cy + 24], fill=a)
        if int(t * 4) % 3 == 0: draw.rectangle([cx + 26, cy - 8, cx + 120, cy + 4], fill=b)
    elif genre == "strategy":
        for i in range(3):
            for j in range(2):
                draw.rectangle([cx - 80 + i * 55, cy - 50 + j * 55, cx - 50 + i * 55, cy - 20 + j * 55], fill=a if (i + j) % 2 else b)
    elif genre == "exploration":
        draw.ellipse([cx - 30, cy - 30, cx + 30, cy + 30], fill=a)
        draw.rectangle([cx - 90, cy + 70, cx + 90, cy + 100], fill=b)
    elif genre == "puzzle":
        draw.rectangle([cx - 60, cy - 60, cx + 60, cy + 60], outline=b, width=4)
        draw.line([cx - 60, cy, cx + 60, cy - 40], fill=a, width=5)
    elif genre == "narrative":
        draw.rectangle([cx - 70, cy - 90, cx + 70, cy + 20], outline=a, width=3)
        draw.rectangle([cx - 110, cy + 80, cx + 110, cy + 140], fill=(20, 18, 20), outline=b, width=2)
    else:
        for k in range(8):
            x = cx + int(120 * math.cos(t * 2 + k)); y = cy + int(70 * math.sin(t * 3 + k * 1.7))
            draw.ellipse([x - 18, y - 18, x + 18, y + 18], fill=a if k % 2 else b)
    if flash > 0.05:
        overlay = Image.new("RGB", (W, H), (255, 255, 255))
        # alpha blend via numpy not needed here; draw translucent impossible on RGB; use solid border flash
        draw.rectangle([6, 6, W - 7, H - 7], outline=(255, 255, 255), width=int(2 + 8 * flash))
    # event flash banner
    if flash > 0.25:
        draw.rectangle([W - 340, 120, W - 20, 200], fill=(240, 225, 160))
        draw.text((W - 325, 142), "EVENT!", font=_font(FONT_MONO, 34), fill=(30, 20, 10))


def hud_string(st: dict) -> str:
    return f"HP:{int(st.get('hp', 0)):03d} SCORE:{int(st.get('score', 0)):05d} "+ \
           f"TEN:{int(st.get('tension', 0))} EVT:{st.get('event', 'READY'):<12}"[:52]


def render_frame(ep: Episode, t: float, frame_i: int = 0, bubbles=None) -> Image.Image:
    st, ev, flash = state_at(ep, t)
    img = Image.new("RGB", (W, H), (0, 0, 0))
    draw = ImageDraw.Draw(img)
    _genre_scene(draw, ep.genre, st, t, flash, frame_i)
    # HUD panel + monospaced single line (fixed grid for template OCR)
    draw.rectangle([0, 0, W, 62], fill=(10, 10, 14))
    hud = hud_string(st).ljust(52)[:52]
    x0 = 16
    font = _font(FONT_MONO, 19)
    for idx, ch in enumerate(hud):
        draw.text((x0 + idx * CELL_W, HUD_Y), ch, font=font, fill=(235, 245, 235))
    # bottom description panel
    draw.rectangle([0, H - 92, W, H], fill=(8, 8, 12))
    desc = ev.description_ja if ev is not None else "ゲームが始まる…"
    draw.text((24, H - 78), desc[:44], font=_font(FONT_JA, 24), fill=(250, 240, 200))
    draw.text((24, H - 42), f"t={t:05.1f}s  genre={ep.genre}", font=_font(FONT_MONO, 17), fill=(150, 170, 160))
    # commentary bubbles (speaker, text, emotion/timing optional)
    if bubbles:
        y = 84
        for b in bubbles[-4:]:
            sp = b.get("speaker", "A"); tx = b.get("text", ""); emo = b.get("emotion", "")
            bx0, bx1 = 300, W - 16
            lines = [tx[i:i + 34] for i in range(0, min(len(tx), 102), 34)]
            bh = 28 + 28 * len(lines)
            bg = (245, 248, 255) if sp == "A" else (255, 242, 224)
            draw.rounded_rectangle([bx0, y, bx1, y + bh], radius=12, fill=bg, outline=(90, 90, 110), width=2)
            draw.text((bx0 + 12, y + 5), f"{sp} {emo}", font=_font(FONT_JA, 16), fill=(150, 40, 40) if sp == "A" else (40, 70, 150))
            for li, ln in enumerate(lines):
                draw.text((bx0 + 12, y + 26 + li * 26), ln, font=_font(FONT_JA, 18), fill=(20, 20, 24))
            y += bh + 8
            if y > H - 140: break
    return img


# ---------------- perception approximation (pixels -> HUD text / change features)
_TEMPLATE_CACHE = {}


def _templates_flat():
    if "flat" in _TEMPLATE_CACHE: return _TEMPLATE_CACHE["flat"]
    rows = []
    for ch in HUD_CHARS:
        img = Image.new("L", (CELL_W, CELL_H), 0)
        ImageDraw.Draw(img).text((0, 0), ch, font=_font(FONT_MONO, 19), fill=255)
        arr = np.array(img, dtype=np.float32).reshape(-1) / 255.0
        arr = arr - arr.mean()
        n = np.linalg.norm(arr) + 1e-6
        rows.append(arr / n)
    mat = np.stack(rows, 0)
    _TEMPLATE_CACHE["flat"] = mat
    return mat


def ocr_hud(img: Image.Image, n_cells: int = 52, threshold: float = 0.72) -> tuple[str, list]:
    """Recognize HUD cells via vectorized pixel template matching (same rasterizer font)."""
    g = np.array(img.convert("L"), dtype=np.float32) / 255.0
    mat = _templates_flat()
    cells = np.zeros((n_cells, CELL_W * CELL_H), dtype=np.float32)
    blank = np.zeros(n_cells, dtype=bool)
    for idx in range(n_cells):
        x0 = 16 + idx * CELL_W
        crop = g[HUD_Y:HUD_Y + CELL_H, x0:x0 + CELL_W]
        if crop.shape != (CELL_H, CELL_W):
            pad = np.zeros((CELL_H, CELL_W), dtype=np.float32)
            pad[:crop.shape[0], :crop.shape[1]] = crop
            crop = pad
        if crop.max() < 0.25:
            blank[idx] = True
        v = crop.reshape(-1)
        v = v - v.mean()
        n = np.linalg.norm(v) + 1e-6
        cells[idx] = v / n
    sims = cells @ mat.T  # (n_cells, n_chars)
    best_idx = sims.argmax(1)
    out = []; confs = []
    for idx in range(n_cells):
        if blank[idx]:
            out.append(" "); confs.append(1.0); continue
        s = float(sims[idx, best_idx[idx]])
        out.append(HUD_CHARS[int(best_idx[idx])] if s >= threshold else "?")
        confs.append(round(s, 3))
    return "".join(out).rstrip(), confs


def perceive_frame(prev_img: Image.Image | None, img: Image.Image) -> dict:
    arr = np.array(img.convert("RGB"), dtype=np.float32)
    hud, confs = ocr_hud(img)
    diff = 0.0; hist_change = 0.0
    if prev_img is not None:
        parr = np.array(prev_img.convert("RGB"), dtype=np.float32)
        region = slice(110, H - 100)
        diff = float(np.abs(arr[region] - parr[region]).mean() / 255.0)
        h1 = np.histogram(arr[region, :, 0], bins=16, range=(0, 255))[0].astype(np.float32)
        h2 = np.histogram(parr[region, :, 0], bins=16, range=(0, 255))[0].astype(np.float32)
        hist_change = float(1 - (h1 @ h2) / ((np.linalg.norm(h1) * np.linalg.norm(h2)) + 1e-6))
    return {"hud_text": hud, "ocr_mean_conf": round(float(np.mean(confs)), 3), "pixel_diff": round(diff, 4),
            "hist_change": round(hist_change, 4), "event_flash": bool(diff > 0.08 or hist_change > 0.35)}


def parse_hud(hud: str) -> dict:
    import re
    out = {}
    m = re.search(r"HP:(\d+)", hud)
    if m: out["hp"] = int(m.group(1))
    m = re.search(r"SCORE:(\d+)", hud)
    if m: out["score"] = int(m.group(1))
    m = re.search(r"TEN:(\d+)", hud)
    if m: out["tension"] = int(m.group(1))
    m = re.search(r"EVT:([A-Z_0-9]+)", hud)
    if m: out["event"] = m.group(1)
    return out


def write_episode_video(ep: Episode, out_path: str, fps: int = 5, start: float = 0.0, end: float | None = None,
                        commentary: list | None = None, max_seconds: float | None = None):
    import cv2
    end = ep.duration if end is None else min(end, ep.duration)
    if max_seconds: end = min(end, start + max_seconds)
    n_frames = max(1, int((end - start) * fps))
    vw = cv2.VideoWriter(out_path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    for i in range(n_frames):
        t = start + i / fps
        bub = None
        if commentary:
            window = [c for c in commentary if c.get("shown_at", c.get("t", 0)) <= t < c.get("shown_at", c.get("t", 0)) + 4.0]
            if window: bub = window
        img = render_frame(ep, t, i, bub)
        vw.write(cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR))
    vw.release()
    return {"path": out_path, "frames": n_frames, "fps": fps, "seconds": round(n_frames / fps, 2)}


if __name__ == "__main__":
    import json, sys
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("videos/frames")
    out_dir.mkdir(parents=True, exist_ok=True)
    for genre in ["action", "strategy", "exploration", "puzzle", "narrative", "unpredictable"]:
        ep = make_episode(genre, seed=3, duration=30.0, n_events=12)
        img = render_frame(ep, 8.0, 10)
        img.save(out_dir / f"frame_{genre}.png")
        prev = render_frame(ep, 7.6, 9)
        perc = perceive_frame(prev, img)
        print(genre, perc, parse_hud(perc["hud_text"]))

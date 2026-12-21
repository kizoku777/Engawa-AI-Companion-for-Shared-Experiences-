#!/usr/bin/env python3
"""Render a lightweight side-by-side comparison video from Stage A simulation timelines:
left = Config A (one line per API call), right = Config E (streaming + lookahead + distilled replanning).
Uses existing read-only character textures from engawa assets (no new character assets) on a shared synthetic
game-event stream. Clearly labeled as Stage A simulation/fake SSE, not real API or real game footage.
"""
from __future__ import annotations
import json, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np
try:
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FFMPEG = "ffmpeg"

ROOT = Path(__file__).resolve().parents[1]
W, H = 1024, 512
FPS = 24; DURATION_S = 30

def font(size, bold=False):
    for p in ["C:/Windows/Fonts/meiryo.ttc", "C:/Windows/Fonts/YuGothM.ttc", "C:/Windows/Fonts/msgothic.ttc"]:
        try: return ImageFont.truetype(p, size)
        except Exception: pass
    return ImageFont.load_default()

def load_asset(path: Path, size: int):
    if path.exists():
        im = Image.open(path).convert("RGBA")
        im.thumbnail((size, size), Image.LANCZOS)
        return im
    im = Image.new("RGBA", (size, size), (120, 120, 160, 255)); return im

def load_timeline(cfg: str):
    p = ROOT / "results/sim_timelines" / f"{cfg}_action_10min.json"
    return json.loads(p.read_text(encoding="utf-8"))

def pick_window(tl_a, tl_e):
    # choose a 30s window with a user interrupt and lively events
    ev = [x for x in tl_e["timeline"] if x["type"] == "user_interrupt"]
    start = max(0, (ev[0]["t_ms"] - 8000)) if ev else 30000
    return start, start + DURATION_S * 1000

def draw_panel(base: Image.Image, cfg: str, data: dict, start_ms: int, t_ms: int, x0: int, w: int, char_img: Image.Image):
    d = ImageDraw.Draw(base, "RGBA")
    c = base.crop((x0, 0, x0 + w, H)).convert("RGBA")
    arr = np.array(c).astype(np.float32)
    arr[:, :, :3] = arr[:, :, :3] * 0.55 + np.array([30, 33, 52], dtype=np.float32) * 0.45
    base.paste(Image.fromarray(arr.astype(np.uint8), "RGBA"), (x0, 0))
    d = ImageDraw.Draw(base, "RGBA")
    d.rounded_rectangle((x0 + 10, 10, x0 + w - 10, H - 10), radius=14, outline=(90, 100, 150, 255), width=2)
    label = "A: 1行ごとAPI呼出 (single-line call)" if cfg == "A" else "E: streaming + lookahead + 蒸留再計画MLP"
    d.text((x0 + 20, 18), label, font=font(16, True), fill=(245, 245, 255))
    # character image
    base.paste(char_img, (x0 + w // 2 - char_img.width // 2, 150), char_img)
    # current/latest event
    events = [e for e in data["timeline"] if e["type"] in ("world_event", "user_interrupt") and e["t_ms"] <= t_ms]
    if events:
        e = events[-1]; age = (t_ms - e["t_ms"]) / 1000.0
        if age < 12:
            txt = {"world_event": f"画面イベント: {e.get('event_type','')} (Δ{e.get('semantic_delta',0):.2f})", "user_interrupt": "ユーザー割り込み"}[e["type"]]
            d.rounded_rectangle((x0 + 20, 48, x0 + w - 20, 74), radius=8, fill=(70, 50, 90, 220))
            d.text((x0 + 28, 53), txt[:44], font=font(14), fill=(255, 240, 180))
    # current line bubble (last line started within its speech duration)
    lines = [l for l in data["timeline"] if l["type"] == "line" and l["t_ms"] <= t_ms]
    if lines:
        l = lines[-1]; dur = l.get("speech_ms", 900)
        if t_ms - l["t_ms"] <= dur + 250:
            spk = "A" if l["speaker"] == "A" else "B"
            text = f"{spk}: {l['text']}"
            stale = l.get("stale", False)
            bx0, by0, bx1, by1 = x0 + 24, 330, x0 + w - 24, 408
            d.rounded_rectangle((bx0, by0, bx1, by1), radius=14, fill=(45, 48, 72, 235), outline=(240, 160, 160, 255) if stale else (150, 180, 240, 255), width=2)
            # wrap text to 2 lines
            d.text((bx0 + 12, by0 + 10), text[:26], font=font(16), fill=(255, 220, 220) if stale else (245, 245, 255))
            if len(text) > 26: d.text((bx0 + 12, by0 + 34), text[26:52], font=font(16), fill=(255, 220, 220) if stale else (245, 245, 255))
            if stale: d.text((bx1 - 70, by0 + 8), "STALE", font=font(13, True), fill=(255, 140, 140))
    # cumulative metrics up to t_ms
    win_start = start_ms
    calls = [c for c in data["timeline"] if c["type"] == "api_call_start" and win_start <= c["t_ms"] <= t_ms]
    lns = [l for l in data["timeline"] if l["type"] == "line" and win_start <= l["t_ms"] <= t_ms]
    stale = sum(1 for l in lns if l.get("stale"))
    disc = sum(x.get("count", 1) for x in data["timeline"] if x["type"] == "discard" and win_start <= x["t_ms"] <= t_ms)
    # recent API flash
    recent_call = any(0 <= t_ms - c["t_ms"] <= 600 for c in calls)
    if recent_call:
        d.ellipse((x0 + w - 54, 18, x0 + w - 32, 40), fill=(255, 110, 90, 255))
        d.text((x0 + w - 148, 20), "API CALL", font=font(13, True), fill=(255, 180, 160))
    d.text((x0 + 24, 424), f"lines={len(lns)}  calls={len(calls)}  stale={stale} ({100*stale/max(1,len(lns)):.0f}%)  discard={disc}", font=font(13), fill=(210, 215, 235))
    d.text((x0 + 24, 448), f"window t={int((t_ms-win_start)/1000):02d}s / {DURATION_S}s  (Stage A simulation: fake SSE / authored event stream)", font=font(12), fill=(160, 166, 190))
    d.text((x0 + 24, 470), "Stage A simulation only; not real API; mock events; existing texture read-only", font=font(11), fill=(140, 146, 170))

def main():
    (ROOT / "videos").mkdir(exist_ok=True)
    data_a = load_timeline("A"); data_e = load_timeline("E")
    start, end = pick_window(data_a, data_e)
    assets = ROOT.parents[1] / "engawa/app/src/main/assets/characters"
    char_img = load_asset(assets / "itako/textures/idle.webp", 230)
    n_frames = FPS * DURATION_S
    out = ROOT / "videos/commentary_A_vs_E_30s.mp4"
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "27", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    still_saved = False
    for i in range(n_frames):
        t_ms = start + int(i * 1000 / FPS)
        base = Image.new("RGBA", (W, H), (22, 24, 36, 255))
        draw_panel(base, "A", data_a, start, t_ms, 0, W // 2, char_img)
        # shift right panel character? draw_panel has x0 param; create copy of draw_panel with x0 offset via separate call
        # draw manually for right using translated drawing: easiest re-run function on full canvas with x0=W//2
        draw_panel(base, "E", data_e, start, t_ms, W // 2, W // 2, char_img)
        proc.stdin.write(np.asarray(base.convert("RGB"), dtype=np.uint8).tobytes())
        if not still_saved and t_ms >= start + 12000:
            base.convert("RGB").save(ROOT / "videos/commentary_A_vs_E_still.png"); still_saved = True
    proc.stdin.close(); rc = proc.wait()
    print("VIDEO_DONE", out, out.stat().st_size, "rc", rc, "window", start, end)

if __name__ == "__main__":
    main()

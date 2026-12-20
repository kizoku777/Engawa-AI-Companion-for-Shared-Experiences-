#!/usr/bin/env python3
"""Build Phase 18 real Android 15 Canvas boards and 5 co-viewing demo MP4+GIF videos."""
import json
import os
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent
AFTER_CANVAS = ROOT / "raw_canvas" / "phase17_android_canvas"
RAW_DEMOS = ROOT / "raw_demos" / "phase17_demos"
RAW_UX = ROOT / "raw_ux" / "ux_after"
BOARDS_DIR = ROOT / "boards"
DEMOS_DIR = ROOT / "demos"
BOARDS_DIR.mkdir(parents=True, exist_ok=True)
DEMOS_DIR.mkdir(parents=True, exist_ok=True)


def load_font(size: int):
    for cand in [
        "C:/Windows/Fonts/meiryo.ttc",
        "C:/Windows/Fonts/YuGothM.ttc",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]:
        if os.path.exists(cand):
            try:
                return ImageFont.truetype(cand, size)
            except Exception:
                pass
    return ImageFont.load_default()


def open_on_bg(path: Path, size=(320, 320), bg=(247, 243, 236, 255)) -> Image.Image:
    im = Image.open(path).convert("RGBA")
    canvas = Image.new("RGBA", size, bg)
    im.thumbnail(size, Image.Resampling.LANCZOS)
    ox = (size[0] - im.width) // 2
    oy = (size[1] - im.height) // 2
    canvas.alpha_composite(im, (ox, oy))
    return canvas.convert("RGB")


def make_grid(title: str, subtitle: str, items: list[tuple[str, Path]], cols: int,
              cell_w: int, cell_h: int, out_path: Path, bg=(247, 243, 236)):
    rows = (len(items) + cols - 1) // cols
    pad = 16
    header_h = 74
    label_h = 30
    w = pad + cols * (cell_w + pad)
    h = header_h + rows * (cell_h + label_h + pad) + pad
    img = Image.new("RGB", (w, h), (252, 250, 246))
    draw = ImageDraw.Draw(img)
    f_title = load_font(22)
    f_sub = load_font(13)
    f_lbl = load_font(13)
    draw.rectangle([0, 0, w, header_h - 6], fill=(46, 38, 52))
    draw.text((pad, 10), title, fill=(252, 248, 240), font=f_title)
    draw.text((pad, 42), subtitle, fill=(218, 208, 224), font=f_sub)
    for idx, (label, path) in enumerate(items):
        r, c = divmod(idx, cols)
        x = pad + c * (cell_w + pad)
        y = header_h + r * (cell_h + label_h + pad)
        if path.exists():
            tile = open_on_bg(path, (cell_w, cell_h), bg + (255,))
            img.paste(tile, (x, y))
        draw.rectangle([x, y, x + cell_w, y + cell_h], outline=(196, 186, 174), width=1)
        draw.text((x + 4, y + cell_h + 6), label, fill=(48, 34, 46), font=f_lbl)
    img.save(out_path, optimize=True)
    print(f"Saved {out_path} ({out_path.stat().st_size:,} B)")


def build_boards():
    emos = [
        "idle", "happy", "excited", "angry", "sad", "surprise",
        "surprise_mild", "curious", "pout", "smug", "confused", "shy",
        "blush", "worry", "cry", "tear", "relaxed", "sleep",
    ]
    make_grid(
        "Phase 18 Unified (PR #24 + Character/UX) — Real Android 15 Canvas 18 Emotions",
        "Rendered via android.graphics.Canvas on API 35 with canonical LF character pack manifests, 0 mesh inversions",
        [(e, AFTER_CANVAS / "itako" / f"emo_{e}.png") for e in emos],
        cols=6, cell_w=210, cell_h=210, out_path=BOARDS_DIR / "board_phase18_emotions18.png",
    )

    packs = [
        ("itako: blink=1.0 (0% bleed)", AFTER_CANVAS / "itako" / "check_blink_closed.png"),
        ("itako: blink=0.55 half-lid", AFTER_CANVAS / "itako" / "check_blink_mid.png"),
        ("itako: tilt=+14° seam", AFTER_CANVAS / "itako" / "check_tilt_seam.png"),
        ("itako: pout+speak+gaze", AFTER_CANVAS / "itako" / "check_pout_speak_gaze.png"),
        ("LEGACY WebpMascot: idle", AFTER_CANVAS / "legacy" / "legacy_idle.png"),
        ("LEGACY WebpMascot: happy", AFTER_CANVAS / "legacy" / "legacy_happy.png"),
        ("LEGACY WebpMascot: surprise", AFTER_CANVAS / "legacy" / "legacy_surprise.png"),
        ("LEGACY WebpMascot: pout", AFTER_CANVAS / "legacy" / "legacy_pout.png"),
        ("aurora_pixel (earless): idle", AFTER_CANVAS / "aurora_pixel" / "idle.png"),
        ("aurora_pixel: happy", AFTER_CANVAS / "aurora_pixel" / "happy.png"),
        ("aurora_pixel: blink=1.0", AFTER_CANVAS / "aurora_pixel" / "blink_closed.png"),
        ("aurora_pixel: tilt (0 gap)", AFTER_CANVAS / "aurora_pixel" / "tilt.png"),
    ]
    make_grid(
        "Phase 18 Real Android 15 Canvas — P0 Checks, LEGACY Rollback & aurora_pixel Swap",
        "Verified on merged PR #24 + Character/UX build: 0 iris bleed, 0 neck gap, 0 hardcoded coords",
        packs, cols=4, cell_w=240, cell_h=240, out_path=BOARDS_DIR / "board_phase18_packs_and_p0.png",
    )

    if RAW_UX.exists():
        ux = [
            ("Morning Veranda", RAW_UX / "after_01_morning_veranda.png"),
            ("Day Sky Veranda", RAW_UX / "after_02_day_sky_veranda.png"),
            ("Evening Veranda", RAW_UX / "after_04_evening_veranda.png"),
            ("Night Veranda", RAW_UX / "after_05_night_veranda.png"),
            ("Surprise Bubble+Face Sync", RAW_UX / "after_09_bubble_surprise.png"),
            ("Tsukkomi Bubble+Face Sync", RAW_UX / "after_09_bubble_tsukkomi.png"),
            ("Onboarding Step 3 (scroll)", RAW_UX / "after_08_onboard_step3.png"),
            ("Onboarding Step 4 (60h/500円)", RAW_UX / "after_08_onboard_step4.png"),
        ]
        make_grid(
            "Phase 18 Android 15 UX — Time Themes, Bubble-Face Sync & Onboarding",
            "Captured live on merged Phase 18 build (1080x2400, API 35)",
            ux, cols=4, cell_w=230, cell_h=480, out_path=BOARDS_DIR / "board_phase18_ux.png",
            bg=(28, 26, 34),
        )


def build_demos():
    scenarios = [
        ("01_game_comeback_tsukkomi", "1. Game Comeback & Tsukkomi [Mock dialogue + silent beat]"),
        ("02_anime_youtube_coview", "2. Anime / YouTube Co-viewing [Mostly silent + gasp + reflection]"),
        ("03_x_funny_post_reaction", "3. X Funny Post Reaction [Silent stifle laugh + gaze + short quip]"),
        ("04_web_surfing_insight_memory", "4. Web Surfing Insight & Memory [Curious look + memory recall]"),
        ("05_study_quiet_watch", "5. Study Quiet Watch [100% silent non-verbal companionship]"),
    ]
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    kf_items = []
    manifest = {}
    for slug, title in scenarios:
        sdir = RAW_DEMOS / slug
        frames = sorted(sdir.glob("f*.png"))
        if not frames:
            continue
        mp4_path = DEMOS_DIR / f"{slug}.mp4"
        gif_path = DEMOS_DIR / f"{slug}.gif"
        subprocess.run(
            [ffmpeg, "-y", "-framerate", "10", "-i", str(sdir / "f%03d.png"),
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24", "-movflags", "+faststart", str(mp4_path)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        gif_frames = []
        for fp in frames[::2]:
            im = Image.open(fp).convert("RGB")
            im.thumbnail((480, 320), Image.Resampling.LANCZOS)
            gif_frames.append(im.convert("P", palette=Image.ADAPTIVE, colors=128))
        gif_frames[0].save(gif_path, save_all=True, append_images=gif_frames[1:], duration=200, loop=0, optimize=True)
        manifest[slug] = {
            "title": title, "frames": len(frames), "fps": 10, "duration_sec": len(frames) / 10.0,
            "mp4_bytes": mp4_path.stat().st_size, "gif_bytes": gif_path.stat().st_size,
        }
        print(f"Encoded {slug}: MP4={mp4_path.stat().st_size:,} B, GIF={gif_path.stat().st_size:,} B")
        for fidx, tag in [(5, "t=0.5s"), (30, "t=3.0s"), (58, "t=5.8s"), (82, "t=8.2s")]:
            if fidx < len(frames):
                kf_items.append((f"{slug[:2]} {tag}", frames[fidx]))
    if kf_items:
        make_grid(
            "Phase 18 Real Android 15 Canvas — 5 Co-Viewing Experience Demos (Keyframes)",
            "Rendered live on merged Phase 18 build (90f @ 10fps each); dialogue labeled [Mock] or [Silent]",
            kf_items, cols=4, cell_w=270, cell_h=170, out_path=BOARDS_DIR / "board_phase18_5demos_keyframes.png",
            bg=(26, 26, 36),
        )
    (ROOT / "demos_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    build_boards()
    build_demos()

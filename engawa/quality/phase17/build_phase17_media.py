#!/usr/bin/env python3
"""Build Phase 17 real Android 15 Canvas Before/After boards and 5 co-viewing demo videos."""
import json
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg
import subprocess

ROOT = Path(__file__).resolve().parent
BEFORE_CANVAS = ROOT / "before_android_canvas"
AFTER_CANVAS = ROOT / "raw_canvas" / "phase17_android_canvas"
RAW_DEMOS = ROOT / "raw_demos" / "phase17_demos"
RAW_UX = ROOT / "raw_ux" / "ux_after"
PREV_UX = ROOT.parents[1] / "AFTER_SCREENSHOTS"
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


def build_before_after_p0():
    pairs = [
        ("BEFORE: blink=1.0 (Android Paint alpha bleed)", BEFORE_CANVAS / "itako" / "check_blink_closed.png"),
        ("AFTER: blink=1.0 (0% iris bleed, opaque lid)", AFTER_CANVAS / "itako" / "check_blink_closed.png"),
        ("BEFORE: tilt=+14° (ear slit + non-uniform UV)", BEFORE_CANVAS / "itako" / "check_tilt_seam.png"),
        ("AFTER: tilt=+14° (aligned ear + uniform UV)", AFTER_CANVAS / "itako" / "check_tilt_seam.png"),
        ("BEFORE: pout+speak+gaze (translucent face clear)", BEFORE_CANVAS / "itako" / "check_pout_speak_gaze.png"),
        ("AFTER: pout+speak+gaze (opaque clear + lip-sync)", AFTER_CANVAS / "itako" / "check_pout_speak_gaze.png"),
        ("BEFORE: blink=0.55 half-lid (alpha bleed)", BEFORE_CANVAS / "itako" / "check_blink_mid.png"),
        ("AFTER: blink=0.55 half-lid (clean eyelid)", AFTER_CANVAS / "itako" / "check_blink_mid.png"),
    ]
    make_grid(
        "Phase 17 Real Android 15 Canvas — BEFORE vs AFTER Visual Fixes",
        "Measured on Android 15 (API 35) Canvas: fillPaint alpha reset, uniform drawBitmapMesh UV, aligned earErasePolys",
        pairs, cols=2, cell_w=360, cell_h=360, out_path=BOARDS_DIR / "board_android15_before_after_p0.png"
    )


def build_emotions18():
    emos = [
        "idle", "happy", "excited", "angry", "sad", "surprise",
        "surprise_mild", "curious", "pout", "smug", "confused", "shy",
        "blush", "worry", "cry", "tear", "relaxed", "sleep",
    ]
    items = [(e, AFTER_CANVAS / "itako" / f"emo_{e}.png") for e in emos]
    make_grid(
        "Phase 17 Real Android 15 Canvas — itako 18 Emotions (Stage 4 Portable + drawBitmapMesh)",
        "All 18 emotions rendered directly via android.graphics.Canvas on Android 15 (API 35), 0 mesh inversions",
        items, cols=6, cell_w=210, cell_h=210, out_path=BOARDS_DIR / "board_android15_emotions18.png"
    )


def build_packs_and_legacy():
    items = [
        ("itako Portable: idle", AFTER_CANVAS / "itako" / "emo_idle.png"),
        ("itako Portable: happy", AFTER_CANVAS / "itako" / "emo_happy.png"),
        ("itako Portable: surprise", AFTER_CANVAS / "itako" / "emo_surprise.png"),
        ("itako Portable: pout+talk", AFTER_CANVAS / "itako" / "check_pout_speak_gaze.png"),
        ("LEGACY WebpMascot: idle", AFTER_CANVAS / "legacy" / "legacy_idle.png"),
        ("LEGACY WebpMascot: happy", AFTER_CANVAS / "legacy" / "legacy_happy.png"),
        ("LEGACY WebpMascot: surprise", AFTER_CANVAS / "legacy" / "legacy_surprise.png"),
        ("LEGACY WebpMascot: pout", AFTER_CANVAS / "legacy" / "legacy_pout.png"),
        ("aurora_pixel (non-fox): idle", AFTER_CANVAS / "aurora_pixel" / "idle.png"),
        ("aurora_pixel: happy", AFTER_CANVAS / "aurora_pixel" / "happy.png"),
        ("aurora_pixel: surprise", AFTER_CANVAS / "aurora_pixel" / "surprise.png"),
        ("aurora_pixel: tilt+neck (0 gap)", AFTER_CANVAS / "aurora_pixel" / "tilt.png"),
    ]
    make_grid(
        "Phase 17 Real Android 15 Canvas — itako vs LEGACY vs aurora_pixel Pack Swap",
        "Portable pack swap without engine edits: 512x512 fox-ear (itako), LEGACY WebP fallback, 256x384 non-fox-ear (aurora_pixel)",
        items, cols=4, cell_w=240, cell_h=240, out_path=BOARDS_DIR / "board_android15_packs_and_legacy.png"
    )


def build_ux_board():
    if not RAW_UX.exists():
        print("Skipping UX board (raw_ux missing)")
        return
    pairs = [
        ("PREV Onboarding Step 3 (21ebee4)", PREV_UX / "after_08_onboard_step3.png"),
        ("PHASE 17 Onboarding Step 3 (scrollbar+pad)", RAW_UX / "after_08_onboard_step3.png"),
        ("PREV Onboarding Step 4 (21ebee4)", PREV_UX / "after_08_onboard_step4.png"),
        ("PHASE 17 Onboarding Step 4 (60h/500円)", RAW_UX / "after_08_onboard_step4.png"),
        ("PREV Onboarding Step 5 (21ebee4)", PREV_UX / "after_08_onboard_step5.png"),
        ("PHASE 17 Onboarding Step 5 (clean wrap)", RAW_UX / "after_08_onboard_step5.png"),
        ("PREV Surprise Bubble (21ebee4)", PREV_UX / "after_09_bubble_surprise.png"),
        ("PHASE 17 Surprise (face-bubble sync)", RAW_UX / "after_09_bubble_surprise.png"),
        ("PHASE 17 Morning Veranda", RAW_UX / "after_01_morning_veranda.png"),
        ("PHASE 17 Day Sky Veranda", RAW_UX / "after_02_day_sky_veranda.png"),
        ("PHASE 17 Evening Veranda", RAW_UX / "after_04_evening_veranda.png"),
        ("PHASE 17 Night Veranda", RAW_UX / "after_05_night_veranda.png"),
        ("PHASE 17 Tsukkomi (face-bubble sync)", RAW_UX / "after_09_bubble_tsukkomi.png"),
        ("PHASE 17 Joy Bubble", RAW_UX / "after_09_bubble_joy.png"),
        ("PHASE 17 Insight Bubble", RAW_UX / "after_09_bubble_insight_collapsed.png"),
        ("PHASE 17 Day Settings", RAW_UX / "after_02b_day_sky_settings.png"),
    ]
    make_grid(
        "Phase 17 Android 15 UX Verification — Onboarding, Time Themes, Bubble-Expression Sync",
        "Captured live on Android 15 emulator (1080x2400). Phase 17 fixes: Step 3-5 scrollbars/padding, 60h/500円 budget guide, Veranda face-bubble sync",
        pairs, cols=4, cell_w=230, cell_h=480, out_path=BOARDS_DIR / "board_android15_ux_verification.png",
        bg=(28, 26, 34)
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
            print(f"Missing demo frames in {sdir}")
            continue
        mp4_path = DEMOS_DIR / f"{slug}.mp4"
        gif_path = DEMOS_DIR / f"{slug}.gif"
        cmd = [
            ffmpeg, "-y", "-framerate", "10", "-i", str(sdir / "f%03d.png"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24", "-movflags", "+faststart",
            str(mp4_path),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # Compact GIF (every 2nd frame = 5fps, 45 frames, 480px wide)
        gif_frames = []
        for fp in frames[::2]:
            im = Image.open(fp).convert("RGB")
            im.thumbnail((480, 320), Image.Resampling.LANCZOS)
            gif_frames.append(im.convert("P", palette=Image.ADAPTIVE, colors=128))
        gif_frames[0].save(
            gif_path, save_all=True, append_images=gif_frames[1:],
            duration=200, loop=0, optimize=True
        )
        manifest[slug] = {
            "title": title,
            "frames": len(frames),
            "fps": 10,
            "duration_sec": len(frames) / 10.0,
            "mp4_bytes": mp4_path.stat().st_size,
            "gif_bytes": gif_path.stat().st_size,
        }
        print(f"Encoded {slug}: MP4={mp4_path.stat().st_size:,} B, GIF={gif_path.stat().st_size:,} B")
        for fidx, tag in [(5, "t=0.5s"), (30, "t=3.0s"), (58, "t=5.8s"), (82, "t=8.2s")]:
            if fidx < len(frames):
                kf_items.append((f"{slug[:2]} {tag}", frames[fidx]))
    if kf_items:
        make_grid(
            "Phase 17 Real Android 15 Canvas — 5 Co-Viewing Experience Demos (Keyframes)",
            "Rendered live on Android 15 Canvas (90 frames @ 10fps each); dialogue lines are explicitly labeled [Mock] or [Silent]",
            kf_items, cols=4, cell_w=270, cell_h=170, out_path=BOARDS_DIR / "board_android15_5demos_keyframes.png",
            bg=(26, 26, 36)
        )
    (ROOT / "demos_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    build_before_after_p0()
    build_emotions18()
    build_packs_and_legacy()
    build_ux_board()
    build_demos()

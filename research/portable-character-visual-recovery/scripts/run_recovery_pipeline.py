import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"C:\Users\junca\.gemini\antigravity\scratch\engawa-fix-visual-quality")
REC = ROOT / "research" / "portable-character-visual-recovery"
ENGAWA = ROOT / "engawa"
CHARS = ENGAWA / "app" / "src" / "main" / "assets" / "characters"
CACHE = REC / ".cache"
DECODED = CACHE / "decoded_pngs"
RENDERS = CACHE / "renders_after"
BOARDS = REC / "VISUAL_RECOVERY_BOARDS"
PRE_RENDERS = Path(r"C:\Users\junca\.gemini\antigravity\scratch\engawa-visual-qa-worktree\research\character-experience-visual-qa\.cache\java2d_renders")
STAGE4_SEQ = Path(r"C:\Users\junca\.gemini\antigravity\scratch\engawa-stage4-worktree\research\character-visual-consistency-stage4\DEMOS\transparent_seq")

BOARDS.mkdir(parents=True, exist_ok=True)
RENDERS.mkdir(parents=True, exist_ok=True)
DECODED.mkdir(parents=True, exist_ok=True)

def load_font(sz):
    for p in ["C:/Windows/Fonts/meiryo.ttc", "C:/Windows/Fonts/msgothic.ttc", "C:/Windows/Fonts/arial.ttf"]:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()

def decode_packs():
    count = 0
    for pack in ["itako", "aurora_pixel"]:
        src_root = CHARS / pack / "textures"
        dst_root = DECODED / pack / "textures"
        for f in src_root.rglob("*"):
            if not f.is_file():
                continue
            rel = f.relative_to(src_root)
            out = dst_root / rel.with_suffix(".png")
            if out.exists():
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            Image.open(f).convert("RGBA").save(out)
            count += 1
    print(f"Decoded {count} new textures into {DECODED}")

def find_json_jar():
    gradle_cache = Path.home() / ".gradle" / "caches" / "modules-2" / "files-2.1" / "org.json" / "json"
    jars = sorted(gradle_cache.rglob("*.jar"))
    if not jars:
        raise FileNotFoundError("org.json jar not found in ~/.gradle/caches")
    return jars[-1]

def compile_and_run_java():
    cls_dir = CACHE / "classes"
    cls_dir.mkdir(parents=True, exist_ok=True)
    json_jar = find_json_jar()
    anim_dir = ENGAWA / "app" / "src" / "main" / "java" / "dev" / "engawa" / "anim"
    java_files = [str(p) for p in sorted(anim_dir.glob("*.java")) if p.name != "AndroidCharacterCanvas.java"]
    java_files.append(str(REC / "harness" / "Java2dRecoveryRunner.java"))
    cmd_c = ["javac", "-encoding", "UTF-8", "-cp", str(json_jar), "-d", str(cls_dir)] + java_files
    subprocess.run(cmd_c, check=True)
    cmd_r = ["java", "-cp", f"{cls_dir};{json_jar}", "Java2dRecoveryRunner", str(CHARS), str(DECODED), str(RENDERS)]
    res = subprocess.run(cmd_r, check=True, capture_output=True, text=True)
    print(res.stdout)

def paste_tile(canvas, img_path, x, y, w, h, bg=(220, 226, 236), zoom_box=None):
    box = Image.new("RGBA", (w, h), bg + (255,))
    im = Image.open(img_path).convert("RGBA")
    if zoom_box:
        iw, ih = im.size
        im = im.crop((int(iw * zoom_box[0]), int(ih * zoom_box[1]), int(iw * zoom_box[2]), int(ih * zoom_box[3])))
    im.thumbnail((w - 6, h - 6), Image.Resampling.LANCZOS)
    box.alpha_composite(im, ((w - im.width) // 2, (h - im.height) // 2))
    canvas.paste(box.convert("RGB"), (x, y))

def build_boards():
    f_t = load_font(21)
    f_s = load_font(14)
    f_l = load_font(13)

    # Board 1: BEFORE (5b66cfe) vs AFTER (fixed) for all 6 P0 defects
    b1 = Image.new("RGB", (1360, 1480), (22, 24, 32))
    d1 = ImageDraw.Draw(b1)
    d1.text((20, 14), "BEFORE (5b66cfe) vs AFTER (fix/portable-character-visual-quality) - P0 Visual Recovery Proof", fill=(245, 245, 250), font=f_t)
    d1.text((20, 44), "Real pixel renders from unmodified-API Stage4CharacterRenderer.java (zero mock Canvas assumptions)", fill=(150, 235, 185), font=f_s)
    rows = [
        ("QA-P0-01/02: Idle & Bangs Order", PRE_RENDERS / "phase1_itako/expr_idle.png", RENDERS / "phase1_itako/emo_idle.png", (0.24, 0.14, 0.84, 0.58)),
        ("QA-P0-01: Blink Closed (blink=1.0)", PRE_RENDERS / "phase1_itako/check_blink_closed.png", RENDERS / "phase1_itako/check_blink_closed.png", (0.24, 0.14, 0.84, 0.58)),
        ("QA-P0-01/03: Excited & Angry Symmetry", PRE_RENDERS / "phase1_itako/expr_angry.png", RENDERS / "phase1_itako/emo_angry.png", (0.24, 0.14, 0.84, 0.58)),
        ("QA-P0-04: Tilt (+14 deg) & Ear Seam", PRE_RENDERS / "phase1_itako/check_tilt_seam.png", RENDERS / "phase1_itako/check_tilt_seam.png", (0.14, 0.08, 0.90, 0.72)),
    ]
    for i, (title, pre_p, post_p, zb) in enumerate(rows):
        y = 78 + i * 345
        d1.rectangle([16, y, 1344, y + 332], fill=(32, 35, 46), outline=(70, 76, 94))
        d1.text((28, y + 8), title, fill=(240, 242, 252), font=f_s)
        paste_tile(b1, pre_p, 28, y + 34, 290, 284)
        d1.text((34, y + 38), "BEFORE (5b66cfe)", fill=(170, 30, 30), font=f_l)
        paste_tile(b1, pre_p, 330, y + 34, 290, 284, zoom_box=zb)
        d1.text((336, y + 38), "BEFORE Zoom", fill=(170, 30, 30), font=f_l)
        paste_tile(b1, post_p, 710, y + 34, 290, 284)
        d1.text((716, y + 38), "AFTER (Fixed)", fill=(20, 120, 50), font=f_l)
        paste_tile(b1, post_p, 1012, y + 34, 290, 284, zoom_box=zb)
        d1.text((1018, y + 38), "AFTER Zoom", fill=(20, 120, 50), font=f_l)
    b1.save(BOARDS / "01_before_after_p0_itako.png")

    # Board 2: 18 Emotions Grid (AFTER fix)
    emos = ["idle","happy","excited","angry","sad","surprise","surprise_mild","curious","pout","smug","confused","shy","blush","worry","cry","tear","relaxed","sleep"]
    b2 = Image.new("RGB", (1540, 880), (22, 24, 32))
    d2 = ImageDraw.Draw(b2)
    d2.text((20, 14), "AFTER FIX: Itako 18 Emotions Real-Pixel Verification (Single Eyes, Bangs Over Brows, Mirrored Lashes)", fill=(245, 245, 250), font=f_t)
    for idx, emo in enumerate(emos):
        r, c = divmod(idx, 6)
        x, y = 20 + c * 252, 58 + r * 270
        paste_tile(b2, RENDERS / f"phase1_itako/emo_{emo}.png", x, y, 240, 240, zoom_box=(0.18, 0.10, 0.88, 0.72))
        d2.text((x + 6, y + 244), emo, fill=(230, 236, 248), font=f_l)
    b2.save(BOARDS / "02_after_18_emotions_itako.png")

    # Board 3: QA-P0-05 Aurora Pixel Swap BEFORE vs AFTER
    b3 = Image.new("RGB", (1340, 760), (22, 24, 32))
    d3 = ImageDraw.Draw(b3)
    d3.text((20, 14), "QA-P0-05: Aurora Pixel (256x384) Character Swap - BEFORE (5b66cfe) vs AFTER (Pack-Normalized)", fill=(245, 245, 250), font=f_t)
    pre_au = [
        ("BEFORE idle", PRE_RENDERS / "phase2_swap/aurora_idle.png"),
        ("BEFORE happy", PRE_RENDERS / "phase2_swap/aurora_happy.png"),
        ("BEFORE speak", PRE_RENDERS / "phase2_swap/aurora_speak.png"),
        ("BEFORE tilt", PRE_RENDERS / "phase2_swap/aurora_tilt.png"),
    ]
    post_au = [
        ("AFTER idle", RENDERS / "phase2_aurora/idle.png"),
        ("AFTER happy", RENDERS / "phase2_aurora/happy.png"),
        ("AFTER blink=1.0", RENDERS / "phase2_aurora/blink_closed.png"),
        ("AFTER speak", RENDERS / "phase2_aurora/speak.png"),
        ("AFTER tilt", RENDERS / "phase2_aurora/tilt.png"),
        ("AFTER angry", RENDERS / "phase2_aurora/angry.png"),
    ]
    for i, (lbl, p) in enumerate(pre_au):
        if p.exists():
            paste_tile(b3, p, 24 + i * 326, 62, 210, 305)
            d3.text((30 + i * 326, 66), lbl, fill=(180, 30, 30), font=f_l)
    for i, (lbl, p) in enumerate(post_au):
        paste_tile(b3, p, 24 + i * 216, 405, 204, 305)
        d3.text((30 + i * 216, 409), lbl, fill=(20, 120, 50), font=f_l)
    b3.save(BOARDS / "03_before_after_p0_05_aurora_swap.png")

    # Board 4: Phase 5 Non-verbal Humor 9 Situations (AFTER fix)
    h9 = [
        ("01_exasperated_gaze", "1. Exasperated Gaze"),
        ("02_hold_back_laugh", "2. Hold Back Laugh"),
        ("03_silent_tsukkomi", "3. Silent Tsukkomi"),
        ("04_wrong_prediction", "4. Wrong Prediction"),
        ("05_light_sarcasm", "5. Light Sarcasm"),
        ("06_surprise_and_joy", "6. Surprise & Joy"),
        ("07_quiet_empathy", "7. Quiet Empathy"),
        ("08_game_comeback", "8. Game Comeback"),
        ("09_serious_watch", "9. Serious Watch"),
    ]
    b4 = Image.new("RGB", (1180, 1180), (22, 24, 32))
    d4 = ImageDraw.Draw(b4)
    d4.text((20, 14), "Phase 5: 9 Non-Verbal Humor & Subtle Emotion Situations (AFTER Fix - Temple Accents, Clean Face)", fill=(245, 245, 250), font=f_t)
    for idx, (fn, title) in enumerate(h9):
        r, c = divmod(idx, 3)
        x, y = 24 + c * 380, 58 + r * 370
        paste_tile(b4, RENDERS / f"phase5_humor/{fn}.png", x, y, 360, 336)
        d4.text((x + 8, y + 340), title, fill=(235, 240, 250), font=f_s)
    b4.save(BOARDS / "04_phase5_9_nonverbal_humor_after.png")

    # Board 5: Phase 7 Four Co-Viewing Demos Keyframes
    demos = [("game_coplay", "Game Co-Play"), ("anime_coview", "Anime Co-View"), ("study_focus", "Study Focus"), ("humor_inside_joke", "Humor / Inside Joke")]
    b5 = Image.new("RGB", (1340, 1180), (22, 24, 32))
    d5 = ImageDraw.Draw(b5)
    d5.text((20, 14), "Phase 7: 4 Co-Viewing Demos Keyframes (AFTER Fix - Continuous 36s Real-Pixel Renders)", fill=(245, 245, 250), font=f_t)
    for ri, (dn, title) in enumerate(demos):
        y = 58 + ri * 276
        d5.text((24, y), title, fill=(240, 225, 160), font=f_s)
        for ci, kf in enumerate([18, 48, 78, 98]):
            p = RENDERS / f"phase7_demo_keys/{dn}_f{kf:03d}.png"
            paste_tile(b5, p, 24 + ci * 324, y + 22, 310, 242)
    b5.save(BOARDS / "05_phase7_4_demos_keyframes.png")

    # 36-second continuous GIF (and MP4 if ffmpeg available)
    frames_dir = RENDERS / "phase7_demo_frames"
    seq = sorted(frames_dir.glob("f*.png"))
    gif_frames = []
    # Sample every 2nd frame -> 216 frames at 6fps = 36.0s compact GIF!
    for idx, fp in enumerate(seq[::2]):
        bg = Image.new("RGBA", (320, 356), (34, 38, 48, 255))
        im = Image.open(fp).convert("RGBA")
        bg.alpha_composite(im, (0, 36))
        dr = ImageDraw.Draw(bg)
        demo_lbl = fp.stem.split("_", 1)[1]
        sec = (idx * 2) / 12.0
        dr.text((10, 8), f"AFTER FIX | {demo_lbl} | {sec:04.1f}s / 36.0s", fill=(240, 244, 255), font=f_l)
        gif_frames.append(bg.convert("P", palette=Image.Palette.ADAPTIVE, colors=128))
    gif_out = BOARDS / "demo_4scenarios_36s_after.gif"
    gif_frames[0].save(gif_out, save_all=True, append_images=gif_frames[1:], duration=167, loop=0, optimize=True)
    print(f"Saved 36s GIF: {gif_out} ({gif_out.stat().st_size} bytes)")

    # Also build MP4 if ffmpeg is present
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        mp4_out = BOARDS / "demo_4scenarios_36s_after.mp4"
        # Save titled PNGs into scratch for ffmpeg
        vid_tmp = CACHE / "mp4_frames"
        vid_tmp.mkdir(parents=True, exist_ok=True)
        for idx, fp in enumerate(seq):
            bg = Image.new("RGBA", (320, 356), (34, 38, 48, 255))
            bg.alpha_composite(Image.open(fp).convert("RGBA"), (0, 36))
            dr = ImageDraw.Draw(bg)
            demo_lbl = fp.stem.split("_", 1)[1]
            dr.text((10, 8), f"AFTER FIX | {demo_lbl} | {idx/12.0:04.1f}s / 36.0s", fill=(240, 244, 255), font=f_l)
            bg.convert("RGB").save(vid_tmp / f"v{idx:04d}.png")
        subprocess.run([ffmpeg, "-y", "-framerate", "12", "-i", str(vid_tmp / "v%04d.png"),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24", str(mp4_out)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"Saved 36s MP4: {mp4_out} ({mp4_out.stat().st_size} bytes)")
    else:
        print("ffmpeg not found in PATH; GIF saved (checking imageio_ffmpeg fallback...)")
        try:
            import imageio_ffmpeg
            ff = imageio_ffmpeg.get_ffmpeg_exe()
            mp4_out = BOARDS / "demo_4scenarios_36s_after.mp4"
            vid_tmp = CACHE / "mp4_frames"
            vid_tmp.mkdir(parents=True, exist_ok=True)
            for idx, fp in enumerate(seq):
                bg = Image.new("RGBA", (320, 356), (34, 38, 48, 255))
                bg.alpha_composite(Image.open(fp).convert("RGBA"), (0, 36))
                dr = ImageDraw.Draw(bg)
                demo_lbl = fp.stem.split("_", 1)[1]
                dr.text((10, 8), f"AFTER FIX | {demo_lbl} | {idx/12.0:04.1f}s / 36.0s", fill=(240, 244, 255), font=f_l)
                bg.convert("RGB").save(vid_tmp / f"v{idx:04d}.png")
            subprocess.run([ff, "-y", "-framerate", "12", "-i", str(vid_tmp / "v%04d.png"),
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24", str(mp4_out)],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"Saved 36s MP4 via imageio_ffmpeg: {mp4_out} ({mp4_out.stat().st_size} bytes)")
        except Exception as e:
            print("MP4 skipped:", e)

if __name__ == "__main__":
    decode_packs()
    compile_and_run_java()
    build_boards()

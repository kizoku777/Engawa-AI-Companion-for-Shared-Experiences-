#!/usr/bin/env python3
"""
Master QA Runner for research/character-experience-visual-qa:
  1. Pre-decodes WebP textures from 5b66cfe character packs (read-only) to .cache/decoded_pngs/
  2. Compiles and runs Java2dVisualQaRunner against unmodified dev.engawa.anim.* (5b66cfe)
  3. Composites real Veranda (day/evening/night) backgrounds, zoom defect boards,
     itako vs aurora_pixel swap comparison, 9 nonverbal humor board, and preview GIF
  4. Runs automated character-hardcode audit & pack creation effort measurement
"""
import json
import math
import os
import pathlib
import re
import subprocess
from PIL import Image, ImageDraw

QA_DIR = pathlib.Path(__file__).resolve().parent.parent
WT_ROOT = QA_DIR.parent.parent
ASSETS_ROOT = WT_ROOT / "engawa" / "app" / "src" / "main" / "assets"
ANIM_SRC = WT_ROOT / "engawa" / "app" / "src" / "main" / "java" / "dev" / "engawa" / "anim"
MUSE_SRC = WT_ROOT / "engawa" / "app" / "src" / "main" / "java" / "dev" / "muse" / "plus"
CACHE = QA_DIR / ".cache"
PNG_CACHE = CACHE / "decoded_pngs"
OUT_RENDERS = CACHE / "java2d_renders"
BOARDS = QA_DIR / "VISUAL_QA_BOARDS"
BOARDS.mkdir(parents=True, exist_ok=True)


def predecode_packs():
    count = 0
    for pack in ("itako", "aurora_pixel"):
        src_dir = ASSETS_ROOT / "characters" / pack
        for p in src_dir.rglob("*"):
            if p.is_file() and p.suffix.lower() in (".webp", ".png"):
                rel = p.relative_to(src_dir)
                dst = PNG_CACHE / pack / (str(rel) + ".png")
                dst.parent.mkdir(parents=True, exist_ok=True)
                if not dst.exists():
                    Image.open(p).convert("RGBA").save(dst)
                    count += 1
    print(f"Pre-decoded {count} textures into {PNG_CACHE}")


def find_org_json_jar():
    gradle_cache = pathlib.Path.home() / ".gradle" / "caches"
    for p in gradle_cache.rglob("json-20240303.jar"):
        return p
    for p in gradle_cache.rglob("json-*.jar"):
        return p
    raise RuntimeError("Could not find org.json jar in ~/.gradle/caches")


def compile_and_run_java2d():
    jar = find_org_json_jar()
    build_dir = CACHE / "java_build"
    build_dir.mkdir(parents=True, exist_ok=True)

    java_files = [
        str(p) for p in sorted(ANIM_SRC.glob("*.java"))
        if p.name != "AndroidCharacterCanvas.java"
    ]
    java_files.append(str(QA_DIR / "harness" / "Java2dVisualQaRunner.java"))

    cmd_c = ["javac", "-encoding", "UTF-8", "-cp", str(jar), "-d", str(build_dir)] + java_files
    subprocess.run(cmd_c, check=True)

    cp = f"{build_dir}{os.pathsep}{jar}"
    cmd_r = ["java", "-Dfile.encoding=UTF-8", "-cp", cp, "qa.Java2dVisualQaRunner",
             str(ASSETS_ROOT), str(PNG_CACHE), str(OUT_RENDERS)]
    subprocess.run(cmd_r, check=True)


def comp_bg(rgba: Image.Image, bg=(24, 22, 34)) -> Image.Image:
    base = Image.new("RGBA", rgba.size, (*bg, 255))
    base.alpha_composite(rgba)
    return base.convert("RGB")


def build_boards():
    # 1. Phase 1 Board: Itako actual 5b66cfe Stage4CharacterRenderer outputs + Veranda Day/Evening/Night compositing
    p1 = OUT_RENDERS / "phase1_itako"
    items1 = [
        ("expr: idle", p1 / "expr_idle.png"),
        ("expr: happy", p1 / "expr_happy.png"),
        ("expr: curious", p1 / "expr_curious.png"),
        ("expr: angry", p1 / "expr_angry.png"),
        ("expr: pout", p1 / "expr_pout.png"),
        ("expr: smug", p1 / "expr_smug.png"),
        ("expr: surprise", p1 / "expr_surprise.png"),
        ("expr: tear", p1 / "expr_tear.png"),
        ("blink mid (0.55)", p1 / "check_blink_mid.png"),
        ("blink closed (1.0)", p1 / "check_blink_closed.png"),
        ("pout + speak + gaze", p1 / "check_pout_speak_gaze.png"),
        ("tilt 11deg (seam check)", p1 / "check_tilt_seam.png"),
    ]
    cols, rows, tw, th, pad = 4, 3, 240, 240, 12
    W = cols * (tw + pad) + pad
    H = 44 + rows * (th + 30 + pad) + pad
    b1 = Image.new("RGB", (W, H), (20, 18, 28))
    d = ImageDraw.Draw(b1)
    d.text((pad, 12), "Phase 1 QA — Actual 5b66cfe Stage4CharacterRenderer.java Output (Itako, Java2D Pixel-Exact)", fill=(235, 232, 248))
    for i, (lbl, path) in enumerate(items1):
        r, c = divmod(i, cols)
        x = pad + c * (tw + pad)
        y = 44 + pad + r * (th + 30 + pad)
        im = comp_bg(Image.open(path).convert("RGBA")).resize((tw, th), Image.Resampling.LANCZOS)
        b1.paste(im, (x, y))
        d.rectangle((x, y, x + tw, y + th), outline=(72, 68, 96))
        d.text((x + 4, y + th + 6), lbl, fill=(125, 211, 252))
    b1.save(BOARDS / "01_phase1_itako_actual_renders.png", optimize=True)

    # 2. Phase 1 Zoom Defect Board + Veranda Day/Evening/Night Compositing
    W2, H2 = 1080, 660
    b_def = Image.new("RGB", (W2, H2), (20, 18, 28))
    d2 = ImageDraw.Draw(b_def)
    d2.text((14, 12), "Phase 1 Visual Defect Zooms (5b66cfe Stage4CharacterRenderer) + Veranda Day/Evening/Night Alpha Compositing", fill=(252, 165, 165))
    zooms = [
        ("angry zoom: double eyes+unmirrored lash+bangs behind", p1 / "expr_angry.png", (180, 75, 425, 315)),
        ("tilt zoom: double fox ears + y=280 back-hair cut", p1 / "check_tilt_seam.png", (165, 50, 435, 315)),
        ("pout+speak zoom: baked mouth + vector mouth overlap", p1 / "check_pout_speak_gaze.png", (200, 130, 415, 305)),
    ]
    for i, (lbl, path, box) in enumerate(zooms):
        ox = 16 + i * 352
        oy = 46
        im = comp_bg(Image.open(path).convert("RGBA")).crop(box).resize((336, 265), Image.Resampling.LANCZOS)
        b_def.paste(im, (ox, oy))
        d2.rectangle((ox, oy, ox + 336, oy + 265), outline=(248, 113, 113), width=2)
        d2.text((ox, oy + 271), lbl[:48], fill=(252, 165, 165))

    # Bottom row: real veranda_day / veranda_evening / veranda_night compositing with 5b66cfe rendered Itako!
    itako_idle = Image.open(p1 / "expr_idle.png").convert("RGBA").resize((220, 220), Image.Resampling.LANCZOS)
    for i, (lbl, bg_name) in enumerate([
        ("Veranda DAY + Itako (low white-on-bright contrast)", "veranda_day.webp"),
        ("Veranda EVENING + Itako (warm harmony)", "veranda_evening.webp"),
        ("Veranda NIGHT + Itako (high contrast / fringe test)", "veranda_night.webp"),
    ]):
        ox = 16 + i * 352
        oy = 354
        bg = Image.open(ASSETS_ROOT / "veranda" / bg_name).convert("RGBA")
        # Crop center-lower veranda area around cushion
        bw, bh = bg.size
        crop = bg.crop((0, int(bh * 0.25), bw, int(bh * 0.85))).resize((336, 265), Image.Resampling.LANCZOS)
        crop.alpha_composite(itako_idle, (58, 38))
        b_def.paste(crop.convert("RGB"), (ox, oy))
        d2.rectangle((ox, oy, ox + 336, oy + 265), outline=(96, 165, 250), width=2)
        d2.text((ox, oy + 271), lbl[:52], fill=(147, 197, 253))
    b_def.save(BOARDS / "02_phase1_defect_zooms_and_veranda.png", optimize=True)

    # 3. Phase 2 Board: itako (512x512) vs aurora_pixel (256x384) side-by-side + bubbleAnchor crosshair!
    p2 = OUT_RENDERS / "phase2_swap"
    swaps = ["idle", "happy", "surprise", "sleep", "angry", "curious", "pout", "smug"]
    cols, rows, cw, ch, pad = 4, 2, 300, 260, 12
    W3 = cols * (cw + pad) + pad
    H3 = 44 + rows * (ch + 36 + pad) + pad
    b3 = Image.new("RGB", (W3, H3), (20, 18, 28))
    d3 = ImageDraw.Draw(b3)
    d3.text((pad, 12), "Phase 2 Character Swap QA — itako (512x512, Left) vs aurora_pixel (256x384, Right) [Actual 5b66cfe Java2D + Yellow Bubble Anchor]", fill=(250, 204, 21))
    for i, e in enumerate(swaps):
        r, c = divmod(i, cols)
        x = pad + c * (cw + pad)
        y = 44 + pad + r * (ch + 36 + pad)
        d3.rectangle((x, y, x + cw, y + ch), fill=(30, 28, 42), outline=(72, 68, 96))
        im_i = comp_bg(Image.open(p2 / f"itako_{e}.png").convert("RGBA")).resize((146, 146), Image.Resampling.LANCZOS)
        im_a = comp_bg(Image.open(p2 / f"aurora_{e}.png").convert("RGBA")).resize((140, 210), Image.Resampling.LANCZOS)
        b3.paste(im_i, (x + 4, y + 56))
        b3.paste(im_a, (x + 154, y + 24))
        # Draw yellow crosshair at pack bubbleAnchor (itako: 0.58,0.26; aurora: 0.50,0.085)
        ix, iy = x + 4 + int(146 * 0.58), y + 56 + int(146 * 0.26)
        ax, ay = x + 154 + int(140 * 0.50), y + 24 + int(210 * 0.085)
        for cx, cy in ((ix, iy), (ax, ay)):
            d3.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), outline=(250, 204, 21), width=2)
        d3.text((x + 6, y + ch + 6), f"req={e} | itako(L) vs aurora(R)", fill=(235, 232, 248))
        fb = "direct" if e in ("idle", "happy", "surprise", "sleep") else "fallback"
        d3.text((x + 6, y + ch + 20), f"aurora mode: {fb} (ears:0, 256x384)", fill=(252, 165, 165) if fb == "fallback" else (134, 239, 172))
    b3.save(BOARDS / "03_phase2_itako_vs_aurora_swap.png", optimize=True)

    # Also zoomed aurora_pixel defect panel (idle, happy, speaking) to prove hardcoded 512px eye/mouth overlap!
    b_au = Image.new("RGB", (960, 410), (20, 18, 28))
    dau = ImageDraw.Draw(b_au)
    dau.text((14, 12), "Phase 2 Critical Finding — aurora_pixel (256x384) Rendered by 5b66cfe Stage4CharacterRenderer (512px Hardcoded Eyes/Mouth Overflow!)", fill=(252, 165, 165))
    for i, (lbl, pth) in enumerate([
        ("Original aurora_pixel/idle.png (clean)", ASSETS_ROOT / "characters/aurora_pixel/textures/idle.png"),
        ("5b66cfe Rendered aurora idle (512px eyes collide!)", p2 / "aurora_idle.png"),
        ("5b66cfe Rendered aurora speaking (mouth+eyes overflow)", p2 / "aurora_speaking.png"),
    ]):
        ox = 16 + i * 314
        oy = 46
        im = comp_bg(Image.open(pth).convert("RGBA")).resize((240, 340), Image.Resampling.NEAREST)
        b_au.paste(im, (ox + 28, oy))
        dau.rectangle((ox + 28, oy, ox + 268, oy + 340), outline=(248, 113, 113), width=2)
        dau.text((ox, oy + 346), lbl[:44], fill=(252, 165, 165))
    b_au.save(BOARDS / "04_phase2_aurora_zoom_bug.png", optimize=True)

    # 4. Phase 3 Board: All 9 Nonverbal Humor Scenarios (actual 5b66cfe Java2D renders)
    p3 = OUT_RENDERS / "phase3_humor"
    h9 = [
        ("1. Repeat Fail (frozen_fail)", "01_repeat_fail.png"),
        ("2. Prediction Miss (prediction_miss)", "02_prediction_miss.png"),
        ("3. Comeback Win (comeback_victory)", "03_comeback_win.png"),
        ("4. Plot Twist (surprise)", "04_plot_twist.png"),
        ("5. Inside Joke (inside_joke_smile)", "05_inside_joke.png"),
        ("6. Brief Exasperated (exasperated_shake)", "06_brief_exasperated.png"),
        ("7. Hold Laugh (look_away_laugh)", "07_hold_laugh.png"),
        ("8. Silent Tsukkomi (silent_tsukkomi)", "08_silent_tsukkomi.png"),
        ("9. Serious Watch (tension)", "09_serious_watch.png"),
    ]
    cols, rows, tw, th, pad = 3, 3, 280, 280, 12
    W4 = cols * (tw + pad) + pad
    H4 = 44 + rows * (th + 30 + pad) + pad
    b4 = Image.new("RGB", (W4, H4), (20, 18, 28))
    d4 = ImageDraw.Draw(b4)
    d4.text((pad, 12), "Phase 3 Nonverbal Humor QA — 9 Situations Rendered via 5b66cfe Stage4CharacterRenderer", fill=(125, 211, 252))
    for i, (lbl, fn) in enumerate(h9):
        r, c = divmod(i, cols)
        x = pad + c * (tw + pad)
        y = 44 + pad + r * (th + 30 + pad)
        im = comp_bg(Image.open(p3 / fn).convert("RGBA")).resize((tw, th), Image.Resampling.LANCZOS)
        b4.paste(im, (x, y))
        d4.rectangle((x, y, x + tw, y + th), outline=(72, 68, 96))
        d4.text((x + 4, y + th + 6), lbl, fill=(235, 232, 248))
    b4.save(BOARDS / "05_phase3_9_nonverbal_humor.png", optimize=True)

    # 5. Build animated preview GIF from actual 5b66cfe renders (showing expression/blink/tilt/swap)
    gif_seq = [
        ("5b66cfe itako: idle", p1 / "expr_idle.png"),
        ("5b66cfe itako: blink_mid", p1 / "check_blink_mid.png"),
        ("5b66cfe itako: blink_closed", p1 / "check_blink_closed.png"),
        ("5b66cfe itako: curious", p1 / "expr_curious.png"),
        ("5b66cfe itako: tilt (double-ear+seam)", p1 / "check_tilt_seam.png"),
        ("5b66cfe itako: angry (unmirrored lash)", p1 / "expr_angry.png"),
        ("5b66cfe itako: pout+speak", p1 / "check_pout_speak_gaze.png"),
        ("5b66cfe itako: silent_tsukkomi", p3 / "08_silent_tsukkomi.png"),
        ("5b66cfe itako: comeback_win", p3 / "03_comeback_win.png"),
        ("5b66cfe aurora: idle (512px eye bug)", p2 / "aurora_idle.png"),
        ("5b66cfe aurora: speaking", p2 / "aurora_speaking.png"),
    ]
    gframes = []
    for lbl, pth in gif_seq:
        fr = Image.new("RGB", (380, 410), (20, 18, 28))
        im = comp_bg(Image.open(pth).convert("RGBA"))
        im.thumbnail((360, 360), Image.Resampling.LANCZOS)
        fr.paste(im, ((380 - im.width) // 2, 38 + (360 - im.height) // 2))
        gd = ImageDraw.Draw(fr)
        gd.text((10, 10), lbl, fill=(250, 204, 21))
        gframes.append(fr.convert("P", palette=Image.Palette.ADAPTIVE, colors=128))
    gframes[0].save(BOARDS / "phase1_2_5b66cfe_actual_qa.gif", save_all=True, append_images=gframes[1:], duration=900, loop=0, optimize=True)


def run_hardcode_audit():
    """Scan dev/engawa/anim/*.java and PortableCharacterController.java for character-specific hardcodes."""
    findings = []
    scan_files = list(ANIM_SRC.glob("*.java")) + [MUSE_SRC / "PortableCharacterController.java"]
    patterns = [
        ("itako_literal", r'"itako"'),
        ("hardcoded_512_eye_px", r'(?:15\.5f|18\.5f|17\.5f|24\.0\s*\*|25\.0\s*\*|9\.6\s*\*|9\.8\s*\*)'),
        ("hardcoded_itako_color", r'0x[0-9A-Fa-f]{6,8}'),
        ("hardcoded_512_offset", r'(?:277f|343f|228f|374f|313f|253f|330,\s*210|256f,\s*-460f)'),
        ("dropped_expression_whitelist", r'private String styleFor\('),
    ]
    for f in scan_files:
        text = f.read_text(encoding="utf-8")
        for idx, line in enumerate(text.splitlines(), 1):
            for pid, pat in patterns:
                if re.search(pat, line):
                    findings.append({"file": f.name, "line": idx, "kind": pid, "snippet": line.strip()[:120]})

    # Measure pack authoring effort (files, JSON lines, texture count) for itako vs aurora_pixel
    effort = {}
    for pack in ("itako", "aurora_pixel"):
        pdir = ASSETS_ROOT / "characters" / pack
        jfiles = list(pdir.glob("*.json"))
        tfiles = [p for p in pdir.rglob("*") if p.suffix.lower() in (".webp", ".png")]
        effort[pack] = {
            "json_files": len(jfiles),
            "json_total_lines": sum(len(jf.read_text(encoding="utf-8").splitlines()) for jf in jfiles),
            "texture_files": len(tfiles),
            "total_bytes": sum(p.stat().st_size for p in pdir.rglob("*") if p.is_file()),
        }

    (CACHE / "hardcode_and_effort_audit.json").write_text(json.dumps({
        "findings_count": len(findings),
        "findings": findings,
        "pack_effort": effort,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Hardcode audit complete: {len(findings)} hits; pack_effort={effort}")


def main():
    predecode_packs()
    compile_and_run_java2d()
    build_boards()
    run_hardcode_audit()
    print("Visual QA pipeline complete!")


if __name__ == "__main__":
    main()

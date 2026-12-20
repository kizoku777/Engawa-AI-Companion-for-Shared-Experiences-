"""Tile cropped HUD strips (e.g., bottom-left health/armor) from extracted 1 fps frames for rapid visual reading.

Usage: python make_hud_strip_sheet.py --key xonotic --start 0 --end 48 --x0 0.0 --x1 0.42 --y0 0.76 --y1 1.0 --scale 1.6 --out sheets/hud_xonotic_0_48.jpg
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s10_5_common as S


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True); ap.add_argument("--start", type=int, default=0); ap.add_argument("--end", type=int, default=48)
    ap.add_argument("--x0", type=float, default=0.0); ap.add_argument("--x1", type=float, default=0.45); ap.add_argument("--y0", type=float, default=0.76); ap.add_argument("--y1", type=float, default=1.0)
    ap.add_argument("--scale", type=float, default=1.5); ap.add_argument("--cols", type=int, default=4); ap.add_argument("--rows", type=int, default=6); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    fdir = S.DATA_TMP / "frames_1fps" / a.key
    files = sorted(fdir.glob("f_*.jpg"))
    idxs = [t for t in range(a.start, min(a.end, len(files)))]
    first = Image.open(files[idxs[0]]); W, H = first.size
    cw = int((a.x1 - a.x0) * W * a.scale); ch = int((a.y1 - a.y0) * H * a.scale)
    label_h = 16; per = a.cols * a.rows; nsheets = (len(idxs) + per - 1) // per
    try: font = ImageFont.truetype("arial.ttf", 12)
    except Exception: font = ImageFont.load_default()
    for si in range(nsheets):
        chunk = idxs[si * per:(si + 1) * per]; rows = (len(chunk) + a.cols - 1) // a.cols
        sheet = Image.new("RGB", (a.cols * cw, rows * (ch + label_h)), (15, 15, 15)); d = ImageDraw.Draw(sheet)
        for j, t in enumerate(chunk):
            im = Image.open(files[t]).convert("RGB"); w, h = im.size
            crop = im.crop((int(a.x0 * w), int(a.y0 * h), int(a.x1 * w), int(a.y1 * h))).resize((cw, ch), Image.LANCZOS)
            r, c = divmod(j, a.cols); x = c * cw; y = r * (ch + label_h)
            sheet.paste(crop, (x, y + label_h)); d.text((x + 3, y + 1), f"{a.key} t={t}s", fill=(255, 235, 80), font=font)
        out = Path(a.out)
        if not out.is_absolute(): out = S.DATA_TMP / out
        out.parent.mkdir(parents=True, exist_ok=True); sheet.save(out, quality=90)
        print("wrote", out, sheet.size, "frames", len(chunk), "range", chunk[0], chunk[-1])


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Verify uploaded canonical reference hash and build white-background RGB input for editing/video."""
import hashlib
from pathlib import Path
from PIL import Image

ROOT = Path("/content/itako")
REF = ROOT / "ref/idle.webp"
EXPECTED = "27a28d62830c237a4646fa19433df3ce76455de91f713b8126c0f2fbe4be8eaa"

def main():
    h = hashlib.sha256(REF.read_bytes()).hexdigest()
    print("SHA256", h, "MATCH" if h == EXPECTED else "MISMATCH")
    assert h == EXPECTED, "reference hash mismatch"
    im = Image.open(REF).convert("RGBA")
    assert im.size == (512, 512)
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    rgb = Image.alpha_composite(bg, im).convert("RGB")
    rgb.save(ROOT / "ref/idle_white_512.png")
    print("saved idle_white_512.png", rgb.size)
    # grid reference for docs/QA
    from PIL import ImageDraw
    big = rgb.resize((1024, 1024), Image.LANCZOS)
    d = ImageDraw.Draw(big)
    for x in range(0, 513, 32):
        d.line([(x * 2, 0), (x * 2, 1024)], fill=(255, 0, 0) if x % 128 == 0 else (160, 160, 255), width=1)
        if x % 64 == 0: d.text((x * 2 + 2, 2), str(x), fill=(200, 0, 0))
    for y in range(0, 513, 32):
        d.line([(0, y * 2), (1024, y * 2)], fill=(255, 0, 0) if y % 128 == 0 else (160, 160, 255), width=1)
        if y % 64 == 0: d.text((2, y * 2 + 2), str(y), fill=(200, 0, 0))
    big.save(ROOT / "ref/idle_grid_ref_1024.png")
    print("PREP_REF_DONE")

if __name__ == "__main__":
    main()

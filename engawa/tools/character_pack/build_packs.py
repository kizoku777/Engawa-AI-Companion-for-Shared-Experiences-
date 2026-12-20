"""Build the two bundled character packs (pure local, no network).

- characters/itako: wraps the existing WebP assets byte-for-byte into the portable pack format
  under app/src/main/assets/characters/itako/textures/ (originals remain untouched).
- characters/aurora_pixel: original, project-generated minimalist geometric test character
  (different resolution / proportions / no ears / no props / partial motions) drawn with Pillow.

Usage (from engawa/):
    python -X utf8 tools/character_pack/build_packs.py
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # engawa/
ASSETS = ROOT / "app" / "src" / "main" / "assets"
ORIGINAL = ASSETS / "engawa" / "webp512"
OUT = ASSETS / "characters"
JAVA_BRIDGE = ROOT / "app" / "src" / "main" / "java" / "dev" / "engawa" / "anim" / "Action53Bridge.java"

STYLES = ["idle", "curious", "angry", "confused", "pout", "smug", "blink", "blush", "cry",
          "excited", "focus", "happy", "laugh", "laugh_big", "relaxed", "sad", "serious",
          "shy", "sleep", "sleepy", "surprise", "surprise_mild", "talk_large", "talk_small",
          "tear", "think", "worry"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def file_entries(base: Path, exclude=("manifest.json",)) -> dict:
    files = {}
    for p in sorted(base.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(base).as_posix()
        if rel in exclude:
            continue
        files[rel] = {"sha256": sha256(p), "bytes": p.stat().st_size}
    return files


def parse_actions() -> list[dict]:
    text = JAVA_BRIDGE.read_text(encoding="utf-8")
    pat = re.compile(r'add\(m,\s*"([^"]+)",\s*"([^"]+)",\s*Mode\.(RIG_CONTINUOUS|PASSTHROUGH_ORIGINAL),\s*"([^"]+)",\s*([^;]+)\);')
    out = []
    for m in pat.finditer(text):
        action_id, pack, mode, emotion, rest = m.groups()
        nums = [float(x.strip()) for x in rest.split(",")]
        out.append({
            "id": action_id, "pack": pack, "mode": "rig" if mode == "RIG_CONTINUOUS" else "passthrough",
            "emotion": emotion, "power": nums[0], "sway": nums[1], "bob": nums[2],
            "tilt": nums[3], "turn": nums[4], "nod": nums[5], "ear": nums[6],
        })
    if len(out) < 54:
        raise SystemExit(f"expected 54 action definitions, parsed {len(out)}")
    return out


def build_itako() -> None:
    dest = OUT / "itako"
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "textures").mkdir(parents=True)
    # Copy the existing WebP assets byte-for-byte; originals stay untouched.
    textures = []
    for src in sorted(ORIGINAL.rglob("*.webp")):
        rel = src.relative_to(ORIGINAL).as_posix()
        dst = dest / "textures" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        if sha256(src) != sha256(dst):
            raise SystemExit(f"copy hash mismatch: {rel}")
        textures.append({"id": rel[:-5], "path": "textures/" + rel, "bytes": dst.stat().st_size})
    lic_src = ASSETS / "engawa" / "LICENSE.md"
    if lic_src.exists():
        shutil.copyfile(lic_src, dest / "LICENSE.md")
    else:
        (dest / "LICENSE.md").write_text("Bundled Engawa character pack. See repository RIGHTS_AND_DISTRIBUTION.md and ASSET_LICENSE.md.\n", encoding="utf-8", newline="\n")

    actions = parse_actions()
    legacy_ids = [a["id"] for a in actions if a["id"] != "sad_extra"]
    expressions = {
        "schemaVersion": "1.0",
        "default": "idle",
        "styles": {s: {"texture": f"expressions/{s}", "style": s} for s in STYLES},
        "aliases": {"neutral": "idle", "joy": "happy", "sadness": "sad", "fear": "worry"},
        "fallback": "idle",
    }
    motions = {
        "schemaVersion": "1.0",
        "defaultAction": "idle_alive",
        "actions": {a["id"]: {k: a[k] for k in ("mode", "emotion", "power", "sway", "bob", "tilt", "turn", "nod", "ear")} for a in actions},
        "fallbacks": {"unknown": ["idle_alive", "idle"]},
    }
    rig = {
        "schemaVersion": "1.0",
        "baseResolution": {"width": 512, "height": 512},
        "displaySize": {"width": 512, "height": 512},
        "footAnchor": {"x": round(309 / 512, 6), "y": round(487 / 512, 6)},
        "neckPivot": {"x": round(307 / 512, 6), "y": round(274 / 512, 6)},
        "torsoMesh": {
            "columns": 4, "rows": 4,
            "xs": [round(v / 512, 6) for v in [146, 225, 309, 385, 446]],
            "ys": [round(v / 512, 6) for v in [266, 320, 378, 434, 488]],
        },
        "ears": [
            {"id": "left_fox_ear", "side": -1, "texture": "idle",
             "bounds": {"x0": round(182 / 512, 6), "y0": round(56 / 512, 6),
                        "x1": round(272 / 512, 6), "y1": round(162 / 512, 6)},
             "pivot": {"x": round(242 / 512, 6), "y": round(134 / 512, 6)}},
            {"id": "right_fox_ear", "side": 1, "texture": "idle",
             "bounds": {"x0": round(336 / 512, 6), "y0": round(56 / 512, 6),
                        "x1": round(414 / 512, 6), "y1": round(162 / 512, 6)},
             "pivot": {"x": round(354 / 512, 6), "y": round(132 / 512, 6)}},
        ],
        "face": {
            "eyeLeft": {"x": round(277 / 512, 6), "y": round(227 / 512, 6)},
            "eyeRight": {"x": round(343 / 512, 6), "y": round(223 / 512, 6)},
            "browLeft": {"x": round(274 / 512, 6), "y": round(194 / 512, 6)},
            "browRight": {"x": round(340 / 512, 6), "y": round(194 / 512, 6)},
            "mouth": {"x": round(313 / 512, 6), "y": round(253 / 512, 6)},
            "irisTexture": "expressions/curious",
            "irisSource": {"x": round(330 / 512, 6), "y": round(210 / 512, 6),
                           "w": round(27 / 512, 6), "h": round(27 / 512, 6)},
            "bangsRegion": {"x": round(249 / 512, 6), "y": round(169 / 512, 6),
                            "w": round(122 / 512, 6), "h": round(53 / 512, 6)},
            "mouthStyle": "curved",
            "preserveOriginalFace": True,
            "colors": {"ink": "#300E20", "brow": "#482032", "sclera": "#FFF7EF",
                       "mouth": "#842940", "skin": "#FEE9DE", "skinShadow": "#F4D9CE"},
            "faceShiftBounds": {"x": 3.2, "y": 2.8},
        },
        "bubbleAnchor": {"x": 0.58, "y": 0.26},
        "drawOrder": ["torso", "ears", "head", "bangs", "brows", "eyes", "mouth"],
        "limits": {"sway": 18.0, "bob": 20.0, "tilt": 14.0, "turn": 14.0, "nod": 14.0, "ear": 1.5},
        "masks": {"browClipRegion": {"x": round(249 / 512, 6), "y": round(168 / 512, 6),
                                     "w": round(122 / 512, 6), "h": round(46 / 512, 6)}},
        "springs": {"stiffness": 74.0, "damping": 17.5, "maxVelocity": 36.0, "maxAcceleration": 260.0, "maxJerk": 3800.0},
    }
    manifest = {
        "schemaVersion": "1.0",
        "characterId": "itako",
        "displayName": "東北イタコ（内蔵パック）",
        "packVersion": "1.0.0",
        "renderer": {"primary": "mesh_webp", "supported": ["mesh_webp", "full_webp"]},
        "license": {"name": "Engawa bundled character pack (see LICENSE.md and repository ASSET_LICENSE.md)",
                    "file": "LICENSE.md", "spdx": "NOASSERTION"},
        "supportedMotions": legacy_ids,
        "supportedExpressions": STYLES,
        "requiredRigFeatures": ["baseResolution", "footAnchor", "neckPivot", "torsoMesh", "ears", "faceOverlay", "bubbleAnchor"],
        "fallbacks": {"default": ["idle_alive", "idle"], "expressionOnly": ["idle"], "unknown": ["idle_alive", "idle"]},
        "textures": textures,
        "bubbleAnchor": rig["bubbleAnchor"],
        "files": {},
    }
    write_json(dest / "expressions.json", expressions)
    write_json(dest / "motions.json", motions)
    write_json(dest / "rig.json", rig)
    write_json(dest / "manifest.json", manifest)
    manifest["files"] = file_entries(dest)
    write_json(dest / "manifest.json", manifest)
    print(f"itako: {len(textures)} textures, {len(legacy_ids)} legacy motions, {len(STYLES)} styles")


def draw_test_character(path: Path, expression: str, width=256, height=384) -> None:
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # Original geometric character: oval head, simple torso, two feet; no ears, no props.
    body_color = (58, 96, 140, 255)
    trim = (235, 196, 92, 255)
    skin = (242, 214, 190, 255)
    ink = (28, 32, 48, 255)
    # torso / legs
    d.polygon([(84, 190), (172, 190), (196, 344), (60, 344)], fill=body_color)
    d.rectangle([(88, 344), (122, 370)], fill=(36, 44, 66, 255))
    d.rectangle([(134, 344), (168, 370)], fill=(36, 44, 66, 255))
    d.line([(128, 194), (128, 330)], fill=trim, width=6)
    # head: larger-than-Itako proportion, clearly different silhouette
    d.ellipse((54, 34, 202, 196), fill=skin, outline=ink, width=5)
    # hair cap (no ears)
    d.pieslice((52, 26, 204, 150), 180, 360, fill=(52, 42, 76, 255), outline=ink, width=4)
    d.line([(76, 88), (104, 60), (152, 58), (184, 94)], fill=(82, 66, 118, 255), width=8)
    # mouth variants (different mouth style from Itako)
    if expression == "happy":
        d.arc((98, 126, 158, 166), 10, 170, fill=ink, width=5)
        d.ellipse((110, 84, 122, 100), fill=ink)
        d.ellipse((138, 84, 150, 100), fill=ink)
    elif expression == "surprise":
        d.ellipse((116, 136, 140, 160), outline=ink, width=5)
        d.ellipse((108, 80, 124, 102), fill=ink)
        d.ellipse((136, 80, 152, 102), fill=ink)
    elif expression == "sleep":
        d.arc((100, 132, 156, 154), 190, 350, fill=ink, width=4)
        d.arc((108, 92, 124, 102), 0, 180, fill=ink, width=4)
        d.arc((136, 92, 152, 102), 0, 180, fill=ink, width=4)
    else:
        d.arc((106, 130, 154, 156), 20, 160, fill=ink, width=4)
        d.ellipse((110, 86, 124, 104), fill=ink)
        d.ellipse((136, 86, 150, 104), fill=ink)
        d.ellipse((115, 90, 119, 95), fill=(255, 255, 255, 255))
        d.ellipse((141, 90, 145, 95), fill=(255, 255, 255, 255))
    # blush
    d.ellipse((82, 112, 100, 122), fill=(232, 142, 150, 110))
    d.ellipse((160, 112, 178, 122), fill=(232, 142, 150, 110))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG")


def build_aurora() -> None:
    dest = OUT / "aurora_pixel"
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "textures").mkdir(parents=True)
    for exp in ("idle", "happy", "surprise", "sleep"):
        draw_test_character(dest / "textures" / f"{exp}.png", exp)
    (dest / "LICENSE.md").write_text(
        "aurora_pixel is original project-generated geometric test artwork created for Engawa portable character pack tests.\n"
        "No third-party character, image, font, or asset was used. Distributed under the repository's project license terms.\n",
        encoding="utf-8", newline="\n")
    styles = ["idle", "happy", "surprise", "sleep"]
    expressions = {
        "schemaVersion": "1.0", "default": "idle",
        "styles": {s: {"texture": s, "style": s if s in ("idle", "happy", "surprise", "sleep") else "idle"} for s in styles},
        "aliases": {"relaxed": "idle", "curious": "surprise", "laugh": "happy", "sad": "sleep", "worry": "surprise"},
        "fallback": "idle",
    }
    # Partial motion set: many legacy actions intentionally unsupported to exercise fallback chains.
    motions = {
        "schemaVersion": "1.0", "defaultAction": "idle_alive",
        "actions": {
            "idle_alive": {"mode": "rig", "emotion": "idle", "power": 0.9, "sway": 1.0, "bob": 0.0, "tilt": 0.0, "turn": 0.0, "nod": 0.0, "ear": 0.0},
            "pet": {"mode": "rig", "emotion": "happy", "power": 0.8, "sway": 0.0, "bob": -2.0, "tilt": 3.0, "turn": 0.0, "nod": 0.0, "ear": 0.0},
            "win": {"mode": "rig", "emotion": "happy", "power": 1.0, "sway": 2.0, "bob": -7.0, "tilt": 0.0, "turn": 0.0, "nod": 0.0, "ear": 0.0},
            "surprise": {"mode": "rig", "emotion": "surprise", "power": 1.0, "sway": 0.0, "bob": -6.0, "tilt": 0.0, "turn": 0.0, "nod": -4.0, "ear": 0.0},
            "nod": {"mode": "rig", "emotion": "happy", "power": 0.6, "sway": 0.0, "bob": 0.0, "tilt": 0.0, "turn": 0.0, "nod": 7.0, "ear": 0.0},
            "sleep": {"mode": "rig", "emotion": "sleep", "power": 0.9, "sway": 0.0, "bob": 2.0, "tilt": 0.0, "turn": 0.0, "nod": 5.0, "ear": 0.0},
            "rest": {"mode": "rig", "emotion": "idle", "power": 0.8, "sway": 0.0, "bob": 1.5, "tilt": 0.0, "turn": 0.0, "nod": 0.0, "ear": 0.0},
            "laugh": {"mode": "rig", "emotion": "happy", "power": 0.9, "sway": 2.0, "bob": -4.0, "tilt": 0.0, "turn": 0.0, "nod": 0.0, "ear": 0.0},
            "tense": {"mode": "rig", "emotion": "surprise", "power": 0.7, "sway": 0.0, "bob": -2.0, "tilt": 0.0, "turn": 0.0, "nod": 0.0, "ear": 0.0},
            "interesting": {"mode": "rig", "emotion": "surprise", "power": 0.8, "sway": 0.0, "bob": 0.0, "tilt": 4.0, "turn": 3.0, "nod": 0.0, "ear": 0.0},
        },
        "fallbacks": {
            "read": ["rest", "idle_alive"],
            "tea": ["rest", "idle_alive"],
            "book_react": ["interesting", "idle_alive"],
            "book_sad": ["sleep", "idle_alive"],
            "unknown": ["idle_alive"],
        },
    }
    rig = {
        "schemaVersion": "1.0",
        "baseResolution": {"width": 256, "height": 384},
        "displaySize": {"width": 256, "height": 384},
        "footAnchor": {"x": 0.5, "y": 0.964},
        "neckPivot": {"x": 0.5, "y": 0.44},
        "torsoMesh": {
            "columns": 4, "rows": 4,
            "xs": [0.235, 0.398, 0.5, 0.602, 0.765],
            "ys": [0.49, 0.61, 0.73, 0.85, 0.955],
        },
        "ears": [],
        "face": {
            "eyeLeft": {"x": 0.445, "y": 0.238}, "eyeRight": {"x": 0.555, "y": 0.238},
            "browLeft": {"x": 0.42, "y": 0.185}, "browRight": {"x": 0.58, "y": 0.185},
            "mouth": {"x": 0.5, "y": 0.365},
            "irisTexture": "idle", "irisSource": {"x": 0.43, "y": 0.21, "w": 0.06, "h": 0.07},
            "bangsRegion": {"x": 0.20, "y": 0.08, "w": 0.60, "h": 0.20},
            "mouthStyle": "round", "preserveOriginalFace": True,
            "colors": {"ink": "#1C2030", "brow": "#3A2A4C", "sclera": "#FFF8F0", "mouth": "#7C2D44",
                       "skin": "#F2D6BE", "skinShadow": "#D9B79E"},
            "faceShiftBounds": {"x": 2.0, "y": 1.8},
        },
        "bubbleAnchor": {"x": 0.5, "y": 0.085},
        "drawOrder": ["torso", "head", "bangs", "brows", "eyes", "mouth"],
        "limits": {"sway": 12.0, "bob": 14.0, "tilt": 10.0, "turn": 10.0, "nod": 10.0, "ear": 0.0},
        "masks": {"browClipRegion": {"x": 0.30, "y": 0.15, "w": 0.40, "h": 0.12}},
        "springs": {"stiffness": 70.0, "damping": 16.0, "maxVelocity": 34.0, "maxAcceleration": 240.0, "maxJerk": 3600.0},
    }
    textures = [{"id": p.stem, "path": "textures/" + p.name, "bytes": p.stat().st_size} for p in sorted((dest / "textures").glob("*.png"))]
    manifest = {
        "schemaVersion": "1.0", "characterId": "aurora_pixel", "displayName": "Aurora Pixel (test pack)",
        "packVersion": "1.0.0",
        "renderer": {"primary": "mesh_webp", "supported": ["mesh_webp", "full_webp"]},
        "license": {"name": "Original project-generated test artwork", "file": "LICENSE.md", "spdx": "NOASSERTION"},
        "supportedMotions": sorted(motions["actions"].keys()),
        "supportedExpressions": styles,
        "requiredRigFeatures": ["baseResolution", "footAnchor", "neckPivot", "torsoMesh", "faceOverlay", "bubbleAnchor"],
        "fallbacks": {"default": ["idle_alive"], "expressionOnly": ["idle"], "unknown": ["idle_alive"]},
        "textures": textures, "bubbleAnchor": rig["bubbleAnchor"], "files": {},
    }
    write_json(dest / "expressions.json", expressions)
    write_json(dest / "motions.json", motions)
    write_json(dest / "rig.json", rig)
    write_json(dest / "manifest.json", manifest)
    manifest["files"] = file_entries(dest)
    write_json(dest / "manifest.json", manifest)
    print(f"aurora_pixel: {len(textures)} textures, {len(motions['actions'])} motions, no ears")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    build_itako()
    build_aurora()

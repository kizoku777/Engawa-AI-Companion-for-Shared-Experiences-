#!/usr/bin/env python3
"""Convert expert-pipeline outputs (See-through PSD + Anime2.5DRig clips) to an Engawa Character Pack (schema 1.0) candidate.

Generic: --base-pack supplies rig/motions/expressions/license templates from an existing pack
(read-only; never modified). New textures are transparent WebP stills sampled from clips or explicit files.
Output is a pack directory that can be validated with engawa/tools/character_pack/validate_pack.py.
"""
from __future__ import annotations
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ALIAS_TARGET = {
    "idle": "idle", "neutral": "idle", "curious": "idle", "confused": "idle", "focus": "idle",
    "relaxed": "idle", "think": "idle", "interesting": "idle",
    "blink": "blink", "sleep": "blink", "sleepy": "blink",
    "happy": "happy", "excited": "happy", "blush": "happy", "shy": "happy", "joy": "happy", "talk_small": "happy",
    "surprise": "surprise", "surprise_mild": "surprise", "startled": "surprise",
    "laugh": "laugh", "laugh_big": "laugh", "talk_large": "laugh",
    "tsukkomi": "tsukkomi", "pout": "tsukkomi", "smug": "tsukkomi", "angry": "tsukkomi",
    "sad": "tsukkomi", "cry": "tsukkomi", "serious": "tsukkomi", "tear": "tsukkomi", "worry": "tsukkomi",
    "sadness": "tsukkomi", "fear": "surprise",
}

CLIP_STYLES = [
    ("idle", "01_idle"),
    ("blink", "02_blink"),
    ("happy", "05_joy"),
    ("surprise", "06_surprise"),
    ("laugh", "08_laugh"),
    ("tsukkomi", "07_tsukkomi"),
]

PROTO_MOTIONS = {
    "idle_alive": {"mode": "rig", "emotion": "idle", "power": 0.9, "sway": 1.5, "bob": 0.0, "tilt": 0.0, "turn": 0.0, "nod": 0.0, "ear": 0.4},
    "blink": {"mode": "rig", "emotion": "blink", "power": 0.8, "sway": 0.5, "bob": 0.0, "tilt": 0.0, "turn": 0.0, "nod": 0.0, "ear": 0.2},
    "breathing": {"mode": "rig", "emotion": "idle", "power": 0.85, "sway": 1.0, "bob": 1.0, "tilt": 0.0, "turn": 0.0, "nod": 0.0, "ear": 0.3},
    "head_tilt": {"mode": "rig", "emotion": "idle", "power": 0.9, "sway": 0.8, "bob": 0.0, "tilt": 9.0, "turn": 0.0, "nod": 0.0, "ear": 0.5},
    "joy": {"mode": "rig", "emotion": "happy", "power": 1.0, "sway": 2.0, "bob": -4.0, "tilt": 5.0, "turn": 0.0, "nod": 0.0, "ear": 0.8},
    "surprise": {"mode": "rig", "emotion": "surprise", "power": 1.0, "sway": 0.0, "bob": -6.0, "tilt": 0.0, "turn": 0.0, "nod": -4.0, "ear": 0.9},
    "tsukkomi": {"mode": "rig", "emotion": "tsukkomi", "power": 0.9, "sway": 0.6, "bob": 0.0, "tilt": 4.0, "turn": 0.0, "nod": 2.0, "ear": 0.3},
    "laugh": {"mode": "rig", "emotion": "laugh", "power": 1.0, "sway": 2.5, "bob": -5.0, "tilt": 2.0, "turn": 0.0, "nod": 0.0, "ear": 1.0},
}


def peak_frame(frames_dir: Path) -> Path:
    fs = sorted(frames_dir.glob("f_*.png"))
    if not fs:
        raise RuntimeError(f"no frames in {frames_dir}")
    base = None
    best = (fs[0], -1.0)
    for f in fs:
        im = Image.open(f).convert("RGBA").resize((128, 128), Image.LANCZOS)
        a = np.array(im).astype(np.float32)
        if base is None:
            base = a
            continue
        d = float(np.abs(a - base).mean())
        if d > best[1]:
            best = (f, d)
    return best[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-pack", required=True)
    ap.add_argument("--clips-dir", default="")
    ap.add_argument("--texture-files", default="", help="JSON map style -> image path (alternative to clips-dir)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--character-id", required=True)
    ap.add_argument("--display-name", default="Expert pipeline candidate pack")
    ap.add_argument("--pack-version", default="0.1.0-prototype")
    ap.add_argument("--styles", default="idle,blink,happy,surprise,laugh,tsukkomi")
    ap.add_argument("--no-rehash", action="store_true")
    args = ap.parse_args()
    base = Path(args.base_pack); out = Path(args.out); cid = args.character_id
    if out.exists():
        shutil.rmtree(out)
    (out / "textures").mkdir(parents=True)
    rig = json.loads((base / "rig.json").read_text(encoding="utf-8"))
    W = int(rig["baseResolution"]["width"]); H = int(rig["baseResolution"]["height"])
    styles = [s.strip() for s in args.styles.split(",") if s.strip()]
    # sources
    src_map = {}
    if args.texture_files:
        tf = json.loads(Path(args.texture_files).read_text(encoding="utf-8"))
        for s in styles:
            src_map[s] = Path(tf[s])
    else:
        clips = Path(args.clips_dir)
        for style, clip_id in CLIP_STYLES:
            if style in styles:
                src_map[style] = peak_frame(clips / clip_id / "frames")
    textures = []
    for style in styles:
        im = Image.open(src_map[style]).convert("RGBA").resize((W, H), Image.LANCZOS)
        dst = out / "textures" / f"{style}.webp"
        im.save(dst, quality=90, method=4)
        textures.append({"id": style, "path": f"textures/{style}.webp", "bytes": dst.stat().st_size,
                         "width": W, "height": H, "role": "expression", "description": f"Expert pipeline prototype still: {style}"})
        print("texture", style, dst.stat().st_size)
    # expressions.json (new styles + aliases for legacy tokens)
    exp = {"schemaVersion": "1.0", "default": "idle", "fallback": "idle",
           "styles": {s: {"texture": s, "style": s} for s in styles}, "aliases": {}}
    old_exp = json.loads((base / "expressions.json").read_text(encoding="utf-8"))
    for old in list(old_exp.get("styles", {}).keys()) + list(old_exp.get("aliases", {}).keys()) + list(exp["aliases"].keys()):
        if old in exp["styles"] or old in exp["aliases"]:
            continue
        tgt = ALIAS_TARGET.get(old)
        if tgt in exp["styles"] and tgt != old:
            exp["aliases"][old] = tgt
    (out / "expressions.json").write_text(json.dumps(exp, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # motions.json: keep legacy actions, add/override prototypes, fix emotion tokens via aliases
    motions = json.loads((base / "motions.json").read_text(encoding="utf-8"))
    has_ears = bool(rig.get("ears"))
    actions = motions.setdefault("actions", {})
    for name, proto in PROTO_MOTIONS.items():
        p = dict(proto)
        if not has_ears:
            p["ear"] = 0.0
        actions[name] = p
    # override related legacy actions so they use our new expressions
    overrides = {
        "laugh_hard": {"emotion": "laugh", "power": 1.0, "sway": 2.5, "bob": -5.0},
        "laugh_shoulder": {"emotion": "laugh", "power": 1.0, "sway": 2.0, "bob": -4.0},
        "laugh": {"emotion": "laugh"},
        "surprise": {"emotion": "surprise"},
        "startled": {"emotion": "surprise"},
        "curious_lean": {"emotion": "idle", "tilt": 8.0, "sway": 1.0},
        "idle_alive": {"emotion": "idle"},
    }
    for k, ov in overrides.items():
        if k in actions:
            actions[k].update(ov)
    # make sure every emotion token resolves to a style via style or alias
    alias_and_style = set(exp["styles"]) | set(exp["aliases"])
    for k, a in actions.items():
        e = a.get("emotion")
        if e and e not in alias_and_style:
            a["emotion"] = "idle"
    # fallbacks valid targets
    valid_targets = set(actions) | set(exp["styles"]) | set(exp["aliases"])
    fb = motions.get("fallbacks", {})
    fb = {k: [t for t in v if t in valid_targets] for k, v in fb.items()}
    fb = {k: v for k, v in fb.items() if v}
    motions["fallbacks"] = fb
    (out / "motions.json").write_text(json.dumps(motions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # rig.json: point texture ids to new pack
    rig["face"]["irisTexture"] = "idle" if "idle" in styles else styles[0]
    for ear in rig.get("ears", []):
        ear["texture"] = "idle" if "idle" in styles else styles[0]
    (out / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # LICENSE.md copy from base pack (if present)
    lic = base / "LICENSE.md"
    if lic.exists():
        shutil.copy2(lic, out / "LICENSE.md")
    # manifest
    base_man = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    supported_motions = list(base_man.get("supportedMotions", []))
    for name in PROTO_MOTIONS:
        if name not in supported_motions:
            supported_motions.append(name)
    supported_motions = [m for m in supported_motions if m in actions]
    supported_expressions = [s for s in supported_motions if False]  # placeholder
    supported_expressions = [s for s in styles]
    manifest = {
        "schemaVersion": "1.0", "characterId": cid, "displayName": args.display_name, "packVersion": args.pack_version,
        "renderer": base_man.get("renderer", {"primary": "mesh_webp", "supported": ["mesh_webp", "full_webp"]}),
        "license": base_man.get("license", {"name": "See LICENSE.md", "file": "LICENSE.md", "spdx": "NOASSERTION"}),
        "supportedMotions": supported_motions, "supportedExpressions": supported_expressions,
        "requiredRigFeatures": base_man.get("requiredRigFeatures", ["baseResolution", "footAnchor", "neckPivot", "torsoMesh", "faceOverlay", "bubbleAnchor"]),
        "fallbacks": base_man.get("fallbacks", {"default": ["idle_alive", "idle"], "expressionOnly": ["idle"], "unknown": ["idle_alive", "idle"]}),
        "textures": textures, "bubbleAnchor": base_man.get("bubbleAnchor", {"x": 0.5, "y": 0.08}), "files": {}
    }
    # ensure fallback targets valid
    for k, v in list(manifest["fallbacks"].items()):
        manifest["fallbacks"][k] = [t for t in v if t in valid_targets]
    manifest["fallbacks"]["default"] = [t for t in manifest["fallbacks"].get("default", []) if t in valid_targets] or ["idle"]
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not args.no_rehash:
        tools_dir = Path(r"C:\Users\junca\.t3\worktrees\engawa-dev\engawa-gpu-character-animation-reconstruction\engawa\tools\character_pack")
        r = subprocess.run([sys.executable, str(tools_dir / "rehash_pack.py"), str(out)], capture_output=True, text=True)
        print("rehash rc", r.returncode, r.stdout.strip()[-300:], r.stderr.strip()[-300:])
        r2 = subprocess.run([sys.executable, str(tools_dir / "validate_pack.py"), str(out)], capture_output=True, text=True)
        print("validate rc", r2.returncode, r2.stdout.strip()[-500:], r2.stderr.strip()[-300:])
        if r2.returncode != 0:
            raise SystemExit(1)
    print("PACK_DONE", out)


if __name__ == "__main__":
    main()

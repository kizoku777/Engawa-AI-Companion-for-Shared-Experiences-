#!/usr/bin/env python3
"""Offline validator for Engawa character packs (schema 1.0).

Mirrors the fail-closed rules in dev.engawa.anim.CharacterPackLoader without needing Android or
Java: file/path limits, SHA-256 hashes, PNG/WebP header resolution, JSON structure and
cross-references. Never executes pack content and never writes to the pack directory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

SCHEMA = "1.0"
RENDERERS = {"mesh_webp", "full_webp"}
MAX_FILES = 128
MAX_JSON = 256 * 1024
MAX_TEXTURE = 4 * 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
MIN_DIM, MAX_DIM = 8, 1024
MAX_EARS, MAX_ALIASES, MAX_MOTIONS = 8, 64, 200
SAFE_PATH = re.compile(r"^[A-Za-z0-9_./-]+$")
SAFE_ID = re.compile(r"^[a-z0-9_]+$")
COLOR = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
DRAW_PARTS = {"torso", "ears", "head", "bangs", "brows", "eyes", "mouth"}
KNOWN_FEATURES = {"baseResolution", "footAnchor", "neckPivot", "torsoMesh", "ears",
                  "faceOverlay", "bubbleAnchor", "masks"}


def safe_path(rel: str) -> bool:
    if not isinstance(rel, str) or not rel or len(rel) > 160 or rel.startswith("/") or rel.endswith("/"):
        return False
    if "\\" in rel or "//" in rel:
        return False
    if any(part in ("", ".", "..") for part in rel.split("/")):
        return False
    return bool(SAFE_PATH.match(rel))


def image_dims(data: bytes):
    if len(data) < 24:
        return None
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        w, h = struct.unpack(">II", data[16:24])
        return (w, h) if w > 0 and h > 0 else None
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8X" and len(data) >= 30:
            w = 1 + int.from_bytes(data[24:27], "little")
            h = 1 + int.from_bytes(data[27:30], "little")
            return (w, h)
        if chunk == b"VP8 " and len(data) >= 30 and data[23:26] == b"\x9d\x01\x2a":
            w = int.from_bytes(data[26:28], "little") & 0x3FFF
            h = int.from_bytes(data[28:30], "little") & 0x3FFF
            return (w, h) if w > 0 and h > 0 else None
        if chunk == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
            bits = int.from_bytes(data[21:25], "little")
            return ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
    return None


class Validator:
    def __init__(self, pack_dir: Path, pack_id: str | None):
        self.dir = pack_dir
        self.expected_id = pack_id or pack_dir.name
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.files: dict[str, bytes] = {}
        self.manifest = {}
        self.rig = {}
        self.expressions = {}
        self.motions = {}

    def err(self, msg: str):
        self.errors.append(msg)

    def warn(self, msg: str):
        self.warnings.append(msg)

    def read(self, rel: str, limit: int):
        p = self.dir / rel
        try:
            data = p.read_bytes()
        except OSError as exc:
            self.err(f"MISSING_FILE: {rel} ({exc})")
            return None
        if len(data) > limit:
            self.err(f"SIZE_LIMIT: {rel} is {len(data)} bytes (limit {limit})")
            return None
        return data

    def load_json(self, rel: str):
        raw = self.files.get(rel)
        if raw is None:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self.err(f"INVALID_JSON: {rel}: {exc}")
            return None

    # -------------------------------------------------------------- structural helpers
    def req_obj(self, obj, key, where):
        v = obj.get(key) if isinstance(obj, dict) else None
        if not isinstance(v, dict):
            self.err(f"MISSING_FIELD: {where}.{key} must be an object")
            return {}
        return v

    def req_arr(self, obj, key, where):
        v = obj.get(key) if isinstance(obj, dict) else None
        if not isinstance(v, list):
            self.err(f"MISSING_FIELD: {where}.{key} must be an array")
            return []
        return v

    def req_str(self, obj, key, where):
        v = obj.get(key) if isinstance(obj, dict) else None
        if not isinstance(v, str) or not v.strip():
            self.err(f"MISSING_FIELD: {where}.{key} must be a non-empty string")
            return ""
        return v

    def num(self, obj, key, where, lo, hi, default=None, required=True):
        if not isinstance(obj, dict) or key not in obj:
            if required:
                self.err(f"MISSING_FIELD: {where}.{key} missing")
            return default
        v = obj[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            self.err(f"OUT_OF_RANGE: {where}.{key} not a number")
            return default
        if v != v or v < lo or v > hi:
            self.err(f"OUT_OF_RANGE: {where}.{key}={v} outside [{lo}, {hi}]")
            return default
        return float(v)

    def unit(self, obj, key, where):
        return self.num(obj, key, where, 0.0, 1.0)

    def unit_pos(self, obj, key, where):
        return self.num(obj, key, where, 0.0001, 1.0)

    # -------------------------------------------------------------- checks
    def run(self) -> bool:
        if not self.dir.is_dir():
            self.err(f"MISSING_FILE: pack directory not found: {self.dir}")
            return False
        manifest_raw = self.read("manifest.json", MAX_JSON)
        if manifest_raw is None:
            return False
        try:
            self.manifest = json.loads(manifest_raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self.err(f"INVALID_JSON: manifest.json: {exc}")
            return False
        if not isinstance(self.manifest, dict):
            self.err("INVALID_JSON: manifest root must be an object")
            return False
        self.files["manifest.json"] = manifest_raw
        self.check_manifest_header()
        self.check_file_table()
        if self.errors and not any(k in self.files for k in ("rig.json", "expressions.json", "motions.json")):
            return False
        self.rig = self.load_json("rig.json") or {}
        self.expressions = self.load_json("expressions.json") or {}
        self.motions = self.load_json("motions.json") or {}
        if isinstance(self.rig, dict):
            self.check_rig()
        if isinstance(self.expressions, dict) and isinstance(self.motions, dict):
            self.check_expressions()
            self.check_motions()
            self.check_manifest_cross()
        return not self.errors

    def check_manifest_header(self):
        m = self.manifest
        if m.get("schemaVersion") != SCHEMA:
            self.err(f"UNSUPPORTED_SCHEMA: schemaVersion={m.get('schemaVersion')!r} (supported {SCHEMA})")
        cid = m.get("characterId")
        if not isinstance(cid, str) or not SAFE_ID.match(cid):
            self.err(f"INVALID_ID: characterId={cid!r}")
        elif cid != self.expected_id:
            self.err(f"ID_MISMATCH: folder {self.expected_id!r} != manifest {cid!r}")
        for k in ("displayName", "packVersion"):
            if not isinstance(m.get(k), str) or not m.get(k, "").strip():
                self.err(f"MISSING_FIELD: manifest.{k}")
        renderer = m.get("renderer")
        if not isinstance(renderer, dict):
            self.err("MISSING_FIELD: manifest.renderer")
        else:
            primary = renderer.get("primary")
            supported = renderer.get("supported")
            if primary not in RENDERERS:
                self.err(f"UNSUPPORTED_RENDERER: {primary!r}")
            if not isinstance(supported, list) or not supported or not all(x in RENDERERS for x in supported):
                self.err(f"UNSUPPORTED_RENDERER: supported={supported!r}")
            elif primary not in supported:
                self.err("UNSUPPORTED_RENDERER: primary renderer missing from supported list")
        lic = m.get("license")
        if not isinstance(lic, dict) or not isinstance(lic.get("name"), str) or not lic.get("name", "").strip():
            self.err("MISSING_FIELD: manifest.license.name")
        elif not isinstance(lic.get("file"), str) or not lic.get("file"):
            self.err("MISSING_LICENSE: manifest.license.file missing")
        files = m.get("files")
        if not isinstance(files, dict) or not files:
            self.err("MISSING_FILES: manifest.files must be a non-empty object")
        for k in ("textures", "supportedExpressions", "supportedMotions", "requiredRigFeatures"):
            if not isinstance(m.get(k), list) or not m.get(k):
                self.err(f"MISSING_FIELD: manifest.{k} must be a non-empty array")
        if not isinstance(m.get("textures"), list) or not m.get("textures"):
            self.err("MISSING_TEXTURES: manifest.textures is empty")

    def check_file_table(self):
        files = self.manifest.get("files")
        if not isinstance(files, dict):
            return
        if len(files) + 1 > MAX_FILES:
            self.err(f"FILE_COUNT_LIMIT: {len(files) + 1} files (limit {MAX_FILES})")
        total_declared = total_actual = 0
        blob_hashes = {}
        for rel, meta in files.items():
            if not safe_path(rel) or rel == "manifest.json":
                self.err(f"UNSAFE_PATH: invalid pack file path {rel!r}")
                continue
            if not isinstance(meta, dict):
                self.err(f"INVALID_FILES: entry for {rel} must be an object")
                continue
            expected_hash = meta.get("sha256")
            expected_bytes = meta.get("bytes")
            if not isinstance(expected_hash, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected_hash):
                self.err(f"INVALID_FILES: bad sha256 for {rel}")
                continue
            if isinstance(expected_bytes, bool) or not isinstance(expected_bytes, int) or expected_bytes < 0:
                self.err(f"INVALID_FILES: bad bytes for {rel}")
                continue
            if expected_bytes > MAX_TEXTURE:
                self.err(f"SIZE_LIMIT: {rel} declared {expected_bytes} bytes")
            total_declared += expected_bytes
            cap = MAX_JSON if rel.endswith(".json") else MAX_TEXTURE
            data = self.read(rel, cap)
            if data is None:
                continue
            total_actual += len(data)
            if total_actual > MAX_TOTAL or total_declared > MAX_TOTAL:
                self.err(f"TOTAL_SIZE_LIMIT: declared={total_declared} actual={total_actual} limit={MAX_TOTAL}")
                break
            if len(data) != expected_bytes:
                self.err(f"HASH_MISMATCH: size mismatch for {rel} (declared {expected_bytes}, actual {len(data)})")
            digest = hashlib.sha256(data).hexdigest()
            if digest.lower() != expected_hash.lower():
                self.err(f"HASH_MISMATCH: sha256 mismatch for {rel} (expected {expected_hash}, actual {digest})")
            blob_hashes[rel] = digest
            self.files[rel] = data
        for required in ("rig.json", "expressions.json", "motions.json"):
            if required not in files:
                self.err(f"MISSING_FILE: required pack file {required} not in manifest.files")
        lic = self.manifest.get("license") if isinstance(self.manifest.get("license"), dict) else {}
        lic_file = lic.get("file")
        if isinstance(lic_file, str) and lic_file and not safe_path(lic_file):
            self.err(f"UNSAFE_PATH: license file {lic_file!r}")
        if isinstance(lic_file, str) and lic_file and lic_file not in files:
            self.err(f"MISSING_LICENSE: license file {lic_file} must be listed in manifest.files with a hash")
        listed = set(files.keys()) | {"manifest.json"}
        try:
            actual = {p.relative_to(self.dir).as_posix() for p in self.dir.rglob("*") if p.is_file()}
            for extra in sorted(actual - listed):
                self.warn(f"EXTRA_FILE: {extra} exists on disk but is not listed in manifest.files")
        except OSError:
            pass
        self.texture_paths = {}
        self.texture_dims = {}
        textures = self.manifest.get("textures")
        if not isinstance(textures, list):
            return
        used_paths = set()
        for i, t in enumerate(textures):
            where = f"manifest.textures[{i}]"
            if not isinstance(t, dict):
                self.err(f"INVALID_TEXTURE: {where} must be an object")
                continue
            tid = self.req_str(t, "id", where)
            path = self.req_str(t, "path", where)
            if not tid or len(tid) > 96:
                self.err(f"INVALID_TEXTURE: bad texture id {tid!r}")
            if tid in self.texture_paths:
                self.err(f"DUPLICATE_TEXTURE: id {tid!r}")
            if not safe_path(path) or path not in files:
                self.err(f"MISSING_TEXTURE: {path!r} is not a hashed pack file")
                continue
            if path in used_paths:
                self.err(f"DUPLICATE_TEXTURE: path {path!r} reused")
            used_paths.add(path)
            data = self.files.get(path)
            dims = image_dims(data) if data is not None else None
            if dims is None:
                self.err(f"INVALID_IMAGE: unrecognized PNG/WebP header for {path}")
                continue
            w, h = dims
            if not (MIN_DIM <= w <= MAX_DIM and MIN_DIM <= h <= MAX_DIM):
                self.err(f"IMAGE_RESOLUTION_LIMIT: {path} is {w}x{h} (allowed {MIN_DIM}..{MAX_DIM})")
            if "width" in t and t["width"] != w:
                self.err(f"IMAGE_SIZE_MISMATCH: {path} declared width {t['width']} != {w}")
            if "height" in t and t["height"] != h:
                self.err(f"IMAGE_SIZE_MISMATCH: {path} declared height {t['height']} != {h}")
            if tid:
                self.texture_paths[tid] = path
                self.texture_dims[tid] = dims

    def check_rig(self):
        r = self.rig
        if r.get("schemaVersion") != SCHEMA:
            self.err(f"UNSUPPORTED_SCHEMA: rig.schemaVersion={r.get('schemaVersion')!r}")
        base = self.req_obj(r, "baseResolution", "rig")
        bw = self.num(base, "width", "rig.baseResolution", 16, MAX_DIM, default=0)
        bh = self.num(base, "height", "rig.baseResolution", 16, MAX_DIM, default=0)
        disp = r.get("displaySize")
        if isinstance(disp, dict):
            self.num(disp, "width", "rig.displaySize", 16, 2048)
            self.num(disp, "height", "rig.displaySize", 16, 2048)
        for key in ("footAnchor", "neckPivot", "bubbleAnchor"):
            obj = self.req_obj(r, key, "rig")
            self.unit(obj, "x", f"rig.{key}")
            self.unit(obj, "y", f"rig.{key}")
        foot = r.get("footAnchor") if isinstance(r.get("footAnchor"), dict) else {}
        neck = r.get("neckPivot") if isinstance(r.get("neckPivot"), dict) else {}
        if isinstance(foot.get("y"), (int, float)) and isinstance(neck.get("y"), (int, float)):
            if neck["y"] >= foot["y"]:
                self.warn("neckPivot.y should be above footAnchor.y for grounded meshes")
        bubble = r.get("bubbleAnchor") if isinstance(r.get("bubbleAnchor"), dict) else {}
        if isinstance(bubble.get("y"), (int, float)) and bubble["y"] > 0.5:
            self.warn("bubbleAnchor.y is in the lower half of the canvas; speech bubbles usually sit above the head")
        mesh = r.get("torsoMesh")
        if isinstance(mesh, dict):
            cols = int(self.num(mesh, "columns", "rig.torsoMesh", 1, 8, default=0))
            rows = int(self.num(mesh, "rows", "rig.torsoMesh", 1, 8, default=0))
            self.check_increasing(mesh.get("xs"), cols + 1, "rig.torsoMesh.xs")
            self.check_increasing(mesh.get("ys"), rows + 1, "rig.torsoMesh.ys")
        ears = r.get("ears", [])
        if not isinstance(ears, list):
            self.err("INVALID_RIG: rig.ears must be an array")
            ears = []
        if len(ears) > MAX_EARS:
            self.err(f"EAR_LIMIT: {len(ears)} ears (limit {MAX_EARS})")
        ear_ids = set()
        for i, e in enumerate(ears):
            if not isinstance(e, dict):
                self.err(f"INVALID_EAR: rig.ears[{i}] must be an object")
                continue
            eid = self.req_str(e, "id", f"rig.ears[{i}]")
            if eid in ear_ids:
                self.err(f"DUPLICATE_EAR: {eid!r}")
            ear_ids.add(eid)
            side = e.get("side", -1 if i == 0 else 1)
            if side not in (-1, 1) or isinstance(side, bool):
                self.err(f"INVALID_EAR: rig.ears[{i}].side must be -1 or 1")
            tex = self.req_str(e, "texture", f"rig.ears[{i}]")
            if tex and tex not in self.texture_paths:
                self.err(f"MISSING_TEXTURE: ear {eid!r} references missing texture {tex!r}")
            b = self.req_obj(e, "bounds", f"rig.ears[{i}]")
            p = self.req_obj(e, "pivot", f"rig.ears[{i}]")
            x0, y0 = self.unit(b, "x0", f"rig.ears[{i}].bounds"), self.unit(b, "y0", f"rig.ears[{i}].bounds")
            x1, y1 = self.unit(b, "x1", f"rig.ears[{i}].bounds"), self.unit(b, "y1", f"rig.ears[{i}].bounds")
            if None not in (x0, y0, x1, y1) and (x1 <= x0 or y1 <= y0):
                self.err(f"INVALID_EAR: ear {eid!r} bounds not increasing")
            self.unit(p, "x", f"rig.ears[{i}].pivot")
            self.unit(p, "y", f"rig.ears[{i}].pivot")
        f = self.req_obj(r, "face", "rig")
        for key in ("eyeLeft", "eyeRight", "browLeft", "browRight", "mouth"):
            obj = self.req_obj(f, key, "rig.face")
            self.unit(obj, "x", f"rig.face.{key}")
            self.unit(obj, "y", f"rig.face.{key}")
        iris_tex = self.req_str(f, "irisTexture", "rig.face")
        if iris_tex and iris_tex not in self.texture_paths:
            self.err(f"MISSING_TEXTURE: rig.face.irisTexture={iris_tex!r}")
        iris = self.req_obj(f, "irisSource", "rig.face")
        self.unit(iris, "x", "rig.face.irisSource")
        self.unit(iris, "y", "rig.face.irisSource")
        self.unit_pos(iris, "w", "rig.face.irisSource")
        self.unit_pos(iris, "h", "rig.face.irisSource")
        for key in ("bangsRegion",):
            reg = f.get(key)
            if isinstance(reg, dict):
                self.unit(reg, "x", f"rig.face.{key}")
                self.unit(reg, "y", f"rig.face.{key}")
                self.unit_pos(reg, "w", f"rig.face.{key}")
                self.unit_pos(reg, "h", f"rig.face.{key}")
        style = f.get("mouthStyle", "curved")
        if not isinstance(style, str) or not re.fullmatch(r"[a-z_]{1,24}", style):
            self.err(f"INVALID_RIG: rig.face.mouthStyle={style!r}")
        colors = self.req_obj(f, "colors", "rig.face")
        for key in ("ink", "brow", "sclera", "mouth", "skin", "skinShadow"):
            v = self.req_str(colors, key, "rig.face.colors")
            if v and not COLOR.match(v):
                self.err(f"INVALID_COLOR: rig.face.colors.{key}={v!r}")
        shift = f.get("faceShiftBounds")
        if isinstance(shift, dict):
            self.num(shift, "x", "rig.face.faceShiftBounds", 0, 32)
            self.num(shift, "y", "rig.face.faceShiftBounds", 0, 32)
        masks = r.get("masks")
        if isinstance(masks, dict) and isinstance(masks.get("browClipRegion"), dict):
            reg = masks["browClipRegion"]
            self.unit(reg, "x", "rig.masks.browClipRegion")
            self.unit(reg, "y", "rig.masks.browClipRegion")
            self.unit_pos(reg, "w", "rig.masks.browClipRegion")
            self.unit_pos(reg, "h", "rig.masks.browClipRegion")
        limits = r.get("limits")
        if isinstance(limits, dict):
            for key in ("sway", "bob", "tilt", "turn", "nod"):
                self.num(limits, key, "rig.limits", 0.001, 100000, required=False)
            self.num(limits, "ear", "rig.limits", 0.0, 100000, required=False)
        springs = r.get("springs")
        if isinstance(springs, dict):
            for key in ("stiffness", "damping", "maxVelocity", "maxAcceleration", "maxJerk"):
                self.num(springs, key, "rig.springs", 0.001, 100000, required=False)
        order = r.get("drawOrder")
        if order is not None:
            if not isinstance(order, list) or len(order) > 16:
                self.err("INVALID_RIG: drawOrder must be an array of at most 16 parts")
            else:
                for part in order:
                    if part not in DRAW_PARTS:
                        self.err(f"INVALID_RIG: unknown drawOrder part {part!r}")
        if not any(isinstance(mesh, dict) and mesh for _ in [0]) and "torsoMesh" in (self.manifest.get("requiredRigFeatures") or []):
            self.err("MISSING_RIG_FEATURE: required torsoMesh is absent")
        if not ears and "ears" in (self.manifest.get("requiredRigFeatures") or []):
            self.err("MISSING_RIG_FEATURE: required feature 'ears' but rig.ears is empty")
        self.rig_base = (bw, bh)

    def check_increasing(self, arr, expected, where):
        if not isinstance(arr, list) or len(arr) != expected:
            self.err(f"INVALID_RIG: {where} must have {expected} entries")
            return
        prev = -1.0
        for i, v in enumerate(arr):
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v < 0.0 or v > 1.0:
                self.err(f"INVALID_RIG: {where}[{i}] out of normalized range")
                return
            if i > 0 and v <= prev:
                self.err(f"INVALID_RIG: {where} must be strictly increasing")
                return
            prev = float(v)

    def check_expressions(self):
        ex = self.expressions
        if ex.get("schemaVersion") != SCHEMA:
            self.err(f"UNSUPPORTED_SCHEMA: expressions.schemaVersion={ex.get('schemaVersion')!r}")
        default = self.req_str(ex, "default", "expressions")
        styles = self.req_obj(ex, "styles", "expressions")
        if len(styles) > 64:
            self.err(f"STYLE_LIMIT: {len(styles)} styles (limit 64)")
        self.styles = {}
        for key, val in styles.items():
            if not SAFE_ID.match(key):
                self.err(f"INVALID_EXPRESSION: bad style id {key!r}")
            if not isinstance(val, dict):
                self.err(f"INVALID_EXPRESSION: style {key!r} must be an object")
                continue
            tex = self.req_str(val, "texture", f"expressions.styles.{key}")
            if tex not in self.texture_paths:
                self.err(f"MISSING_EXPRESSION_TEXTURE: style {key!r} references missing texture {tex!r}")
            self.styles[key] = tex
            if "style" in val and val["style"] != key:
                self.warn(f"style {key!r} has mismatched style field {val['style']!r}")
        if not self.styles:
            self.err("MISSING_EXPRESSIONS: expressions.styles is empty")
        if default and default not in self.styles:
            self.err(f"MISSING_DEFAULT_EXPRESSION: {default!r}")
        fallback = ex.get("fallback", default)
        if not isinstance(fallback, str) or fallback not in self.styles:
            self.err(f"INVALID_EXPRESSION: fallback {fallback!r} not defined")
        aliases = ex.get("aliases", {})
        if not isinstance(aliases, dict):
            self.err("INVALID_EXPRESSION: aliases must be an object")
        else:
            if len(aliases) > MAX_ALIASES:
                self.err(f"ALIAS_LIMIT: {len(aliases)} aliases (limit {MAX_ALIASES})")
            for alias, target in aliases.items():
                if not SAFE_ID.match(alias) or alias in self.styles:
                    self.err(f"INVALID_EXPRESSION: bad or duplicate alias {alias!r}")
                if not isinstance(target, str) or target not in self.styles:
                    self.err(f"INVALID_EXPRESSION: alias {alias!r} targets unknown style {target!r}")

    def check_motions(self):
        mo = self.motions
        if mo.get("schemaVersion") != SCHEMA:
            self.err(f"UNSUPPORTED_SCHEMA: motions.schemaVersion={mo.get('schemaVersion')!r}")
        actions = self.req_obj(mo, "actions", "motions")
        if len(actions) > MAX_MOTIONS:
            self.err(f"MOTION_LIMIT: {len(actions)} motions (limit {MAX_MOTIONS})")
        self.actions = {}
        for aid, m in actions.items():
            if not SAFE_ID.match(aid):
                self.err(f"INVALID_MOTION: bad motion id {aid!r}")
            if not isinstance(m, dict):
                self.err(f"INVALID_MOTION: motion {aid!r} must be an object")
                continue
            mode = self.req_str(m, "mode", f"motions.actions.{aid}")
            if mode not in ("rig", "passthrough"):
                self.err(f"INVALID_MOTION: {aid!r} mode {mode!r} must be rig or passthrough")
            self.actions[aid] = m
            self.num(m, "power", f"motions.actions.{aid}", 0, 2, required=False)
            for key in ("sway", "bob", "tilt", "turn", "nod"):
                self.num(m, key, f"motions.actions.{aid}", -50, 50, required=False)
            self.num(m, "ear", f"motions.actions.{aid}", -3, 3, required=False)
            emo = m.get("emotion", "idle")
            if not isinstance(emo, str) or not emo:
                self.err(f"INVALID_MOTION: {aid!r} emotion must be a string")
        if not self.actions:
            self.err("MISSING_MOTIONS: motions.actions is empty")
        self.fallbacks = {}
        fb = mo.get("fallbacks", {})
        if not isinstance(fb, dict):
            self.err("INVALID_FALLBACK: motions.fallbacks must be an object")
        else:
            for key, arr in fb.items():
                if not isinstance(arr, list):
                    self.err(f"INVALID_FALLBACK: motions.fallbacks.{key} must be an array")
                    continue
                for target in arr[:8]:
                    if not isinstance(target, str) or not (target in self.actions or target in self.styles):
                        self.err(f"INVALID_FALLBACK: motions.fallbacks.{key} target {target!r} missing in motions/expressions")
                self.fallbacks[key] = [t for t in arr[:8] if isinstance(t, str)]
        default_action = mo.get("defaultAction", "idle_alive")
        if default_action not in self.actions:
            self.err(f"INVALID_MOTION: defaultAction {default_action!r} missing in motions")
        mfb = self.manifest.get("fallbacks")
        self.default_fallback = []
        if isinstance(mfb, dict) and isinstance(mfb.get("default"), list):
            for target in mfb["default"][:8]:
                if not isinstance(target, str) or not SAFE_ID.match(target):
                    self.err(f"INVALID_FALLBACK: manifest.fallbacks.default entry {target!r}")
                    continue
                if target not in self.actions and target not in self.styles:
                    self.err(f"INVALID_FALLBACK: default fallback target {target!r} missing")
                self.default_fallback.append(target)
        if not self.default_fallback:
            self.default_fallback = [default_action]
        if not any(t in self.actions for t in self.default_fallback):
            self.err("INVALID_FALLBACK: default fallback has no motion target")

    def check_manifest_cross(self):
        m = self.manifest
        supported_expr = m.get("supportedExpressions")
        if isinstance(supported_expr, list):
            if len(supported_expr) > 64:
                self.err("LIMIT: supportedExpressions too large")
            for e in supported_expr:
                if not isinstance(e, str) or e not in self.styles:
                    self.err(f"INVALID_EXPRESSION_LIST: supportedExpressions entry {e!r} not defined")
            missing = sorted(set(self.styles) - set(supported_expr))
            if missing:
                self.warn(f"supportedExpressions omits defined styles: {missing}")
        supported_motions = m.get("supportedMotions")
        if isinstance(supported_motions, list):
            if len(supported_motions) > MAX_MOTIONS:
                self.err("LIMIT: supportedMotions too large")
            for mid in supported_motions:
                if not isinstance(mid, str) or mid not in self.actions:
                    self.err(f"INVALID_MOTION_LIST: supportedMotions entry {mid!r} not defined")
        features = m.get("requiredRigFeatures")
        if isinstance(features, list):
            if len(features) > 16:
                self.err("LIMIT: requiredRigFeatures too large")
            for feature in features:
                if feature not in KNOWN_FEATURES:
                    self.err(f"UNSUPPORTED_RIG_FEATURE: {feature!r}")
        # Cross-check every expression texture is at least referenced and every texture is PNG/WebP
        declared_ids = [t.get("id") for t in m.get("textures", []) if isinstance(t, dict)]
        used = set(self.styles.values())
        for ear in self.rig.get("ears", []) if isinstance(self.rig.get("ears"), list) else []:
            if isinstance(ear, dict) and isinstance(ear.get("texture"), str):
                used.add(ear["texture"])
        face = self.rig.get("face") if isinstance(self.rig.get("face"), dict) else {}
        if isinstance(face.get("irisTexture"), str):
            used.add(face["irisTexture"])
        unused = [tid for tid in declared_ids if isinstance(tid, str) and tid not in used]
        if unused:
            self.warn(f"declared textures not referenced by expressions/ears/iris: {len(unused)} (may be custom textures)")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pack_dir", type=Path)
    ap.add_argument("--pack-id", default=None, help="expected characterId (default: directory name)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    v = Validator(args.pack_dir, args.pack_id)
    ok = v.run()
    for w in v.warnings:
        print(f"WARN  {w}")
    for e in v.errors:
        print(f"ERROR {e}")
    if not args.quiet:
        if ok:
            print(f"OK    {args.pack_dir}: schema {SCHEMA}, {len(v.files)} files, "
                  f"{len(v.texture_paths)} textures, {len(v.styles)} expressions, {len(v.actions)} motions, "
                  f"{len(v.rig.get('ears', [])) if isinstance(v.rig.get('ears'), list) else 0} ears")
        else:
            print(f"FAIL  {args.pack_dir}: {len(v.errors)} error(s), {len(v.warnings)} warning(s)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

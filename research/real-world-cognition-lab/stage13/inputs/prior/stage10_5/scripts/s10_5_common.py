"""Shared helpers for Stage 10.5 (real-game grounding + teacher distillation)."""
from __future__ import annotations
import io, json, os, subprocess, sys
from pathlib import Path
import numpy as np
import imageio_ffmpeg
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
S10 = ROOT.parent / "stage10"
S10_SCRIPTS = S10 / "scripts"
if str(S10_SCRIPTS) not in sys.path: sys.path.insert(0, str(S10_SCRIPTS))
DATA_TMP = Path(os.environ.get("S10_5_TMP", r"C:\Users\junca\AppData\Local\Temp\opencode\stage10_5-data"))
RES = ROOT / "results"; FIX = ROOT / "fixtures"; INPUTS = ROOT / "inputs"; WEIGHTS = ROOT / "weights"
for d in (RES, FIX, INPUTS, WEIGHTS, DATA_TMP): d.mkdir(parents=True, exist_ok=True)
RAW_DIRS = [Path(os.environ.get("S10_RAW_REUSED", r"C:\Users\junca\AppData\Local\Temp\opencode\stage9\games\s8_work\games")),
            Path(os.environ.get("S10_RAW_EXTRA", r"C:\Users\junca\AppData\Local\Temp\opencode\stage10-data\games-extra"))]
FF = imageio_ffmpeg.get_ffmpeg_exe()

SEMANTIC_EVENTS = ["victory", "defeat", "damage", "heal", "death", "revive", "warning", "reward", "comeback", "retry"]
IMPORTANT_SEMANTIC = set(SEMANTIC_EVENTS) | {"normal_play"}
SEMANTIC_TO_S10 = {"victory": "victory", "defeat": "defeat", "damage": "attack", "heal": "heal", "death": "death", "revive": "revive",
                   "warning": "warning", "reward": "reward", "comeback": "comeback", "retry": "repeated_failure"}
S10_EVENTS = ["normal_play", "benign_change", "menu", "loading", "hp_low", "heal", "warning", "attack", "enemy_spawn", "boss_spawn",
              "death", "revive", "victory", "defeat", "comeback", "reward", "mission_progress", "repeated_failure"]
TRAIN_TITLES = ["Hedgewars", "Minetest/Luanti", "OpenArena", "SuperTux", "SuperTuxKart", "Xonotic"]
TEST_TITLES = ["0 A.D.", "Tux Racer", "Red Eclipse", "Anarch", "Gigalomania"]
EXTRA_TITLES = ["Bob's game", "Piano Tiles", "Junk Runner 64"]


def raw_path(key):
    for d in RAW_DIRS:
        for cand in [d / f"{key}.webm"] + list(d.glob(f"{key}*.webm")):
            if cand.exists(): return str(cand)
    raise FileNotFoundError(f"raw video not found: {key}")


def load_meta():
    meta = json.loads((S10 / "inputs" / "games_s10_meta.json").read_text(encoding="utf-8"))
    z = np.load(S10 / "inputs" / "games_s10_frames.npz", allow_pickle=True)
    y = np.array(z["y_proxy"]).astype(int); offsets = json.loads(str(z["offsets"])); keys = [str(k) for k in z["keys"].tolist()]
    return meta, keys, offsets, y


def iter_frames(path, fps=1.0, w=None, h=None, start=0.0, dur=None, max_seconds=90.0, vf_extra=None):
    """Yield RGB uint8 frames decoded with ffmpeg. If w/h None, native size (optionally maxw cap via vf_extra)."""
    vf_parts = []
    if start and start > 0: pass  # use -ss
    if fps: vf_parts.append(f"fps={fps}")
    if w and h: vf_parts.append(f"scale={w}:{h}")
    if vf_extra: vf_parts.append(vf_extra)
    vf = ",".join(vf_parts)
    cmd = [FF, "-loglevel", "error"]
    if start and start > 0: cmd += ["-ss", str(start)]
    cmd += ["-i", str(path)]
    if dur is not None: cmd += ["-t", str(dur)]
    elif max_seconds: cmd += ["-t", str(max_seconds)]
    if vf: cmd += ["-vf", vf]
    cmd += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    if w and h:
        fw, fh = int(w), int(h)
    else:
        r = subprocess.run([FF, "-loglevel", "error"] + (["-ss", str(start)] if start and start > 0 else []) + ["-i", str(path), "-frames:v", "1"] + (["-vf", vf] if vf else []) + ["-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
        if not r.stdout: return
        fw, fh = Image.open(io.BytesIO(r.stdout)).size
    nb = fw * fh * 3
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        while True:
            buf = proc.stdout.read(nb)
            if len(buf) < nb: break
            yield np.frombuffer(buf, dtype=np.uint8).reshape(fh, fw, 3)
    finally:
        try: proc.stdout.close()
        except Exception: pass
        proc.wait()


def extract_frame(key, t, w=None, h=None, max_width=None, quality=82):
    """Return JPEG bytes of one frame at time t (seconds), optional scaling / max_width."""
    vf = []
    if w and h: vf.append(f"scale={w}:{h}")
    elif max_width: vf.append(f"scale='min({max_width},iw)':-2")
    cmd = [FF, "-loglevel", "error", "-ss", f"{t:.3f}", "-i", raw_path(key), "-frames:v", "1"]
    if vf: cmd += ["-vf", ",".join(vf)]
    cmd += ["-f", "image2pipe", "-vcodec", "png", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if not r.stdout: return b""
    im = Image.open(io.BytesIO(r.stdout)).convert("RGB")
    bio = io.BytesIO(); im.save(bio, format="JPEG", quality=quality); return bio.getvalue()


def jpeg_to_rgb(b):
    return np.asarray(Image.open(io.BytesIO(b)).convert("RGB"))

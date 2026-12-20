"""Shared paths/helpers for Stage 10.6 (semantic game understanding & selective distillation)."""
from __future__ import annotations
import json, os, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
S10 = ROOT.parent / "stage10"
S10_5 = ROOT.parent / "stage10_5"
for p in (str(S10 / "scripts"), str(S10_5 / "scripts")):
    if p not in sys.path: sys.path.insert(0, p)
DATA_TMP = Path(os.environ.get("S10_6_TMP", r"C:\Users\junca\AppData\Local\Temp\opencode\stage10_6-data"))
RES = ROOT / "results"; FIX = ROOT / "fixtures"; INPUTS = ROOT / "inputs"; WEIGHTS = ROOT / "weights"
for d in (RES, FIX, INPUTS, WEIGHTS, DATA_TMP): d.mkdir(parents=True, exist_ok=True)
RAW_DIRS_5 = [Path(os.environ.get("S10_RAW_REUSED", r"C:\Users\junca\AppData\Local\Temp\opencode\stage9\games\s8_work\games")),
              Path(os.environ.get("S10_RAW_EXTRA", r"C:\Users\junca\AppData\Local\Temp\opencode\stage10-data\games-extra"))]
TRAIN_TITLES = ["Xonotic", "OpenArena", "Hedgewars", "Minetest/Luanti"]
VAL_TITLES = ["SuperTux", "SuperTuxKart", "Junk Runner 64", "Bob's game", "Piano Tiles"]
FINAL_TEST_TITLES = ["0 A.D.", "Tux Racer", "Red Eclipse", "Anarch", "Gigalomania"]
SEMANTIC_EVENTS = ["victory", "defeat", "damage", "heal", "death", "revive", "warning", "reward", "comeback", "retry"]


def lj(p, d=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else (d or {})


def sj(p, obj):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def raw_path(key):
    for d in RAW_DIRS_5:
        for cand in [d / f"{key}.webm"] + list(d.glob(f"{key}*.webm")):
            if cand.exists(): return str(cand)
    raise FileNotFoundError(key)


def load_meta():
    meta = lj(S10 / "inputs" / "games_s10_meta.json"); z = np.load(S10 / "inputs" / "games_s10_frames.npz", allow_pickle=True)
    y = np.array(z["y_proxy"]).astype(int); offsets = json.loads(str(z["offsets"])); keys = [str(k) for k in z["keys"].tolist()]
    return meta, keys, offsets, y


def split_of_title(game):
    if game in TRAIN_TITLES: return "train"
    if game in VAL_TITLES: return "val"
    if game in FINAL_TEST_TITLES: return "final_test"
    return "unknown"

"""Assemble the Stage 10 public open-source game frame corpus (1 fps, 160x90, first 90 s per video).

Reuses the 13 Stage-8/9 open-source game videos and adds 3 Wikimedia Commons videos (14 titles / 7 genres).
Raw videos stay on the ephemeral host / local temp; only the compact uint8 npz + manifest are saved.
"""
from __future__ import annotations
import csv, json, subprocess, time
from pathlib import Path
import numpy as np
import imageio_ffmpeg

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REUSED = ROOT / "inputs" / "reused_stage9"
EXTRA_DIR = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\stage10-data\games-extra")
if not EXTRA_DIR.exists():
    EXTRA_DIR = Path("/content/s10_inputs/games-extra")
W, H = 160, 90

EXTRA_META = [
    {"key": "bobs_game_puzzle", "file": "bobs_game_puzzle.webm", "title": "Bob's game (puzzle gameplay)", "game": "Bob's game", "genre": "puzzle", "license": "CC BY-SA 4.0 (video)", "source": "Wikimedia Commons File:Bob's game puzzle gameplay.webm", "page": "https://commons.wikimedia.org/wiki/File:Bob%27s_game_puzzle_gameplay.webm", "sha256": "2e6488bcf8548ab21fbd0e041a17ef36ec4af27c88ef8355174ca564c9c9f822"},
    {"key": "piano_tiles", "file": "piano_tiles.webm", "title": "Piano Tiles 12 gameplay", "game": "Piano Tiles", "genre": "puzzle_rhythm", "license": "Wikimedia Commons video (verify page for CC license)", "source": "Wikimedia Commons File:Piano Tiles 12 gameplay.webm", "page": "https://commons.wikimedia.org/wiki/File:Piano_Tiles_12_gameplay.webm", "sha256": "2f95ca334a39fe6dbcd64567be92f503ab50223d3f52466b821e49bd46bd9cba"},
    {"key": "junk_runner_64", "file": "junk_runner_64.webm", "title": "Junk Runner 64 gameplay", "game": "Junk Runner 64", "genre": "action_runner", "license": "MIT (per Commons page; verify)", "source": "Wikimedia Commons File:Junk Runner 64 gameplay.webm", "page": "https://commons.wikimedia.org/wiki/File:Junk_Runner_64_gameplay.webm", "sha256": "7a2243ff92c8dbaa56f83cc7520a17f946030c645cd17d13438dfba4b865b603"},
]
GENRE_BY_KEY = {
    "hedgewars": "strategy_artillery", "minetest": "sandbox_survival", "stk": "racing", "0ad_alpha12": "rts_strategy",
    "tuxracer_ingo": "racing", "openarena": "fps", "xonotic": "fps", "supertux": "platformer_action",
    "tuxracer_path": "racing", "0ad_test": "rts_strategy", "redeclipse": "fps", "anarch": "platformer_action",
    "gigalomania": "platformer_puzzle",
}

def frames_ffmpeg(video, secs=90):
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [ff, "-loglevel", "error", "-i", str(video), "-t", str(secs), "-vf", f"fps=1,scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    out = subprocess.run(cmd, capture_output=True, timeout=300).stdout
    nb = W * H * 3
    return [np.frombuffer(out[i:i + nb], dtype=np.uint8).reshape(H, W, 3) for i in range(0, len(out) - nb + 1, nb)]

def main():
    z = np.load(REUSED / "games_s9_frames.npz", allow_pickle=True)
    old_frames = np.array(z["frames"])
    frames = [old_frames[i] for i in range(len(old_frames))]
    keys = [str(k) for k in z["keys"].tolist()]
    y_proxy = [int(v) for v in z["y_proxy"].tolist()]
    offsets = json.loads(str(z["offsets"]))
    # attach existing labels in same order (old npz frames are already in key order matching offsets)
    meta0 = json.loads((REUSED / "games_meta.json").read_text(encoding="utf-8"))
    manifest = {"schema": "engawa-stage10-real-game-corpus-v1",
                "note": "Public open-source game gameplay videos from Wikimedia Commons; 1 fps, 160x90, first 90 s per video. Labels y_proxy are Stage-8 OCR numeric-token-change proxy (NOT human GT). Raw videos are not committed.",
                "videos": []}
    for k in keys:
        old = meta0["videos"].get(k, {})
        manifest["videos"].append({"key": k, "title": old.get("title", k), "game": old.get("game", k),
                                   "genre": GENRE_BY_KEY.get(k, "unknown"), "license": old.get("license_short", ""),
                                   "source": old.get("descriptionurl", old.get("page", "")), "sha256": old.get("sha256", ""),
                                   "duration_s": old.get("duration_s"), "origin": "stage8_stage9_commons"})
    for em in EXTRA_META:
        p = EXTRA_DIR / em["file"]
        if not p.is_file():
            print("MISSING extra", p); continue
        fr = frames_ffmpeg(p, 90)
        print("extra", em["key"], len(fr))
        offsets[em["key"]] = [len(frames), len(fr)]
        frames.extend(fr); keys.append(em["key"]); y_proxy.extend([-1] * len(fr))
        manifest["videos"].append({k: v for k, v in em.items() if k != "file"} | {"duration_s": min(90.0, round(len(fr), 2)), "origin": "stage10_commons_extra"})
    arr = np.stack(frames).astype(np.uint8)
    y = np.array(y_proxy, dtype=np.int8)
    out = ROOT / "inputs" / "games_s10_frames.npz"
    np.savez_compressed(out, frames=arr, y_proxy=y, keys=np.array(keys), offsets=json.dumps(offsets))
    manifest["n_frames"] = int(len(arr)); manifest["n_titles"] = len({v["game"] for v in manifest["videos"]})
    manifest["n_videos"] = len(manifest["videos"]); manifest["n_titles_labeled"] = len({v["game"] for v in manifest["videos"] if -1 not in y[offsets[v["key"]][0]:offsets[v["key"]][0] + offsets[v["key"]][1]]})
    manifest["genres"] = sorted({v["genre"] for v in manifest["videos"]})
    (ROOT / "inputs" / "games_s10_meta.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved", out, out.stat().st_size, "frames", arr.shape, "titles", manifest["n_titles"], "genres", manifest["genres"])
    print("labeled frames", int((y >= 0).sum()), "unlabeled", int((y < 0).sum()))

if __name__ == "__main__":
    main()

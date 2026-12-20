"""Stage-11 GPU setup (Colab L4): packages, models, datasets (all public OSS / permissive-research sources).
Writes /content/s11_outputs/setup/setup_status.json. Raw media stays in /content/s11_work (never committed)."""
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

sys.path.insert(0, "/content/s11_code")
import s11_common as C

T0 = time.time()
AUDIO = C.AUDIO
MODELS = C.MODELS
OUTS = C.OUT / "setup"
for d in (AUDIO, MODELS, C.INPUTS, OUTS):
    d.mkdir(parents=True, exist_ok=True)

HDR = {"User-Agent": "EngawaStage11Research/1.0 (academic research; github.com/kizoku777)"}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def sh(cmd, timeout=900):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    except Exception as e:
        return None


def download(url: str, dst: Path, timeout=900, headers=None) -> dict:
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and dst.stat().st_size > 1000:
        return {"status": "exists", "bytes": dst.stat().st_size}
    for attempt in range(3):
        try:
            tmp = Path(str(dst) + ".part")
            hdr = dict(HDR)
            if headers:
                hdr.update(headers)
            with requests.get(url, stream=True, timeout=timeout, headers=hdr) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for ch in r.iter_content(1 << 20):
                        if ch:
                            f.write(ch)
            os.replace(tmp, dst)
            return {"status": "downloaded", "bytes": dst.stat().st_size}
        except Exception as e:
            C.log(f"dl error {dst.name} try{attempt}: {repr(e)[:140]}")
            time.sleep(2 + attempt * 3)
    return {"status": "failed", "bytes": 0}


status = {"schema": "engawa-stage11-setup-v1", "start": time.strftime("%Y-%m-%d %H:%M:%S"), "files": {}, "datasets": {}, "packages": {}, "notes": {}}

# ---------------- 1. packages ----------------
pkgs = ("transformers accelerate soundfile librosa scikit-learn scipy ai-edge-litert sherpa-onnx "
        "silero-vad pyarrow pandas requests huggingface_hub einops onnxruntime torchlibrosa")
r = sh(f"{sys.executable} -m pip install -q {pkgs}", 1200)
status["packages"]["pip_rc"] = getattr(r, "returncode", None)
if r is not None and r.returncode != 0:
    status["packages"]["pip_tail"] = (r.stderr or "")[-1000:]
code = (
    "import json\n"
    "d={}\n"
    "for m in ['torch','torchaudio','transformers','librosa','soundfile','sklearn','scipy','sherpa_onnx','silero_vad','huggingface_hub','onnxruntime','pyarrow']:\n"
    "    try:\n"
    "        mod=__import__(m); d[m]=getattr(mod,'__version__','?')\n"
    "    except Exception as e: d[m]='ERR:'+repr(e)[:80]\n"
    "print(json.dumps(d))\n"
)
r2 = sh(f'{sys.executable} -c "{code.replace(chr(34), chr(39))}"', 120)
try:
    status["packages"]["versions"] = json.loads((r2.stdout or "{}").strip().splitlines()[-1])
except Exception:
    status["packages"]["versions_raw"] = (r2.stdout or "")[:400]
g = sh("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader", 30)
status["notes"]["gpu"] = (g.stdout or "").strip() if g else ""
C.log(f"packages done gpu={status['notes']['gpu']} versions={status['packages'].get('versions')}")

# ---------------- 2. models ----------------
MODEL_URLS = {
    "yamnet.tflite": "https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/1/yamnet.tflite",
    "silero_vad.onnx": "https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx",
    "sensevoice_model.int8.onnx": "https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main/model.int8.onnx",
    "sensevoice_tokens.txt": "https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main/tokens.txt",
    "panns_code.zip": "https://codeload.github.com/qiuqiangkong/audioset_tagging_cnn/zip/refs/heads/master",
    "panns_cnn14.pth": "https://zenodo.org/record/3987831/files/Cnn14_mAP%3D0.431.pth?download=1",
}
for name, url in MODEL_URLS.items():
    res = download(url, MODELS / name, timeout=900 if name != "panns_cnn14.pth" else 300)
    if res["status"] != "failed":
        res["sha256"] = sha256_file(MODELS / name)
        res["bytes"] = (MODELS / name).stat().st_size
    status["files"][name] = res
    C.log(f"MODEL {name} {res}")
panns_dir = AUDIO / "panns_repo"
if (MODELS / "panns_code.zip").exists() and not (panns_dir / "pytorch").exists():
    try:
        with zipfile.ZipFile(MODELS / "panns_code.zip") as z:
            z.extractall(AUDIO)
        cand = list(AUDIO.glob("audioset_tagging_cnn-*"))
        if cand:
            cand[0].rename(panns_dir)
    except Exception as e:
        status["notes"]["panns_extract_err"] = repr(e)[:200]
status["notes"]["panns_repo_ready"] = (panns_dir / "pytorch").exists()

# ---------------- 3. ESC-50 ----------------
esc_dir = AUDIO / "ESC-50-master"
esc_zip = AUDIO / "esc50.zip"
if not (esc_dir / "meta" / "esc50.csv").exists():
    res = download("https://codeload.github.com/karoldvl/ESC-50/zip/refs/heads/master", esc_zip, timeout=900)
    status["files"]["esc50.zip"] = res
    if esc_zip.exists():
        with zipfile.ZipFile(esc_zip) as z:
            z.extractall(AUDIO)
esc_wavs = list((esc_dir / "audio").glob("*.wav")) if (esc_dir / "audio").exists() else []
status["datasets"]["esc50"] = {"wavs": len(esc_wavs), "meta_ok": (esc_dir / "meta" / "esc50.csv").exists(),
                              "license": "CC-BY-NC-4.0", "research_only": True}
C.log(f"ESC-50 wavs={len(esc_wavs)}")

# ---------------- 4. FSD50K selected subset ----------------
man_path = C.INPUTS / "fsd50k_selected_manifest.csv"
fsd_dir = AUDIO / "fsd50k"
rows = list(csv.DictReader(man_path.open(encoding="utf-8")))
C.log(f"FSD50K manifest rows={len(rows)}")


def get_fsd(row):
    dst = fsd_dir / row["split"] / f"{row['fname']}.wav"
    if dst.exists() and dst.stat().st_size > 500:
        if row.get("sha256") and sha256_file(dst) != row["sha256"]:
            pass
        else:
            return "exists"
    res = download(row["url"], dst, timeout=240)
    if res["status"] == "failed":
        return "failed"
    if row.get("sha256") and sha256_file(dst) != row["sha256"]:
        dst.unlink(missing_ok=True)
        return "sha_mismatch"
    return res["status"]


t0 = time.time()
fails = 0
done = 0
with ThreadPoolExecutor(max_workers=24) as ex:
    futs = [ex.submit(get_fsd, r) for r in rows]
    for fu in as_completed(futs):
        st = fu.result()
        done += 1
        if st in ("failed", "sha_mismatch"):
            fails += 1
        if done % 1000 == 0:
            C.log(f"FSD {done}/{len(rows)} fails={fails} elapsed={time.time()-t0:.0f}s")
fsd_n = len(list(fsd_dir.glob("*/*.wav"))) if fsd_dir.exists() else 0
status["datasets"]["fsd50k_subset"] = {"manifest_rows": len(rows), "wavs": fsd_n, "fails": fails,
                                       "elapsed_s": round(time.time() - t0, 1),
                                       "license": "CC0-1.0 (2789) / CC-BY-3.0 (2787)"}
C.log(f"FSD50K done wavs={fsd_n} fails={fails} elapsed={time.time()-t0:.0f}s")

# ---------------- 5. FLEURS test (ja_jp/en_us/cmn_hans_cn) ----------------
fl_root = AUDIO / "fleurs"
fl_root.mkdir(parents=True, exist_ok=True)
status["datasets"]["fleurs"] = {}
for loc in ("ja_jp", "en_us", "cmn_hans_cn"):
    base = f"https://huggingface.co/datasets/google/fleurs/resolve/main/data/{loc}"
    tsv = fl_root / f"{loc}_test.tsv"
    tar = fl_root / f"{loc}_test.tar.gz"
    d = fl_root / loc
    res_tsv = download(f"{base}/test.tsv", tsv, timeout=120)
    res_tar = download(f"{base}/audio/test.tar.gz", tar, timeout=1200)
    if res_tar["status"] != "failed" and not d.exists():
        d.mkdir(parents=True, exist_ok=True)
        try:
            with tarfile.open(tar, "r:gz") as tf:
                tf.extractall(d)
        except Exception as e:
            status["notes"][f"fleurs_extract_{loc}"] = repr(e)[:200]
    wavs = list(d.rglob("*.wav")) if d.exists() else []
    n_lines = sum(1 for _ in tsv.open(encoding="utf-8")) if tsv.exists() else 0
    status["datasets"]["fleurs"][loc] = {"tsv_lines": n_lines, "wavs": len(wavs), "tar": res_tar,
                                         "license": "CC-BY-4.0", "sample_wav": wavs[0].name if wavs else None}
    C.log(f"FLEURS {loc} wavs={len(wavs)} tsv_lines={n_lines}")

# ---------------- 6. Taiwan Mandarin TTS subset (datasets-server rows) ----------------
tw_dir = AUDIO / "twtts"
tw_dir.mkdir(parents=True, exist_ok=True)
tw_meta = []
try:
    ds_name = "justin0711/taiwan-mandarin-tts-24k"
    for split in ("female", "male"):
        url = f"https://datasets-server.huggingface.co/rows?dataset={ds_name}&config=default&split={split}&offset=0&length=25"
        r = requests.get(url, timeout=90, headers=HDR)
        r.raise_for_status()
        j = r.json()
        for i, item in enumerate(j.get("rows", [])):
            row = item["row"]
            wav_url = row["audio"][0]["src"]
            out_wav = tw_dir / f"{split}_{i:03d}.wav"
            if not out_wav.exists():
                rr = requests.get(wav_url, timeout=60, headers=HDR)
                rr.raise_for_status()
                out_wav.write_bytes(rr.content)
            tw_meta.append({"id": row.get("id"), "voice": split, "sentence": row.get("sentence"),
                            "duration": row.get("duration"), "wav": out_wav.name})
    status["datasets"]["twtts"] = {"clips": len(tw_meta), "license": "CC-BY-SA-4.0", "type": "synthetic TTS (2 voices)",
                                   "note": "evaluation only; Taiwan Mandarin auxiliary ASR check"}
    C.sj(tw_dir / "meta.json", tw_meta)
except Exception as e:
    status["datasets"]["twtts"] = {"clips": len(tw_meta), "error": repr(e)[:300]}
C.log(f"TW TTS clips={len(tw_meta)}")

# ---------------- 7. summary ----------------
status["elapsed_s"] = round(time.time() - T0, 1)
status["end"] = time.strftime("%Y-%m-%d %H:%M:%S")
C.sj(OUTS / "setup_status.json", status)
print("SETUP_DONE=" + json.dumps({
    "elapsed": status["elapsed_s"], "esc": status["datasets"]["esc50"]["wavs"],
    "fsd": status["datasets"]["fsd50k_subset"]["wavs"], "fsd_fails": fails,
    "fleurs": {k: v["wavs"] for k, v in status["datasets"]["fleurs"].items()},
    "twtts": len(tw_meta), "panns_repo": status["notes"]["panns_repo_ready"],
    "panns_ckpt": (MODELS / "panns_cnn14.pth").exists(),
}, ensure_ascii=False))

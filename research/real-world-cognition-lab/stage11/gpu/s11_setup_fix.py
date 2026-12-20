"""Retry failed FSD50K subset files (HTTP 429 backoff) and build Taiwan Mandarin TTS eval subset via first-rows API."""
import csv
import hashlib
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

sys.path.insert(0, "/content/s11_code")
import s11_common as C

AUDIO = C.AUDIO
MODELS = C.MODELS
HDR = {"User-Agent": "EngawaStage11Research/1.0 (academic research; github.com/kizoku777)"}
status_path = C.OUT / "setup" / "setup_status.json"
status = json.loads(status_path.read_text(encoding="utf-8"))


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def download_retry(url, dst: Path, expected_sha=None, timeout=240, tries=6):
    dst.parent.mkdir(parents=True, exist_ok=True)
    for k in range(tries):
        try:
            tmp = Path(str(dst) + ".part")
            with requests.get(url, stream=True, timeout=timeout, headers=HDR) as r:
                if r.status_code == 429:
                    time.sleep(3 + 4 * k)
                    continue
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for ch in r.iter_content(1 << 20):
                        if ch:
                            f.write(ch)
            if expected_sha and sha256_file(tmp) != expected_sha:
                tmp.unlink(missing_ok=True)
                time.sleep(1 + k)
                continue
            os.replace(tmp, dst)
            return "downloaded"
        except Exception as e:
            time.sleep(1.5 + 2 * k)
    return "failed"


# --- 1. FSD retries ---
man = list(csv.DictReader((C.INPUTS / "fsd50k_selected_manifest.csv").open(encoding="utf-8")))
fsd_dir = AUDIO / "fsd50k"
missing = [r for r in man if not (fsd_dir / r["split"] / f"{r['fname']}.wav").exists()]
C.log(f"FSD missing before retry: {len(missing)}")
fails = 0
if missing:
    def job(r):
        st = download_retry(r["url"], fsd_dir / r["split"] / f"{r['fname']}.wav", r["sha256"], timeout=180, tries=6)
        return st
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(job, r) for r in missing]
        for i, fu in enumerate(as_completed(futs)):
            if fu.result() != "downloaded":
                fails += 1
            if (i + 1) % 20 == 0:
                C.log(f"FSD retry {i+1}/{len(missing)} fails={fails} elapsed={time.time()-t0:.0f}s")
    C.log(f"FSD retry done fails={fails} elapsed={time.time()-t0:.0f}s")
fsd_n = len(list(fsd_dir.glob("*/*.wav")))
status["datasets"]["fsd50k_subset"].update({"wavs": fsd_n, "retry_fails": fails, "retry_missing_initial": len(missing)})
status["datasets"]["fsd50k_subset"]["fails"] = len(man) - fsd_n

# --- 2. Taiwan Mandarin TTS subset via first-rows (100 rows per split) ---
tw_dir = AUDIO / "twtts"
tw_dir.mkdir(parents=True, exist_ok=True)
tw_meta = []
try:
    ds_name = "justin0711/taiwan-mandarin-tts-24k"
    for split in ("female", "male"):
        url = f"https://datasets-server.huggingface.co/first-rows?dataset={ds_name}&config=default&split={split}"
        r = requests.get(url, timeout=120, headers=HDR)
        r.raise_for_status()
        j = r.json()
        for i, item in enumerate(j.get("rows", [])[:25]):
            row = item["row"]
            wav_url = row["audio"][0]["src"]
            out_wav = tw_dir / f"{split}_{i:03d}.wav"
            st = download_retry(wav_url, out_wav, None, timeout=90, tries=4)
            if st != "downloaded":
                continue
            tw_meta.append({"id": row.get("id"), "voice": split, "sentence": row.get("sentence"),
                            "duration": row.get("duration"), "wav": out_wav.name})
    C.sj(tw_dir / "meta.json", tw_meta)
    status["datasets"]["twtts"] = {"clips": len(tw_meta), "license": "CC-BY-SA-4.0", "type": "synthetic TTS (2 voices)",
                                   "note": "evaluation only; Taiwan Mandarin auxiliary ASR check; via datasets-server first-rows"}
except Exception as e:
    status["datasets"]["twtts"] = {"clips": len(tw_meta), "error": repr(e)[:300]}
C.log(f"TW TTS clips={len(tw_meta)}")

status["setup_fix"] = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "fsd_wavs": fsd_n, "fsd_fails": len(man) - fsd_n, "twtts": len(tw_meta)}
C.sj(status_path, status)
print("FIX_DONE=" + json.dumps({"fsd_wavs": fsd_n, "fsd_fails": len(man) - fsd_n, "twtts": len(tw_meta)}))

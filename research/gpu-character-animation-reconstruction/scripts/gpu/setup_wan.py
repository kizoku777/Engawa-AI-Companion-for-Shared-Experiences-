#!/usr/bin/env python3
"""Download Wan2.2-TI2V-5B diffusers model (Apache-2.0) to Colab local disk and record revision."""
import json
import os
import time
from pathlib import Path

ROOT = Path("/content/itako")
MODELS = ROOT / "models"
LOGS = ROOT / "logs"
LOGS.mkdir(parents=True, exist_ok=True)


def main():
    from huggingface_hub import HfApi, snapshot_download
    repo = "Wan-AI/Wan2.2-TI2V-5B-Diffusers"
    api = HfApi()
    info = api.model_info(repo)
    print("REV", repo, info.sha, flush=True)
    (LOGS / "wan_revisions.json").write_text(json.dumps({repo: info.sha}, indent=2), encoding="utf-8")
    dst = MODELS / "wan_ti2v_5b"
    t0 = time.time()
    snapshot_download(repo, local_dir=str(dst))
    total = 0
    for dp, _, fns in os.walk(dst):
        for fn in fns:
            total += os.path.getsize(os.path.join(dp, fn))
    st = os.statvfs("/content")
    print("WAN_DOWNLOAD_DONE", round(time.time() - t0, 1), "s size_gb", round(total / 1e9, 2),
          "content_free_gb", round(st.f_bavail * st.f_frsize / 1e9, 2), flush=True)


if __name__ == "__main__":
    main()

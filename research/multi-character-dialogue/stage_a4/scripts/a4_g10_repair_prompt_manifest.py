#!/usr/bin/env python3
"""Write the final prompt manifest (text, SHA-256, token counts) before model execution."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import a4_g10_constrained as C  # noqa: E402
from g10_contexts import get_contexts_by_ids  # noqa: E402

DEFAULT_REPAIR_CONTEXT_IDS = [f"g10_h{i:03d}" for i in range(2, 14)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--experiment-id", default="A4-G10-REPAIR-001")
    ap.add_argument("--context-ids", default=",".join(DEFAULT_REPAIR_CONTEXT_IDS))
    ap.add_argument("--out", default=str(C.PROMPT_MANIFEST_PATH))
    ap.add_argument("--model-dir", default=str(C.DEFAULT_MODEL_DIR))
    args = ap.parse_args()
    ids = [x.strip() for x in args.context_ids.split(",") if x.strip()]
    contexts = get_contexts_by_ids(ids)
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(args.model_dir, local_files_only=True)
    manifest = C.build_prompt_manifest(tok, contexts, args.experiment_id)
    out = Path(args.out)
    C.write_json(out, manifest)
    sha = C.sha256_file(out)
    summary = {
        "manifest_path": str(out),
        "manifest_sha256": sha,
        "experiment_id": args.experiment_id,
        "contexts": [
            {
                "context_id": c["context_id"],
                "prompt_hash": c["prompt_hash"],
                "prompt_tokens": c["prompt_tokens"],
            }
            for c in manifest["contexts"]
        ],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

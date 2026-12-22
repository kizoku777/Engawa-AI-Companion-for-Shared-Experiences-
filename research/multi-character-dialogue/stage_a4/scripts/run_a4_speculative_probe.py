#!/usr/bin/env python3
"""Candidate probe for L4/A100-only speculative decoding options (EAGLE-3 / Suffix).

Policy: never run heavy speculative frameworks on T4. On T4 or non-L4/A100 GPUs
this script exits quickly with SKIPPED_POLICY and records candidate metadata.
On L4/A100 it checks installed inference frameworks and draft-head license
metadata (Apache-2.0 allowed; license-None heads are excluded from use).
No model weights are downloaded and no paid API is called by this probe.
"""
from __future__ import annotations
import argparse
import datetime
import importlib.util
import json
import urllib.request
from pathlib import Path


def now_iso():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


DRAFT_HEADS = [
    {"candidate": "EAGLE-3 Qwen3-8B (thoughtworks)", "repo": "thoughtworks/Qwen3-8B-Eagle3", "base_model": "Qwen/Qwen3-8B",
     "known_license": "apache-2.0", "eligible": True, "note": "Qwen3 EAGLE3 draft head via SGLang/vLLM; license verified apache-2.0 (HF API, 2026-12-23)."},
    {"candidate": "EAGLE-3 Qwen3-8B (RedHatAI speculator)", "repo": "RedHatAI/Qwen3-8B-speculator.eagle3", "base_model": "Qwen/Qwen3-8B",
     "known_license": "apache-2.0", "eligible": True, "note": "Qwen3-8B speculator; license verified apache-2.0 (HF API, 2026-12-23)."},
    {"candidate": "EAGLE-3 Qwen3-4B (AngelSlim)", "repo": "AngelSlim/Qwen3-4B_eagle3", "base_model": "Qwen/Qwen3-4B",
     "known_license": None, "eligible": False, "note": "License None on HF (2026-12-23): excluded from use under license-None policy until a licensed Qwen3-4B draft head exists."},
    {"candidate": "EAGLE-3 Qwen3-8B (AngelSlim)", "repo": "AngelSlim/Qwen3-8B_eagle3", "base_model": "Qwen/Qwen3-8B",
     "known_license": None, "eligible": False, "note": "License None on HF (2026-12-23): excluded from use."},
]


def gpu_name() -> str:
    try:
        import torch
        if torch.cuda.is_available():
            return torch.cuda.get_device_name(0)
    except Exception:
        pass
    return "NO_CUDA"


def pkg_state(name: str) -> dict:
    spec = importlib.util.find_spec(name)
    if spec is None:
        return {"installed": False, "version": None}
    ver = None
    try:
        mod = __import__(name)
        ver = getattr(mod, "__version__", "unknown")
    except Exception as e:
        ver = f"import_error:{type(e).__name__}"
    return {"installed": True, "version": ver}


def live_hf_license(repo: str):
    try:
        req = urllib.request.Request("https://huggingface.co/api/models/" + repo, headers={"User-Agent": "engawa-research"})
        data = json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
        lic = (data.get("cardData") or {}).get("license")
        return {"reachable": True, "license": lic, "private": data.get("private"), "gated": data.get("gated")}
    except Exception as e:
        return {"reachable": False, "error": f"{type(e).__name__}:{e}"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--probe-hf", action="store_true", help="live-check HF model license metadata (small network calls)")
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    gpu = gpu_name()
    gpu_u = gpu.upper()
    policy_ok = ("L4" in gpu_u) or ("A100" in gpu_u)
    result = {
        "schema": "engawa-a4-speculative-probe-v1",
        "checked_at_jst": now_iso(),
        "gpu": gpu,
        "allowed_gpu_policy": "L4/A100 only; never run heavy speculative frameworks on T4",
        "policy_ok": policy_ok,
        "status": "PROBE_ONLY" if policy_ok else ("SKIPPED_T4_POLICY" if "T4" in gpu_u else "SKIPPED_GPU_NOT_L4_A100"),
        "frameworks": {"vllm": pkg_state("vllm"), "sglang": pkg_state("sglang")},
        "candidates": [],
        "suffix_candidate": {
            "name": "Suffix Speculation / SuffixDecoding (draft-free)",
            "paper": "arXiv:2411.04975 (NeurIPS 2025 Spotlight; paper CC BY 4.0)",
            "reference_code": "snowflakedb/ArcticInference (Apache-2.0)",
            "vllm_support": "vLLM native speculative_config method='suffix' (Apache-2.0); requires vllm runtime",
            "eligible": True,
            "targets": ["Qwen/Qwen3-4B", "Qwen/Qwen3-8B"],
            "note": "Training-free, output-quality preserving by verification; expected benefit is workload-dependent (stronger on repetitive/agentic outputs than short varied dialogue).",
        },
        "note": "This script only registers/probes prerequisites on the owned GPU; actual EAGLE-3/Suffix benchmarks require an owned L4/A100 and must compare 4B/8B quality and full-generation P50/P95 against the non-speculative baseline.",
    }
    for c in DRAFT_HEADS:
        rec = dict(c)
        if args.probe_hf:
            live = live_hf_license(c["repo"])
            rec["live_hf"] = live
            if live.get("reachable"):
                live_lic = (live.get("license") or "").lower() if isinstance(live.get("license"), str) else None
                rec["license_now"] = live.get("license")
                if live_lic in ("apache-2.0", "mit", "bsd-3-clause", "cc-by-4.0"):
                    rec["eligible"] = True
                else:
                    rec["eligible"] = False
                    rec["note"] = f"Live license={live.get('license')!r} not allowlisted -> excluded from use."
        result["candidates"].append(rec)
    (out_dir / "speculative_probe.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A4_SPECULATIVE_PROBE " + json.dumps({"status": result["status"], "gpu": gpu, "frameworks": result["frameworks"],
                                                 "eligible_heads": [c["repo"] for c in result["candidates"] if c.get("eligible")]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

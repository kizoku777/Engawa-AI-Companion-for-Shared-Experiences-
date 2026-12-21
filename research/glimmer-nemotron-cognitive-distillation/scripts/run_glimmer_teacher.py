#!/usr/bin/env python3
"""Run Muse Glimmer 1.5 30B teacher through a local llama.cpp server (OpenAI-compatible).

No paid API is used.  The script only talks to the localhost Colab VM endpoint.

Example (screen pilot, test split, 79 items):
  python scripts/run_glimmer_teacher.py --kind screen --split test \\
      --endpoint http://127.0.0.1:8080/v1 --output results/glimmer/screen_predictions.jsonl \\
      --stage2-shots-dir /content/gl_assets/sweb2_shots

Example (video pilot core):
  python scripts/run_glimmer_teacher.py --kind video --pilot-core \\
      --endpoint http://127.0.0.1:8080/v1 --output results/glimmer/video_core_predictions.jsonl \\
      --assets-dir /content/gl_assets
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

import requests
from PIL import Image

RESEARCH_DIR = Path(__file__).resolve().parents[1]
PILOT = RESEARCH_DIR / "data" / "pilot"
PROMPT_VERSION = "gl-screen-v1+video-v1"

SCREEN_SYSTEM = """You are Engawa's screen-understanding research teacher.
You receive one smartphone screenshot and, unless vision_only mode is used, ordered visible UI text lines captured by the device's accessibility/OCR proxy.
Use ONLY information visible in the screenshot or supplied lines. Never invent off-screen content.
Return exactly one JSON object, no markdown, with keys:
{"category": "sns|youtube|web|other", "source": string or null, "title": string or null, "important_points": [up to 4 short faithful strings in visible language], "uncertain": boolean}
Rules:
- category: "sns" for X/Twitter/Mastodon-style social posts; "youtube" for YouTube watch/shorts pages; "web" for articles/Wikipedia/news/docs; "other" for unknown site or other app.
- source: visible account handle (@name), channel name, or site/article attribution; null if not visible.
- title: single visible article/video/headline title; null if not visible.
- important_points: 2 to 3 very concise verbatim/near-verbatim visible points (target <=30 Japanese chars or <=12 English words each), preserving names, numbers, claims, and key entities; no commentary, speculation, or repeated boilerplate.
- uncertain: true if visible evidence is insufficient or the screen cannot be grounded; false otherwise.
Keep the entire JSON compact and complete; always close the JSON object.
"""

VIDEO_SYSTEM = """You are Engawa's temporal video-understanding research teacher.
You receive ordered keyframe images and timestamped subtitle segments, all restricted to t <= cutoff. No future frames or future subtitles are provided.
Never invent events after cutoff. For unanswerable-future/unanswerable-absent questions or when the requested information is absent/private/not shown, abstain.
Return exactly one JSON object, no markdown, with keys:
{"abstain": boolean, "answer": string, "evidence_ids": [string], "confidence": number 0..1, "reason_code": string}
Rules:
- abstain=true and answer="" when the question asks for information after cutoff, absent from the provided context, private, or not grounded.
- answer: concise answer grounded in the provided subtitles/frames. For odd_one_out, answer is the chosen option text; for visual_frame, describe only what is visible in the supplied frame(s).
- evidence_ids: subtitle segment ids and/or option ids that support the answer (empty if abstain).
- reason_code: short snake_case label (e.g. grounded_segment, visual_frame, odd_one_out_option, unanswerable_future, unanswerable_absent, insufficient_evidence).
"""


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def default_assets_dir() -> Path:
    env = os.environ.get("GLIMMER_ASSETS_DIR")
    if env:
        return Path(env)
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA", "")
        if base:
            return Path(base) / "Temp" / "opencode" / "gl_assets"
    return Path("/content/gl_assets")


def image_to_data_url(path: Path, max_side: int) -> tuple[str, int, int]:
    im = Image.open(path).convert("RGB")
    w, h = im.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=82, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}", im.size[0], im.size[1]


def find_image(item: dict, args, kind: str) -> Path:
    if kind == "screen":
        key = item["image_key"]
        candidates = []
        if args.stage2_shots_dir:
            candidates.append(Path(args.stage2_shots_dir) / key)
        if args.assets_dir:
            candidates.append(Path(args.assets_dir) / "sweb2_shots" / key)
        if args.stage2_allowed_dir:
            candidates.append(Path(args.stage2_allowed_dir) / key)
        # repo frozen allowed fixtures (only 57 Wikipedia screenshots)
        candidates.append(RESEARCH_DIR / "inputs" / "prior" / "stage2" / "fixtures" / "real_screens_allowed" / key)
        if item.get("image_hint"):
            candidates.append(Path(item["image_hint"]))
        for c in candidates:
            if c.exists():
                return c
        raise FileNotFoundError(f"screen image not found for {item['item_id']}: tried {[str(c) for c in candidates[:3]]}")
    # video frame keys are relative to frames root
    root = Path(args.assets_dir) if args.assets_dir else default_assets_dir()
    keys = item.get("frame_keys") or []
    if not keys:
        raise FileNotFoundError(f"no frame_keys for {item['item_id']}")
    # caller resolves all frames; return first as sentinel
    p = root / "frames_1fps" / keys[0]
    if not p.exists():
        raise FileNotFoundError(f"video frame not found: {p}")
    return p


def resolve_frame_paths(item: dict, args) -> list[Path]:
    root = Path(args.assets_dir) if args.assets_dir else default_assets_dir()
    out = []
    for k in item.get("frame_keys") or []:
        p = root / "frames_1fps" / k
        if not p.exists():
            raise FileNotFoundError(f"video frame not found: {p}")
        out.append(p)
    return out


def build_video_prompt(item: dict) -> tuple[str, list[tuple[str, dict]]]:
    lines = []
    lines.append(f"VIDEO_TITLE: {item.get('video_title')}")
    lines.append(f"QUERY_TIMESTAMP_S: {item.get('timestamp')}")
    lines.append(f"CUTOFF_S: {item.get('cutoff')}")
    lines.append(f"SUBTASK: {item.get('subtask')}")
    lines.append("")
    lines.append("VISIBLE_SUBTITLE_SEGMENTS (t <= cutoff, ordered):")
    for s in item.get("transcript_segments") or []:
        lines.append(f"[{s['seg_id']}] {s['start']:.2f}-{s['end']:.2f}: {s['text']}")
    if item.get("options"):
        lines.append("")
        lines.append("OPTIONS (candidate segments):")
        for o in item["options"]:
            lines.append(f"[{o.get('id')}] {o.get('text')}")
    lines.append("")
    lines.append(f"QUESTION: {item['query']}")
    lines.append("")
    lines.append("KEYFRAMES (ordered, timestamps <= cutoff):")
    context_text = "\n".join(lines)
    parts: list[tuple[str, dict]] = [("text", {"type": "text", "text": context_text})]
    secs = item.get("frame_seconds") or []
    keys = item.get("frame_keys") or []
    for sec, k in zip(secs, keys):
        parts.append(("text", {"type": "text", "text": f"Frame at t={sec}s (key {k}):"}))
        parts.append(("image", {"key": k}))
    parts.append(("text", {"type": "text", "text": "Return only the strict JSON object."}))
    return context_text, parts


def build_screen_prompt(item: dict, args) -> tuple[str, list[tuple[str, dict]]]:
    parts: list[tuple[str, dict]] = []
    parts.append(("image", {"key": item["image_key"]}))
    txt_lines = []
    if args.prompt_mode != "vision_only":
        txt_lines.append("VISIBLE_LINES (ordered accessibility/OCR proxy, may contain noise):")
        for i, ln in enumerate(item.get("visible_lines") or []):
            txt_lines.append(f"{i + 1}. {ln}")
    if args.prompt_mode == "vision_only":
        txt_lines.append("VISIBLE_LINES omitted (vision_only ablation mode). Use only the screenshot image.")
    txt_lines.append("Return only the strict JSON object.")
    parts.append(("text", {"type": "text", "text": "\n".join(txt_lines)}))
    return "\n".join(txt_lines), parts


def strip_code_fence(s: str) -> str:
    s = (s or "").strip()
    s = re.sub(r"^```(?:json)?\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    return s.strip()


def parse_json_object(raw: str) -> tuple[dict | None, bool]:
    s = strip_code_fence(raw)
    # Strip common reasoning tags if present
    s = re.sub(r"<think>.*?</think>", "", s, flags=re.S).strip()
    try:
        return json.loads(s), False
    except Exception:
        pass
    # find candidate JSON objects; prefer last balanced object
    cands = []
    for m in re.finditer(r"\{", s):
        start = m.start()
        depth = 0
        in_str = False
        esc = False
        for j in range(start, len(s)):
            ch = s[j]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        cands.append(s[start:j + 1])
                        break
    for cand in reversed(cands):
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj, False
        except Exception:
            continue
    return None, True


def post_chat(endpoint: str, payload: dict, timeout: int) -> dict:
    url = endpoint.rstrip("/") + "/chat/completions"
    r = requests.post(url, json=payload, timeout=timeout)
    if r.status_code == 400 and "chat_template_kwargs" in payload:
        p2 = dict(payload)
        p2.pop("chat_template_kwargs", None)
        if p2.get("reasoning_effort"):
            p2["reasoning_effort"] = p2.pop("reasoning_effort")
        r = requests.post(url, json=p2, timeout=timeout)
        if r.status_code == 400:
            p3 = dict(p2)
            p3.pop("reasoning_effort", None)
            r = requests.post(url, json=p3, timeout=timeout)
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:1000]}")
    return r.json()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=["screen", "video"], required=True)
    ap.add_argument("--inputs", default=None)
    ap.add_argument("--output", required=True)
    ap.add_argument("--endpoint", default="http://127.0.0.1:8080/v1")
    ap.add_argument("--model", default="glimmer")
    ap.add_argument("--split", default=None, help="filter split (screen: train/calib/test; video always test)")
    ap.add_argument("--pilot-core", action="store_true", help="video: use pre-registered pilot core IDs")
    ap.add_argument("--ids-file", default=None, help="text file or JSON manifest key path? one item_id per line")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--prompt-mode", choices=["full", "vision_only"], default="full")
    ap.add_argument("--max-image-side", type=int, default=448)
    ap.add_argument("--max-tokens", type=int, default=340)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--reasoning-effort", default="low", choices=["none", "low", "medium", "high", "xhigh"])
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--assets-dir", default=None)
    ap.add_argument("--stage2-shots-dir", default=None)
    ap.add_argument("--stage2-allowed-dir", default=str(RESEARCH_DIR / "inputs" / "prior" / "stage2" / "fixtures" / "real_screens_allowed"))
    args = ap.parse_args()
    if not args.assets_dir:
        args.assets_dir = str(default_assets_dir())

    inputs_path = Path(args.inputs) if args.inputs else PILOT / (f"glimmer_{args.kind}_inputs.jsonl")
    items = load_jsonl(inputs_path)
    # Filters
    if args.split:
        items = [x for x in items if x.get("split") == args.split]
    if args.kind == "video" and args.pilot_core:
        man = json.loads((PILOT / "PILOT_MANIFEST.json").read_text(encoding="utf-8"))
        core = set(man["video"]["pilot_core_ids"])
        items = [x for x in items if x["item_id"] in core]
    if args.ids_file:
        raw = Path(args.ids_file).read_text(encoding="utf-8")
        ids = set()
        for line in raw.splitlines():
            line = line.strip().strip(",").strip('"')
            if line and not line.startswith(("{", "[", "#")):
                ids.add(line)
        if ids:
            items = [x for x in items if x["item_id"] in ids]
    if args.limit and args.limit > 0:
        items = items[: args.limit]

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out_path.exists() and not args.overwrite:
        for r in load_jsonl(out_path):
            if r.get("parsed") is not None:
                done.add(r["item_id"])
    print(f"kind={args.kind} items={len(items)} already_done={len(done)} prompt_mode={args.prompt_mode}", flush=True)

    meta_path = out_path.with_name(out_path.stem + "_meta.json")
    meta = {
        "schema": "engawa_glimmer_teacher_run_v1",
        "kind": args.kind,
        "teacher_model": "meta-models/Muse-Glimmer-1.5-30B (teacher; weights not committed)",
        "teacher_revision": "4bc2b4050e6e7ea0d989131dbe55d7eb5b1a72aa",
        "runtime": "llama.cpp localhost OpenAI-compatible server (GGUF INT4 Q4_K or configured server)",
        "endpoint": args.endpoint,
        "prompt_version": PROMPT_VERSION,
        "prompt_mode": args.prompt_mode,
        "max_image_side": args.max_image_side,
        "max_tokens": args.max_tokens,
        "temperature": args.temperature,
        "seed": args.seed,
        "reasoning_effort": args.reasoning_effort,
        "inputs_path": str(inputs_path),
        "inputs_sha256": hashlib.sha256(inputs_path.read_bytes()).hexdigest(),
        "n_selected": len(items),
        "started_unix": time.time(),
        "items": [],
    }

    with open(out_path, "a", encoding="utf-8") as fout:
        for idx, item in enumerate(items):
            iid = item["item_id"]
            if iid in done:
                continue
            t0 = time.time()
            error = None
            parsed = None
            raw_content = ""
            usage = None
            images_used = []
            try:
                if args.kind == "screen":
                    text_part, parts = build_screen_prompt(item, args)
                    img_path = find_image(item, args, "screen")
                    durl, iw, ih = image_to_data_url(img_path, args.max_image_side)
                    images_used = [{"key": item["image_key"], "path": str(img_path), "resized": [iw, ih], "sha256": sha256_file(img_path)}]
                    content_parts = []
                    for typ, p in parts:
                        if typ == "image":
                            content_parts.append({"type": "image_url", "image_url": {"url": durl}})
                        else:
                            content_parts.append(p)
                    system = SCREEN_SYSTEM
                else:
                    text_part, parts = build_video_prompt(item)
                    paths = resolve_frame_paths(item, args)
                    content_parts = []
                    img_iter = iter(paths)
                    for typ, p in parts:
                        if typ == "image":
                            fp = next(img_iter)
                            durl, iw, ih = image_to_data_url(fp, args.max_image_side)
                            images_used.append({"key": p["key"], "path": str(fp), "resized": [iw, ih], "sha256": sha256_file(fp)})
                            content_parts.append({"type": "image_url", "image_url": {"url": durl}})
                        else:
                            content_parts.append(p)
                    system = VIDEO_SYSTEM
                payload = {
                    "model": args.model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": content_parts},
                    ],
                    "max_tokens": args.max_tokens,
                    "temperature": args.temperature,
                    "top_p": 0.95,
                    "top_k": 64,
                    "seed": args.seed,
                    "stream": False,
                }
                if args.reasoning_effort != "none":
                    payload["chat_template_kwargs"] = {"reasoning_effort": args.reasoning_effort}
                    payload["reasoning_effort"] = args.reasoning_effort
                resp = post_chat(args.endpoint, payload, args.timeout)
                choice = (resp.get("choices") or [{}])[0]
                msg = choice.get("message") or {}
                raw_content = msg.get("content") or ""
                usage = resp.get("usage")
                if not raw_content and msg.get("reasoning_content"):
                    raw_content = msg.get("reasoning_content") or ""
                parsed, parse_error = parse_json_object(raw_content)
                if parse_error:
                    error = "parse_error"
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
            elapsed = time.time() - t0
            rec = {
                "item_id": iid,
                "kind": args.kind,
                "task": item.get("task"),
                "subtask": item.get("subtask"),
                "split": item.get("split"),
                "prompt_mode": args.prompt_mode,
                "parsed": parsed,
                "raw_content": raw_content,
                "error": error,
                "elapsed_s": elapsed,
                "usage": usage,
                "images": images_used,
            }
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fout.flush()
            meta["items"].append({"item_id": iid, "error": error, "elapsed_s": elapsed, "parsed": parsed is not None})
            print(f"[{idx + 1}/{len(items)}] {iid} elapsed={elapsed:.2f}s err={error} parsed={parsed is not None}", flush=True)

    meta["finished_unix"] = time.time()
    errs = Counter(1 for x in meta["items"] if x["error"])
    lat = sorted(x["elapsed_s"] for x in meta["items"] if not x["error"])
    meta["summary"] = {
        "n_processed": len(meta["items"]),
        "n_errors": sum(1 for x in meta["items"] if x["error"]),
        "n_parsed": sum(1 for x in meta["items"] if x["parsed"]),
        "elapsed_s_total": round(sum(x["elapsed_s"] for x in meta["items"]), 3),
        "elapsed_s_mean": round(sum(lat) / len(lat), 3) if lat else None,
        "elapsed_s_p50": lat[len(lat) // 2] if lat else None,
        "elapsed_s_p95": lat[min(len(lat) - 1, int(0.95 * (len(lat) - 1)))] if lat else None,
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(meta["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

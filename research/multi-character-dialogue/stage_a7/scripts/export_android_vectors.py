#!/usr/bin/env python3
"""Export actual DeepSeek A7 outputs as Android parser parity vectors (base64 TSV)."""
from __future__ import annotations
import argparse
import base64
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import evaluate_a7 as EV
import prompts_a7 as P


def b64(s: str) -> str:
    return base64.b64encode((s or "").encode("utf-8")).decode("ascii")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", nargs="+", default=[str(ROOT / "data" / "deepseek_raw.jsonl"), str(ROOT / "data" / "deepseek_extension.jsonl")])
    ap.add_argument("--scenarios", default=str(ROOT / "data" / "scenarios_a7.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "data" / "android_parser_vectors.tsv"))
    args = ap.parse_args()
    scs = EV.load_scenarios(Path(args.scenarios))
    latest, dups = EV.load_latest_rows(args.raw)
    rows = []
    for (sid, method), r in sorted(latest.items()):
        sc = scs.get(sid)
        if not sc:
            continue
        text = r.get("assistant_text") or ""
        parsed = P.parse_output(text, sc["mode"])
        # canonical strict semantics: stored timed_out rows are never strict-valid for display
        expected_strict = bool(parsed.get("strict_parse")) and not bool(r.get("timed_out"))
        lines = parsed.get("lines", []) if (parsed.get("strict_parse") and not r.get("timed_out")) else []
        rows.append((f"{sid}|{method}", sc["mode"], text, expected_strict, lines))
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        for vid, mode, text, ok, lines in rows:
            f.write("\t".join([vid, mode, b64(text), "1" if ok else "0", b64(json.dumps(lines, ensure_ascii=False))]) + "\n")
    print(f"ANDROID_VECTORS_WRITTEN rows={len(rows)} out={out} strict={sum(1 for r in rows if r[3])}")


if __name__ == "__main__":
    main()

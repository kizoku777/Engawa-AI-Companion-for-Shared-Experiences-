#!/usr/bin/env python3
"""A4-E2-QUAL-03: route speed-candidate frozen outputs into the existing blind human-eval UI
and build the 48-item speed-candidate blind sheet + independent non-DeepSeek judge protocol.

No ratings are invented; status remains UNVALIDATED (0 raters, 0 judge calls).
Does not generate new dialogue or call any model/API.
"""
from __future__ import annotations
import base64
import csv
import datetime
import hashlib
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data"
OUT = ROOT / "HUMAN_BLIND_EVALUATION"
SPEED_DIR = OUT / "SPEED_CANDIDATES"
A4OUT = ROOT / "results" / "a4_e2"
sys.path.insert(0, str(HERE))
import a72_core as C
import prompts_a72 as P

FMT_METHOD = {"json_full": "FMT_json_full", "json_compact": "FMT_json_compact", "ndjson": "FMT_ndjson",
              "pipe": "FMT_pipe", "quote": "FMT_quote", "stream_end": "FMT_stream_end"}
FAMILY = {"json_full": "json_full", "json_compact": "json_min", "ndjson": "ndjson", "pipe": "custom",
          "quote": "quote", "stream_end": "stream_end"}
FAST_FAMILIES = ["pipe", "ndjson", "json_compact"]


def delay_before(text, first=False):
    if first:
        return 250
    return max(150, min(600, 120 + 12 * len(text)))


def format_candidate(lines):
    return [{"speaker": ln["speaker"], "text": ln["text"], "delay_ms": delay_before(ln["text"], first=(i == 0))}
            for i, ln in enumerate(lines[:4])]


def main():
    SPEED_DIR.mkdir(parents=True, exist_ok=True)
    A4OUT.mkdir(parents=True, exist_ok=True)
    scs = C.load_scenarios(str(DATA / "scenarios_a72_format.jsonl"))
    rows = C.load_jsonl(DATA / "deepseek_formats.jsonl")
    parsed = {}
    for r in rows:
        sid = r["scenario_id"]
        sc = scs[sid]
        fmt = r["format"]
        p = P.parse_output(r.get("assistant_text") or "", sc["mode"], fmt)
        strict = bool(p.get("strict_parse")) and not bool(r.get("timed_out"))
        parsed[(sid, fmt)] = {
            "row": r, "sc": sc, "fmt": fmt, "strict": strict,
            "lines": p.get("lines", []) if strict else [], "parse_error": p.get("error"),
            "tokens": r.get("tokens") or {}, "method": r.get("method"),
        }
    scenes = sorted(scs.keys())

    # ---------- 1) extend existing blind UI pairs with speed-candidate strict comparisons ----------
    pairs_path = OUT / "pairs.json"
    key_path = OUT / "blind_key.json"
    pairs_blob = json.loads(pairs_path.read_text(encoding="utf-8"))
    key = json.loads(key_path.read_text(encoding="utf-8"))
    # idempotent: drop previously added speed pairs
    base_pairs = [p for p in pairs_blob["pairs"] if not p.get("speed_candidate")]
    base_key = {pid: v for pid, v in key.items() if not v.get("speed_candidate")}
    rng = random.Random(720031)
    new_pairs = []
    next_idx = len(base_pairs)
    for sid in scenes:
        if not parsed[(sid, "json_full")]["strict"]:
            continue
        for fast in FAST_FAMILIES:
            if not parsed[(sid, fast)]["strict"]:
                continue
            sc = scs[sid]
            a_fmt, b_fmt = (fast, "json_full") if rng.random() < 0.5 else ("json_full", fast)
            pair_id = f"p{next_idx:03d}"
            next_idx += 1
            cid_a = "c_" + base64.urlsafe_b64encode(hashlib.sha256(f"{pair_id}|A|{sid}|{a_fmt}".encode()).digest()).decode()[:10].rstrip("=")
            cid_b = "c_" + base64.urlsafe_b64encode(hashlib.sha256(f"{pair_id}|B|{sid}|{b_fmt}".encode()).digest()).decode()[:10].rstrip("=")
            base_key[pair_id] = {
                "mode": sc["mode"], "genre": sc["genre"], "scenario_id": sid,
                "candidate_A": {"anonymous_id": cid_a, "format": a_fmt, "format_family": FAMILY[a_fmt],
                                "method": FMT_METHOD[a_fmt], "source": "A7.2_FORMAT_SPEED_CANDIDATE"},
                "candidate_B": {"anonymous_id": cid_b, "format": b_fmt, "format_family": FAMILY[b_fmt],
                                "method": FMT_METHOD[b_fmt], "source": "A7.2_FORMAT_SPEED_CANDIDATE"},
                "speed_candidate": True,
            }
            new_pairs.append({
                "pair_id": pair_id, "mode": sc["mode"],
                "mode_label": "1人モード" if sc["mode"] == "single" else "2人モード",
                "genre": sc["genre"], "setting": sc.get("setting"),
                "observation": sc.get("screen", {}).get("observation"), "hud": sc.get("screen", {}).get("hud"),
                "recent_change": sc.get("screen", {}).get("recent_change"),
                "prior_context": sc.get("screen", {}).get("prior_context"),
                "persona_a": sc.get("persona_a"), "persona_b": sc.get("persona_b") or None,
                "relationship": sc.get("relationship"), "history": sc.get("history") or [],
                "memories": [{"kind": m.get("kind"), "text": m.get("text")} for m in (sc.get("memories") or [])][:2],
                "user_utterance": sc.get("user_utterance"),
                "candidates": {"A": format_candidate(parsed[(sid, a_fmt)]["lines"]),
                               "B": format_candidate(parsed[(sid, b_fmt)]["lines"])},
                "anonymous_candidate_ids": {"A": cid_a, "B": cid_b},
                "speed_candidate": True,
            })
    all_pairs = base_pairs + new_pairs
    pairs_blob["pairs"] = all_pairs
    pairs_blob["generated_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    pairs_path.write_text(json.dumps(pairs_blob, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "pairs.js").write_text("window.A72_BLIND_PAIRS = " + json.dumps(pairs_blob, ensure_ascii=False) + ";\n", encoding="utf-8")
    key_path.write_text(json.dumps(base_key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest_path = ROOT / "results" / "human_eval_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    manifest["pairs_total"] = len(all_pairs)
    manifest["single_pairs"] = sum(1 for p in all_pairs if p["mode"] == "single")
    manifest["duo_pairs"] = sum(1 for p in all_pairs if p["mode"] == "duo")
    manifest["base_pairs"] = len(base_pairs)
    manifest["speed_candidate_pairs_added"] = len(new_pairs)
    from collections import Counter
    md = Counter()
    for v in base_key.values():
        if isinstance(v.get("candidate_A"), dict) and "method" in v["candidate_A"]:
            md[v["candidate_A"]["method"]] += 1
        if isinstance(v.get("candidate_B"), dict) and "method" in v["candidate_B"]:
            md[v["candidate_B"]["method"]] += 1
    manifest["method_distribution_in_key_only"] = dict(md.most_common())
    manifest["speed_candidate_note"] = "Speed-candidate format pairs appended from frozen A7.2 format outputs (strict only). Ratings remain 0."
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---------- 2) 48-item speed-candidate blind sheet (all 48 frozen format rows) ----------
    items = []
    for r in rows:
        sid = r["scenario_id"]
        fmt = r["format"]
        rec = parsed[(sid, fmt)]
        sc = rec["sc"]
        items.append((sid, fmt, rec, sc))
    rng2 = random.Random(480048)
    rng2.shuffle(items)
    sheet_path = SPEED_DIR / "speed_candidates_sheet_48.csv"
    cols = ["item_id", "mode", "genre", "setting", "screen_observation", "recent_change", "user_utterance",
            "personas", "dialogue_text", "strict_displayable", "natural_20", "banter_or_single_25", "tempo_20",
            "screen_fit_15", "persona_10", "relationship_memory_10", "total_100", "comments", "rater_id", "confidence_1to5"]
    key48 = {}
    with sheet_path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for i, (sid, fmt, rec, sc) in enumerate(items):
            iid = f"SPD48-{i:03d}"
            personas = sc.get("persona_a") or ""
            if sc.get("persona_b"):
                personas += " / " + sc.get("persona_b")
            if rec["strict"]:
                dialogue = "\n".join(f"{ln['speaker']}: {ln['text']}" for ln in rec["lines"])
            else:
                dialogue = "（解析失敗・表示可能な発言なし）"
            key48[iid] = {"scenario_id": sid, "mode": sc["mode"], "genre": sc["genre"],
                          "format": fmt, "format_family": FAMILY[fmt], "method": rec["method"],
                          "strict_parse": rec["strict"], "parse_error": rec["parse_error"],
                          "tokens_output": rec["tokens"].get("output"), "tokens_reasoning": rec["tokens"].get("reasoning")}
            w.writerow([iid, sc["mode"], sc["genre"], sc.get("setting"), sc.get("screen", {}).get("observation"),
                        sc.get("screen", {}).get("recent_change"), sc.get("user_utterance") or "", personas,
                        dialogue, "", "", "", "", "", "", "", "", "", "", ""])
    (SPEED_DIR / "blind_key_48.json").write_text(json.dumps(key48, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---------- 3) independent non-DeepSeek judge protocol / routing documentation ----------
    protocol = """# A4-E2-QUAL-03 — Speed-candidate blind quality gate (UNVALIDATED)

Status: **UNVALIDATED / NOT RATED** (`raters=0`, `judge_calls=0`). No fast method is acceptable until quality is rated.

## Why
G18 wire-time optimization changes output format (json_min / ndjson / custom pipe) and output caps.
Faster client parsing/streaming and lower token counts do not establish naturalness, interest, screen grounding,
persona consistency or user-reply quality. This gate routes frozen A7.2 speed-candidate outputs into the existing
human blind evaluation UI and defines an independent non-DeepSeek judge protocol.

## Artifacts
- Existing UI: `HUMAN_BLIND_EVALUATION/index.html` (extended with strict speed-candidate pairs; anonymous ids only).
- 48-item blind sheet: `HUMAN_BLIND_EVALUATION/SPEED_CANDIDATES/speed_candidates_sheet_48.csv`
  (all 48 frozen format rows = 8 scenes x 6 formats, shuffled; scoring columns blank).
- Blind key (do not show raters): `HUMAN_BLIND_EVALUATION/SPEED_CANDIDATES/blind_key_48.json`.
- Routing manifest: `results/a4_e2/A4_E2_QUAL_03.json`.

## Human rating rubric (0-100, same as existing blind UI)
- naturalness_20, banter_or_single_25, tempo_20, screen_fit_15, persona_10, relationship_memory_10.
- Record rater_id, confidence_1to5, comments. Failed/empty output rows are scored as non-displayable (0) and kept,
  not silently removed.

## Independent non-DeepSeek judge protocol (not executed)
- Judge must be independent of DeepSeek (e.g. Antigravity Neon or another approved non-DeepSeek model); it must not be
  the generator family and must not use the frozen A7.2 rule evaluator as a substitute.
- Input: blind item_id + scene context + dialogue text only (no format/method/token/speed metadata).
- Output: per-item rubric 0-100 + failure flag (timeout/unresponded/filler-only/hit-cap/truncation/meta-leak) +
  short rationale. Randomize item order per judge; run at least 2 independent judges if available.
- Aggregate only after both human sheet and judge outputs are collected; report human-judge agreement and keep
  human and LLM-judge results in separate sections. Do not convert rule scores or mock latency into quality ratings.
- Current availability: human raters 0; independent non-DeepSeek judge unavailable in this cycle; status UNVALIDATED.
"""
    (SPEED_DIR / "JUDGE_PROTOCOL.md").write_text(protocol, encoding="utf-8")
    routing = """# A4-E2-QUAL-03 Routing Summary

- Existing blind UI pairs: {base} base + {added} speed-candidate pairs = {total} total (anonymous candidate ids; method/format only in blind_key).
- 48-item speed-candidate sheet: `HUMAN_BLIND_EVALUATION/SPEED_CANDIDATES/speed_candidates_sheet_48.csv` (blank scores).
- Independent non-DeepSeek judge protocol: `HUMAN_BLIND_EVALUATION/SPEED_CANDIDATES/JUDGE_PROTOCOL.md`.
- Status: **UNVALIDATED** (human raters 0, judge calls 0). No fast method marked acceptable.
""".format(base=len(base_pairs), added=len(new_pairs), total=len(all_pairs))
    (ROOT / "A4_E2_QUAL_03_ROUTING.md").write_text(routing, encoding="utf-8")
    qual = {
        "schema": "engawa-a4-e2-qual-03-v1",
        "experiment": "A4-E2-QUAL-03",
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "status": "UNVALIDATED_NO_RATERS_NO_JUDGE",
        "evidence_label": "HUMAN_AND_INDEPENDENT_JUDGE_GATE_NOT_YET_RATED",
        "human_eval_ui": {"path": "HUMAN_BLIND_EVALUATION/index.html",
                          "base_pairs": len(base_pairs), "speed_candidate_pairs_added": len(new_pairs),
                          "pairs_total": len(all_pairs),
                          "speed_pairs": [{"pair_id": p["pair_id"], "scenario_id": k["scenario_id"],
                                           "candidate_A_format": k["candidate_A"]["format"],
                                           "candidate_B_format": k["candidate_B"]["format"]}
                                          for p in new_pairs for k in [base_key[p["pair_id"]]]]},
        "speed_48_sheet": {"path": "HUMAN_BLIND_EVALUATION/SPEED_CANDIDATES/speed_candidates_sheet_48.csv",
                           "items": len(items),
                           "strict_displayable": sum(1 for _, _, rec, _ in items if rec["strict"]),
                           "failed_outputs_included": sum(1 for _, _, rec, _ in items if not rec["strict"])},
        "ratings": {"human_raters": 0, "human_scores": 0, "judge_calls": 0, "judge_models_used": []},
        "routing": "HUMAN_BLIND_EVALUATION/SPEED_CANDIDATES/JUDGE_PROTOCOL.md",
        "acceptability_claim": False,
        "note": "A fast method is NOT marked acceptable until blind human evaluation and independent non-DeepSeek judge are completed.",
    }
    (A4OUT / "A4_E2_QUAL_03.json").write_text(json.dumps(qual, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A4_E2_QUAL_03", json.dumps({"base_pairs": len(base_pairs), "speed_pairs_added": len(new_pairs),
                                       "pairs_total": len(all_pairs), "sheet48_items": len(items),
                                       "strict_displayable": qual["speed_48_sheet"]["strict_displayable"],
                                       "raters": 0, "judge_calls": 0}, ensure_ascii=False))


if __name__ == "__main__":
    main()

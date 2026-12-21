#!/usr/bin/env python3
"""A2-2 dataset preparation: validate, deduplicate (exact + near-dupe), group-disjoint
train/dev/test split, leakage checks, and stats. Stage A files are never modified.

Usage: python prepare_dataset.py --input data/teacher_gen.jsonl --out-dir data/a2_dataset
"""
from __future__ import annotations
import argparse, hashlib, json, re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # stage_a2
A2 = ROOT.parent


def norm_text(s: str) -> str:
    s = s.translate(str.maketrans("０１２３４５６７８９ＡＢＣ", "0123456789ABC"))
    s = re.sub(r"[\s\u3000]+", "", s)
    return s.strip()


def dialog_text(parsed) -> str:
    return "\n".join(f"{sp}: {tx.strip()}" for sp, tx in parsed)


def minhash_sig(text: str, n=5, k=48) -> tuple[int, ...]:
    t = norm_text(text)
    grams = [t[i:i + n] for i in range(max(0, len(t) - n + 1))] or [t]
    vals = [int.from_bytes(hashlib.blake2b(g.encode("utf-8"), digest_size=8).digest(), "big") for g in grams]
    sig = []
    for i in range(k):
        m = min(((v * (2 * i + 1) + i * 1315423911) & ((1 << 64) - 1)) for v in vals)
        sig.append(m)
    return tuple(sig)


def near_dupe_key(sig, bands=12):
    per = len(sig) // bands
    return [(i, sig[i * per:(i + 1) * per]) for i in range(bands)]


def split_for_group(group_key: str) -> str:
    h = int(hashlib.sha256(("a2split:" + group_key).encode()).hexdigest()[:8], 16) % 100
    if h < 80: return "train"
    if h < 90: return "dev"
    return "test"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--max-jaccard", type=float, default=0.82)
    args = ap.parse_args()
    out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
    rows = []
    for line in open(args.input, encoding="utf-8"):
        if not line.strip(): continue
        try: rows.append(json.loads(line))
        except Exception: pass
    stats = {"raw_records": len(rows)}
    valid = [r for r in rows if r.get("parse_ok") and r.get("parsed") and 2 <= len(r["parsed"]) <= 12]
    stats["parse_ok_records"] = len(valid)
    stats["parse_ok_rate"] = round(len(valid) / max(1, len(rows)), 4)
    stats["condition_raw"] = Counter(r.get("condition") for r in rows)
    stats["bad_style_parse_ok"] = Counter(r.get("bad_style") for r in valid if r.get("bad_style"))
    # exact dedup (keep first by task id / file order)
    seen_exact = {}
    exact_dups = 0
    dedup = []
    for r in valid:
        dtext = dialog_text(r["parsed"])
        exact_key = hashlib.sha256(norm_text(dtext).encode("utf-8")).hexdigest()
        if exact_key in seen_exact:
            exact_dups += 1; continue
        seen_exact[exact_key] = r["id"]
        r["_dialogue_text"] = dtext
        r["_norm_sha256"] = exact_key
        dedup.append(r)
    stats["exact_duplicates_removed"] = exact_dups
    # near dedup via MinHash LSH; only compare within same condition to avoid deleting genuine good/bad contrast
    # (cross-condition duplicate is reported separately as leakage/contamination risk)
    sigs = {}
    lsh = defaultdict(list)
    near_removed = 0
    kept = []
    for r in dedup:
        sig = minhash_sig(r["_dialogue_text"])
        r["_minhash"] = sig
        bands = near_dupe_key(sig)
        dupe_of = None
        for b in bands:
            for other_idx in lsh.get((r["condition"] == "bad", b), []):
                o = kept[other_idx]
                if o["condition"] == r["condition"]:
                    # verify Jaccard using signatures approximate (fraction equal)
                    eq = sum(1 for a, c in zip(sig, o["_minhash"]) if a == c) / len(sig)
                    if eq >= args.max_jaccard:
                        dupe_of = o["id"]; break
            if dupe_of: break
        if dupe_of:
            near_removed += 1; continue
        idx = len(kept); kept.append(r)
        for b in bands:
            lsh[(r["condition"] == "bad", b)].append(idx)
    stats["near_duplicates_removed"] = near_removed
    # cross-condition near-dupes report
    cross = 0
    good_sigs = [(r["id"], r["_minhash"]) for r in kept if r["condition"] != "bad"]
    bad_sigs = [(r["id"], r["_minhash"]) for r in kept if r["condition"] == "bad"]
    for bid, bs in bad_sigs:
        for gid, gs in good_sigs:
            if sum(1 for a, c in zip(bs, gs) if a == c) / len(bs) >= 0.95:
                cross += 1; break
    stats["cross_condition_near_dupes>=0.95"] = cross
    # assign group split based on context_id (group = context; variants never split)
    by_split = defaultdict(list)
    groups_by_split = defaultdict(set)
    for r in kept:
        cid = r["context"]["context_id"]
        sp = split_for_group(cid)
        r["split"] = sp
        r.pop("_minhash", None)
        by_split[sp].append(r); groups_by_split[sp].add(cid)
    # split integrity / leakage checks
    gsets = {k: set(groups_by_split[k]) for k in ("train", "dev", "test")}
    overlaps = {f"{a}-{b}": len(gsets[a] & gsets[b]) for a, b in (("train", "dev"), ("train", "test"), ("dev", "test"))}
    stats["split_groups"] = {k: len(v) for k, v in by_split.items()}
    stats["group_overlaps"] = overlaps
    stats["scenarios_per_split"] = {k: len(set(r["context"]["scenario"] for r in v)) for k, v in by_split.items()}
    stats["pairs_per_split"] = {k: len(set(r["context"]["pair_id"] for r in v)) for k, v in by_split.items()}
    stats["conditions_per_split"] = {k: dict(Counter(r["condition"] for r in v)) for k, v in by_split.items()}
    # dialogue length & diversity stats
    import numpy as np
    lens = [len(r["_dialogue_text"]) for r in kept]
    stats["dialogue_chars_mean"] = round(float(np.mean(lens)), 1)
    stats["dialogue_chars_p50"] = float(np.percentile(lens, 50))
    stats["dialogue_chars_p95"] = round(float(np.percentile(lens, 95)), 1)
    # token stats from generation records
    stats["tokens_in_generated_records"] = int(sum(r.get("tokens_in", 0) for r in rows))
    stats["tokens_out_generated_records"] = int(sum(r.get("tokens_out", 0) for r in rows))
    stats["unique_normalized_dialogues"] = len({r["_norm_sha256"] for r in kept})
    # per-split line counts, token stats
    for sp, items in by_split.items():
        with open(out / f"{sp}.jsonl", "w", encoding="utf-8") as f:
            for r in items:
                rec = {
                    "id": r["id"], "context_id": r["context"]["context_id"], "split": sp,
                    "condition": r["condition"], "bad_style": r.get("bad_style"), "label": 0 if r["condition"] == "bad" else 1,
                    "is_good": r["condition"] != "bad", "dialogue": r["parsed"], "dialogue_text": r["_dialogue_text"],
                    "context": r["context"], "model": r.get("model"), "tokens_in": r.get("tokens_in"),
                    "tokens_out": r.get("tokens_out"), "norm_sha256": r["_norm_sha256"],
                }
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    # parse failures saved for failure analysis
    failures = [r for r in rows if not (r.get("parse_ok") and r.get("parsed"))]
    with open(out / "parse_failures.jsonl", "w", encoding="utf-8") as f:
        for r in failures:
            f.write(json.dumps({"id": r.get("id"), "condition": r.get("condition"), "bad_style": r.get("bad_style"),
                                "scenario": r.get("context", {}).get("scenario"), "error": r.get("error"),
                                "raw": r.get("raw"), "context_id": r.get("context", {}).get("context_id")}, ensure_ascii=False) + "\n")
    stats["parse_failures"] = len(failures)
    (out / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

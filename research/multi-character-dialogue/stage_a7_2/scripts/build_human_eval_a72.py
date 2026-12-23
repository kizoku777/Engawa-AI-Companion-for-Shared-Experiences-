#!/usr/bin/env python3
"""Build owner-facing blind human-evaluation UI data (50-100 actual DeepSeek pairs).

Method names are removed from pairs.json and stored only in blind_key.json.
All candidates are actual DeepSeek generations (A7 A-L + A7.2 U/S1/T1/T2 where present);
no fixed/template scripts are used as dialogue candidates.
"""
from __future__ import annotations
import base64
import hashlib
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
import a72_core as C

OUT = ROOT / "HUMAN_BLIND_EVALUATION"
OUT.mkdir(exist_ok=True)
A7 = ROOT.parent / "stage_a7"
ALL_METHODS = list("ABCDEFGHIJKL")


def load_new(path):
    rows = {}
    for r in C.load_jsonl(path):
        if r.get("scenario_id") and r.get("method"):
            rows[(r["scenario_id"], r["method"])] = r
    return rows


def build_pool(scs):
    pool = {}
    for (sid, m), r in C.load_a7_unique_rows().items():
        sc = scs.get(sid)
        if not sc:
            continue
        p = C.canonical_parse(r, sc["mode"])
        if p["strict_parse"] and p["lines"]:
            pool[(sid, m)] = {"lines": p["lines"], "source": "A7", "tokens": (r.get("tokens") or {}).get("total_accounted"),
                              "wall_ms": r.get("wall_ms")}
    for fp, tag in [(ROOT / "data" / "deepseek_user_priority.jsonl", "A7.2_U"), (ROOT / "data" / "deepseek_single.jsonl", "A7.2_S1"),
                    (ROOT / "data" / "deepseek_banter.jsonl", "A7.2_T1T2")]:
        for (sid, m), r in load_new(fp).items():
            sc = scs.get(sid)
            if not sc:
                continue
            p = C.canonical_parse(r, sc["mode"])
            if p["strict_parse"] and p["lines"]:
                pool[(sid, m)] = {"lines": p["lines"], "source": tag, "tokens": (r.get("tokens") or {}).get("total_accounted"),
                                  "wall_ms": r.get("wall_ms")}
    return pool


def delay_before(text, first=False):
    if first:
        return 250
    return max(150, min(600, 120 + 12 * len(text)))


def format_candidate(lines):
    out = []
    for i, ln in enumerate(lines[:4]):
        out.append({"speaker": ln["speaker"], "text": ln["text"], "delay_ms": delay_before(ln["text"], first=(i == 0))})
    return out


def main():
    scs = C.load_scenarios()
    scs_user = C.load_scenarios(str(ROOT / "data" / "scenarios_a72_user.jsonl")) if (ROOT / "data" / "scenarios_a72_user.jsonl").exists() else scs
    all_sc = {**scs, **{k: v for k, v in scs_user.items() if k not in scs}}
    pool = build_pool(all_sc)
    by_scene = {}
    for (sid, m), v in pool.items():
        by_scene.setdefault(sid, []).append(m)
    rng = random.Random(775533)
    singles = sorted([sid for sid in by_scene if scs.get(sid, all_sc.get(sid))["mode"] == "single"])
    duos = sorted([sid for sid in by_scene if scs.get(sid, all_sc.get(sid))["mode"] == "duo"])
    rng.shuffle(singles); rng.shuffle(duos)
    # Prefer new A7.2 methods paired with A7 baseline on same scenes
    def pair_methods(sid, mode):
        ms = sorted(by_scene[sid])
        new = [m for m in ms if m in ("S1_single_natural", "T1_banter_chemistry", "T2_long_session_variety", "U_user_priority")]
        old = [m for m in ms if m in ALL_METHODS]
        pairs = []
        if new and old:
            for nm in new:
                for om in rng.sample(old, min(2, len(old))):
                    pairs.append((nm, om))
        # A7 A-H pairs (rotate diverse comparisons)
        if len(old) >= 2:
            rotations = [("G", "D"), ("A", "G"), ("E", "H"), ("D", "E"), ("B", "G"), ("C", "E"), ("A", "D"), ("F", "G")]
            for a, b in rotations:
                if a in old and b in old:
                    pairs.append((a, b))
        # fill any strict combinations
        if len(ms) >= 2 and not pairs:
            pairs.append((ms[0], ms[1]))
        # dedupe unordered method pairs
        seen = set(); out = []
        for p in pairs:
            key = frozenset(p)
            if key not in seen:
                seen.add(key); out.append(p)
        rng.shuffle(out)
        return out
    selected = []
    # target 30 single + 30 duo (60 pairs)
    for mode, sids, quota in [("single", singles, 30), ("duo", duos, 30)]:
        count = 0
        # two passes: first new vs old pairs, then others
        candidate_lists = []
        for round_i in range(3):
            for sid in sids:
                if count >= quota:
                    break
                ms = sorted(by_scene[sid])
                has_new = any(m in ("S1_single_natural", "T1_banter_chemistry", "T2_long_session_variety", "U_user_priority") for m in ms)
                wants_new = round_i < 2
                if wants_new and not has_new:
                    continue
                if (not wants_new) and has_new and round_i == 0:
                    continue
                for a, b in pair_methods(sid, mode):
                    if count >= quota:
                        break
                    if (a, b, sid) in selected:
                        continue
                    # in round 0/1 force new involved
                    new_involved = a in ("S1_single_natural", "T1_banter_chemistry", "T2_long_session_variety", "U_user_priority") or b in ("S1_single_natural", "T1_banter_chemistry", "T2_long_session_variety", "U_user_priority")
                    if wants_new and not new_involved:
                        continue
                    selected.append((a, b, sid)); count += 1
                    break
            if count >= quota:
                break
    rng.shuffle(selected)
    pairs = []; key = {}
    for i, (m1, m2, sid) in enumerate(selected):
        sc = all_sc[sid]
        # random blind order
        if rng.random() < 0.5:
            cand_a_method, cand_b_method = m2, m1
        else:
            cand_a_method, cand_b_method = m1, m2
        pair_id = f"p{i:03d}"
        cid_a = "c_" + base64.urlsafe_b64encode(hashlib.sha256(f"{pair_id}|A|{sid}|{cand_a_method}|{rng.random()}".encode()).digest()).decode()[:10].rstrip("=")
        cid_b = "c_" + base64.urlsafe_b64encode(hashlib.sha256(f"{pair_id}|B|{sid}|{cand_b_method}|{rng.random()}".encode()).digest()).decode()[:10].rstrip("=")
        key[pair_id] = {
            "mode": sc["mode"], "genre": sc["genre"], "scenario_id": sid,
            "candidate_A": {"anonymous_id": cid_a, "method": cand_a_method, "source": pool[(sid, cand_a_method)]["source"]},
            "candidate_B": {"anonymous_id": cid_b, "method": cand_b_method, "source": pool[(sid, cand_b_method)]["source"]},
        }
        pair = {
            "pair_id": pair_id, "mode": sc["mode"], "mode_label": "1人モード" if sc["mode"] == "single" else "2人モード",
            "genre": sc["genre"], "setting": sc.get("setting"), "observation": sc.get("screen", {}).get("observation"),
            "hud": sc.get("screen", {}).get("hud"), "recent_change": sc.get("screen", {}).get("recent_change"),
            "prior_context": sc.get("screen", {}).get("prior_context"),
            "persona_a": sc.get("persona_a"), "persona_b": sc.get("persona_b") or None,
            "relationship": sc.get("relationship"), "history": sc.get("history") or [],
            "memories": [{"kind": m.get("kind"), "text": m.get("text")} for m in (sc.get("memories") or [])][:2],
            "user_utterance": sc.get("user_utterance"),
            "candidates": {"A": format_candidate(pool[(sid, cand_a_method)]["lines"]),
                           "B": format_candidate(pool[(sid, cand_b_method)]["lines"])},
            "anonymous_candidate_ids": {"A": cid_a, "B": cid_b},
        }
        pairs.append(pair)
    manifest = {
        "schema": "engawa-a72-human-blind-eval-manifest-v1",
        "pairs_total": len(pairs),
        "single_pairs": sum(1 for p in pairs if p["mode"] == "single"),
        "duo_pairs": sum(1 for p in pairs if p["mode"] == "duo"),
        "genres": sorted({p["genre"] for p in pairs}),
        "method_distribution_in_key_only": {},
        "instructions": "pairs.json contains no method names; blind_key.json must not be shown to raters until evaluation is complete.",
        "note": "All candidate dialogues are actual DeepSeek generations from A7/A7.2 (no fixed scripts). Display gaps reproduce 150-600ms formula; UI is a playback of stored research outputs, not live API generation.",
    }
    from collections import Counter
    md = Counter()
    for v in key.values():
        md[v["candidate_A"]["method"]] += 1; md[v["candidate_B"]["method"]] += 1
    manifest["method_distribution_in_key_only"] = dict(md.most_common())
    pairs_blob = {"schema": "engawa-a72-human-blind-pairs-v1", "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"), "pairs": pairs}
    (OUT / "pairs.json").write_text(json.dumps(pairs_blob, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "pairs.js").write_text("window.A72_BLIND_PAIRS = " + json.dumps(pairs_blob, ensure_ascii=False) + ";\n", encoding="utf-8")
    (OUT / "blind_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "results" / "human_eval_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A72_HUMAN_EVAL_PAIRS", json.dumps({"pairs": len(pairs), "single": manifest["single_pairs"], "duo": manifest["duo_pairs"], "methods": manifest["method_distribution_in_key_only"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

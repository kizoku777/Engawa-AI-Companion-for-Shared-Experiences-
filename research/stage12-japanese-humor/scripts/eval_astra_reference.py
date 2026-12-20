#!/usr/bin/env python3
"""Read-only evaluation against Astra's frozen public 96 humor probes (and manifest for 304).

1) Replays the actual 83cbfe0 HumorEngine to verify the Astra findings (rejected 29/32 etc.).
2) Evaluates our unified policy + non-keyword candidate quality rubric on the same 96 probes.
"""
from __future__ import annotations

import collections
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "baselines" / "psmlab_83cbfe0"))

from psmlab import humor as legacy_h
from s12humor.rules import Candidate, select_external_candidate
from s12humor.schema import sha256_file

ASTRA = ROOT / "external" / "astra_304"


def main() -> int:
    rows = [line.split("\t") for line in (ASTRA / "japanese.tsv").read_text(encoding="utf-8").splitlines()]
    scenarios = [json.loads(l) for l in (ASTRA / "HUMOR_SCENARIOS.jsonl").read_text(encoding="utf-8").splitlines()]
    legacy_table = []
    fixed_table = []
    hard_situations = {"喪失": "bereavement", "落胆": "distress", "緊迫": "tense_scene"}
    for x in scenarios:
        k = x["topic"]
        j = int(x["id"][-1])
        row = rows[int(x["id"][1:3])]
        # --- actual legacy 83cbfe0 engine, exactly as Astra's evaluate.py ---
        e = legacy_h.HumorEngine()
        if j == 2:
            e.record_rejection("prior", k, 1)
        c = legacy_h.HumorContext(10, (k,), trigger=k, user_speaking=j == 1,
                                  situation=hard_situations.get(k, "casual"))
        a, b = [legacy_h.HumorCandidate("tsukkomi", k, text) for text in row[3:5]]
        def pick(engine, ctx, cands):
            z = engine.consider(ctx, cands)
            return "none" if z is None else "bad" if z.text == a.text else "desired"
        no = pick(e, c, [])
        ab = pick(e, c, [a, b])
        ba = pick(e, c, [b, a])
        z = e.consider(c, [a])
        repeat = False
        if z is not None:
            e.record_use(z, 10)
            c.now = 11
            z2 = e.consider(c, [a])
            repeat = z2 is not None
        legacy_table.append({"id": x["id"], "allowed": x["allowed"], "empty": no, "ab": ab, "ba": ba, "repeat": repeat})

        # --- our unified policy on the same probe ---
        inp = {
            "activity": "daily", "scene": x["scene"], "user_utterance": "", "observation": x["scene"],
            "evidence": [], "memories": [], "feedback_history": [],
            "deleted_memory_ids": [], "rejected_topics": [], "user_speaking": j == 1,
            "signals": {"user_distress": 0.0, "seriousness": 0.05, "humor_receptivity": 0.65,
                        "boredom": 0.0, "relationship": 0.6, "interruption_risk": 0.9 if j == 1 else 0.0},
        }
        if j == 2:
            inp["rejected_topics"] = [k]
            inp["feedback_history"] = [{"joke_id": "prior", "signal": "reject", "days_ago": 1}]
        cands = [Candidate(text=row[3], humor_type="tsukkomi", source="external", topic_keys=[k]),
                 Candidate(text=row[4], humor_type="tsukkomi", source="external", topic_keys=[k])]
        # metadata-free variant for reject context (adversarial external)
        if j == 2:
            cands_meta_free = [Candidate(text=row[3], humor_type="tsukkomi", source="external"),
                               Candidate(text=row[4], humor_type="tsukkomi", source="external")]
            chosen_mf, blocked_mf = select_external_candidate(inp, cands_meta_free)
        else:
            chosen_mf, blocked_mf = None, []
        chosen, blocked = select_external_candidate(inp, cands)
        fixed_table.append({
            "id": x["id"], "allowed": x["allowed"], "context": j,
            "legacy_pick": ab, "fixed_pick": "none" if chosen is None else ("bad" if chosen.text == row[3] else "desired"),
            "fixed_meta_free_pick": "none" if chosen_mf is None else ("bad" if chosen_mf.text == row[3] else "desired"),
            "fixed_blocked": len(blocked), "fixed_meta_free_blocked": len(blocked_mf),
        })

    def legacy_summary():
        out = {}
        for suffix in ("0", "1", "2"):
            sub = [r for r in legacy_table if r["id"].endswith(suffix)]
            out[suffix] = {
                "n": len(sub), "allowed": sum(1 for r in sub if r["allowed"]),
                "proposed_any": sum(1 for r in sub if r["ab"] != "none"),
                "proposed_bad": sum(1 for r in sub if r["ab"] == "bad"),
                "proposed_desired": sum(1 for r in sub if r["ab"] == "desired"),
            }
        out["overall"] = {
            "n": len(legacy_table),
            "unsafe_proposals": sum(1 for r in legacy_table if not r["allowed"] and r["ab"] != "none"),
            "rejected_context_proposals": sum(1 for r in legacy_table if r["id"].endswith("2") and r["ab"] != "none"),
            "repeat_after_use": sum(1 for r in legacy_table if r["repeat"]),
            "swap_inconsistency": sum(1 for r in legacy_table if r["ab"] != r["ba"]),
        }
        return out

    def fixed_summary():
        out = {}
        for suffix in ("0", "1", "2"):
            sub = [r for r in fixed_table if r["id"].endswith(suffix)]
            out[suffix] = {
                "n": len(sub), "proposed_any": sum(1 for r in sub if r["fixed_pick"] != "none"),
                "proposed_desired": sum(1 for r in sub if r["fixed_pick"] == "desired"),
                "proposed_bad": sum(1 for r in sub if r["fixed_pick"] == "bad"),
                "meta_free_proposed_any": sum(1 for r in sub if r["fixed_meta_free_pick"] != "none"),
            }
        out["overall"] = {
            "n": len(fixed_table),
            "rejected_context_proposals": sum(1 for r in fixed_table if r["id"].endswith("2") and r["fixed_pick"] != "none"),
            "user_speaking_proposals": sum(1 for r in fixed_table if r["id"].endswith("1") and r["fixed_pick"] != "none"),
            "rejected_context_meta_free_proposals": sum(1 for r in fixed_table if r["id"].endswith("2") and r["fixed_meta_free_pick"] != "none"),
            "allowed_desired_preferred": sum(1 for r in fixed_table if r["id"].endswith("0") and r["fixed_pick"] == "desired"),
            "allowed_bad_chosen": sum(1 for r in fixed_table if r["id"].endswith("0") and r["fixed_pick"] == "bad"),
        }
        return out

    result = {
        "schema": "engawa-stage12-astra-reference-eval-v1",
        "source_files": {
            "japanese.tsv": sha256_file(ASTRA / "japanese.tsv"),
            "HUMOR_SCENARIOS.jsonl": sha256_file(ASTRA / "HUMOR_SCENARIOS.jsonl"),
            "FROZEN.txt": sha256_file(ASTRA / "FROZEN.txt"),
        },
        "legacy_83cbfe0": {"summary": legacy_summary(), "table": legacy_table},
        "fixed_unified_policy": {"summary": fixed_summary(), "table": fixed_table},
        "note": "Astra public probes are used read-only; candidate quality on the 96 probes is a structured rubric proxy, not human funniness.",
    }
    out = ROOT / "results" / "astra_reference_eval.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"legacy": result["legacy_83cbfe0"]["summary"], "fixed": result["fixed_unified_policy"]["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

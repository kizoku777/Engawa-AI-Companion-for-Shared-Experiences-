"""Detailed analysis of Stage 10.6 VLM teacher outputs (results/teacher_v2_<tag>_<mode>.json).

Produces results/teacher_v2_analysis.json with per model/mode:
- coverage of fixture subsets (mode42 / model30 / full)
- detection/type/abstain/win-loss/causal metrics via score_teacher_v2.score_records
- teacher output distributions and self-contradiction rates
- per-event-type confusion for semantic_event windows
- latency / VRAM summary
No GPU needed; reads only local JSON results.
"""
from __future__ import annotations
import glob, json, sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S
from score_teacher_v2 import score_records, NON_EVENT_TYPES, eq_type


def lj(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def main():
    z = np.load(S.FIX / "teacher_windows_v2.npz", allow_pickle=True)
    metas = json.loads(str(z["meta_json"]))
    by_id = {m["window_id"]: m for m in metas}
    subs = lj(S.FIX / "teacher_subsets_v2.json")
    mode_ids = set(subs["mode42"]["window_ids"]); model_ids = set(subs["model30"]["window_ids"])
    val_an = {m["window_id"] for m in metas if m.get("split") == "val" and m.get("source") in ("semantic_event", "semantic_negative")}
    ft_an = {m["window_id"] for m in metas if m.get("split") == "final_test" and m.get("source") in ("semantic_event", "semantic_negative")}
    subsets = {
        "all": {m["window_id"] for m in metas},
        "mode42": mode_ids, "model30": model_ids,
        "mode42_val_analyst": mode_ids & val_an, "mode42_final_test_analyst": mode_ids & ft_an,
        "model30_val_analyst": model_ids & val_an, "model30_final_test_analyst": model_ids & ft_an,
        "val_analyst": val_an, "final_test_analyst": ft_an,
        "synthetic": {m["window_id"] for m in metas if m.get("split") == "synthetic_unknown_template"},
        "semantic_event": {m["window_id"] for m in metas if m.get("source") == "semantic_event"},
    }
    out = {"schema": "engawa-stage10.6-teacher-v2-analysis-v1", "runs": {}, "errors": []}
    for pf in sorted(glob.glob(str(S.RES / "teacher_v2_*.json"))):
        name = Path(pf).name
        if name in ("teacher_v2_scored.json", "teacher_v2_analysis.json") or "_error" in name:
            continue
        d = lj(pf); recs = d.get("records", []); sm = d.get("summary", {})
        if not recs:
            continue
        key = f"{sm.get('tag')}_{sm.get('mode')}"
        rec_by_id = {r["window_id"]: r for r in recs if r.get("window_id") in by_id}
        run = {"summary": sm, "n_records": len(recs), "coverage": {k: round(len(set(rec_by_id) & v) / max(1, len(v)), 4) for k, v in subsets.items() if k in ("mode42", "model30", "all")},
               "subset_metrics": {}}
        for sname, ids in subsets.items():
            sc = score_records(recs, by_id, ids)
            if sc:
                sc["n_total_in_subset"] = len(ids); sc["coverage"] = round(sc["n"] / max(1, len(ids)), 4)
                run["subset_metrics"][sname] = sc
        sel = [rec_by_id[i] for i in rec_by_id]
        prim = Counter(); imp_true = 0; strict_true = 0; abstain_true = 0; unknown_true = 0; wl_claim = 0; consult_true = 0; valid = 0
        cons = []
        type_conf = defaultdict(Counter); type_tot = Counter()
        for r in sel:
            n = r.get("norm") or {}
            if not n.get("valid"):
                prim["INVALID"] += 1
                continue
            valid += 1
            p = str(n.get("primary_event_type", "")).lower(); prim[p] += 1
            if n.get("is_important"):
                imp_true += 1
                if p not in NON_EVENT_TYPES: strict_true += 1
                else: cons.append(r["window_id"])
            if n.get("abstain"): abstain_true += 1
            if n.get("unknown"): unknown_true += 1
            if str(n.get("win_loss", "none")).lower() in ("win", "loss"): wl_claim += 1
            if n.get("consult_cloud_llm"): consult_true += 1
            m = by_id[r["window_id"]]
            if m.get("source") == "semantic_event":
                te = str(m.get("label_event", "")).lower(); type_tot[te] += 1; type_conf[te][p] += 1
        n = len(sel)
        run["output_stats"] = {
            "n": n, "valid": valid, "primary_event_type_counts": dict(prim.most_common()),
            "is_important_true_rate": round(imp_true / max(1, n), 4), "strict_event_pos_rate": round(strict_true / max(1, n), 4),
            "self_contradiction_normal_play_but_important_rate": round(len(cons) / max(1, n), 4),
            "abstain_rate": round(abstain_true / max(1, n), 4), "unknown_rate": round(unknown_true / max(1, n), 4),
            "win_loss_claim_rate": round(wl_claim / max(1, n), 4), "consult_cloud_rate": round(consult_true / max(1, n), 4),
            "self_contradiction_examples": cons[:8],
        }
        run["semantic_event_confusion"] = {te: {"n": type_tot[te], "pred": dict(type_conf[te].most_common()), "type_match": sum(type_conf[te][p] for p in type_conf[te] if any(eq_type(p, te) for _ in [0]))} for te in sorted(type_tot)}
        # output stats restricted to mode42 / model30 subsets
        run["output_stats_by_subset"] = {}
        for subname in ("mode42", "model30"):
            sel2 = [rec_by_id[i] for i in (set(rec_by_id) & subsets[subname])]
            if not sel2: continue
            c2 = Counter(); n2 = len(sel2); v2 = imp2 = strict2 = abst2 = unk2 = wl2 = con2 = cons2 = 0
            for r in sel2:
                nn = r.get("norm") or {}
                if not nn.get("valid"): c2["INVALID"] += 1; continue
                v2 += 1; pp = str(nn.get("primary_event_type", "")).lower(); c2[pp] += 1
                if nn.get("is_important"):
                    imp2 += 1
                    if pp not in NON_EVENT_TYPES: strict2 += 1
                    else: cons2 += 1
                if nn.get("abstain"): abst2 += 1
                if nn.get("unknown"): unk2 += 1
                if str(nn.get("win_loss", "none")).lower() in ("win", "loss"): wl2 += 1
                if nn.get("consult_cloud_llm"): con2 += 1
            run["output_stats_by_subset"][subname] = {"n": n2, "valid": v2, "primary_event_type_counts": dict(c2.most_common()), "is_important_true_rate": round(imp2 / max(1, n2), 4), "strict_event_pos_rate": round(strict2 / max(1, n2), 4),
                "self_contradiction_normal_play_but_important_rate": round(cons2 / max(1, n2), 4), "abstain_rate": round(abst2 / max(1, n2), 4), "unknown_rate": round(unk2 / max(1, n2), 4), "win_loss_claim_rate": round(wl2 / max(1, n2), 4), "consult_cloud_rate": round(con2 / max(1, n2), 4)}
        out["runs"][key] = run
    for ef in sorted(glob.glob(str(S.RES / "teacher_v2_*_error.json"))):
        out["errors"].append({"file": Path(ef).name, **lj(ef)})
    out["n_runs"] = len(out["runs"])
    S.sj(S.RES / "teacher_v2_analysis.json", out)
    print("teacher_v2_analysis runs", len(out["runs"]), "errors", len(out["errors"]))
    for k, r in out["runs"].items():
        sm = r["summary"]
        print(k, "n", r["n_records"], "valid", sm.get("json_valid_rate"), "lat", sm.get("latency_mean_s"), "vram", sm.get("vram_peak_alloc_gb"),
              "all:", {x: r["subset_metrics"]["all"].get(x) for x in ("n", "important_precision", "important_recall", "important_f1", "strict_important_precision", "strict_important_recall")} if "all" in r["subset_metrics"] else None)


if __name__ == "__main__":
    main()

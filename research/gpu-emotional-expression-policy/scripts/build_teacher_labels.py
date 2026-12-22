#!/usr/bin/env python3
"""Analyses open-weight teacher outputs (pilot + gold), writes teacher quality reports
and teacher-consensus labels used by compact-model distillation.

Never treats a single teacher as ground truth: stores per-teacher outputs, pairwise
agreement, weak/author reference agreement, failures, and consensus support counts."""
from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from metrics import evaluate_predictions, norm_pred
from rules_baseline import predict_rules
from scenario_schema import PRESETS, MOTION_BY_PRESET
from teacher_prompt import parse_teacher_output

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RES = ROOT / "results"
RES.mkdir(exist_ok=True)

MODEL_LABELS = {
    "qwen2.5-7b-instruct": "Qwen2.5-7B-Instruct (Apache-2.0)",
    "swallow-8b": "Llama-3.1-Swallow-8B-Instruct-v0.3 (Llama 3.1 community license)",
    "sarashina-3b": "Sarashina2.2-3B-Instruct-v0.1 (MIT)",
}

def load_jsonl(p):
    p = Path(p)
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]

def load_teacher_outputs(path):
    out = []
    for o in load_jsonl(path):
        if "raw_output" in o:
            o["parsed"] = parse_teacher_output(o.get("raw_output", ""))
        out.append(o)
    return out

def teacher_pred(out, row=None):
    p = out["parsed"]
    raw_mode = p.get("speech_mode", "speak")
    mode = raw_mode
    # Runtime semantic contract: if a non-empty character draft is present, the character
    # is speaking; face_only/observe is meaningful only for empty-draft (non-speaking) scenes.
    if row is not None and (row.get("character_utterance", "") or "").strip():
        mode = "speak"
    return {
        "preset": p.get("preferred_preset", "normal_close"),
        "gesture": p.get("gesture", "idle"),
        "emotion": p.get("emotion", "neutral"),
        "emotion_intensity": float(p.get("emotion_intensity", 0.5)),
        "target": p.get("emotion_target", "event"),
        "mode": mode,
        "raw_mode": raw_mode,
        "continuity": p.get("continuity", "continue"),
        "confidence": float(p.get("confidence", 0.5)),
        "abstained": bool(float(p.get("confidence", 0.5)) < 0.45),
        "extra_api_calls": 0,
    }

def pct(a, b):
    return round(100.0 * a / max(1, b), 2)

def percentile(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    if len(s) == 1:
        return round(s[0], 4)
    k = (len(s) - 1) * q / 100.0
    f = int(k); c = min(f + 1, len(s) - 1)
    return round(s[f] + (s[c] - s[f]) * (k - f), 4)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot-outputs", default=str(RES / "teacher_outputs_pilot.jsonl"))
    ap.add_argument("--gold-outputs", default=str(RES / "teacher_outputs_gold.jsonl"))
    ap.add_argument("--extra-outputs", default=str(RES / "teacher_outputs_expanded.jsonl"))
    ap.add_argument("--meta-files", default=str(RES / "teacher_run_meta_pilot.jsonl") + "," + str(RES / "teacher_run_meta_gold.jsonl") + "," + str(RES / "teacher_run_meta_expanded.jsonl"))
    ap.add_argument("--out-prefix", default="teacher")
    args = ap.parse_args()
    rows = load_jsonl(DATA / "scenarios_all.jsonl")
    row_by_id = {r["id"]: r for r in rows}
    pilot_rows = load_jsonl(DATA / "pilot_420.jsonl")
    pilot_by_id = {r["id"]: r for r in pilot_rows}
    gold_rows = [r for r in rows if r["split"] == "test_ood"]

    # Load all teacher outputs, dedupe latest.
    outs_by_model = defaultdict(dict)
    all_out_files = [args.pilot_outputs, args.gold_outputs, args.extra_outputs]
    for path in all_out_files:
        for o in load_teacher_outputs(path):
            outs_by_model[o["model_alias"]][o["scenario_id"]] = o
    print("teacher outputs per model:", {k: len(v) for k, v in outs_by_model.items()})
    # Meta
    meta_by_model = defaultdict(list)
    for mf in args.meta_files.split(","):
        for m in load_jsonl(mf):
            if m.get("wrote") is not None or m.get("load_seconds") is not None:
                meta_by_model[m["model_alias"]].append(m)
    # Per-teacher quality on pilot weak labels and on author gold labels (if run)
    teacher_quality = {}
    teacher_gold_metrics = {}
    teacher_pilot_metrics = {}
    for alias, outs in outs_by_model.items():
        p_outs = [o for sid, o in outs.items() if sid in pilot_by_id]
        g_outs = [o for sid, o in outs.items() if sid in row_by_id and row_by_id[sid]["split"] == "test_ood"]
        # raw validity and latency over all outputs
        n_all = len(outs.values())
        valid = sum(1 for o in outs.values() if o["parsed"].get("json_valid"))
        flags = Counter()
        for o in outs.values():
            for f in o["parsed"].get("normalization_flags", []):
                flags[f] += 1
        latent = [o.get("latency_s", 0.0) for o in outs.values()]
        toks = [o.get("output_tokens", 0) for o in outs.values()]
        meta = meta_by_model.get(alias, [])
        load_secs = [m.get("load_seconds") for m in meta if m.get("load_seconds") is not None]
        peak = [m.get("peak_mb") for m in meta if m.get("peak_mb") is not None]
        q = {
            "model_alias": alias, "display_name": MODEL_LABELS.get(alias, alias),
            "n_outputs_total": n_all,
            "n_pilot": len(p_outs), "n_gold": len(g_outs),
            "json_valid_rate": pct(valid, n_all),
            "normalization_flag_counts": dict(flags.most_common()),
            "mean_output_tokens": round(statistics.mean(toks), 1) if toks else None,
            "latency_s_p50": percentile(latent, 50), "latency_s_p95": percentile(latent, 95),
            "latency_s_mean": round(statistics.mean(latent), 3) if latent else None,
            "load_seconds": round(statistics.mean(load_secs), 1) if load_secs else None,
            "peak_gpu_mb": round(max(peak), 1) if peak else None,
        }
        if p_outs:
            rs = [pilot_by_id[o["scenario_id"]] for o in p_outs]
            preds = [teacher_pred(o, pilot_by_id[o["scenario_id"]]) for o in p_outs]
            m, fails = evaluate_predictions(rs, preds, latencies_ms=[o.get("latency_s", 0)*1000 for o in p_outs], model_size_kb=None, memory_mb=None, name=f"teacher_{alias}_pilot_weak")
            teacher_pilot_metrics[alias] = m
            q["pilot_vs_weak_labels"] = {k: m[k] for k in ["preset_fit_rate", "ideal_preset_rate", "contradiction_rate", "gesture_fit_rate", "emotion_accuracy", "target_accuracy", "mode_accuracy", "continuity_accuracy", "expression_diversity_bits", "expressive_preset_rate", "passive_preset_rate"]}
            raw_mode_ok = sum(1 for o, r in zip(p_outs, rs) if o["parsed"].get("speech_mode", "speak") == r["labels"]["expected_mode"])
            q["pilot_raw_teacher_mode_match_rate"] = pct(raw_mode_ok, len(p_outs))
            q["pilot_failure_count"] = len(fails)
            (RES / f"teacher_failures_{alias}_pilot.json").write_text(json.dumps(fails[:100], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if g_outs:
            rs = [row_by_id[o["scenario_id"]] for o in g_outs]
            preds = [teacher_pred(o, row_by_id[o["scenario_id"]]) for o in g_outs]
            m, fails = evaluate_predictions(rs, preds, latencies_ms=[o.get("latency_s", 0)*1000 for o in g_outs], model_size_kb=None, memory_mb=None, name=f"teacher_{alias}_gold")
            teacher_gold_metrics[alias] = m
            q["gold_vs_author_labels"] = {k: m[k] for k in ["preset_fit_rate", "ideal_preset_rate", "contradiction_rate", "gesture_fit_rate", "emotion_accuracy", "target_accuracy", "mode_accuracy", "silence_decision_accuracy", "continuity_accuracy", "duplicate_reaction_error_rate", "unnecessary_reaction_rate", "missed_important_reaction_rate", "expression_diversity_bits", "expressive_preset_rate"]}
            (RES / f"teacher_failures_{alias}_gold.json").write_text(json.dumps(fails[:120], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        teacher_quality[alias] = q

    # Pairwise agreement on overlapping scenario IDs (pilot + gold), separately for preset/emotion/etc.
    aliases = sorted(outs_by_model.keys())
    pair_agreement = {}
    for i in range(len(aliases)):
        for j in range(i + 1, len(aliases)):
            a, b = aliases[i], aliases[j]
            common = sorted(set(outs_by_model[a]) & set(outs_by_model[b]))
            if not common:
                continue
            cnt = Counter()
            presets_ok = 0
            for sid in common:
                pa = outs_by_model[a][sid]["parsed"]; pb = outs_by_model[b][sid]["parsed"]
                same_p = pa["preferred_preset"] == pb["preferred_preset"]
                presets_ok += int(same_p)
                cnt["preset_exact"] += int(same_p)
                cnt["preset_within_other_acceptable"] += int(pa["preferred_preset"] in pb["acceptable_presets"] or pb["preferred_preset"] in pa["acceptable_presets"])
                aset, bset = set(pa["acceptable_presets"]), set(pb["acceptable_presets"])
                if aset and bset:
                    cnt["acceptable_jaccard_sum"] += len(aset & bset) / len(aset | bset)
                    cnt["acceptable_nonempty"] += 1
                cnt["emotion"] += int(pa["emotion"] == pb["emotion"])
                cnt["target"] += int(pa["emotion_target"] == pb["emotion_target"])
                cnt["mode"] += int(pa["speech_mode"] == pb["speech_mode"])
                cnt["continuity"] += int(pa["continuity"] == pb["continuity"])
                cnt["both_json_valid"] += int(bool(pa["json_valid"]) and bool(pb["json_valid"]))
            n = len(common)
            pair_agreement[f"{a}__vs__{b}"] = {
                "n_common": n,
                "both_json_valid_rate": pct(cnt["both_json_valid"], n),
                "preset_exact_agreement": pct(cnt["preset_exact"], n),
                "preset_lenient_agreement": pct(cnt["preset_within_other_acceptable"], n),
                "acceptable_jaccard_mean": round(cnt["acceptable_jaccard_sum"] / max(1, cnt["acceptable_none"] if False else cnt["acceptable_nonempty"]), 3),
                "emotion_agreement": pct(cnt["emotion"], n),
                "target_agreement": pct(cnt["target"], n),
                "mode_agreement": pct(cnt["mode"], n),
                "continuity_agreement": pct(cnt["continuity"], n),
            }
    # Agreement with rule baseline on pilot+gold overlap
    teacher_vs_rules = {}
    for alias, outs in outs_by_model.items():
        for split_name, subset in [("pilot", pilot_by_id), ("gold", {r["id"]: r for r in gold_rows})]:
            common = [sid for sid in outs if sid in subset]
            if not common:
                continue
            cnt = Counter()
            for sid in common:
                pa = outs[sid]["parsed"]
                pr = predict_rules(subset[sid])
                cnt["preset_exact"] += int(pa["preferred_preset"] == pr["preset"])
                cnt["preset_rule_acceptable"] += int(pr["preset"] in pa["acceptable_presets"])
                cnt["emotion"] += int(pa["emotion"] == pr["emotion"])
                cnt["mode"] += int(pa["speech_mode"] == pr["mode"])
                cnt["continuity"] += int(pa["continuity"] == pr["continuity"])
            teacher_vs_rules[f"{alias}_{split_name}"] = {
                "n": len(common), "preset_exact_agreement": pct(cnt["preset_exact"], len(common)),
                "rule_preset_in_teacher_acceptable": pct(cnt["preset_rule_acceptable"], len(common)),
                "emotion_agreement": pct(cnt["emotion"], len(common)), "mode_agreement": pct(cnt["mode"], len(common)),
                "continuity_agreement": pct(cnt["continuity"], len(common)),
            }

    # Consensus teachers: require pilot json_valid >= 90% and acceptable; priority by preset fit vs weak? Use valid + n.
    def eligible(alias):
        q = teacher_quality.get(alias, {})
        return q.get("n_pilot", 0) >= 200 and q.get("json_valid_rate", 0) >= 90.0
    consensus_teachers = [a for a in ["qwen2.5-7b-instruct", "swallow-8b", "sarashina-3b"] if a in outs_by_model and eligible(a)]
    # If for some reason fewer than 2 eligible, fall back to the two largest-validity teachers.
    if len(consensus_teachers) < 2:
        ranked = sorted([a for a in outs_by_model if teacher_quality[a]["n_pilot"] > 0], key=lambda a: (teacher_quality[a]["json_valid_rate"], teacher_quality[a]["n_pilot"]), reverse=True)
        consensus_teachers = ranked[:2]
    print("consensus teachers:", consensus_teachers, "quality:", {a: (teacher_quality[a]["n_pilot"], teacher_quality[a]["json_valid_rate"]) for a in aliases})

    # Build consensus for every scenario with >=1 eligible teacher output (prefer >=2; record support).
    all_sids = set()
    for a in consensus_teachers:
        all_sids |= set(outs_by_model[a].keys())
    consensus_rows = []
    priority = {a: i for i, a in enumerate(consensus_teachers)}
    for sid in sorted(all_sids):
        row = row_by_id[sid]
        parts = [(a, outs_by_model[a][sid]["parsed"]) for a in consensus_teachers if sid in outs_by_model[a]]
        if not parts:
            continue
        # Majority vote with priority tie-break + confidence weight fallback.
        def vote(field):
            counts = Counter(p[field] for _, p in parts)
            top = max(counts.values())
            tied = [v for v, c in counts.items() if c == top]
            if len(tied) == 1:
                return tied[0], counts[tied[0]], len(parts)
            # tie-break: highest mean teacher priority (lower index), then confidence
            def key(v):
                ps = [(priority.get(a, 99), p.get("confidence", 0.5)) for a, p in parts if p[field] == v]
                return (min(x[0] for x in ps), -sum(x[1] for x in ps) / len(ps))
            tied.sort(key=key)
            return tied[0], top, len(parts)
        # Preset consensus: preferred votes, then acceptable support, then priority.
        pref_counts = Counter(p["preferred_preset"] for _, p in parts)
        top = max(pref_counts.values())
        candidates = [v for v, c in pref_counts.items() if c == top]
        if len(candidates) > 1:
            acc_support = Counter()
            for _, p in parts:
                for x in p.get("acceptable_presets", []):
                    acc_support[x] += 1
            candidates.sort(key=lambda v: (-acc_support.get(v, 0), min(priority.get(a, 99) for a, p in parts if p["preferred_preset"] == v), -sum(p.get("confidence", 0.5) for _, p in parts if p["preferred_preset"] == v) / max(1, top)))
            preset = candidates[0]
        else:
            preset = candidates[0] if candidates else "normal_close"
        if preset not in PRESETS:
            preset = "normal_close"
        acc = Counter()
        for _, p in parts:
            for x in p.get("acceptable_presets", []):
                if x in PRESETS:
                    acc[x] += 1
        acceptable = [preset] + [x for x, c in acc.most_common() if x != preset and c >= max(1, len(parts) // 2)]
        acceptable = list(dict.fromkeys(acceptable))[:5]
        forb = Counter()
        for _, p in parts:
            for x in p.get("forbidden_presets", []):
                if x in PRESETS and x not in acceptable:
                    forb[x] += 1
        forbidden = [x for x, c in forb.most_common() if c >= max(1, len(parts) // 2)][:6]
        emo, emo_c, _ = vote("emotion")
        tgt, tgt_c, _ = vote("emotion_target")
        raw_mode, raw_mode_c, _ = vote("speech_mode")
        # Mode label follows the runtime semantic contract (draft present => speak).
        if (row.get("character_utterance", "") or "").strip():
            mode, mode_c = "speak", max(1, sum(1 for _, p in parts if p.get("speech_mode") == "speak"))
        else:
            # On silent scenes, prefer teacher majority if it is non-speaking; otherwise use the reference scenario mode.
            if raw_mode in ("face_only", "observe"):
                mode, mode_c = raw_mode, raw_mode_c
            else:
                mode, mode_c = row["labels"]["expected_mode"], 1
        cont, cont_c, _ = vote("continuity")
        intensity = round(statistics.median([float(p.get("emotion_intensity", 0.5)) for _, p in parts]), 4)
        conf = round(statistics.mean([float(p.get("confidence", 0.5)) for _, p in parts]), 4)
        agreed_preset = pref_counts[preset]
        agreement = {
            "n_teachers": len(parts),
            "preset_support": f"{agreed_preset}/{len(parts)}",
            "preset_unanimous": agreed_preset == len(parts),
            "emotion_support": f"{emo_c}/{len(parts)}",
            "target_support": f"{tgt_c}/{len(parts)}",
            "mode_support": f"{mode_c}/{len(parts)}",
            "continuity_support": f"{cont_c}/{len(parts)}",
            "all_agree": (agreed_preset == len(parts) and emo_c == len(parts) and tgt_c == len(parts) and mode_c == len(parts) and cont_c == len(parts)),
        }
        consensus_rows.append({
            "scenario_id": sid,
            "labels": {
                "preferred_preset": preset,
                "acceptable_presets": acceptable,
                "forbidden_presets": forbidden,
                "emotion": emo,
                "emotion_intensity": intensity,
                "emotion_target": tgt,
                "speech_mode": mode,
                "continuity": cont,
                "confidence": conf,
            },
            "agreement": agreement,
            "teachers": [a for a, _ in parts],
            "per_teacher": {a: {"preferred_preset": p["preferred_preset"], "emotion": p["emotion"], "emotion_target": p["emotion_target"], "speech_mode": p["speech_mode"], "continuity": p["continuity"], "confidence": p["confidence"], "json_valid": p["json_valid"]} for a, p in parts},
            "labels_source": "teacher_consensus",
        })
    # Quality summary by teacher + agreement summary
    summary = {
        "schema": "engawa-psd-teacher-quality-v1",
        "teachers": teacher_quality,
        "teacher_pilot_metrics_vs_weak_labels": teacher_pilot_metrics,
        "teacher_gold_metrics_vs_author_labels": teacher_gold_metrics,
        "pairwise_agreement": pair_agreement,
        "teacher_vs_rules": teacher_vs_rules,
        "consensus_teachers": consensus_teachers,
        "eligible_rule": "at least 200 pilot outputs and >=90% JSON validity rate",
        "consensus_rows": len(consensus_rows),
        "consensus_unanimous_rows": sum(1 for c in consensus_rows if c["agreement"]["all_agree"]),
        "notes": "Weak labels are author-constructed template labels, not human gold; author gold labels are the 200 hand-authored OOD scenarios. Teacher agreement is not accuracy.",
    }
    (RES / "teacher_quality_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Consensus file (used by training and evaluation)
    with (DATA / "teacher_consensus.jsonl").open("w", encoding="utf-8") as f:
        for c in consensus_rows:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    # Subset for pilot/gold counts
    pilot_cons = [c for c in consensus_rows if c["scenario_id"] in pilot_by_id and pilot_by_id[c["scenario_id"]]["split"] == "train"]
    gold_cons = [c for c in consensus_rows if row_by_id[c["scenario_id"]]["split"] == "test_ood"]
    print("consensus rows", len(consensus_rows), "pilot train consensus", len(pilot_cons), "gold consensus", len(gold_cons))
    print("eligible teachers", consensus_teachers)
    print("pairwise agreement", json.dumps(pair_agreement, ensure_ascii=False, indent=2)[:1200])
    for a in aliases:
        q = teacher_quality[a]
        print(a, "pilot", q["n_pilot"], "valid%", q["json_valid_rate"], "pilot_vs_weak", q.get("pilot_vs_weak_labels", {}).get("preset_fit_rate"), "gold", q["n_gold"], q.get("gold_vs_author_labels", {}).get("preset_fit_rate"))

    # Human-review sample: disagreements among teachers and between teacher/rules on pilot+gold (no claim of human evaluation)
    review = []
    target_ids = set(pilot_by_id.keys()) | {r["id"] for r in gold_rows}
    for sid in sorted(target_ids):
        parts = {a: outs_by_model[a][sid]["parsed"] for a in consensus_teachers if sid in outs_by_model[a]}
        if len(parts) < 2:
            continue
        vals = {p["preferred_preset"] for p in parts.values()}
        modes = {p["speech_mode"] for p in parts.values()}
        if len(vals) == 1 and len(modes) == 1:
            continue
        row = row_by_id[sid]
        review.append({
            "scenario_id": sid, "split": row["split"], "category": row["category"],
            "activity": row["activity"], "situation": row["situation"],
            "user_utterance": row["user_utterance"], "character_utterance": row["character_utterance"],
            "recent_turns": row.get("recent_turns", []),
            "persona": row["persona"], "relationship": row["relationship"], "runtime": row["runtime"],
            "author_reference_labels": row["labels"] if row["split"] == "test_ood" else None,
            "weak_template_labels": row["labels"] if row["split"] != "test_ood" else None,
            "teacher_outputs": parts,
            "human_review_completed": False,
            "human_review_note": "Queued for blind human review; not evaluated by humans in this automated/teacher study.",
        })
        if len(review) >= 60:
            break
    (DATA / "human_review_queue.json").write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("human review queue", len(review))

if __name__ == "__main__":
    main()

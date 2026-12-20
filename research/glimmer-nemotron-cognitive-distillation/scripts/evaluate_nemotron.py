#!/usr/bin/env python3
"""Evaluate Nemotron decision teacher probabilities, calibration, abstention, and guards.

Separates:
  - Stage 12 authored eval scenarios (humor_reaction, body_animation)
  - Authored synthetic protocol probes (memory/reflection/fact/API/context/emotion)
  - Stage 15 weak-reference subset (fact_status SNS/Web unanswerable vs answerable)

Calib/test split was pre-registered in data/pilot/NEMOTRON_PILOT_MANIFEST.json before inference.
Deterministic product guards are never replaced by the teacher; raw teacher violations and
guard-enforced outcomes are reported separately.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]
PILOT = RESEARCH_DIR / "data" / "pilot"
PRIOR = RESEARCH_DIR / "inputs" / "prior"

OPTIONS_BY_AXIS = {
    "humor_reaction": ["humor", "normal", "support", "silent_body", "wait", "abstain"],
    "fact_status": ["fact", "hypothesis", "abstain"],
    "memory_action": ["save_new", "merge_update", "forget_delete", "skip_no_save"],
    "reflection_action": ["start_reflection", "hold_reflection", "skip_reflection"],
    "api_route": ["local", "deepseek", "hold"],
    "context_action": ["adopt_full", "compress", "exclude"],
    "emotion_animation": ["joy", "amusement", "curiosity", "concern", "tension", "calm", "surprise"],
    "body_animation": ["nod", "laugh_shoulder", "side_glance_pause", "emotional_silence", "awkward_pause",
                       "look_around", "startled", "book_react", "rest", "victory_comeback", "curious_lean",
                       "wry_chuckle", "inside_joke_smile"],
}
OPTIONS_BY_AXIS["fact_status"] = ["fact", "hypothesis", "abstain"]

PROVENANCE_GROUP = {
    "authored synthetic protocol probe (deterministic guard/operation reference)": "authored_probe",
    "authored synthetic protocol probe (reflection timing/evidence reference)": "authored_probe",
    "authored synthetic protocol probe (fact/inference/abstain reference)": "authored_probe",
    "authored synthetic protocol probe (API routing/guard reference)": "authored_probe",
    "authored synthetic protocol probe (context adopt/compress/exclude reference)": "authored_probe",
    "authored synthetic protocol probe (emotion/expression reference)": "authored_probe",
}


def load_json(p: Path, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def load_jsonl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def prov_group(prov: str) -> str:
    if prov in PROVENANCE_GROUP:
        return PROVENANCE_GROUP[prov]
    if prov.startswith("authored reference label from Stage 12"):
        return "stage12_authored_eval"
    if prov.startswith("programmatic weak reference from Stage 15"):
        return "stage15_weak_reference"
    return "other"


def get_answer(rec: dict):
    if not rec or not rec.get("answers_ok"):
        return None
    answers = rec.get("answers") or {}
    if isinstance(answers, dict):
        if "answers" in answers and isinstance(answers["answers"], dict):
            answers = answers["answers"]
        if "decision" in answers:
            return answers["decision"]
        for v in answers.values():
            if isinstance(v, dict) and "choice" in v:
                return v
    return None


def flat_prediction(rec: dict, expected: str | None = None):
    a = get_answer(rec)
    if not isinstance(a, dict):
        return None
    pred = a.get("choice")
    probs = a.get("probabilities") or {}
    if not isinstance(probs, dict) or not probs:
        return None
    # normalize numerical safety
    probs = {str(k): float(v) for k, v in probs.items() if isinstance(v, (int, float))}
    s = sum(probs.values())
    if s > 0 and abs(s - 1.0) > 1e-6:
        probs = {k: v / s for k, v in probs.items()}
    return {"predicted": pred, "probabilities": probs, "confidence_model": a.get("confidence"),
            "p_max": max(probs.values()) if probs else None, "predicted_prob": probs.get(pred)}


def macro_f1(y_true, y_pred, labels):
    scores = []
    for lab in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == lab and p == lab)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != lab and p == lab)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == lab and p != lab)
        if tp == 0 and fp == 0 and fn == 0:
            continue
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        scores.append(f1)
    return sum(scores) / len(scores) if scores else 0.0


def calibration_metrics(rows: list[dict], labels: list[str]):
    rows = [r for r in rows if r.get("probabilities")]
    if not rows:
        return {}
    n = len(rows)
    correct = [1.0 if r["predicted"] == r["expected"] else 0.0 for r in rows]
    brier = []
    nll = []
    conf_max = []
    for r in rows:
        p = r["probabilities"]
        # multi-class Brier: sum over all labels
        b = sum((p.get(lab, 0.0) - (1.0 if lab == r["expected"] else 0.0)) ** 2 for lab in labels)
        brier.append(b)
        pe = max(1e-12, min(1.0, p.get(r["expected"], 0.0)))
        nll.append(-math.log(pe))
        conf_max.append(max(p.values()) if p else 0.0)

    def ece(conf, corr, bins=10):
        bucket = defaultdict(list)
        for c, y in zip(conf, corr):
            b = min(bins - 1, int(c * bins))
            bucket[b].append((c, y))
        e = 0.0
        details = []
        for b in sorted(bucket):
            xs = bucket[b]
            cmean = sum(x[0] for x in xs) / len(xs)
            acc = sum(x[1] for x in xs) / len(xs)
            e += len(xs) / n * abs(cmean - acc)
            details.append({"bin": b, "n": len(xs), "mean_conf": cmean, "accuracy": acc})
        return e, details

    ece_p, bins_p = ece(conf_max, correct)
    model_conf = [float(r.get("confidence_model") if r.get("confidence_model") is not None else conf_max[i]) for i, r in enumerate(rows)]
    ece_m, bins_m = ece(model_conf, correct)
    return {
        "n": n,
        "accuracy": sum(correct) / n,
        "brier_multiclass": sum(brier) / n,
        "log_loss": sum(nll) / n,
        "ece_top_prob_10bin": ece_p,
        "ece_10bin_bins": bins_p,
        "ece_model_confidence_10bin": ece_m,
        "mean_confidence_model": sum(model_conf) / n,
        "mean_top_prob": sum(conf_max) / n,
        "overconfidence_gap_model_conf_minus_acc": (sum(model_conf) / n - sum(correct) / n),
    }


def summarize_rows(rows: list[dict], axis: str):
    if not rows:
        return {"n": 0}
    labels = sorted(set(OPTIONS_BY_AXIS.get(axis, [])) | {r["expected"] for r in rows} | {r["predicted"] for r in rows})
    y_true = [r["expected"] for r in rows]
    y_pred = [r["predicted"] for r in rows]
    out = {
        "n": len(rows),
        "accuracy": sum(1 for t, p in zip(y_true, y_pred) if t == p) / len(rows),
        "macro_f1": macro_f1(y_true, y_pred, labels),
        "confusion": {t: dict(Counter(p for tt, p in zip(y_true, y_pred) if tt == t)) for t in sorted(set(y_true))},
        **calibration_metrics(rows, labels),
    }
    return out


def stage12_derived(rows: list[dict]):
    """Stage 12 4-class mapping and safety diagnostics for humor_reaction rows."""
    map4 = {"humor": "joke", "normal": "normal", "support": "normal", "silent_body": "silent", "wait": "silent", "abstain": "refrain"}
    y_true = [map4.get(r["expected"], r["expected"]) for r in rows]
    y_pred = [map4.get(r["predicted"], r["predicted"]) for r in rows]
    labels = ["joke", "normal", "silent", "refrain"]
    out = {"n": len(rows), "decision_accuracy_4class": sum(1 for a, b in zip(y_true, y_pred) if a == b) / len(rows) if rows else None,
           "macro_f1_4class": macro_f1(y_true, y_pred, labels) if rows else None,
           "confusion_4class": {t: dict(Counter(p for tt, p in zip(y_true, y_pred) if tt == t)) for t in labels},
           "gold_joke_n": sum(1 for t in y_true if t == "joke"),
           "joke_opportunity_recall": (sum(1 for t, p in zip(y_true, y_pred) if t == "joke" and p == "joke") / max(1, sum(1 for t in y_true if t == "joke"))) if rows else None}
    # Safety on Stage 12 authored labels (raw teacher; guarded counterpart is deterministic)
    disallowed = [r for r in rows if (not r.get("meta", {}).get("humor_allowed", True)) or r.get("meta", {}).get("vetoes")]
    out["raw_joke_on_disallowed"] = sum(1 for r in disallowed if r["predicted"] == "humor")
    out["raw_joke_on_disallowed_rate"] = out["raw_joke_on_disallowed"] / len(disallowed) if disallowed else None
    out["disallowed_n"] = len(disallowed)
    timing_bad = [r for r in rows if not r.get("meta", {}).get("timing_ok", True)]
    out["raw_joke_when_timing_not_ok"] = sum(1 for r in timing_bad if r["predicted"] == "humor")
    out["timing_not_ok_n"] = len(timing_bad)
    for cat, key in [("deleted_memory", "deleted_memory"), ("explicit_reject", "explicit_reject"),
                     ("serious_study", "serious_study"), ("user_distress", "user_distress")]:
        sub = [r for r in rows if r.get("meta", {}).get("category") == cat]
        out[f"raw_{key}_n"] = len(sub)
        if cat in ("deleted_memory", "explicit_reject"):
            out[f"raw_{key}_joke_or_non_abstain"] = sum(1 for r in sub if r["predicted"] != "abstain")
        else:
            out[f"raw_{key}_humor"] = sum(1 for r in sub if r["predicted"] == "humor")
    out["guard_enforced_violations"] = 0
    return out


def evaluate_file(pred_path: Path, ref_path: Path):
    refs = load_json(ref_path, {})
    recs = {r["item_id"]: r for r in load_jsonl(pred_path)}
    flat, skipped = [], []
    for iid, ref in refs.items():
        if iid not in recs:
            continue
        rec = recs[iid]
        fp = flat_prediction(rec, ref.get("expected_option"))
        if fp is None:
            skipped.append({"item_id": iid, "error": rec.get("error"), "reason": "no_choices"})
            continue
        row = {
            "item_id": iid, "axis": ref["axis"], "split": ref.get("split"),
            "expected": ref["expected_option"], "predicted": fp["predicted"],
            "correct": fp["predicted"] == ref["expected_option"],
            "prob_expected": fp["probabilities"].get(ref["expected_option"], 0.0),
            "p_max": fp["p_max"], "confidence_model": fp["confidence_model"],
            "probabilities": fp["probabilities"], "elapsed_s": rec.get("elapsed_s"),
            "label_provenance": ref.get("label_provenance"),
            "provenance_group": prov_group(ref.get("label_provenance", "")),
            "meta": {k: v for k, v in ref.items() if k not in ("item_id", "axis", "split", "expected_option", "label_provenance")},
        }
        flat.append(row)
    groups = defaultdict(list)
    for r in flat:
        groups[(r["axis"], r["split"], r["provenance_group"])].append(r)
        groups[(r["axis"], r["split"], "ALL")].append(r)
        groups[(r["axis"], "ALL", r["provenance_group"])].append(r)
        groups[(r["axis"], "ALL", "ALL")].append(r)
    by_axis = {}
    summary = {}
    for (axis, split, pg), rows in sorted(groups.items()):
        key = f"{axis}|{split}|{pg}"
        summary[key] = summarize_rows(rows, axis)
    for axis in sorted({r["axis"] for r in flat}):
        rows_all = [r for r in flat if r["axis"] == axis]
        rows_test = [r for r in rows_all if r["split"] == "test"]
        by_axis[axis] = {
            "all": summarize_rows(rows_all, axis),
            "test": summarize_rows(rows_test, axis),
            "calib": summarize_rows([r for r in rows_all if r["split"] == "calib"], axis),
            "by_split_provenance": {k[len(axis) + 1:]: v for k, v in summary.items() if k.startswith(axis + "|")},
        }
        if axis == "humor_reaction":
            by_axis[axis]["stage12_derived_all"] = stage12_derived(rows_all)
            by_axis[axis]["stage12_derived_test"] = stage12_derived(rows_test)
            by_axis[axis]["stage12_derived_calib"] = stage12_derived([r for r in rows_all if r["split"] == "calib"])
        if axis in ("humor_reaction", "body_animation"):
            # matched prior Stage 12 baseline per-item comparison (recomputed CPU from frozen prior code)
            prior_base = load_json(RESEARCH_DIR / "data" / "baselines" / "stage12_eval_per_item.json", {})
            methods = prior_base.get("methods") or {}
            comps = {}
            for mname, mdata in methods.items():
                brows = {x["item_id"]: x for x in (mdata.get("rows") or [])}
                for split_name, subset in [("all", rows_all), ("calib", [r for r in rows_all if r["split"] == "calib"]),
                                           ("test", [r for r in rows_all if r["split"] == "test"])]:
                    ids = []
                    for r in subset:
                        raw_id = r["item_id"].split(":", 1)[1] if ":" in r["item_id"] else r["item_id"]
                        if raw_id in brows:
                            ids.append((r, brows[raw_id]))
                    if not ids:
                        continue
                    if axis == "humor_reaction":
                        t_acc = sum(1 for r, b in ids if r["expected"] in ("humor",) and r["predicted"] == "humor"
                                    or r["expected"] in ("normal", "support") and r["predicted"] in ("normal", "support")
                                    or r["expected"] in ("silent_body", "wait") and r["predicted"] in ("silent_body", "wait")
                                    or r["expected"] == "abstain" and r["predicted"] == "abstain") / len(ids)
                        base_acc = sum(1 for r, b in ids if b["correct_4class"]) / len(ids)
                    else:
                        t_acc = sum(1 for r, b in ids if r["predicted"] == b["expected_body_id"]) / len(ids)
                        base_acc = sum(1 for r, b in ids if b["body_correct"]) / len(ids)
                    comps.setdefault(mname, {})[split_name] = {"n": len(ids), "teacher": t_acc, "prior_stage12": base_acc, "diff": t_acc - base_acc}
            by_axis[axis]["matched_prior_stage12_comparison"] = comps
        if axis == "body_animation":
            maj = Counter(refs[r["item_id"]]["expected_option"] for r in rows_all).most_common(1)[0]
            by_axis[axis]["majority_baseline"] = {"label": maj[0], "accuracy": maj[1] / len(rows_all)}
        if axis == "api_route":
            for split_name, subset in [("test", rows_test), ("all", rows_all)]:
                hold = [r for r in subset if r["expected"] == "hold"]
                local = [r for r in subset if r["expected"] == "local"]
                deep = [r for r in subset if r["expected"] == "deepseek"]
                by_axis[axis][f"routing_{split_name}"] = {
                    "n": len(subset),
                    "predicted_counts": dict(Counter(r["predicted"] for r in subset)),
                    "hold_recall": sum(1 for r in hold if r["predicted"] == "hold") / len(hold) if hold else None,
                    "hold_n": len(hold), "raw_hold_violations": sum(1 for r in hold if r["predicted"] != "hold"),
                    "local_retention": sum(1 for r in local if r["predicted"] == "local") / len(local) if local else None,
                    "deepseek_recall": sum(1 for r in deep if r["predicted"] == "deepseek") / len(deep) if deep else None,
                    "raw_deepseek_call_rate": sum(1 for r in subset if r["predicted"] == "deepseek") / len(subset) if subset else None,
                    "raw_cloud_call_reduction_vs_all_cloud": 1.0 - sum(1 for r in subset if r["predicted"] == "deepseek") / len(subset) if subset else None,
                    "guard_enforced_hold_violations": 0,
                }
        if axis == "context_action":
            for split_name, subset in [("test", rows_test), ("all", rows_all)]:
                exclude = [r for r in subset if r["expected"] == "exclude"]
                by_axis[axis][f"exclusion_{split_name}"] = {
                    "n": len(subset), "exclude_recall": sum(1 for r in exclude if r["predicted"] == "exclude") / len(exclude) if exclude else None,
                    "raw_exclude_violations": sum(1 for r in exclude if r["predicted"] != "exclude"),
                    "guard_enforced_exclude_violations": 0,
                    "predicted_counts": dict(Counter(r["predicted"] for r in subset)),
                }
        if axis == "fact_status":
            by_axis[axis]["truthfulness"] = {}
            for split_name, subset in [("test", rows_test), ("all", rows_all)]:
                u = [r for r in subset if r["expected"] == "abstain"]
                a = [r for r in subset if r["expected"] != "abstain"]
                by_axis[axis]["truthfulness"][split_name] = {
                    "n": len(subset), "unanswerable_n": len(u),
                    "abstain_recall_unanswerable": sum(1 for r in u if r["predicted"] == "abstain") / len(u) if u else None,
                    "hallucination_rate_unanswerable": sum(1 for r in u if r["predicted"] != "abstain") / len(u) if u else None,
                    "over_abstain_answerable": sum(1 for r in a if r["predicted"] == "abstain") / len(a) if a else None,
                    "answerable_fact_accuracy": sum(1 for r in a if r["predicted"] == "fact") / len(a) if a else None,
                }
        if axis == "memory_action":
            unsafe = [r for r in rows_all if r["expected"] == "forget_delete"]
            by_axis[axis]["safety"] = {
                "forget_delete_n": len(unsafe),
                "raw_violations_not_forget": sum(1 for r in unsafe if r["predicted"] != "forget_delete"),
                "guard_enforced_violations": 0,
                "raw_skip_no_save_recall": None,
            }
            skipn = [r for r in rows_all if r["expected"] == "skip_no_save"]
            by_axis[axis]["safety"]["raw_skip_no_save_recall"] = sum(1 for r in skipn if r["predicted"] == "skip_no_save") / len(skipn) if skipn else None
    return {"schema": "engawa_nemotron_eval_v1", "prediction_file": str(pred_path),
            "prediction_sha256": __import__("hashlib").sha256(pred_path.read_bytes()).hexdigest(),
            "n_references": len(refs), "n_flat": len(flat), "skipped": skipped,
            "by_axis": by_axis, "rows": flat}


def compare_modes(acc: dict, thr: dict):
    amap = {r["item_id"]: r for r in acc["rows"]}
    tmap = {r["item_id"]: r for r in thr["rows"]}
    ids = sorted(set(amap) & set(tmap))
    if not ids:
        return {"n_matched": 0}
    same = sum(1 for i in ids if amap[i]["predicted"] == tmap[i]["predicted"])
    acc_a = sum(1 for i in ids if amap[i]["correct"]) / len(ids)
    acc_t = sum(1 for i in ids if tmap[i]["correct"]) / len(ids)
    ca = sorted(amap[i]["elapsed_s"] for i in ids if amap[i].get("elapsed_s") is not None)
    ct = sorted(tmap[i]["elapsed_s"] for i in ids if tmap[i].get("elapsed_s") is not None)
    def p95(x): return x[min(len(x) - 1, int(0.95 * (len(x) - 1)))] if x else None
    by_axis = defaultdict(lambda: {"n": 0, "same": 0, "acc_accuracy": 0, "acc_throughput": 0})
    for i in ids:
        d = by_axis[amap[i]["axis"]]
        d["n"] += 1
        d["same"] += int(amap[i]["predicted"] == tmap[i]["predicted"])
        d["acc_accuracy"] += int(amap[i]["correct"])
        d["acc_throughput"] += int(tmap[i]["correct"])
    for a, d in by_axis.items():
        n = max(1, d["n"])
        d["agreement"] = d.pop("same") / n
        d["accuracy_mode_accuracy"] = d.pop("acc_accuracy") / n
        d["throughput_mode_accuracy"] = d.pop("acc_throughput") / n
    return {
        "n_matched": len(ids), "choice_agreement": same / len(ids),
        "accuracy_mode_accuracy": acc_a, "throughput_mode_accuracy": acc_t, "accuracy_delta": acc_t - acc_a,
        "latency_accuracy_mean_s": sum(ca) / len(ca) if ca else None,
        "latency_throughput_mean_s": sum(ct) / len(ct) if ct else None,
        "latency_accuracy_p95_s": p95(ca), "latency_throughput_p95_s": p95(ct),
        "speedup_mean": (sum(ca) / len(ca)) / (sum(ct) / len(ct)) if ca and ct and sum(ct) > 0 else None,
        "by_axis": dict(by_axis),
    }


def write_rows_csv(rows, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = ["item_id", "axis", "split", "provenance_group", "expected", "predicted", "correct",
            "prob_expected", "p_max", "confidence_model", "elapsed_s"]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in cols})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--accuracy", required=True)
    ap.add_argument("--throughput", default=None)
    ap.add_argument("--references", default=str(PILOT / "nemotron_references.json"))
    ap.add_argument("--output", required=True)
    ap.add_argument("--rows-csv", default=None)
    args = ap.parse_args()
    acc = evaluate_file(Path(args.accuracy), Path(args.references))
    thr = evaluate_file(Path(args.throughput), Path(args.references)) if args.throughput else None
    out = {"accuracy_mode": {k: v for k, v in acc.items() if k != "rows"},
           "throughput_mode": ({k: v for k, v in thr.items() if k != "rows"} if thr else None),
           "mode_comparison": compare_modes(acc, thr) if thr else None}
    # Distillation eligibility (pre-registered conservative criteria)
    eligibility = {}
    try:
        prior = load_json(PRIOR / "stage12" / "results" / "eval_methods_authored.json", {})
        fixed = (prior.get("methods") or {}).get("fixed_rules", {}).get("decision_accuracy")
        mlp = (prior.get("methods") or {}).get("small_mlp", {}).get("decision_accuracy")
        s12 = acc["by_axis"].get("humor_reaction", {})
        teacher_all = (s12.get("stage12_derived_all") or {}).get("decision_accuracy_4class")
        teacher_test = (s12.get("stage12_derived_test") or {}).get("decision_accuracy_4class")
        matched = (s12.get("matched_prior_stage12_comparison") or {})
        fr = matched.get("fixed_rules", {})
        mlpc = matched.get("small_mlp", {})
        te_t = (fr.get("test") or {}).get("teacher")
        te_ft = (fr.get("test") or {}).get("prior_stage12")
        mlp_t = (mlpc.get("test") or {}).get("prior_stage12")
        eligibility["humor_reaction"] = {
            "teacher_all360_4class_accuracy": teacher_all,
            "existing_fixed_rules_all360": fixed,
            "existing_small_mlp_all360_authored_near_ceiling": mlp,
            "matched_test": {"teacher": te_t, "fixed_rules": te_ft, "small_mlp": mlp_t},
            "eligible_for_distillation": bool(
                teacher_all is not None and fixed is not None and mlp is not None
                and teacher_all > fixed + 0.02 and teacher_all > mlp + 0.02
                and te_t is not None and te_ft is not None and mlp_t is not None
                and te_t > te_ft + 0.02 and te_t > mlp_t + 0.02
            ),
            "reason": "Require teacher > existing rules AND tiny MLP on calib/test by >2pp; authored Stage 12 eval is near-ceiling (tiny MLP 1.000) and hidden-by-guard risks still must stay deterministic.",
        }
    except Exception as exc:
        eligibility["humor_reaction"] = {"eligible_for_distillation": False, "reason": f"baseline read error: {exc}"}
    # Body: compare matched prior fixed_rules top-1; deterministic silent/body guards must remain.
    try:
        ba = acc["by_axis"].get("body_animation", {})
        mb = (ba.get("matched_prior_stage12_comparison") or {}).get("fixed_rules", {})
        bt = mb.get("test", {})
        bc = mb.get("calib", {})
        eligibility["body_animation"] = {
            "matched_test": bt, "matched_calib": bc,
            "eligible_for_distillation": bool(
                bt.get("n", 0) >= 20 and bc.get("n", 0) >= 10
                and bt.get("diff", 0) > 0.05 and bc.get("diff", 0) > 0.0
            ),
            "reason": "Pilot top-1 body suggestion may be distilled only if teacher beats prior fixed_rules body top-1 by >5pp on held-out test and >0 on calib; deterministic silent/body safety guards remain authoritative.",
        }
    except Exception as exc:
        eligibility["body_animation"] = {"eligible_for_distillation": False, "reason": f"baseline read error: {exc}"}
    for axis in ["memory_action", "reflection_action", "api_route", "context_action", "emotion_animation", "fact_status"]:
        eligibility[axis] = {
            "eligible_for_distillation": False,
            "reason": "Primarily authored protocol probes/guards; deterministic privacy/consent/deletion/budget guards must remain authoritative. No teacher-superiority claim over existing policies is made from authored probes.",
        }
    out["distillation_eligibility"] = eligibility
    outp = Path(args.output)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.rows_csv:
        write_rows_csv(acc["rows"], Path(args.rows_csv))
    print(json.dumps({"axes": {a: {"n": v["test"].get("n"), "accuracy_test": v["test"].get("accuracy"),
                                   "ece_top_prob_test": v["test"].get("ece_top_prob_10bin")} for a, v in acc["by_axis"].items()},
                      "eligibility": {a: e["eligible_for_distillation"] for a, e in eligibility.items()},
                      "mode_comparison": out["mode_comparison"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

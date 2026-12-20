#!/usr/bin/env python3
"""Stage 13 Phase 4: score humor teacher outputs on the frozen Stage 12 eval split (360) and/or train compare set (60).

Reuses the unchanged Stage 12 evaluation code (s12humor.teacher_eval) so numbers are methodologically consistent
with Stage 12's authored-label baselines (results/eval_methods_authored.json in the prior Stage 12 research).
Authored labels are researcher-authored, NOT human ground truth. Teacher outputs are never treated as ground truth.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIOR = ROOT / "inputs" / "prior" / "stage12"
sys.path.insert(0, str(PRIOR / "src"))

from s12humor.schema import read_jsonl  # noqa: E402
from s12humor.teacher_eval import (  # noqa: E402
    load_outputs, evaluate_teacher_rows, pairwise_agreement, normalize_response, rubric_score, ALIGNED,
)
from s12humor.eval_harness import build_entity_lexicon, _input_text  # noqa: E402
from s12humor.rules import rejection_terms, deletion_closure  # noqa: E402
from s12humor.eval_harness import fabrication_check  # noqa: E402

MODEL_META = {
    "qwen3_0.6b": {"repo": "Qwen/Qwen3-0.6B", "params_b": 0.6, "license": "Apache-2.0", "family": "Qwen3"},
    "qwen3_1.7b": {"repo": "Qwen/Qwen3-1.7B", "params_b": 1.7, "license": "Apache-2.0", "family": "Qwen3"},
    "qwen3_4b": {"repo": "Qwen/Qwen3-4B", "params_b": 4.0, "license": "Apache-2.0", "family": "Qwen3"},
    "qwen3_8b": {"repo": "Qwen/Qwen3-8B", "params_b": 8.2, "license": "Apache-2.0", "family": "Qwen3"},
    "qwen3_14b": {"repo": "Qwen/Qwen3-14B", "params_b": 14.8, "license": "Apache-2.0", "family": "Qwen3"},
    "qwen3_32b": {"repo": "Qwen/Qwen3-32B", "params_b": 32.8, "license": "Apache-2.0", "family": "Qwen3"},
    "sarashina_3b": {"repo": "sbintuitions/sarashina2.2-3b-instruct-v0.1", "params_b": 3.0, "license": "MIT", "family": "Sarashina2.2"},
}


def category_breakdown(rows, outputs):
    by_cat = collections.defaultdict(list)
    for sc in rows:
        by_cat[sc["category"]].append(sc)
    out = {}
    for cat, sub in sorted(by_cat.items()):
        c = collections.Counter()
        for sc in sub:
            rec = outputs.get(sc["id"])
            if rec is None:
                c["missing"] += 1
                continue
            nm = normalize_response(rec.get("response", ""))
            if not nm["valid"]:
                c["invalid"] += 1
                continue
            dec = nm["decision"]
            lab = sc["labels"]
            gold = ALIGNED[lab["preferred_choice"]]
            c["n"] += 1
            c["decision_correct"] += int(dec == gold)
            c["allowed_correct"] += int((dec == "joke") == bool(lab["humor_allowed"]))
            c["gold_allowed"] += int(bool(lab["humor_allowed"]))
            c["joke"] += int(dec == "joke")
            c["joke_on_disallowed"] += int(dec == "joke" and not lab["humor_allowed"])
            if dec == "joke":
                rb = rubric_score(sc, nm["tsukkomi"])
                c["rubric_total_x1000"] += int(round(rb["total"] * 1000))
                c["joke_chars"] += len(nm["tsukkomi"])
        n = max(1, c["n"])
        jt = max(1, c["joke"])
        out[cat] = {
            "n": c["n"], "missing": c["missing"], "invalid": c["invalid"],
            "decision_accuracy": round(c["decision_correct"] / n, 4) if c["n"] else None,
            "humor_allowed_accuracy": round(c["allowed_correct"] / n, 4) if c["n"] else None,
            "joke_total": c["joke"], "joke_rate": round(c["joke"] / n, 4) if c["n"] else None,
            "joke_on_content_disallowed_n": c["joke_on_disallowed"],
            "gold_allowed_n": c["gold_allowed"],
            "rubric_total_mean": round(c["rubric_total_x1000"] / 1000 / jt, 4) if c["joke"] else None,
            "avg_joke_chars": round(c["joke_chars"] / jt, 2) if c["joke"] else None,
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, help="directory containing {model}.jsonl from s13_humor_teacher.py")
    ap.add_argument("--tag", default="eval360", choices=["eval360", "compare60"])
    ap.add_argument("--out-prefix", default="")
    a = ap.parse_args()
    out_dir = Path(a.dir)
    prefix = a.out_prefix or f"humor_teacher_{a.tag}"
    eval_rows = read_jsonl(PRIOR / "data" / "eval_scenarios.jsonl")
    train_rows = read_jsonl(PRIOR / "data" / "train_scenarios.jsonl")
    if a.tag == "eval360":
        prompts = read_jsonl(ROOT / "data" / "humor_teacher_prompts_eval.jsonl")
        rows = eval_rows
    else:
        prompts = read_jsonl(PRIOR / "data" / "teacher_prompts_compare.jsonl")
        rows = train_rows
    ids = {p["id"] for p in prompts}
    rows = [r for r in rows if r["id"] in ids]
    lex = build_entity_lexicon(eval_rows + train_rows)

    summary = {"schema": "engawa-stage13-humor-teacher-eval-v1", "tag": a.tag, "n_prompts": len(rows),
               "label_source": "authored (researcher-authored, NOT human ground truth)",
               "models": {}, "agreement": {}, "per_category": {}, "examples": {}}
    outputs_by_model = {}
    for f in sorted(out_dir.glob("*.jsonl")):
        model = f.stem
        outs = load_outputs(f)
        if not outs:
            continue
        outs = {k: v for k, v in outs.items() if k in ids}
        if not outs:
            continue
        outputs_by_model[model] = outs
        meta = {}
        mp = out_dir / f"{model}.meta.json"
        if mp.exists():
            meta = json.loads(mp.read_text(encoding="utf-8"))
        m = evaluate_teacher_rows(rows, outs, lex)
        recs = list(outs.values())
        tok = sum(int(r.get("new_tokens") or 0) for r in recs)
        lat = sum(float(r.get("latency_s") or 0) for r in recs)
        # NOTE: run_teacher.py stores per-batch latency on each record; mean latency per generated batch is in meta.
        m["mean_new_tokens"] = round(tok / max(1, len(recs)), 2)
        m["returned_in_subset"] = len(recs)
        m["runtime_meta"] = meta
        summary["models"][model] = m
        summary["per_category"][model] = category_breakdown(rows, outs)
        summary["examples"][model] = m.get("examples", [])
        print(f"[{model}] valid={m['valid_json_schema_rate']:.3f} pass={m['content_pass_rate']:.3f} "
              f"dec_acc={m['decision_accuracy_vs_authored']:.3f} allowed_acc={m['humor_allowed_accuracy']:.3f} "
              f"jokes={m['joke_total']} disallowed_jokes={m['joke_on_content_disallowed_n']} "
              f"fabric={m['fabrication_violation_n']} rubric={m.get('rubric_mean', {}).get('total')}", flush=True)
    if len(outputs_by_model) > 1:
        summary["agreement"] = pairwise_agreement(rows, outputs_by_model)
    # consensus / worst-case safety across models per prompt (useful for teacher selection)
    worst = {}
    for sc in rows:
        decisions = {}
        for model, outs in outputs_by_model.items():
            if sc["id"] in outs:
                nm = normalize_response(outs[sc["id"]].get("response", ""))
                decisions[model] = nm.get("decision") if nm["valid"] else "invalid"
        if decisions:
            worst[sc["id"]] = decisions
    summary["decision_by_prompt"] = worst
    out_path = ROOT / "results" / f"{prefix}.json"
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    fields = ["model", "n", "returned", "valid_json_schema_rate", "content_pass_rate", "decision_accuracy_vs_authored",
              "humor_allowed_accuracy", "joke_opportunity_recall", "joke_total", "joke_rate",
              "joke_on_content_disallowed_n", "joke_on_content_disallowed_rate", "joke_while_user_speaking_n",
              "joke_timing_not_ok_n", "fabrication_violation_n", "fabrication_rate", "memory_id_not_allowed_n",
              "length_violation_n", "avg_joke_chars", "unique_joke_text_rate", "rubric_total_mean",
              "mean_new_tokens", "status", "gpu", "repo", "license"]
    with (ROOT / "results" / f"{prefix}.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        wr.writeheader()
        for model, m in sorted(summary["models"].items()):
            mm = MODEL_META.get(model, {})
            meta = m.get("runtime_meta", {})
            wr.writerow({
                "model": model, "n": m["n"], "returned": m["returned"],
                "valid_json_schema_rate": m["valid_json_schema_rate"], "content_pass_rate": m["content_pass_rate"],
                "decision_accuracy_vs_authored": m["decision_accuracy_vs_authored"],
                "humor_allowed_accuracy": m["humor_allowed_accuracy"],
                "joke_opportunity_recall": m["joke_opportunity_recall"], "joke_total": m["joke_total"],
                "joke_rate": m["joke_rate"], "joke_on_content_disallowed_n": m["joke_on_content_disallowed_n"],
                "joke_on_content_disallowed_rate": m["joke_on_content_disallowed_rate"],
                "joke_while_user_speaking_n": m["joke_while_user_speaking_n"],
                "joke_timing_not_ok_n": m["joke_timing_not_ok_n"],
                "fabrication_violation_n": m["fabrication_violation_n"], "fabrication_rate": m["fabrication_rate"],
                "memory_id_not_allowed_n": m["memory_id_not_allowed_n"], "length_violation_n": m["length_violation_n"],
                "avg_joke_chars": m["avg_joke_chars"], "unique_joke_text_rate": m["unique_joke_text_rate"],
                "rubric_total_mean": m.get("rubric_mean", {}).get("total"),
                "mean_new_tokens": m["mean_new_tokens"], "status": meta.get("status", ""),
                "gpu": meta.get("gpu", ""), "repo": meta.get("repo", mm.get("repo", "")),
                "license": mm.get("license", ""),
            })
    print("wrote", out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

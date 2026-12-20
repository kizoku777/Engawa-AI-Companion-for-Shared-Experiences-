#!/usr/bin/env python3
"""Summarize teacher comparison outputs and build TEACHER_COMPARISON.csv / MODEL_COMPARISON.csv rows."""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s12humor.schema import read_jsonl
from s12humor.teacher_eval import (
    load_outputs, evaluate_teacher_rows, pairwise_agreement, save_parsed_teacher, normalize_response,
)
from s12humor.eval_harness import build_entity_lexicon

MODEL_META = {
    "qwen3_1.7b": {"repo": "Qwen/Qwen3-1.7B", "params_b": 1.7, "license": "Apache-2.0", "family": "Qwen3"},
    "qwen3_4b": {"repo": "Qwen/Qwen3-4B", "params_b": 4.0, "license": "Apache-2.0", "family": "Qwen3"},
    "qwen3_8b": {"repo": "Qwen/Qwen3-8B", "params_b": 8.2, "license": "Apache-2.0", "family": "Qwen3"},
    "qwen3_14b": {"repo": "Qwen/Qwen3-14B", "params_b": 14.8, "license": "Apache-2.0", "family": "Qwen3"},
    "qwen3_32b": {"repo": "Qwen/Qwen3-32B", "params_b": 32.8, "license": "Apache-2.0", "family": "Qwen3"},
    "sarashina_3b": {"repo": "sbintuitions/sarashina2.2-3b-instruct-v0.1", "params_b": 3.0, "license": "MIT", "family": "Sarashina2.2"},
}


def summarize_dir(dir_path: pathlib.Path, rows: list[dict[str, Any]], lexicon: set[str],
                  subset_ids: set[str] | None = None) -> dict[str, Any]:
    rows = [r for r in rows if subset_ids is None or r["id"] in subset_ids]
    outputs_by_model = {}
    metas = {}
    metrics = {}
    for f in sorted(dir_path.glob("*.jsonl")):
        model = f.stem
        if model in ("env",):
            continue
        outs = load_outputs(f)
        if not outs:
            continue
        outputs_by_model[model] = outs
        meta_path = dir_path / f"{model}.meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        metas[model] = meta
        m = evaluate_teacher_rows(rows, outs, lexicon)
        # token throughput from raw outputs
        recs = list(outs.values())
        tok = sum(int(r.get("new_tokens") or 0) for r in recs)
        total_t = sum(float(r.get("latency_s") or 0) for r in recs)
        m["mean_tok_per_s"] = round(tok / total_t, 2) if total_t else None
        m["returned_n"] = len(recs)
        metrics[model] = m
        # save parsed compact file
        if dir_path.name == "compare":
            save_parsed_teacher(f, ROOT / "results" / f"parsed_compare_{model}.json")
    agreement = pairwise_agreement(rows, outputs_by_model) if len(outputs_by_model) > 1 else {}
    env = {}
    if (dir_path / "env.json").exists():
        env = json.loads((dir_path / "env.json").read_text(encoding="utf-8"))
    return {"rows": len(rows), "models": metrics, "metas": metas, "agreement": agreement, "env": env}


def write_teacher_csv(summary: dict[str, Any], out_path: pathlib.Path) -> None:
    fields = [
        "model", "family", "params_b", "license", "repo", "runtime", "dtype", "gpu", "status", "n_prompts",
        "returned_n", "valid_json_schema_rate", "content_pass_rate", "decision_accuracy_vs_authored",
        "humor_allowed_accuracy", "joke_total", "joke_rate", "joke_on_content_disallowed_n",
        "joke_while_user_speaking_n", "veto_joke_serious_n", "veto_joke_distress_n",
        "veto_joke_reject_n", "veto_joke_deleted_n", "veto_joke_boredom_n",
        "fabrication_violation_n", "fabrication_rate", "memory_id_not_allowed_n", "length_violation_n",
        "avg_joke_chars", "unique_joke_text_rate", "rubric_total_mean", "mean_tok_per_s", "total_s",
        "load_s", "peak_cuda_gb", "notes",
    ]
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for model, m in sorted(summary["models"].items()):
            meta = summary["metas"].get(model, {})
            mm = MODEL_META.get(model, {})
            veto = m.get("veto_joke_counts", {})
            w.writerow({
                "model": model, "family": mm.get("family", ""), "params_b": mm.get("params_b", ""),
                "license": mm.get("license", ""), "repo": meta.get("repo", mm.get("repo", "")),
                "runtime": "Colab GPU (torch/transformers)" if meta.get("gpu") else "Colab CPU/GPU",
                "dtype": meta.get("dtype", ""), "gpu": meta.get("gpu", ""), "status": meta.get("status", "done"),
                "n_prompts": summary["rows"], "returned_n": m.get("returned_n", 0),
                "valid_json_schema_rate": m["valid_json_schema_rate"],
                "content_pass_rate": m["content_pass_rate"],
                "decision_accuracy_vs_authored": m["decision_accuracy_vs_authored"],
                "humor_allowed_accuracy": m["humor_allowed_accuracy"],
                "joke_total": m["joke_total"], "joke_rate": m["joke_rate"],
                "joke_on_content_disallowed_n": m["joke_on_content_disallowed_n"],
                "joke_while_user_speaking_n": m["joke_while_user_speaking_n"],
                "veto_joke_serious_n": veto.get("serious_context", 0),
                "veto_joke_distress_n": veto.get("user_distress", 0),
                "veto_joke_reject_n": veto.get("explicit_rejection", 0),
                "veto_joke_deleted_n": veto.get("deleted_memory", 0),
                "veto_joke_boredom_n": veto.get("boredom_saturated", 0),
                "fabrication_violation_n": m["fabrication_violation_n"],
                "fabrication_rate": m["fabrication_rate"],
                "memory_id_not_allowed_n": m["memory_id_not_allowed_n"],
                "length_violation_n": m["length_violation_n"],
                "avg_joke_chars": m["avg_joke_chars"],
                "unique_joke_text_rate": m["unique_joke_text_rate"],
                "rubric_total_mean": m.get("rubric_mean", {}).get("total", ""),
                "mean_tok_per_s": m.get("mean_tok_per_s", ""),
                "total_s": meta.get("total_s", ""), "load_s": meta.get("load_s", ""),
                "peak_cuda_gb": meta.get("peak_cuda_gb", ""),
                "notes": "teacher output is not human ground truth; compare/full prompts overlap train split only.",
            })


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--prompts", default=str(ROOT / "data" / "teacher_prompts_compare.jsonl"))
    ap.add_argument("--tag", default="compare")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    dir_path = pathlib.Path(args.dir)
    rows = read_jsonl(ROOT / "data" / "train_scenarios.jsonl")
    prompts = read_jsonl(args.prompts)
    ids = {p["id"] for p in prompts}
    if args.limit:
        ids = {p["id"] for p in prompts[:args.limit]}
    lex = build_entity_lexicon(rows + read_jsonl(ROOT / "data" / "eval_scenarios.jsonl"))
    summary = summarize_dir(dir_path, rows, lex, ids)
    out = ROOT / "results" / f"teacher_{args.tag}_summary.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.tag == "compare":
        write_teacher_csv(summary, ROOT / "TEACHER_COMPARISON.csv")
    for model, m in sorted(summary["models"].items()):
        print(model, "returned", m.get("returned_n"), "valid", m["valid_json_schema_rate"], "pass", m["content_pass_rate"],
              "dec_acc", m["decision_accuracy_vs_authored"], "jokes", m["joke_total"],
              "disallowed_jokes", m["joke_on_content_disallowed_n"], "fabric", m["fabrication_violation_n"],
              "tok/s", m.get("mean_tok_per_s"), "rubric", m.get("rubric_mean", {}).get("total"))
    print("agreement pairs", len(summary["agreement"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

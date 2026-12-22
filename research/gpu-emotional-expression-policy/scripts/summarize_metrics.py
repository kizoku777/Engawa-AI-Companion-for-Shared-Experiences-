#!/usr/bin/env python3
"""Renders compact Markdown tables from evaluation artifacts for the reports."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"

def load(p):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

def main():
    metrics = load(RES / "all_eval_metrics.json") or []
    out = []
    for split in ["test_ood", "test_ood_extra", "test_id", "dev"]:
        rows = [m for m in metrics if m["split"] == split]
        if not rows:
            continue
        out.append(f"## {split}\n")
        out.append("| method | n | fit% | ideal% | contra% | gesture% | targetMis% | mode% | unnec% | missed% | dupErr% | cont% | div bits | exp% | KB | p50 ms | p95 ms |")
        out.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for m in rows:
            out.append("| {method} | {n} | {fit:.1f} | {ideal:.1f} | {contra:.1f} | {gesture:.1f} | {tmis:.1f} | {mode:.1f} | {unnec:.1f} | {missed:.1f} | {dup:.1f} | {cont:.1f} | {div:.2f} | {exp:.1f} | {kb} | {p50} | {p95} |".format(
                method=m["method_id"], n=m["n"], fit=m["preset_fit_rate"], ideal=m["ideal_preset_rate"], contra=m["contradiction_rate"],
                gesture=m["gesture_fit_rate"], tmis=m["target_misidentification_rate"], mode=m["mode_accuracy"],
                unnec=m["unnecessary_reaction_rate"], missed=m["missed_important_reaction_rate"], dup=m["duplicate_reaction_error_rate"],
                cont=m["continuity_accuracy"], div=m["expression_diversity_bits"], exp=m["expressive_preset_rate"],
                kb=("" if m.get("artifact_kb") is None else m.get("artifact_kb")),
                p50=("" if m.get("latency_p50_ms") is None else m.get("latency_p50_ms")),
                p95=("" if m.get("latency_p95_ms") is None else m.get("latency_p95_ms"))))
        out.append("")
    # teacher table
    tq = load(RES / "teacher_quality_summary.json")
    if tq:
        out.append("## teacher_quality\n")
        out.append("| teacher | n_pilot | valid% | raw mode match% | preset fit% (weak) | contra% | emotion% | target% | div bits | n_gold | gold fit% | gold contra% | latency s p50 | latency s p95 | mean tokens | load s | peak MB |")
        out.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for alias, q in tq["teachers"].items():
            pv = q.get("pilot_vs_weak_labels") or {}
            gv = q.get("gold_vs_author_labels") or {}
            out.append("| {a} | {np} | {v:.1f} | {rm} | {fit} | {con} | {emo} | {tgt} | {div} | {ng} | {gfit} | {gcon} | {lp50} | {lp95} | {tok} | {load} | {peak} |".format(
                a=alias, np=q.get("n_pilot", 0), v=q.get("json_valid_rate", 0), rm=q.get("pilot_raw_teacher_mode_match_rate", ""),
                fit=pv.get("preset_fit_rate", ""), con=pv.get("contradiction_rate", ""), emo=pv.get("emotion_accuracy", ""),
                tgt=pv.get("target_accuracy", ""), div=pv.get("expression_diversity_bits", ""),
                ng=q.get("n_gold", 0), gfit=gv.get("preset_fit_rate", ""), gcon=gv.get("contradiction_rate", ""),
                lp50=q.get("latency_s_p50", ""), lp95=q.get("latency_s_p95", ""), tok=q.get("mean_output_tokens", ""),
                load=q.get("load_seconds", ""), peak=q.get("peak_gpu_mb", "")))
        out.append("")
    (RES / "SUMMARY_TABLES.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("wrote", RES / "SUMMARY_TABLES.md", "lines", len(out))

if __name__ == "__main__":
    main()

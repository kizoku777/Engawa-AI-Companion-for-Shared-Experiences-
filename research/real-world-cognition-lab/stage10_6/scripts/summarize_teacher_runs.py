"""Print markdown summaries of measured Stage 10.6 VLM teacher runs from results/teacher_v2_analysis.json."""
from __future__ import annotations
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
A = json.loads((ROOT / "results" / "teacher_v2_analysis.json").read_text(encoding="utf-8"))
runs = A.get("runs", {})


def g(run, sub, k, default="-"):
    v = run.get("subset_metrics", {}).get(sub, {}).get(k)
    return default if v is None else v


def main():
    print("## Full runs")
    print("| Run | n | valid | lat_mean_s | lat_p95_s | vram_gb | coverage_mode42 | coverage_model30 |")
    print("|---|---|---|---|---|---|---|---|")
    for key, r in sorted(runs.items()):
        sm = r["summary"]
        print(f"| {key} | {r['n_records']} | {sm.get('json_valid_rate')} | {sm.get('latency_mean_s')} | {sm.get('latency_p95_s')} | {sm.get('vram_peak_alloc_gb')} | {r['coverage'].get('mode42')} | {r['coverage'].get('model30')} |")
    print()
    print("## Qwen3-VL-2B input-mode ablation (mode42 subset; 42 windows)")
    print("| Mode | n | valid | lat_mean_s | VRAM GB | imp-true rate | P | R | F1 | strict P | strict R | type_acc | unfounded_WL_rate | abstain | self-contradiction | top predicted types |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    rows = []
    for key, r in runs.items():
        sm = r["summary"]
        if not key.startswith("Qwen3_VL_2B"):
            continue
        ost = r["output_stats"]; sub = "mode42" if "mode42" in r["subset_metrics"] else "all"
        top = ", ".join(f"{k}:{v}" for k, v in list(ost["primary_event_type_counts"].items())[:4])
        rows.append((sm.get("mode"), g(r, sub, "n"), sm.get("json_valid_rate"), sm.get("latency_mean_s"), sm.get("vram_peak_alloc_gb"), ost["is_important_true_rate"],
                     g(r, sub, "important_precision"), g(r, sub, "important_recall"), g(r, sub, "important_f1"),
                     g(r, sub, "strict_important_precision"), g(r, sub, "strict_important_recall"), g(r, sub, "event_type_accuracy_on_important"),
                     g(r, sub, "unfounded_win_loss_claim_rate_on_non_terminal"), ost["abstain_rate"], ost["self_contradiction_normal_play_but_important_rate"], top))
    rows.sort(key=lambda x: "ABCDEFG".index(x[0]) if x[0] in list("ABCDEFG") else 9)
    for row in rows:
        print("| " + " | ".join(str(x) for x in row) + " |")
    print()
    print("## Model comparison on nested model30 subset (21 pos / 9 neg); per-mode run restricted to model30")
    print("| Run | mode | n | valid | lat_mean_s | VRAM GB | P | R | F1 | strict P | strict R | type_acc | unfounded_WL_rate | self-contradiction | top types |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for key, r in sorted(runs.items()):
        sm = r["summary"]; ost = r["output_stats"]
        if "model30" not in r["subset_metrics"]:
            continue
        # recompute output stats limited to model30? approximate with all-run stats
        top = ", ".join(f"{k}:{v}" for k, v in list(ost["primary_event_type_counts"].items())[:3])
        n = g(r, "model30", "n")
        if n == "-" or n == 0:
            continue
        print(f"| {key} | {sm.get('mode')} | {n} | {sm.get('json_valid_rate')} | {sm.get('latency_mean_s')} | {sm.get('vram_peak_alloc_gb')} | {g(r, 'model30', 'important_precision')} | {g(r, 'model30', 'important_recall')} | {g(r, 'model30', 'important_f1')} | {g(r, 'model30', 'strict_important_precision')} | {g(r, 'model30', 'strict_important_recall')} | {g(r, 'model30', 'event_type_accuracy_on_important')} | {g(r, 'model30', 'unfounded_win_loss_claim_rate_on_non_terminal')} | {ost['self_contradiction_normal_play_but_important_rate']} | {top} |")
    print()
    print("## Analyst validation / final_test split metrics per run (full recorded coverage)")
    print("| Run | val_analyst n | val_analyst P/R/F1 | val_analyst type_acc | ft_analyst n | ft_analyst P/R/F1 | ft_analyst type_acc | synthetic P/R/F1 (n) |")
    print("|---|---|---|---|---|---|---|---|---|")
    for key, r in sorted(runs.items()):
        print(f"| {key} | {g(r, 'val_analyst', 'n')} | {g(r, 'val_analyst', 'important_precision')}/{g(r, 'val_analyst', 'important_recall')}/{g(r, 'val_analyst', 'important_f1')} | {g(r, 'val_analyst', 'event_type_accuracy_on_important')} | {g(r, 'final_test_analyst', 'n')} | {g(r, 'final_test_analyst', 'important_precision')}/{g(r, 'final_test_analyst', 'important_recall')}/{g(r, 'final_test_analyst', 'important_f1')} | {g(r, 'final_test_analyst', 'event_type_accuracy_on_important')} | {g(r, 'synthetic', 'important_precision')}/{g(r, 'synthetic', 'important_recall')}/{g(r, 'synthetic', 'important_f1')} ({g(r, 'synthetic', 'n')}) |")


if __name__ == "__main__":
    main()

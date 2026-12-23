#!/usr/bin/env python3
"""Stage A8-GPU deliverables smoke check."""
from __future__ import annotations
import csv, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RD = ROOT.parent
REQ = ["GEMMA_270M_RESEARCH_REPORT.md", "GEMMA_FINETUNING_REPORT.md", "QWEN_08B_COMPARISON.md", "JAPANESE_ENCODER_REPORT.md",
       "DATASET_MANIFEST.json", "DATA_LICENSE_AUDIT.md", "BANTER_REWARD_MODEL_REPORT.md", "SCREEN_GROUNDING_REPORT.md",
       "API_INVOCATION_POLICY_REPORT.md", "CONTINUOUS_COGNITION_REPORT.md", "QUANTIZATION_REPORT.md", "ANDROID_RUNTIME_REPORT.md",
       "MODEL_COMPARISON.csv", "TRAINING_CURVES", "FAILURE_CASES.json", "GPU_RESOURCE_LEDGER.json", "EXPERIMENT_REGISTRY.json",
       "LIVE_STATUS.json", "PROGRESS.md", "FINAL_REPORT.md", "README.md", "RESEARCH_STATE.json"]


def load(p): return json.loads(Path(p).read_text(encoding="utf-8"))


def main():
    errs = []
    for x in REQ:
        p = ROOT / x
        if not p.exists(): errs.append("missing:" + x)
        elif p.is_file() and p.stat().st_size < 40: errs.append("empty:" + x)
    try:
        man = load(ROOT / "DATASET_MANIFEST.json")
        if man.get("num_tasks") != 20 or man.get("staged_counts", {}).get("Stage4") != 300000: errs.append("manifest")
        if any(v for k, v in man.get("leakage_audit", {}).get("state_id_overlap", {}).items()): errs.append("leakage_ids")
        P1A = load(ROOT / "results" / "part1a_metrics.json"); P1B = load(ROOT / "results" / "part1b_metrics.json")
        P1C = load(ROOT / "results" / "part1c_metrics.json"); P2 = load(ROOT / "results" / "part2_metrics.json")
        P3 = load(ROOT / "results" / "part3_quant_metrics.json"); L = load(ROOT / "results" / "a8_local_analysis.json")
        GP = load(ROOT / "GPU_RESOURCE_LEDGER.json"); REG = load(ROOT / "EXPERIMENT_REGISTRY.json"); AND = load(ROOT / "results" / "android_mlp_parity.json")
        if "gemma_it_zero_shot" not in P1A or "gemma_base_zero_shot" not in P1A or "mlp_baseline" not in P1A: errs.append("p1a")
        if "lora_2k" not in P1B or "lora_10k" not in P1B or "full_ft_2k" not in P1B: errs.append("p1b")
        if P1B.get("lora_10k", {}).get("train", {}).get("final_loss_avg10") is None: errs.append("lora_loss")
        if "zero_shot_scoring" not in P1C and "error" not in P1C: errs.append("p1c")
        if "encoder" not in P2 or "reward_model" not in P2 or "screen_grounding" not in P2: errs.append("p2")
        if not any(k in P3 for k in ["int8_bnb", "cpu_dynamic_int8", "fp16_reference"]): errs.append("p3")
        if "api_invocation_policy_sim" not in L or "continuous_cognition_sim" not in L: errs.append("local_analysis")
        if gp_used := GP.get("usage", {}).get("total_used_cu"):
            if gp_used <= 30.4: errs.append("gpu_ledger")
        if not REG.get("experiments"): errs.append("registry")
        if AND.get("agreement") != 1.0: errs.append("android_parity")
        if not list((ROOT / "TRAINING_CURVES").glob("*.csv")): errs.append("curves")
        with open(ROOT / "MODEL_COMPARISON.csv", encoding="utf-8") as fh: rows = list(csv.DictReader(fh))
        if len(rows) < 8: errs.append("model_csv")
        for fn in ["GEMMA_270M_RESEARCH_REPORT.md", "GEMMA_FINETUNING_REPORT.md", "QWEN_08B_COMPARISON.md", "JAPANESE_ENCODER_REPORT.md",
                   "BANTER_REWARD_MODEL_REPORT.md", "SCREEN_GROUNDING_REPORT.md", "API_INVOCATION_POLICY_REPORT.md", "CONTINUOUS_COGNITION_REPORT.md",
                   "QUANTIZATION_REPORT.md", "ANDROID_RUNTIME_REPORT.md", "FINAL_REPORT.md"]:
            txt = (ROOT / fn).read_text(encoding="utf-8")
            if "I will fill" in txt or "UNKNOWN_PLACEHOLDER" in txt: errs.append("placeholder:" + fn)
            if len(txt) < 800: errs.append("short:" + fn)
        TP = load(RD / "TOKEN_USAGE_LEDGER.json")
        if TP.get("usage", {}).get("total_measured_tokens") != 9103688: errs.append("token_ledger")
        if load(RD / "GPU_RESOURCE_LEDGER.json").get("usage", {}).get("stage_a8_gpu_cu") != GP.get("usage", {}).get("stage_a8_gpu_cu"): errs.append("stage_gpu_ledger_copy")
    except Exception as e:
        errs.append("exception:" + repr(e)[:200])
    if errs:
        print("A8_CHECK_FAIL", json.dumps(errs, ensure_ascii=False)); return 1
    print("A8_CHECK_OK", json.dumps({"gpu_used": GP["usage"]["total_used_cu"], "gpu_a8": GP["usage"]["stage_a8_gpu_cu"], "balance": GP["current_balance"]["balance_cu"],
        "models": len(rows), "experiments": len(REG["experiments"]), "android_agree": AND["agree"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

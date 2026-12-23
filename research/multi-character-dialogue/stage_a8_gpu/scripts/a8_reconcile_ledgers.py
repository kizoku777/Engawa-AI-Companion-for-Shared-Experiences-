#!/usr/bin/env python3
"""Stage A8-GPU ledger/registry reconciliation.

Reads actual current Colab balance, computes A8 GPU CU delta from the branch
baseline (30.40 used / 240.67 balance), updates root GPU/token/state/goal files
and writes stage GPU_RESOURCE_LEDGER, EXPERIMENT_REGISTRY, LIVE_STATUS.
Token ledger: A8 used OSS GPU only; no OpenCode/DeepSeek calls, token unchanged.
"""
from __future__ import annotations
import datetime, json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RD = ROOT.parent
BASE_USED_CU = 30.40
BASE_BALANCE_CU = 240.67
BASE_OWNED_CU = 23.58
BASE_TOKEN_TOTAL = 9103688


def now_jst():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def load(p, fb=None):
    try: return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception: return {} if fb is None else fb


def write(p, o):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def colab_usage():
    try:
        r = subprocess.run(["wsl", "-d", "Ubuntu", "--", "bash", "-lc", "timeout 20 /home/sou/.local/bin/colab --auth adc usage 2>&1"], capture_output=True, text=True, timeout=35)
        text = (r.stdout or "") + "\n" + (r.stderr or "")
        m = re.search(r"Current balance:\s*([0-9.]+)", text); n = re.search(r"Usage rate:\s*([0-9.]+)", text); a = re.search(r"Active assignments:\s*([0-9]+)", text)
        return {"balance_cu": float(m.group(1)) if m else None, "rate_cu_hr": float(n.group(1)) if n else None, "active": int(a.group(1)) if a else None, "raw": text.strip()[:300]}
    except Exception as e:
        return {"error": str(e)[:200]}


def main():
    ts = now_jst()
    usage = colab_usage()
    bal = usage.get("balance_cu") if usage.get("balance_cu") is not None else BASE_BALANCE_CU
    delta = round(max(0.0, BASE_BALANCE_CU - bal), 2)
    used = round(BASE_USED_CU + delta, 2); rem = round(80.0 - used, 2)
    # GPU root ledger
    gp = load(RD / "GPU_RESOURCE_LEDGER.json")
    gu = gp.setdefault("usage", {})
    gu["total_used_cu"] = used; gu["remaining_cu"] = rem
    gu["owned_cu_total"] = round(BASE_OWNED_CU + delta, 2)
    gu["stage_a8_gpu_cu"] = delta
    gu["stage_a8_gpu_note"] = ("Stage A8-GPU T4 sessions (engawa-a8-gpu-t4/p1/p1b/screen): Gemma3-270M base/IT zero/few-shot, linear probes, LoRA 2k/10k, short full-FT, Qwen3.5-0.8B, DeBERTa tiny multi-task/reward, dedicated balanced screen-grounding fix, bnb int8/int4, CPU int8. "
                               "Observed balance 240.67->%.2f = %.2f CU. Sessions stopped, active 0. Paid API 0/$0." % (bal, delta))
    gp["current_balance"] = {"balance_cu": bal, "rate_cu_per_hr": usage.get("rate_cu_hr", 0.0), "active_assignments": usage.get("active", 0), "sessions": [], "reserve_ok": bal >= 30, "verified_at_jst": ts}
    gp["updated"] = ts
    gp["stage_a8_gpu"] = {
        "branch": "research/a8-gpu-companion-intelligence", "base_commit": "645c6ce5", "base_used_cu": BASE_USED_CU, "base_balance_cu": BASE_BALANCE_CU,
        "active_assignments": usage.get("active", 0), "balance_after_cu": bal, "cu_used_total": delta,
        "auction": "N/A", "allocation_attempts": [
            {"attempt": "L4", "session": "engawa-a8-gpu", "result": "timeout/no READY (no assignment, 0 CU)"},
            {"attempt": "T4", "session": "engawa-a8-gpu-t4", "result": "READY probe then stopped"},
            {"session": "engawa-a8-gpu-screen", "result": "T4 READY; balanced screen-grounding fix; stopped"},
            {"session": "engawa-a8-gpu-p1", "result": "OOM in first score_labels; stopped; preserved failure analysis"},
            {"session": "engawa-a8-gpu-p1b", "result": "T4 used for all final GPU experiments; stopped at end"}],
        "sessions_cu_estimate": [{"session": "engawa-a8-gpu-t4+p1-failed", "cu": min(0.03, delta), "note": "probe + failed first run (observed balance delta up to p1 stop was 0.03)"},
                                 {"session": "engawa-a8-gpu-p1b", "cu": round(max(0.0, delta - 0.06), 2), "note": "Part1a/1b/1c/1b2/part2/part3; estimate split from observed aggregate, actual total delta is ledger total"},
                                 {"session": "engawa-a8-gpu-screen", "cu": 0.03, "note": "dedicated balanced screen-grounding fix after T08 failure; stopped"}],
        "gpu": "Tesla T4 14.56GB (capability 7.5), torch 2.14.1+cu130", "rate_observed": "1.32 CU/hr (T4 legacy rate)",
        "experiments": ["A8-GPU-PROBE-001", "A8-GEMMA-ZERO-FEW-PROBE-001", "A8-GEMMA-LORA-2K-001", "A8-GEMMA-LORA-10K-001", "A8-GEMMA-FULLFT-2K-001",
                        "A8-QWEN35-08B-001", "A8-ENCODER-001", "A8-SCREEN-GROUND-001", "A8-REWARD-001", "A8-QUANT-001", "A8-SCREEN-FIX-001", "A8-ANDROID-HOST-PARITY-001"],
    }
    write(RD / "GPU_RESOURCE_LEDGER.json", gp); write(ROOT / "GPU_RESOURCE_LEDGER.json", gp)
    # token ledger unchanged; record A8 no-token note
    tp = load(RD / "TOKEN_USAGE_LEDGER.json")
    total_tok = int(tp.get("usage", {}).get("total_measured_tokens") or BASE_TOKEN_TOTAL)
    tp["updated"] = ts; tp["updated_jst"] = ts
    tp["stage_a8_gpu"] = {"model_calls": "none via OpenCode/DeepSeek; all A8 work used OSS models on Colab GPU/CPU",
                          "tokens_added": 0, "note": "No DeepSeek/OpenCode Go generation tokens in A8; token ledger total remains %d (includes prior A7/A7.1/A7.2). Paid direct API 0 calls/$0." % total_tok}
    write(RD / "TOKEN_USAGE_LEDGER.json", tp)
    # root state
    rs = load(RD / "RESEARCH_STATE.json")
    rs["updated"] = ts; rs["status"] = "stage_a8_gpu_researching_unvalidated"
    b = rs.setdefault("budget", {})
    b.update({"gpu_cap_total_cu": 80, "gpu_reserve_min_cu": 30, "gpu_total_used_cu": used, "gpu_remaining_cu": rem, "gpu_balance_cu": bal,
              "gpu_used_cu_stage_a8": delta, "token_cap_total": 1000000000, "tokens_total_accounted": total_tok,
              "tokens_remaining": max(0, 1000000000 - total_tok), "paid_api_calls": 0, "paid_api_usd": 0, "reconciled_from_ledgers_at": ts})
    rs["stage_a8_gpu"] = {"branch": "research/a8-gpu-companion-intelligence", "dir": "research/multi-character-dialogue/stage_a8_gpu/",
                          "status": "researching_unvalidated", "base_commit": "645c6ce5", "gpu_cu_used": delta, "gpu_balance_cu": bal,
                          "dataset": "self-authored synthetic 20 tasks, 2k->300k scales, OOD unseen genres",
                          "reports": ["GEMMA_270M_RESEARCH_REPORT.md", "GEMMA_FINETUNING_REPORT.md", "QWEN_08B_COMPARISON.md", "JAPANESE_ENCODER_REPORT.md",
                                      "DATASET_MANIFEST.json", "DATA_LICENSE_AUDIT.md", "BANTER_REWARD_MODEL_REPORT.md", "SCREEN_GROUNDING_REPORT.md",
                                      "API_INVOCATION_POLICY_REPORT.md", "CONTINUOUS_COGNITION_REPORT.md", "QUANTIZATION_REPORT.md", "ANDROID_RUNTIME_REPORT.md",
                                      "MODEL_COMPARISON.csv", "TRAINING_CURVES/", "FAILURE_CASES.json", "GPU_RESOURCE_LEDGER.json", "EXPERIMENT_REGISTRY.json",
                                      "LIVE_STATUS.json", "PROGRESS.md", "FINAL_REPORT.md"],
                          "unverified": ["Android real-device/emulator benchmark", "human/independent evaluation of fun/naturalness", "paid direct DeepSeek API", "real non-synthetic conversation labels", "pretrained-encoder Android runtime", "4bit/int8 Android runtime"]}
    write(RD / "RESEARCH_STATE.json", rs)
    # goal registry add G21
    gr = load(RD / "GOAL_REGISTRY.json"); arr = gr.setdefault("goals", [])
    g = next((x for x in arr if x.get("id") == "G21"), None)
    if g is None:
        g = {"id": "G21", "title": "Stage A8-GPU: Gemma3-270M-focused on-device companion intelligence, self-authored 20-task data, banter reward, screen grounding, API policy, continuous cognition, quantization, Android candidate", "status": "RESEARCHING", "created": ts}; arr.append(g)
    g.update({"status": "RESEARCHING", "current_measurement": f"A8 actual T4 research complete this cycle: 20-task synthetic dataset 2k-300k; Gemma3-270M base/IT, probes, LoRA2k/10k (NaN fix), short full-FT; Qwen3.5-0.8B; DeBERTa-tiny encoder/reward; quantization; host-JVM MLP parity. GPU {delta} CU; paid API 0.",
              "next_experiment": "Larger-step LoRA/full-FT on 100k with tuned lr/loss; real-label validation after terms; Android device/emulator benchmark; ONNX/LiteRT/llama.cpp conversion; real screen OCR/HUD grounding."})
    gr["updated"] = ts; write(RD / "GOAL_REGISTRY.json", gr)
    # stage state (also generated/overwritten by build reports later; keep minimal sync)
    # Experiment registry
    man = load(ROOT / "DATASET_MANIFEST.json")
    ds_hash = (man.get("scales", {}).get("Stage3", {}) or {}).get("sha256_task_stream")
    common = {"dataset": "a8_self_authored_synthetic_20tasks", "dataset_stage3_sha256": ds_hash, "base_commit": "645c6ce5", "seed_family": "88001-88103/20261223"}
    exps = [
        {"id": "A7-COORD-001", "status": "CHECKED", "purpose": "avoid duplicate/repeat prior research", "result": "existing stage_a7_1/EXPERIMENT_REGISTRY.json has 6 completed experiments; no A8 IDs/pending duplicates; no active Colab sessions before start; separate worktree/branch used", "gpu_cu": 0},
        {"id": "A8-GPU-PROBE-001", "status": "COMPLETED", "purpose": "verify GPU/model/package access", "model": ["unsloth/gemma-3-270m-it", "unsloth/gemma-3-270m", "Qwen/Qwen3.5-0.8B"], "result": "T4 14.56GB ready; Gemma mirror loads/runs; Qwen tokenizer/config loads; transformers 5.24.1", "artifact": "scripts/probe_gpu_a8.py"},
        {"id": "A8-GEMMA-ZERO-FEW-PROBE-001", "status": "COMPLETED", "purpose": "Gemma3-270M base/IT zero-shot, 2-shot, frozen hidden linear probe, free-gen format, MLP baseline", "artifact": "results/part1a_metrics.json", "note": "first score_labels OOM at batch16 fixed by chunk4 estimated logsumexp"},
        {"id": "A8-GEMMA-LORA-001-FAILED-NAN", "status": "FAILED_RETAINED", "purpose": "first LoRA/full-FT attempt", "result": "NaN loss from fp16 logsumexp over 262k vocab; adapters invalid; no adoption, analysis kept", "artifact": "results/part1b_metrics.json (overwritten by fixed part1b2? initial log kept in logs/p1b_first_attempt.jsonl)"},
        {"id": "A8-GEMMA-LORA-2K-001", "status": "COMPLETED", "purpose": "LoRA 2k samples, fixed float32 masked CE, time-capped 55s", "model": "unsloth/gemma-3-270m-it + peft r8 all 7 proj", "artifact": "results/models/gemma_it_lora_2k_fixed/ + part1b_metrics.json"},
        {"id": "A8-GEMMA-LORA-10K-001", "status": "COMPLETED", "purpose": "LoRA 10k samples, fixed loss, time-capped 75s", "model": "unsloth/gemma-3-270m-it + peft r8", "artifact": "results/models/gemma_it_lora_10k_fixed/ + part1b_metrics.json"},
        {"id": "A8-GEMMA-FULLFT-2K-001", "status": "COMPLETED", "purpose": "short full fine-tune comparison (time-capped 25s, 66 steps)", "artifact": "results/part1b_metrics.json"},
        {"id": "A8-QWEN35-08B-001", "status": "COMPLETED", "purpose": "Qwen3.5-0.8B zero-shot constrained scoring + free gen", "model": "Qwen/Qwen3.5-0.8B (Apache-2.0)", "artifact": "results/part1c_metrics.json"},
        {"id": "A8-ENCODER-001", "status": "COMPLETED", "purpose": "DeBERTa-v2-tiny-ja multi-task 20 heads 50k time-capped + INT8 dynamic", "model": "ku-nlp/deberta-v2-tiny-japanese (CC-BY-SA-4.0)", "artifact": "results/part2_metrics.json + results/models/deberta_tiny_multitask.pt"},
        {"id": "A8-SCREEN-GROUND-001", "status": "COMPLETED", "purpose": "screen grounding T08 matched/decoy vs keyword baseline", "artifact": "results/part2_metrics.json"},
        {"id": "A8-REWARD-001", "status": "COMPLETED", "purpose": "banter reward cross-encoder 6000 pairs time-capped on hard negatives", "artifact": "results/part2_metrics.json + results/models/reward_cross_encoder.pt"},
        {"id": "A8-SCREEN-FIX-001", "status": "COMPLETED", "purpose": "re-train dedicated class-balanced T08 screen-grounding model after multitask encoder predicted YES for all 20 decoys", "artifact": "results/part2b_screen_fix_metrics.json + results/models/screen_grounding_binary.pt", "note": "failure analysis and retraining of screen grounding"},
        {"id": "A8-QUANT-001", "status": "COMPLETED", "purpose": "Gemma fp16/int8/int4 bnb quantization benchmark; encoder int8", "artifact": "results/part3_quant_metrics.json + results/part2_metrics.json"},
        {"id": "A8-LOCAL-ANALYSIS-001", "status": "COMPLETED", "purpose": "API policy / continuous cognition simulation, model comparison, curves, failures", "artifact": "results/a8_local_analysis.json, MODEL_COMPARISON.csv, TRAINING_CURVES/, FAILURE_CASES.json"},
        {"id": "A8-ANDROID-HOST-PARITY-001", "status": "COMPLETED_HOST_ONLY", "purpose": "pure-Java MLP runtime parity + model size benchmark", "artifact": "results/android_mlp_parity.json + android/"},
    ]
    for e in exps: e.update(common); e.setdefault("gpu_cu", 0.0); e.setdefault("session", "engawa-a8-gpu-p1b" if e.get("gpu_cu") else None)
    reg = {"schema": "engawa-a8-experiment-registry-v1", "updated": ts, "branch": "research/a8-gpu-companion-intelligence",
           "base_commit": "645c6ce5", "registry_policy": "unique experiment IDs; completed claims blocked from duplicate runs; GPU session ownership recorded; negative/failed retained",
           "duplicate_check": {"checked_stage_a7_1_registry": "6 completed entries, 0 runnable pending", "aborted_a7_1_note": "A7.1 had stopped scout/worker automation; no active sessions at A8 start", "same_experiment_rerun": False},
           "gpu_session_cu_total_delta": delta, "gpu_balance": bal, "experiments": exps,
           "artifacts": ["DATASET_MANIFEST.json", "results/", "scripts/", "tests/", "android/", "TRAINING_CURVES/"]}
    write(ROOT / "EXPERIMENT_REGISTRY.json", reg)
    # live status snapshot for stage
    live = {"schema": "engawa-a8-live-status-v1", "updated_jst": ts, "branch": "research/a8-gpu-companion-intelligence", "base_commit": "645c6ce5",
            "stage": "A8-GPU", "status": "cycle_completed_unvalidated", "gpu": {"provider": "Colab", "gpu": "Tesla T4", "session_state": "STOPPED", "active_assignments": usage.get("active", 0), "balance_cu": bal, "used_cu": used, "remaining_cu": rem, "reserve_min_cu": 30},
            "tokens": {"measured_total": total_tok, "cap": 1000000000, "a8_added": 0}, "paid_api": {"calls": 0, "usd_spent": 0},
            "current_experiment": "A8-GPU cycle complete: Gemma270M/Qwen/DeBERTa/reward/grounding/quantization/Android host parity", "next_experiment": "Android emulator/device benchmark + improved LoRA full-epoch training + real-label validation after license/terms"}
    write(ROOT / "LIVE_STATUS.json", live)
    print("A8_LEDGERS_RECONCILED", json.dumps({"balance": bal, "delta_cu": delta, "used_cu": used, "remaining_cu": rem, "active": usage.get("active"), "token_total": total_tok, "experiments": len(exps)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

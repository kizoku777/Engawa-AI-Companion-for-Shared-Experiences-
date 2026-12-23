#!/usr/bin/env python3
"""Stage A8-GPU local CPU analysis: API policy & continuous-cognition simulation,
model comparison CSV, training curves, failure-case collection.

All API/token savings and schedule simulations are SIMULATIONS over measured model
metrics/predictions + A7.2 measured token model; no paid API is called.
"""
from __future__ import annotations
import csv
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RES = ROOT / "results"
A72 = ROOT.parent / "stage_a7_2" / "results"


def load(p, fb=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return {} if fb is None else fb


def write_csv(path, rows, cols):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c) for c in cols})


def token_model():
    x = load(A72 / "a7_extra.json")
    bm = x.get("api_optimization", {}).get("batch_token_model", {})
    a = float(bm.get("a", 0) or 0); b = float(bm.get("b", 0) or 0)
    if a <= 0 or b <= 0:
        a, b = 1368.6, 137.5
    return a, b, bm.get("n_fit")


def main():
    P1A = load(RES / "part1a_metrics.json")
    P1B = load(RES / "part1b_metrics.json")
    P1C = load(RES / "part1c_metrics.json")
    P2 = load(RES / "part2_metrics.json")
    P3 = load(RES / "part3_quant_metrics.json")
    P2B = load(RES / "part2b_screen_fix_metrics.json")
    preds = load(RES / "encoder_predictions.json", [])
    a_tok, b_tok, nfit = token_model()
    local = {"schema": "engawa-a8-local-analysis-v1", "token_model": {"a": a_tok, "b": b_tok, "n_fit": nfit, "source": "stage_a7_2 a7_extra api_optimization.batch_token_model"},
             "note": "All policy/schedule savings are simulations; no paid DeepSeek API calls; on-device measured only on T4/Colab CPU host, not Motorola edge 40."}
    # -------- API invocation policy simulation --------
    by_state = defaultdict(dict)
    for p in preds:
        by_state[p["state_id"]][p["task"]] = p
    states = sorted(by_state)
    nstates = len(states)
    if nstates:
        def state_vals(sid):
            d = by_state[sid]
            t10 = d.get("T10_api_call_needed", {}); t04 = d.get("T04_user_direct_question", {}); t11 = d.get("T11_batch_size", {})
            call = t10.get("pred") == "CALL"
            try: batch = int(t11.get("pred", "0"))
            except Exception: batch = 1 if call else 0
            if call and batch <= 0: batch = 1
            true_q = t04.get("label") == "YES"
            conf = min(float(t10.get("confidence", 0.5)), float(t04.get("confidence", 0.5)))
            return {"call": call, "batch": max(0, min(8, batch)), "true_q": true_q, "conf": conf,
                    "split": t10.get("split", "iid"), "genre": d.get("T01_speak_now", {}).get("genre", "")}
        vals = {sid: state_vals(sid) for sid in states}
        q_total = sum(1 for v in vals.values() if v["true_q"])
        def eval_policy(name, call_fn, batch_fn=None):
            calls = 0; tokens = 0.0; q_called = 0; splits = defaultdict(lambda: [0, 0, 0.0])
            for sid, v in vals.items():
                c = bool(call_fn(v)); calls += int(c)
                if c:
                    b = batch_fn(v) if batch_fn else max(1, v["batch"])
                    tokens += a_tok + b_tok * max(1, min(8, b))
                if v["true_q"] and c: q_called += 1
                sp = splits[v["split"]]; sp[0] += 1; sp[1] += int(c); sp[2] += (a_tok + b_tok * max(1, min(8, batch_fn(v) if batch_fn else v["batch"]))) if c else 0.0
            return {"policy": name, "states": nstates, "calls": calls, "call_rate": round(calls / nstates, 4),
                    "tokens": round(tokens, 1), "tokens_per_state": round(tokens / nstates, 1),
                    "true_user_question_states": q_total, "true_user_questions_api_called": q_called,
                    "explicit_question_api_coverage": round(q_called / max(1, q_total), 4),
                    "by_split": {k: {"states": v[0], "calls": v[1], "call_rate": round(v[1] / max(1, v[0]), 4), "tokens": round(v[2], 1)} for k, v in splits.items()}}
        base_fixed4 = {"calls": nstates, "tokens": round(nstates * (a_tok + 4 * b_tok), 1), "call_rate": 1.0, "explicit_question_api_coverage": 1.0}
        learned = eval_policy("encoder_gate_T10_pred_with_T11_batch", lambda v: v["call"])
        thresholds = []
        for t in [0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90]:
            pol = eval_policy(f"encoder_gate_plus_fallback_conf_lt_{t:.2f}", lambda v, t=t: v["call"] or v["conf"] < t)
            pol["fallback_calls"] = pol["calls"] - learned["calls"]
            pol["call_reduction_vs_fixed4"] = round(1 - pol["call_rate"], 4)
            pol["token_reduction_vs_fixed4"] = round(1 - pol["tokens"] / max(1.0, base_fixed4["tokens"]), 4)
            thresholds.append(pol)
        for pol in [learned]:
            pol["call_reduction_vs_fixed4"] = round(1 - pol["call_rate"], 4)
            pol["token_reduction_vs_fixed4"] = round(1 - pol["tokens"] / max(1.0, base_fixed4["tokens"]), 4)
        best_cov = [p for p in thresholds if p["explicit_question_api_coverage"] >= 0.98]
        chosen = max(best_cov, key=lambda p: p["call_reduction_vs_fixed4"]) if best_cov else max(thresholds, key=lambda p: p["explicit_question_api_coverage"])
        local["api_invocation_policy_sim"] = {
            "baseline_always_call_fixed4": base_fixed4,
            "learned_gate": learned, "threshold_fallback_sweep": thresholds,
            "chosen_policy_98pct_coverage": chosen,
            "targets": {"calls_reduction_ge_50pct": chosen["call_reduction_vs_fixed4"] >= 0.50,
                        "tokens_reduction_ge_30pct": chosen["token_reduction_vs_fixed4"] >= 0.30,
                        "explicit_question_coverage_ge_98pct": chosen["explicit_question_api_coverage"] >= 0.98},
            "targets_note": "Coverage means API was invoked for states whose true T04 is YES; actual DeepSeek answer quality is not measured and remains UNVERIFIED. T04 includes direct_question + call in generator.",
        }
        # -------- Continuous cognition schedule simulation --------
        enc_ms_gpu = P2.get("encoder", {}).get("gpu_batch1_p50_ms")
        enc_ms_cpu = P2.get("encoder", {}).get("cpu_host_batch1_p50_ms")
        gemma_ms = (P1A.get("gemma_it_zero_shot") or {}).get("ms_per_sample")
        gemma_probe_ms = (P1A.get("gemma_it_linear_probe") or {}).get("extract_ms_eval")
        if gemma_probe_ms and eval:
            gemma_probe_ms = gemma_probe_ms / max(1, P1A.get("eval", {}).get("samples_total", 400))
        # 30-min session virtual events every 20s = 90 events
        pool = [vals[s] for s in states]
        evals_sched = {"event_only": 90, "poll_1s": 1800, "poll_3s": 600, "poll_5s": 360, "poll_10s": 180}
        # dynamic: event + extra checks at 1s while active (pred call or low confidence) for 10s
        dyn = 90; active_left = 0
        for i in range(90):
            v = pool[i % len(pool)]
            if active_left > 0:
                # 10 extra polls during preceding 10s
                dyn += 10; active_left -= 1
            elif v["call"] or v["conf"] < 0.7:
                active_left = 10
        evals_sched["dynamic_1to10s"] = dyn
        api_learned_rate = learned["call_rate"]
        sched_rows = []
        for name, evals in evals_sched.items():
            # poll_delay = interval/2 for polling; event_only/dynamic ~0 (dynamic may add <=1s delay)
            interval = {"event_only": 0.0, "poll_1s": 1.0, "poll_3s": 3.0, "poll_5s": 5.0, "poll_10s": 10.0, "dynamic_1to10s": 0.5}[name]
            sched_rows.append({"schedule": name, "window_min": 30, "model_evaluations_30min": evals,
                               "model_evaluations_per_hour": round(evals * 2, 1),
                               "sim_model_time_s_30min_gpu_t4_encoder_ms": round(evals * (enc_ms_gpu or 0) / 1000, 3) if enc_ms_gpu else None,
                               "sim_model_time_s_30min_cpu_host_encoder_ms": round(evals * (enc_ms_cpu or 0) / 1000, 3) if enc_ms_cpu else None,
                               "mean_event_response_delay_s_sim": interval,
                               "api_calls_30min_sim": round(90 * api_learned_rate, 1),
                               "note": "simulation using measured per-call forward latency; polling schedules evaluate model even without new events; not Android"})
        # hierarchy L0-L4 component summary + cascade estimate
        eval_by_conf = [v for v in pool if not v["conf"] >= 0.7]
        fallback_rate = len(eval_by_conf) / max(1, len(pool))
        local["continuous_cognition_sim"] = {
            "schedules_30min": sched_rows,
            "measured_components": {"encoder_gpu_batch1_p50_ms": enc_ms_gpu, "encoder_cpu_host_batch1_p50_ms": enc_ms_cpu,
                                    "gemma_it_score_ms_per_sample_t4": gemma_ms, "gemma_it_probe_extract_ms_per_sample_t4": round(gemma_probe_ms, 2) if gemma_probe_ms else None,
                                    "mlp_gpu_batch1_p50_ms": (P1A.get("mlp_baseline") or {}).get("gpu_batch1_p50_ms"),
                                    "mlp_cpu_host_batch1_p50_ms": (P1A.get("mlp_baseline") or {}).get("cpu_host_batch1_p50_ms")},
            "hierarchy": [{"level": "L0", "component": "rule/state machine", "measured": "ASCII/A7 Arbiter tests 45/45 (host JVM); no new GPU cost"},
                          {"level": "L1", "component": "MLP h64 9,660 params (~38KB fp32/10KB int8)", "measured_accuracy_ood": (P1A.get("mlp_baseline") or {}).get("ood_mean_task_accuracy"), "latency": "see measured_components"},
                          {"level": "L2", "component": "DeBERTa-v2-tiny-ja multi-task encoder", "measured_accuracy_ood": (P2.get("encoder") or {}).get("ood_accuracy"), "latency": "see measured_components"},
                          {"level": "L3", "component": "Gemma 3 270M IT (scoring/probe)", "measured_accuracy_ood": (P1A.get("gemma_it_zero_shot") or {}).get("ood_accuracy"), "note": "weak zero-shot; LoRA/full-FT limited steps; not adopted as classifier"},
                          {"level": "L4", "component": "DeepSeek API", "note": "0 paid calls in A8; policy coverage simulated only"}],
            "cascade_simulation": {"low_confidence_threshold": 0.7, "fraction_to_L3_fallback_encoder": round(fallback_rate, 4),
                                   "note": "assuming L2 encoder handles >=0.7 confidence; cost/L3 latency measured on T4 but L3 routing accuracy not evaluated per-state; API calls follow chosen policy."},
            "note": "Simulated on 50 eval states repeated to 90 event slots; accuracy/latency extrapolation to Android/other sessions UNVERIFIED.",
        }
    # -------- Model comparison CSV --------
    rows = []
    def add(name, split, n, acc, iid, ood, params_m=None, size_mb=None, lat_ms=None, hardware="T4", finetune="none", notes=""):
        rows.append({"model": name, "task_setting": split, "n_eval": n, "accuracy": acc, "iid_accuracy": iid, "ood_accuracy": ood,
                     "params_M": params_m, "size_MB": size_mb, "latency_ms": lat_ms, "hardware": hardware, "finetune": finetune, "notes": notes})
    if P1A:
        mlp = P1A.get("mlp_baseline", {})
        add("MLP_shared_h64_A8", "20-task 24-feat", 1000, (mlp.get("mean_task_accuracy") if "mean_task_accuracy" in mlp else mlp.get("iid_mean_task_accuracy")), mlp.get("iid_mean_task_accuracy"), mlp.get("ood_mean_task_accuracy"), mlp.get("params", 0) / 1e6, mlp.get("size_fp32_kb", 0) / 1024, mlp.get("gpu_batch1_p50_ms"), "T4 GPU / CPU host", "supervised 5000 states x20", "baseline weak-label classifier")
        for tag, key in [("Gemma3_270M_Base", "gemma_base_zero_shot"), ("Gemma3_270M_IT", "gemma_it_zero_shot")]:
            v = P1A.get(key, {})
            add(tag + "_zero_shot_constrained", "20-task", v.get("n"), v.get("accuracy"), v.get("iid_accuracy"), v.get("ood_accuracy"), v.get("params_M"), v.get("size_fp16_MB"), v.get("ms_per_sample"), "T4 GPU", "none", "mean label logprob choice over allowed tokens")
        fg = P1A.get("gemma_it_free_gen", {}); add("Gemma3_270M_IT_zero_shot_freegen", "free control token", fg.get("n"), fg.get("accuracy_free_gen"), None, None, 0.268, 536, fg.get("latency_ms_per_sample_mean"), "T4 GPU", "none", f"valid format rate={fg.get('valid_token_format_rate')}")
        fs = P1A.get("gemma_it_few_shot_2shot", {}); add("Gemma3_270M_IT_fewshot_2shot", "20-task", fs.get("n"), fs.get("accuracy"), fs.get("iid_accuracy"), fs.get("ood_accuracy"), 0.268, 536, fs.get("ms_per_sample"), "T4 GPU", "2-shot prompt", "constrained scoring")
        for tag, key in [("Base", "gemma_base_linear_probe"), ("IT", "gemma_it_linear_probe")]:
            v = P1A.get(key, {}); add(f"Gemma3_270M_{tag}_linear_probe", "20-task linear probe 640-dim", v.get("n") or 400, v.get("accuracy"), v.get("iid_accuracy"), v.get("ood_accuracy"), v.get("probe_params", 0) / 1e6, "probe tiny; backbone 536MB", v.get("extract_ms_eval"), "T4 GPU", "linear probe 50 states", f"hidden={v.get('hidden_size')}")
    if P1B:
        for key, name in [("lora_2k", "lora_2k_fixed"), ("lora_10k", "lora_10k_fixed"), ("full_ft_2k", "full_ft_2k_short")]:
            v = P1B.get(key, {}); ev = v.get("eval_scoring") or v.get("eval_scoring_subset200") or v.get("eval_scoring_subset200_iid_only") or {}
            add(f"Gemma3_270M_IT_{name}", "20-task" + ("" if key != "full_ft_2k" else " subset200"), ev.get("n"), ev.get("accuracy"), ev.get("iid_accuracy"), ev.get("ood_accuracy"),
                0.268 + (v.get("trainable_params", 0) / 1e6 if key != "full_ft_2k" else 0), (v.get("adapter_bytes", 0) / 1048576 if key != "full_ft_2k" else 536), ev.get("ms_per_sample"), "T4 GPU", key, f"steps={v.get('train', {}).get('steps')} examples={v.get('train', {}).get('examples_seen')} wall_s={v.get('train', {}).get('wall_s')} free_valid={v.get('free_gen', {}).get('valid_token_format_rate')}")
    if P1C and P1C.get("zero_shot_scoring"):
        q = P1C["zero_shot_scoring"]; add("Qwen3.5-0.8B_zero_shot", "20-task", q.get("n"), q.get("accuracy"), q.get("iid_accuracy"), q.get("ood_accuracy"), P1C.get("params_M"), P1C.get("size_fp16_MB"), q.get("ms_per_sample"), "T4 GPU", "none", f"class={P1C.get('load_class')}; free_valid={P1C.get('free_gen', {}).get('valid_token_format_rate')}")
    if P1C and P1C.get("error"): rows.append({"model": "Qwen3.5-0.8B", "task_setting": "load_error", "notes": str(P1C.get("error"))[:300], "hardware": "T4 GPU"})
    if P2:
        e = P2.get("encoder", {}); add("DeBERTa_v2_tiny_ja_multitask", "20-task", e.get("n"), e.get("accuracy"), e.get("iid_accuracy"), e.get("ood_accuracy"), e.get("params_M"), e.get("size_fp32_MB"), e.get("gpu_batch1_p50_ms"), "T4 GPU / CPU host", f"time-capped {e.get('train', {}).get('samples_seen')} samples", f"macro_ood={e.get('macro_ood_task_accuracy')}; cpu_ms={e.get('cpu_host_batch1_p50_ms')}")
        r = P2.get("reward_model", {}); ri = r.get("eval_iid", {}); ro = r.get("eval_hard_ood", {})
        add("Reward_CrossEncoder_DeBERTa_tiny", "pairwise preference", ri.get("n"), ri.get("accuracy"), ri.get("accuracy"), ro.get("accuracy"), r.get("params", 0) / 1e6, r.get("size_fp32_MB"), ro.get("ms_per_pair_ms"), "T4 GPU", "time-capped", f"hard_neg per-type={ro.get('per_negative_type_accuracy')}")
        add("Reward_heuristic_baseline", "pairwise preference", r.get("heuristic_baseline_iid", {}).get("n"), r.get("heuristic_baseline_iid", {}).get("accuracy"), r.get("heuristic_baseline_iid", {}).get("accuracy"), r.get("heuristic_baseline_hard_ood", {}).get("accuracy"), None, None, None, "CPU", "none")
        add("Random_baseline", "pairwise preference", 2, 0.5, 0.5, 0.5, None, None, None, "n/a", "none")
        sg = P2.get("screen_grounding", {}); add("ScreenGrounding_encoder_T08", "matched/decoy T08", (sg.get("t08_encoder") or {}).get("n"), (sg.get("t08_encoder") or {}).get("accuracy"), None, None, e.get("params_M"), e.get("size_fp32_MB"), None, "T4 GPU", "same encoder", f"decoy_false_hit={(sg.get('t08_encoder') or {}).get('decoy_false_hit_rate')}")
        add("ScreenGrounding_keyword_baseline_T08", "matched/decoy T08", (sg.get("t08_keyword_baseline") or {}).get("n"), (sg.get("t08_keyword_baseline") or {}).get("accuracy"), None, None, None, None, None, "CPU", "none", f"decoy_false_hit={(sg.get('t08_keyword_baseline') or {}).get('decoy_false_hit_rate')}")
        if P2B:
            add("ScreenGrounding_encoder_initial_multitask", "T08 50 eval", (sg.get("t08_encoder") or {}).get("n"), (sg.get("t08_encoder") or {}).get("accuracy"), None, None, e.get("params_M"), e.get("size_fp32_MB"), None, "T4 GPU", "shared multitask", f"matched={(sg.get('t08_encoder') or {}).get('matched_accuracy')} decoy_fpr={(sg.get('t08_encoder') or {}).get('decoy_false_hit_rate')} (FAILED decoys)")
            add("ScreenGrounding_balanced_retrain_fix", "T08 200 eval (100iid+100ood)", P2B.get("n"), P2B.get("accuracy"), (P2B.get("per_split") or {}).get("iid", {}).get("accuracy"), (P2B.get("per_split") or {}).get("ood", {}).get("accuracy"), 7.7, 29.4, None, "T4 GPU", f"balanced {P2B.get('train',{}).get('steps')} steps", f"matched={P2B.get('matched_accuracy')} decoy_fpr={P2B.get('decoy_false_hit_rate')}; keyword acc={(P2B.get('keyword_baseline') or {}).get('accuracy')}")
        qz = P2.get("quantization", {}); add("DeBERTa_tiny_int8_dynamic_CPU", "60-sample subset", qz.get("subset_n"), qz.get("int8_accuracy"), None, None, e.get("params_M"), round((qz.get("encoder_int8_dynamic_state_bytes") or 0) / 1048576, 2), qz.get("int8_cpu_ms_per_sample"), "CPU host (Colab)", "dynamic int8 Linear", f"fp32_accuracy={qz.get('fp32_accuracy')} bytes_ratio={qz.get('size_ratio')}")
    if P3:
        fp = P3.get("fp16_reference", {}); add("Gemma3_270M_IT_fp16_reference", "120-sample quant subset", fp.get("n"), fp.get("accuracy"), fp.get("iid_accuracy"), fp.get("ood_accuracy"), 0.268, 536, fp.get("latency_ms_per_sample"), "T4 GPU", "none", "same subset baseline")
        for key, name, size in [("int8_bnb", "Gemma3_270M_IT_int8_bnb", 268), ("int4_nf4_bnb", "Gemma3_270M_IT_int4_nf4_bnb", 134)]:
            v = P3.get(key, {})
            if v and "error" not in v:
                add(name, "120-sample quant subset", v.get("n"), v.get("accuracy"), v.get("iid_accuracy"), v.get("ood_accuracy"), 0.268, size, v.get("latency_ms_per_sample"), "T4 GPU", key, f"peak_vram_MB={v.get('vram_peak_MB')} est_size_MB")
            elif v:
                rows.append({"model": name, "task_setting": "error", "notes": v.get("error", "")[:260], "hardware": "T4 GPU"})
        cq = P3.get("cpu_dynamic_int8", {})
        if cq and "error" not in cq and "not_run" not in cq:
            add("Gemma3_270M_IT_int8_dynamic_CPU", "10-sample quant subset", cq.get("n"), cq.get("accuracy"), cq.get("iid_accuracy"), cq.get("ood_accuracy"), 0.268, cq.get("state_dict_disk_MB"), cq.get("latency_ms_per_sample_cpu_host"), "CPU host", "dynamic int8 Linear", cq.get("note", ""))
    cols = ["model", "task_setting", "n_eval", "accuracy", "iid_accuracy", "ood_accuracy", "params_M", "size_MB", "latency_ms", "hardware", "finetune", "notes"]
    write_csv(ROOT / "MODEL_COMPARISON.csv", rows, cols)
    local["model_comparison_rows"] = len(rows)

    # -------- Training curves directory --------
    curves_dir = ROOT / "TRAINING_CURVES"; curves_dir.mkdir(exist_ok=True)
    def write_curve(name, curve):
        if not curve: return
        write_csv(curves_dir / f"{name}.csv", curve, list(curve[0].keys()))
        (curves_dir / f"{name}.json").write_text(json.dumps(curve, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_curve("mlp_baseline_history", (P1A.get("mlp_baseline") or {}).get("history", []))
    write_curve("gemma_lora_2k", ((P1B.get("lora_2k") or {}).get("train") or {}).get("curve", []))
    write_curve("gemma_lora_10k", ((P1B.get("lora_10k") or {}).get("train") or {}).get("curve", []))
    write_curve("gemma_full_ft_2k", ((P1B.get("full_ft_2k") or {}).get("train") or {}).get("curve", []))
    write_curve("encoder_multitask", (P2.get("encoder") or {}).get("train", {}).get("curve", []))
    write_curve("reward_cross_encoder", (P2.get("reward_model") or {}).get("train", {}).get("curve", []))
    local["training_curves"] = sorted(p.name for p in curves_dir.glob("*.csv"))

    # -------- Failure cases aggregate --------
    fails = {"schema": "engawa-a8-failure-cases-v1", "note": "Automatic wrong predictions / generation format failures / OOD failures from A8 actual GPU runs; synthetic task labels; not human evaluation.", "by_model": {}}
    for srcname, obj in [("part1a", P1A), ("part1b", P1B), ("part2", P2)]:
        for f in obj.get("failures", []):
            m = f.get("model", "unknown")
            fails["by_model"].setdefault(m, [])
            if len(fails["by_model"][m]) < 15:
                fails["by_model"][m].append(f)
    def add_fail(model, items, limit=10):
        if not items: return
        fails["by_model"].setdefault(model, [])
        for it in items:
            if len(fails["by_model"][model]) < limit: fails["by_model"][model].append(it)
    # part1a records some errors already in failures; add per-model errors from metrics if absent
    for key in ["gemma_it_zero_shot", "gemma_it_linear_probe", "gemma_base_zero_shot", "gemma_base_linear_probe", "mlp_baseline"]:
        v = P1A.get(key, {})
        if v.get("errors"): add_fail(key, v["errors"], 12)
    if P1A.get("gemma_it_few_shot_2shot", {}).get("errors"): add_fail("gemma_it_few_shot_2shot", P1A["gemma_it_few_shot_2shot"]["errors"], 8)
    if P1B:
        for key in ["lora_2k", "lora_10k"]:
            ev = (P1B.get(key) or {}).get("eval_scoring", {})
            if ev.get("errors"): add_fail(f"gemma_it_{key}", ev["errors"], 10)
            fg = (P1B.get(key) or {}).get("free_gen", {})
            ex = [o for o in fg.get("examples", []) if not o.get("valid_token_format") or not o.get("correct")][:8]
            if ex: add_fail(f"gemma_it_{key}_freegen", ex, 8)
        for k in ["lora_2k", "lora_10k", "full_ft_2k"]:
            if not P1B.get(k): fails["by_model"].setdefault("missing_" + k, [])
    if P1C.get("zero_shot_scoring", {}).get("errors"): add_fail("qwen3_5_0_8b_zero", P1C["zero_shot_scoring"]["errors"], 10)
    if P2.get("encoder", {}).get("errors"): add_fail("encoder_multitask", P2["encoder"]["errors"], 15)
    if P2.get("reward_model", {}).get("eval_hard_ood", {}).get("errors"): add_fail("reward_cross_encoder", P2["reward_model"]["eval_hard_ood"]["errors"], 15)
    if P2.get("screen_grounding", {}).get("examples_errors"): add_fail("screen_grounding", P2["screen_grounding"]["examples_errors"], 10)
    if P2B.get("errors"): add_fail("screen_grounding_balanced_fix", P2B["errors"], 10)
    fails["count"] = sum(len(v) for v in fails["by_model"].values())
    (ROOT / "FAILURE_CASES.json").write_text(json.dumps(fails, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    local["failure_models"] = {k: len(v) for k, v in fails["by_model"].items()}
    (RES / "a8_local_analysis.json").write_text(json.dumps(local, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A8_LOCAL_ANALYSIS_DONE", json.dumps({"model_rows": len(rows), "api_policy": {k: local.get("api_invocation_policy_sim", {}).get(k) for k in ["learned_gate", "chosen_policy_98pct_coverage"]}, "failure_count": fails["count"], "curves": local["training_curves"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

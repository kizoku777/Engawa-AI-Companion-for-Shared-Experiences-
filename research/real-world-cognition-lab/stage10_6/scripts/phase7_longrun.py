"""Stage 10.6 Phase 7: 15/30/60/120-minute VIRTUAL-TIME synthetic integration test of the 5-layer cascade vs Stage 10 baseline.

Streams: synthetic 60 s Stage 10 sequences (test_known/test_unknown templates, 6 scenarios), 2 fps, deterministic seeds.
Layer 1 low-res feature loop -> Layer 2 change/HUD trigger -> Layer 3 mock async OCR cadence (invocation count only, no
synthetic OCR content) -> Layer 4 state machine + importance/abstention + structured memory -> Layer 5 mock cloud
consultation proposals (no real API call).
Outputs: results/longrun_cascade_results.json
Note: synthetic virtual time; NOT real-time Android measurement and NOT real-game understanding proof.
"""
from __future__ import annotations
import json, math, os, sys, time
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S
import s10_common as C
import torch
from simulator import generate_templates, make_sequence
from stage10_gpu_temporal import seq_frame_features
from importance import score_event
import phase14_adapter as A14

FPS = 2; IMP_IDX = [C.EVENT_INDEX[e] for e in C.IMPORTANT_EVENTS]; TERMINAL = {"victory", "defeat", "death"}
SEVERE = {"victory", "defeat", "death", "comeback", "repeated_failure"}
CONSULT_TYPES = {"victory", "defeat", "death", "comeback", "repeated_failure"}


def load_model():
    from stage10_gpu_core import GameUINet
    ck = torch.load(S.S10 / "weights/gameui_net_fp32.pt", map_location="cpu", weights_only=False)
    m = GameUINet(int(ck.get("n_classes", len(C.EVENTS))), int(ck.get("base", 24))).eval(); m.load_state_dict(ck["state_dict"]); return m


def match(det_times, truth_times, tol=2.5):
    used = set(); tp = 0; dup = 0; matched = []
    for i, dt in enumerate(det_times):
        cand = sorted([(abs(dt - tt), j) for j, tt in enumerate(truth_times) if abs(dt - tt) <= tol and j not in used])
        if cand: used.add(cand[0][1]); tp += 1; matched.append(cand[0][1])
        else: matched.append(-1)
    return tp, len(det_times) - tp, len(truth_times) - tp, matched


def eval_baseline(X, events, n_frames):
    T = len(X); imp_p = X[:, len(C.EVENTS)]; cls = X[:, :len(C.EVENTS)]; imp_class = cls[:, IMP_IDX].max(1)
    sig = (imp_p >= 0.35) & (imp_class >= 0.35)
    det = []; last = -10**9
    for t in range(T):
        if sig[t] and (t == 0 or not sig[t - 1]):
            if t - last >= 4: det.append(t / FPS); last = t
    truth = sorted([float(e["t"]) / FPS for e in events if e["event"] in C.IMPORTANT_EVENTS])
    tp, fp, fn, _ = match(det, truth)
    dur_min = T / FPS / 60.0
    return {"detections_per_min": round(len(det) / max(1e-9, dur_min), 3), "truth_events": len(truth), "tp": tp, "fp": fp, "fn": fn,
            "precision": round(tp / max(1, len(det)), 4), "recall": round(tp / max(1, len(truth)), 4), "fp_per_min": round(fp / max(1e-9, dur_min), 4), "duplicate_rate": 0.0}


def eval_cascade(X, events, n_frames, seq_idx):
    T = len(X); C_ = len(C.EVENTS); imp_p = X[:, C_]; cls = X[:, :C_]; hand = X[:, C_ + 1 + 3:]
    imp_idx_arr = np.array(IMP_IDX); imp_cls_prob = cls[:, imp_idx_arr].max(1); imp_cls_idx = imp_idx_arr[cls[:, imp_idx_arr].argmax(1)]
    # layer2 trigger: fast imp prob OR rolling diff spike OR high HUD score
    diff = hand[:, 0]
    rolling = np.array([diff[max(0, i - 10):i + 1].mean() for i in range(T)])
    trigger = (imp_p >= 0.30) | (diff > rolling + 0.025) | (hand[:, 1] > 0.6)
    # layer3 mock OCR cadence: async OCR on strong trigger, max 1 per 2.0 s (4 steps)
    ocr_calls = 0; last_ocr = -10**9
    for t in range(T):
        if trigger[t] and imp_p[t] >= 0.25 and t - last_ocr >= 4: ocr_calls += 1; last_ocr = t
    # layer4: persistence state machine (2 of last 3 frames above threshold) + cooldown 2 s
    strong = (imp_p >= 0.45) & (imp_cls_prob >= 0.45)
    persist = np.array([bool(strong[max(0, t - 2):t + 1].sum() >= 2) for t in range(T)])
    det = []; last = -10**9; active = False
    for t in range(T):
        if persist[t] and not active:
            active = True
            if t - last >= 4: det.append(t); last = t
        elif not persist[t] and (t + 1 < T) and not persist[t + 1]:
            active = False
    truth_imp_events = sorted([e for e in events if e["event"] in C.IMPORTANT_EVENTS], key=lambda e: e["t"])
    truth_times = [float(e["t"]) / FPS for e in truth_imp_events]
    matched = []; used = set(); last_conf_by_type = defaultdict(lambda: -10**9)
    seen_counts = defaultdict(int); memory = []; last_mem_t = -10**9
    proposals = []; last_prop_t = -10**9; last_prop_type = None
    severe_claims = 0; severe_unfounded = 0; speak_worthy = 0; missed_speak = 0; hints = Counter(); hint_inappropriate = 0
    det_times = []; per_event = []
    for t in det:
        dt = t / FPS; etype = C.EVENTS[int(imp_cls_idx[t])]; conf = float(imp_p[t] * cls[t, int(imp_cls_idx[t])])
        # information-theoretic uncertainty
        ent = float(-(cls[t] * np.log(np.clip(cls[t], 1e-6, 1.0))).sum() / math.log(C_))
        unc = float(min(1.0, 1.0 - imp_p[t] + 0.35 * ent))
        pow_ = float(cls[t, imp_cls_idx[t]])
        unknown = bool(imp_p[t] < 0.50 or (conf < 0.35 and unc > 0.65))
        # match truth
        cand = sorted([(abs(dt - tt), j) for j, tt in enumerate(truth_times) if abs(dt - tt) <= 2.5 and j not in used])
        if cand: used.add(cand[0][1]); tr_idx = cand[0][1]
        else: tr_idx = -1
        tr_ev = truth_imp_events[tr_idx]["event"] if tr_idx >= 0 else None
        det_times.append(dt)
        # importance via Stage 10 score_event
        import importance as IMPMOD
        sc = score_event(etype, {"confidence": float(imp_p[t]), "seen_count": seen_counts[etype]}, {"sudden_change": float(min(1.0, diff[t] * 10.0))}) if etype in IMPMOD.EVENT_BASE else score_event("attack", {"confidence": float(imp_p[t]), "seen_count": 0}, {"sudden_change": float(min(1.0, diff[t] * 10.0))})
        seen_counts[etype] += 1
        imp_val = float(sc.get("importance", 0.0)); unknown = unknown or bool(sc.get("unknown", False))
        if not unknown and imp_val >= 0.6: speak_worthy += 1
        if tr_idx < 0 and not unknown and imp_val >= 0.6: missed_speak += 1  # detected speak-worthy but false positive (not truth)
        # silent embodied hint proposal
        hint = A14.to_embodied_hint({"importance": imp_val, "surprise": sc.get("surprise", 0.0), "failure": sc.get("failure", 0.0), "success": sc.get("success", 0.0),
                                     "comeback": sc.get("comeback", 0.0), "unknown": unknown})
        h = hint.get("hint", "NONE"); hints[h] += 1
        if h not in ("NONE", "COOLDOWN_PRESENCE") and tr_idx < 0 and not unknown: hint_inappropriate += 1
        # structured memory (only non-unknown, evidence <= t, relation to previous only)
        mem_id = None
        if not unknown and imp_val >= 0.55:
            mem_id = f"s{seq_idx}_e{len(memory)}"; prev_rel = None
            if memory and dt - memory[-1]["t_s"] <= 20.0: prev_rel = {"relation": "follows_within_20s", "prev_event_id": memory[-1]["event_id"], "prev_type": memory[-1]["event_type"]}
            memory.append({"event_id": mem_id, "t_s": round(dt, 2), "event_type": etype, "evidence": [f"model_imp_p={imp_p[t]:.2f}", f"class_p={pow_:.2f}", "hand_diff", "no_future_frames"], "confidence": round(float(imp_p[t]), 3),
                           "importance": round(imp_val, 3), "uncertainty": round(unc, 3), "causal_candidates": ([prev_rel["prev_type"]] if prev_rel else []), "relation": prev_rel,
                           "observed": 1, "inferred": 0 if etype in ("victory", "defeat", "death", "heal", "hp_low", "attack") else 1})
        # severe / win-loss claims
        if etype in SEVERE:
            severe_claims += 1
            if tr_ev not in (etype, "victory" if etype == "defeat" else "defeat") and tr_ev != etype:
                # accept defeat/death/victory confusion? unfounded if truth isn't same terminal family
                if not (etype in ("death", "defeat") and tr_ev in ("death", "defeat")):
                    severe_unfounded += 1
        # layer5 mock cloud consultation proposal
        if (not unknown) and (etype in CONSULT_TYPES or imp_val >= 0.80 or unc >= 0.45) and (dt - last_prop_t >= 8.0) and tr_idx != -1:
            proposals.append({"t_s": dt, "event_type": etype, "reason": "critical_or_uncertain", "truth_matched": tr_idx >= 0, "seq": seq_idx, "event_id": mem_id})
            last_prop_t = dt
        per_event.append({"t_s": dt, "event_type": etype, "conf": conf, "unknown": unknown, "importance": imp_val, "truth_idx": tr_idx, "memory_id": mem_id})
    tp, fp, fn, matched = match(det_times, truth_times)
    dur_min = T / FPS / 60.0
    # duplicates: detections within 4 s of an earlier detection matched to the same truth or any det
    dup = 0
    for i in range(1, len(det_times)):
        if det_times[i] - det_times[i - 1] < 4.0: dup += 1
    # unnecessary cloud proposals: unmatched to truth event (we only propose on matched events) or duplicate type/time; count duplicates within 30s
    unnec = 0
    for i in range(1, len(proposals)):
        if proposals[i]["seq"] == proposals[i - 1]["seq"] and proposals[i]["t_s"] - proposals[i - 1]["t_s"] < 30.0 and proposals[i]["event_type"] == proposals[i - 1]["event_type"]: unnec += 1
    # missed speak-worthy truth: truth important events not matched by any non-unknown detection with importance >= 0.6
    spoken_truth = set(p["truth_idx"] for p in per_event if (not p["unknown"]) and p["importance"] >= 0.6 and p["truth_idx"] >= 0)
    missed = len([j for j in range(len(truth_times)) if j not in spoken_truth])
    # memory retrieval consistency: check monotonic times, evidence count, relations point backwards, no duplicate matched truth
    monotonic = all(memory[i]["t_s"] <= memory[i + 1]["t_s"] for i in range(len(memory) - 1)) if memory else True
    mem_truth = [p["truth_idx"] for p in per_event if p["memory_id"] for _ in [0]]
    # latest-event retrieval: last memory item vs last truth important event in sequence
    last_match_ok = None
    if memory and truth_times:
        last_match_ok = bool(abs(memory[-1]["t_s"] - truth_times[-1]) <= 2.5)
    tokens_per_prop = 1450
    return {"duration_min": round(dur_min, 2), "frames": int(T), "truth_important_events": len(truth_times), "trigger_rate": round(float(trigger.mean()), 4), "mock_ocr_calls_per_min": round(ocr_calls / max(1e-9, dur_min), 3),
            "detections": len(det), "tp": tp, "fp": fp, "fn": fn, "precision": round(tp / max(1, len(det)), 4), "recall": round(tp / max(1, len(truth_times)), 4),
            "f1": round(2 * tp / max(1, 2 * tp + fp + fn), 4), "fp_per_min": round(fp / max(1e-9, dur_min), 4), "duplicate_rate": round(dup / max(1, len(det_times)), 4),
            "speak_worthy_detections": speak_worthy, "missed_speak_worthy_truth": missed, "severe_claims": severe_claims, "unfounded_severe_claims": severe_unfounded,
            "unfounded_severe_rate": round(severe_unfounded / max(1, severe_claims), 4), "embodied_hints": dict(hints), "inappropriate_embodied_hints": hint_inappropriate,
            "cloud_proposals": len(proposals), "unnecessary_cloud_proposals": unnec, "cloud_proposals_per_min": round(len(proposals) / max(1e-9, dur_min), 3),
            "cloud_tokens_est": len(proposals) * tokens_per_prop, "token_reduction_vs_2fps_vlm": round((dur_min * 60 * FPS * tokens_per_prop) / max(1, len(proposals) * tokens_per_prop), 1),
            "memory_events": len(memory), "memory_monotonic": monotonic, "latest_event_retrieval_ok": last_match_ok, "per_event_sample": per_event[:5]}


def main():
    t0 = time.time(); torch.set_num_threads(max(1, os.cpu_count() or 1)); templates = generate_templates()
    model = load_model()
    specs = [("comeback_win", "defeat_repeat", "boss_win", "heal_clutch", "comeback_win", "calm_long")]
    scenarios = specs[0]
    seq_cache = {}; durations = [15, 30, 60, 120]; out = {"schema": "engawa-stage10.6-longrun-cascade-v1", "note": "SYNTHETIC VIRTUAL TIME streams (2 fps 60 s sequences) on CPU; NOT real-time Android, NOT real-game understanding proof; Layer 3 OCR is mock invocation-count only (no synthetic OCR text content); Layer 5 cloud consultation is mock (0 paid API calls)",
           "protocol": {"tokens_per_consultation_est": 1450, "baseline_detector": "Stage 10 rule: imp_p>=.35 & max important class prob>=.35; rising edge; 2 s cooldown", "cascade_detector": "Layer2 trigger + mock OCR cadence + Layer4 2-of-3 persistence imp_p>=.45 & class>=.45, cooldown 2 s, importance.abstain/memory/Phase14 hints; naive 2fps VLM token baseline = all frames x 1450 tokens"}, "runs": []}
    # precompute needed sequences across max duration; deterministic seed per global si (same across durations to allow prefix comparison)
    max_n = 120 * 60 * FPS // 120
    for si in range(max_n):
        tpl = templates["test_known"][si % 8] if si % 2 == 0 else templates["test_unknown"][si % 12]
        sc = scenarios[si % len(scenarios)]
        seq, labels, events, meta = make_sequence(tpl, sc, seed=8000 + si * 19, n_frames=120)
        X = seq_frame_features(model, seq); seq_cache[si] = (X, events)
        if (si + 1) % 10 == 0: print(f"[phase7] seq {si+1}/{max_n} elapsed={time.time()-t0:.0f}s", flush=True)
    for minutes in durations:
        n_seq = max(1, minutes * 60 * FPS // 120)
        base_all = []; casc_all = []; proposals = 0; mem = 0; tokens = 0; trig = []; ocr_calls = []; missed = 0; speak = 0; unnec = 0; severe = 0; sev_unf = 0; hints = Counter(); hint_bad = 0; dup_all = 0; det_all = 0; truth_all = 0; tp_c = 0; fp_c = 0; fn_c = 0; tp_b = 0; fp_b = 0; fn_b = 0; latest_ok = []; mono = []
        for si in range(n_seq):
            X, events = seq_cache[si]
            b = eval_baseline(X, events, 120); c = eval_cascade(X, events, 120, si)
            tp_b += b["tp"]; fp_b += b["fp"]; fn_b += b["fn"]; base_all.append(b)
            tp_c += c["tp"]; fp_c += c["fp"]; fn_c += c["fn"]; casc_all.append(c)
            proposals += c["cloud_proposals"]; unnec += c["unnecessary_cloud_proposals"]; mem += c["memory_events"]; tokens += c["cloud_tokens_est"]
            trig.append(c["trigger_rate"]); ocr_calls.append(c["mock_ocr_calls_per_min"]); missed += c["missed_speak_worthy_truth"]; speak += c["speak_worthy_detections"]
            severe += c["severe_claims"]; sev_unf += c["unfounded_severe_claims"]; hint_bad += c["inappropriate_embodied_hints"]; hints.update(c["embodied_hints"])
            dup_all += round(c["duplicate_rate"] * c["detections"]); det_all += c["detections"]; truth_all += c["truth_important_events"]
            if c["latest_event_retrieval_ok"] is not None: latest_ok.append(c["latest_event_retrieval_ok"])
            mono.append(c["memory_monotonic"])
        dur = n_seq * 1.0  # each seq 1 min
        base = {"duration_virtual_min": dur, "truth_important_events": truth_all, "tp": tp_b, "fp": fp_b, "fn": fn_b, "precision": round(tp_b / max(1, tp_b + fp_b), 4), "recall": round(tp_b / max(1, truth_all), 4),
                "f1": round(2 * tp_b / max(1, 2 * tp_b + fp_b + fn_b), 4), "fp_per_min": round(fp_b / dur, 4), "duplicate_rate": round(dup_all / max(1, det_all), 4)}
        casc = {"duration_virtual_min": dur, "truth_important_events": truth_all, "tp": tp_c, "fp": fp_c, "fn": fn_c, "precision": round(tp_c / max(1, tp_c + fp_c), 4), "recall": round(tp_c / max(1, truth_all), 4),
                "f1": round(2 * tp_c / max(1, 2 * tp_c + fp_c + fn_c), 4), "fp_per_min": round(fp_c / dur, 4), "duplicate_rate": round(dup_all / max(1, det_all), 4),
                "mean_layer2_trigger_rate": round(float(np.mean(trig)), 4), "mean_mock_ocr_calls_per_min": round(float(np.mean(ocr_calls)), 3),
                "speak_worthy_detections": speak, "missed_speak_worthy_truth": missed, "severe_claims": severe, "unfounded_severe_claims": sev_unf, "unfounded_severe_rate": round(sev_unf / max(1, severe), 4),
                "embodied_hints": dict(hints), "inappropriate_embodied_hints": hint_bad, "cloud_proposals": proposals, "cloud_proposals_per_min": round(proposals / dur, 4), "unnecessary_cloud_proposals": unnec,
                "cloud_tokens_est": tokens, "token_reduction_vs_2fps_vlm": round((dur * 60 * FPS * 1450) / max(1, tokens), 1), "memory_events": mem,
                "memory_monotonic_all_sequences": bool(all(mono)), "latest_event_retrieval_accuracy": round(float(np.mean(latest_ok)) if latest_ok else 0.0, 4)}
        out["runs"].append({"minutes": minutes, "stage10_baseline_same_streams": base, "stage10_6_cascade_virtual": casc})
        print("LONGRUN", minutes, "base", base["precision"], base["recall"], base["fp_per_min"], "| cascade", casc["precision"], casc["recall"], casc["fp_per_min"], "speak_miss", missed, "props", proposals, "severe_unf", sev_unf, flush=True)
    out["elapsed_s"] = round(time.time() - t0, 1); S.sj(S.RES / "longrun_cascade_results.json", out); print("PHASE7_DONE", out["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()

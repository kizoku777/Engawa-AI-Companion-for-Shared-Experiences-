#!/usr/bin/env python3
"""Stage A ($0) fake-SSE multi-speaker dialogue / lookahead replanning simulation.

Compares configurations A (one line per API call), B (fixed batch), C (screen-aware batch),
D (streaming + lookahead), E (streaming + lookahead + distilled replanning MLP) on authored
mock game event streams across five genres. No real API/network is called; all latency/cost
numbers are simulation-model estimates (clearly labeled), not real DeepSeek API measurements.
"""
from __future__ import annotations
import json, math, random, sys, time
from decimal import Decimal as D
from pathlib import Path
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "scripts"))
from mcd.core import scene_feature_vector, DECISIONS, REPLAN_ACTIONS
from train_eval import MLP, MLPWithScaler, predict_torch

# --- pricing model (mirrors cost_model.py; offline estimate only) ---
PRICE_OFF = (D("0.003"), D("0.15"), D("0.6")); FX = D("165")
def est_cost_yen(hit, miss, out, peak_fraction=0.5):
    per = sum(D(n) * p for n, p in zip((hit, miss, out), PRICE_OFF)) / D(1_000_000) * (D(1) + D(str(peak_fraction))) * FX
    return float(per)

GENRES = ["exploration", "strategy", "puzzle", "action", "narrative"]

def mock_event_stream(genre: str, minutes: int, seed: int = 1):
    rng = random.Random(seed * 991 + sum(map(ord, genre)))
    events = []
    n_ticks = minutes * 60
    last_major = -999
    for t in range(n_ticks):
        # ambient quiet most ticks
        if rng.random() < 0.20 or t - last_major > 55:
            kind = rng.choices(["ambient", "win", "loss", "sudden_swing", "rare", "funny", "quiet", "user_interrupt", "disagreement", "correction", "deliberation"],
                               weights=[25, 4, 4 if genre != "puzzle" else 6, 10, 6, 7, 14, 4, 5, 4, 12])[0]
            valence = {"win": 0.8, "loss": -0.8, "sudden_swing": rng.choice([-0.5, 0.5]), "rare": 0.4, "funny": 0.7,
                       "quiet": 0.0, "user_interrupt": 0.0, "disagreement": -0.1, "correction": 0.0, "deliberation": 0.1, "ambient": 0.0}[kind] + rng.uniform(-0.15, 0.15)
            importance = {"ambient": 0.15, "win": 0.95, "loss": 0.9, "sudden_swing": 0.9, "rare": 0.8, "funny": 0.65, "quiet": 0.15,
                          "user_interrupt": 0.8, "disagreement": 0.5, "correction": 0.6, "deliberation": 0.55}.get(kind, 0.3)
            delta = {"ambient": 0.08, "win": 0.8, "loss": 0.75, "sudden_swing": 0.9, "rare": 0.65, "funny": 0.4, "quiet": 0.03,
                     "user_interrupt": 0.6, "disagreement": 0.3, "correction": 0.65, "deliberation": 0.25}.get(kind, 0.2) * rng.uniform(0.85, 1.1)
            events.append({"t_ms": t * 1000, "type": kind, "importance": round(importance, 3), "valence": round(max(-1, min(1, valence)), 3),
                           "semantic_delta": round(min(1.0, delta), 3), "novelty": round(rng.uniform(0.1, 0.9) if kind not in ("quiet", "ambient") else rng.uniform(0.05, 0.25), 3),
                           "arousal": round(rng.uniform(0.55, 0.95) if importance > 0.6 else rng.uniform(0.1, 0.5), 3),
                           "funny": round(rng.uniform(0.6, 0.95) if kind == "funny" else rng.uniform(0, 0.2), 3),
                           "rare": 1.0 if kind == "rare" else 0.0, "user_interrupt": 1.0 if kind == "user_interrupt" else 0.0,
                           "disagreement": 1.0 if kind == "disagreement" else 0.0, "correction": 1.0 if kind == "correction" else 0.0,
                           "quiet": 1.0 if kind == "quiet" else 0.0, "unknown": round(rng.uniform(0.5, 0.9) if kind == "deliberation" else 0.0, 2),
                           "genre": genre})
            if importance >= 0.55 or kind in ("user_interrupt", "sudden_swing"):
                last_major = t
    return events

def load_policy_model():
    p = ROOT / "models/lookahead_replanning_mlp.pt"
    if not p.exists(): return None
    b = torch.load(p, weights_only=False); sd = b["state_dict"]
    lins = sorted([(k, v) for k, v in sd.items() if k.startswith("mlp.net.") and k.endswith(".weight")], key=lambda kv: int(kv[0].split(".")[2]))
    d_in = lins[0][1].shape[1]; hidden = lins[0][1].shape[0]; out_dim = lins[-1][1].shape[0]
    m = MLP(d_in, out_dim, hidden); m.load_state_dict({k.replace("mlp.", ""): v for k, v in sd.items() if k.startswith("mlp.")})
    return MLPWithScaler(m, sd["mean"].numpy(), sd["scale"].numpy()).eval()

REPLAN_KEYS = ["semantic_delta", "user_interrupt", "deleted_or_consent", "contradiction", "correction", "repetition", "importance", "novelty", "quiet", "unknown", "pending_candidates", "remaining_budget_fraction", "turns_since_api", "arousal"]

def replan_features(ev, pending, turns_since_api=0, budget=0.8, repetition=0.0):
    base = {"semantic_delta": ev.get("semantic_delta", 0.0), "user_interrupt": ev.get("user_interrupt", 0.0), "deleted_or_consent": 0.0,
            "contradiction": 1.0 if ev.get("correction", 0) > 0.5 else 0.0, "correction": ev.get("correction", 0.0), "repetition": repetition,
            "importance": ev.get("importance", 0.0), "novelty": ev.get("novelty", 0.0), "quiet": ev.get("quiet", 0.0), "unknown": ev.get("unknown", 0.0),
            "pending_candidates": pending, "remaining_budget_fraction": budget, "turns_since_api": turns_since_api, "arousal": ev.get("arousal", 0.0)}
    return np.array([[base[k] for k in REPLAN_KEYS]], dtype=np.float32), base

def choose_policy(ev, pending, turns_since_api, model, simple=False):
    x, base = replan_features(ev, pending, turns_since_api)
    if model is None or simple:
        # D-style simple threshold policy
        if ev.get("user_interrupt", 0) > 0.5 or ev.get("semantic_delta", 0) > 0.72:
            return "REGENERATE_NOW", True
        if ev.get("semantic_delta", 0) > 0.4:
            return "PARTIAL_DISCARD", True
        if pending == 0 and (turns_since_api >= 2 or ev.get("importance", 0) > 0.5):
            return "WAIT" if ev.get("semantic_delta", 0) < 0.25 else "REGENERATE_NOW", True
        return "KEEP_ALL", pending <= 1
    with torch.no_grad():
        idx = int(predict_torch(model, x)[0]); act = REPLAN_ACTIONS[idx]
    prep = act in ("REGENERATE_NOW", "PARTIAL_DISCARD") or (act == "WAIT" and pending == 0) or (pending <= 1 and base["semantic_delta"] < 0.35)
    if ev.get("user_interrupt", 0) > 0.5: act = "REGENERATE_NOW"; prep = True
    return act, prep

# authored synthetic short Japanese banter lines (original templates; not from any game/video)
LINES = {
    "win": ["やった、勝てたね！", "今の連携が効いたよ", "これは気持ちいい勝ち方"], "loss": ["うわ、惜しかった…", "今のは判断が遅れたね", "次は立て直そう"],
    "sudden_swing": ["えっ、形勢逆転した！", "今の一瞬で流れ変わったよ", "落ち着いて、まだ戻せる"], "rare": ["今のレア演出、初めて見た", "ちょっと待って、今のすごくない？", "記録しておきたい場面だね"],
    "funny": ["今の動き、ちょっと面白い", "それ反則でしょ、笑うしかない", "ツッコみたいのを我慢してる"], "quiet": ["静かだね、落ち着く", "少し休憩しようか", "こういう時間もいいよね"],
    "user_interrupt": ["あ、はい、どうしたの？", "うん、聞いてるよ", "ごめん、画面よりそっち優先"], "disagreement": ["私は今の判断、ちょっと違うと思う", "そこは賛成できないかな", "なるほど、でも別の見方もあるよ"],
    "correction": ["さっきの見間違い、ごめんね", "訂正すると、数字はこっちだった", "今の情報で直しておくね"], "deliberation": ["この先、どう動くのがいいかな", "選択肢を比べてみよう", "根拠が足りないから保留かな"],
    "ambient": ["いい流れになってきた", "次の展開が気になるね", "ここは様子を見よう"],
}
def line_for(ev, speaker, gen_rev):
    t = ev["type"]; pool = LINES.get(t, LINES["ambient"])
    # speaker-specific wording/persona differentiation
    base = pool[(hash((ev["t_ms"], speaker, gen_rev)) & 0x7fffffff) % len(pool)]
    if speaker == "A":
        return base + ("（確認）" if t == "correction" else "")
    return base.replace("私は", "僕は").replace("だね", "だよ") if "私は" in base or "だね" in base else base

def simulate_config(config: str, genre: str, minutes: int, turns_per_call: int, frequency: float, seed: int = 1, policy_model=None, event_driven: bool = True, recording_start_ms: int = 0, recording_end_ms: int | None = None):
    """Discrete-time Stage A fake-SSE simulation. All timings/costs are model estimates."""
    events = mock_event_stream(genre, minutes, seed)
    if recording_end_ms is None: recording_end_ms = minutes * 60000
    FIRST_TOKEN_MS = 380 if config != "A" else 520
    CHUNK_MS = 45; LINE_MS = 190; CALL_GAP_MS = 350
    peak_fraction = 0.0
    timeline = []; delivered = []; api_calls = []; discarded = []
    min_call_interval = int(round(60000 / max(0.1, frequency)))
    gen_counter = 0; call_counter = 0; world_rev = 0; latest_event = events[0]
    pending_lines = []; in_flight_until = -1; last_call_time = -10**9; last_line_start = -10**9
    next_display_slot = -10**9; last_line_speech_end = None
    t = 0; ev_idx = 0; next_fixed_call = 0
    sig_events = [e for e in events if e["importance"] >= 0.55 or e["user_interrupt"] > 0.5]
    def snapshot_event(ev):
        return ev
    def start_call(start_ms, ev, turns):
        nonlocal gen_counter, call_counter, in_flight_until, last_call_time
        gen_counter += 1; call_counter += 1
        gid = f"{config}-{genre[:3]}-g{gen_counter}"
        dur = CALL_GAP_MS + FIRST_TOKEN_MS + turns * (LINE_MS + CHUNK_MS)
        if config == "A":
            hits, miss, out = 900, 700 + 90, 70; dur = CALL_GAP_MS + 520 + LINE_MS + CHUNK_MS
        else:
            hits, miss, out = 1800, 500 + 75 * turns, 55 * turns
        api_calls.append({"call_id": call_counter, "gen_id": gid, "t_start": start_ms, "t_end": start_ms + dur, "turns": turns,
                          "world_rev": world_rev, "hit": hits, "miss": miss, "out": out, "cost_yen": est_cost_yen(hits, miss, out, peak_fraction)})
        timeline.append({"t_ms": start_ms, "type": "api_call_start", "gen_id": gid, "call_id": call_counter, "world_rev": world_rev, "event_type": ev["type"]})
        new_lines = []
        for k in range(turns):
            sp = "A" if (k + gen_counter) % 2 == 0 else "B"
            ready = start_ms + CALL_GAP_MS + FIRST_TOKEN_MS + k * (LINE_MS + CHUNK_MS)
            new_lines.append({"gen_id": gid, "speaker": sp, "text": line_for(ev, sp, gen_counter + k), "t_ready": ready,
                              "world_rev": world_rev, "event_snapshot": ev["type"], "event_delta": ev.get("semantic_delta", 0.0),
                              "delivered": False, "discarded": False, "call_id": call_counter})
        in_flight_until = start_ms + dur; last_call_time = start_ms
        return gid, new_lines, dur
    while t <= minutes * 60000:
        # 1) world events up to t
        while ev_idx < len(events) and events[ev_idx]["t_ms"] <= t:
            ev = events[ev_idx]; ev_idx += 1
            if ev["t_ms"] > 0 and (ev["importance"] >= 0.45 or ev["semantic_delta"] >= 0.35 or ev["user_interrupt"] > 0.5):
                world_rev += 1; latest_event = ev
                timeline.append({"t_ms": ev["t_ms"], "type": "world_event", "event_type": ev["type"], "world_rev": world_rev,
                                 "importance": ev["importance"], "semantic_delta": ev["semantic_delta"], "valence": ev["valence"]})
                if ev["user_interrupt"] > 0.5:
                    timeline.append({"t_ms": ev["t_ms"], "type": "user_interrupt", "world_rev": world_rev})
                if config in ("C", "D", "E"):
                    pending_n = sum(1 for l in pending_lines if not l["delivered"] and not l["discarded"])
                    if config == "C":
                        action = "REGENERATE_NOW" if ev["semantic_delta"] > 0.5 else ("PARTIAL_DISCARD" if ev["semantic_delta"] > 0.3 else "KEEP_ALL")
                    elif config == "D":
                        action, _ = choose_policy(ev, pending_n, 2, None, simple=True)
                    else:
                        action, _ = choose_policy(ev, pending_n, 2, policy_model, simple=False)
                    if action == "REGENERATE_NOW":
                        ndisc = 0
                        for l in pending_lines:
                            if not l["delivered"] and not l["discarded"]:
                                l["discarded"] = True; l["discard_reason"] = "replan_regen"; discarded.append(l); ndisc += 1
                        if ndisc: timeline.append({"t_ms": t, "type": "discard", "count": ndisc, "reason": "replan_regen", "world_rev": world_rev})
                        in_flight_until = min(in_flight_until, t)  # allow immediate replacement
                        if ev["user_interrupt"] > 0.5 or ev["semantic_delta"] > 0.45 or t - last_call_time >= 1200:
                            gid, nl, dur = start_call(t, ev, turns_per_call); pending_lines.extend(nl)
                    elif action == "PARTIAL_DISCARD":
                        ndisc = 0
                        for l in pending_lines:
                            if not l["delivered"] and not l["discarded"] and ndisc < max(1, pending_n // 2):
                                l["discarded"] = True; l["discard_reason"] = "partial_stale"; discarded.append(l); ndisc += 1
                        if ndisc: timeline.append({"t_ms": t, "type": "discard", "count": ndisc, "reason": "partial_stale", "world_rev": world_rev})
        # 2) deliver ready line if display slot reached
        ready = sorted([l for l in pending_lines if not l["delivered"] and not l["discarded"] and l["t_ready"] <= t], key=lambda x: (x["t_ready"], x["call_id"]))
        if ready and recording_start_ms <= t <= recording_end_ms and next_display_slot <= t:
            l = ready[0]
            # if a user interrupt occurred just now and line is stale, discard for C/D/E
            if l["event_snapshot"] != latest_event["type"] and latest_event.get("semantic_delta", 0) > 0.35 and config in ("D", "E", "C") and l["world_rev"] < world_rev:
                l["discarded"] = True; l["discard_reason"] = "stale_at_delivery"; discarded.append(l)
                timeline.append({"t_ms": t, "type": "discard", "count": 1, "reason": "stale_at_delivery", "world_rev": world_rev})
            else:
                stale = bool(l["world_rev"] < world_rev and latest_event.get("semantic_delta", 0) > 0.4 and l["event_snapshot"] != latest_event["type"])
                l["delivered"] = True; l["t_deliver"] = t; l["stale"] = stale; l["world_rev_at_delivery"] = world_rev
                delivered.append(l)
                speech_ms = 520 + 26 * len(l["text"])
                timeline.append({"t_ms": t, "type": "line", "speaker": l["speaker"], "text": l["text"], "gen_id": l["gen_id"], "world_rev": l["world_rev"],
                                 "world_rev_at_delivery": world_rev, "stale": stale, "call_id": l["call_id"], "event_type": l["event_snapshot"], "speech_ms": speech_ms})
                gap_target = int(max(100, min(450, 330 - 160 * latest_event.get("importance", 0.2) + 120 * latest_event.get("quiet", 0))))
                last_line_start = t
                next_display_slot = t + speech_ms + gap_target
                last_line_speech_end = t + speech_ms
        # 3) scheduling / call starts
        pending_n = sum(1 for l in pending_lines if not l["delivered"] and not l["discarded"])
        if config == "A":
            if t >= in_flight_until:
                gid, nl, dur = start_call(t, latest_event, 1); pending_lines.extend(nl)
        elif config in ("B", "C"):
            if pending_n == 0 and t >= in_flight_until:
                gid, nl, dur = start_call(t, latest_event, turns_per_call); pending_lines.extend(nl)
        elif config in ("D", "E"):
            if event_driven:
                # prefetch when queue low, bounded by frequency; new significant events may request while space
                if t >= in_flight_until and ((pending_n <= 1 and t - last_call_time >= min_call_interval) or (pending_n == 0 and t >= last_call_time + max(1200, min_call_interval // 2))):
                    gid, nl, dur = start_call(t, latest_event, turns_per_call); pending_lines.extend(nl)
            else:
                if t >= next_fixed_call:
                    gid, nl, dur = start_call(t, latest_event, turns_per_call); pending_lines.extend(nl)
                    next_fixed_call = t + min_call_interval
        t += 50
    # metrics
    deliv = [x for x in delivered if recording_start_ms <= x["t_deliver"] <= recording_end_ms]
    events_in = [e for e in events if recording_start_ms <= e["t_ms"] <= recording_end_ms]
    sig_in = [e for e in events_in if e["importance"] >= 0.55 or e["user_interrupt"] > 0.5]
    calls_in = [c for c in api_calls if recording_start_ms <= c["t_start"] <= recording_end_ms]
    gaps = []
    for i in range(1, len(deliv)):
        prev_end = deliv[i-1]["t_deliver"] + 520 + 26 * len(deliv[i-1]["text"])
        gaps.append(deliv[i]["t_deliver"] - prev_end)
    first_latencies = []
    for e in sig_in:
        nxt = [x["t_deliver"] for x in deliv if x["t_deliver"] >= e["t_ms"]]
        if nxt: first_latencies.append(min(nxt) - e["t_ms"])
    stale_count = sum(1 for x in deliv if x.get("stale")); total_lines = len(deliv)
    user_events = [e for e in events_in if e["user_interrupt"] > 0.5]; interrupt_success = 0
    for e in user_events:
        after = [x for x in deliv if e["t_ms"] <= x["t_deliver"] <= e["t_ms"] + 500]
        reply = [x for x in deliv if e["t_ms"] <= x["t_deliver"] <= e["t_ms"] + 2500]
        if not after and reply: interrupt_success += 1
    hit = sum(c["hit"] for c in calls_in); miss = sum(c["miss"] for c in calls_in); out = sum(c["out"] for c in calls_in)
    total_cost = sum(c["cost_yen"] for c in calls_in)
    alt = sum(1 for i in range(1, len(deliv)) if deliv[i]["speaker"] != deliv[i-1]["speaker"])
    dup = sum(1 for i in range(1, len(deliv)) if deliv[i]["text"] == deliv[i-1]["text"])
    quality_proxy = 0.0 if not total_lines else max(0.0, min(1.0, 0.55*(1-stale_count/total_lines) + 0.25*(alt/max(1,total_lines-1)) + 0.20*(1-dup/max(1,total_lines-1))))
    summary = {
        "config": config, "genre": genre, "minutes": minutes, "turns_per_call": turns_per_call, "frequency": frequency, "event_driven": event_driven,
        "policy_model": "lookahead_replanning_mlp.pt" if (config == "E" and policy_model is not None) else ("simple_threshold_D" if config == "D" else None),
        "lines": total_lines, "api_calls": len(calls_in), "api_calls_per_min": round(len(calls_in) / minutes, 2),
        "first_utterance_latency_ms_p50": round(float(np.percentile(first_latencies, 50)), 1) if first_latencies else None,
        "first_utterance_latency_ms_p95": round(float(np.percentile(first_latencies, 95)), 1) if first_latencies else None,
        "line_gap_ms_p50": round(float(np.median(gaps)), 1) if gaps else None, "line_gap_ms_p95": round(float(np.percentile(gaps, 95)), 1) if gaps else None,
        "line_gap_in_100_500_rate": round(float(np.mean([100 <= g <= 500 for g in gaps])), 3) if gaps else None,
        "stale_line_rate": round(stale_count / max(1, total_lines), 4), "stale_lines": stale_count,
        "lookahead_adopted": total_lines, "lookahead_discarded": len(discarded),
        "user_interrupt_success_rate": round(interrupt_success / max(1, len(user_events)), 3) if user_events else None,
        "tokens": {"hit": hit, "miss": miss, "out": out}, "est_cost_yen": round(total_cost, 4), "est_cost_per_line_yen": round(total_cost / max(1, total_lines), 6),
        "banter_quality_proxy": round(quality_proxy, 4),
        "measurement_note": "SIMULATION MODEL ESTIMATE (Stage A fake SSE); not real DeepSeek API latency/billing/cache data",
    }
    if recording_start_ms == 0 and recording_end_ms >= minutes * 60000:
        order = {"world_event": 0, "user_interrupt": 1, "api_call_start": 2, "discard": 3, "line": 4}
        timeline.sort(key=lambda x: (x["t_ms"], order.get(x["type"], 5)))
        return summary, timeline
    return summary, [x for x in timeline if recording_start_ms <= x["t_ms"] <= recording_end_ms]

def main():
    out = ROOT / "results"; (out / "sim_timelines").mkdir(parents=True, exist_ok=True)
    model = load_policy_model()
    t0 = time.time()
    summaries = []
    configs = [("A", 1, None), ("B", 4, None), ("C", 4, None), ("D", 4, None), ("E", 4, None)]
    # 10 minute runs across 5 genres x configs (event-driven, representative E frequency 6/min)
    for genre in GENRES:
        for cfg, turns, _ in configs:
            s, tl = simulate_config(cfg, genre, 10, turns, 6, seed=1, policy_model=model, event_driven=True)
            summaries.append(s)
            if genre == "action":
                (out / "sim_timelines" / f"{cfg}_action_10min.json").write_text(json.dumps({"summary": s, "timeline": tl}, ensure_ascii=False), encoding="utf-8")
    # grid: E config turn counts 2/4/6/8, frequencies 4/6/10 + event-driven on action genre
    for turns in (2, 4, 6, 8):
        s, _ = simulate_config("E", "action", 10, turns, 6, seed=2, policy_model=model, event_driven=True)
        summary_label = dict(s); summary_label["grid"] = "turns"; summaries.append(summary_label)
    for freq in (4, 6, 10):
        s, _ = simulate_config("E", "action", 10, 4, freq, seed=3, policy_model=model, event_driven=False)
        sl = dict(s); sl["grid"] = "frequency"; summaries.append(sl)
    s, _ = simulate_config("E", "action", 10, 4, 6, seed=4, policy_model=model, event_driven=True); sl = dict(s); sl["grid"] = "event_driven"; summaries.append(sl)
    # long horizon: 30 / 60 / 180 minutes cumulative (single script simulation, horizontal sum)
    long_horizon = []
    for mins in (30, 60, 180):
        # run across genres to reduce single-seed variance; scale each genre to mins/5
        sub = []
        for gi, genre in enumerate(GENRES):
            s, _ = simulate_config("E", genre, max(1, mins // 5), 4, 6, seed=10 + gi, policy_model=model, event_driven=True)
            sub.append(s)
        agg_lines = sum(x["lines"] for x in sub); agg_calls = sum(x["api_calls"] for x in sub); agg_cost = sum(x["est_cost_yen"] for x in sub)
        stale = sum(x["stale_lines"] for x in sub); gaps = [x["line_gap_ms_p50"] for x in sub if x["line_gap_ms_p50"] is not None]
        lat = [x["first_utterance_latency_ms_p50"] for x in sub if x["first_utterance_latency_ms_p50"] is not None]
        long_horizon.append({"minutes": mins, "total_lines": agg_lines, "api_calls": agg_calls, "est_cost_yen": round(agg_cost, 3),
                             "stale_line_rate": round(stale / max(1, agg_lines), 4), "median_line_gap_ms": round(float(np.median(gaps)), 1) if gaps else None,
                             "median_event_to_utterance_ms": round(float(np.median(lat)), 1) if lat else None})
    result = {"schema": "mcd-stage-a-simulation-v1", "measurement_note": "All latency/cost/quality values are simulation-model estimates from fake SSE/replay; NOT real API measurements or human evaluation.",
              "simulation_constants": {"first_token_ms": {"A": 520, "others": 380}, "chunk_ms": 45, "line_ms": 190, "call_gap_ms": 350, "tick_ms": 100, "peak_fraction": 0.0},
              "simulated_cpu_seconds": round(time.time() - t0, 2), "runs": summaries, "long_horizon_E": long_horizon}
    (out / "simulation_summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SIM_DONE runs", len(summaries), "sec", round(time.time() - t0, 2))
    # quick print comparison action 10min main configs
    for s in summaries[:5]:
        print(s["config"], s["genre"], "lines", s["lines"], "calls", s["api_calls"], "stale", s["stale_line_rate"], "gapP50", s["line_gap_ms_p50"], "latP50", s["first_utterance_latency_ms_p50"], "cost", s["est_cost_yen"], "qproxy", s["banter_quality_proxy"])

if __name__ == "__main__":
    main()

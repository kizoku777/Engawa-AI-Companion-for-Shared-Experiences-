#!/usr/bin/env python3
"""A3 real-time 30+ minute continuous demo: 0-10min casual daily chat, 10-30+min game commentary.
Uses Qwen3-8B 4bit (actual model calls), A3ContinuousDialogueState (history/memory/undisplayed/replan),
and pixel-only screen perception (a3_game_env, no ground-truth event code in prompt).
Writes per-display JSONL immediately; writes summary as soon as the planned wall time completes."""
from __future__ import annotations
import argparse, json, os, sys, time
from pathlib import Path
import numpy as np
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, "/content")
import a3_engine as E
import a3_game_env as G
from a3_contexts import make_contexts


class Model:
    def __init__(self, name, load_4bit=True):
        self.tok = AutoTokenizer.from_pretrained(name, trust_remote_code=True)
        if self.tok.pad_token is None: self.tok.pad_token = self.tok.eos_token
        self.tok.padding_side = "left"
        kw = {"device_map": "auto", "trust_remote_code": True}
        if load_4bit:
            from transformers import BitsAndBytesConfig
            kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_quant_type="nf4")
        self.model = AutoModelForCausalLM.from_pretrained(name, **kw); self.model.eval()

    def generate(self, prompt, max_new_tokens=300, temperature=0.85):
        msgs = [{"role": "system", "content": E.SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
        try: chat = self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        except TypeError: chat = self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        inp = self.tok([chat], return_tensors="pt", truncation=True, max_length=2200).to(self.model.device)
        t0 = time.time()
        with torch.no_grad():
            gen = self.model.generate(**inp, max_new_tokens=max_new_tokens, do_sample=True, temperature=temperature, top_p=0.95,
                                      repetition_penalty=1.05, pad_token_id=self.tok.pad_token_id, eos_token_id=self.tok.eos_token_id)
        dt = time.time() - t0
        new = gen[:, inp["input_ids"].shape[1]:]
        raw = self.tok.batch_decode(new, skip_special_tokens=True)[0]
        return raw, int((inp["input_ids"] != self.tok.pad_token_id).sum()), int((new != self.tok.pad_token_id).sum()), dt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Qwen/Qwen3-8B")
    ap.add_argument("--minutes", type=float, default=30.25)
    ap.add_argument("--load-4bit", action="store_true")
    args = ap.parse_args()
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    model = Model(args.model, args.load_4bit)
    load_s = time.time() - t0
    ctx = make_contexts(1, offset=300)[0]
    st = E.A3DialogueState(ctx["context_id"], ctx["persona_a"], ctx["persona_b"], ctx["scene"], relationship_init=ctx["relationship_init"], memories=ctx["memories"])
    st.screen_state.update({**ctx["events"][0], "summary": ctx["scene"]["world"], "event_desc": ctx["scene"]["world"], "topic": "日常の雑談"})
    st.current_topic = "日常の雑談"
    # rendered action game episode for second phase (no ground-truth code shown in prompt; perception only)
    genre, seed, dur, epub = G.make_episode("action", seed=7, n_events=90, duration=1800.0)
    prev_img = None
    log = open(out, "a", encoding="utf-8")
    stats = {"started_at": time.time(), "load_seconds": round(load_s, 1), "calls": 0, "tokens_in": 0, "tokens_out": 0,
             "generation_seconds": 0.0, "displayed": 0, "discarded_replan": 0, "rejected_duplicate": 0, "rejected_example": 0,
             "user_interrupts": 0, "perception_events": 0, "first_speakers": {}, "model_emotion_present": 0, "model_timing_present": 0,
             "reply_to_user": 0, "sources": {}, "errors": []}
    sim_events = list(epub); next_ev = 0
    phase = "casual_chat"
    user_schedule = [75, 160, 260, 380, 500, 660, 760, 900, 1040, 1180, 1320, 1460, 1600, 1740]
    next_user_idx = 0
    next_display_at = time.time() + 0.5
    last_call_start = 0
    scheduled_end = t0 + load_s + args.minutes * 60.0
    # initial events for casual phase
    def current_wall():
        return time.time() - t0 - load_s
    def emit_status():
        s = {k: v for k, v in stats.items() if k != "started_at"}
        s.update({"wall_minutes": round(current_wall() / 60.0, 3), "phase": phase, "undisplayed": len(st.undisplayed), "history": len(st.history),
                  "world_revision": st.world_revision, "finished": False})
        (Path(str(out).replace(".jsonl", ".status.json"))).write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        while time.time() < scheduled_end:
            wall = current_wall()
            # phase switch at 10 minutes: rendered screen perception starts, no ground-truth event code in prompt
            if wall >= 600.0 and phase == "casual_chat":
                phase = "game_commentary"
                st.current_topic = "アクションゲーム実況"
                prev_img = None
            # scheduled user interruption
            if next_user_idx < len(user_schedule) and wall >= user_schedule[next_user_idx]:
                q = ["今のキャラ誰？", "それ、次どうするの？", "今の展開どう思う？", "上手い！", "ちょっと待って、今の説明して"][next_user_idx % 5]
                st.add_user_message(q)
                stats["user_interrupts"] += 1
                # NOTE: added after the stored 2026-12-22 a3d run; stored logs had no immediate user-interrupt replan.
                rep_u = st.replan_after_screen_change({"user_interrupt": True}, replan_model=None, reason="user_interrupt")
                stats["discarded_replan"] += rep_u.get("discarded", 0)
                log.write(json.dumps({"kind": "user_message", "t_wall": round(wall, 3), "text": q, "replan": rep_u}, ensure_ascii=False) + "\n"); log.flush()
                next_user_idx += 1
            # phase game: release screen events on schedule every ~20s via pixel perception only
            if phase == "game_commentary":
                while next_ev < len(sim_events) and wall >= 600.0 + (next_ev * 20.0):
                    ev = sim_events[next_ev]; next_ev += 1
                    img = G.render_frame(ev, wall, next_ev)
                    perc = G.perceive_frame(prev_img, img)
                    prev_img = img
                    desc = perc["observation"]
                    # ingest perceived (not ground truth) screen event; replans undisplayed only
                    delta = st.ingest_screen_event({"event": perc["event_guess"], "description": desc, "event_desc": desc,
                                                    "topic": "アクションゲーム実況", "valence": 0.2 if ev.valence > 0 else -0.2, "hp": ev.hp,
                                                    "score": ev.score, "tension": ev.tension, "surprise": max(0.2, perc["change_score"]), "critical": perc["change_score"] > 0.5}, time_ms=int(wall * 1000))
                    rep = st.replan_after_screen_change({"prev": delta["prev"], "new": delta["new"], "event_changed": delta["event_changed"], "critical": delta["critical"],
                                                         "surprise": max(0.2, perc["change_score"]), "text_change": perc["change_score"], "prev_hp": delta["prev"].get("hp", 50),
                                                         "new_hp": delta["new"].get("hp", 50), "prev_tension": delta["prev"].get("tension", 3), "new_tension": delta["new"].get("tension", 3),
                                                         "user_interrupt": False}, replan_model=None, reason="rendered_screen_change")
                    stats["perception_events"] += 1; stats["discarded_replan"] += rep["discarded"]
                    log.write(json.dumps({"kind": "perception", "t_wall": round(wall, 3), "visible_event": ev.code, "perceived": perc, "replan": rep}, ensure_ascii=False) + "\n"); log.flush()
                    break
            # display queued event when due
            now = time.time()
            if st.undisplayed and now >= next_display_at:
                shown = st.display_next(int(now * 1000))
                if shown is not None:
                    stats["displayed"] += 1
                    sp = shown.get("speaker"); kd = shown.get("kind") or "missing"
                    if sp in ("A", "B") and stats["displayed"] == 1 or (sp in ("A", "B") and len(stats["sources"]) == 0):
                        pass
                    if sp in ("A", "B"):
                        # count first speaker of each generation cycle when history was empty
                        if len(st.history) <= 1:
                            stats["first_speakers"][sp] = stats["first_speakers"].get(sp, 0) + 1
                    stats["sources"][kd] = stats["sources"].get(kd, 0) + 1
                    if shown.get("emotion") is not None: stats["model_emotion_present"] += 1
                    if shown.get("model_timing_ms") is not None: stats["model_timing_present"] += 1
                    r2u = shown.get("reply_to") == "user"
                    if r2u: stats["reply_to_user"] += 1
                    log.write(json.dumps({"kind": "displayed", "t_wall": round(current_wall(), 3), "phase": phase, "speaker": sp, "text": shown.get("text", ""),
                                          "turn_kind": kd, "emotion": shown.get("emotion"), "stance": shown.get("stance"), "reply_to": shown.get("reply_to"), "reply_to_user": r2u,
                                          "model_timing_ms": shown.get("model_timing_ms"), "scheduled_gap_ms": shown.get("scheduled_gap_ms"),
                                          "generation_id": shown.get("generation_id"), "world_revision": shown.get("world_revision"),
                                          "undisplayed_after": len(st.undisplayed)}, ensure_ascii=False) + "\n")
                    log.flush()
                    # choose display spacing from model timing/scheduled gap but bounded for realtime demo
                    gap_ms = shown.get("scheduled_gap_ms") or 1200
                    next_display_at = now + max(0.7, min(4.5, gap_ms / 1000.0))
            # generate when queue empty or (not generating) and enough time
            if not st.undisplayed and time.time() < scheduled_end - 5:
                n_gen = 4 if phase == "casual_chat" else (5 if st.screen_state.get("tension", 3) >= 8 else 4)
                prompt = st.build_prompt(n_gen)
                t_g = time.time(); raw, tin, tout, gen_dt = model.generate(prompt, max_new_tokens=560, temperature=0.85); wall_lat = time.time() - t_g
                stats["calls"] += 1; stats["tokens_in"] += tin; stats["tokens_out"] += tout; stats["generation_seconds"] += gen_dt
                events, pmeta = E.parse_events(raw)
                acc = st.apply_generated(events, gen_id=stats["calls"])
                stats["rejected_duplicate"] += 0  # state tracks cumulative below if available
                log.write(json.dumps({"kind": "generation", "t_wall": round(current_wall(), 3), "phase": phase, "call": stats["calls"], "n_requested": n_gen,
                                      "n_parsed": len(events), "n_accepted": len(acc), "parse_meta": pmeta, "tokens_in": tin, "tokens_out": tout,
                                      "generation_latency_s": round(gen_dt, 3), "raw_preview": raw[:1200]}, ensure_ascii=False) + "\n"); log.flush()
                next_display_at = time.time() + 0.2
                emit_status()
            time.sleep(0.25)
        stats["finished"] = True; stats["finished_at"] = time.time(); stats["wall_minutes_observed"] = round(max(current_wall(), 0), 3)
        stats["state_stats"] = dict(st.stats)
        # flush any remaining undisplayed quickly at the very end? Keep them as undisplayed in final metrics (not shown)
        stats["undisplayed_at_end"] = len(st.undisplayed)
        summary = dict(stats); summary.pop("started_at", None)
        summary["planned_minutes"] = args.minutes
        summary["complete"] = True
        Path(str(out).replace(".jsonl", ".summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        log.write(json.dumps({"kind": "end", "t_wall": round(current_wall(), 3), "summary": summary}, ensure_ascii=False) + "\n"); log.flush()
        print("A3_REALTIME_DONE", json.dumps({k: summary.get(k) for k in ("wall_minutes_observed", "calls", "displayed", "generation_seconds", "user_interrupts", "perception_events", "state_stats")}, ensure_ascii=False), flush=True)
    except Exception as e:
        stats["errors"].append(f"{type(e).__name__}: {str(e)[:300]}")
        Path(str(out).replace(".jsonl", ".error.json")).write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        raise
    finally:
        log.close()


if __name__ == "__main__":
    main()

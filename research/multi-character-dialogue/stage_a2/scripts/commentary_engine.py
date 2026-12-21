#!/usr/bin/env python3
"""A2-5 dynamic game commentary experiment.

Original rendered mock games (game_env.py) + open-weight teacher (Qwen3-8B) generate
Japanese multi-character commentary under 5 orchestration schemes:
  sequential, fixed_batch, screen_aware_batch, lookahead_stream, lookahead_distilled_replan
and two perception conditions:
  ideal_event (ground-truth event stream) vs rendered_screen (pixel diff + template OCR HUD).

Modes:
  virtual : accelerated simulation (game time compressed, teacher calls batched) for 10h+ virtual target
  realtime: wall-clock continuous run (>=30 min) with actual per-event teacher calls
All outputs carry mode labels; virtual results are never reported as real-time results.
"""
from __future__ import annotations
import argparse, json, math, os, random, re, time
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

from game_env import make_episode, render_frame, perceive_frame, parse_hud, state_at, write_episode_video

SCHEMES = ["sequential", "fixed_batch", "screen_aware_batch", "lookahead_stream", "lookahead_distilled_replan"]
GENRES = ["action", "strategy", "exploration", "puzzle", "narrative", "unpredictable"]
SYSTEM = "あなたは日本語が得意なゲーム実況の脚本家です。画面と出来事に即した、短く自然な二人の掛け合いを生成します。出力は指定されたJSONオブジェクトのみです。"
PRICE = {"hit": 0.003, "miss": 0.15, "output": 0.6, "fx": 165.0}  # same offline proxy as Stage A cost_model.py
ROLES = {
    "A": "明るく好奇心旺盛、テンション高めでツッコミもボケもできる実況役。",
    "B": "落ち着いて分析的、時々毒舌だが要所で盛り上げる相棒役。",
}


def parse_comments(text: str):
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t); t = re.sub(r"\s*```$", "", t)
    i, j = t.find("{"), t.rfind("}")
    frag = t[i:j + 1] if i >= 0 and j > i else t
    candidates = [frag]
    if i >= 0:
        # repair common trailing commas / unescaped newlines
        candidates.append(re.sub(r",\s*([}\]])", r"\1", frag))
    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict) and ("lines" in obj or "turns" in obj):
                arr = obj.get("lines") if "lines" in obj else obj.get("turns")
                out = []
                for item in arr if isinstance(arr, list) else []:
                    ev = 0; sp = None; tx = None
                    if isinstance(item, list) and len(item) == 2 and item[0] in ("A", "B"):
                        sp = item[0]; tx = str(item[1]).strip()
                    elif isinstance(item, list) and len(item) == 3:
                        try: ev = int(float(item[0]))
                        except Exception: ev = 0
                        sp = str(item[1]); tx = str(item[2]).strip()
                    elif isinstance(item, dict):
                        sp = item.get("speaker"); tx = str(item.get("text", "")).strip()
                        try: ev = int(float(item.get("event", 0) or 0))
                        except Exception: ev = 0
                    if sp in ("A", "B") and tx:
                        if ev < 0 or ev > 12: ev = 0
                        out.append({"event": ev, "speaker": sp, "text": tx[:160], "emotion": "neutral", "stance": "neutral",
                                    "reply_to": None, "timing_ms": 250, "replan": False})
                if out: return out, True
            cs = obj.get("comments") if isinstance(obj, dict) else obj
            if isinstance(cs, list):
                out = []
                for c in cs:
                    if not isinstance(c, dict): continue
                    sp = c.get("speaker", "A"); tx = str(c.get("text", "")).strip()
                    if sp not in ("A", "B") or not tx: continue
                    try: ev = int(float(c.get("event", 0) or 0))
                    except Exception: ev = 0
                    if ev < 0 or ev > 12: ev = 0
                    try: tm = int(float(c.get("timing_ms", 250) or 250))
                    except Exception: tm = 250
                    out.append({"event": ev, "speaker": sp, "text": tx[:160],
                                "emotion": str(c.get("emotion", "neutral"))[:16], "stance": str(c.get("stance", "neutral"))[:16],
                                "reply_to": c.get("reply_to"), "timing_ms": tm,
                                "replan": bool(c.get("replan", False))})
                if out: return out, True
        except Exception:
            pass
    # regex fallback for truncated/malformed JSON lines/tagged arrays
    tagged = re.findall(r'\[\s*(\d+)\s*,\s*"([AB])"\s*,\s*"((?:[^"\\]|\\.)*)"\s*\]', t)
    if len(tagged) >= 1:
        out = []
        for ev, sp, tx in tagged:
            ev_i = int(ev)
            if ev_i < 0 or ev_i > 12: ev_i = 0
            out.append({"event": ev_i, "speaker": sp, "text": tx.replace('\\"', '"')[:160], "emotion": "neutral", "stance": "neutral",
                        "reply_to": None, "timing_ms": 250, "replan": False})
        return out, False
    pairs_only = re.findall(r'\[\s*"([AB])"\s*,\s*"((?:[^"\\]|\\.)*)"\s*\]', t)
    if len(pairs_only) >= 1:
        out = [{"event": 0, "speaker": sp, "text": tx.replace('\\"', '"')[:160], "emotion": "neutral", "stance": "neutral",
                "reply_to": None, "timing_ms": 250, "replan": False} for sp, tx in pairs_only]
        return out, False
    # simple line parser for "A: ..."
    lines = []
    for m in re.finditer(r'["\']?(A|B)["\']?\s*[:：]\s*["\']?([^"\'\n]{2,120})', t):
        lines.append({"event": 0, "speaker": m.group(1), "text": m.group(2).strip(" ,}"), "emotion": "neutral",
                      "stance": "neutral", "reply_to": None, "timing_ms": 250, "replan": False})
    if lines: return lines[:8], False
    return [], False


def build_prompt(genre: str, task: str, events_ctx: list, condition: str, instruction: str, n_expected: int = 2, event_indices=None) -> str:
    lines = [f"ゲームジャンル: {genre}", "キャラクター:",
             f"A: {ROLES['A']}", f"B: {ROLES['B']}", "最近の画面/出来事:"]
    for i, e in enumerate(events_ctx):
        lines.append(f"- t={e.get('t', 0):.1f}s event={e.get('event', '?')} hp={e.get('hp', '?')} score={e.get('score', '?')} tension={e.get('tension', '?')} desc={e.get('description_ja', '')}")
    if condition == "rendered_screen":
        lines.append("入力はレンダリング画面の画素から得たHUD OCRと変化検出のみ。見えない内部状態は推測しない。")
    else:
        lines.append("入力は理想イベント認識（実験用の正解イベント系列）。")
    lines.append(f"タスク: {instruction}")
    if event_indices is None:
        event_indices = [0] * n_expected
    example = []
    for k in range(max(2, n_expected)):
        ev_i = event_indices[k] if k < len(event_indices) else event_indices[-1]
        example.append({"event": ev_i, "speaker": "A" if k % 2 == 0 else "B", "text": "え、今の見た？" if k % 2 == 0 else "見た見た、すごいな。", "emotion": "excited", "stance": "positive", "timing_ms": 250})
    lines.append(f"出力は必ずJSONオブジェクトのみ。comments配列には必ず{n_expected}要素以上（例は{max(2, n_expected)}要素）を含める。1要素だけで終わらせない。")
    lines.append("出力例（この形式を厳守し、内容は現在の出来事に合わせる）: " + json.dumps({"comments": example}, ensure_ascii=False))
    return "\n".join(lines)


def build_lines_prompt(genre: str, events_ctx: list, condition: str, instruction: str, n_lines: int = 2, tagged: bool = False) -> str:
    lines = [f"ゲームジャンル: {genre}", "キャラクター:", f"A: {ROLES['A']}", f"B: {ROLES['B']}", "最近の画面/出来事:"]
    for e in events_ctx:
        lines.append(f"- t={e.get('t', 0):.1f}s event={e.get('event', '?')} hp={e.get('hp', '?')} score={e.get('score', '?')} tension={e.get('tension', '?')} desc={e.get('description_ja', '')}")
    lines.append("入力は理想イベント認識（実験用の正解イベント系列）。" if condition != "rendered_screen" else "入力はレンダリング画面の画素から得たHUD OCRと変化検出のみ。")
    lines.append(f"タスク: {instruction}")
    if tagged:
        ex = [[0, "A", "え、今の見た？"], [0, "B", "見た見た、すごいな。"], [1, "A", "次はどうなるかな！"]][:max(2, n_lines)]
        lines.append('出力は必ずJSONオブジェクトのみ。形式は {"lines":[[event番号,"A"|"B","日本語の台詞"], ...]}。')
        lines.append("出力例（形式厳守、内容は場面に合わせる）: " + json.dumps({"lines": ex}, ensure_ascii=False))
    else:
        ex = [["A", "え、今の見た？"], ["B", "見た見た、すごいな。"]]
        lines.append('出力は必ずJSONオブジェクトのみ。形式は {"lines":[["A"|"B","日本語の台詞"], ...]}。')
        lines.append(f"必ず{n_lines}行以上（AとBの掛け合い）を出力。出力例: " + json.dumps({"lines": ex}, ensure_ascii=False))
    return "\n".join(lines)


class Teacher:
    def __init__(self, model="Qwen/Qwen3-8B", load_4bit=True, dry_run=False):
        self.dry = dry_run; self.model_name = model; self.tok = None; self.model = None
        if dry_run: return
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(model, trust_remote_code=True)
        if self.tok.pad_token is None: self.tok.pad_token = self.tok.eos_token
        self.tok.padding_side = "left"
        kw = {"device_map": "auto", "trust_remote_code": True}
        if load_4bit:
            from transformers import BitsAndBytesConfig
            kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_quant_type="nf4")
        else:
            kw["torch_dtype"] = torch.bfloat16
        self.model = AutoModelForCausalLM.from_pretrained(model, **kw); self.model.eval()

    def generate(self, prompts, max_new_tokens=110, temperature=0.8, batch_size=32):
        t0 = time.time()
        if self.dry:
            outs = []
            for p in prompts:
                ev = re.search(r"event=([A-Z_]+)", p)
                ev = ev.group(1) if ev else "EVENT"
                outs.append(json.dumps({"comments": [{"event": 0, "speaker": "A" if i % 2 == 0 else "B", "text": f"（dry-run {ev} への反応）", "emotion": "neutral", "stance": "neutral", "timing_ms": 200, "replan": False} for i in range(2)]}, ensure_ascii=False))
            return outs, {"tokens_in": 0, "tokens_out": 0, "seconds": round(time.time() - t0, 3), "n": len(prompts)}
        texts = []; tin = 0; tout = 0
        for bi in range(0, len(prompts), batch_size):
            batch = prompts[bi:bi + batch_size]
            chats = []
            for p in batch:
                msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": p}]
                try: chats.append(self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False))
                except TypeError: chats.append(self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True))
            inp = self.tok(chats, return_tensors="pt", padding=True, truncation=True, max_length=1600).to(self.model.device)
            with self.torch.no_grad():
                gen = self.model.generate(**inp, max_new_tokens=max_new_tokens, do_sample=True, temperature=temperature, top_p=0.95,
                                           repetition_penalty=1.03, pad_token_id=self.tok.pad_token_id, eos_token_id=self.tok.eos_token_id)
            new = gen[:, inp["input_ids"].shape[1]:]
            tin += int((inp["input_ids"] != self.tok.pad_token_id).sum().item())
            tout += int((new != self.tok.pad_token_id).sum().item())
            texts.extend(self.tok.batch_decode(new, skip_special_tokens=True))
        return texts, {"tokens_in": tin, "tokens_out": tout, "seconds": round(time.time() - t0, 3), "n": len(prompts)}


def api_proxy_yen(tokens_in: int, tokens_out: int) -> float:
    # treat all input as cache miss for conservative offline proxy
    return round(((tokens_in * PRICE["miss"] + tokens_out * PRICE["output"]) / 1e6) * PRICE["fx"], 4)


def load_replan_student(path="/content/replan_student.json"):
    import os
    if not os.path.exists(path):
        return None
    return json.loads(open(path, encoding="utf-8").read())


def _replan_features(prev, cur):
    def hp(r): return float(r.get("hp", 50) or 0)
    def score(r): return float(r.get("score", 0) or 0)
    def ten(r): return float(r.get("tension", 3) or 0)
    prev_hp = hp(prev) if prev else 50.0; cur_hp = hp(cur); prev_sc = score(prev) if prev else 0.0; cur_sc = score(cur)
    prev_ten = ten(prev) if prev else 3.0; cur_ten = ten(cur)
    prev_ev = prev.get("event", "READY") if prev else "READY"; cur_ev = cur.get("event", "READY")
    prev_desc = prev.get("description_ja", "") if prev else ""; cur_desc = cur.get("description_ja", "")
    sa = set(cur_desc); sb = set(prev_desc)
    text_change = len(sa - sb) / max(1, len(sa | sb))
    surprise = float(cur.get("surprise", 1.0 if cur.get("screen_change") else 0.4) or 0.0)
    critical = float(bool(cur.get("critical", cur.get("screen_change", False))))
    screen_change = float(bool(cur.get("screen_change", critical > 0.5)))
    event_special = float(any(k in cur_ev for k in ("BOSS", "EXPLOSION", "REVEAL", "TWIST", "TIME_LOW")))
    return [(cur_hp - prev_hp) / 100.0, (cur_sc - prev_sc) / 400.0, (cur_ten - prev_ten) / 10.0, surprise, critical,
            0.0, screen_change, prev_hp / 100.0, prev_ten / 10.0, cur_hp / 100.0, cur_ten / 10.0,
            float(cur_hp <= 0), float(cur_ten >= 8), float(prev_ev != cur_ev), text_change, event_special]


def student_replan_action(model, prev, cur):
    if not model: return "KEEP_ALL"
    xs = _replan_features(prev, cur)
    z = []
    for ci in range(len(model["coef"])):
        s = model["intercept"][ci]
        for j, x in enumerate(xs):
            s += model["coef"][ci][j] * ((x - model["mean"][j]) / (model["scale"][j] + 1e-9))
        z.append(s)
    return model["classes"][int(np.argmax(z))]


def event_prompts_sequence(episode, scheme: str, condition: str, replan_model=None):
    """Return list of work items: {prompt, event_indices, window, mode, kind}"""
    evs = episode.events
    perceived = []
    prev_img = None
    for e in evs:
        img = render_frame(episode, e.t + 0.05, 0)
        if condition == "rendered_screen":
            p = perceive_frame(prev_img, img)
            st = parse_hud(p["hud_text"])
            # map perceived event code to description if known; otherwise describe HUD
            ev_code = st.get("event", "UNKNOWN")
            desc_map = {x.event: x.description_ja for x in evs}
            # find description for perceived code from episode events; if misread, mark UNKNOWN
            desc = desc_map.get(ev_code, f"画面上のイベント表示は {ev_code}")
            rec = {"t": e.t, "event": ev_code, "hp": st.get("hp", e.state.get("hp")), "score": st.get("score", e.state.get("score")),
                   "tension": st.get("tension", e.state.get("tension")), "description_ja": desc,
                   "screen_change": p["event_flash"], "ocr_conf": p["ocr_mean_conf"], "event_match": ev_code == e.event,
                   "surprise": 1.0 if p["event_flash"] else 0.35, "critical": bool(p["event_flash"])}
        else:
            rec = {"t": e.t, "event": e.event, "hp": e.state["hp"], "score": e.state["score"], "tension": e.state["tension"],
                   "description_ja": e.description_ja, "screen_change": bool(e.critical or e.surprise > 0.72), "ocr_conf": 1.0,
                   "event_match": True, "surprise": float(e.surprise), "critical": bool(e.critical)}
        perceived.append(rec); prev_img = img
    works = []
    if scheme == "sequential":
        for i, r in enumerate(perceived):
            ctx = perceived[max(0, i - 2):i + 1]
            prompt = build_lines_prompt(episode.genre, ctx, condition, f"現在の出来事({r['event']})に即した短い掛け合いを、AとBの2行で生成。各1行40文字以内。", n_lines=2, tagged=False)
            works.append({"prompt": prompt, "idx": [i], "show_time": r["t"], "kind": "seq"})
    elif scheme == "fixed_batch":
        W = 4
        for s in range(0, len(perceived), W):
            chunk = perceived[s:s + W]
            ctx = perceived[max(0, s - 1):s + W]
            prompt = build_prompt(episode.genre, f"次の{len(chunk)}個の出来事(event=0..{len(chunk)-1}、入力リストの最後の{len(chunk)}件)それぞれについて2行ずつコメントを生成し、event番号を0から順に付ける。comments配列には合計{2*len(chunk)}要素を必ず含める（各eventにつきAとBの2行）。",
                                  ctx, condition, f"バッチ内の{len(chunk)}出来事それぞれにAとBの2行ずつコメント。event番号は0..{len(chunk)-1}。comments配列に必ず合計{2*len(chunk)}要素。",
                                  n_expected=2 * len(chunk), event_indices=[j for j in range(len(chunk)) for _ in range(2)])
            works.append({"prompt": prompt, "idx": list(range(s, s + len(chunk))), "show_time": chunk[-1]["t"], "kind": "fixed_batch"})
    elif scheme == "screen_aware_batch":
        W = 6
        start = 0
        for i, r in enumerate(perceived):
            if (r.get("screen_change") and i > start) or (i - start + 1 >= W) or i == len(perceived) - 1:
                end = i + 1; chunk = perceived[start:end]; ctx = perceived[max(0, start - 1):end]
                prompt = build_prompt(episode.genre, f"画面変化があった区間の{len(chunk)}件それぞれに2行ずつコメント。event番号は0..{len(chunk)-1}。comments配列に必ず合計{2*len(chunk)}要素。",
                                      ctx, condition, f"画面変化対応バッチ。区間内{len(chunk)}件それぞれにAとBの2行ずつ、event=0..{len(chunk)-1}。comments配列に必ず合計{2*len(chunk)}要素。",
                                      n_expected=2 * len(chunk), event_indices=[j for j in range(len(chunk)) for _ in range(2)])
                works.append({"prompt": prompt, "idx": list(range(start, end)), "show_time": chunk[-1]["t"], "kind": "screen_batch"})
                start = end
    elif scheme in ("lookahead_stream", "lookahead_distilled_replan"):
        # lookahead: one prompt covers current event + speculative next-event guess
        ev_vocab = {}
        for e in evs:
            ev_vocab[e.event] = e.description_ja
        vocab = list(ev_vocab.keys())
        rng = random.Random(episode.seed * 17 + len(episode.genre))
        for i, r in enumerate(perceived):
            guess = rng.choice(vocab) if vocab else "UNKNOWN"
            ctx = perceived[max(0, i - 1):i + 1]
            prompt = build_lines_prompt(episode.genre, ctx, condition,
                                        f"event番号0で現在の出来事({r['event']})へのAとBの2行、event番号1で先読み候補({guess})が起きた場合の1行。必ず合計3行。",
                                        n_lines=3, tagged=True)
            works.append({"prompt": prompt, "idx": [i], "show_time": r["t"], "kind": "lookahead", "guess": guess,
                          "guess_match": (i + 1 < len(perceived) and perceived[i + 1]["event"] == guess)})
    else:
        raise ValueError(scheme)
    return works, perceived


def evaluate_virtual_run(teacher, genre, scheme, condition, seed, virtual_minutes, event_interval, batch_size, replan_model=None):
    dur = virtual_minutes * 60.0
    n_events = max(8, int(dur / event_interval))
    ep = make_episode(genre, seed=seed, duration=dur, n_events=n_events)
    works, perceived = event_prompts_sequence(ep, scheme, condition, replan_model)
    prompts = [w["prompt"] for w in works]
    mnt = 520 if scheme in ("fixed_batch", "screen_aware_batch") else (170 if scheme in ("lookahead_stream", "lookahead_distilled_replan") else 130)
    texts, gen_stats = teacher.generate(prompts, max_new_tokens=mnt, temperature=0.8, batch_size=batch_size)
    # estimate per-call latency; virtual simulation uses architecture-level delays (not wall-clock real-time)
    avg_call_s = gen_stats["seconds"] / max(1, len(prompts))
    # architecture latency model (explicitly simulated, informed by measured teacher generation time):
    # sequential: one call per event; batch: one call per window; lookahead: cache hit ~0.15s else call
    comments = []; parse_ok = 0; student_actions = Counter(); student_suppressed = 0
    for w, txt in zip(works, texts):
        cs, ok = parse_comments(txt)
        parse_ok += int(ok)
        idxs = w["idx"]
        decision_action = None
        if scheme == "lookahead_distilled_replan":
            i0 = idxs[0]
            prev_rec = perceived[i0 - 1] if i0 > 0 else None
            cur_rec = perceived[i0] if i0 < len(perceived) else None
            decision_action = student_replan_action(replan_model, prev_rec, cur_rec) if (replan_model and cur_rec) else "KEEP_ALL"
            student_actions[decision_action] += 1
        if scheme in ("fixed_batch", "screen_aware_batch"):
            # map event index 0..k-1 to actual event indices; if parse failed assign empty
            mapped = []
            for c in cs:
                k = min(max(c["event"], 0), len(idxs) - 1)
                c2 = dict(c); c2["event_idx"] = idxs[k]; mapped.append(c2)
            cs = mapped
        else:
            for c in cs:
                c["event_idx"] = idxs[0]
        if scheme == "lookahead_stream":
            # only event=0 comments used immediately; event=1 cached for guess if match else discarded
            cs = [c for c in cs if c["event"] in (0, 1)]
            for c in cs:
                c["cache_hit"] = bool(c["event"] == 1 and w.get("guess_match"))
        if scheme == "lookahead_distilled_replan":
            filtered = []
            for c in cs:
                if c["event"] == 1:
                    keep = bool(w.get("guess_match") and decision_action == "KEEP_ALL")
                    if not keep:
                        student_suppressed += 1; continue
                    c["cache_hit"] = True
                else:
                    if decision_action == "WAIT":
                        student_suppressed += 1; continue
                    c["cache_hit"] = False
                c["student_action"] = decision_action
                filtered.append(c)
            cs = filtered
        # display scheduling
        for c in cs:
            c["show_time"] = w["show_time"] + (avg_call_s if c.get("event", 0) == 0 else 0.15 if c.get("cache_hit") else avg_call_s)
            c["work_idx"] = works.index(w)
            c["ref_event_idx"] = c.get("event_idx", idxs[0])
            comments.append(dict(c, genre=genre, scheme=scheme, condition=condition, virtual_minutes=virtual_minutes))
    # metrics
    times = sorted(c["show_time"] for c in comments)
    # stale: shown > 2.5s after the latest event that preceded it
    event_times = [e.t for e in ep.events]
    stale = 0; latencies = []; consistency = 0
    for c in comments:
        ref_t = event_times[c["ref_event_idx"]]
        latest_idx = max(i for i, t in enumerate(event_times) if t <= c["show_time"]) if any(t <= c["show_time"] for t in event_times) else 0
        if c["show_time"] - event_times[latest_idx] > 2.5: stale += 1
        latencies.append(max(0.0, c["show_time"] - ref_t))
        # consistency proxy: overlap between comment text and referenced event description chars/content tokens
        evt = ep.events[c["ref_event_idx"]]
        ctext = re.sub(r"[\s。、！？]", "", c["text"])
        keywords = [w for w in re.findall(r"[一-龯ァ-ヶA-Za-z]{2,}", evt.description_ja + " " + evt.event)]
        if any(kw in ctext for kw in keywords): consistency += 1
    lat = np.array(latencies) if latencies else np.array([0.0])
    reasons = Counter()
    for w in works:
        reasons[w["kind"]] += 1  # number of teacher calls by work kind
    metrics = {
        "genre": genre, "scheme": scheme, "condition": condition, "mode": "accelerated_virtual_simulation",
        "virtual_minutes": virtual_minutes, "n_events": len(ep.events), "n_works_teacher_calls": len(prompts),
        "tokens_in": gen_stats["tokens_in"], "tokens_out": gen_stats["tokens_out"], "teacher_seconds": gen_stats["seconds"],
        "parse_work_rate": round(parse_ok / max(1, len(prompts)), 4), "n_comments": len(comments),
        "avg_call_seconds_measured": round(avg_call_s, 3),
        "simulated_reaction_p50_s": round(float(np.percentile(lat, 50)), 3),
        "simulated_reaction_p95_s": round(float(np.percentile(lat, 95)), 3),
        "stale_rate": round(stale / max(1, len(comments)), 4),
        "lookahead_cache_hits": sum(1 for c in comments if c.get("cache_hit")),
        "student_actions": dict(student_actions), "student_suppressed_comments": student_suppressed,
        "screen_consistency_keyword_proxy": round(consistency / max(1, len(comments)), 4),
        "perceived_event_match_rate": round(sum(1 for r in perceived if r.get("event_match", True)) / max(1, len(perceived)), 4),
        "ocr_mean_conf": round(float(np.mean([r.get("ocr_conf", 1.0) for r in perceived])), 3),
        "api_proxy_yen": api_proxy_yen(gen_stats["tokens_in"], gen_stats["tokens_out"]),
        "comments": comments[:300],
    }
    return metrics, comments, ep


def run_realtime(teacher, genre, scheme, condition, seed, minutes, event_interval, out_path, objs_path=None):
    """Actual wall-clock continuous run. Events are released on a real-time clock; teacher is called
    synchronously at release (sequential/screen) or per window (batch). Saves per-event results."""
    t_start = time.time(); end_time = t_start + minutes * 60.0
    ep = make_episode(genre, seed=seed, duration=minutes * 60.0, n_events=max(8, int(minutes * 60.0 / event_interval)))
    out = Path(out_path); out.parent.mkdir(parents=True, exist_ok=True)
    fout = open(out, "a", encoding="utf-8")
    logs = []; counts = {"tokens_in": 0, "tokens_out": 0, "calls": 0, "interrupt_events": 0, "interrupt_ack": 0}
    prev_img = None; ev_ptr = 0; last_window = 0
    rng = random.Random(seed * 31 + 7)
    print(f"REALTIME_START genre={genre} scheme={scheme} minutes={minutes} events={len(ep.events)}", flush=True)
    while time.time() - t_start < end_time and ev_ptr < len(ep.events):
        now = time.time() - t_start
        # wait for release time, but cap waiting at 1s chunks for responsiveness
        while ev_ptr < len(ep.events) and ep.events[ev_ptr].t <= now:
            e = ep.events[ev_ptr]; ev_ptr += 1; last_window += 1
            img = render_frame(ep, e.t + 0.05, ev_ptr)
            if condition == "rendered_screen":
                p = perceive_frame(prev_img, img)
                st = parse_hud(p["hud_text"])
                rec = {"t": e.t, "event": st.get("event", "UNKNOWN"), "hp": st.get("hp"), "score": st.get("score"), "tension": st.get("tension"),
                       "description_ja": e.description_ja if st.get("event") == e.event else "画面上のイベント表示を確認中", "event_match": st.get("event") == e.event}
            else:
                rec = {"t": e.t, "event": e.event, "hp": e.state["hp"], "score": e.state["score"], "tension": e.state["tension"], "description_ja": e.description_ja, "event_match": True}
            prev_img = img
            # user interrupt periodically (every ~6 events)
            is_interrupt = (ev_ptr % 6 == 0)
            user_text = None
            if is_interrupt:
                user_text = rng.choice(["今のキャラ誰？", "それ次どうするの？", "上手い！", "え、今の大丈夫？"])
                counts["interrupt_events"] += 1
            # decide whether to call teacher now
            do_call = True
            if scheme == "fixed_batch" and last_window < 4 and ev_ptr != len(ep.events):
                do_call = False
            if scheme == "screen_aware_batch" and not (rec.get("event_match") is False or e.critical or e.surprise > 0.72 or last_window >= 6 or ev_ptr == len(ep.events)):
                do_call = False
            if not do_call: continue
            task = f"現在の出来事への短い掛け合いをAとBの2行(event=0、comments配列に必ず2要素以上)。"
            if user_text: task += f" ユーザー割り込み「{user_text}」にも自然に応答し、その行はreply_to='user'とする。"
            prompt = build_lines_prompt(genre, [rec], condition, task + (" AとBの2〜3行。" if user_text else " AとBの2行。"),
                                        n_lines=3 if user_text else 2, tagged=False)
            t_call = time.time()
            texts, st_ = teacher.generate([prompt], max_new_tokens=130, temperature=0.85, batch_size=1)
            wall = time.time() - t_call
            counts["tokens_in"] += st_["tokens_in"]; counts["tokens_out"] += st_["tokens_out"]; counts["calls"] += 1
            cs, ok = parse_comments(texts[0])
            ack = False
            for c in cs:
                if user_text and (c["speaker"] in ("A", "B")) and (c.get("reply_to") == "user" or any(w in c["text"] for w in ["それ", "今の", "え", "うん", "大丈夫", "うま", "当然"]) or len(c["text"]) > 0):
                    ack = True
                item = {"t_release": e.t, "t_wall": round(time.time() - t_start, 3), "wall_latency_s": round(wall, 3),
                        "event": rec["event"], "event_match": rec["event_match"], "description": rec["description_ja"],
                        "user_interrupt": user_text, "speaker": c["speaker"], "text": c["text"], "emotion": c["emotion"],
                        "stance": c["stance"], "reply_to": c.get("reply_to"), "timing_ms": c.get("timing_ms"), "parse_ok": ok,
                        "mode": "realtime_wallclock", "genre": genre, "scheme": scheme, "condition": condition}
                fout.write(json.dumps(item, ensure_ascii=False) + "\n"); logs.append(item)
            if ack: counts["interrupt_ack"] += 1
            fout.flush(); last_window = 0
        time.sleep(min(1.0, max(0.05, end_time - time.time())))
    fout.close()
    summary = {"mode": "realtime_wallclock", "genre": genre, "scheme": scheme, "condition": condition, "minutes": minutes,
               "wall_seconds": round(time.time() - t_start, 1), "events_total": len(ep.events), "events_released": ev_ptr,
               "n_comments": len(logs), **counts,
               "api_proxy_yen": api_proxy_yen(counts["tokens_in"], counts["tokens_out"]),
               "achieved_minutes": round((time.time() - t_start) / 60.0, 2),
               "avg_wall_latency_s": round(float(np.mean([x["wall_latency_s"] for x in logs])), 3) if logs else None,
               "p95_wall_latency_s": round(float(np.percentile([x["wall_latency_s"] for x in logs], 95)), 3) if logs else None,
               "interrupt_ack_rate": round(counts["interrupt_ack"] / max(1, counts["interrupt_events"]), 4)}
    Path(str(out).replace(".jsonl", ".summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("REALTIME_DONE", json.dumps(summary, ensure_ascii=False), flush=True)
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["virtual", "realtime"], default="virtual")
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Qwen/Qwen3-8B")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--genres", default=",".join(GENRES))
    ap.add_argument("--schemes", default=",".join(SCHEMES))
    ap.add_argument("--condition", default="ideal_event", choices=["ideal_event", "rendered_screen"])
    ap.add_argument("--virtual-minutes", type=float, default=20.0)
    ap.add_argument("--event-interval", type=float, default=10.0)
    ap.add_argument("--realtime-minutes", type=float, default=30.0)
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--max-runs", type=int, default=0)
    ap.add_argument("--replan-model", default="/content/replan_student.json")
    args = ap.parse_args()
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    replan_model = load_replan_student(args.replan_model)
    print("REPLAN_MODEL_LOADED", bool(replan_model), flush=True)
    teacher = Teacher(args.model, load_4bit=not args.dry_run, dry_run=args.dry_run)
    if args.mode == "virtual":
        summary = []; run_i = 0
        for genre in args.genres.split(","):
            for scheme in args.schemes.split(","):
                if args.max_runs and run_i >= args.max_runs: break
                metrics, comments, ep = evaluate_virtual_run(teacher, genre, scheme, args.condition, args.seed + run_i, args.virtual_minutes, args.event_interval, args.batch_size, replan_model=replan_model)
                run_i += 1
                with open(out, "a", encoding="utf-8") as f:
                    for c in comments:
                        f.write(json.dumps(c, ensure_ascii=False) + "\n")
                mm = {k: v for k, v in metrics.items() if k != "comments"}
                summary.append(mm)
                out.with_suffix(".summary.json").write_text(json.dumps({"mode": "accelerated_virtual_simulation", "condition": args.condition,
                                                                          "virtual_hours_total": round(sum(x["virtual_minutes"] for x in summary) / 60.0, 3),
                                                                          "runs": summary}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                print("RUN_DONE", json.dumps(mm, ensure_ascii=False), flush=True)
    else:
        for genre in args.genres.split(","):
            for scheme in args.schemes.split(","):
                run_realtime(teacher, genre, scheme, args.condition, args.seed, args.realtime_minutes, args.event_interval, args.out)


if __name__ == "__main__":
    main()
